"""Replay recorded PX4/Gazebo positions through PBL3's two-state geometry model."""

import argparse
from bisect import bisect_left
import csv
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from evaluate_los_nlos import ROOT, building_boxes, intersects, log_distance_rssi

AXES = "xyz"


def finite_point(values):
    point = tuple(map(float, values))
    return point if all(map(math.isfinite, point)) else None


def proxy_positions(path):
    """Yield one pose per SYSID/sample, despite the Proxy CSV's per-Gateway rows."""
    by_sample = {}
    with path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            time = int(row["elapsed_ms"]) * 1000
            sysid = int(row["sysid"])
            status = row["position_status"]
            if status not in {"VALID", "NO_POSITION", "STALE", "TRANSFORM_NOT_CONFIGURED"}:
                raise ValueError(f"Unexpected Proxy position status: {status}")
            if status == "VALID":
                point = finite_point(row[f"world_{axis}_m"] for axis in AXES)
                if point is None:
                    raise ValueError("Nonfinite pose in a VALID Proxy sample")
            else:
                point = None
            key = sysid, time
            info = (point, status, row["unix_ms"])
            if key not in by_sample:
                by_sample[key] = (info, set())
            previous, gateways = by_sample[key]
            if previous != info or row["gateway_id"] in gateways:
                raise ValueError("Conflicting poses or repeated Gateway rows in one Proxy run")
            gateways.add(row["gateway_id"])
    previous_time = {}
    for (sysid, time), ((point, status, _), _) in by_sample.items():
        if time <= previous_time.get(sysid, -1):
            raise ValueError("Proxy elapsed_ms must increase within each SYSID and run")
        previous_time[sysid] = time
        yield sysid, time, point, status, None


def interpolate_reference(reference, timestamps, time, max_gap_us):
    index = bisect_left(timestamps, time)
    if index < len(timestamps) and timestamps[index] == time:
        low, high = index, index
        fraction = 0
    elif 0 < index < len(timestamps):
        low, high = index - 1, index
        span = timestamps[high] - timestamps[low]
        if span > max_gap_us:
            return None
        fraction = (time - timestamps[low]) / span
    else:
        return None
    # PX4 publishes Gazebo ground truth as local NED in this log.
    ned = finite_point(
        (1 - fraction) * reference[axis][low] + fraction * reference[axis][high] for axis in AXES
    )
    return (ned[1], ned[0], -ned[2]) if ned else None


def ulog_positions(path, config, reference_gap_us):
    try:
        from pyulog import ULog
    except ImportError as error:
        raise ValueError("ULog replay requires pyulog") from error
    log = ULog(str(path), ["vehicle_local_position", "vehicle_local_position_groundtruth"])
    source = log.get_dataset("vehicle_local_position").data
    reference = log.get_dataset("vehicle_local_position_groundtruth").data
    times = reference["timestamp"]
    transform = config["position"]["transform"]
    if transform["type"] != "configured_ned_to_world":
        raise ValueError("ULog replay requires a configured NED-to-world transform")
    yaw = transform["world_yaw_of_ned_rad"]
    c, s = math.cos(yaw), math.sin(yaw)
    x0, y0, z0 = transform["world_origin_of_ned_m"]
    z0 += transform.get("altitude_offset_m", 0)
    sysid = config["px4"]["expected_sysid"]
    previous = -1
    for index, stamp in enumerate(source["timestamp"]):
        time = int(stamp)
        if time <= previous:
            raise ValueError("ULog position timestamps are not strictly increasing")
        previous = time
        ned = finite_point(source[axis][index] for axis in AXES)
        point = None
        if ned and source["xy_valid"][index] and source["z_valid"][index]:
            n, e, d = ned
            point = finite_point((x0 + c * n + s * e, y0 + s * n - c * e, z0 - d))
        truth = interpolate_reference(reference, times, time, reference_gap_us)
        yield sysid, time, point, "VALID" if point else "NO_POSITION", truth


def classify(point, antenna, boxes):
    if point is None or any(intersects(point, point, bounds) for bounds in boxes.values()):
        return None, []
    hits = [name for name, bounds in boxes.items() if intersects(point, antenna, bounds)]
    return "nlos" if hits else "los", hits


def replay(source, gateways, channels, model, boxes, maximum_gap_us):
    previous = {}
    for sysid, time_us, point, status, truth in source:
        for zone in gateways:
            gateway = zone["id"]
            antenna = tuple(zone["antenna_position_m"][axis] for axis in AXES)
            label, hits = classify(point, antenna, boxes)
            reference, _ = classify(truth, antenna, boxes)
            previous_label, previous_time = previous.pop((sysid, gateway), (None, 0))
            covered = loss = distance = geom_rssi = fixed_rssi = changed = None
            fixed = channels[gateway]
            if label:
                previous[sysid, gateway] = label, time_us
                if previous_label is not None and time_us - previous_time <= maximum_gap_us:
                    changed = int(label != previous_label)
                covered = int(math.dist(point[:2], antenna[:2]) <= zone["coverage_radius_m"])
                distance = math.dist(point, antenna)
                los_rssi = log_distance_rssi(distance, model)
                loss = 15 if label == "nlos" else 0
                geom_rssi = los_rssi - loss
                fixed_rssi = los_rssi - (15 if fixed == "nlos" else 0)
            yield (
                sysid, time_us, gateway, status, int(point is not None and label is None),
                *(point or (None,) * 3), covered, distance, label, "|".join(hits), loss, geom_rssi,
                fixed, 15 if fixed == "nlos" else 0, fixed_rssi, changed, reference,
                int(label == reference) if label and reference else None,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--proxy-csv", type=Path)
    inputs.add_argument("--ulog", type=Path)
    parser.add_argument("--reference-gap-ms", type=int, help="Maximum ground-truth interpolation bracket for ULog")
    parser.add_argument("--max-gap-ms", type=int, required=True, help="Maximum gap for counting adjacent label transitions")
    parser.add_argument("--proxy-config", type=Path, default=ROOT / "config/proxy.json")
    parser.add_argument("--zones", type=Path, default=ROOT / "config/zones.json")
    parser.add_argument("--world", type=Path, default=ROOT / "simulation/worlds/map_PBL3.sdf")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.max_gap_ms <= 0 or (args.ulog and (args.reference_gap_ms or 0) <= 0):
            raise ValueError("Set positive gap limits, including --reference-gap-ms for ULog")
        config = json.loads(args.proxy_config.read_text())
        model = config["rssi"]
        if model["shadowing_stddev_db"] != 0:
            raise ValueError("This paired replay requires zero shadowing as in v1.1")
        zone_config = json.loads(args.zones.read_text())
        world = ET.parse(args.world).find("world")
        if world.attrib["name"] != zone_config["world_name"]:
            raise ValueError("SDF world and zone configuration disagree")
        channels = {g["id"]: g.get("synthetic_channel", "los") for g in config["gateways"]}
        gateways = zone_config["gateways"]
        for zone in gateways:
            if channels.get(zone["id"]) not in ("los", "nlos"):
                raise ValueError(f"Missing fixed control label for {zone['id']}")
        source = proxy_positions(args.proxy_csv) if args.proxy_csv else ulog_positions(
            args.ulog, config, args.reference_gap_ms * 1000
        )
        boxes = building_boxes(world)
        with args.output.open("x", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow([
                "sysid", "source_time_us", "gateway_id", "position_status", "inside_building",
                "x_m", "y_m", "z_m", "in_range", "distance_3d_m", "geometry_label", "buildings_hit",
                "geometry_loss_db", "geometry_rssi_dbm", "fixed_label", "fixed_loss_db", "fixed_rssi_dbm",
                "geometry_label_changed", "ground_truth_geometry_label", "geometry_label_agrees",
            ])
            writer.writerows(replay(source, gateways, channels, model, boxes, args.max_gap_ms * 1000))
    except (OSError, ValueError, KeyError, ET.ParseError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
