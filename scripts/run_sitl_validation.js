#!/usr/bin/env node
'use strict';

/**
 * End-to-End PX4 SITL C++ Validation Runner for TABLE VI (ARTS-SAW Paper)
 *
 * Prerequisites before running:
 *   1. PX4 SITL + Gazebo (map_PBL3) running (in pxh>: param set SIM_BAT_DRAIN 3600)
 *   2. 3 Gateways A, B, C running (wine bin/gateway.exe --config config/gateways/gateway_{a,b,c}.json)
 *   3. No external udp_proxy.exe, central.exe, or QGroundControl running
 *   4. (Optional) Node-RED open on Network Monitoring to capture live Fig. 5 screenshot
 *
 * Usage:
 *   node scripts/run_sitl_validation.js
 *   node scripts/run_sitl_validation.js --only K3_ARTS_SAW
 *   node scripts/run_sitl_validation.js --seed 11
 */

const fs = require('node:fs');
const path = require('node:path');
const { spawn, execFileSync } = require('node:child_process');

const ROOT = path.resolve(__dirname, '..');
const OUT_DIR = path.join(ROOT, 'docs', 'ketqua', 'handover', 'sitl_validation');
const LIVE_PROXY_METRICS_DIR = path.join(ROOT, 'out', 'proxy_metrics');

const K3_WAYPOINTS = [[5, -15, 10], [55, -15, 10]];
const BRIDGE_WAYPOINTS = [[22, -15, 10], [30, -42, 10], [38, -15, 10], [52, -12, 10]];

const VALIDATION_CASES = [
    {
        id: 'K3_SAW',
        latexLabel: 'K3 ($5\\text{ m/s}$) $\\cdot$ SAW',
        waypoints: K3_WAYPOINTS,
        speed: 5,
        method: 'saw',
        hScore: 0.06,
        tttMs: 300,
        skip: false,
        adaptiveTtt: false,
        syntheticLoad: {}
    },
    {
        id: 'K3_ARTS_SAW',
        latexLabel: 'K3 ($5\\text{ m/s}$) $\\cdot$ ARTS-SAW',
        waypoints: K3_WAYPOINTS,
        speed: 5,
        method: 'saw',
        hScore: 0.06,
        tttMs: 300,
        skip: true,
        adaptiveTtt: true,
        syntheticLoad: {}
    },
    {
        id: 'K4_SAW',
        latexLabel: 'K4 ($C=85\\%$) $\\cdot$ SAW',
        waypoints: K3_WAYPOINTS,
        speed: 5,
        method: 'saw',
        hScore: 0.06,
        tttMs: 300,
        skip: false,
        adaptiveTtt: false,
        syntheticLoad: { A: 0.05, B: 0.05, C: 0.85 }
    },
    {
        id: 'K4_ARTS_SAW',
        latexLabel: 'K4 ($C=85\\%$) $\\cdot$ ARTS-SAW',
        waypoints: K3_WAYPOINTS,
        speed: 5,
        method: 'saw',
        hScore: 0.06,
        tttMs: 300,
        skip: true,
        adaptiveTtt: true,
        syntheticLoad: { A: 0.05, B: 0.05, C: 0.85 }
    },
    {
        id: 'BRIDGE_ARTS_SAW',
        latexLabel: 'Safety Bridge ($C$ req.)',
        waypoints: BRIDGE_WAYPOINTS,
        speed: 5,
        method: 'saw',
        hScore: 0.06,
        tttMs: 300,
        skip: true,
        adaptiveTtt: true,
        syntheticLoad: {}
    }
];

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

function parseArgs(argv) {
    const out = { only: null, seed: 11 };
    for (let i = 2; i < argv.length; i++) {
        if (argv[i] === '--only' && argv[i + 1]) out.only = argv[++i];
        else if (argv[i] === '--seed' && argv[i + 1]) out.seed = Number(argv[++i]) || 11;
    }
    return out;
}

function killProxyAndCentral() {
    if (process.platform === 'win32') {
        try { execFileSync('taskkill', ['/F', '/IM', 'central.exe'], { stdio: 'ignore' }); } catch (_) {}
        try { execFileSync('taskkill', ['/F', '/IM', 'udp_proxy.exe'], { stdio: 'ignore' }); } catch (_) {}
    } else {
        try { execFileSync('pkill', ['-f', 'bin/central\\.exe'], { stdio: 'ignore' }); } catch (_) {}
        try { execFileSync('pkill', ['-x', 'central.exe'], { stdio: 'ignore' }); } catch (_) {}
        try { execFileSync('pkill', ['-f', 'bin/udp_proxy\\.exe'], { stdio: 'ignore' }); } catch (_) {}
        try { execFileSync('pkill', ['-x', 'udp_proxy.exe'], { stdio: 'ignore' }); } catch (_) {}
    }
}

function spawnExe(exePath, args, opts) {
    return process.platform === 'win32'
        ? spawn(exePath, args, opts)
        : spawn('wine', [exePath, ...args], opts);
}

function parseTrace(tracePath, maxElapsedMs) {
    if (!fs.existsSync(tracePath)) return { handovers: 0, routeChain: 'A' };
    const lines = fs.readFileSync(tracePath, 'utf8').trim().split(/\r?\n/).slice(1).filter(Boolean);
    const acks = [];
    let baseSteadyUs = null;
    for (const line of lines) {
        const cols = line.split(',');
        if (cols.length >= 4 && (cols[0] === 'telemetry' || cols[0] === 'confirmed' || cols[0] === 'requested')) {
            const steadyUs = Number(cols[1]) || 0;
            if (baseSteadyUs === null) baseSteadyUs = steadyUs;
            const elapsedMs = (steadyUs - baseSteadyUs) / 1000.0;
            if (maxElapsedMs !== null && elapsedMs > maxElapsedMs) continue;
            if (cols[0] === 'confirmed') acks.push(cols[3]);
        }
    }
    return { handovers: acks.length, routeChain: ['A', ...acks].join(' -> ') };
}

function analyzeProxyCsv(csvPath, startMs, endMs, syntheticLoad) {
    if (!csvPath || !fs.existsSync(csvPath)) {
        return { rlfPct: 0, unsafeSkipPct: 0, overloadPct: 0, avgRssiDbm: 0 };
    }
    const lines = fs.readFileSync(csvPath, 'utf8').trim().split(/\r?\n/);
    if (lines.length < 2) return { rlfPct: 0, unsafeSkipPct: 0, overloadPct: 0, avgRssiDbm: 0 };
    const hdr = lines[0].split(',');
    const iElapsed = hdr.indexOf('elapsed_ms');
    const iPos = hdr.indexOf('position_status');
    const iGw = hdr.indexOf('gateway_id');
    const iSel = hdr.indexOf('selected');
    const iIn = hdr.indexOf('in_range');
    const iRssi = hdr.indexOf('rssi_dbm');

    const byTick = new Map();
    for (let i = 1; i < lines.length; i++) {
        const c = lines[i].split(',');
        if (iPos >= 0 && c[iPos] !== 'VALID') continue;
        const ems = Number(c[iElapsed]);
        if (startMs !== null && ems < startMs) continue;
        if (endMs !== null && ems > endMs) continue;
        if (!byTick.has(ems)) byTick.set(ems, []);
        byTick.get(ems).push({
            gw: (c[iGw] || '').replace(/"/g, ''),
            sel: c[iSel] === '1',
            inRange: c[iIn] === '1',
            rssi: Number(c[iRssi])
        });
    }

    let ticks = 0;
    let rlfTicks = 0;
    let avoidableOutageTicks = 0;
    let ovTicks = 0;
    let rssiSum = 0;
    let rssiCnt = 0;
    for (const rows of byTick.values()) {
        const srv = rows.find(r => r.sel);
        if (!srv) continue;
        ticks++;
        const anyOtherInRange = rows.some(r => r.inRange);
        if (!srv.inRange) {
            rlfTicks++;
            if (anyOtherInRange) avoidableOutageTicks++;
        } else {
            if (Number.isFinite(srv.rssi)) { rssiSum += srv.rssi; rssiCnt++; }
            if (syntheticLoad && (syntheticLoad[srv.gw] || 0) >= 0.7) ovTicks++;
        }
    }
    return {
        rlfPct: rlfTicks > 0 ? 100 : 0,
        unsafeSkipPct: ticks > 0 ? Number(((avoidableOutageTicks / ticks) * 100).toFixed(2)) : 0,
        overloadPct: ticks > 0 ? Number(((ovTicks / ticks) * 100).toFixed(2)) : 0,
        avgRssiDbm: rssiCnt > 0 ? Number((rssiSum / rssiCnt).toFixed(2)) : 0
    };
}

async function runCase(tc, seed) {
    console.log(`\n============================================================`);
    console.log(`[SITL VALIDATION] Running ${tc.id} (seed=${seed}, speed=${tc.speed} m/s)`);
    console.log(`============================================================`);

    const workDir = path.join(OUT_DIR, '_tmp_' + tc.id);
    fs.mkdirSync(workDir, { recursive: true });
    fs.mkdirSync(LIVE_PROXY_METRICS_DIR, { recursive: true });
    const relToRoot = path.relative(workDir, ROOT).replace(/\\/g, '/');

    const baseProxy = JSON.parse(fs.readFileSync(path.join(ROOT, 'config', 'proxy.json'), 'utf8'));
    const runProxy = JSON.parse(JSON.stringify(baseProxy));
    runProxy.coverage.zones_file = `${relToRoot}/config/zones.json`;
    runProxy.rssi.random_seed = seed;
    if (runProxy.rssi.dynamic_nlos) {
        runProxy.rssi.dynamic_nlos.enabled = true;
        runProxy.rssi.dynamic_nlos.world_file = `${relToRoot}/simulation/worlds/map_PBL3.sdf`;
    }
    runProxy.logging.directory = `${relToRoot}/logs/proxy`;
    runProxy.logging.metrics_directory = `${relToRoot}/out/proxy_metrics`;
    const proxyCfgPath = path.join(workDir, 'proxy.json');
    fs.writeFileSync(proxyCfgPath, JSON.stringify(runProxy, null, 2));

    const baseCentral = JSON.parse(fs.readFileSync(path.join(ROOT, 'config', 'central.json'), 'utf8'));
    const runCentral = JSON.parse(JSON.stringify(baseCentral));
    runCentral.handover.mode = tc.method;
    runCentral.handover.initial_gateway = 'A';
    runCentral.handover.saw = {
        hysteresis_score: tc.hScore,
        rssi_hysteresis_db: 0,
        time_to_trigger_ms: tc.tttMs,
        minimum_hold_ms: 0
    };
    runCentral.handover.skip_handover = {
        enabled: tc.skip,
        min_residence_s: 6.0,
        alt_rt_ratio: 0.6,
        min_alt_residence_s: 6.0,
        safe_stay_s: 0.8,
        load_weight: 0.5,
        max_alt_load: 0.85
    };
    runCentral.handover.adaptive_ttt = {
        enabled: tc.adaptiveTtt,
        base_ttt_ms: tc.tttMs,
        min_ttt_ms: 100,
        max_ttt_ms: 640,
        ref_rt_s: 6.0
    };
    runCentral.handover.synthetic_load = tc.syntheticLoad || {};
    const tracePath = path.join(OUT_DIR, `handover_trace_${tc.id}.csv`);
    if (fs.existsSync(tracePath)) fs.unlinkSync(tracePath);
    runCentral.logging.directory = `${relToRoot}/logs/central`;
    runCentral.logging.metrics_directory = `${relToRoot}/out/central_metrics`;
    runCentral.logging.handover_trace_file = `../handover_trace_${tc.id}.csv`;
    const centralCfgPath = path.join(workDir, 'central.json');
    fs.writeFileSync(centralCfgPath, JSON.stringify(runCentral, null, 2));

    const proxyLogPath = path.join(OUT_DIR, `proxy_${tc.id}.log`);
    const centralLogPath = path.join(OUT_DIR, `central_${tc.id}.log`);
    const proxyFd = fs.openSync(proxyLogPath, 'w');
    const centralFd = fs.openSync(centralLogPath, 'w');

    let proxyProc = null;
    let centralProc = null;
    let proxyStartMs = 0;
    let centralStartMs = 0;
    let missionStartCentralMs = null;
    let missionEndCentralMs = null;
    let missionStartProxyMs = null;
    let missionEndProxyMs = null;
    let flyStats = null;

    const beforeCsvSet = new Set(
        fs.readdirSync(LIVE_PROXY_METRICS_DIR).filter(f => f.startsWith('proxy_metrics') && f.endsWith('.csv'))
    );

    try {
        killProxyAndCentral();
        await sleep(400);

        proxyStartMs = Date.now();
        proxyProc = spawnExe(path.join(ROOT, 'bin', 'udp_proxy.exe'), ['--config', proxyCfgPath, '--gateway', 'A'], {
            cwd: ROOT,
            stdio: ['ignore', proxyFd, proxyFd]
        });
        await sleep(1200);
        if (proxyProc.exitCode !== null) {
            throw new Error(`udp_proxy.exe exited early (${proxyProc.exitCode}): ${fs.readFileSync(proxyLogPath, 'utf8')}`);
        }

        centralStartMs = Date.now();
        centralProc = spawnExe(path.join(ROOT, 'bin', 'central.exe'), ['--config', centralCfgPath], {
            cwd: ROOT,
            stdio: ['ignore', centralFd, centralFd]
        });
        await sleep(1500);
        if (centralProc.exitCode !== null) {
            throw new Error(`central.exe exited early (${centralProc.exitCode}): ${fs.readFileSync(centralLogPath, 'utf8')}`);
        }

        const totalDist = tc.waypoints.reduce((acc, wp, i) => (
            i === 0 ? 0 : acc + Math.hypot(wp[0] - tc.waypoints[i - 1][0], wp[1] - tc.waypoints[i - 1][1])
        ), 0);
        const timeoutSec = Math.max(90, Math.round((totalDist / tc.speed) * 3) + 35);
        const pyCmd = process.platform === 'win32' ? 'python' : 'python3';

        flyStats = await new Promise((resolve, reject) => {
            const py = spawn(pyCmd, [
                path.join(ROOT, 'scripts', 'fly_mission.py'),
                '--host', '127.0.0.1',
                '--port', String(runCentral.clients?.listen_port || 5760),
                '--speed', String(tc.speed),
                '--waypoints', JSON.stringify(tc.waypoints),
                '--proxy-config', proxyCfgPath,
                '--timeout', String(timeoutSec)
            ], { cwd: ROOT });
            let out = '';
            let err = '';
            py.stdout.on('data', d => {
                const s = d.toString('utf8');
                out += s;
                if (s.includes('EVENT:MISSION_START') && missionStartCentralMs === null) {
                    missionStartCentralMs = Date.now() - centralStartMs;
                    missionStartProxyMs = Date.now() - proxyStartMs;
                    console.log(`  -> MISSION_START (takeoff complete, flying waypoints...)`);
                }
                if (s.includes('EVENT:MISSION_END') && missionEndCentralMs === null) {
                    missionEndCentralMs = Date.now() - centralStartMs;
                    missionEndProxyMs = Date.now() - proxyStartMs;
                    console.log(`  -> MISSION_END (returning to launch & disarming...)`);
                }
            });
            py.stderr.on('data', d => { err += d.toString('utf8'); });
            py.on('close', code => {
                if (code !== 0) return reject(new Error((err || out || `fly_mission.py exited ${code}`).trim()));
                try {
                    const lastLine = out.trim().split(/\r?\n/).pop();
                    resolve(JSON.parse(lastLine));
                } catch (e) {
                    reject(new Error(`Failed to parse fly_mission output: ${out}`));
                }
            });
        });
    } finally {
        if (centralProc && !centralProc.killed) try { centralProc.kill(); } catch (_) {}
        if (proxyProc && !proxyProc.killed) try { proxyProc.kill(); } catch (_) {}
        killProxyAndCentral();
        try { fs.closeSync(proxyFd); } catch (_) {}
        try { fs.closeSync(centralFd); } catch (_) {}
        await sleep(500);
    }

    const newCsv = fs.readdirSync(LIVE_PROXY_METRICS_DIR)
        .filter(f => f.startsWith('proxy_metrics') && f.endsWith('.csv') && !beforeCsvSet.has(f))
        .sort()
        .pop();
    let savedProxyCsv = null;
    if (newCsv) {
        savedProxyCsv = path.join(OUT_DIR, `proxy_metrics_${tc.id}.csv`);
        fs.copyFileSync(path.join(LIVE_PROXY_METRICS_DIR, newCsv), savedProxyCsv);
    }

    const trace = parseTrace(tracePath, missionEndCentralMs);
    const proxyStats = analyzeProxyCsv(savedProxyCsv, missionStartProxyMs, missionEndProxyMs, tc.syntheticLoad);
    const result = {
        id: tc.id,
        latexLabel: tc.latexLabel,
        seed,
        routeChain: trace.routeChain,
        handovers: trace.handovers,
        plrPct: flyStats.plrPct,
        maxGapMs: flyStats.maxGapMs,
        packetsIn: flyStats.packetsIn,
        packetsUnique: flyStats.packetsUnique,
        ...proxyStats
    };
    console.log(`  [RESULT] ${tc.id}: chain="${result.routeChain}", HO=${result.handovers}, PLR=${result.plrPct}%, MaxGap=${result.maxGapMs}ms, Overload=${result.overloadPct}%, UnsafeSkip=${result.unsafeSkipPct}%`);
    return result;
}

async function main() {
    const args = parseArgs(process.argv);
    fs.mkdirSync(OUT_DIR, { recursive: true });
    const cases = args.only ? VALIDATION_CASES.filter(c => c.id === args.only) : VALIDATION_CASES;
    if (!cases.length) {
        console.error(`Unknown --only case "${args.only}". Available: ${VALIDATION_CASES.map(c => c.id).join(', ')}`);
        process.exit(1);
    }

    const results = [];
    for (const tc of cases) {
        const res = await runCase(tc, args.seed);
        results.push(res);
    }

    const jsonPath = path.join(OUT_DIR, 'validation_results.json');
    fs.writeFileSync(jsonPath, JSON.stringify({ updatedAt: new Date().toISOString(), seed: args.seed, results }, null, 2) + '\n');

    console.log('\n================ READY-TO-PASTE LATEX (TABLE VI) ================');
    for (const r of results) {
        const chainTex = r.routeChain.replace(/->/g, '$\\to$');
        console.log(`${r.latexLabel} & ${chainTex} & ${r.handovers} & $${r.plrPct.toFixed(2)}\\%$ & $${r.maxGapMs.toFixed(1)}$ & $${r.unsafeSkipPct.toFixed(1)}\\%$ \\\\`);
    }
    console.log('=================================================================');
    console.log(`Saved full validation results to: ${jsonPath}`);
}

main().catch(err => {
    console.error('\n[ERROR]', err.message);
    process.exit(1);
});
