"""Reproduce the PBL3 v1.1 MDP benchmark on independent synthetic runs."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict, dataclass, replace
import hashlib
import itertools
import json
import math
from pathlib import Path
import platform
import random
import statistics
import time
import tracemalloc
import xml.etree.ElementTree as ET

from evaluate_los_nlos import ROOT, building_boxes, intersects, log_distance_rssi
from mdp_handover import (
    ALL_ACTIONS, GATEWAYS, NONE, estimate_counts, feasible, observations, quality_level, reward,
    solve_with_diagnostics,
)

DT = 0.5
CAPACITY = 512
SELECTED_ARRIVALS = 24
TOLERANCE = 1e-6
MAX_ITERATIONS = 10_000
INTERVENTION_SOURCE_LIMIT = 8
RT_AND_RF = ("in_range", "rssi_dbm", "rt_est_s", "q", "Q", "label", "loss_db")
STATES = tuple(itertools.product(ALL_ACTIONS, range(4), range(4), range(4)))
ROUTES = {
    "ab": ((-9, 0, 26), (70, 0, 26), (1, -10, 26)),
    "bc": ((65, 8, 26), (30, -58, 26), (50, -4, 26)),
    "ca": ((33, -60, 26), (-10, 3, 26), (55, 9, 26), (30, -15, 26), (27, -65, 26)),
    "north": ((-4, 36, 5), (-12, 36, 5), (-13, 36, 20), (-4, 36, 20)),
    "outage": ((-48, 4, 26), (5, 1, 26), (30, -16, 26), (68, -15, 26), (105, -15, 26)),
}


@dataclass(frozen=True)
class Parameters:
    gamma: float = 0.8
    lambda_ho: float = 0.1
    lambda_loss: float = 1.0


BASELINE = Parameters()
GRID = {"gamma": (0.6, 0.9, 0.95), "lambda_ho": (0.0, 0.2, 0.4), "lambda_loss": (0.5, 2.0)}


@dataclass(frozen=True)
class RunSpec:
    run_id: str
    split: str
    route: str
    seed: int


@dataclass(frozen=True)
class Sample:
    point: tuple
    velocity: tuple
    links: tuple
    net_arrivals: tuple


@dataclass(frozen=True)
class Run:
    spec: RunSpec
    samples: tuple
    initial_queue: tuple


def split_runs(seed, runs_per_route):
    """Assign independent seeds by whole runs, stratified by route family."""
    rng = random.Random(seed)
    seeds = iter(rng.sample(range(1, 2**31), len(ROUTES) * runs_per_route))
    for route in ROUTES:
        splits = (
            ["fit"] * (runs_per_route * 3 // 5)
            + ["selection"] * (runs_per_route // 5)
            + ["evaluation"] * (runs_per_route // 5)
        )
        rng.shuffle(splits)
        for index, split in enumerate(splits):
            yield RunSpec(f"{route}-{index:03d}", split, route, next(seeds))


def read_geometry():
    world = ET.parse(ROOT / "simulation/worlds/map_PBL3.sdf").find("world")
    zones = json.loads((ROOT / "config/zones.json").read_text())["gateways"]
    rssi = json.loads((ROOT / "config/proxy.json").read_text())["rssi"]
    if world.attrib["name"] != "map_PBL3" or tuple(zone["id"] for zone in zones) != GATEWAYS:
        raise ValueError("The benchmark requires map_PBL3 and ordered A/B/C zones")
    if any(zone["coverage_radius_m"] != 40 for zone in zones):
        raise ValueError("Expected a 40 m coverage radius for A/B/C")
    required = {"reference_distance_m": 1, "reference_rssi_dbm": -40,
                "path_loss_exponent": 2, "shadowing_stddev_db": 0}
    if any(rssi[key] != value for key, value in required.items()):
        raise ValueError("RF configuration differs from the v1.1 benchmark")
    antennas = [tuple(zone["antenna_position_m"][axis] for axis in "xyz") for zone in zones]
    return antennas, rssi, building_boxes(world)


def estimate_rt(point, velocity, antenna):
    dx, dy = (p - c for p, c in zip(point[:2], antenna[:2]))
    vx, vy = velocity[:2]
    a = vx * vx + vy * vy
    b = 2 * (dx * vx + dy * vy)
    distance = math.hypot(dx, dy)
    c = (distance - 40) * (distance + 40)
    if a == 0 or c > 0:
        return None
    root = math.sqrt(b * b - 4 * a * c)
    return (-2 * c) / (b + root) if b > 0 else (-b + root) / (2 * a)


def link_metrics(point, velocity, antenna, rssi, boxes):
    in_range = math.dist(point[:2], antenna[:2]) <= 40
    rt = estimate_rt(point, velocity, antenna) if in_range else None
    nlos = any(intersects(point, antenna, box) for box in boxes.values())
    loss = 15 if nlos else 0
    signal = log_distance_rssi(math.dist(point, antenna), rssi) - loss
    return int(in_range), signal, rt, "nlos" if nlos else "los", loss


def make_run(spec, geometry):
    """Generate continuous poses and exogenous queue offers before choosing any action."""
    rng = random.Random(spec.seed)
    shift = (rng.uniform(-1, 1), rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35))
    waypoints = [tuple(p + d for p, d in zip(point, shift)) for point in ROUTES[spec.route]]
    if rng.randrange(2):
        waypoints.reverse()
    initial = tuple(rng.randrange(CAPACITY + 1) for _ in GATEWAYS)
    phases = tuple(rng.randrange(24) for _ in GATEWAYS)
    service = tuple(rng.randint(48, 76) for _ in GATEWAYS)
    pairs = tuple(zip(waypoints, waypoints[1:]))
    samples = []
    antennas, rssi, boxes = geometry
    for leg, (start, end) in enumerate(pairs):
        if any(intersects(start, end, box) for box in boxes.values()):
            raise ValueError(f"Trajectory intersects a building in {spec.run_id}, segment {leg}")
        n_steps = max(1, math.ceil(math.dist(start, end) / (rng.uniform(2.5, 7.5) * DT)))
        velocity = tuple((q - p) / (n_steps * DT) for p, q in zip(start, end))
        for index in range(n_steps + int(leg == len(pairs) - 1)):
            point = tuple(p + (q - p) * index / n_steps for p, q in zip(start, end))
            links = tuple(link_metrics(point, velocity, ant, rssi, boxes) for ant in antennas)
            step = len(samples)
            net = tuple(
                rng.randrange(32) + (62 if (step + phase) % 24 < 9 else 12) - rate
                for phase, rate in zip(phases, service)
            )
            samples.append(Sample(point, velocity, links, net))
    return Run(spec, tuple(samples), initial)


def observation_row(run, step, sample, queues, serving):
    row = {"run_id": run.spec.run_id, "step": step, "elapsed_s": step * DT, "serving": serving}
    row.update(zip(("x_m", "y_m", "z_m", "vx_mps", "vy_mps", "vz_mps"), (*sample.point, *sample.velocity)))
    for gateway, (in_range, signal, rt, label, loss), q in zip(GATEWAYS, sample.links, queues):
        values = (str(in_range), str(signal), str(rt) if rt is not None else "", str(q), str(CAPACITY), label, loss)
        row.update((f"{gateway}_{name}", value) for name, value in zip(RT_AND_RF, values))
    return row


def advance_queue(queues, sample, action):
    return tuple(
        min(CAPACITY, max(0, q + net + SELECTED_ARRIVALS * (gateway == action)))
        for gateway, q, net in zip(GATEWAYS, queues, sample.net_arrivals)
    )


def state_of(sample, queues, serving):
    levels = tuple(quality_level(bool(link[0]), link[1], link[2], q, CAPACITY)
                   for link, q in zip(sample.links, queues))
    if None in levels:
        raise ValueError("The synthetic benchmark requires valid RT for every covered link")
    return serving, *levels


FIELDS = ("run_id", "step", "elapsed_s", "serving", "action", "x_m", "y_m", "z_m",
          "vx_mps", "vy_mps", "vz_mps", *(f"{g}_{metric}" for g in GATEWAYS for metric in RT_AND_RF))


def log_behavior(runs, path, snapshots=None):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, FIELDS, lineterminator="\n")
        writer.writeheader()
        for run in runs:
            rng = random.Random(run.spec.seed ^ 0x50424C33)
            serving, queues = NONE, run.initial_queue
            for step, sample in enumerate(run.samples):
                row = observation_row(run, step, sample, queues, serving)
                state = state_of(sample, queues, serving)
                terminal = step == len(run.samples) - 1
                action = "" if terminal else rng.choice(feasible(state))
                row["action"] = action
                writer.writerow(row)
                if not terminal:
                    if snapshots is not None:
                        snapshots[state].append((run.spec.run_id, step, queues))
                    queues = advance_queue(queues, sample, action)
                    serving = action
    return observations(path)


def log_interventions(fit_runs, base_counts, snapshots, path):
    """Execute missing actions from stored fit snapshots and record each real simulator update."""
    by_id = {r.spec.run_id: r for r in fit_runs}
    pairs = set(base_counts)
    successors = {state for outcomes in base_counts.values() for state in outcomes}
    known = {state: set(items) for state, items in snapshots.items()}
    serial = 0
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, (*FIELDS, "source_run", "source_step"), lineterminator="\n")
        writer.writeheader()
        while True:
            created = False
            for state in sorted(set(snapshots) | successors):
                for action in feasible(state):
                    if (state, action) in pairs:
                        continue
                    sources = set()
                    for run_id, step, q in snapshots.get(state, ()):
                        if run_id in sources:
                            continue
                        sources.add(run_id)
                        run = by_id[run_id]
                        sample, next_sample = run.samples[step:step + 2]
                        next_queue = advance_queue(q, sample, action)
                        target = state_of(next_sample, next_queue, action)
                        pairs.add((state, action))
                        successors.add(target)
                        created = True
                        serial += 1
                        for i, row in enumerate((observation_row(run, step, sample, q, state[0]),
                                                 observation_row(run, step + 1, next_sample, next_queue, action))):
                            row.update(run_id=f"intervention-{serial:05d}", step=i, elapsed_s=i * DT,
                                       action=action if i == 0 else "", source_run=run_id, source_step=step + i)
                            writer.writerow(row)
                        if step + 2 < len(run.samples):
                            candidate = (run_id, step + 1, next_queue)
                            target_known = known.setdefault(target, set())
                            if candidate not in target_known:
                                snapshots[target].append(candidate)
                                target_known.add(candidate)
                        if len(sources) >= INTERVENTION_SOURCE_LIMIT:
                            break
            if not created:
                break
    return observations(path)


def measure_support(runs, counts, fit_counts, closed, skipped):
    states = {state for steps in runs.values() for state, _ in steps.values() if state is not None}
    records = sum(map(len, runs.values()))
    usable = sum(sum(outcomes.values()) for outcomes in counts.values())
    overlap = sum(sum(outcomes.values()) for key, outcomes in counts.items() if key in fit_counts)
    seen_target = sum(
        count for key, outcomes in counts.items() for target, count in outcomes.items()
        if target in fit_counts.get(key, {})
    )
    return {
        "runs": len(runs), "records": records, "transitions": usable, "states": len(states),
        "missing_states": sum(state is None for steps in runs.values() for state, _ in steps.values()),
        "missing_actions_except_terminal": sum(not a for steps in runs.values() for _, a in steps.values()) - len(runs),
        "pairs": len(counts), "supported_pairs_in_fit": len(counts.keys() & fit_counts.keys()),
        "transitions_with_supported_fit_pair": overlap,
        "transitions_with_seen_fit_successor": seen_target,
        "states_with_policy": len(states & closed), "skipped": dict(skipped),
    }


def independent_markov_diagnostic(runs, scenario_runs, antennas):
    """Compare successor distributions conditional on history or omitted motion."""
    counts = defaultdict(Counter)
    contributors = defaultdict(set)
    samples_by_run = {run.spec.run_id: run.samples for run in scenario_runs}
    for run, steps in runs.items():
        for step, (state, action) in steps.items():
            if step + 1 not in steps or not action:
                continue
            successor, _ = steps[step + 1]
            contrasts = {}
            if step - 1 in steps:
                previous, _ = steps[step - 1]
                contrasts["quality_trend"] = sum(state[1:]) - sum(previous[1:])
            if action != NONE:
                sample = samples_by_run[run][step]
                ant = antennas[GATEWAYS.index(action)]
                contrasts["radial_motion"] = sum((p - c) * v for p, c, v in
                                                  zip(sample.point[:2], ant, sample.velocity[:2]))
            for contrast, direction in contrasts.items():
                if direction:
                    key = contrast, state, action, direction > 0
                    counts[key][successor] += 1
                    contributors[key].add(run)
    comparisons = {name: [] for name in ("quality_trend", "radial_motion")}
    for contrast, state, action, positive in sorted(counts):
        negative_key = contrast, state, action, False
        if not positive or negative_key not in counts:
            continue
        positive_key = contrast, state, action, True
        pos, neg = counts[positive_key], counts[negative_key]
        n, m = sum(pos.values()), sum(neg.values())
        pos_runs, neg_runs = len(contributors[positive_key]), len(contributors[negative_key])
        if min(n, m) < 30 or min(pos_runs, neg_runs) < 5:
            continue
        tv = math.fsum(abs(pos[target] / n - neg[target] / m) for target in sorted(pos.keys() | neg.keys())) / 2
        comparisons[contrast].append({"state": state, "action": action, "positive_count": n, "negative_count": m,
                                      "positive_runs": pos_runs, "negative_runs": neg_runs, "total_variation": tv})
    for entries in comparisons.values():
        entries.sort(key=lambda row: row["total_variation"], reverse=True)
    return comparisons


def immediate_action(state):
    return max(feasible(state), key=lambda a: (reward(state, a, BASELINE.lambda_ho, BASELINE.lambda_loss), a == state[0]))


def rollout(runs, policy=None):
    rows = []
    for run in runs:
        serving, queues = NONE, run.initial_queue
        counters = Counter()
        rewards = []
        previous_switch = None
        for step, sample in enumerate(run.samples[:-1]):
            state = state_of(sample, queues, serving)
            action = None if policy is None else policy.get(state)
            if action is None:
                counters["fallback"] += policy is not None
                action = immediate_action(state)
            counters["outage"] += action == NONE
            if action != serving:
                if action != NONE and serving != NONE:
                    counters["switches"] += 1
                    if previous_switch:
                        old, new, when = previous_switch
                        counters["ping_pong"] += old == action and new == serving and (step - when) * DT <= 5
                    previous_switch = serving, action, step
                else:
                    previous_switch = None
            rewards.append(reward(state, action, BASELINE.lambda_ho, BASELINE.lambda_loss))
            queues = advance_queue(queues, sample, action)
            serving = action
        rows.append({"run_id": run.spec.run_id, "route": run.spec.route, "steps": len(rewards),
                     "reference_reward_mean": statistics.fmean(rewards),
                     **{key: counters[key] for key in ("outage", "switches", "ping_pong", "fallback")}})
    return rows


def aggregate(rows):
    steps = sum(row["steps"] for row in rows)
    return {"runs": len(rows), "steps": steps, **{
        key: sum(row[key] for row in rows) for key in ("outage", "switches", "ping_pong", "fallback")
    }, "reference_reward_mean_of_run_means": statistics.fmean(row["reference_reward_mean"] for row in rows)}


def paired_difference(rows, reference):
    """Resample paired independent runs within each route family, rather than individual rows."""
    assert [r["run_id"] for r in rows] == [r["run_id"] for r in reference]
    groups = defaultdict(list)
    for item, baseline in zip(rows, reference):
        groups[item["route"]].append(item["reference_reward_mean"] - baseline["reference_reward_mean"])
    rng = random.Random(5022)
    draws = sorted(
        statistics.fmean(rng.choice(values) for values in groups.values() for _ in values)
        for _ in range(2000)
    )
    return {"delta": statistics.fmean(itertools.chain.from_iterable(groups.values())),
            "bootstrap_95_percentile": [draws[49], draws[1949]], "replicates": 2000, "seed": 5022}


def fit_policy(counts, params):
    return solve_with_diagnostics(counts, params.gamma, params.lambda_ho, params.lambda_loss,
                                  tolerance=TOLERANCE, max_iterations=MAX_ITERATIONS)


def save(path, payload):
    path.write_text(json.dumps(payload, indent=2, allow_nan=False, ensure_ascii=False) + "\n", encoding="utf-8")


def benchmark(output, seed, runs_per_route):
    geometry = read_geometry()
    specs = list(split_runs(seed, runs_per_route))
    output.mkdir(parents=True)
    sources = ["config/proxy.json", "config/zones.json", "simulation/worlds/map_PBL3.sdf",
               "scripts/benchmark_mdp.py", "scripts/evaluate_los_nlos.py", "scripts/mdp_handover.py"]
    manifest = {"seed": seed, "python": platform.python_version(), "sample_period_s": DT,
                "sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources},
                "max_fit_intervention_sources_per_missing_pair": INTERVENTION_SOURCE_LIMIT,
                "runs": [asdict(spec) for spec in specs]}
    save(output / "manifest.json", manifest)

    fit_runs = [make_run(spec, geometry) for spec in specs if spec.split == "fit"]
    snapshots = defaultdict(list)
    fit = log_behavior(fit_runs, output / "observations_fit.csv", snapshots)
    raw_counts, raw_skipped = estimate_counts(fit)
    base_policy, _, _, _ = fit_policy(raw_counts, BASELINE)
    interventions = log_interventions(fit_runs, raw_counts, snapshots, output / "observations_fit_interventions.csv")
    intervention_counts, intervention_skipped = estimate_counts(interventions)
    counts = {key: outcomes.copy() for key, outcomes in raw_counts.items()}
    for key, outcomes in intervention_counts.items():
        counts.setdefault(key, Counter()).update(outcomes)
    baseline, _, incomplete, _ = fit_policy(counts, BASELINE)
    if not baseline:
        raise ValueError("The observed fit transitions contain no action-complete closed subset")
    closed = set(baseline)
    combined = fit | interventions
    fit_states = {state for steps in combined.values() for state, _ in steps.values() if state is not None}
    support = {"fit_base": measure_support(fit, raw_counts, raw_counts, set(base_policy), raw_skipped),
               "fit_interventions": measure_support(interventions, intervention_counts, counts, closed, intervention_skipped),
               "fit_combined": measure_support(combined, counts, counts, closed, raw_skipped + intervention_skipped)}
    save(output / "fit_transition_model.json", {
        "states": [{
            "state": state, "status": "solved" if state in closed else
            "unseen_state" if state not in fit_states else "unobserved_action" if state in incomplete else
            "unresolved_successor",
            "actions": [{"action": act, "count": sum(counts.get((state, act), {}).values())}
                        for act in feasible(state)],
        } for state in STATES],
        "transitions": [{
            "state": state, "action": action, "total": sum(outcomes.values()),
            "successors": [{"state": target, "count": count, "probability": count / sum(outcomes.values())}
                           for target, count in sorted(outcomes.items())],
        } for (state, action), outcomes in sorted(counts.items())],
    })

    selection = [make_run(spec, geometry) for spec in specs if spec.split == "selection"]
    selection_behavior = log_behavior(selection, output / "observations_selection.csv")
    sel_counts, sel_skipped = estimate_counts(selection_behavior)
    support["selection"] = measure_support(selection_behavior, sel_counts, counts, closed, sel_skipped)
    candidates = [BASELINE, *(replace(BASELINE, **{factor: value}) for factor, values in GRID.items() for value in values)]
    variants, policies, timings = [], [], []
    for p in candidates:
        start_cpu = time.process_time_ns()
        start_wall = time.perf_counter_ns()
        policy, values, _, diagnostics = fit_policy(counts, p)
        timings.append({"wall_ms": (time.perf_counter_ns() - start_wall) / 1e6,
                        "cpu_ms": (time.process_time_ns() - start_cpu) / 1e6})
        variants.append({"parameters": asdict(p), "solver": diagnostics, "solved_states": len(policy),
                         "decision_changes_from_baseline": sum(policy[state] != baseline[state] for state in closed),
                         "selection": aggregate(rollout(selection, policy))})
        policies.append((policy, values))

    # Fixed common objective. Exact ties preserve the initial benchmark or grid order.
    winner = max(range(len(variants)), key=lambda i: variants[i]["selection"]["reference_reward_mean_of_run_means"])
    selected, selected_values = policies[winner]
    save(output / "selection.json", {"comparison_uses_baseline_undiscounted_reward": True,
                                    "variants": variants, "selected_index": winner,
                                    "selected_parameters": asdict(candidates[winner])})
    save(output / "policy_selected.json", {"parameters": asdict(candidates[winner]), "states": [
        {"state": state, "action": selected.get(state), "value": selected_values.get(state)} for state in STATES
    ]})

    evaluation = [make_run(spec, geometry) for spec in specs if spec.split == "evaluation"]
    evaluation_behavior = log_behavior(evaluation, output / "observations_evaluation.csv")
    eval_counts, eval_skipped = estimate_counts(evaluation_behavior)
    support["evaluation"] = measure_support(evaluation_behavior, eval_counts, counts, closed, eval_skipped)
    markov = independent_markov_diagnostic(evaluation_behavior, evaluation, geometry[0])
    save(output / "markov_diagnostic.json", markov)
    comparisons = {"baseline_mdp": rollout(evaluation, baseline), "selected_mdp": rollout(evaluation, selected),
                   "immediate_reference": rollout(evaluation)}
    save(output / "evaluation_per_run.json", comparisons)
    save(output / "results.json", {
        "parameters": asdict(BASELINE), "selected_index": winner,
        "possible_states": len(STATES), "possible_pairs": sum(len(feasible(state)) for state in STATES),
        "fit_state_breakdown": {"solved": len(closed), "unseen_state": len(STATES) - len(fit_states),
                                "unobserved_action": len(incomplete & fit_states),
                                "unresolved_successor": len(fit_states - incomplete - closed)},
        "support": support, "evaluation": {name: aggregate(rows) for name, rows in comparisons.items()},
        "selected_vs_baseline": paired_difference(comparisons["selected_mdp"], comparisons["baseline_mdp"]),
        "selected_vs_immediate": paired_difference(comparisons["selected_mdp"], comparisons["immediate_reference"]),
        "markov_eligible_state_actions": {contrast: len(rows) for contrast, rows in markov.items()},
    })

    tracemalloc.start()
    fit_policy(counts, BASELINE)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    save(output / "profile.json", {"platform": platform.platform(), "solver_times": timings,
                                  "baseline_solver_peak_traced_bytes": peak,
                                  "fit_observed_edges": sum(map(len, counts.values()))})
    return support


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Create a new evidence directory")
    parser.add_argument("--seed", type=int, default=20261211)
    parser.add_argument("--runs-per-route", type=int, default=100)
    args = parser.parse_args()
    if args.runs_per_route < 5 or args.runs_per_route % 5:
        parser.error("--runs-per-route must be a positive multiple of 5")
    try:
        support = benchmark(args.output, args.seed, args.runs_per_route)
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(support, indent=2))


if __name__ == "__main__":
    main()
