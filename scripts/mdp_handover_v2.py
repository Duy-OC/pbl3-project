"""Train the exogenous Gateway kernel from observations without action labels."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median

from mdp_offline import value_iteration

GATEWAYS = ("A", "B", "C")
NONE = "NONE"
VERSION = "pbl3-exogenous-v2"
STEP_MS = 500
RSSI = (-90+50/3, -90+100/3)
RT = (10/3, 20/3)
MIN_SAMPLES = 12
MIN_RUNS = 2


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, payload):
    with path.open("x", encoding="utf-8") as output:
        json.dump(payload, output, indent=2, allow_nan=False)
        output.write("\n")


def link_bin(covered, rssi, rt):
    if covered is False:
        return 0
    if (covered is not True or rssi is None or rt is None or
        not math.isfinite(rssi) or not math.isfinite(rt) or rt < 0):
        return None
    return 1+3*bisect_right(RSSI,rssi)+bisect_right(RT,rt)


def float_or_empty(value):
    return float(value) if value else None


def prepare(files):
    """Read Proxy CSV or the Central ProxyMetrics CSV. One recording is one source group."""
    output = []
    for file in sorted(set(files)):
        groups = defaultdict(dict)
        with file.open(newline="",encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            fields = set(reader.fieldnames or [])
            central = "source_epoch" in fields
            common = {"sysid","gateway_id","in_range","rssi_dbm","rt_est_s"}
            expected = {"source_epoch","sample_seq","source_unix_ms","position_status_code"} if central else {
                "elapsed_ms","unix_ms","position_status"}
            if not common | expected <= fields:
                raise ValueError(f"Unrecognized metrics schema: {file}")
            for row in reader:
                if row["gateway_id"] not in GATEWAYS:
                    continue
                if central:
                    group = row["source_epoch"],row["sysid"]
                    key = int(row["source_unix_ms"]),int(row["sample_seq"])
                    valid = row["position_status_code"] == "1"
                else:
                    group = "",row["sysid"]
                    key = int(row["unix_ms"]),int(row["elapsed_ms"])
                    valid = row["position_status"] == "VALID"
                covered = {"0":False,"1":True}.get(row["in_range"])
                item = (link_bin(covered,float_or_empty(row["rssi_dbm"]),float_or_empty(row["rt_est_s"]))
                        if valid else None)
                group_rows = groups[group].setdefault(key,{})
                id_ = row["gateway_id"]
                if id_ in group_rows:
                    raise ValueError(f"Duplicate gateway sample: {file} {key} {id_}")
                group_rows[id_] = item
        for group_id,snapshots in sorted(groups.items()):
            frames = []
            for (stamp,seq),values in sorted(snapshots.items()):
                state = tuple(values.get(id_) for id_ in GATEWAYS)
                frames.append([stamp, seq if central else None, state if None not in state else None])
            output.append({"id":f"{file.name}:{':'.join(group_id)}","source_sha256":digest(file),"frames":frames})
    return output


def pairs(runs):
    for run in runs:
        for (t,i,x),(u,j,y) in zip(run["frames"],run["frames"][1:]):
            if (x is not None and y is not None and 250 <= u-t <= 750 and
                (i is None or j == i+1)):
                yield run["id"],tuple(x),tuple(y)


def representative(bin_id):
    r_bin,t_bin = divmod(bin_id-1,3)
    return -90+(r_bin+.5)*(50/3), (t_bin+.5)*(10/3)


def deterministic_backoff(x):
    """Constant-motion approximation in metric space: remaining time ticks down, RSSI holds."""
    result = []
    for level in x:
        if level == 0:
            result.append(0)
        else:
            r,rt = representative(level)
            result.append(link_bin(rt > STEP_MS/1000,r,rt-STEP_MS/1000))
    return tuple(result)


def estimate(runs):
    counts,sources = defaultdict(Counter),defaultdict(set)
    for run,x,y in pairs(runs):
        counts[x][y] += 1
        sources[x].add(run)
    if not counts:
        raise ValueError("No valid consecutive snapshots")
    domain = set(counts)
    domain.update(y for row in counts.values() for y in row)
    while True:
        extended = domain | {deterministic_backoff(x) for x in domain}
        if extended == domain:
            break
        domain = extended
    kernel = {}
    for x in sorted(domain):
        row = counts.get(x,Counter())
        n = row.total()
        if n >= MIN_SAMPLES and len(sources[x]) >= MIN_RUNS:
            successors = sorted(set(row) | {deterministic_backoff(x)})
            # Add one over observed destinations plus the kinematic prior, not all 1,000 bins.
            probability = [(y,(row[y]+1)/(n+len(successors))) for y in successors]
            kind = "empirical"
        else:
            probability = [(deterministic_backoff(x),1.0)]
            kind = "backoff"
        kernel[x] = {"edges":probability,"n":n,"runs":len(sources[x]),"kind":kind}
    return kernel


def utility(rssi, rt):
    return (min(1,max(0,(rssi+90)/50))+min(1,max(0,rt/10)))/2


def benefit(code):
    level = 1+min(2,math.floor(3*utility(*representative(code))))
    return (2*level-1)/6


def available(x):
    return tuple(gateway for gateway,level in zip(GATEWAYS,x) if level) or (NONE,)


def reward(serving,x,action,penalty,loss=1.0):
    link = -loss if action == NONE else benefit(x[GATEWAYS.index(action)])
    return link - penalty*(action != serving)


def solve(kernel, penalty, gamma=.9):
    rows = {(g,x):{a:(reward(g,x,a,penalty),tuple(((a,y),p) for y,p in row["edges"]))
                   for a in available(x)}
            for g in (*GATEWAYS,NONE) for x,row in kernel.items()}
    policy,_,diagnostics = value_iteration(rows,gamma,tolerance=1e-8,preference=lambda s:s[0])
    return policy,diagnostics


def policy_json(policy, diagnostics, gamma, calibration, fit_hash):
    return dict(version=VERSION,gateways=GATEWAYS,step_ms=STEP_MS,rssi_edges_dbm=RSSI,rt_edges_s=RT,
                parameters={"gamma":gamma,"lambda_ho":calibration["lambda_ho"],"lambda_loss":1},
                training_sha256=fit_hash,calibration=calibration,solver=diagnostics,
                policy=[dict(serving=g,x=x,action=a) for (g,x),a in sorted(policy.items())])


def coverage(kernel, runs):
    counts = Counter("unseen" if x not in kernel else kernel[x]["kind"] for _,x,_ in pairs(runs))
    return {"steps":sum(counts.values()),**{label:counts[label] for label in ("empirical","backoff","unseen")}}


def transition_json(kernel):
    return [dict(x=x,**row) for x,row in sorted(kernel.items())]


def read_kernel(path):
    return {tuple(row["x"]):{**row,"edges":[(tuple(y),p) for y,p in row["edges"]]}
            for row in load(path)["rows"]}


def transaction_trace(file):
    """Central accepted-route telemetry and confirmation, all on the same monotonic clock."""
    with file.open(newline="") as handle:
        rows = [(r["event"],int(r["steady_us"]),int(r["sysid"]),r["gateway_id"],int(r["handover_id"]))
                for r in csv.DictReader(handle)]
    samples = []
    requests = {}
    telemetry = defaultdict(list)
    confirmed = defaultdict(list)
    for event,t,sysid,gateway,id_ in rows:
        if event=="telemetry":
            telemetry[sysid].append((t,gateway))
        elif event=="request":
            requests.setdefault((sysid,id_,gateway),t)
        elif event=="confirmed" and id_ and (sysid,id_,gateway) in requests:
            confirmed[sysid].append((t,gateway,id_))
    for sysid,moves in confirmed.items():
        trace = telemetry[sysid]
        for index,(t,target,id_) in enumerate(moves):
            lower = moves[index-1][0] if index else -1
            upper = moves[index+1][0] if index+1<len(moves) else math.inf
            prior = [(s,g) for s,g in trace if lower <= s < t]
            old = prior[-1][1] if prior else None
            new = next((s for s,g in trace if t <= s < upper and g==target),None)
            clean_prior = [b-a for (a,g),(b,h) in zip(prior,prior[1:]) if g==h==old]
            gap = (new-prior[-1][0])/1000 if new is not None and old and old!=target else None
            nominal = median(clean_prior)/1000 if clean_prior else None
            samples.append(dict(sysid=sysid,handover_id=id_,source=old,target=target,confirmed_us=t,
                                request_to_ack_ms=(t-requests[sysid,id_,target])/1000,
                                gap_ms=gap,nominal_gap_ms=nominal,
                                excess_ms=max(0,gap-nominal) if gap is not None and nominal is not None else None))
    return samples


def calibration(paths):
    trials = [{"file":p.name,"sha256":digest(p),"samples":transaction_trace(p)} for p in paths]
    gaps = [s["excess_ms"] for trial in trials for s in trial["samples"] if s["excess_ms"] is not None]
    if not gaps:
        raise ValueError("No measured handover has both a telemetry gap and a nominal gap")
    return {"lambda_ho":median(gaps)/STEP_MS,"method":"median excess accepted telemetry gap / 500 ms, loss utility 1",
            "eligible_handovers":len(gaps),"trials":trials}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command",required=True)
    for name in ("prepare","calibrate"):
        command = commands.add_parser(name)
        command.add_argument("output",type=Path)
        command.add_argument("inputs",type=Path,nargs="+")
    fit = commands.add_parser("fit")
    fit.add_argument("train",type=Path)
    fit.add_argument("output",type=Path)
    fit.add_argument("--evaluation",type=Path)
    planner = commands.add_parser("solve")
    planner.add_argument("kernel",type=Path)
    planner.add_argument("calibration",type=Path)
    planner.add_argument("output",type=Path)
    planner.add_argument("--gamma",type=float,default=.9)
    sweep = commands.add_parser("sweep")
    sweep.add_argument("calibration",type=Path)
    sweep.add_argument("output",type=Path)
    sweep.add_argument("--bootstrap",type=int,default=10000)
    sweep.add_argument("--observations",type=Path,nargs="*",default=[])
    args = parser.parse_args()
    if args.command == "prepare":
        save(args.output,prepare(args.inputs))
    elif args.command == "calibrate":
        save(args.output,calibration(args.inputs))
    elif args.command == "fit":
        kernel = estimate(load(args.train))
        save(args.output,dict(training_sha256=digest(args.train),min_samples=MIN_SAMPLES,min_runs=MIN_RUNS,
                              rows=transition_json(kernel),
                              evaluation=coverage(kernel,load(args.evaluation)) if args.evaluation else None))
    elif args.command == "solve":
        measurement = load(args.calibration)
        if measurement["eligible_handovers"] < 1 or not math.isfinite(measurement["lambda_ho"]) or measurement["lambda_ho"] < 0:
            parser.error("A measured nonnegative handover cost is required")
        policy,diagnostics = solve(read_kernel(args.kernel),measurement["lambda_ho"],args.gamma)
        save(args.output,policy_json(policy,diagnostics,args.gamma,measurement,load(args.kernel)["training_sha256"]))
    else:
        from benchmark_mdp_v2 import experiment
        experiment(args.output,load(args.calibration),args.bootstrap,args.observations)


if __name__ == "__main__":
    main()
