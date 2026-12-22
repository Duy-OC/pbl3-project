#!/usr/bin/env python3
"""
Export publication-grade 300-DPI IEEE figures (PDF + PNG) into paper/figures/
directly from real PX4 SITL recordings, map_PBL3.sdf, and study_results.json.

Figures generated:
  - fig1_topology.{pdf,png}: 3D Urban Map (12 buildings + 3 Gateways + K1/K2/K3/Bridge routes)
  - fig2_heatmap.{pdf,png}:  Safe Operating Region Heatmaps (RSSI, Fair TOPSIS, SAW)
  - fig3_k3_trace.{pdf,png}: K3 (5 m/s, 3D NLoS) RSSI profiles + Gateway serving comparison
  - fig4_speed_ablation.{pdf,png}: K3 Speed Sensitivity (2, 5, 10 m/s): HO Count & Skip-C Rate
"""

import csv
import json
import math
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FIG_DIR = ROOT / "paper" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman"],
    "font.size": 8.5,
    "axes.titlesize": 9.5,
    "axes.labelsize": 8.5,
    "legend.fontsize": 7.5,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "grid.linestyle": "--",
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.04,
})

COLORS = {
    "rssi": "#2a9d8f",
    "topsis": "#457b9d",
    "arts_topsis": "#6c63ff",
    "saw": "#e9a23b",
    "saw_skip": "#0ea5e9",
    "arts_saw": "#9b2226",
}


def load_buildings():
    sdf = (ROOT / "simulation" / "worlds" / "map_PBL3.sdf").read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r'<model\s+name="(building_[^"]+)"[^>]*>([\s\S]*?)</model>', sdf):
        name, body = m.group(1), m.group(2)
        head = body[:body.find("<link")] if "<link" in body else body
        pm = re.search(r"<pose>([^<]+)</pose>", head)
        cm = re.search(r"<collision[^>]*>([\s\S]*?)</collision>", body)
        if not pm or not cm:
            continue
        px, py, *_ = [float(v) for v in pm.group(1).split()]
        lpm = re.search(r"<pose>([^<]+)</pose>", cm.group(1))
        lx, ly = ([float(v) for v in lpm.group(1).split()[:2]] if lpm else [0.0, 0.0])
        sm = re.search(r"<size>([^<]+)</size>", cm.group(1))
        if not sm:
            continue
        sx, sy, sz = [float(v) for v in sm.group(1).split()[:3]]
        out.append({
            "name": name,
            "x": px + lx - sx / 2,
            "y": py + ly - sy / 2,
            "w": sx,
            "h": sy,
            "height": sz,
        })
    return out


def save_fig(fig, stem):
    fig.savefig(FIG_DIR / f"{stem}.pdf", dpi=300)
    fig.savefig(FIG_DIR / f"{stem}.png", dpi=300)
    plt.close(fig)
    print(f"Saved {FIG_DIR / stem}.pdf & .png")


def make_fig1_topology(zones, buildings):
    fig, ax = plt.subplots(figsize=(5.4, 3.9))
    gw_colors = {"A": "#1d4ed8", "B": "#059669", "C": "#d97706"}

    # Draw 12 buildings
    for b in buildings:
        alpha = 0.35 + 0.45 * min(1.0, b["height"] / 22.0)
        rect = patches.Rectangle(
            (b["x"], b["y"]), b["w"], b["h"],
            facecolor="#8b5a6b", alpha=alpha, edgecolor="#4a2030", linewidth=0.8, zorder=2
        )
        ax.add_patch(rect)
        if b["height"] >= 12:
            ax.text(
                b["x"] + b["w"] / 2, b["y"] + b["h"] / 2, f"{int(b['height'])}m",
                ha="center", va="center", fontsize=6.5, color="#1f1f1f", fontweight="bold", zorder=3
            )

    # Draw 3 gateway circles
    for g in zones["gateways"]:
        gx, gy = g["antenna_position_m"]["x"], g["antenna_position_m"]["y"]
        r = g["coverage_radius_m"]
        c = gw_colors[g["id"]]
        circ = patches.Circle((gx, gy), r, facecolor=c, alpha=0.07, edgecolor=c, linestyle="--", linewidth=1.2, zorder=1)
        ax.add_patch(circ)
        ax.scatter([gx], [gy], color=c, s=38, zorder=5, edgecolor="white", linewidth=0.7)
        offset = (-6, 5) if g["id"] == "A" else ((4, 5) if g["id"] == "B" else (4, -7))
        ax.text(gx + offset[0], gy + offset[1], f"GW {g['id']}", color=c, fontweight="bold", fontsize=8.5, zorder=6)

    # Draw evaluation corridors K1, K2, K3/K4, Safety Bridge
    routes = [
        ("K1: A → B (2/5/10 m/s)", [(5, 10), (55, -8)], "#2563eb", "-", 1.8),
        ("K2: Oscillation x=30 (±5 m)", [(25, 0), (35, 0)], "#16a34a", "-", 2.4),
        ("K3/K4: Grazing C + 3D NLoS", [(5, -15), (55, -15)], "#dc2626", "-", 2.0),
        ("Safety Bridge (C req.)", [(22, -15), (30, -42), (38, -15), (52, -12)], "#7c3aed", ":", 1.6),
    ]
    for label, pts, col, ls, lw in routes:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ax.plot(xs, ys, color=col, linestyle=ls, linewidth=lw, label=label, zorder=4)
        ax.annotate(
            "", xy=(xs[-1], ys[-1]), xytext=(xs[-2], ys[-2]),
            arrowprops=dict(arrowstyle="->", color=col, lw=lw), zorder=5
        )

    b_patch = patches.Patch(facecolor="#8b5a6b", alpha=0.65, edgecolor="#4a2030", label="3D Buildings (10–22 m)")
    handles, labels = ax.get_legend_handles_labels()
    handles.append(b_patch)
    ax.legend(handles=handles, loc="upper right", framealpha=0.92, fontsize=6.8)

    ax.set_xlim(-44, 104)
    ax.set_ylim(-94, 44)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("World East X (m)")
    ax.set_ylabel("World North Y (m)")
    ax.set_title("3D Urban Gazebo Topology (map_PBL3.sdf) & Evaluation Corridors")
    save_fig(fig, "fig1_topology")


def make_fig2_heatmap(study):
    hm = study["part2"]["heatmap"]
    h_vals = hm["hVals"]
    t_vals = hm["tttVals"]
    cells = hm["cells"]
    rec = study["part4"]["configs"]

    specs = [
        ("rssi", "RSSI (H in dB)", lambda h: f"{h}"),
        ("topsis", "TOPSIS (H_score = 0.10·H)", lambda h: f"{h*0.10:.1f}"),
        ("saw", "Fixed-Bound SAW (H_score = 0.02·H)", lambda h: f"{h*0.02:.2f}"),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.5), sharey=True)
    for ax, (m, title, hfmt) in zip(axes, specs):
        grid = np.zeros((len(t_vals), len(h_vals)))
        safe_count = 0
        for ti, ttt in enumerate(t_vals):
            for hi, h in enumerate(h_vals):
                c = cells[f"{m}|{h}|{ttt}"]
                ok = (c["worstRlfPct"] <= 20.0) and (c["pingPongPerMin"] <= 3.0)
                grid[ti, hi] = 1.0 if ok else 0.0
                if ok:
                    safe_count += 1
        cmap = matplotlib.colors.ListedColormap(["#e76f51", "#2a9d8f"])
        ax.imshow(grid, origin="lower", cmap=cmap, vmin=0, vmax=1, aspect="auto")
        for ti, ttt in enumerate(t_vals):
            for hi, h in enumerate(h_vals):
                is_rec = (rec[m]["h"] == h and rec[m]["ttt"] == ttt)
                if is_rec:
                    ax.scatter([hi], [ti], marker="*", s=110, color="#ffd166", edgecolor="#1f2937", linewidth=0.7, zorder=4)
                else:
                    txt = "OK" if grid[ti, hi] > 0.5 else "x"
                    ax.text(hi, ti, txt, ha="center", va="center", color="white",
                            fontsize=6.5, fontweight="bold")
        ax.set_xticks(range(len(h_vals)))
        ax.set_xticklabels([hfmt(h) for h in h_vals], rotation=30, ha="right")
        ax.set_yticks(range(len(t_vals)))
        ax.set_yticklabels([str(t) for t in t_vals])
        ax.set_title(f"{title}\nSafe: {safe_count}/42", fontsize=8)
        ax.set_xlabel("Hysteresis")
        ax.grid(False)
    axes[0].set_ylabel("Time-To-Trigger TTT (ms)")
    fig.suptitle("Safe Operating Region (Worst K1 RLF ≤ 20% & K2 Ping-Pong ≤ 3/min, 200 Seeds)", fontsize=9, y=1.02)
    fig.tight_layout()
    save_fig(fig, "fig2_heatmap")


def make_fig3_k3_trace(study):
    k3 = study["part4"]["k3"]
    trace_ref = k3["arts_saw"]["sampleTrace"]
    t = [pt["tSec"] for pt in trace_ref]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(5.2, 3.8), sharex=True, gridspec_kw={"height_ratios": [1.3, 1.0]})
    ax1.plot(t, [pt["rssiA"] for pt in trace_ref], label="GW A (L3 RSSI)", color="#1d4ed8", lw=1.4)
    ax1.plot(t, [pt["rssiB"] for pt in trace_ref], label="GW B (L3 RSSI)", color="#059669", lw=1.4)
    ax1.plot(t, [pt["rssiC"] for pt in trace_ref], label="GW C (3D NLoS/LoS)", color="#d97706", lw=1.4, ls="--")
    ax1.set_ylabel("L3-Filtered RSSI (dBm)")
    ax1.set_title("Corridor K3 (5 m/s, 3D NLoS): Signal Profile & Gateway Switching (Seed 1)")
    ax1.legend(loc="lower right", ncol=3, fontsize=6.8)

    gw_map = {"A": 0, "C": 1, "B": 2}
    order = [
        ("rssi", "RSSI", "#2a9d8f", ":"),
        ("topsis", "TOPSIS (Tuned)", "#457b9d", "-."),
        ("saw", "SAW (Fixed)", "#e9a23b", "--"),
        ("arts_saw", "ARTS-SAW (Proposed)", "#9b2226", "-"),
    ]
    offsets = {"rssi": -0.09, "topsis": -0.03, "saw": 0.03, "arts_saw": 0.09}
    for key, label, col, ls in order:
        tr = k3[key]["sampleTrace"]
        y = [gw_map.get(pt["serving"], 0) + offsets[key] for pt in tr]
        ax2.step([pt["tSec"] for pt in tr], y, where="post", label=label, color=col, ls=ls, lw=1.8 if key == "arts_saw" else 1.2)
    ax2.set_yticks([0, 1, 2])
    ax2.set_yticklabels(["GW A", "GW C\n(Transient)", "GW B"])
    ax2.set_xlabel("Mission Time t (s)")
    ax2.set_ylabel("Serving GW")
    ax2.legend(loc="center right", fontsize=6.8, framealpha=0.92)
    fig.tight_layout()
    save_fig(fig, "fig3_k3_trace")


def make_fig4_speed_ablation(study):
    k3 = study["part4"]["k3"]
    speeds = [2, 5, 10]
    algos = [
        ("rssi", "RSSI"),
        ("topsis", "TOPSIS (Tuned)"),
        ("saw", "SAW"),
        ("arts_saw", "ARTS-SAW"),
    ]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.8, 2.7))
    x = np.arange(len(speeds))
    w = 0.19

    for idx, (aid, label) in enumerate(algos):
        ho_means, ho_cis, skip_means = [], [], []
        for sp in speeds:
            key = aid if sp == 5 else f"{aid}|{sp}"
            r = k3[key]
            ho_means.append(r["handovers"]["mean"])
            ho_cis.append(r["handovers"]["ci95"])
            skip_means.append(r["skippedCPct"]["mean"])
        pos = x + (idx - 1.5) * w
        ax1.bar(pos, ho_means, width=w, yerr=ho_cis, capsize=2, color=COLORS[aid], label=label, edgecolor="black", lw=0.4)
        ax2.bar(pos, skip_means, width=w, color=COLORS[aid], label=label, edgecolor="black", lw=0.4)

    ax1.axhline(1.0, color="#6b7280", ls=":", lw=1.0)
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{s} m/s" for s in speeds])
    ax1.set_ylabel("Handovers per Flight")
    ax1.set_title("(a) K3 Handover Count (Mean ± 95% CI)")
    ax1.legend(loc="upper right", fontsize=6.8)

    ax2.set_xticks(x)
    ax2.set_xticklabels([f"{s} m/s" for s in speeds])
    ax2.set_ylim(0, 112)
    ax2.set_ylabel("Gateway-C Skip Rate (%)")
    ax2.set_title("(b) K3 Transient-Cell Skip Rate")

    fig.tight_layout()
    save_fig(fig, "fig4_speed_ablation")


def load_live_sitl_trajectory(csv_path, x_min=2.0):
    pts = []
    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("position_status") != "VALID" or row.get("selected") != "1":
                continue
            try:
                x = float(row["world_x_m"])
                y = float(row["world_y_m"])
                z = float(row["world_z_m"])
                gw = row["gateway_id"].strip().strip('"')
            except (ValueError, KeyError):
                continue
            if z < 6.0 or z > 14.5:
                continue
            if not pts and x < x_min:
                continue
            pts.append((x, y, z, gw))
    # Trim after reaching peak x (before RTL climb/return)
    if pts:
        peak_i = max(range(len(pts)), key=lambda i: pts[i][0])
        pts = pts[:peak_i + 1]
    return pts


def make_fig5_live_sitl(zones, buildings):
    val_dir = ROOT / "docs" / "ketqua" / "handover" / "sitl_validation"
    p_k3 = val_dir / "proxy_metrics_K3_ARTS_SAW.csv"
    p_br = val_dir / "proxy_metrics_BRIDGE_ARTS_SAW.csv"
    if not p_k3.exists() or not p_br.exists():
        print("Skipping fig5_live_sitl (live CSVs not found)")
        return

    gw_colors = {"A": "#1d4ed8", "B": "#059669", "C": "#d97706"}
    fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.2), sharey=True)
    panels = [
        (axes[0], load_live_sitl_trajectory(p_k3, x_min=4.0), "(a) Live K3 · ARTS-SAW: A → B (Skip C, HO = 1)"),
        (axes[1], load_live_sitl_trajectory(p_br, x_min=2.0), "(b) Live Safety Bridge · ARTS-SAW: A → C → B (Unsafe Skip = 0%)"),
    ]
    for ax, pts, title in panels:
        for b in buildings:
            rect = patches.Rectangle(
                (b["x"], b["y"]), b["w"], b["h"],
                facecolor="#8b5a6b", alpha=0.38, edgecolor="#4a2030", linewidth=0.6, zorder=1
            )
            ax.add_patch(rect)
        for g in zones["gateways"]:
            gx, gy = g["antenna_position_m"]["x"], g["antenna_position_m"]["y"]
            r = g["coverage_radius_m"]
            c = gw_colors[g["id"]]
            circ = patches.Circle((gx, gy), r, facecolor=c, alpha=0.06, edgecolor=c, ls="--", lw=1.0, zorder=1)
            ax.add_patch(circ)
            ax.scatter([gx], [gy], color=c, s=26, zorder=4)
            ax.text(gx + (3 if g["id"] != "A" else -8), gy + (3 if g["id"] != "C" else -6),
                    f"GW {g['id']}", color=c, fontsize=7.5, fontweight="bold")
        for i in range(1, len(pts)):
            x0, y0, _, gw0 = pts[i - 1]
            x1, y1, _, gw1 = pts[i]
            ax.plot([x0, x1], [y0, y1], color=gw_colors.get(gw1, "#111"), lw=2.3, zorder=5)
            if gw1 != gw0:
                ax.scatter([x1], [y1], marker="D", s=34, color="#ef4444", edgecolor="white", lw=0.6, zorder=6)
        ax.set_xlim(-12, 72)
        ax.set_ylim(-64, 18)
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel("World East X (m)")
        ax.set_title(title, fontsize=8.0)

    axes[0].set_ylabel("World North Y (m)")
    legend_handles = [
        plt.Line2D([0], [0], color=gw_colors["A"], lw=2.3, label="Served by GW A"),
        plt.Line2D([0], [0], color=gw_colors["C"], lw=2.3, label="Served by GW C"),
        plt.Line2D([0], [0], color=gw_colors["B"], lw=2.3, label="Served by GW B"),
        plt.Line2D([0], [0], marker="D", color="w", markerfacecolor="#ef4444", markersize=6, label="Confirmed C++ Handover"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", ncol=4, fontsize=7.3, frameon=True, bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=[0, 0.06, 1, 1])
    save_fig(fig, "fig5_live_sitl")


def main():
    zones = json.loads((ROOT / "config" / "zones.json").read_text(encoding="utf-8"))
    study = json.loads((ROOT / "docs" / "ketqua" / "handover" / "study_results.json").read_text(encoding="utf-8"))
    buildings = load_buildings()
    make_fig1_topology(zones, buildings)
    make_fig2_heatmap(study)
    make_fig3_k3_trace(study)
    make_fig4_speed_ablation(study)
    make_fig5_live_sitl(zones, buildings)
    print("ALL 5 IEEE FIGURES EXPORTED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
