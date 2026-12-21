# Tổng kết làm việc dự án PBL3 — Ngày 21–22/12/2026

Tài liệu này tóm tắt toàn bộ quá trình trao đổi, sửa lỗi, đồng bộ mã nguồn, thu thập dữ liệu bay SITL thật, phản biện kỹ thuật và chốt hướng bài báo khoa học **`ARTS-SAW`** trong phiên làm việc hôm nay trên workspace `/home/trung-dinh/pbl3-project`.

---

## 1. Các vấn đề thực tế đã xử lý hôm nay

### 1.1. Kiểm tra 7 kịch bản & sửa lỗi bay tự động PX4 SITL
- Kiểm tra toàn bộ quỹ đạo so với **12 tòa nhà 3D** trong `simulation/worlds/map_PBL3.sdf` → **0 va chạm** (điều chỉnh K3 thành đường bay thẳng `[[5, -15, 10], [55, -15, 10]]`, cách `building_central_west` 4.5 m và `building_central_east` 7.5 m).
- Vá lỗi trong `scripts/fly_mission.py`:
  - Rời `AUTO.RTL` sang `AUTO.LOITER`/`AUTO.MISSION` + retry arm (tránh lỗi `Arm failed (result=1)` sau các lượt RTL liên tiếp).
  - Gắn `MAV_CMD_DO_CHANGE_SPEED` trong mission + set `MPC_XY_CRUISE` / `MPC_XY_VEL_MAX` để UAV bay đúng tốc độ đặt.
  - Tăng deadline hạ cánh RTL lên `120 s` và thêm phát hiện sớm khi PX4 tự failsafe/disarm giữa chừng.
- Chẩn đoán lỗi PX4 SITL (`14_53_38.ulg`): phát hiện hàng đợi `wq:hp_default` của PX4 bị treo khi chạy liên tục ~29 phút (làm `sensor_gps`, `sensor_mag`, `battery_status` ngừng cập nhật cùng lúc → `Failsafe: blind land`). Xác nhận không phải lỗi kịch bản; khuyến nghị restart PX4 giữa các phiên nặng và giữ `SIM_BAT_DRAIN = 3600` (trong dải hợp lệ `1..86400`).

### 1.2. Đối chiếu & gộp cập nhật mới từ `origin/duy1` (`33d7cbf`)
- Lấy **5 bản vá C++ quan trọng** từ nhánh `duy1` của Duy:
  - `src/gateway/gateway.cpp`, `src/gateway/uav_manager.h`: thêm `seedProxyEndpoint()` tự rebind địa chỉ Proxy khi `sourceEpoch` tăng / restart.
  - `src/central/central.cpp`: đọc đúng `getTargetSystem(msg)` thay vì hardcode `1`, siết kiểm tra `isRegisteredSender()`.
  - `src/central/hysteresis_filter.h`: bỏ điều kiện cứng `sequence + 1` tránh reset TTT khi rớt 1 gói UDP.
  - `src/central/saw_handover.h`, `src/central/topsis_handover.h`: fallback `rtSec = 10.0` khi UAV đứng yên và `continue` khi trạm phụ chưa đồng bộ.
- Biên dịch lại `bin/central.exe` và `bin/gateway.exe` bằng cờ **`-static`** (fix lỗi thiếu `libwinpthread-1.dll` dưới Wine trên Ubuntu).
- Gộp kiến trúc **Bước 0 (Bay SITL lấy CSV) + Phần 1–3 (10 biểu đồ 200 seed)** của Duy cùng toàn bộ tính năng của Trung: chạy mượt trên **Ubuntu + Wine**, giữ **nút đổi thuật toán live trên `Network Monitoring`**, bổ sung **Bản đồ 2D lộ trình (`K1–K4` + 12 tòa nhà)** và **Phần 4 (Ablation Study 200 seed)**.

### 1.3. Thu thập đủ 7 file CSV bay PX4 SITL thật (`recordings/`)
- Đã có đủ **7/7 vết bay thật**:
  - `K1_2ms.csv`, `K1_5ms.csv`, `K1_10ms.csv` (bay xuyên vùng giao `A → B`)
  - `K2_2ms.csv` (dao động quanh đường trung trực `x = 30 m`)
  - `K3_2ms.csv`, `K3_5ms.csv`, `K3_10ms.csv` (bay lướt vùng giao 3 trạm `A → C → B` tại `y = -15 m` kèm Dynamic 3D Ray–AABB NLoS `-15 dB`)
- Đồng bộ ngưỡng thời gian lưu trú $T_{\text{skip}} = T_{\min,\text{alt}} = RT_{\text{ref}} = 6.0\text{ s}$ sau khi kiểm tra quỹ đạo bay thật `K3_5ms.csv`.
- Tạo và đẩy nhánh **`Trung1`** sạch lên GitHub (`https://github.com/Duy-OC/pbl3-project/tree/Trung1`, nằm ngay trên nền `origin/duy1` `33d7cbf`, không conflict).

---

## 2. Phân tích chiến lược, phản biện & chốt thuật toán đề xuất `ARTS-SAW`

### 2.1. Tại sao chốt `ARTS-SAW` thay vì `ARTS-TOPSIS`?
- **Tên đầy đủ:** **`ARTS-SAW`** — *Adaptive Residence-Time & Skip-enabled Simple Additive Weighting* gồm **3 tầng thống nhất**:
  1. **Tầng 1 — Fixed-Bound SAW (3 tiêu chí $\text{RSSI}_{\text{L3}}\text{ có 3D NLoS},\; RT,\; 1 - L$, trọng số đều $w = (\tfrac{1}{3}, \tfrac{1}{3}, \tfrac{1}{3})$):** chuẩn hóa biên vật lý cố định, mượt, $O(N)$.
  2. **Tầng 2 — Load-Aware Skip Handover:** chiết khấu $RT_{\text{eff}} = RT(1 - 0.5 L)$ với $T_{\text{skip}} = 6.0\text{ s}$, nhảy cóc trực tiếp `A → B` (`skip_to_alt`), giữ tạm trạm cũ (`hold_and_skip`) kèm chốt an toàn `safe_stay_s = 0.8 s` (chống `Unsafe Skip`).
  3. **Tầng 3 — Hysteresis + `RT-Adaptive TTT`:** lấy $(H, TTT_{\text{base}})$ nền từ bước quét 200 seed rồi co giãn $TTT_{\text{eff}}(t) = \text{clip}(TTT_{\text{base}} \cdot RT_{\text{curr}}(t)/6.0,\; 100,\; 640)\text{ ms}$ theo thời gian lưu còn lại (chỉ cần $(x,y,v_x,v_y)$ 10 Hz từ MAVLink, **không cần biết trước waypoint**).
- **Lý do toán học & thực nghiệm chọn SAW thay vì TOPSIS:**
  - Khi kiểm thử công bằng cùng 3 tiêu chí và cùng trọng số $w = (\tfrac{1}{3}, \tfrac{1}{3}, \tfrac{1}{3})$, **TOPSIS** sử dụng chuẩn hóa tương đối PIS/NIS nên bị **méo thang đo theo số trạm khả dụng $m$ (*scale distortion across $m$*)**: ngưỡng $H_{\text{score}}$ đủ lớn để chặn ping-pong ở vùng giao $m = 2$ (K2) lại gây vỡ **RLF 3–5%** khi sang $m = 3$ có trạm ngoại lai quá tải (K4).
  - Ngược lại, **Fixed-Bound SAW** bất biến theo số trạm $m \in \{2, 3\}$, nên **1 cấu hình `ARTS-SAW` duy nhất** giữ an toàn trên mọi kịch bản và tốc độ.

### 2.2. Phản biện bản kế hoạch 8 phần của GPT
- **Bác bỏ** kế hoạch `P1–P8` (6 map mới `M0–M5` với 4 Gateway, 40 biểu đồ, thêm `Adaptive Hysteresis` 5 siêu tham số, chỉ chạy 3 seed) vì phình to, tách rời kiến trúc 3 Gateway + map đô thị 3D `map_PBL3.sdf` và dư thừa độ phức tạp.
- **Chắt lọc 3 ý tốt từ phản biện:** (1) phân biệt rõ 2 tầng kiểm chứng (*200-seed Trace-Driven Monte Carlo* vs *End-to-End SITL Verification*), (2) bổ sung kiểm chứng an toàn `Unsafe Skip = 0%`, (3) liệt kê bảng unit test biên trong báo cáo.

---

## 3. Kết quả kiểm toán độc lập (Subagent IEEE Reviewer) & Gói vá chuẩn IEEE

Subagent phản biện độc lập đã soi toàn bộ mã nguồn và chỉ ra **5 điểm bắt buộc vá** để đạt chuẩn nộp hội nghị IEEE (đang thực hiện ngay trong phiên này):
1. **Đồng bộ C++ `udp_proxy.exe` ↔ JS `sim_engine.js`:** chuyển chu kỳ báo cáo metric C++ từ `500 ms` (2 Hz) về **`100 ms` (10 Hz)** và cài đặt đủ **Gudmundson correlated shadowing + measurement noise + rounding + lọc 3GPP L3 ($a = 0.5$)** trong `src/proxy/rssi_model.h` & `udp_proxy.cpp` đúng theo `config/proxy.json`.
2. **Xóa bias tải giả lập bất đối xứng** (`A=0.28, B=0.12, +0.08*serving`) trong `sim_engine.js` để khớp tải đồng nhất C++ (`0.0` khi không bơm quá tải).
3. **Mở rộng thang quét `H_score` công bằng cho TOPSIS** (`[0..0.60]`) và bổ sung cả **`TOPSIS (tuned)`** lẫn **`ARTS-TOPSIS`** vào Phần 4 Ablation Study để chứng minh khách quan hiện tượng *scale-distortion* của TOPSIS ở K4 thay vì so sánh thiên vị.
4. **Nâng cấp kiểm định thống kê & dữ liệu:** thay paired t-test bằng **McNemar's test** (cho `RLF` nhị phân) và **Wilcoxon signed-rank** (cho `PP / HO / Overload / Delay`), sử dụng đầy đủ cả **`K3_10ms.csv`**, dọn thư mục tạm `_tmp_*`, chạy lại toàn bộ `study_results.json`.
5. **Chuẩn hóa tài liệu công thức (`docs/cong_thuc_va_trich_dan_handover.md`):** sửa Eq. (25) cho `RLF`, sửa số tham chiếu phương trình và ghi minh bạch bước *arc-length speed-normalized resampling* của K1/K3.

---

## 4. Dàn ý bài báo chuẩn IEEE (7 trang · 5 Hình + 4 Bảng)
- **Tiêu đề gợi ý:** *ARTS-SAW: Adaptive Residence-Time and Load-Aware Skip Handover for Multi-Gateway UAV Telemetry in 3D Urban Environments*
- **Section I–II:** Giới thiệu & Tổng quan (**Table I**).
- **Section III:** Kiến trúc testbed PX4 SITL–Proxy–Gateways–Central & mô hình kênh 3D Ray–AABB NLoS (**Fig. 1**).
- **Section IV:** Thuật toán **`ARTS-SAW`** + phân tích *Scale-Invariance* (SAW vs TOPSIS) + **Algorithm 1** ($O(N)$).
- **Section V:** Thực nghiệm (**Table II** tham số, **Fig. 2** Heatmap công bằng, **Fig. 3** *Scale-Inconsistency* TOPSIS vs SAW, **Table III** Ablation Study 200 seed + McNemar/Wilcoxon, **Fig. 4** chuỗi nhảy cóc K3/K4, **Fig. 5** độ nhạy tốc độ 2/5/10 m/s, **Table IV** xác thực End-to-End C++ SITL).
- **Section VI & References:** Kết luận, giới hạn & 15–20 trích dẫn IEEE.

---

## 5. Bộ số liệu cuối cùng sau Gói vá chuẩn phản biện IEEE (200 seed · 100% CSV SITL thật · Zero bias)

- **Đồng bộ C++ ↔ JS đã hoàn tất:** `src/proxy/rssi_model.h` + `udp_proxy.cpp` đã cài đủ Gudmundson shadowing ($d_{\text{corr}} = 5\text{ m}$) + nhiễu đo ($1.5\text{ dB}$) + làm tròn ($1.0\text{ dB}$) + lọc 3GPP Layer-3 ($a = 0.5$) ở chu kỳ **`100 ms` (10 Hz)**, đã build lại `bin/udp_proxy.exe` (`-static`) và pass unit test C++ dưới Wine.
- **Công bằng tuyệt đối:** bỏ tải giả lập bất đối xứng (tải nền đồng nhất `0.0` khớp C++), dùng đúng 3 tiêu chí `(RSSI, RT, Load)` trọng số `(1/3, 1/3, 1/3)`, quét `H_score` công bằng theo miền tự nhiên (`SAW: [0..0.12]`, `TOPSIS: [0..0.60]`), dùng **McNemar's test** (RLF) và **Wilcoxon signed-rank** (PP, HO, Delay, Overload).

### Vùng an toàn Heatmap (`RLF ≤ 20%, PP ≤ 3/phút`, 42 ô)
- **SAW:** **`39 / 42 ô`** *(điểm khuyến nghị: `H_score = 0.06`, `TTT = 300 ms` — rộng hơn gấp đôi TOPSIS)*
- **TOPSIS (thang công bằng):** `19 / 42 ô` *(`H_score = 0.40`, `TTT = 400 ms`)*
- **RSSI:** `2 / 42 ô` *(`H = 2 dB`, `TTT = 100 ms`)*

### Bảng Ablation Study (200 seed · 100% CSV SITL thật: K1, K2, K3 5 & 10 m/s, K4)

| Phương pháp | K1 · 10 m/s RLF | K1 · 10 m/s Trễ HO | K2 · 2 m/s PP (/phút) | K3 · 5 m/s HO (Skip C) | K3 · 10 m/s HO (Skip C · RLF) | K4 · C=85% RLF / Nghẽn |
|---|---:|---:|---:|---|---|---|
| **RSSI (Cố định)** | `20.0%` | `307.1 ms` | `1.97` | `2.13` (`43.0%`) | `1.73` (`52.0%` · `RLF 48%`) | `27.5%` / `9.52%` |
| **TOPSIS (Tuned)** | `0.0%` | `433.7 ms` | `0.69` | `1.46` (`54.5%`) | `1.17` (`83.5%` · `0%`) | `0.0%` / `0.00%` |
| **ARTS-TOPSIS** | `0.0%` | `228.3 ms` | `0.17` | `1.00` (`100%`) | `1.00` (`100%` · `0%`) | `0.0%` / `0.00%` |
| **SAW (Cố định)** | `0.0%` | `334.6 ms` | `0.00` | `1.13` (`87.0%`) | `1.00` (`99.5%` · `0%`) | `0.0%` / `0.00%` |
| **SAW + Skip** | `0.0%` | `334.6 ms` | `0.00` | `1.00` (`100%`) | `1.00` (`100%` · `0%`) | `0.0%` / `0.00%` |
| **`ARTS-SAW` (Đề xuất)** | **`0.0%`** | **`134.2 ms` (-60%)** | **`0.00`** | **`1.00` (`100%`)** | **`1.00` (`100%` · `0%`)** | **`0.0%` / `0.00%`** |

- **Kiểm định phi tham số (200 seed):** McNemar RLF K1 (`ARTS-SAW` vs `RSSI`): **$p < 0.001$**; Wilcoxon Trễ HO K1 (`ARTS-SAW` vs `SAW`): **$p < 0.001$**; Wilcoxon HO K3 (`ARTS-SAW` vs `SAW`): **$p < 0.001$**; Wilcoxon Nghẽn K4 (`ARTS-SAW` vs `RSSI`): **$p < 0.001$**.
