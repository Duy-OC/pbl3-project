"""Audit dynamic two-state LoS/NLoS against recorded SITL and synthetic truth poses."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path

from benchmark_mdp import read_geometry
from evaluate_los_nlos import ROOT, log_distance_rssi
from mdp_handover import GATEWAYS
from replay_los_nlos import classify, ulog_positions


def inside(point, box):
    return all(lo <= x <= hi for x, (lo, hi) in zip(point, box))


def face_hit(start, end, box):
    """Check segment intersections with all six faces, independently of slab clipping."""
    if inside(start, box) or inside(end, box):
        return True
    delta = tuple(b - a for a, b in zip(start, end))
    for axis, faces in enumerate(box):
        if delta[axis] == 0:
            continue
        for face in faces:
            ratio = (face - start[axis]) / delta[axis]
            if 0 <= ratio <= 1 and all(
                lo <= start[i] + ratio * delta[i] <= hi for i, (lo, hi) in enumerate(box) if i != axis
            ):
                return True
    return False


def truth_label(point, antenna, boxes):
    if point is None or any(inside(point, box) for box in boxes.values()):
        return None
    return "nlos" if any(face_hit(point, antenna, box) for box in boxes.values()) else "los"


def label_data(point, antenna, label, model):
    if label is None:
        return None, None, None
    loss = 15 if label == "nlos" else 0
    covered = int(math.dist(point[:2], antenna[:2]) <= 40)
    signal = log_distance_rssi(math.dist(point, antenna), model) - loss
    return covered, loss, signal


def fingerprint(path):
    with path.open("rb") as file:
        return {"file": path.name, "sha256": hashlib.file_digest(file, "sha256").hexdigest()}


def synthetic_poses(path):
    with path.open(newline="", encoding="utf-8") as file:
        seen_runs = set()
        for run, group in itertools.groupby(csv.DictReader(file), key=lambda row: row["run_id"]):
            if run in seen_runs:
                raise ValueError(f"Repeated block for synthetic run {run}")
            seen_runs.add(run)
            for step, row in enumerate(group):
                if int(row["step"]) != step or float(row["elapsed_s"]) != step * 0.5:
                    raise ValueError(f"Invalid synthetic clock in {run}")
                point = tuple(float(row[f"{axis}_m"]) for axis in "xyz")
                if not all(map(math.isfinite, point)):
                    raise ValueError("Synthetic truth pose must be finite")
                labels = tuple((row[f"{g}_label"], int(row[f"{g}_loss_db"]), float(row[f"{g}_rssi_dbm"]))
                               for g in GATEWAYS)
                yield "synthetic", run, float(row["elapsed_s"]), point, point, labels


class Timeline:
    def __init__(self):
        self.previous = {}
        self.stats = defaultdict(Counter)
        self.changes = []

    def sample(self, source, run, gateway, position_source, t, label, in_range, maximum_gap):
        key = (source, run, gateway, position_source)
        counts = self.stats[source, position_source, gateway]
        last = self.previous.pop(key, None)
        if label is None:
            counts["unknown"] += 1
            return
        counts[label] += 1
        if in_range:
            counts[f"{label}_in_coverage"] += 1
        self.previous[key] = t, label, in_range
        if last is None:
            return
        duration = t - last[0]
        if duration <= 0:
            raise ValueError(f"Non-increasing position timestamp: {key}")
        if duration > maximum_gap + 1e-9:
            counts["gaps_excluded"] += 1
            return
        counts[f"{last[1]}_interval_seconds"] += duration
        if label != last[1]:
            counts["transitions"] += 1
            within = bool(in_range and last[2])
            counts["transitions_within_coverage"] += within
            self.changes.append({"source": source, "run": run, "gateway": gateway, "position_source": position_source,
                                 "time_s": t, "from": last[1], "to": label, "both_in_coverage": within})


def audit(samples, ulog, synthetic, geometry, config, output):
    antennas, model, boxes = geometry
    fixed = {g["id"]: g["synthetic_channel"] for g in config["gateways"]}
    if any(fixed[g] not in ("los", "nlos") for g in GATEWAYS):
        raise ValueError("Expected a LoS or NLoS fixed control label for every Gateway")
    timeline = Timeline()
    comparison = defaultdict(Counter)
    with output.joinpath("los_timeline.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("source", "run", "t_s", "gateway", "estimated_x_m", "estimated_y_m", "estimated_z_m",
                         "truth_x_m", "truth_y_m", "truth_z_m", "estimate_in_range", "truth_in_range",
                         "geometry_label", "geometry_loss_db", "geometry_rssi_dbm", "fixed_label", "fixed_loss_db",
                         "fixed_rssi_dbm", "truth_label", "truth_loss_db", "truth_rssi_dbm", "obstacles_hit"))
        for source, run, t, pose, exact, supplied in samples:
            for index, (gateway, antenna) in enumerate(zip(GATEWAYS, antennas)):
                label, hits = classify(pose, antenna, boxes)
                ground = truth_label(exact, antenna, boxes)
                covered, loss, rssi = label_data(pose, antenna, label, model)
                truth_covered, truth_loss, truth_rssi = label_data(exact, antenna, ground, model)
                control_loss = 15 if fixed[gateway] == "nlos" else 0
                reference_rssi = rssi + loss - control_loss if label is not None else None
                counts = comparison[source, gateway]
                if label and ground:
                    counts[f"estimate_{label}_truth_{ground}"] += 1
                    counts["paired_in_coverage"] += bool(covered and truth_covered)
                    counts["paired_in_coverage_mismatch"] += bool(covered and truth_covered and label != ground)
                slab_truth, _ = classify(exact, antenna, boxes)
                if ground or slab_truth:
                    counts["geometry_cross_checks"] += 1
                    counts["slab_face_disagreements"] += ground != slab_truth
                if supplied:
                    source_label, source_loss, source_rssi = supplied[index]
                    if (ground != source_label or truth_loss != source_loss
                            or truth_rssi is None or not math.isclose(truth_rssi, source_rssi, abs_tol=1e-10)):
                        raise ValueError(f"Synthetic truth geometry or attenuation mismatch in {run}, {t}, {gateway}")
                writer.writerow((source, run, t, gateway, *(pose or ("",) * 3), *(exact or ("",) * 3),
                                 covered, truth_covered, label, loss, rssi, fixed[gateway], control_loss,
                                 reference_rssi, ground, truth_loss, truth_rssi, "|".join(hits)))
                gap = 0.1 if source == "ulog" else 0.5
                timeline.sample(source, run, gateway, "estimate", t, label, covered, gap)
                timeline.sample(source, run, gateway, "ground_truth", t, ground, truth_covered, gap)
    summary = {
        "sources": [fingerprint(p) for p in (ulog, synthetic, ROOT / "simulation/worlds/map_PBL3.sdf",
                                            ROOT / "config/proxy.json", ROOT / "config/zones.json",
                                            ROOT / "scripts/analyze_los_timeline.py", ROOT / "scripts/replay_los_nlos.py")],
        "los_db": 0, "nlos_db": 15, "max_interval_gap_s": {"ulog": 0.1, "synthetic": 0.5},
        "time_series": [{"source": source, "pose_source": pose, "gateway": g, **counts}
                        for (source, pose, g), counts in sorted(timeline.stats.items())],
        "comparisons": [{"source": source, "gateway": g, **counts}
                        for (source, g), counts in sorted(comparison.items())],
        "label_changes": timeline.changes,
    }
    output.joinpath("los_summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                                                  encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ulog", type=Path)
    parser.add_argument("synthetic_evaluation_csv", type=Path)
    parser.add_argument("output_dir", type=Path, help="Create a new directory for evidence")
    args = parser.parse_args()
    try:
        config = json.loads((ROOT / "config/proxy.json").read_text())
        historical = (
            ("ulog", args.ulog.stem, int(t) * 1e-6, pose, truth, None)
            for _, t, pose, _, truth in ulog_positions(args.ulog, config, 100_000)
        )
        geometry = read_geometry()
        args.output_dir.mkdir(parents=True)
        audit(itertools.chain(historical, synthetic_poses(args.synthetic_evaluation_csv)), args.ulog,
              args.synthetic_evaluation_csv, geometry, config, args.output_dir)
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
