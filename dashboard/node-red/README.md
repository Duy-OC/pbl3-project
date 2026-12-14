# PBL3 · Node-RED và FlowFuse Dashboard 2.0

Dùng [hướng dẫn cài đặt và chạy](../../docs/DASHBOARD_USER_GUIDE.md). Bản đồ đọc vòng phủ và vị trí Gateway từ `config/zones.json`. Tọa độ XYZ đến từ CSV của Proxy sau khi transform hợp lệ.

## Hiệu chỉnh NED sang world

Trong cùng phiên mô phỏng, lấy N/E/D từ Proxy và pose world X/Y/Z bằng `gz model -m x500_0 --pose`. Đối chiếu hai hướng dịch chuyển độc lập trong các bản ghi có sẵn. Với cấu hình hiện tại, góc từ +X world đến +North là θ = π/2. Với c = cos(θ) và s = sin(θ), phép đổi của Proxy là X = origin_x + cN + sE, Y = origin_y + sN − cE, Z = origin_z + altitude_offset_m − D. Khi cần hiệu chỉnh, tính origin_x = X − cN − sE, origin_y = Y − sN + cE và origin_z = Z + D − altitude_offset_m. Gốc NED đổi sau khi khởi động lại estimator thì cần đối chiếu lại. [PX4 và Gateway theo cấu hình dự án](../../docs/udp_proxy.md)

## Chỉnh giao diện

`uav_view.vue` là trang Network Monitoring, gồm bản đồ, trạng thái nguồn, bảng chất lượng và nhật ký. `templates/research.vue` là trang Algorithm Comparison. Hai trang dùng CSS chung tại `templates/noc.css`. Sau khi chỉnh nguồn, chạy `node dashboard/node-red/build-flow.js` để cập nhật `flows.json` và import lại hoặc Deploy trong Node-RED. [Tài liệu ui-template của FlowFuse](https://dashboard.flowfuse.com/nodes/widgets/ui-template)
