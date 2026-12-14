"""Paired offline load stress test for the MDP v3 tie-break."""
import argparse
import csv
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from statistics import fmean

import numpy as np

from benchmark_mdp import CAPACITY, SELECTED_ARRIVALS
from benchmark_mdp_v3 import SEEDS, STEP, generate, geometry
from mdp_handover_v2 import digest, load, save
from mdp_handover_v3 import Bins, GAMMA, GATEWAYS

LOAD_SEEDS = {"selection": 20261214071, "evaluation": 20261214072}
BOOTSTRAP_SEED = 20261214073
BOOTSTRAP = 10_000
WORKLOADS = {"low": 0, "high": 1, "two_high": 2}
SELECTION_RULE = (
    "On the selection split pooled with equal weight for each workload, require total handovers and ping-pongs "
    "at or below the unmodified MDP. Maximize reduction in mean selected queue occupancy. On a tie prefer "
    "may_leave_serving=false, then larger min_load_gap, then grid order (smaller q_margin first). "
    "Cooldown is fixed at 5000 ms for the grid; the historical comparison has zero cooldown."
)


@dataclass(frozen=True)
class Rule:
    q_margin: float
    min_load_gap: float
    may_leave_serving: bool
    cooldown_ms: int


GRID = tuple(Rule(margin, gap, leave, 5000) for margin,gap,leave in product(
    (.01,.02,.05),(.0,.05,.10),(False,True)))
HISTORICAL = Rule(.02,0.,True,0)


def workload(seed, index, steps, hot_count):
    rng = np.random.default_rng(seed * 10_000 + index)
    service = rng.integers(42,53,size=(steps,3))
    rates = np.full(3,24 if hot_count else 10)
    if hot_count:
        rates[rng.choice(3,hot_count,replace=False)] = 52
    arrivals = rng.poisson(rates,size=(steps,3))
    queues = rng.integers(128,385,size=3) if hot_count else np.zeros(3,dtype=int)
    return queues.tolist(), (arrivals-service).tolist()


def replay(ep, table, p2, initial, net, rule):
    queues = list(initial)
    serving, blk = 0,0
    last = None
    switched_at = 0
    switches = pings = changes = triggered = outage = 0
    reward = quality = load_sum = 0.
    covered_steps = 0
    signals = np.clip((ep.rssis+90)/50,0.,1.)
    for t,(code,signal,rssi) in enumerate(zip(ep.codes,signals,ep.rssis,strict=True)):
        candidates = [i for i,value in enumerate(code) if value]
        action = serving
        if candidates:
            row = table.get((serving,blk,code))
            action = row[0] if row else None
            if action not in candidates:
                action = max(candidates,key=lambda i:(rssi[i],i==serving))
            elif (rule is not None and (rule.may_leave_serving or action!=serving) and
                  (not code[serving] or (t-switched_at)*STEP*1000>=rule.cooldown_ms)):
                scores = row[1]
                original_load = queues[action]/CAPACITY
                alternatives = [i for i in candidates if scores[action]-scores[i]<=rule.q_margin and
                                queues[i]<queues[action] and queues[i]/CAPACITY<=original_load-rule.min_load_gap]
                if alternatives:
                    original_action = action
                    action = min(alternatives,key=lambda i:(queues[i],-scores[i],i))
                    changes += 1
                    triggered += original_action == serving
            load_sum += queues[action]/CAPACITY
            covered_steps += 1
        delivered = False
        if action != serving:
            if last and last[:2]==(action,serving) and t-last[2]<=10:
                pings += 1
            last = serving,action,t
            switched_at = t
            serving = action
            switches += 1
            blk = int(ep.blackout_draws[t]<p2)
        else:
            delivered = bool(code[serving] and not blk)
            blk = 0
        if delivered:
            reward += GAMMA**t * signal[serving]
            quality += signal[serving]
        else:
            outage += 1
        queues = [min(CAPACITY,max(0,q+delta+SELECTED_ARRIVALS*(delivered and i==serving)))
                  for i,(q,delta) in enumerate(zip(queues,net[t],strict=True))]
    return dict(handover=switches,ping_pong=pings,tiebreak=changes,load_triggered_handover=triggered,j=float(reward),
                quality=float(quality/len(ep.codes)),outage_s=outage*STEP,
                selected_queue_occupancy=float(load_sum/covered_steps) if covered_steps else None)


def evaluate(split,height,bins,table,p2,rules):
    by_workload = {name: {method: {} for method in rules} for name in WORKLOADS}
    for i,ep in enumerate(generate(split,height,bins,*geometry())):
        for group,hot_count in WORKLOADS.items():
            initial,net = workload(LOAD_SEEDS[split],i,len(ep.codes),hot_count)
            for name,rule in rules.items():
                by_workload[group][name][ep.key] = replay(ep,table,p2,initial,net,rule)
    return by_workload


def means(rows):
    return {k:fmean(row[k] for row in rows if row[k] is not None) for k in rows[0]}


def select_rule(results):
    pooled = {name:[r for group in results.values() for r in group[name].values()] for name in results["low"]}
    baseline = means(pooled.pop("mdp_v3"))
    candidates = []
    for i,rule in enumerate(GRID):
        stats = means(pooled[f"grid_{i}"])
        admitted = all(stats[k]<=baseline[k] for k in ("handover","ping_pong"))
        candidates.append(dict(rule=asdict(rule),means=stats,admitted=admitted,
                               occupancy_reduction=baseline["selected_queue_occupancy"]-stats["selected_queue_occupancy"]))
    admitted = [i for i,row in enumerate(candidates) if row["admitted"]]
    if not admitted:
        return None, baseline, candidates
    winner = max(admitted,key=lambda i:(candidates[i]["occupancy_reduction"],not GRID[i].may_leave_serving,
                                        GRID[i].min_load_gap))
    return GRID[winner], baseline, candidates


def paired(pairs):
    keys = tuple(pairs[0][0])
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    values = np.array([[b[k]-a[k] if a[k] is not None and b[k] is not None else np.nan for k in keys]
                       for a,b in pairs])
    draws = rng.integers(0,len(values),size=(BOOTSTRAP,len(values)))
    intervals = np.quantile(np.nanmean(values[draws],axis=1),(.025,.975),axis=0)
    return {k:{"mean":float(np.nanmean(values[:,i])),"ci95":[float(intervals[0,i]),float(intervals[1,i])]}
            for i,k in enumerate(keys)}


def run(args):
    mdp = load(args.config)["handover"]["mdp"]
    policy_path = (args.config.parent/mdp["policy_file"]).resolve()
    policy = load(policy_path)
    reference = load(args.reference)
    without_scores = [{k:v for k,v in row.items() if k!="action_values"} for row in policy["policy"]]
    if dict(policy,policy=without_scores)!=reference:
        raise ValueError("Scored policy must match the reference policy before load is applied")
    ids = {name:i for i,name in enumerate(GATEWAYS)}
    table = {(ids[r["serving"]],r["blk"],tuple(r["x"])):(ids[r["action"]],{ids[a]:q for a,q in r["action_values"].items()})
             for r in policy["policy"]}
    p2 = policy["parameters"]["p2"]
    bins = Bins(tuple(policy["rssi_edges_dbm"]),tuple(policy["rt_edges_s"]))
    height = load(args.geometry_validation)["flight_altitude_m"]
    args.output.mkdir(parents=True)
    save(args.output/"manifest.json",dict(selection_rule=SELECTION_RULE,grid=[asdict(r) for r in GRID],
         historical_rule=asdict(HISTORICAL),workloads=WORKLOADS,
         trajectory_seeds={split:SEEDS[split] for split in LOAD_SEEDS},load_seeds=LOAD_SEEDS,
         per_run_seed_rule="split seed * 10000 + zero-based run index",
         bootstrap_seed=BOOTSTRAP_SEED,bootstrap=BOOTSTRAP,
         policy_sha256=digest(policy_path),reference_sha256=digest(args.reference),
         benchmark_sha256=digest(Path(__file__)),geometry_validation_sha256=digest(args.geometry_validation)))
    selection = evaluate("selection",height,bins,table,p2,{"mdp_v3":None,**{f"grid_{i}":r for i,r in enumerate(GRID)}})
    winner, baseline, candidates = select_rule(selection)
    save(args.output/"selection.json",dict(selected=asdict(winner) if winner else None,baseline=baseline,
                                          candidates=candidates))
    methods = {"mdp_v3":None,"historical":HISTORICAL}
    if winner is not None:
        methods["selected"] = winner
    results = evaluate("evaluation",height,bins,table,p2,methods)
    keys = tuple(next(iter(results["low"]["mdp_v3"].values())))
    with (args.output/"evaluation.csv").open("x",newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["workload","method","run",*keys])
        for group,group_rows in results.items():
            for name,rows in group_rows.items():
                writer.writerows([group,name,key,*(row[k] for k in keys)] for key,row in rows.items())
    comparisons = {}
    for group,group_rows in results.items():
        comparisons[group] = {}
        for name,rows in group_rows.items():
            items = [(group_rows["mdp_v3"][key],row) for key,row in rows.items()]
            comparisons[group][name] = dict(runs=len(items),means=means(list(rows.values())),delta=paired(items),
                                           changed_runs=sum(r["tiebreak"]>0 for r in rows.values()),
                                           activated_total=sum(r["load_triggered_handover"] for r in rows.values()))
            if methods[name] is not None and not methods[name].may_leave_serving:
                assert comparisons[group][name]["activated_total"] == 0
    save(args.output/"results.json",dict(selected=asdict(winner) if winner else None,results=comparisons))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--config",type=Path,default=Path("config/central_mdp_v3_load.json"))
    parser.add_argument("--reference",type=Path,default=Path("docs/research/mdp_v3/policy_v3.json"))
    parser.add_argument("--geometry-validation",type=Path,default=Path("docs/research/mdp_v3/generator_validation.json"))
    run(parser.parse_args())


if __name__ == "__main__":
    main()
