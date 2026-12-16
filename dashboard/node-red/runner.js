'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');

const ROOT = path.resolve(__dirname, '../..');
const EXP_DIR = path.join(ROOT, 'out', 'experiments');
const HANDOVER_DIR = path.join(ROOT, 'docs', 'ketquahandover');
const RESULTS_FILE = path.join(EXP_DIR, 'results.json');
const HANDOVER_RESULTS_FILE = path.join(HANDOVER_DIR, 'results.json');
const STATUS_FILE = path.join(EXP_DIR, 'status.json');
const STOP_FLAG = path.join(EXP_DIR, 'stop.flag');
const PLANS_DIR = path.join(ROOT, 'config', 'plans');
const ZONES_FILE = path.join(ROOT, 'config', 'zones.json');
const RUNNER_SCRIPT = path.join(ROOT, 'scripts', 'experiment_runner.py');
const EARTH_RADIUS_M = 6378137.0;
const SCENARIO_PLANS = {
    K1: 'config/plans/K1_K3.plan',
    K2: 'config/plans/K2.plan',
    K3: 'config/plans/K1_K3.plan',
    K4a: 'config/plans/K4a.plan',
    K4b: 'config/plans/K4b.plan',
};

let activeProc = null;

function readJsonSafe(file, fallback) {
    try {
        return JSON.parse(fs.readFileSync(file, 'utf8'));
    } catch {
        return fallback;
    }
}

function listPlans() {
    try {
        return fs.readdirSync(PLANS_DIR)
            .filter(name => name.endsWith('.plan'))
            .sort()
            .map(name => `config/plans/${name}`);
    } catch {
        return [];
    }
}

function parsePlanTrajectory(relOrAbsPath) {
    try {
        const full = path.isAbsolute(relOrAbsPath) ? relOrAbsPath : path.join(ROOT, relOrAbsPath);
        const plan = JSON.parse(fs.readFileSync(full, 'utf8'));
        const mission = plan.mission || {};
        const home = mission.plannedHomePosition || [47.397742, 8.545594, 488];
        const homeLat = Number(home[0]);
        const homeLon = Number(home[1]);
        const cosLat = Math.cos((homeLat * Math.PI) / 180);
        const pts = [];
        for (const item of mission.items || []) {
            if (item.type !== 'SimpleItem' || !Array.isArray(item.params)) continue;
            const lat = item.params[4];
            const lon = item.params[5];
            if (lat == null || lon == null || (Number(lat) === 0 && Number(lon) === 0)) continue;
            const x = ((Number(lon) - homeLon) * Math.PI / 180) * EARTH_RADIUS_M * cosLat;
            const y = ((Number(lat) - homeLat) * Math.PI / 180) * EARTH_RADIUS_M;
            pts.push({ x: Number(x.toFixed(2)), y: Number(y.toFixed(2)) });
        }
        return pts;
    } catch {
        return [];
    }
}

function getZones() {
    const data = readJsonSafe(ZONES_FILE, { gateways: [] });
    return Array.isArray(data.gateways) ? data.gateways : [];
}

function getTrajectories() {
    const out = {};
    for (const [sc, rel] of Object.entries(SCENARIO_PLANS)) {
        out[sc] = parsePlanTrajectory(rel);
    }
    return out;
}

function getState() {
    const results = fs.existsSync(HANDOVER_RESULTS_FILE)
        ? readJsonSafe(HANDOVER_RESULTS_FILE, { scenarios: {} })
        : readJsonSafe(RESULTS_FILE, { scenarios: {} });
    const status = readJsonSafe(STATUS_FILE, {
        running: false,
        scenario: null,
        algo: null,
        current_run: 0,
        total_runs: 0,
        phase: 'idle',
        message: 'Chưa chạy phiên đo nào.',
    });
    if (activeProc && activeProc.exitCode === null) {
        status.running = true;
    } else if (status.running && !activeProc) {
        status.running = false;
    }
    return {
        scenarios: results.scenarios || {},
        live_uav: results.live_uav || null,
        zones: getZones(),
        trajectories: getTrajectories(),
        status,
        plans: listPlans(),
    };
}

function startRun({ scenario, algo, plan, repeats = 5 }) {
    if (activeProc && activeProc.exitCode === null) {
        return { ok: false, error: 'Đang có phiên đo chạy. Hãy chờ hoàn tất hoặc bấm Dừng.' };
    }
    if (!['K1', 'K2', 'K3', 'K4a', 'K4b'].includes(scenario)) {
        return { ok: false, error: 'Kịch bản không hợp lệ.' };
    }
    if (!['A1', 'A2', 'A3', 'A4', 'ALL'].includes(algo)) {
        return { ok: false, error: 'Thuật toán không hợp lệ.' };
    }
    const planPath = path.isAbsolute(plan) ? plan : path.join(ROOT, plan);
    if (!fs.existsSync(planPath)) {
        return { ok: false, error: `Không tìm thấy file plan: ${plan}` };
    }
    const count = Math.max(1, Math.min(50, Number(repeats) || 5));
    fs.mkdirSync(EXP_DIR, { recursive: true });
    if (fs.existsSync(STOP_FLAG)) fs.unlinkSync(STOP_FLAG);

    const logStream = fs.createWriteStream(path.join(EXP_DIR, 'runner_proc.log'), { flags: 'a' });
    activeProc = spawn(
        'python',
        [RUNNER_SCRIPT, '--scenario', scenario, '--algo', algo, '--plan', planPath, '--repeats', String(count)],
        { cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'] }
    );
    activeProc.stdout.pipe(logStream);
    activeProc.stderr.pipe(logStream);
    activeProc.on('error', (err) => {
        fs.writeFileSync(STATUS_FILE, JSON.stringify({
            running: false, scenario, algo, current_run: 0, total_runs: count,
            phase: 'error', message: `Không chạy được python: ${err.message}`, updated_ms: Date.now()
        }, null, 2));
        activeProc = null;
    });
    activeProc.on('exit', (code) => {
        logStream.end();
        if (code && code !== 0 && !fs.existsSync(STATUS_FILE)) {
            fs.writeFileSync(STATUS_FILE, JSON.stringify({
                running: false, scenario, algo, current_run: 0, total_runs: count,
                phase: 'error', message: `experiment_runner.py thoát với mã lỗi ${code}. Xem out/experiments/runner_proc.log`, updated_ms: Date.now()
            }, null, 2));
        }
        activeProc = null;
    });
    return { ok: true };
}

function stopRun() {
    fs.mkdirSync(EXP_DIR, { recursive: true });
    fs.writeFileSync(STOP_FLAG, 'stop\n', 'utf8');
    if (activeProc && activeProc.exitCode === null) {
        activeProc.kill('SIGTERM');
    }
    return { ok: true };
}

module.exports = { getState, startRun, stopRun };
