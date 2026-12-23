# PBL3 — Hệ thống Truyền thông Đa Gateway Mở rộng Vùng Kết nối UAV (PX4 SITL & MAVLink v2)

Dự án **PBL3** (Khoa Điện tử – Viễn thông, Trường Đại học Bách khoa – Đại học Đà Nẵng) thiết kế, cài đặt và kiểm chứng một **kiến trúc truyền thông đa Gateway điều phối tập trung** nhằm mở rộng vùng kết nối telemetry và điều khiển (C2) cho UAV sử dụng **PX4 Autopilot** và giao thức **MAVLink v2** trong môi trường đô thị có vật cản 3D (`map_PBL3`).

---

## 1. Kiến trúc hệ thống

Thay vì gắn nhiều bộ thu phát không dây lên UAV hoặc phụ thuộc hạ tầng mạng di động công cộng, hệ thống tách biệt tầng chuyển tiếp và tầng điều phối thông qua 3 thành phần C++ gọn nhẹ:

```mermaid
flowchart LR
    PX["PX4 SITL + Gazebo<br/>(map_PBL3 · 12 tòa nhà 3D)"] <-->|"UDP 14600"| P["UAV UDP Proxy<br/>(udp_proxy.exe)"]
    P <-->|"UDP 14560"| A["Gateway A<br/>(0, 0, 3.6 m)"]
    P <-->|"UDP 14561"| B["Gateway B<br/>(60, 0, 3.6 m)"]
    P <-->|"UDP 14562"| C["Gateway C<br/>(30, -51.96, 3.6 m)"]
    A <-->|"UDP 14700"| CT["Central Controller<br/>(central.exe)<br/>RSSI A3 / SAW / TOPSIS + Failover"]
    B <-->|"UDP 14700"| CT
    C <-->|"UDP 14700"| CT
    CT <-->|"TCP 5760"| GCS["QGroundControl / Mission Client"]
    P -.->|"CSV 10 Hz"| NR["Node-RED Dashboard"]
    CT -.->|"CSV & Logs"| NR
```

| Thành phần | Vai trò chính |
| --- | --- |
| **UAV UDP Proxy** (`src/proxy/`) | Nhận MAVLink v2 từ PX4 (`UDP 14600`), chuyển đổi tọa độ `LOCAL_POSITION_NED` → Gazebo ENU, tính che khuất tia 3D qua 12 khối nhà (`L_NLoS = 15 dB`), mô phỏng suy hao & shadowing Gudmundson, theo dõi mất liên kết thuần tín hiệu (`radio_rlf.h`), gửi gói đo `ProxyMetricsReport` chu kỳ `100 ms` và chuyển tuyến theo lệnh từ Central. |
| **Ground Gateways A/B/C** (`src/gateway/`) | Ba trạm mặt đất bố trí tam giác đều cạnh `D = 60 m` (`UDP 14560/14561/14562`), kiểm tra CRC khung MAVLink v2, báo tải hàng đợi/heartbeat và chuyển tiếp hai chiều giữa Proxy và Central. |
| **Central Controller** (`src/central/`) | Hợp nhất kết nối từ các Gateway (`UDP 14700`), cung cấp 1 cổng `TCP 5760` duy nhất cho GCS/client, áp dụng cơ chế chấp nhận một tuyến hoạt động (`RouteTable`) giúp **0 gói trùng lặp**, thực thi chính sách chuyển giao (**RSSI A3** mặc định; hỗ trợ so sánh **SAW** và **TOPSIS**) và **tự động chuyển dự phòng (Automatic Failover)** khi trạm đang phục vụ mất tín hiệu quá `1500 ms`. |
| **Node-RED Dashboard** (`dashboard/node-red/`) | Giám sát trực tuyến vị trí UAV, vùng phủ 3 trạm, RSSI/RT/tải, chuỗi chuyển giao và trạng thái ACK theo thời gian thực. |

---

## 2. Cơ chế kỹ thuật nổi bật

- **Mô hình kênh 3D NLoS động:** Tự động kiểm tra tia 3D từ vị trí UAV đến từng anten Gateway cắt qua 12 hộp bao tòa nhà (`6–22 m`) trong [simulation/worlds/map_PBL3.sdf](simulation/worlds/map_PBL3.sdf) ở tần số `10 Hz` (cộng suy hao `15 dB` khi NLoS), kết hợp shadowing tương quan không gian Gudmundson ($\sigma_{\text{sh}}=3\text{ dB}, d_{\text{corr}}=5\text{ m}$) và lọc Layer-3 ($a=0.5$).
- **Phát hiện mất liên kết thuần tín hiệu (Signal-Only RLF):** Loại bỏ bán kính cứng `40 m`, dùng máy trạng thái hysteresis–counter ($Q_{\text{out}}=-75\text{ dBm}, Q_{\text{in}}=-73\text{ dBm}, N_{310}=3, N_{311}=1$) đồng nhất tuyệt đối giữa C++ và JS (kiểm thử đơn vị `0/1000` sai khác).
- **Định tuyến 0 trùng lặp & Tự động phục hồi khi chết Gateway:** `RouteTable` chỉ phát telemetry từ đúng Gateway đang xác nhận. Khi Gateway đang phục vụ gặp sự cố (`SIGKILL` / ngắt nguồn), `Gate::selectReference()` tự động chuyển sang bản tin mới nhất từ Gateway dự phòng sau ngưỡng $\tau_{\text{stale}}=1500\text{ ms}$, bỏ qua hysteresis/TTT và khôi phục hoàn toàn luồng telemetry + điều khiển mà không kích hoạt failsafe PX4.

---

## 3. Cấu trúc thư mục

```text
pbl3-project/
├── src/                      # Mã nguồn C++17 (proxy, gateway, central, common)
├── config/                   # Cấu hình JSON (proxy.json, central.json, zones.json, gateways/)
├── simulation/worlds/        # Bản đồ Gazebo 3D đô thị (map_PBL3.sdf)
├── dashboard/node-red/       # Giao diện giám sát Node-RED/FlowFuse & sim_engine.js
├── scripts/                  # Kịch bản bay PX4 SITL, đo 5 System Tests & xuất biểu đồ bài báo
├── recordings/               # Quỹ đạo bay PX4 SITL ghi sẵn (K1, K2, K3)
├── tests/                    # Kiểm thử đơn vị (C++ <-> JS RLF parity, coverage, position tracker)
├── tools/                    # Công cụ kiểm tra phân tích gói & toàn vẹn MAVLink
├── docs/                     # Báo cáo kiểm chứng thực nghiệm & dữ liệu gốc (ketqua/)
├── paper/                    # Bài báo khoa học LaTeX (main.tex, references.bib, 5 hình PDF/PNG)
└── build.bat                 # Script biên dịch trên Windows (MinGW-w64)
```

---

## 4. Hướng dẫn biên dịch & chạy hệ thống

### 4.1. Biên dịch các thành phần C++
Mã nguồn C++ sử dụng Win32/Winsock và liên kết tĩnh (`-static`, không phụ thuộc DLL MinGW ngoài hệ thống), chạy **trực tiếp trên Windows** hoặc qua **Wine** khi đặt chung máy **Ubuntu Linux** với PX4 SITL/Gazebo.

- **Trên Windows (MinGW-w64 / MSYS2):**
  ```bat
  build.bat
  ```
- **Trên Ubuntu Linux (biên dịch chéo MinGW-w64 liên kết tĩnh):**
  ```bash
  x86_64-w64-mingw32-g++ -std=c++17 -O2 -static -static-libgcc -static-libstdc++ -Isrc -Ithird_party/mavlink/common src/proxy/udp_proxy.cpp -o bin/udp_proxy.exe -lws2_32
  x86_64-w64-mingw32-g++ -std=c++17 -O2 -static -static-libgcc -static-libstdc++ -Isrc -Ithird_party/mavlink/common src/gateway/gateway.cpp -o bin/gateway.exe -lws2_32
  x86_64-w64-mingw32-g++ -std=c++17 -O2 -static -static-libgcc -static-libstdc++ -Isrc -Ithird_party/mavlink/common src/central/central.cpp -o bin/central.exe -lws2_32
  ```

### 4.2. Chạy giám sát trực tiếp với PX4 SITL + QGroundControl / Node-RED
1. **Khởi động PX4 SITL với bản đồ `map_PBL3`** (trên Ubuntu/WSL2):
   ```bash
   cd ~/PX4-Autopilot
   PX4_GZ_WORLD=map_PBL3 make px4_sitl gz_x500
   ```
2. **Khởi chạy Central, 3 Gateway và Proxy** (trên Windows chạy trực tiếp `bin\*.exe`; trên Linux thêm `wine` phía trước):
   ```bash
   # Terminal 1: Central (chính sách mặc định cấu hình trong config/central.json)
   bin/central.exe config/central.json

   # Terminal 2-4: Ba trạm Gateway A, B, C
   bin/gateway.exe config/gateways/gateway_a.json
   bin/gateway.exe config/gateways/gateway_b.json
   bin/gateway.exe config/gateways/gateway_c.json

   # Terminal 5: UAV UDP Proxy
   bin/udp_proxy.exe config/proxy.json
   ```
3. **Kết nối GCS / Dashboard:**
   - **QGroundControl:** Tạo Comm Link kiểu **TCP**, địa chỉ `127.0.0.1`, cổng `5760`.
   - **Node-RED Dashboard:** Chạy `node-red --settings dashboard/node-red/settings.js`, import `dashboard/node-red/flows.json`, mở `http://127.0.0.1:1880/px4-dashboard/monitoring`.

### 4.3. Tái lập kiểm thử & xuất biểu đồ bài báo
```bash
# 1. Kiểm thử đơn vị đồng nhất C++ <-> JS (Signal-Only RLF & Residence Time)
node tests/test_radio_rlf_parity.js

# 2. Test 1: 1 GW vs 3 GW, độ nhạy ngưỡng, nhiễu định vị & so sánh mù 500 hành lang (T4_mapPBL3)
node scripts/run_step_experiments.js --step a
node scripts/run_step_experiments.js --step b
node scripts/run_step_experiments.js --step c

# 3. Test 5: Khả năng mở rộng vùng phủ 3D NLoS theo số trạm K và khoảng cách D
node scripts/run_test5_scalability.js

# 4. Tests 2, 3 & 4: 13 chuyến bay PX4 SITL khép kín (yêu cầu PX4 SITL đang chạy)
node scripts/run_sitl_system_tests.js

# 5. Xuất lại toàn bộ 5 biểu đồ vector PDF/PNG cho bài báo từ dữ liệu chứng thực
python3 scripts/export_paper_figures.py
```

---

## 5. Tóm tắt kết quả thực nghiệm (5 System Tests)

Toàn bộ dữ liệu gốc được lưu không ghi đè tại [docs/ketqua/handover/](docs/ketqua/handover/README.md) và tổng hợp chi tiết trong [docs/bao_cao_kiem_chung_thuc_nghiem_step_abc.md](docs/bao_cao_kiem_chung_thuc_nghiem_step_abc.md):

| Bài kiểm thử | Phương pháp | Kết quả chính |
| --- | --- | --- |
| **Test 1 — Mở rộng vùng phủ & So sánh chính sách** | Mô hình 3D NLoS + 500 hành lang mù `T4_mapPBL3` (RLF thuần tín hiệu + nhiễu định vị `1.5 m`) | 3 GW mở rộng vùng phủ 2D gấp **`1.96×`** (`40.86% → 79.97%`), giảm RLF từ **`92.8%`** (1 GW) xuống **`3.4%`** (`RSSI A3` mặc định) và tăng Uptime từ **`77.95%`** lên **`98.24%–98.96%`** ($p_{\text{Holm}} < 10^{-4}$). `RSSI+RT` cân bằng (`6.2%` RLF, `1.83` HO), `SAW` ít HO/ping-pong nhất (`1.25` HO, `0.43` PP/phút) nhưng RLF cao hơn (`12.8%`). |
| **Test 2 — Liên tục telemetry & gói trùng** | 10 chuyến PX4 SITL thật (`5` `RSSI A3` + `5` `SAW`, `16,868` khung MAVLink v2 thô) | PLR thực tế **`0.00%–0.01%`** (`0/8,477` trên `SAW`; `1/8,391` trên `RSSI A3`), **`0` gói trùng lặp**, khoảng trống tối đa **`97.0–97.1 ms`**, `0/10` RLF. |
| **Test 3 — Độ tin cậy lệnh điều khiển uplink** | Bơm lệnh `MAV_CMD_DO_CHANGE_SPEED` tần số `2 Hz` xuyên suốt 10 chuyến SITL | Tỷ lệ nhận `COMMAND_ACK` đạt **`100.0%`** (**`549/549`** lệnh), độ trễ RTT trung bình **`54.1–56.1 ms`**. |
| **Test 4 — Phục hồi khi Gateway sập giữa chuyến** | 3 chuyến PX4 SITL thật, `SIGKILL gateway_a` khi UAV đang bay tại `x = 22 m` | Tự động chuyển sang Gateway dự phòng sau **`1607 ± 69 ms`** (gián đoạn telemetry **`1499 ± 75 ms`**), `0` gói trùng, **`93.6%`** ACK (`131/140`, chỉ mất đúng 3 lệnh trong cửa sổ sự cố `1.5 s` rồi phục hồi `100%`), `3/3` hoàn thành nhiệm vụ an toàn. |
| **Test 5 — Khả năng mở rộng số trạm & khoảng cách** | Quét 3D NLoS với $K \in \{1..6\}$ và khoảng cách $D \in [40, 140]\text{ m}$ | Phủ sóng tăng từ **`40.86%`** (`1 GW`) lên **`79.97%`** (`3 GW`) và **`93.97%`** (`6 GW`). Ở `D = 60 m`, hành lang liên trạm phủ **`100%`** với vùng chồng lấn **`70.30%`** ($\min\text{RSSI} = -69.74\text{ dBm}$); tại $D \ge 120\text{ m}$ vùng chồng lấn về `0%` và xuất hiện điểm mù. |

---

## 6. Bài báo khoa học & Tài liệu kèm theo

- **Mã nguồn bài báo LaTeX (2 cột IEEE):** [paper/main.tex](paper/main.tex) · [paper/references.bib](paper/references.bib) · [paper/figures/](paper/figures/)
- **Gói tải trực tiếp lên Overleaf:** [paper/overleaf_bundle.zip](paper/overleaf_bundle.zip)
- **Báo cáo số liệu chi tiết:** [docs/bao_cao_kiem_chung_thuc_nghiem_step_abc.md](docs/bao_cao_kiem_chung_thuc_nghiem_step_abc.md)
- **Hướng dẫn demo Windows / Ubuntu:** [docs/Huong_dan_demo_PBL3_Windows_Ubuntu.docx](docs/Huong_dan_demo_PBL3_Windows_Ubuntu.docx)
- **Lịch sử kiểm thử tích hợp theo giai đoạn:** [docs/TRINH_TU_KIEM_THU_THEO_ISSUE.md](docs/TRINH_TU_KIEM_THU_THEO_ISSUE.md) · [docs/ketqua/README.md](docs/ketqua/README.md)
