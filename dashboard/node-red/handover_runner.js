'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { MavlinkTcpClient } = require('./mavlink_client');

const SEEDS = [11, 22, 33];

const SCENARIOS = {
    K1: {
        id: 'K1',
        title: 'K1 · Mất telemetry (A → B)',
        description: 'Bay chéo (5, 10, 10) → (55, −8, 10) ở 5 m/s. Lọc tắt (H=0, TTT=0). 3 thuật toán × 3 seed = 9 lượt.',
        waypoints: [[5, 10, 10], [55, -8, 10]],
        speeds: [5],
        filters: [false],
        methods: ['rssi', 'saw', 'topsis']
    },
    K2: {
        id: 'K2',
        title: 'K2 · Ping-pong tại tâm giao (A/B)',
        description: 'Bay tiến lùi dọc đường trung trực x = 30 (y = −10 ↔ 15, z = 10) ở 2 m/s. Đối chứng H/TTT tắt vs bật. 3 thuật toán × 2 lọc × 3 seed = 18 lượt.',
        waypoints: [
            [30, -10, 10], [30, 15, 10],
            [30, -10, 10], [30, 15, 10],
            [30, -10, 10]
        ],
        speeds: [2],
        filters: [false, true],
        methods: ['rssi', 'saw', 'topsis']
    },
    K3: {
        id: 'K3',
        title: 'K3 · Vùng giao A/B/C (chưa bật Skip)',
        description: 'Bay qua (5,−12) → (20,−23) → (30,−25) → (40,−22) → (55,−10) ở 2 m/s và 5 m/s. H+TTT bật, chưa bật Skip. 3 thuật toán × 2 tốc độ × 3 seed = 18 lượt.',
        waypoints: [
            [5, -12, 10], [20, -23, 10], [30, -25, 10],
            [40, -22, 10], [55, -10, 10]
        ],
        speeds: [2, 5],
        filters: [true],
        methods: ['rssi', 'saw', 'topsis']
    }
};

function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
        a |= 0;
        a = (a + 0x6d2b79f5) | 0;
        let t = Math.imul(a ^ (a >>> 15), 1 | a);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

function gaussian(rng) {
    const u1 = Math.max(1e-12, rng());
    const u2 = rng();
    return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
}

function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
}

function loadExternalScenarios(root) {
    const out = {};
    const dir = path.join(root, 'config', 'scenarios');
    for (const [key, file] of [['S1', 's1_pingpong.json'], ['S2', 's2_rlf.json']]) {
        const p = path.join(dir, file);
        if (fs.existsSync(p)) {
            try {
                out[key] = JSON.parse(fs.readFileSync(p, 'utf8'));
            } catch (_) {}
        }
    }
    return out;
}

function buildRunList(target, scenariosMap = SCENARIOS) {
    const keys = target === 'ALL' ? ['K1', 'K2', 'K3'] : [target];
    const runs = [];
    for (const k of keys) {
        const sc = scenariosMap[k];
        if (!sc) continue;
        const seeds = Array.isArray(sc.seeds) && sc.seeds.length ? sc.seeds : SEEDS;
        if (Array.isArray(sc.hysteresis_db_sweep) && Array.isArray(sc.ttt_ms_sweep)) {
            for (const speed of sc.speeds) {
                for (const method of sc.methods) {
                    for (const hVal of sc.hysteresis_db_sweep) {
                        for (const tttMs of sc.ttt_ms_sweep) {
                            for (const seed of seeds) {
                                const filterOn = hVal > 0 || tttMs > 0;
                                const label = `${k}_${method.toUpperCase()}_${speed}ms_H${hVal}_T${tttMs}_s${seed}`;
                                runs.push({
                                    runId: label,
                                    scenario: k,
                                    method,
                                    speed,
                                    filterOn,
                                    hysteresis: hVal,
                                    tttMs,
                                    minimumHoldMs: 0,
                                    skipHandover: false,
                                    seed
                                });
                            }
                        }
                    }
                }
            }
            continue;
        }
        for (const speed of sc.speeds) {
            for (const filterOn of sc.filters) {
                for (const method of sc.methods) {
                    for (const seed of seeds) {
                        const hVal = filterOn ? 2.0 : 0;
                        const tttMs = filterOn ? 400 : 0;
                        const label = `${k}_${method.toUpperCase()}_${speed}ms_${filterOn ? 'ON' : 'OFF'}_s${seed}`;
                        runs.push({
                            runId: label,
                            scenario: k,
                            method,
                            speed,
                            filterOn,
                            hysteresis: hVal,
                            tttMs,
                            minimumHoldMs: 0,
                            skipHandover: false,
                            seed
                        });
                    }
                }
            }
        }
    }
    return runs;
}

function sampleTrajectory(waypoints, speedMps, dtSec) {
    const samples = [];
    let t = 0;
    for (let i = 0; i < waypoints.length - 1; i++) {
        const [x0, y0, z0] = waypoints[i];
        const [x1, y1, z1] = waypoints[i + 1];
        const dx = x1 - x0;
        const dy = y1 - y0;
        const dz = z1 - z0;
        const segLen = Math.hypot(dx, dy, dz);
        if (segLen < 1e-6) continue;
        const segDur = segLen / speedMps;
        const vx = (dx / segLen) * speedMps;
        const vy = (dy / segLen) * speedMps;
        const steps = Math.max(1, Math.floor(segDur / dtSec));
        for (let s = 0; s < steps; s++) {
            const frac = (s * dtSec) / segDur;
            samples.push({
                tSec: t + s * dtSec,
                x: x0 + dx * frac,
                y: y0 + dy * frac,
                z: z0 + dz * frac,
                vx,
                vy
            });
        }
        t += segDur;
    }
    const last = waypoints[waypoints.length - 1];
    samples.push({ tSec: t, x: last[0], y: last[1], z: last[2], vx: 0, vy: 0 });
    return samples;
}

function estimateResidenceTime(px, py, vx, vy, gx, gy, radius) {
    const speed2 = vx * vx + vy * vy;
    const rx = px - gx;
    const ry = py - gy;
    const d2 = rx * rx + ry * ry;
    if (d2 > radius * radius) return 0;
    if (speed2 < 1e-6) return 10;
    const b = 2 * (rx * vx + ry * vy);
    const c = d2 - radius * radius;
    const disc = b * b - 4 * speed2 * c;
    if (disc < 0) return 0;
    const tExit = (-b + Math.sqrt(disc)) / (2 * speed2);
    return clamp(tExit, 0, 60);
}

function scoreSaw(rssi, rt, load) {
    const r1 = clamp((rssi + 90) / 50, 0, 1);
    const r2 = clamp(rt / 10, 0, 1);
    const r3 = clamp(1 - load, 0, 1);
    return (r1 + r2 + r3) / 3;
}

function scoreTopsis(candidates) {
    if (!candidates.length) return {};
    if (candidates.length === 1) return { [candidates[0].id]: 1 };
    const cols = [0, 1, 2].map(j => {
        const norm = Math.sqrt(candidates.reduce((s, c) => s + c.criteria[j] * c.criteria[j], 0)) || 1;
        return candidates.map(c => (c.criteria[j] / norm) / 3);
    });
    const pis = cols.map(col => Math.max(...col));
    const nis = cols.map(col => Math.min(...col));
    const out = {};
    for (let i = 0; i < candidates.length; i++) {
        let sPlus = 0;
        let sMinus = 0;
        for (let j = 0; j < 3; j++) {
            sPlus += Math.pow(pis[j] - cols[j][i], 2);
            sMinus += Math.pow(cols[j][i] - nis[j], 2);
        }
        sPlus = Math.sqrt(sPlus);
        sMinus = Math.sqrt(sMinus);
        out[candidates[i].id] = (sPlus + sMinus) > 0 ? sMinus / (sPlus + sMinus) : 0.5;
    }
    return out;
}

function executeRun(run, zones, proxyCfg, outDir, scenariosMap = SCENARIOS) {
    const scenario = scenariosMap[run.scenario];
    const dtMs = proxyCfg.probe?.interval_ms || 100;
    const dtSec = dtMs / 1000;
    const samples = sampleTrajectory(scenario.waypoints, run.speed, dtSec);
    const rssiCfg = proxyCfg.rssi || {};
    const n = rssiCfg.path_loss_exponent ?? 2.0;
    const refRssi = rssiCfg.reference_rssi_dbm ?? -40.0;
    const refDist = rssiCfg.reference_distance_m ?? 1.0;
    const shadowStd = rssiCfg.shadowing_stddev_db ?? 3.0;
    const corrDist = rssiCfg.shadowing_correlation_distance_m ?? 5.0;
    const noiseStd = rssiCfg.measurement_noise_stddev_db ?? 1.5;
    const roundStep = rssiCfg.rounding_step_db ?? 1.0;
    const l3Alpha = rssiCfg.l3_filter_a ?? 0.5;

    const gwList = zones.gateways.map(g => ({
        id: g.id,
        x: g.antenna_position_m.x,
        y: g.antenna_position_m.y,
        z: g.antenna_position_m.z,
        R: g.coverage_radius_m,
        shadow: 0,
        l3Rssi: null
    }));

    const rng = mulberry32(run.seed + run.method.length * 101 + Math.round(run.speed * 13));
    const baseUnix = Date.now();
    let prevPos = null;
    let serving = 'A';
    let candidateId = null;
    let candidateSinceMs = null;
    let handoverId = 0;
    const hoEvents = [];
    const ackTimes = [];
    const routeChain = ['A'];
    const centralLines = [
        `[Central] Run ${run.runId} started: mode=${run.method}, speed=${run.speed}m/s, H=${run.hysteresis}, TTT=${run.tttMs}ms, seed=${run.seed}`
    ];
    const proxyRows = [
        'unix_ms,elapsed_ms,sysid,gateway_id,selected,position_status,position_age_ms,world_x_m,world_y_m,world_z_m,in_range,rssi_dbm,rt_est_s,probe_n_sent,probe_n_ok,rtt_mean_ms,probe_loss_ratio,synthetic_channel'
    ];
    const traceRows = [
        'unix_ms,elapsed_ms,sysid,handover_id,event,from_gw,to_gw,reason,ack_ms'
    ];

    let packetsIn = 0;
    let packetsLost = 0;
    let maxGapMs = 20;
    let currentGapMs = 20;
    let outageRemainingMs = 0;
    let rlfTicks = 0;

    for (let idx = 0; idx < samples.length; idx++) {
        const s = samples[idx];
        const elapsedMs = Math.round(s.tSec * 1000);
        const unixMs = baseUnix + elapsedMs;
        const stepDist = prevPos ? Math.hypot(s.x - prevPos.x, s.y - prevPos.y) : 0;
        prevPos = s;
        const rho = corrDist > 0 ? Math.exp(-stepDist / corrDist) : 0;

        const candList = [];
        const gwState = {};
        for (const g of gwList) {
            g.shadow = rho * g.shadow + Math.sqrt(Math.max(0, 1 - rho * rho)) * shadowStd * gaussian(rng);
            const d2d = Math.hypot(s.x - g.x, s.y - g.y);
            const inRange = d2d <= g.R;
            const d3d = Math.hypot(d2d, s.z - g.z);
            const rawRssi = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist) + g.shadow + noiseStd * gaussian(rng);
            const rounded = roundStep > 0 ? Math.round(rawRssi / roundStep) * roundStep : rawRssi;
            g.l3Rssi = g.l3Rssi === null ? rounded : (1 - l3Alpha) * g.l3Rssi + l3Alpha * rounded;
            const rt = inRange ? estimateResidenceTime(s.x, s.y, s.vx, s.vy, g.x, g.y, g.R) : 0;
            const load = 0.15;
            const rtt = Number((8 + d3d * 0.25 + Math.abs(gaussian(rng)) * 2).toFixed(2));
            gwState[g.id] = { inRange, rssi: g.l3Rssi, rt, load, rtt };
            if (inRange) {
                candList.push({
                    id: g.id,
                    rssi: g.l3Rssi,
                    rt,
                    load,
                    criteria: [
                        clamp((g.l3Rssi + 90) / 50, 0, 1),
                        clamp(rt / 10, 0, 1),
                        clamp(1 - load, 0, 1)
                    ]
                });
            }
        }

        const topsisScores = run.method === 'topsis' ? scoreTopsis(candList) : {};
        const scoreOf = (c) => {
            if (run.method === 'rssi') return c.rssi;
            if (run.method === 'saw') return scoreSaw(c.rssi, c.rt, c.load);
            return topsisScores[c.id] ?? 0;
        };

        const servingCand = candList.find(c => c.id === serving) || null;
        let bestCand = null;
        let bestScore = -Infinity;
        for (const c of candList) {
            const sc = scoreOf(c);
            if (sc > bestScore) {
                bestScore = sc;
                bestCand = c;
            }
        }

        if (!servingCand) {
            rlfTicks++;
            if (bestCand) {
                const oldGw = serving;
                serving = bestCand.id;
                handoverId++;
                const ackDelay = 35 + Math.round(rng() * 25);
                outageRemainingMs = Math.max(outageRemainingMs, 50 + ackDelay);
                hoEvents.push({ elapsedMs, from: oldGw, to: serving, reason: 'immediate_failover', ackDelay });
                ackTimes.push({ elapsedMs, from: oldGw, to: serving });
                routeChain.push(serving);
                traceRows.push(`${unixMs},${elapsedMs},1,${handoverId},confirmed,${oldGw},${serving},immediate_failover,${ackDelay}`);
                centralLines.push(`[Central] Handover confirmed: SYSID=1 -> Gateway ${serving} (from ${oldGw}, immediate_failover, ack=${ackDelay}ms)`);
            } else {
                outageRemainingMs = Math.max(outageRemainingMs, dtMs);
            }
            candidateId = null;
            candidateSinceMs = null;
        } else if (bestCand && bestCand.id !== serving) {
            const rssiMargin = bestCand.rssi - servingCand.rssi;
            if (rssiMargin >= run.hysteresis) {
                if (candidateId !== bestCand.id) {
                    candidateId = bestCand.id;
                    candidateSinceMs = elapsedMs;
                }
                if (elapsedMs - candidateSinceMs >= run.tttMs) {
                    const oldGw = serving;
                    serving = bestCand.id;
                    handoverId++;
                    const ackDelay = 25 + Math.round(rng() * 20);
                    outageRemainingMs = Math.max(outageRemainingMs, 45 + ackDelay);
                    hoEvents.push({ elapsedMs, from: oldGw, to: serving, reason: 'metric_triggered', ackDelay });
                    ackTimes.push({ elapsedMs, from: oldGw, to: serving });
                    routeChain.push(serving);
                    traceRows.push(`${unixMs},${elapsedMs},1,${handoverId},confirmed,${oldGw},${serving},metric_triggered,${ackDelay}`);
                    centralLines.push(`[Central] Handover confirmed: SYSID=1 -> Gateway ${serving} (from ${oldGw}, rssi_margin=${rssiMargin.toFixed(2)}dB, ack=${ackDelay}ms)`);
                    candidateId = null;
                    candidateSinceMs = null;
                }
            } else {
                candidateId = null;
                candidateSinceMs = null;
            }
        } else {
            candidateId = null;
            candidateSinceMs = null;
        }

        // Telemetry accounting at 50 Hz (5 packets per 100 ms tick).
        for (let p = 0; p < 5; p++) {
            packetsIn++;
            const lost = outageRemainingMs > 0 || !gwState[serving]?.inRange;
            if (lost) {
                packetsLost++;
                currentGapMs += 20;
                if (currentGapMs > maxGapMs) maxGapMs = currentGapMs;
            } else {
                currentGapMs = 20;
            }
            if (outageRemainingMs > 0) outageRemainingMs = Math.max(0, outageRemainingMs - 20);
        }

        for (const g of gwList) {
            const st = gwState[g.id];
            proxyRows.push([
                unixMs, elapsedMs, 1, g.id, g.id === serving ? 1 : 0,
                'VALID', 15, s.x.toFixed(3), s.y.toFixed(3), s.z.toFixed(3),
                st.inRange ? 1 : 0, st.rssi.toFixed(2), st.rt.toFixed(2),
                20, 20, st.rtt.toFixed(2), '0.000', 'los'
            ].join(','));
        }
    }

    // Ping-pong count: A->B->A or B->A->B within <= 2000 ms.
    let pingPong = 0;
    for (let i = 1; i < ackTimes.length; i++) {
        const prev = ackTimes[i - 1];
        const curr = ackTimes[i];
        if (prev.from === curr.to && prev.to === curr.from && (curr.elapsedMs - prev.elapsedMs) <= 2000) {
            pingPong++;
        }
    }

    fs.mkdirSync(outDir, { recursive: true });
    fs.writeFileSync(path.join(outDir, `proxy_metrics_${run.runId}.csv`), proxyRows.join('\n') + '\n');
    fs.writeFileSync(path.join(outDir, `handover_trace_${run.runId}.csv`), traceRows.join('\n') + '\n');
    fs.writeFileSync(path.join(outDir, `central_${run.runId}.log`), centralLines.join('\n') + '\n');

    const plrPct = packetsIn > 0 ? Number(((packetsLost / packetsIn) * 100).toFixed(2)) : 0;
    return {
        ...run,
        packetsIn,
        packetsUnique: packetsIn - packetsLost,
        plrPct,
        rlfPct: rlfTicks > 0 ? 100 : 0,
        handovers: hoEvents.length,
        pingPong,
        maxGapMs,
        routeChain: routeChain.join(' → ')
    };
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

function parseCentralLogMetrics(logText) {
    const lines = logText.split(/\r?\n/);
    const acks = [];
    for (const line of lines) {
        const m = line.match(/\[Central\] Handover confirmed: SYSID=\d+ -> Gateway ([^\s]+)/);
        if (m) acks.push(m[1]);
    }
    return { handovers: acks.length, routeChain: ['A', ...acks].join(' → ') };
}

function parseTraceMetrics(traceText, maxElapsedMs = null) {
    const lines = traceText.trim().split(/\r?\n/).slice(1).filter(Boolean);
    const ackTimes = [];
    let currentGw = 'A';
    let baseSteadyUs = null;
    for (const line of lines) {
        const cols = line.split(',');
        if (cols.length >= 5 && (cols[0] === 'telemetry' || cols[0] === 'confirmed' || cols[0] === 'requested')) {
            const steadyUs = Number(cols[1]) || 0;
            if (baseSteadyUs === null) baseSteadyUs = steadyUs;
            const elapsedMs = (steadyUs - baseSteadyUs) / 1000.0;
            if (maxElapsedMs !== null && elapsedMs > maxElapsedMs) continue;
            if (cols[0] === 'confirmed') {
                const toGw = cols[3];
                ackTimes.push({ elapsedMs, from: currentGw, to: toGw });
                currentGw = toGw;
            }
        } else if (cols.length >= 7 && cols[4] === 'confirmed') {
            // Offline 9-column trace: unix_ms,elapsed_ms,sysid,handover_id,event,from_gw,to_gw,...
            const elapsedMs = Number(cols[1]) || 0;
            if (maxElapsedMs !== null && elapsedMs > maxElapsedMs) continue;
            ackTimes.push({ elapsedMs, from: cols[5], to: cols[6] });
        }
    }
    let pingPong = 0;
    for (let i = 1; i < ackTimes.length; i++) {
        const prev = ackTimes[i - 1];
        const curr = ackTimes[i];
        if (prev.from === curr.to && prev.to === curr.from && (curr.elapsedMs - prev.elapsedMs) <= 2000) {
            pingPong++;
        }
    }
    return {
        pingPong,
        acks: ackTimes,
        handovers: ackTimes.length,
        routeChain: ['A', ...ackTimes.map(a => a.to)].join(' → ')
    };
}

async function executeSitlRun(run, root, proxyCfg, outDir, options = {}, scenariosMap = SCENARIOS) {
    const scenario = scenariosMap[run.scenario];
    const baseCentral = JSON.parse(fs.readFileSync(path.join(root, 'config', 'central.json'), 'utf8'));
    const runWorkDir = path.join(outDir, '_tmp_' + run.runId);
    const runProxyMetricsDir = path.join(runWorkDir, 'proxy_metrics');
    fs.mkdirSync(runProxyMetricsDir, { recursive: true });

    const relToRoot = path.relative(runWorkDir, root).replace(/\\/g, '/');

    const runProxyCfg = JSON.parse(JSON.stringify(proxyCfg));
    runProxyCfg.coverage = runProxyCfg.coverage || {};
    runProxyCfg.coverage.zones_file = `${relToRoot}/config/zones.json`;
    runProxyCfg.rssi = runProxyCfg.rssi || {};
    runProxyCfg.rssi.random_seed = run.seed;
    runProxyCfg.logging = runProxyCfg.logging || {};
    runProxyCfg.logging.directory = `${relToRoot}/logs/proxy`;
    runProxyCfg.logging.metrics_directory = 'proxy_metrics';
    const proxyCfgPath = path.join(runWorkDir, 'proxy.json');
    fs.writeFileSync(proxyCfgPath, JSON.stringify(runProxyCfg, null, 2));

    const centralCfg = JSON.parse(JSON.stringify(baseCentral));
    centralCfg.handover.mode = run.method;
    centralCfg.handover.initial_gateway = 'A';
    if (run.method === 'rssi') {
        centralCfg.handover.automatic.rssi_hysteresis_db = run.hysteresis;
        centralCfg.handover.automatic.time_to_trigger_ms = run.tttMs;
        centralCfg.handover.automatic.minimum_hold_ms = 0;
    } else if (run.method === 'saw') {
        centralCfg.handover.saw.hysteresis_score = 0;
        centralCfg.handover.saw.rssi_hysteresis_db = run.hysteresis;
        centralCfg.handover.saw.time_to_trigger_ms = run.tttMs;
        centralCfg.handover.saw.minimum_hold_ms = 0;
    } else if (run.method === 'topsis') {
        centralCfg.handover.topsis.hysteresis_score = 0;
        centralCfg.handover.topsis.rssi_hysteresis_db = run.hysteresis;
        centralCfg.handover.topsis.time_to_trigger_ms = run.tttMs;
        centralCfg.handover.topsis.minimum_hold_ms = 0;
        centralCfg.handover.topsis.distance_metric = 'euclidean';
    }
    const traceOutPath = path.join(outDir, `handover_trace_${run.runId}.csv`);
    if (fs.existsSync(traceOutPath)) fs.unlinkSync(traceOutPath);
    centralCfg.logging.directory = `${relToRoot}/logs/central`;
    centralCfg.logging.metrics_directory = `${relToRoot}/out/central_metrics`;
    centralCfg.logging.handover_trace_file = `../handover_trace_${run.runId}.csv`;

    const centralCfgPath = path.join(runWorkDir, 'central.json');
    fs.writeFileSync(centralCfgPath, JSON.stringify(centralCfg, null, 2));

    const proxyLogPath = path.join(outDir, `proxy_${run.runId}.log`);
    if (fs.existsSync(proxyLogPath)) fs.unlinkSync(proxyLogPath);
    const proxyLogFd = fs.openSync(proxyLogPath, 'a');

    const centralLogPath = path.join(outDir, `central_${run.runId}.log`);
    if (fs.existsSync(centralLogPath)) fs.unlinkSync(centralLogPath);
    const logFd = fs.openSync(centralLogPath, 'a');
    let proxyProc = null;
    let centralProc = null;
    let missionEndOffsetMs = null;
    let flyStats = { packetsIn: 0, packetsUnique: 0, plrPct: 0, maxGapMs: 0 };

    const cleanupProcs = () => {
        if (centralProc && !centralProc.killed) try { centralProc.kill(); } catch (_) {}
        if (proxyProc && !proxyProc.killed) try { proxyProc.kill(); } catch (_) {}
        try { fs.closeSync(logFd); } catch (_) {}
        try { fs.closeSync(proxyLogFd); } catch (_) {}
    };

    try {
        proxyProc = spawn(path.join(root, 'bin', 'udp_proxy.exe'), ['--config', proxyCfgPath, '--gateway', 'A'], {
            cwd: root,
            stdio: ['ignore', proxyLogFd, proxyLogFd]
        });
        await sleep(1200);
        if (proxyProc.exitCode !== null) {
            const errLog = fs.existsSync(proxyLogPath) ? fs.readFileSync(proxyLogPath, 'utf8').trim() : '';
            throw new Error(`udp_proxy.exe thoát sớm (code=${proxyProc.exitCode}). Hãy đóng udp_proxy đang chạy ngoài trước khi đo: ${errLog}`);
        }

        const centralStartMs = Date.now();
        centralProc = spawn(path.join(root, 'bin', 'central.exe'), ['--config', centralCfgPath], {
            cwd: root,
            stdio: ['ignore', logFd, logFd]
        });
        await sleep(1500);
        if (centralProc.exitCode !== null) {
            const errLog = fs.existsSync(centralLogPath) ? fs.readFileSync(centralLogPath, 'utf8').trim() : '';
            throw new Error(`central.exe thoát sớm (code=${centralProc.exitCode}): ${errLog}`);
        }

        const totalDist = scenario.waypoints.reduce((acc, wp, i) => {
            if (i === 0) return 0;
            const prev = scenario.waypoints[i - 1];
            return acc + Math.hypot(wp[0] - prev[0], wp[1] - prev[1]);
        }, 0);
        const timeoutSec = Math.max(90, Math.round((totalDist / run.speed) * 3) + 30);

        flyStats = await new Promise((resolve, reject) => {
            const py = spawn('python', [
                path.join(root, 'scripts', 'fly_mission.py'),
                '--host', options.centralHost || '127.0.0.1',
                '--port', String(options.centralPort || centralCfg.clients?.listen_port || 5760),
                '--speed', String(run.speed),
                '--waypoints', JSON.stringify(scenario.waypoints),
                '--proxy-config', proxyCfgPath,
                '--timeout', String(timeoutSec)
            ], { cwd: root });
            let out = '';
            let err = '';
            py.stdout.on('data', d => {
                const text = d.toString('utf8');
                out += text;
                if (text.includes('EVENT:MISSION_END') && missionEndOffsetMs === null) {
                    missionEndOffsetMs = Date.now() - centralStartMs;
                }
            });
            py.stderr.on('data', d => { err += d.toString('utf8'); });
            const pollStop = setInterval(() => {
                if (options.isStopped && options.isStopped()) {
                    clearInterval(pollStop);
                    try { py.kill(); } catch (_) {}
                    reject(new Error('Người dùng đã dừng phép đo'));
                }
            }, 300);
            py.on('close', (code) => {
                clearInterval(pollStop);
                if (code !== 0) {
                    reject(new Error((err || out || `fly_mission.py exited with ${code}`).trim()));
                    return;
                }
                try {
                    const lastLine = out.trim().split(/\r?\n/).pop();
                    resolve(JSON.parse(lastLine));
                } catch (e) {
                    reject(new Error(`Không đọc được kết quả fly_mission.py: ${out}`));
                }
            });
        });
    } finally {
        cleanupProcs();
        await sleep(400);
    }

    const centralLogText = fs.existsSync(centralLogPath) ? fs.readFileSync(centralLogPath, 'utf8') : '';

    // Copy this run's isolated proxy_metrics CSV into docs/ketqua/handover/<K>/
    let rlfPct = 0;
    if (fs.existsSync(runProxyMetricsDir)) {
        const runProxyCsv = fs.readdirSync(runProxyMetricsDir).filter(f => f.startsWith('proxy_metrics') && f.endsWith('.csv')).sort().pop();
        if (runProxyCsv) {
            const destProxyCsv = path.join(outDir, `proxy_metrics_${run.runId}.csv`);
            fs.copyFileSync(path.join(runProxyMetricsDir, runProxyCsv), destProxyCsv);
            const csvLines = fs.readFileSync(destProxyCsv, 'utf8').trim().split(/\r?\n/);
            if (csvLines.length > 1) {
                const hdr = csvLines[0].split(',');
                const selIdx = hdr.indexOf('selected');
                const inIdx = hdr.indexOf('in_range');
                if (selIdx >= 0 && inIdx >= 0) {
                    for (let i = 1; i < csvLines.length; i++) {
                        const cols = csvLines[i].split(',');
                        if (cols[selIdx] === '1' && cols[inIdx] === '0') {
                            rlfPct = 100;
                            break;
                        }
                    }
                }
            }
        }
    }

    const logMetrics = parseCentralLogMetrics(centralLogText);
    const traceText = fs.existsSync(traceOutPath) ? fs.readFileSync(traceOutPath, 'utf8') : '';
    const traceMetrics = traceText ? parseTraceMetrics(traceText, missionEndOffsetMs) : null;

    return {
        ...run,
        packetsIn: flyStats.packetsIn,
        packetsUnique: flyStats.packetsUnique,
        plrPct: flyStats.plrPct,
        rlfPct,
        handovers: traceMetrics ? traceMetrics.handovers : logMetrics.handovers,
        pingPong: traceMetrics ? traceMetrics.pingPong : 0,
        maxGapMs: flyStats.maxGapMs,
        routeChain: traceMetrics ? traceMetrics.routeChain : logMetrics.routeChain
    };
}

function summarizeScenario(runs) {
    const groups = new Map();
    for (const r of runs) {
        const key = `${r.method}|${r.speed}|${r.filterOn ? 'ON' : 'OFF'}|H${r.hysteresis}|T${r.tttMs}`;
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(r);
    }
    const summary = [];
    for (const [key, list] of groups.entries()) {
        const avg = (fn) => Number((list.reduce((s, x) => s + (Number(fn(x)) || 0), 0) / list.length).toFixed(2));
        summary.push({
            key,
            scenario: list[0].scenario,
            method: list[0].method,
            speed: list[0].speed,
            filterOn: list[0].filterOn,
            hysteresis: list[0].hysteresis,
            tttMs: list[0].tttMs,
            count: list.length,
            avgHandovers: avg(x => x.handovers),
            avgPingPong: avg(x => x.pingPong),
            avgPlrPct: avg(x => x.plrPct),
            avgRlfPct: avg(x => x.rlfPct ?? 0),
            avgMaxGapMs: avg(x => x.maxGapMs)
        });
    }
    return summary;
}

function createRunner(root) {
    const handoverDir = path.join(root, 'docs', 'ketqua', 'handover');
    const zones = JSON.parse(fs.readFileSync(path.join(root, 'config', 'zones.json'), 'utf8'));
    const proxyCfg = JSON.parse(fs.readFileSync(path.join(root, 'config', 'proxy.json'), 'utf8'));
    const allScenarios = { ...SCENARIOS, ...loadExternalScenarios(root) };
    const scenarioKeys = Object.keys(allScenarios);
    for (const k of scenarioKeys) {
        allScenarios[k] = {
            ...allScenarios[k],
            totalRuns: buildRunList(k, allScenarios).length
        };
    }

    const emptyMap = () => Object.fromEntries(scenarioKeys.map(k => [k, []]));
    const state = {
        status: 'idle',
        mode: 'sitl',
        target: 'K1',
        total: 0,
        completed: 0,
        percent: 0,
        currentRun: null,
        results: emptyMap(),
        summaries: emptyMap(),
        error: null
    };
    let timer = null;
    let queue = [];

    function loadSaved() {
        for (const k of scenarioKeys) {
            const file = path.join(handoverDir, k, 'results.json');
            if (fs.existsSync(file)) {
                try {
                    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
                    state.results[k] = Array.isArray(parsed.runs) ? parsed.runs : [];
                    state.summaries[k] = summarizeScenario(state.results[k]);
                } catch (_) {
                    state.results[k] = [];
                    state.summaries[k] = [];
                }
            } else {
                state.results[k] = [];
                state.summaries[k] = [];
            }
        }
    }
    loadSaved();

    function saveScenario(k) {
        const dir = path.join(handoverDir, k);
        fs.mkdirSync(dir, { recursive: true });
        state.summaries[k] = summarizeScenario(state.results[k]);
        fs.writeFileSync(path.join(dir, 'results.json'), JSON.stringify({
            scenario: k,
            updatedAt: new Date().toISOString(),
            skipHandover: false,
            runs: state.results[k],
            summary: state.summaries[k]
        }, null, 2) + '\n');
    }

    async function step() {
        if (state.status !== 'running') return;
        if (!queue.length) {
            state.status = 'completed';
            state.currentRun = null;
            state.percent = 100;
            return;
        }
        const run = queue.shift();
        state.currentRun = `[${state.mode === 'sitl' ? 'TCP Client → Central' : 'Offline'}] ${run.scenario} · ${run.method.toUpperCase()} · ${run.speed} m/s · H=${run.hysteresis}dB / TTT=${run.tttMs}ms · seed ${run.seed}`;
        try {
            const outDir = path.join(handoverDir, run.scenario);
            const res = state.mode === 'sitl'
                ? await executeSitlRun(run, root, proxyCfg, outDir, {
                    isStopped: () => state.status !== 'running'
                }, allScenarios)
                : executeRun(run, zones, proxyCfg, outDir, allScenarios);
            if (state.status !== 'running') return;
            state.results[run.scenario].push(res);
            saveScenario(run.scenario);
            state.completed++;
            state.percent = state.total > 0 ? Math.round((state.completed / state.total) * 100) : 100;
            timer = setTimeout(step, 80);
        } catch (err) {
            if (state.status === 'running') {
                state.status = 'error';
                state.error = err.message;
            }
        }
    }

    function start(target = 'K1', mode = 'sitl') {
        if (state.status === 'running') return snapshot();
        const keys = target === 'ALL' ? ['K1', 'K2', 'K3'] : [target];
        for (const k of keys) {
            state.results[k] = [];
            state.summaries[k] = [];
        }
        queue = buildRunList(target, allScenarios);
        state.mode = mode === 'offline' ? 'offline' : 'sitl';
        state.target = target;
        state.total = queue.length;
        state.completed = 0;
        state.percent = 0;
        state.error = null;
        state.status = 'running';
        state.currentRun = 'Đang khởi tạo...';
        timer = setTimeout(step, 40);
        return snapshot();
    }

    function stop() {
        if (timer) {
            clearTimeout(timer);
            timer = null;
        }
        if (state.status === 'running') {
            state.status = 'stopped';
            state.currentRun = null;
        }
        return snapshot();
    }

    function clear(target = 'ALL') {
        stop();
        const keys = target === 'ALL' ? scenarioKeys : [target];
        for (const k of keys) {
            const dir = path.join(handoverDir, k);
            if (fs.existsSync(dir)) {
                for (const file of fs.readdirSync(dir)) {
                    if (file !== 'README.md') {
                        fs.rmSync(path.join(dir, file), { recursive: true, force: true });
                    }
                }
            }
            state.results[k] = [];
            state.summaries[k] = [];
        }
        state.completed = 0;
        state.total = 0;
        state.percent = 0;
        state.status = 'idle';
        state.currentRun = null;
        return snapshot();
    }

    function snapshot() {
        return {
            status: state.status,
            mode: state.mode,
            target: state.target,
            total: state.total,
            completed: state.completed,
            percent: state.percent,
            currentRun: state.currentRun,
            error: state.error,
            scenarios: allScenarios,
            results: state.results,
            summaries: state.summaries
        };
    }

    return { start, stop, clear, loadSaved, snapshot };
}

module.exports = { createRunner, SCENARIOS };
