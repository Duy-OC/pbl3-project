#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { execSync } = require('node:child_process');
const sim = require('../dashboard/node-red/sim_engine.js');

const root = path.resolve(__dirname, '..');
const zones = JSON.parse(fs.readFileSync(path.join(root, 'config', 'zones.json'), 'utf8'));
const proxyCfg = JSON.parse(fs.readFileSync(path.join(root, 'config', 'proxy.json'), 'utf8'));
const buildings = sim.loadBuildingsFromSdf(root);

function getGitInfo() {
    try {
        const commit = execSync('git rev-parse --short HEAD', { cwd: root, encoding: 'utf8' }).trim();
        const dirty = execSync('git status --porcelain', { cwd: root, encoding: 'utf8' }).trim().length > 0;
        return { commit, dirty };
    } catch (_) {
        return { commit: 'unknown', dirty: true };
    }
}

function makeOutDir(step) {
    const now = new Date();
    const pad = (v) => String(v).padStart(2, '0');
    const ts = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const dir = path.join(root, 'docs', 'ketqua', 'handover', `exp_step_${step}_${ts}`);
    fs.mkdirSync(dir, { recursive: true });
    return dir;
}

function loadRecordings() {
    const recDir = path.join(root, 'recordings');
    const out = {};
    for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms', 'K2_2ms', 'K3_2ms', 'K3_5ms', 'K3_10ms']) {
        const p = path.join(recDir, `${key}.csv`);
        if (fs.existsSync(p)) out[key] = sim.parseRecordingCsv(p, key);
    }
    // Load real Safety Bridge flight trajectory from sitl_validation if present
    const bridgePath = path.join(root, 'docs', 'ketqua', 'handover', 'sitl_validation', 'proxy_metrics_BRIDGE_ARTS_SAW.csv');
    if (fs.existsSync(bridgePath)) {
        const raw = sim.parseRecordingCsv(bridgePath, 'BRIDGE_5ms');
        // Trim to airborne mission phase (x >= 15, y <= -10, z >= 7.5 up to max x before RTL)
        const sIdx = raw.findIndex(s => s.x >= 18 && s.y <= -10 && s.z >= 7.5);
        let eIdx = sIdx >= 0 ? sIdx : 0;
        if (sIdx >= 0) {
            for (let i = sIdx; i < raw.length; i++) {
                if (raw[i].z > 15.0) break;
                if (raw[i].x >= raw[eIdx].x) eIdx = i;
            }
        }
        out.BRIDGE_5ms = (sIdx >= 0 && eIdx > sIdx + 10)
            ? raw.slice(sIdx, eIdx + 1)
            : sim.buildSyntheticWaypointsSamples([[22, -15, 10], [30, -42, 10], [38, -15, 10], [52, -12, 10]], 5);
    } else {
        out.BRIDGE_5ms = sim.buildSyntheticWaypointsSamples([[22, -15, 10], [30, -42, 10], [38, -15, 10], [52, -12, 10]], 5);
    }
    // SouthArc diagnostic route where GW C is genuinely attractive in RSSI & RT (for K4 load test)
    out.SOUTH_ARC_5ms = sim.buildSyntheticWaypointsSamples([[10, -10, 10], [30, -30, 10], [50, -10, 10]], 5);
    return out;
}

// Check segment clearance against tall buildings (height >= 8.5 m at z = 10 m flight altitude)
function segmentClearOfTallBuildings(ax, ay, bx, by, margin = 2.5, zAlt = 10.0) {
    const steps = Math.max(20, Math.ceil(Math.hypot(bx - ax, by - ay) / 0.5));
    for (let i = 0; i <= steps; i++) {
        const f = i / steps;
        const x = ax + (bx - ax) * f;
        const y = ay + (by - ay) * f;
        for (const b of buildings) {
            if (b.height < zAlt - 1.5) continue;
            if (x >= b.minX - margin && x <= b.maxX + margin &&
                y >= b.minY - margin && y <= b.maxY + margin) {
                return false;
            }
        }
    }
    return true;
}

// PRE-REGISTERED, FROZEN random trajectory generator inside known map_PBL3
// Guarantees: start near gwStart, end near gwEnd, length >= 45 m, >= 2.5 m clearance from tall buildings at z=10 m.
const GW_PAIRS = [
    ['A', 'B'], ['B', 'A'],
    ['A', 'C'], ['C', 'A'],
    ['B', 'C'], ['C', 'B']
];
const SPEED_POOL = [2, 5, 10];

function generateMapPbl3Trajectory(seed) {
    const rng = sim.mulberry32(seed * 99991 + 421);
    const gwMap = Object.fromEntries(zones.gateways.map(g => [g.id, g.antenna_position_m]));
    const [gwStart, gwEnd] = GW_PAIRS[Math.abs(seed) % GW_PAIRS.length];
    const speed = SPEED_POOL[Math.floor(Math.abs(seed) / GW_PAIRS.length) % SPEED_POOL.length];
    const sPos = gwMap[gwStart];
    const ePos = gwMap[gwEnd];

    for (let attempt = 0; attempt < 200; attempt++) {
        const r0 = 4 + rng() * 10;
        const a0 = rng() * 2 * Math.PI;
        const x0 = sPos.x + r0 * Math.cos(a0);
        const y0 = sPos.y + r0 * Math.sin(a0);

        const r1 = 4 + rng() * 10;
        const a1 = rng() * 2 * Math.PI;
        const x1 = ePos.x + r1 * Math.cos(a1);
        const y1 = ePos.y + r1 * Math.sin(a1);

        const baseDist = Math.hypot(x1 - x0, y1 - y0);
        if (baseDist < 45) continue;

        const useBent = rng() < 0.5;
        let waypoints;
        if (!useBent) {
            if (!segmentClearOfTallBuildings(x0, y0, x1, y1, 2.5, 10.0)) continue;
            waypoints = [[x0, y0, 10], [x1, y1, 10]];
        } else {
            const mx = 0.5 * (x0 + x1);
            const my = 0.5 * (y0 + y1);
            const nx = -(y1 - y0) / baseDist;
            const ny = (x1 - x0) / baseDist;
            const offset = (rng() * 2 - 1) * 18;
            const xm = mx + nx * offset;
            const ym = my + ny * offset;
            if (!segmentClearOfTallBuildings(x0, y0, xm, ym, 2.5, 10.0)) continue;
            if (!segmentClearOfTallBuildings(xm, ym, x1, y1, 2.5, 10.0)) continue;
            waypoints = [[x0, y0, 10], [xm, ym, 10], [x1, y1, 10]];
        }

        const samples = sim.buildSyntheticWaypointsSamples(waypoints, speed, 100);
        return {
            seed,
            initialGateway: gwStart,
            targetGateway: gwEnd,
            speed,
            waypoints,
            samples
        };
    }
    // Deterministic safe fallback corridor if random draw ever exhausts 200 attempts
    const fallback = [[sPos.x + 5, sPos.y, 10], [ePos.x - 5, ePos.y, 10]];
    return {
        seed,
        initialGateway: gwStart,
        targetGateway: gwEnd,
        speed,
        waypoints: fallback,
        samples: sim.buildSyntheticWaypointsSamples(fallback, speed, 100)
    };
}

function runOnT4(seedsList, config) {
    const runs = [];
    for (const seed of seedsList) {
        const traj = generateMapPbl3Trajectory(seed);
        const res = sim.simulateRun({
            ...config,
            samples: traj.samples,
            zones,
            proxyCfg,
            buildings,
            useDynamicNlos: true,
            seed,
            initialGateway: traj.initialGateway
        });
        runs.push({ seed, speed: traj.speed, pair: `${traj.initialGateway}->${traj.targetGateway}`, ...res });
    }
    return summarizeRuns(runs);
}

function summarizeRuns(runs) {
    const rlfArr = runs.map(r => r.rlfPct);
    const rlfK = runs.filter(r => r.rlfPct > 0).length;
    const unsafeK = runs.filter(r => r.unsafeSkipPct > 0).length;
    const meanOf = (arr) => {
        const valid = arr.filter(v => v !== null && Number.isFinite(v));
        if (!valid.length) return { mean: null, ci95: null, n: 0 };
        const n = valid.length;
        const m = valid.reduce((s, x) => s + x, 0) / n;
        const v = n > 1 ? valid.reduce((s, x) => s + (x - m) * (x - m), 0) / (n - 1) : 0;
        return { mean: Number(m.toFixed(2)), ci95: Number((1.96 * Math.sqrt(v / n)).toFixed(2)), n };
    };
    return {
        n: runs.length,
        rlfWilson: sim.wilsonCI(rlfK, runs.length),
        unsafeSkipWilson: sim.wilsonCI(unsafeK, runs.length),
        connectedUptimePct: meanOf(runs.map(r => r.connectedUptimePct)),
        outagePct: meanOf(runs.map(r => r.outagePct)),
        maxGapMs: meanOf(runs.map(r => r.maxGapMs)),
        handovers: meanOf(runs.map(r => r.handovers)),
        pingPongPerMin: meanOf(runs.map(r => r.pingPongPerMin)),
        groundTruthHoDelayMs: meanOf(runs.map(r => r.groundTruthHoDelayMs)),
        rlfMarginAtHoDb: meanOf(runs.map(r => r.rlfMarginAtHoDb)),
        overloadPct: meanOf(runs.map(r => r.overloadPct)),
        skipCount: meanOf(runs.map(r => r.skipCount)),
        _runs: runs
    };
}

function stripRuns(summary) {
    const copy = { ...summary };
    delete copy._runs;
    return copy;
}

// 2D Coverage Area Comparison: 1 Gateway (A) vs 3 Gateways (A, B, C) inside map_PBL3
function evaluateCoverage2D(qOutValues = [-73, -75, -78]) {
    const rssiCfg = proxyCfg.rssi;
    const refRssi = rssiCfg.reference_rssi_dbm ?? -40.0;
    const refDist = rssiCfg.reference_distance_m ?? 1.0;
    const n = rssiCfg.path_loss_exponent ?? 2.0;
    const nlosLoss = rssiCfg.dynamic_nlos?.nlos_loss_db ?? 15.0;
    const zAlt = 10.0;
    const step = 2.0;

    const results = {};
    for (const qOut of qOutValues) {
        let validPts = 0;
        let cov1Gw = 0;
        let cov3Gw = 0;
        let cov1GwLos = 0;
        let cov3GwLos = 0;
        for (let x = -35; x <= 95; x += step) {
            for (let y = -85; y <= 35; y += step) {
                // Skip points inside tall buildings at z=10m
                let insideTall = false;
                for (const b of buildings) {
                    if (b.height >= zAlt && x >= b.minX && x <= b.maxX && y >= b.minY && y <= b.maxY) {
                        insideTall = true;
                        break;
                    }
                }
                if (insideTall) continue;
                validPts++;
                let best3 = -999;
                let best3Los = -999;
                let rssiA = -999;
                let rssiALos = -999;
                for (const g of zones.gateways) {
                    const a = g.antenna_position_m;
                    const d3d = Math.hypot(x - a.x, y - a.y, zAlt - a.z);
                    const losRssi = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist);
                    const ob = sim.isLinkObstructed3D(x, y, zAlt, a.x, a.y, a.z, buildings);
                    const effRssi = losRssi - (ob ? nlosLoss : 0);
                    if (effRssi > best3) best3 = effRssi;
                    if (losRssi > best3Los) best3Los = losRssi;
                    if (g.id === 'A') { rssiA = effRssi; rssiALos = losRssi; }
                }
                if (rssiA >= qOut) cov1Gw++;
                if (best3 >= qOut) cov3Gw++;
                if (rssiALos >= qOut) cov1GwLos++;
                if (best3Los >= qOut) cov3GwLos++;
            }
        }
        const cellArea = step * step;
        results[String(qOut)] = {
            qOutDbm: qOut,
            gridBoundsM: { x: [-35, 95], y: [-85, 35], z: zAlt, stepM: step },
            validPoints: validPts,
            area1Gw_m2: cov1Gw * cellArea,
            area3Gw_m2: cov3Gw * cellArea,
            pct1Gw_3dNlos: Number(((cov1Gw / validPts) * 100).toFixed(2)),
            pct3Gw_3dNlos: Number(((cov3Gw / validPts) * 100).toFixed(2)),
            gainRatio_3dNlos: cov1Gw > 0 ? Number((cov3Gw / cov1Gw).toFixed(2)) : null,
            pct1Gw_LoS: Number(((cov1GwLos / validPts) * 100).toFixed(2)),
            pct3Gw_LoS: Number(((cov3GwLos / validPts) * 100).toFixed(2))
        };
    }
    return results;
}

function range(start, count) {
    return Array.from({ length: count }, (_, i) => start + i);
}

function fmtWilson(w) {
    return `${w.pct.toFixed(1)}% [${w.lo.toFixed(1)}, ${w.hi.toFixed(1)}] (${w.k}/${w.n})`;
}

// =========================================================================
// STEP (a): Geometric 40 m RLF (Before) vs Signal-Only RLF (After)
//           + NO_HANDOVER + 1 GW vs 3 GW + Sensitivity Grid
// =========================================================================
function runStepA() {
    const outDir = makeOutDir('a');
    const git = getGitInfo();
    const recs = loadRecordings();
    const seeds200 = range(1001, 200);

    const configs = [
        { id: 'NO_HANDOVER', label: '1 GW (NO_HANDOVER)', method: 'no_handover', hysteresisDb: 0, tttMs: 0 },
        { id: 'RSSI', label: 'RSSI (H=2dB, TTT=100ms)', method: 'rssi', hysteresisDb: 2, tttMs: 100 },
        { id: 'SAW', label: 'SAW (H=0.06, TTT=300ms)', method: 'saw', hysteresisDb: 3, tttMs: 300 },
        { id: 'ARTS_SAW', label: 'ARTS-SAW (H=0.06, A-TTT, Skip)', method: 'saw', hysteresisDb: 3, tttMs: 300, adaptiveTtt: true, skipHandover: true }
    ];

    const scenarios = [
        { id: 'K1_2ms', samples: recs.K1_2ms, nlos: true },
        { id: 'K1_5ms', samples: recs.K1_5ms, nlos: true },
        { id: 'K1_10ms', samples: recs.K1_10ms, nlos: true },
        { id: 'K2_2ms', samples: recs.K2_2ms, nlos: true },
        { id: 'K3_5ms', samples: recs.K3_5ms, nlos: true },
        { id: 'K3_10ms', samples: recs.K3_10ms, nlos: true },
        { id: 'BRIDGE_5ms', samples: recs.BRIDGE_5ms, nlos: true }
    ];

    const rawCsvLines = ['phase,rlf_mode,q_out,n310,scenario,method,seed,rlf_pct,uptime_pct,outage_pct,handovers,pp_per_min,gt_delay_ms,rlf_margin_db,unsafe_skip_pct'];
    const beforeAfter = { geometric_40m: {}, signal_q75_n3: {} };

    for (const [phaseKey, rlfMode] of [['geometric_40m', 'geometric'], ['signal_q75_n3', 'signal']]) {
        for (const sc of scenarios) {
            beforeAfter[phaseKey][sc.id] = {};
            for (const cfg of configs) {
                const runs = [];
                for (const seed of seeds200) {
                    const res = sim.simulateRun({
                        samples: sc.samples,
                        zones,
                        proxyCfg,
                        buildings,
                        useDynamicNlos: sc.nlos,
                        method: cfg.method,
                        hysteresisDb: cfg.hysteresisDb,
                        tttMs: cfg.tttMs,
                        adaptiveTtt: Boolean(cfg.adaptiveTtt),
                        skipHandover: Boolean(cfg.skipHandover),
                        seed,
                        rlfMode,
                        qOutDbm: -75.0,
                        qInDbm: -73.0,
                        n310: 3,
                        n311: 1
                    });
                    runs.push(res);
                    rawCsvLines.push([
                        phaseKey, rlfMode, -75, 3, sc.id, cfg.id, seed,
                        res.rlfPct, res.connectedUptimePct.toFixed(2), res.outagePct.toFixed(2),
                        res.handovers, res.pingPongPerMin.toFixed(3),
                        res.groundTruthHoDelayMs ?? '', res.rlfMarginAtHoDb !== null ? res.rlfMarginAtHoDb.toFixed(2) : '',
                        res.unsafeSkipPct
                    ].join(','));
                }
                beforeAfter[phaseKey][sc.id][cfg.id] = stripRuns(summarizeRuns(runs));
            }
        }
        // T4_mapPBL3 random trajectories inside map_PBL3
        beforeAfter[phaseKey].T4_mapPBL3 = {};
        for (const cfg of configs) {
            const sum = runOnT4(seeds200, {
                method: cfg.method,
                hysteresisDb: cfg.hysteresisDb,
                tttMs: cfg.tttMs,
                adaptiveTtt: Boolean(cfg.adaptiveTtt),
                skipHandover: Boolean(cfg.skipHandover),
                rlfMode,
                qOutDbm: -75.0,
                qInDbm: -73.0,
                n310: 3,
                n311: 1
            });
            for (const r of sum._runs) {
                rawCsvLines.push([
                    phaseKey, rlfMode, -75, 3, 'T4_mapPBL3', cfg.id, r.seed,
                    r.rlfPct, r.connectedUptimePct.toFixed(2), r.outagePct.toFixed(2),
                    r.handovers, r.pingPongPerMin.toFixed(3),
                    r.groundTruthHoDelayMs ?? '', r.rlfMarginAtHoDb !== null ? r.rlfMarginAtHoDb.toFixed(2) : '',
                    r.unsafeSkipPct
                ].join(','));
            }
            beforeAfter[phaseKey].T4_mapPBL3[cfg.id] = stripRuns(sum);
        }
    }

    // Sensitivity grid: Q_out in {-73, -75, -78} x N310 in {2, 3, 5} on T4_mapPBL3 (200 seeds)
    const sensitivity = {};
    for (const qOut of [-73, -75, -78]) {
        for (const n310 of [2, 3, 5]) {
            const key = `Q${qOut}_N${n310}`;
            sensitivity[key] = {};
            for (const cfg of configs) {
                const sum = runOnT4(seeds200, {
                    method: cfg.method,
                    hysteresisDb: cfg.hysteresisDb,
                    tttMs: cfg.tttMs,
                    adaptiveTtt: Boolean(cfg.adaptiveTtt),
                    skipHandover: Boolean(cfg.skipHandover),
                    rlfMode: 'signal',
                    qOutDbm: qOut,
                    qInDbm: qOut + 2.0,
                    n310,
                    n311: 1
                });
                sensitivity[key][cfg.id] = stripRuns(sum);
            }
        }
    }

    const coverage2D = evaluateCoverage2D([-73, -75, -78]);

    // Flag scenarios where NO_HANDOVER has RLF < 5% under signal-only RLF
    const rlfSuitability = {};
    for (const scId of Object.keys(beforeAfter.signal_q75_n3)) {
        const noHoRlf = beforeAfter.signal_q75_n3[scId].NO_HANDOVER.rlfWilson.pct;
        rlfSuitability[scId] = {
            noHandoverRlfPct: noHoRlf,
            suitableForRlfComparison: noHoRlf >= 5.0
        };
    }

    const summary = {
        step: 'a',
        git,
        command: `node scripts/run_step_experiments.js --step a`,
        seeds: { start: 1001, count: 200 },
        rlfDefinition: {
            note: 'Assumed signal outage threshold (NOT hardware link budget / NOT 3GPP standard); hysteresis/counter mechanism inspired by N310/N311',
            primary: { qOutDbm: -75.0, qInDbm: -73.0, n310: 3, n311: 1 },
            sensitivityGrid: { qOutDbm: [-73, -75, -78], n310: [2, 3, 5] }
        },
        coverage2D_1GW_vs_3GW: coverage2D,
        rlfSuitability,
        beforeAfter,
        sensitivity_T4_mapPBL3: sensitivity
    };

    fs.writeFileSync(path.join(outDir, 'raw_seeds.csv'), rawCsvLines.join('\n') + '\n');
    fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
    fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify({
        step: 'a',
        createdAt: new Date().toISOString(),
        git,
        command: summary.command,
        seeds: summary.seeds,
        files: ['manifest.json', 'summary.json', 'raw_seeds.csv', 'report.md']
    }, null, 2));

    const md = [];
    md.push(`# Step (a) Report — Geometric 40 m RLF (Before) vs Signal-Only RLF (After)`);
    md.push(`- Commit: \`${git.commit}\` (dirty=${git.dirty}) | Command: \`${summary.command}\` | Seeds: \`1001..1200\` (n=200)`);
    md.push(`- Primary assumed signal threshold: \`Q_out = -75 dBm\`, \`Q_in = -73 dBm\`, \`N310 = 3\` (300 ms), \`N311 = 1\``);
    md.push(`\n## 1. 1 Gateway vs 3 Gateways — 2D Coverage Area on map_PBL3 (z = 10 m, 3D NLoS)`);
    md.push(`| Q_out (dBm) | 1 GW Area (m²) | 1 GW (%) | 3 GW Area (m²) | 3 GW (%) | Gain Ratio |`);
    md.push(`|---:|---:|---:|---:|---:|---:|`);
    for (const q of ['-73', '-75', '-78']) {
        const c = coverage2D[q];
        md.push(`| ${c.qOutDbm} | ${c.area1Gw_m2} | ${c.pct1Gw_3dNlos}% | ${c.area3Gw_m2} | ${c.pct3Gw_3dNlos}% | ${c.gainRatio_3dNlos}x |`);
    }
    md.push(`\n## 2. Before (Geometric 40 m) vs After (Signal-Only Q_out=-75, N310=3) — RLF (%) [Wilson 95% CI] & Uptime (%)`);
    md.push(`| Scenario | NO_HO RLF (After) | RLF-usable? | Method | Before RLF (40m) | After RLF (Signal) | After Uptime (%) | After HO |`);
    md.push(`|---|---:|---|---|---|---:|---:|---:|`);
    for (const scId of Object.keys(beforeAfter.signal_q75_n3)) {
        const suit = rlfSuitability[scId];
        for (const cfg of configs) {
            const b = beforeAfter.geometric_40m[scId][cfg.id];
            const a = beforeAfter.signal_q75_n3[scId][cfg.id];
            md.push(`| ${scId} | ${suit.noHandoverRlfPct.toFixed(1)}% | ${suit.suitableForRlfComparison ? 'YES' : 'NO'} | ${cfg.id} | ${fmtWilson(b.rlfWilson)} | ${fmtWilson(a.rlfWilson)} | ${a.connectedUptimePct.mean}% | ${a.handovers.mean} |`);
        }
    }
    md.push(`\n## 3. Sensitivity on T4_mapPBL3 (n=200): Q_out x N310 (RLF %)`);
    md.push(`| Q_out / N310 | NO_HANDOVER | RSSI | SAW | ARTS_SAW |`);
    md.push(`|---|---|---|---|---|`);
    for (const [k, obj] of Object.entries(sensitivity)) {
        md.push(`| ${k} | ${fmtWilson(obj.NO_HANDOVER.rlfWilson)} | ${fmtWilson(obj.RSSI.rlfWilson)} | ${fmtWilson(obj.SAW.rlfWilson)} | ${fmtWilson(obj.ARTS_SAW.rlfWilson)} |`);
    }
    fs.writeFileSync(path.join(outDir, 'report.md'), md.join('\n') + '\n');
    console.log(`STEP_A_OUT_DIR=${outDir}`);
    console.log(md.join('\n'));
}

// =========================================================================
// STEP (b): Positioning / Velocity Noise & Nominal Radius Mismatch on RT
// =========================================================================
function runStepB() {
    const outDir = makeOutDir('b');
    const git = getGitInfo();
    const recs = loadRecordings();
    const seeds200 = range(1001, 200);

    const noiseModes = [
        { id: 'clean_R40', label: 'Before: pos=0, vel=0, R_est=40m', posNoiseStd: 0.0, velNoiseStd: 0.0, estRadiusM: 40 },
        { id: 'noisy_R40', label: 'After (b1): pos=1.5m, vel=0.5m/s, R_est=40m', posNoiseStd: 1.5, velNoiseStd: 0.5, estRadiusM: 40 },
        { id: 'noisy_R35', label: 'After (b2): pos=1.5m, vel=0.5m/s, R_est=35m', posNoiseStd: 1.5, velNoiseStd: 0.5, estRadiusM: 35 },
        { id: 'noisy_R45', label: 'After (b3): pos=1.5m, vel=0.5m/s, R_est=45m', posNoiseStd: 1.5, velNoiseStd: 0.5, estRadiusM: 45 }
    ];
    const configs = [
        { id: 'NO_HANDOVER', method: 'no_handover', hysteresisDb: 0, tttMs: 0 },
        { id: 'RSSI', method: 'rssi', hysteresisDb: 2, tttMs: 100 },
        { id: 'RSSI_RT', method: 'rssi_rt', hysteresisDb: 2, tttMs: 100 },
        { id: 'SAW', method: 'saw', hysteresisDb: 3, tttMs: 300 },
        { id: 'ARTS_SAW', method: 'saw', hysteresisDb: 3, tttMs: 300, adaptiveTtt: true, skipHandover: true }
    ];

    const results = {};
    const rawCsvLines = ['noise_mode,scenario,method,seed,rlf_pct,uptime_pct,handovers,pp_per_min,unsafe_skip_pct'];

    for (const nm of noiseModes) {
        results[nm.id] = {};
        // T4_mapPBL3
        results[nm.id].T4_mapPBL3 = {};
        for (const cfg of configs) {
            const sum = runOnT4(seeds200, {
                method: cfg.method,
                hysteresisDb: cfg.hysteresisDb,
                tttMs: cfg.tttMs,
                adaptiveTtt: Boolean(cfg.adaptiveTtt),
                skipHandover: Boolean(cfg.skipHandover),
                rlfMode: 'signal',
                qOutDbm: -75.0,
                qInDbm: -73.0,
                n310: 3,
                n311: 1,
                posNoiseStd: nm.posNoiseStd,
                velNoiseStd: nm.velNoiseStd,
                estRadiusM: nm.estRadiusM
            });
            for (const r of sum._runs) {
                rawCsvLines.push([nm.id, 'T4_mapPBL3', cfg.id, r.seed, r.rlfPct, r.connectedUptimePct.toFixed(2), r.handovers, r.pingPongPerMin.toFixed(3), r.unsafeSkipPct].join(','));
            }
            results[nm.id].T4_mapPBL3[cfg.id] = stripRuns(sum);
        }
        // Diagnostic K3_5ms, K3_10ms, BRIDGE_5ms
        for (const [scId, samps] of [['K3_5ms', recs.K3_5ms], ['K3_10ms', recs.K3_10ms], ['BRIDGE_5ms', recs.BRIDGE_5ms]]) {
            results[nm.id][scId] = {};
            for (const cfg of configs) {
                const runs = [];
                for (const seed of seeds200) {
                    const res = sim.simulateRun({
                        samples: samps,
                        zones,
                        proxyCfg,
                        buildings,
                        useDynamicNlos: true,
                        method: cfg.method,
                        hysteresisDb: cfg.hysteresisDb,
                        tttMs: cfg.tttMs,
                        adaptiveTtt: Boolean(cfg.adaptiveTtt),
                        skipHandover: Boolean(cfg.skipHandover),
                        seed,
                        rlfMode: 'signal',
                        qOutDbm: -75.0,
                        qInDbm: -73.0,
                        n310: 3,
                        n311: 1,
                        posNoiseStd: nm.posNoiseStd,
                        velNoiseStd: nm.velNoiseStd,
                        estRadiusM: nm.estRadiusM
                    });
                    runs.push(res);
                    rawCsvLines.push([nm.id, scId, cfg.id, seed, res.rlfPct, res.connectedUptimePct.toFixed(2), res.handovers, res.pingPongPerMin.toFixed(3), res.unsafeSkipPct].join(','));
                }
                results[nm.id][scId][cfg.id] = stripRuns(summarizeRuns(runs));
            }
        }
    }

    const summary = {
        step: 'b',
        git,
        command: `node scripts/run_step_experiments.js --step b`,
        seeds: { start: 1001, count: 200 },
        rlfConfig: { qOutDbm: -75.0, qInDbm: -73.0, n310: 3, n311: 1 },
        noiseModes,
        results
    };

    fs.writeFileSync(path.join(outDir, 'raw_seeds.csv'), rawCsvLines.join('\n') + '\n');
    fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
    fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify({
        step: 'b',
        createdAt: new Date().toISOString(),
        git,
        command: summary.command,
        seeds: summary.seeds,
        files: ['manifest.json', 'summary.json', 'raw_seeds.csv', 'report.md']
    }, null, 2));

    const md = [];
    md.push(`# Step (b) Report — Impact of Positioning/Velocity Noise & Radius Mismatch on RT`);
    md.push(`- Commit: \`${git.commit}\` (dirty=${git.dirty}) | Command: \`${summary.command}\` | Seeds: \`1001..1200\` (n=200)`);
    md.push(`\n| Scenario | Method | Clean R40 RLF | Noisy R40 RLF | Noisy R35 RLF | Noisy R45 RLF | Clean HO | Noisy R40 HO | Noisy R40 Uptime |`);
    md.push(`|---|---|---|---|---|---|---:|---:|---:|`);
    for (const scId of ['T4_mapPBL3', 'K3_5ms', 'K3_10ms', 'BRIDGE_5ms']) {
        for (const cfg of configs) {
            const c0 = results.clean_R40[scId][cfg.id];
            const c1 = results.noisy_R40[scId][cfg.id];
            const c2 = results.noisy_R35[scId][cfg.id];
            const c3 = results.noisy_R45[scId][cfg.id];
            md.push(`| ${scId} | ${cfg.id} | ${fmtWilson(c0.rlfWilson)} | ${fmtWilson(c1.rlfWilson)} | ${fmtWilson(c2.rlfWilson)} | ${fmtWilson(c3.rlfWilson)} | ${c0.handovers.mean} | ${c1.handovers.mean} | ${c1.connectedUptimePct.mean}% |`);
        }
    }
    fs.writeFileSync(path.join(outDir, 'report.md'), md.join('\n') + '\n');
    console.log(`STEP_B_OUT_DIR=${outDir}`);
    console.log(md.join('\n'));
}

// =========================================================================
// STEP (c): Fair 42-Cell Tuning (seeds 1..100) -> Frozen Blind Test
//           (T4_mapPBL3 seeds 1001..1500, n=500) + 2x2 Ablation + Baselines
//           + 1GW vs 3GW + K4 Load Sweep & Time-Varying Load + Holm CI
// =========================================================================
function collectNativeScoreDeltas(method, tuningScenarios, tuningSeeds, baseParams) {
    // Collect positive score deltas (bestCand - servingCand) on tuning set to build fair quantile H grids
    const deltas = [];
    for (const sc of tuningScenarios) {
        for (let sIdx = 0; sIdx < Math.min(30, tuningSeeds.length); sIdx++) {
            const seed = tuningSeeds[sIdx];
            const rssiCfg = proxyCfg.rssi;
            const n = rssiCfg.path_loss_exponent ?? 2.0;
            const refRssi = rssiCfg.reference_rssi_dbm ?? -40.0;
            const refDist = rssiCfg.reference_distance_m ?? 1.0;
            const shadowStd = rssiCfg.shadowing_stddev_db ?? 3.0;
            const corrDist = rssiCfg.shadowing_correlation_distance_m ?? 5.0;
            const noiseStd = rssiCfg.measurement_noise_stddev_db ?? 1.5;
            const roundStep = rssiCfg.rounding_step_db ?? 1.0;
            const l3Alpha = rssiCfg.l3_filter_a ?? 0.5;
            const nlosLoss = rssiCfg.dynamic_nlos?.nlos_loss_db ?? 15.0;

            const gwList = zones.gateways.map(g => ({
                id: g.id, x: g.antenna_position_m.x, y: g.antenna_position_m.y, z: g.antenna_position_m.z,
                R: g.coverage_radius_m, shadow: 0, l3Rssi: null,
                rlfMon: sim.createRadioRlfMonitor(baseParams)
            }));
            const channelRng = sim.mulberry32(seed * 7919 + 17);
            const posRng = sim.mulberry32(seed * 3571 + 97);
            let prev = null;
            for (const s of sc.samples) {
                const stepDist = prev ? Math.hypot(s.x - prev.x, s.y - prev.y) : 0;
                prev = s;
                const rho = corrDist > 0 ? Math.exp(-stepDist / corrDist) : 0;
                const estX = s.x + baseParams.posNoiseStd * sim.gaussian(posRng);
                const estY = s.y + baseParams.posNoiseStd * sim.gaussian(posRng);
                const estVx = (s.vx || 0) + baseParams.velNoiseStd * sim.gaussian(posRng);
                const estVy = (s.vy || 0) + baseParams.velNoiseStd * sim.gaussian(posRng);

                const cands = [];
                for (const g of gwList) {
                    g.shadow = rho * g.shadow + Math.sqrt(Math.max(0, 1 - rho * rho)) * shadowStd * sim.gaussian(channelRng);
                    const meas = noiseStd * sim.gaussian(channelRng);
                    const d3d = Math.hypot(s.x - g.x, s.y - g.y, s.z - g.z);
                    const ob = sim.isLinkObstructed3D(s.x, s.y, s.z, g.x, g.y, g.z, buildings);
                    const raw = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist) - (ob ? nlosLoss : 0) + g.shadow + meas;
                    const rounded = roundStep > 0 ? Math.round(raw / roundStep) * roundStep : raw;
                    g.l3Rssi = g.l3Rssi === null ? rounded : (1 - l3Alpha) * g.l3Rssi + l3Alpha * rounded;
                    if (g.rlfMon.update(g.l3Rssi)) {
                        const rt = sim.estimateResidenceTime(estX, estY, estVx, estVy, g.x, g.y, g.R);
                        cands.push({
                            id: g.id, rssi: g.l3Rssi, rt, load: 0,
                            criteria: [Math.max(0, Math.min(1, (g.l3Rssi + 90) / 50)), Math.max(0, Math.min(1, rt / 10)), 1]
                        });
                    }
                }
                if (cands.length < 2) continue;
                const topsis = method === 'topsis' ? sim.scoreTopsis(cands) : {};
                const scOf = (c) => (method === 'saw' ? sim.scoreSaw(c.rssi, c.rt, c.load) : method === 'topsis' ? (topsis[c.id] ?? 0) : c.rssi);
                const scores = cands.map(scOf).sort((a, b) => b - a);
                const diff = scores[0] - scores[1];
                if (diff > 1e-6) deltas.push(diff);
            }
        }
    }
    deltas.sort((a, b) => a - b);
    const q = (p) => deltas.length ? deltas[Math.min(deltas.length - 1, Math.floor(p * (deltas.length - 1)))] : 0;
    const rawGrid = [0, q(0.15), q(0.30), q(0.50), q(0.70), q(0.85), q(0.95)];
    const digits = (method === 'rssi' || method === 'rssi_3gpp_speed' || method === 'rssi_rt') ? 2 : 4;
    return rawGrid.map(v => Number(v.toFixed(digits)));
}

function runStepC() {
    const outDir = makeOutDir('c');
    const git = getGitInfo();
    const recs = loadRecordings();

    const baseParams = {
        rlfMode: 'signal',
        qOutDbm: -75.0,
        qInDbm: -73.0,
        n310: 3,
        n311: 1,
        posNoiseStd: 1.5,
        velNoiseStd: 0.5,
        estRadiusM: 40
    };

    const tuneSeeds = range(1, 100);
    const blindSeeds = range(1001, 500);
    const diagSeeds = range(1001, 200);
    const tttGrid = [0, 100, 200, 300, 400, 500];

    // Tuning scenarios: ONLY K1 (2, 5, 10 m/s) + K2 (2 m/s), seeds 1..100
    const tuneScenarios = [
        { id: 'K1_2ms', samples: recs.K1_2ms },
        { id: 'K1_5ms', samples: recs.K1_5ms },
        { id: 'K1_10ms', samples: recs.K1_10ms },
        { id: 'K2_2ms', samples: recs.K2_2ms }
    ];

    const tunableMethods = ['rssi', 'rssi_3gpp_speed', 'rssi_rt', 'topsis', 'saw'];
    const tunedParams = {};
    const tuningLogs = {};

    for (const m of tunableMethods) {
        const hGrid = collectNativeScoreDeltas(m, tuneScenarios, tuneSeeds, baseParams);
        const cells = [];
        for (const hNative of hGrid) {
            for (const tttMs of tttGrid) {
                let worstK1Rlf = 0;
                let avgK1Outage = 0;
                for (const scId of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                    const runs = tuneSeeds.map(seed => sim.simulateRun({
                        ...baseParams, samples: recs[scId], zones, proxyCfg, buildings, useDynamicNlos: true,
                        method: m, hNative, tttMs, seed
                    }));
                    const rlf = runs.filter(r => r.rlfPct > 0).length * 100 / runs.length;
                    const out = runs.reduce((s, r) => s + r.outagePct, 0) / runs.length;
                    if (rlf > worstK1Rlf) worstK1Rlf = rlf;
                    avgK1Outage += out / 3;
                }
                const k2Runs = tuneSeeds.map(seed => sim.simulateRun({
                    ...baseParams, samples: recs.K2_2ms, zones, proxyCfg, buildings, useDynamicNlos: true,
                    method: m, hNative, tttMs, seed
                }));
                const k2Pp = k2Runs.reduce((s, r) => s + r.pingPongPerMin, 0) / k2Runs.length;
                const k2Rlf = k2Runs.filter(r => r.rlfPct > 0).length * 100 / k2Runs.length;
                const worstRlf = Math.max(worstK1Rlf, k2Rlf);
                cells.push({
                    hNative, tttMs,
                    worstRlf: Number(worstRlf.toFixed(2)),
                    k2Pp: Number(k2Pp.toFixed(3)),
                    avgK1Outage: Number(avgK1Outage.toFixed(3))
                });
            }
        }
        // Identical selection objective for every algorithm:
        // 1) Find minimum achievable worstRlf on Tuning; keep cells within +1.0 pp of minRlf
        // 2) Minimize K2 Ping-Pong; tie-break by lowest avgK1Outage, then lowest tttMs
        const minRlf = Math.min(...cells.map(c => c.worstRlf));
        const eligible = cells.filter(c => c.worstRlf <= minRlf + 1.0);
        eligible.sort((a, b) => (a.k2Pp - b.k2Pp) || (a.avgK1Outage - b.avgK1Outage) || (a.tttMs - b.tttMs));
        const chosen = eligible[0];
        tunedParams[m] = chosen;
        tuningLogs[m] = { hGrid, tttGrid, totalCells: cells.length, minRlf, chosen, top5: eligible.slice(0, 5) };
    }

    // Build frozen evaluation roster: 10 variants (NO_HANDOVER + 5 tuned baselines + full 2x2 SAW ablation)
    const sawH = tunedParams.saw.hNative;
    const sawTtt = tunedParams.saw.tttMs;
    const roster = [
        { id: 'NO_HANDOVER', group: '1gw', method: 'no_handover', hNative: 0, tttMs: 0, adaptiveTtt: false, skipHandover: false },
        { id: 'RSSI_A3', group: 'baseline', method: 'rssi', hNative: tunedParams.rssi.hNative, tttMs: tunedParams.rssi.tttMs, adaptiveTtt: false, skipHandover: false },
        { id: 'RSSI_3GPP_SpeedTTT', group: 'baseline', method: 'rssi_3gpp_speed', hNative: tunedParams.rssi_3gpp_speed.hNative, tttMs: tunedParams.rssi_3gpp_speed.tttMs, adaptiveTtt: false, skipHandover: false },
        { id: 'RSSI_RT', group: 'baseline', method: 'rssi_rt', hNative: tunedParams.rssi_rt.hNative, tttMs: tunedParams.rssi_rt.tttMs, adaptiveTtt: false, skipHandover: false },
        { id: 'TOPSIS_Tuned', group: 'baseline', method: 'topsis', hNative: tunedParams.topsis.hNative, tttMs: tunedParams.topsis.tttMs, adaptiveTtt: false, skipHandover: false },
        { id: 'SAW_Tuned', group: 'baseline', method: 'saw', hNative: sawH, tttMs: sawTtt, adaptiveTtt: false, skipHandover: false },
        // Full 2x2 Ablation on SAW (using same tuned H*)
        { id: 'SAW_T100', group: 'ablation_2x2', method: 'saw', hNative: sawH, tttMs: 100, adaptiveTtt: false, skipHandover: false },
        { id: 'SAW_T100_Skip', group: 'ablation_2x2', method: 'saw', hNative: sawH, tttMs: 100, adaptiveTtt: false, skipHandover: true },
        { id: 'SAW_ATTT', group: 'ablation_2x2', method: 'saw', hNative: sawH, tttMs: sawTtt > 0 ? sawTtt : 300, adaptiveTtt: true, skipHandover: false },
        { id: 'ARTS_SAW', group: 'ablation_2x2', method: 'saw', hNative: sawH, tttMs: sawTtt > 0 ? sawTtt : 300, adaptiveTtt: true, skipHandover: true }
    ];

    const rawCsvLines = ['scenario,variant,seed,rlf_pct,uptime_pct,outage_pct,handovers,pp_per_min,gt_delay_ms,rlf_margin_db,overload_pct,unsafe_skip_pct'];

    // 1) PRIMARY BLIND TEST: T4_mapPBL3 (n=500 unseen corridors in map_PBL3, seeds 1001..1500)
    const t4Results = {};
    const t4RunsMap = {};
    for (const v of roster) {
        const sum = runOnT4(blindSeeds, {
            ...baseParams,
            method: v.method,
            hNative: v.hNative,
            tttMs: v.tttMs,
            adaptiveTtt: v.adaptiveTtt,
            skipHandover: v.skipHandover
        });
        t4RunsMap[v.id] = sum._runs;
        t4Results[v.id] = stripRuns(sum);
        for (const r of sum._runs) {
            rawCsvLines.push([
                'T4_mapPBL3', v.id, r.seed, r.rlfPct, r.connectedUptimePct.toFixed(2), r.outagePct.toFixed(2),
                r.handovers, r.pingPongPerMin.toFixed(3), r.groundTruthHoDelayMs ?? '',
                r.rlfMarginAtHoDb !== null ? r.rlfMarginAtHoDb.toFixed(2) : '',
                r.overloadPct.toFixed(2), r.unsafeSkipPct
            ].join(','));
        }
    }

    // 2) DIAGNOSTIC SCENARIOS (explicitly tagged as diagnostic, NOT blind test): K2, K3_5ms, K3_10ms, BRIDGE_5ms
    const diagScenarios = [
        { id: 'K2_2ms', samples: recs.K2_2ms, label: 'Diagnostic: Ping-pong' },
        { id: 'K3_5ms', samples: recs.K3_5ms, label: 'Diagnostic: K3 Skip 5 m/s' },
        { id: 'K3_10ms', samples: recs.K3_10ms, label: 'Diagnostic: K3 Skip 10 m/s' },
        { id: 'BRIDGE_5ms', samples: recs.BRIDGE_5ms, label: 'Diagnostic: Safety Bridge 5 m/s' }
    ];
    const diagResults = {};
    const diagRunsMap = {};
    for (const sc of diagScenarios) {
        diagResults[sc.id] = {};
        diagRunsMap[sc.id] = {};
        for (const v of roster) {
            const runs = diagSeeds.map(seed => sim.simulateRun({
                ...baseParams,
                samples: sc.samples,
                zones,
                proxyCfg,
                buildings,
                useDynamicNlos: true,
                method: v.method,
                hNative: v.hNative,
                tttMs: v.tttMs,
                adaptiveTtt: v.adaptiveTtt,
                skipHandover: v.skipHandover,
                seed
            }));
            diagRunsMap[sc.id][v.id] = runs;
            diagResults[sc.id][v.id] = stripRuns(summarizeRuns(runs));
            for (let i = 0; i < runs.length; i++) {
                const r = runs[i];
                rawCsvLines.push([
                    sc.id, v.id, diagSeeds[i], r.rlfPct, r.connectedUptimePct.toFixed(2), r.outagePct.toFixed(2),
                    r.handovers, r.pingPongPerMin.toFixed(3), r.groundTruthHoDelayMs ?? '',
                    r.rlfMarginAtHoDb !== null ? r.rlfMarginAtHoDb.toFixed(2) : '',
                    r.overloadPct.toFixed(2), r.unsafeSkipPct
                ].join(','));
            }
        }
    }

    // 3) K4 LOAD SWEEP (0..0.95) + TIME-VARYING LOAD on SOUTH_ARC_5ms (where C is attractive in RSSI/RT)
    //    Also tests skipLoadWeight = 0.0 vs 0.5 to audit double-penalizing load!
    const k4Sweep = {};
    const k4Variants = [
        ...roster.filter(v => ['RSSI_A3', 'RSSI_RT', 'TOPSIS_Tuned', 'SAW_Tuned', 'SAW_T100_Skip', 'ARTS_SAW'].includes(v.id)),
        { id: 'ARTS_SAW_NoDoubleLoad', group: 'ablation_load', method: 'saw', hNative: sawH, tttMs: sawTtt > 0 ? sawTtt : 300, adaptiveTtt: true, skipHandover: true, skipLoadWeight: 0.0 }
    ];
    for (const loadVal of [0.0, 0.3, 0.5, 0.7, 0.85, 0.95]) {
        const key = `C_${Math.round(loadVal * 100)}`;
        k4Sweep[key] = {};
        for (const v of k4Variants) {
            const runs = diagSeeds.map(seed => sim.simulateRun({
                ...baseParams,
                samples: recs.SOUTH_ARC_5ms,
                zones,
                proxyCfg,
                buildings,
                useDynamicNlos: true,
                method: v.method,
                hNative: v.hNative,
                tttMs: v.tttMs,
                adaptiveTtt: v.adaptiveTtt,
                skipHandover: v.skipHandover,
                skipLoadWeight: v.skipLoadWeight ?? 0.5,
                syntheticLoad: { A: 0.0, B: 0.0, C: loadVal },
                seed
            }));
            k4Sweep[key][v.id] = stripRuns(summarizeRuns(runs));
        }
    }
    // Time-varying load: C load = 0.1 (t < 3s) -> 0.9 (3s <= t < 7s) -> 0.2 (t >= 7s)
    k4Sweep.C_time_varying = {};
    const tvLoadFn = (gwId, elapsedMs) => {
        if (gwId !== 'C') return 0.0;
        if (elapsedMs < 3000) return 0.1;
        if (elapsedMs < 7000) return 0.9;
        return 0.2;
    };
    for (const v of k4Variants) {
        const runs = diagSeeds.map(seed => sim.simulateRun({
            ...baseParams,
            samples: recs.SOUTH_ARC_5ms,
            zones,
            proxyCfg,
            buildings,
            useDynamicNlos: true,
            method: v.method,
            hNative: v.hNative,
            tttMs: v.tttMs,
            adaptiveTtt: v.adaptiveTtt,
            skipHandover: v.skipHandover,
            skipLoadWeight: v.skipLoadWeight ?? 0.5,
            syntheticLoad: tvLoadFn,
            seed
        }));
        k4Sweep.C_time_varying[v.id] = stripRuns(summarizeRuns(runs));
    }

    // 4) PRE-REGISTERED PRIMARY STATISTICAL COMPARISONS WITH HOLM-BONFERRONI & NON-INFERIORITY CI
    //    Non-inferiority margin Delta_NI = +2.0 percentage points at N = 500 on T4_mapPBL3
    const DELTA_NI_RLF = 2.0;
    const comparisons = [
        // 1 GW vs 3 GW proof (Connected Uptime & RLF on T4_mapPBL3)
        { id: '3GW_ARTS_vs_1GW', scenario: 'T4_mapPBL3', metric: 'rlfPct', type: 'binary', a: 'ARTS_SAW', b: 'NO_HANDOVER', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.NO_HANDOVER },
        // Core blind-test comparisons on T4_mapPBL3 (Primary endpoint: Radio RLF %)
        { id: 'T4_ARTS_vs_SAW_T100_Skip', scenario: 'T4_mapPBL3', metric: 'rlfPct', type: 'binary', a: 'ARTS_SAW', b: 'SAW_T100_Skip', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.SAW_T100_Skip },
        { id: 'T4_ARTS_vs_SAW_Tuned', scenario: 'T4_mapPBL3', metric: 'rlfPct', type: 'binary', a: 'ARTS_SAW', b: 'SAW_Tuned', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.SAW_Tuned },
        { id: 'T4_ARTS_vs_RSSI_RT', scenario: 'T4_mapPBL3', metric: 'rlfPct', type: 'binary', a: 'ARTS_SAW', b: 'RSSI_RT', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.RSSI_RT },
        { id: 'T4_ARTS_vs_RSSI_3GPP', scenario: 'T4_mapPBL3', metric: 'rlfPct', type: 'binary', a: 'ARTS_SAW', b: 'RSSI_3GPP_SpeedTTT', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.RSSI_3GPP_SpeedTTT },
        { id: 'T4_ARTS_vs_TOPSIS', scenario: 'T4_mapPBL3', metric: 'rlfPct', type: 'binary', a: 'ARTS_SAW', b: 'TOPSIS_Tuned', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.TOPSIS_Tuned },
        // Secondary check of Skip-only vs Fixed TTT 100 (without A-TTT) on T4_mapPBL3
        { id: 'T4_SAW_T100_Skip_vs_SAW_T100', scenario: 'T4_mapPBL3', metric: 'rlfPct', type: 'binary', a: 'SAW_T100_Skip', b: 'SAW_T100', runsA: t4RunsMap.SAW_T100_Skip, runsB: t4RunsMap.SAW_T100 },
        { id: 'T4_ARTS_vs_SAW_T100_Skip_HO', scenario: 'T4_mapPBL3', metric: 'handovers', type: 'continuous', a: 'ARTS_SAW', b: 'SAW_T100_Skip', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.SAW_T100_Skip },
        { id: 'T4_ARTS_vs_SAW_Tuned_HO', scenario: 'T4_mapPBL3', metric: 'handovers', type: 'continuous', a: 'ARTS_SAW', b: 'SAW_Tuned', runsA: t4RunsMap.ARTS_SAW, runsB: t4RunsMap.SAW_Tuned },
        // Diagnostic K2 Ping-Pong (Primary endpoint: pingPongPerMin)
        { id: 'K2_ARTS_vs_SAW_T100_Skip_PP', scenario: 'K2_2ms', metric: 'pingPongPerMin', type: 'continuous', a: 'ARTS_SAW', b: 'SAW_T100_Skip', runsA: diagRunsMap.K2_2ms.ARTS_SAW, runsB: diagRunsMap.K2_2ms.SAW_T100_Skip },
        { id: 'K2_ARTS_vs_SAW_Tuned_PP', scenario: 'K2_2ms', metric: 'pingPongPerMin', type: 'continuous', a: 'ARTS_SAW', b: 'SAW_Tuned', runsA: diagRunsMap.K2_2ms.ARTS_SAW, runsB: diagRunsMap.K2_2ms.SAW_Tuned },
        // Diagnostic K3 Handover count (Primary endpoint: handovers)
        { id: 'K3_5ms_ARTS_vs_SAW_Tuned_HO', scenario: 'K3_5ms', metric: 'handovers', type: 'continuous', a: 'ARTS_SAW', b: 'SAW_Tuned', runsA: diagRunsMap.K3_5ms.ARTS_SAW, runsB: diagRunsMap.K3_5ms.SAW_Tuned }
    ];

    const rawPs = [];
    const compStats = comparisons.map(c => {
        const arrA = c.runsA.map(r => r[c.metric]);
        const arrB = c.runsB.map(r => r[c.metric]);
        let pRaw, diffCI;
        if (c.type === 'binary') {
            pRaw = sim.mcnemarPValue(arrA, arrB);
            diffCI = sim.pairedBinaryDiffCI(arrA, arrB);
        } else {
            pRaw = sim.wilcoxonPValue(arrA, arrB);
            diffCI = sim.pairedMeanDiffCI(arrA, arrB);
        }
        rawPs.push(pRaw);
        return {
            id: c.id,
            scenario: c.scenario,
            metric: c.metric,
            type: c.type,
            a: c.a,
            b: c.b,
            pRaw: Number(pRaw.toFixed(6)),
            diffCI
        };
    });
    const adjPs = sim.holmBonferroni(rawPs);
    for (let i = 0; i < compStats.length; i++) {
        compStats[i].pHolm = adjPs[i];
        if (compStats[i].type === 'binary') {
            compStats[i].nonInferiorAtDelta2pp = compStats[i].diffCI.hiPct <= DELTA_NI_RLF;
        }
    }

    const summary = {
        step: 'c',
        git,
        command: `node scripts/run_step_experiments.js --step c`,
        baseParams,
        seeds: { tuning: '1..100 (n=100)', blindT4: '1001..1500 (n=500)', diagnostic: '1001..1200 (n=200)' },
        tuningLogs,
        tunedParams,
        roster,
        primaryBlind_T4_mapPBL3: t4Results,
        diagnostic: diagResults,
        k4_SouthArc_LoadSweep: k4Sweep,
        statisticalComparisons_Holm: compStats
    };

    fs.writeFileSync(path.join(outDir, 'raw_seeds.csv'), rawCsvLines.join('\n') + '\n');
    fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
    fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify({
        step: 'c',
        createdAt: new Date().toISOString(),
        git,
        command: summary.command,
        seeds: summary.seeds,
        baseParams,
        files: ['manifest.json', 'summary.json', 'raw_seeds.csv', 'report.md']
    }, null, 2));

    const md = [];
    md.push(`# Step (c) Report — Fair 42-Cell Tuning (1..100) -> Frozen Blind Test (T4_mapPBL3, n=500) + 2x2 Ablation`);
    md.push(`- Commit: \`${git.commit}\` (dirty=${git.dirty}) | Command: \`${summary.command}\``);
    md.push(`- RLF: Signal-only \`Q_out=-75 dBm, Q_in=-73 dBm, N310=3, N311=1\` | Positioning noise: \`pos=1.5m, vel=0.5m/s, R_est=40m\``);
    md.push(`\n## 1. Fair 42-Cell Tuning Results (seeds 1..100 on K1+K2 ONLY)`);
    md.push(`| Algorithm | Quantile H Grid | Chosen H* | Chosen TTT* (ms) | Tuning Worst RLF (%) | Tuning K2 PP/min |`);
    md.push(`|---|---|---:|---:|---:|---:|`);
    for (const m of tunableMethods) {
        const tl = tuningLogs[m];
        md.push(`| ${m} | [${tl.hGrid.join(', ')}] | ${tl.chosen.hNative} | ${tl.chosen.tttMs} | ${tl.chosen.worstRlf}% | ${tl.chosen.k2Pp} |`);
    }
    md.push(`\n## 2. PRIMARY BLIND TEST — T4_mapPBL3 (n=500 unseen corridors in map_PBL3, seeds 1001..1500)`);
    md.push(`| Variant | Group | Radio RLF (%) [Wilson 95% CI] | Uptime (%) | Outage (%) | HO / flight | PP / min | GT HO Delay (ms) | RLF Margin (dB) | Unsafe Skip (%) |`);
    md.push(`|---|---|---|---:|---:|---:|---:|---:|---:|---|`);
    for (const v of roster) {
        const r = t4Results[v.id];
        md.push(`| ${v.id} | ${v.group} | ${fmtWilson(r.rlfWilson)} | ${r.connectedUptimePct.mean}% | ${r.outagePct.mean}% | ${r.handovers.mean} | ${r.pingPongPerMin.mean} | ${r.groundTruthHoDelayMs.mean ?? '—'} | ${r.rlfMarginAtHoDb.mean ?? '—'} | ${fmtWilson(r.unsafeSkipWilson)} |`);
    }
    md.push(`\n## 3. Diagnostic Scenarios (n=200, seeds 1001..1200 — NOT blind test)`);
    for (const sc of diagScenarios) {
        md.push(`\n### ${sc.id} (${sc.label})`);
        md.push(`| Variant | RLF (%) [Wilson 95% CI] | Uptime (%) | HO / flight | PP / min | Unsafe Skip (%) |`);
        md.push(`|---|---|---:|---:|---:|---|`);
        for (const v of roster) {
            const r = diagResults[sc.id][v.id];
            md.push(`| ${v.id} | ${fmtWilson(r.rlfWilson)} | ${r.connectedUptimePct.mean}% | ${r.handovers.mean} | ${r.pingPongPerMin.mean} | ${fmtWilson(r.unsafeSkipWilson)} |`);
        }
    }
    md.push(`\n## 4. K4 SouthArc Load Sweep (n=200, seeds 1001..1200 — Overload % / RLF %)`);
    md.push(`| Load C | RSSI_A3 | RSSI_RT | TOPSIS_Tuned | SAW_Tuned | SAW_T100_Skip | ARTS_SAW | ARTS_SAW_NoDoubleLoad |`);
    md.push(`|---|---|---|---|---|---|---|---|`);
    for (const [k, obj] of Object.entries(k4Sweep)) {
        const cell = (id) => `${obj[id].overloadPct.mean}% / ${obj[id].rlfWilson.pct}%`;
        md.push(`| ${k} | ${cell('RSSI_A3')} | ${cell('RSSI_RT')} | ${cell('TOPSIS_Tuned')} | ${cell('SAW_Tuned')} | ${cell('SAW_T100_Skip')} | ${cell('ARTS_SAW')} | ${cell('ARTS_SAW_NoDoubleLoad')} |`);
    }
    md.push(`\n## 5. Statistical Comparisons (Paired McNemar/Wilcoxon + Holm-Bonferroni + 95% Diff CI)`);
    md.push(`| Comparison | Metric | Diff (A - B) [95% CI] | p_raw | p_Holm | NI (<= +2pp)? |`);
    md.push(`|---|---|---|---:|---:|---|`);
    for (const c of compStats) {
        const ciStr = c.type === 'binary'
            ? `${c.diffCI.diffPct} pp [${c.diffCI.loPct}, ${c.diffCI.hiPct}] (n10=${c.diffCI.n10}, n01=${c.diffCI.n01})`
            : `${c.diffCI.diff} [${c.diffCI.lo}, ${c.diffCI.hi}]`;
        md.push(`| ${c.id} | ${c.metric} | ${ciStr} | ${c.pRaw} | ${c.pHolm} | ${c.type === 'binary' ? (c.nonInferiorAtDelta2pp ? 'PASS' : 'FAIL') : '—'} |`);
    }
    fs.writeFileSync(path.join(outDir, 'report.md'), md.join('\n') + '\n');
    console.log(`STEP_C_OUT_DIR=${outDir}`);
    console.log(md.join('\n'));
}

const stepIdx = process.argv.indexOf('--step');
const step = stepIdx >= 0 ? String(process.argv[stepIdx + 1]).toLowerCase() : '';
if (step === 'a') runStepA();
else if (step === 'b') runStepB();
else if (step === 'c') runStepC();
else {
    console.error('Usage: node scripts/run_step_experiments.js --step <a|b|c>');
    process.exit(1);
}
