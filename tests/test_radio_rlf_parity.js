'use strict';

const assert = require('node:assert');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const sim = require('../dashboard/node-red/sim_engine.js');

const root = path.resolve(__dirname, '..');
const cppSrc = path.join(root, 'tests', 'test_radio_rlf_parity.cpp');
const cppBin = path.join(root, 'tests', 'test_radio_rlf_parity.exe');
let builtTemp = false;
if (!fs.existsSync(cppBin)) {
    execFileSync('x86_64-w64-mingw32-g++-posix', ['-std=c++17', '-O2', '-static', cppSrc, '-o', cppBin], { stdio: 'pipe' });
    builtTemp = true;
}

// 0. Check JS ResidenceTime parity outside 40 m and stationary inside 40 m
assert.strictEqual(sim.estimateResidenceTime(45, 0, 5, 0, 0, 0, 40), 0, 'JS RT outside 40m = 0');
assert.strictEqual(sim.estimateResidenceTime(10, 0, 0, 0, 0, 0, 40), 10, 'JS RT stationary inside 40m = 10');

// 1. Unit test JS RadioRlfMonitor: drop, hysteresis band, recovery, transient immunity
const mon = sim.createRadioRlfMonitor({ qOutDbm: -75.0, qInDbm: -73.0, n310: 3, n311: 1 });
assert.strictEqual(mon.update(-70.0), true, 'init UP');
assert.strictEqual(mon.update(-76.0), true, 'dip 1');
assert.strictEqual(mon.update(-78.0), true, 'dip 2');
assert.strictEqual(mon.update(-74.5), true, 'reset before N310');
assert.strictEqual(mon.update(-75.1), true, 'out 1');
assert.strictEqual(mon.update(-76.0), true, 'out 2');
assert.strictEqual(mon.update(-80.0), false, 'RLF at N310=3');
assert.strictEqual(mon.update(-74.9), false, 'stay DOWN in hysteresis band');
assert.strictEqual(mon.update(-73.1), false, 'stay DOWN below Q_in');
assert.strictEqual(mon.update(-73.0), true, 'recover at Q_in');

// 2. Also verify simulateRun itself can drop AND recover link on a synthetic signal trajectory!
const zones = {
    gateways: [
        { id: 'A', antenna_position_m: { x: 0, y: 0, z: 3.6 }, coverage_radius_m: 40 }
    ]
};
const proxyCfg = {
    rssi: {
        path_loss_exponent: 2.0,
        reference_rssi_dbm: -40.0,
        reference_distance_m: 1.0,
        shadowing_stddev_db: 0.0,
        shadowing_correlation_distance_m: 5.0,
        measurement_noise_stddev_db: 0.0,
        rounding_step_db: 0.0,
        l3_filter_a: 1.0,
        dynamic_nlos: { nlos_loss_db: 15.0 }
    }
};
// Move UAV: 10m (LoS -61.5 dBm -> UP) -> 70m (LoS -76.9 dBm -> DOWN after 3 ticks) -> 10m (LoS -61.5 dBm -> RECOVER UP)
const samples = [];
const xs = [10, 10, 70, 70, 70, 70, 10, 10];
for (let i = 0; i < xs.length; i++) {
    samples.push({ elapsedMs: i * 100, tSec: i * 0.1, x: xs[i], y: 0, z: 10, vx: 0, vy: 0, rtt: {}, loss: {} });
}
const simRes = sim.simulateRun({
    samples, zones, proxyCfg, method: 'no_handover', seed: 1,
    collectTrace: true, rlfMode: 'signal', qOutDbm: -75.0, qInDbm: -73.0, n310: 3, n311: 1
});
const states = simRes.trace.map(t => t.inRange);
assert.deepStrictEqual(states, [true, true, true, true, false, false, true, true],
    `Expected drop-then-recover state trace, got ${JSON.stringify(states)}`);

// 3. Cross-language tick-by-tick parity check against compiled C++ RadioRlfMonitor
const rawOut = execFileSync('wine', [cppBin], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const lines = rawOut.trim().split(/\r?\n/).filter(Boolean);
assert.strictEqual(lines.length, 1000, `Expected 1000 C++ ticks, got ${lines.length}`);

const jsMon = sim.createRadioRlfMonitor({ qOutDbm: -75.0, qInDbm: -73.0, n310: 3, n311: 1 });
let mismatches = 0;
let transitionsDown = 0;
let transitionsUp = 0;
let prevState = null;
for (const line of lines) {
    const [idxStr, rssiStr, cppUpStr] = line.split(',');
    const rssi = Number(rssiStr);
    const cppUp = cppUpStr.trim() === '1';
    const jsUp = jsMon.update(rssi);
    if (cppUp !== jsUp) {
        mismatches++;
        console.error(`Mismatch at tick ${idxStr}: rssi=${rssi}, cpp=${cppUp}, js=${jsUp}`);
    }
    if (prevState === true && jsUp === false) transitionsDown++;
    if (prevState === false && jsUp === true) transitionsUp++;
    prevState = jsUp;
}
assert.strictEqual(mismatches, 0, `C++ vs JS parity mismatches: ${mismatches}`);
assert.ok(transitionsDown > 0 && transitionsUp > 0, `Expected both drops (${transitionsDown}) and recoveries (${transitionsUp})`);

if (builtTemp && fs.existsSync(cppBin)) fs.unlinkSync(cppBin);
console.log(`PASS: ResidenceTime parity + RadioRlfMonitor unit test + drop/recover simulateRun + C++<->JS 1000-tick parity (mismatches=0, drops=${transitionsDown}, recoveries=${transitionsUp})`);
