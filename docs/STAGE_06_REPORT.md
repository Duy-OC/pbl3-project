# Giai đoạn 6 · Giám sát PX4 SITL với Node-RED và FlowFuse Dashboard 2.0

Báo cáo này lưu nghiệm thu bản năm trang ban đầu. Bản hiện tại dùng hai trang và được kiểm thử riêng trên Firefox. [Cách sử dụng](DASHBOARD_USER_GUIDE.md) · [Kết quả và ảnh bản hiện tại](DASHBOARD_TEST_REPORT.md)

**Nghiệm thu 14/12/2026.** Năm trang chỉ đọc chạy trên FlowFuse. Kiểm chứng Live Monitoring bằng một phiên Gazebo/PX4 SITL thật với Proxy, Central và ba Gateway. Phạm vi đã nghiệm thu là phiên đứng yên và trạng thái quá hạn sau khi dừng nguồn. Chuyển vùng và giao dịch ACK trên một quỹ đạo SITL mới còn **NOT RUN**.

| Trang | Nội dung | Ảnh thật |
| --- | --- | --- |
| System Overview | SYSID, trạng thái các tiến trình, trạm phục vụ ở Proxy và thuật toán Central · RSSI | [Tổng quan](screenshots/overview.png) |
| Network Map | Chấm UAV theo tọa độ world, ba Gateway, vòng danh định và trạng thái vào vùng | [Bản đồ](screenshots/map.png) |
| Link Quality | RSSI, RT, Load, RTT, Probe Loss, SAW và chuỗi thời gian phiên hiện tại | [Metric](screenshots/link.png) |
| Handover Analysis | Lịch sử quan sát, số đếm đổi lựa chọn, NONE, ping-pong và ACK riêng | [Handover](screenshots/handover.png) |
| Algorithm Comparison | Tám phương pháp và CI của GĐ5.7, lọc theo chỉ số và kịch bản | [Nghiên cứu](screenshots/research.png) |

**PASS** cho 3 kiểm thử adapter, Deploy trên Node-RED thật, xem đủ năm trang ở 3 kích thước, cập nhật vị trí và chất lượng liên kết từ PX4 SITL, hiển thị Stale khi dừng mạng và số liệu nghiên cứu. **FAIL** còn lại trong ca đã chạy: 0. **NOT RUN** cho đổi vùng trong lượt SITL và môi trường Windows. [Chi tiết kiểm thử](DASHBOARD_TEST_REPORT.md)

## Bàn giao và dọn dẹp

- Cập nhật `dashboard/node-red/flows.json`, `uav_view.vue` và README của Node-RED. Tạo `observer.js`, `settings.js`, `build-flow.js` và các nguồn widget `templates/{overview,link,handover,research}.vue`, `templates/noc.css`.
- Tạo `tests/test_dashboard_observer.js` và `tests/test_flowfuse_browser.py`. Cập nhật README, bốn tài liệu GĐ6 và thay đủ năm ảnh trong `docs/screenshots` bằng ảnh FlowFuse thật.
- Xóa `dashboard/noc/{server,adapters}.py` và `dashboard/noc/web/{index.html,style.css,app.js,state.js,visuals.js,research.js}` vì chúng chỉ phục vụ Dashboard Python/SQLite và replay cũ. Xóa cả cache Python của hai module đó.
- Xóa `dashboard/noc/records/{ca_staggered.csv,sitl.csv,proxy.csv,central_load.csv,central.txt}` vì đó là các bản sao hoặc bản trích dùng riêng cho replay. Đã đối chiếu mỗi bản với nguồn gốc trước khi xóa. Nguồn gốc vẫn nằm ở `out/mdp_v12_20261212`, `out/mdp_research_20261211/los` và `out/stage05_validation/full/test_saw_handover_through_proxy_gateway_central`.
- Xóa `tests/test_dashboard.py` và `tests/test_dashboard_browser.py` vì chỉ kiểm thử máy chủ/các trang replay Python. Nội dung tài liệu cũ về khởi động Python, SQLite và replay được thay bằng hướng dẫn Node-RED.

Kết quả GĐ5.7 tiếp tục dùng Reward tức thời làm đối chứng chính, SAW + H/TTT ưu tiên ổn định, MDP là nghiên cứu tuần tự. Chưa có bằng chứng đủ mạnh để ưu tiên MDP. [Kết luận GĐ5.7](ALGORITHM_COMPARISON.md)

## Việc còn lại trước nghiệm thu tích hợp Giai đoạn 7

- Chạy một kịch bản SITL có đổi vùng và mất vùng đủ điều kiện. Đối chiếu đổi lựa chọn, ACK và số thứ tự/giờ sự kiện từ nguồn có timestamp.
- Xác nhận các bước cài đặt trên máy Windows nếu nhóm dùng môi trường đó.
- Thu trace đầu cuối đồng bộ nếu cần đánh giá PLR, throughput hay gap. Số liệu Dashboard hiện có là metric định tuyến và probe mô phỏng.

[Kiến trúc](DASHBOARD_ARCHITECTURE.md) · [Hướng dẫn cài đặt, import và chạy Live](DASHBOARD_USER_GUIDE.md)
