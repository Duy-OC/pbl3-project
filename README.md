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
| **UAV UDP Proxy** (`src/proxy/`) | Nhận MAVLink v2 từ PX4 (`UDP 14600`), chuyển đổi tọa độ `LOCAL_POSITION_NED` → Gazebo ENU, tính che khuất tia 3D qua 12 khối nhà (`L_NLoS = 15 dB`), mô phỏng suy hao & shadowing Gudmundson, theo dõi mất liên kết thuần tín hiệu (`radio_rlf.h`), hỗ trợ **nhân đôi gói có chọn lọc tại mép phủ (`A3-SR`)** kèm khử trùng lệnh chiều lên (`mavlink_dedup.h`), gửi gói đo `ProxyMetricsReport` chu kỳ `100 ms` và chuyển tuyến theo lệnh từ Central. |
| **Ground Gateways A/B/C** (`src/gateway/`) | Ba trạm mặt đất bố trí tam giác đều cạnh `D = 60 m` (`UDP 14560/14561/14562`), kiểm tra CRC khung MAVLink v2, báo tải hàng đợi/heartbeat và chuyển tiếp hai chiều giữa Proxy và Central. |
| **Central Controller** (`src/central/`) | Hợp nhất kết nối từ các Gateway (`UDP 14700`), cung cấp 1 cổng `TCP 5760` duy nhất cho GCS/client, tích hợp **bộ khử trùng MAVLink v2 theo khóa năm thành phần** (`mavlink_dedup.h`, 256 mục / `2.0 s`), thực thi chính sách chuyển giao (**RSSI A3**, **A3-SR**, **SAW**, **TOPSIS**) và **tự động chuyển dự phòng (Automatic Failover)** khi trạm đang phục vụ mất tín hiệu quá `1000 ms`. |
| **Node-RED Dashboard** (`dashboard/node-red/`) | Giám sát trực tuyến vị trí UAV, vùng phủ 3 trạm, RSSI/RT/tải, chuỗi chuyển giao và trạng thái ACK theo thời gian thực. |

---

## 2. Cơ chế kỹ thuật nổi bật

- **Mô hình kênh 3D NLoS động:** Tự động kiểm tra tia 3D từ vị trí UAV đến từng anten Gateway cắt qua 12 hộp bao tòa nhà (`6–22 m`) trong [simulation/worlds/map_PBL3.sdf](simulation/worlds/map_PBL3.sdf) ở tần số `10 Hz` (cộng suy hao `15 dB` khi NLoS), kết hợp shadowing tương quan không gian Gudmundson ($\sigma_{\text{sh}}=3\text{ dB}, d_{\text{corr}}=5\text{ m}$) và lọc Layer-3 ($a=0.5$).
- **Phát hiện mất liên kết thuần tín hiệu (Signal-Only RLF):** Loại bỏ bán kính cứng `40 m`, dùng máy trạng thái hysteresis–counter ($Q_{\text{out}}=-75\text{ dBm}, Q_{\text{in}}=-73\text{ dBm}, N_{310}=3, N_{311}=1$) đồng nhất tuyệt đối giữa C++ và JS (kiểm thử đơn vị `0/1000` sai khác).
- **Nhân đôi gói có chọn lọc (`A3-SR`) & Khử trùng MAVLink v2 hai chiều:** Khi tín hiệu trạm phục vụ xuống dưới $Q_{\text{out}} + D_d$ ($D_d = 3\text{ dB}, H_d = 2\text{ dB}$), Proxy và Central bật nhân đôi có chọn lọc qua trạm tốt thứ hai, kết hợp bộ khử trùng vòng trượt theo khóa `(sysid, compid, seq, msgid, len, FNV1a64(frame))` (`2.0 s` tại Central, `1.5 s` tại Proxy) bảo đảm **0 bản sao trùng lọt tới GCS/PX4**.
- **Tự động phục hồi khi sập Gateway:** Khi Gateway phục vụ gặp sự cố (`SIGKILL` / ngắt nguồn), Central tự động chuyển tuyến sang Gateway dự phòng sau ngưỡng $\tau_{\text{stale}} = 1000\text{ ms}$ (đạt `0.0%` chuyển nhầm ngay cả ở đường trục `80 ms` jitter / `15%` mất gói) và khôi phục hoàn toàn luồng telemetry + điều khiển mà không kích hoạt failsafe PX4.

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
├── docs/                     # Tài liệu hướng dẫn demo & log kiểm chứng giai đoạn đầu
├── results/                  # Kết quả chuẩn hóa (Monte Carlo, 89 chuyến PX4 SITL, bảng truy vết & phản hồi)
├── paper/                    # Bài báo IEEE LaTeX bản Việt/Anh (main_vi.tex, main.tex, figures_vi/, figures_en/, Overleaf zips)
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

### 4.3. Tái lập thí nghiệm & sinh toàn bộ biểu đồ bài báo (1 lệnh)
```bash
# 1. Kiểm thử đơn vị đồng nhất C++ <-> JS (Signal-Only RLF & Residence Time)
node tests/test_radio_rlf_parity.js

# 2. Chạy toàn bộ Monte Carlo, quy hoạch K-GW/D, độ nhạy kênh/ngưỡng/nhiễu và quét failover jitter
node scripts/run_ieee_revision_experiments.js

# 3. Chạy 89 chuyến PX4 SITL thực tế (20 chuyến/chế độ x 2 hành lang 3D NLoS + 9 chuyến sập GW A/B/C)
node scripts/run_sitl_ieee_revision.js --n-nlos 20 --n-failover 3 --only all

# 4. Sinh lại toàn bộ 10 hình (5 Việt + 5 Anh) và bảng truy vết results/traceability_audit.md từ log gốc
python3 scripts/generate_ieee_paper_artifacts.py
```

---

## 5. Tóm tắt kết quả thực nghiệm (5 Bài kiểm thử hệ thống)

Toàn bộ log gốc không ghi đè, bảng đối chiếu số liệu–script–log và bảng phản hồi phản biện được lưu tại [results/traceability_audit.md](results/traceability_audit.md) và [results/response_to_review.md](results/response_to_review.md):

| Bài kiểm thử | Phương pháp | Kết quả chính |
| --- | --- | --- |
| **Kiểm thử 1 — Mở rộng mạng & độ nhạy kênh** | Tối ưu vị trí 1 GW lưới vs. tối ưu tham lam $K \in \{1..6\}$, quét $D \in [40,140]\text{ m}$, quét $\gamma \times L_{\text{b}}$ | 3 GW đều ($D = 60\text{ m}$) đạt **`79.97%`** phủ khả dụng ($1.66\times$ so với 1 GW tối ưu `48.08%`, `100%` phủ hành lang, `69.23%` giao). Tối ưu tham lam đạt `91.22%` ($K=4$) và `98.44%` ($K=6$). |
| **Kiểm thử 2 — Tập độc lập ($N=500$) & Ablation** | 500 quỹ đạo ngẫu nhiên độc lập vị trí GW, hiệu chỉnh gián đoạn theo SITL, kiểm định Holm–Bonferroni | 3 GW với `RSSI A3` giảm mất liên kết từ **`63.4%`** (1 GW tối ưu) xuống **`16.8%`** ($p_{\text{Holm}}<10^{-4}$). **`A3-SR`** giảm tiếp xuống **`14.6%`** ($p_{\text{Holm}}=0.0098$), đạt **`0.0%` mất sóng tránh được** (`0/427`, ngang 3 GW đa tuyến) chỉ với **`11.5%`** gói dư (tiết kiệm **$17.3\times$** so với `200.0%`). |
| **Kiểm thử 3 — Độ nhạy ngưỡng & sai số định vị/bản đồ** | Quét 9 ô $Q_{\text{out}} \times N_{310}$ (tham số đã chốt) và 9 ô $\sigma_{\text{pos}} \in \{0,1.5,3\}\text{ m} \times \sigma_{\text{map}} \in \{0,1,2\}\text{ m}$ | Thứ hạng `A3-SR <= RSSI A3 < RSSI+RT < SAW/TOPSIS << 1 GW` nhất quán trên cả 9 ô ngưỡng; `A3-SR` giữ bất biến hoàn toàn trước sai số định vị $3\text{ m}$ và bản đồ $2\text{ m}$. |
| **Kiểm thử 4 — Bay vòng kín PX4 SITL (LoS & 3D NLoS thật)** | 10 chuyến LoS tham chiếu + **80 chuyến** qua 2 hành lang 3D NLoS thật (nhà `22 m` & `12 m`, 20 chuyến/chế độ) | LoS: PLR `0.00%–0.01%`, `100%` ACK (`549/549`). NLoS thật (che `37.2%` và `33.7%` cửa sổ bay): `A3-SR` chạy thời gian thực với **`5.3%–14.4%`** băng thông dư, **0 gói trùng lọt tới GCS**, ACK `99.2%` (NLoS-Tây) & `88.5%` (NLoS-ĐB). |
| **Kiểm thử 5 — Chuyển dự phòng sập cả 3 Gateway** | Quét $\tau_{\text{stale}} \in \{300..1500\}\text{ ms}$ có jitter/mất gói + **9 chuyến SITL** sập GW A, B, C ở `1000 ms` (đối chiếu 3 chuyến `1500 ms`) | $\tau_{\text{stale}}=1000\text{ ms}$ đạt **`0.0%` chuyển nhầm** ở đường trục xấu (`80 ms`, `15%` mất gói) và phục hồi trên SITL sau **`1155 ± 60 ms`** (nhanh hơn `28%` so với `1500 ms`), `0` gói trùng, `0/9` failsafe. |

---

## 6. Bài báo khoa học & Tài liệu kèm theo

- **Bản tiếng Việt (LaTeX + Overleaf zip):** [paper/main_vi.tex](paper/main_vi.tex) · [paper/overleaf_bundle_vi.zip](paper/overleaf_bundle_vi.zip) · [paper/figures_vi/](paper/figures_vi/)
- **Bản tiếng Anh (LaTeX + Overleaf zip):** [paper/main.tex](paper/main.tex) · [paper/overleaf_bundle.zip](paper/overleaf_bundle.zip) · [paper/figures_en/](paper/figures_en/)
- **Tài liệu tham khảo:** [paper/references.bib](paper/references.bib)
- **Bảng truy vết số liệu & Phản hồi chỉnh sửa:** [results/traceability_audit.md](results/traceability_audit.md) · [results/response_to_review.md](results/response_to_review.md)
- **Hướng dẫn demo Windows / Ubuntu:** [docs/Huong_dan_demo_PBL3_Windows_Ubuntu.docx](docs/Huong_dan_demo_PBL3_Windows_Ubuntu.docx)
