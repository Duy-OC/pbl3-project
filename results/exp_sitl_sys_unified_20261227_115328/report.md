# Live PX4 SITL System Benchmark — Tests 2, 3, and 4
- Commit: `7dcdcbd` (dirty=true) | Command: `node scripts/run_sitl_system_tests.js`
- Proxy RLF: Signal-only `Q_out=-75 dBm, Q_in=-73 dBm, N310=3, N311=1` + 3D NLoS (`map_PBL3.sdf`)
- Completed: `13/13` flights | Failed: `0`

## Suite Summary (Mean ± SD)
| Suite | Flights | HO | PLR (%) | Duplicates | Max Gap (ms) | Uplink ACK (%) | Uplink RTT (ms) | Failover Switch (ms) | Failover Gap (ms) | Proxy RLF |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T23_RSSI_A3 | 5/5 | 2.6 ± 0.55 | 0 ± 0 | 0 ± 0 | 67.48 ± 1.78 | 99.64 ± 0.81 | 58.07 ± 2.9 | — | — | 0/5 |
| T23_SAW | 5/5 | 2 ± 1 | 0.49 ± 0.75 | 0 ± 0 | 197.62 ± 190.62 | 99.29 ± 0.98 | 55.17 ± 1.34 | — | — | 3/5 |
| T4_FAILOVER_RSSI | 3/3 | 1 ± 0 | 5.3 ± 0.36 | 0 ± 0 | 1591.97 ± 66.1 | 93.79 ± 0.15 | 51.87 ± 2.35 | 1672.67 ± 65.77 | 1591.97 ± 66.1 | 0/3 |

## Per-Flight Measurements
| Run | Chain | HO | PLR (%) | Dup | MaxGap (ms) | Uplink ACK | Uplink RTT mean/p95 (ms) | Failover Switch / Gap (ms) | Proxy RLF |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| T23_RSSI_A3_s1001 | A -> B -> C -> B | 3 | 0% | 0 | 68.2 | 100% (52/52) | 61.3 / 94.45 | — / — | NO |
| T23_RSSI_A3_s1002 | A -> B -> A -> B | 3 | 0% | 0 | 68.4 | 100% (52/52) | 58.54 / 89.6 | — / — | NO |
| T23_RSSI_A3_s1003 | A -> C -> B | 2 | 0% | 0 | 68.4 | 100% (54/54) | 59.77 / 104.27 | — / — | NO |
| T23_RSSI_A3_s1004 | A -> C -> B -> A | 3 | 0% | 0 | 64.3 | 98.18% (54/55) | 53.72 / 85.4 | — / — | NO |
| T23_RSSI_A3_s1005 | A -> C -> B | 2 | 0% | 0 | 68.1 | 100% (58/58) | 57.03 / 87.85 | — / — | NO |
| T23_SAW_s1001 | A -> B -> A | 2 | 1.79% | 0 | 523.9 | 98.28% (57/58) | 57.06 / 93.52 | — / — | YES |
| T23_SAW_s1002 | A -> B -> C -> B | 3 | 0.27% | 0 | 132 | 100% (56/56) | 55.99 / 108.48 | — / — | YES |
| T23_SAW_s1003 | A -> B -> C -> B | 3 | 0.38% | 0 | 199.9 | 100% (57/57) | 54.15 / 100.41 | — / — | YES |
| T23_SAW_s1004 | A -> B | 1 | 0% | 0 | 64.1 | 98.15% (53/54) | 54.8 / 92.49 | — / — | NO |
| T23_SAW_s1005 | A -> B | 1 | 0% | 0 | 68.2 | 100% (58/58) | 53.83 / 100.37 | — / — | NO |
| T4_FAILOVER_RSSI_s1001 | A -> B | 1 | 5.03% | 0 | 1598.6 | 93.88% (46/49) | 52.18 / 96.38 | 1698 / 1598.6 | NO |
| T4_FAILOVER_RSSI_s1002 | A -> B | 1 | 5.71% | 0 | 1654.5 | 93.62% (44/47) | 54.04 / 92.48 | 1722 / 1654.5 | NO |
| T4_FAILOVER_RSSI_s1003 | A -> B | 1 | 5.17% | 0 | 1522.8 | 93.88% (46/49) | 49.38 / 93.45 | 1598 / 1522.8 | NO |
