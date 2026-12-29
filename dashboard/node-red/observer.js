'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { spawn, execFileSync } = require('node:child_process');

const VALID_MODES = ['rssi', 'saw', 'topsis'];
const ROOT = path.resolve(__dirname, '../..');
const OUTPUT = process.env.PBL3_OUT_DIR || path.join(ROOT, 'out');
const WINDOW_BYTES = 96 * 1024;
const PROXY_AGE = 3000;
const LOAD_AGE = 1500;
const CENTRAL_AGE = 5000;
const FLIGHT_ALT_LOCK_M = 1.5;
const FLIGHT_SPEED_LOCK_MS = 0.45;

function readJson(file) {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function readJsonOptional(file, fallback = {}) {
    try {
        return readJson(file);
    } catch (error) {
        if (error.code === 'ENOENT') return fallback;
        throw error;
    }
}

function loadBuildingsFromSdf(root) {
    const sdfPath = path.join(root, 'simulation', 'worlds', 'map_PBL3.sdf');
    if (!fs.existsSync(sdfPath)) return [];
    const text = fs.readFileSync(sdfPath, 'utf8');
    const out = [];
    const modelRe = /<model\s+name=['"]([^'"]+)['"]>([\s\S]*?)<\/model>/g;
    let m;
    while ((m = modelRe.exec(text)) !== null) {
        const name = m[1];
        const body = m[2];
        if (!/building/i.test(name)) continue;
        const poseMatch = body.match(/<pose>([^<]+)<\/pose>/);
        const sizeMatch = body.match(/<box>\s*<size>([^<]+)<\/size>/);
        if (!poseMatch || !sizeMatch) continue;
        const p = poseMatch[1].trim().split(/\s+/).map(Number);
        const s = sizeMatch[1].trim().split(/\s+/).map(Number);
        if (p.length < 3 || s.length < 3 || [...p.slice(0, 3), ...s.slice(0, 3)].some(v => !Number.isFinite(v))) continue;
        const [cx, cy, cz] = p;
        const [sx, sy, sz] = s;
        out.push({
            name,
            minX: cx - sx / 2, maxX: cx + sx / 2,
            minY: cy - sy / 2, maxY: cy + sy / 2,
            minZ: Math.max(0, cz - sz / 2), maxZ: cz + sz / 2,
            height: Number(sz.toFixed(1))
        });
    }
    return out;
}

function fresh(timestamp, now, limit) {
    return Number.isFinite(timestamp) && timestamp <= now && now - timestamp <= limit;
}

function logText(snapshot) {
    return snapshot?.raw.replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, '') ?? '';
}

function snapshot(file, capacity = WINDOW_BYTES, head = false) {
    let fd;
    try {
        fd = fs.openSync(file, 'r');
        const stat = fs.fstatSync(fd);
        const start = head ? 0 : Math.max(0, stat.size - capacity);
        const buffer = Buffer.alloc(Math.min(capacity, stat.size - start));
        const bytes = fs.readSync(fd, buffer, 0, buffer.length, start);
        const raw = buffer.toString('utf8', 0, bytes);
        return { raw, start, size: start + bytes, mtime: stat.mtimeMs, id: stat.ino };
    } catch (error) {
        if (error.code === 'ENOENT') return null;
        throw error;
    } finally {
        if (fd !== undefined) fs.closeSync(fd);
    }
}

function csvLine(line) {
    return (line + ',').matchAll(/(?:"((?:[^"]|"")*)"|([^",]*)),/g);
}

function values(line) {
    return Array.from(csvLine(line), entry => entry[1]?.replaceAll('""', '"') ?? entry[2]);
}

function snapshotHeader(file) {
    const fd = fs.openSync(file, 'r');
    try {
        const data = Buffer.alloc(4096);
        return values(data.toString('utf8', 0, fs.readSync(fd, data, 0, data.length, 0)).split(/\r?\n/)[0]);
    } finally {
        fs.closeSync(fd);
    }
}

function csv(file, required) {
    const data = snapshot(file);
    if (!data) return [];
    const header = snapshotHeader(file);
    if (required.some(key => !header.includes(key))) throw new Error('Schema CSV không hợp lệ: ' + path.basename(file));
    const lines = data.raw.split('\n');
    lines.shift();
    lines.pop();
    return lines.filter(line => line.trim()).map(line => {
        const fields = values(line.replace(/\r$/, ''));
        if (fields.length !== header.length) throw new Error('Dòng CSV không hợp lệ: ' + path.basename(file));
        return Object.fromEntries(header.map((key, i) => [key, fields[i]]));
    });
}

function latest(directory, pattern) {
    try {
        const name = fs.readdirSync(directory).filter(file => pattern.test(file)).sort().at(-1);
        return name ? path.join(directory, name) : null;
    } catch (error) {
        if (error.code === 'ENOENT') return null;
        throw error;
    }
}

function numeric(value, low = -Infinity, high = Infinity) {
    if (value == null || value.trim() === '') return null;
    const n = Number(value);
    return Number.isFinite(n) && n >= low && n <= high ? n : null;
}

function gatewayLoad(row, at) {
    const source = numeric(row?.unix_time_ms, 1);
    const received = numeric(row?.received_unix_ms, 1);
    const queued = numeric(row?.command_queued, 0);
    const capacity = numeric(row?.command_capacity, 1);
    if (fresh(source, at, LOAD_AGE) && fresh(received, at, LOAD_AGE) && source <= received &&
        Number.isSafeInteger(queued) && Number.isSafeInteger(capacity) && queued <= capacity) {
        return queued / capacity;
    }
    return null;
}

function groups(rows) {
    const batches = new Map();
    for (const row of rows) {
        const key = row.unix_ms + ':' + row.elapsed_ms + ':' + row.sysid;
        if (!batches.has(key)) batches.set(key, []);
        batches.get(key).push(row);
    }
    return [...batches.values()];
}

function decode(rows) {
    const row = rows[0];
    const stamp = numeric(row.unix_ms, 1);
    const elapsed = numeric(row.elapsed_ms, 0);
    const sysid = numeric(row.sysid, 1, 255);
    const ids = rows.map(r => r.gateway_id);
    const selected = rows.filter(r => r.selected === '1');
    if (![stamp, elapsed, sysid].every(Number.isSafeInteger) || selected.length > 1 ||
        new Set(ids).size !== rows.length || rows.some(r => !/^[a-z\d_-]+$/i.test(r.gateway_id) ||
        !['0', '1'].includes(r.selected) || r.position_status !== row.position_status) ||
        !['VALID', 'STALE', 'NO_POSITION', 'TRANSFORM_NOT_CONFIGURED'].includes(row.position_status)) return null;
    const xyz = ['world_x_m', 'world_y_m', 'world_z_m'].map(key => numeric(row[key]));
    const age = numeric(row.position_age_ms, 0);
    const links = Object.fromEntries(rows.map(r => {
        const sent = numeric(r.probe_n_sent, 0);
        const ok = numeric(r.probe_n_ok, 0);
        const probesValid = Number.isSafeInteger(sent) && Number.isSafeInteger(ok) && ok <= sent;
        return [r.gateway_id, {
            rssi: row.position_status === 'VALID' ? numeric(r.rssi_dbm) : null,
            rt: row.position_status === 'VALID' ? numeric(r.rt_est_s, 0) : null,
            rtt: probesValid && ok > 0 ? numeric(r.rtt_mean_ms, 0) : null,
            loss: probesValid && sent > 0 ? numeric(r.probe_loss_ratio, 0, 1) : null,
            range: row.position_status === 'VALID' ? ({ '1': true, '0': false })[r.in_range] ?? null : null,
            los: ['los', 'nlos'].includes(r.synthetic_channel) ? r.synthetic_channel : null,
            load: null, saw: null
        }];
    }));
    return {
        stamp, elapsed, sysid, ids, links, status: row.position_status, age,
        position: row.position_status === 'VALID' && xyz.every(Number.isFinite) ? xyz : null,
        serving: selected[0]?.gateway_id ?? 'NONE',
        txDropTotal: numeric(row.tx_drop_total, 0),
        txOrigTotal: numeric(row.tx_orig_total, 0)
    };
}

function create(options = {}) {
    const root = options.root || ROOT;
    const output = options.output || OUTPUT;
    const proxyDir = path.join(output, 'proxy_metrics');
    const centralDir = path.join(output, 'central_metrics');
    const logDir = path.join(output, 'dashboard-live');
    const zones = readJson(path.join(root, 'config/zones.json'));
    const buildings = loadBuildingsFromSdf(root);
    const centralConfigPath = path.join(root, 'config', 'central.json');
    let managedCentral = null;
    let switchState = { busy: false, target: null, error: null, message: null, at: null };
    let session, current, trail, events, counts, previousSwap, ackCursor;

    function readConfiguredMode() {
        const cfg = readJsonOptional(centralConfigPath, null);
        const m = String(cfg?.handover?.mode || 'rssi').toLowerCase();
        return VALID_MODES.includes(m) ? m : 'rssi';
    }
    function readConfiguredAdaptive() {
        const cfg = readJsonOptional(centralConfigPath, null);
        return Boolean(cfg?.handover?.adaptive_ttt?.enabled);
    }
    function stopManagedCentral() {
        if (managedCentral && !managedCentral.killed) {
            try { managedCentral.kill('SIGKILL'); } catch (_) {}
        }
        managedCentral = null;
    }
    process.once('exit', stopManagedCentral);

    function computeFlightState(now = Date.now()) {
        const active = Boolean(current && fresh(current.stamp, now, PROXY_AGE));
        const pos = active && current.position ? current.position : null;
        if (!pos) {
            return { inFlight: false, altitude: null, speedMs: 0, reason: 'Chưa bay / chờ PX4 — có thể đổi thuật toán' };
        }
        const altitude = pos[2];
        let speedMs = 0;
        for (let i = trail.length - 2; i >= 0; i--) {
            const prev = trail[i];
            if (!prev?.position) continue;
            const dtSec = (current.stamp - prev.stamp) / 1000;
            if (dtSec < 0.35) continue;
            if (dtSec > 2.0) break;
            speedMs = Math.hypot(pos[0] - prev.position[0], pos[1] - prev.position[1], pos[2] - prev.position[2]) / dtSec;
            break;
        }
        const inFlight = altitude > FLIGHT_ALT_LOCK_M || speedMs > FLIGHT_SPEED_LOCK_MS;
        const reason = inFlight
            ? `Đang bay (cao ${altitude.toFixed(1)} m · ${speedMs.toFixed(1)} m/s) — khóa đổi thuật toán`
            : `Đứng yên (cao ${altitude.toFixed(1)} m · ${speedMs.toFixed(1)} m/s) — có thể đổi thuật toán`;
        return { inFlight, altitude, speedMs, reason };
    }

    async function switchAlgorithm(mode, adaptiveEnabled = null) {
        const nextMode = String(mode || readConfiguredMode() || 'rssi').toLowerCase();
        const nextAdaptive = typeof adaptiveEnabled === 'boolean' ? adaptiveEnabled : readConfiguredAdaptive();
        if (!VALID_MODES.includes(nextMode)) {
            switchState = { busy: false, target: nextMode, error: `Thuật toán không hợp lệ: ${mode}`, message: null, at: Date.now() };
            return observe();
        }
        if (switchState.busy) return observe();

        observe();
        const flight = computeFlightState(Date.now());
        if (flight.inFlight) {
            switchState = {
                busy: false,
                target: nextMode,
                error: `Khóa an toàn: UAV đang bay (cao ${flight.altitude.toFixed(1)} m, tốc độ ${flight.speedMs.toFixed(1)} m/s). Chỉ được đổi thuật toán khi đứng yên trên mặt đất!`,
                message: null,
                at: Date.now()
            };
            return observe();
        }

        const label = nextMode.toUpperCase() + (nextAdaptive ? ' + Adaptive' : '');
        switchState = { busy: true, target: nextMode, error: null, message: `Đang chuyển sang ${label}...`, at: Date.now() };
        try {
            const cfg = readJson(centralConfigPath);
            cfg.handover = cfg.handover || {};
            cfg.handover.mode = nextMode;
            cfg.handover.adaptive_ttt = {
                base_ttt_ms: 400,
                min_ttt_ms: 100,
                max_ttt_ms: 640,
                ref_rt_s: 6.0,
                ...(cfg.handover.adaptive_ttt || {}),
                enabled: nextAdaptive
            };
            fs.writeFileSync(centralConfigPath, JSON.stringify(cfg, null, 2) + '\n', 'utf8');

            stopManagedCentral();
            const isWin = process.platform === 'win32';
            if (isWin) {
                try { execFileSync('taskkill', ['/F', '/IM', 'central.exe'], { stdio: 'ignore' }); } catch (_) {}
            } else {
                try { execFileSync('pkill', ['-9', '-f', 'bin/central\\.exe'], { stdio: 'ignore' }); } catch (_) {}
            }
            await new Promise(resolve => setTimeout(resolve, 400));

            fs.mkdirSync(logDir, { recursive: true });
            const centralLogPath = path.join(logDir, 'central.log');
            const logFd = fs.openSync(centralLogPath, 'w');
            ackCursor = null;

            const exePath = path.join(root, 'bin', 'central.exe');
            const child = isWin
                ? spawn(exePath, ['--config', centralConfigPath], { cwd: root, stdio: ['ignore', logFd, logFd] })
                : spawn('wine', [exePath, '--config', centralConfigPath], { cwd: root, stdio: ['ignore', logFd, logFd] });
            try { fs.closeSync(logFd); } catch (_) {}

            let spawnErr = null;
            child.on('error', err => { spawnErr = err; });
            managedCentral = child;

            await new Promise(resolve => setTimeout(resolve, 1100));
            if (spawnErr) throw spawnErr;
            if (child.exitCode !== null) {
                const errText = fs.existsSync(centralLogPath) ? fs.readFileSync(centralLogPath, 'utf8').trim() : '';
                throw new Error(`central.exe thoát sớm (code=${child.exitCode}): ${errText || 'không rõ nguyên nhân'}`);
            }

            switchState = { busy: false, target: nextMode, error: null, message: `Đã chuyển sang ${label} · Sẵn sàng bay!`, at: Date.now() };
        } catch (error) {
            switchState = { busy: false, target: nextMode, error: error.message, message: null, at: Date.now() };
        }
        return observe();
    }

    function reset(key) {
        session = key;
        current = null;
        trail = [];
        events = [];
        counts = { handover: 0, ping: 0, none: 0, ack: 0 };
        previousSwap = null;
        ackCursor = null;
    }
    reset(null);

    function record(now, kind, from, to, extra = {}) {
        events.unshift({ time: now, kind, from, to, ...extra });
        if (events.length > 100) events.pop();
    }

    function ingest(frame) {
        if (current && (frame.sysid !== current.sysid || frame.elapsed <= current.elapsed)) return;
        const previous = current?.serving;
        if (previous !== frame.serving) {
            if (frame.serving === 'NONE') counts.none++;
            const adjacent = current && frame.elapsed - current.elapsed <= 1500;
            const swap = adjacent && previous !== 'NONE' && frame.serving !== 'NONE';
            const ping = swap && previousSwap?.from === frame.serving &&
                previousSwap.to === previous && frame.elapsed - previousSwap.elapsed <= 5000;
            if (swap) counts.handover++;
            if (ping) counts.ping++;
            previousSwap = swap ? { from: previous, to: frame.serving, elapsed: frame.elapsed } : null;
            record(frame.stamp, 'Proxy CSV', previous ?? null, frame.serving, { ping, uncertain: !adjacent });
        } else if (current && frame.elapsed - current.elapsed > 1500) {
            previousSwap = null;
        }
        current = frame;
        trail.push({ stamp: frame.stamp, position: frame.position, links: frame.links });
        if (trail.length > 120) trail.shift();
    }

    function observe(now = Date.now()) {
        const warnings = [];
        const readCentral = (file, columns) => {
            if (!file) return [];
            try { return csv(file, columns); }
            catch (error) { warnings.push(error.message); return []; }
        };
        const newer = latest(proxyDir, /^proxy_metrics_\d+_\d+\.csv$/);
        if (newer !== session) reset(newer);
        const proxyLog = snapshot(path.join(logDir, 'proxy.log'));
        const centralLog = snapshot(path.join(logDir, 'central.log'));
        const proxyHead = snapshot(path.join(logDir, 'proxy.log'), 4096, true);
        const centralHead = snapshot(path.join(logDir, 'central.log'), 4096, true);
        const proxyMatches = session && logText(proxyHead).includes(path.basename(session));
        const proxyMode = proxyMatches && fresh(proxyLog?.mtime, now, CENTRAL_AGE)
            ? [...logText(proxyLog).matchAll(/Handover=(CENTRAL|RSSI_AUTO|MANUAL)\b/g)].at(-1)?.[1] : null;
        const centralHeadText = logText(centralHead);
        const centralText = logText(centralLog);
        const centralLogFresh = fresh(centralLog?.mtime, now, CENTRAL_AGE);
        const centralMode = centralLogFresh
            ? [...centralHeadText.matchAll(/\[Central\] Listening [^\r\n]+ mode=(manual|auto|rssi|saw|topsis)\b/g)].at(-1)?.[1] : null;
        const centralAtttMatch = centralLogFresh
            ? [...centralHeadText.matchAll(/\[Central\] Listening [^\r\n]+ attt=(on|off)\b/g)].at(-1)?.[1] : null;
        const centralAdaptive = centralAtttMatch ? centralAtttMatch === 'on' : null;
        const loadsFile = centralLogFresh &&
            centralHeadText.match(/Gateway load CSV: .*?(central_gateway_load_\d+_\d+\.csv)/)?.[1];
        const reportsFile = centralLogFresh &&
            centralHeadText.match(/Proxy metrics CSV: .*?(central_proxy_metrics_\d+_\d+\.csv)/)?.[1];
        const loadPath = loadsFile ? path.join(centralDir, loadsFile) : latest(centralDir, /^central_gateway_load_\d+_\d+\.csv$/);
        const reportPath = reportsFile ? path.join(centralDir, reportsFile) : latest(centralDir, /^central_proxy_metrics_\d+_\d+\.csv$/);
        const loads = readCentral(loadPath, ['gateway_id', 'session_id', 'command_queued', 'command_capacity', 'unix_time_ms', 'received_unix_ms']);
        const reports = readCentral(reportPath, ['gateway_id', 'gateway_session_id', 'source_unix_ms', 'sysid']);
        const batches = session ? groups(csv(session, ['elapsed_ms', 'unix_ms', 'sysid', 'gateway_id', 'selected', 'position_status'])) : [];
        const previousIds = current?.ids.length;
        const widest = Math.max(previousIds || 0, ...batches.map(batch => batch.length));
        let frames = batches.filter(batch => batch.length === widest).map(decode)
            .filter(frame => frame && fresh(frame.stamp, now, PROXY_AGE) && (!current || frame.elapsed > current.elapsed));
        if (!current) frames = frames.slice(-1);

        const gw = Object.create(null);
        const gatewayUpdates = Object.create(null);
        const liveLoads = Object.create(null);
        const acceptEvidence = (id, stamp, status) => {
            if (stamp !== null && stamp >= (gatewayUpdates[id] ?? 0)) {
                gw[id] = status;
                gatewayUpdates[id] = stamp;
            }
        };
        for (const report of reports) {
            const source = numeric(report.source_unix_ms, 1);
            const received = numeric(report.received_unix_ms, 1);
            if (source === null || received === null || source > received || received > now) continue;
            acceptEvidence(report.gateway_id, received, fresh(source, now, LOAD_AGE) && fresh(received, now, LOAD_AGE) ? 'Online' : 'Stale');
        }
        const latestLoads = Object.fromEntries(loads.map(r => [r.gateway_id, r]));
        const latestReports = Object.fromEntries(reports.map(r => [r.gateway_id, r]));
        for (const [id, value] of Object.entries(latestLoads)) {
            const stamp = numeric(value.received_unix_ms, 1);
            if (stamp === null || stamp > now) continue;
            const report = latestReports[id];
            const reportStamp = numeric(report?.received_unix_ms, 1);
            if (reportStamp !== null && reportStamp >= stamp && value.session_id !== report.gateway_session_id) continue;
            liveLoads[id] = gatewayLoad(value, now);
            const source = numeric(value.unix_time_ms, 1);
            if (source !== null && source <= stamp) {
                acceptEvidence(id, stamp, fresh(source, now, LOAD_AGE) && fresh(stamp, now, LOAD_AGE) ? 'Online' : 'Stale');
            }
        }
        const stats = centralText.split(/\r?\n/).filter(l => l.startsWith('[Central STATS]')).at(-1);
        if (stats && centralLogFresh) {
            for (const match of stats.matchAll(/\bgw([A-Za-z\d_-]+)=(UP|DOWN)\b/g)) {
                const id = match[1];
                acceptEvidence(id, centralLog.mtime, match[2] === 'UP' ? 'Online' : 'Offline');
                if (match[2] === 'DOWN' && gw[id] === 'Offline') liveLoads[id] = null;
            }
        }
        for (const frame of [...(current && fresh(current.stamp, now, PROXY_AGE) ? [current] : []), ...frames]) {
            for (const id of frame.ids) {
                const report = reports.findLast(r => r.gateway_id === id && Number(r.sysid) === frame.sysid &&
                    Number(r.source_unix_ms) === frame.stamp);
                const load = loads.findLast(r => r.gateway_id === id &&
                    fresh(Number(r.received_unix_ms), frame.stamp, LOAD_AGE) &&
                    fresh(Number(r.unix_time_ms), frame.stamp, LOAD_AGE) &&
                    (!report || r.session_id === report.gateway_session_id));
                const link = frame.links[id];
                link.load = gatewayLoad(load, frame.stamp);
                link.saw = null;
                link.sawStamp = null;
                if (report && link.load !== null && link.range === true && link.rssi !== null && link.rt !== null) {
                    link.saw = (Math.min(1, Math.max(0, (link.rssi + 90) / 50)) +
                        Math.min(1, link.rt / 10) + 1 - link.load) / 3;
                    link.sawStamp = numeric(load.unix_time_ms, 1);
                }
            }
            if (frame !== current) ingest(frame);
        }
        if (centralLog) {
            if (ackCursor && ackCursor.id === centralLog.id && centralLog.size >= ackCursor.size &&
                ackCursor.size >= centralLog.start && current && fresh(current.stamp, now, PROXY_AGE) &&
                proxyMode === 'CENTRAL' && centralMode) {
                const raw = Buffer.from(centralLog.raw);
                const added = raw.subarray(ackCursor.size - centralLog.start).toString();
                for (const match of added.matchAll(/\[Central\] Handover confirmed: SYSID=(\d+) -> Gateway ([^\s]+)\r?\n/g)) {
                    if (Number(match[1]) !== current.sysid) continue;
                    counts.ack++;
                    record(now, 'Central ACK', null, match[2], { received: true });
                }
            }
            const suffix = centralLog.raw.split('\n').at(-1);
            ackCursor = { id: centralLog.id, size: centralLog.size - Buffer.byteLength(suffix) };
        }
        const active = current && fresh(current.stamp, now, PROXY_AGE);
        const sim = active && current.position && current.age !== null &&
            current.age + now - current.stamp < PROXY_AGE;
        const centralSeen = Math.max(centralLog?.mtime ?? 0, ...Object.values(gatewayUpdates));
        const latestLinks = Object.fromEntries((active ? current.ids : zones.gateways.map(g => g.id)).map(id => {
            const live = active ? current.links[id] : {};
            return [id, {
                ...live,
                load: liveLoads[id] ?? null,
                saw: sim && fresh(live.sawStamp, now, LOAD_AGE) && gw[id] !== 'Offline' ? live.saw : null,
                ...(sim ? {} : { rssi: null, rt: null, saw: null, range: null })
            }];
        }));
        const flight = computeFlightState(now);
        const effMode = centralMode || readConfiguredMode();
        const effAdaptive = centralAdaptive !== null ? centralAdaptive : readConfiguredAdaptive();
        const algoLabel = effMode.toUpperCase() + (effAdaptive ? ' + Adaptive' : '');
        return {
            now,
            world: zones.world_name,
            zones: zones.gateways,
            buildings,
            ackAvailable: Boolean(active && proxyMode === 'CENTRAL' && centralMode),
            session: session ? path.basename(session) : null,
            states: {
                proxy: active ? 'Online' : current ? 'Stale' : 'Offline',
                central: centralMode || (stats && centralLogFresh) || Object.values(gw).includes('Online')
                    ? 'Online' : centralSeen ? 'Stale' : 'Unknown',
                simulation: sim ? 'Online' : active ? 'Unknown' : current ? 'Stale' : 'Unknown',
                gateways: gw
            },
            updates: {
                proxy: current?.stamp ?? null,
                simulation: sim ? current.stamp - current.age : null,
                central: centralSeen || null,
                gateways: gatewayUpdates
            },
            algorithm: (centralMode || active) ? ('Central · ' + algoLabel) : 'Unknown',
            activeMode: effMode,
            adaptiveEnabled: effAdaptive,
            txDropTotal: active ? (current?.txDropTotal ?? 0) : 0,
            flight,
            switchState: { ...switchState },
            current: active ? { ...current, position: sim ? current.position : null } : null,
            links: latestLinks,
            chart: active ? trail : [],
            events,
            counts,
            warnings
        };
    }

    return { observe, switchAlgorithm };
}

module.exports = { create };
