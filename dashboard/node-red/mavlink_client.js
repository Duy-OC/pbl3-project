'use strict';

const net = require('node:net');
const { EventEmitter } = require('node:events');

// CRC-16/MCRF4XX (X.25) used by MAVLink v1/v2
function crcAccumulate(byte, crc) {
    let tmp = (byte ^ (crc & 0xff)) & 0xff;
    tmp ^= (tmp << 4) & 0xff;
    return ((crc >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4)) & 0xffff;
}

function computeMavlinkCrc(buf, crcExtra) {
    let crc = 0xffff;
    for (let i = 0; i < buf.length; i++) {
        crc = crcAccumulate(buf[i], crc);
    }
    crc = crcAccumulate(crcExtra & 0xff, crc);
    return crc;
}

const CRC_EXTRA = {
    0: 50,    // HEARTBEAT
    32: 185,  // LOCAL_POSITION_NED
    33: 104,  // GLOBAL_POSITION_INT
    40: 230,  // MISSION_REQUEST
    44: 221,  // MISSION_COUNT
    45: 232,  // MISSION_CLEAR_ALL
    46: 11,   // MISSION_ITEM_REACHED
    47: 153,  // MISSION_ACK
    51: 196,  // MISSION_REQUEST_INT
    73: 38,   // MISSION_ITEM_INT
    76: 152,  // COMMAND_LONG
    77: 143   // COMMAND_ACK
};

function worldToNed(xWorld, yWorld, zWorld, transform) {
    const origin = transform?.world_origin_of_ned_m || [0, 0, 0];
    const yaw = transform?.world_yaw_of_ned_rad ?? (Math.PI / 2);
    const altOffset = transform?.altitude_offset_m ?? 0;
    const dx = xWorld - origin[0];
    const dy = yWorld - origin[1];
    const c = Math.cos(yaw);
    const s = Math.sin(yaw);
    // Forward: X = ox + c*N + s*E, Y = oy + s*N - c*E, Z = oz + altOffset - D
    const n = c * dx + s * dy;
    const e = s * dx - c * dy;
    const d = origin[2] + altOffset - zWorld;
    return [n, e, d];
}

function nedToWorld(n, e, d, transform) {
    const origin = transform?.world_origin_of_ned_m || [0, 0, 0];
    const yaw = transform?.world_yaw_of_ned_rad ?? (Math.PI / 2);
    const altOffset = transform?.altitude_offset_m ?? 0;
    const c = Math.cos(yaw);
    const s = Math.sin(yaw);
    return [
        origin[0] + c * n + s * e,
        origin[1] + s * n - c * e,
        origin[2] + altOffset - d
    ];
}

class MavlinkTcpClient extends EventEmitter {
    constructor({ host = '127.0.0.1', port = 5760, sysid = 255, compid = 190, targetSysid = 1, targetCompid = 1, transform = null } = {}) {
        super();
        this.host = host;
        this.port = port;
        this.sysid = sysid;
        this.compid = compid;
        this.targetSysid = targetSysid;
        this.targetCompid = targetCompid;
        this.transform = transform;
        this.socket = null;
        this.seq = 0;
        this.rxBuf = Buffer.alloc(0);
        this.hbTimer = null;
        this.connected = false;
        this.lastPacketAt = null;
        this.stats = { packets: 0, bytes: 0, maxGapMs: 0 };
        this.lastWorldPos = null;
        this.lastNedPos = null;
        this.lastGlobalPos = null;
        this.reachedSeq = -1;
    }

    connect(timeoutMs = 8000) {
        return new Promise((resolve, reject) => {
            let settled = false;
            const sock = new net.Socket();
            this.socket = sock;

            const timer = setTimeout(() => {
                if (!settled) {
                    settled = true;
                    sock.destroy();
                    reject(new Error(`Không kết nối được TCP tới Central ${this.host}:${this.port}`));
                }
            }, timeoutMs);

            sock.on('connect', () => {
                clearTimeout(timer);
                this.connected = true;
                this.lastPacketAt = Date.now();
                this.hbTimer = setInterval(() => this.sendHeartbeat(), 1000);
                this.sendHeartbeat();
                if (!settled) {
                    settled = true;
                    resolve();
                }
            });

            sock.on('data', (chunk) => this._onData(chunk));

            sock.on('error', (err) => {
                clearTimeout(timer);
                this.connected = false;
                if (!settled) {
                    settled = true;
                    reject(err);
                } else {
                    this.emit('error', err);
                }
            });

            sock.on('close', () => {
                clearTimeout(timer);
                this.connected = false;
                if (this.hbTimer) {
                    clearInterval(this.hbTimer);
                    this.hbTimer = null;
                }
                this.emit('close');
            });

            sock.connect(this.port, this.host);
        });
    }

    close() {
        if (this.hbTimer) {
            clearInterval(this.hbTimer);
            this.hbTimer = null;
        }
        this.connected = false;
        if (this.socket) {
            this.socket.destroy();
            this.socket = null;
        }
    }

    resetStats() {
        this.stats = { packets: 0, bytes: 0, maxGapMs: 0 };
        this.lastPacketAt = Date.now();
    }

    _sendMav2(msgid, payload) {
        if (!this.socket || !this.connected) return;
        // Trim trailing zeros per MAVLink v2 spec (keep at least 1 byte if all zero)
        let len = payload.length;
        while (len > 1 && payload[len - 1] === 0) len--;
        const trimmed = payload.subarray(0, len);

        const headerAndPayload = Buffer.alloc(9 + len);
        headerAndPayload[0] = len;
        headerAndPayload[1] = 0; // incompat_flags
        headerAndPayload[2] = 0; // compat_flags
        headerAndPayload[3] = (this.seq++) & 0xff;
        headerAndPayload[4] = this.sysid;
        headerAndPayload[5] = this.compid;
        headerAndPayload[6] = msgid & 0xff;
        headerAndPayload[7] = (msgid >> 8) & 0xff;
        headerAndPayload[8] = (msgid >> 16) & 0xff;
        trimmed.copy(headerAndPayload, 9);

        const crc = computeMavlinkCrc(headerAndPayload, CRC_EXTRA[msgid] || 0);
        const frame = Buffer.alloc(1 + headerAndPayload.length + 2);
        frame[0] = 0xfd;
        headerAndPayload.copy(frame, 1);
        frame.writeUInt16LE(crc, 1 + headerAndPayload.length);
        this.socket.write(frame);
    }

    sendHeartbeat() {
        const p = Buffer.alloc(9);
        p.writeUInt32LE(0, 0); // custom_mode
        p[4] = 6;  // MAV_TYPE_GCS
        p[5] = 8;  // MAV_AUTOPILOT_INVALID
        p[6] = 0;  // base_mode
        p[7] = 0;  // system_status
        p[8] = 3;  // mavlink_version
        this._sendMav2(0, p);
    }

    sendCommandLong(command, p1 = 0, p2 = 0, p3 = 0, p4 = 0, p5 = 0, p6 = 0, p7 = 0) {
        const p = Buffer.alloc(33);
        p.writeFloatLE(p1, 0);
        p.writeFloatLE(p2, 4);
        p.writeFloatLE(p3, 8);
        p.writeFloatLE(p4, 12);
        p.writeFloatLE(p5, 16);
        p.writeFloatLE(p6, 20);
        p.writeFloatLE(p7, 24);
        p.writeUInt16LE(command, 28);
        p[30] = this.targetSysid;
        p[31] = this.targetCompid;
        p[32] = 0; // confirmation
        this._sendMav2(76, p);
    }

    sendMissionClearAll() {
        const p = Buffer.alloc(3);
        p[0] = this.targetSysid;
        p[1] = this.targetCompid;
        p[2] = 0; // MAV_MISSION_TYPE_MISSION
        this._sendMav2(45, p);
    }

    sendMissionCount(count) {
        const p = Buffer.alloc(5);
        p.writeUInt16LE(count, 0);
        p[2] = this.targetSysid;
        p[3] = this.targetCompid;
        p[4] = 0; // MAV_MISSION_TYPE_MISSION
        this._sendMav2(44, p);
    }

    sendMissionItemInt(seq, worldWp, current = 0, command = 16) {
        const [n, e, d] = worldToNed(worldWp[0], worldWp[1], worldWp[2], this.transform);
        const [nCur, eCur] = this.lastNedPos || [0, 0, 0];
        const g = this.lastGlobalPos || { latDeg: 47.397742, lonDeg: 8.545594, relAltM: 0 };
        const metersPerDegLat = 111319.5;
        const lat0 = g.latDeg - (nCur / metersPerDegLat);
        const metersPerDegLon = metersPerDegLat * Math.cos((lat0 * Math.PI) / 180);
        const lon0 = g.lonDeg - (eCur / metersPerDegLon);

        const latDeg = lat0 + (n / metersPerDegLat);
        const lonDeg = lon0 + (e / metersPerDegLon);
        const relAltM = -d;

        const p = Buffer.alloc(38);
        p.writeFloatLE(0, 0);    // param1
        p.writeFloatLE(command === 22 ? 0 : 1.5, 4); // param2
        p.writeFloatLE(0, 8);    // param3
        p.writeFloatLE(0, 12);   // param4: yaw
        p.writeInt32LE(Math.round(latDeg * 1e7), 16);
        p.writeInt32LE(Math.round(lonDeg * 1e7), 20);
        p.writeFloatLE(relAltM, 24);
        p.writeUInt16LE(seq, 28);
        p.writeUInt16LE(command, 30); // 16=NAV_WAYPOINT, 22=NAV_TAKEOFF
        p[32] = this.targetSysid;
        p[33] = this.targetCompid;
        p[34] = 3; // MAV_FRAME_GLOBAL_RELATIVE_ALT (same as duy1)
        p[35] = 0; // current=0
        p[36] = 1; // autocontinue
        p[37] = 0; // MAV_MISSION_TYPE_MISSION
        this._sendMav2(73, p);
    }

    waitForTelemetry(timeoutMs = 12000) {
        if (this.lastNedPos && this.lastGlobalPos) return Promise.resolve();
        return new Promise((resolve, reject) => {
            let done = false;
            const cleanup = () => {
                clearTimeout(timer);
                this.off('telemetry', onTel);
            };
            const timer = setTimeout(() => {
                if (!done) {
                    done = true;
                    cleanup();
                    reject(new Error('Chưa nhận được đủ LOCAL_POSITION_NED & GLOBAL_POSITION_INT từ PX4 qua Central'));
                }
            }, timeoutMs);
            const onTel = () => {
                if (!done && this.lastNedPos && this.lastGlobalPos) {
                    done = true;
                    cleanup();
                    resolve();
                }
            };
            this.on('telemetry', onTel);
        });
    }

    uploadMission(waypoints, timeoutMs = 15000) {
        const items = [
            { wp: waypoints[0], cmd: 22 }, // MAV_CMD_NAV_TAKEOFF at WP0
            ...waypoints.map(wp => ({ wp, cmd: 16 }))
        ];
        this.reachedSeq = -1;
        return new Promise((resolve, reject) => {
            let done = false;
            let phase = 'clearing';
            let gotRequest = false;
            const cleanup = () => {
                clearTimeout(timer);
                clearTimeout(clearTimer);
                clearTimeout(retryTimer);
                this.off('mission_request', onReq);
                this.off('mission_ack', onAck);
            };
            const timer = setTimeout(() => {
                if (!done) {
                    done = true;
                    cleanup();
                    reject(new Error('Timeout khi upload Mission lên PX4 qua Central (nếu đang mở QGC, hãy Disconnect QGC khỏi Central)'));
                }
            }, timeoutMs);
            let retryTimer = null;
            const startUpload = () => {
                if (done || phase !== 'clearing') return;
                phase = 'uploading';
                this.sendMissionCount(items.length);
                retryTimer = setTimeout(() => {
                    if (!done && !gotRequest) this.sendMissionCount(items.length);
                }, 1500);
            };
            const clearTimer = setTimeout(startUpload, 1200);

            const onReq = (seq) => {
                gotRequest = true;
                if (seq >= 0 && seq < items.length) {
                    this.sendMissionItemInt(seq, items[seq].wp, 0, items[seq].cmd);
                }
            };
            const onAck = (type) => {
                if (done) return;
                if (phase === 'clearing') {
                    clearTimeout(clearTimer);
                    startUpload();
                    return;
                }
                done = true;
                cleanup();
                if (type === 0) resolve(items.length);
                else reject(new Error(`MISSION_ACK lỗi (type=${type})`));
            };
            this.on('mission_request', onReq);
            this.on('mission_ack', onAck);
            this.sendMissionClearAll();
        });
    }

    _onData(chunk) {
        this.rxBuf = Buffer.concat([this.rxBuf, chunk]);
        while (this.rxBuf.length >= 8) {
            const stx = this.rxBuf[0];
            if (stx !== 0xfd && stx !== 0xfe) {
                const idx2 = this.rxBuf.indexOf(0xfd, 1);
                const idx1 = this.rxBuf.indexOf(0xfe, 1);
                const next = [idx1, idx2].filter(i => i >= 0).sort((a, b) => a - b)[0];
                this.rxBuf = next !== undefined ? this.rxBuf.subarray(next) : Buffer.alloc(0);
                continue;
            }
            if (stx === 0xfd) {
                if (this.rxBuf.length < 12) break;
                const len = this.rxBuf[1];
                const incompat = this.rxBuf[2];
                const sigLen = (incompat & 0x01) ? 13 : 0;
                const totalLen = 10 + len + 2 + sigLen;
                if (this.rxBuf.length < totalLen) break;
                const frame = this.rxBuf.subarray(0, totalLen);
                this.rxBuf = this.rxBuf.subarray(totalLen);
                const msgid = frame[7] | (frame[8] << 8) | (frame[9] << 16);
                const payload = frame.subarray(10, 10 + len);
                this._handleFrame(msgid, payload, totalLen);
            } else {
                const len = this.rxBuf[1];
                const totalLen = 6 + len + 2;
                if (this.rxBuf.length < totalLen) break;
                const frame = this.rxBuf.subarray(0, totalLen);
                this.rxBuf = this.rxBuf.subarray(totalLen);
                const msgid = frame[5];
                const payload = frame.subarray(6, 6 + len);
                this._handleFrame(msgid, payload, totalLen);
            }
        }
    }

    _handleFrame(msgid, payload, totalLen) {
        const now = Date.now();
        if (this.lastPacketAt !== null) {
            const gap = now - this.lastPacketAt;
            if (gap > this.stats.maxGapMs) this.stats.maxGapMs = gap;
        }
        this.lastPacketAt = now;
        this.stats.packets++;
        this.stats.bytes += totalLen;
        this.emit('telemetry', msgid);

        if (msgid === 32 && payload.length >= 16) { // LOCAL_POSITION_NED
            const n = payload.readFloatLE(4);
            const e = payload.readFloatLE(8);
            const d = payload.readFloatLE(12);
            this.lastNedPos = [n, e, d];
            this.lastWorldPos = nedToWorld(n, e, d, this.transform);
            this.emit('position', this.lastWorldPos);
        } else if (msgid === 33 && payload.length >= 20) { // GLOBAL_POSITION_INT
            this.lastGlobalPos = {
                latDeg: payload.readInt32LE(4) / 1e7,
                lonDeg: payload.readInt32LE(8) / 1e7,
                relAltM: payload.readInt32LE(16) / 1000
            };
        } else if ((msgid === 51 || msgid === 40) && payload.length >= 2) {
            const seq = payload.readUInt16LE(0);
            this.emit('mission_request', seq);
        } else if (msgid === 46 && payload.length >= 2) { // MISSION_ITEM_REACHED
            const seq = payload.readUInt16LE(0);
            if (seq > this.reachedSeq) this.reachedSeq = seq;
            this.emit('mission_reached', seq);
        } else if (msgid === 47 && payload.length >= 3) {
            this.emit('mission_ack', payload[2]);
        } else if (msgid === 77 && payload.length >= 3) {
            const cmd = payload.readUInt16LE(0);
            const res = payload[2];
            this.emit('command_ack', { cmd, res });
        }
    }
}

module.exports = { MavlinkTcpClient, worldToNed, nedToWorld };
