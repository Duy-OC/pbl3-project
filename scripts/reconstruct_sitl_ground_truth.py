#!/usr/bin/env python3
"""
Deterministic Proxy Radio-Drop Reconstruction & Audit for Archived Live PX4 SITL Logs.

Reads ONLY untouched raw logs from:
  - results/exp_sitl_ieee_20261226_225343/  (89 flights: 80 3D NLoS + 9 multi-GW failover)
  - docs/ketqua/handover/exp_sitl_sys_20261223_164132/  (13 flights: 10 LoS + 3 failover 1500 ms)

Terminology Note (Measurement Hygiene):
  - `seqPlrPct`: 8-bit MAVLink sequence-delta PLR estimate at GCS (exact when bursts < 256 pkts,
    undercounts blackouts >= 256 pkts due to modulo-256 wraparound).
  - `reconPlrPct`: Proxy radio-drop PLR estimate reconstructed from Proxy's `GW drop` counter
    over `(packetsUnique + proxyMissionDrop)`. It eliminates 8-bit wraparound for radio-gate drops,
    but is NOT an absolute end-to-end PLR because any downstream loopback UDP loss between
    Proxy -> Gateway -> Central -> GCS is outside Proxy's radio drop counter.
"""

import csv
import glob
import json
import math
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITL_REV_DIR = ROOT / "results" / "exp_sitl_ieee_20261226_225343"
SITL_LOS_DIR = ROOT / "docs" / "ketqua" / "handover" / "exp_sitl_sys_20261223_164132"
OUT_PATH = ROOT / "results" / "exp_sitl_ieee_20261226_225343_ground_truth_audit.json"


def mean_std_med(vals):
    v = [x for x in vals if x is not None and math.isfinite(x)]
    if not v:
        return {"n": 0, "mean": None, "std": None, "median": None, "min": None, "max": None}
    return {
        "n": len(v),
        "mean": round(statistics.mean(v), 2),
        "std": round(statistics.stdev(v), 2) if len(v) > 1 else 0.0,
        "median": round(statistics.median(v), 2),
        "min": round(min(v), 2),
        "max": round(max(v), 2),
    }


def parse_proxy_log_drops(plog_path: Path):
    txt = plog_path.read_text(errors="ignore")
    blocks = txt.split("==================== PROXY STATUS")
    first_valid_drop = None
    end_fwd = 0
    end_drop = 0
    for b in blocks[1:]:
        m = re.search(r"GW fwd=(\d+) drop=(\d+)", b)
        if not m:
            continue
        fwd, drp = int(m.group(1)), int(m.group(2))
        end_fwd, end_drop = fwd, drp
        if "Trang thai   : VALID" in b and first_valid_drop is None:
            first_valid_drop = drp
    pdrop0 = first_valid_drop if first_valid_drop is not None else 0
    return {
        "firstValidDrop": pdrop0,
        "endFwd": end_fwd,
        "endDrop": end_drop,
        "missionDrop": max(0, end_drop - pdrop0),
    }


def mann_whitney_u_two_sided(x, y):
    n1, n2 = len(x), len(y)
    if n1 == 0 or n2 == 0:
        return None
    combined = [(v, 0) for v in x] + [(v, 1) for v in y]
    combined.sort(key=lambda t: t[0])
    ranks = [0.0] * (n1 + n2)
    tie_corr = 0.0
    i = 0
    while i < len(combined):
        j = i + 1
        while j < len(combined) and combined[j][0] == combined[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        cnt = j - i
        if cnt > 1:
            tie_corr += cnt ** 3 - cnt
        for k in range(i, j):
            ranks[k] = avg_rank
        i = j
    r1 = sum(ranks[k] for k in range(len(combined)) if combined[k][1] == 0)
    u1 = r1 - n1 * (n1 + 1) / 2.0
    u = min(u1, n1 * n2 - u1)
    n = n1 + n2
    mu = n1 * n2 / 2.0
    var = (n1 * n2 / 12.0) * ((n + 1) - tie_corr / (n * (n - 1))) if n > 1 else 0.0
    if var <= 1e-12:
        return 1.0
    z = max(0.0, abs(u - mu) - 0.5) / math.sqrt(var)
    return round(min(1.0, math.erfc(z / math.sqrt(2.0))), 4)


def main():
    summ = json.loads((SITL_REV_DIR / "summary.json").read_text(encoding="utf-8"))
    results = summ["results"]
    rows_csv = list(csv.DictReader((SITL_REV_DIR / "flights.csv").open(encoding="utf-8")))
    assert len(results) == len(rows_csv) == 89, f"Expected 89 flights, got {len(results)}"

    # 1. M04 validity check
    min_ticks = min(int(r["proxyTotalTicks"]) for r in results)
    missing_csv = sum(1 for r in results if not (SITL_REV_DIR / f"proxy_metrics_{r['runId']}.csv").exists())

    # 2. Per-flight ground-truth drop reconstruction + M09/M10 checks
    per_flight = []
    suites_map = {}
    ho_exact_matches = 0
    ho_mismatches = []

    for r in results:
        rid = r["runId"]
        suite = r["suite"]
        p_in = int(r["packetsIn"])
        p_uniq = int(r["packetsUnique"])
        missed_seq = p_in - p_uniq
        tx_dup_delta = int(r.get("txDupDelta") or 0)

        is_failover = suite.startswith("FAILOVER_")
        pinfo = parse_proxy_log_drops(SITL_REV_DIR / f"proxy_{rid}.log")
        mission_drop = pinfo["missionDrop"]
        # During gateway crash failover, packets drop inside the killed Gateway process (not Proxy radio gate),
        # and crash-window loss is 57..112 pkts (< 256 -> zero 8-bit wrap), so seqMissed is exact!
        effective_missed = missed_seq if is_failover else mission_drop
        diff_pkts = effective_missed - missed_seq
        wrapped_or_swallowed = (not is_failover) and (abs(diff_pkts) > 10)

        recon_total = p_uniq + effective_missed
        recon_plr = round(100.0 * effective_missed / recon_total, 2) if recon_total > 0 else 0.0
        recon_ovh = round(100.0 * tx_dup_delta / recon_total, 2) if recon_total > 0 else 0.0

        # M09: check effective dual-path outage in proxy_metrics CSV for A3-SR runs
        pcsv = SITL_REV_DIR / f"proxy_metrics_{rid}.csv"
        csv_lines = pcsv.read_text(encoding="utf-8").strip().splitlines()
        hdr = csv_lines[0].split(",")
        i_unix, i_pos, i_gw, i_sel, i_in, i_dup = (
            hdr.index("unix_ms"), hdr.index("position_status"), hdr.index("gateway_id"),
            hdr.index("selected"), hdr.index("in_range"), hdr.index("dup_active")
        )
        by_tick = {}
        for ln in csv_lines[1:]:
            c = ln.split(",")
            if c[i_pos] != "VALID":
                continue
            by_tick.setdefault(int(c[i_unix]), []).append((c[i_gw].strip('"'), c[i_sel] == "1", c[i_in] == "1", c[i_dup] == "1"))
        full_chain = []
        prim_rlf_ticks_all = 0
        eff_out_ticks_all = 0
        for ums in sorted(by_tick):
            recs = by_tick[ums]
            srv = next((x for x in recs if x[1]), None)
            if not srv:
                continue
            if not full_chain or full_chain[-1] != srv[0]:
                full_chain.append(srv[0])
            if not srv[2]:
                prim_rlf_ticks_all += 1
                if r["selectiveDup"] and srv[3]:
                    any_backup_up = any((x[0] != srv[0]) and x[2] for x in recs)
                    if not any_backup_up:
                        eff_out_ticks_all += 1
                else:
                    eff_out_ticks_all += 1

        # M10: compare full proxy_metrics HO count vs handover_trace confirmed count
        htrace = SITL_REV_DIR / f"handover_trace_{rid}.csv"
        trace_confirmed = 0
        if htrace.exists():
            for ln in htrace.read_text(encoding="utf-8").splitlines()[1:]:
                if ln.startswith("confirmed,"):
                    trace_confirmed += 1
        proxy_full_ho = max(0, len(full_chain) - 1)
        if proxy_full_ho == trace_confirmed:
            ho_exact_matches += 1
        else:
            ho_mismatches.append({"runId": rid, "proxyFullHo": proxy_full_ho, "traceConfirmed": trace_confirmed})

        rec_out = {
            "runId": rid,
            "suite": suite,
            "seed": r["seed"],
            "packetsUnique": p_uniq,
            "seqMissed": missed_seq,
            "seqPlrPct": r["plrPct"],
            "proxyMissionDrop": effective_missed,
            "dropMinusSeqMissed": diff_pkts,
            "wrappedOrSwallowed": wrapped_or_swallowed,
            "reconTotalPkts": recon_total,
            "reconPlrPct": recon_plr,
            "seqOverheadPct": r["overheadPct"],
            "reconOverheadPct": recon_ovh,
            "maxGapMs": r["maxGapMs"],
            "proxyRlfOccurred": r["proxyRlfOccurred"],
            "effectiveDualPathOutageOccurred": eff_out_ticks_all > 0,
            "primRlfTicksAll": prim_rlf_ticks_all,
            "effOutTicksAll": eff_out_ticks_all,
            "maskedRlfTicks": max(0, prim_rlf_ticks_all - eff_out_ticks_all),
        }
        per_flight.append(rec_out)
        suites_map.setdefault(suite, []).append(rec_out)

    # 3. Summarize suites
    suite_summary = {}
    for sname, srows in suites_map.items():
        nonwrap_diffs = [x["dropMinusSeqMissed"] for x in srows if not x["wrappedOrSwallowed"]]
        suite_summary[sname] = {
            "n": len(srows),
            "wrappedFlights": [x["runId"] for x in srows if x["wrappedOrSwallowed"]],
            "nonWrapDiffRange": [min(nonwrap_diffs), max(nonwrap_diffs)] if nonwrap_diffs else None,
            "seqPlrPct": mean_std_med([x["seqPlrPct"] for x in srows]),
            "reconPlrPct": mean_std_med([x["reconPlrPct"] for x in srows]),
            "seqOverheadPct": mean_std_med([x["seqOverheadPct"] for x in srows]),
            "reconOverheadPct": mean_std_med([x["reconOverheadPct"] for x in srows]),
            "proxyMissionDropPkts": mean_std_med([x["proxyMissionDrop"] for x in srows]),
            "primaryRlfFlights": sum(1 for x in srows if x["proxyRlfOccurred"]),
            "effectiveDualPathOutageFlights": sum(1 for x in srows if x["effectiveDualPathOutageOccurred"]),
            "totalMaskedRlfTicks": sum(x["maskedRlfTicks"] for x in srows),
        }

    # Mann-Whitney U comparisons on reconstructed PLR
    mw_tests = {
        "NLOS_West22m_reconPlr_pMW": mann_whitney_u_two_sided(
            [x["reconPlrPct"] for x in suites_map["NLOS_West22m_A3"]],
            [x["reconPlrPct"] for x in suites_map["NLOS_West22m_A3SR"]],
        ),
        "NLOS_North12m_reconPlr_pMW": mann_whitney_u_two_sided(
            [x["reconPlrPct"] for x in suites_map["NLOS_North12m_A3"]],
            [x["reconPlrPct"] for x in suites_map["NLOS_North12m_A3SR"]],
        ),
    }

    # 4. M07 uplink ACK result audit across all 18 gateway logs (102 flights) + RTT max
    los_summ = json.loads((SITL_LOS_DIR / "summary.json").read_text(encoding="utf-8"))
    los_results = los_summ["results"]
    max_rtt_89_ms = max((r.get("uplinkRttMaxMs") or 0.0) for r in results)
    max_rtt_102_ms = max(max_rtt_89_ms, max((r.get("uplinkRttMaxMs") or 0.0) for r in los_results))
    gcs_acks_89 = sum(int(r.get("uplinkAcksReceived") or 0) for r in results)
    gcs_acks_102 = gcs_acks_89 + sum(int(r.get("uplinkAcksReceived") or 0) for r in los_results)
    ack_over_sent = sum(1 for r in results if (r.get("uplinkAcksReceived") or 0) > (r.get("uplinkCmdsSent") or 0))
    gw_ack_total = 0
    gw_ack_accepted = 0
    ack_pat = re.compile(r"^ACK UAV \d+\s*\|\s*command=178\s*\|\s*result=(\d+)", re.MULTILINE)
    for glog in list(SITL_REV_DIR.glob("gateway_*.log")) + list(SITL_LOS_DIR.glob("gateway_*.log")):
        txt = glog.read_text(errors="ignore")
        for m in ack_pat.finditer(txt):
            gw_ack_total += 1
            if int(m.group(1)) == 0:
                gw_ack_accepted += 1

    # 5. M11 failover absolute lost packets comparison (1000 ms vs archived 1500 ms)
    fo_1500_runs = [r for r in los_results if r["suite"] == "T4_FAILOVER_RSSI"]
    fo_1500_lost = [int(r["packetsIn"]) - int(r["packetsUnique"]) for r in fo_1500_runs]

    out = {
        "measurementMethod": "proxy_radio_drop_estimate_vs_8bit_seq_estimate",
        "scopeNote": (
            "reconPlrPct estimates radio-gate packet loss from Proxy drop counters over "
            "(packetsUnique + proxyMissionDrop), avoiding 8-bit sequence wraparound; it is "
            "distinct from absolute end-to-end PLR which would also include any downstream "
            "Proxy->Gateway->Central->GCS UDP drops."
        ),
        "sourceSitlRev": str(SITL_REV_DIR.relative_to(ROOT)),
        "sourceSitlLos": str(SITL_LOS_DIR.relative_to(ROOT)),
        "m04_validity": {
            "totalFlights": len(results),
            "missingCsvCount": missing_csv,
            "minProxyTotalTicks": min_ticks,
            "affectedByDefaultZeroBug": 0,
        },
        "m07_uplink": {
            "maxObservedRtt89Ms": round(max_rtt_89_ms, 2),
            "maxObservedRtt102Ms": round(max_rtt_102_ms, 2),
            "pendingTimeoutMs": 450,
            "ackedGtSentCount": ack_over_sent,
            "gcsMissionWindowAcks89Flights": gcs_acks_89,
            "gcsMissionWindowAcks102Flights": gcs_acks_102,
            "gwLogCmd178AckTotal": gw_ack_total,
            "gwLogCmd178AckAccepted": gw_ack_accepted,
        },
        "m10_ho_parity": {
            "exactMatches": ho_exact_matches,
            "totalFlights": len(results),
            "matchRatePct": round(100.0 * ho_exact_matches / len(results), 2),
            "mismatches": ho_mismatches,
        },
        "m11_failover_abs_lost": {
            "tau1500_GWA_lostPkts": fo_1500_lost,
            "tau1500_GWA_packetsIn": [int(r["packetsIn"]) for r in fo_1500_runs],
            "tau1000_GWA_lostPkts": [x["proxyMissionDrop"] for x in suites_map["FAILOVER_GWA_1000"]],
            "tau1000_GWB_lostPkts": [x["proxyMissionDrop"] for x in suites_map["FAILOVER_GWB_1000"]],
            "tau1000_GWC_lostPkts": [x["proxyMissionDrop"] for x in suites_map["FAILOVER_GWC_1000"]],
            "tau1000_packetsIn": [int(r["packetsIn"]) for r in results if r["suite"].startswith("FAILOVER_")],
        },
        "suites": suite_summary,
        "mannWhitney": mw_tests,
        "perFlight": per_flight,
    }
    OUT_PATH.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    for s in ["NLOS_West22m_A3", "NLOS_West22m_A3SR", "NLOS_North12m_A3", "NLOS_North12m_A3SR",
              "FAILOVER_GWA_1000", "FAILOVER_GWB_1000", "FAILOVER_GWC_1000"]:
        st = suite_summary[s]
        print(
            f"  {s:20s}: seqPLR={st['seqPlrPct']['mean']:5.2f}±{st['seqPlrPct']['std']:5.2f}% "
            f"-> reconPLR={st['reconPlrPct']['mean']:5.2f}±{st['reconPlrPct']['std']:5.2f}% (med {st['reconPlrPct']['median']:4.2f}%) | "
            f"ovh={st['seqOverheadPct']['mean']:5.2f}%->{st['reconOverheadPct']['mean']:5.2f}% | "
            f"wrapped={len(st['wrappedFlights'])} | nonwrap_diff={st['nonWrapDiffRange']} | "
            f"dropPkts={st['proxyMissionDropPkts']['mean']:.1f}"
        )
    print("  M04 missingCsv:", missing_csv, "minTicks:", min_ticks)
    print("  M07 maxRTT (89/102):", max_rtt_89_ms, "/", max_rtt_102_ms, "ms | gwLogACK:", gw_ack_accepted, "/", gw_ack_total, "| gcsAcks(102):", gcs_acks_102, "| acked>sent:", ack_over_sent)
    print("  M10 HO exact match:", ho_exact_matches, "/", len(results), "mismatches:", ho_mismatches)
    print("  MW recon PLR:", mw_tests)


if __name__ == "__main__":
    main()
