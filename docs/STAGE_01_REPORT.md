# Báo cáo nghiệm thu Giai đoạn 1 — Mô phỏng UAV qua ba Gateway

Cập nhật ngày 09/12/2026. Dự án PBL3 ngành Kỹ thuật máy tính, chạy hoàn toàn trong mô phỏng với PX4 SITL và Gazebo.

## Tóm tắt để bàn giao cho ChatGPT

Mục tiêu dự án là mở rộng vùng kết nối UAV bằng cơ chế chuyển giao giữa các Gateway A/B/C. Giai đoạn 1 đã thiết lập world `map_PBL3` với X500, đồng bộ hình học vùng phủ và xác nhận đường MAVLink từ SITL qua Proxy, Gateway và Central tới client. QGroundControl (QGC) kết nối Central qua TCP. Mô hình RSSI theo khoảng cách, phép đo RTT và logic chuyển tuyến hiện tại là đường cơ sở cho Giai đoạn 2.

**Kết luận nghiệm thu Giai đoạn 1:** Đạt phạm vi tích hợp mô phỏng, cấu hình mạng, kiểm tra tọa độ và cổng vùng phủ. Có bằng chứng ULog về lượt bay ra ngoài cả ba vùng, cùng kiểm thử UDP chứng minh cổng vùng phủ chặn hai chiều. Chưa có bộ log Proxy, Central và ULog đồng bộ để đo chất lượng chuyển giao hoặc đối chiếu chính xác số gói mất trong cùng lượt bay.

**Trạng thái Giai đoạn 2:** Nhóm chưa chốt công thức đa tiêu chí hoặc MDP. Những gì đang chạy chỉ là đường cơ sở hiện hành. Khi nhận công thức, cần làm rõ ý nghĩa và đơn vị của biến, số liệu được đo hay mô phỏng, trọng số, ngưỡng, thời gian duy trì, bên quyết định chuyển tuyến và các ca kiểm thử mong đợi.

## A. Kiến trúc và cấu hình đã nghiệm thu

```text
QGroundControl ↔ TCP 5760 ↔ Central
                            ↕ UDP 14700
                      Gateway A / B / C
                            ↕ UDP 14560 / 14561 / 14562
                          Proxy
                            ↕ UDP 14600
                       PX4 SITL + Gazebo
```

| Gateway | Tâm theo world X, Y (m) | Bán kính ngang (m) | Cổng UDP phía Gateway |
| --- | --- | ---: | ---: |
| A | `(0, 0)` | 40 | 14560 |
| B | `(60, 0)` | 40 | 14561 |
| C | `(30, -51.96152423)` | 40 | 14562 |

- Các tâm cách nhau khoảng 60 m. Hình học trong `simulation/worlds/map_PBL3.sdf` khớp với `config/zones.json`. Proxy cho kết nối khi khoảng cách ngang tới tâm không vượt quá 40 m. Cao độ anten trong cấu hình là 3,6 m và được dùng trong khoảng cách 3D để tính RSSI.
- Môi trường đã dùng là Ubuntu với PX4/Gazebo trong container Podman `px4` có mạng host. Các chương trình C++ của repo dùng Winsock, được build cho Windows bằng MinGW-w64 và chạy trên Ubuntu qua Wine. Build native Linux của các chương trình mạng thiếu `winsock2.h`. Unit test vị trí build được bằng G++ native.
- Gateway là một chương trình `gateway.exe` chạy ba instance với ba file JSON. Proxy dùng cổng UDP 14600 để nhận MAVLink và học endpoint PX4 từ datagram đầu tiên. Central nhận đăng ký và dữ liệu Gateway qua UDP 14700. Mỗi Gateway gửi heartbeat để Central in `gwA`, `gwB`, `gwC` là `UP` hoặc `DOWN`. Trạng thái vùng phủ của UAV hiển thị ở log Proxy.
- QGC dùng link `PBL3 Central` kiểu TCP tới `127.0.0.1:5760`. Tắt UDP AutoConnect trong QGC khi muốn kiểm tra tuyến qua Gateway. Đường trực tiếp PX4 → QGC theo thiết lập SITL thông thường dùng UDP 14550.

### Tọa độ và sự cố đã xử lý

- World dùng hệ ENU theo mét với +X hướng Đông, +Y hướng Bắc, +Z hướng lên. Gốc địa lý của SDF là `47.397742, 8.545594` gần Zürich. QGC dùng tọa độ địa lý từ PX4, còn Gazebo và Proxy dùng tọa độ world theo mét. Waypoint của mission cũ ở xa gốc này có thể kéo khung nhìn QGC ra rất rộng.
- PX4 cung cấp `LOCAL_POSITION_NED` của `SYSID=1`. Proxy xem dữ liệu quá hạn sau 3000 ms. Cấu hình hiện tại đặt gốc world của NED là `[-0.001777…, 0, -0.044]` m, yaw `π/2` và offset độ cao bằng 0. Do đó `X ≈ origin_x + E`, `Y ≈ N`, `Z = origin_z - D`. Offset Y từng là `-10.0271` m và đã đưa về 0 cho spawn đang dùng. Kiểm tra lại gốc khi đổi spawn hoặc EKF đặt lại hệ tọa độ.
- World ban đầu thiếu plugin cảm biến. PX4 vẫn gửi UDP nhưng ULog `17_08_34.ulg` thiếu `vehicle_local_position`, khiến Proxy báo `NO_POSITION` và chặn gateway. World đã bổ sung Imu, AirPressure, NavSat cùng các hệ thống Gazebo cần thiết và gốc ENU. Bản đã sửa trong repo đã được chép sang thư mục world của PX4 và so sánh nội dung trùng khớp.
- QGC có thể mở bản đồ nền ảnh hàng không Irchelpark do máy chủ cục bộ của repo phục vụ. Ảnh là SWISSIMAGE, © swisstopo. Ba vòng đọc từ `zones.json` và chỉ phục vụ quan sát. Cấu hình QGC và hướng dẫn nằm trong [tài liệu Proxy](udp_proxy.md#xem-vùng-phủ-trên-qgroundcontrol). [Nguồn ảnh SWISSIMAGE](https://www.swisstopo.admin.ch/en/orthoimage-swissimage-10)

## B. Đường cơ sở của thuật toán hiện tại

| Chỉ số hoặc cơ chế | Cách đang chạy |
| --- | --- |
| Vùng phủ | `coverage_model.h` kiểm tra bán kính ngang và tính thêm khoảng cách 3D. `coverage_gate.h` áp dụng điều kiện vùng phủ cho telemetry, lệnh và probe. Khi vị trí thiếu hoặc quá hạn, Proxy chặn các luồng này theo cấu hình. |
| RSSI | `rssi_model.h` dùng log-distance `RSSI(d) = -40 - 20·log10(max(d, 1 m) / 1 m)` dBm với tham số hiện tại. `d` là khoảng cách 3D tới anten. Shadowing bằng 0 dB. Tòa nhà Gazebo hiện chưa làm suy hao tín hiệu. |
| RTT và probe loss | `link_monitor.h` đo thời gian từ ProbePing tới ProbePong giữa Proxy và từng Gateway bằng đồng hồ monotonic. Chu kỳ 100 ms, timeout 500 ms, cửa sổ thống kê 2000 ms. RTT hiện chủ yếu phản ánh loopback cùng máy. Khi ngoài vùng, cấu hình đang chặn probe. Giá trị khởi tạo `0 ms / 0%` chưa có ý nghĩa đo nếu chưa có mẫu. |
| Báo cáo chất lượng | Proxy gửi `LinkReport` qua các Gateway đủ điều kiện vùng phủ, theo chu kỳ 500 ms trong mã. Báo cáo gồm RSSI, RTT, probe loss, số timeout liên tiếp, tuổi mẫu vị trí, `inRange` và `linkUp`. |
| Quyết định chuyển tuyến | `proxy.json` đang đặt `rssi`. Proxy chọn Gateway trong vùng có RSSI mạnh nhất, giữ đường hiện tại khi RSSI gần bằng nhau. Khi đổi, Proxy gửi `HandoverAck` với ID giao dịch 0 qua Gateway mới. Central dùng ACK để cập nhật route theo SYSID. Central cũng có cơ chế nhận tuyến mới khi đường cũ đã im lặng ít nhất 500 ms và đang có telemetry từ đường mới. |
| Vai trò Central | `central.json` đang đặt `handover.mode = manual`. Trường `decision_owner: central` trong JSON Proxy hiện là khai báo, luồng thực thi đang chạy với quyết định ở Proxy. Central có `HandoverManager` và nhánh gửi `HandoverRequest`, nhưng Proxy hiện chưa xử lý request này khi nhận envelope từ Gateway. |

Đầu vào dự kiến còn đang nghiên cứu gồm LoS/NLoS, RT/STN, Gateway Load, RTT, Probe Loss và chi phí chuyển giao. Giai đoạn 1 đã có RSSI, RTT và Probe Loss như bảng trên. Các biến mới và công thức tổng hợp cần đặc tả trước khi sửa hành vi.

## C. Tệp chính để tiếp tục phát triển

| Vị trí | Vai trò hoặc thay đổi |
| --- | --- |
| `config/zones.json`, `simulation/worlds/map_PBL3.sdf` | Hình học A/B/C, bán kính và gốc world. |
| `config/proxy.json`, `config/gateways/gateway_{a,b,c}.json`, `config/central.json` | Endpoint, ID, cấu hình vị trí, thuật toán hiện hành và chính sách Central. |
| `src/proxy/udp_proxy.cpp`, `position_tracker.h`, `coordinate_transform.h` | Nhận và giải mã MAVLink, chuyển NED sang world, áp dụng vùng phủ, gửi báo cáo và ACK. |
| `src/proxy/coverage_model.h`, `coverage_gate.h`, `rssi_model.h`, `link_monitor.h`, `handover_executor.h` | Cổng vùng phủ, số liệu đo và logic chuyển tuyến hiện tại ở Proxy. |
| `src/gateway/gateway.cpp`, `central_link.h`, `probe_handler.h` | Chạy các instance Gateway, trả lời probe và nối Gateway tới Central. |
| `src/central/central.cpp`, `gateway_manager.h`, `route_table.h`, `handover_manager.h` | Đăng ký Gateway, tuyến theo SYSID, ghi thống kê và điều phối chuyển tuyến. |
| `src/common/config_json.h`, `network.h`, `envelope.h` | Đọc JSON, socket và định dạng envelope nội bộ. |
| `scripts/calibrate_proxy_position.py`, `tests/test_position_tracker.cpp`, `tests/test_proxy_coverage.py` | Hiệu chỉnh tọa độ, unit test MAVLink/vị trí và regression vùng phủ A/B/C. |
| `scripts/serve_qgc_coverage.py`, `simulation/maps/irchelpark-swissimage.jpg` | Máy chủ tile ảnh QGC và ảnh hàng không. Node-RED là dashboard tùy chọn, Proxy hiện ghi vị trí ra terminal. |

Tên header không ghi thư mục trong bảng nằm cạnh tệp `.cpp` của mô-đun tương ứng.

## D. Kết quả và bằng chứng nghiệm thu

| Kiểm tra | Kết quả | Bằng chứng |
| --- | --- | --- |
| JSON, XML và hình học | Đạt | JSON đọc được, XML qua `xmllint`. Danh sách ID, cổng và tâm/bán kính A/B/C khớp. |
| Build và unit test | Đạt với Wine/MinGW-w64 | Đã build các chương trình đích Windows và chạy loopback trên Ubuntu qua Wine. Unit test `test_position_tracker.cpp` chạy với G++ native. Tệp PowerShell gốc chưa chạy, các ca datagram tương ứng đã chạy bằng Python qua Wine. |
| Cổng vùng phủ A/B/C | Đạt | Regression UDP qua Wine đạt 3/3 ca. Proxy chặn khi thiếu vị trí, ngoài vùng hoặc mẫu quá hạn, và chuyển hai chiều ở biên, vùng giao hoặc khi dữ liệu vị trí được khôi phục. Fixture dùng chế độ thủ công để kiểm tra riêng cổng vùng phủ. |
| Đăng ký và thống kê Gateway | Đạt | Qua loopback, A/B/C đăng ký, ID D bị từ chối, C trả probe và chuyển khung MAVLink tới TCP client. Bản Central mới in C là `DOWN` trước khi C kết nối và `UP` sau khi đăng ký. |
| SITL với X500 và telemetry qua Gateway A | Đạt | Phiên test phát IMU, AirPressure và NavSat. PX4 báo `xy_valid: True` và `z_valid: True`. Proxy báo `VALID`, `Gateway A (IN_RANGE)`. TCP client đọc được `HEARTBEAT` và `LOCAL_POSITION_NED` từ Central. |
| QGC trong lượt chạy của người dùng | Đạt kết nối và truyền qua Central | Ảnh Central có `clients=1`, `controller=#1`, `route[1]=A` và các bộ đếm `client_tx_bytes`, `cmd_tx_gw` tăng. QGC hiện X500 và nhận telemetry. Bộ đếm Central xác nhận đã gửi gói tới Gateway, việc PX4 thực thi một lệnh cụ thể cần đối chiếu ACK hoặc phản hồi UAV của lệnh đó. |
| Tọa độ và bay ngoài cả ba vùng | Đạt kiểm tra hình học qua ULog | Lượt `18_02_56.ulg` có 58.012 mẫu vị trí hợp lệ ghép với ground truth Gazebo. Với transform hiện tại, sai số ngang P95 là 0,47 m. Có 4.149 mẫu mà cả vị trí Proxy tính lại và ground truth đều nằm ngoài cả ba vòng. |
| Bản đồ nền QGC | Đạt kiểm tra tile | Máy chủ HTTP localhost trả PNG 256×256. Ghép tile kiểm tra thấy đủ ba vòng phủ trên ảnh thật khu Irchelpark. |
| Đo mất gói và chất lượng handover trong lượt bay thực nghiệm | Chờ đối chiếu | Cần thu log Proxy, Central và ULog đồng bộ để ghép mốc qua biên, số gói chuyển hoặc chặn và tuyến phục vụ. |

ULog PX4 SITL nằm ở `build/px4_sitl_default/rootfs/log/2026-12-04/` dưới thư mục PX4-Autopilot trên máy kiểm thử. Ngày trong thư mục log là UTC. Kết quả P95 dùng hiệu khoảng cách ngang giữa tọa độ tính từ `vehicle_local_position` và ground truth nội suy theo timestamp. Topic `vehicle_local_position_groundtruth` đã được PX4 đổi từ ENU sang NED, nên phép so sánh đổi ground truth về world bằng `(E, N, -D)`. Đây là thống kê cho một lượt SITL với cấu hình hiện tại, chưa phải ngưỡng sai số đã hiệu chuẩn cho mọi lượt.

## E. Cách tái hiện trên máy hiện tại

**Khởi động mô phỏng** trong môi trường PX4/Gazebo. Bản SDF đã sửa cần nằm trong thư mục world của PX4.

```bash
cd ~/PX4-Autopilot
QT_QPA_PLATFORM=xcb PX4_GZ_WORLD=map_PBL3 PX4_GZ_MODEL_POSE="0,0,1,0,0,0" make px4_sitl gz_x500
```

**Chạy hệ thống mạng** từ thư mục gốc PBL3. Mỗi dòng chạy ở một terminal riêng.

```bash
wine64 bin/central.exe --config config/central.json
wine64 bin/gateway.exe --config config/gateways/gateway_a.json
wine64 bin/gateway.exe --config config/gateways/gateway_b.json
wine64 bin/gateway.exe --config config/gateways/gateway_c.json
wine64 bin/udp_proxy.exe --config config/proxy.json --gateway A
```

Trong console PX4 `pxh>`, dùng `mavlink status` để xem đích. Nếu chưa có stream tới Proxy UDP `14600` và cổng nguồn `14611` còn trống, chạy:

```text
mavlink start -u 14611 -o 14600 -t 127.0.0.1 -m onboard
```

Trong QGC 4.3, bỏ chọn UDP ở **Application Settings → General → AutoConnect**, rồi chọn **PBL3 Central → Connect** trong **Comm Links**. Link là TCP `127.0.0.1:5760`. Xem `clients=1`, `route[1]=A`, log `VALID` và `GW fwd` khi còn ở vùng A.

Để kiểm tra mất phủ, đặt điểm thử trong mô phỏng khoảng `(X=0, Y=+50 m)`. Điểm này cách A/B/C lần lượt khoảng 50/78/106 m. Dấu hiệu cần ghi là Proxy vẫn `VALID`, cả ba gateway `OUT_OF_RANGE`, `GW fwd` dừng tăng và `GW drop` tăng. Khi đó QGC qua Central có thể ngừng cập nhật vị trí UAV. Xem pose ở Gazebo để tiếp tục đối chiếu.

`bin/` là thư mục bị Git bỏ qua. Nếu máy khác cần build lại, khởi tạo submodule MAVLink và dùng `build.bat` cho Gateway/Central, `scripts/build_udp_proxy.bat` cho Proxy trên môi trường MinGW-w64, hoặc build chéo tương ứng trên Ubuntu.

## F. Bàn giao Giai đoạn 2

- Bản nghiệm thu dựa trên một UAV `SYSID=1`, ba Gateway và hard coverage 40 m trong SITL. Có thể dùng các ca thử trong vùng, ra ngoài toàn bộ vùng và hồi phục làm đường cơ sở.
- Chốt công thức và data flow trước khi đổi code. Cần xác định dữ liệu nào có sẵn từ `LinkReport`, dữ liệu nào cần bổ sung, và chọn một nơi chịu trách nhiệm ra quyết định cuối cùng.
- Khi so sánh với thuật toán đề xuất, cần lưu cùng lượt bay các mốc vị trí, Gateway phục vụ, nhật ký đổi tuyến, RTT, probe loss và bộ đếm telemetry/lệnh. Các giá trị RSSI/RTT của Giai đoạn 1 là dữ liệu mô phỏng và loopback, phù hợp để kiểm tra hoạt động hệ thống.
- Khi dùng báo cáo làm đầu vào cho ChatGPT, gửi kèm các file cấu hình hiện tại và mã của hàm cần sửa nếu muốn nhận bản triển khai sát repo. Phạm vi Giai đoạn 2 bắt đầu sau khi nhóm gửi công thức chính thức.
