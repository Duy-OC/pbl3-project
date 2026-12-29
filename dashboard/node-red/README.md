# PBL3 · Node-RED Live Monitoring Dashboard

Giao diện quan sát thời gian thực cho hệ thống UAV đa Gateway (`PX4 SITL → UDP Proxy → Gateway A/B/C → Central → GCS`).

## Cách mở
```bash
cd ~/pbl3-project
node-red --settings dashboard/node-red/settings.js dashboard/node-red/flows.json
```
Mở trình duyệt tại `http://127.0.0.1:1880/px4-dashboard/monitoring`.

## Chức năng chính
- Bản đồ 2D (ENU) hiển thị vùng phủ 3 Gateway, 12 tòa nhà từ `simulation/worlds/map_PBL3.sdf`, vị trí và quỹ đạo UAV.
- Bảng chất lượng liên kết thời gian thực (`LoS/NLoS`, `RSSI`, `RT`, `Tải`, `RTT`, `Probe Loss`, `SAW`) và biểu đồ diễn biến theo thời gian.
- Chọn chế độ chuyển giao (`RSSI`, `SAW`, `TOPSIS`, bật/tắt `Adaptive`) **chỉ khi UAV đứng yên trên mặt đất** (tự khóa khi `z > 1.5 m` hoặc `v > 0.45 m/s`).
- Nhật ký sự kiện chuyển giao (`Proxy CSV` & `Central ACK`).

Sau khi sửa `uav_view.vue` hoặc `templates/noc.css`, chạy lại:
```bash
node dashboard/node-red/build-flow.js
```
