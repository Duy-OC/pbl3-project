'use strict';

const fs = require('node:fs');
const path = require('node:path');

const RECORDING_DEFS = {
    K1_2ms: {
        key: 'K1_2ms',
        scenario: 'K1',
        speed: 2,
        title: 'K1 · 2 m/s (Xuyên vùng giao A → B)',
        waypoints: [[5, 10, 10], [55, -8, 10]]
    },
    K1_5ms: {
        key: 'K1_5ms',
        scenario: 'K1',
        speed: 5,
        title: 'K1 · 5 m/s (Xuyên vùng giao A → B)',
        waypoints: [[5, 10, 10], [55, -8, 10]]
    },
    K1_10ms: {
        key: 'K1_10ms',
        scenario: 'K1',
        speed: 10,
        title: 'K1 · 10 m/s (Xuyên vùng giao A → B)',
        waypoints: [[5, 10, 10], [55, -8, 10]]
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
const H_SWEEP_VALS = [0, 1, 2, 3, 4, 5, 6];
const TTT_SWEEP_VALS = [0, 100, 200, 300, 400, 500];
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
    if (speed2 <= 1e-6) return 10;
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
    const iVx = idx('world_vx_m_s');
    const iVy = idx('world_vy_m_s');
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
        const vxCol = iVx >= 0 ? Number(cols[iVx]) : NaN;
        const vyCol = iVy >= 0 ? Number(cols[iVy]) : NaN;
        const gw = iGw >= 0 ? cols[iGw].replace(/^"|"$/g, '').trim() : 'A';
        if (!byTime.has(t)) {
            byTime.set(t, {
                elapsedMs: t, x, y, z,
                vx: Number.isFinite(vxCol) ? vxCol : null,
                vy: Number.isFinite(vyCol) ? vyCol : null,
                rtt: {}, loss: {}
            });
        }
        const row = byTime.get(t);
        if (iRtt >= 0 && Number.isFinite(Number(cols[iRtt]))) row.rtt[gw] = Number(cols[iRtt]);
        if (iLoss >= 0 && Number.isFinite(Number(cols[iLoss]))) row.loss[gw] = Number(cols[iLoss]);
    }

    let samples = Array.from(byTime.values()).sort((a, b) => a.elapsedMs - b.elapsedMs);
    if (samples.length < 2) throw new Error(`Không đủ mẫu VALID trong CSV: ${csvPath}`);

    // Trim takeoff and RTL if the CSV includes the full PX4 boot-to-land flight.
    const hint = keyHint || path.basename(csvPath);
    if (hint.startsWith('K1')) {
        const startIdx = samples.findIndex(s => s.x >= 4.0 && s.z >= 7.5);
        let peakIdx = startIdx >= 0 ? startIdx : 0;
        for (let i = peakIdx; i < samples.length; i++) {
            if (samples[i].z > 15.0) break;
            if (samples[i].x >= samples[peakIdx].x) peakIdx = i;
        }
        if (startIdx >= 0 && peakIdx > startIdx) {
            samples = samples.slice(startIdx, peakIdx + 1);
        }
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
        if (startIdx >= 0 && peakIdx > startIdx) {
            samples = samples.slice(startIdx, peakIdx + 1);
        }
    }

    // Resample trajectory to 100 ms (10 Hz, matching proxy probe.interval_ms)
    const dtMs = 100;
    const dtSec = dtMs / 1000.0;
    const cumDist = [0];
    for (let i = 1; i < samples.length; i++) {
        const d = Math.hypot(samples[i].x - samples[i - 1].x, samples[i].y - samples[i - 1].y);
        cumDist.push(cumDist[i - 1] + d);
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
            const frac = k / nSteps;
            const targetD = frac * totalDist;
            while (ptr < cumDist.length - 2 && cumDist[ptr + 1] < targetD) ptr++;
            const segLen = Math.max(1e-6, cumDist[ptr + 1] - cumDist[ptr]);
            const alpha = clamp((targetD - cumDist[ptr]) / segLen, 0, 1);
            const a = samples[ptr];
            const b = samples[ptr + 1];
            const x = a.x + (b.x - a.x) * alpha;
            const y = a.y + (b.y - a.y) * alpha;
            const z = a.z + (b.z - a.z) * alpha;
            const ds = Math.hypot(b.x - a.x, b.y - a.y) || 1;
            resampled.push({
                elapsedMs: k * dtMs,
                tSec: k * dtSec,
                x, y, z,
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
            const x = a.x + (b.x - a.x) * alpha;
            const y = a.y + (b.y - a.y) * alpha;
            const z = a.z + (b.z - a.z) * alpha;
            const hasVel = (a.vx !== null && b.vx !== null && a.vy !== null && b.vy !== null);
            const vx = hasVel ? (a.vx + (b.vx - a.vx) * alpha) : ((b.x - a.x) / (span / 1000.0));
            const vy = hasVel ? (a.vy + (b.vy - a.vy) * alpha) : ((b.y - a.y) / (span / 1000.0));
            resampled.push({
                elapsedMs: k * dtMs,
                tSec: k * dtSec,
                x, y, z,
                vx,
                vy,
                rtt: a.rtt,
                loss: a.loss
            });
        }
    }
    return resampled;
}

function createRadioRlfMonitor({
    qOutDbm = -75.0,
    qInDbm = -73.0,
    n310 = 3,
    n311 = 1
} = {}) {
    const reqOut = Math.max(1, Math.floor(n310));
    const reqIn = Math.max(1, Math.floor(n311));
    let initialized = false;
    let linkUp = true;
    let outCount = 0;
    let inCount = 0;
    return {
        update(l3RssiDbm) {
            if (!initialized) {
                initialized = true;
                linkUp = l3RssiDbm >= qOutDbm;
                outCount = 0;
                inCount = 0;
                return linkUp;
            }
            if (linkUp) {
                if (l3RssiDbm < qOutDbm) {
                    if (++outCount >= reqOut) {
                        linkUp = false;
                        outCount = 0;
                        inCount = 0;
                    }
                } else {
                    outCount = 0;
                }
            } else {
                if (l3RssiDbm >= qInDbm) {
                    if (++inCount >= reqIn) {
                        linkUp = true;
                        inCount = 0;
                        outCount = 0;
                    }
                } else {
                    inCount = 0;
                }
            }
            return linkUp;
        },
        isInitialized: () => initialized,
        isLinkUp: () => linkUp,
        getOutCount: () => outCount,
        getInCount: () => inCount
    };
}

// Exact 3-criteria SAW matching src/central/saw_handover.h: equal weights (1/3, 1/3, 1/3)
const MCDM_WEIGHTS = [1 / 3, 1 / 3, 1 / 3];

function scoreSaw(rssi, rt, load) {
    const r1 = clamp((rssi + 90) / 50, 0, 1);
    const r2 = clamp(rt / 10, 0, 1);
    const r3 = clamp(1 - load, 0, 1);
    return MCDM_WEIGHTS[0] * r1 + MCDM_WEIGHTS[1] * r2 + MCDM_WEIGHTS[2] * r3;
}

// Exact 3-criteria TOPSIS Euclidean matching src/central/topsis_handover.h: same weights (1/3, 1/3, 1/3)
function scoreTopsis(candidates) {
    if (!candidates.length) return {};
    if (candidates.length === 1) return { [candidates[0].id]: 1 };
    const w = MCDM_WEIGHTS;
    const dims = candidates[0].criteria.length;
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
    hysteresisDb = 0,
    hNative = null,
    tttMs = 0,
    seed = 1,
    collectTrace = false,
    skipHandover = false,
    adaptiveTtt = false,
    syntheticLoad = null,
    buildings = null,
    useDynamicNlos = false,
    // Step (a): signal-only RLF matching src/proxy/radio_rlf.h
    rlfMode = 'signal',
    qOutDbm = -75.0,
    qInDbm = -73.0,
    n310 = 3,
    n311 = 1,
    // Step (b): positioning/velocity noise & nominal radius mismatch for RT estimator
    posNoiseStd = 0.0,
    velNoiseStd = 0.0,
    estRadiusM = null,
    // Step (c): extra algorithm / stress-test controls
    skipLoadWeight = 0.5,
    tSkipSec = 6.0,
    tosSec = 6.0,
    outageCheck = null,
    initialGateway = 'A',
    allowedGateways = null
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

    const allowedSet = Array.isArray(allowedGateways) && allowedGateways.length
        ? new Set(allowedGateways)
        : null;
    const gwList = zones.gateways
        .filter(g => !allowedSet || allowedSet.has(g.id))
        .map(g => ({
            id: g.id,
            x: g.antenna_position_m.x,
            y: g.antenna_position_m.y,
            z: g.antenna_position_m.z,
            R: g.coverage_radius_m,
            shadow: 0,
            l3Rssi: null,
            prevL3: null,
            rlfMon: createRadioRlfMonitor({ qOutDbm, qInDbm, n310, n311 })
        }));

    // Separate independent RNG streams (strict Common Random Numbers across algorithms)
    const channelRng = mulberry32(seed * 7919 + 17);
    const ackRng = mulberry32(seed * 104729 + 31);
    const posRng = mulberry32(seed * 3571 + 97);

    let prevPos = null;
    let serving = gwList.some(g => g.id === initialGateway) ? initialGateway : gwList[0].id;
    let candidateId = null;
    let candidateSinceMs = null;
    let firstHoX = null;
    let firstHoDelayMs = null;
    let firstHoCompleteMs = null;
    let firstTriggerMs = null;
    let gtCrossMs = null;
    let minRlfMarginAtHoDb = null;
    let firstRlfMarginAtHoDb = null;
    const ackTimes = [];
    const routeChain = [serving];
    const trace = collectTrace ? [] : null;

    let packetsIn = 0;
    let packetsLost = 0;
    let maxGapMs = 20;
    let currentGapMs = 20;
    let gapsOver500ms = 0;
    let inLongGap = false;
    let outageRemainingMs = 0;
    let outageTicks = 0;
    let rlfOccurred = false;
    let rlfTickCount = 0;
    let servingRssiSum = 0;
    let servingRssiCount = 0;
    let overloadTicks = 0;
    let visitedC = false;
    let skipCount = 0;
    let pendingSkipAtMs = null;
    let unsafeSkipOccurred = false;

    const totalDurMs = Math.max(100, samples[samples.length - 1].elapsedMs - samples[0].elapsedMs);
    const baseMs = samples[0].elapsedMs;

    for (let idx = 0; idx < samples.length; idx++) {
        const s = samples[idx];
        const elapsedMs = s.elapsedMs - baseMs;
        const dtMs = idx > 0 ? Math.max(20, Math.min(500, s.elapsedMs - samples[idx - 1].elapsedMs)) : 100;
        const dtSec = dtMs / 1000.0;
        const stepDist = prevPos ? Math.hypot(s.x - prevPos.x, s.y - prevPos.y) : 0;
        prevPos = s;
        const rho = corrDist > 0 ? Math.exp(-stepDist / corrDist) : 0;

        // Positioning & velocity observation used ONLY by RT estimator (Step b)
        const estX = posNoiseStd > 0 ? s.x + posNoiseStd * gaussian(posRng) : s.x;
        const estY = posNoiseStd > 0 ? s.y + posNoiseStd * gaussian(posRng) : s.y;
        const estVx = velNoiseStd > 0 ? (s.vx || 0) + velNoiseStd * gaussian(posRng) : (s.vx || 0);
        const estVy = velNoiseStd > 0 ? (s.vy || 0) + velNoiseStd * gaussian(posRng) : (s.vy || 0);

        const candList = [];
        const gwState = {};
        const meanRssiByGw = {};
        for (const g of gwList) {
            g.shadow = rho * g.shadow + Math.sqrt(Math.max(0, 1 - rho * rho)) * shadowStd * gaussian(channelRng);
            const measNoise = noiseStd * gaussian(channelRng);
            const d2d = Math.hypot(s.x - g.x, s.y - g.y);
            const d3d = Math.hypot(d2d, s.z - g.z);
            const nlosPenalty = (useDynamicNlos && buildings && isLinkObstructed3D(s.x, s.y, s.z, g.x, g.y, g.z, buildings))
                ? nlosLossDb
                : 0;
            const meanRssi = refRssi - 10 * n * Math.log10(Math.max(refDist, d3d) / refDist) - nlosPenalty;
            meanRssiByGw[g.id] = meanRssi;
            const rawRssi = meanRssi + g.shadow + measNoise;
            const rounded = roundStep > 0 ? Math.round(rawRssi / roundStep) * roundStep : rawRssi;
            g.prevL3 = g.l3Rssi;
            g.l3Rssi = g.l3Rssi === null ? rounded : (1 - l3Alpha) * g.l3Rssi + l3Alpha * rounded;
            const slope = g.prevL3 !== null ? (g.l3Rssi - g.prevL3) / dtSec : 0;

            const signalLinkUp = g.rlfMon.update(g.l3Rssi);
            const forcedDown = typeof outageCheck === 'function' ? Boolean(outageCheck(s, g.id, elapsedMs)) : false;
            const inRange = !forcedDown && (rlfMode === 'geometric' ? (d2d <= g.R) : signalLinkUp);

            const rtRadius = estRadiusM !== null ? estRadiusM : g.R;
            const rt = estimateResidenceTime(estX, estY, estVx, estVy, g.x, g.y, rtRadius);
            const rtt = s.rtt[g.id] ?? (8 + d3d * 0.25);

            let rawLoad = 0.0;
            if (typeof syntheticLoad === 'function') {
                const val = syntheticLoad(g.id, elapsedMs, s);
                rawLoad = Number.isFinite(val) ? val : 0.0;
            } else if (syntheticLoad && typeof syntheticLoad[g.id] === 'number') {
                rawLoad = syntheticLoad[g.id];
            }
            const load = clamp(rawLoad, 0.0, 0.99);

            gwState[g.id] = { inRange, rssi: g.l3Rssi, meanRssi, rt, load, slope, rtt };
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

        // Ground-truth RSSI crossover detection (noiseless channel)
        if (gtCrossMs === null && meanRssiByGw[initialGateway] !== undefined) {
            const initMean = meanRssiByGw[initialGateway];
            for (const g of gwList) {
                if (g.id !== initialGateway && meanRssiByGw[g.id] > initMean + 1e-9) {
                    gtCrossMs = elapsedMs;
                    break;
                }
            }
        }

        const isRssiLike = (method === 'rssi' || method === 'rssi_3gpp_speed' || method === 'rssi_rt');
        const topsisScores = method === 'topsis' ? scoreTopsis(candList) : {};
        const scoreOf = (c) => {
            if (isRssiLike) return c.rssi;
            if (method === 'saw') return scoreSaw(c.rssi, c.rt, c.load);
            return topsisScores[c.id] ?? 0;
        };
        const hThreshold = (hNative !== null && Number.isFinite(hNative))
            ? hNative
            : (isRssiLike ? hysteresisDb : (method === 'saw' ? hysteresisDb * 0.02 : hysteresisDb * 0.10));

        const servingCand = candList.find(c => c.id === serving) || null;
        let evalList = candList;
        let skipHeld = false;
        let skippedNow = false;

        if (pendingSkipAtMs !== null && elapsedMs - pendingSkipAtMs > 3000) {
            pendingSkipAtMs = null;
        }

        if (method === 'no_handover') {
            evalList = servingCand ? [servingCand] : [];
        } else if (method === 'rssi_rt' && candList.length) {
            // Non-MCDM Time-of-Stay + RSSI baseline (uses same RT info as ARTS-SAW)
            const longStay = candList.filter(c => c.id === serving || c.rt >= tosSec);
            if (longStay.some(c => c.id !== serving)) {
                evalList = longStay;
            } else if (servingCand && servingCand.rt >= 0.8) {
                evalList = [servingCand];
            }
        } else if (skipHandover && candList.length) {
            // Load- & Residence-Time-Aware Skip Handover (mirrors src/central/hysteresis_filter.h)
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
                const rawDelta = servingCand
                    ? (isRssiLike ? (rawBest.rssi - servingCand.rssi) : (rawBestScore - scoreOf(servingCand)))
                    : Infinity;
                const wouldTrigger = !servingCand || (hThreshold > 0 ? (rawDelta >= hThreshold) : (rawDelta > 1e-12));
                const rtEffCand = rawBest.rt * Math.max(0, 1 - skipLoadWeight * rawBest.load);
                let bestAlt = null;
                let bestAltScore = -Infinity;
                for (const c of candList) {
                    if (c.id === serving || c.id === rawBest.id) continue;
                    if (c.rt < tSkipSec || c.load > 0.85) continue;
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
                        if (wouldTrigger) skippedNow = true;
                    } else if (servingCand && servingCand.rt >= 0.8) {
                        skipHeld = true;
                        candidateId = null;
                        candidateSinceMs = null;
                        if (wouldTrigger) skippedNow = true;
                    }
                }
            }
        }

        if (skippedNow) {
            if (pendingSkipAtMs === null) skipCount++;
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

        let switchedThisTick = false;
        if (!servingCand) {
            rlfOccurred = true;
            rlfTickCount++;
            if (pendingSkipAtMs !== null && elapsedMs - pendingSkipAtMs <= 3000) {
                unsafeSkipOccurred = true;
                pendingSkipAtMs = null;
            }
            if (method !== 'no_handover' && bestCand) {
                const oldGw = serving;
                const marginDb = (gwState[oldGw]?.rssi ?? -120) - qOutDbm;
                if (firstRlfMarginAtHoDb === null) firstRlfMarginAtHoDb = marginDb;
                minRlfMarginAtHoDb = minRlfMarginAtHoDb === null ? marginDb : Math.min(minRlfMarginAtHoDb, marginDb);
                serving = bestCand.id;
                if (serving === 'C') visitedC = true;
                routeChain.push(serving);
                const ackDelay = 35 + Math.round(ackRng() * 25);
                outageRemainingMs = Math.max(outageRemainingMs, 50 + ackDelay);
                ackTimes.push({ elapsedMs, from: oldGw, to: serving });
                if (firstHoX === null) {
                    firstHoX = s.x;
                    firstHoDelayMs = firstTriggerMs !== null ? Math.max(ackDelay, elapsedMs - firstTriggerMs + ackDelay) : ackDelay;
                    firstHoCompleteMs = elapsedMs + ackDelay;
                }
                switchedThisTick = true;
            } else {
                outageRemainingMs = Math.max(outageRemainingMs, dtMs);
            }
            candidateId = null;
            candidateSinceMs = null;
        } else if (method !== 'no_handover' && bestCand && bestCand.id !== serving) {
            const servingScore = scoreOf(servingCand);
            const delta = isRssiLike
                ? (bestCand.rssi - servingCand.rssi)
                : (bestScore - servingScore);
            const marginOk = hThreshold > 0 ? (delta >= hThreshold) : (delta > 1e-12);
            if (marginOk) {
                if (candidateId !== bestCand.id) {
                    candidateId = bestCand.id;
                    candidateSinceMs = elapsedMs;
                }
                let effectiveTttMs = tttMs;
                if (method === 'rssi_3gpp_speed' && tttMs > 0) {
                    const spd = Math.hypot(s.vx || 0, s.vy || 0);
                    const sf = spd >= 8.0 ? 0.25 : (spd >= 4.0 ? 0.5 : 1.0);
                    effectiveTttMs = Math.round(clamp(tttMs * sf, 100, 640));
                } else if (adaptiveTtt && servingCand && Number.isFinite(servingCand.rt)) {
                    const baseTtt = tttMs > 0 ? tttMs : 400;
                    effectiveTttMs = Math.round(clamp(baseTtt * (servingCand.rt / 6.0), 100, 640));
                }
                if (elapsedMs - candidateSinceMs >= effectiveTttMs) {
                    const oldGw = serving;
                    const marginDb = servingCand.rssi - qOutDbm;
                    if (firstRlfMarginAtHoDb === null) firstRlfMarginAtHoDb = marginDb;
                    minRlfMarginAtHoDb = minRlfMarginAtHoDb === null ? marginDb : Math.min(minRlfMarginAtHoDb, marginDb);
                    serving = bestCand.id;
                    if (serving === 'C') visitedC = true;
                    routeChain.push(serving);
                    const ackDelay = 25 + Math.round(ackRng() * 20);
                    outageRemainingMs = Math.max(outageRemainingMs, 45 + ackDelay);
                    ackTimes.push({ elapsedMs, from: oldGw, to: serving });
                    if (firstHoX === null) {
                        firstHoX = s.x;
                        firstHoDelayMs = (elapsedMs - candidateSinceMs) + ackDelay;
                        firstHoCompleteMs = elapsedMs + ackDelay;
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

        if (gwState[serving]?.inRange) {
            servingRssiSum += gwState[serving].rssi;
            servingRssiCount++;
            if (gwState[serving].load >= 0.7) overloadTicks++;
        }

        const nPkts = Math.max(1, Math.round(dtMs / 20));
        for (let p = 0; p < nPkts; p++) {
            packetsIn++;
            const lost = outageRemainingMs > 0 || !gwState[serving]?.inRange;
            if (lost) {
                packetsLost++;
                outageTicks++;
                currentGapMs += 20;
                if (currentGapMs > maxGapMs) maxGapMs = currentGapMs;
                if (currentGapMs > 500 && !inLongGap) {
                    gapsOver500ms++;
                    inLongGap = true;
                }
            } else {
                currentGapMs = 20;
                inLongGap = false;
            }
            if (outageRemainingMs > 0) outageRemainingMs = Math.max(0, outageRemainingMs - 20);
        }

        if (trace) {
            trace.push({
                tSec: Number((elapsedMs / 1000).toFixed(2)),
                x: Number(s.x.toFixed(2)),
                rssiA: Number((gwState.A?.rssi ?? -95).toFixed(2)),
                rssiB: Number((gwState.B?.rssi ?? -95).toFixed(2)),
                rssiC: Number((gwState.C?.rssi ?? -95).toFixed(2)),
                serving,
                inRange: Boolean(gwState[serving]?.inRange),
                switched: switchedThisTick
            });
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

    const durMin = Math.max(1 / 60, totalDurMs / 60000.0);
    const durSec = Math.max(0.1, totalDurMs / 1000.0);
    const plrPct = packetsIn > 0 ? (packetsLost / packetsIn) * 100.0 : 0;
    const throughputKbps = (((packetsIn - packetsLost) * 72 * 8) / durSec) / 1000.0;
    const outagePct = packetsIn > 0 ? (outageTicks / packetsIn) * 100.0 : 0;
    const connectedUptimePct = 100.0 - outagePct;
    const avgRssiDbm = servingRssiCount > 0 ? servingRssiSum / servingRssiCount : -90;
    const overloadPct = samples.length > 0 ? (overloadTicks / samples.length) * 100.0 : 0;

    const groundTruthHoDelayMs = (firstHoCompleteMs !== null && gtCrossMs !== null)
        ? (firstHoCompleteMs - gtCrossMs)
        : null;

    return {
        rlfPct: rlfOccurred ? 100 : 0,
        rlfTickCount,
        hoDelayMs: firstHoDelayMs,
        groundTruthHoDelayMs,
        rlfMarginAtHoDb: firstRlfMarginAtHoDb,
        minRlfMarginAtHoDb,
        hoX: firstHoX,
        handovers: ackTimes.length,
        throughputKbps,
        plrPct,
        pingPong,
        pingPongPerMin: pingPong / durMin,
        handoversPerMin: ackTimes.length / durMin,
        maxGapMs,
        gapsOver500ms,
        outagePct,
        connectedUptimePct,
        avgRssiDbm,
        overloadPct,
        skipCount,
        unsafeSkipPct: unsafeSkipOccurred ? 100 : 0,
        skippedCPct: visitedC ? 0 : 100,
        routeChain: routeChain.join(' → '),
        trace
    };
}

function statsOf(arr) {
    const valid = arr.filter(v => v !== null && Number.isFinite(v));
    if (!valid.length) return { mean: 0, ci95: 0, min: 0, q1: 0, median: 0, q3: 0, max: 0 };
    const n = valid.length;
    const mean = valid.reduce((s, x) => s + x, 0) / n;
    const variance = n > 1 ? valid.reduce((s, x) => s + (x - mean) * (x - mean), 0) / (n - 1) : 0;
    const ci95 = 1.96 * Math.sqrt(variance / n);
    const sorted = [...valid].sort((a, b) => a - b);
    const q = (p) => sorted[Math.min(n - 1, Math.max(0, Math.floor(p * (n - 1))))];
    return {
        mean: Number(mean.toFixed(2)),
        ci95: Number(ci95.toFixed(2)),
        min: Number(sorted[0].toFixed(2)),
        q1: Number(q(0.25).toFixed(2)),
        median: Number(q(0.5).toFixed(2)),
        q3: Number(q(0.75).toFixed(2)),
        max: Number(sorted[n - 1].toFixed(2))
    };
}

function buildHistogram(values, bins) {
    const counts = new Array(bins.length - 1).fill(0);
    for (const v of values) {
        if (v === null || !Number.isFinite(v)) continue;
        for (let i = 0; i < bins.length - 1; i++) {
            const last = i === bins.length - 2;
            if (v >= bins[i] && (last ? v <= bins[i + 1] : v < bins[i + 1])) {
                counts[i]++;
                break;
            }
        }
    }
    return bins.slice(0, -1).map((lo, i) => ({
        label: `${lo}–${bins[i + 1]}`,
        lo,
        hi: bins[i + 1],
        count: counts[i]
    }));
}

function erfcApprox(x) {
    const z = Math.abs(x);
    const t = 1.0 / (1.0 + 0.5 * z);
    const r = t * Math.exp(
        -z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 +
        t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 +
        t * (-0.82215223 + t * 0.17087277))))))))
    );
    return x >= 0 ? r : 2.0 - r;
}

const _logFactCache = [0, 0];
function logFactorial(n) {
    for (let i = _logFactCache.length; i <= n; i++) {
        _logFactCache[i] = _logFactCache[i - 1] + Math.log(i);
    }
    return _logFactCache[n];
}

// Pure exact two-sided binomial McNemar's test for paired binary outcomes (all disc >= 1, no chi2 switch)
function mcnemarPValue(a, b) {
    if (!Array.isArray(a) || !Array.isArray(b)) return null;
    const n = Math.min(a.length, b.length);
    let b01 = 0; // a=0, b>0
    let b10 = 0; // a>0, b=0
    for (let i = 0; i < n; i++) {
        const va = a[i] > 0 ? 1 : 0;
        const vb = b[i] > 0 ? 1 : 0;
        if (va === 0 && vb === 1) b01++;
        else if (va === 1 && vb === 0) b10++;
    }
    const disc = b01 + b10;
    if (disc === 0) return 1.0;
    const k = Math.min(b01, b10);
    if (2 * k === disc) return 1.0;
    const logFactDisc = logFactorial(disc);
    const logHalfPow = -disc * Math.LN2;
    let tail = 0.0;
    for (let i = 0; i <= k; i++) {
        const logP = logFactDisc - logFactorial(i) - logFactorial(disc - i) + logHalfPow;
        tail += Math.exp(logP);
    }
    return Math.min(1.0, 2.0 * tail);
}

// Two-sided Wilcoxon signed-rank test (with average-rank tie handling & continuity correction)
function wilcoxonPValue(a, b) {
    if (!Array.isArray(a) || !Array.isArray(b)) return null;
    const n = Math.min(a.length, b.length);
    const nz = [];
    for (let i = 0; i < n; i++) {
        if (!Number.isFinite(a[i]) || !Number.isFinite(b[i])) continue;
        const d = a[i] - b[i];
        if (Math.abs(d) > 1e-12) nz.push({ d, abs: Math.abs(d) });
    }
    const m = nz.length;
    if (m === 0) return 1.0;
    nz.sort((x, y) => x.abs - y.abs);
    let wPos = 0;
    let wNeg = 0;
    let tieCorrection = 0;
    let i = 0;
    while (i < m) {
        let j = i + 1;
        while (j < m && Math.abs(nz[j].abs - nz[i].abs) <= 1e-12) j++;
        const cnt = j - i;
        const avgRank = (i + 1 + j) / 2.0;
        if (cnt > 1) tieCorrection += (cnt * cnt * cnt - cnt);
        for (let k = i; k < j; k++) {
            if (nz[k].d > 0) wPos += avgRank;
            else wNeg += avgRank;
        }
        i = j;
    }
    const W = Math.min(wPos, wNeg);
    const meanW = (m * (m + 1)) / 4.0;
    const varW = (m * (m + 1) * (2 * m + 1) - tieCorrection / 2.0) / 24.0;
    if (varW <= 1e-12) return 1.0;
    const z = Math.max(0, Math.abs(W - meanW) - 0.5) / Math.sqrt(varW);
    return Math.min(1.0, erfcApprox(z / Math.SQRT2));
}

function wilsonCI(k, n, z = 1.959963984540054) {
    if (!n || n <= 0) return { pct: 0, lo: 0, hi: 0, k: 0, n: 0 };
    const p = k / n;
    const z2 = z * z;
    const denom = 1 + z2 / n;
    const center = (p + z2 / (2 * n)) / denom;
    const half = (z * Math.sqrt((p * (1 - p) + z2 / (4 * n)) / n)) / denom;
    return {
        pct: Number((p * 100).toFixed(2)),
        lo: Number((Math.max(0, center - half) * 100).toFixed(2)),
        hi: Number((Math.min(1, center + half) * 100).toFixed(2)),
        k,
        n
    };
}

// Paired difference 95% CI for binary outcomes (a - b in percentage points, Agresti-Min / Wald)
function pairedBinaryDiffCI(a, b, z = 1.959963984540054) {
    const n = Math.min(a.length, b.length);
    if (!n) return { diffPct: 0, loPct: 0, hiPct: 0, n: 0, n10: 0, n01: 0 };
    let n10 = 0; // a=1, b=0
    let n01 = 0; // a=0, b=1
    for (let i = 0; i < n; i++) {
        const va = a[i] > 0 ? 1 : 0;
        const vb = b[i] > 0 ? 1 : 0;
        if (va === 1 && vb === 0) n10++;
        else if (va === 0 && vb === 1) n01++;
    }
    // Agresti-Min (+2 pseudo-counts split +0.5 each cell) avoids zero-width CI at boundary
    const nAdj = n + 2;
    const p10 = (n10 + 0.5) / nAdj;
    const p01 = (n01 + 0.5) / nAdj;
    const diffAdj = p10 - p01;
    const se = Math.sqrt(Math.max(0, ((p10 + p01) - Math.pow(p10 - p01, 2)) / nAdj));
    const rawDiff = (n10 - n01) / n;
    return {
        diffPct: Number((rawDiff * 100).toFixed(2)),
        loPct: Number(((diffAdj - z * se) * 100).toFixed(2)),
        hiPct: Number(((diffAdj + z * se) * 100).toFixed(2)),
        n,
        n10,
        n01
    };
}

function pairedMeanDiffCI(a, b, z = 1.959963984540054) {
    const diffs = [];
    const n = Math.min(a.length, b.length);
    for (let i = 0; i < n; i++) {
        if (Number.isFinite(a[i]) && Number.isFinite(b[i])) diffs.push(a[i] - b[i]);
    }
    if (!diffs.length) return { diff: 0, lo: 0, hi: 0, n: 0 };
    const m = diffs.length;
    const mean = diffs.reduce((s, d) => s + d, 0) / m;
    const variance = m > 1 ? diffs.reduce((s, d) => s + (d - mean) * (d - mean), 0) / (m - 1) : 0;
    const half = z * Math.sqrt(variance / m);
    return {
        diff: Number(mean.toFixed(3)),
        lo: Number((mean - half).toFixed(3)),
        hi: Number((mean + half).toFixed(3)),
        n: m
    };
}

function holmBonferroni(pValues) {
    const m = pValues.length;
    const indexed = pValues.map((p, i) => ({ i, p: Number.isFinite(p) ? p : 1.0 }));
    indexed.sort((x, y) => x.p - y.p);
    const adj = new Array(m).fill(1.0);
    let runningMax = 0;
    for (let k = 0; k < m; k++) {
        const val = Math.min(1.0, indexed[k].p * (m - k));
        runningMax = Math.max(runningMax, val);
        adj[indexed[k].i] = Number(runningMax.toFixed(6));
    }
    return adj;
}

function formatPValue(p) {
    if (p === null || p === undefined || !Number.isFinite(p)) return '—';
    if (p < 0.001) return '< 0.001';
    return p.toFixed(4);
}

function runBatch({
    samples,
    zones,
    proxyCfg,
    method,
    hysteresisDb = 0,
    hNative = null,
    tttMs = 0,
    seeds = DEFAULT_SEEDS,
    seedStart = 1,
    includeDetails = false,
    includeRaw = false,
    skipHandover = false,
    adaptiveTtt = false,
    syntheticLoad = null,
    buildings = null,
    useDynamicNlos = false,
    rlfMode = 'signal',
    qOutDbm = -75.0,
    qInDbm = -73.0,
    n310 = 3,
    n311 = 1,
    posNoiseStd = 0.0,
    velNoiseStd = 0.0,
    estRadiusM = null,
    skipLoadWeight = 0.5,
    tSkipSec = 6.0,
    tosSec = 6.0,
    outageCheck = null,
    initialGateway = 'A',
    allowedGateways = null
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
            hysteresisDb,
            hNative,
            tttMs,
            seed: s,
            collectTrace: includeDetails && i === 0,
            skipHandover,
            adaptiveTtt,
            syntheticLoad,
            buildings,
            useDynamicNlos,
            rlfMode,
            qOutDbm,
            qInDbm,
            n310,
            n311,
            posNoiseStd,
            velNoiseStd,
            estRadiusM,
            skipLoadWeight,
            tSkipSec,
            tosSec,
            outageCheck,
            initialGateway,
            allowedGateways
        });
        if (i === 0) {
            if (res.trace) sampleTrace = res.trace;
            sampleRouteChain = res.routeChain;
        }
        runs.push(res);
    }

    const rlfCount = runs.filter(r => r.rlfPct > 0).length;
    const unsafeCount = runs.filter(r => r.unsafeSkipPct > 0).length;

    const summary = {
        method,
        hysteresisDb,
        hNative,
        tttMs,
        skipHandover: Boolean(skipHandover),
        adaptiveTtt: Boolean(adaptiveTtt),
        rlfMode,
        qOutDbm,
        qInDbm,
        n310,
        n311,
        seeds,
        seedStart,
        rlfPct: statsOf(runs.map(r => r.rlfPct)),
        rlfWilson: wilsonCI(rlfCount, runs.length),
        unsafeSkipWilson: wilsonCI(unsafeCount, runs.length),
        hoDelayMs: statsOf(runs.map(r => r.hoDelayMs)),
        groundTruthHoDelayMs: statsOf(runs.map(r => r.groundTruthHoDelayMs)),
        rlfMarginAtHoDb: statsOf(runs.map(r => r.rlfMarginAtHoDb)),
        hoX: statsOf(runs.map(r => r.hoX)),
        handovers: statsOf(runs.map(r => r.handovers)),
        throughputKbps: statsOf(runs.map(r => r.throughputKbps)),
        plrPct: statsOf(runs.map(r => r.plrPct)),
        pingPongPerMin: statsOf(runs.map(r => r.pingPongPerMin)),
        handoversPerMin: statsOf(runs.map(r => r.handoversPerMin)),
        maxGapMs: statsOf(runs.map(r => r.maxGapMs)),
        gapsOver500ms: statsOf(runs.map(r => r.gapsOver500ms)),
        outagePct: statsOf(runs.map(r => r.outagePct)),
        connectedUptimePct: statsOf(runs.map(r => r.connectedUptimePct)),
        avgRssiDbm: statsOf(runs.map(r => r.avgRssiDbm)),
        overloadPct: statsOf(runs.map(r => r.overloadPct)),
        skipCount: statsOf(runs.map(r => r.skipCount)),
        unsafeSkipPct: statsOf(runs.map(r => r.unsafeSkipPct)),
        skippedCPct: statsOf(runs.map(r => r.skippedCPct)),
        sampleRouteChain
    };

    if (includeDetails) {
        summary.sampleTrace = sampleTrace;
        summary.hoXHist = buildHistogram(runs.map(r => r.hoX), [15, 20, 25, 30, 35, 40, 45]);
        summary.pingPongHist = buildHistogram(runs.map(r => r.pingPong), [0, 1, 2, 4, 6, 10, 20, 50]);
    }
    if (includeRaw) {
        summary._raw = {
            rlfPct: runs.map(r => r.rlfPct),
            hoDelayMs: runs.map(r => r.hoDelayMs),
            groundTruthHoDelayMs: runs.map(r => r.groundTruthHoDelayMs),
            rlfMarginAtHoDb: runs.map(r => r.rlfMarginAtHoDb),
            pingPongPerMin: runs.map(r => r.pingPongPerMin),
            handovers: runs.map(r => r.handovers),
            overloadPct: runs.map(r => r.overloadPct),
            outagePct: runs.map(r => r.outagePct),
            connectedUptimePct: runs.map(r => r.connectedUptimePct),
            unsafeSkipPct: runs.map(r => r.unsafeSkipPct)
        };
    }
    return summary;
}

module.exports = {
    RECORDING_DEFS,
    CORE_RECORDING_KEYS,
    METHODS,
    H_SWEEP_VALS,
    TTT_SWEEP_VALS,
    DEFAULT_SEEDS,
    mulberry32,
    gaussian,
    loadBuildingsFromSdf,
    isLinkObstructed3D,
    estimateResidenceTime,
    createRadioRlfMonitor,
    scoreSaw,
    scoreTopsis,
    buildSyntheticWaypointsSamples,
    parseRecordingCsv,
    wilsonCI,
    pairedBinaryDiffCI,
    pairedMeanDiffCI,
    holmBonferroni,
    mcnemarPValue,
    wilcoxonPValue,
    formatPValue,
    simulateRun,
    runBatch
};
