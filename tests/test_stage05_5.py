"""Offline metric checks and an independent, instrumented UDP loopback fixture."""

import argparse
import csv
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from analyze_network_performance import analyze
from evaluate_los_nlos import building_boxes
from mdp_handover import estimate_counts, observations, solve
from replay_los_nlos import interpolate_reference, proxy_positions, replay


def manifest(run, stop, captures):
    return {"schema_version": 1, "run_id": run, "start_ms": 0, "stop_ms": stop, "ping_pong_ms": 5000,
            "captures": dict.fromkeys(("tx", "rx", "probe", "route", "resource"), "missing") | captures}


def event_lines(events):
    return [json.dumps(event) for event in events]


class ReplayTest(unittest.TestCase):
    def test_los_nlos_los_inside_the_same_coverage_circle(self):
        world = ET.parse(ROOT / "simulation/worlds/map_PBL3.sdf").find("world")
        gateways = json.loads((ROOT / "config/zones.json").read_text())["gateways"][:1]
        model = json.loads((ROOT / "config/proxy.json").read_text())["rssi"]
        # Pose stays north of the building. The segment to A crosses the building
        # at the lower altitude and clears it at the higher altitude.
        points = [(-4, 36, 5), (-12, 36, 5), (-12, 36, 20)]
        source = [(1, i * 100_000, p, "VALID", p) for i, p in enumerate(points)]
        source += [(1, 1_000_000, None, "STALE", None), (1, 1_100_000, points[1], "VALID", None)]
        rows = list(replay(source, gateways, {"A": "los"}, model, building_boxes(world), 100_000))
        self.assertEqual([row[10] for row in rows], ["los", "nlos", "los", None, "nlos"])
        self.assertEqual([row[8] for row in rows], [1, 1, 1, None, 1])
        self.assertEqual([row[17] for row in rows], [None, 1, 1, None, None])
        for row in rows:
            if row[12] is not None:
                self.assertAlmostEqual(row[16] - row[13], row[12])
        self.assertEqual(rows[1][11], "building_north_west")

    def test_ground_truth_interpolation_respects_gaps_and_axis_order(self):
        truth = {"x": [0, 10], "y": [1, 3], "z": [-2, -4]}
        self.assertEqual(interpolate_reference(truth, [100, 200], 150, 100), (2, 5, 3))
        self.assertIsNone(interpolate_reference(truth, [100, 200], 150, 99))
        self.assertIsNone(interpolate_reference(truth, [100, 200], 50, 100))

    def test_proxy_rows_are_deduplicated_by_sample_but_conflicts_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "proxy.csv"
            header = "elapsed_ms,unix_ms,sysid,gateway_id,position_status,world_x_m,world_y_m,world_z_m\n"
            rows = "0,1000,1,A,VALID,1,2,3\n0,1000,1,B,VALID,1,2,3\n"
            path.write_text(header + rows)
            self.assertEqual(list(proxy_positions(path)), [(1, 0, (1, 2, 3), "VALID", None)])
            path.write_text(header + rows + "0,1000,1,B,VALID,1,2,3\n")
            with self.assertRaisesRegex(ValueError, "repeated Gateway"):
                list(proxy_positions(path))


class AnalysisTest(unittest.TestCase):
    def test_counts_unobserved_window_and_p95_separately(self):
        def event(kind, index, time, **fields):
            return {"kind": kind, "event_id": f"{kind}{index}", "run_id": "unit", "t_ms": time, **fields}

        rows = [
            event("tx", 1, 1, packet_id="p1", payload_bytes=100, outcome="sent"),
            event("tx", 2, 2, packet_id="p2", payload_bytes=100, outcome="sent"),
            event("tx", 3, 3, packet_id="p3", payload_bytes=100, outcome="expected"),
            event("tx", 4, 4, packet_id="p4", payload_bytes=100, outcome="send_failed"),
            event("rx", 1, 5, packet_id="p1", payload_bytes=100, outcome="valid", gateway_id="A"),
            event("rx", 2, 6, packet_id="p1", payload_bytes=100, outcome="valid", gateway_id="A"),
            event("rx", 3, 1000, packet_id="p2", payload_bytes=100, outcome="valid", gateway_id="A"),
            event("probe", 21, 100, gateway_id="A", outcome="timeout"),
            event("probe", 22, 101, gateway_id="A", outcome="pending"),
        ]
        rows += [event("probe", i, 20 + i, gateway_id="A", outcome="ok", rtt_ms=i) for i in range(1, 21)]
        runs = manifest("unit", 1000, {"tx": "complete", "rx": "complete", "probe": "complete"})
        result = analyze(runs, event_lines(rows))
        self.assertEqual(result["packets"]["plr_percent"], 50)
        self.assertEqual(result["packets"]["throughput_bps"], 800)
        self.assertEqual(result["packets"]["duplicate_valid_rx_rows"], 1)
        self.assertEqual(result["probe_by_gateway"]["A"]["rtt_p95_ms"], 19)
        self.assertEqual(result["probe_by_gateway"]["A"]["rtt_mean_ms"], 10.5)
        self.assertAlmostEqual(result["probe_by_gateway"]["A"]["probe_loss_ratio"], 1/21)
        self.assertIsNone(result["routes"]["handover_count"])
        runs["captures"]["rx"] = "partial"
        self.assertIsNone(analyze(runs, event_lines(rows))["packets"]["plr_percent"])
        self.assertIsNone(analyze(runs, event_lines(rows))["packets"]["throughput_bps"])

    def test_rejects_wrong_run_and_detects_censored_gap(self):
        data = manifest("unit", 100, {"route": "complete", "rx": "complete"})
        rows = [
            {"kind": "route", "event_id": "h1", "run_id": "unit", "t_ms": 30,
             "outcome": "confirmed", "from_gateway": "A", "to_gateway": "B"},
            {"kind": "route", "event_id": "h2", "run_id": "unit", "t_ms": 65,
             "outcome": "recovered", "from_gateway": "B", "to_gateway": "A"},
            {"kind": "rx", "event_id": "r1", "run_id": "unit", "t_ms": 25, "outcome": "valid",
             "gateway_id": "A", "packet_id": "a", "payload_bytes": 100},
            {"kind": "rx", "event_id": "r2", "run_id": "unit", "t_ms": 35, "outcome": "valid",
             "gateway_id": "B", "packet_id": "b", "payload_bytes": 100},
        ]
        result = analyze(data, event_lines(rows))["routes"]
        self.assertEqual(result["handover_count"], 2)
        self.assertEqual(result["ping_pong_count"], 1)
        self.assertEqual([row["gap_ms"] for row in result["gap_by_handover"]], [10, None])
        rows[-1]["run_id"] = "foreign"
        with self.assertRaisesRegex(ValueError, "another run"):
            analyze(data, event_lines(rows))


class IndependentLoopbackTest(unittest.TestCase):
    def test_packet_events_and_mdp_from_labeled_udp_exchanges(self):
        run_id = "isolated_udp_fixture"
        start_ns = time.monotonic_ns()
        events = []

        def now():
            return (time.monotonic_ns() - start_ns) / 1_000_000

        def record(kind, **fields):
            events.append({"kind": kind, "event_id": f"e{len(events)}", "run_id": run_id, "t_ms": now(), **fields})

        def measure_resources():
            statm = Path("/proc/self/statm")
            if statm.exists():
                rss = int(statm.read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
                before = time.monotonic_ns()
                cpu = time.process_time_ns()
                after = time.monotonic_ns()
                record("resource", process_session=f"python_fixture_{os.getpid()}",
                       t_ms=((before + after) / 2 - start_ns) / 1_000_000,
                       cpu_ms=cpu / 1_000_000, rss_bytes=rss)

        def udp():
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind(("127.0.0.1", 0))
            sock.settimeout(1)
            return sock

        with (tempfile.TemporaryDirectory() as directory, udp() as sender, udp() as rx,
              udp() as gateway_a, udp() as gateway_b):
            directory = Path(directory)
            gateways = {"A": gateway_a, "B": gateway_b}
            reverse = {gateway.getsockname(): name for name, gateway in gateways.items()}
            state = "A"
            record("route", outcome="initial", to_gateway=state)
            measure_resources()
            actions = ["A", "B", "B", "A"]
            labels = []

            def telemetry(index):
                payload = f"telemetry:{index}".encode()
                relay = gateways[state]
                sent = sender.sendto(payload, relay.getsockname())
                self.assertEqual(sent, len(payload))
                record("tx", outcome="sent", packet_id=str(index), payload_bytes=sent)
                received, _ = relay.recvfrom(1024)
                self.assertEqual(received, payload)
                if index != 3:
                    relay.sendto(received, rx.getsockname())
                    observed, address = rx.recvfrom(1024)
                    self.assertEqual(observed, payload)
                    record("rx", outcome="valid", gateway_id=reverse[address],
                           packet_id=str(index), payload_bytes=len(observed))

            for step, action in enumerate(actions):
                telemetry(step * 2)
                telemetry(step * 2 + 1)
                label = (run_id, step, state, 1, 3, 0, action)
                token = f"action:{step}:{action}".encode()
                relay = gateways[action]
                before = time.monotonic_ns()
                sender.sendto(token, relay.getsockname())
                request, return_address = relay.recvfrom(1024)
                self.assertEqual(request, token)
                relay.sendto(request, return_address)
                ack, address = sender.recvfrom(1024)
                rtt = (time.monotonic_ns() - before) / 1_000_000
                self.assertEqual(ack, token)
                confirmed = reverse[address]
                self.assertEqual(confirmed, action)
                record("probe", outcome="ok", gateway_id=confirmed, rtt_ms=rtt)
                if confirmed != state:
                    record("route", outcome="confirmed", from_gateway=state, to_gateway=confirmed)
                state = confirmed
                labels.append(label)
            telemetry(8)
            labels.append((run_id, len(actions), state, 1, 3, 0, ""))
            measure_resources()
            captures = dict.fromkeys(("tx", "rx", "probe", "route"), "complete")
            if Path("/proc/self/statm").exists():
                captures["resource"] = "complete"
            fixture = manifest(run_id, now() + 1, captures)
            result = analyze(fixture, event_lines(events))
            self.assertAlmostEqual(result["packets"]["plr_percent"], 100/9)
            self.assertEqual(result["routes"]["handover_count"], 2)
            self.assertEqual(result["routes"]["ping_pong_count"], 1)
            self.assertTrue(all(row["gap_ms"] is not None for row in result["routes"]["gap_by_handover"]))

            obs = directory / "observations.csv"
            with obs.open("w", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(("run_id", "step", "serving", "k_A", "k_B", "k_C", "action"))
                writer.writerows(labels)
            counts, _ = estimate_counts(observations(obs))
            self.assertEqual(sum(sum(outcomes.values()) for outcomes in counts.values()), len(actions))
            # Immediate-reward limit of v1.1, solely an analytical test oracle.
            policy, _, _ = solve(counts, gamma=0, handover_cost=0, loss_cost=0)
            self.assertEqual(policy, {("A", 1, 3, 0): "B", ("B", 1, 3, 0): "B"})

            if EVIDENCE:
                (EVIDENCE / "manifest.json").write_text(json.dumps(fixture, indent=2) + "\n")
                (EVIDENCE / "events.jsonl").write_text("\n".join(event_lines(events)) + "\n")
                (EVIDENCE / "observations.csv").write_bytes(obs.read_bytes())


EVIDENCE = None
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path)
    args, unittest_args = parser.parse_known_args()
    EVIDENCE = args.evidence_dir
    if EVIDENCE:
        EVIDENCE.mkdir(parents=True, exist_ok=False)
    unittest.main(argv=[__file__, *unittest_args], verbosity=2)
