# Kiến trúc Dashboard PBL3 · Node-RED và FlowFuse 2.0

```mermaid
flowchart LR
    SITL["PX4 SITL / Gazebo"] -->|MAVLink| P["Proxy"]
    P <--> G["Gateway A/B/C"]
    G <--> C["Central"]
    C <--> Q["QGroundControl"]
    P -.->|CSV và log| A["Observer chỉ đọc"]
    C -.->|CSV tải, metric và log xác nhận| A
    Z["config/zones.json"] --> A
    A --> F["Node-RED · mẫu mới"]
    R["MDP v3 · benchmark và SITL đã lưu"] --> N["Node-RED · kết quả nghiệm thu"]
    F --> UI["FlowFuse Dashboard 2.0 · hai trang"]
    N --> UI
```

## Thành phần

| Tệp | Trách nhiệm |
| --- | --- |
| [settings.js](../dashboard/node-red/settings.js) | Đưa observer vào function global context và lắng nghe trên localhost. |
| [observer.js](../dashboard/node-red/observer.js) | Đọc phần cuối của tệp đang ghi, kiểm tra thời gian nguồn và nhóm mẫu. Giữ cửa sổ giới hạn của phiên quan sát. |
| [flows.json](../dashboard/node-red/flows.json) | Mỗi giây thu snapshot từ observer. Flow nghiên cứu gửi JSON công bố riêng. Một ui-base dùng sidebar FlowFuse. |
| [uav_view.vue](../dashboard/node-red/uav_view.vue) và [research.vue](../dashboard/node-red/templates/research.vue) | Trang Network Monitoring và Algorithm Comparison dùng theme chung. |
| [build-flow.js](../dashboard/node-red/build-flow.js) | Gắn nội dung Vue/CSS vào flow để import. |

## Tính hợp lệ của dữ liệu

- **Proxy.** Nhận tệp proxy_metrics mới nhất theo tên. Một khung có chung elapsed_ms, unix_ms và SYSID. Đọc đến dòng đã hoàn thành. Bỏ khung thiếu các Gateway của snapshot và chọn từ các khung mới ≤3 s. Khi bắt đầu quan sát, chỉ lấy khung mới nhất. Timestamp NED phải còn hạn và trạng thái phải VALID để vẽ chấm UAV.
- **Log thực thi.** Chế độ Proxy dựa vào dòng Handover trong log khớp tên tệp CSV. Khi Proxy báo CENTRAL, ghép mode từ log khởi động Central còn cập nhật. Gateway dùng dòng UP/DOWN và chứng cứ báo cáo tải. Không suy Gateway chạy chỉ vì nằm trong bản đồ.
- **Tải và SAW.** Bảng dùng q/Q mới nhất còn hạn 1.500 ms. Chuỗi thời gian và SAW ghép tải nhận trước hoặc cùng mốc Proxy. SAW chỉ tính trong phủ và khi có báo cáo Central khớp SYSID, Gateway, timestamp Proxy và session ID của Gateway. Công thức v1.1 lấy trung bình của clip((RSSI+90)/50, 0, 1), clip(RT/10, 0, 1), 1−q/Q. Các giá trị ngoài miền hay vắng đầu vào hiện N/A.
- **Probe và vị trí.** RSSI dBm từ Proxy, RT là giây ước lượng, RTT là ms từ các phản hồi hợp lệ. Probe loss hiển thị theo phần trăm. Nguồn tọa độ là world XYZ của Proxy. Vòng phủ theo config, nhãn LoS/NLoS theo CSV nguồn.
- **Thay đổi tuyến.** Đếm đổi trạm nếu hai khung có tên trạm liên tiếp và cách nhau ≤1.500 ms. Ping-pong là A→B→A trong ≤5 s giữa hai lần đổi. Khoảng trống và NONE cắt chuỗi. Các dòng Central mới có cùng SYSID được đếm riêng, giờ hiển thị là giờ observer đọc dòng. Log chưa có ID/timestamp để gắn chắc chắn mỗi dòng ACK với một lần đổi lựa chọn.
- **Giới hạn phiên.** Mỗi tệp Proxy là một phiên. Sau khi đổi tệp, cửa sổ và số đếm bắt đầu lại. Giữ tối đa 120 khung và 100 sự kiện trong RAM. Đọc phần cuối tệp tối đa 96 KiB mỗi lần. Đây là giao diện cho một hệ PBL3 trên cùng máy, với đồng hồ đồng bộ và thư mục log theo phiên. Khi khởi động lại Node-RED, lịch sử trong RAM bắt đầu lại tại mẫu hiện tại. Kết quả MDP v3 đọc riêng từ `results.json` và `sitl/summary.json`.
