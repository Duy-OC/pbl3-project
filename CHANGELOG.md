# Changelog — PBL3 Multi-Gateway UAV Handover System (`Trung1`)

All notable engineering, measurement-audit, and manuscript revisions on branch `Trung1`.

## [2026-12-27] — Final Verification, Measurement Hygiene & IEEE Revision (Packages A + B + C)
- **Measurement Hygiene (Package C):**
  - Added strict CSV schema validation, counter-reset detection (`null` instead of silent clamp), missing-tick gap counting (`>250 ms`), and RSSI sanity checks to `analyzeProxyCsv` in `scripts/run_sitl_ieee_revision.js` and shared it with `scripts/run_sitl_system_tests.js`.
  - Distinguished `plrPct` (8-bit sequence estimate), `proxyRadioDropPlrPct` / `reconPlrPct` (Proxy radio-drop estimate, explicitly noted as distinct from absolute end-to-end PLR), and `overheadDenominator` (`proxy_tx_orig_total` vs `gcs_packets_in_seq_estimate`).
  - Exported `valid`, `invalidReason`, `counterResetDetected`, `missingTickCount`, `maxUniqueGapMs`, `uplinkAcksAccepted`, `uplinkAcksRejected`, `txOrigDelta`, `txFwdDelta`, `txDropDelta`, `txDupDelta`, `routeSwitchLatencyMs`, and `serviceRecoveryGapMs` to future `summary.json` and `flights.csv` outputs without modifying any archived raw logs.
  - Added regression tests covering CSV schema/counter-reset/missing-tick/RSSI checks (`tests/test_measurement_audit.js`), known 8-bit 256/512-packet wrap & packet reordering & uplink timeout/late-ACK FIFO limitations (`tests/test_fly_mission_audit.py`), and 6-tuple FNV-1a-64 hash discrimination (`tests/test_mavlink_dedup.cpp`).
  - Added `docs/MEASUREMENT_SPEC.md`, `CHANGELOG.md`, and cryptographic SHA-256 manifest `results/archived_sitl_102_sha256.json` covering all 102 archived raw SITL logs.
- **Unified-Parameter SITL Suite (Package B):**
  - Updated `scripts/run_sitl_system_tests.js` to run the 13-flight LoS + `1500 ms` GW A failover suite with frozen Table V parameters (`RSSI A3`: $H^*=2.5401\text{ dB}, \mathrm{TTT}^*=0\text{ ms}$; `SAW`: $H^*=0.2030, \mathrm{TTT}^*=0\text{ ms}$) using current compiled binaries into a new timestamped directory under `results/`, preserving all 102 prior archived logs untouched, and queried live PX4 `COM_DL_LOSS_T` and `NAV_DLL_ACT` parameters.
- **IEEE Manuscript Revisions (Package A):**
  - Addressed all peer-review findings in `paper/main_vi.tex`, `paper/main.tex`, and `paper/references.bib`: committed Section III-A to UDP unicast per logical link; formally defined failover $T_{\mathrm{sw}}$ vs $G_{\max}^{\mathrm{SITL}}$; replaced off-topic cellular skipping/load-balancing refs with 3GPP NR PDCP Duplication/DAPS (`3GPP TS 38.300`, `TS 38.323`) and UAV multi-connectivity (`Lai et al., IEEE TVT 2024`); qualified PX4 failsafe results with live `COM_DL_LOSS_T`/`NAV_DLL_ACT`; documented binary `0/1` link model and fixed baseline $R_{\mathrm{est}}=40\text{ m}$/weights in Limitations; clarified flight outage rate in Abstract and statistical non-significance ($p_{\mathrm{MW}}\ge 0.39$) in SITL NLoS results; tightened academic prose and rebuilt Overleaf bundles.

## [2026-12-27] — Forensic Formula, Citation & Figure Audit (`fddeb69`, `7dcdcbd`)
- Clamped C++ `ResidenceTime::estimate` output to `[0, 60] s` (`src/proxy/residence_time.h`) and aligned `speed2 <= 1e-6` strictness in `dashboard/node-red/sim_engine.js`; rebuilt `bin/udp_proxy.exe` and `bin/central.exe`.
- Fixed 10 mismatched config keys in `scripts/run_ieee_revision_experiments.js` with strict `mustNum()` assertions and re-certified clean-tree Monte Carlo run `results/exp_mc_ieee_20261227_111335` (`dirty=false`, `5/5` SHA-256 input parity, 100% bit-for-bit numerical equivalence).
- Standardized six-tuple deduplication key naming, fixed Table VI `<10^{-4}` formatting (`7.0e-5`), unified Fig. 3(b) on `n=427` with `(x, y)` coordinates, resolved visual overlaps in Figs. 1/2/5, and removed unused legacy `paper/figures/`.

## [2026-12-27] — Round-1 & Round-2 Measurement Audits (`752ae9b`, `1371bef`, `e35dfd6`, `7253a51`, `9408812`)
- Fixed `M05a` (`preSwitchTxSet` overhead parity), `M05b` (post-RLF `40 ms` pause), `M05c` (C++ `secondaryPeer` pre-arming), `M06` (HO pause sensitivity sweep `{0/0, 20/40, 40/80, 60/120} ms`), `M07` (`uplink_accepted` vs `uplink_acked`), `M12a` (per-$\gamma$ 1-GW re-optimization), `M13` (pure exact binomial McNemar), and `M14` (full SHA + input SHA-256 manifest).
- Added `scripts/reconstruct_sitl_ground_truth.py`, `tests/test_measurement_audit.js`, `tests/test_fly_mission_audit.py`, and `tests/test_mavlink_dedup.cpp`; fixed `a3_seldup` test typo and Gateway ACK regex (`3,867/3,867` accepted, `3,521` mission-window GCS ACKs).
- Fixed IEEE two-column equation/table overflows across `paper/main_vi.tex` and `paper/main.tex`.
