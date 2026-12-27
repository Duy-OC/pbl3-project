#!/usr/bin/env node
'use strict';

/**
 * Live PX4 SITL End-to-End IEEE Revision Benchmark Suite
 *
 * Addresses Items 1.1, 1.3, 4.2, and Section 5 of the review checklist:
 *  - Logs per-tick LoS/NLoS flags (synthetic_channel + additional_loss_db) for every gateway.
 *  - Two genuine 3D NLoS urban corridors where the SERVING gateway enters a building shadow mid-flight:
 *      * NLOS_NorthA: (20,4,10) -> (25,35.5,10) -> (32,18,10) @ 5 m/s (serving GW A blocked by building_north_mid_west)
 *      * NLOS_NorthB: (40,4,10) -> (34,35,10)   -> (28,18,10) @ 5 m/s (serving GW B blocked by 12m building_north_mid_east)
 *    Evaluates n = 20 paired flights per mode (default: RSSI A3 vs A3-SR Selective Duplication) on EACH corridor.
 *  - Multi-gateway mid-flight crash failover (SIGKILL) across ALL 3 gateways (GW A, GW B, GW C) at tau_stale = 1000 ms
 *    (complementing the prior tau_stale = 1500 ms GW A crash suite).
 *
 * Usage:
 *   node scripts/run_sitl_ieee_revision.js [--n-nlos 20] [--n-failover 3] [--only nlos|failover|all]
 */

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { spawn, execSync, execFileSync } = require('node:child_process');
const sim = require('../dashboard/node-red/sim_engine.js');

const ROOT = path.resolve(__dirname, '..');
const LIVE_PROXY_METRICS_DIR = path.join(ROOT, 'out', 'proxy_metrics');

// Genuine serving-GW 3D NLoS corridors (verified zero-collision at z=10..11m, solid H=22m and H=12m buildings):
// - NLOS_West22m: (2,-16,10) -> (2,-37,10) -> (26,-37,10) -> (26,-16,10) @ 5 m/s (serving GW A blocked by 22m building_central_west -> GW C)
// - NLOS_North12m: (40,4,10) -> (34,35,10) -> (28,18,10) @ 5 m/s (serving GW B blocked by 12m building_north_mid_east -> GW A)
const NLOS_NORTH_A_WPS = [[2, -16, 10], [2, -37, 10], [26, -37, 10], [26, -16, 10]];
const NLOS_NORTH_B_WPS = [[40, 4, 10], [34, 35, 10], [28, 18, 10]];

// Multi-GW failover corridors (each starts strictly on the target GW and triggers SIGKILL inside active overlap)
const FAILOVER_A_WPS = [[5, 5, 10], [42, 5, 10]];          // kill A at (22, 5, r=3.5), ends inside B (-65.9 dBm)
const FAILOVER_B_WPS = [[55, 5, 10], [10, 5, 10]];         // starts on B, kill B at (38, 5, r=3.5), ends inside A (-62.2 dBm)
const FAILOVER_C_WPS = [[30, -40, 10], [30, -14, 10]];     // starts on A -> auto-switches to C by WP1, kill C at (30, -28, r=3.5), ends inside A (-70.6 dBm)

// Frozen tuned parameters from results/latest_mc.json (T_tune seeds 1..100)
const TUNED_A3_H = 2.5401;
const TUNED_A3_TTT = 0;
const TUNED_DD_DB = 3.0;
const TUNED_HD_DB = 2.0;

function parseCliArgs() {
    const args = process.argv.slice(2);
    const opts = { nNlos: 20, nFailover: 3, only: 'all' };
    for (let i = 0; i < args.length; i++) {
        if (args[i] === '--n-nlos' && args[i + 1]) opts.nNlos = Math.max(1, parseInt(args[++i], 10));
        else if (args[i] === '--n-failover' && args[i + 1]) opts.nFailover = Math.max(1, parseInt(args[++i], 10));
        else if (args[i] === '--only' && args[i + 1]) opts.only = args[++i];
    }
    return opts;
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }

function sha256Rel(relPath) {
    try {
        return crypto.createHash('sha256').update(fs.readFileSync(path.join(ROOT, relPath))).digest('hex');
    } catch { return null; }
}

function getGitInfo() {
    try {
        const statusOut = execSync('git status --porcelain', { cwd: ROOT, encoding: 'utf8' }).trim();
        return {
            commit: execSync('git rev-parse --short HEAD', { cwd: ROOT, encoding: 'utf8' }).trim(),
            commitFull: execSync('git rev-parse HEAD', { cwd: ROOT, encoding: 'utf8' }).trim(),
            branch: execSync('git rev-parse --abbrev-ref HEAD', { cwd: ROOT, encoding: 'utf8' }).trim(),
            dirty: statusOut.length > 0,
            nodeVersion: process.version,
            binarySha256: {
                'bin/udp_proxy.exe': sha256Rel('bin/udp_proxy.exe'),
                'bin/central.exe': sha256Rel('bin/central.exe'),
                'bin/gateway.exe': sha256Rel('bin/gateway.exe'),
                'scripts/fly_mission.py': sha256Rel('scripts/fly_mission.py')
            }
        };
    } catch { return { commit: 'unknown', commitFull: 'unknown', branch: 'unknown', dirty: null, nodeVersion: process.version }; }
}

function makeOutDir() {
    const now = new Date();
    const p = v => String(v).padStart(2, '0');
    const ts = `${now.getFullYear()}${p(now.getMonth() + 1)}${p(now.getDate())}_${p(now.getHours())}${p(now.getMinutes())}${p(now.getSeconds())}`;
    const dir = path.join(ROOT, 'results', `exp_sitl_ieee_${ts}`);
    fs.mkdirSync(dir, { recursive: true });
    return dir;
}

function killPattern(pat) {
    try { execFileSync('pkill', ['-9', '-f', pat], { stdio: 'ignore' }); } catch (_) {}
}
function killProxyAndCentral() { killPattern('bin/central\\.exe'); killPattern('bin/udp_proxy\\.exe'); }
function killAllGateways() { killPattern('bin/gateway\\.exe'); }

function spawnWine(exeRel, args, logPath) {
    const fd = fs.openSync(logPath, 'w');
    const proc = spawn('wine', [path.join(ROOT, exeRel), ...args], { cwd: ROOT, stdio: ['ignore', fd, fd] });
    return { proc, fd };
}

function startGateways(outDir, suffix = 'init') {
    const gws = {};
    for (const id of ['a', 'b', 'c']) {
        const cfg = path.join(ROOT, 'config', 'gateways', `gateway_${id}.json`);
        gws[id.toUpperCase()] = spawnWine('bin/gateway.exe', ['--config', cfg], path.join(outDir, `gateway_${id}_${suffix}.log`));
    }
    return gws;
}

function restartOneGateway(outDir, gws, gwId, tag) {
    const idLo = gwId.toLowerCase();
    try { gws[gwId].proc.kill('SIGKILL'); } catch (_) {}
    try { execFileSync('pkill', ['-9', '-f', `gateway_${idLo}\\.json`], { stdio: 'ignore' }); } catch (_) {}
    try { fs.closeSync(gws[gwId].fd); } catch (_) {}
    gws[gwId] = spawnWine(
        'bin/gateway.exe',
        ['--config', path.join(ROOT, 'config', 'gateways', `gateway_${idLo}.json`)],
        path.join(outDir, `gateway_${idLo}_${tag}.log`)
    );
}

function analyzeProxyCsv(csvPath, startUnixMs, endUnixMs) {
    const invalid = (reason) => ({
        valid: false, reason,
        rlfOccurred: null, rlfTicks: null, totalTicks: 0, skippedTicks: 0, avgRssiDbm: null,
        handovers: null, routeChain: null, servingNlosTicks: null, anyNlosTicksByGw: { A: 0, B: 0, C: 0 },
        dupActiveTicks: null, txDupDelta: null, txOrigDelta: null, txFwdDelta: null, txDropDelta: null,
        counterResetDetected: false, missingTickCount: null, maxTickGapMs: null, invalidRssiRows: null
    });
    if (!csvPath || !fs.existsSync(csvPath)) return invalid('missing_proxy_csv');
    const rawText = fs.readFileSync(csvPath, 'utf8').trim();
    if (!rawText) return invalid('empty_proxy_csv');
    const lines = rawText.split(/\r?\n/);
    if (lines.length < 2) return invalid('header_only_proxy_csv');
    const hdr = lines[0].split(',').map(s => s.trim());
    const requiredCols = ['unix_ms', 'position_status', 'gateway_id', 'selected', 'in_range', 'rssi_dbm'];
    const missingCols = requiredCols.filter(c => hdr.indexOf(c) < 0);
    if (missingCols.length > 0) return invalid(`missing_required_columns:${missingCols.join('|')}`);

    const iUnix = hdr.indexOf('unix_ms');
    const iPos = hdr.indexOf('position_status');
    const iGw = hdr.indexOf('gateway_id');
    const iSel = hdr.indexOf('selected');
    const iIn = hdr.indexOf('in_range');
    const iChan = hdr.indexOf('synthetic_channel');
    const iLoss = hdr.indexOf('additional_loss_db');
    const iRssi = hdr.indexOf('rssi_dbm');
    const iDupAct = hdr.indexOf('dup_active');
    const iTxDup = hdr.indexOf('tx_dup_total');
    const iTxOrig = hdr.indexOf('tx_orig_total');
    const iTxFwd = hdr.indexOf('tx_fwd_total');
    const iTxDrop = hdr.indexOf('tx_drop_total');

    const byTick = new Map();
    let skippedRows = 0;
    let invalidRssiRows = 0;
    for (let i = 1; i < lines.length; i++) {
        const c = lines[i].split(',');
        if (iPos >= 0 && c[iPos] !== 'VALID') { skippedRows++; continue; }
        const ums = Number(c[iUnix]);
        if (!Number.isFinite(ums)) { skippedRows++; continue; }
        if (startUnixMs !== null && ums < startUnixMs) continue;
        if (endUnixMs !== null && ums > endUnixMs) continue;
        const rssiVal = Number(c[iRssi]);
        const inRange = c[iIn] === '1';
        if (inRange && (!Number.isFinite(rssiVal) || rssiVal < -150 || rssiVal > 0)) {
            invalidRssiRows++;
        }
        if (!byTick.has(ums)) byTick.set(ums, []);
        byTick.get(ums).push({
            gw: (c[iGw] || '').replace(/"/g, ''),
            sel: c[iSel] === '1',
            inRange,
            isNlos: (iChan >= 0 && c[iChan].replace(/"/g, '') === 'nlos') || (iLoss >= 0 && Number(c[iLoss]) > 0),
            rssi: rssiVal,
            dupActive: iDupAct >= 0 && c[iDupAct] === '1',
            txDupTotal: iTxDup >= 0 ? Number(c[iTxDup]) : null,
            txOrigTotal: iTxOrig >= 0 ? Number(c[iTxOrig]) : null,
            txFwdTotal: iTxFwd >= 0 ? Number(c[iTxFwd]) : null,
            txDropTotal: iTxDrop >= 0 ? Number(c[iTxDrop]) : null
        });
    }

    const sortedTimes = Array.from(byTick.keys()).sort((a, b) => a - b);
    let ticks = 0, rlfTicks = 0, rssiSum = 0, rssiCnt = 0;
    let servingNlosTicks = 0, dupActiveTicks = 0;
    let missingTickCount = 0, maxTickGapMs = 0, prevUms = null;
    const anyNlosTicksByGw = { A: 0, B: 0, C: 0 };
    const counters = {
        dup: { first: null, prev: null, last: null, reset: false },
        orig: { first: null, prev: null, last: null, reset: false },
        fwd: { first: null, prev: null, last: null, reset: false },
        drop: { first: null, prev: null, last: null, reset: false }
    };
    const updateCounter = (st, val) => {
        if (val === null || !Number.isFinite(val)) return;
        if (st.first === null) st.first = val;
        if (st.prev !== null && val < st.prev) st.reset = true;
        st.prev = val;
        st.last = val;
    };
    const chain = [];
    for (const ums of sortedTimes) {
        if (prevUms !== null) {
            const dt = ums - prevUms;
            if (dt > maxTickGapMs) maxTickGapMs = dt;
            if (dt > 250) missingTickCount += Math.max(1, Math.round(dt / 100) - 1);
        }
        prevUms = ums;
        const rows = byTick.get(ums);
        for (const r of rows) {
            if (r.isNlos && r.gw in anyNlosTicksByGw) anyNlosTicksByGw[r.gw]++;
        }
        const srv = rows.find(r => r.sel);
        if (!srv) continue;
        ticks++;
        if (!chain.length || chain[chain.length - 1] !== srv.gw) chain.push(srv.gw);
        if (!srv.inRange) rlfTicks++;
        else if (Number.isFinite(srv.rssi) && srv.rssi >= -150 && srv.rssi <= 0) { rssiSum += srv.rssi; rssiCnt++; }
        if (srv.isNlos) servingNlosTicks++;
        if (srv.dupActive) dupActiveTicks++;
        updateCounter(counters.dup, srv.txDupTotal);
        updateCounter(counters.orig, srv.txOrigTotal);
        updateCounter(counters.fwd, srv.txFwdTotal);
        updateCounter(counters.drop, srv.txDropTotal);
    }
    if (ticks === 0) return invalid('no_valid_ticks_in_window');
    const calcDelta = (st) => (st.reset || st.first === null || st.last === null) ? null : (st.last - st.first);
    const counterResetDetected = counters.dup.reset || counters.orig.reset || counters.fwd.reset || counters.drop.reset;
    return {
        valid: true,
        reason: null,
        rlfOccurred: rlfTicks > 0,
        rlfTicks,
        totalTicks: ticks,
        skippedTicks: skippedRows,
        avgRssiDbm: rssiCnt > 0 ? Number((rssiSum / rssiCnt).toFixed(2)) : null,
        handovers: Math.max(0, chain.length - 1),
        routeChain: chain.join(' -> '),
        servingNlosTicks,
        anyNlosTicksByGw,
        dupActiveTicks,
        txDupDelta: iTxDup >= 0 ? calcDelta(counters.dup) : 0,
        txOrigDelta: calcDelta(counters.orig),
        txFwdDelta: calcDelta(counters.fwd),
        txDropDelta: calcDelta(counters.drop),
        counterResetDetected,
        missingTickCount,
        maxTickGapMs,
        invalidRssiRows
    };
}

async function runSingleFlight(outDir, gws, tc) {
    console.log(`\n------------------------------------------------------------`);
    console.log(`[SITL REV] ${tc.runId} (suite=${tc.suite}, mode=${tc.method}, selDup=${Boolean(tc.selectiveDup)}, seed=${tc.seed}, killGw=${tc.killGw || 'none'})`);

    const workDir = path.join(outDir, '_cfg_' + tc.runId);
    fs.mkdirSync(workDir, { recursive: true });
    fs.mkdirSync(LIVE_PROXY_METRICS_DIR, { recursive: true });
    const relToRoot = path.relative(workDir, ROOT).replace(/\\/g, '/');

    // Proxy config (signal-only RLF + 3D NLoS + optional Selective Duplication)
    const baseProxy = JSON.parse(fs.readFileSync(path.join(ROOT, 'config', 'proxy.json'), 'utf8'));
    const runProxy = JSON.parse(JSON.stringify(baseProxy));
    runProxy.coverage.zones_file = `${relToRoot}/config/zones.json`;
    runProxy.coverage.rlf_mode = 'signal';
    runProxy.coverage.q_out_dbm = -75.0;
    runProxy.coverage.q_in_dbm = -73.0;
    runProxy.coverage.n310 = 3;
    runProxy.coverage.n311 = 1;
    runProxy.rssi.random_seed = tc.seed;
    if (runProxy.rssi.dynamic_nlos) {
        runProxy.rssi.dynamic_nlos.enabled = true;
        runProxy.rssi.dynamic_nlos.world_file = `${relToRoot}/simulation/worlds/map_PBL3.sdf`;
    }
    runProxy.duplication = {
        enabled: Boolean(tc.selectiveDup),
        full_all_gateways: Boolean(tc.fullDup),
        dd_db: TUNED_DD_DB,
        hd_db: TUNED_HD_DB
    };
    runProxy.logging.directory = `${relToRoot}/logs/proxy`;
    runProxy.logging.metrics_directory = `${relToRoot}/out/proxy_metrics`;
    const proxyCfgPath = path.join(workDir, 'proxy.json');
    fs.writeFileSync(proxyCfgPath, JSON.stringify(runProxy, null, 2));

    // Central config
    const baseCentral = JSON.parse(fs.readFileSync(path.join(ROOT, 'config', 'central.json'), 'utf8'));
    const runCentral = JSON.parse(JSON.stringify(baseCentral));
    const initGw = tc.initialGateway || 'A';
    runCentral.handover.mode = tc.method;
    runCentral.handover.initial_gateway = initGw;
    if (tc.method === 'rssi') {
        runCentral.handover.automatic = {
            ...(runCentral.handover.automatic || {}),
            rssi_hysteresis_db: tc.hValue,
            time_to_trigger_ms: tc.tttMs,
            minimum_hold_ms: 0
        };
    }
    runCentral.handover.saw = {
        hysteresis_score: tc.hValue,
        rssi_hysteresis_db: tc.method === 'rssi' ? tc.hValue : 0,
        time_to_trigger_ms: tc.tttMs,
        minimum_hold_ms: 0
    };
    runCentral.handover.skip_handover = {
        enabled: false, min_residence_s: 6.0, alt_rt_ratio: 0.6,
        min_alt_residence_s: 6.0, safe_stay_s: 0.8, load_weight: 0.5, max_alt_load: 0.85
    };
    runCentral.handover.adaptive_ttt = {
        enabled: false, base_ttt_ms: tc.tttMs, min_ttt_ms: 100, max_ttt_ms: 640, ref_rt_s: 6.0
    };
    runCentral.handover.selective_duplication = {
        enabled: Boolean(tc.selectiveDup || tc.fullDup),
        dd_db: TUNED_DD_DB,
        q_out_dbm: -75.0
    };
    runCentral.handover.failure_detection = {
        ...(runCentral.handover.failure_detection || {}),
        metrics_stale_timeout_ms: tc.tauStaleMs || 1000
    };
    runCentral.handover.synthetic_load = {};
    const traceFile = `handover_trace_${tc.runId}.csv`;
    const tracePath = path.join(outDir, traceFile);
    if (fs.existsSync(tracePath)) fs.unlinkSync(tracePath);
    runCentral.logging.directory = `${relToRoot}/logs/central`;
    runCentral.logging.metrics_directory = `${relToRoot}/out/central_metrics`;
    runCentral.logging.handover_trace_file = `../${traceFile}`;
    const centralCfgPath = path.join(workDir, 'central.json');
    fs.writeFileSync(centralCfgPath, JSON.stringify(runCentral, null, 2));

    killProxyAndCentral();
    await sleep(450);

    const existingCsvs = new Set(fs.readdirSync(LIVE_PROXY_METRICS_DIR).filter(f => f.endsWith('.csv')));
    const central = spawnWine('bin/central.exe', ['--config', centralCfgPath], path.join(outDir, `central_${tc.runId}.log`));
    await sleep(1800);
    const proxy = spawnWine('bin/udp_proxy.exe', ['--config', proxyCfgPath, '--gateway', initGw], path.join(outDir, `proxy_${tc.runId}.log`));
    await sleep(1800);

    let missionStartMs = null;
    let missionEndMs = null;
    let failoverKillMs = null;
    let killedGw = false;

    const flyArgs = [
        path.join(ROOT, 'scripts', 'fly_mission.py'),
        '--host', '127.0.0.1',
        '--port', '5760',
        '--speed', String(tc.speed),
        '--waypoints', JSON.stringify(tc.waypoints),
        '--proxy-config', proxyCfgPath,
        '--timeout', '95',
        '--probe-uplink-hz', '2.0',
        '--record-from-wp1'
    ];
    if (tc.holdAtEnd) flyArgs.push('--hold-at-end');
    if (tc.failoverTriggerPoint) {
        flyArgs.push('--failover-trigger-point', JSON.stringify(tc.failoverTriggerPoint));
    }

    const flyResult = await new Promise((resolve, reject) => {
        const py = spawn('python3', flyArgs, { cwd: ROOT });
        let outBuf = '';
        let errBuf = '';
        py.stdout.on('data', d => {
            const s = d.toString();
            outBuf += s;
            for (const line of s.split(/\r?\n/)) {
                if (line.includes('EVENT:MISSION_START')) {
                    missionStartMs = Date.now();
                    console.log(`  -> MISSION_START (at WP1)`);
                }
                if (line.includes('EVENT:FAILOVER_TRIGGER') && tc.killGw && !killedGw) {
                    killedGw = true;
                    failoverKillMs = Date.now();
                    const idLo = tc.killGw.toLowerCase();
                    console.log(`  -> ${line.trim()} | SIGKILL GATEWAY ${tc.killGw}`);
                    try { gws[tc.killGw].proc.kill('SIGKILL'); } catch (_) {}
                    try { execFileSync('pkill', ['-9', '-f', `gateway_${idLo}\\.json`], { stdio: 'ignore' }); } catch (_) {}
                }
                if (line.includes('EVENT:MISSION_END')) {
                    missionEndMs = Date.now();
                    if (killedGw && tc.killGw) {
                        restartOneGateway(outDir, gws, tc.killGw, `after_${tc.runId}`);
                    }
                }
            }
        });
        py.stderr.on('data', d => { errBuf += d.toString(); });
        py.on('error', reject);
        py.on('close', code => {
            if (code !== 0) return reject(new Error(`fly_mission.py failed (code=${code}): ${errBuf || outBuf}`));
            const jsonLine = outBuf.trim().split(/\r?\n/).reverse().find(l => l.trim().startsWith('{'));
            if (!jsonLine) return reject(new Error(`No JSON output from fly_mission.py: ${outBuf}`));
            resolve(JSON.parse(jsonLine));
        });
    }).finally(async () => {
        try { proxy.proc.kill('SIGTERM'); } catch (_) {}
        try { central.proc.kill('SIGTERM'); } catch (_) {}
        await sleep(350);
        killProxyAndCentral();
        try { fs.closeSync(proxy.fd); } catch (_) {}
        try { fs.closeSync(central.fd); } catch (_) {}
    });

    await sleep(400);
    const newCsvs = fs.readdirSync(LIVE_PROXY_METRICS_DIR).filter(f => f.endsWith('.csv') && !existingCsvs.has(f));
    let archivedCsv = null;
    if (newCsvs.length) {
        newCsvs.sort();
        archivedCsv = path.join(outDir, `proxy_metrics_${tc.runId}.csv`);
        fs.copyFileSync(path.join(LIVE_PROXY_METRICS_DIR, newCsvs[newCsvs.length - 1]), archivedCsv);
    }

    const proxyInfo = analyzeProxyCsv(archivedCsv, missionStartMs, missionEndMs);

    let failoverRecoveryMs = null;
    if (failoverKillMs !== null && tc.killGw && archivedCsv && fs.existsSync(archivedCsv)) {
        const lines = fs.readFileSync(archivedCsv, 'utf8').trim().split(/\r?\n/);
        const hdr = lines[0].split(',');
        const iUnix = hdr.indexOf('unix_ms');
        const iGw = hdr.indexOf('gateway_id');
        const iSel = hdr.indexOf('selected');
        for (let i = 1; i < lines.length; i++) {
            const c = lines[i].split(',');
            const uMs = Number(c[iUnix]);
            const gw = (c[iGw] || '').replace(/"/g, '');
            if (Number.isFinite(uMs) && uMs >= failoverKillMs && c[iSel] === '1' && gw !== tc.killGw) {
                failoverRecoveryMs = uMs - failoverKillMs;
                break;
            }
        }
    }

    fs.rmSync(workDir, { recursive: true, force: true });

    const sourceDenom = (proxyInfo.valid && !proxyInfo.counterResetDetected && proxyInfo.txOrigDelta > 0)
        ? proxyInfo.txOrigDelta : null;
    const overheadDenominator = sourceDenom ? 'proxy_tx_orig_total' : 'gcs_packets_in_seq_estimate';
    const overheadPct = (!proxyInfo.valid || proxyInfo.txDupDelta === null)
        ? null
        : (sourceDenom
            ? Number(((proxyInfo.txDupDelta / sourceDenom) * 100).toFixed(2))
            : (flyResult.packetsIn > 0 ? Number(((proxyInfo.txDupDelta / flyResult.packetsIn) * 100).toFixed(2)) : null));
    const proxyRadioDropPlrPct = (proxyInfo.valid && sourceDenom && proxyInfo.txDropDelta !== null)
        ? Number(((proxyInfo.txDropDelta / sourceDenom) * 100).toFixed(2))
        : null;
    const plrMeasurementMethod = proxyRadioDropPlrPct !== null
        ? 'proxy_radio_drop_counter' : 'mavlink_8bit_seq_estimate';

    const rec = {
        runId: tc.runId,
        suite: tc.suite,
        corridor: tc.corridor,
        method: tc.method,
        selectiveDup: Boolean(tc.selectiveDup),
        hValue: tc.hValue,
        tttMs: tc.tttMs,
        tauStaleMs: tc.tauStaleMs || 1000,
        killGw: tc.killGw || null,
        seed: tc.seed,
        speed: tc.speed,
        valid: proxyInfo.valid,
        invalidReason: proxyInfo.reason,
        counterResetDetected: proxyInfo.counterResetDetected,
        missingTickCount: proxyInfo.missingTickCount,
        maxTickGapMs: proxyInfo.maxTickGapMs,
        invalidRssiRows: proxyInfo.invalidRssiRows,
        routeChain: proxyInfo.routeChain,
        handovers: proxyInfo.handovers,
        ...flyResult,
        proxyRlfOccurred: proxyInfo.rlfOccurred,
        proxyRlfTicks: proxyInfo.rlfTicks,
        proxyTotalTicks: proxyInfo.totalTicks,
        servingNlosTicks: proxyInfo.servingNlosTicks,
        anyNlosTicksByGw: proxyInfo.anyNlosTicksByGw,
        dupActiveTicks: proxyInfo.dupActiveTicks,
        txDupDelta: proxyInfo.txDupDelta,
        txOrigDelta: proxyInfo.txOrigDelta,
        txFwdDelta: proxyInfo.txFwdDelta,
        txDropDelta: proxyInfo.txDropDelta,
        proxyRadioDropPlrPct,
        plrMeasurementMethod,
        overheadDenominator,
        overheadDefinition: 'extra_downlink_copies_over_original_packets',
        overheadPct,
        avgRssiDbm: proxyInfo.avgRssiDbm,
        failoverRecoveryMs,
        routeSwitchLatencyMs: failoverRecoveryMs,
        serviceRecoveryGapMs: flyResult.failoverMaxGapMs ?? null
    };

    console.log(
        `  [OK] ${rec.runId}: chain="${rec.routeChain}" HO=${rec.handovers} ` +
        `PLR=${rec.plrPct}% DupGCS=${rec.duplicatePackets} MaxGap=${rec.maxGapMs}ms ` +
        `ACK=${rec.uplinkAckRatePct}% (${rec.uplinkAcksReceived}/${rec.uplinkCmdsSent}) RTT=${rec.uplinkRttMeanMs}ms ` +
        `RLF=${rec.proxyRlfOccurred ? 1 : 0} ServNLoS=${rec.servingNlosTicks}/${rec.proxyTotalTicks} Ovhd=${rec.overheadPct}%` +
        (failoverRecoveryMs !== null ? ` FO_Switch=${failoverRecoveryMs}ms FO_Gap=${rec.failoverMaxGapMs}ms` : '')
    );
    return rec;
}

function meanStd(arr) {
    const v = arr.filter(x => x !== null && x !== undefined && Number.isFinite(x));
    if (!v.length) return { mean: null, std: null, min: null, max: null, n: 0 };
    const m = v.reduce((s, x) => s + x, 0) / v.length;
    const sd = v.length > 1 ? Math.sqrt(v.reduce((s, x) => s + (x - m) * (x - m), 0) / (v.length - 1)) : 0;
    return {
        mean: Number(m.toFixed(2)),
        std: Number(sd.toFixed(2)),
        min: Number(Math.min(...v).toFixed(2)),
        max: Number(Math.max(...v).toFixed(2)),
        n: v.length
    };
}

function saveIncremental(outDir, git, opts, results, errors) {
    const suiteNames = Array.from(new Set(results.map(r => r.suite)));
    const suites = {};
    for (const sName of suiteNames) {
        const allRows = results.filter(r => r.suite === sName);
        const rows = allRows.filter(r => r.valid !== false);
        const invalidRuns = allRows.length - rows.length;
        const rlfCount = rows.filter(r => r.proxyRlfOccurred).length;
        const effOutCount = rows.filter(r => r.maxGapMs > 250 || r.plrPct >= 1.0).length;
        suites[sName] = {
            completed: rows.length,
            invalidRuns,
            failed: errors.filter(e => e.suite === sName).length,
            handovers: meanStd(rows.map(r => r.handovers)),
            plrPct: meanStd(rows.map(r => r.plrPct)),
            proxyGroundTruthPlrPct: meanStd(rows.map(r => r.proxyGroundTruthPlrPct)),
            duplicatePackets: meanStd(rows.map(r => r.duplicatePackets)),
            maxGapMs: meanStd(rows.map(r => r.maxGapMs)),
            gapsOver200ms: meanStd(rows.map(r => r.gapsOver200ms)),
            uplinkAckRatePct: meanStd(rows.map(r => r.uplinkAckRatePct)),
            uplinkRttMeanMs: meanStd(rows.map(r => r.uplinkRttMeanMs)),
            servingNlosTicks: meanStd(rows.map(r => r.servingNlosTicks)),
            overheadPct: meanStd(rows.map(r => r.overheadPct)),
            proxyRlfFlights: rlfCount,
            proxyRlfWilson: sim.wilsonCI(rlfCount, rows.length),
            effectiveGapOver250Flights: effOutCount,
            effectiveGapOver250Wilson: sim.wilsonCI(effOutCount, rows.length),
            failoverRecoveryMs: meanStd(rows.map(r => r.failoverRecoveryMs)),
            failoverMaxGapMs: meanStd(rows.map(r => r.failoverMaxGapMs))
        };
    }

    const summary = {
        test: 'sitl_ieee_revision_nlos_and_multigw_failover',
        timestamp: new Date().toISOString(),
        git,
        opts,
        command: `node scripts/run_sitl_ieee_revision.js --n-nlos ${opts.nNlos} --n-failover ${opts.nFailover} --only ${opts.only}`,
        rlfConfig: { mode: 'signal', qOutDbm: -75.0, qInDbm: -73.0, n310: 3, n311: 1 },
        suites,
        results,
        errors
    };
    fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));

    const hdr = [
        'run_id', 'suite', 'corridor', 'method', 'selective_dup', 'seed', 'kill_gw', 'tau_stale_ms',
        'valid', 'invalid_reason', 'counter_reset', 'missing_ticks', 'invalid_rssi_rows',
        'route_chain', 'handovers', 'packets_in', 'packets_unique', 'duplicate_packets', 'plr_pct',
        'proxy_radio_drop_plr_pct', 'plr_method', 'tx_orig_delta', 'tx_fwd_delta', 'tx_drop_delta', 'tx_dup_delta',
        'overhead_denominator', 'overhead_pct', 'mean_gap_ms', 'p95_gap_ms', 'max_gap_ms', 'max_unique_gap_ms',
        'gaps_over_200ms', 'uplink_sent', 'uplink_acked', 'uplink_accepted', 'uplink_rejected',
        'uplink_ack_pct', 'uplink_accept_pct', 'uplink_rtt_mean_ms', 'proxy_rlf', 'proxy_rlf_ticks',
        'serving_nlos_ticks', 'proxy_total_ticks', 'dup_active_ticks', 'route_switch_latency_ms', 'service_recovery_gap_ms'
    ];
    const lines = [hdr.join(',')];
    for (const r of results) {
        lines.push([
            r.runId, r.suite, r.corridor, r.method, r.selectiveDup ? 1 : 0, r.seed, r.killGw || '', r.tauStaleMs,
            r.valid ? 1 : 0, r.invalidReason || '', r.counterResetDetected ? 1 : 0, r.missingTickCount ?? '', r.invalidRssiRows ?? '',
            `"${r.routeChain}"`, r.handovers, r.packetsIn, r.packetsUnique, r.duplicatePackets, r.plrPct ?? '',
            r.proxyRadioDropPlrPct ?? '', r.plrMeasurementMethod || '', r.txOrigDelta ?? '', r.txFwdDelta ?? '',
            r.txDropDelta ?? '', r.txDupDelta ?? '', r.overheadDenominator || '', r.overheadPct ?? '',
            r.meanGapMs ?? '', r.p95GapMs ?? '', r.maxGapMs ?? '', r.maxUniqueGapMs ?? '',
            r.gapsOver200ms ?? '', r.uplinkCmdsSent ?? '', r.uplinkAcksReceived ?? '', r.uplinkAcksAccepted ?? '', r.uplinkAcksRejected ?? '',
            r.uplinkAckRatePct ?? '', r.uplinkAcceptRatePct ?? '', r.uplinkRttMeanMs ?? '', r.proxyRlfOccurred ? 1 : 0, r.proxyRlfTicks ?? '',
            r.servingNlosTicks ?? '', r.proxyTotalTicks ?? '', r.dupActiveTicks ?? '',
            r.routeSwitchLatencyMs ?? '', r.serviceRecoveryGapMs ?? ''
        ].join(','));
    }
    fs.writeFileSync(path.join(outDir, 'flights.csv'), lines.join('\n') + '\n');
}

async function main() {
    const opts = parseCliArgs();
    const outDir = makeOutDir();
    const git = getGitInfo();
    const cases = [];

    if (opts.only === 'all' || opts.only === 'nlos') {
        // Corridor 1: NLOS_West22m (serving GW A blocked by 22m building_central_west) - paired seeds 2001..2000+N
        for (let i = 0; i < opts.nNlos; i++) {
            const seed = 2001 + i;
            cases.push({
                runId: `N1_A3_s${seed}`, suite: 'NLOS_West22m_A3', corridor: 'NLOS_West22m',
                method: 'rssi', selectiveDup: false, hValue: TUNED_A3_H, tttMs: TUNED_A3_TTT,
                initialGateway: 'A', seed, speed: 5, waypoints: NLOS_NORTH_A_WPS, holdAtEnd: true
            });
            cases.push({
                runId: `N1_A3SR_s${seed}`, suite: 'NLOS_West22m_A3SR', corridor: 'NLOS_West22m',
                method: 'rssi', selectiveDup: true, hValue: TUNED_A3_H, tttMs: TUNED_A3_TTT,
                initialGateway: 'A', seed, speed: 5, waypoints: NLOS_NORTH_A_WPS, holdAtEnd: true
            });
        }
        // Corridor 2: NLOS_North12m (serving GW B blocked by 12m building_north_mid_east) - paired seeds 3001..3000+N
        for (let i = 0; i < opts.nNlos; i++) {
            const seed = 3001 + i;
            cases.push({
                runId: `N2_A3_s${seed}`, suite: 'NLOS_North12m_A3', corridor: 'NLOS_North12m',
                method: 'rssi', selectiveDup: false, hValue: TUNED_A3_H, tttMs: TUNED_A3_TTT,
                initialGateway: 'A', seed, speed: 5, waypoints: NLOS_NORTH_B_WPS, holdAtEnd: true
            });
            cases.push({
                runId: `N2_A3SR_s${seed}`, suite: 'NLOS_North12m_A3SR', corridor: 'NLOS_North12m',
                method: 'rssi', selectiveDup: true, hValue: TUNED_A3_H, tttMs: TUNED_A3_TTT,
                initialGateway: 'A', seed, speed: 5, waypoints: NLOS_NORTH_B_WPS, holdAtEnd: true
            });
        }
    }

    if (opts.only === 'all' || opts.only === 'failover') {
        // Multi-GW Failover at tau_stale = 1000 ms across GW A, GW B, GW C
        for (let i = 0; i < opts.nFailover; i++) {
            const seed = 4001 + i;
            cases.push({
                runId: `FO_GWA_1000_s${seed}`, suite: 'FAILOVER_GWA_1000', corridor: 'Failover_A',
                method: 'rssi', selectiveDup: false, hValue: TUNED_A3_H, tttMs: TUNED_A3_TTT,
                tauStaleMs: 1000, killGw: 'A', initialGateway: 'A', seed, speed: 5,
                waypoints: FAILOVER_A_WPS, failoverTriggerPoint: [22, 5, 3.5], holdAtEnd: true
            });
            cases.push({
                runId: `FO_GWB_1000_s${seed}`, suite: 'FAILOVER_GWB_1000', corridor: 'Failover_B',
                method: 'rssi', selectiveDup: false, hValue: TUNED_A3_H, tttMs: TUNED_A3_TTT,
                tauStaleMs: 1000, killGw: 'B', initialGateway: 'B', seed, speed: 5,
                waypoints: FAILOVER_B_WPS, failoverTriggerPoint: [38, 5, 3.5], holdAtEnd: true
            });
            cases.push({
                runId: `FO_GWC_1000_s${seed}`, suite: 'FAILOVER_GWC_1000', corridor: 'Failover_C',
                method: 'rssi', selectiveDup: false, hValue: TUNED_A3_H, tttMs: TUNED_A3_TTT,
                tauStaleMs: 1000, killGw: 'C', initialGateway: 'A', seed, speed: 5,
                waypoints: FAILOVER_C_WPS, failoverTriggerPoint: [30, -28, 3.5], holdAtEnd: true
            });
        }
    }

    // Last flight returns to launch and lands cleanly
    if (cases.length > 0) cases[cases.length - 1].holdAtEnd = false;

    console.log(`Starting Live PX4 SITL IEEE Revision Suite (${cases.length} flights) -> ${outDir}`);
    killProxyAndCentral();
    killAllGateways();
    await sleep(600);
    const gws = startGateways(outDir, 'main');
    await sleep(2200);

    const results = [];
    const errors = [];
    try {
        for (let idx = 0; idx < cases.length; idx++) {
            const tc = cases[idx];
            console.log(`\n[PROGRESS ${idx + 1}/${cases.length}]`);
            try {
                const r = await runSingleFlight(outDir, gws, tc);
                results.push(r);
            } catch (err) {
                console.error(`[ERROR] ${tc.runId}: ${err.message}`);
                errors.push({ runId: tc.runId, suite: tc.suite, seed: tc.seed, error: err.message });
                killAllGateways();
                await sleep(500);
                const fresh = startGateways(outDir, `recover_${tc.runId}`);
                gws.A = fresh.A; gws.B = fresh.B; gws.C = fresh.C;
                await sleep(1800);
            }
            saveIncremental(outDir, git, opts, results, errors);
        }
    } finally {
        killProxyAndCentral();
        killAllGateways();
        for (const g of Object.values(gws)) {
            try { fs.closeSync(g.fd); } catch (_) {}
        }
    }

    fs.writeFileSync(path.join(ROOT, 'results', 'latest_sitl.json'), JSON.stringify({
        dir: path.relative(ROOT, outDir),
        summaryPath: path.relative(ROOT, path.join(outDir, 'summary.json')),
        flightsCsvPath: path.relative(ROOT, path.join(outDir, 'flights.csv')),
        generatedAt: new Date().toISOString(),
        git
    }, null, 2));

    console.log(`\nALL DONE. Completed ${results.length}/${cases.length} flights (errors=${errors.length}) -> ${outDir}`);
}

if (require.main === module) {
    main().catch(err => {
        console.error(err);
        process.exit(1);
    });
} else {
    module.exports = { analyzeProxyCsv };
}
