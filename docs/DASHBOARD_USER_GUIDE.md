# Hướng dẫn dùng Dashboard PBL3

## Cài đặt và Deploy

1. Cài Node.js 22 LTS kèm npm. Mở terminal ở thư mục gốc `pbl3-project` và chạy `npm install -g node-red@4`.
2. Chạy `node-red --settings dashboard/node-red/settings.js`. Cấu hình PBL3 liên kết flow với adapter đọc CSV. Node-RED lắng nghe trên loopback.
3. Mở [Node-RED editor](http://127.0.0.1:1880). Vào **Menu → Manage palette → Install**, tìm và cài `@flowfuse/node-red-dashboard`. Bản đã thử là 1.39.0 của FlowFuse Dashboard 2.0. [Hướng dẫn FlowFuse](https://dashboard.flowfuse.com/)
4. Chọn **Menu → Import → select a file to import** và chọn [flows.json](../dashboard/node-red/flows.json). Import vào workspace, rồi bấm **Deploy**. Nếu có tab PBL3 đã import trước, thay tab cũ bằng tab mới để tránh trùng URL và cấu hình giao diện.
5. Mở [Network Monitoring](http://127.0.0.1:1880/px4-dashboard/monitoring). Dùng sidebar để sang [Algorithm Comparison](http://127.0.0.1:1880/px4-dashboard/research). Khi cổng 1880 đang bận, đặt biến môi trường `PBL3_DASHBOARD_PORT` trước lúc khởi động rồi đổi cổng trên trình duyệt.

Các bước dùng được trên Ubuntu và Windows có Node.js. Giữ terminal Node-RED mở. Dừng bằng Ctrl+C.

## Nạp dữ liệu của phiên mô phỏng đang chạy

Khởi động PX4 SITL/Gazebo, Central, ba Gateway và Proxy theo README. Dashboard đọc từ thư mục `out` của bản sao dự án chứa `settings.js`. Nếu chạy tiến trình với thư mục output riêng, đặt `PBL3_OUT_DIR` cho Node-RED tới thư mục chứa `proxy_metrics`, `central_metrics` và `dashboard-live`.

Trước khi khởi động Central/Proxy, chuẩn bị thư mục log. Các lệnh dưới đây **thay cho** hai lệnh chạy Central và Proxy trong README. Mỗi lệnh chạy tại terminal riêng. Toán tử ghi log tạo tệp mới cho mỗi lần khởi động. Nếu cần lưu phiên cũ, đổi tên log trước khi chạy lệnh.

**Ubuntu**

```bash
mkdir -p out/dashboard-live
wine bin/central.exe --config config/central.json 2>&1 | tee out/dashboard-live/central.log
```

```bash
wine bin/udp_proxy.exe --config config/proxy.json --gateway A 2>&1 | tee out/dashboard-live/proxy.log
```

**Windows CMD**, chạy từ thư mục gốc

```bat
mkdir out\dashboard-live
bin\central.exe --config config\central.json > out\dashboard-live\central.log 2>&1
```

```bat
bin\udp_proxy.exe --config config\proxy.json --gateway A > out\dashboard-live\proxy.log 2>&1
```

Chạy Gateway như bình thường. Kiểm tra instance MAVLink gửi tới Proxy và LOCAL_POSITION_NED có dữ liệu hợp lệ. Proxy tự tạo CSV. Terminal chuyển hướng trên Windows có thể trống vì stdout đã đi vào tệp. [Hướng dẫn chạy mô phỏng PBL3](../README.md#chạy-cấu-hình-ba-gateway)

Với cấu hình mặc định, Dashboard hiện **Central · MDP v3** sau khi có dòng quyết định MDP v3 của SYSID đang theo dõi. Nếu log hiện tại mới xác nhận `mode=mdp`, giao diện hiện **Central · MDP**. Khi vắng log Proxy hoặc Central phù hợp, thuật toán có thể hiện **Unknown** dù các tệp CSV vẫn đang cập nhật. [Handover MDP v3](MDP_V3_REPORT.md)

## Cách đọc từng trang

| Trang | Nguồn và thao tác |
| --- | --- |
| [Network Monitoring](http://127.0.0.1:1880/px4-dashboard/monitoring) | Gateway được Proxy chọn, nguồn thuật toán, trạng thái thành phần và giờ cập nhật. Bản đồ dùng tọa độ world của Proxy và vòng phủ từ `zones.json`. Chọn RSSI, RT, tải, RTT, Probe Loss hoặc SAW để xem tối đa 120 mẫu phiên đang quan sát. Nhật ký lọc theo `Proxy CSV` hoặc `Central ACK`. Hai nguồn có số đếm riêng. |
| [Algorithm Comparison](http://127.0.0.1:1880/px4-dashboard/research) | **Benchmark ngoại tuyến** có bốn phương pháp. Chọn *Toàn bộ*, *Kênh sạch* hoặc *NLoS*, rồi chọn chỉ số. CI 95% hiển thị chênh lệch **MDP v3 trừ đối chứng**. **SITL đã lưu** hiển thị số liệu của hai phương pháp đã bay đối chiếu trong báo cáo MDP v3. |

**Unknown ở Central/Gateway.** Kiểm tra `PBL3_OUT_DIR` và thư mục ghi của từng tiến trình. Dashboard dùng dòng `[Central STATS]` còn mới để đọc `UP/DOWN` hoặc báo cáo Central mới để nhận diện Gateway hoạt động. Thiếu log lẫn báo cáo hợp lệ thì Dashboard giữ Unknown. **Stale** nghĩa là có dữ liệu cũ. Chuỗi thời gian và chấm UAV biến mất khi mẫu Proxy quá hạn.

**N/A ở bảng liên kết.** RT là ước lượng. RTT và Probe Loss lấy từ probe. Tải là `q/Q` theo báo cáo Gateway còn hạn. SAW cần RSSI, RT và tải ghép được với cùng Gateway, SYSID, mốc Proxy và phiên Gateway. Khi vị trí báo `TRANSFORM_NOT_CONFIGURED`, xem [cách hiệu chỉnh NED/world](../dashboard/node-red/README.md#hiệu-chỉnh-ned-sang-world).
