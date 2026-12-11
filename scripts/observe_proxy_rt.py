"""Annotate one Proxy metrics CSV with observed residence time from sampled exits."""

import argparse
import csv
from pathlib import Path


FIELDS = ("rt_obs_s", "rt_obs_lower_bound_s")


def observe(rows):
    segments = {}
    last_time = {}
    for row in reversed(rows):
        key = (row["sysid"], row["gateway_id"])
        now = int(row["elapsed_ms"])
        if key in last_time and now >= last_time[key]:
            raise ValueError("elapsed_ms must increase for each UAV and gateway in a single run")
        last_time[key] = now
        row[FIELDS[0]] = row[FIELDS[1]] = ""
        if row["position_status"] != "VALID" or row["in_range"] == "":
            segments.pop(key, None)
        elif row["in_range"] == "0":
            segments[key] = (now, True)
        elif row["in_range"] == "1":
            end, observed_exit = segments.setdefault(key, (now, False))
            field = FIELDS[0] if observed_exit else FIELDS[1]
            row[field] = f"{(end - now) / 1000:.3f}"
        else:
            raise ValueError("in_range must be 0, 1 or empty")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics_csv", type=Path)
    parser.add_argument("output_csv", type=Path)
    args = parser.parse_args()
    try:
        with args.metrics_csv.open(newline="", encoding="utf-8") as source:
            reader = csv.DictReader(source)
            fields = reader.fieldnames or []
            required = {"sysid", "gateway_id", "elapsed_ms", "position_status", "in_range"}
            if not required.issubset(fields) or any(field in fields for field in FIELDS):
                raise ValueError("input must be an original Proxy metrics CSV")
            rows = list(reader)
        observe(rows)
        with args.output_csv.open("x", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=[*fields, *FIELDS])
            writer.writeheader()
            writer.writerows(rows)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
