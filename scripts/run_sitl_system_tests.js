#!/usr/bin/env node
'use strict';

/**
 * End-to-End Live PX4 SITL System Benchmark Suite (Tests 2, 3, and 4)
 *
 * Measures REAL end-to-end MAVLink v2 traffic through:
 *   PX4 SITL + Gazebo (map_PBL3) <-> udp_proxy.exe (signal-only RLF, 3D NLoS)
 *     <-> 3x gateway.exe (A, B, C) <-> central.exe (with failover) <-> fly_mission.py
 *
 * Suites:
 *   - Test 2 & 3 (Handover Continuity, Duplicates, Uplink COMMAND_ACK Rate & Latency):
 *       * RSSI_A3 (default: H=2.31 dB, TTT=0 ms): 5 flights (seeds 1001..1005) on K3 (5 m/s, 3D NLoS)
 *       * SAW     (comparison: H=0.2065, TTT=100 ms): 5 flights (seeds 1001..1005) on K3 (5 m/s, 3D NLoS)
 *   - Test 4 (Mid-Flight Gateway Crash Failover):
 *       * FAILOVER_RSSI_A3: 3 flights (seeds 1001..1003) on [[5,5,10],[50,5,10]] (5 m/s),
 *         hard-killing gateway_a.exe when UAV crosses x >= 22 m (inside A-B overlap while on A).
 *
 * Writes ALL raw logs/CSVs/JSON/report.md to a fresh timestamped directory under docs/ketqua/handover/.
 */

const fs = require('node:fs');
const path = require('node:path');
const { spawn, execSync, execFileSync } = require('node:child_process');
const { analyzeProxyCsv } = require('./run_sitl_ieee_revision.js');

const ROOT = path.resolve(__dirname, '..');
const LIVE_PROXY_METRICS_DIR = path.join(ROOT, 'out', 'proxy_metrics');
const K3_WAYPOINTS = [[5, -15, 10], [55, -15, 10]];
const FAILOVER_WAYPOINTS = [[5, 5, 10], [50, 5, 10]];

// Frozen Table V tuned parameters (aligned with 89-flight NLoS/failover suite & Monte Carlo)
const TUNED_A3_H = 2.5401;
const TUNED_A3_TTT = 0;
const TUNED_SAW_H = 0.2030;
const TUNED_SAW_TTT = 0;

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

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
    const dir = path.join(ROOT, 'results', `exp_sitl_sys_unified_${ts}`);
    fs.mkdirSync(dir, { recursive: true });
    return dir;
}

function killPattern(pat) {
    try { execFileSync('pkill', ['-9', '-f', pat], { stdio: 'ignore' }); } catch (_) {}
}

function killProxyAndCentral() {
    killPattern('bin/central\\.exe');
    killPattern('bin/udp_proxy\\.exe');
}

function killAllGateways() {
    killPattern('bin/gateway\\.exe');
}

function spawnWine(exeRel, args, logPath) {
    const fd = fs.openSync(logPath, 'w');
    const proc = spawn('wine', [path.join(ROOT, exeRel), ...args], {
        cwd: ROOT,
        stdio: ['ignore', fd, fd]
    });
    return { proc, fd };
}

function startGateways(outDir, suffix = 'init') {
    const gws = {};
    for (const id of ['a', 'b', 'c']) {
        const cfg = path.join(ROOT, 'config', 'gateways', `gateway_${id}.json`);
        const logPath = path.join(outDir, `gateway_${id}_${suffix}.log`);
        gws[id.toUpperCase()] = spawnWine('bin/gateway.exe', ['--config', cfg], logPath);
    }
    return gws;
}

function parseTraceWithTimestamps(tracePath, maxElapsedMs) {
    if (!fs.existsSync(tracePath)) return { handovers: 0, routeChain: 'A', events: [] };
    const lines = fs.readFileSync(tracePath, 'utf8').trim().split(/\r?\n/).slice(1).filter(Boolean);
    const acks = [];
    const events = [];
    let baseSteadyUs = null;
    for (const line of lines) {
        const cols = line.split(',');
        if (cols.length >= 4 && ['telemetry', 'request', 'requested', 'confirmed'].includes(cols[0])) {
            const steadyUs = Number(cols[1]) || 0;
            if (baseSteadyUs === null) baseSteadyUs = steadyUs;
            const elapsedMs = (steadyUs - baseSteadyUs) / 1000.0;
            if (maxElapsedMs !== null && elapsedMs > maxElapsedMs) continue;
            if (cols[0] === 'confirmed') {
                acks.push(cols[3]);
                events.push({ type: 'confirmed', elapsedMs: Number(elapsedMs.toFixed(1)), gw: cols[3] });
            } else if (cols[0] === 'request' || cols[0] === 'requested') {
                events.push({ type: 'request', elapsedMs: Number(elapsedMs.toFixed(1)), gw: cols[3] });
            }
        }
    }
    return { handovers: acks.length, routeChain: ['A', ...acks].join(' -> '), events };
}

// Uses shared audited analyzeProxyCsv imported from run_sitl_ieee_revision.js

async function runSingleFlight(outDir, gws, tc) {
    console.log(`\n============================================================`);
    console.log(`[SITL SYS] ${tc.runId} (method=${tc.method}, seed=${tc.seed}, failover=${Boolean(tc.failoverTriggerX)})`);
    console.log(`============================================================`);

    const workDir = path.join(outDir, '_cfg_' + tc.runId);
    fs.mkdirSync(workDir, { recursive: true });
    fs.mkdirSync(LIVE_PROXY_METRICS_DIR, { recursive: true });
    const relToRoot = path.relative(workDir, ROOT).replace(/\\/g, '/');

    // Prepare signal-only RLF proxy config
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
    runProxy.logging.directory = `${relToRoot}/logs/proxy`;
    runProxy.logging.metrics_directory = `${relToRoot}/out/proxy_metrics`;
    const proxyCfgPath = path.join(workDir, 'proxy.json');
    fs.writeFileSync(proxyCfgPath, JSON.stringify(runProxy, null, 2));

    // Prepare Central config (RSSI A3 default OR SAW comparison, skip=false, attt=false)
    const baseCentral = JSON.parse(fs.readFileSync(path.join(ROOT, 'config', 'central.json'), 'utf8'));
    const runCentral = JSON.parse(JSON.stringify(baseCentral));
    runCentral.handover.mode = tc.method;
    runCentral.handover.initial_gateway = 'A';
    if (tc.method === 'rssi') {
        // central.cpp reads handover.automatic when mode == "rssi"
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
    await sleep(600);

    const existingCsvs = new Set(fs.readdirSync(LIVE_PROXY_METRICS_DIR).filter(f => f.endsWith('.csv')));
    const central = spawnWine('bin/central.exe', ['--config', centralCfgPath], path.join(outDir, `central_${tc.runId}.log`));
    await sleep(2500);
    const proxy = spawnWine('bin/udp_proxy.exe', ['--config', proxyCfgPath, '--gateway', 'A'], path.join(outDir, `proxy_${tc.runId}.log`));
    const proxyStartMs = Date.now();
    await sleep(2500);

    let missionStartMs = null;
    let missionEndMs = null;
    let failoverKillMs = null;
    let gwAKilled = false;

    const flyArgs = [
        path.join(ROOT, 'scripts', 'fly_mission.py'),
        '--host', '127.0.0.1',
        '--port', '5760',
        '--speed', String(tc.speed),
        '--waypoints', JSON.stringify(tc.waypoints),
        '--proxy-config', proxyCfgPath,
        '--timeout', '95',
        '--probe-uplink-hz', '2.0'
    ];
    if (tc.failoverTriggerX !== null && tc.failoverTriggerX !== undefined) {
        flyArgs.push('--failover-trigger-x', String(tc.failoverTriggerX));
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
                    console.log(`  -> MISSION_START`);
                }
                if (line.includes('EVENT:FAILOVER_TRIGGER') && !gwAKilled) {
                    gwAKilled = true;
                    failoverKillMs = Date.now();
                    console.log(`  -> ${line.trim()} | KILLING GATEWAY A NOW!`);
                    try { gws.A.proc.kill('SIGKILL'); } catch (_) {}
                    try { execFileSync('pkill', ['-9', '-f', 'gateway_a\\.json'], { stdio: 'ignore' }); } catch (_) {}
                }
                if (line.includes('EVENT:MISSION_END')) {
                    missionEndMs = Date.now();
                    console.log(`  -> MISSION_END`);
                    if (gwAKilled) {
                        // Restart Gateway A cleanly so RTL back to (0,0) and next flights succeed
                        console.log(`  -> Restarting Gateway A for RTL & next flight...`);
                        try { fs.closeSync(gws.A.fd); } catch (_) {}
                        gws.A = spawnWine(
                            'bin/gateway.exe',
                            ['--config', path.join(ROOT, 'config', 'gateways', 'gateway_a.json')],
                            path.join(outDir, `gateway_a_after_${tc.runId}.log`)
                        );
                    }
                }
            }
        });
        py.stderr.on('data', d => { errBuf += d.toString(); });
        py.on('error', reject);
        py.on('close', code => {
            if (code !== 0) {
                reject(new Error(`fly_mission.py failed (code=${code}): ${errBuf || outBuf}`));
                return;
            }
            const jsonLine = outBuf.trim().split(/\r?\n/).reverse().find(l => l.trim().startsWith('{'));
            if (!jsonLine) {
                reject(new Error(`No JSON output from fly_mission.py: ${outBuf}`));
                return;
            }
            resolve(JSON.parse(jsonLine));
        });
    }).finally(async () => {
        try { proxy.proc.kill('SIGTERM'); } catch (_) {}
        try { central.proc.kill('SIGTERM'); } catch (_) {}
        await sleep(500);
        killProxyAndCentral();
        try { fs.closeSync(proxy.fd); } catch (_) {}
        try { fs.closeSync(central.fd); } catch (_) {}
    });

    await sleep(600);
    const newCsvs = fs.readdirSync(LIVE_PROXY_METRICS_DIR).filter(f => f.endsWith('.csv') && !existingCsvs.has(f));
    let archivedCsv = null;
    if (newCsvs.length) {
        newCsvs.sort();
        const src = path.join(LIVE_PROXY_METRICS_DIR, newCsvs[newCsvs.length - 1]);
        archivedCsv = path.join(outDir, `proxy_metrics_${tc.runId}.csv`);
        fs.copyFileSync(src, archivedCsv);
    }

    const proxyInfo = analyzeProxyCsv(archivedCsv, missionStartMs, missionEndMs);

    // For failover runs, compute exact recovery time from proxy_metrics CSV (`unix_ms` column)
    let failoverRecoveryMs = null;
    if (failoverKillMs !== null && archivedCsv && fs.existsSync(archivedCsv)) {
        const lines = fs.readFileSync(archivedCsv, 'utf8').trim().split(/\r?\n/);
        const hdr = lines[0].split(',');
        const iUnix = hdr.indexOf('unix_ms');
        const iGw = hdr.indexOf('gateway_id');
        const iSel = hdr.indexOf('selected');
        for (let i = 1; i < lines.length; i++) {
            const c = lines[i].split(',');
            const uMs = Number(c[iUnix]);
            const gw = (c[iGw] || '').replace(/"/g, '');
            if (Number.isFinite(uMs) && uMs >= failoverKillMs && c[iSel] === '1' && gw !== 'A') {
                failoverRecoveryMs = uMs - failoverKillMs;
                break;
            }
        }
    }

    // Remove temporary config folder
    fs.rmSync(workDir, { recursive: true, force: true });

    const sourceDenom = (proxyInfo.valid && !proxyInfo.counterResetDetected && proxyInfo.txOrigDelta > 0)
        ? proxyInfo.txOrigDelta : null;
    const proxyRadioDropPlrPct = (proxyInfo.valid && sourceDenom && proxyInfo.txDropDelta !== null)
        ? Number(((proxyInfo.txDropDelta / sourceDenom) * 100).toFixed(2)) : null;

    const rec = {
        runId: tc.runId,
        suite: tc.suite,
        method: tc.method,
        hValue: tc.hValue,
        tttMs: tc.tttMs,
        seed: tc.seed,
        speed: tc.speed,
        failoverTriggerX: tc.failoverTriggerX ?? null,
        valid: proxyInfo.valid,
        invalidReason: proxyInfo.reason,
        counterResetDetected: proxyInfo.counterResetDetected,
        missingTickCount: proxyInfo.missingTickCount,
        invalidRssiRows: proxyInfo.invalidRssiRows,
        routeChain: proxyInfo.routeChain,
        handovers: proxyInfo.handovers,
        ...flyResult,
        proxyRlfOccurred: proxyInfo.rlfOccurred,
        proxyRlfTicks: proxyInfo.rlfTicks,
        proxyTotalTicks: proxyInfo.totalTicks,
        servingNlosTicks: proxyInfo.servingNlosTicks,
        txOrigDelta: proxyInfo.txOrigDelta,
        txFwdDelta: proxyInfo.txFwdDelta,
        txDropDelta: proxyInfo.txDropDelta,
        txDupDelta: proxyInfo.txDupDelta,
        proxyRadioDropPlrPct,
        plrMeasurementMethod: proxyRadioDropPlrPct !== null ? 'proxy_radio_drop_counter' : 'mavlink_8bit_seq_estimate',
        overheadDenominator: sourceDenom ? 'proxy_tx_orig_total' : 'gcs_packets_in_seq_estimate',
        avgRssiDbm: proxyInfo.avgRssiDbm,
        failoverRecoveryMs,
        routeSwitchLatencyMs: failoverRecoveryMs,
        serviceRecoveryGapMs: flyResult.failoverMaxGapMs ?? null
    };

    console.log(
        `  [RESULT] ${rec.runId}: chain="${rec.routeChain}", HO=${rec.handovers}, ` +
        `PLR=${rec.plrPct}%, Dup=${rec.duplicatePackets} (${rec.duplicatePct}%), ` +
        `MaxGap=${rec.maxGapMs}ms, UplinkACK=${rec.uplinkAckRatePct}% (${rec.uplinkAcksReceived}/${rec.uplinkCmdsSent}, ` +
        `RTT=${rec.uplinkRttMeanMs}ms / p95=${rec.uplinkRttP95Ms}ms)` +
        (failoverRecoveryMs !== null ? `, FailoverSwitch=${failoverRecoveryMs}ms, FailoverGap=${rec.failoverMaxGapMs}ms` : '')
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

async function main() {
    const outDir = makeOutDir();
    const git = getGitInfo();

    const cases = [];
    // Suite 1 (Tests 2 & 3): RSSI_A3 (5 flights) vs SAW (5 flights) on LoS corridor 5 m/s (frozen Table V params)
    for (const seed of [1001, 1002, 1003, 1004, 1005]) {
        cases.push({
            runId: `T23_RSSI_A3_s${seed}`,
            suite: 'T23_RSSI_A3',
            method: 'rssi',
            hValue: TUNED_A3_H,
            tttMs: TUNED_A3_TTT,
            seed,
            speed: 5,
            waypoints: K3_WAYPOINTS
        });
    }
    for (const seed of [1001, 1002, 1003, 1004, 1005]) {
        cases.push({
            runId: `T23_SAW_s${seed}`,
            suite: 'T23_SAW',
            method: 'saw',
            hValue: TUNED_SAW_H,
            tttMs: TUNED_SAW_TTT,
            seed,
            speed: 5,
            waypoints: K3_WAYPOINTS
        });
    }
    // Suite 2 (Test 4): Mid-flight Gateway A crash failover at tau_stale=1500 ms (frozen Table V RSSI A3 params)
    for (const seed of [1001, 1002, 1003]) {
        cases.push({
            runId: `T4_FAILOVER_RSSI_s${seed}`,
            suite: 'T4_FAILOVER_RSSI',
            method: 'rssi',
            hValue: TUNED_A3_H,
            tttMs: TUNED_A3_TTT,
            seed,
            speed: 5,
            waypoints: FAILOVER_WAYPOINTS,
            failoverTriggerX: 22.0
        });
    }

    killProxyAndCentral();
    killAllGateways();
    await sleep(800);
    const gws = startGateways(outDir, 'main');
    await sleep(2500);

    const results = [];
    const errors = [];
    try {
        for (const tc of cases) {
            try {
                const r = await runSingleFlight(outDir, gws, tc);
                results.push(r);
            } catch (err) {
                console.error(`[ERROR] ${tc.runId}: ${err.message}`);
                errors.push({ runId: tc.runId, suite: tc.suite, seed: tc.seed, error: err.message });
                // Ensure Gateway A is alive if an error occurred during failover
                killAllGateways();
                await sleep(500);
                const fresh = startGateways(outDir, `recover_${tc.runId}`);
                gws.A = fresh.A; gws.B = fresh.B; gws.C = fresh.C;
                await sleep(2000);
            }
        }
    } finally {
        killProxyAndCentral();
        killAllGateways();
        for (const g of Object.values(gws)) {
            try { fs.closeSync(g.fd); } catch (_) {}
        }
    }

    // Aggregate per suite
    const suites = {};
    for (const sName of ['T23_RSSI_A3', 'T23_SAW', 'T4_FAILOVER_RSSI']) {
        const rows = results.filter(r => r.suite === sName);
        suites[sName] = {
            completed: rows.length,
            failed: errors.filter(e => e.suite === sName).length,
            handovers: meanStd(rows.map(r => r.handovers)),
            plrPct: meanStd(rows.map(r => r.plrPct)),
            duplicatePackets: meanStd(rows.map(r => r.duplicatePackets)),
            duplicatePct: meanStd(rows.map(r => r.duplicatePct)),
            meanGapMs: meanStd(rows.map(r => r.meanGapMs)),
            p95GapMs: meanStd(rows.map(r => r.p95GapMs)),
            maxGapMs: meanStd(rows.map(r => r.maxGapMs)),
            uplinkAckRatePct: meanStd(rows.map(r => r.uplinkAckRatePct)),
            uplinkRttMeanMs: meanStd(rows.map(r => r.uplinkRttMeanMs)),
            uplinkRttP95Ms: meanStd(rows.map(r => r.uplinkRttP95Ms)),
            failoverRecoveryMs: meanStd(rows.map(r => r.failoverRecoveryMs)),
            failoverMaxGapMs: meanStd(rows.map(r => r.failoverMaxGapMs)),
            proxyRlfFlights: rows.filter(r => r.proxyRlfOccurred).length
        };
    }

    const summary = {
        test: 'sitl_system_tests_2_3_4',
        type: 'measured (live PX4 SITL + Gazebo map_PBL3 + C++ Proxy/Gateway/Central)',
        git,
        command: 'node scripts/run_sitl_system_tests.js',
        rlfConfig: { mode: 'signal', qOutDbm: -75.0, qInDbm: -73.0, n310: 3, n311: 1 },
        suites,
        results,
        errors
    };

    const csvHdr = [
        'run_id', 'suite', 'method', 'h_value', 'ttt_ms', 'seed', 'valid', 'invalid_reason', 'counter_reset', 'missing_ticks',
        'route_chain', 'handovers', 'packets_in', 'packets_unique', 'duplicate_packets', 'duplicate_pct', 'plr_pct',
        'proxy_radio_drop_plr_pct', 'plr_method', 'tx_orig_delta', 'tx_fwd_delta', 'tx_drop_delta', 'tx_dup_delta',
        'mean_gap_ms', 'p95_gap_ms', 'max_gap_ms', 'max_unique_gap_ms', 'gaps_over_200ms', 'gaps_over_500ms',
        'uplink_sent', 'uplink_acked', 'uplink_accepted', 'uplink_rejected', 'uplink_ack_pct', 'uplink_accept_pct',
        'uplink_rtt_mean_ms', 'uplink_rtt_p95_ms', 'uplink_rtt_max_ms',
        'proxy_rlf', 'serving_nlos_ticks', 'avg_rssi_dbm', 'route_switch_latency_ms', 'service_recovery_gap_ms'
    ];
    const csvLines = [csvHdr.join(',')];
    for (const r of results) {
        csvLines.push([
            r.runId, r.suite, r.method, r.hValue, r.tttMs, r.seed, r.valid ? 1 : 0, r.invalidReason || '', r.counterResetDetected ? 1 : 0, r.missingTickCount ?? '',
            `"${r.routeChain}"`, r.handovers, r.packetsIn, r.packetsUnique, r.duplicatePackets, r.duplicatePct, r.plrPct,
            r.proxyRadioDropPlrPct ?? '', r.plrMeasurementMethod || '', r.txOrigDelta ?? '', r.txFwdDelta ?? '', r.txDropDelta ?? '', r.txDupDelta ?? '',
            r.meanGapMs, r.p95GapMs, r.maxGapMs, r.maxUniqueGapMs ?? '', r.gapsOver200ms, r.gapsOver500ms,
            r.uplinkCmdsSent, r.uplinkAcksReceived, r.uplinkAcksAccepted ?? '', r.uplinkAcksRejected ?? '', r.uplinkAckRatePct ?? '', r.uplinkAcceptRatePct ?? '',
            r.uplinkRttMeanMs ?? '', r.uplinkRttP95Ms ?? '', r.uplinkRttMaxMs ?? '',
            r.proxyRlfOccurred ? 1 : 0, r.servingNlosTicks ?? '', r.avgRssiDbm ?? '', r.routeSwitchLatencyMs ?? '', r.serviceRecoveryGapMs ?? ''
        ].join(','));
    }

    fs.writeFileSync(path.join(outDir, 'flights.csv'), csvLines.join('\n') + '\n');
    fs.writeFileSync(path.join(outDir, 'summary.json'), JSON.stringify(summary, null, 2));
    fs.writeFileSync(path.join(ROOT, 'results', 'latest_sitl_los.json'), JSON.stringify({
        updatedAt: new Date().toISOString(),
        dir: path.relative(ROOT, outDir),
        summaryPath: path.relative(ROOT, path.join(outDir, 'summary.json'))
    }, null, 2) + '\n');
    fs.writeFileSync(path.join(outDir, 'manifest.json'), JSON.stringify({
        test: summary.test,
        createdAt: new Date().toISOString(),
        git,
        command: summary.command,
        completedFlights: results.length,
        failedFlights: errors.length,
        files: ['manifest.json', 'summary.json', 'flights.csv', 'report.md']
    }, null, 2));

    const md = [];
    md.push(`# Live PX4 SITL System Benchmark — Tests 2, 3, and 4`);
    md.push(`- Commit: \`${git.commit}\` (dirty=${git.dirty}) | Command: \`${summary.command}\``);
    md.push(`- Proxy RLF: Signal-only \`Q_out=-75 dBm, Q_in=-73 dBm, N310=3, N311=1\` + 3D NLoS (\`map_PBL3.sdf\`)`);
    md.push(`- Completed: \`${results.length}/${cases.length}\` flights | Failed: \`${errors.length}\``);
    md.push(`\n## Suite Summary (Mean ± SD)`);
    md.push(`| Suite | Flights | HO | PLR (%) | Duplicates | Max Gap (ms) | Uplink ACK (%) | Uplink RTT (ms) | Failover Switch (ms) | Failover Gap (ms) | Proxy RLF |`);
    md.push(`|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|`);
    const fmtMS = (o) => o.n ? `${o.mean} ± ${o.std}` : '—';
    for (const [k, s] of Object.entries(suites)) {
        md.push(`| ${k} | ${s.completed}/${s.completed + s.failed} | ${fmtMS(s.handovers)} | ${fmtMS(s.plrPct)} | ${fmtMS(s.duplicatePackets)} | ${fmtMS(s.maxGapMs)} | ${fmtMS(s.uplinkAckRatePct)} | ${fmtMS(s.uplinkRttMeanMs)} | ${fmtMS(s.failoverRecoveryMs)} | ${fmtMS(s.failoverMaxGapMs)} | ${s.proxyRlfFlights}/${s.completed} |`);
    }
    md.push(`\n## Per-Flight Measurements`);
    md.push(`| Run | Chain | HO | PLR (%) | Dup | MaxGap (ms) | Uplink ACK | Uplink RTT mean/p95 (ms) | Failover Switch / Gap (ms) | Proxy RLF |`);
    md.push(`|---|---|---:|---:|---:|---:|---:|---|---|---|`);
    for (const r of results) {
        md.push(`| ${r.runId} | ${r.routeChain} | ${r.handovers} | ${r.plrPct}% | ${r.duplicatePackets} | ${r.maxGapMs} | ${r.uplinkAckRatePct}% (${r.uplinkAcksReceived}/${r.uplinkCmdsSent}) | ${r.uplinkRttMeanMs} / ${r.uplinkRttP95Ms} | ${r.failoverRecoveryMs ?? '—'} / ${r.failoverMaxGapMs ?? '—'} | ${r.proxyRlfOccurred ? 'YES' : 'NO'} |`);
    }
    if (errors.length) {
        md.push(`\n## Failed Flights (Reported Transparently)`);
        for (const e of errors) md.push(`- \`${e.runId}\`: ${e.error}`);
    }
    fs.writeFileSync(path.join(outDir, 'report.md'), md.join('\n') + '\n');
    console.log(`\nSITL_SYS_OUT_DIR=${outDir}`);
    console.log(md.join('\n'));
}

main().catch(err => {
    console.error('[FATAL]', err);
    killProxyAndCentral();
    killAllGateways();
    process.exit(1);
});
