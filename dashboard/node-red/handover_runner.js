'use strict';

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { spawn, execFileSync } = require('node:child_process');
const {
    RECORDING_DEFS,
    CORE_RECORDING_KEYS,
    METHODS,
    H_SWEEP_SAW,
    TTT_SWEEP_VALS,
    DEFAULT_SEEDS,
    loadBuildingsFromSdf,
    buildSyntheticWaypointsSamples,
    parseRecordingCsv,
    evaluateRtAccuracy,
    evaluateRankReversal,
    mcnemarTest,
    wilcoxonSignedRankTest,
    runBatch
} = require('./sim_engine');

const METHODOLOGY_VERSION = '2.0.0';
const H_SWEEP_RSSI = [0, 1, 2, 3, 4, 5, 6];
const H_SWEEP_TOPSIS = [0, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40];

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

async function executeRecordFlight(recDef, root, proxyCfg, recordingsDir, options = {}) {
    const baseCentral = JSON.parse(fs.readFileSync(path.join(root, 'config', 'central.json'), 'utf8'));
    const runWorkDir = path.join(recordingsDir, '_tmp_' + recDef.key);
    const runProxyMetricsDir = path.join(runWorkDir, 'proxy_metrics');
    fs.mkdirSync(runProxyMetricsDir, { recursive: true });

    const relToRoot = path.relative(runWorkDir, root).replace(/\\/g, '/');

    const runProxyCfg = JSON.parse(JSON.stringify(proxyCfg));
    runProxyCfg.coverage = runProxyCfg.coverage || {};
    runProxyCfg.coverage.zones_file = `${relToRoot}/config/zones.json`;
    runProxyCfg.coverage.block_both_directions = false;
    runProxyCfg.coverage.apply_to_probes = false;
    runProxyCfg.rssi = runProxyCfg.rssi || {};
    runProxyCfg.rssi.random_seed = 1;
    if (runProxyCfg.rssi.dynamic_nlos && runProxyCfg.rssi.dynamic_nlos.world_file) {
        runProxyCfg.rssi.dynamic_nlos.world_file = `${relToRoot}/simulation/worlds/map_PBL3.sdf`;
    }
    runProxyCfg.logging = runProxyCfg.logging || {};
    runProxyCfg.logging.directory = `${relToRoot}/logs/proxy`;
    runProxyCfg.logging.metrics_directory = 'proxy_metrics';
    const proxyCfgPath = path.join(runWorkDir, 'proxy.json');
    fs.writeFileSync(proxyCfgPath, JSON.stringify(runProxyCfg, null, 2));

    const centralCfg = JSON.parse(JSON.stringify(baseCentral));
    centralCfg.handover.mode = 'rssi';
    centralCfg.handover.initial_gateway = 'A';
    centralCfg.handover.automatic.rssi_hysteresis_db = 999;
    centralCfg.handover.automatic.time_to_trigger_ms = 600000;
    centralCfg.handover.automatic.minimum_hold_ms = 600000;
    if (centralCfg.handover.skip_handover) centralCfg.handover.skip_handover.enabled = false;
    if (centralCfg.handover.adaptive_ttt) centralCfg.handover.adaptive_ttt.enabled = false;
    centralCfg.handover.synthetic_load = {};
    centralCfg.logging.directory = `${relToRoot}/logs/central`;
    centralCfg.logging.metrics_directory = `${relToRoot}/out/central_metrics`;

    const centralCfgPath = path.join(runWorkDir, 'central.json');
    fs.writeFileSync(centralCfgPath, JSON.stringify(centralCfg, null, 2));

    const proxyLogPath = path.join(runWorkDir, 'proxy.log');
    const centralLogPath = path.join(runWorkDir, 'central.log');
    const proxyLogFd = fs.openSync(proxyLogPath, 'w');
    const centralLogFd = fs.openSync(centralLogPath, 'w');

    let proxyProc = null;
    let centralProc = null;

    const isWin = process.platform === 'win32';
    const killExisting = () => {
        if (isWin) {
            try { execFileSync('taskkill', ['/F', '/IM', 'central.exe'], { stdio: 'ignore' }); } catch (_) {}
            try { execFileSync('taskkill', ['/F', '/IM', 'udp_proxy.exe'], { stdio: 'ignore' }); } catch (_) {}
        } else {
            try { execFileSync('pkill', ['-f', 'bin/central\\.exe'], { stdio: 'ignore' }); } catch (_) {}
            try { execFileSync('pkill', ['-x', 'central.exe'], { stdio: 'ignore' }); } catch (_) {}
            try { execFileSync('pkill', ['-f', 'bin/udp_proxy\\.exe'], { stdio: 'ignore' }); } catch (_) {}
            try { execFileSync('pkill', ['-x', 'udp_proxy.exe'], { stdio: 'ignore' }); } catch (_) {}
        }
    };

    const cleanupProcs = () => {
        if (centralProc && !centralProc.killed) try { centralProc.kill(); } catch (_) {}
        if (proxyProc && !proxyProc.killed) try { proxyProc.kill(); } catch (_) {}
        killExisting();
        try { fs.closeSync(centralLogFd); } catch (_) {}
        try { fs.closeSync(proxyLogFd); } catch (_) {}
    };

    const spawnExe = (exePath, args, spawnOpts) => (
        isWin ? spawn(exePath, args, spawnOpts) : spawn('wine', [exePath, ...args], spawnOpts)
    );
    const pythonCmd = isWin ? 'python' : 'python3';

    try {
        killExisting();
        await sleep(350);
        proxyProc = spawnExe(path.join(root, 'bin', 'udp_proxy.exe'), ['--config', proxyCfgPath, '--gateway', 'A'], {
            cwd: root,
            stdio: ['ignore', proxyLogFd, proxyLogFd]
        });
        await sleep(1200);
        if (proxyProc.exitCode !== null) {
            const errLog = fs.existsSync(proxyLogPath) ? fs.readFileSync(proxyLogPath, 'utf8').trim() : '';
            throw new Error(`udp_proxy.exe thoát sớm (code=${proxyProc.exitCode}): ${errLog}`);
        }

        centralProc = spawnExe(path.join(root, 'bin', 'central.exe'), ['--config', centralCfgPath], {
            cwd: root,
            stdio: ['ignore', centralLogFd, centralLogFd]
        });
        await sleep(1500);
        if (centralProc.exitCode !== null) {
            const errLog = fs.existsSync(centralLogPath) ? fs.readFileSync(centralLogPath, 'utf8').trim() : '';
            throw new Error(`central.exe thoát sớm (code=${centralProc.exitCode}): ${errLog}`);
        }

        const totalDist = recDef.waypoints.reduce((acc, wp, i) => {
            if (i === 0) return 0;
            const prev = recDef.waypoints[i - 1];
            return acc + Math.hypot(wp[0] - prev[0], wp[1] - prev[1]);
        }, 0);
        const timeoutSec = Math.max(90, Math.round((totalDist / recDef.speed) * 3) + 30);

        await new Promise((resolve, reject) => {
            const py = spawn(pythonCmd, [
                path.join(root, 'scripts', 'fly_mission.py'),
                '--host', '127.0.0.1',
                '--port', String(centralCfg.clients?.listen_port || 5760),
                '--speed', String(recDef.speed),
                '--waypoints', JSON.stringify(recDef.waypoints),
                '--proxy-config', proxyCfgPath,
                '--timeout', String(timeoutSec)
            ], { cwd: root });
            let out = '';
            let err = '';
            py.stdout.on('data', d => { out += d.toString('utf8'); });
            py.stderr.on('data', d => { err += d.toString('utf8'); });
            const pollStop = setInterval(() => {
                if (options.isStopped && options.isStopped()) {
                    clearInterval(pollStop);
                    try { py.kill(); } catch (_) {}
                    reject(new Error('Người dùng đã dừng phép đo'));
                }
            }, 300);
            py.on('error', spawnErr => { clearInterval(pollStop); reject(spawnErr); });
            py.on('close', code => {
                clearInterval(pollStop);
                if (code !== 0) {
                    reject(new Error(`fly_mission.py lỗi (code=${code}): ${err || out}`));
                    return;
                }
                resolve(out);
            });
        });
    } finally {
        cleanupProcs();
        await sleep(400);
    }

    const csvFiles = fs.existsSync(runProxyMetricsDir)
        ? fs.readdirSync(runProxyMetricsDir).filter(f => f.startsWith('proxy_metrics') && f.endsWith('.csv')).sort()
        : [];
    if (!csvFiles.length) {
        throw new Error(`Không tìm thấy file proxy_metrics CSV sau khi bay ${recDef.key}`);
    }
    const srcCsv = path.join(runProxyMetricsDir, csvFiles[csvFiles.length - 1]);
    const destCsv = path.join(recordingsDir, `${recDef.key}.csv`);
    fs.copyFileSync(srcCsv, destCsv);
    return destCsv;
}

const K4_SYNTHETIC_LOAD = { A: 0.0, B: 0.0, C: 0.85 };
// K5 Safety Guard outage: B unavailable in x in [15, 42], so when A approaches its 37.1m boundary, C is the only viable gateway.
const k5OutageCheck = (sample, gwId) => gwId === 'B' && sample.x >= 15 && sample.x <= 42;

const PART4_VARIANTS = [
    { id: 's1', label: 'S1 · SAW (2c baseline)', useRtInScore: false, skipHandover: false, loadAwareSkip: false },
    { id: 's2', label: 'S2 · SAW + RT (3c)', useRtInScore: true, skipHandover: false, loadAwareSkip: false },
    { id: 's3', label: 'S3 · SAW + RT + Skip', useRtInScore: true, skipHandover: true, loadAwareSkip: false },
    { id: 's4', label: 'S4 · SAW + RT + Load-Aware Skip', useRtInScore: true, skipHandover: true, loadAwareSkip: true }
];

const PART5_VARIANTS = [
    { id: 'rssi', label: 'A1 · RSSI + H/TTT', method: 'rssi', h: 2.0, ttt: 100, useRtInScore: false, tttMode: 'fixed', skipHandover: false, loadAwareSkip: false },
    { id: 'topsis', label: 'A2 · TOPSIS 3c + H/TTT', method: 'topsis', h: 0.20, ttt: 300, useRtInScore: true, tttMode: 'fixed', skipHandover: false, loadAwareSkip: false },
    { id: 'b1_saw', label: 'B1 · SAW 2c + H/TTT', method: 'saw', h: 0.06, ttt: 300, useRtInScore: false, tttMode: 'fixed', skipHandover: false, loadAwareSkip: false },
    { id: 'b2_saw_rt', label: 'B2 · SAW 3c + H/TTT', method: 'saw', h: 0.06, ttt: 300, useRtInScore: true, tttMode: 'fixed', skipHandover: false, loadAwareSkip: false },
    { id: 'b3_saw_attt', label: 'B3 · SAW 3c + Adaptive TTT', method: 'saw', h: 0.06, ttt: 300, useRtInScore: true, tttMode: 'rt', skipHandover: false, loadAwareSkip: false },
    { id: 'b4_saw_skip', label: 'B4 · SAW 3c + H/TTT + Skip', method: 'saw', h: 0.06, ttt: 300, useRtInScore: true, tttMode: 'fixed', skipHandover: true, loadAwareSkip: true },
    { id: 'b5_arts_saw', label: 'B5 · ARTS-SAW (Đề xuất)', method: 'saw', h: 0.06, ttt: 300, useRtInScore: true, tttMode: 'rt', skipHandover: true, loadAwareSkip: true },
    { id: 'arts_topsis', label: 'A3 · ARTS-TOPSIS 3c', method: 'topsis', h: 0.20, ttt: 300, useRtInScore: true, tttMode: 'rt', skipHandover: true, loadAwareSkip: true }
];

function sha256File(filePath) {
    const hash = crypto.createHash('sha256');
    hash.update(fs.readFileSync(filePath));
    return hash.digest('hex');
}

function getGitCommit(root) {
    try {
        return execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: root, encoding: 'utf8' }).trim();
    } catch (_) {
        return 'unknown';
    }
}

function selectOptimalFromGrid(cells, threshRlf, threshPp) {
    const safe = Object.values(cells).filter(c => c.feasible);
    if (!safe.length) {
        return {
            status: 'NO_FEASIBLE_CONFIGURATION',
            selected: null,
            isFallback: false,
            feasibleCount: 0,
            totalCount: Object.keys(cells).length,
            reason: `NO_FEASIBLE_CONFIGURATION: Không có tổ hợp H/TTT nào trong ${Object.keys(cells).length} cấu hình đạt đồng thời RLF ≤ ${threshRlf}% và Ping-pong ≤ ${threshPp}/phút.`
        };
    }
    safe.sort((a, b) => {
        if (Math.abs(a.worstRlfPct - b.worstRlfPct) > 1e-6) return a.worstRlfPct - b.worstRlfPct;
        if (Math.abs(a.pingPongPerMin - b.pingPongPerMin) > 1e-6) return a.pingPongPerMin - b.pingPongPerMin;
        const da = a.k1DelayMs ?? 1e9;
        const db = b.k1DelayMs ?? 1e9;
        if (Math.abs(da - db) > 1e-6) return da - db;
        return (a.handovers ?? 0) - (b.handovers ?? 0);
    });
    const best = safe[0];
    return {
        status: 'FEASIBLE',
        selected: { h: best.h, ttt: best.ttt },
        isFallback: false,
        feasibleCount: safe.length,
        totalCount: Object.keys(cells).length,
        reason: `Chọn từ ${safe.length}/${Object.keys(cells).length} cấu hình khả thi (RLF ≤ ${threshRlf}%, PP ≤ ${threshPp}/phút) theo ưu tiên RLF thấp nhất (${best.worstRlfPct.toFixed(1)}%), PP thấp (${best.pingPongPerMin.toFixed(2)}/phút), độ trễ thấp (${best.k1DelayMs !== null ? best.k1DelayMs.toFixed(1) : 'N/A'} ms).`
    };
}

function stripRaw(obj) {
    if (!obj || typeof obj !== 'object') return obj;
    const copy = { ...obj };
    delete copy._raw;
    return copy;
}

function createRunner(root) {
    const handoverDir = path.join(root, 'docs', 'ketqua', 'handover');
    const recordingsDir = path.join(root, 'recordings');
    const studyFile = path.join(handoverDir, 'study_results_v2.json');
    const legacyStudyFile = path.join(handoverDir, 'study_results.json');
    const zones = JSON.parse(fs.readFileSync(path.join(root, 'config', 'zones.json'), 'utf8'));
    const buildings = loadBuildingsFromSdf(root);
    const proxyCfg = JSON.parse(fs.readFileSync(path.join(root, 'config', 'proxy.json'), 'utf8'));

    fs.mkdirSync(recordingsDir, { recursive: true });

    const state = {
        methodologyVersion: METHODOLOGY_VERSION,
        gitCommit: getGitCommit(root),
        compatibilityWarning: null,
        status: 'idle',
        activeTask: null,
        total: 0,
        completed: 0,
        percent: 0,
        currentRun: null,
        error: null,
        seedConfig: { calibSeeds: DEFAULT_SEEDS, evalSeeds: DEFAULT_SEEDS },
        recordings: {},
        part1: { k1: {}, k2: {}, k3: {}, k4: {}, k4Sweep: {}, rankReversal: null },
        part2: { hVals: H_SWEEP_SAW, tttVals: TTT_SWEEP_VALS, thresholds: { threshRlf: 20, threshPp: 3 }, cells: {}, status: 'PENDING', selected: null, recommended: null, isFallback: false, reason: '' },
        part3: { k1: {}, k2: {}, k3: {}, hBase: null, tttBase: null, usingFallback: false },
        part4: { rtAccuracy: {}, k3: {}, k4: {}, k4Sweep: {}, k5: {}, sensitivity: { rtWeight: {}, tSkipSec: {}, loadDiscountAlpha: {} }, sources: {} },
        part5: { k1: {}, k2: {}, k3: {}, k4: {}, k5: {}, calibratedParams: {}, stats: {} },
        metadata: null
    };

    function refreshRecordings() {
        const out = {};
        for (const [key, def] of Object.entries(RECORDING_DEFS)) {
            const p = path.join(recordingsDir, `${key}.csv`);
            const exists = fs.existsSync(p);
            let rows = 0;
            let updatedAt = null;
            let sha256 = null;
            if (exists) {
                updatedAt = fs.statSync(p).mtime.toISOString();
                try {
                    rows = parseRecordingCsv(p, key).length;
                    sha256 = sha256File(p);
                } catch (_) { rows = 0; }
            }
            out[key] = {
                ...def,
                exists,
                rows,
                sha256,
                updatedAt,
                fileName: `${key}.csv`,
                relPath: `recordings/${key}.csv`,
                url: `/px4-dashboard/recordings/${key}.csv`
            };
        }
        state.recordings = out;
    }

    function checkCompatibility(saved) {
        if (!saved) return null;
        const warnings = [];
        if (saved.methodologyVersion !== METHODOLOGY_VERSION) {
            warnings.push(`Kết quả được lưu với phiên bản phương pháp ${saved.methodologyVersion || '1.0 (legacy)'}, khác với phiên bản hiện tại (${METHODOLOGY_VERSION}).`);
        }
        if (saved.metadata?.recordingsMeta) {
            for (const [k, meta] of Object.entries(saved.metadata.recordingsMeta)) {
                const cur = state.recordings[k];
                if (cur?.sha256 && meta.sha256 && cur.sha256 !== meta.sha256) {
                    warnings.push(`File CSV ${k}.csv đã thay đổi hash so với lúc khảo sát.`);
                }
            }
        }
        return warnings.length ? warnings.join(' ') : null;
    }

    function loadSaved() {
        refreshRecordings();
        state.compatibilityWarning = null;
        if (fs.existsSync(studyFile)) {
            try {
                const saved = JSON.parse(fs.readFileSync(studyFile, 'utf8'));
                state.compatibilityWarning = checkCompatibility(saved);
                if (saved.seedConfig) state.seedConfig = saved.seedConfig;
                if (saved.part1) state.part1 = saved.part1;
                if (saved.part2) state.part2 = saved.part2;
                if (saved.part3) state.part3 = saved.part3;
                if (saved.part4) state.part4 = saved.part4;
                if (saved.part5) state.part5 = saved.part5;
                if (saved.metadata) state.metadata = saved.metadata;
            } catch (_) {}
        } else if (fs.existsSync(legacyStudyFile)) {
            state.compatibilityWarning = `Đang có file kết quả cũ study_results.json (v1.0). Hệ thống mới sẽ lưu sang study_results_v2.json (${METHODOLOGY_VERSION}) để không ghi đè dữ liệu cũ.`;
        }
    }
    loadSaved();

    function buildMetadata() {
        const recordingsMeta = {};
        for (const [k, r] of Object.entries(state.recordings)) {
            if (r.exists) recordingsMeta[k] = { fileName: r.fileName, sha256: r.sha256, rows: r.rows, updatedAt: r.updatedAt };
        }
        return {
            methodologyVersion: METHODOLOGY_VERSION,
            gitCommit: getGitCommit(root),
            updatedAt: new Date().toISOString(),
            recordingsMeta,
            channelConfig: {
                rssi: proxyCfg.rssi,
                gateways: zones.gateways
            },
            seedConfig: state.seedConfig,
            part2Selection: {
                status: state.part2?.status,
                selected: state.part2?.selected,
                isFallback: state.part2?.isFallback,
                thresholds: state.part2?.thresholds,
                reason: state.part2?.reason
            },
            algorithmParams: {
                part4Variants: PART4_VARIANTS,
                part5Variants: PART5_VARIANTS,
                calibratedParams: state.part5?.calibratedParams || {}
            }
        };
    }

    function saveStudy() {
        fs.mkdirSync(handoverDir, { recursive: true });
        state.metadata = buildMetadata();
        state.compatibilityWarning = null;
        fs.writeFileSync(studyFile, JSON.stringify({
            methodologyVersion: METHODOLOGY_VERSION,
            updatedAt: state.metadata.updatedAt,
            seedConfig: state.seedConfig,
            metadata: state.metadata,
            part1: state.part1,
            part2: state.part2,
            part3: state.part3,
            part4: state.part4,
            part5: state.part5
        }, null, 2));
    }

    function loadSamplesMap(requiredKeys = CORE_RECORDING_KEYS) {
        refreshRecordings();
        const missing = requiredKeys.filter(k => !state.recordings[k]?.exists).map(k => `${k}.csv`);
        if (missing.length) {
            throw new Error(`Thiếu file CSV bay thật: ${missing.join(', ')}.`);
        }
        const map = {};
        for (const key of Object.keys(RECORDING_DEFS)) {
            const p = path.join(recordingsDir, `${key}.csv`);
            if (fs.existsSync(p)) {
                map[key] = parseRecordingCsv(p, key);
            }
        }
        return map;
    }

    function getK3Samples(samplesMap, speed) {
        const key = `K3_${speed}ms`;
        if (samplesMap[key]) return { samples: samplesMap[key], real: true, source: `${key}.csv` };
        return {
            samples: buildSyntheticWaypointsSamples(RECORDING_DEFS[key].waypoints, speed),
            real: false,
            source: `Quỹ đạo K3 ${speed} m/s`
        };
    }

    function runNextAsync(tasks, onDone) {
        let idx = 0;
        state.total = tasks.length;
        state.completed = 0;
        state.percent = 0;
        state.error = null;
        state.status = 'running';

        function next() {
            if (state.status !== 'running') return;
            if (idx >= tasks.length) {
                saveStudy();
                state.status = 'completed';
                state.currentRun = null;
                state.percent = 100;
                if (onDone) onDone();
                return;
            }
            const t = tasks[idx++];
            state.currentRun = t.label;
            setTimeout(() => {
                if (state.status !== 'running') return;
                try {
                    t.fn();
                    state.completed = idx;
                    state.percent = Math.round((idx / tasks.length) * 100);
                    next();
                } catch (err) {
                    state.status = 'error';
                    state.error = err.message;
                }
            }, 5);
        }
        next();
    }

    function recordCsv(recKey) {
        if (state.status === 'running') return snapshot();
        const recDef = RECORDING_DEFS[recKey];
        if (!recDef) throw new Error(`Không tìm thấy cấu hình bay ${recKey}`);
        state.status = 'running';
        state.activeTask = `record_${recKey}`;
        state.total = 1;
        state.completed = 0;
        state.percent = 10;
        state.error = null;
        state.currentRun = `Đang bay PX4 SITL lấy CSV: ${recDef.title}`;

        executeRecordFlight(recDef, root, proxyCfg, recordingsDir, {
            isStopped: () => state.status !== 'running'
        }).then(() => {
            if (state.status !== 'running') return;
            refreshRecordings();
            state.completed = 1;
            state.percent = 100;
            state.status = 'completed';
            state.currentRun = null;
        }).catch(err => {
            if (state.status === 'running') {
                state.status = 'error';
                state.error = err.message;
            }
        });
        return snapshot();
    }

    /**
     * PHẦN 1: So sánh RSSI, SAW (3 tiêu chí: RSSI + RT + Load), TOPSIS (3 tiêu chí: RSSI + RT + Load)
     * Kịch bản: K1 (2, 5, 10 m/s), K2 (2 m/s), K3 (2, 5, 10 m/s), K4 (5 m/s, quét tải C = 0..95%), H=0, TTT=0.
     */
    function runPart1(method = 'ALL', opts = {}) {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try { samplesMap = loadSamplesMap(CORE_RECORDING_KEYS); } catch (err) {
            state.status = 'error'; state.error = err.message; return snapshot();
        }
        const seeds = Math.max(1, Math.min(500, Number(opts.seeds) || state.seedConfig.calibSeeds || DEFAULT_SEEDS));
        state.seedConfig.calibSeeds = seeds;
        const seedStart = 1;

        const k3Info2 = getK3Samples(samplesMap, 2);
        const k3Info5 = getK3Samples(samplesMap, 5);
        const k3Info10 = getK3Samples(samplesMap, 10);
        const targets = method === 'ALL' ? METHODS : [method];
        if (method === 'ALL') {
            state.part1 = { k1: {}, k2: {}, k3: {}, k4: {}, k4Sweep: {}, rankReversal: null, seeds, seedStart };
        } else {
            state.part1.seeds = seeds;
            state.part1.seedStart = seedStart;
            state.part1.k4Sweep = state.part1.k4Sweep || {};
        }

        const tasks = [];
        for (const m of targets) {
            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                const sp = RECORDING_DEFS[key].speed;
                tasks.push({
                    label: `Phần 1 (3c) · ${m.toUpperCase()} · K1 (${sp} m/s, ${seeds} seed)`,
                    fn: () => {
                        state.part1.k1[`${m}|${sp}`] = stripRaw(runBatch({
                            samples: samplesMap[key], zones, proxyCfg, method: m,
                            hysteresisScore: 0, tttMs: 0, seeds, seedStart,
                            includeDetails: true, includePerSeed: true, useRtInScore: true
                        }));
                    }
                });
            }
            tasks.push({
                label: `Phần 1 (3c) · ${m.toUpperCase()} · K2 (2 m/s, ${seeds} seed)`,
                fn: () => {
                    state.part1.k2[m] = stripRaw(runBatch({
                        samples: samplesMap.K2_2ms, zones, proxyCfg, method: m,
                        hysteresisScore: 0, tttMs: 0, seeds, seedStart,
                        includeDetails: true, includePerSeed: true, useRtInScore: true
                    }));
                }
            });
            for (const [sp, info] of [[2, k3Info2], [5, k3Info5], [10, k3Info10]]) {
                tasks.push({
                    label: `Phần 1 (3c) · ${m.toUpperCase()} · K3 (${sp} m/s, 3D NLoS, ${seeds} seed)`,
                    fn: () => {
                        state.part1.k3[`${m}|${sp}`] = stripRaw(runBatch({
                            samples: info.samples, zones, proxyCfg, method: m,
                            hysteresisScore: 0, tttMs: 0, seeds, seedStart,
                            includeDetails: true, includePerSeed: true, useRtInScore: true,
                            buildings, useDynamicNlos: true
                        }));
                    }
                });
            }
            for (const loadPct of [0, 25, 50, 75, 85, 95]) {
                tasks.push({
                    label: `Phần 1 (3c) · ${m.toUpperCase()} · K4 (5 m/s, tải C=${loadPct}%)`,
                    fn: () => {
                        const res = stripRaw(runBatch({
                            samples: k3Info5.samples, zones, proxyCfg, method: m,
                            hysteresisScore: 0, tttMs: 0, seeds, seedStart,
                            includeDetails: loadPct === 85, includePerSeed: loadPct === 85, useRtInScore: true,
                            syntheticLoad: { A: 0.0, B: 0.0, C: loadPct / 100.0 },
                            buildings, useDynamicNlos: true
                        }));
                        state.part1.k4Sweep[`${m}|${loadPct}`] = res;
                        if (loadPct === 85) state.part1.k4[m] = res;
                    }
                });
            }
        }
        tasks.push({
            label: `Phần 1 · Kiểm tra Rank Reversal SAW vs TOPSIS (K3 · 5 m/s)`,
            fn: () => {
                state.part1.rankReversal = evaluateRankReversal({
                    samples: k3Info5.samples, zones, proxyCfg,
                    seeds: Math.min(50, seeds), seedStart,
                    buildings, useDynamicNlos: true
                });
            }
        });
        state.activeTask = `part1_${method}`;
        runNextAsync(tasks);
        return snapshot();
    }

    /**
     * PHẦN 2: Quét Fixed Hysteresis x Fixed TTT CHỈ CHO SAW 3 tiêu chí (42 tổ hợp × 4 kịch bản)
     * Kịch bản: K1 (2, 5, 10 m/s) + K2 (2 m/s), tập seed hiệu chỉnh 1..calibSeeds.
     */
    function runPart2(opts = {}) {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try { samplesMap = loadSamplesMap(CORE_RECORDING_KEYS); } catch (err) {
            state.status = 'error'; state.error = err.message; return snapshot();
        }
        const threshRlf = Number.isFinite(Number(opts.threshRlf)) ? Number(opts.threshRlf) : 20;
        const threshPp = Number.isFinite(Number(opts.threshPp)) ? Number(opts.threshPp) : 3;
        const seeds = Math.max(1, Math.min(500, Number(opts.seeds) || state.seedConfig.calibSeeds || DEFAULT_SEEDS));
        state.seedConfig.calibSeeds = seeds;
        const seedStart = 1;

        state.part2 = {
            hVals: H_SWEEP_SAW,
            tttVals: TTT_SWEEP_VALS,
            thresholds: { threshRlf, threshPp },
            seeds,
            seedStart,
            cells: {},
            status: 'RUNNING',
            selected: null,
            recommended: null,
            isFallback: false,
            reason: ''
        };

        const tasks = [];
        for (const h of H_SWEEP_SAW) {
            for (const ttt of TTT_SWEEP_VALS) {
                tasks.push({
                    label: `Phần 2 (Heatmap SAW 3c) · H=${h.toFixed(2)}, TTT=${ttt} ms (${seeds} seed)`,
                    fn: () => {
                        const k1Runs = {};
                        let worstRlf = 0;
                        let maxDelay = 0;
                        for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                            const sp = RECORDING_DEFS[key].speed;
                            const r = stripRaw(runBatch({
                                samples: samplesMap[key], zones, proxyCfg, method: 'saw',
                                hysteresisScore: h, tttMs: ttt, seeds, seedStart, useRtInScore: true
                            }));
                            k1Runs[sp] = r;
                            if ((r.rlfPct.mean ?? 0) > worstRlf) worstRlf = r.rlfPct.mean ?? 0;
                            if ((r.hoDelayMs.mean ?? 0) > maxDelay) maxDelay = r.hoDelayMs.mean ?? 0;
                        }
                        const k2 = stripRaw(runBatch({
                            samples: samplesMap.K2_2ms, zones, proxyCfg, method: 'saw',
                            hysteresisScore: h, tttMs: ttt, seeds, seedStart, useRtInScore: true
                        }));
                        const ppMean = k2.pingPongPerMin.mean ?? 0;
                        const feasible = worstRlf <= threshRlf && ppMean <= threshPp;
                        state.part2.cells[`${h}|${ttt}`] = {
                            h, ttt,
                            worstRlfPct: worstRlf,
                            k1DelayMs: k1Runs[10]?.hoDelayMs?.mean ?? null,
                            k1DelayValid: k1Runs[10]?.hoDelayMs?.validCount ?? 0,
                            pingPongPerMin: ppMean,
                            handovers: k1Runs[5]?.handovers?.mean ?? 0,
                            feasible,
                            k1: k1Runs,
                            k2
                        };
                    }
                });
            }
        }
        state.activeTask = 'part2_heatmap';
        runNextAsync(tasks, () => {
            const sel = selectOptimalFromGrid(state.part2.cells, threshRlf, threshPp);
            state.part2.status = sel.status;
            state.part2.selected = sel.selected;
            state.part2.recommended = sel.selected; // null if NO_FEASIBLE_CONFIGURATION
            state.part2.isFallback = sel.isFallback;
            state.part2.feasibleCount = sel.feasibleCount;
            state.part2.reason = sel.reason;
            saveStudy();
        });
        return snapshot();
    }

    /**
     * PHẦN 3: Khảo sát Adaptive TTT (T1 Fixed, T2 Speed-Adaptive, T3 RT-Adaptive) trên SAW 3 tiêu chí
     * Cố định H_base (từ Phần 2), TTT_base (từ Phần 2), không Skip, dùng RT trong điểm SAW (3c).
     */
    function runPart3(opts = {}) {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try { samplesMap = loadSamplesMap(CORE_RECORDING_KEYS); } catch (err) {
            state.status = 'error'; state.error = err.message; return snapshot();
        }
        const seeds = Math.max(1, Math.min(500, Number(opts.seeds) || state.seedConfig.calibSeeds || DEFAULT_SEEDS));
        state.seedConfig.calibSeeds = seeds;
        const seedStart = 1;

        const p2Sel = state.part2?.selected;
        const hasOptH = Number.isFinite(Number(opts.hBase));
        const hasOptT = Number.isFinite(Number(opts.tttBase));
        const usingFallback = !hasOptH && !hasOptT && !p2Sel;
        const hBase = hasOptH ? Number(opts.hBase) : (p2Sel?.h ?? 0.06);
        const tttBase = hasOptT ? Number(opts.tttBase) : (p2Sel?.ttt ?? 300);

        const k3Info2 = getK3Samples(samplesMap, 2);
        const k3Info5 = getK3Samples(samplesMap, 5);
        const k3Info10 = getK3Samples(samplesMap, 10);

        state.part3 = { hBase, tttBase, usingFallback, seeds, seedStart, k1: {}, k2: {}, k3: {} };
        const tttModes = [
            { id: 't1_fixed', label: 'T1 · Fixed TTT', tttMode: 'fixed' },
            { id: 't2_speed', label: 'T2 · Speed-Adaptive TTT', tttMode: 'speed' },
            { id: 't3_rt', label: 'T3 · RT-Adaptive TTT', tttMode: 'rt' }
        ];
        const tasks = [];
        for (const tm of tttModes) {
            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                const sp = RECORDING_DEFS[key].speed;
                tasks.push({
                    label: `Phần 3 (SAW 3c) · ${tm.label} · K1 (${sp} m/s, H=${hBase}, TTT_base=${tttBase})`,
                    fn: () => {
                        state.part3.k1[`${tm.id}|${sp}`] = stripRaw(runBatch({
                            samples: samplesMap[key], zones, proxyCfg, method: 'saw',
                            hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                            includeDetails: true, includePerSeed: true, useRtInScore: true, tttMode: tm.tttMode
                        }));
                    }
                });
            }
            tasks.push({
                label: `Phần 3 (SAW 3c) · ${tm.label} · K2 (2 m/s)`,
                fn: () => {
                    state.part3.k2[tm.id] = stripRaw(runBatch({
                        samples: samplesMap.K2_2ms, zones, proxyCfg, method: 'saw',
                        hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                        includeDetails: true, includePerSeed: true, useRtInScore: true, tttMode: tm.tttMode
                    }));
                }
            });
            for (const [sp, info] of [[2, k3Info2], [5, k3Info5], [10, k3Info10]]) {
                tasks.push({
                    label: `Phần 3 (SAW 3c) · ${tm.label} · K3 (${sp} m/s · 3D NLoS)`,
                    fn: () => {
                        state.part3.k3[`${tm.id}|${sp}`] = stripRaw(runBatch({
                            samples: info.samples, zones, proxyCfg, method: 'saw',
                            hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                            includeDetails: true, includePerSeed: sp === 10, useRtInScore: true, tttMode: tm.tttMode,
                            buildings, useDynamicNlos: true
                        }));
                    }
                });
            }
        }
        state.activeTask = 'part3_adaptive_ttt';
        runNextAsync(tasks);
        return snapshot();
    }

    /**
     * PHẦN 4: 4A (Sai số dự đoán RT) + 4B (S1..S4: RT trong SAW, Skip, Load-Aware Skip, Safety Guard K5) + Độ nhạy tham số
     */
    function runPart4(opts = {}) {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try { samplesMap = loadSamplesMap(CORE_RECORDING_KEYS); } catch (err) {
            state.status = 'error'; state.error = err.message; return snapshot();
        }
        const seeds = Math.max(1, Math.min(500, Number(opts.seeds) || state.seedConfig.calibSeeds || DEFAULT_SEEDS));
        state.seedConfig.calibSeeds = seeds;
        const seedStart = 1;

        const p2Sel = state.part2?.selected;
        const hasOptH = Number.isFinite(Number(opts.hBase));
        const hasOptT = Number.isFinite(Number(opts.tttBase));
        const usingFallback = !hasOptH && !hasOptT && !p2Sel;
        const hBase = hasOptH ? Number(opts.hBase) : (p2Sel?.h ?? 0.06);
        const tttBase = hasOptT ? Number(opts.tttBase) : (p2Sel?.ttt ?? 300);

        const k3Info2 = getK3Samples(samplesMap, 2);
        const k3Info5 = getK3Samples(samplesMap, 5);
        const k3Info10 = getK3Samples(samplesMap, 10);

        state.part4 = {
            hBase, tttBase, usingFallback, seeds, seedStart,
            rtAccuracy: {},
            k3: {},
            k4: {},
            k4Sweep: {},
            k5: {},
            sensitivity: { rtWeight: {}, tSkipSec: {}, loadDiscountAlpha: {} },
            sources: {
                k3_2ms: k3Info2.source, k3_5ms: k3Info5.source, k3_10ms: k3Info10.source,
                k4_note: 'Quỹ đạo K3 kết hợp tải tổng hợp C = 85% (không phải lượt bay thực tế độc lập)',
                k5_note: 'Quỹ đạo K3 kết hợp sự cố mất khả dụng Gateway B tại x ∈ [15, 42] m (không phải lượt bay thực tế độc lập)'
            }
        };

        const tasks = [];
        // 4A: RT prediction accuracy
        for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms', 'K3_2ms', 'K3_5ms', 'K3_10ms']) {
            const samps = key.startsWith('K1') ? samplesMap[key] : getK3Samples(samplesMap, RECORDING_DEFS[key].speed).samples;
            tasks.push({
                label: `Phần 4A · Đánh giá sai số dự đoán RT (${key})`,
                fn: () => {
                    state.part4.rtAccuracy[key] = evaluateRtAccuracy(samps, zones);
                }
            });
        }

        // 4B: S1..S4 on K3 (2, 5, 10 m/s), K4 (5, 10 m/s at C=85%), K4 Load Sweep (0..95%), and K5 (5, 10 m/s)
        for (const v of PART4_VARIANTS) {
            for (const [sp, info] of [[2, k3Info2], [5, k3Info5], [10, k3Info10]]) {
                tasks.push({
                    label: `Phần 4B · ${v.label} · K3 (${sp} m/s · 3D NLoS)`,
                    fn: () => {
                        state.part4.k3[`${v.id}|${sp}`] = stripRaw(runBatch({
                            samples: info.samples, zones, proxyCfg, method: 'saw',
                            hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                            includeDetails: sp === 5, includePerSeed: sp === 5,
                            useRtInScore: v.useRtInScore,
                            skipHandover: v.skipHandover,
                            loadAwareSkip: v.loadAwareSkip,
                            buildings, useDynamicNlos: true
                        }));
                    }
                });
            }
            for (const [sp, info] of [[5, k3Info5], [10, k3Info10]]) {
                tasks.push({
                    label: `Phần 4B · ${v.label} · K4 (C=85% · ${sp} m/s)`,
                    fn: () => {
                        state.part4.k4[`${v.id}|${sp}`] = stripRaw(runBatch({
                            samples: info.samples, zones, proxyCfg, method: 'saw',
                            hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                            includeDetails: sp === 5, includePerSeed: sp === 5,
                            useRtInScore: v.useRtInScore,
                            skipHandover: v.skipHandover,
                            loadAwareSkip: v.loadAwareSkip,
                            syntheticLoad: K4_SYNTHETIC_LOAD,
                            buildings, useDynamicNlos: true
                        }));
                    }
                });
                tasks.push({
                    label: `Phần 4B · ${v.label} · K5 Safety Guard (${sp} m/s)`,
                    fn: () => {
                        state.part4.k5[`${v.id}|${sp}`] = stripRaw(runBatch({
                            samples: info.samples, zones, proxyCfg, method: 'saw',
                            hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                            includeDetails: sp === 5, includePerSeed: sp === 5,
                            useRtInScore: v.useRtInScore,
                            skipHandover: v.skipHandover,
                            loadAwareSkip: v.loadAwareSkip,
                            outageCheck: k5OutageCheck,
                            buildings, useDynamicNlos: true
                        }));
                    }
                });
            }
            for (const loadPct of [0, 25, 50, 75, 85, 95]) {
                tasks.push({
                    label: `Phần 4B · ${v.label} · Quét tải C=${loadPct}% (K4 · 5 m/s)`,
                    fn: () => {
                        state.part4.k4Sweep[`${v.id}|${loadPct}`] = stripRaw(runBatch({
                            samples: k3Info5.samples, zones, proxyCfg, method: 'saw',
                            hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                            useRtInScore: v.useRtInScore,
                            skipHandover: v.skipHandover,
                            loadAwareSkip: v.loadAwareSkip,
                            syntheticLoad: { A: 0.0, B: 0.0, C: loadPct / 100.0 },
                            buildings, useDynamicNlos: true
                        }));
                    }
                });
            }
        }

        // 4C: Sensitivity Analysis (S4 on K3 5 m/s & K4 5 m/s C=85%, varying one parameter at a time)
        for (const wRt of [0, 0.2, 1 / 3, 0.5]) {
            tasks.push({
                label: `Phần 4C · Độ nhạy trọng số RT = ${wRt.toFixed(2)} (K3 · 5 m/s)`,
                fn: () => {
                    state.part4.sensitivity.rtWeight[String(Number(wRt.toFixed(3)))] = stripRaw(runBatch({
                        samples: k3Info5.samples, zones, proxyCfg, method: 'saw',
                        hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                        useRtInScore: wRt > 0, rtWeight: wRt, skipHandover: true, loadAwareSkip: true,
                        tSkipSec: 6.0, loadDiscountAlpha: 0.5, buildings, useDynamicNlos: true
                    }));
                }
            });
        }
        for (const tSkip of [2, 4, 6, 8, 10]) {
            tasks.push({
                label: `Phần 4C · Độ nhạy ngưỡng Skip = ${tSkip}s (K3 · 5 m/s)`,
                fn: () => {
                    state.part4.sensitivity.tSkipSec[String(tSkip)] = stripRaw(runBatch({
                        samples: k3Info5.samples, zones, proxyCfg, method: 'saw',
                        hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                        useRtInScore: true, rtWeight: 1 / 3, skipHandover: true, loadAwareSkip: true,
                        tSkipSec: tSkip, loadDiscountAlpha: 0.5, buildings, useDynamicNlos: true
                    }));
                }
            });
        }
        for (const alpha of [0, 0.25, 0.5, 0.75]) {
            tasks.push({
                label: `Phần 4C · Độ nhạy hệ số tải alpha = ${alpha} (K4 · C=85% · 5 m/s)`,
                fn: () => {
                    state.part4.sensitivity.loadDiscountAlpha[String(alpha)] = stripRaw(runBatch({
                        samples: k3Info5.samples, zones, proxyCfg, method: 'saw',
                        hysteresisScore: hBase, tttMs: tttBase, seeds, seedStart,
                        useRtInScore: true, rtWeight: 1 / 3, skipHandover: true, loadAwareSkip: true,
                        tSkipSec: 6.0, loadDiscountAlpha: alpha, syntheticLoad: K4_SYNTHETIC_LOAD,
                        buildings, useDynamicNlos: true
                    }));
                }
            });
        }

        state.activeTask = 'part4_rt_skip';
        runNextAsync(tasks);
        return snapshot();
    }

    /**
     * PHẦN 5: ARTS-SAW hoàn chỉnh + Ablation Study (B1..B5, A1, A2, A3) trên tập seed đánh giá 201..400
     * Bao gồm hiệu chỉnh H/TTT độc lập cho A1 (RSSI), A2 (TOPSIS 3c), B1 (SAW 2c) trên tập hiệu chỉnh 1..200.
     */
    function runPart5(opts = {}) {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try { samplesMap = loadSamplesMap(CORE_RECORDING_KEYS); } catch (err) {
            state.status = 'error'; state.error = err.message; return snapshot();
        }
        const calibSeeds = Math.max(1, Math.min(500, Number(opts.calibSeeds) || state.seedConfig.calibSeeds || DEFAULT_SEEDS));
        const evalSeeds = Math.max(1, Math.min(500, Number(opts.evalSeeds) || state.seedConfig.evalSeeds || DEFAULT_SEEDS));
        state.seedConfig = { calibSeeds, evalSeeds };
        const evalSeedStart = 201;

        const threshRlf = state.part2?.thresholds?.threshRlf ?? 20;
        const threshPp = state.part2?.thresholds?.threshPp ?? 3;
        const p2Sel = state.part2?.selected;
        const hBase = p2Sel?.h ?? 0.06;
        const tttBase = p2Sel?.ttt ?? 300;
        const usingFallbackSaw3c = !p2Sel;

        const k3Info2 = getK3Samples(samplesMap, 2);
        const k3Info5 = getK3Samples(samplesMap, 5);
        const k3Info10 = getK3Samples(samplesMap, 10);

        state.part5 = {
            calibSeeds,
            evalSeeds,
            evalSeedStart,
            evalSeedEnd: evalSeedStart + evalSeeds - 1,
            usingFallbackSaw3c,
            calibratedParams: {},
            k1: {}, k2: {}, k3: {}, k4: {}, k5: {}, stats: {}
        };
        const rawCache = { k1_10: {}, k2: {}, k3_5: {}, k3_10: {}, k4_5: {} };
        const tasks = [];

        // Step 5.0: Independent H/TTT calibration on seeds 1..calibSeeds for A1 (RSSI), A2 (TOPSIS 3c), B1 (SAW 2c)
        const calibSpecs = [
            { id: 'rssi', label: 'A1 · RSSI', method: 'rssi', useRtInScore: false, hSweep: H_SWEEP_RSSI, fallback: { h: 2.0, ttt: 100 } },
            { id: 'topsis', label: 'A2 · TOPSIS 3c', method: 'topsis', useRtInScore: true, hSweep: H_SWEEP_TOPSIS, fallback: { h: 0.20, ttt: 300 } },
            { id: 'b1_saw', label: 'B1 · SAW 2c', method: 'saw', useRtInScore: false, hSweep: H_SWEEP_SAW, fallback: { h: 0.06, ttt: 300 } }
        ];
        for (const cs of calibSpecs) {
            tasks.push({
                label: `Phần 5 · Hiệu chỉnh H/TTT độc lập cho ${cs.label} (seed 1..${calibSeeds})`,
                fn: () => {
                    const cells = {};
                    for (const h of cs.hSweep) {
                        for (const ttt of TTT_SWEEP_VALS) {
                            let worstRlf = 0;
                            let delay10 = null;
                            let ho5 = 0;
                            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                                const sp = RECORDING_DEFS[key].speed;
                                const r = runBatch({
                                    samples: samplesMap[key], zones, proxyCfg, method: cs.method,
                                    hysteresisScore: h, tttMs: ttt, seeds: calibSeeds, seedStart: 1,
                                    useRtInScore: cs.useRtInScore
                                });
                                if ((r.rlfPct.mean ?? 0) > worstRlf) worstRlf = r.rlfPct.mean ?? 0;
                                if (sp === 10) delay10 = r.hoDelayMs.mean;
                                if (sp === 5) ho5 = r.handovers.mean ?? 0;
                            }
                            const k2 = runBatch({
                                samples: samplesMap.K2_2ms, zones, proxyCfg, method: cs.method,
                                hysteresisScore: h, tttMs: ttt, seeds: calibSeeds, seedStart: 1,
                                useRtInScore: cs.useRtInScore
                            });
                            const ppMean = k2.pingPongPerMin.mean ?? 0;
                            cells[`${h}|${ttt}`] = {
                                h, ttt, worstRlfPct: worstRlf, k1DelayMs: delay10,
                                pingPongPerMin: ppMean, handovers: ho5,
                                feasible: worstRlf <= threshRlf && ppMean <= threshPp
                            };
                        }
                    }
                    const sel = selectOptimalFromGrid(cells, threshRlf, threshPp);
                    state.part5.calibratedParams[cs.id] = {
                        status: sel.status,
                        h: sel.selected ? sel.selected.h : cs.fallback.h,
                        ttt: sel.selected ? sel.selected.ttt : cs.fallback.ttt,
                        isFallback: !sel.selected,
                        reason: sel.selected ? sel.reason : `${sel.reason} Sử dụng fallback (${cs.fallback.h}, ${cs.fallback.ttt} ms) để đối chứng.`
                    };
                }
            });
        }
        tasks.push({
            label: `Phần 5 · Khóa tham số B2–B5 (H=${hBase}, TTT=${tttBase} ms)`,
            fn: () => {
                state.part5.calibratedParams.saw_3c = {
                    status: usingFallbackSaw3c ? 'FALLBACK' : 'FEASIBLE',
                    h: hBase, ttt: tttBase, isFallback: usingFallbackSaw3c,
                    reason: usingFallbackSaw3c ? 'Phần 2 chưa có cấu hình khả thi, dùng fallback (0.06, 300 ms).' : state.part2.reason
                };
            }
        });

        for (const v of PART5_VARIANTS) {
            const getParams = () => {
                if (v.id === 'rssi' || v.id === 'topsis' || v.id === 'b1_saw') {
                    const cp = state.part5.calibratedParams[v.id];
                    return { hVal: cp ? cp.h : v.h, tttVal: cp ? cp.ttt : v.ttt };
                }
                if (v.id === 'arts_topsis') {
                    const cp = state.part5.calibratedParams.topsis;
                    return { hVal: cp ? cp.h : v.h, tttVal: cp ? cp.ttt : v.ttt };
                }
                return { hVal: hBase, tttVal: tttBase };
            };

            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                const sp = RECORDING_DEFS[key].speed;
                tasks.push({
                    label: `Phần 5 · ${v.label} · K1 (${sp} m/s · seed ${evalSeedStart}..${evalSeedStart + evalSeeds - 1})`,
                    fn: () => {
                        const { hVal, tttVal } = getParams();
                        const res = runBatch({
                            samples: samplesMap[key], zones, proxyCfg, method: v.method,
                            hysteresisScore: hVal, tttMs: tttVal, seeds: evalSeeds, seedStart: evalSeedStart,
                            includeDetails: true, includePerSeed: sp === 10, useRtInScore: v.useRtInScore,
                            tttMode: v.tttMode, skipHandover: v.skipHandover, loadAwareSkip: v.loadAwareSkip
                        });
                        if (sp === 10) rawCache.k1_10[v.id] = res._raw;
                        state.part5.k1[`${v.id}|${sp}`] = stripRaw(res);
                    }
                });
            }
            tasks.push({
                label: `Phần 5 · ${v.label} · K2 (2 m/s · seed ${evalSeedStart}..${evalSeedStart + evalSeeds - 1})`,
                fn: () => {
                    const { hVal, tttVal } = getParams();
                    const res = runBatch({
                        samples: samplesMap.K2_2ms, zones, proxyCfg, method: v.method,
                        hysteresisScore: hVal, tttMs: tttVal, seeds: evalSeeds, seedStart: evalSeedStart,
                        includeDetails: true, includePerSeed: true, useRtInScore: v.useRtInScore,
                        tttMode: v.tttMode, skipHandover: v.skipHandover, loadAwareSkip: v.loadAwareSkip
                    });
                    rawCache.k2[v.id] = res._raw;
                    state.part5.k2[v.id] = stripRaw(res);
                }
            });
            for (const [sp, info] of [[2, k3Info2], [5, k3Info5], [10, k3Info10]]) {
                tasks.push({
                    label: `Phần 5 · ${v.label} · K3 (${sp} m/s · 3D NLoS)`,
                    fn: () => {
                        const { hVal, tttVal } = getParams();
                        const res = runBatch({
                            samples: info.samples, zones, proxyCfg, method: v.method,
                            hysteresisScore: hVal, tttMs: tttVal, seeds: evalSeeds, seedStart: evalSeedStart,
                            includeDetails: true, includePerSeed: sp === 5, useRtInScore: v.useRtInScore,
                            tttMode: v.tttMode, skipHandover: v.skipHandover, loadAwareSkip: v.loadAwareSkip,
                            buildings, useDynamicNlos: true
                        });
                        if (sp === 5) rawCache.k3_5[v.id] = res._raw;
                        if (sp === 10) rawCache.k3_10[v.id] = res._raw;
                        state.part5.k3[`${v.id}|${sp}`] = stripRaw(res);
                    }
                });
            }
            for (const [sp, info] of [[5, k3Info5], [10, k3Info10]]) {
                tasks.push({
                    label: `Phần 5 · ${v.label} · K4 (C=85% · ${sp} m/s)`,
                    fn: () => {
                        const { hVal, tttVal } = getParams();
                        const res = runBatch({
                            samples: info.samples, zones, proxyCfg, method: v.method,
                            hysteresisScore: hVal, tttMs: tttVal, seeds: evalSeeds, seedStart: evalSeedStart,
                            includeDetails: true, includePerSeed: sp === 5, useRtInScore: v.useRtInScore,
                            tttMode: v.tttMode, skipHandover: v.skipHandover, loadAwareSkip: v.loadAwareSkip,
                            syntheticLoad: K4_SYNTHETIC_LOAD, buildings, useDynamicNlos: true
                        });
                        if (sp === 5) rawCache.k4_5[v.id] = res._raw;
                        state.part5.k4[`${v.id}|${sp}`] = stripRaw(res);
                    }
                });
                tasks.push({
                    label: `Phần 5 · ${v.label} · K5 Safety Guard (${sp} m/s)`,
                    fn: () => {
                        const { hVal, tttVal } = getParams();
                        const res = runBatch({
                            samples: info.samples, zones, proxyCfg, method: v.method,
                            hysteresisScore: hVal, tttMs: tttVal, seeds: evalSeeds, seedStart: evalSeedStart,
                            includeDetails: sp === 5, includePerSeed: sp === 5, useRtInScore: v.useRtInScore,
                            tttMode: v.tttMode, skipHandover: v.skipHandover, loadAwareSkip: v.loadAwareSkip,
                            outageCheck: k5OutageCheck, buildings, useDynamicNlos: true
                        });
                        state.part5.k5[`${v.id}|${sp}`] = stripRaw(res);
                    }
                });
            }
        }

        state.activeTask = 'part5_arts_saw';
        runNextAsync(tasks, () => {
            const arts = 'b5_arts_saw';
            state.part5.stats = {
                k1_rlf_vs_rssi: mcnemarTest(rawCache.k1_10[arts]?.rlfBinary || [], rawCache.k1_10.rssi?.rlfBinary || []),
                k1_delay_vs_saw: wilcoxonSignedRankTest(rawCache.k1_10[arts]?.hoDelayMs || [], rawCache.k1_10.b1_saw?.hoDelayMs || []),
                k2_pp_vs_rssi: wilcoxonSignedRankTest(rawCache.k2[arts]?.pingPongPerMin || [], rawCache.k2.rssi?.pingPongPerMin || []),
                k3_ho_vs_saw: wilcoxonSignedRankTest(rawCache.k3_5[arts]?.handovers || [], rawCache.k3_5.b1_saw?.handovers || []),
                k4_overload_vs_rssi: wilcoxonSignedRankTest(rawCache.k4_5[arts]?.overloadPct || [], rawCache.k4_5.rssi?.overloadPct || [])
            };
            saveStudy();
        });
        return snapshot();
    }

    function stop() {
        if (state.status === 'running') {
            state.status = 'stopped';
            state.currentRun = null;
        }
        return snapshot();
    }

    function clearStudy() {
        stop();
        state.part1 = { k1: {}, k2: {}, k3: {}, k4: {}, k4Sweep: {}, rankReversal: null };
        state.part2 = { hVals: H_SWEEP_SAW, tttVals: TTT_SWEEP_VALS, thresholds: { threshRlf: 20, threshPp: 3 }, cells: {}, status: 'PENDING', selected: null, recommended: null, isFallback: false, reason: '' };
        state.part3 = { k1: {}, k2: {}, k3: {}, hBase: null, tttBase: null, usingFallback: false };
        state.part4 = { rtAccuracy: {}, k3: {}, k4: {}, k4Sweep: {}, k5: {}, sensitivity: { rtWeight: {}, tSkipSec: {}, loadDiscountAlpha: {} }, sources: {} };
        state.part5 = { k1: {}, k2: {}, k3: {}, k4: {}, k5: {}, calibratedParams: {}, stats: {} };
        state.metadata = null;
        if (fs.existsSync(studyFile)) fs.unlinkSync(studyFile);
        state.status = 'idle';
        state.completed = 0;
        state.total = 0;
        state.percent = 0;
        state.error = null;
        return snapshot();
    }

    function snapshot() {
        return {
            methodologyVersion: state.methodologyVersion,
            gitCommit: state.gitCommit,
            compatibilityWarning: state.compatibilityWarning,
            studyFileName: 'study_results_v2.json',
            seedConfig: state.seedConfig,
            status: state.status,
            running: state.status === 'running',
            activeTask: state.activeTask,
            total: state.total,
            completed: state.completed,
            percent: state.percent,
            currentRun: state.currentRun,
            error: state.error,
            recordings: state.recordings,
            zones: zones.gateways,
            buildings,
            proxyRssiConfig: proxyCfg.rssi,
            metadata: state.metadata,
            part1: state.part1,
            part2: state.part2,
            part3: state.part3,
            part4: state.part4,
            part5: state.part5
        };
    }

    function readRecordingCsv(fileName) {
        const safe = path.basename(String(fileName || ''));
        const p = path.join(recordingsDir, safe);
        if (!safe.endsWith('.csv') || !fs.existsSync(p)) return null;
        return fs.readFileSync(p, 'utf8');
    }

    return {
        recordCsv,
        runPart1,
        runPart2,
        runPart3,
        runPart4,
        runPart5,
        stop,
        clearStudy,
        readRecordingCsv,
        loadSaved,
        snapshot
    };
}

module.exports = { createRunner, RECORDING_DEFS, PART4_VARIANTS, PART5_VARIANTS };
