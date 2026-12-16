"""Automated multi-run experiment orchestrator for PX4-Gazebo handover evaluation."""

import argparse
import csv
import json
import math
import socket
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

from pymavlink.dialects.v20 import common as mavlink2

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "out" / "experiments"
HANDOVER_DIR = ROOT / "docs" / "ketquahandover"
RESULTS_FILE = OUT_DIR / "results.json"
HANDOVER_RESULTS_FILE = HANDOVER_DIR / "results.json"
STATUS_FILE = OUT_DIR / "status.json"
STOP_FLAG = OUT_DIR / "stop.flag"
EARTH_RADIUS_M = 6378137.0

ALGO_CONFIGS = {
    "A1": ("RSSI + H + TTT", ROOT / "config" / "central_a1_rssi.json"),
    "A2": ("SAW + H + TTT", ROOT / "config" / "central_a2_saw.json"),
    "A3": ("Reward tức thời", ROOT / "config" / "central_a3_immediate.json"),
    "A4": ("MDP v3", ROOT / "config" / "central_a4_mdp.json"),
}


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = math.ceil((pct / 100.0) * len(ordered)) - 1
    idx = max(0, min(idx, len(ordered) - 1))
    return ordered[idx]


def write_status(
    running: bool,
    scenario: str,
    algo: str,
    current_run: int,
    total_runs: int,
    phase: str,
    message: str,
):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "running": running,
        "scenario": scenario,
        "algo": algo,
        "current_run": current_run,
        "total_runs": total_runs,
        "phase": phase,
        "message": message,
        "updated_ms": int(time.time() * 1000),
    }
    STATUS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_results() -> dict:
    for path in (HANDOVER_RESULTS_FILE, RESULTS_FILE):
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {"scenarios": {}}


def save_results(data: dict, scenario: str | None = None):
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_FILE.write_text(payload, encoding="utf-8")
    HANDOVER_DIR.mkdir(parents=True, exist_ok=True)
    HANDOVER_RESULTS_FILE.write_text(payload, encoding="utf-8")
    if scenario:
        sc_dir = HANDOVER_DIR / scenario
        sc_dir.mkdir(parents=True, exist_ok=True)
        sc_data = data.get("scenarios", {}).get(scenario, {})
        (sc_dir / "results.json").write_text(
            json.dumps({"scenario": scenario, "algos": sc_data}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def latlon_to_local_m(lat: float, lon: float, home_lat: float, home_lon: float) -> tuple[float, float]:
    d_lat = math.radians(lat - home_lat)
    d_lon = math.radians(lon - home_lon)
    x_east = d_lon * EARTH_RADIUS_M * math.cos(math.radians(home_lat))
    y_north = d_lat * EARTH_RADIUS_M
    return x_east, y_north


def load_qgc_plan(plan_path: Path) -> tuple[float, list[dict], tuple[float, float]]:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    mission = plan.get("mission", {})
    cruise_speed = float(mission.get("cruiseSpeed", 5.0))
    home = mission.get("plannedHomePosition") or [47.397742, 8.545594, 488]
    home_lat = float(home[0])
    home_lon = float(home[1])
    raw_items = mission.get("items", [])
    items = []
    for item in raw_items:
        if item.get("type") != "SimpleItem":
            continue
        params = item.get("params", [0, 0, 0, 0, 0, 0, 0])
        lat = float(params[4]) if params[4] is not None else 0.0
        lon = float(params[5]) if params[5] is not None else 0.0
        alt = float(params[6]) if params[6] is not None else float(item.get("Altitude", 25.0))
        items.append({
            "command": int(item["command"]),
            "frame": int(item.get("frame", mavlink2.MAV_FRAME_GLOBAL_RELATIVE_ALT)),
            "autocontinue": 1 if item.get("autoContinue", True) else 0,
            "param1": float(params[0] or 0.0),
            "param2": float(params[1] or 0.0),
            "param3": float(params[2] or 0.0),
            "param4": float(params[3] or 0.0),
            "x": int(round(lat * 1e7)),
            "y": int(round(lon * 1e7)),
            "z": alt,
        })
    if not items:
        raise ValueError(f"Plan has no mission items: {plan_path}")
    return cruise_speed, items, (home_lat, home_lon)


def prepare_central_config(base_cfg_path: Path, run_dir: Path) -> Path:
    cfg = json.loads(base_cfg_path.read_text(encoding="utf-8"))
    handover = cfg.get("handover", {})
    if "mdp" in handover and "policy_file" in handover["mdp"]:
        policy_rel = Path(handover["mdp"]["policy_file"])
        if not policy_rel.is_absolute():
            handover["mdp"]["policy_file"] = str((base_cfg_path.parent / policy_rel).resolve())
    cfg["logging"] = {
        "metrics_directory": str((run_dir / "central_metrics").resolve()),
        "handover_trace_file": str((run_dir / "handover_trace.csv").resolve()),
        "level": "info",
        "record_handover_events": True,
    }
    out_cfg = run_dir / "central.json"
    out_cfg.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return out_cfg


def parse_handover_trace(trace_path: Path, ping_pong_window_ms: float = 5000.0) -> dict:
    if not trace_path.exists():
        return {"requests": 0, "confirmed": 0, "ping_pong": 0, "route_update_ms": []}
    requests: dict[int, tuple[int, str]] = {}
    confirmed_events: list[tuple[int, str]] = []
    route_update_ms: list[float] = []

    with trace_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            event = row.get("event", "")
            us = int(row["steady_us"])
            gw = row["gateway_id"]
            ho_id = int(row.get("handover_id", "0") or 0)
            if event == "request" and ho_id > 0:
                requests[ho_id] = (us, gw)
            elif event == "confirmed" and ho_id > 0:
                confirmed_events.append((us, gw))
                if ho_id in requests:
                    route_update_ms.append((us - requests[ho_id][0]) / 1000.0)

    ping_pong = 0
    for idx in range(1, len(confirmed_events)):
        prev_us, prev_gw = confirmed_events[idx - 1]
        cur_us, cur_gw = confirmed_events[idx]
        if idx >= 2 and cur_gw == confirmed_events[idx - 2][1]:
            if (cur_us - prev_us) / 1000.0 <= ping_pong_window_ms:
                ping_pong += 1

    return {
        "requests": len(requests),
        "confirmed": len(confirmed_events),
        "ping_pong": ping_pong,
        "route_update_ms": route_update_ms,
    }


class MavlinkMissionClient:
    """Connects to Central TCP 5760, uploads .plan, flies mission, and records telemetry/RTT."""

    def __init__(self, host: str, port: int, sysid: int = 1, compid: int = 1, home_lat: float = 47.397742, home_lon: float = 8.545594):
        self.host = host
        self.port = port
        self.sysid = sysid
        self.compid = compid
        self.home_lat = home_lat
        self.home_lon = home_lon
        self.mav = mavlink2.MAVLink(None, srcSystem=255, srcComponent=190)
        self.sock: socket.socket | None = None

        self.pos_x_m: float | None = None
        self.pos_y_m: float | None = None
        self.has_global_pos = False

        self.rx_packets = 0
        self.missed_packets = 0
        self.last_seq: int | None = None
        self.last_rx_mono: float | None = None
        self.gaps_ms: list[float] = []

        self.probe_seq = 0
        self.probe_sent = 0
        self.probe_ok = 0
        self.probe_timeout = 0
        self.rtt_samples_ms: list[float] = []
        self.pending_probes: dict[int, deque] = {idx: deque() for idx in range(16)}
        self.next_probe_mono = 0.0

        self.mission_requests: deque[int] = deque()
        self.mission_ack: int | None = None
        self.command_acks: deque[tuple[int, int]] = deque()
        self.reached_seq: int = -1
        self.landed_state: int = 0
        self.saw_in_air = False
        self.armed = False
        self.seen_heartbeat = False

    def connect(self, timeout_s: float = 15.0):
        deadline = time.monotonic() + timeout_s
        last_err = None
        while time.monotonic() < deadline:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(2.0)
                sock.connect((self.host, self.port))
                sock.settimeout(0.02)
                self.sock = sock
                return
            except OSError as exc:
                last_err = exc
                time.sleep(0.3)
        raise RuntimeError(f"Cannot connect to Central TCP {self.host}:{self.port}: {last_err}")

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None

    def send_msg(self, msg):
        assert self.sock is not None
        self.sock.sendall(msg.pack(self.mav))

    def poll(self, record_metrics: bool = True):
        assert self.sock is not None
        now_mono = time.monotonic()

        if record_metrics:
            for idx, q in self.pending_probes.items():
                while q and (now_mono - q[0][1]) >= 1.0:
                    q.popleft()
                    self.probe_timeout += 1

            if now_mono >= self.next_probe_mono:
                self.next_probe_mono = now_mono + 0.2
                p_idx = self.probe_seq % 16
                self.send_msg(self.mav.param_request_read_encode(self.sysid, self.compid, b"", p_idx))
                self.pending_probes[p_idx].append((self.probe_seq, now_mono))
                self.probe_seq += 1
                self.probe_sent += 1

        try:
            chunk = self.sock.recv(4096)
        except TimeoutError:
            return
        if not chunk:
            raise RuntimeError("Central closed TCP connection")

        rx_mono = time.monotonic()
        for b in chunk:
            msg = self.mav.parse_char(bytes([b]))
            if msg is None:
                continue
            if msg.get_srcSystem() != self.sysid:
                continue

            msgid = msg.get_msgId()
            if record_metrics:
                seq = msg.get_seq()
                if self.last_seq is not None:
                    delta = (seq - self.last_seq) % 256
                    if delta > 1:
                        self.missed_packets += delta - 1
                self.last_seq = seq
                if self.last_rx_mono is not None:
                    self.gaps_ms.append((rx_mono - self.last_rx_mono) * 1000.0)
                self.last_rx_mono = rx_mono
                self.rx_packets += 1

            if msgid == mavlink2.MAVLINK_MSG_ID_HEARTBEAT:
                self.seen_heartbeat = True
                self.armed = bool(msg.base_mode & mavlink2.MAV_MODE_FLAG_SAFETY_ARMED)
            elif msgid == mavlink2.MAVLINK_MSG_ID_PARAM_VALUE and record_metrics:
                p_idx = getattr(msg, "param_index", -1)
                if p_idx in self.pending_probes and self.pending_probes[p_idx]:
                    _, s_mono = self.pending_probes[p_idx].popleft()
                    self.rtt_samples_ms.append((rx_mono - s_mono) * 1000.0)
                    self.probe_ok += 1
            elif msgid in (mavlink2.MAVLINK_MSG_ID_MISSION_REQUEST, mavlink2.MAVLINK_MSG_ID_MISSION_REQUEST_INT):
                self.mission_requests.append(int(msg.seq))
            elif msgid == mavlink2.MAVLINK_MSG_ID_MISSION_ACK:
                self.mission_ack = int(msg.type)
            elif msgid == mavlink2.MAVLINK_MSG_ID_COMMAND_ACK:
                self.command_acks.append((int(msg.command), int(msg.result)))
            elif msgid == mavlink2.MAVLINK_MSG_ID_MISSION_ITEM_REACHED:
                self.reached_seq = max(self.reached_seq, int(msg.seq))
            elif msgid == mavlink2.MAVLINK_MSG_ID_EXTENDED_SYS_STATE:
                self.landed_state = int(msg.landed_state)
                if self.landed_state == mavlink2.MAV_LANDED_STATE_IN_AIR:
                    self.saw_in_air = True
            elif msgid == mavlink2.MAVLINK_MSG_ID_GLOBAL_POSITION_INT:
                if msg.lat != 0 or msg.lon != 0:
                    self.pos_x_m, self.pos_y_m = latlon_to_local_m(
                        msg.lat / 1e7, msg.lon / 1e7, self.home_lat, self.home_lon
                    )
                    self.has_global_pos = True
            elif msgid == mavlink2.MAVLINK_MSG_ID_LOCAL_POSITION_NED and not self.has_global_pos:
                self.pos_x_m = float(msg.y)
                self.pos_y_m = float(msg.x)

    def wait_heartbeat(self, timeout_s: float = 15.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.poll(record_metrics=False)
            if self.seen_heartbeat:
                return
        raise RuntimeError("No HEARTBEAT from UAV via Central (check PX4/Proxy/Gateways)")

    def upload_mission(self, items: list[dict], timeout_s: float = 20.0):
        self.mission_ack = None
        self.mission_requests.clear()
        self.send_msg(self.mav.mission_clear_all_encode(self.sysid, self.compid))
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and self.mission_ack is None:
            self.poll(record_metrics=False)

        self.mission_ack = None
        self.mission_requests.clear()
        self.send_msg(self.mav.mission_count_encode(self.sysid, self.compid, len(items)))
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.poll(record_metrics=False)
            while self.mission_requests:
                seq = self.mission_requests.popleft()
                if 0 <= seq < len(items):
                    it = items[seq]
                    self.send_msg(
                        self.mav.mission_item_int_encode(
                            self.sysid,
                            self.compid,
                            seq,
                            it["frame"],
                            it["command"],
                            0,
                            it["autocontinue"],
                            it["param1"],
                            it["param2"],
                            it["param3"],
                            it["param4"],
                            it["x"],
                            it["y"],
                            it["z"],
                        )
                    )
            if self.mission_ack is not None:
                if self.mission_ack != mavlink2.MAV_MISSION_ACCEPTED:
                    raise RuntimeError(f"Mission upload rejected: ack={self.mission_ack}")
                return
        raise RuntimeError("Mission upload timed out")

    def send_command(self, cmd: int, p1=0.0, p2=0.0, p3=0.0, p4=0.0, p5=0.0, p6=0.0, p7=0.0, timeout_s=6.0):
        self.command_acks.clear()
        self.send_msg(self.mav.command_long_encode(self.sysid, self.compid, cmd, 0, p1, p2, p3, p4, p5, p6, p7))
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.poll(record_metrics=False)
            while self.command_acks:
                ack_cmd, result = self.command_acks.popleft()
                if ack_cmd == cmd:
                    return result
        return None

    def fly_mission(self, items: list[dict], cruise_speed: float, run_timeout_s: float = 180.0, on_tick=None):
        self.upload_mission(items)
        self.send_command(mavlink2.MAV_CMD_DO_CHANGE_SPEED, 1, cruise_speed, -1, 0)
        res = self.send_command(mavlink2.MAV_CMD_COMPONENT_ARM_DISARM, 1)
        if res not in (0, None):
            raise RuntimeError(f"Arm failed: result={res}")
        self.send_command(mavlink2.MAV_CMD_MISSION_START, 0, len(items) - 1)

        self.reached_seq = -1
        self.saw_in_air = False
        self.next_probe_mono = time.monotonic()
        next_tick_mono = time.monotonic()
        last_item = len(items) - 1
        deadline = time.monotonic() + run_timeout_s
        while time.monotonic() < deadline:
            if STOP_FLAG.exists():
                raise KeyboardInterrupt("Stopped via stop.flag")
            self.poll(record_metrics=True)
            now_mono = time.monotonic()
            if on_tick is not None and now_mono >= next_tick_mono:
                next_tick_mono = now_mono + 0.25
                on_tick(self)
            # Mission finishes when last item is reached or UAV lands after being in air
            if self.reached_seq >= last_item and self.landed_state == mavlink2.MAV_LANDED_STATE_ON_GROUND:
                break
            if self.saw_in_air and not self.armed and self.landed_state == mavlink2.MAV_LANDED_STATE_ON_GROUND:
                break
        else:
            self.send_command(mavlink2.MAV_CMD_NAV_RETURN_TO_LAUNCH)
            raise RuntimeError("Mission timed out; triggered RTL")


def terminate_process(proc: subprocess.Popen | None):
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=4)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)


def aggregate_runs(runs: list[dict]) -> dict:
    if not runs:
        return {}
    n = len(runs)
    total_ho = sum(r["ho_count"] for r in runs)
    total_pp = sum(r["ping_pong"] for r in runs)
    total_req = sum(r["ho_requests"] for r in runs)
    total_fail = sum(r["ho_fail"] for r in runs)
    losses = [r["loss_pct"] for r in runs if r["loss_pct"] is not None]
    max_gaps = [r["max_gap_ms"] for r in runs if r["max_gap_ms"] is not None]
    rtts = [r["rtt_p95_ms"] for r in runs if r["rtt_p95_ms"] is not None]
    return {
        "runs": n,
        "ho_per_flight": round(total_ho / n, 3),
        "ping_pong_pct": round((total_pp / total_ho) * 100.0, 2) if total_ho > 0 else None,
        "ho_fail_pct": round((total_fail / total_req) * 100.0, 2) if total_req > 0 else None,
        "loss_pct": round(sum(losses) / len(losses), 3) if losses else None,
        "gap_p95_ms": round(percentile(max_gaps, 95.0), 2) if max_gaps else None,
        "rtt_p95_ms": round(percentile(rtts, 95.0), 2) if rtts else None,
        "per_run": runs,
    }


def next_run_number(algo_dir: Path, existing_runs: list[dict]) -> int:
    max_num = 0
    for item in existing_runs:
        try:
            max_num = max(max_num, int(item.get("run", 0)))
        except (TypeError, ValueError):
            pass
    if algo_dir.exists():
        for entry in algo_dir.iterdir():
            if entry.is_dir() and entry.name.startswith("run_"):
                suffix = entry.name[4:]
                if suffix.isdigit():
                    max_num = max(max_num, int(suffix))
    return max_num + 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, choices=("K1", "K2", "K3", "K4a", "K4b"))
    parser.add_argument("--algo", required=True, choices=("A1", "A2", "A3", "A4", "ALL"))
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--run-timeout", type=float, default=180.0)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5760)
    args = parser.parse_args()

    if STOP_FLAG.exists():
        STOP_FLAG.unlink()

    algo_list = ["A1", "A2", "A3", "A4"] if args.algo == "ALL" else [args.algo]
    cruise_speed, items, (home_lat, home_lon) = load_qgc_plan(args.plan)

    central_exe = ROOT / "bin" / "central.exe"
    relay_script = ROOT / "scripts" / "udp_fault_relay.py"
    k3_schedule = ROOT / "config" / "k3_schedule.json"

    cur_algo = algo_list[0]
    session_runs = 0

    try:
        for algo_id in algo_list:
            cur_algo = algo_id
            algo_name, base_cfg = ALGO_CONFIGS[algo_id]

            # Preserve previous results for (scenario, algo_id) and append new runs
            algo_dir = HANDOVER_DIR / args.scenario / algo_id
            algo_dir.mkdir(parents=True, exist_ok=True)

            results = load_results()
            prev_algo = results.get("scenarios", {}).get(args.scenario, {}).get(algo_id, {})
            prev_per_run = prev_algo.get("per_run", [])
            prev_ho_points = prev_algo.get("handover_points", [])
            completed_runs: list[dict] = list(prev_per_run) if isinstance(prev_per_run, list) else []
            handover_points: list[dict] = list(prev_ho_points) if isinstance(prev_ho_points, list) else []
            start_run_num = next_run_number(algo_dir, completed_runs)
            session_runs = 0

            for idx in range(1, args.repeats + 1):
                if STOP_FLAG.exists():
                    raise KeyboardInterrupt("Stopped by user")

                run_num = start_run_num + idx - 1
                run_dir = algo_dir / f"run_{run_num:02d}"
                run_dir.mkdir(parents=True, exist_ok=True)
                run_cfg = prepare_central_config(base_cfg, run_dir)

                write_status(
                    True, args.scenario, algo_id, idx, args.repeats,
                    "starting", f"[{args.scenario} · {algo_name}] Lượt {idx}/{args.repeats}: Khởi động Central ({algo_id})..."
                )

                # Ensure no stale central.exe is holding port 14700/5760
                subprocess.run(["taskkill", "/F", "/IM", "central.exe"], capture_output=True)
                central_log = (run_dir / "central.log").open("wb")
                central_proc = subprocess.Popen(
                    [str(central_exe), "--config", str(run_cfg)],
                    cwd=str(ROOT),
                    stdout=central_log,
                    stderr=subprocess.STDOUT,
                )
                relay_proc = None
                relay_log = None
                if args.scenario == "K3":
                    relay_log = (run_dir / "relay.log").open("wb")
                    relay_proc = subprocess.Popen(
                        [sys.executable, str(relay_script), "--schedule", str(k3_schedule), "--seed", str(run_num)],
                        cwd=str(ROOT),
                        stdout=relay_log,
                        stderr=subprocess.STDOUT,
                    )

                client = MavlinkMissionClient(args.host, args.port, home_lat=home_lat, home_lon=home_lon)
                seen_ho_ids: set[int] = set()
                flight_path: list[list[float]] = []
                last_live_flush = 0.0
                trace_path = run_dir / "handover_trace.csv"

                def sync_live_handovers(mc: MavlinkMissionClient, force: bool = False):
                    nonlocal last_live_flush
                    added = False
                    if mc.pos_x_m is not None and mc.pos_y_m is not None:
                        px = round(mc.pos_x_m, 2)
                        py = round(mc.pos_y_m, 2)
                        if not flight_path or math.hypot(px - flight_path[-1][0], py - flight_path[-1][1]) >= 0.8:
                            flight_path.append([px, py])
                    if trace_path.exists():
                        try:
                            with trace_path.open("r", encoding="utf-8", newline="") as tf:
                                for row in csv.DictReader(tf):
                                    if row.get("event") != "confirmed":
                                        continue
                                    ho_id = int(row.get("handover_id", "0") or 0)
                                    if ho_id <= 0 or ho_id in seen_ho_ids:
                                        continue
                                    seen_ho_ids.add(ho_id)
                                    handover_points.append({
                                        "run": run_num,
                                        "algo": algo_id,
                                        "gateway": row.get("gateway_id", ""),
                                        "handover_id": ho_id,
                                        "x": round(mc.pos_x_m, 2) if mc.pos_x_m is not None else None,
                                        "y": round(mc.pos_y_m, 2) if mc.pos_y_m is not None else None,
                                        "t_ms": int(time.time() * 1000),
                                    })
                                    added = True
                        except Exception:
                            pass
                    now_t = time.monotonic()
                    if added or force or (now_t - last_live_flush >= 0.6):
                        last_live_flush = now_t
                        cur_res = load_results()
                        cur_res["live_uav"] = {
                            "scenario": args.scenario,
                            "algo": algo_id,
                            "run": run_num,
                            "x": round(mc.pos_x_m, 2) if mc.pos_x_m is not None else None,
                            "y": round(mc.pos_y_m, 2) if mc.pos_y_m is not None else None,
                            "path": flight_path,
                            "updated_ms": int(time.time() * 1000),
                        }
                        algo_entry = cur_res.setdefault("scenarios", {}).setdefault(args.scenario, {}).setdefault(algo_id, {
                            "name": algo_name,
                            "plan": str(args.plan),
                        })
                        algo_entry["handover_points"] = handover_points
                        if flight_path:
                            algo_entry["last_flight_path"] = flight_path
                        algo_entry["updated_ms"] = int(time.time() * 1000)
                        save_results(cur_res, args.scenario)

                try:
                    time.sleep(1.2)
                    client.connect(timeout_s=15.0)
                    write_status(
                        True, args.scenario, algo_id, idx, args.repeats,
                        "waiting_uav", f"[{args.scenario} · {algo_name}] Lượt {idx}/{args.repeats}: Chờ PX4 heartbeat..."
                    )
                    client.wait_heartbeat(timeout_s=20.0)
                    write_status(
                        True, args.scenario, algo_id, idx, args.repeats,
                        "flying", f"[{args.scenario} · {algo_name}] Lượt {idx}/{args.repeats}: Đang bay theo {args.plan.name}..."
                    )
                    client.fly_mission(items, cruise_speed, run_timeout_s=args.run_timeout, on_tick=sync_live_handovers)
                    sync_live_handovers(client, force=True)
                finally:
                    client.close()
                    terminate_process(central_proc)
                    terminate_process(relay_proc)
                    central_log.close()
                    if relay_log:
                        relay_log.close()

                trace = parse_handover_trace(trace_path)
                total_pkts = client.rx_packets + client.missed_packets
                loss_pct = (client.missed_packets / total_pkts * 100.0) if total_pkts > 0 else None
                max_gap = max(client.gaps_ms) if client.gaps_ms else None
                rtt_p95 = percentile(client.rtt_samples_ms, 95.0)
                ho_fail = max(0, trace["requests"] - trace["confirmed"])

                run_summary = {
                    "run": run_num,
                    "ho_count": trace["confirmed"],
                    "ho_requests": trace["requests"],
                    "ho_fail": ho_fail,
                    "ping_pong": trace["ping_pong"],
                    "loss_pct": round(loss_pct, 3) if loss_pct is not None else None,
                    "max_gap_ms": round(max_gap, 2) if max_gap is not None else None,
                    "rtt_p95_ms": round(rtt_p95, 2) if rtt_p95 is not None else None,
                    "rx_packets": client.rx_packets,
                    "missed_packets": client.missed_packets,
                }
                completed_runs.append(run_summary)
                session_runs += 1

                results = load_results()
                results.pop("live_uav", None)
                results.setdefault("scenarios", {}).setdefault(args.scenario, {})[algo_id] = {
                    "name": algo_name,
                    "plan": str(args.plan),
                    "updated_ms": int(time.time() * 1000),
                    **aggregate_runs(completed_runs),
                    "handover_points": handover_points,
                    "last_flight_path": flight_path,
                }
                save_results(results, args.scenario)

        done_msg = (
            f"Hoàn tất toàn bộ kịch bản {args.scenario} (A1→A4, {args.repeats} lượt/thuật toán)."
            if args.algo == "ALL"
            else f"Hoàn tất {args.repeats}/{args.repeats} lượt cho {args.scenario} · {ALGO_CONFIGS[args.algo][0]}."
        )
        write_status(
            False, args.scenario, cur_algo, args.repeats, args.repeats,
            "done", done_msg
        )
    except KeyboardInterrupt:
        write_status(
            False, args.scenario, cur_algo, session_runs, args.repeats,
            "stopped", f"Đã dừng ở {cur_algo} · lượt {session_runs}/{args.repeats}."
        )
    except Exception as exc:
        write_status(
            False, args.scenario, cur_algo, session_runs, args.repeats,
            "error", f"Lỗi ({cur_algo}): {exc}"
        )
        raise


if __name__ == "__main__":
    main()
