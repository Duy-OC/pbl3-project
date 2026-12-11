"""Generate a synthetic LoS/NLoS comparison for the PBL3 world."""

import csv
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = {
    "a_open_north": (-4, 36, 5),
    "a_behind_north_west": (-12, 36, 5),
    "a_above_north_west": (-12, 36, 20),
    "ab_open_overlap": (30, 0, 5),
    "ac_overlap_a_blocked": (20, -27, 5),
    "bc_overlap_b_blocked": (40, -27, 5),
    "abc_open_overlap": (30, -17.32, 5),
    "outside_abc": (-45, 0, 5),
}


def building_boxes(world):
    """Read the axis-aligned body collisions of static buildings in map_PBL3."""
    boxes = {}
    for model in world.findall("model"):
        name = model.attrib["name"]
        if not name.startswith("building_"):
            continue
        if model.findtext("static") != "true":
            raise ValueError(f"Expected a static building: {name}")
        [link] = model.findall("link")
        [collision] = link.findall("collision")
        size = tuple(map(float, collision.findtext("geometry/box/size").split()))
        poses = []
        for element in (model, link, collision):
            pose = tuple(map(float, element.findtext("pose", "0 0 0 0 0 0").split()))
            if len(pose) != 6 or any(pose[3:]) or element.find("pose[@relative_to]") is not None:
                raise ValueError(f"Expected an axis-aligned box with local poses: {name}")
            poses.append(pose[:3])
        center = tuple(map(sum, zip(*poses)))
        boxes[name] = tuple((c - d / 2, c + d / 2) for c, d in zip(center, size))
    if not boxes:
        raise ValueError("No building collisions found")
    return boxes


def intersects(a, b, bounds):
    entry, exit_ = 0.0, 1.0
    for start, end, (low, high) in zip(a, b, bounds):
        delta = end - start
        if delta == 0:
            if not low <= start <= high:
                return False
            continue
        near, far = sorted(((low - start) / delta, (high - start) / delta))
        entry, exit_ = max(entry, near), min(exit_, far)
        if entry > exit_:
            return False
    return True


def log_distance_rssi(distance, model):
    reference = model["reference_distance_m"]
    return model["reference_rssi_dbm"] - 10 * model["path_loss_exponent"] * math.log10(
        max(distance, reference) / reference
    )


def main():
    world = ET.parse(ROOT / "simulation/worlds/map_PBL3.sdf").find("world")
    zone_config = json.loads((ROOT / "config/zones.json").read_text())
    if world.attrib["name"] != zone_config["world_name"]:
        raise ValueError("SDF world and zone configuration disagree")
    gateways = zone_config["gateways"]
    model = json.loads((ROOT / "config/proxy.json").read_text())["rssi"]
    boxes = building_boxes(world)
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow([
        "scenario", "x_m", "y_m", "z_m", "gateway_id", "horizontal_m", "distance_3d_m",
        "in_range", "buildings_hit", "geometry_label", "rssi_los_dbm", "rssi_nlos_dbm",
        "geometry_label_rssi_dbm",
    ])
    for scenario, point in SCENARIOS.items():
        if any(intersects(point, point, bounds) for bounds in boxes.values()):
            raise ValueError(f"UAV waypoint is inside a building: {scenario}")
        for zone in gateways:
            antenna = tuple(zone["antenna_position_m"][axis] for axis in "xyz")
            horizontal = math.dist(point[:2], antenna[:2])
            distance = math.dist(point, antenna)
            hit = [name for name, bounds in boxes.items() if intersects(point, antenna, bounds)]
            los = log_distance_rssi(distance, model)
            nlos = los - 15.0
            output.writerow([
                scenario, *point, zone["id"], f"{horizontal:.3f}", f"{distance:.3f}",
                int(horizontal <= zone["coverage_radius_m"]), "|".join(hit), "nlos" if hit else "los",
                f"{los:.3f}", f"{nlos:.3f}", f"{nlos if hit else los:.3f}",
            ])


if __name__ == "__main__":
    main()
