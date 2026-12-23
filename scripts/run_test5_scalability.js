#!/usr/bin/env node
'use strict';

/**
 * Test 5 — Network Scalability & Gateway Spacing Study (Model-Computed on map_PBL3 3D NLoS)
 *
 * Evaluates 2D coverage at UAV altitude z = 10 m across:
 *   (A) Number of Gateways K in {1, 2, 3, 4, 6} on map_PBL3 arena (130 x 120 m, 12 3D buildings)
 *   (B) Inter-Gateway Spacing D in {40, 50, 60, 70, 80, 90, 100} m for a 3-GW equilateral triangle
 *       centered on map_PBL3 (evaluating both coverage area % and overlap / blind-spot fraction).
 *
 * Output written to a fresh timestamped directory (never overwrites previous runs).
 */

const fs = require('node:fs');
const path = require('node:path');
const { execSync } = require('node:child_process');
const sim = require('../dashboard/node-red/sim_engine.js');

const ROOT = path.resolve(__dirname, '..');
const proxyCfg = JSON.parse(fs.readFileSync(path.join(ROOT, 'config', 'proxy.json'), 'utf8'));
const buildings = sim.loadBuildingsFromSdf(ROOT);

function getGitInfo() {
    try {
        const commit = execSync('git rev-parse --short HEAD', { cwd: ROOT, encoding: 'utf8' }).trim();
        const dirty = execSync('git status --porcelain', { cwd: ROOT, encoding: 'utf8' }).trim().length > 0;
        return { commit, dirty };
    } catch (_) {
        return { commit: 'unknown', dirty: true };
    }
}

function makeOutDir() {
    const now = new Date();
    const pad = (v) => String(v).padStart(2, '0');
    const ts = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const dir = path.join(ROOT, 'docs', 'ketqua', 'handover', `exp_test5_scalability_${ts}`);
    fs.mkdirSync(dir, { recursive: true });
    return dir;
}

function evaluateLayout(gwPositions, { qOutDbm = -75.0, zAlt = 10.0, step = 2.0, bounds = { x0: -35, x1: 95, y0: -85, y1: 35 } } = {}) {
    const rssiCfg = proxyCfg.rssi;
    const refRssi = rssiCfg.reference_rssi_dbm ?? -40.0;
    const refDist = rssiCfg.reference_distance_m ?? 1.0;
    const n = rssiCfg.path_loss_exponent ?? 2.0;
    const nlosLoss = rssiCfg.dynamic_nlos?.nlos_loss_db ?? 15.0;

    let validPts = 0;
    let covered1Plus = 0;
    let covered2Plus = 0; // overlap (handover zone)
    let coveredLoS = 0;
    let bestRssiSum = 0;

    for (let x = bounds.x0; x <= bounds.x1; x += step) {
        for (let y = bounds.y0; y <= bounds.y1; y += step) {
            let insideTall = false;
            for (const b of buildings) {
                if (b.height >= zAlt && x >= b.minX && x <= b.maxX && y >= b.minY && y <= b.maxY) {
                    insideTall = true;
                    break;
                }
            }
            if (insideTall) continue;
            validPts++;

            let upCount = 0;
            let bestEff = -999;
            let bestLos = -999;
            for (const g of gwPositions) {
                const d3d = Math.hypot(x - g.x, y - g.y, zAlt - g.z);
                const losRssi = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist);
                const ob = sim.isLinkObstructed3D(x, y, zAlt, g.x, g.y, g.z, buildings);
                const effRssi = losRssi - (ob ? nlosLoss : 0);
                if (effRssi > bestEff) bestEff = effRssi;
                if (losRssi > bestLos) bestLos = losRssi;
                if (effRssi >= qOutDbm) upCount++;
            }
            if (upCount >= 1) covered1Plus++;
            if (upCount >= 2) covered2Plus++;
            if (bestLos >= qOutDbm) coveredLoS++;
            bestRssiSum += bestEff;
        }
    }

    const cellArea = step * step;
    return {
        validPoints: validPts,
        arenaArea_m2: validPts * cellArea,
        coveredArea_m2: covered1Plus * cellArea,
        coveragePct_3dNlos: Number(((covered1Plus / validPts) * 100).toFixed(2)),
        overlapPct_2PlusGW: Number(((covered2Plus / validPts) * 100).toFixed(2)),
        blindSpotPct: Number((((validPts - covered1Plus) / validPts) * 100).toFixed(2)),
        coveragePct_LoS: Number(((coveredLoS / validPts) * 100).toFixed(2)),
        meanBestRssiDbm: Number((bestRssiSum / validPts).toFixed(2))
    };
}

// Part A: Scaling Gateway Count K in {1, 2, 3, 4, 6} on map_PBL3
// Base 3 GWs match config/zones.json exactly; GW D, E, F added at clear street intersections in map_PBL3
const GW_BASE = {
    A: { id: 'A', x: 0, y: 0, z: 3.6 },
    B: { id: 'B', x: 60, y: 0, z: 3.6 },
    C: { id: 'C', x: 30, y: -51.96, z: 3.6 },
    D: { id: 'D', x: 30, y: 12, z: 3.6 },      // North-center street corridor
    E: { id: 'E', x: -10, y: -51.96, z: 3.6 }, // South-west open corridor
    F: { id: 'F', x: 70, y: -51.96, z: 3.6 }   // South-east open corridor
};

const COUNT_LAYOUTS = [
    { k: 1, name: '1 GW (A)', gws: [GW_BASE.A] },
    { k: 2, name: '2 GW (A, B)', gws: [GW_BASE.A, GW_BASE.B] },
    { k: 3, name: '3 GW (A, B, C — PBL3 baseline)', gws: [GW_BASE.A, GW_BASE.B, GW_BASE.C] },
    { k: 4, name: '4 GW (A, B, C, D)', gws: [GW_BASE.A, GW_BASE.B, GW_BASE.C, GW_BASE.D] },
    { k: 6, name: '6 GW (A..F)', gws: [GW_BASE.A, GW_BASE.B, GW_BASE.C, GW_BASE.D, GW_BASE.E, GW_BASE.F] }
];

// Part B: Equilateral 3-GW Spacing D in {40, 50, 60, 70, 80, 90, 100} m centered at PBL3 centroid (30, -17.32)
// Note: D = 60 m recovers exact PBL3 coordinates A(0,0), B(60,0), C(30,-51.96)!
function buildEquilateral3Gw(D) {
    const cx = 30.0;
    const cy = -17.320508; // exact centroid of A(0,0), B(60,0), C(30,-51.9615)
    const h = (Math.sqrt(3) / 2) * D;
    return [
        { id: 'A', x: Number((cx - D / 2).toFixed(2)), y: Number((cy + h / 3).toFixed(2)), z: 3.6 },
        { id: 'B', x: Number((cx + D / 2).toFixed(2)), y: Number((cy + h / 3).toFixed(2)), z: 3.6 },
        { id: 'C', x: Number(cx.toFixed(2)), y: Number((cy - (2 * h) / 3).toFixed(2)), z: 3.6 }
    ];
}

// Also compute blind-spot along the triangle's interior & inter-GW edges for spacing D
function evaluateInterGwCorridor(gws, { qOutDbm = -75.0, zAlt = 10.0 } = {}) {
    const rssiCfg = proxyCfg.rssi;
    const refRssi = rssiCfg.reference_rssi_dbm ?? -40.0;
    const refDist = rssiCfg.reference_distance_m ?? 1.0;
    const n = rssiCfg.path_loss_exponent ?? 2.0;
    const nlosLoss = rssiCfg.dynamic_nlos?.nlos_loss_db ?? 15.0;

    // Sample 100 flyable points (excluding solid interiors of tall buildings, no vertex double-counting) along A-B, B-C, C-A
    const edges = [[gws[0], gws[1]], [gws[1], gws[2]], [gws[2], gws[0]]];
    let total = 0;
    let covered = 0;
    let overlap = 0;
    let minBestRssi = 999;
    for (const [p1, p2] of edges) {
        for (let i = 0; i < 100; i++) {
            const f = i / 100;
            const x = p1.x + (p2.x - p1.x) * f;
            const y = p1.y + (p2.y - p1.y) * f;
            let insideTall = false;
            for (const b of buildings) {
                if (b.height >= zAlt && x >= b.minX && x <= b.maxX && y >= b.minY && y <= b.maxY) {
                    insideTall = true;
                    break;
                }
            }
            if (insideTall) continue;
            total++;
            let up = 0;
            let best = -999;
            for (const g of gws) {
                const d3d = Math.hypot(x - g.x, y - g.y, zAlt - g.z);
                const los = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist);
                const ob = sim.isLinkObstructed3D(x, y, zAlt, g.x, g.y, g.z, buildings);
                const eff = los - (ob ? nlosLoss : 0);
                if (eff > best) best = eff;
                if (eff >= qOutDbm) up++;
            }
            if (up >= 1) covered++;
            if (up >= 2) overlap++;
            if (best < minBestRssi) minBestRssi = best;
        }
    }
    return {
        corridorCoveragePct: Number(((covered / total) * 100).toFixed(2)),
        corridorOverlapPct: Number(((overlap / total) * 100).toFixed(2)),
        corridorMinRssiDbm: Number(minBestRssi.toFixed(2))
    };
}

function main() {
    const outDir = makeOutDir();
    const git = getGitInfo();
    const qOutValues = [-73, -75, -78];

    const byCount = [];
    for (const layout of COUNT_LAYOUTS) {
        const perQ = {};
        for (const q of qOutValues) {
            perQ[String(q)] = evaluateLayout(layout.gws, { qOutDbm: q });
        }
        byCount.push({ k: layout.k, name: layout.name, gws: layout.gws, metricsByQOut: perQ });
    }

    // Expanded bounding box [-80, 140] x [-130, 80] for spacing sweep D = 40..140 m
    const spacingBounds = { x0: -80, x1: 140, y0: -130, y1: 80 };
    const bySpacing = [];
    for (const D of [40, 50, 60, 70, 80, 90, 100, 120, 140]) {
        const gws = buildEquilateral3Gw(D);
        const areaArena = evaluateLayout(gws, { qOutDbm: -75.0 }); // map_PBL3 130x120m
        const areaWide = evaluateLayout(gws, { qOutDbm: -75.0, bounds: spacingBounds }); // 180x170m wide
        const corridor = evaluateInterGwCorridor(gws, { qOutDbm: -75.0 });
        bySpacing.push({ spacingM: D, gws, mapPbl3_q75: areaArena, wideArena_q75: areaWide, interGwCorridor_q75: corridor });
    }

    const summary = {
        test: 'test5_scalability',
        type: 'model-computed (3D Ray-AABB NLoS on map_PBL3.sdf, z=10 m)',
        git,
        command: 'node scripts/run_test5_scalability.js',
        byCount,
        bySpacing
    };

    fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
    fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify({
        test: 'test5_scalability',
        createdAt: new Date().toISOString(),
        git,
        command: summary.command,
        files: ['manifest.json', 'summary.json', 'report.md']
    }, null, 2));

    const md = [];
    md.push(`# Test 5 — Network Scalability & Inter-Gateway Spacing (Model-Computed, 3D NLoS on map_PBL3, z = 10 m)`);
    md.push(`- Commit: \`${git.commit}\` (dirty=${git.dirty}) | Command: \`${summary.command}\``);
    md.push(`\n## Part A: Coverage vs Number of Gateways K (map_PBL3 arena 130×120 m, Q_out = -75 dBm)`);
    md.push(`| Layout | Covered Area (m²) | Coverage (%) | ≥2 GW Overlap (%) | Blind Spot (%) | Mean Best RSSI (dBm) | Coverage @ -73 dBm | Coverage @ -78 dBm |`);
    md.push(`|---|---:|---:|---:|---:|---:|---:|---:|`);
    for (const row of byCount) {
        const m75 = row.metricsByQOut['-75'];
        const m73 = row.metricsByQOut['-73'];
        const m78 = row.metricsByQOut['-78'];
        md.push(`| ${row.name} | ${m75.coveredArea_m2} | ${m75.coveragePct_3dNlos}% | ${m75.overlapPct_2PlusGW}% | ${m75.blindSpotPct}% | ${m75.meanBestRssiDbm} | ${m73.coveragePct_3dNlos}% | ${m78.coveragePct_3dNlos}% |`);
    }
    md.push(`\n## Part B: Coverage & Handover Overlap vs Inter-Gateway Spacing D (3-GW Equilateral Triangle, Q_out = -75 dBm)`);
    md.push(`| Spacing D (m) | map_PBL3 Cov (%) | Wide 220×210m Area (m²) | Wide Overlap ≥2 GW (%) | Inter-GW Corridor Cov (%) | Inter-GW Corridor Overlap (%) | Corridor Min RSSI (dBm) |`);
    md.push(`|---:|---:|---:|---:|---:|---:|---:|`);
    for (const row of bySpacing) {
        const a = row.mapPbl3_q75;
        const w = row.wideArena_q75;
        const c = row.interGwCorridor_q75;
        md.push(`| ${row.spacingM} | ${a.coveragePct_3dNlos}% | ${w.coveredArea_m2} | ${w.overlapPct_2PlusGW}% | ${c.corridorCoveragePct}% | ${c.corridorOverlapPct}% | ${c.corridorMinRssiDbm} |`);
    }
    fs.writeFileSync(path.join(outDir, 'report.md'), md.join('\n') + '\n');
    console.log(`TEST5_OUT_DIR=${outDir}`);
    console.log(md.join('\n'));
}

main();
