"""Locked, paired PBL3 benchmark for the blackout-aware MDP."""
import argparse
from bisect import bisect_right
from collections import defaultdict
import csv
from dataclasses import dataclass
from itertools import islice
import math
from pathlib import Path
from statistics import fmean

import numpy as np

from mdp_handover_v2 import GATEWAYS, coverage, digest, load, save
from mdp_handover_v3 import Bins, EPSILON_GRID, GAMMA, fit, policy_json, prepare, solve

ROOT = Path(__file__).resolve().parents[1]
SEEDS = {"fit":20261214031,"selection":20261214032,"evaluation":20261214033,"bootstrap":20261214034}
COUNTS = {"fit":1500,"selection":200,"evaluation":300}
STEP = .5
LENGTH = 240
METRICS = ("J","quality","handover","ping_pong","outage_s")
SAW_HYSTERESIS = .1
SAW_TTT_STEPS = 0


@dataclass
class Episode:
    key: str
    nlos: bool
    positions: np.ndarray
    rssis: np.ndarray
    rts: np.ndarray
    covered: np.ndarray
    codes: list
    blackout_draws: np.ndarray


def geometry():
    config = load(ROOT/"config/zones.json")
    if tuple(row["id"] for row in config["gateways"]) != GATEWAYS:
        raise ValueError("Benchmark requires Gateway A/B/C in coverage configuration order")
    xyz = np.asarray([[g["antenna_position_m"][axis] for axis in "xyz"] for g in config["gateways"]])
    radius = np.asarray([g["coverage_radius_m"] for g in config["gateways"]])
    return xyz,radius


def features(positions,velocities,losses,xyz,radius):
    delta = positions[:,None,:]-xyz[None,:,:]
    horizontal = np.linalg.norm(delta[:,:,:2],axis=2)
    distance = np.linalg.norm(delta,axis=2)
    signal = -40-20.*np.log10(np.maximum(distance,1.))-losses
    covered = horizontal <= radius
    a = np.sum(velocities**2,axis=1)[:,None]
    b = 2.*np.einsum("tgi,ti->tg",delta[:,:,:2],velocities)
    c = (horizontal-radius)*(horizontal+radius)
    root = np.sqrt(np.maximum(b*b-4.*a*c,0.))
    with np.errstate(divide="ignore",invalid="ignore"):
        rts = np.where(covered & (a>0),np.where(b>0,-2*c/(b+root),(-b+root)/(2*a)),np.nan)
    return signal, rts, covered


def generate(split,height,bins,xyz,radius):
    for index in range(COUNTS[split]):
        seed = SEEDS[split]*10000+index
        rng = np.random.default_rng(seed)
        speed = rng.uniform(3,8)
        occluded = index%3 == 0
        loss = np.zeros(3)
        if occluded:
            loss[rng.integers(0,3)] = 15.
        position = rng.uniform((-30.,-80.),(90.,30.))
        points = np.zeros((LENGTH,3))
        velocity = np.zeros((LENGTH,2))
        waypoint = None
        pause = 0
        for t in range(LENGTH):
            points[t] = (*position,height)
            if pause:
                pause -= 1
                continue
            if waypoint is None or np.linalg.norm(waypoint-position) < speed*STEP:
                waypoint = rng.uniform((-30.,-80.),(90.,30.))
                if rng.random() < .15:
                    pause = int(rng.integers(2,10))
                    continue
            direction = waypoint-position
            velocity[t] = direction/np.linalg.norm(direction)*speed
            position = position + velocity[t]*STEP
        rssi,rt,covered = features(points,velocity,loss,xyz,radius)
        times = np.where(np.isfinite(rt),rt,np.inf)
        packed = 1+4*np.searchsorted(bins.rssi,rssi,side="right")+np.searchsorted(bins.rt,times,side="right")
        codes = [tuple(map(int,x)) for x in np.where(covered,packed,0)]
        yield Episode(f"{split}-{seed}",occluded,points,rssi,rt,covered,codes,rng.random(LENGTH))


def frames(episodes):
    return [{"id":ep.key,"frames":[[500*i,i,x] for i,x in enumerate(ep.codes)]} for ep in episodes]


def summarize(values):
    if not len(values):
        return None
    return {"n":len(values),"p10":float(np.quantile(values,.1)),"median":float(np.median(values)),
            "p90":float(np.quantile(values,.9))}


def validate_geometry(logs,bins,xyz,radius):
    groups = {}
    for path in logs:
        with path.open(newline="") as stream:
            for row in csv.DictReader(stream):
                if row["position_status"] != "VALID":
                    continue
                key = (str(path),int(row["elapsed_ms"]))
                groups.setdefault(key,{})[row["gateway_id"]] = row
    complete = {key:group for key,group in groups.items() if set(group)==set(GATEWAYS)}
    if not complete:
        raise ValueError("Generator validation requires complete SITL Proxy samples")
    points,velocity,loss,rssis,times,in_range,displacement = [],[],[],[],[],[],[]
    previous = None
    for (path,t),group in sorted(complete.items()):
        a = group["A"]
        pos = [float(a[f"world_{axis}_m"]) for axis in "xyz"]
        vel = [float(a[f"world_v{axis}_m_s"]) for axis in "xy"]
        if previous and path == previous[0] and 250 <= t-previous[1] <= 750:
            displacement.append(math.dist(pos[:2],previous[2][:2]))
        previous = path,t,pos
        points.append(pos)
        velocity.append(vel)
        loss.append([float(group[g]["additional_loss_db"]) for g in GATEWAYS])
        rssis.append([float(group[g]["rssi_dbm"]) if group[g]["rssi_dbm"] else np.nan for g in GATEWAYS])
        times.append([float(group[g]["rt_est_s"]) if group[g]["rt_est_s"] else np.nan for g in GATEWAYS])
        in_range.append([group[g]["in_range"]=="1" for g in GATEWAYS])
    points,velocity,loss = map(np.asarray,(points,velocity,loss))
    measurement_rssi,measurement_rt,in_range = map(np.asarray,(rssis,times,in_range))
    hz = float(np.median(points[np.linalg.norm(velocity,axis=1)>=3.,2]))
    p_rssi,p_rt,p_in = features(points,velocity,loss,xyz,radius)
    mask_rssi = in_range & np.isfinite(measurement_rssi)
    mask_rt = in_range & np.isfinite(measurement_rt) & np.isfinite(p_rt)
    synth = list(islice(generate("fit",hz,bins,xyz,radius),30))
    reference = list(islice(generate("fit",0.,bins,xyz,radius),30))
    return {"flight_altitude_m":hz,
            "proxy_at_observed_pose":{"coverage_disagreements":int(np.sum(p_in!=in_range)),
                "rssi_absolute_error_db":summarize(np.abs(measurement_rssi-p_rssi)[mask_rssi]),
                "rt_absolute_error_s":summarize(np.abs(measurement_rt-p_rt)[mask_rt])},
            "observed_sitl":{"rssi_dbm":summarize(measurement_rssi[mask_rssi]),
                             "rt_s":summarize(measurement_rt[mask_rt]),"step_distance_m":summarize(displacement),
                             "speed_m_s":summarize(np.linalg.norm(velocity,axis=1))},
            "generator_reference_delta_z_3_6m":generator_distribution(reference),
            "generator_after_altitude_calibration":generator_distribution(synth)}


def generator_distribution(episodes):
    return {"rssi_dbm":summarize(np.concatenate([e.rssis[e.covered] for e in episodes])),
            "rt_s":summarize(np.concatenate([e.rts[e.covered & np.isfinite(e.rts)] for e in episodes])),
            "step_distance_m":summarize(np.concatenate([np.linalg.norm(np.diff(e.positions[:,:2],axis=0),axis=1)
                                                        for e in episodes]))}


def rollout(episode,method,p2,table=None,epsilon=0.):
    current=0
    blk=0
    candidate=None
    proposed_at=0
    last_move=None
    handovers=ping=outage=fallback=0
    J=quality=discounted_switches=0.
    for t,(inside,rssi,rt,code) in enumerate(zip(episode.covered,episode.rssis,episode.rts,episode.codes,strict=True)):
        candidates = [g for g,ok in enumerate(inside) if ok]
        signal = np.clip((rssi+90)/50,0.,1.)
        action = current
        if candidates:
            strongest = max(candidates,key=lambda g:(rssi[g],g==current))
            if method=="mdp":
                action = table.get((current,blk,code))
                if action not in candidates:
                    fallback += 1
                    action = strongest
            elif not inside[current]:
                action = strongest
                candidate = None
            elif method=="greedy":
                if signal[strongest]>signal[current]+.02:
                    action=strongest
            else:
                if method=="rssi":
                    scores={g:float(rssi[g]) for g in candidates}
                    margin,ttt=5.,2
                else:
                    # There is no command traffic in this benchmark (q/Q=0).
                    scores={g:(signal[g]+min(1.,rt[g]/10)+1.)/3 for g in candidates if np.isfinite(rt[g])}
                    margin,ttt=SAW_HYSTERESIS,SAW_TTT_STEPS
                if current not in scores:
                    candidate=None
                else:
                    best=max(scores,key=lambda g:(scores[g],g==current))
                    gain=scores[best]-scores[current]
                    if best!=current and gain>0 and gain>=margin:
                        if candidate!=best:
                            candidate,proposed_at=best,t
                        if t-proposed_at>=ttt:
                            action=best
                            candidate=None
                    else:
                        candidate=None
        else:
            candidate=None
        delivered = 0.
        if action!=current:
            handovers+=1
            discounted_switches+=GAMMA**t
            if last_move and last_move[:2]==(action,current) and t-last_move[2]<=10:
                ping+=1
            last_move=current,action,t
            current=action
            blk=int(episode.blackout_draws[t]<p2)
            outage+=1
        else:
            if inside[current] and not blk:
                delivered=signal[current]
            else:
                outage+=1
            blk=0
        quality+=delivered
        J+=GAMMA**t*delivered
    return {"J":float(J),"quality":float(quality/LENGTH),"handover":handovers,"ping_pong":ping,
            "outage_s":outage*STEP,"fallback":fallback,"J_net":float(J-epsilon*discounted_switches)}


def comparison(candidate,baseline,indices,bootstrap):
    differences = np.asarray([[candidate[i][metric]-baseline[i][metric] for metric in METRICS] for i in indices])
    sizes = len(indices)
    rng = np.random.default_rng(SEEDS["bootstrap"])
    counts = rng.multinomial(sizes,np.full(sizes,1./sizes),size=bootstrap)
    ci = np.quantile(counts@differences/sizes,[.025,.975],axis=0)
    return {name:{"delta":float(np.mean(differences[:,i])),"ci95":[float(ci[0,i]),float(ci[1,i])]}
            for i,name in enumerate(METRICS)}


def mean(rows):
    return {key:fmean(row[key] for row in rows) for key in rows[0]}


def pareto(points,output):
    from matplotlib import pyplot as plt

    def axes(point):
        return (point["quality"],-point["handover"],-point["ping_pong"],-point["outage_s"])

    front = [p["epsilon"] for p in points if not any(
        all(a>=b for a,b in zip(axes(q),axes(p),strict=True)) and axes(q)!=axes(p) for q in points)]
    fig, charts = plt.subplots(1,3,figsize=(12,3.6),layout="constrained",sharey=True)
    for ax,key,label in zip(charts,("handover","ping_pong","outage_s"),
                            ("Handover/lượt","Ping-pong/lượt","Mất kết nối (s/lượt)"),strict=True):
        groups=defaultdict(list)
        for p in points:
            groups[p[key],(p["quality"]-points[0]["quality"])*1e6].append(p["epsilon"])
        right=max(x for x,_ in groups)
        for (x,y), epsilons in groups.items():
            ax.scatter(x,y,c="#526d90" if any(e in front for e in epsilons) else "#b9bdc7",s=45)
            label_text="ε="+"/".join(f"{e:g}" for e in epsilons)
            ax.annotate(label_text,(x,y),xytext=(-5,5) if x==right else (5,5),
                        ha="right" if x==right else "left",textcoords="offset points",fontsize=8)
        ax.grid(alpha=.2)
        ax.margins(y=.15)
        ax.set_xlabel(label)
    charts[0].set_ylabel("Δ chất lượng so với ε=0 (×10⁻⁶)")
    fig.suptitle("Chi phí báo hiệu trên tập chọn · điểm đậm thuộc biên Pareto")
    fig.savefig(output,dpi=145)
    plt.close(fig)
    return front


def experiment(args):
    import matplotlib
    matplotlib.use("Agg")
    args.output.mkdir(parents=True)
    bins=Bins()
    xyz,radius=geometry()
    validated=validate_geometry(args.geometry_logs,bins,xyz,radius)
    save(args.output/"generator_validation.json",validated)
    height=validated["flight_altitude_m"]
    observations=prepare(args.observations,bins)
    generated=frames(generate("fit",height,bins,xyz,radius))
    train=generated+observations
    kernel=fit(train,bins)
    train_file=args.output/"training.json"
    save(train_file,train)
    calibration_info=load(args.calibration)
    p2=calibration_info["p2"]
    selection=list(generate("selection",height,bins,xyz,radius))
    points,models={},{}
    for epsilon in EPSILON_GRID:
        policy,_,diagnostics=solve(kernel,bins,p2,epsilon)
        models[epsilon]=policy,diagnostics
        points[epsilon]=mean([rollout(ep,"mdp",p2,policy,epsilon) for ep in selection])
    # Select on discounted delivered quality before any signaling debit; tie-break by fewer moves.
    epsilon=max(EPSILON_GRID,key=lambda e:(points[e]["J"],-points[e]["handover"],-points[e]["ping_pong"],e))
    policy,diag=models[epsilon]
    digest_train=digest(train_file)
    save(args.output/"policy_v3.json",policy_json(policy,bins,calibration_info,epsilon,GAMMA,diag,digest_train))
    save(args.output/"manifest.json",dict(seeds=SEEDS,counts=COUNTS,sample_count=LENGTH,bootstrap=args.bootstrap,
         epsilon_grid=EPSILON_GRID,selected_epsilon=epsilon,observation_sha256={p.name:digest(p) for p in args.observations},
         calibration_sha256=digest(args.calibration),training_sha256=digest_train,
         sources={str(p.relative_to(ROOT)):digest(p) for p in (Path(__file__).resolve(),
                    ROOT/"scripts/mdp_handover_v3.py",ROOT/"scripts/mdp_offline.py",ROOT/"config/zones.json")}))
    evaluate=list(generate("evaluation",height,bins,xyz,radius))
    rows={method:[rollout(ep,method,p2,policy if method=="mdp" else None,epsilon) for ep in evaluate]
          for method in ("rssi","saw","greedy","mdp")}
    with (args.output/"evaluation.csv").open("x",newline="") as sink:
        writer=csv.writer(sink)
        keys=tuple(rows["mdp"][0])
        writer.writerow(["method","run","condition",*keys])
        for name,metrics in rows.items():
            writer.writerows([name,ep.key,"nlos" if ep.nlos else "clean",*(row[k] for k in keys)]
                             for ep,row in zip(evaluate,metrics,strict=True))
    parts={"all":list(range(len(evaluate))),"clean":[i for i,ep in enumerate(evaluate) if not ep.nlos],
           "nlos":[i for i,ep in enumerate(evaluate) if ep.nlos]}
    means,paired={},{}
    for label,indices in parts.items():
        means[label]={name:mean([measurements[i] for i in indices]) for name,measurements in rows.items()}
        paired[label]={ref:comparison(rows["mdp"],rows[ref],indices,args.bootstrap)
                       for ref in ("rssi","saw","greedy")}
    selection_points=[dict(epsilon=e,**m) for e,m in points.items()]
    front=pareto(selection_points,args.output/"pareto.png")
    save(args.output/"results.json",dict(epsilon=epsilon,selection=selection_points,pareto=front,means=means,
         paired=paired,coverage=coverage(kernel,frames(evaluate)),fit_observations=coverage(kernel,observations),
         support={k:sum(row["kind"]==k for row in kernel.values()) for k in ("empirical","backoff")},
         solver=diag,group_sizes={key:len(indices) for key,indices in parts.items()}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--calibration",type=Path,required=True)
    parser.add_argument("--geometry-logs",type=Path,nargs="+",required=True)
    parser.add_argument("--observations",type=Path,nargs="+",required=True)
    parser.add_argument("--bootstrap",type=int,default=10000)
    experiment(parser.parse_args())


if __name__=="__main__":
    main()
