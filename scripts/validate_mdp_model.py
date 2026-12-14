"""Analyze the frozen PBL3 v1.1 MDP on saved and independent synthetic runs."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import hashlib
import itertools
import json
import math
from pathlib import Path
import random
import statistics

from benchmark_mdp import (
    BASELINE, CAPACITY, DT, ROUTES, STATES, RunSpec, advance_queue, aggregate,
    immediate_action, log_behavior, make_run, paired_difference, read_geometry,
    reward, rollout, save, state_of,
)
from mdp_handover import GATEWAYS, NONE, feasible, observations, quality_level


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def transitions(runs):
    for run, steps in runs.items():
        for step, (state, action) in steps.items():
            if action and state is not None and step + 1 in steps:
                target, _ = steps[step + 1]
                if target is not None:
                    yield run, step, state, action, target


def empirical_tv(a, b):
    na, nb = sum(a.values()), sum(b.values())
    return 0.5 * math.fsum(abs(a[s] / na - b[s] / nb) for s in a.keys() | b.keys())


def distributions(saved):
    return {(tuple(row["state"]), row["action"]): Counter(
        {tuple(end["state"]): end["count"] for end in row["successors"]}
    ) for row in saved["transitions"]}


def audit_rows(original, intervention_path, model, old_test, independent):
    interventions = observations(intervention_path)
    with intervention_path.open(newline="", encoding="utf-8") as file:
        parents = {r["run_id"]: r["source_run"] for r in csv.DictReader(file)}
    by_parent = defaultdict(lambda: defaultdict(Counter))
    for run, _, s, a, end in itertools.chain(transitions(original), transitions(interventions)):
        by_parent[s, a][parents.get(run, run)][end] += 1
    holdouts = {}
    for label, rows in (("original", old_test), ("independent", independent)):
        histogram = defaultdict(Counter)
        for _, _, s, a, end in transitions(rows):
            histogram[s, a][end] += 1
        holdouts[label] = histogram
    result = []
    for (s, a), counts in sorted(model.items()):
        keys = by_parent[s, a]
        reconstructed = sum(keys.values(), Counter())
        if reconstructed != counts:
            raise ValueError("Saved model counts disagree with the archived observations")
        n = counts.total()
        largest = max(keys.values(), key=Counter.total)
        without = counts - largest
        row = {
            "state": s, "action": a, "n": n, "successors": len(counts), "parent_runs": len(keys),
            "effective_parent_count_concentration": n**2 / sum(cluster.total()**2 for cluster in keys.values()),
            "max_parent_share": largest.total() / n,
            "tv_without_largest_parent": empirical_tv(counts, without) if without else None,
        }
        for label, histogram in holdouts.items():
            observed = histogram.get((s, a), Counter())
            row[label] = {"n": observed.total(),
                           "novel_successor": sum(n for end, n in observed.items() if end not in counts),
                           "tv": empirical_tv(counts, observed) if observed else None}
        result.append(row)

    buckets = {}
    for low, high in ((1, 1), (2, 4), (5, 19), (20, math.inf)):
        subset = [r for r in result if low <= r["n"] <= high]
        buckets[f"{low}-{high}"] = {
            "pairs": len(subset), "fit_transitions": sum(r["n"] for r in subset),
            "independent_transitions": sum(r["independent"]["n"] for r in subset),
            "independent_pairs": sum(r["independent"]["n"] > 0 for r in subset),
            "independent_novel_successors": sum(r["independent"]["novel_successor"] for r in subset),
        }
    common = [r for r in result if min(r["n"], r["independent"]["n"]) >= 30]
    top = sorted(result, key=lambda r: r["n"], reverse=True)
    omitted = [r["tv_without_largest_parent"] for r in result if r["tv_without_largest_parent"] is not None]
    return {
        "summary": {
            "pairs": len(result), "single_parent_rows": sum(r["parent_runs"] == 1 for r in result),
            "fewer_than_five_parent_rows": sum(r["parent_runs"] < 5 for r in result),
            "median_parent_runs": statistics.median(r["parent_runs"] for r in result),
            "median_concentration_effective_parents": statistics.median(r["effective_parent_count_concentration"] for r in result),
            "top_10_transitions": sum(r["n"] for r in top[:10]),
            "largest_rows": top[:3], "rows_without_largest_parent_remaining": len(omitted),
            "tv_without_largest_parent_median": statistics.median(omitted),
            "tv_without_largest_parent_at_least_0_2": sum(x >= .2 for x in omitted),
            "independent_common_ge_30": len(common),
            "common_independent_tv_median": statistics.median(r["independent"]["tv"] for r in common) if common else None,
            "common_independent_tv_max": max((r["independent"]["tv"] for r in common), default=None),
            "buckets": buckets,
            "independent_unknown_pair": sum(v.total() for k, v in holdouts["independent"].items() if k not in model),
            "independent_novel_successor_known_pair": sum(r["independent"]["novel_successor"] for r in result),
        },
        "rows": result,
    }


def geometric_none_triple_proof(antennas):
    centers = [a[:2] for a in antennas]
    a, b, c = (math.dist(p, q) for p, q in itertools.combinations(centers, 2))
    semi = (a + b + c) / 2
    area = math.sqrt(semi * (semi - a) * (semi - b) * (semi - c))
    circumradius = a * b * c / (4 * area)
    nearest_bound = max(circumradius, a / 2, b / 2, c / 2)
    step_bound = 7.5 * DT
    start_shift = math.hypot(1.0, .35)
    min_start_clearance = min(max(math.dist(p[:2], g) - 40 for g in centers)
                              for route in ROUTES.values() for p in (route[0], route[-1]))
    proved = (max(a, b, c)**2 < a*a + b*b + c*c - max(a, b, c)**2
              and 2 * area / max(a, b, c) > 40
              and 40 - nearest_bound > step_bound
              and min_start_clearance > start_shift)
    return {"proved": proved, "nearest_gateway_upper_bound_m": nearest_bound,
            "one_sample_motion_upper_bound_m": step_bound, "start_shift_bound_m": start_shift,
            "min_start_clearance_to_a_missing_gateway_m": min_start_clearance}


def masks_and_bounds(runs):
    """Necessary bounds, conditioned on g and retaining marginal queue intervals."""
    masks = set()
    levels = set()
    queue_bounded = set()
    for run in runs:
        lower = upper = run.initial_queue
        serving_bounds = {NONE: (lower, upper)}
        for sample in run.samples:
            covered = tuple(bool(link[0]) for link in sample.links)
            current_level_min = state_of(sample, (CAPACITY,) * 3, NONE)[1:]
            current_level_max = state_of(sample, (0,) * 3, NONE)[1:]
            unbounded_choices = [range(lo, hi + 1) for lo, hi in zip(current_level_min, current_level_max)]
            for serving, (lo, hi) in serving_bounds.items():
                masks.add((serving, covered))
                levels.update((serving, *k) for k in itertools.product(*unbounded_choices))
                lmin = state_of(sample, hi, serving)[1:]
                lmax = state_of(sample, lo, serving)[1:]
                queue_bounded.update((serving, *k) for k in itertools.product(
                    *(range(l, h + 1) for l, h in zip(lmin, lmax))
                ))
            available = tuple(g for g, flag in zip(GATEWAYS, covered) if flag) or (NONE,)
            serving_bounds = {action: (advance_queue(lower, sample, action), advance_queue(upper, sample, action))
                              for action in available}
            lower = tuple(map(min, zip(*(bounds[0] for bounds in serving_bounds.values()))))
            upper = tuple(map(max, zip(*(bounds[1] for bounds in serving_bounds.values()))))
    return masks, levels, queue_bounded


def categorize_states(saved, all_runs, ants, observed_old, observed_new, policy_states):
    fit = {tuple(row["state"]) for row in saved["states"] if row["status"] != "unseen_state"}
    masks, levels, queue_bounded = masks_and_bounds(all_runs)
    proof = geometric_none_triple_proof(ants)
    classified = []
    for state in STATES:
        if state in fit:
            continue
        if state in observed_old or state in observed_new or state in policy_states:
            kind = "observed_outside_fit"
        elif proof["proved"] and state[0] == NONE and all(state[1:]):
            kind = "structural_none_triple"
        elif (state[0], tuple(bool(k) for k in state[1:])) not in masks:
            kind = "excluded_by_sampled_coverage_and_lifecycle"
        elif state not in levels:
            kind = "excluded_by_sampled_score_even_with_any_queue"
        elif state not in queue_bounded:
            kind = "excluded_by_sampled_marginal_queue_bounds"
        else:
            kind = "unseen_within_outer_bound"
        classified.append({"state": state, "class": kind, "original_holdout": state in observed_old,
                           "independent_behavior": state in observed_new, "policy_rollouts": state in policy_states})
    actual = fit | observed_old | observed_new | policy_states
    if not actual <= queue_bounded:
        raise ValueError("An observed state falls outside a necessary reachability bound")
    if proof["proved"] and any(s[0] == NONE and all(s[1:]) for s in actual):
        raise ValueError("Observed states contradict the NONE/triple proof")
    return {"none_triple_proof": proof, "runs_in_sampled_bounds": len(all_runs),
            "counts": dict(Counter(row["class"] for row in classified)),
            "states": classified}


def continuous_score(link, q):
    _, rssi, rt, _, _ = link
    return (min(1, max(0, (rssi + 90) / 50)) + min(1, rt / 10) + 1 - q / CAPACITY) / 3


def quantization(runs, observations_by_run):
    errors, differences, penalties = [], [], []
    multistep = different = pair_total = 0
    for run in runs:
        for step, (state, _, queues) in enumerate(observations_by_run[run.spec.run_id]):
            scores = {}
            for index, (g, k) in enumerate(zip(GATEWAYS, state[1:])):
                if k:
                    score = continuous_score(run.samples[step].links[index], queues[index])
                    scores[g] = score
                    errors.append(abs(score - (2*k - 1)/6))
            if len(scores) < 2:
                continue
            multistep += 1
            for a, b in itertools.combinations(scores, 2):
                pair_total += 1
                ka, kb = (state[1 + GATEWAYS.index(g)] for g in (a, b))
                if ka == kb:
                    differences.append(abs(scores[a] - scores[b]))
            adjusted = {g: score - BASELINE.lambda_ho * (state[0] in GATEWAYS and state[0] != g)
                        for g, score in scores.items()}
            continuous_choice = max(adjusted, key=lambda g: (adjusted[g], g == state[0]))
            discrete_choice = immediate_action(state)
            different += continuous_choice != discrete_choice
            if continuous_choice != discrete_choice:
                penalties.append(adjusted[continuous_choice] - adjusted[discrete_choice])
    return {
        "available_link_samples": len(errors), "mean_absolute_error": statistics.fmean(errors),
        "rmse": math.sqrt(statistics.fmean(e*e for e in errors)), "maximum_error": max(errors),
        "multi_gateway_steps": multistep, "coavailable_pairs": pair_total, "same_bin_pairs": len(differences),
        "same_bin_with_score_gap_ge_0_1": sum(x >= .1 for x in differences),
        "same_bin_score_gap_mean": statistics.fmean(differences),
        "same_bin_score_gap_maximum": max(differences),
        "greedy_disagrees_using_continuous_scores": different,
        "mean_continuous_score_gap_when_disagrees": statistics.fmean(penalties) if penalties else None,
    }


def behavior_queues(path):
    runs = defaultdict(list)
    parsed = observations(path)
    with path.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            run_id, step = row["run_id"], int(row["step"])
            s, a = parsed[run_id][step]
            if step != len(runs[run_id]):
                raise ValueError("Behavior trace must be ordered and contiguous")
            if step + 1 in parsed[run_id]:
                runs[run_id].append((s, a, tuple(int(row[f"{g}_q"]) for g in GATEWAYS)))
    return runs


def probability_score(counts, target):
    n = counts.total()
    return math.fsum((m / n)**2 for m in counts.values()) - 2 * counts[target] / n + 1


def empirical_markov(fit_rows, test_rows, run_lookup, antennas):
    def groups(rows):
        table = defaultdict(lambda: defaultdict(Counter))
        for run, step, state, action, end in transitions(rows):
            if action == NONE:
                continue
            instance = run_lookup[run]
            sample = instance.samples[step]
            ant = antennas[GATEWAYS.index(action)]
            radial = sum((p - q) * v for p, q, v in zip(sample.point[:2], ant, sample.velocity[:2]))
            previous = rows[run].get(step - 1)
            if previous is not None:
                prev_state = previous[0]
                changed = prev_state[1:] != state[1:]
                table["recent_level_change", instance.spec.route, state, action, changed][run][end] += 1
            if radial:
                table["radial_direction", instance.spec.route, state, action, radial > 0][run][end] += 1
        return table

    fit, test = groups(fit_rows), groups(test_rows)
    eligible = []
    differences = defaultdict(lambda: defaultdict(list))
    for key in sorted(fit):
        factor, route, state, action, positive = key
        counterpart = (*key[:-1], False)
        if not positive or not all(k in table for table in (fit, test) for k in (key, counterpart)):
            continue
        partition = [table[k] for table in (fit, test) for k in (key, counterpart)]
        counts = [sum(x.values(), Counter()) for x in partition]
        if min(x.total() for x in counts) < 30 or min(map(len, partition)) < 5:
            continue
        pooled = counts[0] + counts[1]
        for chosen, by_run in zip(counts[:2], partition[2:]):
            for run, successors in by_run.items():
                for end, n in successors.items():
                    delta = probability_score(chosen, end) - probability_score(pooled, end)
                    differences[factor][run].extend([delta] * n)
        eligible.append({
            "factor": factor, "route": route, "state": state, "action": action,
            "fit_counts": [x.total() for x in counts[:2]], "independent_counts": [x.total() for x in counts[2:]],
            "fit_runs": list(map(len, partition[:2])), "independent_runs": list(map(len, partition[2:])),
            "independent_tv_within_route": empirical_tv(*counts[2:]),
        })
    summary = {}
    for factor in ("radial_direction", "recent_level_change"):
        per_run = differences[factor]
        points = [{"run_id": run, "route": run_lookup[run].spec.route,
                   "reference_reward_mean": statistics.fmean(vals)} for run, vals in sorted(per_run.items())]
        reference = [{**p, "reference_reward_mean": 0} for p in points]
        summary[factor] = {"eligible_cells": sum(row["factor"] == factor for row in eligible),
                           "scored_runs": len(points), "scored_transitions": sum(map(len, per_run.values())),
                           "conditional_minus_pooled_brier": paired_difference(points, reference) if points else None}
    return {"summary": summary, "cells": eligible}


def q_values(model, values, s):
    return {a: reward(s, a, BASELINE.lambda_ho, BASELINE.lambda_loss) + BASELINE.gamma *
            math.fsum(n*values[end]/model[s, a].total() for end, n in model[s, a].items())
            for a in feasible(s)}


def trace_policy(runs, policy, model, values):
    summary, traces, events = [], {}, []
    for run in runs:
        serving, queues = NONE, run.initial_queue
        rewards, trace = [], []
        switches = outage = ping = fallback_count = 0
        previous = None
        for step, sample in enumerate(run.samples[:-1]):
            s = state_of(sample, queues, serving)
            greedy = immediate_action(s)
            action = greedy if policy is None else policy.get(s, greedy)
            fallback = policy is not None and s not in policy
            score = reward(s, action, BASELINE.lambda_ho, BASELINE.lambda_loss)
            rewards.append(score)
            trace.append((s, action, queues))
            outage += action == NONE
            fallback_count += fallback
            if action != serving:
                if action != NONE and serving != NONE:
                    switches += 1
                    stay_available = serving in feasible(s)
                    q = q_values(model, values, s) if policy is not None and not fallback else {}
                    move = {"step": step, "state": s, "action": action, "q_frames": queues,
                            "candidate_raw_saw": {g: continuous_score(link, load) for g, link, load in
                                                  zip(GATEWAYS, sample.links, queues) if link[0]},
                            "same_state_immediate_action": greedy, "fallback": fallback,
                            "stay_available": stay_available, "Q_mdp": q,
                            "fit_count_action": model.get((s, action), Counter()).total(),
                            "fit_count_stay": model.get((s, serving), Counter()).total(),
                            "immediate_reward_minus_stay": score - reward(
                                s, serving, BASELINE.lambda_ho, BASELINE.lambda_loss) if stay_available else None}
                    if previous and previous["state"][0] == action and previous["action"] == serving:
                        interval = (step - previous["step"]) * DT
                        if interval <= 5:
                            ping += 1
                            events.append({"run_id": run.spec.run_id, "route": run.spec.route, "interval_s": interval,
                                           "initiating_switch": previous, "return_switch": move})
                    previous = move
                else:
                    previous = None
            queues = advance_queue(queues, sample, action)
            serving = action
        traces[run.spec.run_id] = trace
        weights = [BASELINE.gamma**i for i in range(len(rewards))]
        discounted = math.fsum(r*w for r, w in zip(rewards, weights))
        summary.append({"run_id": run.spec.run_id, "route": run.spec.route, "steps": len(rewards),
                        "reference_reward_mean": statistics.fmean(rewards), "discounted_sum": discounted,
                        "discounted_normalized": discounted / math.fsum(weights),
                        "outage": outage, "switches": switches, "ping_pong": ping, "fallback": fallback_count})
    return summary, traces, events


def paired_metric(a, b, col):
    return paired_difference(*[
        [{**row, "reference_reward_mean": row[col]} for row in collection] for collection in (a, b)
    ])


def compare(runs, policy, model, values):
    mdp, mdp_steps, mdp_events = trace_policy(runs, policy, model, values)
    greedy, greedy_steps, greedy_events = trace_policy(runs, None, model, values)
    if aggregate(mdp) != aggregate(rollout(runs, policy)) or aggregate(greedy) != aggregate(rollout(runs)):
        raise ValueError("Traced rollout differs from benchmark rollout")
    metrics = ("reference_reward_mean", "discounted_sum", "discounted_normalized", "switches", "ping_pong")
    summary = {
        "mdp": {**aggregate(mdp), **{key: statistics.fmean(r[key] for r in mdp) for key in metrics[1:3]}},
        "immediate": {**aggregate(greedy), **{key: statistics.fmean(r[key] for r in greedy) for key in metrics[1:3]}},
        "paired_mdp_minus_immediate": {key: paired_metric(mdp, greedy, key) for key in metrics},
        "undiscounted_gain_before_switch_cost_delta": statistics.fmean(
            a["reference_reward_mean"] - b["reference_reward_mean"]
            + BASELINE.lambda_ho * (a["switches"] - b["switches"]) / a["steps"]
            for a, b in zip(mdp, greedy)
        ),
    }
    return summary, (mdp, greedy), (mdp_steps, greedy_steps), (mdp_events, greedy_events)


def queue_aliases(runs, mdp, greedy, behavior):
    count = 0
    unique_steps = set()
    witnesses = []
    for run in runs:
        run_id = run.spec.run_id
        for step, cases in enumerate(zip(mdp[run_id], greedy[run_id], behavior[run_id])):
            sample, successor = run.samples[step:step+2]
            for left, right in itertools.combinations(zip(("mdp", "immediate", "behavior"), cases), 2):
                policy_a, (s, _, q_a) = left
                policy_b, (t, _, q_b) = right
                if s != t or q_a == q_b:
                    continue
                for action in feasible(s):
                    next_a, next_b = (advance_queue(q, sample, action) for q in (q_a, q_b))
                    end_a, end_b = (state_of(successor, q, action) for q in (next_a, next_b))
                    if end_a == end_b:
                        continue
                    count += 1
                    unique_steps.add((run_id, step, action))
                    if len(witnesses) < 12:
                        witnesses.append({"run_id": run_id, "step": step, "state": s, "action": action,
                                          "histories": [policy_a, policy_b], "queues": [q_a, q_b],
                                          "net_arrivals": sample.net_arrivals,
                                          "next_queues": [next_a, next_b], "next_states": [end_a, end_b]})
    return {"pairwise_witness_count_may_overlap": count, "unique_run_step_actions": len(unique_steps),
            "examples": witnesses}


def discounted_from_snapshot(run, step, queues, serving, action, policy):
    """Evaluate an explicitly chosen first action followed by the same frozen policy."""
    rewards = []
    for offset, sample in enumerate(run.samples[step:-1]):
        state = state_of(sample, queues, serving)
        if offset:
            action = policy.get(state, immediate_action(state))
        if action not in feasible(state):
            raise ValueError("Invalid action in snapshot replay")
        rewards.append(reward(state, action, BASELINE.lambda_ho, BASELINE.lambda_loss))
        queues = advance_queue(queues, sample, action)
        serving = action
    return math.fsum(BASELINE.gamma**k * reward_value for k, reward_value in enumerate(rewards))


def ping_pong_counterfactual(runs, events, policy, model):
    by_run = {run.spec.run_id: run for run in runs}
    for event in events:
        run = by_run[event["run_id"]]
        for direction in ("initiating_switch", "return_switch"):
            move = event[direction]
            s, action, t = move["state"], move["action"], move["step"]
            target = state_of(run.samples[t + 1], advance_queue(move["q_frames"], run.samples[t], action), action)
            move["observed_successor"] = target
            move["successor_seen_during_fit"] = target in model.get((s, action), {})
            if move["stay_available"]:
                args = (run, t, move["q_frames"], s[0])
                switched = discounted_from_snapshot(*args, action, policy)
                retained = discounted_from_snapshot(*args, s[0], policy)
                move["realized_discounted_switch_minus_stay"] = switched - retained


def independent_specs(parent, seed, per_route):
    rng = random.Random(seed)
    used = {spec.seed for spec in parent}
    for family in ROUTES:
        for i in range(per_route):
            candidate = rng.randrange(1, 2**31)
            while candidate in used:
                candidate = rng.randrange(1, 2**31)
            used.add(candidate)
            yield RunSpec(f"validation-{family}-{i:03d}", "independent", family, candidate)


def validate(archive, output, seed, per_route):
    parent = [RunSpec(**spec) for spec in load(archive / "manifest.json")["runs"]]
    policy_data = load(archive / "policy_selected.json")
    if policy_data["parameters"] != asdict(BASELINE):
        raise ValueError("Expected the frozen baseline policy")
    policy = {tuple(row["state"]): row["action"] for row in policy_data["states"] if row["action"]}
    values = {tuple(row["state"]): row["value"] for row in policy_data["states"] if row["action"]}
    model_data = load(archive / "fit_transition_model.json")
    model = distributions(model_data)
    expected = load(archive / "manifest.json")["sha256"]
    for name, sha in expected.items():
        if digest(Path(__file__).resolve().parents[1] / name) != sha:
            raise ValueError(f"Benchmark source differs from archived SHA-256: {name}")
    output.mkdir(parents=True)
    geometry = read_geometry()
    parent_runs = [make_run(spec, geometry) for spec in parent]
    old_test = [r for r in parent_runs if r.spec.split == "evaluation"]
    new_specs = list(independent_specs(parent, seed, per_route))
    fresh = [make_run(spec, geometry) for spec in new_specs]
    new_path = output / "independent_behavior.csv"
    new_behavior = log_behavior(fresh, new_path)
    fit_behavior = observations(archive / "observations_fit.csv")
    old_path = archive / "observations_evaluation.csv"
    old_behavior = observations(old_path)
    old_stats, old_rows, old_steps, old_events = compare(old_test, policy, model, values)
    new_stats, new_rows, new_steps, new_events = compare(fresh, policy, model, values)
    original = load(archive / "evaluation_per_run.json")
    names = ("baseline_mdp", "immediate_reference")
    for name, rows in zip(names, old_rows):
        if original[name] != [{k: v for k, v in row.items() if not k.startswith("discounted")} for row in rows]:
            raise ValueError(f"Regenerated original evaluation differs from {name}")
    save(output / "paired_results.json", {"original": old_stats, "independent": new_stats,
                                          "original_runs": dict(zip(names, old_rows)),
                                          "independent_runs": dict(zip(names, new_rows))})
    save(output / "pair_statistics.json", audit_rows(
        fit_behavior, archive / "observations_fit_interventions.csv", model, old_behavior, new_behavior
    ))
    selection = observations(archive / "observations_selection.csv")
    old_states = {s for runs in (old_behavior, selection) for steps in runs.values() for s, _ in steps.values()}
    new_states = {s for steps in new_behavior.values() for s, _ in steps.values()}
    policy_states = {s for collection in (*old_steps, *new_steps) for trace in collection.values() for s, _, _ in trace}
    save(output / "unseen_states.json", categorize_states(
        model_data, [*parent_runs, *fresh], geometry[0], old_states, new_states, policy_states
    ))
    queues = behavior_queues(new_path)
    save(output / "quantization.json", quantization(fresh, queues))
    save(output / "markov.json", {
        "exact_queue_aliases": queue_aliases(fresh, *new_steps, queues),
        "held_out_predictive_diagnostics": empirical_markov(
            fit_behavior, new_behavior, {r.spec.run_id: r for r in (*parent_runs, *fresh)}, geometry[0]
        ),
    })
    ping_pong_counterfactual(old_test, old_events[0], policy, model)
    ping_pong_counterfactual(fresh, new_events[0], policy, model)
    save(output / "ping_pong.json", {"original": dict(zip(names, old_events)),
                                    "independent": dict(zip(names, new_events))})
    inputs = ["manifest.json", "fit_transition_model.json", "policy_selected.json", "evaluation_per_run.json",
              "observations_fit.csv", "observations_fit_interventions.csv", "observations_evaluation.csv",
              "observations_selection.csv"]
    save(output / "manifest.json", {"seed": seed, "independent_runs": [asdict(spec) for spec in new_specs],
                                    "inputs_sha256": {file: digest(archive / file) for file in inputs},
                                    "script_sha256": digest(Path(__file__)), "benchmark_inputs_sha256": expected})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path, help="Create a new directory for the validation results")
    parser.add_argument("--seed", type=int, default=20261212)
    parser.add_argument("--runs-per-family", type=int, default=40)
    args = parser.parse_args()
    if args.runs_per_family < 1:
        parser.error("--runs-per-family must be positive")
    try:
        validate(args.archive, args.output, args.seed, args.runs_per_family)
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
