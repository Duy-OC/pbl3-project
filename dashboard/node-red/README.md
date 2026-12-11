# Theo dõi UAV PX4 trong Gazebo

Flow vẽ ba vùng phủ của `map_PBL3` và nhận mẫu vị trí JSON qua UDP 9871. Có thể cấp dữ liệu tổng hợp để kiểm tra giao diện. Proxy hiện ghi vị trí ra terminal.

## 1. Build proxy trên Windows

Chạy từ thư mục gốc dự án. Script tìm GCC 7 trở lên trong PATH để dùng thư viện chuẩn C++17. Trên máy hiện tại, script bỏ qua MinGW 6.3 và chọn MinGW-w64 13.2.

```bat
scripts\build_udp_proxy.bat
```

Nếu gateway chưa được build, chạy `build.bat` trong CMD.

## 2. Chạy gateway và proxy

Chạy theo mục [Chạy cấu hình ba gateway](../../README.md#chạy-cấu-hình-ba-gateway). Tùy chọn `--gateway A` của Proxy chọn gateway ban đầu. Dùng địa chỉ IPv4 dạng số. Proxy tìm `coverage.zones_file` tương đối với thư mục chứa tệp truyền vào `--config`.

Proxy chốt một cặp IP:cổng PX4 từ datagram đầu tiên cho đến khi khởi động lại. SYSID chỉ lọc phép theo dõi vị trí từ endpoint đó. Proxy vẫn chuyển tiếp nguyên datagram MAVLink hai chiều.

## 3. Mở PX4 SITL và Gazebo

Mở Gazebo và PX4 theo mục [Chạy world map_PBL3](../../docs/udp_proxy.md#chạy-world-map_pbl3), rồi lấy mẫu hiệu chỉnh cho vị trí spawn thực tế.

## 4. Định tuyến MAVLink tới proxy

Trong console PX4, chạy `mavlink status` trước để xem cổng UDP local, IP đích và cổng đích. Dùng instance đang gửi tới IP Windows có thể truy cập từ SITL và cổng đích `14600`. Có thể xem IPv4 Windows bằng `ipconfig`. Nếu instance dành cho đường proxy đang gửi sai đích, sửa cấu hình khởi động của chính instance đó hoặc dừng rồi chạy lại instance đó với cổng local cũ. Khi chưa có instance dùng được, chọn một cổng local đang rảnh, ví dụ `14611` nếu đã kiểm tra.

```sh
mavlink start -u 14611 -o 14600 -t WINDOWS_IP -m onboard
mavlink status
```

Thay `WINDOWS_IP` bằng IPv4 thực. Chỉ chạy lệnh `start` khi cần. Nếu PX4 đổi cổng nguồn, khởi động lại proxy để học lại endpoint. [Tham số MAVLink của PX4](https://docs.px4.io/main/en/modules/modules_communication)

## 5. Xác nhận LOCAL_POSITION_NED trên đúng instance

Trong console PX4, dùng cổng **local của instance PX4**, ví dụ `14611`. Lệnh `mavlink status streams` liệt kê stream theo instance trên các bản PX4 có hỗ trợ. Nếu cần bật hoặc chỉnh tần số, yêu cầu 10 Hz trên chính instance này.

```sh
mavlink status streams
mavlink stream -u 14611 -s LOCAL_POSITION_NED -r 10
mavlink status streams
```

Kiểm tra dòng `LOCAL_POSITION_NED` và tốc độ thực nếu có. Trong proxy, `PX4 endpoint:` phải khớp endpoint mong muốn. `forwarded_to_gateway` tăng cho biết có datagram được gửi tới gateway. Khi `N/E/D` có số và `age_ms` nhỏ, proxy đã giải mã được vị trí của đúng SYSID. Nếu chỉ có `NO_POSITION`, kiểm tra SYSID (tham số `MAV_SYS_ID`) và ước lượng local bằng `listener vehicle_local_position`. [Mã nguồn lệnh MAVLink của PX4](https://github.com/PX4/PX4-Autopilot/blob/main/src/modules/mavlink/mavlink_main.cpp)

## 6. Đo và xác nhận phép biến đổi

World `map_PBL3` có trọng lực theo −Z, khai báo hệ ENU và dùng tọa độ Cartesian theo mét. Proxy đang dùng `θ = π/2`. Cần kiểm chứng yaw và gốc local NED của bộ ước lượng bằng mẫu thực của phiên chạy.

Khi UAV đứng yên và ước lượng đã ổn định, ghi một bộ `N, E, D` từ terminal proxy và một bộ `X, Y, Z` tương ứng từ terminal Gazebo:

```sh
gz model -m x500_0 --pose
```

Sau đó so sánh độ dịch chuyển NED và world ở hai hướng ngang độc lập trong cùng phiên. Với hướng ENU dự kiến, tăng E phải tăng X, tăng N phải tăng Y và độ dịch chuyển tính bằng mét phải khớp. Khi đo được một dịch chuyển chủ yếu theo +N, có thể ước lượng `θ = atan2(ΔY, ΔX)` và dùng dịch chuyển thứ hai để kiểm tra chiều +E. Nếu lần đo có cả ΔN và ΔE, góc từ một cặp dịch chuyển có thể tính bằng `atan2(ΔY, ΔX) - atan2(-ΔE, ΔN)`. Kiểm tra dự đoán trên cặp thứ hai trước khi lưu.

Với `θ` đã biết, đặt `c = cos(θ)`, `s = sin(θ)` và lấy cặp mẫu đứng yên để tính:

```text
origin_x = X - c*N - s*E
origin_y = Y - s*N + c*E
origin_z = Z + D - altitude_offset_m
```

Điền `world_origin_of_ned_m` theo thứ tự `[origin_x, origin_y, origin_z]`, `world_yaw_of_ned_rad` bằng `θ` (góc từ +X world tới +North, ngược chiều kim đồng hồ khi nhìn từ +Z). `altitude_offset_m` là hiệu chỉnh Z bổ sung, mặc định 0. Nếu đo trực tiếp cả ba thành phần từ cùng một cặp mẫu, giữ offset bằng 0 vì phần dịch Z đã nằm trong `origin_z`. Công thức proxy dùng là `X = origin_x + c*N + s*E`, `Y = origin_y + s*N - c*E`, `Z = origin_z + altitude_offset_m - D`.

## 7. Bật và xác minh transform

Lưu cấu hình và chạy lại Proxy với `--config`. So X/Y/Z mục `Vi tri World` của bảng `PROXY STATUS` với pose Gazebo ở điểm đứng yên và ở một điểm khác. Khi có mẫu NED mới và phép đổi hợp lệ, trạng thái là `VALID`.

Proxy hủy transform của phiên chạy nếu phát hiện `time_boot_ms` lùi đáng kể. Khi PX4 reboot hoặc estimator reset làm đổi gốc local, kiểm tra lại cặp NED/world và hiệu chỉnh trước khi dùng lại transform. `LOCAL_POSITION_NED` riêng lẻ có thể tiếp tục tăng timestamp sau reset estimator, nên cần phát hiện hoặc xác nhận reset từ PX4. Nếu biết gốc đã đổi, chạy proxy với gốc và yaw để `null` trong lúc đo lại.

## 8. Import flow và mở dashboard

1. Khởi chạy Node-RED. Trong **Manage palette → Install**, cài `@flowfuse/node-red-dashboard` nếu chưa có. [Tài liệu ui-template của FlowFuse](https://dashboard.flowfuse.com/nodes/widgets/ui-template.html)
2. Trong editor chọn **Import → select a file to import**, chọn `flows.json` trong thư mục này rồi **Deploy**. Flow tự tạo tab **PX4 Proxy - Gazebo** và dashboard riêng. Mã trong node **Gazebo UAV position** khớp với `uav_view.vue`.
3. Mở dashboard và gửi mẫu JSON tổng hợp vào UDP 9871 để kiểm tra vị trí. Nếu cổng này đang được dùng, chọn một cổng rảnh cho node UDP và nguồn mẫu. [Dashboard Gazebo cục bộ](http://localhost:1880/px4-dashboard/gazebo)

## 9. Kiểm tra tọa độ

- Trong Gazebo, đối chiếu log Proxy khi UAV đứng yên, dịch chuyển theo hai hướng ngang và đổi độ cao. Với cấu hình hiện tại, mẫu NED quá hạn sau 3.000 ms.
- Trong Node-RED, cấp một chuỗi mẫu tổng hợp hợp lệ. X world dương đi sang phải, Y world dương đi lên, và Z được hiển thị bằng số. Gateway C nằm dưới trục X vì Y world của C âm. Khi ngừng gửi mẫu, giao diện giữ điểm cuối và báo mất cập nhật.
