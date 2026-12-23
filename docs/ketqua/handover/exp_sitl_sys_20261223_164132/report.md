# Live PX4 SITL System Benchmark — Tests 2, 3, and 4
- Commit: `5bdb6c8` (dirty=true) | Command: `node scripts/run_sitl_system_tests.js`
- Proxy RLF: Signal-only `Q_out=-75 dBm, Q_in=-73 dBm, N310=3, N311=1` + 3D NLoS (`map_PBL3.sdf`)
- Completed: `13/13` flights | Failed: `0`

## Suite Summary (Mean ± SD)
| Suite | Flights | HO | PLR (%) | Duplicates | Max Gap (ms) | Uplink ACK (%) | Uplink RTT (ms) | Failover Switch (ms) | Failover Gap (ms) | Proxy RLF |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T23_RSSI_A3 | 5/5 | 3.2 ± 1.79 | 0.01 ± 0.03 | 0 ± 0 | 97.04 ± 1.6 | 100 ± 0 | 56.09 ± 3.75 | — | — | 0/5 |
| T23_SAW | 5/5 | 1 ± 0 | 0 ± 0 | 0 ± 0 | 97.12 ± 1.4 | 100 ± 0 | 54.09 ± 2.81 | — | — | 0/5 |
| T4_FAILOVER_RSSI | 3/3 | 1.33 ± 0.58 | 5.9 ± 0.56 | 0 ± 0 | 1498.67 ± 74.58 | 93.57 ± 0.22 | 51.99 ± 2.75 | 1607 ± 69.4 | 1498.67 ± 74.58 | 0/3 |

## Per-Flight Measurements
| Run | Chain | HO | PLR (%) | Dup | MaxGap (ms) | Uplink ACK | Uplink RTT mean/p95 (ms) | Failover Switch / Gap (ms) | Proxy RLF |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| T23_RSSI_A3_s1001 | A -> C -> A -> B | 3 | 0% | 0 | 96.4 | 100% (53/53) | 58.92 / 110.12 | — / — | NO |
| T23_RSSI_A3_s1002 | A -> C -> A -> C -> B -> C -> B | 6 | 0% | 0 | 96.2 | 100% (55/55) | 50.18 / 91.58 | — / — | NO |
| T23_RSSI_A3_s1003 | A -> B -> C -> B | 3 | 0% | 0 | 96.5 | 100% (56/56) | 58.51 / 116.67 | — / — | NO |
| T23_RSSI_A3_s1004 | A -> B -> A -> B | 3 | 0.06% | 0 | 96.2 | 100% (55/55) | 54.53 / 111.7 | — / — | NO |
| T23_RSSI_A3_s1005 | A -> B | 1 | 0% | 0 | 99.9 | 100% (55/55) | 58.3 / 115.93 | — / — | NO |
| T23_SAW_s1001 | A -> B | 1 | 0% | 0 | 96.8 | 100% (56/56) | 54.45 / 92.89 | — / — | NO |
| T23_SAW_s1002 | A -> B | 1 | 0% | 0 | 99.6 | 100% (55/55) | 57.83 / 109.06 | — / — | NO |
| T23_SAW_s1003 | A -> B | 1 | 0% | 0 | 96.6 | 100% (56/56) | 55.46 / 100 | — / — | NO |
| T23_SAW_s1004 | A -> B | 1 | 0% | 0 | 96.3 | 100% (54/54) | 51.92 / 92.53 | — / — | NO |
| T23_SAW_s1005 | A -> B | 1 | 0% | 0 | 96.3 | 100% (54/54) | 50.8 / 97.49 | — / — | NO |
| T4_FAILOVER_RSSI_s1001 | A -> B | 1 | 6.32% | 0 | 1507.9 | 93.33% (42/45) | 49.52 / 97.27 | 1623 / 1507.9 | NO |
| T4_FAILOVER_RSSI_s1002 | A -> B | 1 | 6.11% | 0 | 1568.2 | 93.75% (45/48) | 51.5 / 96.42 | 1667 / 1568.2 | NO |
| T4_FAILOVER_RSSI_s1003 | A -> C -> B | 2 | 5.26% | 0 | 1419.9 | 93.62% (44/47) | 54.95 / 96.43 | 1531 / 1419.9 | NO |
