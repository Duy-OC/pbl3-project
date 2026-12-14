"""Compare exogenous-kernel handover policies in held-out PBL3 simulations."""
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import product
import csv
import math
import random
from statistics import fmean

import numpy as np

from benchmark_mdp import CAPACITY, DT, ROOT, ROUTES, RunSpec, advance_queue, read_geometry
from mdp_handover_v2 import (GATEWAYS, NONE, available, benefit, coverage, digest, estimate, link_bin,
                            policy_json, prepare, reward, save, solve, utility)
from research_mdp_v12 import queue_run

SEED = 20261214203
GAMMA = .9
HOLD = 6
ENVIRONMENTS = ("reference","persistent","nlos")
COUNTS = {"fit":20,"selection":8,"evaluation":12}


def generate(geometry):
    randomizer=random.Random(SEED)
    for route,env in product(ROUTES,ENVIRONMENTS):
        for split,count in COUNTS.items():
            for i in range(count):
                seed=randomizer.randrange(2**63, 2**64)
                spec=RunSpec(f"{split}-{route}-{env}-{i:02d}",split,route,seed)
                run=queue_run(spec,"steady",geometry)
                if env=="persistent":
                    rng=random.Random(seed ^ 982619)
                    biased=rng.randrange(3)
                    offset=[21 if j==biased else 0 for j in range(3)]
                    run=replace(run,samples=tuple(replace(s,net_arrivals=tuple(a+b for a,b in zip(s.net_arrivals,offset)))
                                                 for s in run.samples))
                if env=="nlos":
                    hidden=random.Random(seed ^ 11895).randrange(3)
                    def obscure(sample):
                        links=list(sample.links)
                        inside,rssi,rt,_,old=links[hidden]
                        links[hidden]=inside,rssi+old-15,rt,"nlos",15
                        return replace(sample,links=tuple(links))
                    run=replace(run,samples=tuple(map(obscure,run.samples)))
                yield env,run


def state(sample):
    return tuple(link_bin(bool(inside),rssi,rt) for inside,rssi,rt,_,_ in sample.links)


def prepared(runs):
    return [dict(id=run.spec.run_id,frames=[[i*500,i,state(s)] for i,s in enumerate(run.samples)])
            for _,run in runs]


def rollout(run, method, model, penalty, margin=0., ttt=0):
    current="A"
    reward_serving="A"
    queues=run.initial_queue
    pending=None
    since,last_switch=None,0
    last_move=None
    rewards=[]
    quality=[]
    loads=[]
    count=Counter()
    for t,sample in enumerate(run.samples[:-1]):
        x=state(sample)
        choices=available(x)
        links={g:sample.links[GATEWAYS.index(g)] for g in choices if g!=NONE}
        locked=last_switch is not None and t-last_switch<HOLD
        # Same metric and current-action tie rule as the Central guards.
        if method=="mdp":
            a=model.get((current,x))
            if a is None:
                count["fallback"]+=1
                a=max(choices,key=lambda g:(links[g][1] if g in links else 0,g==current))
        elif method in ("immediate","immediate_guarded"):
            a=max(choices,key=lambda g:(reward(reward_serving,x,g,penalty),g==current))
        else:
            score={g:(link[1] if method=="rssi" else (2*utility(link[1],link[2])+1-queues[GATEWAYS.index(g)]/CAPACITY)/3)
                   for g,link in links.items()}
            a=max(choices,key=lambda g:(score.get(g,0),g==current))
            if method=="rssi" and locked and current in score:
                pending=None
                a=current
            elif current in score and (a==current or score[a]<=score[current] or score[a]-score[current]<margin):
                pending=None
                a=current
            elif current in score:
                if pending!=a:
                    pending,since=a,t
                if t-since<ttt:
                    a=current
            else:
                pending=None
        guarded=method in ("mdp","immediate_guarded")
        if guarded and locked and current in choices and a!=current:
            a=current
        # Central's MDP guard also waits out the hold when its old route has left coverage.
        # The selected route can persist without usable delivery for those steps.
        if guarded and locked and current in GATEWAYS and current not in choices and choices!=(NONE,):
            a=current
        effective=a if a in choices else NONE
        if effective==NONE:
            count["none"]+=1
            # The objective charges changes in effective association, including NONE.
            rewards.append(reward(reward_serving,x,NONE,penalty))
            quality.append(0.)
        else:
            rewards.append(reward(reward_serving,x,effective,penalty))
            link=links[effective]
            quality.append(utility(link[1],link[2]))
            loads.append(queues[GATEWAYS.index(effective)]/CAPACITY)
        # NONE is an outage in the simulator, not a switch transaction in Central.
        if a!=current and a!=NONE:
            if current!=NONE:
                count["handover"]+=1
                if last_move and last_move[:2]==(a,current) and t-last_move[2]<=10:
                    count["ping"]+=1
                last_move=current,a,t
            last_switch=t
        if effective==NONE:
            last_move=None
        queues=advance_queue(queues,sample,effective)
        reward_serving=effective
        if a!=NONE:
            current=a
    n=len(rewards)
    return {"J":math.fsum(r*GAMMA**i for i,r in enumerate(rewards)),"link":fmean(quality),
            "load":fmean(loads) if loads else 0.,"outage_s":count["none"]*DT,
            "handover":count["handover"],"ping":count["ping"],"fallback":count["fallback"],"steps":n}


def intervals(candidates, reference, count, seed):
    rng=np.random.default_rng(seed)
    cells=defaultdict(list)
    for a,b in zip(candidates,reference,strict=True):
        assert a[:2]==b[:2]
        cells[a[0]].append([a[2][key]-b[2][key] for key in ("J","ping")])
    boot=np.zeros((count,2))
    n=sum(map(len,cells.values()))
    for key,rows in sorted(cells.items()):
        weights=rng.multinomial(len(rows),np.full(len(rows),1/len(rows)),size=count)
        boot+=weights@np.array(rows)/n
    point=np.mean([r for rows in cells.values() for r in rows],axis=0)
    limits=np.quantile(boot,[.025,.975],axis=0)
    return {key:[float(point[i]),*map(float,limits[:,i])] for i,key in enumerate(("J","ping"))}


def means(rows):
    return {key:fmean(row[2][key] for row in rows) for key in rows[0][2]}


def pareto(points):
    def values(point):
        return point["link"],-point["handover"],-point["ping"],-point["outage_s"]
    return [row["name"] for row in points if not any(
        all(a>=b for a,b in zip(values(other),values(row))) and values(other)!=values(row) for other in points)]


def experiment(output,calibration,bootstrap,auxiliary=()):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    if calibration["eligible_handovers"]<1:
        raise ValueError("A measured handover cost is required")
    output.mkdir(parents=True)
    penalty=calibration["lambda_ho"]
    groups=defaultdict(list)
    for env,run in generate(read_geometry()):
        groups[run.spec.split].append((env,run))
    training=output/"training.json"
    fit=prepared(groups["fit"])
    recorded=prepare(auxiliary)
    fit.extend(recorded)
    save(training,fit)
    save(output/"manifest.json",dict(seed=SEED,bootstrap=bootstrap,bootstrap_seed=SEED+1,
         gamma=GAMMA,step_ms=500,hold_ms=3000,calibration=calibration,
         training_sha256=digest(training),auxiliary=[p.name for p in sorted(auxiliary)],sources={
           f:digest(ROOT/f) for f in ("simulation/worlds/map_PBL3.sdf","config/zones.json","config/proxy.json",
                "scripts/benchmark_mdp_v2.py","scripts/mdp_handover_v2.py","scripts/mdp_offline.py",
                "scripts/benchmark_mdp.py","scripts/research_mdp_v12.py")},
         runs=[dict(id=r.spec.run_id,seed=r.spec.seed,env=env) for runs in groups.values() for env,r in runs]))
    kernel=estimate(fit)
    policy,diag=solve(kernel,penalty,GAMMA)
    save(output/"policy_v2.json",policy_json(policy,diag,GAMMA,calibration,digest(training)))

    def run(split,method,table=None,margin=0.,ttt=0):
        return [((r.spec.route,e),r.spec.run_id,rollout(r,method,table,penalty,margin,ttt))
                for e,r in groups[split]]
    points=[]
    for weight in (.0,.5,1.,2.,4.):
        test_policy=policy if weight==1. else solve(kernel,penalty*weight,GAMMA)[0]
        points.append(dict(name=f"MDP ×{weight:g}",**means(run("selection","mdp",test_policy))))
    selection=[]
    for h,ttt in product((.0,.025,.05,.1),(0,2,4)):
        rows=run("selection","saw",margin=h,ttt=ttt)
        selection.append((means(rows),h,ttt))
        points.append(dict(name=f"SAW H={h:g} TTT={ttt*DT:g}",**means(rows)))
    # Fixed selection criterion on validation only. Ties prefer larger hysteresis then longer TTT.
    _,h,ttt=max(selection,key=lambda p:(p[0]["J"],p[1],p[2]))
    results={"rssi":run("evaluation","rssi",margin=5.,ttt=2),
             "saw_htt":run("evaluation","saw",margin=h,ttt=ttt),
             "immediate":run("evaluation","immediate"),
             "immediate_guarded":run("evaluation","immediate_guarded"),
             "mdp_v2":run("evaluation","mdp",policy)}
    rows_file=output/"evaluation.csv"
    with rows_file.open("x",newline="") as sink:
        writer=csv.writer(sink)
        keys=list(results["rssi"][0][2])
        writer.writerow(["policy","route","condition","run",*keys])
        for name,rows in results.items():
            writer.writerows([name,*cell,run_id,*(m[k] for k in keys)] for cell,run_id,m in rows)
    direct=coverage(kernel,prepared(groups["evaluation"]))
    training_coverage={"observed":sum(x["n"]>0 for x in kernel.values()),
                       "empirical":sum(x["kind"]=="empirical" for x in kernel.values()),
                       "total":len(kernel),"rows":[{"x":x,"n":r["n"],"runs":r["runs"],"kind":r["kind"]} for x,r in kernel.items()]}
    save(output/"results.json",dict(coverage=direct,kernel=training_coverage,solver=diag,
        split_counts={split:len(group) for split,group in groups.items()},saw={"h":h,"ttt_s":ttt*DT},
        auxiliary_fit={"recordings":len(recorded),"steps":coverage(kernel,recorded)["steps"]},
        paired={name:intervals(results["mdp_v2"],rows,bootstrap,SEED+1) for name,rows in results.items() if name!="mdp_v2"},
        methods={name:means(rows) for name,rows in results.items()},
        by_condition={e:{name:means([r for r in rows if r[0][1]==e]) for name,rows in results.items()} for e in ENVIRONMENTS},
        pareto=points,non_dominated=pareto(points)))
    front=pareto(points)
    fig,axes=plt.subplots(1,3,figsize=(13,4),layout="constrained",sharey=True)
    for axis,key,label in zip(axes,("handover","ping","outage_s"),("Handover / lượt","Ping-pong / lượt","Giây mất kết nối / lượt")):
        for prefix,color in (("SAW","#186C8B"),("MDP","#C26836")):
            subset=[p for p in points if p["name"].startswith(prefix)]
            axis.scatter([p[key] for p in subset],[p["link"] for p in subset],c=color,label=prefix,
                         marker="o",s=[80 if p["name"] in front else 25 for p in subset],alpha=.8)
        axis.set_xlabel(label)
        axis.grid(alpha=.25)
    axes[0].set_ylabel("Chất lượng liên kết trung bình (0–1)")
    axes[0].legend()
    fig.suptitle("Tập chọn độc lập · điểm lớn thuộc biên Pareto bốn chỉ số")
    fig.savefig(output/"pareto.png",dpi=155)
    plt.close(fig)
