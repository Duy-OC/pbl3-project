"""Audit one experiment's measured packet, probe, route and process events."""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import statistics

KINDS = ("tx", "rx", "probe", "route", "resource")
COVERAGE = ("complete", "partial", "missing")


def text(row, key):
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected nonempty {key}")
    return value


def number(row, key, *, integer=False):
    value = row[key]
    if (type(value) not in ((int,) if integer else (int, float))
            or not math.isfinite(value) or value < 0):
        raise ValueError(f"Expected a finite nonnegative {key}")
    return value


def choice(row, key, allowed):
    value = text(row, key)
    if value not in allowed:
        raise ValueError(f"Invalid {key}: {value}")
    return value


def record_events(lines, run_id):
    unique = {}
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
            kind = choice(event, "kind", KINDS)
            if text(event, "run_id") != run_id:
                raise ValueError("Event belongs to another run")
            number(event, "t_ms")
            event_id = text(event, "event_id")
            if kind in ("tx", "rx"):
                text(event, "packet_id")
                number(event, "payload_bytes", integer=True)
                if kind == "tx":
                    choice(event, "outcome", ("sent", "expected", "send_failed"))
                else:
                    choice(event, "outcome", ("valid", "invalid"))
                    if event["outcome"] == "valid":
                        text(event, "gateway_id")
            elif kind == "probe":
                text(event, "gateway_id")
                outcome = choice(event, "outcome", ("ok", "timeout", "pending", "send_failed"))
                if outcome == "ok":
                    number(event, "rtt_ms")
                elif event.get("rtt_ms") is not None:
                    raise ValueError("RTT requires a valid probe reply")
            elif kind == "route":
                outcome = choice(event, "outcome", ("initial", "confirmed", "recovered", "rejected"))
                text(event, "to_gateway")
                if outcome in ("confirmed", "recovered"):
                    if text(event, "from_gateway") == event["to_gateway"]:
                        raise ValueError("A route change must change Gateway")
            else:
                text(event, "process_session")
                number(event, "cpu_ms")
                number(event, "rss_bytes", integer=True)
            if event_id in unique and unique[event_id] != event:
                raise ValueError("Conflicting rows share event_id")
            unique[event_id] = event
        except (ValueError, KeyError, TypeError, OverflowError) as error:
            raise ValueError(f"Event line {lineno}: {error}") from error
    return sorted(unique.values(), key=lambda row: row["t_ms"])


def packet_metrics(events, observed, duration_ms):
    tx = Counter()
    sizes = {}
    sent = set()
    received = {}
    valid_rows = 0
    for event in events:
        kind = event["kind"]
        if kind not in ("tx", "rx"):
            continue
        packet = event["packet_id"]
        outcome = event["outcome"]
        if kind == "rx" and outcome == "invalid":
            continue
        size = event["payload_bytes"]
        if sizes.setdefault(packet, size) != size:
            raise ValueError(f"Conflicting valid payload sizes for packet {packet}")
        if kind == "tx":
            tx[outcome] += 1
            if outcome == "sent":
                sent.add(packet)
        else:
            valid_rows += 1
            received.setdefault(packet, event)
    tx_complete = observed["tx"] == "complete"
    rx_complete = observed["rx"] == "complete"
    matched = len(sent & received.keys())
    byte_count = sum(event["payload_bytes"] for event in received.values())
    report = {
        "tx_events": dict(tx),
        "unique_sent_observed": len(sent),
        "unique_valid_rx_observed": len(received),
        "duplicate_valid_rx_rows": valid_rows - len(received),
        "matched_observed": matched,
        "rx_bytes_observed": byte_count,
        "plr_percent": (len(sent) - matched) / len(sent) * 100 if tx_complete and rx_complete and sent else None,
        "throughput_bps": byte_count * 8000 / duration_ms if rx_complete else None,
    }
    return report, list(received.values())


def probe_metrics(events, complete):
    by_gateway = defaultdict(list)
    for event in events:
        if event["kind"] == "probe":
            by_gateway[event["gateway_id"]].append(event)
    report = {}
    for gateway, rows in sorted(by_gateway.items()):
        counts = Counter(row["outcome"] for row in rows)
        samples = sorted(row["rtt_ms"] for row in rows if row["outcome"] == "ok")
        resolved = counts["ok"] + counts["timeout"]
        report[gateway] = {
            "outcomes_observed": dict(counts),
            "resolved_observed": resolved,
            "probe_loss_ratio": counts["timeout"] / resolved if complete and resolved else None,
            "rtt_mean_ms": statistics.fmean(samples) if complete and samples else None,
            "rtt_p95_ms": samples[math.ceil(0.95 * len(samples)) - 1] if complete and samples else None,
        }
    return report


def route_metrics(events, received, observed, start_ms, stop_ms, ping_pong_ms):
    routes = [row for row in events if row["kind"] == "route"]
    moves = [row for row in routes if row["outcome"] in ("confirmed", "recovered")]
    if observed["route"] == "complete":
        current = None
        for row in routes:
            if row["outcome"] == "initial":
                if current is not None:
                    raise ValueError("A route restart needs a separately scoped run/window")
                current = row["to_gateway"]
            elif row["outcome"] in ("confirmed", "recovered"):
                if current is not None and current != row["from_gateway"]:
                    raise ValueError("Discontinuous route history within a complete trace")
                current = row["to_gateway"]
    by_gateway = defaultdict(list)
    for row in received:
        by_gateway[row["gateway_id"]].append(row["t_ms"])

    gaps = []
    for index, move in enumerate(moves):
        now = move["t_ms"]
        before = moves[index - 1]["t_ms"] if index else start_ms
        after = moves[index + 1]["t_ms"] if index + 1 < len(moves) else stop_ms
        old_times = by_gateway[move["from_gateway"]]
        new_times = by_gateway[move["to_gateway"]]
        old = bisect_left(old_times, now)
        new = bisect_left(new_times, now)
        gap = None
        if observed["route"] == observed["rx"] == "complete" and (
            old > 0 and old_times[old - 1] >= before and new < len(new_times) and new_times[new] < after
        ):
            gap = new_times[new] - old_times[old - 1]
        gaps.append({
            "event_id": move["event_id"], "outcome": move["outcome"],
            "from_gateway": move["from_gateway"], "to_gateway": move["to_gateway"], "gap_ms": gap,
        })

    ping_pong = sum(
        old["from_gateway"] == new["to_gateway"] and old["to_gateway"] == new["from_gateway"]
        and new["t_ms"] - old["t_ms"] <= ping_pong_ms
        for old, new in zip(moves, moves[1:])
    )
    return {
        "route_outcomes_observed": dict(Counter(row["outcome"] for row in routes)),
        "handover_count": len(moves) if observed["route"] == "complete" else None,
        "ping_pong_count": ping_pong if observed["route"] == "complete" else None,
        "gap_by_handover": gaps,
    }


def resource_metrics(events, complete):
    sessions = defaultdict(list)
    for event in events:
        if event["kind"] == "resource":
            sessions[event["process_session"]].append(event)
    report = {}
    for session, rows in sorted(sessions.items()):
        for previous, current in zip(rows, rows[1:]):
            if current["t_ms"] <= previous["t_ms"] or current["cpu_ms"] < previous["cpu_ms"]:
                raise ValueError(f"Non-monotonic resource counters for {session}")
        wall_ms = rows[-1]["t_ms"] - rows[0]["t_ms"]
        cpu_ms = rows[-1]["cpu_ms"] - rows[0]["cpu_ms"]
        report[session] = {
            "sample_count": len(rows),
            "sampled_rss_peak_bytes": max(row["rss_bytes"] for row in rows),
            "sample_span_ms": wall_ms,
            "cpu_ms_delta": cpu_ms if complete and wall_ms > 0 else None,
            "cpu_percent_of_one_core": cpu_ms / wall_ms * 100 if complete and wall_ms > 0 else None,
        }
    return report


def analyze(manifest, lines):
    if manifest.get("schema_version") != 1:
        raise ValueError("Expected manifest schema_version 1")
    run_id = text(manifest, "run_id")
    start = number(manifest, "start_ms")
    stop = number(manifest, "stop_ms")
    if start >= stop:
        raise ValueError("Expected a nonempty [start_ms, stop_ms) window")
    ping_pong_ms = number(manifest, "ping_pong_ms")
    observed = {key: choice(manifest["captures"], key, COVERAGE) for key in KINDS}
    selected = []
    for event in record_events(lines, run_id):
        if observed[event["kind"]] == "missing":
            raise ValueError(f"Events supplied for a missing capture: {event['kind']}")
        if start <= event["t_ms"] < stop:
            selected.append(event)
    packets, received = packet_metrics(selected, observed, stop - start)
    return {
        "run_id": run_id, "start_ms": start, "stop_ms": stop, "captures": observed,
        "packets": packets,
        "probe_by_gateway": probe_metrics(selected, observed["probe"] == "complete"),
        "routes": route_metrics(selected, received, observed, start, stop, ping_pong_ms),
        "resources": resource_metrics(selected, observed["resource"] == "complete"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("events", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        with args.events.open(encoding="utf-8") as source:
            result = analyze(manifest, source)
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output, indent=2, allow_nan=False)
            output.write("\n")
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
