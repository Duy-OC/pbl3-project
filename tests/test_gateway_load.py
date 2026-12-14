"""Exercise Gateway metrics, command admission, and forwarding on UDP/TCP loopback."""

import argparse
import binascii
from contextlib import ExitStack
import csv
import heapq
import json
import math
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest

from test_proxy_coverage import local_position

ROOT = Path(__file__).resolve().parents[1]
LOCAL = "127.0.0.1"
REVERSE_BITS = bytes(int(f"{value:08b}"[::-1], 2) for value in range(256))
HEADER = struct.Struct("!4sBBHBB4s4sIIH")
LOAD = struct.Struct("!IIQQff")


def mavlink(message, payload, crc_extra, sysid=1, version=1):
    if version == 1:
        magic = b"\xfe"
        header = bytes((len(payload), 0, sysid, 1, message))
    else:
        magic = b"\xfd"
        header = bytes((len(payload), 0, 0, 0, sysid, 1)) + message.to_bytes(3, "little")
    data = header + payload
    crc = binascii.crc_hqx((data + bytes([crc_extra])).translate(REVERSE_BITS), 0xFFFF)
    check = bytes((REVERSE_BITS[crc >> 8], REVERSE_BITS[crc & 0xFF]))
    return magic + data + check


HEARTBEAT = mavlink(0, struct.pack("<IBBBBB", 0, 2, 12, 0, 4, 3), 50)
READ_REQUEST = mavlink(21, b"\x01\x01", 159, sysid=255)
COMMAND_LONG = mavlink(76, struct.pack("<7fHBBB", *([0.0] * 7), 512, 1, 1, 0), 152, sysid=255)
COMMAND_INT = mavlink(
    75, struct.pack("<4fiifHBBBBB", *([0.0] * 4), 0, 0, 0.0, 512, 1, 1, 0, 0, 0),
    158, sysid=255, version=2,
)


def pack(kind, gateway, sysid, payload, sequence=0, session=0, target=""):
    return HEADER.pack(b"PBL3", 1, kind, 0, sysid, 0, gateway.encode(), target.encode(), sequence, session,
                       len(payload)) + payload


def load_config(name):
    return json.loads((ROOT / "config" / name).read_text())


def available_port(kind):
    with socket.socket(socket.AF_INET, kind) as sock:
        sock.bind((LOCAL, 0))
        return sock.getsockname()[1]


class ProbeRelay:
    """Pass MAVLink through and perturb only the returning probe datagrams."""

    def __init__(self, sock, gateway):
        self.sock = sock
        self.gateway = gateway
        self.mode = (0, False)
        self.stop = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self.run)

    def run(self):
        proxy = None
        scheduled = []
        try:
            self.sock.settimeout(0.005)
            while not self.stop.is_set():
                now = time.monotonic()
                while scheduled and scheduled[0][0] <= now:
                    _, packet, destination = heapq.heappop(scheduled)
                    self.sock.sendto(packet, destination)
                try:
                    packet, address = self.sock.recvfrom(65535)
                except TimeoutError:
                    continue
                if address != self.gateway:
                    proxy = address
                    self.sock.sendto(packet, self.gateway)
                elif proxy is not None:
                    if len(packet) >= HEADER.size and packet[:4] == b"PBL3" and packet[5] == 6:
                        delay_ms, discard_even = self.mode
                        sequence = HEADER.unpack_from(packet)[8]
                        if discard_even and sequence % 2 == 0:
                            continue
                        if delay_ms:
                            heapq.heappush(scheduled, (time.monotonic() + delay_ms / 1000, packet, proxy))
                            continue
                    self.sock.sendto(packet, proxy)
        except OSError as error:
            self.error = error

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
        if self.thread.is_alive() or self.error:
            raise RuntimeError(f"Test relay failed to stop or reported an error: {self.error}")


class GatewayLoadTest(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.directory = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        if ARGS.evidence_dir:
            target = ARGS.evidence_dir / self._testMethodName
            self.stack.callback(shutil.copytree, self.directory, target)

    def spawn(self, executable, name, config, *options):
        path = self.directory / f"{name}.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        argument = "Z:" + str(path).replace("/", "\\") if ARGS.wine else str(path)
        log_path = self.directory / f"{name}.log"
        log = self.stack.enter_context(log_path.open("wb"))
        process = subprocess.Popen(
            [*([ARGS.wine] if ARGS.wine else []), str(executable.resolve()), "--config", argument, *options],
            stdout=log, stderr=log,
        )

        def stop():
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

        self.stack.callback(stop)
        return process, log_path

    def udp(self):
        sock = self.stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        sock.bind((LOCAL, 0))
        return sock

    def wait_for(self, condition, reason, timeout=9):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = condition()
            if value:
                return value
            time.sleep(0.04)
        self.fail(reason)

    def gateway(self, gateway, central_port, *options):
        configured = f"gateways/gateway_{gateway.lower()}.json"
        config = load_config(configured if (ROOT / "config" / configured).exists() else "gateways/gateway_a.json")
        config["gateway_id"] = gateway
        port = available_port(socket.SOCK_DGRAM)
        config["proxy_transport"].update(listen_address=LOCAL, listen_port=port)
        config["central"].update(address=LOCAL, port=central_port)
        config["logging"]["metrics_directory"] = "metrics"
        self.spawn(ARGS.gateway, gateway, config, *options)
        self.wait_for(lambda: next(self.rows(gateway), None), f"Gateway {gateway} did not start")
        return LOCAL, port

    def read_rows(self, pattern):
        for path in self.directory.glob(pattern):
            with path.open(newline="", encoding="utf-8") as source:
                for row in csv.DictReader(source):
                    if all(value is not None for value in row.values()):
                        yield row

    def rows(self, gateway):
        return self.read_rows(f"metrics/gateway_metrics_{gateway}_*.csv")

    def row_with(self, gateway, predicate):
        return next((row for row in self.rows(gateway) if predicate(row)), None)

    def central(self, gateways, *, mode="manual", **handover):
        config = load_config("central.json")
        udp_port = available_port(socket.SOCK_DGRAM)
        tcp_port = available_port(socket.SOCK_STREAM)
        config["gateway_transport"].update(listen_address=LOCAL, listen_port=udp_port, allowed_gateway_ids=gateways)
        config["clients"].update(listen_address=LOCAL, listen_port=tcp_port)
        config["handover"]["initial_gateway"] = gateways[0]
        if mode is not None:
            config["handover"]["mode"] = mode
        config["handover"].update(handover)
        if config["handover"]["mode"] == "mdp" and "mdp" not in handover:
            policy = ROOT / "config" / config["handover"]["mdp"]["policy_file"]
            local_policy = self.directory / policy.name
            shutil.copyfile(policy, local_policy)
            config["handover"]["mdp"]["policy_file"] = local_policy.name
        config["logging"]["metrics_directory"] = "metrics"
        _, log = self.spawn(ARGS.central, "central", config)
        self.wait_for(lambda: "Listening UDP" in log.read_text(), "Central did not start")
        return udp_port, tcp_port, log

    @staticmethod
    def sample_key(row):
        return tuple(row[key] for key in ("gateway_id", "session_id", "report_seq"))

    def compare_load_rows(self, gateway, central):
        fields = ("unix_time_ms", "gateway_id", "command_queued", "command_capacity",
                  "queue_occupancy", "sent_command_samples", "mean_queue_delay_ms",
                  "mean_dispatch_processing_ms", "session_id", "report_seq")
        self.assertEqual([gateway[field] for field in fields], [central[field] for field in fields])
        self.assertEqual(gateway["udp_sent"], "1")
        self.assertEqual(gateway["received_unix_ms"], "")
        self.assertEqual(central["udp_sent"], "")
        self.assertGreater(int(central["received_unix_ms"]), 0)

    def test_three_gateways_and_central(self):
        central_port, tcp_port, central_log = self.central(["A", "B", "C"])
        destinations = {key: self.gateway(key, central_port) for key in "ABC"}
        self.wait_for(
            lambda: all(f"queue[{key}]=0/512" in central_log.read_text() for key in "ABC"),
            "Central did not receive all three GatewayLoadReport streams",
        )
        for key in "ABC":
            row = next(self.rows(key))
            self.assertEqual((row["gateway_id"], row["queue_occupancy"]), (key, "0.000000"))
            self.assertEqual((row["mean_queue_delay_ms"], row["mean_dispatch_processing_ms"]), ("", ""))

        uav = self.udp()
        client = self.stack.enter_context(socket.create_connection((LOCAL, tcp_port), timeout=2))
        self.wait_for(lambda: "Client #1 connected" in central_log.read_text(), "Client was not accepted")
        uav.sendto(HEARTBEAT, destinations["A"])
        self.assertEqual(self.receive_tcp(client, len(HEARTBEAT)), HEARTBEAT)
        client.sendall(COMMAND_LONG)
        uav.settimeout(0.1)
        self.wait_for(lambda: self.read_udp(uav) == COMMAND_LONG, "Central command bytes did not reach UAV")
        dispatched = self.wait_for(lambda: self.row_with("A", lambda r: r["sent_command_samples"] == "1"),
                                   "Successful dispatch was not counted")
        received = self.wait_for(
            lambda: next((row for row in self.read_rows("metrics/central_gateway_load_*.csv")
                          if self.sample_key(row) == self.sample_key(dispatched)), None),
            "Central did not record the dispatch sample",
        )
        self.compare_load_rows(dispatched, received)
        self.assertGreaterEqual(float(received["mean_dispatch_processing_ms"]), 0)

    def test_legacy_auto_handover(self):
        central_port, tcp_port, log = self.central(["A", "B"], mode="auto")
        central = LOCAL, central_port
        a, b = self.udp(), self.udp()
        b.settimeout(0.1)
        client = self.stack.enter_context(socket.create_connection((LOCAL, tcp_port), timeout=2))
        a.sendto(pack(3, "A", 1, HEARTBEAT, session=1), central)
        self.assertEqual(self.receive_tcp(client, len(HEARTBEAT)), HEARTBEAT)

        def request():
            report = struct.pack("!fffIIBB", -48.0, 1.0, 0.0, 0, 0, 1, 1)
            b.sendto(pack(7, "B", 1, report, session=2), central)
            wire = self.read_udp(b)
            return wire[HEADER.size:] if len(wire) > HEADER.size and wire[5] == 8 else None

        payload = self.wait_for(request, "Legacy auto mode did not request Gateway B")
        b.sendto(pack(9, "B", 1, payload, session=2, target="B"), central)
        self.wait_for(lambda: "Handover confirmed: SYSID=1 -> Gateway B" in log.read_text(),
                      "Legacy auto ACK did not confirm the route")

    @staticmethod
    def receive_tcp(client, size):
        data = bytearray()
        while len(data) < size:
            chunk = client.recv(size - len(data))
            if not chunk:
                break
            data.extend(chunk)
        return bytes(data)

    @staticmethod
    def read_udp(sock):
        try:
            return sock.recv(65535)
        except TimeoutError:
            return b""

    def test_command_capacity_and_dispatch(self):
        central, uav = self.udp(), self.udp()
        central.settimeout(0.1)
        destination = self.gateway("A", central.getsockname()[1], "--test-hold-udp-ms", "2400")
        uav.sendto(HEARTBEAT, destination)

        def telemetry_source():
            try:
                data, sender = central.recvfrom(65535)
            except TimeoutError:
                return None
            return sender if data[5] == 3 and data[HEADER.size:] == HEARTBEAT else None

        source = self.wait_for(telemetry_source, "Gateway did not forward heartbeat")
        packets = [COMMAND_LONG] * 256 + [COMMAND_INT] * 256 + [COMMAND_LONG] * 12
        for index, frame in enumerate(packets):
            central.sendto(pack(4, "A", 1, frame, index + 1), source)
            if index % 8 == 0:
                time.sleep(0.006)
        central.sendto(pack(4, "A", 1, READ_REQUEST), source)
        full = self.wait_for(self.full_csv_row, "Queue did not reach 512 commands")
        self.assertEqual(full["queue_occupancy"], "1.000000")
        self.assertEqual(full["sent_command_samples"], "0")
        self.assertEqual(full["mean_queue_delay_ms"], "")

        # Keep draining the UDP socket during send so its receive buffer is no bottleneck.
        uav.settimeout(0.05)
        observed = []
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline and len(observed) < 513:
            frame = self.read_udp(uav)
            if frame in (COMMAND_LONG, COMMAND_INT, READ_REQUEST):
                observed.append(frame)
        self.assertEqual(observed, packets[:512] + [READ_REQUEST])
        drained = self.wait_for(
            lambda: self.row_with("A", lambda r: r["command_queued"] == "0" and r["sent_command_samples"] == "512"),
            "Gateway did not count all successful command dispatches",
        )
        self.assertEqual(drained["queue_occupancy"], "0.000000")
        self.assertGreaterEqual(float(drained["mean_queue_delay_ms"]), 2400)
        self.assertTrue(math.isfinite(float(drained["mean_dispatch_processing_ms"])))
        self.assertGreaterEqual(float(drained["mean_dispatch_processing_ms"]), 0)

        def read_full_report():
            data = self.read_udp(central)
            if data and data[5] == 10:
                report = LOAD.unpack(data[HEADER.size:])
                if report[:2] == (512, 512):
                    return report
            return None

        full_report = self.wait_for(read_full_report, "No full queue GatewayLoadReport")
        self.assertIn(full_report[3], {int(r["unix_time_ms"]) for r in self.rows("A")
                                       if r["command_queued"] == "512"})
        self.assertEqual((full_report[2], *full_report[4:]), (0, 0, 0))

    def full_csv_row(self):
        return self.row_with("A", lambda r: r["command_queued"] == "512")

    def test_route_timeout_cancels_queued_command(self):
        central, uav = self.udp(), self.udp()
        central.settimeout(0.1)
        destination = self.gateway("A", central.getsockname()[1], "--test-hold-udp-ms", "9000")
        uav.sendto(HEARTBEAT, destination)

        def telemetry_source():
            try:
                data, sender = central.recvfrom(65535)
            except TimeoutError:
                return None
            return sender if data[5] == 3 else None

        source = self.wait_for(telemetry_source, "Gateway did not forward heartbeat")
        central.sendto(pack(4, "A", 1, COMMAND_LONG), source)
        queued = self.wait_for(
            lambda: self.row_with("A", lambda r: r["command_queued"] == "1"),
            "Command did not enter the queue",
        )
        expired = self.wait_for(
            lambda: self.row_with("A", lambda r: int(r["unix_time_ms"]) > int(queued["unix_time_ms"])
                                  and r["command_queued"] == "0"),
            "Expired UAV route did not release queue capacity",
        )
        self.assertEqual((expired["sent_command_samples"], expired["mean_queue_delay_ms"]), ("0", ""))

    def test_stale_reports_do_not_keep_gateway_alive(self):
        udp_port, _, central_log = self.central(["A", "B", "C"])
        gateway = self.udp()

        def send(kind, sequence, payload=b"", session=4):
            gateway.sendto(pack(kind, "A", 0, payload, sequence, session), (LOCAL, udp_port))

        session_registered = False
        fresh = LOAD.pack(3, 512, 0, 0, 0, 0)
        malformed = LOAD.pack(513, 512, 0, 0, 0, 0)
        older = LOAD.pack(9, 512, 0, 0, 0, 0)
        sequence = 100

        def fresh_load_received():
            nonlocal session_registered, sequence
            if not session_registered:
                send(1, 1)
                self.wait_for(lambda: "Gateway A registered" in central_log.read_text(),
                              "Central did not register test Gateway")
                session_registered = True
            sequence += 3
            send(2, sequence - 2)
            send(10, sequence, fresh)
            send(10, sequence - 1, older)
            send(10, sequence + 1, malformed)
            send(10, sequence + 2, older, session=99)
            return "queue[A]=3/512" in central_log.read_text()

        self.wait_for(fresh_load_received, "Central did not keep the valid in-session report")
        self.assertNotIn("queue[A]=9/512", central_log.read_text())
        self.assertNotIn("queue[A]=513/512", central_log.read_text())

        # The regular heartbeat remains fresh while the last load sample ages out.
        def load_expired():
            send(2, sequence + 50)
            stats = [line for line in central_log.read_text().splitlines() if "[Central STATS]" in line]
            return "gwA=UP" in stats[-1] and "queue[A]=-" in stats[-1]

        self.wait_for(load_expired, "Central kept expired load despite receiving no new sample")

        def gateway_offline():
            send(10, sequence + 100, fresh)
            stats = [line for line in central_log.read_text().splitlines() if "[Central STATS]" in line]
            return "gwA=DOWN" in stats[-1] and "queue[A]=-" in stats[-1]

        self.wait_for(gateway_offline, "Metric traffic kept Gateway online after heartbeat stopped")

        accepted = list(self.read_rows("metrics/central_gateway_load_*.csv"))
        self.assertTrue(accepted)
        self.assertTrue(all(row["session_id"] == "4" and row["command_queued"] == "3" for row in accepted))

    def test_load_steps_match_central_csv(self):
        central_port, tcp_port, log = self.central(["A"])
        destination = self.gateway("A", central_port, "--test-hold-udp-ms", "9000")
        uav = self.udp()
        client = self.stack.enter_context(socket.create_connection((LOCAL, tcp_port), timeout=2))
        self.wait_for(lambda: "Client #1 connected" in log.read_text(), "Client was not accepted")
        uav.sendto(HEARTBEAT, destination)
        self.assertEqual(self.receive_tcp(client, len(HEARTBEAT)), HEARTBEAT)
        last = 0
        for level in (0, 32, 128, 256, 384, 512):
            uav.sendto(HEARTBEAT, destination)
            for sent in range(last, level, 8):
                client.sendall(COMMAND_LONG * min(8, level - sent))
                time.sleep(0.006)
            row = self.wait_for(
                lambda: self.row_with("A", lambda record: int(record["command_queued"]) == level),
                f"Gateway did not reach {level} queued commands", timeout=2,
            )
            key = self.sample_key(row)
            received = self.wait_for(
                lambda: next((item for item in self.read_rows("metrics/central_gateway_load_*.csv")
                              if self.sample_key(item) == key), None),
                f"Central did not record Gateway sample {key}", timeout=2,
            )
            self.assertEqual(int(row["command_capacity"]), 512)
            self.assertEqual(float(row["queue_occupancy"]), level / 512)
            self.compare_load_rows(row, received)
            last = level

    def test_independent_probe_and_queue_controls(self):
        central = self.udp()
        central.settimeout(2)
        gateway = self.gateway("A", central.getsockname()[1], "--test-hold-udp-ms", "9000")
        _, central_peer = central.recvfrom(65535)
        relay = ProbeRelay(self.udp(), gateway)
        relay.thread.start()
        self.stack.callback(relay.close)
        proxy_port = available_port(socket.SOCK_DGRAM)
        config = load_config("proxy.json")
        config["px4"].update(listen_address=LOCAL, listen_port=proxy_port)
        config["position"]["transform"].update(
            world_origin_of_ned_m=[0, 0, 0], world_yaw_of_ned_rad=math.pi / 2, altitude_offset_m=0,
        )
        config["logging"]["metrics_directory"] = "metrics"
        config["coverage"]["zones_file"] = "zones.json"
        config["handover"]["mode"] = "manual"
        config["gateways"] = [config["gateways"][0]]
        config["gateways"][0]["port"] = relay.sock.getsockname()[1]
        shutil.copyfile(ROOT / "config/zones.json", self.directory / "zones.json")
        _, log = self.spawn(ARGS.proxy, "proxy", config)
        self.wait_for(lambda: "Waiting for PX4" in log.read_text(), "Proxy did not start")
        uav = self.udp()
        sequence = 0
        results = {}

        def collect(name, east, delay_ms, discard_even, queued=0):
            nonlocal sequence
            relay.mode = delay_ms, discard_even
            started = time.time_ns() // 1_000_000
            if queued:
                for index in range(queued):
                    central.sendto(pack(4, "A", 1, COMMAND_LONG, index + 1), central_peer)
                    if index % 8 == 0:
                        time.sleep(0.006)
            deadline = time.monotonic() + 3.6
            while time.monotonic() < deadline:
                sequence += 1
                self.fly_sample(uav, (LOCAL, proxy_port), sequence, east, 1)
            recent = [row for row in self.read_rows("metrics/proxy_metrics_*.csv")
                      if int(row["unix_ms"]) >= started + 2400 and row["rtt_mean_ms"]
                      and row["probe_loss_ratio"] and row["position_status"] == "VALID"]
            self.assertTrue(recent, f"No settled Proxy sample for {name}")
            row = recent[-1]
            load = list(self.rows("A"))[-1]
            self.assertEqual(int(load["command_queued"]), queued)
            self.assertAlmostEqual(float(load["queue_occupancy"]), queued / 512)
            results[name] = {
                "proxy_unix_ms": int(row["unix_ms"]), "gateway_unix_ms": int(load["unix_time_ms"]),
                "rssi_dbm": float(row["rssi_dbm"]), "rtt_mean_ms": float(row["rtt_mean_ms"]),
                "probe_loss_ratio": float(row["probe_loss_ratio"]), "probe_n_sent": int(row["probe_n_sent"]),
                "probe_n_ok": int(row["probe_n_ok"]), "q": queued, "Q": int(load["command_capacity"]),
            }

        collect("baseline_10m", 10, 0, False)
        collect("distance_20m", 20, 0, False)
        collect("delay_45ms", 20, 45, False)
        collect("delay_and_discard_even", 20, 45, True)
        collect("queue_64_no_probe_impairment", 20, 0, False, queued=64)
        self.assertAlmostEqual(results["baseline_10m"]["rssi_dbm"], -60, places=3)
        for name, row in results.items():
            if name != "baseline_10m":
                self.assertAlmostEqual(row["rssi_dbm"], -40 - 20 * math.log10(20), places=3)
            self.assertAlmostEqual(row["probe_loss_ratio"], (row["probe_n_sent"] - row["probe_n_ok"]) / row["probe_n_sent"])
        self.assertGreater(results["delay_45ms"]["rtt_mean_ms"], results["distance_20m"]["rtt_mean_ms"] + 30)
        self.assertEqual(results["delay_45ms"]["probe_loss_ratio"], 0)
        self.assertGreater(results["delay_and_discard_even"]["probe_loss_ratio"], 0.25)
        self.assertLess(results["delay_and_discard_even"]["probe_loss_ratio"], 0.75)
        self.assertEqual(results["queue_64_no_probe_impairment"]["probe_loss_ratio"], 0)
        (self.directory / "quality_phases.json").write_text(json.dumps(results, indent=2) + "\n")

    def test_gateway_process_exit_removes_freshness(self):
        central_port, _, log = self.central(["A", "B"])
        self.gateway("A", central_port)
        config = load_config("gateways/gateway_b.json")
        config["proxy_transport"].update(listen_address=LOCAL, listen_port=available_port(socket.SOCK_DGRAM))
        config["central"].update(address=LOCAL, port=central_port)
        config["logging"]["metrics_directory"] = "metrics"
        process, _ = self.spawn(ARGS.gateway, "B", config)
        self.wait_for(lambda: "gwB=UP" in log.read_text() and "queue[B]=0/512" in log.read_text(),
                      "Gateway B did not register and report load")
        process.terminate()
        process.wait(timeout=5)

        def expired():
            last = [line for line in log.read_text().splitlines() if "[Central STATS]" in line][-1]
            return "gwA=UP" in last and "gwB=DOWN" in last and "queue[B]=-" in last

        self.wait_for(expired, "Central did not mark the stopped Gateway as offline and its metric missing")

    def test_short_command_bursts_between_samples(self):
        central, uav = self.udp(), self.udp()
        central.settimeout(0.1)
        destination = self.gateway("A", central.getsockname()[1], "--test-hold-udp-ms", "80")
        uav.sendto(HEARTBEAT, destination)

        def telemetry_source():
            try:
                data, sender = central.recvfrom(65535)
            except TimeoutError:
                return None
            return sender if data[5] == 3 else None

        source = self.wait_for(telemetry_source, "Gateway did not forward heartbeat")
        missed = 0
        for burst in range(1, 7):
            latest = list(self.rows("A"))[-1]
            before = self.wait_for(
                lambda: self.row_with("A", lambda row: row["command_queued"] == "0"
                                      and row["sent_command_samples"] == str((burst - 1) * 12)
                                      and int(row["elapsed_ms"]) > int(latest["elapsed_ms"])),
                "No quiet sample before the burst",
            )
            uav.sendto(HEARTBEAT, destination)
            for index in range(12):
                central.sendto(pack(4, "A", 1, COMMAND_LONG, index + 1), source)
            uav.settimeout(0.01)
            self.wait_for_commands(uav, 12)
            after = self.wait_for(
                lambda: self.row_with("A", lambda row: row["sent_command_samples"] == str(burst * 12)),
                "Gateway did not publish the completed burst",
            )
            during = [row for row in self.rows("A")
                      if int(before["elapsed_ms"]) < int(row["elapsed_ms"]) <= int(after["elapsed_ms"])]
            if all(row["command_queued"] == "0" for row in during):
                missed += 1
        self.assertGreater(missed, 0, "Expected a drained burst between load snapshots")
        (self.directory / "sampling_result.txt").write_text(
            f"bursts=6\nframes_per_burst=12\nbursts_missing_from_q_snapshots={missed}\n")

    def wait_for_commands(self, uav, count):
        remaining = count
        deadline = time.monotonic() + 2
        while remaining and time.monotonic() < deadline:
            if self.read_udp(uav) == COMMAND_LONG:
                remaining -= 1
        self.assertEqual(remaining, 0, "Synthetic UAV did not receive all burst commands")

    def check_variable_gateway_count(self, ids):
        central_port, _, log = self.central(ids)
        endpoints = {gateway: self.gateway(gateway, central_port) for gateway in ids}
        port = available_port(socket.SOCK_DGRAM)
        proxy = load_config("proxy.json")
        proxy["px4"].update(listen_address=LOCAL, listen_port=port)
        proxy["gateways"] = [
            {"id": gateway, "address": LOCAL, "port": endpoint[1]}
            for gateway, endpoint in endpoints.items()
        ]
        proxy["logging"]["metrics_directory"] = "metrics"
        proxy["coverage"]["zones_file"] = "zones.json"
        proxy["handover"].update(mode="manual", initial_gateway=ids[-1])
        proxy["position"]["transform"].update(
            world_origin_of_ned_m=[0, 0, 0], world_yaw_of_ned_rad=math.pi / 2, altitude_offset_m=0,
        )
        zones = load_config("zones.json")
        zones["gateways"] = [
            {"id": gateway, "antenna_position_m": {"x": index, "y": 0, "z": 3.6},
             "coverage_radius_m": 40}
            for index, gateway in enumerate(ids)
        ]
        (self.directory / "zones.json").write_text(json.dumps(zones), encoding="utf-8")
        self.spawn(ARGS.proxy, "proxy", proxy, "--gateway", ids[-1])
        self.wait_for(lambda: list(self.read_rows("metrics/proxy_metrics_*.csv")), "Proxy CSV did not start")
        uav = self.udp()
        for sequence in range(1, 34):
            uav.sendto(local_position(10, sequence, east=3, down=-5, north_velocity=2), (LOCAL, port))
            time.sleep(0.065)

        proxy_rows = list(self.read_rows("metrics/proxy_metrics_*.csv"))
        self.assertEqual({row["gateway_id"] for row in proxy_rows}, set(ids))
        self.assertTrue(all(row["selected"] == str(int(row["gateway_id"] == ids[-1])) for row in proxy_rows))
        for gateway in ids:
            observed = [row for row in proxy_rows if row["gateway_id"] == gateway and row["rtt_mean_ms"]]
            self.assertTrue(observed, f"No probe RTT for {gateway}")
            for row in observed:
                self.assertEqual(row["position_status"], "VALID")
                for field, expected in (("world_x_m", 3), ("world_y_m", 10),
                                        ("world_z_m", 5), ("world_vy_m_s", 2)):
                    self.assertAlmostEqual(float(row[field]), expected)
                self.assertEqual(row["in_range"], "1")

        self.wait_for(
            lambda: all(f"queue[{gateway}]=0/512" in log.read_text() for gateway in ids),
            "Central did not receive all registered Gateway IDs",
        )
        accepted = list(self.read_rows("metrics/central_gateway_load_*.csv"))
        self.assertEqual({row["gateway_id"] for row in accepted}, set(ids))
        keys = [self.sample_key(row) for row in accepted]
        self.assertEqual(len(keys), len(set(keys)))

        def published_rows():
            rows = {self.sample_key(row): row for gateway in ids for row in self.rows(gateway)}
            return rows if rows.keys() >= set(keys) else None

        gateway_rows = self.wait_for(published_rows, "Accepted sample missing from local Gateway CSV")
        for row in accepted:
            self.compare_load_rows(gateway_rows[self.sample_key(row)], row)

        # A causal example for synchronized loopback logs, not a scoring rule.
        match_rows = []
        for proxy_row in proxy_rows:
            if proxy_row["position_status"] != "VALID":
                continue
            timestamp = int(proxy_row["unix_ms"])
            eligible = [
                row for row in accepted if row["gateway_id"] == proxy_row["gateway_id"]
                and 0 <= timestamp - int(row["unix_time_ms"]) <= 3000
                and int(row["received_unix_ms"]) <= timestamp
            ]
            match = max(eligible, key=lambda row: int(row["unix_time_ms"]), default=None)
            if match:
                match_rows.append((proxy_row["unix_ms"], proxy_row["sysid"], *self.sample_key(match),
                                   match["unix_time_ms"], match["received_unix_ms"],
                                   timestamp - int(match["unix_time_ms"])))
        self.assertEqual({row[2] for row in match_rows}, set(ids))
        with (self.directory / "causal_sync.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(("proxy_unix_ms", "sysid", "gateway_id", "session_id", "report_seq",
                             "gateway_unix_ms", "central_received_unix_ms", "source_age_ms"))
            writer.writerows(match_rows)

    def test_one_custom_gateway(self):
        self.check_variable_gateway_count(["GW07"])

    def test_four_custom_gateways(self):
        self.check_variable_gateway_count(["GW07", "B002", "C003", "D004"])

    def test_rejects_invalid_gateway_identifiers(self):
        gateway = load_config("gateways/gateway_a.json")
        gateway["gateway_id"] = "GW007"
        job, log = self.spawn(ARGS.gateway, "long-id", gateway)
        self.assertEqual(job.wait(timeout=8), 1)
        self.assertIn("1 to 4 bytes", log.read_text())

        proxy = load_config("proxy.json")
        proxy["gateways"].append(proxy["gateways"][1])
        job, log = self.spawn(ARGS.proxy, "duplicate-id", proxy)
        self.assertEqual(job.wait(timeout=8), 1)
        self.assertIn("Invalid or duplicate gateway ID: B", log.read_text())

    def handover_stack(self, *, gateway_options=None, **handover):
        ids = ["A", "B", "C"]
        central_port, tcp_port, central_log = self.central(ids, **handover)
        options = gateway_options or {}
        endpoints = {key: self.gateway(key, central_port, *options.get(key, ())) for key in ids}
        port = available_port(socket.SOCK_DGRAM)
        config = load_config("proxy.json")
        config["px4"].update(listen_address=LOCAL, listen_port=port)
        config["position"]["transform"].update(
            world_origin_of_ned_m=[0, 0, 0], world_yaw_of_ned_rad=math.pi / 2, altitude_offset_m=0,
        )
        config["logging"]["metrics_directory"] = "metrics"
        config["coverage"]["zones_file"] = "zones.json"
        for peer in config["gateways"]:
            peer["port"] = endpoints[peer["id"]][1]
        shutil.copyfile(ROOT / "config/zones.json", self.directory / "zones.json")
        _, proxy_log = self.spawn(ARGS.proxy, "proxy", config)
        self.wait_for(lambda: "Waiting for PX4" in proxy_log.read_text(), "Proxy did not start")
        client = self.stack.enter_context(socket.create_connection((LOCAL, tcp_port), timeout=2))
        self.wait_for(lambda: "Client #1 connected" in central_log.read_text(), "Client did not connect")
        px4 = self.udp()
        return central_log, proxy_log, client, px4, (LOCAL, port)

    @staticmethod
    def fly_sample(px4, endpoint, seq, east, east_velocity, *, north=0):
        px4.sendto(HEARTBEAT, endpoint)
        px4.sendto(local_position(north, seq, east=east, down=-3.6, east_velocity=east_velocity), endpoint)
        time.sleep(0.055)

    def test_saw_handover_through_proxy_gateway_central(self):
        central_log, proxy_log, client, px4, endpoint = self.handover_stack(
            mode="saw", saw={"hysteresis_score": 0.05, "time_to_trigger_ms": 1000},
        )
        for seq in range(1, 75):
            self.fly_sample(px4, endpoint, seq, 24, 0 if seq < 24 else 5)
            if seq < 38:
                self.assertNotIn("SAW requested", central_log.read_text())
        self.wait_for(lambda: "Handover confirmed: SYSID=1 -> Gateway B" in central_log.read_text(),
                      "Central did not receive the handover ACK")
        self.assertEqual(central_log.read_text().count("SAW requested: SYSID=1 -> Gateway B"), 1)
        self.assertIn("[HANDOVER] Central: A -> B", proxy_log.read_text())
        client.sendall(COMMAND_LONG)
        px4.settimeout(0.05)
        self.wait_for_commands(px4, 1)
        rows = list(self.read_rows("metrics/central_proxy_metrics_*.csv"))
        self.assertTrue(any(r["gateway_id"] == "C" and r["in_range"] == "0" and not r["rt_est_s"] for r in rows))
        self.assertTrue(any(r["gateway_id"] == "A" and r["in_range"] == "1" and not r["rt_est_s"] for r in rows))
        self.assertTrue(any(r["gateway_id"] == "B" and r["active_gateway"] == "B" and r["rtt_mean_ms"] for r in rows))

    def test_mdp_v2_table_and_transaction(self):
        policy = self.directory / "fixture_policy.json"
        # At x=24 and east velocity 5, A is in RSSI bin 1 and RT bin 0.
        # B is in RSSI bin 1 and RT bin 2. The table chooses B for both overlap states.
        policy.write_text(json.dumps({
            "version":"pbl3-exogenous-v2", "step_ms":500, "gateways":["A","B","C"],
            "parameters":{"gamma":0.9,"lambda_ho":0.2},
            "rssi_edges_dbm":[-73.33333333333333,-56.666666666666664],
            "rt_edges_s":[10/3,20/3],
            "policy":[{"serving":"A","x":[4,6,0],"action":"B"},
                      {"serving":"B","x":[4,6,0],"action":"B"}],
        }), encoding="utf-8")
        central_log, proxy_log, _, px4, endpoint = self.handover_stack(
            mode="mdp", mdp={"policy_file":policy.name,"minimum_hold_ms":1500},
        )
        for seq in range(1,90):
            self.fly_sample(px4,endpoint,seq,24,0 if seq<15 else 5)
        central = central_log.read_text()
        self.assertIn("reason=incomplete_metrics",central)
        self.assertIn("serving=A x=4,6,0 action=B reason=table",central)
        self.assertEqual(central.count("MDP v2 requested: SYSID=1 -> Gateway B"),1)
        self.assertIn("Handover confirmed: SYSID=1 -> Gateway B",central)
        self.assertIn("[HANDOVER] Central: A -> B",proxy_log.read_text())

    def test_mdp_v3_blackout_and_emergency_without_fixed_hold(self):
        policy = self.directory / "fixture_v3.json"
        policy.write_text(json.dumps({
            "version":"pbl3-blackout-v3","step_ms":500,"gateways":["A","B","C"],
            "parameters":{"gamma":.9,"epsilon":.05,"p2":.4,"blackout_after_ack_ms":1200},
            "rssi_edges_dbm":[-76,-66,-56],"rt_edges_s":[1,2.5,5],
            "policy":[{"serving":serving,"blk":blk,"x":[7,8,0],"action":"B"}
                      for serving in "AB" for blk in (0,1)],
        }),encoding="utf-8")
        log, proxy, _, px4, endpoint = self.handover_stack(
            mode="mdp",mdp={"policy_file":policy.name,"minimum_hold_ms":600000},
        )
        for seq in range(1,32):
            self.fly_sample(px4,endpoint,seq,24,5)
        self.assertIn("serving=A blk=0 x=7,8,0 action=B reason=table",log.read_text())
        self.assertIn("serving=B blk=1",log.read_text())
        for seq in range(32,58):
            self.fly_sample(px4,endpoint,seq,0,0)
        self.assertIn("Handover confirmed: SYSID=1 -> Gateway A",log.read_text())
        self.assertIn("[HANDOVER] Central: B -> A",proxy.read_text())

    def test_default_configs_use_mdp_v3_for_handover(self):
        log, proxy, _, px4, endpoint = self.handover_stack(mode=None)
        for seq in range(1,63):
            east = 10 if seq < 22 else 48
            px4.sendto(HEARTBEAT, endpoint)
            px4.sendto(local_position(0, seq, east=east, down=-25, east_velocity=5), endpoint)
            time.sleep(.055)
        central = log.read_text()
        self.assertIn("mode=mdp", central)
        self.assertIn("serving=A blk=0 x=0,8,0 action=B reason=table", central)
        self.assertIn("Handover confirmed: SYSID=1 -> Gateway B", central)
        self.assertIn("Handover=CENTRAL", proxy.read_text())

    def mdp_load_stay_case(self, **load_settings):
        policy = self.directory / "fixture_load.json"
        policy.write_text(json.dumps({
            "version":"pbl3-blackout-v3","step_ms":500,"gateways":["A","B","C"],
            "parameters":{"gamma":.9,"epsilon":.2,"p2":.4,"blackout_after_ack_ms":8},
            "rssi_edges_dbm":[-76,-66,-56],"rt_edges_s":[1,2.5,5],
            "policy":[{"serving":serving,"blk":blk,"x":x,"action":serving,
                       "action_values":{serving:2., "B" if serving=="A" else "A":other}}
                      for serving in ("A","B") for blk in (0,1)
                      for x,other in (([7,8,0],1.99),([6,8,0],1.95))],
        }),encoding="utf-8")
        log, proxy, client, px4, endpoint = self.handover_stack(
            mode="mdp",mdp={"policy_file":policy.name,"load_tiebreak_q_margin":.02,**load_settings},
            gateway_options={"A":("--test-hold-udp-ms","15000")},
        )
        for seq in range(1,31):
            self.fly_sample(px4,endpoint,seq,24,5)
        self.assertIn("x=7,8,0 action=A reason=table",log.read_text())
        self.assertNotIn("Handover confirmed",log.read_text())

        for seq in range(31,49):
            self.fly_sample(px4,endpoint,seq,30,5)
        client.sendall(COMMAND_LONG * 128)
        self.wait_for(lambda: any(r["gateway_id"]=="A" and int(r["command_queued"])>=128
                                  for r in self.read_rows("metrics/central_gateway_load_*.csv")),
                      "Central did not receive Gateway A's high load")
        for seq in range(49,68):
            self.fly_sample(px4,endpoint,seq,30,5)
        self.assertIn("x=6,8,0 action=A reason=table",log.read_text())
        self.assertNotIn("Handover confirmed",log.read_text())

        for seq in range(68,114):
            self.fly_sample(px4,endpoint,seq,24,5)
        return log.read_text(), proxy.read_text()

    def test_mdp_load_breaks_only_near_ties(self):
        log,proxy = self.mdp_load_stay_case()
        self.assertRegex(log,r"x=7,8,0 action=A reason=table [^\r\n]*load_blocked=stay")
        self.assertNotIn("reason=load_tiebreak",log)
        self.assertNotIn("Handover confirmed:",log)
        self.assertNotIn("[HANDOVER] Central:",proxy)

    def test_mdp_load_can_leave_only_when_enabled(self):
        log,proxy = self.mdp_load_stay_case(load_tiebreak_may_leave_serving=True,
                                          load_tiebreak_min_load_gap=0,load_tiebreak_cooldown_ms=0)
        self.assertIn("x=7,8,0 action=B reason=load_tiebreak",log)
        self.assertIn("table_action=A q_gap=0.01 table_load=0.25 selected_load=0",log)
        self.assertEqual(log.count("Handover confirmed:"),1)
        self.assertIn("[HANDOVER] Central: A -> B",proxy)

    def test_mdp_load_selects_between_two_departure_targets(self):
        policy = self.directory / "fixture_load_targets.json"
        policy.write_text(json.dumps({
            "version":"pbl3-blackout-v3","step_ms":500,"gateways":["A","B","C"],
            "parameters":{"gamma":.9,"epsilon":.2,"p2":.4,"blackout_after_ack_ms":8},
            "rssi_edges_dbm":[-76,-66,-56],"rt_edges_s":[1,2.5,5],
            "policy":[{"serving":serving,"blk":blk,"x":[8,8,8],"action":action,"action_values":scores}
                      for serving,action,scores in (("A","B",{"A":1.9,"B":2.,"C":1.99}),
                                                    ("C","C",{"A":1.9,"B":1.9,"C":2.}))
                      for blk in (0,1)],
        }),encoding="utf-8")
        log,proxy,client,px4,endpoint = self.handover_stack(
            mode="mdp",mdp={"policy_file":policy.name,"load_tiebreak_q_margin":.02,"load_tiebreak_cooldown_ms":0},
            gateway_options={"B":("--test-hold-udp-ms","15000")},
        )
        for seq in range(1,25):
            self.fly_sample(px4,endpoint,seq,48,5)
        self.assertIn("Handover confirmed: SYSID=1 -> Gateway B",log.read_text())
        client.sendall(COMMAND_LONG * 128)
        self.wait_for(lambda: any(r["gateway_id"]=="B" and int(r["command_queued"])>=128
                                  for r in self.read_rows("metrics/central_gateway_load_*.csv")),
                      "Central did not receive Gateway B's high load")
        for seq in range(25,49):
            self.fly_sample(px4,endpoint,seq,0,0)
        self.assertIn("Handover confirmed: SYSID=1 -> Gateway A",log.read_text())
        for seq in range(49,74):
            self.fly_sample(px4,endpoint,seq,30,0,north=-18)
        self.assertIn("x=8,8,8 action=C reason=load_tiebreak",log.read_text())
        self.assertIn("table_action=B q_gap=0.01 table_load=0.25 selected_load=0",log.read_text())
        self.assertIn("[HANDOVER] Central: A -> C",proxy.read_text())

    def test_rssi_handover_uses_db_margin_and_ttt(self):
        central_log, proxy_log, _, px4, endpoint = self.handover_stack(mode="rssi")
        for seq in range(1, 116):
            # Initially B's gain is under 5 dB. At x=39 m it is over 5 dB.
            self.fly_sample(px4, endpoint, seq, 33 if seq < 64 else 39, 0)
            if seq < 79:
                self.assertNotIn("RSSI requested", central_log.read_text())
        self.assertIn("Handover confirmed: SYSID=1 -> Gateway B", central_log.read_text())
        self.assertIn("[HANDOVER] Central: A -> B", proxy_log.read_text())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wine", help="Wine executable when running Windows builds on Linux")
    parser.add_argument("--gateway", type=Path, default=ROOT / "bin/gateway.exe")
    parser.add_argument("--central", type=Path, default=ROOT / "bin/central.exe")
    parser.add_argument("--proxy", type=Path, default=ROOT / "bin/udp_proxy.exe")
    parser.add_argument("--evidence-dir", type=Path, help="Copy per-test logs to a new directory")
    ARGS, unittest_args = parser.parse_known_args()
    if ARGS.evidence_dir:
        ARGS.evidence_dir.mkdir(parents=True, exist_ok=False)
    unittest.main(argv=[__file__, *unittest_args], verbosity=2)
