"""Audited finite-table MDP primitives for offline research."""
from collections import defaultdict
from math import fsum, isfinite

TERMINAL = None


def value_iteration(rows, gamma, *, tolerance=1e-10, max_iterations=10_000, preference=None):
    """Solve sparse rows (reward, [(next_state, probability), ...]); None is absorbing with V=0."""
    if not 0 <= gamma < 1 or not isfinite(tolerance) or tolerance <= 0 or max_iterations < 1:
        raise ValueError("Invalid solver parameters")
    if TERMINAL in rows or not rows:
        raise ValueError("Explicit terminal rows and empty models are invalid")
    for choices in rows.values():
        if not choices:
            raise ValueError("Each modeled state needs an action")
        for gain, transitions in choices.values():
            if (not isfinite(gain) or
                any((target is not TERMINAL and target not in rows) or not isfinite(p) or p <= 0
                    for target, p in transitions) or
                abs(fsum(p for _, p in transitions) - 1) > 1e-12):
                raise ValueError("Reward or transition distribution is invalid")

    def q_value(row, previous):
        gain, transitions = row
        return gain + gamma * fsum(p * previous[target] for target, p in transitions)

    previous = dict.fromkeys(rows, 0.0)
    previous[TERMINAL] = 0.0
    for iteration in range(1, max_iterations + 1):
        updated = {s: max(q_value(row, previous) for row in choices.values()) for s, choices in rows.items()}
        updated[TERMINAL] = 0.0
        delta = max(abs(updated[s] - previous[s]) for s in rows)
        previous = updated
        if delta <= tolerance:
            break
    else:
        raise ValueError("Value iteration did not converge")
    q = {s: {a: q_value(row, previous) for a, row in choices.items()} for s, choices in rows.items()}
    policy = {s: max(scores, key=lambda a: (scores[a], preference is not None and a == preference(s)))
              for s, scores in q.items()}
    residual = max(abs(q[s][a] - previous[s]) for s, a in policy.items())
    del previous[TERMINAL]
    return policy, previous, {"iterations": iteration, "residual": residual,
                              "value_error_bound": residual / (1-gamma)}


def supported_kernel(counts, sources, baseline, reward, *, minimum_samples, minimum_runs):
    """Find the greatest modeled domain closed under an observed baseline and admitted actions."""
    rows = defaultdict(dict)
    for (state, action), counts_row in sorted(counts.items()):
        total = counts_row.total()
        if total >= minimum_samples and len(sources[state, action]) >= minimum_runs:
            rows[state][action] = (reward(state, action),
                                   tuple((target, n/total) for target, n in counts_row.items()))
    before = sum(map(len, rows.values()))
    domain = {state: choices for state, choices in rows.items() if baseline(state) in choices}
    initial = len(domain)
    while True:
        supported = {state: {a: row for a, row in choices.items()
                             if all(t is TERMINAL or t in domain for t, _ in row[1])}
                     for state, choices in domain.items()}
        retained = {state: choices for state, choices in supported.items() if baseline(state) in choices}
        if retained == domain:
            break
        domain = retained
    return domain, {"rows_above_floor":before,"states_with_supported_baseline":initial,
                    "closed_states":len(domain),"rows_in_domain":sum(map(len, domain.values())),
                    "states_with_alternative":sum(len(choices)>1 for choices in domain.values())}


def finite_policy(counts, sources, baseline, reward, *, minimum_samples, minimum_runs, gamma, horizon):
    """Backward induction on the depth-specific supported domain with terminal value zero."""
    if horizon < 1 or not 0 <= gamma < 1:
        raise ValueError("Invalid horizon or discount")
    rows = defaultdict(dict)
    for (s,a), outcomes in sorted(counts.items()):
        n = outcomes.total()
        if n >= minimum_samples and len(sources[s,a]) >= minimum_runs:
            rows[s][a] = (reward(s,a),tuple((target,k/n) for target,k in outcomes.items()))
    previous = dict.fromkeys(rows,0.0)
    by_depth = []
    for depth in range(1,horizon+1):
        values,policy = {},{}
        eligible = 0
        for s,choices in rows.items():
            ref = baseline(s)
            scores = {a: gain if depth==1 else gain + gamma*fsum(
                p*previous[target] for target,p in edges if target is not TERMINAL)
                      for a,(gain,edges) in choices.items()
                      if depth==1 or all(target is TERMINAL or target in previous for target,_ in edges)}
            if ref not in scores:
                continue
            eligible += len(scores)>1
            action = max(scores,key=lambda a:(scores[a],a==ref))
            policy[s] = action
            values[s] = scores[action]
        by_depth.append({"depth":depth,"states":len(values),"comparison_states":eligible})
        previous = values
    return policy,by_depth
