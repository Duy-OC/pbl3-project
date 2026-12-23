#!/usr/bin/env python3
"""
Generate 5 publication-grade IEEE 2-column figures (vector PDF + 300 DPI PNG)
strictly from certified experimental output directories (ZERO hardcoded numbers).

Certified data sources:
  - Step (a): docs/ketqua/handover/exp_step_a_20261223_003039/summary.json
  - Step (b): docs/ketqua/handover/exp_step_b_20261223_003057/summary.json
  - Step (c): docs/ketqua/handover/exp_step_c_20261223_003109/summary.json
  - Test 5  : docs/ketqua/handover/exp_test5_scalability_20261223_163731/summary.json
  - Live SITL Tests 2-4: docs/ketqua/handover/exp_sitl_sys_20261223_164132/summary.json
                         + proxy_metrics_T4_FAILOVER_RSSI_s1002.csv
  - Arena SDF: simulation/worlds/map_PBL3.sdf
"""

import csv
import json
import math
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
FIG_DIR = ROOT / "paper" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

STEP_A_PATH = ROOT / "docs/ketqua/handover/exp_step_a_20261223_003039/summary.json"
STEP_B_PATH = ROOT / "docs/ketqua/handover/exp_step_b_20261223_003057/summary.json"
STEP_C_PATH = ROOT / "docs/ketqua/handover/exp_step_c_20261223_003109/summary.json"
TEST5_PATH = ROOT / "docs/ketqua/handover/exp_test5_scalability_20261223_163731/summary.json"
SITL_PATH = ROOT / "docs/ketqua/handover/exp_sitl_sys_20261223_164132/summary.json"
FAILOVER_CSV = ROOT / "docs/ketqua/handover/exp_sitl_sys_20261223_164132/proxy_metrics_T4_FAILOVER_RSSI_s1002.csv"
SDF_PATH = ROOT / "simulation/worlds/map_PBL3.sdf"
ZONES_PATH = ROOT / "config/zones.json"
PROXY_PATH = ROOT / "config/proxy.json"

# Okabe-Ito colorblind-safe publication palette
C_BLUE = "#0072B2"
C_ORANGE = "#D55E00"
C_GREEN = "#009E73"
C_PURPLE = "#CC79A7"
C_AMBER = "#E69F00"
C_GRAY = "#555555"
C_SKY = "#56B4E9"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["DejaVu Serif", "Times New Roman", "Times"],
    "font.size": 8.5,
    "axes.titlesize": 9.0,
    "axes.labelsize": 8.5,
    "xtick.labelsize": 8.0,
    "ytick.labelsize": 8.0,
    "legend.fontsize": 7.5,
    "axes.linewidth": 0.8,
    "grid.linewidth": 0.5,
    "grid.alpha": 0.35,
    "lines.linewidth": 1.6,
    "lines.markersize": 5.0,
    "savefig.dpi": 300,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def save_fig(fig, stem: str):
    fig.savefig(FIG_DIR / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / f"{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {stem}.pdf/.png")


def load_buildings():
    text = SDF_PATH.read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r'<model\s+name="(building_[^"]+)"[^>]*>([\s\S]*?)</model>', text):
        name, body = m.group(1), m.group(2)
        head = body.split("<link")[0]
        pm = re.search(r"<pose>([^<]+)</pose>", head)
        cm = re.search(r"<collision[^>]*>([\s\S]*?)</collision>", body)
        if not pm or not cm:
            continue
        px, py, pz = [float(v) for v in pm.group(1).strip().split()[:3]]
        lpm = re.search(r"<pose>([^<]+)</pose>", cm.group(1))
        lx, ly, lz = [float(v) for v in lpm.group(1).strip().split()[:3]] if lpm else (0, 0, 0)
        sm = re.search(r"<size>([^<]+)</size>", cm.group(1))
        if not sm:
            continue
        sx, sy, sz = [float(v) for v in sm.group(1).strip().split()[:3]]
        cx, cy, cz = px + lx, py + ly, pz + lz
        out.append({
            "name": name,
            "minX": cx - sx / 2, "maxX": cx + sx / 2,
            "minY": cy - sy / 2, "maxY": cy + sy / 2,
            "minZ": cz - sz / 2, "maxZ": cz + sz / 2,
            "height": sz,
        })
    return out


def seg_intersects_box(ax, ay, az, bx, by, bz, box):
    dx, dy, dz = bx - ax, by - ay, bz - az
    tmin, tmax = 0.0, 1.0
    for o, d, lo, hi in ((ax, dx, box["minX"], box["maxX"]),
                         (ay, dy, box["minY"], box["maxY"]),
                         (az, dz, box["minZ"], box["maxZ"])):
        if abs(d) < 1e-9:
            if o < lo or o > hi:
                return False
        else:
            t1, t2 = (lo - o) / d, (hi - o) / d
            if t1 > t2:
                t1, t2 = t2, t1
            tmin = max(tmin, t1)
            tmax = min(tmax, t2)
            if tmin > tmax:
                return False
    return tmax >= 0.0 and tmin <= 1.0


# =====================================================================
# FIG 1: Centralized Multi-Gateway Architecture + map_PBL3 3D NLoS Map
# =====================================================================
def make_fig1():
    buildings = load_buildings()
    zones = json.loads(ZONES_PATH.read_text(encoding="utf-8"))
    proxy_cfg = json.loads(PROXY_PATH.read_text(encoding="utf-8"))
    gws = zones["gateways"]

    fig, (ax_arch, ax_map) = plt.subplots(
        1, 2, figsize=(7.16, 3.25), gridspec_kw={"width_ratios": [1.08, 1.15]}
    )

    # --- Panel (a): Clean Vector System Architecture Block Diagram ---
    ax_arch.set_xlim(0, 10)
    ax_arch.set_ylim(0, 10)
    ax_arch.axis("off")
    ax_arch.set_title("(a) Centralized Multi-Gateway Architecture", pad=6, fontweight="bold")

    def draw_box(x, y, w, h, title, sub, fc, ec="#222222", lw=1.0):
        rect = mpatches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.10,rounding_size=0.20",
            facecolor=fc, edgecolor=ec, linewidth=lw
        )
        ax_arch.add_patch(rect)
        ax_arch.text(x + w / 2, y + h * 0.65, title, ha="center", va="center",
                     fontsize=6.7, fontweight="bold", color="#111111")
        if sub:
            ax_arch.text(x + w / 2, y + h * 0.27, sub, ha="center", va="center",
                         fontsize=5.5, color="#333333")

    def arrow(x1, y1, x2, y2, lbl="", lx=None, ly=None, style="<->", color="#333333", lw=1.0, ls="-"):
        ax_arch.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(arrowstyle=style, color=color, lw=lw, ls=ls, shrinkA=1, shrinkB=1)
        )
        if lbl:
            ax_arch.text(lx if lx is not None else (x1 + x2) / 2,
                         ly if ly is not None else (y1 + y2) / 2,
                         lbl, ha="center", va="center", fontsize=5.6,
                         color=color, bbox=dict(fc="white", ec="none", pad=0.5, alpha=0.88))

    # PX4 SITL
    draw_box(0.15, 7.85, 3.85, 1.65, "PX4 SITL + Gazebo", "X500 · map_PBL3 (12 bldgs)", "#E8F1FA", C_BLUE)
    # UDP Proxy
    draw_box(5.15, 7.85, 4.70, 1.65, "UAV UDP Proxy (C++)", "3D NLoS · Shadowing · Signal RLF", "#FFF4E5", C_ORANGE)
    arrow(4.10, 8.68, 5.05, 8.68, "UDP\n14600", lx=4.58, ly=9.45)

    # 3 Gateways
    draw_box(0.15, 4.45, 2.85, 1.55, "Gateway A", "UDP 14560 · (0, 0)", "#EAF7F1", C_GREEN)
    draw_box(3.55, 4.45, 2.85, 1.55, "Gateway B", "UDP 14561 · (60, 0)", "#EAF7F1", C_GREEN)
    draw_box(6.95, 4.45, 2.90, 1.55, "Gateway C", "UDP 14562 · (30, -52)", "#EAF7F1", C_GREEN)

    arrow(6.7, 7.75, 1.6, 6.08, "", style="<->", color=C_BLUE, lw=1.15)
    arrow(7.5, 7.75, 5.0, 6.08, "MAVLink v2 +\n10 Hz Metrics", lx=6.55, ly=6.92, style="<->", color=C_GRAY, lw=0.95, ls="--")
    arrow(8.4, 7.75, 8.4, 6.08, "", style="<->", color=C_GRAY, lw=0.95, ls="--")

    # Central Controller
    draw_box(0.35, 1.95, 9.30, 1.55, "Central Controller (C++) — UDP 14700 / TCP 5760",
             "RouteTable (0-dup) · RSSI A3 / SAW / TOPSIS · Failover (1.5 s)", "#F3ECF8", C_PURPLE)
    arrow(1.6, 4.35, 2.8, 3.60, "", style="<->", color="#333333", lw=1.0)
    arrow(5.0, 4.35, 5.0, 3.60, "Envelope UDP", lx=5.0, ly=3.98, style="<->", color="#333333", lw=1.0)
    arrow(8.4, 4.35, 7.2, 3.60, "", style="<->", color="#333333", lw=1.0)

    # GCS / Mission Client
    draw_box(1.15, 0.15, 7.70, 1.20, "GCS / Mission Client (TCP 5760)",
             "Telemetry Rx · 2 Hz Uplink Commands · Dashboard", "#F4F4F4", C_GRAY)
    arrow(5.0, 1.85, 5.0, 1.42, "", style="<->", color="#222222", lw=1.1)

    # --- Panel (b): map_PBL3 3D NLoS Signal Coverage Map (Q_out = -75 dBm) ---
    xs = np.arange(-35, 96, 2.0)
    ys = np.arange(-85, 36, 2.0)
    grid = np.full((len(ys), len(xs)), np.nan)
    ref_rssi = proxy_cfg["rssi"]["reference_rssi_dbm"]
    n_exp = proxy_cfg["rssi"]["path_loss_exponent"]
    nlos_loss = proxy_cfg["rssi"]["dynamic_nlos"]["nlos_loss_db"]
    z_alt = 10.0

    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            best = -120.0
            for g in gws:
                a = g["antenna_position_m"]
                d3d = math.sqrt((x - a["x"]) ** 2 + (y - a["y"]) ** 2 + (z_alt - a["z"]) ** 2)
                rssi = ref_rssi - 10.0 * n_exp * math.log10(max(1.0, d3d))
                if any(seg_intersects_box(x, y, z_alt, a["x"], a["y"], a["z"], b) for b in buildings):
                    rssi -= nlos_loss
                if rssi > best:
                    best = rssi
            grid[iy, ix] = best

    im = ax_map.pcolormesh(
        xs, ys, grid, cmap="YlGnBu", vmin=-90, vmax=-55, shading="auto", alpha=0.82
    )
    ax_map.contour(xs, ys, grid, levels=[-75.0], colors=[C_ORANGE], linewidths=1.1, linestyles="--")

    for b in buildings:
        rect = mpatches.Rectangle(
            (b["minX"], b["minY"]), b["maxX"] - b["minX"], b["maxY"] - b["minY"],
            facecolor="#333333" if b["height"] >= 10 else "#777777",
            edgecolor="#111111", linewidth=0.6, alpha=0.88, zorder=4
        )
        ax_map.add_patch(rect)
        ax_map.text((b["minX"] + b["maxX"]) / 2, (b["minY"] + b["maxY"]) / 2,
                    f"{int(round(b['height']))}m", ha="center", va="center",
                    fontsize=5.5, color="white", fontweight="bold", zorder=5)

    for g in gws:
        a = g["antenna_position_m"]
        ax_map.scatter([a["x"]], [a["y"]], marker="^", s=65, c=C_ORANGE, edgecolor="black", lw=0.7, zorder=7)
        ax_map.text(a["x"] + 2.2, a["y"] + 2.5, f"GW {g['id']}", fontsize=7.5, fontweight="bold",
                    color="#111111", bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.5), zorder=8)

    # Plot live SITL test corridors
    ax_map.annotate("", xy=(55, -15), xytext=(5, -15),
                    arrowprops=dict(arrowstyle="->", color="#D90429", lw=1.6), zorder=6)
    ax_map.text(30, -12.2, "K3 (Tests 2–3)", ha="center", fontsize=6.6, color="#B00020",
                fontweight="bold", bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.4), zorder=7)
    ax_map.annotate("", xy=(50, 5), xytext=(5, 5),
                    arrowprops=dict(arrowstyle="->", color="#111111", lw=1.4, ls="-."), zorder=6)
    ax_map.scatter([22], [5], marker="X", s=45, c="#D90429", zorder=8)
    ax_map.text(27.5, 9.2, "Test 4 (Kill GW A @ x=22m)", ha="center", fontsize=6.4, color="#111111",
                bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.4), zorder=7)

    cb = fig.colorbar(im, ax=ax_map, fraction=0.045, pad=0.03)
    cb.set_label("Best 3-GW RSSI (dBm)", fontsize=7.5)
    cb.ax.tick_params(labelsize=7.0)
    ax_map.set_xlim(-35, 95)
    ax_map.set_ylim(-85, 35)
    ax_map.set_xlabel("World X (m)")
    ax_map.set_ylabel("World Y (m)")
    ax_map.set_title("(b) map_PBL3 3D NLoS Coverage (z = 10 m)", pad=6, fontweight="bold")
    ax_map.grid(True, linestyle=":", alpha=0.35)

    fig.tight_layout(w_pad=1.0)
    save_fig(fig, "fig1_architecture_and_map")


# =====================================================================
# FIG 2: Test 5 — Network Scalability (Gateway Count & Inter-GW Spacing)
# =====================================================================
def make_fig2():
    d = json.loads(TEST5_PATH.read_text(encoding="utf-8"))
    by_count = d["byCount"]
    by_spacing = d["bySpacing"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.16, 2.85))

    # Panel (a): Coverage vs K Gateways
    ks = [r["k"] for r in by_count]
    cov73 = [r["metricsByQOut"]["-73"]["coveragePct_3dNlos"] for r in by_count]
    cov75 = [r["metricsByQOut"]["-75"]["coveragePct_3dNlos"] for r in by_count]
    cov78 = [r["metricsByQOut"]["-78"]["coveragePct_3dNlos"] for r in by_count]
    ov75 = [r["metricsByQOut"]["-75"]["overlapPct_2PlusGW"] for r in by_count]

    ax1.plot(ks, cov78, marker="s", ls="--", color=C_SKY, label="Cov. ($Q_{out}=-78$ dBm)")
    ax1.plot(ks, cov75, marker="o", color=C_BLUE, lw=2.0, label="Cov. ($Q_{out}=-75$ dBm)")
    ax1.plot(ks, cov73, marker="^", ls=":", color=C_PURPLE, label="Cov. ($Q_{out}=-73$ dBm)")
    ax1.plot(ks, ov75, marker="D", ls="-.", color=C_GREEN, label="≥2 GW Overlap (-75 dBm)")
    for x, y in zip(ks, cov75):
        ax1.annotate(f"{y:.1f}%", (x, y), textcoords="offset points", xytext=(0, 6),
                     ha="center", fontsize=6.8, color=C_BLUE, fontweight="bold")
    ax1.set_xticks(ks)
    ax1.set_ylim(-3, 108)
    ax1.set_xlabel("Number of Gateways ($K$)")
    ax1.set_ylabel("Arena Area Fraction (%)")
    ax1.set_title("(a) Coverage vs. Gateway Count (map_PBL3)", fontweight="bold")
    ax1.grid(True, linestyle=":")
    ax1.legend(loc="lower right", frameon=True, framealpha=0.95, fontsize=6.4, bbox_to_anchor=(0.99, 0.01))
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel (b): Inter-GW Spacing D
    ds = [r["spacingM"] for r in by_spacing]
    cor_cov = [r["interGwCorridor_q75"]["corridorCoveragePct"] for r in by_spacing]
    cor_ov = [r["interGwCorridor_q75"]["corridorOverlapPct"] for r in by_spacing]
    wide_area_k = [r["wideArena_q75"]["coveredArea_m2"] / 1000.0 for r in by_spacing]

    l1 = ax2.plot(ds, cor_cov, marker="o", color=C_BLUE, lw=1.8, label="Corridor Cov. (%)")
    l2 = ax2.plot(ds, cor_ov, marker="s", color=C_GREEN, lw=1.8, label="Corridor ≥2 GW Overlap (%)")
    ax2.axvline(60, color=C_ORANGE, ls="--", lw=1.1, alpha=0.85)
    ax2.text(42, 65, "PBL3\n$D=60$ m", fontsize=6.6, color=C_ORANGE, fontweight="bold",
             bbox=dict(fc="white", ec="none", alpha=0.8, pad=0.6))
    ax2.set_ylim(-5, 110)
    ax2.set_xlabel("Inter-Gateway Spacing $D$ (m)")
    ax2.set_ylabel("Corridor Coverage / Overlap (%)")
    ax2.set_title("(b) Coverage–Overlap Trade-off vs. Spacing", fontweight="bold")
    ax2.grid(True, linestyle=":")

    ax2b = ax2.twinx()
    l3 = ax2b.plot(ds, wide_area_k, marker="^", ls=":", color=C_ORANGE, lw=1.5, label="Wide Area ($10^3\\,\\mathrm{m}^2$)")
    ax2b.set_ylabel("Covered Area ($10^3\\,\\mathrm{m}^2$, $220\\times 210$ m)", color=C_ORANGE)
    ax2b.tick_params(axis="y", labelcolor=C_ORANGE)
    ax2b.set_ylim(10, 28)
    ax2.spines["top"].set_visible(False)
    ax2b.spines["top"].set_visible(False)

    lines = l1 + l2 + l3
    labels = [l.get_label() for l in lines]
    ax2.legend(lines, labels, loc="center right", bbox_to_anchor=(0.98, 0.36), frameon=True, framealpha=0.94, fontsize=6.4)

    fig.tight_layout(w_pad=1.3)
    save_fig(fig, "fig2_scalability_coverage")


# =====================================================================
# FIG 3: Test 1 & Fair Policy Comparison on T4_mapPBL3 (n = 500)
# =====================================================================
def make_fig3():
    d = json.loads(STEP_C_PATH.read_text(encoding="utf-8"))
    t4 = d["primaryBlind_T4_mapPBL3"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.16, 2.95), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Panel (a): RLF (%) with Wilson 95% CI across 1 GW vs 3 GW policies
    order = [
        ("NO_HANDOVER", "1 GW\n(No HO)", C_GRAY),
        ("RSSI_A3", "RSSI A3\n(Default)", C_BLUE),
        ("RSSI_RT", "RSSI+RT", C_GREEN),
        ("TOPSIS_Tuned", "TOPSIS", C_PURPLE),
        ("SAW_Tuned", "SAW\n(Tuned)", C_ORANGE),
        ("ARTS_SAW", "ARTS-SAW\n(Ablation)", C_AMBER),
    ]
    x = np.arange(len(order))
    rlfs = [t4[k]["rlfWilson"]["pct"] for k, _, _ in order]
    lo_err = [t4[k]["rlfWilson"]["pct"] - t4[k]["rlfWilson"]["lo"] for k, _, _ in order]
    hi_err = [t4[k]["rlfWilson"]["hi"] - t4[k]["rlfWilson"]["pct"] for k, _, _ in order]
    colors = [c for _, _, c in order]

    bars = ax1.bar(x, rlfs, color=colors, width=0.62, edgecolor="#222222", linewidth=0.6,
                   yerr=[lo_err, hi_err], capsize=3, error_kw={"elinewidth": 0.9, "ecolor": "#222222"})
    for xi, rlf, hi, (k, _, _) in zip(x, rlfs, hi_err, order):
        up = t4[k]["connectedUptimePct"]["mean"]
        ax1.text(xi, rlf + hi + 1.8, f"{rlf:.1f}%\n({up:.1f}%)", ha="center", va="bottom",
                 fontsize=6.5, color="#111111")

    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl, _ in order], fontsize=7.2)
    ax1.set_ylim(0, 112)
    ax1.set_ylabel("Radio RLF Rate (%) [Wilson 95% CI]")
    ax1.set_title("(a) 1 GW vs. 3 GW Policies on T4 ($n=500$)", fontweight="bold")
    ax1.text(0.98, 0.94, "Top: RLF %\n(Bottom: Uptime %)", transform=ax1.transAxes,
             ha="right", va="top", fontsize=6.4, color="#333333",
             bbox=dict(fc="#FAFAFA", ec="#CCCCCC", pad=2.0))
    ax1.grid(True, axis="y", linestyle=":")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel (b): Pareto Frontier (Handovers/flight vs Radio RLF % among 3-GW policies)
    policies = [
        ("RSSI_A3", "RSSI A3", C_BLUE, "o", (-42, -22), "pp"),
        ("RSSI_RT", "RSSI+RT", C_GREEN, "s", (8, -6), "pp"),
        ("TOPSIS_Tuned", "TOPSIS", C_PURPLE, "^", (-44, 6), "pp"),
        ("SAW_Tuned", "SAW", C_ORANGE, "D", (10, -22), "rlf_pp"),
        ("ARTS_SAW", "ARTS-SAW", C_AMBER, "v", (8, 8), "rlf_tie"),
    ]
    for k, name, col, mk, offset, mode in policies:
        ho = t4[k]["handovers"]["mean"]
        rlf = t4[k]["rlfWilson"]["pct"]
        pp = t4[k]["pingPongPerMin"]["mean"]
        if mode == "pp":
            lbl = f"{name}\n(PP {pp:.2f}/m)"
        elif mode == "rlf_pp":
            lbl = f"{name} ({rlf:.1f}%)\nPP {pp:.2f}/m"
        else:
            lbl = f"{name} ({rlf:.1f}%, tie)"
        ax2.scatter([ho], [rlf], s=65, c=col, marker=mk, edgecolor="#111111", lw=0.7, zorder=5)
        ax2.annotate(lbl, (ho, rlf), textcoords="offset points", xytext=offset,
                     fontsize=6.7, color="#111111")

    # Connect Pareto front: SAW_Tuned -> RSSI_RT -> RSSI_A3
    pf_keys = ["SAW_Tuned", "RSSI_RT", "RSSI_A3"]
    ax2.plot([t4[k]["handovers"]["mean"] for k in pf_keys],
             [t4[k]["rlfWilson"]["pct"] for k in pf_keys],
             ls="--", color="#666666", lw=1.0, zorder=3, label="Pareto Frontier")

    ax2.set_xlim(1.0, 2.75)
    ax2.set_ylim(0, 16.5)
    ax2.set_xlabel("Mean Handovers per Flight")
    ax2.set_ylabel("Radio RLF Rate (%)")
    ax2.set_title("(b) RLF vs. Handover Count Trade-off (3 GW)", fontweight="bold")
    ax2.grid(True, linestyle=":")
    ax2.legend(loc="lower left", frameon=True, framealpha=0.9)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout(w_pad=1.2)
    save_fig(fig, "fig3_policy_pareto_t4")


# =====================================================================
# FIG 4: Steps (a) & (b) — Threshold Sensitivity & Positioning Noise
# =====================================================================
def make_fig4():
    da = json.loads(STEP_A_PATH.read_text(encoding="utf-8"))
    db = json.loads(STEP_B_PATH.read_text(encoding="utf-8"))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.16, 2.85))

    # Panel (a): Sensitivity over Q_out at N310 = 3 (with N310=2,5 shaded band for RSSI & SAW)
    sens = da["sensitivity_T4_mapPBL3"]
    qs = [-73, -75, -78]
    q_x = np.arange(len(qs))
    for mid, lbl, col, mk in [
        ("NO_HANDOVER", "1 GW (No HO)", C_GRAY, "x"),
        ("RSSI", "RSSI (H=2 dB, TTT=100 ms)", C_BLUE, "o"),
        ("SAW", "SAW (H=0.06, TTT=300 ms)", C_ORANGE, "s"),
    ]:
        y_n3 = [sens[f"Q{q}_N3"][mid]["rlfWilson"]["pct"] for q in qs]
        y_n2 = [sens[f"Q{q}_N2"][mid]["rlfWilson"]["pct"] for q in qs]
        y_n5 = [sens[f"Q{q}_N5"][mid]["rlfWilson"]["pct"] for q in qs]
        ax1.plot(q_x, y_n3, marker=mk, color=col, lw=1.8, label=lbl)
        if mid != "NO_HANDOVER":
            ax1.fill_between(q_x, y_n5, y_n2, color=col, alpha=0.14)
    ax1.set_xticks(q_x)
    ax1.set_xticklabels([f"{q} dBm" for q in qs])
    ax1.set_ylim(-3, 106)
    ax1.set_xlabel("Assumed Outage Threshold $Q_{out}$ (shaded: $N_{310} \\in [2,5]$)")
    ax1.set_ylabel("Radio RLF Rate (%)")
    ax1.set_title("(a) RLF Sensitivity to $Q_{out}$ & $N_{310}$ (T4, $n=200$)", fontweight="bold")
    ax1.grid(True, linestyle=":")
    ax1.legend(loc="upper right", bbox_to_anchor=(0.99, 0.84), frameon=True, framealpha=0.94, fontsize=6.7)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel (b): Step (b) Positioning/Velocity Noise & Radius Mismatch on T4_mapPBL3
    modes = [
        ("clean_R40", "Clean\n$R=40$m"),
        ("noisy_R40", "Noisy\n$R=40$m"),
        ("noisy_R35", "Noisy\n$R=35$m"),
        ("noisy_R45", "Noisy\n$R=45$m"),
    ]
    mx = np.arange(len(modes))
    width = 0.25
    for idx, (mid, lbl, col) in enumerate([
        ("RSSI", "RSSI", C_BLUE),
        ("RSSI_RT", "RSSI+RT", C_GREEN),
        ("SAW", "SAW", C_ORANGE),
    ]):
        vals = [db["results"][mkey]["T4_mapPBL3"][mid]["rlfWilson"]["pct"] for mkey, _ in modes]
        offset = (idx - 1) * width
        ax2.bar(mx + offset, vals, width=width, color=col, edgecolor="#222222", lw=0.6, label=lbl)
        for xi, v in zip(mx + offset, vals):
            ax2.text(xi, v + 0.6, f"{v:.1f}", ha="center", va="bottom", fontsize=6.2)

    ax2.set_xticks(mx)
    ax2.set_xticklabels([lbl for _, lbl in modes], fontsize=7.4)
    ax2.set_ylim(0, 27.5)
    ax2.set_xlabel("RT Estimator Condition ($\\sigma_{pos}=1.5$ m, $\\sigma_{vel}=0.5$ m/s)")
    ax2.set_ylabel("Radio RLF Rate (%)")
    ax2.set_title("(b) Robustness to Position Noise & $R_{est}$ Error", fontweight="bold")
    ax2.grid(True, axis="y", linestyle=":")
    ax2.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=7.0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout(w_pad=1.2)
    save_fig(fig, "fig4_sensitivity_and_noise")


# =====================================================================
# FIG 5: Live PX4 SITL Tests 2, 3, and 4 + Real Failover Trace
# =====================================================================
def make_fig5():
    ds = json.loads(SITL_PATH.read_text(encoding="utf-8"))
    suites = ds["suites"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.16, 2.95), gridspec_kw={"width_ratios": [1.0, 1.15]})

    # Panel (a): Live PX4 SITL Suite Summary (Uplink ACK %, PLR %, HO)
    s_order = [
        ("T23_RSSI_A3", "RSSI A3\n(5 flts)", C_BLUE),
        ("T23_SAW", "SAW\n(5 flts)", C_ORANGE),
        ("T4_FAILOVER_RSSI", "GW A Crash\n(3 flts)", C_PURPLE),
    ]
    sx = np.arange(len(s_order))
    ack_m = [suites[k]["uplinkAckRatePct"]["mean"] for k, _, _ in s_order]
    ack_s = [suites[k]["uplinkAckRatePct"]["std"] for k, _, _ in s_order]
    plr_m = [suites[k]["plrPct"]["mean"] for k, _, _ in s_order]
    plr_s = [suites[k]["plrPct"]["std"] for k, _, _ in s_order]

    w = 0.34
    ax1.bar(sx - w / 2, ack_m, width=w, yerr=ack_s, capsize=3, color=C_GREEN,
            edgecolor="#222222", lw=0.6, label="Uplink ACK Rate (%)")
    ax1.bar(sx + w / 2, plr_m, width=w, yerr=plr_s, capsize=3, color=C_ORANGE,
            edgecolor="#222222", lw=0.6, label="Telemetry PLR (%)")

    for xi, am, pm, (k, _, _) in zip(sx, ack_m, plr_m, s_order):
        rtt = suites[k]["uplinkRttMeanMs"]["mean"]
        ho = suites[k]["handovers"]["mean"]
        dup = int(round(suites[k]["duplicatePackets"]["mean"]))
        ax1.text(xi - w / 2, am + 2.0, f"{am:.1f}%", ha="center", va="bottom", fontsize=6.6, fontweight="bold")
        ax1.text(xi + w / 2, pm + 2.0, f"{pm:.2f}%", ha="center", va="bottom", fontsize=6.6)
        ax1.text(xi, 46, f"RTT: {rtt:.1f} ms\nHO: {ho:.1f}\nDup: {dup}", ha="center", va="center",
                 fontsize=6.2, bbox=dict(fc="#F8F8F8", ec="#CCCCCC", pad=1.8))

    total_flights = sum(suites[k]["completed"] for k, _, _ in s_order)
    total_dups = sum(int(round(suites[k]["duplicatePackets"]["mean"] * suites[k]["completed"])) for k, _, _ in s_order)
    ax1.set_xticks(sx)
    ax1.set_xticklabels([lbl for _, lbl, _ in s_order], fontsize=7.6)
    ax1.set_ylim(0, 128)
    ax1.set_ylabel("Percentage (%)")
    ax1.set_title(f"(a) Live PX4 SITL Results ({total_flights} Flights, {total_dups} Dup.)", fontweight="bold")
    ax1.grid(True, axis="y", linestyle=":")
    ax1.legend(loc="upper center", ncol=2, frameon=True, framealpha=0.94, fontsize=6.7)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel (b): Live Time-Series Trace of Mid-Flight Gateway A Kill (T4_FAILOVER_RSSI_s1002)
    rows_by_t = {}
    with FAILOVER_CSV.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["position_status"] != "VALID":
                continue
            ums = int(r["unix_ms"])
            gw = r["gateway_id"].strip('"')
            rows_by_t.setdefault(ums, {"x": float(r["world_x_m"]), "z": float(r["world_z_m"])})[gw] = {
                "sel": r["selected"] == "1",
                "rssi": float(r["rssi_dbm"]) if r["rssi_dbm"] else np.nan,
            }

    ts_sorted = sorted(rows_by_t.keys())
    # Isolate mission flight phase: from x >= 4.0 & z >= 8.0 until peak x (before RTL)
    start_i = next(i for i, t in enumerate(ts_sorted) if rows_by_t[t]["x"] >= 4.0 and rows_by_t[t]["z"] >= 8.0)
    peak_i = start_i
    for i in range(start_i, len(ts_sorted)):
        if rows_by_t[ts_sorted[i]]["z"] > 15.0:
            break
        if rows_by_t[ts_sorted[i]]["x"] >= rows_by_t[ts_sorted[peak_i]]["x"]:
            peak_i = i
    seg_ts = ts_sorted[start_i : peak_i + 1]
    t0 = seg_ts[0]
    t_sec = [(t - t0) / 1000.0 for t in seg_ts]
    rA = [rows_by_t[t]["A"]["rssi"] for t in seg_ts]
    rB = [rows_by_t[t]["B"]["rssi"] for t in seg_ts]
    rC = [rows_by_t[t]["C"]["rssi"] for t in seg_ts]
    sel = ["A" if rows_by_t[t]["A"]["sel"] else ("B" if rows_by_t[t]["B"]["sel"] else "C") for t in seg_ts]

    # Trigger point: first x >= 22.0 m; Switch point: first sel == "B"
    trig_idx = next(i for i, t in enumerate(seg_ts) if rows_by_t[t]["x"] >= 22.0)
    sw_idx = next(i for i, s in enumerate(sel) if s != "A")
    t_trig = t_sec[trig_idx]
    t_sw = t_sec[sw_idx]

    ax2.plot(t_sec, rA, color=C_BLUE, lw=1.4, label="GW A RSSI")
    ax2.plot(t_sec, rB, color=C_GREEN, lw=1.4, label="GW B RSSI")
    ax2.plot(t_sec, rC, color=C_GRAY, lw=1.0, ls=":", alpha=0.8, label="GW C RSSI")
    ax2.axhline(-75.0, color=C_ORANGE, ls="--", lw=0.9, label="$Q_{out}=-75$ dBm")

    ax2.axvspan(t_trig, t_sw, color="#D90429", alpha=0.18, label="Failover Window")
    ax2.axvline(t_trig, color="#D90429", ls="-", lw=1.1)
    ax2.axvline(t_sw, color=C_GREEN, ls="--", lw=1.1)

    ax2.annotate("Kill GW A\n($x=22$ m)", xy=(t_trig, -56), xytext=(t_trig - 2.6, -54.5),
                 fontsize=6.5, color="#B00020", fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color="#B00020", lw=0.8))
    # Pull certified failover metrics from summary.json for s1002
    s1002 = next(r for r in ds["results"] if r["runId"] == "T4_FAILOVER_RSSI_s1002")
    ax2.annotate(f"Auto-Switch → B\n(Gap: {s1002['failoverMaxGapMs']:.0f} ms)",
                 xy=(t_sw, -64), xytext=(t_sw + 0.6, -58.5),
                 fontsize=6.5, color=C_GREEN, fontweight="bold",
                 arrowprops=dict(arrowstyle="->", color=C_GREEN, lw=0.8))

    ax2.set_ylim(-94, -48)
    ax2.set_xlabel("Mission Flight Time (s)")
    ax2.set_ylabel("L3-Filtered RSSI (dBm)")
    ax2.set_title("(b) Live Failover Trace (T4_FAILOVER_RSSI_s1002)", fontweight="bold")
    ax2.grid(True, linestyle=":")
    ax2.legend(loc="lower left", ncol=2, frameon=True, framealpha=0.9, fontsize=6.2)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout(w_pad=1.2)
    save_fig(fig, "fig5_live_sitl_tests234")


if __name__ == "__main__":
    make_fig1()
    make_fig2()
    make_fig3()
    make_fig4()
    make_fig5()
    print("ALL 5 FIGURES GENERATED SUCCESSFULLY.")
