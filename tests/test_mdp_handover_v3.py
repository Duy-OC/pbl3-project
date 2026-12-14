"""Analytic blackout, quantization and kernel checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from mdp_handover_v3 import Bins, action_values, fit, mdp_rows, solve


class BlackoutMdpTests(unittest.TestCase):
    def test_rssi_and_rt_boundaries(self):
        bins=Bins()
        for i,edge in enumerate(bins.rssi):
            self.assertEqual(bins.encode(True,edge,0),5+4*i)
            self.assertEqual(bins.encode(True,edge-1e-6,0),1+4*i)
        for i,edge in enumerate(bins.rt):
            self.assertEqual(bins.encode(True,-80,edge),2+i)
            self.assertEqual(bins.encode(True,-80,edge-1e-6),1+i)
        self.assertEqual(bins.encode(True,-70,None),8)
        self.assertEqual(bins.encode(False,None,None),0)
        self.assertIsNone(bins.encode(True,None,1))
        self.assertIsNone(bins.encode(True,-70,-1))

    def test_value_function_with_blackout(self):
        bins=Bins()
        x=(1,16,0)
        kernel={x:{"edges":[(x,1.)]}}
        for p2 in (0.,.6,1.):
            gamma,epsilon=.9,.05
            policy,values,diagnostics=solve(kernel,bins,p2,epsilon,gamma)
            connected=bins.benefit(16)/(1-gamma)
            switched=-epsilon + gamma*((1-p2)*connected+p2*gamma*connected)
            self.assertEqual(policy[0,0,x],1)
            self.assertAlmostEqual(values[0,0,x],switched,places=6)
            self.assertAlmostEqual(values[1,1,x],gamma*connected,places=6)
            self.assertLess(diagnostics["residual"],1e-8)
            scores=action_values(mdp_rows(kernel,bins,p2,epsilon),values,gamma)
            self.assertAlmostEqual(scores[0,0,x][1],switched,places=6)
            self.assertGreater(scores[0,0,x][1],scores[0,0,x][0])

    def test_exogenous_and_blackout_mass(self):
        bins=Bins()
        x,y=(1,16,0),(0,16,0)
        groups=[{"id":i,"frames":[[500*t,t,x if t%2==0 else y] for t in range(16)]} for i in range(2)]
        kernel=fit(groups,bins)
        self.assertEqual(kernel[x]["kind"],"empirical")
        self.assertEqual(bins.backoff(x),y)
        rows=mdp_rows(kernel,bins,.35,.05)
        reward,edges=rows[0,0,x][1]
        self.assertAlmostEqual(reward,-.05)
        self.assertAlmostEqual(sum(p for _,p in edges),1.)
        self.assertAlmostEqual(sum(p for (_,blk,_),p in edges if blk),.35)
        self.assertTrue(all(g==1 for (g,_,_),_ in edges))
        self.assertEqual(set(rows[0,0,y]),{1})


if __name__=="__main__":
    unittest.main()
