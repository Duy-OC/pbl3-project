'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const {
    RECORDING_DEFS,
    METHODS,
    H_SWEEP_VALS,
    TTT_SWEEP_VALS,
    DEFAULT_SEEDS,
    parseRecordingCsv,
    runBatch
} = require('./sim_engine');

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
    // Keep coverage calculation active in CSV, but do not block MAVLink so UAV finishes K1 (A->B) without handover.
    runProxyCfg.coverage.block_both_directions = false;
    runProxyCfg.coverage.apply_to_probes = false;
    runProxyCfg.rssi = runProxyCfg.rssi || {};
    runProxyCfg.rssi.random_seed = 1;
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

    const cleanupProcs = () => {
        if (centralProc && !centralProc.killed) try { centralProc.kill(); } catch (_) {}
        if (proxyProc && !proxyProc.killed) try { proxyProc.kill(); } catch (_) {}
        try { fs.closeSync(centralLogFd); } catch (_) {}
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
            throw new Error(`udp_proxy.exe thoát sớm (code=${proxyProc.exitCode}): ${errLog}`);
        }

        centralProc = spawn(path.join(root, 'bin', 'central.exe'), ['--config', centralCfgPath], {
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
            const py = spawn('python', [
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

function createRunner(root) {
    const handoverDir = path.join(root, 'docs', 'ketqua', 'handover');
    const recordingsDir = path.join(root, 'recordings');
    const studyFile = path.join(handoverDir, 'study_results.json');
    const zones = JSON.parse(fs.readFileSync(path.join(root, 'config', 'zones.json'), 'utf8'));
    const proxyCfg = JSON.parse(fs.readFileSync(path.join(root, 'config', 'proxy.json'), 'utf8'));

    fs.mkdirSync(recordingsDir, { recursive: true });

    const state = {
        status: 'idle',
        activeTask: null,
        total: 0,
        completed: 0,
        percent: 0,
        currentRun: null,
        error: null,
        recordings: {},
        part1: { k1: {}, k2: {} },
        part2: { baseline: { k1: {}, k2: {} }, sweepH: { k1: {}, k2: {} }, sweepTTT: { k1: {}, k2: {} }, heatmap: {} },
        part3: { k1: {}, k2: {}, configs: {} }
    };

    function refreshRecordings() {
        const out = {};
        for (const [key, def] of Object.entries(RECORDING_DEFS)) {
            const p = path.join(recordingsDir, `${key}.csv`);
            const exists = fs.existsSync(p);
            let rows = 0;
            let updatedAt = null;
            if (exists) {
                const st = fs.statSync(p);
                updatedAt = st.mtime.toISOString();
                try {
                    rows = parseRecordingCsv(p).length;
                } catch (_) {
                    rows = 0;
                }
            }
            out[key] = {
                ...def,
                exists,
                rows,
                updatedAt,
                fileName: `${key}.csv`,
                relPath: `recordings/${key}.csv`,
                url: `/px4-dashboard/recordings/${key}.csv`
            };
        }
        state.recordings = out;
    }

    function loadSaved() {
        refreshRecordings();
        if (fs.existsSync(studyFile)) {
            try {
                const saved = JSON.parse(fs.readFileSync(studyFile, 'utf8'));
                if (saved.part1) state.part1 = saved.part1;
                if (saved.part2) state.part2 = saved.part2;
                if (saved.part3) state.part3 = saved.part3;
            } catch (_) {}
        }
    }
    loadSaved();

    function saveStudy() {
        fs.mkdirSync(handoverDir, { recursive: true });
        fs.writeFileSync(studyFile, JSON.stringify({
            updatedAt: new Date().toISOString(),
            part1: state.part1,
            part2: state.part2,
            part3: state.part3
        }, null, 2));
    }

    function loadSamplesMap() {
        refreshRecordings();
        const missing = Object.values(state.recordings).filter(r => !r.exists).map(r => r.fileName);
        if (missing.length) {
            throw new Error(`Thiếu file CSV bay thật: ${missing.join(', ')}. Hãy bấm các nút "Bay lấy CSV" trước.`);
        }
        const map = {};
        for (const key of Object.keys(RECORDING_DEFS)) {
            map[key] = parseRecordingCsv(path.join(recordingsDir, `${key}.csv`));
        }
        return map;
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
                    saveStudy();
                    next();
                } catch (err) {
                    state.status = 'error';
                    state.error = err.message;
                }
            }, 15);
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
        state.currentRun = `Đang bay PX4 SITL lấy CSV: ${recDef.title} (Không áp dụng handover)...`;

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

    function runPart1(method = 'ALL') {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try {
            samplesMap = loadSamplesMap();
        } catch (err) {
            state.status = 'error';
            state.error = err.message;
            return snapshot();
        }
        const targets = method === 'ALL' ? METHODS : [method];
        const tasks = [];
        for (const m of targets) {
            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                const sp = RECORDING_DEFS[key].speed;
                tasks.push({
                    label: `Phần 1 · ${m.toUpperCase()} · K1 (${sp} m/s, 200 seed, H=0, TTT=0)`,
                    fn: () => {
                        state.part1.k1[`${m}|${sp}`] = runBatch({
                            samples: samplesMap[key],
                            zones,
                            proxyCfg,
                            method: m,
                            hysteresisDb: 0,
                            tttMs: 0,
                            seeds: DEFAULT_SEEDS,
                            includeDetails: true
                        });
                    }
                });
            }
            tasks.push({
                label: `Phần 1 · ${m.toUpperCase()} · K2 (2 m/s, 200 seed, H=0, TTT=0)`,
                fn: () => {
                    state.part1.k2[m] = runBatch({
                        samples: samplesMap.K2_2ms,
                        zones,
                        proxyCfg,
                        method: m,
                        hysteresisDb: 0,
                        tttMs: 0,
                        seeds: DEFAULT_SEEDS,
                        includeDetails: true
                    });
                }
            });
        }
        state.activeTask = `part1_${method}`;
        runNextAsync(tasks);
        return snapshot();
    }

    function runPart2Baseline() {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try {
            samplesMap = loadSamplesMap();
        } catch (err) {
            state.status = 'error';
            state.error = err.message;
            return snapshot();
        }
        const tasks = [];
        for (const m of METHODS) {
            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                const sp = RECORDING_DEFS[key].speed;
                tasks.push({
                    label: `Phần 2 (GĐ1 Baseline) · ${m.toUpperCase()} · K1 ${sp} m/s (200 seed)`,
                    fn: () => {
                        state.part2.baseline.k1[`${m}|${sp}`] = runBatch({
                            samples: samplesMap[key], zones, proxyCfg, method: m, hysteresisDb: 0, tttMs: 0, seeds: DEFAULT_SEEDS, includeDetails: true
                        });
                    }
                });
            }
            tasks.push({
                label: `Phần 2 (GĐ1 Baseline) · ${m.toUpperCase()} · K2 2 m/s (200 seed)`,
                fn: () => {
                    state.part2.baseline.k2[m] = runBatch({
                        samples: samplesMap.K2_2ms, zones, proxyCfg, method: m, hysteresisDb: 0, tttMs: 0, seeds: DEFAULT_SEEDS, includeDetails: true
                    });
                }
            });
        }
        state.activeTask = 'part2_baseline';
        runNextAsync(tasks);
        return snapshot();
    }

    function runSweepH() {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try {
            samplesMap = loadSamplesMap();
        } catch (err) {
            state.status = 'error';
            state.error = err.message;
            return snapshot();
        }
        state.part2.sweepH = { k1: {}, k2: {} };
        const tasks = [];
        for (const m of METHODS) {
            for (const h of H_SWEEP_VALS) {
                for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                    const sp = RECORDING_DEFS[key].speed;
                    tasks.push({
                        label: `Quét H (TTT=0) · ${m.toUpperCase()} · H=${h} dB · K1 ${sp} m/s (200 seed)`,
                        fn: () => {
                            state.part2.sweepH.k1[`${m}|${h}|${sp}`] = runBatch({
                                samples: samplesMap[key], zones, proxyCfg, method: m, hysteresisDb: h, tttMs: 0, seeds: DEFAULT_SEEDS
                            });
                        }
                    });
                }
                tasks.push({
                    label: `Quét H (TTT=0) · ${m.toUpperCase()} · H=${h} dB · K2 2 m/s (200 seed)`,
                    fn: () => {
                        state.part2.sweepH.k2[`${m}|${h}`] = runBatch({
                            samples: samplesMap.K2_2ms, zones, proxyCfg, method: m, hysteresisDb: h, tttMs: 0, seeds: DEFAULT_SEEDS
                        });
                    }
                });
            }
        }
        state.activeTask = 'sweep_h';
        runNextAsync(tasks);
        return snapshot();
    }

    function runSweepTTT() {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try {
            samplesMap = loadSamplesMap();
        } catch (err) {
            state.status = 'error';
            state.error = err.message;
            return snapshot();
        }
        state.part2.sweepTTT = { k1: {}, k2: {} };
        const tasks = [];
        for (const m of METHODS) {
            for (const ttt of TTT_SWEEP_VALS) {
                for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                    const sp = RECORDING_DEFS[key].speed;
                    tasks.push({
                        label: `Quét TTT (H=0) · ${m.toUpperCase()} · TTT=${ttt} ms · K1 ${sp} m/s (200 seed)`,
                        fn: () => {
                            state.part2.sweepTTT.k1[`${m}|${ttt}|${sp}`] = runBatch({
                                samples: samplesMap[key], zones, proxyCfg, method: m, hysteresisDb: 0, tttMs: ttt, seeds: DEFAULT_SEEDS
                            });
                        }
                    });
                }
                tasks.push({
                    label: `Quét TTT (H=0) · ${m.toUpperCase()} · TTT=${ttt} ms · K2 2 m/s (200 seed)`,
                    fn: () => {
                        state.part2.sweepTTT.k2[`${m}|${ttt}`] = runBatch({
                            samples: samplesMap.K2_2ms, zones, proxyCfg, method: m, hysteresisDb: 0, tttMs: ttt, seeds: DEFAULT_SEEDS
                        });
                    }
                });
            }
        }
        state.activeTask = 'sweep_ttt';
        runNextAsync(tasks);
        return snapshot();
    }

    function runHeatmap(opts = {}) {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try {
            samplesMap = loadSamplesMap();
        } catch (err) {
            state.status = 'error';
            state.error = err.message;
            return snapshot();
        }
        const hMin = Number.isFinite(Number(opts.hMin)) ? Number(opts.hMin) : 0;
        const hMax = Number.isFinite(Number(opts.hMax)) ? Number(opts.hMax) : 6;
        const tttMin = Number.isFinite(Number(opts.tttMin)) ? Number(opts.tttMin) : 0;
        const tttMax = Number.isFinite(Number(opts.tttMax)) ? Number(opts.tttMax) : 500;
        const hVals = H_SWEEP_VALS.filter(h => h >= hMin && h <= hMax);
        const tttVals = TTT_SWEEP_VALS.filter(t => t >= tttMin && t <= tttMax);

        state.part2.heatmap = { hVals, tttVals, cells: {} };
        const tasks = [];
        for (const m of METHODS) {
            for (const h of hVals) {
                for (const ttt of tttVals) {
                    tasks.push({
                        label: `Heatmap H×TTT · ${m.toUpperCase()} · H=${h} dB, TTT=${ttt} ms (200 seed)`,
                        fn: () => {
                            const k1Runs = {};
                            let worstRlf = 0;
                            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                                const sp = RECORDING_DEFS[key].speed;
                                const r = runBatch({
                                    samples: samplesMap[key], zones, proxyCfg, method: m, hysteresisDb: h, tttMs: ttt, seeds: DEFAULT_SEEDS
                                });
                                k1Runs[sp] = r;
                                if (r.rlfPct.mean > worstRlf) worstRlf = r.rlfPct.mean;
                            }
                            const k2 = runBatch({
                                samples: samplesMap.K2_2ms, zones, proxyCfg, method: m, hysteresisDb: h, tttMs: ttt, seeds: DEFAULT_SEEDS
                            });
                            state.part2.heatmap.cells[`${m}|${h}|${ttt}`] = {
                                method: m,
                                h,
                                ttt,
                                worstRlfPct: worstRlf,
                                pingPongPerMin: k2.pingPongPerMin.mean,
                                handoversPerMin: k2.handoversPerMin.mean,
                                maxGapMs: k2.maxGapMs.mean,
                                k1: k1Runs,
                                k2
                            };
                        }
                    });
                }
            }
        }
        state.activeTask = 'heatmap';
        runNextAsync(tasks);
        return snapshot();
    }

    function runPart3(configs = {}) {
        if (state.status === 'running') return snapshot();
        let samplesMap;
        try {
            samplesMap = loadSamplesMap();
        } catch (err) {
            state.status = 'error';
            state.error = err.message;
            return snapshot();
        }
        state.part3 = { k1: {}, k2: {}, configs };
        const tasks = [];
        for (const m of METHODS) {
            const cfg = configs[m] || { h: 2, ttt: 400 };
            for (const key of ['K1_2ms', 'K1_5ms', 'K1_10ms']) {
                const sp = RECORDING_DEFS[key].speed;
                tasks.push({
                    label: `Phần 3 (Điểm khuyến nghị) · ${m.toUpperCase()} (H=${cfg.h}, TTT=${cfg.ttt}) · K1 ${sp} m/s`,
                    fn: () => {
                        state.part3.k1[`${m}|${sp}`] = runBatch({
                            samples: samplesMap[key], zones, proxyCfg, method: m, hysteresisDb: cfg.h, tttMs: cfg.ttt, seeds: DEFAULT_SEEDS, includeDetails: true
                        });
                    }
                });
            }
            tasks.push({
                label: `Phần 3 (Điểm khuyến nghị) · ${m.toUpperCase()} (H=${cfg.h}, TTT=${cfg.ttt}) · K2 2 m/s`,
                fn: () => {
                    state.part3.k2[m] = runBatch({
                        samples: samplesMap.K2_2ms, zones, proxyCfg, method: m, hysteresisDb: cfg.h, tttMs: cfg.ttt, seeds: DEFAULT_SEEDS, includeDetails: true
                    });
                }
            });
        }
        state.activeTask = 'part3';
        runNextAsync(tasks);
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
        state.part1 = { k1: {}, k2: {} };
        state.part2 = { baseline: { k1: {}, k2: {} }, sweepH: { k1: {}, k2: {} }, sweepTTT: { k1: {}, k2: {} }, heatmap: {} };
        state.part3 = { k1: {}, k2: {}, configs: {} };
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
            status: state.status,
            activeTask: state.activeTask,
            total: state.total,
            completed: state.completed,
            percent: state.percent,
            currentRun: state.currentRun,
            error: state.error,
            recordings: state.recordings,
            part1: state.part1,
            part2: state.part2,
            part3: state.part3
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
        runPart2Baseline,
        runSweepH,
        runSweepTTT,
        runHeatmap,
        runPart3,
        stop,
        clearStudy,
        readRecordingCsv,
        loadSaved,
        snapshot
    };
}

module.exports = { createRunner, RECORDING_DEFS };
