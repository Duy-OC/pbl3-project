"""Unit and CLI tests for the offline v1.1 MDP."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from mdp_handover import quality_level, reward, estimate_counts, solve, solve_with_diagnostics, NONE


class MdpTest(unittest.TestCase):
    def test_missing_is_not_unavailable(self):
        self.assertIsNone(quality_level(True, -40, None, 0, 512))
        self.assertIsNone(quality_level(None, -40, 10, 0, 512))
        self.assertEqual(quality_level(False), 0)
        self.assertEqual(quality_level(True, -90, 0, 512, 512), 1)
        self.assertEqual(quality_level(True, -40, 10, 0, 512), 3)

    def test_reward(self):
        self.assertAlmostEqual(reward(("A", 1, 3, 0), "B", 0.2, 1), 5 / 6 - 0.2)
        self.assertAlmostEqual(reward(("A", 1, 3, 0), "A", 0.2, 1), 1 / 6)
        self.assertEqual(reward((NONE, 0, 0, 0), NONE, 0.2, 1), -1)
        self.assertAlmostEqual(reward((NONE, 1, 0, 0), "A", 0.2, 1), 1 / 6)

    def test_gaps_and_unknown_actions(self):
        a, b = ("A", 1, 3, 0), ("B", 1, 3, 0)
        runs = {"first": {0: (a, "A"), 1: (a, "B"), 3: (b, "B")},
                "second": {0: (a, ""), 1: (b, "B")}}
        counts, skipped = estimate_counts(runs)
        self.assertEqual(counts[a, "A"], {a: 1})
        self.assertEqual(skipped["missing_action"], 1)
        self.assertNotIn((a, "B"), counts)
        policy, _, incomplete = solve(counts, 0.8, 0.1, 1)
        self.assertNotIn(a, policy)
        self.assertIn(a, incomplete)

    def test_value_iteration_from_observed_outcomes(self):
        a, b = ("A", 1, 3, 0), ("B", 1, 3, 0)
        runs = {f"{state[0]}_{action}": {0: (state, action), 1: (a if action == "A" else b, "")}
                for state in (a, b) for action in ("A", "B")}
        runs["extra_exit"] = {0: (a, "A"), 1: (b, "")}
        counts, _ = estimate_counts(runs)
        self.assertEqual(counts[a, "A"], {a: 1, b: 1})
        policy, values, _ = solve(counts, 0.8, 0.1, 1)
        self.assertEqual(policy, {a: "B", b: "B"})
        self.assertAlmostEqual(values[b], (5 / 6) / (1 - 0.8), places=8)
        _, approximation, _, info = solve_with_diagnostics(counts, 0.8, 0.1, 1, tolerance=1e-6,
                                                          max_iterations=10_000)
        self.assertEqual(info["status"], "converged")
        residual = abs((5 / 6 + 0.8 * approximation[b]) - approximation[b])
        self.assertLessEqual(residual, info["bellman_residual_inf"] + 1e-15)
        self.assertLessEqual(abs((5 / 6) / (1 - 0.8) - approximation[b]),
                             info["value_error_bound_inf"] + 1e-14)
        with self.assertRaisesRegex(ValueError, "did not converge"):
            solve_with_diagnostics(counts, 0.8, 0.1, 1, tolerance=1e-6, max_iterations=1)
        del counts[b, "A"]
        policy, _, incomplete, info = solve_with_diagnostics(counts, 0.8, 0.1, 1)
        self.assertFalse(policy)
        self.assertNotIn(a, incomplete)
        self.assertEqual(info["status"], "no_closed_states")
        self.assertIsNone(info["bellman_residual_inf"])

    def test_cli_policy_and_no_observation_state(self):
        script = ROOT / "scripts/mdp_handover.py"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "observations.csv"
            policy = Path(directory) / "policy.json"
            with source.open("w", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(("run_id", "step", "serving", "k_A", "k_B", "k_C", "action"))
                writer.writerow(("synthetic", 0, "A", 2, 0, 0, "A"))
                writer.writerow(("synthetic", 1, "A", 2, 0, 0, ""))
            tool = [sys.executable, str(script)]
            subprocess.run([*tool, "train", str(source), str(policy), "--gamma", "0.8",
                            "--lambda-ho", "0.1", "--lambda-loss", "1"], check=True)
            row = json.loads(subprocess.check_output([*tool, "query", str(policy), "--serving", "A",
                                                      "--levels", "2", "0", "0"]))
            self.assertEqual(row["action"], "A")
            unknown = json.loads(subprocess.check_output([*tool, "query", str(policy), "--serving", "A",
                                                          "--levels", "2", "1", "0"]))
            self.assertIsNone(unknown["action"])

    def test_prepares_synchronized_metrics_without_inventing_actions(self):
        script = ROOT / "scripts/mdp_handover.py"
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            links, loads, prepared = (directory / name for name in ("links.csv", "loads.csv", "prepared.csv"))
            links.write_text(
                "source_epoch,sysid,sample_seq,gateway_id,gateway_session_id,active_gateway,"
                "position_status_code,in_range,rssi_dbm,rt_est_s,received_unix_ms\n"
                "100,1,1,A,7,A,1,1,-40,10,1050\n"
                "100,1,1,B,8,A,1,0,,,1052\n"
                "100,1,1,C,9,A,2,,,,1050\n",
                encoding="utf-8",
            )
            loads.write_text(
                "gateway_id,session_id,received_unix_ms,unix_time_ms,command_queued,command_capacity\n"
                "A,7,1030,1020,0,512\n"
                "A,7,1060,1051,512,512\n",
                encoding="utf-8",
            )
            subprocess.run([sys.executable, str(script), "prepare", str(links), str(loads), str(prepared),
                            "--max-load-age-ms", "1500"], check=True)
            with prepared.open(newline="") as file:
                row = next(csv.DictReader(file))
            self.assertEqual((row["run_id"], row["k_A"], row["k_B"], row["k_C"], row["action"]),
                             ("100:1", "3", "0", "", ""))


if __name__ == "__main__":
    unittest.main()
