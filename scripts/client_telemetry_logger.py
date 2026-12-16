"""End-to-end MAVLink TCP client logger for telemetry gaps, loss, and RTT."""

import argparse
import csv
import json
import math
import socket
import time
from collections import deque
from pathlib import Path

from pymavlink.dialects.v20 import common as mavlink2


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = math.ceil((pct / 100.0) * len(ordered)) - 1
    idx = max(0, min(idx, len(ordered) - 1))
    return ordered[idx]


def run_logger(
    host: str,
    port: int,
    sysid: int,
    compid: int,
    client_sysid: int,
    duration_s: float,
    probe_interval_ms: int,
    probe_timeout_ms: int,
    gap_threshold_ms: float,
    run_id: str,
    out_dir: Path,
):
    out_dir.mkdir(parents=True, exist_ok=True)
    telem_path = out_dir / f"{run_id}_telemetry.csv"
    rtt_path = out_dir / f"{run_id}_rtt.csv"
    summary_path = out_dir / f"{run_id}_summary.json"

    mav = mavlink2.MAVLink(None, srcSystem=client_sysid, srcComponent=190)

    rx_packets = 0
    missed_packets = 0
    last_seq = None
    last_rx_mono = None
    gaps_ms: list[float] = []
    gaps_over_threshold = 0

    probe_seq = 0
    probe_sent = 0
    probe_ok = 0
    probe_timeout = 0
    rtt_samples_ms: list[float] = []
    # Map param_index (0..15) -> deque of (probe_seq, sent_mono, sent_unix_ms, sent_elapsed_ms)
    pending_probes: dict[int, deque] = {idx: deque() for idx in range(16)}

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(5.0)
    print(f"[CLIENT] Connecting to Central TCP {host}:{port} (target sysid={sysid})...", flush=True)
    sock.connect((host, port))
    sock.settimeout(0.02)
    print(f"[CLIENT] Connected. Logging to {out_dir}", flush=True)

    started_mono = time.monotonic()
    next_probe_mono = started_mono if probe_interval_ms > 0 else float("inf")

    with (
        telem_path.open("w", newline="", encoding="utf-8") as tf,
        rtt_path.open("w", newline="", encoding="utf-8") as rf,
    ):
        telem_writer = csv.writer(tf)
        telem_writer.writerow(
            ["unix_ms", "elapsed_ms", "sysid", "compid", "msgid", "msg_name", "mav_seq", "missed_before", "gap_ms"]
        )
        rtt_writer = csv.writer(rf)
        rtt_writer.writerow(
            ["probe_seq", "param_index", "sent_unix_ms", "sent_elapsed_ms", "ack_unix_ms", "rtt_ms", "status"]
        )

        try:
            while True:
                now_mono = time.monotonic()
                elapsed_s = now_mono - started_mono
                if duration_s > 0 and elapsed_s >= duration_s:
                    break

                # Expire timed-out probes
                timeout_s = probe_timeout_ms / 1000.0
                for idx, queue in pending_probes.items():
                    while queue and (now_mono - queue[0][1]) >= timeout_s:
                        p_seq, _, s_unix, s_elapsed = queue.popleft()
                        probe_timeout += 1
                        rtt_writer.writerow([p_seq, idx, s_unix, f"{s_elapsed:.2f}", "", "", "TIMEOUT"])

                # Send read-only PARAM_REQUEST_READ probe (never steals Central controller lock)
                if probe_interval_ms > 0 and now_mono >= next_probe_mono:
                    next_probe_mono = now_mono + (probe_interval_ms / 1000.0)
                    p_idx = probe_seq % 16
                    frame = mav.param_request_read_encode(sysid, compid, b"", p_idx).pack(mav)
                    try:
                        sock.sendall(frame)
                        s_unix = int(time.time() * 1000)
                        s_elapsed = (now_mono - started_mono) * 1000.0
                        pending_probes[p_idx].append((probe_seq, now_mono, s_unix, s_elapsed))
                        probe_seq += 1
                        probe_sent += 1
                    except OSError as exc:
                        print(f"[CLIENT] Send probe failed: {exc}", flush=True)
                        break

                try:
                    chunk = sock.recv(4096)
                except TimeoutError:
                    continue
                except OSError as exc:
                    print(f"[CLIENT] Socket closed: {exc}", flush=True)
                    break

                if not chunk:
                    print("[CLIENT] Central closed TCP connection.", flush=True)
                    break

                rx_mono = time.monotonic()
                rx_unix_ms = int(time.time() * 1000)
                rx_elapsed_ms = (rx_mono - started_mono) * 1000.0

                for byte in chunk:
                    msg = mav.parse_char(bytes([byte]))
                    if msg is None:
                        continue
                    msg_sysid = msg.get_srcSystem()
                    if msg_sysid != sysid:
                        continue

                    msgid = msg.get_msgId()
                    msg_name = msg.get_type()
                    seq = msg.get_seq()

                    missed = 0
                    if last_seq is not None:
                        delta = (seq - last_seq) % 256
                        if delta > 1:
                            missed = delta - 1
                            missed_packets += missed
                    last_seq = seq

                    gap_ms_str = ""
                    if last_rx_mono is not None:
                        gap_ms = (rx_mono - last_rx_mono) * 1000.0
                        gaps_ms.append(gap_ms)
                        gap_ms_str = f"{gap_ms:.2f}"
                        if gap_ms > gap_threshold_ms:
                            gaps_over_threshold += 1
                    last_rx_mono = rx_mono
                    rx_packets += 1

                    telem_writer.writerow([
                        rx_unix_ms,
                        f"{rx_elapsed_ms:.2f}",
                        msg_sysid,
                        msg.get_srcComponent(),
                        msgid,
                        msg_name,
                        seq,
                        missed,
                        gap_ms_str,
                    ])

                    if msgid == mavlink2.MAVLINK_MSG_ID_PARAM_VALUE:
                        p_idx = getattr(msg, "param_index", -1)
                        if p_idx in pending_probes and pending_probes[p_idx]:
                            p_seq, s_mono, s_unix, s_elapsed = pending_probes[p_idx].popleft()
                            rtt_ms = (rx_mono - s_mono) * 1000.0
                            rtt_samples_ms.append(rtt_ms)
                            probe_ok += 1
                            rtt_writer.writerow([
                                p_seq,
                                p_idx,
                                s_unix,
                                f"{s_elapsed:.2f}",
                                rx_unix_ms,
                                f"{rtt_ms:.2f}",
                                "OK",
                            ])
        except KeyboardInterrupt:
            print("\n[CLIENT] Stopped by user.", flush=True)
        finally:
            sock.close()

    total_expected = rx_packets + missed_packets
    loss_pct = (missed_packets / total_expected * 100.0) if total_expected > 0 else None
    summary = {
        "run_id": run_id,
        "sysid": sysid,
        "rx_packets": rx_packets,
        "missed_packets": missed_packets,
        "telemetry_loss_pct": round(loss_pct, 4) if loss_pct is not None else None,
        "max_gap_ms": round(max(gaps_ms), 2) if gaps_ms else None,
        "p95_gap_ms": round(percentile(gaps_ms, 95.0), 2) if gaps_ms else None,
        "gaps_over_threshold": gaps_over_threshold,
        "gap_threshold_ms": gap_threshold_ms,
        "probe_sent": probe_sent,
        "probe_ok": probe_ok,
        "probe_timeout": probe_timeout,
        "rtt_mean_ms": round(sum(rtt_samples_ms) / len(rtt_samples_ms), 2) if rtt_samples_ms else None,
        "rtt_p95_ms": round(percentile(rtt_samples_ms, 95.0), 2) if rtt_samples_ms else None,
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("[CLIENT] Summary:", json.dumps(summary, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5760)
    parser.add_argument("--sysid", type=int, default=1, help="Target UAV SYSID")
    parser.add_argument("--compid", type=int, default=1, help="Target UAV COMPID")
    parser.add_argument("--client-sysid", type=int, default=254)
    parser.add_argument("--duration", type=float, default=0.0, help="Seconds to log (0 = until Ctrl+C)")
    parser.add_argument("--probe-interval-ms", type=int, default=200, help="Read-only RTT probe interval (0 = disable)")
    parser.add_argument("--probe-timeout-ms", type=int, default=1000)
    parser.add_argument("--gap-threshold-ms", type=float, default=200.0)
    parser.add_argument("--run-id", default=time.strftime("run_%Y%m%d_%H%M%S"))
    parser.add_argument("--out-dir", type=Path, default=Path("out/client_metrics"))
    args = parser.parse_args()

    run_logger(
        args.host,
        args.port,
        args.sysid,
        args.compid,
        args.client_sysid,
        args.duration,
        args.probe_interval_ms,
        args.probe_timeout_ms,
        args.gap_threshold_ms,
        args.run_id,
        args.out_dir,
    )


if __name__ == "__main__":
    main()
