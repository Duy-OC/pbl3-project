"""Summarize a SITL packet capture and its matching Central transaction trace."""

import argparse
import csv
import json
from pathlib import Path
from statistics import median

from mdp_handover_v2 import transaction_trace


def summarize(directory):
    endpoints = {"sent": {}, "received": {}}
    with (directory / "endpoint.csv").open(newline="") as capture:
        for row in csv.DictReader(capture):
            endpoints[row["direction"]].setdefault(int(row["time_boot_ms"]), int(row["steady_ns"]))
    sent = endpoints["sent"]
    matches = sent.keys() & endpoints["received"].keys()
    arrivals = sorted(endpoints["received"][key] for key in matches)
    gaps = [(end - start) / 1_000_000 for start, end in zip(arrivals, arrivals[1:])]
    moves = transaction_trace(directory / "handover.csv")
    ping_pong = 0
    last = {}
    for move in moves:
        previous = last.get(move["sysid"])
        if (
            previous and move["source"] is not None
            and previous["source"] == move["target"]
            and previous["target"] == move["source"]
            and move["confirmed_us"] - previous["confirmed_us"] <= 5_000_000
        ):
            ping_pong += 1
        last[move["sysid"]] = move
    return {
        "sent": len(sent),
        "received_matching": len(matches),
        "received_unmatched": len(endpoints["received"].keys() - sent.keys()),
        "missing": len(sent) - len(matches),
        "plr": (len(sent) - len(matches)) / len(sent) if sent else None,
        "receive_gap_median_ms": median(gaps) if gaps else None,
        "receive_gap_max_ms": max(gaps) if gaps else None,
        "confirmed_handovers": len(moves),
        "ping_pong_5s": ping_pong,
        "handovers": moves,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps({trial.name: summarize(trial) for trial in args.trials}, indent=2))


if __name__ == "__main__":
    main()
