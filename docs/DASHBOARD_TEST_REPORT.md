# Kiểm thử Dashboard PBL3

## Bản hai trang trên Firefox · 14/12/2026

| Hạng mục | Kết quả | Bằng chứng |
| --- | --- | --- |
| FlowFuse và điều hướng | PASS | Node-RED và FlowFuse 1.39.0 chạy flow với hai mục sidebar. Firefox 154 mở đủ hai trang ở viewport 1280×720, 1440×960 và 1920×1080. |
| Bản đồ | PASS | SVG có viewBox cố định, ba vòng phủ nằm giữa vùng bản đồ, đúng chiều trục ENU. Khi nguồn quá hạn thì chấm UAV biến mất. |
| Nguồn và độ mới | PASS | Tám ca observer kiểm tra ghép nguồn, CSV cũ vẫn quá hạn sau khi đổi mtime, ACK theo SYSID, mode và phiên bản MDP, trạng thái Gateway từ dòng UP/DOWN. |
| Đối chiếu nghiên cứu | PASS | Firefox đối chiếu đủ năm chỉ số của bốn phương pháp theo ba nhóm của benchmark MDP v3. Chế độ SITL kiểm số vòng, ACK và PLR từ bản ghi đã lưu. |
| Phiên SITL đang chạy, sau khi dừng | PASS | PX4 SITL instance 7 bay hai vòng A→B→C→A. Central ghi sáu ACK. Firefox thấy chấm UAV, Central · MDP v3, Gateway A/B/C Online, metric và dòng ACK qua bộ lọc. Sau khi dừng, Proxy hiện Stale, chấm UAV biến mất và các metric hiện N/A. |
| Windows | NOT RUN | Lượt kiểm thử này chạy trên Ubuntu. |

[Ảnh Network Monitoring](screenshots/network-monitoring.png) · [Ảnh Algorithm Comparison](screenshots/algorithm-comparison.png)

## Nghiệm thu bản năm trang trước đây · 14/12/2026

**Kết quả:** Node-RED 4.1.18, FlowFuse 1.39.0 và Node.js 22.22.3 đã chạy với phiên PX4 SITL/Gazebo thật trong container `px4`. Mạng dùng binary Proxy, Central và ba Gateway hiện có qua Wine. Các cấu hình thử dùng thư mục tạm với instance SITL 7, SYSID 8, Proxy mode central và Central mode rssi. Thử ở trạng thái đứng yên. Giao diện chụp trên WebKitGTK tại 1440×960.

| Hạng mục | Kết quả | Bằng chứng |
| --- | --- | --- |
| Import, Deploy và điều hướng | PASS | Node-RED nạp flow, đăng ký /px4-dashboard và socket.io. Trình duyệt mở đủ năm trang. |
| Live PX4 → Proxy → Node-RED | PASS | Estimator có xy_valid và z_valid. MAVLink UDP 14617 → 14600. SysID 8, Proxy VALID, thấy chấm UAV và biểu đồ RSSI khi Gazebo vẫn chạy. |
| Tiến trình và thuật toán | PASS | Overview hiện Central · RSSI từ log khởi động và mode CENTRAL từ Proxy. A/B/C báo Online, Proxy chọn A. |
| Đối chiếu metric | PASS | Ví dụ ở unix_ms 1797182489271, A có RSSI −48,43071469 dBm, RT 1330,589859 s, RTT 0,27059375 ms, loss 0%, q/Q = 0 và SAW 0,9437952354. RT lớn do chuyển động ngang gần bằng 0, SAW dùng RT chuẩn hóa tối đa 10 s. RTT và loss B/C là N/A do không có probe hợp lệ. |
| Khi chưa có mô phỏng, khi mất nguồn | PASS | Khởi động giao diện cạnh log lịch sử cho Offline và N/A. Dừng mạng thử, Overview của phiên đang theo dõi chuyển Stale và xóa Gateway hiện tại khỏi thẻ. |
| Handover, NONE, Ping-pong và ACK | PASS (unit) | Trường hợp A→B→A, NONE, lọc sự kiện khác SYSID, bỏ ACK cũ và tránh đếm ACK hai lần. Cùng test chứng minh dòng ACK không tăng bộ đếm thay đổi Proxy. |
| Sai schema | PASS (unit) | Adapter báo lỗi khi thiếu các cột bắt buộc. |
| Algorithm Comparison | PASS | Tám phương pháp và giá trị Reward tức thời 0,534078. Chuyển sang ping-pong kiểm tra giá trị khoảng 0,62/lượt của v1.2 rút gọn, sau đó quay lại Reward. |
| Hiển thị laptop và trình chiếu | PASS | Mỗi trang ở 1280×720, 1440×960 và 1920×1080. WebKitGTK trả mã 0 ở cả lượt trước khi chạy mô phỏng, đang chạy và sau khi dừng mạng. |
| Chuyển vùng khi UAV đang bay và ACK trong cùng lượt SITL | NOT RUN | Lượt có bằng chứng là phiên đứng yên, không tạo đổi vùng. |
| Windows và trình duyệt khác | NOT RUN | Kiểm thử trên Linux với WebKitGTK. |

Lần kiểm tra giao diện đầu, trang Research không render vì hằng JavaScript đặt ngoài object component. Đã đưa dữ liệu vào component và chạy lại đủ ba kích thước. Không còn lỗi FAIL trong các ca đã chạy.

## Lệnh kiểm tra lại

```bash
node tests/test_dashboard_observer.js
```

Thử bản hiện tại cần Firefox và GeckoDriver. Deploy flow trước khi chạy. Chạy khi nguồn trống để kiểm tra giao diện Offline. Dùng `--live` trong phiên MDP v3 đang chạy có phát sinh ACK. Dùng `--stale` sau khi Observer đã nhận mẫu và tiến trình dừng. Có thể truyền `--driver` và `--binary` nếu vị trí bộ cài khác mặc định.

```bash
python3 tests/test_flowfuse_browser.py \
  --url http://127.0.0.1:1880/px4-dashboard --screenshots /tmp/pbl3-flowfuse-shots
```

[Ảnh năm trang và báo cáo nghiệm thu](STAGE_06_REPORT.md)
