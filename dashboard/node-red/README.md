# PBL3 · Node-RED và FlowFuse Dashboard 2.0

Dùng [hướng dẫn chạy dự án](../../README.md#chạy-cấu-hình-ba-gateway). Bản đồ đọc vòng phủ và vị trí Gateway từ `config/zones.json`. Tọa độ XYZ đến từ CSV của Proxy sau khi transform hợp lệ.

## Hiệu chỉnh NED sang world

Trong cùng phiên mô phỏng, lấy N/E/D từ Proxy và pose world X/Y/Z bằng `gz model -m x500_0 --pose`. Đối chiếu hai hướng dịch chuyển độc lập trong các bản ghi có sẵn. Với cấu hình hiện tại, góc từ +X world đến +North là θ = π/2. Với c = cos(θ) và s = sin(θ), phép đổi của Proxy là X = origin_x + cN + sE, Y = origin_y + sN − cE, Z = origin_z + altitude_offset_m − D. Khi cần hiệu chỉnh, tính origin_x = X − cN − sE, origin_y = Y − sN + cE và origin_z = Z + D − altitude_offset_m. Gốc NED đổi sau khi khởi động lại estimator thì cần đối chiếu lại. Xem thêm [hướng dẫn cấu hình](../../README.md).

## Chỉnh giao diện & Đo tự động

- `uav_view.vue` là trang **Network Monitoring**, gồm bản đồ, trạng thái nguồn, bảng chất lượng và nhật ký.
- `templates/research.vue` là trang **Algorithm Comparison** (so sánh **RSSI · SAW · TOPSIS** qua 200 seed, quét `H`/`TTT`, Heatmap vùng an toàn với 10 hình chính thức ở Phần 1–2 và 2 biểu đồ tóm tắt ở Phần 3, lưu kết quả tại `docs/ketqua/handover/study_results.json`).
- Hai trang dùng CSS chung tại `templates/noc.css`. Sau khi chỉnh nguồn, chạy `node dashboard/node-red/build-flow.js` để cập nhật `flows.json` và import lại hoặc Deploy trong Node-RED.

### Lưu ý khi bấm **Bay lấy CSV** (Bước 0)
Khi bấm các nút **Bay lấy CSV** trên trang `Algorithm Comparison`, `handover_runner.js` tự động khởi chạy `bin/udp_proxy.exe` (UDP `14600`), `bin/central.exe` (UDP `14700`, TCP `5760`) và `scripts/fly_mission.py`, nhưng **không tự chạy `bin/gateway.exe`**. Vì vậy trước khi bấm bay:
1. Mở sẵn **PX4 SITL + Gazebo** (stream MAVLink tới UDP `14600`).
2. Mở sẵn **3 Gateway A, B, C** (`bin/gateway.exe --config config/gateways/gateway_a.json`, `gateway_b.json`, `gateway_c.json`).
3. **Không** chạy tay `udp_proxy.exe` hay `central.exe` để tránh trùng cổng.
