"""Analytic and exact policy enumeration checks of the audited offline solver."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mdp_offline import TERMINAL, finite_policy, supported_kernel, value_iteration
from mdp_handover import solve_with_diagnostics


class TestOfflineMDP(unittest.TestCase):
    def test_analytic_geometric_and_terminal(self):
        rows = {0: {"wait": (2, [(0,.5),(TERMINAL,.5)])}}
        _, values, diagnostics = value_iteration(rows,.8)
        expected = 2 / (1 - .8*.5)
        self.assertLessEqual(abs(values[0]-expected), diagnostics["value_error_bound"]+1e-14)
        self.assertEqual(value_iteration(rows,0)[1][0],2)

    def test_delayed_reward_switch_and_reference_policy_evaluation(self):
        rows = {"s":{"greedy":(1,[(TERMINAL,1)]),"invest":(0,[("g",.75),(TERMINAL,.25)])},
                "g":{"stay":(2,[("g",.4),(TERMINAL,.6)]),"leave":(1,[(TERMINAL,1)])}}
        policy, values, _ = value_iteration(rows,.8)
        self.assertEqual(policy,{"s":"invest","g":"stay"})
        _, myopic, _ = value_iteration(rows,0)
        self.assertEqual(myopic["s"],1)
        candidates = []
        for actions in product(*(choices.keys() for choices in rows.values())):
            p = np.zeros((2,2))
            r = np.zeros(2)
            for i, (s,a) in enumerate(zip(rows,actions)):
                r[i], edges = rows[s][a]
                for target,probability in edges:
                    if target is not TERMINAL:
                        p[i,list(rows).index(target)] = probability
            candidates.append(np.linalg.solve(np.eye(2)-.8*p,r))
        np.testing.assert_allclose(list(values.values()),np.max(candidates,axis=0),rtol=0,atol=1e-9)

    def test_reject_invalid_rows_and_iteration_limit(self):
        for edges in [[(0,.8)],[(0,1.1),(TERMINAL,-.1)],[(2,1)],[(None,float("nan"))]]:
            with self.subTest(edges=edges), self.assertRaises(ValueError):
                value_iteration({0:{0:(0,edges)}},.8)
        with self.assertRaisesRegex(ValueError,"did not converge"):
            value_iteration({0:{0:(1,[(0,1)])}},.8,max_iterations=1)

    def test_no_imputation_or_boundary_leakage(self):
        counts = {("a","stay"):Counter({"b":8}), ("b","stay"):Counter({"unknown":8}),
                  ("c","stay"):Counter({TERMINAL:8}),("c","switch"):Counter({"c":100})}
        sources = {key:{"run1","run2","run3"} for key in counts}
        sources["c","switch"] = {"run1"}
        rows, diag = supported_kernel(counts,sources,lambda s:"stay",lambda s,a:1,
                                     minimum_samples=8,minimum_runs=3)
        self.assertEqual(rows,{"c":{"stay":(1,((TERMINAL,1),))}})
        self.assertEqual(diag["states_with_supported_baseline"],3)

    def test_finite_horizon_respects_terminal_and_handles_delayed_reward(self):
        counts = {("s","keep"):Counter({TERMINAL:9}),("s","invest"):Counter({"g":9}),
                  ("g","keep"):Counter({TERMINAL:9})}
        sources = {key:{"r1","r2","r3"} for key in counts}
        gain = lambda s,a: 2 if s=="g" else 1 if a=="keep" else 0
        def policy(horizon):
            return finite_policy(counts,sources,lambda s:"keep",gain,minimum_samples=8,
                                 minimum_runs=3,gamma=.8,horizon=horizon)[0]
        self.assertEqual(policy(1)["s"],"keep")
        self.assertEqual(policy(2)["s"],"invest")
        counts["s","invest"] = Counter({"unobserved":9})
        self.assertEqual(policy(1)["s"],"keep")
        self.assertEqual(policy(2)["s"],"keep")

    def test_old_solver_matches_new_on_same_continuing_kernel(self):
        a,b = ("A",2,3,0),("B",2,3,0)
        counts = {(a,"A"):Counter({a:3,b:1}),(a,"B"):Counter({b:1}),
                  (b,"A"):Counter({a:1}),(b,"B"):Counter({a:1,b:3})}
        from mdp_handover import reward
        rows = {s:{action:(reward(s,action,.1,1),
                          tuple((target,n/counts[s,action].total()) for target,n in counts[s,action].items()))
                   for action in ("A","B")} for s in (a,b)}
        first, values, _, _ = solve_with_diagnostics(counts,.8,.1,1)
        second, revised, _ = value_iteration(rows,.8)
        self.assertEqual(first,second)
        np.testing.assert_allclose(list(values.values()),list(revised.values()),atol=1e-9,rtol=0)


if __name__ == "__main__":
    unittest.main()
