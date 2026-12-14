"""Run the independent PBL3 v1.2 offline state-aggregation study."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict, replace
import itertools
import json
import math
from pathlib import Path
import platform
import random
import statistics
import time
import tracemalloc

from benchmark_mdp import (
    BASELINE, CAPACITY, DT, FIELDS, MAX_ITERATIONS, ROOT, ROUTES, RunSpec, TOLERANCE,
    advance_queue, immediate_action, make_run, observation_row, read_geometry, save, state_of,
)
from mdp_handover import GATEWAYS, NONE, feasible, reward
from validate_mdp_model import digest, distributions, empirical_tv, load, probability_score

LENGTHS = {"coarse": 4, "reduced": 6, "detailed": 12}
WORKLOADS = ("steady", "bursts", "staggered")
FLOORS = ((1, 1), (8, 3), (20, 6), (40, 10))
MATCHED_FLOOR = (8, 3)
BOOTSTRAPS = 10_000
BOOTSTRAP_SEED = 781221


def split_specs(seed, count, previous):
    rng = random.Random(seed)
    used = set(previous)
    for route in ROUTES:
        for regime in WORKLOADS:
            splits = ["fit"] * (count * 3 // 5) + ["selection", "evaluation"] * (count // 5)
            rng.shuffle(splits)
            for index, split in enumerate(splits):
                value = rng.randrange(1, 2**31)
                while value in used:
                    value = rng.randrange(1, 2**31)
                used.add(value)
                yield RunSpec(f"v12-{route}-{regime}-{index:03d}", split, route, value), regime


def queue_run(spec, workload, geometry):
    run = make_run(spec, geometry)
    rng = random.Random(spec.seed ^ 0x12A17C)
    service = [rng.randint(54, 74) for _ in GATEWAYS]
    phase = rng.randrange(20)
    samples = []
    for step, sample in enumerate(run.samples):
        if workload == "steady":
            base = [46] * 3
        elif workload == "bursts":
            base = [72 if (step + phase) % 20 < 7 else 22] * 3
        else:
            base = [76 if (step + phase + i * 8) % 24 < 9 else 18 for i in range(3)]
        net = tuple(offer + rng.randrange(19) - capacity for offer, capacity in zip(base, service))
        samples.append(replace(sample, net_arrivals=net))
    initial = tuple(rng.randint(0, CAPACITY) for _ in GATEWAYS)
    return replace(run, samples=tuple(samples), initial_queue=initial)


def encoded(sample, q, serving, antennas):
    coarse = state_of(sample, q, serving)
    direction = []
    for ant in antennas:
        radial = sum((p - c) * v for p, c, v in zip(sample.point[:2], ant, sample.velocity[:2]))
        direction.append((radial > 0) - (radial < 0))
    anchor = max(range(3), key=lambda i: (coarse[i+1], serving == GATEWAYS[i]))
    reduced = (direction[anchor], int(q[anchor] >= CAPACITY / 2)) if coarse[anchor+1] else (0, 0)
    return (*coarse, *reduced, *direction, *(min(3, value * 4 // CAPACITY) for value in q))


def survey(runs, regimes, antennas, path):
    """Execute seeded exploration and record the complete state projection in every row."""
    columns = (*FIELDS, "workload", "radial_anchor", "anchor_load_high", *(f"{g}_radial" for g in GATEWAYS),
               *(f"{g}_queue_band" for g in GATEWAYS), *(f"{g}_net_arrivals" for g in GATEWAYS),
               *(f"{g}_quality_level" for g in GATEWAYS))
    traces = {}
    with path.open("x", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, columns, lineterminator="\n")
        writer.writeheader()
        for run in runs:
            run_id = run.spec.run_id
            rng = random.Random(run.spec.seed ^ 0x12A67E)
            q, g = run.initial_queue, NONE
            trace = []
            for step, sample in enumerate(run.samples):
                state = encoded(sample, q, g, antennas)
                action = rng.choice(feasible(state[:4])) if step + 1 < len(run.samples) else ""
                row = observation_row(run, step, sample, q, g)
                row.update(action=action, workload=regimes[run_id])
                row.update(zip(columns[len(FIELDS)+1:], (*state[4:], *sample.net_arrivals, *state[1:4])))
                writer.writerow(row)
                trace.append((state, action))
                if action:
                    q, g = advance_queue(q, sample, action), action
            traces[run_id] = trace
    return traces


def count_rows(traces, length):
    counts = defaultdict(Counter)
    sources = defaultdict(set)
    for run_id, trace in traces.items():
        for (state, action), (target, _) in zip(trace, trace[1:]):
            key = state[:length], action
            counts[key][target[:length]] += 1
            sources[key].add(run_id)
    return counts, sources


def enough(key, model, floor):
    counts, runs = model
    return key in counts and counts[key].total() >= floor[0] and len(runs[key]) >= floor[1]


def projection_table(model):
    counts, sources = model
    projected = {}
    for key, outcomes in counts.items():
        collapsed = Counter()
        for state, n in outcomes.items():
            collapsed[state[:4]] += n
        projected[key] = (collapsed, counts[key].total(), len(sources[key]))
    return projected


def score_predictions(traces, tables, representation, floor, eligible=None):
    """Score the same v1.1 successor classes, using only empirical distributions."""
    sizes = tuple(LENGTHS.values())
    width = LENGTHS[representation]
    out = {}
    for run_id, trace in traces.items():
        losses = []
        counts = Counter()
        for (state, action), (target, _) in zip(trace, trace[1:]):
            key = state[:4], action
            if key not in tables[4] or (eligible is not None and key not in eligible):
                counts["abstained"] += 1
                continue
            if (state[:width], action) in tables[width]:
                counts["native_seen"] += 1
            for size in reversed(sizes):
                if size > width:
                    continue
                row = tables[size].get((state[:size], action))
                if row and (size == 4 or (row[1] >= floor[0] and row[2] >= floor[1])):
                    losses.append(probability_score(row[0], target[:4]))
                    counts[f"used_width_{size}"] += 1
                    counts["unseen_successor"] += target[:4] not in row[0]
                    break
        out[run_id] = {"brier": statistics.fmean(losses) if losses else None,
                       "steps": len(trace)-1, "scored": len(losses), **dict(counts)}
    return out


def summarize_predictions(result):
    keys = {key for row in result.values() for key in row if key != "brier"}
    return {**{key: sum(row.get(key, 0) for row in result.values()) for key in sorted(keys)},
            "runs_scored": sum(row["brier"] is not None for row in result.values()),
            "brier_run_mean": statistics.fmean(row["brier"] for row in result.values() if row["brier"] is not None)}


def compare_frozen_forecast(traces, tables, chosen, floor, frozen_counts):
    """Compare archived forecasts on their common support with the new predictors."""
    eligible = tables[4].keys() & frozen_counts.keys()
    old = {4: {key: (counts, counts.total(), 0) for key, counts in frozen_counts.items()}}
    return {"v11_frozen": score_predictions(traces, old, "coarse", floor, eligible),
            "coarse": score_predictions(traces, tables, "coarse", floor, eligible),
            "selection_winner": score_predictions(traces, tables, chosen, floor, eligible)}


def native_support_audit(traces, tables):
    result = {}
    for name, width in LENGTHS.items():
        groups = defaultdict(Counter)
        for trace in traces.values():
            for (s, a), (target, _) in zip(trace, trace[1:]):
                row = tables[width].get((s[:width], a))
                if row is None:
                    groups["unseen_pair"]["steps"] += 1
                    continue
                counts, n, runs = row
                if n == 1:
                    group = "1_sample"
                elif n < 8 or runs < 3:
                    group = "under_8_samples_or_3_runs"
                else:
                    group = "at_least_8_samples_and_3_runs"
                groups[group]["steps"] += 1
                groups[group]["unseen_coarse_successor"] += target[:4] not in counts
        result[name] = dict(groups)
    return result


def tv_analysis(traces, fine_width, coarse_width):
    """Measure child-to-parent and sibling TV on the observed held-out population."""
    counts, sources = count_rows(traces, fine_width)
    groups = defaultdict(dict)
    for (state, action), outcomes in counts.items():
        destinations = Counter()
        for successor, n in outcomes.items():
            destinations[successor[:coarse_width]] += n
        groups[state[:coarse_width], action][state] = destinations
    child_rows, sibling_rows = [], []
    for (parent, action), children in sorted(groups.items()):
        supported = sorted(s for s in children if children[s].total() >= 12 and len(sources[s, action]) >= 5)
        if len(supported) < 2:
            continue
        pooled = sum(children.values(), Counter())
        for child in supported:
            frequencies = children[child]
            child_rows.append({"parent": parent, "child": child, "action": action, "n": frequencies.total(),
                               "runs": len(sources[child, action]), "tv": empirical_tv(frequencies, pooled)})
        for left, right in itertools.combinations(supported, 2):
            sibling_rows.append({"parent": parent, "action": action, "left": left, "right": right,
                                 "tv": empirical_tv(children[left], children[right])})
    return {
        "parent_action_groups": len({(row["parent"], row["action"]) for row in child_rows}),
        "supported_children": len(child_rows), "siblings_compared": len(sibling_rows),
        "child_parent_median": statistics.median(row["tv"] for row in child_rows) if child_rows else None,
        "child_parent_n_weighted_mean": (
            statistics.fmean((row["tv"] for row in child_rows), (row["n"] for row in child_rows))
            if child_rows else None
        ),
        "sibling_median": statistics.median(row["tv"] for row in sibling_rows) if sibling_rows else None,
        "sibling_max": max((row["tv"] for row in sibling_rows), default=None),
        "children": child_rows, "siblings": sibling_rows,
    }


def boundary_policy(model, floor, baseline_policy, baseline_values):
    """Constrained empirical Bellman optimization, with frozen baseline boundary values."""
    counts, _ = model
    rows = defaultdict(dict)
    for s, a in counts:
        if enough((s, a), model, floor):
            rows[s][a] = counts[s, a]
    baseline = {s: baseline_policy.get(s[:4], immediate_action(s[:4])) for s in rows}
    initial_rows = sum(map(len, rows.values()))
    actions = {s: row for s, row in rows.items() if baseline[s] in row}
    pruning = 0
    while True:
        retained = {}
        for state, candidates in actions.items():
            valid = {a: outcomes for a, outcomes in candidates.items()
                     if all(end in actions or end[:4] in baseline_values for end in outcomes)}
            if baseline[state] in valid:
                retained[state] = valid
        if retained == actions:
            break
        actions = retained
        pruning += 1
    distributions = {}
    for s, permitted in actions.items():
        distributions[s] = {}
        for a, outcomes in permitted.items():
            n = outcomes.total()
            distributions[s][a] = (reward(s[:4], a, BASELINE.lambda_ho, BASELINE.lambda_loss),
                                   tuple((end, count / n) for end, count in sorted(outcomes.items())))
    values = {s: baseline_values.get(s[:4], 0.0) for s in distributions}

    def q_value(row, v):
        gain, transitions = row
        return gain + BASELINE.gamma * math.fsum(
            p * (v[end] if end in v else baseline_values[end[:4]]) for end, p in transitions
        )

    iterations = 0
    residual = None
    policy = {}
    if values:
        for iterations in range(1, MAX_ITERATIONS + 1):
            updated = {s: max(q_value(row, values) for row in options.values())
                       for s, options in distributions.items()}
            delta = max(abs(updated[s] - values[s]) for s in values)
            values = updated
            if delta <= TOLERANCE:
                break
        else:
            raise ValueError("Bounded Bellman iteration failed to converge")
        residual = max(abs(max(q_value(row, values) for row in candidates.values()) - values[s])
                       for s, candidates in distributions.items())
        for s, candidates in distributions.items():
            policy[s] = max(sorted(candidates), key=lambda a: (q_value(candidates[a], values),
                                                               a == baseline[s], a == s[0]))
    return policy, {
        "supported_rows_before_pruning": initial_rows,
        "retained_rows": sum(map(len, distributions.values())),
        "retained_states": len(policy),
        "states_with_alternative": sum(len(x) >= 2 for x in distributions.values()),
        "deviating_states": sum(a != baseline[s] for s, a in policy.items()),
        "pruning_passes": pruning, "iterations": iterations, "bellman_residual": residual,
    }


def run_policies(runs, width, policy, baseline, antennas):
    out = {}
    for run in runs:
        q, g = run.initial_queue, NONE
        points = []
        count = Counter()
        previous = None
        for step, sample in enumerate(run.samples[:-1]):
            state = encoded(sample, q, g, antennas)
            coarse = state[:4]
            immediate = immediate_action(coarse)
            ref = baseline.get(coarse, immediate)
            a = policy.get(state[:width], ref)
            if a not in feasible(coarse):
                raise ValueError("Invalid action on rollout")
            count["local"] += state[:width] in policy
            count["different_from_baseline"] += a != ref
            count["outage"] += a == NONE
            if a != g:
                if g != NONE and a != NONE:
                    count["switches"] += 1
                    if previous:
                        old, new, when = previous
                        count["ping_pong"] += old == a and new == g and (step-when)*DT <= 5
                    previous = g, a, step
                else:
                    previous = None
            points.append(reward(coarse, a, BASELINE.lambda_ho, BASELINE.lambda_loss))
            q, g = advance_queue(q, sample, a), a
        discounted = math.fsum(BASELINE.gamma**i * x for i, x in enumerate(points))
        out[run.spec.run_id] = {"steps": len(points), "mean_reward": statistics.fmean(points),
                                "discounted_return": discounted,
                                **{key: count[key] for key in ("local", "different_from_baseline",
                                                               "outage", "switches", "ping_pong")}}
    return out


def paired_bootstrap(candidate, reference, metric, strata):
    groups = defaultdict(list)
    for run_id in sorted(reference):
        base, other = reference[run_id][metric], candidate[run_id][metric]
        if (base is None) != (other is None):
            raise ValueError("Metric absent in only one arm of a paired contrast")
        if base is not None:
            groups[strata[run_id]].append(other - base)
    ordered = [groups[key] for key in sorted(groups)]
    rng = random.Random(BOOTSTRAP_SEED)
    draws = sorted(statistics.fmean(itertools.chain.from_iterable(rng.choices(row, k=len(row)) for row in ordered))
                   for _ in range(BOOTSTRAPS))
    return {"difference": statistics.fmean(itertools.chain.from_iterable(ordered)),
            "percentile_95": [draws[249], draws[9749]], "paired_runs": sum(map(len, ordered)),
            "replicates": BOOTSTRAPS, "seed": BOOTSTRAP_SEED}


def profile_model(data, width, baseline, values, floor):
    start = time.perf_counter()
    counts, sources = count_rows(data, width)
    fit_s = time.perf_counter() - start
    start = time.perf_counter()
    _, details = boundary_policy((counts, sources), floor, baseline, values)
    solve_s = time.perf_counter() - start
    tracemalloc.start()
    profiled = count_rows(data, width)
    boundary_policy(profiled, floor, baseline, values)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"counting_ms": fit_s * 1000, "solve_ms": solve_s * 1000,
            "peak_python_allocated_bytes_counts_and_solve": peak, **details}


def summarize_policy(rows):
    return {"runs": len(rows), **{key: statistics.fmean(row[key] for row in rows.values())
                                  for key in ("mean_reward", "discounted_return")},
            **{key: sum(row[key] for row in rows.values()) for key in
               ("steps", "local", "different_from_baseline", "outage", "switches", "ping_pong")}}


def study(output, archive, audit, seed, count):
    frozen = load(archive / "policy_selected.json")
    if frozen["parameters"] != asdict(BASELINE):
        raise ValueError("Expected the frozen reference parameters")
    baseline = {tuple(row["state"]): row["action"] for row in frozen["states"] if row["action"]}
    values = {tuple(row["state"]): row["value"] for row in frozen["states"] if row["action"]}
    previous = {spec["seed"] for spec in load(archive / "manifest.json")["runs"]}
    previous.update(spec["seed"] for spec in load(audit / "manifest.json")["independent_runs"])
    specs = list(split_specs(seed, count, previous))
    regimes = {spec.run_id: regime for spec, regime in specs}
    strata = {spec.run_id: (spec.route, regime) for spec, regime in specs}
    output.mkdir(parents=True)
    geometry = read_geometry()
    antennas = geometry[0]
    manifest = {"seed": seed, "python": platform.python_version(), "runs_per_route_workload": count,
                "excluded_prior_seeds": len(previous), "sample_seconds": DT,
                "parameters": {**asdict(BASELINE), "tolerance": TOLERANCE, "max_iterations": MAX_ITERATIONS},
                "support_thresholds": FLOORS, "matched_floor": MATCHED_FLOOR,
                "bootstrap_replicates": BOOTSTRAPS, "bootstrap_seed": BOOTSTRAP_SEED,
                "archive_sha256": {path.stem + ("_validation" if path.parent == audit else ""): digest(path)
                                   for path in (archive / "manifest.json", archive / "policy_selected.json",
                                                archive / "fit_transition_model.json",
                                                audit / "manifest.json")},
                "source_sha256": {name: digest(ROOT / name) for name in
                                  ("scripts/research_mdp_v12.py", "scripts/benchmark_mdp.py",
                                   "scripts/mdp_handover.py", "scripts/validate_mdp_model.py",
                                   "scripts/evaluate_los_nlos.py", "config/zones.json", "config/proxy.json",
                                   "simulation/worlds/map_PBL3.sdf")},
                "runs": [{**asdict(spec), "workload": regime} for spec, regime in specs]}
    save(output / "manifest.json", manifest)

    def make_split(name):
        items = [queue_run(spec, regime, geometry) for spec, regime in specs if spec.split == name]
        return items, survey(items, regimes, antennas, output / f"observations_{name}.csv")

    fit_scenarios, fit = make_split("fit")
    models = {width: count_rows(fit, width) for width in LENGTHS.values()}
    tables = {width: projection_table(model) for width, model in models.items()}
    support, details = {}, {}
    for name, width in LENGTHS.items():
        counts, source_runs = models[width]
        support[name] = {"states": len({state[:width] for trace in fit.values() for state, _ in trace}),
                         "pairs": len(counts), "edges": sum(map(len, counts.values())),
                         "transitions": sum(row.total() for row in counts.values()),
                         "median_samples_per_row": statistics.median(row.total() for row in counts.values()),
                         "median_runs_per_row": statistics.median(map(len, source_runs.values())),
                         "single_run_rows": sum(len(row) == 1 for row in source_runs.values()),
                         "single_sample_rows": sum(row.total() == 1 for row in counts.values())}
        details[name] = [{"state": s, "action": a, "n": row.total(), "runs": sorted(source_runs[s, a]),
                          "successors": [{"state": end, "count": n} for end, n in sorted(row.items())]}
                         for (s, a), row in sorted(counts.items())]
    save(output / "transition_rows.json", details)

    selected_runs, selection = make_split("selection")
    choice, candidates = {}, {}
    for name, width in LENGTHS.items():
        candidates[name] = []
        for floor in FLOORS:
            predictions = summarize_predictions(score_predictions(selection, tables, name, floor))
            policy, solver = boundary_policy(models[width], floor, baseline, values)
            sensitivity = summarize_policy(run_policies(selected_runs, width, policy, baseline, antennas))
            candidates[name].append({"threshold": floor, "prediction": predictions, "policy": sensitivity, "solver": solver})
        # The coarse forecaster is unchanged by the thresholds for finer distributions.
        choice[name] = FLOORS.index(MATCHED_FLOOR) if name == "coarse" else min(
            range(len(FLOORS)), key=lambda i: (candidates[name][i]["prediction"]["brier_run_mean"], i)
        )
    chosen_model = min(LENGTHS, key=lambda name: candidates[name][choice[name]]["prediction"]["brier_run_mean"])
    save(output / "selection.json", {"prediction_winner": chosen_model, "selected_floor_index": choice,
                                    "candidates": candidates})
    policies, diagnostics = {}, {}
    for name, width in LENGTHS.items():
        policies[name], diagnostics[name] = boundary_policy(models[width], FLOORS[choice[name]], baseline, values)
    save(output / "policies.json", {name: [{"state": s, "action": a} for s, a in sorted(policy.items())]
                                    for name, policy in policies.items()})

    evaluation_runs, evaluation = make_split("evaluation")
    predictions = {name: score_predictions(evaluation, tables, name, FLOORS[choice[name]]) for name in LENGTHS}
    frozen_forecasts = compare_frozen_forecast(
        evaluation, tables, chosen_model, FLOORS[choice[chosen_model]],
        distributions(load(archive / "fit_transition_model.json")),
    )
    decisions = {"v11_frozen": run_policies(evaluation_runs, 4, {}, baseline, antennas),
                 "immediate": run_policies(evaluation_runs, 4, {}, {}, antennas)}
    decisions.update({name: run_policies(evaluation_runs, width, policies[name], baseline, antennas)
                      for name, width in LENGTHS.items()})
    shared_decisions = {}
    for name, width in LENGTHS.items():
        if FLOORS[choice[name]] == MATCHED_FLOOR:
            shared_decisions[name] = decisions[name]
        else:
            shared_policy, _ = boundary_policy(models[width], MATCHED_FLOOR, baseline, values)
            shared_decisions[name] = run_policies(evaluation_runs, width, shared_policy, baseline, antennas)
    brier_pairs = {"reduced_minus_coarse": ("reduced", "coarse"), "detailed_minus_coarse": ("detailed", "coarse"),
                   "detailed_minus_reduced": ("detailed", "reduced")}
    policy_pairs = {f"{name}_minus_{ref}": (name, ref) for name in LENGTHS for ref in ("v11_frozen", "immediate")}
    decision_metrics = ("mean_reward", "discounted_return", "switches", "ping_pong")
    save(output / "evaluation_per_run.json", {"prediction": predictions, "forecast_on_frozen_overlap": frozen_forecasts,
                                            "policy": decisions,
                                            "matched_support_policy": shared_decisions})
    save(output / "results.json", {"split_counts": {"fit": len(fit_scenarios), "selection": len(selected_runs),
                                                   "evaluation": len(evaluation_runs)}, "fit_support": support,
                                  "selection_prediction_winner": chosen_model, "solver": diagnostics,
                                  "prediction": {n: summarize_predictions(rows) for n, rows in predictions.items()},
                                  "forecast_on_frozen_overlap": {
                                      "summary": {n: summarize_predictions(rows) for n, rows in frozen_forecasts.items()},
                                      "brier_vs_frozen": {n: paired_bootstrap(rows, frozen_forecasts["v11_frozen"],
                                                                             "brier", strata)
                                                          for n, rows in frozen_forecasts.items() if n != "v11_frozen"},
                                  },
                                  "native_support_audit": native_support_audit(evaluation, tables),
                                  "prediction_paired": {key: paired_bootstrap(predictions[a], predictions[b],
                                                                              "brier", strata)
                                                        for key, (a, b) in brier_pairs.items()},
                                  "policy": {n: summarize_policy(rows) for n, rows in decisions.items()},
                                  "matched_support_policy": {
                                      "floor": MATCHED_FLOOR,
                                      "summary": {n: summarize_policy(rows) for n, rows in shared_decisions.items()},
                                      "reward_vs_coarse": {
                                          n: paired_bootstrap(shared_decisions[n], shared_decisions["coarse"],
                                                              "mean_reward", strata)
                                          for n in ("reduced", "detailed")
                                      },
                                  },
                                  "policy_paired": {key: {k: paired_bootstrap(decisions[a], decisions[b], k, strata)
                                                          for k in decision_metrics}
                                                     for key, (a, b) in policy_pairs.items()}})
    save(output / "aggregation_tv.json", {"reduced_to_coarse": tv_analysis(evaluation, 6, 4),
                                         "detailed_to_coarse": tv_analysis(evaluation, 12, 4),
                                         "detailed_to_reduced": tv_analysis(evaluation, 12, 6)})
    save(output / "profile.json", {"platform": platform.platform(),
                                   "representations": {name: profile_model(fit, width, baseline, values,
                                                                           FLOORS[choice[name]])
                                                       for name, width in LENGTHS.items()}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Create a new output directory")
    parser.add_argument("--archive", type=Path, default=ROOT / "out/mdp_research_20261211")
    parser.add_argument("--validation", type=Path, default=ROOT / "out/mdp_model_validation_20261212")
    parser.add_argument("--seed", type=int, default=2026121202)
    parser.add_argument("--runs-per-cell", type=int, default=50)
    args = parser.parse_args()
    if args.runs_per_cell < 5 or args.runs_per_cell % 5:
        parser.error("--runs-per-cell must be a positive multiple of five")
    try:
        study(args.output, args.archive, args.validation, args.seed, args.runs_per_cell)
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
