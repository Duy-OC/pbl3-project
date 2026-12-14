"""Stage 5.7: frozen offline routing policies on a fresh, paired queue benchmark."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
import hashlib
import itertools
import json
import math
from pathlib import Path
import platform
import random
import statistics
import sys
import time
import tracemalloc

import numpy as np

from benchmark_mdp import (BASELINE, CAPACITY, DT, ROOT, ROUTES, RunSpec, advance_queue,
                           immediate_action, read_geometry, save, state_of)
from mdp_handover import GATEWAYS, NONE, reward
from research_mdp_v12 import WORKLOADS, encoded, queue_run

V11 = ROOT / "out/mdp_research_20261211"
V12 = ROOT / "out/mdp_v12_20261212"
VALIDATION = ROOT / "out/mdp_model_validation_20261212"
METHODS = ("rssi", "rssi_htt", "saw", "saw_htt", "mdp11", "reduced", "detailed", "immediate")
GATES = {"rssi_htt": (5.0, 1.0, 3.0), "saw_htt": (0.05, 1.0, 0.0)}
SEED, BOOT_SEED, PER_CELL, DRAWS = 57001212, 57001000, 20, 10_000
METRICS = ("mean_reward", "discounted_return", "handovers", "ping_pongs", "mean_spell_s",
           "rssi_dbm", "saw_score", "estimated_rt_s", "nlos_fraction", "level3_fraction",
           "serving_load", "all_gw_load", "fallback_rate", "none_steps", "cpu_us_per_decision")
LABELS = ("RSSI", "RSSI + H/TTT", "SAW", "SAW + H/TTT", "MDP v1.1",
          "v1.2 rút gọn", "v1.2 chi tiết", "Reward tức thời")


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan():
    manifests = [V11 / "manifest.json", V12 / "manifest.json", VALIDATION / "manifest.json"]
    historic = set()
    for path in manifests:
        data = read(path)
        historic.update(r["seed"] for r in data.get("runs", data.get("independent_runs", [])))
    rng = random.Random(SEED)
    used = historic.copy()
    specs = []
    for route, workload in itertools.product(ROUTES, WORKLOADS):
        for i in range(PER_CELL):
            seed = rng.randrange(1, 2**31)
            while seed in used:
                seed = rng.randrange(1, 2**31)
            used.add(seed)
            specs.append(dict(run_id=f"57-{route}-{workload}-{i:02d}", split="evaluation",
                              route=route, workload=workload, seed=seed))
    src = read(V12 / "manifest.json")["source_sha256"]
    for name, expected in src.items():
        if sha(ROOT / name) != expected:
            raise ValueError(f"Archived dependency differs: {name}")
    for path, expected in [(V11 / "policy_selected.json", read(V12 / "manifest.json")["archive_sha256"]["policy_selected"]),
                           (V12 / "policies.json", read(V12 / "validation.json")["outputs_identical_across_pythonhashseed"]["policies.json"])]:
        if sha(path) != expected:
            raise ValueError(f"Frozen policy differs: {path}")
    inputs = [*manifests, V11 / "policy_selected.json", V12 / "policies.json", V12 / "validation.json",
              ROOT / "scripts/compare_algorithms.py", ROOT / "config/central.json"]
    frozen = {"mdp11": read(V11 / "policy_selected.json")["states"], **read(V12 / "policies.json")}
    policies = {name: [{"state": row["state"], "action": row["action"]}
                       for row in frozen[name] if row["action"]]
                for name in ("mdp11", "reduced", "detailed")}
    return dict(frozen_policies=policies, seed=SEED, bootstrap_seed=BOOT_SEED, bootstrap_replicates=DRAWS,
                per_route_workload=PER_CELL, excluded_old_seeds=len(historic), methods=METHODS,
                sample_seconds=DT, parameters=asdict(BASELINE), tolerance=1e-6, max_iterations=10000,
                threshold_order=["hysteresis", "ttt_s", "min_hold_s"], gates=GATES,
                v12_frozen_support={"reduced": [8, 3], "detailed": [20, 6]},
                endpoints=["mean_reward", "discounted_return", "ping_pongs", "handovers"],
                ping_pong_window_s=5, initial_serving=NONE, python=platform.python_version(),
                numpy=np.__version__, platform=platform.platform(),
                historical_role="Existing training and selection only. All new runs are evaluation.",
                sha256={**src, **{str(p.relative_to(ROOT)): sha(p) for p in inputs}}, runs=specs)


def policy_table(rows):
    return {tuple(r["state"]): r["action"] for r in rows if r["action"]}


def continuous_saw(link, queued):
    return (min(1, max(0, (link[1] + 90) / 50)) + min(1, link[2] / 10)
            + (1 - queued / CAPACITY)) / 3


class Selector:
    def __init__(self, method, tables, antennas):
        self.method = method
        self.tables = tables
        self.antennas = antennas
        self.candidate = NONE
        self.since = self.last_switch = 0

    def decide(self, sample, queues, g, step):
        if self.method in ("mdp11", "reduced", "detailed", "immediate"):
            if self.method in ("reduced", "detailed"):
                state = encoded(sample, queues, g, self.antennas)
                key = state[:6] if self.method == "reduced" else state
                action = self.tables[self.method].get(key)
                if action is not None:
                    return action, "native"
                coarse = state[:4]
            else:
                coarse = state_of(sample, queues, g)
            if self.method != "immediate":
                action = self.tables["mdp11"].get(coarse)
                if action is not None:
                    return action, "native" if self.method == "mdp11" else "v11"
                return immediate_action(coarse), "immediate"
            return immediate_action(coarse), "native"

        scores = {gateway: (link[1] if self.method.startswith("rssi")
                            else continuous_saw(link, q))
                  for gateway, link, q in zip(GATEWAYS, sample.links, queues) if link[0]}
        best = max(scores, key=lambda a: (scores[a], a == g)) if scores else NONE
        if self.method not in GATES:
            return best, "native"
        margin, ttt, hold = GATES[self.method]
        now = step * DT
        if g not in scores:
            self.candidate = NONE
            self.last_switch = now
            return best, "native"
        if best == g or now - self.last_switch < hold or scores[best] - scores[g] < margin:
            self.candidate = NONE
            return g, "native"
        if self.candidate != best:
            self.candidate, self.since = best, now
        if now - self.since >= ttt:
            self.candidate = NONE
            self.last_switch = now
            return best, "native"
        return g, "native"


def rollout(run, workload, method, tables, antennas):
    selector = Selector(method, tables, antennas)
    g, q, last_switch = NONE, run.initial_queue, None
    sources, spells, gains = Counter(), [], []
    switches = pongs = spell_steps = cpu_ns = 0
    links = {k: [] for k in ("rssi_dbm", "saw_score", "estimated_rt_s", "nlos_fraction",
                              "level3_fraction", "serving_load")}
    fleet = []
    for step, sample in enumerate(run.samples[:-1]):
        start = time.thread_time_ns()
        a, source = selector.decide(sample, q, g, step)
        cpu_ns += time.thread_time_ns() - start
        state = state_of(sample, q, g)
        sources[source] += 1
        gains.append(reward(state, a, BASELINE.lambda_ho, BASELINE.lambda_loss))
        if a != g:
            if g != NONE:
                spells.append(spell_steps * DT)
            spell_steps = 0
            if g != NONE and a != NONE:
                switches += 1
                if last_switch:
                    old, new, when = last_switch
                    pongs += old == a and new == g and (step - when) * DT <= 5
                last_switch = (g, a, step)
            else:
                last_switch = None
        if a != NONE:
            i = GATEWAYS.index(a)
            link = sample.links[i]
            assert link[0]
            spell_steps += 1
            values = (link[1], continuous_saw(link, q[i]), link[2], link[3] == "nlos",
                      state[i + 1] == 3, q[i] / CAPACITY)
            for array, value in zip(links.values(), values, strict=True):
                array.append(value)
        else:
            assert not any(x[0] for x in sample.links)
        fleet.append(sum(q) / (3 * CAPACITY))
        q, g = advance_queue(q, sample, a), a
    censored = g != NONE
    if censored:
        spells.append(spell_steps * DT)
    n = len(gains)
    connected = len(links["rssi_dbm"])
    assert sum(spells) == connected * DT
    return dict(run_id=run.spec.run_id, seed=run.spec.seed, route=run.spec.route, workload=workload,
                method=method, steps=n, connected_steps=connected, none_steps=n-connected,
                mean_reward=statistics.fmean(gains),
                discounted_return=math.fsum(BASELINE.gamma**i * r for i, r in enumerate(gains)),
                handovers=switches, ping_pongs=pongs, spell_count=len(spells),
                final_spell_censored=int(censored), spell_seconds=json.dumps(spells),
                mean_spell_s=statistics.fmean(spells) if spells else None,
                **{k: statistics.fmean(v) if v else None for k,v in links.items()},
                all_gw_load=statistics.fmean(fleet), fallback_v11=sources["v11"],
                fallback_immediate=sources["immediate"], fallback_rate=1 - sources["native"]/n,
                cpu_us_per_decision=cpu_ns / (n * 1000))


def table_bytes(method, tables):
    """Retained policy lookup containers including keys/values, count shared objects once."""
    names = (["mdp11", method] if method in ("reduced", "detailed") else
             ["mdp11"] if method == "mdp11" else [])
    seen = set()
    def size(obj):
        if id(obj) in seen:
            return 0
        seen.add(id(obj))
        children = itertools.chain(obj.keys(), obj.values()) if isinstance(obj, dict) else (
            obj if isinstance(obj, tuple) else ())
        return sys.getsizeof(obj) + sum(size(x) for x in children)
    return sum(size(tables[name]) for name in names)


def summary(arr):
    return {"mean": float(np.mean(arr)), "median": float(np.median(arr)),
            "sd": float(np.std(arr, ddof=1)), "n": len(arr)}


def scratch_profile(run, method, tables, antennas):
    # Re-use inputs and frozen tables. Trace only a single decision at a time.
    selector = Selector(method, tables, antennas)
    g, q = NONE, run.initial_queue
    tracemalloc.start()
    try:
        peak_growth = 0
        for step, sample in enumerate(run.samples[:-1]):
            tracemalloc.reset_peak()
            before, _ = tracemalloc.get_traced_memory()
            a, _source = selector.decide(sample, q, g, step)
            _, peak = tracemalloc.get_traced_memory()
            peak_growth = max(peak_growth, peak - before)
            q, g = advance_queue(q, sample, a), a
        return peak_growth
    finally:
        tracemalloc.stop()


def analyze(rows, tables):
    # Shape: run x method x metric. A cell contains whole independent runs.
    indexed = {(r["run_id"], r["method"]): r for r in rows}
    ids = sorted({r["run_id"] for r in rows})
    arr = np.array([[[indexed[k, m][v] for v in METRICS] for m in METHODS] for k in ids], dtype=float)
    if not np.isfinite(arr).all():
        raise ValueError("Incomplete metric in paired study")
    groups = {}
    for i, k in enumerate(ids):
        row = indexed[k, METHODS[0]]
        groups.setdefault((row["route"], row["workload"]), []).append(i)
    assert all(len(g) == PER_CELL for g in groups.values())
    rng = np.random.default_rng(BOOT_SEED)
    # Multinomial multiplicities equal sampling with replacement within the stratum.
    boot = np.zeros((DRAWS, len(METHODS), len(METRICS)))
    by_cell = {}
    for (route, workload), indices in groups.items():
        cell = arr[indices]
        n = len(cell)
        weights = rng.multinomial(n, np.full(n, 1/n), size=DRAWS)
        means = (weights @ cell.reshape(n, -1)).reshape(boot.shape) / n
        boot += means * (n / len(ids))
        group = {}
        for j, m in enumerate(METHODS):
            group[m] = {v: summary(cell[:, j, z]) for z, v in enumerate(METRICS)}
            for v in ("mean_reward", "discounted_return", "ping_pongs", "handovers"):
                z = METRICS.index(v)
                group[m][v]["delta_vs_immediate_ci95"] = np.quantile(
                    means[:, j, z] - means[:, -1, z], [.025, .975]).tolist()
        by_cell[f"{route}/{workload}"] = group
    overall, contrasts = {}, {}
    for j, m in enumerate(METHODS):
        data = [indexed[k, m] for k in ids]
        spells = [s for r in data for s in json.loads(r["spell_seconds"])]
        quantiles = np.quantile(spells, [0,.25,.5,.75,.95,1])
        overall[m] = {v: {**summary(arr[:, j, z]), "mean_ci95":
                          np.quantile(boot[:, j, z], [.025, .975]).tolist()} for z,v in enumerate(METRICS)}
        overall[m].update(policy_table_bytes=table_bytes(m, tables),
                          spell_observed_seconds=dict(zip(("min","p25","median","p75","p95","max"),quantiles)),
                          totals={k: sum(r[k] for r in data) for k in (
                              "steps","connected_steps","none_steps","handovers","ping_pongs","spell_count",
                              "final_spell_censored","fallback_v11","fallback_immediate")})
        for h in range(j):
            dif = arr[:, j] - arr[:, h]
            ci = np.quantile(boot[:, j] - boot[:, h], [.025, .975], axis=0)
            contrasts[f"{m} minus {METHODS[h]}"] = {v: {**summary(dif[:, z]), "mean_ci95": ci[:, z].tolist()}
                                                     for z,v in enumerate(METRICS)}
    return {"overall": overall, "paired_differences": contrasts, "by_route_workload": by_cell,
            "not_measured": {"plr": "missing unique sent/received IDs", "rtt": "no probe send/reply",
                             "throughput": "no received bytes", "telemetry_gap": "no receiver timestamps"}}


def figures(output, stats, rows):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    y = np.arange(len(METHODS))
    fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=True, layout="constrained")
    for ax, key, title in zip(axes, ("mean_reward","discounted_return","ping_pongs"),
                              ("Reward trung bình", "Tổng reward chiết khấu", "Ping-pong mỗi lượt")):
        for i,m in enumerate(METHODS):
            stat = stats["overall"][m][key]
            ax.plot(stat["mean_ci95"], [i,i], color="#1a6577", lw=2)
            ax.plot(stat["mean"],i,"o",color="#0c3f50")
        ax.set_title(title)
        ax.grid(axis="x",alpha=.25)
    axes[0].set_yticks(y,LABELS)
    axes[0].invert_yaxis()
    fig.suptitle("Trung bình của 300 lượt và khoảng bootstrap 95%")
    fig.savefig(output / "reward_stability.png", dpi=150)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(9,4.7),layout="constrained")
    for m,label in zip(METHODS,LABELS):
        x=np.sort([s for r in rows if r["method"]==m for s in json.loads(r["spell_seconds"])])
        ax.step(x, np.arange(1,len(x)+1)/len(x), where="post", label=label, alpha=.85)
    ax.set(xlabel="Thời gian quan sát liên tục trên một Gateway (s)",ylabel="Tỷ lệ đoạn tích lũy",
           title="Phân phối thời gian giữ kết nối trong cửa sổ quan sát")
    ax.legend(ncols=2,fontsize=8); ax.grid(alpha=.25)
    fig.savefig(output / "connection_duration.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory")
    parser.add_argument("--manifest", type=Path, help="Replay bundled seeds and frozen policies")
    args = parser.parse_args()
    manifest = read(args.manifest) if args.manifest else plan()
    if args.manifest:
        for name, expected in manifest["sha256"].items():
            if not name.startswith("out/") and sha(ROOT / name) != expected:
                raise ValueError(f"Replay requires matching source: {name}")
        if manifest["parameters"] != asdict(BASELINE) or manifest["methods"] != list(METHODS):
            raise ValueError("Protocol differs from the manifest")
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output / "experiment_manifest.json", manifest)
    tables = {k: policy_table(v) for k, v in manifest["frozen_policies"].items()}
    geometry = read_geometry()
    rows = []
    scratch = {m: [] for m in METHODS}
    for idx, entry in enumerate(manifest["runs"]):
        spec = RunSpec(**{k: entry[k] for k in ("run_id","seed","split","route")})
        run = queue_run(spec, entry["workload"], geometry)
        order = METHODS[idx % len(METHODS):] + METHODS[:idx % len(METHODS)]
        group = {m: rollout(run, entry["workload"], m, tables, geometry[0]) for m in order}
        rows.extend(group[m] for m in METHODS)
        if idx % PER_CELL == 0:
            for m in METHODS:
                scratch[m].append(scratch_profile(run, m, tables, geometry[0]))
    with (args.output / "algorithm_comparison.csv").open("x", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    stats = analyze(rows, tables)
    stats["peak_decision_allocation_bytes"] = {m: summary(x) for m, x in scratch.items()}
    save(args.output / "statistical_analysis.json", stats)
    figures(args.output, stats, rows)


if __name__ == "__main__":
    main()
