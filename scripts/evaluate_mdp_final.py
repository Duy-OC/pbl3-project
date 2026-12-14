"""Independent offline MDP audit. Run on new seeds with a locked protocol."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from functools import lru_cache
from itertools import product
from pathlib import Path
from statistics import fmean, median
import csv
import platform
import random
import time
import tracemalloc

import numpy as np

from benchmark_mdp import (BASELINE, CAPACITY, DT, ROOT, ROUTES, RunSpec, advance_queue,
                           immediate_action, read_geometry, save)
from compare_algorithms import Selector, policy_table, read, sha
from mdp_handover import GATEWAYS, NONE, feasible, reward
from mdp_offline import TERMINAL, finite_policy, supported_kernel, value_iteration
from research_mdp_v12 import WORKLOADS, encoded, queue_run
from validate_mdp_model import probability_score

SEED = 2026121405
HORIZON = 4
BOOTSTRAPS = 10_000
BOOT_SEED = 2026121411
TRAIN_PER_CELL = 30
SELECT_PER_CELL = 10
TEST_PER_CELL = 15
MIN_SAMPLES, MIN_RUNS = 8, 3
WIDTHS = {"coarse": 4, "reduced": 6, "detailed": 12}
COSTS = (BASELINE.lambda_ho, BASELINE.lambda_loss)
ARCHIVE = ROOT / "docs/research/stage_05_7/experiment_manifest.json"
CANDIDATES = tuple(WIDTHS)
BASELINES = ("immediate", "saw_htt", "mdp11", "archived_reduced", "archived_detailed")
METRICS = ("J", "reward", "switches", "ping_pong", "outage", "load", "J_gamma_06", "J_gamma_095")
OLD_MANIFESTS = ("mdp_research_20261211", "mdp_model_validation_20261212", "mdp_v12_20261212")


def design(archive):
    excluded = {r["seed"] for r in archive["runs"]}
    prior_inventory = {}
    for name in OLD_MANIFESTS:
        path = ROOT / "out" / name / "manifest.json"
        if path.exists():
            earlier = read(path)
            excluded.update(row["seed"] for row in earlier.get("runs", earlier.get("independent_runs", [])))
            prior_inventory[name] = sha(path)
    # Always retain the same seed assignment even on a machine without the earlier archives.
    rng = random.Random(SEED)
    start = 2**62
    runs = []
    partitions = {"fit": TRAIN_PER_CELL, "selection": SELECT_PER_CELL,
                  "evaluation": TEST_PER_CELL, "shift": TEST_PER_CELL}
    for route, workload in product(ROUTES, WORKLOADS):
        for split, count in partitions.items():
            for index in range(count):
                seed = rng.randrange(start, 2**63)
                if seed in excluded:
                    raise ValueError("Benchmark seed collision")
                excluded.add(seed)
                runs.append(dict(run_id=f"{split}-{route}-{workload}-{index:02}", route=route,
                                 split=split, seed=seed, workload=workload))
    return runs, prior_inventory


def scenario(item, geometry):
    spec = RunSpec(**{k: item[k] for k in ("run_id","seed","split","route")})
    run = queue_run(spec,item["workload"],geometry)
    if spec.split != "shift":
        return run
    # Change the queue law only; hold the geometry and reward definitions fixed.
    rng = random.Random(spec.seed ^ 0xA487DE)
    capacities = [rng.randint(46,70) for _ in GATEWAYS]
    burst = [False] * len(GATEWAYS)
    samples = []
    for sample in run.samples:
        for i in range(len(burst)):
            if rng.random() < (.16 if burst[i] else .09):
                burst[i] = not burst[i]
        offer = [(75 if high else 32)+rng.randrange(16)-service
                 for high,service in zip(burst,capacities)]
        samples.append(replace(sample,net_arrivals=tuple(offer)))
    return replace(run,samples=tuple(samples))


def collect(runs, antennas):
    for run in runs:
        rng = random.Random(run.spec.seed ^ 0x199114)
        g,q = NONE,run.initial_queue
        current = encoded(run.samples[0],q,g,antennas)
        previous = None
        for i,(sample,successor) in enumerate(zip(run.samples,run.samples[1:])):
            a = rng.choice(feasible(current[:4]))
            end_q = advance_queue(q,sample,a)
            end = encoded(successor,end_q,a,antennas)
            terminal = i == len(run.samples)-2
            yield run.spec.run_id, i, current, a, previous, TERMINAL if terminal else end, end
            previous,current = current[:4],end
            g,q = a,end_q


def train(observations):
    counts = {w:defaultdict(Counter) for w in WIDTHS.values()}
    sources = {w:defaultdict(set) for w in WIDTHS.values()}
    for run, _, s,a,_,end,_ in observations:
        for w in WIDTHS.values():
            key = s[:w],a
            counts[w][key][end[:w] if end is not TERMINAL else TERMINAL] += 1
            sources[w][key].add(run)
    return counts,sources


def summarize_support(counts,sources):
    return {name: {"states":len({s for s,_ in counts[w]}), "rows":len(counts[w]),
                   "transitions":sum(c.total() for c in counts[w].values()),
                   "terminal_transitions":sum(c[TERMINAL] for c in counts[w].values()),
                   "median_count":median(c.total() for c in counts[w].values()),
                   "median_source_runs":median(map(len,sources[w].values())),
                   "single_source":sum(len(r)==1 for r in sources[w].values()),
                   "successor_edges":sum(map(len,counts[w].values()))}
            for name,w in WIDTHS.items()}


def fit_candidates(counts,sources):
    policies, facts = {}, {}
    for name,width in WIDTHS.items():
        baseline = lambda s: immediate_action(s[:4])
        gain = lambda s,a: reward(s[:4],a,*COSTS)
        kernel, diag = supported_kernel(counts[width],sources[width],baseline,gain,
                                        minimum_samples=MIN_SAMPLES,minimum_runs=MIN_RUNS)
        if kernel:
            _, _, info = value_iteration(kernel,BASELINE.gamma,tolerance=1e-6,preference=baseline)
        else:
            info = {"iterations":0,"residual":None,"value_error_bound":None}
        policy, depths = finite_policy(counts[width],sources[width],baseline,gain,
                                       minimum_samples=MIN_SAMPLES,minimum_runs=MIN_RUNS,
                                       gamma=BASELINE.gamma,horizon=HORIZON)
        n = sum(action != baseline(s) for s,action in policy.items())
        facts[name] = {"stationary_closed":{**diag,**info},"finite_horizon":depths,
                       "changes_from_baseline":n}
        policies[name] = policy
    return policies,facts


def rollout(run, method, tables, learned, antennas):
    g,q = NONE,run.initial_queue
    prior = None
    rewards, loads = [],[]
    switches = ping = outage = fallback = differences = 0
    selector = Selector(method.removeprefix("archived_"),tables,antennas) if method in BASELINES else None
    for i,sample in enumerate(run.samples[:-1]):
        s = encoded(sample,q,g,antennas)
        reference = immediate_action(s[:4])
        if selector:
            a, source = selector.decide(sample,q,g,i)
            fallback += source != "native"
        else:
            key = s[:WIDTHS[method]]
            a = learned[method].get(key, reference)
            fallback += key not in learned[method]
        assert a in feasible(s[:4])
        differences += a != reference
        outage += a == NONE
        rewards.append(reward(s[:4],a,*COSTS))
        if a != NONE:
            loads.append(q[GATEWAYS.index(a)]/CAPACITY)
        if g != a:
            if g!=NONE and a!=NONE:
                switches += 1
                if prior:
                    old,new,step = prior
                    ping += old==a and new==g and (i-step)*DT<=5
                prior = g,a,i
            else:
                prior = None
        q,g = advance_queue(q,sample,a),a
    def discounted(gamma):
        return sum(gamma**i*r for i,r in enumerate(rewards))
    return dict(J=discounted(.8),reward=fmean(rewards),switches=switches,ping_pong=ping,
                outage=outage,load=fmean(loads),J_gamma_06=discounted(.6),J_gamma_095=discounted(.95),
                fallback=fallback,differences=differences,steps=len(rewards))


def paired(rows, methods):
    indexed = {(row["run"],row["method"]):row for row in rows}
    strata = defaultdict(list)
    for row in rows:
        if row["method"] == methods[0]:
            strata[row["route"], row["workload"]].append(row["run"])
    rng = np.random.default_rng(BOOT_SEED)
    accum = np.zeros((BOOTSTRAPS,len(methods),len(METRICS)))
    sample = []
    for key in sorted(strata):
        group = np.array([[[indexed[run,method][metric] for metric in METRICS] for method in methods]
                          for run in sorted(strata[key])])
        sample.extend(group)
        weights = rng.multinomial(len(group), np.full(len(group),1/len(group)),size=BOOTSTRAPS)
        accum += (weights @ group.reshape(len(group),-1)).reshape(accum.shape)
    accum /= len(sample)
    point = np.mean(sample,axis=0)
    details = {}
    for i,m in enumerate(methods):
        metrics = dict(zip(METRICS,map(float,point[i])))
        for ref in ("immediate","saw_htt"):
            j = methods.index(ref)
            deltas = np.quantile(accum[:,i]-accum[:,j],[.025,.975],axis=0)
            metrics[f"delta_vs_{ref}"] = {metric:[float(point[i,k]-point[j,k]),*map(float,deltas[:,k])]
                                            for k,metric in enumerate(METRICS)}
        methods_rows = [r for r in rows if r["method"] == m]
        metrics.update({k:sum(r[k] for r in methods_rows) for k in ("fallback","differences","steps")})
        details[m] = metrics
    return details


def diagnostic_rows(observations):
    for run,i,s,a,previous,end,_ in observations:
        if previous is not None and end is not TERMINAL:
            yield run,(s[:4],a),(s[:6],a),(s,a),(s[:4],a,previous),end[:4]


def forecast_diagnostic(fit, evaluation):
    """Held-out prediction of the same coarse successor on a common support."""
    names = ("coarse","reduced","detailed","history")
    tables = [defaultdict(Counter) for _ in names]
    sources = [defaultdict(set) for _ in names]
    for run,*state_keys,target in diagnostic_rows(fit):
        for tab,src,key in zip(tables,sources,state_keys):
            tab[key][target] += 1
            src[key].add(run)
    scores = defaultdict(list)
    replacements = Counter()
    total = 0
    for run,*state_keys,target in diagnostic_rows(evaluation):
        total += 1
        coarse = tables[0].get(state_keys[0])
        if not coarse:
            continue
        row_scores = []
        for i,key in enumerate(state_keys):
            own = tables[i].get(key)
            discovered = own and own.total()>=MIN_SAMPLES and len(sources[i][key])>=MIN_RUNS
            replacements[names[i]] += bool(discovered)
            row_scores.append(probability_score(own if discovered else coarse,target))
        scores[run].append(row_scores)
    per_run = np.array([np.mean(scores[run],axis=0) for run in sorted(scores)])
    rng = np.random.default_rng(BOOT_SEED+1)
    draws = rng.integers(len(per_run),size=(BOOTSTRAPS,len(per_run)))
    output = {"total":total,"common_steps":sum(map(len,scores.values())),"runs":len(scores),"models":{}}
    for i,name in enumerate(names):
        delta = per_run[:,i]-per_run[:,0]
        lo,hi = np.quantile(delta[draws].mean(axis=1),[.025,.975])
        output["models"][name] = {"brier":float(per_run[:,i].mean()),"refined_steps":replacements[name],
                                  "delta_vs_coarse":[float(delta.mean()),float(lo),float(hi)]}
    return output


def hindsight_window(run, antennas):
    """Four-step exact oracle at the first eligible overlap on a greedy trajectory."""
    g,q = NONE,run.initial_queue
    for start,sample in enumerate(run.samples[:-HORIZON]):
        state = encoded(sample,q,g,antennas)[:4]
        if len(feasible(state))>1:
            break
        a = immediate_action(state)
        q,g = advance_queue(q,sample,a),a
    else:
        return None
    end = start+HORIZON

    @lru_cache(None)
    def oracle(i,queues,serving):
        if i == end:
            return 0.0
        sample = run.samples[i]
        s = encoded(sample,queues,serving,antennas)[:4]
        return max(reward(s,a,*COSTS)+BASELINE.gamma*oracle(i+1,advance_queue(queues,sample,a),a)
                   for a in feasible(s))
    optimal = oracle(start,q,g)
    immediate = 0.
    for j,sample in enumerate(run.samples[start:end]):
        s = encoded(sample,q,g,antennas)[:4]
        a = immediate_action(s)
        immediate += BASELINE.gamma**j*reward(s,a,*COSTS)
        q,g = advance_queue(q,sample,a),a
    return optimal-immediate


def summarize_aliasing(observations):
    examples = {}
    witnesses = {}
    for run,i,s,a,_,target,_ in observations:
        if target is None:
            continue
        key = s,a
        item = {"run":run,"step":i,"next":target}
        existing = examples.setdefault(key,item)
        if existing["run"]!=run and existing["next"][:4]!=target[:4]:
            witnesses.setdefault(key,{"state":s,"action":a,"observations":[existing,item]})
    return {"keys_with_empirical_witness":len(witnesses),"examples":list(witnesses.values())[:10]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    archive = read(ARCHIVE)
    plan, inventories = design(archive)
    dependency_names = ("scripts/evaluate_mdp_final.py","scripts/mdp_offline.py","scripts/mdp_handover.py",
                        "scripts/validate_mdp_model.py","scripts/benchmark_mdp.py","scripts/research_mdp_v12.py",
                        "scripts/compare_algorithms.py","scripts/evaluate_los_nlos.py",
                        "simulation/worlds/map_PBL3.sdf","config/zones.json","config/proxy.json")
    manifest = {"seed":SEED,"bootstrap_seed":BOOT_SEED,"bootstrap_draws":BOOTSTRAPS,"runs":plan,
                "parameters":asdict(BASELINE),"DT":DT,"planning_horizon":HORIZON,"minimum_samples":MIN_SAMPLES,"minimum_runs":MIN_RUNS,
                "candidate_pick": "highest J on selection, tie in coarse/reduced/detailed order",
                "acceptance": "positive lower paired 95% J and non-positive upper paired 95% ping-pong vs immediate in both untouched splits",
                "python":platform.python_version(),"numpy":np.__version__,"policy_archive_sha256":sha(ARCHIVE),
                "existing_manifests":inventories,"source_sha256":{name:sha(ROOT/name) for name in dependency_names}}
    save(args.output/"manifest.json",manifest)
    geometry = read_geometry()
    antennas = geometry[0]
    tables = {name:policy_table(rows) for name,rows in archive["frozen_policies"].items()}
    fit_runs = [scenario(item,geometry) for item in plan if item["split"]=="fit"]
    fit = list(collect(fit_runs,antennas))
    counts,sources = train(fit)
    start = time.perf_counter()
    learned,fit_facts = fit_candidates(counts,sources)
    solver_ms = (time.perf_counter()-start)*1000
    tracemalloc.start()
    fit_candidates(counts,sources)
    _,mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    observations = {"fit":fit}
    runs_results, forecasts, readout, upper = {},{},[],{}
    methods = (*BASELINES,*CANDIDATES)
    for split in ("selection","evaluation","shift"):
        items = [r for r in plan if r["split"]==split]
        runs = [scenario(item,geometry) for item in items]
        rows = []
        for run,item in zip(runs,items):
            for method in methods:
                rows.append({"run":run.spec.run_id,"split":split,"route":run.spec.route,
                             "workload":item["workload"],"method":method,
                             **rollout(run,method,tables,learned,antennas)})
        if split=="selection":
            means = {m:fmean(r["J"] for r in rows if r["method"]==m) for m in CANDIDATES}
            chosen = max(CANDIDATES,key=means.get)
            save(args.output/"selection.json",{"chosen":chosen,"selection_J":means})
        else:
            obs = list(collect(runs,antennas))
            observations[split] = obs
            forecasts[split] = forecast_diagnostic(fit,obs)
            gaps = [gap for run in runs if (gap:=hindsight_window(run,antennas)) is not None]
            upper[split] = {"eligible_runs":len(gaps),"n_positive":sum(g>1e-10 for g in gaps),
                            "mean_gap":fmean(gaps),"max_gap":max(gaps)}
        runs_results[split] = paired(rows,methods)
        readout.extend(rows)
    with (args.output/"evaluation_per_run.csv").open("w",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=list(readout[0]))
        writer.writeheader()
        writer.writerows(readout)
    with (args.output/"observed_transitions.csv").open("w",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(["split","run","step","state12","action","previous_state4","target12","raw_successor12"])
        for split, obs in observations.items():
            writer.writerows((split,*row) for row in obs)
    save(args.output/"policies.json",{name:[{"state":s,"action":a} for s,a in sorted(table.items())]
                                     for name,table in learned.items()})
    save(args.output/"results.json",{"chosen_for_confirmation":chosen,"support":summarize_support(counts,sources),
          "solver":fit_facts,"splits":runs_results,"forecast":forecasts,"oracle_at_first_overlap":upper,
          "detailed_alias_witness":summarize_aliasing(observations["evaluation"]),
          "resources": {"solve_ms_all_candidates":solver_ms,"peak_python_bytes_all_candidates":mem,
                        "scope":"supported-kernel build and solve; excludes transition counting and retained inputs"},
          "reproducible_data_sha256":{name: sha(args.output/name) for name in
                                    ("evaluation_per_run.csv","observed_transitions.csv","policies.json")}})


if __name__ == "__main__":
    main()
