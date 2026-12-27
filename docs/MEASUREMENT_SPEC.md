# PBL3 Multi-Gateway UAV Measurement & Audit Specification

This document formally specifies every telemetry, packet-loss, overhead, uplink, handover, and failover metric collected across the PX4 SITL testbed (`src/proxy`, `src/gateway`, `src/central`, `scripts/fly_mission.py`, `scripts/run_sitl_*.js`) and the offline Monte Carlo simulator (`scripts/run_ieee_revision_experiments.js`).

---

## 1. Three Distinct Downlink PLR Definitions

Never conflate these three quantities:

1. **8-Bit MAVLink Sequence PLR Estimate (`plrPct` / `seqPlrPct`):**
   - Computed at the GCS receiver (`scripts/fly_mission.py`) per `(sysid, compid)` stream using $\Delta \mathrm{seq} = (\mathrm{seq}_r - \mathrm{seq}_{r-1}) \bmod 256$.
   - Denominator: `packetsIn = packetsUnique + missed_packets`.
   - **Inherent limitations (verified in `tests/test_fly_mission_audit.py`):**
     - *Exact 256 / 512 wrap blind spot:* Dropping an exact multiple of 256 consecutive frames yields $\Delta\mathrm{seq}=1$, causing zero counted misses (though `maxUniqueGapMs` still exposes the multi-second blackout).
     - *Packet reordering:* Out-of-order arrivals (e.g., `10 -> 12 -> 11` within 300 ms) increment `missed_packets` by `+1` on `12` without subtracting it back when `11` arrives (the 300 ms guard prevents a `+254` wrap blowup, not the `+1` stateless overcount).
2. **Proxy Radio-Drop PLR Estimate (`proxyRadioDropPlrPct` / `reconPlrPct`):**
   - Computed from the UAV Proxy's monotonic radio-gate counters (`tx_drop_total`, `tx_orig_total` in `src/proxy/metrics_csv.h`, or `GW drop` in archived `proxy_<runId>.log` over `packetsUnique + proxyMissionDrop`).
   - **Scope:** Eliminates 8-bit sequence wraparound for all drops caused by the Proxy's 3D NLoS / RLF radio gate. **It is NOT an absolute end-to-end PLR**, because any downstream UDP loss on the loopback / LAN path (`Proxy -> Gateway -> Central -> GCS`) occurs after the Proxy radio gate and is outside `tx_drop_total`.
3. **True End-to-End PLR (Future Hardware Extension):**
   - Requires a monotonic $\ge 32$-bit source sequence number injected at the UAV Proxy (or MAVLink v2 signing/timestamp correlation) and matched at the GCS to capture both radio-gate drops and backhaul UDP drops simultaneously.

---

## 2. Proxy Monotonic Counters & Overhead Definition

Every `10 Hz` row in `proxy_metrics_*.csv` (`src/proxy/metrics_csv.h`) logs four monotonic per-Proxy telemetry counters (reset only when `udp_proxy.exe` restarts):

| Counter | Exact Meaning |
|---|---|
| `tx_orig_total` | Total original downlink MAVLink frames arriving from PX4 at the Proxy (`tx_fwd_total + tx_drop_total`). |
| `tx_fwd_total` | Total original downlink frames forwarded to the active serving Gateway (at least one primary path UP). |
| `tx_drop_total` | Total original downlink frames dropped at the Proxy radio gate (no eligible serving/backup radio path UP). |
| `tx_dup_total` | Total **extra duplicated downlink copies** transmitted to secondary Gateway `g2` while A3-SR selective duplication is active (`dup_active == 1` and `u_{g2} == 1`). |

### Distinction: Extra Duplicated Copies vs. Secondary Gateway Total Traffic
- **Downlink Duplication Overhead (`overheadPct`)** is defined strictly as **extra copies over original UAV frames**:
  $$\mathrm{Overhead} = \frac{\Delta\text{tx\_dup\_total}}{\Delta\text{tx\_orig\_total}} \times 100\%$$
  (`overheadDenominator = "proxy_tx_orig_total"`, falling back to `"gcs_packets_in_seq_estimate"` only on archived logs predating `tx_orig_total`).
- This measures **extra air-interface/relay packet load** (`0%` single-path, `~11.4%` A3-SR in Monte Carlo, `200%` Full 3-GW Duplication). It is strictly distinct from **total packets traversing a given Gateway**, which also includes primary traffic whenever that Gateway becomes the serving station after a handover.

---

## 3. Failover Timing: Route-Switch Latency vs. Service Recovery Gap

During Gateway crash tests (Test 5), two separate durations are recorded and must not be conflated:

1. **Route-Switch Latency ($T_{\mathrm{sw}}$, `routeSwitchLatencyMs` / `failoverRecoveryMs`):**
   - Measured from host `failoverKillMs` (`SIGKILL` issued to the target `gateway.exe`) to the first `10 Hz` Proxy CSV timestamp (`unix_ms >= failoverKillMs`) reporting `selected = 1` on a surviving Gateway.
   - Includes Wine process teardown delay + Central staleness detection ($\tau_{\mathrm{stale}}$) + handover execution + `0–100 ms` Proxy `10 Hz` CSV logging quantization.
2. **Service Recovery Gap ($G_{\max}^{\mathrm{SITL}}$, `serviceRecoveryGapMs` / `failoverMaxGapMs`):**
   - Measured at the GCS (`scripts/fly_mission.py`) as the maximum inter-frame arrival gap between consecutive MAVLink frames after `EVENT:FAILOVER_TRIGGER`.
   - Because the last frame from the killed Gateway can arrive slightly after `failoverKillMs` (in-flight buffering) while the first frame via the new Gateway arrives at the GCS *before* the next `100 ms` Proxy CSV snapshot, $G_{\max}^{\mathrm{SITL}}$ is naturally `~60–110 ms` shorter than $T_{\mathrm{sw}}$ under clean crash recovery (e.g., `1499 ms` vs `1607 ms` at $\tau_{\mathrm{stale}}=1500\text{ ms}$, `1066–1102 ms` vs `1159–1175 ms` for GW B/C at $1000\text{ ms}$).

---

## 4. Uplink `COMMAND_ACK` Accounting & Known FIFO Limitation

- Uplink probes send idempotent `MAV_CMD_DO_CHANGE_SPEED` (`command=178`) at `2 Hz` with a `450 ms` pending window.
- `scripts/fly_mission.py` separates:
  - `uplinkAcksReceived` (`uplinkAckRatePct`): any non-`IN_PROGRESS` `COMMAND_ACK` received within `450 ms`.
  - `uplinkAcksAccepted` (`uplinkAcceptRatePct`): subset returning `MAV_RESULT_ACCEPTED (0)`.
  - `uplinkAcksRejected`: subset returning any non-zero failure/denied result code.
- **Known limitation (verified in `tests/test_fly_mission_audit.py`):** Standard MAVLink `COMMAND_ACK` for `command=178` carries no per-command nonce/sequence token. If command #1 times out (`>450 ms`) and its late ACK arrives right after command #2 is transmitted, FIFO queue pairing binds that late ACK to command #2. Across all 102 archived SITL flights, max observed RTT was `137.05 ms` (`128.61 ms` on the 89-flight batch), well below the `450 ms` timeout, and `3,867/3,867` Gateway ACK log records returned `result=0`.

---

## 5. Proxy CSV Validity & Anomaly Checks (`analyzeProxyCsv`)

Every Proxy CSV read by `scripts/run_sitl_ieee_revision.js` and `scripts/run_sitl_system_tests.js` enforces:
1. **Existence & non-empty check:** `missing_proxy_csv`, `empty_proxy_csv`, `header_only_proxy_csv` -> `valid = false`, all metrics `null` (never fake `0`).
2. **Required schema check:** `unix_ms`, `position_status`, `gateway_id`, `selected`, `in_range`, `rssi_dbm` must exist -> otherwise `missing_required_columns:...`.
3. **Valid-tick window check:** `no_valid_ticks_in_window` if zero `VALID` rows fall inside `[missionStartMs, missionEndMs]`.
4. **Counter monotonicity check (`counterResetDetected`):** If any counter (`tx_dup_total`, `tx_orig_total`, `tx_fwd_total`, `tx_drop_total`) decreases between consecutive ticks, `counterResetDetected = true` and its delta is emitted as `null` rather than silently clamped to `0`.
5. **Missing ticks (`missingTickCount`, `maxTickGapMs`) & RSSI sanity (`invalidRssiRows`):** Flags tick jumps `> 250 ms` on the `10 Hz` stream and non-finite or out-of-range (`< -150` or `> 0 dBm`) RSSI values while `in_range = 1`.
