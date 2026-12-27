# Bảng Đối chiếu Truy vết Số liệu (Số trong bài – Script – File log gốc)

- **Lệnh sinh toàn bộ hình & bảng đối chiếu:** `python3 scripts/generate_ieee_paper_artifacts.py`
- **Nguồn Monte Carlo & Quy hoạch:** `results/exp_mc_ieee_20261227_111335/summary.json` (lệnh: `node scripts/run_ieee_revision_experiments.js`, git `fddeb69`)
- **Nguồn PX4 SITL LoS tham chiếu + Failover 1500 ms:** `docs/ketqua/handover/exp_sitl_sys_20261223_164132/summary.json`
- **Nguồn PX4 SITL 3D NLoS thật (20 chuyến/chế độ) + Failover A/B/C 1000 ms:** `results/exp_sitl_ieee_20261226_225343/summary.json`

## 1. Mở rộng vùng phủ 1 GW tối ưu vs K GW & Quét khoảng cách D
| Chỉ số | Giá trị chính xác | Script chạy | Nguồn log gốc |
|---|---:|---|---|
| Phủ sóng 1 GW góc A (0,0) | `40.86%` (`6072 m²`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Phủ sóng 1 GW trọng tâm (30,-17.32) | `47.97%` (`7128 m²`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Phủ sóng 1 GW tối ưu lưới ([30, -10]) | `48.08%` (`7144 m²`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Phủ sóng 3 GW tam giác đều D=60 m | `79.97%` (chồng lấn `30.79%`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Tối ưu tham lam K=1 GW | `48.08%` (≥2 GW: `0%`, mù: `51.92%`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Tối ưu tham lam K=2 GW | `71.04%` (≥2 GW: `14.16%`, mù: `28.96%`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Tối ưu tham lam K=3 GW | `86.41%` (≥2 GW: `19.14%`, mù: `13.59%`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Tối ưu tham lam K=4 GW | `91.22%` (≥2 GW: `35.4%`, mù: `8.78%`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| Tối ưu tham lam K=6 GW | `98.44%` (≥2 GW: `60.27%`, mù: `1.56%`) | `scripts/run_ieee_revision_experiments.js` | `results/exp_mc_ieee_20261227_111335/summary.json` |

## 2. Đánh giá trên 500 quỹ đạo ngẫu nhiên độc lập
| Chính sách | Mất liên kết n=500 [CI 95%] | Mất sóng tránh được (n=427) | Avail (%) | MaxGap (ms) | HO | PP/phút | Gói dư N=500 / n=427 (%) | Log gốc |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `1GW_CornerA` | `75.6% [71.6, 79.2]` | `73.3%` | `66.50%` | `3772` | `0.00` | `0.00` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `1GW_Centroid` | `69.2% [65.0, 73.1]` | `64.4%` | `76.34%` | `2848` | `0.00` | `0.00` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `1GW_Optimal` | `63.4% [59.1, 67.5]` | `57.8%` | `77.91%` | `2663` | `0.00` | `0.00` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `RSSI_A3` | `16.8% [13.8, 20.3]` | `2.6%` | `98.25%` | `194` | `1.84` | `2.56` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `RSSI_RT` | `20.2% [16.9, 23.9]` | `6.6%` | `98.17%` | `198` | `2.56` | `4.32` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `SAW` | `26.8% [23.1, 30.8]` | `14.3%` | `98.20%` | `205` | `1.08` | `0.84` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `TOPSIS` | `25.6% [22.0, 29.6]` | `12.9%` | `98.21%` | `204` | `1.33` | `1.57` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `TOPSIS_Fixed` | `27.8% [24.1, 31.9]` | `15.5%` | `98.18%` | `206` | `0.96` | `0.67` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `MP_A3` | `16.4% [13.4, 19.9]` | `2.1%` | `98.22%` | `194` | `2.03` | `3.64` | `0.0% / 0.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `A3_SelDup` | `14.6% [11.8, 18.0]` | `0.0%` | `98.48%` | `180` | `1.84` | `2.56` | `11.4% / 8.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `MP_A3_SR` | `14.8% [12.0, 18.2]` | `0.2%` | `98.47%` | `180` | `2.03` | `3.64` | `13.4% / 10.1%` | `results/exp_mc_ieee_20261227_111335/summary.json` |
| `Full_3GW_Dup` | `14.6% [11.8, 18.0]` | `0.0%` | `98.67%` | `170` | `0.00` | `0.00` | `200.0% / 200.0%` | `results/exp_mc_ieee_20261227_111335/summary.json` |

## 3. Kiểm định thống kê Holm–Bonferroni (McNemar + Wilcoxon, n=500)
| Cặp so sánh | Δ Outage (pp) [CI 95%] | Lệch cặp (n10-n01) | p_Holm (Outage) | Δ Avail (pp) | p_Holm (Avail) | Δ MaxGap (ms) | p_Holm (Gap) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `1GW_Optimal_vs_RSSI_A3` | `46.6 [41.9, 50.93]` | `237-4` | `0` | `-20.342` | `0` | `2468.44` | `0` |
| `1GW_Centroid_vs_RSSI_A3` | `52.4 [47.67, 56.72]` | `266-4` | `0` | `-21.911` | `0` | `2653.84` | `0` |
| `1GW_CornerA_vs_RSSI_A3` | `58.8 [53.97, 63.17]` | `302-8` | `0` | `-31.744` | `0` | `3577.84` | `0` |
| `RSSI_RT_vs_RSSI_A3` | `3.4 [1.34, 5.43]` | `22-5` | `0.01211` | `-0.074` | `0.006573` | `3.4` | `0.066368` |
| `SAW_vs_RSSI_A3` | `10 [7.25, 12.67]` | `51-1` | `0` | `-0.051` | `1` | `10.56` | `2e-06` |
| `TOPSIS_vs_RSSI_A3` | `8.8 [5.97, 11.56]` | `49-5` | `0` | `-0.035` | `1` | `9.48` | `5e-06` |
| `TOPSIS_Fixed_vs_RSSI_A3` | `11 [8.14, 13.77]` | `56-1` | `0` | `-0.069` | `1` | `11.28` | `2e-06` |
| `MP_A3_vs_RSSI_A3` | `-0.4 [-1.27, 0.47]` | `1-3` | `1` | `-0.032` | `0.000425` | `-0.08` | `0.797714` |
| `A3_SelDup_vs_RSSI_A3` | `-2.2 [-3.53, -0.85]` | `0-11` | `0.009766` | `0.231` | `0` | `-14.12` | `0` |
| `MP_A3_SR_vs_RSSI_A3` | `-2 [-3.39, -0.6]` | `1-11` | `0.038086` | `0.228` | `0` | `-14.32` | `0` |
| `Full_3GW_Dup_vs_RSSI_A3` | `-2.2 [-3.53, -0.85]` | `0-11` | `0.009766` | `0.423` | `0` | `-24.76` | `0` |
| `A3_SelDup_vs_1GW_Optimal` | `-48.8 [-53.1, -44.11]` | `3-247` | `0` | `20.572` | `0` | `-2482.56` | `0` |
| `A3_SelDup_vs_RSSI_RT` | `-5.6 [-7.62, -3.53]` | `0-28` | `0` | `0.305` | `0` | `-17.52` | `0` |
| `A3_SelDup_vs_SAW` | `-12.2 [-15.04, -9.27]` | `0-61` | `0` | `0.282` | `0` | `-24.68` | `0` |
| `A3_SelDup_vs_TOPSIS` | `-11 [-13.72, -8.2]` | `0-55` | `0` | `0.266` | `0` | `-23.6` | `0` |
| `A3_SelDup_vs_MP_A3` | `-1.8 [-3.02, -0.57]` | `0-9` | `0.027344` | `0.263` | `0` | `-14.04` | `0` |
| `A3_SelDup_vs_Full_3GW_Dup` | `0 [-0.39, 0.39]` | `0-0` | `1` | `-0.193` | `0` | `10.64` | `0` |
| `MP_A3_SR_vs_1GW_Optimal` | `-48.6 [-52.9, -43.91]` | `3-246` | `0` | `20.569` | `0` | `-2482.76` | `0` |
| `MP_A3_SR_vs_RSSI_RT` | `-5.4 [-7.46, -3.29]` | `1-28` | `1e-06` | `0.302` | `0` | `-17.72` | `0` |
| `MP_A3_SR_vs_SAW` | `-12 [-14.87, -9.03]` | `1-61` | `0` | `0.279` | `0` | `-24.88` | `0` |
| `MP_A3_SR_vs_TOPSIS` | `-10.8 [-13.55, -7.96]` | `1-55` | `0` | `0.263` | `0` | `-23.8` | `0` |
| `MP_A3_SR_vs_MP_A3` | `-1.6 [-2.76, -0.43]` | `0-8` | `0.039063` | `0.26` | `0` | `-14.24` | `0` |
| `MP_A3_SR_vs_A3_SelDup` | `0.2 [-0.35, 0.75]` | `1-0` | `1` | `-0.003` | `1` | `-0.2` | `0.284447` |
| `MP_A3_SR_vs_Full_3GW_Dup` | `0.2 [-0.35, 0.75]` | `1-0` | `1` | `-0.196` | `0` | `10.44` | `0` |

## 4. Bay PX4 SITL thực tế qua 2 hành lang NLoS & Failover A/B/C (kèm đối chiếu Proxy Ground-Truth M01/M03)
| Bộ kiểm thử | Số chuyến | HO | PLR Seq (%) | PLR Proxy-GT (%) | Gói trùng | MaxGap (ms) | ACK Uplink (%) | RTT (ms) | RLF | ServNLoS ticks | Gói dư DL (%) | Failover Switch/Gap (ms) | Log gốc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `NLOS_West22m_A3` | `20` | `3 ± 1.45` | `0.93 ± 2.52` | `0.92 ± 2.51` | `0` | `239.54 ± 535.52` | `98.66%` | `57.35` | `5/20` | `1.25` | `0.0%` | `—` | `results/exp_sitl_ieee_20261226_225343_ground_truth_audit.json` |
| `NLOS_West22m_A3SR` | `20` | `3.05 ± 1.61` | `0.87 ± 2.24` | `0.87 ± 2.24` | `0` | `239.48 ± 494.64` | `99.15%` | `57.87` | `5/20` | `0.45` | `5.33%` | `—` | `results/exp_sitl_ieee_20261226_225343_ground_truth_audit.json` |
| `NLOS_North12m_A3` | `20` | `3.6 ± 1.82` | `6.81 ± 8.29` | `11.46 ± 12.28` | `0.05` | `1742.43 ± 1874.5` | `87.52%` | `56.55` | `14/20` | `3.95` | `0.0%` | `—` | `results/exp_sitl_ieee_20261226_225343_ground_truth_audit.json` |
| `NLOS_North12m_A3SR` | `20` | `3.7 ± 1.69` | `8.34 ± 10.74` | `10.8 ± 12.47` | `0.05` | `1637.89 ± 1884.67` | `88.53%` | `57.65` | `12/20` | `3.55` | `13.58%` | `—` | `results/exp_sitl_ieee_20261226_225343_ground_truth_audit.json` |
| `FAILOVER_GWA_1000` | `3` | `1.33 ± 0.58` | `14.22 ± 8.47` | `14.22 ± 8.47` | `0` | `1165.53 ± 272.47` | `86.67%` | `58.68` | `1/3` | `0` | `0.0%` | `1131.33 / 1165.53` | `results/exp_sitl_ieee_20261226_225343_ground_truth_audit.json` |
| `FAILOVER_GWB_1000` | `3` | `1.33 ± 0.58` | `8.7 ± 0.57` | `8.7 ± 0.57` | `0` | `1102.43 ± 58.64` | `88.41%` | `57.73` | `0/3` | `0` | `0.0%` | `1175 / 1102.43` | `results/exp_sitl_ieee_20261226_225343_ground_truth_audit.json` |
| `FAILOVER_GWC_1000` | `3` | `1.33 ± 0.58` | `12.78 ± 0.58` | `12.78 ± 0.58` | `0` | `1066.17 ± 35.97` | `86.67%` | `57.62` | `0/3` | `0` | `0.0%` | `1159 / 1066.17` | `results/exp_sitl_ieee_20261226_225343_ground_truth_audit.json` |

## 5. Độ nhạy gián đoạn chuyển giao (M06: normalHo / rlfRecovery, N=500)
| Cấu hình gián đoạn | RSSI A3 Avail (%) | A3-SR Avail (%) | Δ Avail (pp) | p_Wilcoxon | RSSI A3 Out (%) | A3-SR Out (%) |
|---|---:|---:|---:|---:|---:|---:|
| `0/0 ms` | `98.577` | `98.667` | `+0.090` | `3.64e-09` | `16.8` | `14.6` |
| `20/40 ms` | `98.247` | `98.478` | `+0.231` | `1.20e-39` | `16.8` | `14.6` |
| `40/80 ms` | `97.917` | `98.289` | `+0.371` | `1.20e-39` | `16.8` | `14.6` |
| `60/120 ms` | `97.588` | `98.100` | `+0.511` | `1.20e-39` | `16.8` | `14.6` |
