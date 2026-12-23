# Báo cáo Kiểm chứng Thực nghiệm — Đánh giá RLF Thuần Tín hiệu & So sánh Chính sách Handover

> Mọi số liệu trong báo cáo được xuất trực tiếp từ các kịch bản kiểm thử tự động trong `scripts/`, giữ nguyên toàn bộ log thô theo từng lượt chạy độc lập và báo cáo đầy đủ cả các trường hợp đánh đổi hiệu năng giữa các thuật toán.

---

## 1. Thông tin tái lập & Danh mục Log gốc

- **Git commit nền:** `5bdb6c8` (kèm các bản vá đồng bộ RLF thuần tín hiệu & kiểm chứng tại `src/proxy/radio_rlf.h`, `src/proxy/residence_time.h`, `src/proxy/proxy_config.h`, `src/proxy/udp_proxy.cpp`, `config/proxy.json`, `dashboard/node-red/sim_engine.js`, `scripts/run_step_experiments.js`, `tests/test_radio_rlf_parity.{cpp,js}`).
- **Unit test C++ ↔ JS & biên dịch `bin/udp_proxy.exe` (`-static`, chỉ phụ thuộc `KERNEL32/msvcrt/WS2_32`):**
  - Lệnh: `node tests/test_radio_rlf_parity.js`
  - Kết quả thật: `PASS: ResidenceTime parity + RadioRlfMonitor unit test + drop/recover simulateRun + C++<->JS 1000-tick parity (mismatches=0, drops=13, recoveries=13)`
- **Các thư mục kết quả chốt sạch cuối cùng (mỗi lượt một thư mục riêng, không ghi đè):**
  - Bước (a) bản sạch cuối: `docs/ketqua/handover/exp_step_a_20261223_003039/` (lệnh: `node scripts/run_step_experiments.js --step a`, seeds `1001..1200`)
  - Bước (b) bản sạch cuối: `docs/ketqua/handover/exp_step_b_20261223_003057/` (lệnh: `node scripts/run_step_experiments.js --step b`, seeds `1001..1200`)
  - Bước (c) bản sạch cuối: `docs/ketqua/handover/exp_step_c_20261223_003109/` (lệnh: `node scripts/run_step_experiments.js --step c`, tuning `1..100`, blind test `T4_mapPBL3` `1001..1500` `n=500`, diagnostic `1001..1200` `n=200`)
  - Mở rộng mạng (Test 5): `docs/ketqua/handover/exp_test5_scalability_20261223_163731/` (lệnh: `node scripts/run_test5_scalability.js`)
  - Bay PX4 SITL khép kín (Tests 2, 3, 4 — 13/13 chuyến): `docs/ketqua/handover/exp_sitl_sys_20261223_164132/` (lệnh: `node scripts/run_sitl_system_tests.js`)

---

## 2. Kết quả 1 Gateway vs 3 Gateway (Luận điểm cốt lõi của đề tài PBL3)

### 2.1. Diện tích vùng phủ 2D trong đấu trường `map_PBL3` (`130 × 120 m`, $z = 10\text{ m}$, có vật cản 3D NLoS)
*(Nguồn: `exp_step_a_20261223_003039/report.md`, mô hình tính từ kênh + 12 tòa nhà `map_PBL3.sdf`)*

| Ngưỡng tín hiệu giả định $Q_{\text{out}}$ | 1 GW (`A`) | 3 GW (`A, B, C`) | Hệ số mở rộng |
|---:|---:|---:|---:|
| `-73 dBm` | `4,812 m²` (`32.38%`) | `11,140 m²` (`74.97%`) | **`2.32×`** |
| **`-75 dBm` (chính)** | **`6,072 m²` (`40.86%`)** | **`11,884 m²` (`79.97%`)** | **`1.96×`** |
| `-78 dBm` | `8,624 m²` (`58.03%`) | `13,852 m²` (`93.22%`) | **`1.61×`** |

### 2.2. Hiệu quả mở rộng vùng kết nối trên `500` đường bay ngẫu nhiên `T4_mapPBL3` (Bước c)
- **1 Gateway (`NO_HANDOVER`):** Radio RLF = **`92.8% [90.2, 94.8]` (464/500)**, thời gian có kết nối (`Uptime`) = **`77.95%`**, mất sóng (`Outage`) = **`22.05%`**.
- **3 Gateways (có cơ chế chuyển giao):** Radio RLF giảm còn **`3.4% – 13.0%`** (giảm `79.8 – 89.4` điểm phần trăm, $p_{\text{Holm}} < 0.0001$), `Uptime` tăng lên **`98.24% – 98.96%`** (`+20.3` đến `+21.0` điểm phần trăm).

---

## 3. Tóm tắt Trước – Sau qua từng bước (a) → (b) → (c)

### Bước (a) — Bỏ đĩa tròn cứng 40 m sang RLF thuần tín hiệu (`Q_out = -75 dBm, Q_in = -73 dBm, N310 = 3, N311 = 1`)
*(Nguồn: `exp_step_a_20261223_003039/report.md`, `n = 200`, seeds `1001..1200`)*

- **Tất cả 8 kịch bản đều có `NO_HANDOVER` RLF từ `55.5%` đến `100.0%`** $\Rightarrow$ tất cả đều thật sự đòi hỏi chuyển giao.
- **Phát hiện đảo chiều khi gỡ "oracle 40 m":** trên `T4_mapPBL3` (với tham số cũ trước khi tune lại):
  - **Trước (đĩa 40 m):** `RSSI = 24.0%`, `SAW = 0.0%`, `ARTS-SAW = 0.0%`.
  - **Sau (tín hiệu thuần):** `RSSI = 6.0% [3.5, 10.2]`, `SAW = 17.5% [12.9, 23.4]`, `ARTS-SAW = 17.0% [12.4, 22.8]`.
  - **Nguyên nhân vật lý:** Trong `SAW` trọng số đều `(1/3, 1/3, 1/3)`, `RT` lấn át `RSSI` gấp 3–5 lần, khiến UAV nhảy sớm sang trạm mới khi tín hiệu còn sát mép `-75 dBm` (rồi sụt RLF ngay) hoặc cố bám trạm cũ đang bị shadowing/NLoS vì `RT` hình học vẫn cao.

### Bước (b) — Thêm nhiễu định vị ($\sigma_{\text{pos}} = 1.5\text{ m}$, $\sigma_{\text{vel}} = 0.5\text{ m/s}$) & sai lệch bán kính $R_{\text{est}} \in \{35, 40, 45\}\text{ m}$
*(Nguồn: `exp_step_b_20261223_003057/report.md`, `n = 200`, seeds `1001..1200`)*

| Kịch bản | Thuật toán | Clean R40 RLF | Noisy R40 RLF | Noisy R35 RLF | Noisy R45 RLF | Noisy R40 Uptime |
|---|---|---|---|---|---|---:|
| `T4_mapPBL3` | `RSSI` | `6.0%` | `6.0%` | `6.0%` | `6.0%` | `98.54%` |
| `T4_mapPBL3` | `RSSI_RT` | `8.0%` | `7.5%` | `10.0%` | `8.0%` | `98.97%` |
| `T4_mapPBL3` | `SAW` | `17.5%` | `17.5%` | `16.0%` | `22.5%` | `98.75%` |
| `T4_mapPBL3` | `ARTS_SAW` | `17.0%` | `17.0%` | `15.5%` | `22.0%` | `98.70%` |
| `BRIDGE_5ms` | `RSSI_RT` | `10.0%` | `10.0%` | `12.5%` | `8.5%` | `99.13%` |
| `BRIDGE_5ms` | `SAW` | `37.0%` | `30.5%` | `25.5%` | `31.5%` | `98.92%` |
| `BRIDGE_5ms` | `ARTS_SAW` | `37.0%` | `32.0%` | `24.5%` | `28.5%` | `98.88%` |

- `NO_HANDOVER` và `RSSI` bất biến 100% (`0` sai khác trên 28.800 ô) chứng minh luồng nhiễu định vị tách biệt tuyệt đối khỏi luồng nhiễu sóng.
- Khi ước lượng lố bán kính (`R_est = 45 m`), `SAW` và `ARTS-SAW` bị xấu đi rõ (`17.5% → 22.5%` trên `T4`), còn `RSSI_RT` vẫn ổn định (`7.5% → 8.0%`).

### Bước (c) — Tuning công bằng 42 ô (`seed 1..100`, chỉ trên `K1 + K2`) → Đánh giá mù `T4_mapPBL3` (`n = 500`, `seed 1001..1500`)
*(Nguồn: `exp_step_c_20261223_003109/report.md`, có RLF thuần tín hiệu + nhiễu định vị `1.5 m / 0.5 m/s`)*

| Biến thể | Nhóm | Tham số chốt (`H* / TTT*`) | Radio RLF (%) [Wilson 95% CI] | Uptime (%) | HO / chuyến | PP / phút | Unsafe Skip (%) |
|---|---|---|---:|---:|---:|---:|---:|
| `NO_HANDOVER` | 1 GW | — | `92.8% [90.2, 94.8]` (464/500) | `77.95%` | `0.00` | `0.00` | `0.0%` |
| **`RSSI_A3`** | Baseline | `2.31 dB / 0 ms` | **`3.4% [2.1, 5.4]` (17/500)** | `98.24%` | `2.41` | `2.93` | `0.0%` |
| `RSSI_3GPP_SpeedTTT` | Baseline | `2.31 dB / 0 ms`* | `3.4% [2.1, 5.4]` (17/500) | `98.24%` | `2.41` | `2.93` | `0.0%` |
| **`RSSI_RT`** | Baseline | `1.12 dB / 0 ms` | **`6.2% [4.4, 8.7]` (31/500)** | `98.76%` | `1.83` | `1.10` | `0.0%` |
| `TOPSIS_Tuned` | Baseline | `0.6583 / 0 ms` | `11.4% [8.9, 14.5]` (57/500) | `98.34%` | `2.38` | `3.62` | `0.0%` |
| `SAW_Tuned` | Baseline | `0.2065 / 100 ms` | `12.8% [10.2, 16.0]` (64/500) | **`98.96%`** | **`1.25`** | **`0.43`** | `0.0%` |
| `SAW_T100` | Ablation 2×2 | `0.2065 / 100 ms` | `12.8% [10.2, 16.0]` (64/500) | `98.96%` | `1.25` | `0.43` | `0.0%` |
| `SAW_T100_Skip` | Ablation 2×2 | `0.2065 / 100 ms` | `13.0% [10.3, 16.2]` (65/500) | `98.96%` | `1.25` | `0.43` | `0.4%` (2/500) |
| `SAW_ATTT` | Ablation 2×2 | `0.2065 / A-TTT` | `12.8% [10.2, 16.0]` (64/500) | `98.96%` | `1.25` | `0.43` | `0.0%` |
| `ARTS_SAW` | Ablation 2×2 | `0.2065 / A-TTT + Skip` | `13.0% [10.3, 16.2]` (65/500) | `98.96%` | `1.25` | `0.43` | `0.4%` (2/500) |

*\*Ghi chú minh bạch: trên tập Tuning có `K2` ở `2 m/s`, mục tiêu tối thiểu RLF chọn `TTT* = 0 ms` cho cả `RSSI_A3` và `RSSI_3GPP_SpeedTTT`, khiến hai cấu hình này trùng nhau.*

---

## 4. Kết luận Thắng / Hòa / Thua theo tiêu chí chốt trước (Holm–Bonferroni, $\Delta_{\text{NI}} = +2.0\text{ pp}$)

1. **Hệ thống 3 Gateway vs 1 Gateway (`ARTS_SAW` vs `NO_HANDOVER`):** **THẮNG ÁP ĐẢO** (`-79.8 pp [-83.08, -75.89]`, $p_{\text{Holm}} < 0.0001$; `Uptime`: `77.95% → 98.96%`).
2. **Ablation 2×2 — Giá trị của `A-TTT` (`ARTS_SAW` vs `SAW_T100_Skip`):** **HÒA TUYỆT ĐỐI** (`0.0 pp [-0.39, +0.39]`, `p_Holm = 1.0`, `HO` và `PP` đều bằng nhau) $\Rightarrow$ **Theo quy tắc Occam's Razor đã chốt: cắt bỏ `A-TTT`.**
3. **Ablation 2×2 — Giá trị của `Skip` (`SAW_T100_Skip` vs `SAW_T100`):** **HÒA / KHÔNG ĐEM LẠI LỢI ÍCH** trên `T4_mapPBL3` (`+0.2 pp [-0.35, +0.75]`, `p_Holm = 1.0`, `HO = 1.25` như nhau, `K3_5ms/10ms` và `BRIDGE_5ms` đều trùng nhau `20.0% / 4.5% / 23.0%`).
4. **So với baseline `RSSI_A3` và `RSSI_RT` trên chỉ số chính (Radio RLF):**
   - `ARTS_SAW` **THUA** `RSSI_A3` (`+9.6 pp [+6.96, +12.16]`, `48–0`, $p_{\text{Holm}} < 0.0001$, NI **FAIL**).
   - `ARTS_SAW` **THUA** `RSSI_RT` (`+6.8 pp [+4.54, +9.01]`, `34–0`, $p_{\text{Holm}} < 0.0001$, NI **FAIL**).
   - `ARTS_SAW` **HÒA / KHÔNG ĐẠT NI** so với `TOPSIS_Tuned` (`+1.6 pp [-0.71, +3.90]`, `p_Holm = 1.0`, cận trên `3.90 > 2.0 pp`), nhưng thắng rất mạnh về giảm ping-pong (`K2`: `0.19` vs `11.48/phút`).
   - **Đánh đổi thực tế (Trade-off):** `SAW` trọng số đều đổi RLF cao hơn lấy **Uptime tổng cao nhất (`98.96%`), ít HO nhất (`1.25`/chuyến) và ít ping-pong nhất (`0.43/phút` trên T4, `0.19/phút` trên K2)**.
5. **Tránh quá tải (`K4 SouthArc`):** `SAW` giảm bám trạm quá tải từ `34.9%–39.0%` xuống `4.2%–4.9%`, **nhưng** làm tăng RLF từ `0.5%–11.5%` lên **`53.0%`** vì không có điều kiện ưu tiên sống sót vô tuyến khi trạm quá tải là trạm duy nhất có sóng mạnh.
