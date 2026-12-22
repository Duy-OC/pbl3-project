'use strict';

const fs = require('node:fs');
const path = require('node:path');

const RECORDING_DEFS = {
    K1_2ms: {
        key: 'K1_2ms',
        scenario: 'K1',
        speed: 2,
        title: 'K1 · 2 m/s (Xuyên vùng giao A → B)',
        waypoints: [[5, 0, 10], [55, 0, 10]]
    },
    K1_5ms: {
        key: 'K1_5ms',
        scenario: 'K1',
        speed: 5,
        title: 'K1 · 5 m/s (Xuyên vùng giao A → B)',
        waypoints: [[5, 0, 10], [55, 0, 10]]
    },
    K1_10ms: {
        key: 'K1_10ms',
        scenario: 'K1',
        speed: 10,
        title: 'K1 · 10 m/s (Xuyên vùng giao A → B)',
        waypoints: [[5, 0, 10], [55, 0, 10]]
    },
    K2_2ms: {
        key: 'K2_2ms',
        scenario: 'K2',
        speed: 2,
        title: 'K2 · 2 m/s (Dao động quanh x = 30, biên độ ±5 m)',
        waypoints: [[25, 0, 10], [35, 0, 10], [25, 0, 10], [35, 0, 10], [25, 0, 10], [35, 0, 10]]
    },
    K3_2ms: {
        key: 'K3_2ms',
        scenario: 'K3',
        speed: 2,
        optional: true,
        title: 'K3 · 2 m/s (Lướt giao 3 trạm A → C → B · y = -15 m · 3D NLoS)',
        waypoints: [[5, -15, 10], [55, -15, 10]]
    },
    K3_5ms: {
        key: 'K3_5ms',
        scenario: 'K3',
        speed: 5,
        optional: true,
        title: 'K3 · 5 m/s (Lướt giao 3 trạm A → C → B · y = -15 m · 3D NLoS)',
        waypoints: [[5, -15, 10], [55, -15, 10]]
    },
    K3_10ms: {
        key: 'K3_10ms',
        scenario: 'K3',
        speed: 10,
        optional: true,
        title: 'K3 · 10 m/s (Lướt giao 3 trạm A → C → B · y = -15 m · 3D NLoS)',
        waypoints: [[5, -15, 10], [55, -15, 10]]
    }
};

const CORE_RECORDING_KEYS = ['K1_2ms', 'K1_5ms', 'K1_10ms', 'K2_2ms'];
const METHODS = ['rssi', 'saw', 'topsis'];
// Part 2 Heatmap grid matching ke-hoach-khao-sat-ARTS-SAW.md Section 2.3 (7 x 6 = 42 combinations)
const H_SWEEP_SAW = [0, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12];
const TTT_SWEEP_VALS = [0, 100, 200, 300, 400, 600];
const RT_NORM_SEC = 10.0; // Matches C++ src/central/saw_handover.h, topsis_handover.h, src/proxy/residence_time.h
const RT_TTT_REF_SEC = 6.0; // Reference RT for Adaptive TTT formula
const DEFAULT_SEEDS = 200;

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

function loadBuildingsFromSdf(root) {
    const sdfPath = path.join(root, 'simulation', 'worlds', 'map_PBL3.sdf');
    if (!fs.existsSync(sdfPath)) return [];
    const text = fs.readFileSync(sdfPath, 'utf8');
    const out = [];
    const modelRe = /<model\s+name="(building_[^"]+)"[^>]*>([\s\S]*?)<\/model>/g;
    let m;
    while ((m = modelRe.exec(text)) !== null) {
        const name = m[1];
        const body = m[2];
        const linkIdx = body.indexOf('<link');
        const head = linkIdx >= 0 ? body.slice(0, linkIdx) : body;
        const pMatch = head.match(/<pose>([^<]+)<\/pose>/);
        const collMatch = body.match(/<collision[^>]*>([\s\S]*?)<\/collision>/);
        if (!pMatch || !collMatch) continue;
        const [px, py, pz] = pMatch[1].trim().split(/\s+/).map(Number);
        const lpMatch = collMatch[1].match(/<pose>([^<]+)<\/pose>/);
        const [lx, ly, lz] = lpMatch ? lpMatch[1].trim().split(/\s+/).map(Number) : [0, 0, 0];
        const sMatch = collMatch[1].match(/<size>([^<]+)<\/size>/);
        if (!sMatch) continue;
        const [sx, sy, sz] = sMatch[1].trim().split(/\s+/).map(Number);
        const cx = px + lx;
        const cy = py + ly;
        const cz = (pz || 0) + (lz || 0);
        out.push({
            name,
            minX: Number((cx - sx / 2).toFixed(2)),
            maxX: Number((cx + sx / 2).toFixed(2)),
            minY: Number((cy - sy / 2).toFixed(2)),
            maxY: Number((cy + sy / 2).toFixed(2)),
            minZ: Number((cz - sz / 2).toFixed(2)),
            maxZ: Number((cz + sz / 2).toFixed(2)),
            height: Number(sz.toFixed(1))
        });
    }
    return out;
}

function segmentIntersectsBox3D(ax, ay, az, bx, by, bz, box) {
    const dx = bx - ax;
    const dy = by - ay;
    const dz = bz - az;
    let tmin = 0.0;
    let tmax = 1.0;
    const axes = [
        [ax, dx, box.minX, box.maxX],
        [ay, dy, box.minY, box.maxY],
        [az, dz, box.minZ ?? 0, box.maxZ ?? box.height]
    ];
    for (const [o, d, lo, hi] of axes) {
        if (Math.abs(d) < 1e-9) {
            if (o < lo || o > hi) return false;
        } else {
            let t1 = (lo - o) / d;
            let t2 = (hi - o) / d;
            if (t1 > t2) [t1, t2] = [t2, t1];
            tmin = Math.max(tmin, t1);
            tmax = Math.min(tmax, t2);
            if (tmin > tmax) return false;
        }
    }
    return tmax >= 0.0 && tmin <= 1.0;
}

function isLinkObstructed3D(ux, uy, uz, gx, gy, gz, buildings) {
    if (!buildings || !buildings.length) return false;
    for (const b of buildings) {
        if (segmentIntersectsBox3D(ux, uy, uz, gx, gy, gz, b)) return true;
    }
    return false;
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

function buildSyntheticWaypointsSamples(waypoints, speed, dtMs = 100) {
    const dtSec = dtMs / 1000.0;
    const out = [];
    let elapsedMs = 0;
    for (let i = 0; i < waypoints.length - 1; i++) {
        const a = waypoints[i];
        const b = waypoints[i + 1];
        const dx = b[0] - a[0];
        const dy = b[1] - a[1];
        const dz = b[2] - a[2];
        const dist = Math.hypot(dx, dy);
        const steps = Math.max(1, Math.round((dist / Math.max(0.5, speed)) / dtSec));
        const vx = dist > 1e-6 ? (dx / dist) * speed : 0;
        const vy = dist > 1e-6 ? (dy / dist) * speed : 0;
        for (let k = 0; k < steps; k++) {
            const f = k / steps;
            out.push({
                elapsedMs,
                tSec: elapsedMs / 1000.0,
                x: a[0] + dx * f,
                y: a[1] + dy * f,
                z: a[2] + dz * f,
                vx,
                vy,
                rtt: {},
                loss: {}
            });
            elapsedMs += dtMs;
        }
    }
    const last = waypoints[waypoints.length - 1];
    out.push({
        elapsedMs,
        tSec: elapsedMs / 1000.0,
        x: last[0],
        y: last[1],
        z: last[2],
        vx: 0,
        vy: 0,
        rtt: {},
        loss: {}
    });
    return out;
}

function parseRecordingCsv(csvPath, keyHint = '') {
    const text = fs.readFileSync(csvPath, 'utf8').trim();
    const lines = text.split(/\r?\n/);
    if (lines.length < 2) throw new Error(`File CSV rỗng: ${csvPath}`);
    const hdr = lines[0].split(',').map(s => s.trim());
    const idx = (name) => hdr.indexOf(name);
    const iElapsed = idx('elapsed_ms');
    const iGw = idx('gateway_id');
    const iPosStatus = idx('position_status');
    const iX = idx('world_x_m');
    const iY = idx('world_y_m');
    const iZ = idx('world_z_m');
    const iRtt = idx('rtt_mean_ms');
    const iLoss = idx('probe_loss_ratio');

    const byTime = new Map();
    for (let i = 1; i < lines.length; i++) {
        const cols = lines[i].split(',');
        if (cols.length < hdr.length) continue;
        if (iPosStatus >= 0 && cols[iPosStatus] !== 'VALID') continue;
        const t = Number(cols[iElapsed]);
        const x = Number(cols[iX]);
        const y = Number(cols[iY]);
        const z = Number(cols[iZ]);
        if (!Number.isFinite(t) || !Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) continue;
        const gw = iGw >= 0 ? cols[iGw].replace(/^"|"$/g, '').trim() : 'A';
        if (!byTime.has(t)) {
            byTime.set(t, { elapsedMs: t, x, y, z, rtt: {}, loss: {} });
        }
        const row = byTime.get(t);
        if (iRtt >= 0 && Number.isFinite(Number(cols[iRtt]))) row.rtt[gw] = Number(cols[iRtt]);
        if (iLoss >= 0 && Number.isFinite(Number(cols[iLoss]))) row.loss[gw] = Number(cols[iLoss]);
    }

    let samples = Array.from(byTime.values()).sort((a, b) => a.elapsedMs - b.elapsedMs);
    if (samples.length < 2) throw new Error(`Không đủ mẫu VALID trong CSV: ${csvPath}`);

    const hint = keyHint || path.basename(csvPath);
    if (hint.startsWith('K1')) {
        const startIdx = samples.findIndex(s => s.x >= 4.0 && s.z >= 7.5);
        let peakIdx = startIdx >= 0 ? startIdx : 0;
        for (let i = peakIdx; i < samples.length; i++) {
            if (samples[i].z > 15.0) break;
            if (samples[i].x >= samples[peakIdx].x) peakIdx = i;
        }
        if (startIdx >= 0 && peakIdx > startIdx) samples = samples.slice(startIdx, peakIdx + 1);
    } else if (hint.startsWith('K2')) {
        const startIdx = samples.findIndex(s => s.x >= 24.5 && s.z >= 7.5);
        let endIdx = startIdx >= 0 ? startIdx : samples.length - 1;
        if (startIdx >= 0) {
            for (let i = startIdx; i < samples.length; i++) {
                if (samples[i].z > 15.0 || samples[i].z < 5.0 || samples[i].x < 22.0) break;
                endIdx = i;
            }
            if (endIdx > startIdx) samples = samples.slice(startIdx, endIdx + 1);
        }
    } else if (hint.startsWith('K3')) {
        const startIdx = samples.findIndex(s => s.x >= 4.0 && s.y <= -9.5 && s.z >= 7.5);
        let peakIdx = startIdx >= 0 ? startIdx : 0;
        for (let i = peakIdx; i < samples.length; i++) {
            if (samples[i].z > 15.0) break;
            if (samples[i].x >= samples[peakIdx].x) peakIdx = i;
        }
        if (startIdx >= 0 && peakIdx > startIdx) samples = samples.slice(startIdx, peakIdx + 1);
    }

    const dtMs = 100;
    const dtSec = dtMs / 1000.0;
    const cumDist = [0];
    for (let i = 1; i < samples.length; i++) {
        cumDist.push(cumDist[i - 1] + Math.hypot(samples[i].x - samples[i - 1].x, samples[i].y - samples[i - 1].y));
    }
    const totalDist = cumDist[cumDist.length - 1];
    const speedMatch = hint.match(/_(\d+)ms/);
    const targetSpeed = speedMatch ? Number(speedMatch[1]) : 0;

    const resampled = [];
    if ((hint.startsWith('K1') || hint.startsWith('K3')) && targetSpeed > 0 && totalDist > 1.0) {
        const totalDurSec = totalDist / targetSpeed;
        const nSteps = Math.max(10, Math.round(totalDurSec / dtSec));
        let ptr = 0;
        for (let k = 0; k <= nSteps; k++) {
            const targetD = (k / nSteps) * totalDist;
            while (ptr < cumDist.length - 2 && cumDist[ptr + 1] < targetD) ptr++;
            const segLen = Math.max(1e-6, cumDist[ptr + 1] - cumDist[ptr]);
            const alpha = clamp((targetD - cumDist[ptr]) / segLen, 0, 1);
            const a = samples[ptr];
            const b = samples[ptr + 1];
            const ds = Math.hypot(b.x - a.x, b.y - a.y) || 1;
            resampled.push({
                elapsedMs: k * dtMs,
                tSec: k * dtSec,
                x: a.x + (b.x - a.x) * alpha,
                y: a.y + (b.y - a.y) * alpha,
                z: a.z + (b.z - a.z) * alpha,
                vx: ((b.x - a.x) / ds) * targetSpeed,
                vy: ((b.y - a.y) / ds) * targetSpeed,
                rtt: a.rtt,
                loss: a.loss
            });
        }
    } else {
        const t0 = samples[0].elapsedMs;
        const totalDurMs = Math.max(1000, samples[samples.length - 1].elapsedMs - t0);
        const nSteps = Math.max(10, Math.round(totalDurMs / dtMs));
        let ptr = 0;
        for (let k = 0; k <= nSteps; k++) {
            const tTarget = t0 + k * dtMs;
            while (ptr < samples.length - 2 && samples[ptr + 1].elapsedMs < tTarget) ptr++;
            const a = samples[ptr];
            const b = samples[ptr + 1];
            const span = Math.max(1, b.elapsedMs - a.elapsedMs);
            const alpha = clamp((tTarget - a.elapsedMs) / span, 0, 1);
            resampled.push({
                elapsedMs: k * dtMs,
                tSec: k * dtSec,
                x: a.x + (b.x - a.x) * alpha,
                y: a.y + (b.y - a.y) * alpha,
                z: a.z + (b.z - a.z) * alpha,
                vx: (b.x - a.x) / (span / 1000.0),
                vy: (b.y - a.y) / (span / 1000.0),
                rtt: a.rtt,
                loss: a.loss
            });
        }
    }
    return resampled;
}

/**
 * Evaluate geometric Residence Time prediction accuracy against future trace exit time (Part 4A).
 */
function evaluateRtAccuracy(samples, zones) {
    const errs = [];
    const scatter = [];
    let nCensored = 0;
    for (const g of zones.gateways) {
        const gx = g.antenna_position_m.x;
        const gy = g.antenna_position_m.y;
        const R = g.coverage_radius_m;
        for (let i = 0; i < samples.length; i++) {
            const s = samples[i];
            const d2d = Math.hypot(s.x - gx, s.y - gy);
            if (d2d > R) continue;
            // Find actual exit time in trace
            let exitIdx = -1;
            for (let j = i + 1; j < samples.length; j++) {
                if (Math.hypot(samples[j].x - gx, samples[j].y - gy) > R) {
                    exitIdx = j;
                    break;
                }
            }
            if (exitIdx < 0) {
                nCensored++;
                continue;
            }
            const rtTrue = (samples[exitIdx].elapsedMs - s.elapsedMs) / 1000.0;
            const rtPred = estimateResidenceTime(s.x, s.y, s.vx, s.vy, gx, gy, R);
            const err = rtPred - rtTrue;
            errs.push(err);
            if (scatter.length < 180 && i % 2 === 0) {
                scatter.push({
                    gw: g.id,
                    rtTrue: Number(rtTrue.toFixed(2)),
                    rtPred: Number(rtPred.toFixed(2))
                });
            }
        }
    }
    if (!errs.length) {
        return { mae: 0, rmse: 0, bias: 0, nSamples: 0, nCensored, scatter: [] };
    }
    const n = errs.length;
    const mae = errs.reduce((s, e) => s + Math.abs(e), 0) / n;
    const rmse = Math.sqrt(errs.reduce((s, e) => s + e * e, 0) / n);
    const bias = errs.reduce((s, e) => s + e, 0) / n;
    return {
        mae: Number(mae.toFixed(3)),
        rmse: Number(rmse.toFixed(3)),
        bias: Number(bias.toFixed(3)),
        nSamples: n,
        nCensored,
        scatter
    };
}

function scoreSaw(rssi, rt, load, { useRtInScore = true, rtNormSec = RT_NORM_SEC, rtWeight = 1 / 3 } = {}) {
    const rRssi = clamp((rssi + 90) / 50, 0, 1);
    const rLoad = clamp(1 - load, 0, 1);
    if (!useRtInScore) {
        return 0.5 * rRssi + 0.5 * rLoad;
    }
    const rRt = clamp(rt / rtNormSec, 0, 1);
    const wRest = (1 - rtWeight) / 2;
    return wRest * rRssi + rtWeight * rRt + wRest * rLoad;
}

function scoreTopsis(candidates, weights) {
    if (!candidates.length) return {};
    if (candidates.length === 1) return { [candidates[0].id]: 1 };
    const dims = candidates[0].criteria.length;
    const w = weights || new Array(dims).fill(1 / dims);
    const cols = [];
    for (let j = 0; j < dims; j++) {
        const norm = Math.sqrt(candidates.reduce((s, c) => s + c.criteria[j] * c.criteria[j], 0)) || 1;
        cols.push(candidates.map(c => (c.criteria[j] / norm) * w[j]));
    }
    const pis = cols.map(col => Math.max(...col));
    const nis = cols.map(col => Math.min(...col));
    const out = {};
    for (let i = 0; i < candidates.length; i++) {
        let sPlus = 0;
        let sMinus = 0;
        for (let j = 0; j < dims; j++) {
            sPlus += Math.pow(pis[j] - cols[j][i], 2);
            sMinus += Math.pow(cols[j][i] - nis[j], 2);
        }
        sPlus = Math.sqrt(sPlus);
        sMinus = Math.sqrt(sMinus);
        out[candidates[i].id] = (sPlus + sMinus) > 0 ? sMinus / (sPlus + sMinus) : 1.0;
    }
    return out;
}

function simulateRun({
    samples,
    zones,
    proxyCfg,
    method,
    hysteresisScore = 0, // For RSSI: dB; for SAW/TOPSIS: score margin [0..1]
    tttMs = 0,
    seed = 1,
    collectTrace = false,
    useRtInScore = true,
    rtWeight = 1 / 3,
    rtNormSec = RT_NORM_SEC,
    rtRefSec = RT_TTT_REF_SEC,
    tttMode = 'fixed', // 'fixed' | 'speed' | 'rt'
    skipHandover = false,
    loadAwareSkip = false,
    loadDiscountAlpha = 0.5,
    tSkipSec = 6.0,
    minAltRtSec = 6.0,
    safeStaySec = 0.8,
    syntheticLoad = null,
    buildings = null,
    useDynamicNlos = false,
    outageCheck = null // optional fn(sample, gwId) => boolean (true = gw forced unavailable, e.g., K5)
}) {
    const rssiCfg = proxyCfg.rssi || {};
    const n = rssiCfg.path_loss_exponent ?? 2.0;
    const refRssi = rssiCfg.reference_rssi_dbm ?? -40.0;
    const refDist = rssiCfg.reference_distance_m ?? 1.0;
    const shadowStd = rssiCfg.shadowing_stddev_db ?? 3.0;
    const corrDist = rssiCfg.shadowing_correlation_distance_m ?? 5.0;
    const noiseStd = rssiCfg.measurement_noise_stddev_db ?? 1.5;
    const roundStep = rssiCfg.rounding_step_db ?? 1.0;
    const l3Alpha = rssiCfg.l3_filter_a ?? 0.5;
    const nlosLossDb = rssiCfg.dynamic_nlos?.nlos_loss_db ?? 15.0;

    const gwList = zones.gateways.map(g => ({
        id: g.id,
        x: g.antenna_position_m.x,
        y: g.antenna_position_m.y,
        z: g.antenna_position_m.z,
        R: g.coverage_radius_m,
        shadow: 0,
        l3Rssi: null
    }));

    // Separate channel noise RNG from ACK delay RNG so handover decisions never alter channel realizations
    const channelRng = mulberry32(seed * 7919 + 17);
    const ackRng = mulberry32(seed * 104729 + 31);
    let prevPos = null;
    let serving = 'A';
    let servingSinceMs = 0;
    let candidateId = null;
    let candidateSinceMs = null;
    let firstHoX = null;
    let firstHoDelayMs = null;
    let firstTriggerMs = null;
    const ackTimes = [];
    const routeChain = ['A'];
    const trace = collectTrace ? [] : null;

    let outageRemainingMs = 0;
    let rlfOccurred = false;
    let totalOutageMs = 0;
    let outageEvents = 0;
    let inOutageState = false;
    let overloadTicks = 0;
    let visitedC = false;
    let shortStayHo = 0;
    let skipCount = 0;
    let beneficialSkipCount = 0;
    let unsafeSkipCount = 0;
    let pendingSkipAtMs = null;

    const totalDurMs = Math.max(100, samples[samples.length - 1].elapsedMs - samples[0].elapsedMs);
    const baseMs = samples[0].elapsedMs;

    for (let idx = 0; idx < samples.length; idx++) {
        const s = samples[idx];
        const elapsedMs = s.elapsedMs - baseMs;
        const dtMs = idx > 0 ? Math.max(20, Math.min(500, s.elapsedMs - samples[idx - 1].elapsedMs)) : 100;
        const stepDist = prevPos ? Math.hypot(s.x - prevPos.x, s.y - prevPos.y) : 0;
        prevPos = s;
        const rho = corrDist > 0 ? Math.exp(-stepDist / corrDist) : 0;

        const candList = [];
        const gwState = {};
        for (const g of gwList) {
            g.shadow = rho * g.shadow + Math.sqrt(Math.max(0, 1 - rho * rho)) * shadowStd * gaussian(channelRng);
            const measNoise = noiseStd * gaussian(channelRng);
            const d2d = Math.hypot(s.x - g.x, s.y - g.y);
            const forcedDown = outageCheck ? outageCheck(s, g.id) : false;
            const inRange = (d2d <= g.R) && !forcedDown;
            const d3d = Math.hypot(d2d, s.z - g.z);
            const nlosPenalty = (useDynamicNlos && buildings && isLinkObstructed3D(s.x, s.y, s.z, g.x, g.y, g.z, buildings))
                ? nlosLossDb
                : 0;
            const rawRssi = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist) - nlosPenalty + g.shadow + measNoise;
            const rounded = roundStep > 0 ? Math.round(rawRssi / roundStep) * roundStep : rawRssi;
            g.l3Rssi = g.l3Rssi === null ? rounded : (1 - l3Alpha) * g.l3Rssi + l3Alpha * rounded;
            const rt = inRange ? estimateResidenceTime(s.x, s.y, s.vx, s.vy, g.x, g.y, g.R) : 0;
            // Zero asymmetric load bias: default load is 0.0 (matches C++ proxy/gateway)
            const load = (syntheticLoad && typeof syntheticLoad[g.id] === 'number')
                ? clamp(syntheticLoad[g.id], 0.0, 0.99)
                : 0.0;

            gwState[g.id] = { inRange, rssi: g.l3Rssi, rt, load };
            if (inRange) {
                const rRssi = clamp((g.l3Rssi + 90) / 50, 0, 1);
                const rLoad = clamp(1 - load, 0, 1);
                const criteria = useRtInScore
                    ? [rRssi, clamp(rt / rtNormSec, 0, 1), rLoad]
                    : [rRssi, rLoad];
                candList.push({ id: g.id, rssi: g.l3Rssi, rt, load, criteria });
            }
        }

        const topsisWeights = useRtInScore ? [(1 - rtWeight) / 2, rtWeight, (1 - rtWeight) / 2] : [0.5, 0.5];
        const topsisScores = method === 'topsis' ? scoreTopsis(candList, topsisWeights) : {};
        const scoreOf = (c) => {
            if (method === 'rssi') return c.rssi;
            if (method === 'saw') return scoreSaw(c.rssi, c.rt, c.load, { useRtInScore, rtNormSec, rtWeight });
            return topsisScores[c.id] ?? 0;
        };

        const servingCand = candList.find(c => c.id === serving) || null;
        let evalList = candList;
        let skipHeld = false;
        let skippedNow = false;

        if (skipHandover && candList.length) {
            let rawBest = null;
            let rawBestScore = -Infinity;
            for (const c of candList) {
                const sc = scoreOf(c);
                if (sc > rawBestScore) {
                    rawBestScore = sc;
                    rawBest = c;
                }
            }
            if (rawBest && rawBest.id !== serving) {
                const alpha = loadAwareSkip ? loadDiscountAlpha : 0.0;
                const rtEffCand = rawBest.rt * Math.max(0, 1 - alpha * rawBest.load);
                let bestAlt = null;
                let bestAltScore = -Infinity;
                for (const c of candList) {
                    if (c.id === serving || c.id === rawBest.id) continue;
                    if (c.rt < minAltRtSec || (loadAwareSkip && c.load > 0.85)) continue;
                    const sc = scoreOf(c);
                    if (sc > bestAltScore) {
                        bestAltScore = sc;
                        bestAlt = c;
                    }
                }
                const shortDwell = (rtEffCand < tSkipSec) || (bestAlt && rtEffCand < 0.6 * bestAlt.rt);
                if (shortDwell) {
                    if (bestAlt) {
                        evalList = candList.filter(c => c.id !== rawBest.id);
                        skippedNow = true;
                    } else if (servingCand && servingCand.rt >= safeStaySec) {
                        skipHeld = true;
                        candidateId = null;
                        candidateSinceMs = null;
                        skippedNow = true;
                    }
                    // Safety Guard: if neither bestAlt exists nor servingCand.rt >= safeStaySec,
                    // DO NOT skip rawBest (allows connecting to C in K5).
                }
            }
        }

        if (skippedNow && pendingSkipAtMs === null) {
            skipCount++;
            pendingSkipAtMs = elapsedMs;
        }

        let bestCand = null;
        let bestScore = -Infinity;
        if (!skipHeld) {
            for (const c of evalList) {
                const sc = scoreOf(c);
                if (sc > bestScore) {
                    bestScore = sc;
                    bestCand = c;
                }
            }
        }

        if (s.x >= 30 && firstTriggerMs === null) {
            firstTriggerMs = elapsedMs;
        }

        // Compute effective TTT
        const speedMag = Math.hypot(s.vx || 0, s.vy || 0);
        let effectiveTttMs = tttMs;
        if (tttMode === 'speed') {
            const baseTtt = tttMs > 0 ? tttMs : 300;
            effectiveTttMs = Math.round(clamp(baseTtt * (5.0 / Math.max(speedMag, 0.5)), 100, 640));
        } else if (tttMode === 'rt' && servingCand && Number.isFinite(servingCand.rt)) {
            const baseTtt = tttMs > 0 ? tttMs : 300;
            effectiveTttMs = Math.round(clamp(baseTtt * (servingCand.rt / rtRefSec), 100, 640));
        }

        let switchedThisTick = false;
        if (!servingCand) {
            rlfOccurred = true;
            totalOutageMs += dtMs;
            if (!inOutageState) {
                outageEvents++;
                inOutageState = true;
            }
            if (pendingSkipAtMs !== null && elapsedMs - pendingSkipAtMs <= 3000) {
                unsafeSkipCount++;
                pendingSkipAtMs = null;
            }
            if (bestCand) {
                const oldGw = serving;
                if (ackTimes.length > 0 && (elapsedMs - servingSinceMs) < 6000) shortStayHo++;
                serving = bestCand.id;
                servingSinceMs = elapsedMs;
                if (serving === 'C') visitedC = true;
                routeChain.push(serving);
                const ackDelay = 35 + Math.round(ackRng() * 25);
                outageRemainingMs = Math.max(outageRemainingMs, 50 + ackDelay);
                ackTimes.push({ elapsedMs, from: oldGw, to: serving });
                if (firstHoX === null) {
                    firstHoX = s.x;
                    firstHoDelayMs = firstTriggerMs !== null ? Math.max(ackDelay, elapsedMs - firstTriggerMs + ackDelay) : ackDelay;
                }
                switchedThisTick = true;
                inOutageState = false;
            } else {
                outageRemainingMs = Math.max(outageRemainingMs, dtMs);
            }
            candidateId = null;
            candidateSinceMs = null;
        } else {
            inOutageState = false;
            if (bestCand && bestCand.id !== serving) {
                const servingScore = scoreOf(servingCand);
                const marginOk = method === 'rssi'
                    ? (bestCand.rssi - servingCand.rssi) >= hysteresisScore
                    : (bestScore - servingScore) >= hysteresisScore;
                if (marginOk) {
                    if (candidateId !== bestCand.id) {
                        candidateId = bestCand.id;
                        candidateSinceMs = elapsedMs;
                    }
                    if (elapsedMs - candidateSinceMs >= effectiveTttMs) {
                        const oldGw = serving;
                        if (ackTimes.length > 0 && (elapsedMs - servingSinceMs) < 6000) shortStayHo++;
                        serving = bestCand.id;
                        servingSinceMs = elapsedMs;
                        if (serving === 'C') visitedC = true;
                        routeChain.push(serving);
                        const ackDelay = 25 + Math.round(ackRng() * 20);
                        outageRemainingMs = Math.max(outageRemainingMs, 45 + ackDelay);
                        ackTimes.push({ elapsedMs, from: oldGw, to: serving });
                        if (pendingSkipAtMs !== null) {
                            beneficialSkipCount++;
                            pendingSkipAtMs = null;
                        }
                        if (firstHoX === null) {
                            firstHoX = s.x;
                            firstHoDelayMs = (elapsedMs - candidateSinceMs) + ackDelay;
                        }
                        switchedThisTick = true;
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
        }

        if (gwState[serving]?.inRange && gwState[serving].load >= 0.7) {
            overloadTicks++;
        }

        if (outageRemainingMs > 0) outageRemainingMs = Math.max(0, outageRemainingMs - dtMs);

        if (trace) {
            const scoresByGw = {};
            for (const c of candList) {
                scoresByGw[c.id] = Number(scoreOf(c).toFixed(4));
            }
            trace.push({
                tSec: Number((elapsedMs / 1000).toFixed(2)),
                x: Number(s.x.toFixed(2)),
                rssiA: Number((gwState.A?.rssi ?? -95).toFixed(2)),
                rssiB: Number((gwState.B?.rssi ?? -95).toFixed(2)),
                rssiC: Number((gwState.C?.rssi ?? -95).toFixed(2)),
                scores: scoresByGw,
                rtCurr: Number((servingCand?.rt ?? 0).toFixed(2)),
                effectiveTttMs,
                serving: gwState[serving]?.inRange ? serving : 'Disconnected',
                switched: switchedThisTick
            });
        }
    }

    if (pendingSkipAtMs !== null && !rlfOccurred) {
        beneficialSkipCount++;
    }

    let pingPong = 0;
    for (let i = 1; i < ackTimes.length; i++) {
        const prev = ackTimes[i - 1];
        const curr = ackTimes[i];
        if (prev.from === curr.to && prev.to === curr.from && (curr.elapsedMs - prev.elapsedMs) <= 2000) {
            pingPong++;
        }
    }

    const durMin = Math.max(1 / 60, totalDurMs / 60000.0);
    const overloadPct = samples.length > 0 ? (overloadTicks / samples.length) * 100.0 : 0;

    return {
        seed,
        rlfBinary: rlfOccurred ? 1 : 0,
        rlfPct: rlfOccurred ? 100 : 0,
        outageDurationMs: totalOutageMs,
        outageEvents,
        hoDelayMs: firstHoDelayMs,
        hoX: firstHoX,
        handovers: ackTimes.length,
        shortStayHo,
        skipCount,
        beneficialSkipPct: skipCount > 0 ? (beneficialSkipCount / skipCount) * 100.0 : null,
        unsafeSkipPct: skipCount > 0 ? (unsafeSkipCount / skipCount) * 100.0 : 0,
        pingPong,
        pingPongPerMin: pingPong / durMin,
        overloadPct,
        skippedCPct: visitedC ? 0 : 100,
        routeChain: routeChain.join(' → '),
        trace
    };
}

function statsOf(arr) {
    const valid = arr.filter(v => v !== null && Number.isFinite(v));
    if (!valid.length) {
        return {
            mean: null, std: null, ci95: null, min: null, q1: null,
            median: null, p95: null, q3: null, max: null,
            validCount: 0, totalCount: arr.length
        };
    }
    const n = valid.length;
    const mean = valid.reduce((s, x) => s + x, 0) / n;
    const variance = n > 1 ? valid.reduce((s, x) => s + (x - mean) * (x - mean), 0) / (n - 1) : 0;
    const std = Math.sqrt(variance);
    const ci95 = 1.96 * Math.sqrt(variance / n);
    const sorted = [...valid].sort((a, b) => a - b);
    const q = (p) => sorted[Math.min(n - 1, Math.max(0, Math.floor(p * (n - 1))))];
    return {
        mean: Number(mean.toFixed(2)),
        std: Number(std.toFixed(2)),
        ci95: Number(ci95.toFixed(2)),
        min: Number(sorted[0].toFixed(2)),
        q1: Number(q(0.25).toFixed(2)),
        median: Number(q(0.5).toFixed(2)),
        p95: Number(q(0.95).toFixed(2)),
        q3: Number(q(0.75).toFixed(2)),
        max: Number(sorted[n - 1].toFixed(2)),
        validCount: n,
        totalCount: arr.length
    };
}

function normalCdf(z) {
    const t = 1 / (1 + 0.2316419 * Math.abs(z));
    const d = 0.3989423 * Math.exp((-z * z) / 2);
    const p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))));
    return z > 0 ? 1 - p : p;
}

function mcnemarTest(binA, binB) {
    let b = 0; // A=1, B=0
    let c = 0; // A=0, B=1
    const n = Math.min(binA.length, binB.length);
    for (let i = 0; i < n; i++) {
        if (binA[i] === 1 && binB[i] === 0) b++;
        else if (binA[i] === 0 && binB[i] === 1) c++;
    }
    if (b + c === 0) return { b, c, pValue: 1.0, significant: false };
    if (b + c < 25) {
        // Exact two-sided binomial p-value
        const k = Math.min(b, c);
        const m = b + c;
        let p = 0;
        const logFact = (x) => {
            let s = 0;
            for (let i = 2; i <= x; i++) s += Math.log(i);
            return s;
        };
        for (let i = 0; i <= k; i++) {
            p += Math.exp(logFact(m) - logFact(i) - logFact(m - i) - m * Math.log(2));
        }
        const pVal = Math.min(1, 2 * p);
        return { b, c, pValue: Number(pVal.toExponential(3)), significant: pVal < 0.05 };
    }
    const chi2 = Math.pow(Math.abs(b - c) - 1, 2) / (b + c);
    const pVal = 2 * (1 - normalCdf(Math.sqrt(chi2)));
    return { b, c, pValue: Number(pVal.toExponential(3)), significant: pVal < 0.05 };
}

function wilcoxonSignedRankTest(arrA, arrB) {
    const diffs = [];
    const n = Math.min(arrA.length, arrB.length);
    for (let i = 0; i < n; i++) {
        const a = arrA[i];
        const b = arrB[i];
        if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
        const d = a - b;
        if (Math.abs(d) > 1e-9) diffs.push({ abs: Math.abs(d), sign: d > 0 ? 1 : -1 });
    }
    const m = diffs.length;
    if (m < 5) return { n: m, z: 0, pValue: 1.0, significant: false };
    diffs.sort((x, y) => x.abs - y.abs);
    let wPlus = 0;
    let wMinus = 0;
    let tieSum = 0;
    let i = 0;
    while (i < m) {
        let j = i;
        while (j + 1 < m && Math.abs(diffs[j + 1].abs - diffs[i].abs) < 1e-9) j++;
        const rank = (i + 1 + j + 1) / 2;
        const tCount = j - i + 1;
        if (tCount > 1) tieSum += tCount * tCount * tCount - tCount;
        for (let k = i; k <= j; k++) {
            if (diffs[k].sign > 0) wPlus += rank;
            else wMinus += rank;
        }
        i = j + 1;
    }
    const w = Math.min(wPlus, wMinus);
    const meanW = (m * (m + 1)) / 4;
    const varW = (m * (m + 1) * (2 * m + 1) - tieSum / 2) / 24;
    const z = varW > 0 ? (w - meanW) / Math.sqrt(varW) : 0;
    const pVal = Math.min(1, 2 * (1 - normalCdf(Math.abs(z))));
    return { n: m, z: Number(z.toFixed(3)), pValue: Number(pVal.toExponential(3)), significant: pVal < 0.05 };
}

function buildCdf(values, steps = 25) {
    const valid = values.filter(v => v !== null && Number.isFinite(v)).sort((a, b) => a - b);
    if (!valid.length) return [];
    const maxV = valid[valid.length - 1];
    const minV = valid[0];
    const span = Math.max(10, maxV - minV);
    const pts = [];
    for (let i = 0; i <= steps; i++) {
        const x = minV + (span * i) / steps;
        const count = valid.filter(v => v <= x).length;
        pts.push({ x: Number(x.toFixed(1)), cdf: Number((count / valid.length).toFixed(3)) });
    }
    return pts;
}

/**
 * Empirically test Rank Reversal when removing a 3rd candidate from {A, B, C} on a 3-gateway overlap trace.
 */
function evaluateRankReversal({
    samples,
    zones,
    proxyCfg,
    seeds = 50,
    seedStart = 1,
    rtWeight = 1 / 3,
    rtNormSec = RT_NORM_SEC,
    syntheticLoad = null,
    buildings = null,
    useDynamicNlos = false
}) {
    const rssiCfg = proxyCfg.rssi || {};
    const n = rssiCfg.path_loss_exponent ?? 2.0;
    const refRssi = rssiCfg.reference_rssi_dbm ?? -40.0;
    const refDist = rssiCfg.reference_distance_m ?? 1.0;
    const shadowStd = rssiCfg.shadowing_stddev_db ?? 3.0;
    const corrDist = rssiCfg.shadowing_correlation_distance_m ?? 5.0;
    const noiseStd = rssiCfg.measurement_noise_stddev_db ?? 1.5;
    const roundStep = rssiCfg.rounding_step_db ?? 1.0;
    const l3Alpha = rssiCfg.l3_filter_a ?? 0.5;
    const nlosLossDb = rssiCfg.dynamic_nlos?.nlos_loss_db ?? 15.0;
    const weights = [(1 - rtWeight) / 2, rtWeight, (1 - rtWeight) / 2];

    let totalTripleTicks = 0;
    let sawReversals = 0;
    let topsisReversals = 0;
    const examples = [];

    for (let i = 0; i < seeds; i++) {
        const seed = seedStart + i;
        const channelRng = mulberry32(seed * 7919 + 17);
        const gwList = zones.gateways.map(g => ({
            id: g.id, x: g.antenna_position_m.x, y: g.antenna_position_m.y, z: g.antenna_position_m.z,
            R: g.coverage_radius_m, shadow: 0, l3Rssi: null
        }));
        let prevPos = null;
        for (const s of samples) {
            const stepDist = prevPos ? Math.hypot(s.x - prevPos.x, s.y - prevPos.y) : 0;
            prevPos = s;
            const rho = corrDist > 0 ? Math.exp(-stepDist / corrDist) : 0;
            const cands = [];
            for (const g of gwList) {
                g.shadow = rho * g.shadow + Math.sqrt(Math.max(0, 1 - rho * rho)) * shadowStd * gaussian(channelRng);
                const measNoise = noiseStd * gaussian(channelRng);
                const d2d = Math.hypot(s.x - g.x, s.y - g.y);
                const inRange = d2d <= g.R;
                const d3d = Math.hypot(d2d, s.z - g.z);
                const nlosPenalty = (useDynamicNlos && buildings && isLinkObstructed3D(s.x, s.y, s.z, g.x, g.y, g.z, buildings)) ? nlosLossDb : 0;
                const rawRssi = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist) - nlosPenalty + g.shadow + measNoise;
                const rounded = roundStep > 0 ? Math.round(rawRssi / roundStep) * roundStep : rawRssi;
                g.l3Rssi = g.l3Rssi === null ? rounded : (1 - l3Alpha) * g.l3Rssi + l3Alpha * rounded;
                if (inRange) {
                    const rt = estimateResidenceTime(s.x, s.y, s.vx, s.vy, g.x, g.y, g.R);
                    const load = (syntheticLoad && typeof syntheticLoad[g.id] === 'number') ? clamp(syntheticLoad[g.id], 0, 0.99) : 0;
                    const criteria = [clamp((g.l3Rssi + 90) / 50, 0, 1), clamp(rt / rtNormSec, 0, 1), clamp(1 - load, 0, 1)];
                    cands.push({ id: g.id, rssi: g.l3Rssi, rt, load, criteria });
                }
            }
            if (cands.length === 3) {
                totalTripleTicks++;
                const sawFull = {};
                for (const c of cands) sawFull[c.id] = scoreSaw(c.rssi, c.rt, c.load, { useRtInScore: true, rtNormSec, rtWeight });
                const topFull = scoreTopsis(cands, weights);

                const pairs = [[0, 1, 2], [0, 2, 1], [1, 2, 0]];
                let sawRevHere = false;
                let topRevHere = false;
                for (const [aIdx, bIdx, remIdx] of pairs) {
                    const a = cands[aIdx];
                    const b = cands[bIdx];
                    const sub = [a, b];
                    const topSub = scoreTopsis(sub, weights);
                    const diffFullSaw = sawFull[a.id] - sawFull[b.id];
                    const diffSubSaw = scoreSaw(a.rssi, a.rt, a.load, { useRtInScore: true, rtNormSec, rtWeight }) -
                                       scoreSaw(b.rssi, b.rt, b.load, { useRtInScore: true, rtNormSec, rtWeight });
                    if (diffFullSaw * diffSubSaw < -1e-9) sawRevHere = true;

                    const diffFullTop = topFull[a.id] - topFull[b.id];
                    const diffSubTop = topSub[a.id] - topSub[b.id];
                    if (diffFullTop * diffSubTop < -1e-9) {
                        topRevHere = true;
                        if (examples.length < 5) {
                            examples.push({
                                seed, x: Number(s.x.toFixed(1)), removed: cands[remIdx].id,
                                pair: `${a.id} vs ${b.id}`,
                                fullScores: { [a.id]: Number(topFull[a.id].toFixed(3)), [b.id]: Number(topFull[b.id].toFixed(3)) },
                                subScores: { [a.id]: Number(topSub[a.id].toFixed(3)), [b.id]: Number(topSub[b.id].toFixed(3)) }
                            });
                        }
                    }
                }
                if (sawRevHere) sawReversals++;
                if (topRevHere) topsisReversals++;
            }
        }
    }
    return {
        seeds,
        seedStart,
        totalTripleTicks,
        sawReversals,
        sawReversalPct: totalTripleTicks > 0 ? Number(((sawReversals / totalTripleTicks) * 100).toFixed(2)) : 0,
        topsisReversals,
        topsisReversalPct: totalTripleTicks > 0 ? Number(((topsisReversals / totalTripleTicks) * 100).toFixed(2)) : 0,
        examples
    };
}

function runBatch({
    samples,
    zones,
    proxyCfg,
    method,
    hysteresisScore = 0,
    tttMs = 0,
    seeds = DEFAULT_SEEDS,
    seedStart = 1,
    includeDetails = false,
    includePerSeed = false,
    useRtInScore = true,
    rtWeight = 1 / 3,
    rtNormSec = RT_NORM_SEC,
    rtRefSec = RT_TTT_REF_SEC,
    tttMode = 'fixed',
    skipHandover = false,
    loadAwareSkip = false,
    loadDiscountAlpha = 0.5,
    tSkipSec = 6.0,
    minAltRtSec = 6.0,
    safeStaySec = 0.8,
    syntheticLoad = null,
    buildings = null,
    useDynamicNlos = false,
    outageCheck = null
}) {
    const runs = [];
    let sampleTrace = null;
    let sampleRouteChain = null;
    for (let i = 0; i < seeds; i++) {
        const s = seedStart + i;
        const res = simulateRun({
            samples,
            zones,
            proxyCfg,
            method,
            hysteresisScore,
            tttMs,
            seed: s,
            collectTrace: includeDetails && i === 0,
            useRtInScore,
            rtWeight,
            rtNormSec,
            rtRefSec,
            tttMode,
            skipHandover,
            loadAwareSkip,
            loadDiscountAlpha,
            tSkipSec,
            minAltRtSec,
            safeStaySec,
            syntheticLoad,
            buildings,
            useDynamicNlos,
            outageCheck
        });
        if (i === 0) {
            if (res.trace) sampleTrace = res.trace;
            sampleRouteChain = res.routeChain;
        }
        runs.push(res);
    }

    const summary = {
        method,
        hysteresisScore,
        tttMs,
        tttMode,
        useRtInScore,
        skipHandover: Boolean(skipHandover),
        loadAwareSkip: Boolean(loadAwareSkip),
        seeds,
        seedStart,
        seedEnd: seedStart + seeds - 1,
        rlfPct: statsOf(runs.map(r => r.rlfPct)),
        outageDurationMs: statsOf(runs.map(r => r.outageDurationMs)),
        outageEvents: statsOf(runs.map(r => r.outageEvents)),
        hoDelayMs: statsOf(runs.map(r => r.hoDelayMs)),
        hoX: statsOf(runs.map(r => r.hoX)),
        handovers: statsOf(runs.map(r => r.handovers)),
        shortStayHo: statsOf(runs.map(r => r.shortStayHo)),
        skipCount: statsOf(runs.map(r => r.skipCount)),
        beneficialSkipPct: statsOf(runs.map(r => r.beneficialSkipPct)),
        unsafeSkipPct: statsOf(runs.map(r => r.unsafeSkipPct)),
        pingPongPerMin: statsOf(runs.map(r => r.pingPongPerMin)),
        overloadPct: statsOf(runs.map(r => r.overloadPct)),
        skippedCPct: statsOf(runs.map(r => r.skippedCPct)),
        sampleRouteChain,
        _raw: includeDetails ? {
            rlfBinary: runs.map(r => r.rlfBinary),
            hoDelayMs: runs.map(r => r.hoDelayMs),
            handovers: runs.map(r => r.handovers),
            pingPongPerMin: runs.map(r => r.pingPongPerMin),
            overloadPct: runs.map(r => r.overloadPct)
        } : undefined
    };

    if (includePerSeed) {
        summary.perSeed = runs.map(r => ({
            seed: r.seed,
            rlfBinary: r.rlfBinary,
            outageDurationMs: r.outageDurationMs,
            outageEvents: r.outageEvents,
            hoDelayMs: r.hoDelayMs,
            handovers: r.handovers,
            shortStayHo: r.shortStayHo,
            pingPongPerMin: Number(r.pingPongPerMin.toFixed(3)),
            overloadPct: Number(r.overloadPct.toFixed(2)),
            skippedCPct: r.skippedCPct,
            unsafeSkipPct: Number(r.unsafeSkipPct.toFixed(2))
        }));
    }

    if (includeDetails) {
        summary.sampleTrace = sampleTrace;
        summary.delayCdf = buildCdf(runs.map(r => r.hoDelayMs));
    }
    return summary;
}

module.exports = {
    RECORDING_DEFS,
    CORE_RECORDING_KEYS,
    METHODS,
    H_SWEEP_SAW,
    TTT_SWEEP_VALS,
    RT_NORM_SEC,
    RT_TTT_REF_SEC,
    DEFAULT_SEEDS,
    loadBuildingsFromSdf,
    buildSyntheticWaypointsSamples,
    parseRecordingCsv,
    evaluateRtAccuracy,
    evaluateRankReversal,
    mcnemarTest,
    wilcoxonSignedRankTest,
    simulateRun,
    runBatch
};
