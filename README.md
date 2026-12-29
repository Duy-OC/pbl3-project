# PBL3 — Hệ thống Truyền thông Đa Gateway & Nghiên cứu Chuyển giao UAV (PX4 SITL)

Kiến trúc chuyển tiếp MAVLink v2 đa Gateway điều phối tập trung (C++17) kết hợp mô phỏng môi trường vô tuyến trên UAV Proxy (`RSSI`, `RT`, shadowing Gudmundson, lọc L3, 3D NLoS 12 tòa nhà) để nghiên cứu và so sánh các chính sách chuyển giao (**RSSI**, **SAW**, **TOPSIS**, và mở rộng **Adaptive**).

## 1. Cấu trúc dự án

```text
pbl3-project/
├── src/                      # Mã nguồn C++17 (proxy, gateway, central, common, client)
│   ├── proxy/                # UAV UDP Proxy: mô hình RSSI, 3D NLoS, RT, RLF, Probe, CSV 10 Hz
│   ├── gateway/              # Ground Gateway A/B/C: chuyển tiếp UDP & báo tải hàng đợi
│   ├── central/              # Central Controller: RSSI, SAW, TOPSIS, Hysteresis/Adaptive TTT
│   └── common/               # Envelope, JSON config, MAVLink codec, Network
├── bin/                      # Binary biên dịch tĩnh (central.exe, gateway.exe, udp_proxy.exe)
├── config/                   # central.json, proxy.json, zones.json, gateways/gateway_{a,b,c}.json
├── simulation/worlds/        # Bản đồ 3D Gazebo (map_PBL3.sdf, 12 tòa nhà)
├── dashboard/node-red/       # Giao diện Node-RED Network Monitoring (chỉ dùng để quan sát)
├── scripts/                  # demo_start.sh, fly_mission.py, calibrate_proxy_position.py
├── tests/                    # Kiểm thử đơn vị cốt lõi (position_tracker, proxy_coverage, radio_rlf)
└── third_party/              # Thư viện header MAVLink v2
```

## 2. Biên dịch lại C++ (khi chỉnh metric hoặc thuật toán handover)

**Trên Ubuntu Linux (MinGW-w64):**
```bash
FLAGS="-std=c++17 -O2 -iquote src/common -iquote src/gateway -static -static-libgcc -static-libstdc++"
x86_64-w64-mingw32-g++ $FLAGS -Isrc -Ithird_party/mavlink/common src/proxy/udp_proxy.cpp -o bin/udp_proxy.exe -lws2_32
x86_64-w64-mingw32-g++ $FLAGS -Isrc -Ithird_party/mavlink/common src/gateway/gateway.cpp -o bin/gateway.exe -lws2_32
x86_64-w64-mingw32-g++ $FLAGS -Isrc -Ithird_party/mavlink/common src/central/central.cpp -o bin/central.exe -lws2_32
```

**Trên Windows (MinGW-w64):** chạy `build.bat` và `scripts\build_udp_proxy.bat`.

## 3. Chạy hệ thống & Quan sát trên Dashboard

1. **Khởi động PX4 SITL + Gazebo (`map_PBL3`):**
   ```bash
   cd ~/PX4-Autopilot
   GZ_IP=127.0.0.1 QT_QPA_PLATFORM=xcb PX4_GZ_WORLD=map_PBL3 PX4_GZ_MODEL_POSE="0,0,1,0,0,0" make px4_sitl gz_x500
   ```
   Lên dấu nhắc `pxh>` thì nối MAVLink sang Proxy:
   ```bash
   mavlink start -u 14611 -o 14600 -t 127.0.0.1 -m onboard
   mavlink stream -u 14611 -s LOCAL_POSITION_NED -r 5
   ```

2. **Chạy Central + 3 Gateway + Proxy:**
   ```bash
   cd ~/pbl3-project
   ./scripts/demo_start.sh rssi      # hoặc saw / topsis; dừng bằng: ./scripts/demo_start.sh stop
   ```

3. **Mở Node-RED Dashboard (quan sát trực tiếp):**
   ```bash
   cd ~/pbl3-project
   node-red --settings dashboard/node-red/settings.js dashboard/node-red/flows.json
   ```
   Truy cập `http://127.0.0.1:1880/px4-dashboard/monitoring`. Kết nối QGroundControl qua **TCP `127.0.0.1:5760`**.
