"""Parity, factorization, preparation and transaction measurement checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from mdp_handover_v2 import RSSI, RT, coverage, estimate, link_bin, pairs, prepare, reward, solve, transaction_trace
from mdp_offline import value_iteration


class ExogenousKernelTest(unittest.TestCase):
    def test_bins_and_missing(self):
        for index,value in enumerate(RSSI):
            self.assertEqual(link_bin(True,value,0),1+3*(index+1))
            self.assertEqual(link_bin(True,value-1e-6,0),1+3*index)
        for index,value in enumerate(RT):
            self.assertEqual(link_bin(True,-89,value),2+index)
            self.assertEqual(link_bin(True,-89,value-1e-6),1+index)
        self.assertEqual(link_bin(False,None,None),0)
        self.assertIsNone(link_bin(True,-70,None))
        self.assertIsNone(link_bin(True,-70,-1))

    def test_analytic_switch(self):
        x=(1,9,0)
        row={x:{"edges":[(x,1.0)]}}
        policy,diag=solve(row,.2,.9)
        self.assertEqual(policy["A",x],"B")
        self.assertEqual(policy["B",x],"B")
        self.assertLess(diag["residual"],1e-8)

    def test_none_rewards(self):
        self.assertAlmostEqual(reward("A",(0,0,0),"NONE",.2),-1.2)
        self.assertAlmostEqual(reward("NONE",(0,0,0),"NONE",.2),-1.)
        self.assertAlmostEqual(reward("NONE",(1,0,0),"A",.2),1/6-.2)

    def test_kernel_mass_and_factored_serving(self):
        x,y=(3,6,0),(0,6,0)
        runs=[dict(id=f"r{i}",frames=[[500*j,j,x if j%2==0 else y] for j in range(16)]) for i in range(2)]
        kernel=estimate(runs)
        for row in kernel.values():
            self.assertAlmostEqual(sum(p for _,p in row["edges"]),1)
        self.assertEqual(coverage(kernel,runs)["empirical"],30)
        states={(g,x):{a:(reward(g,x,a,.2),tuple(((a,y),p) for y,p in kernel[x]["edges"]))
                       for a in ("A","B")} for g in ("A","B")}
        self.assertTrue(all(next_state[0]==a for choices in states.values()
                            for a,(_,edges) in choices.items() for next_state,_ in edges))
        with self.assertRaises(ValueError):
            value_iteration({0:{0:(1,[(None,.5)])}},.9)

    def test_invalid_gap(self):
        rows=[dict(id="r",frames=[[0,1,(1,0,0)],[500,3,(1,0,0)],
                                  [1000,4,None],[1500,5,(0,1,0)]])]
        self.assertEqual(list(pairs(rows)),[])

    def test_real_calibration_input(self):
        root=Path(__file__).resolve().parents[1]/"docs/research/mdp_v2/calibration"
        self.assertGreater(len(list(pairs(prepare(sorted(root.glob("*-proxy.csv")))))),0)
        self.assertTrue(all(transaction_trace(path)[0]["request_to_ack_ms"]>=0
                            for path in sorted(root.glob("calibration-?.csv"))))


if __name__=="__main__":
    unittest.main()
