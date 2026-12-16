"""Deterministic UDP fault-injection relay between udp_proxy and a gateway."""

import argparse
import heapq
import json
import random
import socket
import time
from pathlib import Path


def load_schedule(path: Path) -> list[dict]:
    phases = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(phases, list):
        raise ValueError("Schedule must be a JSON list of phase objects")
    normalized = []
    for item in phases:
        normalized.append({
            "start_s": float(item["start_s"]),
            "end_s": float(item["end_s"]),
            "delay_ms": float(item.get("delay_ms", 0.0)),
            "loss_rate": float(item.get("loss_rate", 0.0)),
            "label": str(item.get("label", "")),
        })
    return normalized


def active_fault(elapsed_s: float, schedule: list[dict], default_delay_ms: float, default_loss_rate: float):
    for phase in schedule:
        if phase["start_s"] <= elapsed_s < phase["end_s"]:
            return phase["delay_ms"], phase["loss_rate"], phase["label"]
    return default_delay_ms, default_loss_rate, "baseline"


def run_relay(
    listen_host: str,
    listen_port: int,
    target_host: str,
    target_port: int,
    delay_ms: float,
    loss_rate: float,
    direction: str,
    seed: int,
    schedule: list[dict],
):
    target = (target_host, target_port)
    rng = random.Random(seed)
    scheduled = []
    seq = 0
    proxy_addr = None
    started = time.monotonic()
    last_phase = None

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((listen_host, listen_port))
        sock.settimeout(0.005)
        print(
            f"[RELAY] Listening {listen_host}:{listen_port} -> {target_host}:{target_port} "
            f"(direction={direction}, seed={seed})",
            flush=True,
        )

        while True:
            now = time.monotonic()
            elapsed = now - started
            cur_delay_ms, cur_loss, cur_label = active_fault(elapsed, schedule, delay_ms, loss_rate)
            phase_key = (cur_delay_ms, cur_loss, cur_label)
            if phase_key != last_phase:
                print(
                    f"[RELAY] t={elapsed:.2f}s phase={cur_label or 'default'} "
                    f"one_way_delay={cur_delay_ms:.1f}ms loss={cur_loss * 100:.1f}%",
                    flush=True,
                )
                last_phase = phase_key

            while scheduled and scheduled[0][0] <= now:
                _, _, packet, dest = heapq.heappop(scheduled)
                sock.sendto(packet, dest)

            try:
                packet, addr = sock.recvfrom(65535)
            except (TimeoutError, ConnectionResetError):
                continue

            if addr != target:
                proxy_addr = addr
                dest = target
                apply_fault = direction in ("both", "up")
            elif proxy_addr is not None:
                dest = proxy_addr
                apply_fault = direction in ("both", "down")
            else:
                continue

            if apply_fault and cur_loss > 0.0 and rng.random() < cur_loss:
                continue

            send_at = now + (cur_delay_ms / 1000.0 if apply_fault and cur_delay_ms > 0.0 else 0.0)
            if send_at <= now:
                sock.sendto(packet, dest)
            else:
                seq += 1
                heapq.heappush(scheduled, (send_at, seq, packet, dest))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, default=14571)
    parser.add_argument("--target-host", default="127.0.0.1")
    parser.add_argument("--target-port", type=int, default=14561)
    parser.add_argument("--delay-ms", type=float, default=0.0, help="One-way delay in ms (RTT adds 2x if direction=both)")
    parser.add_argument("--loss-rate", type=float, default=0.0, help="Packet drop probability in [0.0, 1.0]")
    parser.add_argument("--direction", choices=("both", "up", "down"), default="both")
    parser.add_argument("--seed", type=int, default=1, help="PRNG seed for reproducible packet loss")
    parser.add_argument("--schedule", type=Path, help="Optional JSON schedule file for time-varying faults")
    args = parser.parse_args()

    schedule = load_schedule(args.schedule) if args.schedule else []
    try:
        run_relay(
            args.listen_host,
            args.listen_port,
            args.target_host,
            args.target_port,
            args.delay_ms,
            args.loss_rate,
            args.direction,
            args.seed,
            schedule,
        )
    except KeyboardInterrupt:
        print("\n[RELAY] Stopped.", flush=True)


if __name__ == "__main__":
    main()
