"""Estimate and solve the v1.1 offline handover MDP from labeled observations."""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
import itertools
import json
import math
from pathlib import Path

GATEWAYS = ("A", "B", "C")
NONE = "NONE"
ALL_ACTIONS = (*GATEWAYS, NONE)


def quality_level(in_range, rssi=None, residence=None, queued=None, capacity=None):
    if in_range is False:
        return 0
    if in_range is not True or None in (rssi, residence, queued, capacity):
        return None
    if not math.isfinite(rssi) or not math.isfinite(residence) or residence < 0 or not 0 <= queued <= capacity or capacity == 0:
        raise ValueError("Invalid v1.1 input metric")
    signal = min(1, max(0, (rssi + 90) / 50))
    time = min(1, residence / 10)
    load = 1 - queued / capacity
    score = (signal + time + load) / 3
    return 1 + min(2, math.floor(3 * score))


def feasible(state):
    available = tuple(gateway for gateway, level in zip(GATEWAYS, state[1:]) if level > 0)
    return available or (NONE,)


def reward(state, action, handover_cost, loss_cost):
    if action == NONE:
        return -loss_cost
    level = state[1 + GATEWAYS.index(action)]
    cost = handover_cost if state[0] in GATEWAYS and state[0] != action else 0
    return (2 * level - 1) / 6 - cost


def optional(row, key, convert):
    value = row.get(key, "")
    return convert(value) if value else None


def row_level(row, gateway):
    code = row.get(f"{gateway}_in_range", "")
    if code not in ("", "0", "1"):
        raise ValueError(f"Invalid {gateway}_in_range")
    return quality_level(
        {"": None, "0": False, "1": True}[code],
        optional(row, f"{gateway}_rssi_dbm", float),
        optional(row, f"{gateway}_rt_est_s", float),
        optional(row, f"{gateway}_q", int),
        optional(row, f"{gateway}_Q", int),
    )


def observations(source):
    runs = defaultdict(dict)
    with source.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or not {"run_id", "step", "serving", "action"} <= set(reader.fieldnames):
            raise ValueError("Expected run_id, step, serving and action columns")
        discrete = {f"k_{g}" for g in GATEWAYS}
        raw = {f"{g}_{field}" for g in GATEWAYS for field in ("in_range", "rssi_dbm", "rt_est_s", "q", "Q")}
        fields = set(reader.fieldnames)
        if not (discrete <= fields or raw <= fields):
            raise ValueError("Expected k_A/k_B/k_C or all raw metrics of A/B/C")
        for line, row in enumerate(reader, 2):
            try:
                if any(value is None for value in row.values()) or None in row:
                    raise ValueError("Incorrect number of columns")
                run, step = row["run_id"], int(row["step"])
                if not run or step < 0 or step in runs[run]:
                    raise ValueError("Invalid or duplicate run_id/step")
                serving = row["serving"]
                action = row["action"]
                if serving not in (*ALL_ACTIONS, "") or action not in (*ALL_ACTIONS, ""):
                    raise ValueError("Unknown serving gateway or action")
                if discrete <= fields:
                    levels = tuple(optional(row, f"k_{g}", int) for g in GATEWAYS)
                    if any(level is not None and level not in range(4) for level in levels):
                        raise ValueError("Expected discrete level 0, 1, 2, 3 or blank")
                else:
                    levels = tuple(row_level(row, g) for g in GATEWAYS)
                state = (serving, *levels) if serving and None not in levels else None
                if state and action and action not in feasible(state):
                    raise ValueError("Action is unavailable in the observed state")
                runs[run][step] = (state, action)
            except ValueError as error:
                raise ValueError(f"CSV line {line}: {error}") from error
    return runs


def prepare(args):
    """Join Central's accepted samples and explicit action labels into observations."""
    if args.max_load_age_ms < 0:
        raise ValueError("max-load-age-ms must be nonnegative")
    load_samples = defaultdict(list)
    with args.loads.open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            key = (row["gateway_id"], row["session_id"])
            load_samples[key].append((int(row["received_unix_ms"]), int(row["unix_time_ms"]),
                                      int(row["command_queued"]), int(row["command_capacity"])))
    for samples in load_samples.values():
        samples.sort()

    groups = defaultdict(dict)
    with args.links.open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            gateway = row["gateway_id"]
            if gateway not in GATEWAYS:
                raise ValueError("The v1.1 offline MDP expects the A/B/C experiment")
            key = (int(row["source_epoch"]), int(row["sysid"]), int(row["sample_seq"]))
            if gateway in groups[key]:
                raise ValueError("Duplicate Gateway report in one Proxy sample")
            groups[key][gateway] = row

    labels = {}
    if args.actions:
        with args.actions.open(newline="", encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                key = (int(row["source_epoch"]), int(row["sysid"]), int(row["sample_seq"]))
                if key not in groups or key in labels or row["action"] not in ALL_ACTIONS:
                    raise ValueError("Action label must be unique and refer to a recorded sample")
                labels[key] = row["action"]

    with args.output.open("x", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("run_id", "step", "serving", "k_A", "k_B", "k_C", "action"))
        for (epoch, sysid, seq), reports in sorted(groups.items()):
            active = {row["active_gateway"] for row in reports.values()}
            serving = active.pop() if len(active) == 1 else ""
            decision_ms = max(int(row["received_unix_ms"]) for row in reports.values())
            levels = []
            for gateway in GATEWAYS:
                link = reports.get(gateway)
                if not link or link["position_status_code"] != "1" or link["in_range"] == "":
                    levels.append(None)
                    continue
                samples = load_samples[gateway, link["gateway_session_id"]]
                offset = bisect_right(samples, decision_ms, key=lambda sample: sample[0])
                load = samples[offset - 1] if offset else None
                if load and not 0 <= decision_ms - load[1] <= args.max_load_age_ms:
                    load = None
                levels.append(quality_level(
                    link["in_range"] == "1", optional(link, "rssi_dbm", float),
                    optional(link, "rt_est_s", float), load[2] if load else None, load[3] if load else None,
                ))
            writer.writerow((f"{epoch}:{sysid}", seq, serving, *levels, labels.get((epoch, sysid, seq), "")))


def estimate_counts(runs):
    counts = defaultdict(Counter)
    skipped = Counter()
    for steps in runs.values():
        for step, (state, action) in steps.items():
            next_state, _ = steps.get(step + 1, (None, ""))
            if step + 1 not in steps:
                skipped["gap_or_end"] += 1
            elif state is None or next_state is None:
                skipped["missing_state"] += 1
            elif not action:
                skipped["missing_action"] += 1
            else:
                counts[state, action][next_state] += 1
    return counts, skipped


def solvable_states(counts):
    # A state is solvable only if every feasible action has an observed
    # distribution and every successor is also in the solvable set.
    states = set(itertools.product(ALL_ACTIONS, range(4), range(4), range(4)))
    closed = {state for state in states if all(counts.get((state, a)) for a in feasible(state))}
    incomplete = states - closed
    while True:
        retained = {
            state for state in closed
            if all(next_state in closed for a in feasible(state) for next_state in counts[state, a])
        }
        if retained == closed:
            break
        closed = retained
    return closed, incomplete


def solve(counts, gamma, handover_cost, loss_cost):
    policy, values, incomplete, _ = solve_with_diagnostics(counts, gamma, handover_cost, loss_cost)
    return policy, values, incomplete


def solve_with_diagnostics(counts, gamma, handover_cost, loss_cost, *, tolerance=1e-10, max_iterations=100_000):
    if not (0 <= gamma < 1) or not all(math.isfinite(x) and x >= 0 for x in (handover_cost, loss_cost)):
        raise ValueError("Require 0 <= gamma < 1 and finite nonnegative costs")
    if not math.isfinite(tolerance) or tolerance <= 0 or max_iterations < 1:
        raise ValueError("Require a finite positive tolerance and a positive iteration limit")
    closed, incomplete = solvable_states(counts)
    actions = {state: feasible(state) for state in sorted(closed)}
    distributions = {}
    for state, feasible_actions in actions.items():
        for action in feasible_actions:
            outcomes = counts[state, action]
            total = sum(outcomes.values())
            distributions[state, action] = [(target, count / total) for target, count in sorted(outcomes.items())]
    values = dict.fromkeys(sorted(closed), 0.0)

    def action_value(state, action, previous):
        future = math.fsum(weight * previous[target] for target, weight in distributions[state, action])
        return reward(state, action, handover_cost, loss_cost) + gamma * future

    iterations = 0
    delta = residual = None
    if values:
        for iterations in range(1, max_iterations + 1):
            updated = {state: max(action_value(state, action, values) for action in feasible(state))
                       for state in values}
            delta = max(abs(updated[state] - values[state]) for state in values)
            values = updated
            if delta <= tolerance:
                break
        else:
            raise ValueError(f"Value iteration did not converge in {max_iterations} iterations (delta={delta:.6g})")
        residual = max(
            abs(max(action_value(state, action, values) for action in choices) - values[state])
            for state, choices in actions.items()
        )
    policy = {
        state: max(feasible(state), key=lambda action: (action_value(state, action, values), action == state[0]))
        for state in values
    }
    diagnostics = {
        "status": "converged" if values else "no_closed_states",
        "iterations": iterations,
        "iterate_delta_inf": delta,
        "bellman_residual_inf": residual,
        "value_error_bound_inf": residual / (1 - gamma) if residual is not None else None,
        "convergence_tolerance": tolerance,
        "max_iterations": max_iterations,
    }
    return policy, values, incomplete, diagnostics


def audit(args):
    runs = observations(args.observations)
    rows = [row for steps in runs.values() for row in steps.values()]
    counts, skipped = estimate_counts(runs)
    closed, incomplete = solvable_states(counts)
    states = {state for state, _ in rows if state is not None}
    result = {
        "runs": len(runs),
        "rows": len(rows),
        "rows_missing_state": sum(state is None for state, _ in rows),
        "rows_missing_action": sum(not action for _, action in rows),
        "rows_with_state_and_action": sum(state is not None and bool(action) for state, action in rows),
        "states_observed": len(states),
        "transitions_used": sum(sum(outcomes.values()) for outcomes in counts.values()),
        "transitions_skipped_by_first_reason": dict(skipped),
        "observed_state_action_pairs": len(counts),
        "unobserved_actions_in_observed_states": sum(
            (state, action) not in counts for state in states for action in feasible(state)
        ),
        "states_with_all_actions_observed": 256 - len(incomplete),
        "states_in_closed_observed_set": len(closed),
        "observations_per_state_action": [
            {"state": state, "action": action, "count": sum(outcomes.values()),
             "distinct_successors": len(outcomes)}
            for (state, action), outcomes in sorted(counts.items())
        ],
    }
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print(f"Observed transitions: {result['transitions_used']}; closed states: {len(closed)}/256")


def train(args):
    if not (0 <= args.gamma < 1) or not all(
        math.isfinite(x) and x >= 0 for x in (args.lambda_ho, args.lambda_loss)
    ):
        raise ValueError("Require 0 <= gamma < 1 and finite nonnegative costs")
    counts, skipped = estimate_counts(observations(args.observations))
    policy, values, incomplete, diagnostics = solve_with_diagnostics(
        counts, args.gamma, args.lambda_ho, args.lambda_loss,
        tolerance=args.convergence_tolerance, max_iterations=args.max_iterations,
    )
    rows = []
    for state in itertools.product(ALL_ACTIONS, range(4), range(4), range(4)):
        if state in policy:
            status = "solved"
        elif state in incomplete:
            status = "unobserved_action"
        else:
            status = "unresolved_successor"
        rows.append({"state": state, "status": status, "action": policy.get(state), "value": values.get(state)})
    output = {
        "model": "PBL3 v1.1",
        "parameters": {"gamma": args.gamma, "lambda_ho": args.lambda_ho, "lambda_loss": args.lambda_loss},
        "solved_states": len(policy),
        "used_transitions": sum(sum(row.values()) for row in counts.values()),
        "skipped": dict(skipped),
        "solver": diagnostics,
        "transitions": [
            {"state": state, "action": action, "next": target, "count": count,
             "probability": count / sum(outcomes.values())}
            for (state, action), outcomes in sorted(counts.items()) for target, count in sorted(outcomes.items())
        ],
        "policy": rows,
    }
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(output, file, indent=2, allow_nan=False)
        file.write("\n")
    print(f"Observed transitions: {output['used_transitions']}, states with a decision: {len(policy)}/256")


def query(args):
    model = json.loads(args.policy.read_text(encoding="utf-8"))
    requested = [args.serving, *args.levels]
    row = next((item for item in model["policy"] if item["state"] == requested), None)
    if row is None:
        raise ValueError("State missing from policy file")
    print(json.dumps(row, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    auditing = commands.add_parser("audit", help="Describe support before choosing solver parameters")
    auditing.add_argument("observations", type=Path)
    auditing.add_argument("output", type=Path)
    auditing.set_defaults(run=audit)
    preparation = commands.add_parser("prepare")
    preparation.add_argument("links", type=Path)
    preparation.add_argument("loads", type=Path)
    preparation.add_argument("output", type=Path)
    preparation.add_argument("--actions", type=Path)
    preparation.add_argument("--max-load-age-ms", type=int, required=True)
    preparation.set_defaults(run=prepare)
    training = commands.add_parser("train")
    training.add_argument("observations", type=Path)
    training.add_argument("output", type=Path)
    training.add_argument("--gamma", type=float, required=True)
    training.add_argument("--lambda-ho", type=float, required=True)
    training.add_argument("--lambda-loss", type=float, required=True)
    training.add_argument("--convergence-tolerance", type=float, default=1e-10)
    training.add_argument("--max-iterations", type=int, default=100_000)
    training.set_defaults(run=train)
    lookup = commands.add_parser("query")
    lookup.add_argument("policy", type=Path)
    lookup.add_argument("--serving", choices=ALL_ACTIONS, required=True)
    lookup.add_argument("--levels", type=int, choices=range(4), nargs=3, required=True)
    lookup.set_defaults(run=query)
    args = parser.parse_args()
    try:
        args.run(args)
    except (KeyError, ValueError, OSError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
