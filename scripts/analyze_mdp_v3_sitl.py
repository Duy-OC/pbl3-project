"""Score completed PX4 SITL laps from waypoint, endpoint and Central trace CSVs."""
import argparse
import csv
import json
from pathlib import Path
import re
from statistics import fmean, median

from mdp_handover_v2 import transaction_trace


def read(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def summary(directory, allow_incomplete_tail=False):
    waypoints=read(directory/"waypoints.csv")
    if not waypoints or waypoints[0]["waypoint"]!="START":
        raise ValueError(f"{directory} has no recorded starting waypoint")
    windows=[]
    incomplete=0
    start=int(waypoints[0]["steady_ns"])
    for i in range(1,len(waypoints),3):
        legs=waypoints[i:i+3]
        lap=len(windows)+1
        if allow_incomplete_tail and i+len(legs)==len(waypoints) and len(legs)<3:
            if [row["waypoint"] for row in legs]==list("BCA")[:len(legs)] and all(int(row["lap"])==lap for row in legs):
                incomplete=len(legs)
                break
        if [row["waypoint"] for row in legs]!=list("BCA") or any(int(row["lap"])!=lap for row in legs):
            raise ValueError(f"Incomplete or invalid lap {lap} in {directory}")
        end=int(legs[-1]["steady_ns"])
        windows.append((start,end))
        start=end
    if not windows:
        raise ValueError(f"No completed laps in {directory}")

    endpoints={"sent":{},"received":{}}
    for row in read(directory/"endpoint.csv"):
        endpoints[row["direction"]].setdefault(int(row["time_boot_ms"]),int(row["steady_ns"]))
    moves=transaction_trace(directory/"handover.csv")
    previous=None
    for move in moves:
        move["ping_pong"] = bool(previous and move["source"] and move["source"]==previous["target"] and
                                 move["target"]==previous["source"] and
                                 move["confirmed_us"]-previous["confirmed_us"]<=5_000_000)
        previous=move

    def score(start,end):
        sent={ident for ident,stamp in endpoints["sent"].items() if start<=stamp<end}
        received={ident for ident in sent if endpoints["sent"][ident] <= endpoints["received"].get(ident,0)
                  <= endpoints["sent"][ident]+1_000_000_000}
        arrivals=sorted(endpoints["received"][ident] for ident in received)
        gaps=[(b-a)/1_000_000 for a,b in zip(arrivals,arrivals[1:])]
        handovers=[m for m in moves if start<=m["confirmed_us"]*1000<end]
        central_gaps=[m["gap_ms"] for m in handovers if m["gap_ms"] is not None]
        results={"duration_s":(end-start)/1_000_000_000,"sent":len(sent),"received":len(received),
                 "plr":1-len(received)/len(sent) if sent else None,"handover":len(handovers),
                 "ping_pong":sum(m["ping_pong"] for m in handovers),
                 "median_receive_gap_ms":median(gaps) if gaps else None,
                 "max_receive_gap_ms":max(gaps) if gaps else None,
                 "median_central_gap_ms":median(central_gaps) if central_gaps else None}
        return results,gaps,central_gaps

    log=(directory/"central.log").read_text()
    reasons={name:len(re.findall(rf"\[MDP v3\].*reason={name}\b",log))
             for name in ("table","rssi_fallback","rssi_emergency","incomplete_metrics","no_coverage","no_live_target")}
    intervals=[dict(lap=i,**score(*bounds)[0]) for i,bounds in enumerate(windows,1)]
    total,gaps,central_gaps=score(windows[0][0],windows[-1][1])
    return ({"lap_count":len(intervals),"excluded_tail_waypoints":incomplete,"total":total,
             "decisions_full_log":reasons,"laps":intervals,
             "handovers":[m for m in moves if windows[0][0]<=m["confirmed_us"]*1000<windows[-1][1]]},
            gaps,central_gaps)


def combine(paths, allow_incomplete_tail):
    runs=[(path.name,*summary(path,allow_incomplete_tail)) for path in paths]
    results={label:metrics for label,metrics,_,_ in runs}
    counts={key:sum(r["total"][key] for r in results.values())
            for key in ("duration_s","sent","received","handover","ping_pong")}
    laps=[lap for result in results.values() for lap in result["laps"]]
    gaps=[gap for _,_,samples,_ in runs for gap in samples]
    central_gaps=[gap for _,_,_,samples in runs for gap in samples]
    return {"lap_count":len(laps),
            "total":dict(counts,plr=1-counts["received"]/counts["sent"] if counts["sent"] else None,
                         median_receive_gap_ms=median(gaps) if gaps else None,
                         max_receive_gap_ms=max(gaps) if gaps else None,
                         median_central_gap_ms=median(central_gaps) if central_gaps else None),
            "mean_lap":{"plr":fmean(lap["plr"] for lap in laps if lap["plr"] is not None),
                        "handover":fmean(lap["handover"] for lap in laps),
                        "ping_pong":fmean(lap["ping_pong"] for lap in laps)},
            "runs":results}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rssi",nargs="+",type=Path,required=True)
    parser.add_argument("--mdp",nargs="+",type=Path,required=True)
    parser.add_argument("--allow-incomplete-tail",action="store_true")
    args=parser.parse_args()
    print(json.dumps({name:combine(getattr(args,name),args.allow_incomplete_tail) for name in ("rssi","mdp")},
                     indent=2,allow_nan=False))


if __name__=="__main__":
    main()
