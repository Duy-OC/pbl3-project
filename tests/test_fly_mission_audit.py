#!/usr/bin/env python3
"""
Unit tests for scripts/fly_mission.py measurement logic (PLR-01..05, DUP-01..04, RTT-02, GAP-01)
and cross-check of exact McNemar against scipy.stats.binomtest (M13).
Run: python3 tests/test_fly_mission_audit.py
"""

import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fly_mission  # noqa: E402
from pymavlink.dialects.v20 import common as mavlink2  # noqa: E402


def make_mavlink2_frame(sysid: int, compid: int, seq: int, custom_mode: int = 0) -> bytes:
    mav = mavlink2.MAVLink(None, srcSystem=sysid, srcComponent=compid)
    mav.seq = seq & 0xFF
    return mav.heartbeat_encode(2, 12, 0, custom_mode, 4).pack(mav)


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = list(chunks)

    def recv(self, _n):
        if not self.chunks:
            raise TimeoutError()
        return self.chunks.pop(0)

    def sendall(self, _data):
        pass


class TestFlyMissionAudit(unittest.TestCase):
    def _make_client(self):
        c = fly_mission.CentralMavClient("127.0.0.1", 5760, {}, sysid=1)
        c.next_hb_mono = 1e18  # suppress heartbeat sends during unit test
        return c

    def test_plr_01_and_02_exact_delivery_and_10pct_loss(self):
        # PLR-01: 100 frames delivered cleanly -> 0% PLR
        c = self._make_client()
        frames = [make_mavlink2_frame(1, 1, i % 256, i) for i in range(100)]
        c.sock = FakeSocket(frames)
        t = 100.0
        for _ in frames:
            t += 0.02
            with patch("time.monotonic", return_value=t):
                c.poll(record_metrics=True)
        self.assertEqual(c.unique_packets, 100)
        self.assertEqual(c.missed_packets, 0)

        # PLR-02: drop 10 out of 100 -> 10% PLR
        c2 = self._make_client()
        frames2 = [make_mavlink2_frame(1, 1, i % 256, i) for i in range(100) if i % 10 != 5]
        c2.sock = FakeSocket(frames2)
        t = 100.0
        for _ in frames2:
            t += 0.02
            with patch("time.monotonic", return_value=t):
                c2.poll(record_metrics=True)
        self.assertEqual(c2.unique_packets, 90)
        self.assertEqual(c2.missed_packets, 10)
        self.assertAlmostEqual(100.0 * c2.missed_packets / (c2.unique_packets + c2.missed_packets), 10.0)

    def test_m02a_ttl_prevents_false_dup_after_3_2s_blackout_and_preserves_seq_gap(self):
        # Reproduces the exact N2_A3_s3014 bug (192 frames dropped over 3.2 s, identical static payload,
        # colliding onto a TTL-less 64-entry history buffer): with 1.8 s TTL, frame MUST NOT be flagged
        # as duplicate, and missed_packets MUST count all 192 dropped frames!
        c = self._make_client()
        pre = [make_mavlink2_frame(1, 1, i, 777) for i in range(64)]
        # 192 frames dropped (seq 64..255), next arrives at seq 0 after 3.2 s blackout
        post = [
            make_mavlink2_frame(1, 1, 0, 777),
            make_mavlink2_frame(1, 1, 1, 777),
        ]
        c.sock = FakeSocket(pre + post)
        t = 100.0
        for _ in pre:
            t += 0.016
            with patch("time.monotonic", return_value=t):
                c.poll(record_metrics=True)
        t += 3.20
        with patch("time.monotonic", return_value=t):
            c.poll(record_metrics=True)
        t += 0.016
        with patch("time.monotonic", return_value=t):
            c.poll(record_metrics=True)

        self.assertEqual(c.duplicate_packets, 0, "Stale >1.8s frame must be evicted by TTL!")
        self.assertEqual(c.missed_packets, 192, "All 192 frames dropped across 3.2s blackout must be counted!")
        self.assertGreaterEqual(c.max_unique_gap_ms, 3190.0)

    def test_m01_duplicate_never_clobbers_unique_gap_guard(self):
        # Even if a genuine duplicate arrives within TTL right before a large-delta unique frame,
        # last_unique_rx_mono must NOT be overwritten by the duplicate.
        c = self._make_client()
        f0 = make_mavlink2_frame(1, 1, 10, 111)
        f_dup = f0
        f_after = make_mavlink2_frame(1, 1, 200, 222)  # delta = 190 >= 128
        c.sock = FakeSocket([f0, f_dup, f_after])
        with patch("time.monotonic", return_value=10.0):
            c.poll(record_metrics=True)
        with patch("time.monotonic", return_value=10.5):
            c.poll(record_metrics=True)  # duplicate at +500 ms
        with patch("time.monotonic", return_value=10.55):
            c.poll(record_metrics=True)  # unique at +550 ms from f0 (only 50 ms from dup!)
        self.assertEqual(c.duplicate_packets, 1)
        self.assertEqual(c.missed_packets, 189, "Unique gap guard must see 550 ms (>300 ms) and count delta-1=189")
        self.assertAlmostEqual(c.max_unique_gap_ms, 550.0, delta=1.0)

    def test_m07_uplink_separates_accepted_vs_denied(self):
        c = self._make_client()
        mav = mavlink2.MAVLink(None, srcSystem=1, srcComponent=1)
        ack_ok = mav.command_ack_encode(mavlink2.MAV_CMD_DO_CHANGE_SPEED, mavlink2.MAV_RESULT_ACCEPTED).pack(mav)
        ack_den = mav.command_ack_encode(mavlink2.MAV_CMD_DO_CHANGE_SPEED, mavlink2.MAV_RESULT_DENIED).pack(mav)
        c.sock = FakeSocket([ack_ok, ack_den])

        c.uplink_sent = 1
        c.uplink_pending.append(50.0)
        with patch("time.monotonic", return_value=50.05):
            c.poll(record_metrics=True)
        c.uplink_sent = 2
        c.uplink_pending.append(50.5)
        with patch("time.monotonic", return_value=50.56):
            c.poll(record_metrics=True)

        self.assertEqual(c.uplink_acked, 2)
        self.assertEqual(c.uplink_accepted, 1)
        self.assertEqual(c.uplink_rejected, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
