"""Exercise the proxy coverage gate with simulated PX4 and gateway UDP sockets."""

import argparse
import binascii
import csv
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
LOOPBACK = "127.0.0.1"
EXECUTABLE = ROOT / "bin/udp_proxy.exe"


def local_position(x, sequence, east=0, down=-100, north_velocity=0, east_velocity=0):
    # MAVLink 1 LOCAL_POSITION_NED (message 32, CRC extra 185).
    payload = struct.pack("<I6f", sequence * 100, x, east, down, north_velocity, east_velocity, 0)
    body = bytes((len(payload), sequence & 0xFF, 1, 1, 32)) + payload
    # MAVLink uses reflected X.25, so reflect every input octet and the result.
    reverse = bytes(int(f"{value:08b}"[::-1], 2) for value in range(256))
    crc = binascii.crc_hqx((body + bytes((185,))).translate(reverse), 0xFFFF)
    checksum = bytes((reverse[crc >> 8], reverse[crc & 0xFF]))
    return b"\xfe" + body + checksum


class CoverageTest(unittest.TestCase):
    def udp(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(sock.close)
        sock.bind((LOOPBACK, 0))
        sock.settimeout(0.2)
        return sock

    def check_gateway(self, gateway_id, boundary, outside, world_y=0, overlap=(30, 0)):
        gateway, px4 = self.udp(), self.udp()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reservation:
            reservation.bind((LOOPBACK, 0))
            target = reservation.getsockname()
        config = json.loads((ROOT / "config/proxy.json").read_text(encoding="utf-8"))
        config["px4"].update(listen_address=LOOPBACK, listen_port=target[1])
        config["position"].update(stale_timeout_ms=700)
        config["position"]["transform"].update(
            world_origin_of_ned_m=[0, world_y, 0], world_yaw_of_ned_rad=0, altitude_offset_m=0,
        )
        # Isolate the coverage gate from probes, link reports and route switching.
        config["probe"]["enabled"] = False
        config["rssi"]["enabled"] = False
        config["handover"]["mode"] = "manual"
        config["coverage"]["zones_file"] = str(ROOT / "config/zones.json")
        config["logging"]["metrics_directory"] = ""
        for endpoint in config["gateways"]:
            peer = gateway if endpoint["id"] == gateway_id else self.udp()
            endpoint["port"] = peer.getsockname()[1]

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "proxy.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            process = subprocess.Popen([str(EXECUTABLE), "--config", str(path), "--gateway", gateway_id],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(0.3)
                self.assertIsNone(process.poll())
                px4.sendto(b"no position", target)
                with self.assertRaises(socket.timeout):
                    gateway.recvfrom(1024)

                def exchange(x, sequence, east=0):
                    frame = local_position(x, sequence, east)
                    px4.sendto(frame, target)
                    received, source = gateway.recvfrom(1024)
                    self.assertEqual(received, frame)
                    gateway.sendto(b"reply", source)
                    self.assertEqual(px4.recvfrom(1024), (b"reply", target))
                    return source

                source = exchange(boundary, 1)
                px4.sendto(local_position(outside, 2), target)
                with self.assertRaises(socket.timeout):
                    gateway.recvfrom(1024)
                gateway.sendto(b"out of range reply", source)
                with self.assertRaises(socket.timeout):
                    px4.recvfrom(1024)
                exchange(overlap[0], 3, east=overlap[1])
                time.sleep(0.8)
                px4.sendto(b"stale", target)
                gateway.sendto(b"stale reply", source)
                for sock in (gateway, px4):
                    with self.assertRaises(socket.timeout):
                        sock.recvfrom(1024)
                exchange(boundary, 4)
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=5)

    def test_gateway_a(self):
        self.check_gateway("A", boundary=40, outside=41)

    def test_gateway_b(self):
        self.check_gateway("B", boundary=20, outside=19)

    def test_gateway_c(self):
        self.check_gateway("C", boundary=70, outside=71, world_y=-51.96152423,
                           overlap=(15, 25.980762115))

    def test_positional_udp_relay(self):
        gateway, px4, foreign = self.udp(), self.udp(), self.udp()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reservation:
            reservation.bind((LOOPBACK, 0))
            target = reservation.getsockname()
        gateway.settimeout(2)
        px4.settimeout(2)
        args = [str(EXECUTABLE), str(target[1]), LOOPBACK, str(gateway.getsockname()[1]), LOOPBACK]
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen(args, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    log.seek(0)
                    text = log.read().decode(errors="replace")
                    self.assertIsNone(process.poll(), text)
                    if "Waiting for PX4" in text:
                        break
                    time.sleep(0.04)
                else:
                    self.fail(f"Proxy relay did not start: {text}")

                for size in (256, 60000, 0):
                    payload = (bytes(range(256)) * ((size + 255) // 256))[:size]
                    px4.sendto(payload, target)
                    received, source = gateway.recvfrom(65535)
                    self.assertEqual(received, payload)
                    reply = bytes([253, 0, 128, 255, 42])
                    gateway.sendto(reply, source)
                    self.assertEqual(px4.recvfrom(65535), (reply, target))

                foreign.sendto(b"foreign", target)
                gateway.settimeout(0.3)
                with self.assertRaises(socket.timeout):
                    gateway.recvfrom(65535)
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=5)

    def test_metrics_csv(self):
        px4 = self.udp()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reservation:
            reservation.bind((LOOPBACK, 0))
            target = reservation.getsockname()

        config = json.loads((ROOT / "config/proxy.json").read_text(encoding="utf-8"))
        config["px4"].update(listen_address=LOOPBACK, listen_port=target[1])
        config["position"]["transform"].update(
            world_origin_of_ned_m=[0, 0, 0], world_yaw_of_ned_rad=0, altitude_offset_m=0,
        )
        config["probe"]["enabled"] = False
        config["handover"]["mode"] = "manual"
        config["coverage"]["zones_file"] = str(ROOT / "config/zones.json")
        config["logging"]["metrics_directory"] = "metrics"
        for endpoint in config["gateways"]:
            endpoint["port"] = self.udp().getsockname()[1]
        config["gateways"][0]["synthetic_channel"] = "nlos"

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "proxy.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            process = subprocess.Popen([str(EXECUTABLE), "--config", str(path)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def wait_for_row(predicate):
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    self.assertIsNone(process.poll())
                    for metrics_path in (path.parent / "metrics").glob("proxy_metrics_*.csv"):
                        with metrics_path.open(newline="", encoding="utf-8") as source:
                            for row in csv.DictReader(source):
                                if row["gateway_id"] == "A" and predicate(row):
                                    return metrics_path, row
                    time.sleep(0.05)
                self.fail("Expected metric row was not written")

            try:
                metrics_path, initial = wait_for_row(lambda row: row["position_status"] == "NO_POSITION")
                self.assertEqual(initial["in_range"], "")
                self.assertEqual(initial["rt_est_s"], "")
                px4.sendto(local_position(10, 1, down=-3.6, north_velocity=5), target)
                _, inside = wait_for_row(lambda row: row["in_range"] == "1")
                self.assertEqual(inside["synthetic_channel"], "nlos")
                self.assertAlmostEqual(float(inside["rssi_dbm"]), -75)
                self.assertAlmostEqual(float(inside["rt_est_s"]), 6)
                self.assertAlmostEqual(float(inside["u_t"]), 0.6)
                self.assertEqual(inside["rtt_mean_ms"], "")
                self.assertEqual(inside["probe_loss_ratio"], "")
                px4.sendto(local_position(41, 2, down=-3.6, north_velocity=5), target)
                _, outside = wait_for_row(lambda row: row["in_range"] == "0")
                self.assertEqual(outside["rt_est_s"], "")
                _, stale = wait_for_row(lambda row: row["position_status"] == "STALE")
                for field in ("world_x_m", "world_vx_m_s", "in_range", "rssi_dbm", "rt_est_s", "u_t"):
                    self.assertEqual(stale[field], "")
                self.assertGreaterEqual(int(stale["position_age_ms"]), config["position"]["stale_timeout_ms"])
            finally:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=5)

            observed_path = Path(folder) / "observed.csv"
            subprocess.run([sys.executable, str(ROOT / "scripts/observe_proxy_rt.py"),
                            str(metrics_path), str(observed_path)], check=True)
            with observed_path.open(newline="", encoding="utf-8") as source:
                observed = next(row for row in csv.DictReader(source) if row["gateway_id"] == "A"
                                and row["in_range"] == "1")
            expected = (int(outside["elapsed_ms"]) - int(inside["elapsed_ms"])) / 1000
            self.assertAlmostEqual(float(observed["rt_obs_s"]), expected)
            self.assertEqual(observed["rt_obs_lower_bound_s"], "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, default=EXECUTABLE)
    args = parser.parse_args()
    EXECUTABLE = args.exe.resolve()
    unittest.main(argv=[__file__], verbosity=2)
