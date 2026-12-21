"""Fly a world-coordinate waypoint mission through Central TCP (127.0.0.1:5760) using pymavlink."""

import argparse
import json
import math
import socket
import sys
import time
from collections import deque
from pathlib import Path

from pymavlink.dialects.v20 import common as mavlink2

EARTH_RADIUS_M = 6378137.0


def world_to_ned(xw: float, yw: float, zw: float, transform: dict) -> tuple[float, float, float]:
    origin = transform.get("world_origin_of_ned_m", [0.0, 0.0, 0.0])
    yaw = float(transform.get("world_yaw_of_ned_rad", math.pi / 2.0))
    alt_off = float(transform.get("altitude_offset_m", 0.0))
    dx = xw - float(origin[0])
    dy = yw - float(origin[1])
    c = math.cos(yaw)
    s = math.sin(yaw)
    n = c * dx + s * dy
    e = s * dx - c * dy
    d = float(origin[2]) + alt_off - zw
    return n, e, d


def ned_to_world(n: float, e: float, d: float, transform: dict) -> tuple[float, float, float]:
    origin = transform.get("world_origin_of_ned_m", [0.0, 0.0, 0.0])
    yaw = float(transform.get("world_yaw_of_ned_rad", math.pi / 2.0))
    alt_off = float(transform.get("altitude_offset_m", 0.0))
    c = math.cos(yaw)
    s = math.sin(yaw)
    return (
        float(origin[0]) + c * n + s * e,
        float(origin[1]) + s * n - c * e,
        float(origin[2]) + alt_off - d,
    )


class CentralMavClient:
    def __init__(self, host: str, port: int, transform: dict, sysid: int = 1, compid: int = 1):
        self.host = host
        self.port = port
        self.transform = transform
        self.sysid = sysid
        self.compid = compid
        self.sock: socket.socket | None = None
        self.mav = mavlink2.MAVLink(None, srcSystem=255, srcComponent=190)

        self.seen_heartbeat = False
        self.armed = False
        self.landed_state = 0
        self.last_status = ""
        self.ned_pos: tuple[float, float, float] | None = None
        self.world_pos: tuple[float, float, float] | None = None
        self.global_pos: tuple[float, float, float] | None = None
        self.mission_requests: deque[int] = deque()
        self.mission_ack: int | None = None
        self.command_acks: deque[tuple[int, int]] = deque()
        self.reached_seq = -1

        self.rx_packets = 0
        self.missed_packets = 0
        self.last_seq: int | None = None
        self.last_rx_mono: float | None = None
        self.max_gap_ms = 0.0
        self.next_hb_mono = 0.0

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=10.0)
        self.sock.settimeout(0.05)

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def send_msg(self, msg):
        assert self.sock is not None
        self.sock.sendall(msg.pack(self.mav))

    def send_heartbeat(self):
        self.send_msg(
            self.mav.heartbeat_encode(
                mavlink2.MAV_TYPE_GCS,
                mavlink2.MAV_AUTOPILOT_INVALID,
                0,
                0,
                mavlink2.MAV_STATE_ACTIVE,
            )
        )

    def poll(self, record_metrics: bool = False):
        assert self.sock is not None
        now = time.monotonic()
        if now >= self.next_hb_mono:
            self.next_hb_mono = now + 1.0
            self.send_heartbeat()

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

            if record_metrics:
                seq = msg.get_seq()
                if self.last_seq is not None:
                    delta = (seq - self.last_seq) % 256
                    if delta > 1:
                        self.missed_packets += delta - 1
                self.last_seq = seq
                if self.last_rx_mono is not None:
                    gap = (rx_mono - self.last_rx_mono) * 1000.0
                    if gap > self.max_gap_ms:
                        self.max_gap_ms = gap
                self.last_rx_mono = rx_mono
                self.rx_packets += 1

            msgid = msg.get_msgId()
            if msgid == mavlink2.MAVLINK_MSG_ID_HEARTBEAT:
                self.seen_heartbeat = True
                self.armed = bool(msg.base_mode & mavlink2.MAV_MODE_FLAG_SAFETY_ARMED)
            elif msgid == mavlink2.MAVLINK_MSG_ID_STATUSTEXT:
                txt = msg.text
                if isinstance(txt, bytes):
                    txt = txt.decode("utf-8", errors="ignore")
                clean = txt.strip("\x00 \r\n")
                if len(clean) >= 3:
                    self.last_status = clean
            elif msgid == mavlink2.MAVLINK_MSG_ID_LOCAL_POSITION_NED:
                self.ned_pos = (float(msg.x), float(msg.y), float(msg.z))
                self.world_pos = ned_to_world(msg.x, msg.y, msg.z, self.transform)
            elif msgid == mavlink2.MAVLINK_MSG_ID_GLOBAL_POSITION_INT:
                if msg.lat != 0 or msg.lon != 0:
                    self.global_pos = (msg.lat / 1e7, msg.lon / 1e7, msg.relative_alt / 1000.0)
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

    def wait_ready(self, timeout_s: float = 15.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.poll(record_metrics=False)
            if self.seen_heartbeat and self.ned_pos is not None and self.global_pos is not None:
                return
        raise RuntimeError("Chua nhan du HEARTBEAT / LOCAL_POSITION_NED / GLOBAL_POSITION_INT tu PX4 qua Central")

    def build_mission_items(self, waypoints: list[list[float]], include_takeoff: bool = True, speed: float | None = None) -> list[dict]:
        assert self.ned_pos is not None and self.global_pos is not None
        n_cur, e_cur, _ = self.ned_pos
        lat_cur, lon_cur, _ = self.global_pos
        lat0 = lat_cur - math.degrees(n_cur / EARTH_RADIUS_M)
        lon0 = lon_cur - math.degrees(e_cur / (EARTH_RADIUS_M * math.cos(math.radians(lat0))))

        items = []
        if include_takeoff:
            items.append({
                "command": mavlink2.MAV_CMD_NAV_TAKEOFF,
                "frame": mavlink2.MAV_FRAME_GLOBAL_RELATIVE_ALT,
                "autocontinue": 1,
                "param1": 0.0,
                "param2": 0.0,
                "param3": 0.0,
                "param4": 0.0,
                "x": int(round(lat_cur * 1e7)),
                "y": int(round(lon_cur * 1e7)),
                "z": float(waypoints[0][2]),
            })
        if speed is not None and speed > 0:
            items.append({
                "command": mavlink2.MAV_CMD_DO_CHANGE_SPEED,
                "frame": mavlink2.MAV_FRAME_MISSION,
                "autocontinue": 1,
                "param1": 1.0,
                "param2": float(speed),
                "param3": -1.0,
                "param4": 0.0,
                "x": 0,
                "y": 0,
                "z": 0.0,
            })
        for wp in waypoints:
            n, e, d = world_to_ned(float(wp[0]), float(wp[1]), float(wp[2]), self.transform)
            lat = lat0 + math.degrees(n / EARTH_RADIUS_M)
            lon = lon0 + math.degrees(e / (EARTH_RADIUS_M * math.cos(math.radians(lat0))))
            items.append({
                "command": mavlink2.MAV_CMD_NAV_WAYPOINT,
                "frame": mavlink2.MAV_FRAME_GLOBAL_RELATIVE_ALT,
                "autocontinue": 1,
                "param1": 0.0,
                "param2": 1.5,
                "param3": 0.0,
                "param4": 0.0,
                "x": int(round(lat * 1e7)),
                "y": int(round(lon * 1e7)),
                "z": -d,
            })
        return items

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

    def send_command(self, cmd: int, p1=0.0, p2=0.0, p3=0.0, p4=0.0, p5=0.0, p6=0.0, p7=0.0, timeout_s=5.0):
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

    def fly(self, waypoints: list[list[float]], speed: float, timeout_s: float):
        in_air = self.armed and self.landed_state != mavlink2.MAV_LANDED_STATE_ON_GROUND
        items = self.build_mission_items(waypoints, include_takeoff=not in_air, speed=speed)
        self.upload_mission(items)
        if speed > 10.0:
            self.send_msg(self.mav.param_set_encode(self.sysid, self.compid, b"MPC_XY_VEL_MAX", float(speed + 2.0), mavlink2.MAV_PARAM_TYPE_REAL32))
            time.sleep(0.1)
        self.send_msg(self.mav.param_set_encode(self.sysid, self.compid, b"MPC_XY_CRUISE", float(speed), mavlink2.MAV_PARAM_TYPE_REAL32))
        time.sleep(0.2)
        self.send_command(mavlink2.MAV_CMD_DO_CHANGE_SPEED, 1, speed, -1, 0)
        if not self.armed:
            # Leave AUTO.RTL (not armable in PX4) -> switch to HOLD / MISSION before arming.
            self.send_command(mavlink2.MAV_CMD_DO_SET_MODE, 1, 4, 3)  # AUTO.LOITER (Hold)
            time.sleep(0.5)
            last_res = None
            for attempt in range(8):
                if attempt == 3:
                    self.send_command(mavlink2.MAV_CMD_DO_SET_MODE, 1, 4, 4)  # AUTO.MISSION
                    time.sleep(0.4)
                # Use normal arm first; after 5 failed SITL attempts (e.g. drained sim battery), try force-arm.
                force_flag = 21196.0 if attempt >= 5 else 0.0
                last_res = self.send_command(mavlink2.MAV_CMD_COMPONENT_ARM_DISARM, 1, force_flag)
                wait_until = time.monotonic() + 1.2
                while time.monotonic() < wait_until:
                    self.poll(record_metrics=False)
                    if self.armed:
                        break
                if self.armed or last_res == 0:
                    break
            if not self.armed and last_res not in (0, None):
                raise RuntimeError(f"Arm failed (result={last_res}): {self.last_status}")
        time.sleep(0.5)
        start_res = self.send_command(mavlink2.MAV_CMD_MISSION_START, 0, len(items) - 1)
        if start_res not in (0, None):
            self.send_command(mavlink2.MAV_CMD_DO_SET_MODE, 1, 4, 4)
            time.sleep(0.3)
            start_res = self.send_command(mavlink2.MAV_CMD_MISSION_START, 0, len(items) - 1)
            if start_res not in (0, None):
                raise RuntimeError(f"MISSION_START failed (result={start_res}): {self.last_status}")
        # Re-apply target cruise speed after MISSION_START so PX4 uses the exact scenario speed (2/5/10 m/s).
        self.send_command(mavlink2.MAV_CMD_DO_CHANGE_SPEED, 1, speed, -1, 0)

        self.reached_seq = -1
        self.rx_packets = 0
        self.missed_packets = 0
        self.last_seq = None
        self.last_rx_mono = None
        self.max_gap_ms = 0.0

        target = waypoints[-1]
        print("EVENT:MISSION_START", flush=True)
        mission_start_mono = time.monotonic()
        disarmed_since = None
        deadline = mission_start_mono + timeout_s
        while time.monotonic() < deadline:
            self.poll(record_metrics=True)
            if self.reached_seq >= len(items) - 1:
                break
            if self.world_pos is not None and self.reached_seq >= len(items) - 2:
                d_end = math.hypot(self.world_pos[0] - target[0], self.world_pos[1] - target[1])
                if d_end <= 2.5:
                    break
            if (time.monotonic() - mission_start_mono) > 3.0:
                if not self.armed:
                    if disarmed_since is None:
                        disarmed_since = time.monotonic()
                    elif (time.monotonic() - disarmed_since) > 3.0:
                        pos = self.world_pos
                        pos_str = f"({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f})" if pos else "unknown"
                        raise RuntimeError(
                            f"PX4 tu ha canh/disarm giua chung (failsafe) tai {pos_str}, "
                            f"reached={self.reached_seq}/{len(items)-1}, status='{self.last_status}'. "
                            f"Hay khoi dong lai PX4 SITL neu bi treo cam bien (Compass/Battery)."
                        )
                else:
                    disarmed_since = None
        else:
            pos = self.world_pos
            pos_str = f"({pos[0]:.1f}, {pos[1]:.1f}, {pos[2]:.1f})" if pos else "unknown"
            raise RuntimeError(
                f"Timeout cho UAV den waypoint cuoi ({int(timeout_s)}s), vi tri: {pos_str}, "
                f"armed={self.armed}, reached={self.reached_seq}/{len(items)-1}, status='{self.last_status}'"
            )

        print("EVENT:MISSION_END", flush=True)

        total = self.rx_packets + self.missed_packets
        plr = round((self.missed_packets / total) * 100.0, 2) if total > 0 else 0.0
        stats = {
            "packetsIn": total,
            "packetsUnique": self.rx_packets,
            "plrPct": plr,
            "maxGapMs": round(self.max_gap_ms, 1),
        }

        # Return to launch & land so UAV is back inside Gateway A and disarmed for the next run
        self.send_command(mavlink2.MAV_CMD_NAV_RETURN_TO_LAUNCH)
        rtl_deadline = time.monotonic() + 120.0
        while time.monotonic() < rtl_deadline:
            self.poll(record_metrics=False)
            if not self.armed:
                break
        # Leave AUTO.RTL cleanly so the next run can arm immediately
        self.send_command(mavlink2.MAV_CMD_DO_SET_MODE, 1, 4, 3)
        return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5760)
    ap.add_argument("--speed", type=float, required=True)
    ap.add_argument("--waypoints", required=True, help="JSON array of [x,y,z]")
    ap.add_argument("--proxy-config", type=Path, required=True)
    ap.add_argument("--timeout", type=float, default=90.0)
    args = ap.parse_args()

    proxy_cfg = json.loads(args.proxy_config.read_text(encoding="utf-8"))
    transform = proxy_cfg.get("position", {}).get("transform", {})
    waypoints = json.loads(args.waypoints)

    client = CentralMavClient(args.host, args.port, transform)
    try:
        client.connect()
        client.wait_ready(15.0)
        stats = client.fly(waypoints, args.speed, args.timeout)
        print(json.dumps(stats))
    finally:
        client.close()


if __name__ == "__main__":
    main()
