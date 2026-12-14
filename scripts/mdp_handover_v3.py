"""Fit PBL3 exogenous transitions and solve the blackout-aware policy."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import math
from pathlib import Path
from statistics import fmean, median

from mdp_handover_v2 import (GATEWAYS, MIN_RUNS, MIN_SAMPLES, STEP_MS, coverage, digest, load, pairs, save,
                             transaction_trace, transition_json)
from mdp_offline import value_iteration

VERSION = "pbl3-blackout-v3"
GAMMA = .9
EPSILON_GRID = (0., .03, .06, .1, .2)


@dataclass(frozen=True)
class Bins:
    rssi: tuple = (-76., -66., -56.)
    rt: tuple = (1., 2.5, 5.)

    def __post_init__(self):
        for edges, low, high in ((self.rssi,-90,-40),(self.rt,0,10)):
            if len(edges) != 3 or not low < edges[0] < edges[1] < edges[2] < high:
                raise ValueError("Expected three ordered edges inside the normalization interval")

    def encode(self, covered, rssi, rt):
        if covered is False:
            return 0
        if covered is not True or rssi is None or not math.isfinite(rssi):
            return None
        if rt is not None and (not math.isfinite(rt) or rt < 0):
            return None
        return 1 + 4*bisect_right(self.rssi, rssi) + (3 if rt is None else bisect_right(self.rt, rt))

    def benefit(self, code):
        if not code:
            return 0.
        i = (code-1)//4
        edges = (-90,*self.rssi,-40)
        return ((edges[i]+edges[i+1])/2+90)/50

    def backoff(self, state):
        result = []
        edges = (0,*self.rt,10)
        for code in state:
            if not code:
                result.append(0)
                continue
            rt_index = (code-1)%4
            after = (edges[rt_index]+edges[rt_index+1])/2 - STEP_MS/1000
            result.append(0 if after <= 0 else code-rt_index+bisect_right(self.rt, after))
        return tuple(result)


def optional_number(text):
    return float(text) if text else None


def prepare(files, bins):
    runs = []
    for path in sorted(set(files)):
        groups = defaultdict(dict)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            fields = set(reader.fieldnames or [])
            central = "source_epoch" in fields
            common = {"sysid","gateway_id","in_range","rssi_dbm","rt_est_s"}
            keys = ({"source_epoch","sample_seq","source_unix_ms","position_status_code"} if central
                    else {"elapsed_ms","unix_ms","position_status"})
            if not (common | keys) <= fields:
                raise ValueError(f"Unrecognized metrics CSV: {path}")
            for row in reader:
                gateway = row["gateway_id"]
                if gateway not in GATEWAYS:
                    continue
                group = row["sysid"],row.get("source_epoch","")
                stamp = (int(row["source_unix_ms"]),int(row["sample_seq"])) if central else (
                    int(row["unix_ms"]),int(row["elapsed_ms"]))
                valid = row["position_status_code"] == "1" if central else row["position_status"] == "VALID"
                reports = groups[group].setdefault(stamp,{})
                if gateway in reports:
                    raise ValueError(f"Duplicate report: {path}, {stamp}, {gateway}")
                reports[gateway] = (bins.encode({"0":False,"1":True}.get(row["in_range"]),
                                                optional_number(row["rssi_dbm"]),
                                                optional_number(row["rt_est_s"])) if valid else None)
        sha = digest(path)
        for group, reports in sorted(groups.items()):
            frames = []
            for (ms,seq), snapshot in sorted(reports.items()):
                x = tuple(snapshot.get(gateway) for gateway in GATEWAYS)
                frames.append([ms,seq if central else None,x if None not in x else None])
            runs.append({"id":f"{path.name}:{sha[:12]}:{':'.join(group)}","source_sha256":sha,"frames":frames})
    return runs


def fit(runs, bins):
    counts, sources = defaultdict(Counter), defaultdict(set)
    for run,x,y in pairs(runs):
        counts[x][y] += 1
        sources[x].add(run)
    if not counts:
        raise ValueError("No valid consecutive observations")
    states = set(counts) | {y for row in counts.values() for y in row}
    while True:
        closed = states | {bins.backoff(x) for x in states}
        if closed == states:
            break
        states = closed
    kernel = {}
    for x in sorted(states):
        row = counts.get(x,Counter())
        n, runs = row.total(),len(sources[x])
        prior = bins.backoff(x)
        ample = n >= MIN_SAMPLES and runs >= MIN_RUNS
        support = sorted(set(row) | {prior})
        probabilities = ([(y,(row[y]+1)/(n+len(support))) for y in support] if ample else [(prior,1.)])
        kernel[x] = {"n":n,"runs":runs,"kind":"empirical" if ample else "backoff","edges":probabilities}
    return kernel


def calibration(paths):
    trials = []
    for path in paths:
        moves = transaction_trace(path)
        with path.open(newline='') as source:
            routed = [(int(row['steady_us']),int(row['sysid']),row['gateway_id'])
                      for row in csv.DictReader(source) if row['event']=='telemetry']
        for move in moves:
            if move['gap_ms'] is None:
                continue
            first = next(t for t,s,g in routed if t >= move['confirmed_us'] and
                         s == move['sysid'] and g == move['target'])
            trials.append({"file":path.name,"sha256":digest(path),**move,
                           "ack_to_telemetry_ms":(first-move['confirmed_us'])/1000})
    if not trials:
        raise ValueError("At least one confirmed handover with an observed gap is required")
    gap_steps = [t['gap_ms']/STEP_MS for t in trials]
    # Conditional stochastic rounding into the allowed one- or two-step blackout.
    p2 = fmean(min(1.,max(0.,steps-1.)) for steps in gap_steps)
    return {"p2":p2, "median_gap_steps":median(gap_steps),
            "p2_rule":"mean of clip(gap_ms / 500 - 1, 0, 1) across confirmed handovers",
            "blackout_after_ack_ms":math.ceil(median(t['ack_to_telemetry_ms'] for t in trials)),
            "eligible_handovers":len(trials), "trials":trials}


def mdp_rows(kernel, bins, p2, epsilon):
    if not 0 <= p2 <= 1 or not math.isfinite(epsilon) or epsilon < 0:
        raise ValueError("Invalid blackout probability or signaling cost")
    rows = {}
    for x,row in kernel.items():
        covered = tuple(i for i,code in enumerate(x) if code)
        for g in range(len(GATEWAYS)):
            for blk in (0,1):
                choices = {}
                for a in covered or (g,):
                    if a == g:
                        gain, blackout = (bins.benefit(x[g]) if not blk else 0.),((0,1.),)
                    else:
                        gain, blackout = -epsilon,((0,1.-p2),(1,p2))
                    choices[a] = gain, tuple(((a,b,y),p*w) for y,p in row["edges"] for b,w in blackout if w)
                rows[g,blk,x] = choices
    return rows


def solve(kernel,bins,p2,epsilon=.05,gamma=GAMMA):
    return value_iteration(mdp_rows(kernel,bins,p2,epsilon), gamma, tolerance=1e-8, preference=lambda state:state[0])


def action_values(rows, values, gamma):
    return {state: {action: reward + gamma * math.fsum(prob * values[target] for target,prob in edges)
                    for action,(reward,edges) in choices.items()}
            for state,choices in rows.items()}


def policy_json(policy,bins,calibration_info,epsilon,gamma,diagnostics,training_hash,*,scores=None):
    table = []
    for (g,blk,x),action in sorted(policy.items()):
        row = {"serving":GATEWAYS[g],"blk":blk,"x":x,"action":GATEWAYS[action]}
        if scores is not None:
            row["action_values"] = {GATEWAYS[a]:q for a,q in scores[g,blk,x].items()}
        table.append(row)
    return dict(version=VERSION,gateways=GATEWAYS,step_ms=STEP_MS,rssi_edges_dbm=bins.rssi,rt_edges_s=bins.rt,
                parameters={"gamma":gamma,"p2":calibration_info["p2"],"epsilon":epsilon,
                            "blackout_after_ack_ms":calibration_info["blackout_after_ack_ms"]},
                solver=diagnostics,training_sha256=training_hash,
                policy=table)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rssi-edges",type=float,nargs=3,default=Bins().rssi)
    parser.add_argument("--rt-edges",type=float,nargs=3,default=Bins().rt)
    commands = parser.add_subparsers(dest="command",required=True)
    for name in ("prepare","calibrate"):
        command = commands.add_parser(name)
        command.add_argument("output",type=Path)
        command.add_argument("inputs",type=Path,nargs="+")
    fitter = commands.add_parser("fit")
    fitter.add_argument("train",type=Path)
    fitter.add_argument("output",type=Path)
    fitter.add_argument("--evaluation",type=Path)
    solver = commands.add_parser("solve")
    solver.add_argument("kernel",type=Path)
    solver.add_argument("calibration",type=Path)
    solver.add_argument("output",type=Path)
    solver.add_argument("--epsilon",type=float,default=.05)
    solver.add_argument("--action-values",action="store_true",help="Export per-action Bellman Q-values")
    args = parser.parse_args()
    bins = Bins(tuple(args.rssi_edges),tuple(args.rt_edges))
    if args.command == "prepare":
        save(args.output,prepare(args.inputs,bins))
    elif args.command == "calibrate":
        save(args.output,calibration(args.inputs))
    elif args.command == "fit":
        kernel = fit(load(args.train),bins)
        save(args.output,dict(training_sha256=digest(args.train),rssi_edges_dbm=bins.rssi,rt_edges_s=bins.rt,
                              rows=transition_json(kernel),
                              evaluation=coverage(kernel,load(args.evaluation)) if args.evaluation else None))
    else:
        estimate = load(args.calibration)
        data = load(args.kernel)
        if tuple(data["rssi_edges_dbm"]) != bins.rssi or tuple(data["rt_edges_s"]) != bins.rt:
            parser.error("Bin edges must match the fitted kernel")
        kernel = {tuple(row["x"]):{**row,"edges":[(tuple(y),p) for y,p in row["edges"]]} for row in data["rows"]}
        policy,values,diagnostics = solve(kernel,bins,estimate["p2"],args.epsilon)
        scores = (action_values(mdp_rows(kernel,bins,estimate["p2"],args.epsilon),values,GAMMA)
                  if args.action_values else None)
        save(args.output,policy_json(policy,bins,estimate,args.epsilon,GAMMA,diagnostics,data["training_sha256"],
                                     scores=scores))


if __name__ == "__main__":
    main()
