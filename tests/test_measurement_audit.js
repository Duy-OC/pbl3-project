#!/usr/bin/env node
'use strict';

/**
 * Automated Measurement & Statistical Audit Unit Tests (M04, M05a, M05b, M13, HO-01/02)
 * Run: node tests/test_measurement_audit.js
 */

const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const sim = require('../dashboard/node-red/sim_engine.js');
const { simulateUnifiedRun } = require('../scripts/run_ieee_revision_experiments.js');
const { analyzeProxyCsv } = require('../scripts/run_sitl_ieee_revision.js');

let passed = 0;
function test(name, fn) {
    fn();
    passed++;
    console.log(`  [PASS] ${name}`);
}

console.log('Running JS Measurement Audit Unit Tests...');

// 1. M04 / PLR-05: Missing, empty, header-only, and zero-valid-tick Proxy CSVs MUST return valid: false & nulls
test('M04/PLR-05: missing/empty/header-only CSV returns valid=false (never fake 0)', () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'pbl3_m04_'));
    try {
        const rMiss = analyzeProxyCsv(path.join(tmp, 'does_not_exist.csv'), 0, 9999);
        assert.equal(rMiss.valid, false);
        assert.equal(rMiss.reason, 'missing_proxy_csv');
        assert.equal(rMiss.rlfOccurred, null);
        assert.equal(rMiss.handovers, null);

        const emptyFile = path.join(tmp, 'empty.csv');
        fs.writeFileSync(emptyFile, '');
        const rEmpty = analyzeProxyCsv(emptyFile, 0, 9999);
        assert.equal(rEmpty.valid, false);
        assert.equal(rEmpty.reason, 'empty_proxy_csv');

        const hdrOnly = path.join(tmp, 'hdr.csv');
        fs.writeFileSync(hdrOnly, 'unix_ms,position_status,gateway_id,selected,in_range,rssi_dbm,dup_active,tx_dup_total\n');
        const rHdr = analyzeProxyCsv(hdrOnly, 0, 9999);
        assert.equal(rHdr.valid, false);
        assert.equal(rHdr.reason, 'header_only_proxy_csv');

        const noValid = path.join(tmp, 'novalid.csv');
        fs.writeFileSync(noValid,
            'unix_ms,position_status,gateway_id,selected,in_range,rssi_dbm,dup_active,tx_dup_total\n' +
            '1000,NO_POSITION,A,1,0,-80,0,0\n'
        );
        const rNoV = analyzeProxyCsv(noValid, 0, 9999);
        assert.equal(rNoV.valid, false);
        assert.equal(rNoV.reason, 'no_valid_ticks_in_window');

        // Valid CSV with source radio-drop counters (M01/M03)
        const good = path.join(tmp, 'good.csv');
        fs.writeFileSync(good,
            'unix_ms,position_status,gateway_id,selected,in_range,synthetic_channel,additional_loss_db,rssi_dbm,dup_active,tx_dup_total,tx_orig_total,tx_fwd_total,tx_drop_total\n' +
            '1000,VALID,A,1,1,los,0,-65,0,0,100,100,0\n' +
            '1100,VALID,A,1,1,los,0,-73,1,10,200,190,10\n'
        );
        const rGood = analyzeProxyCsv(good, 1000, 1100);
        assert.equal(rGood.valid, true);
        assert.equal(rGood.totalTicks, 2);
        assert.equal(rGood.txOrigDelta, 100);
        assert.equal(rGood.txDropDelta, 10);
        assert.equal(rGood.txDupDelta, 10);
        assert.equal(rGood.counterResetDetected, false);
        assert.equal(rGood.missingTickCount, 0);
        assert.equal(rGood.invalidRssiRows, 0);

        // Missing required schema column -> MUST fail validity with missing_required_columns
        const badSchema = path.join(tmp, 'bad_schema.csv');
        fs.writeFileSync(badSchema,
            'unix_ms,position_status,gateway_id,selected,in_range\n' +
            '1000,VALID,A,1,1\n'
        );
        const rSchema = analyzeProxyCsv(badSchema, 0, 9999);
        assert.equal(rSchema.valid, false);
        assert.ok(rSchema.reason.startsWith('missing_required_columns:rssi_dbm'));

        // Counter reset, missing tick gap (>250 ms), and invalid RSSI (+15 dBm while in_range=1)
        const anom = path.join(tmp, 'anom.csv');
        fs.writeFileSync(anom,
            'unix_ms,position_status,gateway_id,selected,in_range,rssi_dbm,dup_active,tx_dup_total,tx_orig_total,tx_fwd_total,tx_drop_total\n' +
            '1000,VALID,A,1,1,-65,0,0,200,200,0\n' +
            '1500,VALID,A,1,1,15,0,0,50,50,0\n'
        );
        const rAnom = analyzeProxyCsv(anom, 1000, 1500);
        assert.equal(rAnom.valid, true);
        assert.equal(rAnom.counterResetDetected, true, 'Decreasing tx_orig_total MUST flag counterResetDetected');
        assert.equal(rAnom.txOrigDelta, null, 'Reset counter MUST return null delta, never fake 0');
        assert.equal(rAnom.missingTickCount, 4, '500 ms tick jump on 10 Hz stream should count 4 missing ticks');
        assert.equal(rAnom.invalidRssiRows, 1, 'Out-of-range +15 dBm RSSI must be flagged');
    } finally {
        fs.rmSync(tmp, { recursive: true, force: true });
    }
});

// 2. M05a + OVH-02: Full 3-GW duplication produces exact 200% overhead & M05a preSwitchTxSet timeline consistency
test('M05a/HO-02/OVH-02: preSwitchTxSet timeline consistency & exact 200% Full 3-GW Dup overhead', () => {
    const zones = [
        { id: 'A', center_x_m: 0, center_y_m: 0, radius_m: 40 },
        { id: 'B', center_x_m: 60, center_y_m: 0, radius_m: 40 },
        { id: 'C', center_x_m: 30, center_y_m: -51.96, radius_m: 40 }
    ];
    const samples = sim.buildSyntheticWaypointsSamples([[5, 0, 10], [55, 0, 10]], 5, 100);
    const rFull = simulateUnifiedRun({
        samples, zones, method: 'full_3gw_dup', hNative: 0, tttMs: 0, seed: 1001
    });
    assert.equal(rFull.overheadPct, 200);
    assert.equal(rFull.handovers, 0);

    // Single-path RSSI A3 MUST have exactly 0% overhead
    const rA3 = simulateUnifiedRun({
        samples, zones, method: 'rssi', hNative: 2.54, tttMs: 0, seed: 1001
    });
    assert.equal(rA3.overheadPct, 0);

    // A3-SR selective duplication ('a3_seldup') on a 1-tick flight where dup starts OFF (preSwitchTxSet=[serving])
    // MUST have 0% overhead on tick 0 even though dupActive turns ON at the end of tick 0!
    const shortTick = [{ elapsedMs: 0, x: 38, y: 0, z: 10, vx: 5, vy: 0, vz: 0 }];
    const rTick0 = simulateUnifiedRun({
        samples: shortTick, zones, method: 'a3_seldup', hNative: 2.54, tttMs: 0, ddDb: 25.0, hdDb: 2.0, seed: 1001
    });
    assert.equal(rTick0.dupActivePct, 100, 'Expected a3_seldup to arm dupActive at end of tick 0');
    assert.equal(rTick0.overheadPct, 0, 'M05a violated: tick 0 overhead used post-switch dupActive instead of preSwitchTxSet!');

    // On a 2-tick flight, tick 0 has 0% extra copies and tick 1 (now armed) has 100% -> exact 50% mean overhead!
    const twoTicks = [
        { elapsedMs: 0, x: 38, y: 0, z: 10, vx: 5, vy: 0, vz: 0 },
        { elapsedMs: 100, x: 38.5, y: 0, z: 10, vx: 5, vy: 0, vz: 0 }
    ];
    const rTwoTicks = simulateUnifiedRun({
        samples: twoTicks, zones, method: 'a3_seldup', hNative: 2.54, tttMs: 0, ddDb: 25.0, hdDb: 2.0, seed: 1001
    });
    assert.equal(rTwoTicks.overheadPct, 50, `Expected exact 50% overhead across [tick0=0%, tick1=100%], got ${rTwoTicks.overheadPct}`);
});

// 3. M05b: Post-RLF recovery pause (40 ms) MUST NOT be swallowed during the same 100 ms outage tick
test('M05b: 40 ms post-RLF recovery pause actually executes when radio recovers on next tick', () => {
    const zones = [
        { id: 'A', center_x_m: 0, center_y_m: 0, radius_m: 40 },
        { id: 'B', center_x_m: 60, center_y_m: 0, radius_m: 40 }
    ];
    // Fly from strong A(0,0) past A's 56.2m LoS range to strong B(60,0) with H=50 dB so normal HO is blocked
    // and serving A MUST hit primary RLF before emergency recovery switches to B!
    const samples = sim.buildSyntheticWaypointsSamples([[0, 0, 10], [75, 0, 10]], 10, 100);
    const rNoPause = simulateUnifiedRun({
        samples, zones, method: 'rssi', hNative: 50.0, tttMs: 0,
        normalHoInterruptMs: 0, rlfRecoveryDelayMs: 0, seed: 1007
    });
    const rWithPause = simulateUnifiedRun({
        samples, zones, method: 'rssi', hNative: 50.0, tttMs: 0,
        normalHoInterruptMs: 0, rlfRecoveryDelayMs: 40, seed: 1007
    });
    assert.equal(rNoPause.primaryRlf, 1, 'Expected forced RLF with H=50 dB past 56.2 m');
    assert.ok(rWithPause.interruptTimePct > rNoPause.interruptTimePct,
        `M05b violated: rlfRecoveryDelayMs=40 produced interruptTimePct=${rWithPause.interruptTimePct} vs 0ms=${rNoPause.interruptTimePct}`);
    assert.ok(rWithPause.availPct < rNoPause.availPct, 'Availability must reflect post-RLF recovery pause');
});

// 4. M13: Pure exact binomial McNemar matches exact analytical / SciPy values across both disc < 25 and disc >= 25
test('M13: pure exact binomial McNemar matches exact values for small and large discordant counts', () => {
    const makePair = (n10, n01, total = 500) => {
        const a = new Array(total).fill(0);
        const b = new Array(total).fill(0);
        for (let i = 0; i < n10; i++) a[i] = 1;
        for (let i = n10; i < n10 + n01; i++) b[i] = 1;
        return [a, b];
    };
    // 0 vs 11: exact two-sided = 2 * (0.5^11) = 1/1024 = 0.0009765625
    const [a1, b1] = makePair(0, 11);
    assert.ok(Math.abs(sim.mcnemarPValue(a1, b1) - 1 / 1024) < 1e-12);

    // 22 vs 5 (disc=27 >= 25): exact 2 * sum_{i=0..5} C(27,i) / 2^27 = 2 * 101584 / 2^27 = 0.0015137195587158203
    const [a2, b2] = makePair(22, 5);
    const p27 = sim.mcnemarPValue(a2, b2);
    const exact27 = (2 * (1 + 27 + 351 + 2925 + 17550 + 80730)) / Math.pow(2, 27);
    assert.ok(Math.abs(p27 - exact27) < 1e-12, `Expected ${exact27}, got ${p27}`);

    // 51 vs 1 (disc=52 >= 25): exact = 2 * (1 + 52) * 2^-52 = 106 * 2^-52
    const [a3, b3] = makePair(51, 1);
    const expected52 = 106 * Math.pow(2, -52);
    const p52 = sim.mcnemarPValue(a3, b3);
    assert.ok(Math.abs(p52 - expected52) / expected52 < 1e-9, `Expected ${expected52}, got ${p52}`);

    // Equal discordant counts -> exact 1.0
    const [a4, b4] = makePair(15, 15);
    assert.equal(sim.mcnemarPValue(a4, b4), 1.0);
});

console.log(`ALL ${passed} JS MEASUREMENT AUDIT TESTS PASSED.`);
