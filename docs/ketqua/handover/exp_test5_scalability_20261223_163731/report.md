# Test 5 — Network Scalability & Inter-Gateway Spacing (Model-Computed, 3D NLoS on map_PBL3, z = 10 m)
- Commit: `5bdb6c8` (dirty=true) | Command: `node scripts/run_test5_scalability.js`

## Part A: Coverage vs Number of Gateways K (map_PBL3 arena 130×120 m, Q_out = -75 dBm)
| Layout | Covered Area (m²) | Coverage (%) | ≥2 GW Overlap (%) | Blind Spot (%) | Mean Best RSSI (dBm) | Coverage @ -73 dBm | Coverage @ -78 dBm |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 GW (A) | 6072 | 40.86% | 0% | 59.14% | -78.96 | 32.38% | 58.03% |
| 2 GW (A, B) | 9176 | 61.75% | 17.17% | 38.25% | -74.01 | 52.73% | 77.79% |
| 3 GW (A, B, C — PBL3 baseline) | 11884 | 79.97% | 30.79% | 20.03% | -69.89 | 74.97% | 93.22% |
| 4 GW (A, B, C, D) | 11888 | 80% | 50.55% | 20% | -69.37 | 75.53% | 93.38% |
| 6 GW (A..F) | 13964 | 93.97% | 57.74% | 6.03% | -67.53 | 91.2% | 97.63% |

## Part B: Coverage & Handover Overlap vs Inter-Gateway Spacing D (3-GW Equilateral Triangle, Q_out = -75 dBm)
| Spacing D (m) | map_PBL3 Cov (%) | Wide 220×210m Area (m²) | Wide Overlap ≥2 GW (%) | Inter-GW Corridor Cov (%) | Inter-GW Corridor Overlap (%) | Corridor Min RSSI (dBm) |
|---:|---:|---:|---:|---:|---:|---:|
| 40 | 81.08% | 13712 | 12.31% | 100% | 100% | -66.44 |
| 50 | 81% | 14960 | 11.6% | 100% | 94.01% | -68.4 |
| 60 | 79.97% | 15912 | 9.95% | 100% | 70.3% | -69.74 |
| 70 | 78.76% | 17232 | 8.13% | 100% | 23.05% | -71.02 |
| 80 | 77.9% | 18620 | 5.72% | 100% | 14.89% | -72.15 |
| 90 | 78.12% | 20052 | 3.68% | 100% | 8.93% | -73.15 |
| 100 | 76.88% | 21388 | 1.38% | 100% | 3.74% | -74.05 |
| 120 | 68.34% | 24044 | 0% | 93% | 0% | -75.61 |
| 140 | 51.06% | 23884 | 0% | 62.4% | 0% | -91.94 |
