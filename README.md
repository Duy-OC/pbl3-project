# PBL3project · MAVLink Gateway và chuyển vùng UAV PX4

PBL3project mô phỏng cách truyền telemetry và lệnh điều khiển giữa UAV PX4 SITL và trạm mặt đất khi UAV di chuyển qua ba vùng gateway A/B/C trong Gazebo. Proxy xử lý vị trí và trạng thái đường truyền phía UAV. Central quản lý tuyến theo SYSID và kết nối với QGroundControl hoặc TCP client. Dashboard Node-RED/FlowFuse đọc dữ liệu của phiên mô phỏng và hiển thị kết quả nghiên cứu của phân hệ truyền thông phục vụ quan trắc môi trường diện rộng bằng UAV.

## Dashboard giám sát Giai đoạn 6

Node-RED và FlowFuse Dashboard 2.0 hiển thị dữ liệu PX4 SITL/Gazebo đang chạy. Dùng Node.js 22 LTS. Từ thư mục gốc dự án, cài Node-RED và khởi chạy với cấu hình PBL3.

```bash
npm install -g node-red@4
node-red --settings dashboard/node-red/settings.js
```

Mở [Node-RED editor](http://127.0.0.1:1880), vào **Manage palette → Install** và cài `@flowfuse/node-red-dashboard`. Import `dashboard/node-red/flows.json`, bấm **Deploy**, rồi mở [Network Monitoring](http://127.0.0.1:1880/px4-dashboard/monitoring). Nếu đã import bản cũ, thay tab PBL3 cũ để mỗi Node-RED chỉ có một cấu hình giao diện PBL3.

Chạy mô phỏng và các tiến trình PBL3 theo phần bên dưới. Dashboard tìm mẫu CSV đang được ghi trong `out/proxy_metrics` và `out/central_metrics`. Để xem thuật toán thực tế, trạng thái Central/Gateway và dòng xác nhận, ghi stdout vào `out/dashboard-live/proxy.log` và `out/dashboard-live/central.log` theo hướng dẫn. Khi chưa có mẫu hợp lệ, giao diện hiện Offline, Unknown hoặc N/A.

| Trang | Nội dung |
| --- | --- |
| Network Monitoring | Trạng thái phiên và thuật toán, bản đồ ENU, RSSI, RT, tải, RTT, probe loss, SAW, handover, ping-pong và ACK |
| Algorithm Comparison | Benchmark MDP v3 so với RSSI + H/TTT, SAW + H/TTT và Reward tức thời. Các bản ghi nghiệm thu SITL có chế độ xem riêng. |

[Hướng dẫn Ubuntu và Windows](docs/DASHBOARD_USER_GUIDE.md) · [Kiến trúc](docs/DASHBOARD_ARCHITECTURE.md) · [Kiểm thử](docs/DASHBOARD_TEST_REPORT.md) · [Nghiệm thu và ảnh thực tế](docs/STAGE_06_REPORT.md)

![Network Monitoring trong phiên PX4 SITL trên Firefox](docs/screenshots/network-monitoring.png)

[Ảnh Algorithm Comparison trên Firefox](docs/screenshots/algorithm-comparison.png)

## Kiến trúc hệ thống

```mermaid
flowchart TD
    PX["PX4 SITL trong Gazebo"] <-->|"UDP 14600 tại proxy"| P["Proxy UAV"]
    P <-->|"UDP 14560 tại A"| A["Gateway A"]
    P <-->|"UDP 14561 tại B"| B["Gateway B"]
    P <-->|"UDP 14562 tại C"| C["Gateway C"]
    A <-->|"UDP 14700 tại central"| CT["Central · MDP v3"]
    B <-->|"UDP 14700 tại central"| CT
    C <-->|"UDP 14700 tại central"| CT
    CT <-->|"TCP 5760 tại central"| Q["QGroundControl / TCP client"]
    P -.->|"CSV vị trí và probe"| D["Node-RED · FlowFuse Dashboard 2.0"]
    CT -.->|"CSV tải và log xác nhận"| D
```

| Thành phần | Chức năng |
| --- | --- |
| PX4 SITL và Gazebo | Mô phỏng UAV, cập nhật trạng thái bay và phát bản tin MAVLink. |
| Proxy | Nhận và chuyển tiếp MAVLink hai chiều, theo dõi vị trí, áp dụng vùng phủ, đo chất lượng đường và thực thi chuyển gateway. |
| Gateway A/B/C | Chuyển tiếp giữa proxy và central, phản hồi probe và báo trạng thái. Ba tiến trình dùng chung chương trình gateway. |
| Central | Quản lý gateway và client, định tuyến theo SYSID, kiểm tra quyền điều khiển và quyết định chuyển tuyến bằng MDP v3. |
| QGroundControl / TCP client | Nhận telemetry qua central. Client được cấp quyền có thể gửi lệnh tới UAV đích. |
| Node-RED | Hiển thị ba vùng phủ và vị trí UAV từ mẫu JSON hợp lệ. |

### Giao thức và cổng kết nối

Bảng ghi cổng ở phía lắng nghe theo cấu hình A/B/C.

| Kết nối | Giao thức | Cổng đích | Dữ liệu |
| --- | --- | --- | --- |
| PX4 → Proxy | UDP | 14600 tại proxy | Telemetry MAVLink. Chiều về dùng endpoint PX4 được proxy ghi nhận. |
| Proxy → Gateway A | UDP | 14560 tại A | MAVLink và probe trên đường A. |
| Proxy → Gateway B | UDP | 14561 tại B | MAVLink và probe trên đường B. |
| Proxy → Gateway C | UDP | 14562 tại C | MAVLink và probe trên đường C. |
| Gateway A/B/C → Central | UDP | 14700 tại central | Đăng ký, trạng thái đường, dữ liệu và yêu cầu điều phối. |
| QGC/TCP client → Central | TCP | 5760 tại central | Telemetry và lệnh đi hai chiều trên kết nối TCP do client mở. |

Chiều trả lời UDP dùng endpoint nguồn đã ghi nhận hoặc endpoint đã đăng ký theo từng thành phần. Cổng nguồn có thể khác cổng đích trong bảng.

### Cổng vận hành bổ sung

| Kết nối hoặc thành phần | Giao thức | Cổng | Khi sử dụng |
| --- | --- | --- | --- |
| MAVLink instance của PX4 | UDP | 14611 tại PX4 | Cổng local trong ví dụ ở `docs/udp_proxy.md`. PX4 gửi từ instance này đến UDP 14600 của proxy. |
| Proxy → Gateway trực tiếp | UDP | 14550 tại gateway | Chế độ một gateway có sẵn. |
| QGC/TCP client → Gateway trực tiếp | TCP | 5760 tại gateway | Chế độ một gateway. Với ba gateway, client kết nối TCP 5760 của central. |
| Trình duyệt → Node-RED | HTTP qua TCP | 1880 tại Node-RED | Cổng mặc định cho editor và giao diện giám sát chỉ đọc. |

Khi gateway trực tiếp và central cùng chạy trên một máy, mỗi chương trình cần một cổng TCP lắng nghe riêng nếu chúng bind cùng địa chỉ.

## Cách hệ thống vận hành

1. **Nhận vị trí.** PX4 gửi telemetry tới proxy. Proxy đọc `LOCAL_POSITION_NED`, theo dõi tuổi mẫu theo SYSID và chuyển vị trí sang tọa độ world Gazebo để so sánh với tâm các vùng phủ.
2. **Xác định đường khả dụng.** Proxy tính khoảng cách ngang tới A, B và C. Mỗi vùng có bán kính 40 m. Gate áp dụng hai chiều cho từng đường proxy ↔ gateway. PX4 vẫn cập nhật vị trí cho proxy khi UAV ra ngoài các vùng phủ.
3. **Đo chất lượng.** Proxy tính RSSI mô phỏng theo khoảng cách 3D tới anten, đồng thời gửi probe qua các đường khả dụng. Gateway phản hồi probe để proxy tính RTT và số probe hết hạn.
4. **Truyền telemetry và lệnh.** Telemetry đi từ PX4 qua proxy, gateway đang phục vụ và central tới các client. Ở chiều ngược lại, central kiểm tra quyền, tra SYSID đích và chuyển lệnh qua tuyến đã xác nhận. Phản hồi MAVLink của PX4 đi trở lại client qua hệ thống.
5. **Chuyển gateway.** Proxy báo vùng phủ, RSSI và thời gian lưu trú cho Central. Theo cấu hình mặc định, Central dùng MDP v3 để chọn Gateway. Proxy thực thi yêu cầu chuyển và trả ACK. Central có thể chọn theo RSSI để dự phòng khi bảng chính sách thiếu trạng thái phù hợp.
6. **Giám sát.** Proxy ghi tọa độ NED, tọa độ world và trạng thái các đường ra terminal. Node-RED đọc mẫu CSV hiện tại và báo quá hạn khi Proxy dừng cập nhật.

### Mô hình vùng phủ và chất lượng đường

| Gateway | Tâm ngang (m) | Cao độ anten (m) | Bán kính ngang (m) |
| --- | --- | ---: | ---: |
| A | (0, 0) | 3,6 | 40 |
| B | (60, 0) | 3,6 | 40 |
| C | (30, −51,96152423) | 3,6 | 40 |

- **Vùng phủ.** Một đường nằm trong vùng khi khoảng cách ngang từ UAV tới tâm trạm nhỏ hơn hoặc bằng 40 m.
- **RSSI mô phỏng.** Mô hình log-distance dùng khoảng cách 3D tới anten và các tham số suy hao. RSSI là dữ liệu đầu vào cho khảo sát chất lượng đường.
- **RTT.** Proxy lấy hiệu thời điểm nhận phản hồi và thời điểm gửi probe trên cùng đồng hồ monotonic. RTT này đại diện cho đường proxy ↔ gateway.
- **Chống chuyển qua lại.** MDP v3 tính chi phí báo hiệu và gián đoạn telemetry khi chuyển. Các chế độ đối chứng RSSI và SAW có Hysteresis và Time-to-trigger.

## Tiến độ và nghiệm thu

Đề tài nghiên cứu phân hệ truyền thông và quản lý kết nối đa Gateway trong hệ thống quan trắc môi trường diện rộng bằng UAV. Phạm vi hiện tại là mô phỏng PX4 SITL/Gazebo. MDP v3 là thuật toán handover chính và bảng hiện tại dùng ba Gateway A/B/C.

| Giai đoạn | Đã làm và đã kiểm chứng | Còn lại |
| --- | --- | --- |
| 1 · Tích hợp hệ thống | Ba Gateway cùng chạy, tọa độ NED → Gazebo, QGC nhận telemetry qua TCP Central trong lượt SITL đã ghi. | Đối chiếu ACK ở PX4 khi đánh giá từng lệnh. [Nghiệm thu GĐ1](docs/STAGE_01_REPORT.md) |
| 2 · Công thức v1.1 | Chốt vùng phủ, RSSI tổng hợp, RT/STN, chất lượng đường và mô hình SAW/MDP. Các báo cáo sau dẫn theo số phương trình v1.1. | Hiệu chuẩn tham số nghiên cứu bằng dữ liệu có căn cứ. [Đối chiếu công thức với mã](docs/PROJECT_TECHNICAL_AUDIT.md) |
| 3 · Proxy | Theo dõi vị trí, vùng phủ, mô phỏng RSSI, RT/STN, probe và CSV. Qua unit và loopback. | Thu thêm lượt bay với che khuất trong vùng phủ. [Nghiệm thu GĐ3](docs/STAGE_03_REPORT.md) · [Rà soát LoS/NLoS](docs/STAGE_03_LOS_NLOS_REVIEW.md) |
| 4 · Gateway | Đo hàng đợi lệnh $q/Q$, độ trễ gửi và đối chiếu CSV tại Central. Đã thử 1, 3 và 4 Gateway ở loopback. | Đo biến động hàng đợi trong SITL và thử dừng Gateway đang phục vụ. [Nghiệm thu GĐ4](docs/STAGE_04_REPORT.md) · [Nghiệm thu bổ sung GĐ3–4](docs/STAGE_03_04_ACCEPTANCE.md) |
| 5 · Central và thuật toán | RSSI và SAW + Hysteresis + TTT làm đối chứng. Có pipeline MDP ngoại tuyến và policy kiểm thử trên dữ liệu có nhãn. | Log thụ động có 0 chuyển tiếp đủ điều kiện. Policy nghiên cứu còn cần quan sát có nhãn hành động và căn cứ cho chi phí, gamma. [Nghiệm thu GĐ5](docs/STAGE_05_REPORT.md) |
| 5.5 · Rà soát trước dashboard | Replay LoS/NLoS động theo map và nhánh nhãn cố định. Có công cụ phân tích PLR, throughput, RTT/P95, gap, handover, ping-pong và CPU/RAM. Gateway 13/13, Proxy 5/5 qua Wine, MDP 6/6 và bộ ngoại tuyến 6/6 đạt. | ULog/CSV lịch sử chưa gặp NLoS trong vòng phủ. Cần lượt SITL có che khuất trong phủ, trace đầu cuối và thử lỗi tiến trình đang phục vụ. [Nghiệm thu GĐ5.5](docs/STAGE_05_5_REPORT.md) |
| 5.7 · Đánh giá ngoại tuyến | So tám phương pháp trên 300 lượt ghép cặp. Reward tức thời làm mốc chính, SAW + H/TTT làm mốc ổn định. | [Đối chứng GĐ5.7](docs/ALGORITHM_COMPARISON.md) |
| Kiểm chứng các mô hình MDP trước v3 | Đối chiếu solver bằng nghiệm tham chiếu và thử trên 1.050 lượt tổng hợp mới. Reward tức thời là mốc chính ở đợt nghiên cứu này. | [Quyết định khi đánh giá các mô hình cũ](docs/MDP_FINAL_MODEL.md) · [Kết quả và tái lập](docs/MDP_FINAL_EVALUATION.md) |
| MDP v3 · Handover mặc định | So sánh trên 300 lượt ngoại tuyến và 10 vòng waypoint SITL mỗi chế độ. Cấu hình mặc định dùng Central MDP v3 và Proxy nhận lệnh chuyển từ Central. | Kiểm chứng SITL trên nhiều tuyến và seed. [Nghiệm thu MDP v3](docs/MDP_V3_REPORT.md) |
| 6 · Dashboard | Hai trang Node-RED/FlowFuse chỉ đọc. Network Monitoring hiển thị nguồn trực tiếp. Algorithm Comparison dùng kết quả MDP v3 đã lưu. | [Kiểm thử Firefox](docs/DASHBOARD_TEST_REPORT.md) |
| 7 · Thực nghiệm | Có kế hoạch tách dữ liệu xây dựng mô hình và đánh giá, phân tích thống kê và độ nhạy. | Thu pilot, đánh giá các phương pháp trong cùng điều kiện và báo độ bất định. [Chuẩn bị nghiên cứu](docs/RESEARCH_READINESS_REPORT.md) · [Phương pháp thực nghiệm](docs/research/05_EXPERIMENTAL_METHODOLOGY.md) |

## Chạy cấu hình ba gateway

Theo thứ tự, chạy PX4/Gazebo, mở năm terminal cho Central, A, B, C và Proxy, thêm luồng MAVLink trong console PX4, rồi kết nối QGroundControl. Các lệnh tiến trình PBL3 chạy từ thư mục gốc repo. Mỗi Gateway dùng cùng một `gateway.exe` với file cấu hình riêng.

### 1. Build và chạy trên Ubuntu

Cần Git, MinGW-w64 x86-64, Wine và PX4-Autopilot đã thiết lập Gazebo. Ví dụ dùng đường dẫn `~/pbl3-project` và `~/PX4-Autopilot`. [Cài môi trường PX4 trên Ubuntu](https://docs.px4.io/main/en/dev_setup/dev_env_linux_ubuntu.html)

```bash
sudo apt update
sudo apt install git g++-mingw-w64-x86-64-posix wine python3
git clone --recurse-submodules https://github.com/Duy-OC/pbl3-project.git ~/pbl3-project
cd ~/pbl3-project
git submodule update --init --recursive
mkdir -p bin
x86_64-w64-mingw32-g++-posix -std=c++17 -O2 -iquote src/common -static src/central/central.cpp -o bin/central.exe -lws2_32
x86_64-w64-mingw32-g++-posix -std=c++17 -O2 -iquote src/common -static src/gateway/gateway.cpp -o bin/gateway.exe -lws2_32
x86_64-w64-mingw32-g++-posix -std=c++17 -O2 -static src/proxy/udp_proxy.cpp -o bin/udp_proxy.exe -lws2_32
```

Nếu repo đã có, bắt đầu từ dòng `cd` sau khi cập nhật nhánh. Các lệnh sau dùng `wine`. Có thể dùng `wine64` nếu đó là tên lệnh trên máy.

Mở một terminal Linux cho PX4 và Gazebo. Lệnh `make` khởi động cả hai. Nếu đã có phiên Gazebo mở từ trước, dừng phiên đó trước khi chạy lệnh.

```bash
cd ~/PX4-Autopilot
cp ~/pbl3-project/simulation/worlds/map_PBL3.sdf Tools/simulation/gz/worlds/map_PBL3.sdf
QT_QPA_PLATFORM=xcb PX4_GZ_WORLD=map_PBL3 PX4_GZ_MODEL_POSE="0,0,1,0,0,0" make px4_sitl gz_x500
```

Nếu bản SDF bên PX4 đã được chỉnh riêng, lưu bản đó trước khi chép map từ repo. Nếu đã mở Gazebo riêng, xem cách gắn PX4 vào world đang chạy trong tài liệu Proxy. [PX4 Gazebo](https://docs.px4.io/main/en/sim_gazebo_gz/) · [Khởi động Gazebo và PX4 riêng](docs/udp_proxy.md#chạy-world-map_pbl3)

Mở năm terminal mới. Mỗi terminal chạy `cd ~/pbl3-project` rồi chạy một dòng sau, theo thứ tự.

```bash
wine bin/central.exe --config config/central.json
wine bin/gateway.exe --config config/gateways/gateway_a.json
wine bin/gateway.exe --config config/gateways/gateway_b.json
wine bin/gateway.exe --config config/gateways/gateway_c.json
wine bin/udp_proxy.exe --config config/proxy.json --gateway A
```

### 2. Build và chạy trên Windows

Cài Git và MinGW-w64 x86-64, đưa thư mục chứa `g++.exe` vào PATH, rồi mở PowerShell mới. PX4 và Gazebo chạy trong Ubuntu WSL2 theo hướng dẫn PX4, còn các chương trình PBL3 và QGroundControl chạy trên Windows. [Môi trường PX4 trên WSL2](https://docs.px4.io/main/en/dev_setup/dev_env_windows_wsl) · [Bộ công cụ MinGW-w64 của MSYS2](https://www.msys2.org/docs/environments/)

```powershell
Set-Location $HOME
git clone --recurse-submodules https://github.com/Duy-OC/pbl3-project.git
Set-Location "$HOME\pbl3-project"
git submodule update --init --recursive
g++ --version
.\build.bat
.\scripts\build_udp_proxy.bat
```

Trong Ubuntu WSL2, dùng các lệnh ở phần khởi động PX4/Gazebo trên Ubuntu. Nếu repo PBL3 chỉ có ở Windows, thay đường dẫn nguồn của lệnh `cp` bằng đường dẫn dưới `/mnt/c/Users/…/pbl3-project/` tương ứng.

Mở năm tab PowerShell. Trong mỗi tab, chạy `Set-Location "$HOME\pbl3-project"` rồi chạy một dòng sau.

```powershell
.\bin\central.exe --config .\config\central.json
.\bin\gateway.exe --config .\config\gateways\gateway_a.json
.\bin\gateway.exe --config .\config\gateways\gateway_b.json
.\bin\gateway.exe --config .\config\gateways\gateway_c.json
.\bin\udp_proxy.exe --config .\config\proxy.json --gateway A
```

`--gateway A` đặt Gateway ban đầu. Proxy theo dõi cả A/B/C. Ba Gateway và Central dùng loopback trên Windows. Bước bên dưới chỉ thay IP đích của luồng PX4 nếu đi từ WSL2 sang Windows qua NAT.

### 3. Nối PX4 tới Proxy

Trong console `pxh>`, chạy `mavlink status`. Nếu chưa có instance gửi tới UDP `14600` của Proxy và cổng nguồn `14611` còn trống, chạy lệnh sau khi PX4 và Proxy dùng cùng mạng loopback. Lệnh này áp dụng cho Ubuntu cùng máy và WSL2 ở chế độ mirrored có thể truy cập Windows qua `127.0.0.1`.

```text
mavlink start -u 14611 -o 14600 -t 127.0.0.1 -m onboard
```

Với **WSL2 NAT** và Proxy chạy trên Windows, tìm IP Windows trong terminal Ubuntu WSL2 bằng `ip route show default`. Lấy IP sau `via`, thay cho `127.0.0.1` ở tham số `-t`. Với container mạng riêng, dùng IP của máy Proxy mà container có thể truy cập. Nếu Windows Firewall chặn luồng, cho phép UDP `14600` vào Proxy từ địa chỉ WSL2. [Cách định tuyến WSL2 NAT và mirrored](https://learn.microsoft.com/windows/wsl/networking)

Kiểm tra lại `mavlink status` và chờ Proxy hiện endpoint PX4. Nếu Proxy vẫn `NO_POSITION`, kiểm tra `listener vehicle_local_position` ở PX4. Khi `xy_valid` và `z_valid` đã đúng nhưng chưa thấy bản tin vị trí trên instance, yêu cầu stream ở đúng cổng nguồn.

```text
mavlink stream -u 14611 -s LOCAL_POSITION_NED -r 5
```

### 4. Kết nối QGroundControl qua Central

Đường truyền cần kiểm thử là **QGC ↔ TCP Central ↔ Gateway đang phục vụ ↔ Proxy ↔ PX4**. QGC trên cùng máy với Central dùng TCP `127.0.0.1:5760`. Proxy nhận UDP `14600` từ PX4.

1. Mở **Application Settings → General**. Trong QGC 4.3, cuộn tới **AutoConnect to the following devices** và bỏ chọn riêng **UDP**. Nếu QGC đã bắt kết nối UDP trực tiếp từ PX4, khởi động lại QGC sau khi lưu. Ở QGC mới, tùy chọn UDP có thể nằm trong **Comm Links**.
2. Vào **Application Settings → Comm Links → Add**. Điền **Name** là `PBL3 Central`, **Type** là `TCP`, **Server Address** là `127.0.0.1` và **Port** là `5760`. Nếu QGC ở máy khác, dùng IP máy chạy Central. Có thể để **Automatically Connect on Start** tắt khi kiểm thử từng bước.
3. Bấm **OK**, chọn dòng **PBL3 Central** trong danh sách rồi bấm **Connect**. Khi đã kết nối và cần nối lại, chọn dòng đó, bấm **Disconnect** rồi **Connect**.
4. Quay lại **Fly**. Dùng monitor trạng thái bên dưới để xác nhận telemetry đi qua Central.

Hướng dẫn giao diện chính thức theo phiên bản. [QGC 4.3 General](https://docs.qgroundcontrol.com/Stable_V4.3/en/qgc-user-guide/settings_view/general.html) · [QGC Comm Links](https://docs.qgroundcontrol.com/master/en/qgc-user-guide/settings_view/comm_links.html)

### 5. Xác nhận hệ thống đã lên

| Nơi kiểm tra | Dấu hiệu lúc X500 ở gần điểm spawn trong A |
| --- | --- |
| Central | Log có `mode=mdp` và A/B/C đều hiện UP. Sau khi có telemetry có `route[1]=A`. Khi QGC vào, hiện `clients=1` và bộ đếm chuyển telemetry tăng. |
| Proxy | Log có `Handover=CENTRAL`. Vị trí `VALID`, A `IN_RANGE`, Gateway đang phục vụ là A và `GW fwd` tăng. B/C thường ngoài vùng ở điểm spawn. |
| QGroundControl | Thấy X500 và telemetry cập nhật. Nếu QGC đã hiện xe mà Central vẫn `clients=0`, kiểm tra lại liên kết tự động và cấu hình TCP. |
| Gazebo | Đúng world `map_PBL3`, có X500. Nếu PX4 thiếu cảm biến và vị trí vắng, kiểm tra world và phiên PX4/Gazebo. |

Thử mất phủ bằng cách cho X500 đến gần tọa độ Gazebo `(X=0, Y=+50 m)` trong SITL. Proxy vẫn cập nhật vị trí, cả ba Gateway chuyển `OUT_OF_RANGE` và `GW drop` tăng. Quan sát Gazebo để theo dõi mô phỏng trong đoạn QGC thiếu telemetry. [Kịch bản GĐ1](docs/STAGE_01_REPORT.md)

Các bảng trạng thái cập nhật tại chỗ. Dùng `Ctrl+C` để dừng từng tiến trình. CSV từng lượt nằm trong `out/proxy_metrics/`, `out/gateway_metrics/` và `out/central_metrics/`. `bin/` và `out/` được tạo cục bộ. Node-RED là phần giám sát tùy chọn. Nếu cần xem ba vòng phủ trên bản đồ QGC, có thể dùng tile ảnh cục bộ. [Ba vòng phủ trên QGroundControl](docs/udp_proxy.md#xem-vùng-phủ-trên-qgroundcontrol)

### 6. Thử handover MDP v2 trong PX4 SITL

Để tái lập thử nghiệm v2, dùng `config/central_mdp_v2.json` cho Central và `config/proxy.json` cho Proxy. Chạy ba Gateway và kết nối PX4/QGC như các bước trên.

```bash
wine bin/central.exe --config config/central_mdp_v2.json
wine bin/udp_proxy.exe --config config/proxy.json --gateway A
```

```powershell
.\bin\central.exe --config .\config\central_mdp_v2.json
.\bin\udp_proxy.exe --config .\config\proxy.json --gateway A
```

Trong Central, `reason=table` là quyết định từ bảng MDP, `reason=rssi_fallback` là quyết định dự phòng. Dòng `Handover confirmed` mới xác nhận tuyến đã đổi. Muốn ghi trace request/ACK, đặt `logging.handover_trace_file` trong cấu hình Central thành một tên CSV mới cho mỗi lượt.

Tái lập benchmark và chính sách kèm repo bằng Python 3.10+ với NumPy và Matplotlib. Chạy từ gốc repo và dùng một thư mục đầu ra chưa tồn tại. Seed `20261214203` cố định trong script, manifest ghi seed từng lượt và SHA-256 của đầu vào.

```bash
python3 -m pip install numpy matplotlib
python3 scripts/mdp_handover_v2.py sweep docs/research/mdp_v2/calibration.json out/mdp-v2-rebuild \
  --observations docs/research/mdp_v2/calibration/*-proxy.csv
sha256sum docs/research/mdp_v2/policy_v2.json out/mdp-v2-rebuild/policy_v2.json
```

Trên PowerShell, truyền các đường dẫn observation theo danh sách `$logs` để Python nhận từng CSV.

```powershell
python -m pip install numpy matplotlib
$logs = (Get-ChildItem docs/research/mdp_v2/calibration/*-proxy.csv).FullName
python scripts/mdp_handover_v2.py sweep docs/research/mdp_v2/calibration.json out/mdp-v2-rebuild --observations $logs
Get-FileHash docs/research/mdp_v2/policy_v2.json, out/mdp-v2-rebuild/policy_v2.json
```

Giữ MDP v2 ở chế độ thử nghiệm SITL. Kết quả ghép cặp, mức độ phủ, cách giải riêng bằng `prepare`/`fit`/`solve` và log đối chiếu được lưu trong [báo cáo MDP v2](docs/MDP_V2_EXOGENOUS_REPORT.md).

### 7. Handover MDP v3 và chạy đối chứng

Các lệnh chạy chuẩn ở mục 1 và 2 đã bật MDP v3. `config/central.json` nạp policy v3 và `config/proxy.json` đặt `handover.mode="central"`.

Central ghi `[MDP v3]`, `blk` và `reason=table` khi tra chính sách. `Handover confirmed` cho biết đã nhận ACK. CLI tái lập benchmark, cách chạy 10 vòng SITL và điều kiện đánh giá nằm trong [báo cáo MDP v3](docs/MDP_V3_REPORT.md).

Để chạy đối chứng RSSI, sao chép `config/central.json` trong cùng thư mục, đặt `handover.mode="rssi"` và chạy Central với file đó. Proxy tiếp tục dùng `config/proxy.json`.

### 8. Thử MDP v3 kèm tiêu chí phụ theo tải

Dùng `config/central_mdp_v3_load.json` cho Central và `config/proxy.json` cho Proxy. Cấu hình chạy chuẩn `config/central.json` dùng MDP v3 theo bảng. Tải chỉ là tiêu chí phụ của cấu hình thử nghiệm và nằm ngoài state, Reward của MDP.

| Khóa trong `handover.mdp` | Giá trị thử nghiệm mặc định | Tác dụng |
| --- | ---: | --- |
| `load_tiebreak_q_margin` | 0,02 | Chỉ so tải giữa các Gateway còn sống, còn phủ và có chênh Q trong biên. |
| `load_tiebreak_min_load_gap` | 0,10 | Đích thay thế phải thấp hơn tải gốc ít nhất 10 điểm phần trăm `q/Q`. |
| `load_tiebreak_may_leave_serving` | `false` | Nếu bảng chọn ở lại, tải giữ nguyên lựa chọn đó. |
| `load_tiebreak_cooldown_ms` | 5000 | Sau khi chuyển, chờ 5 giây trước khi cho tải thay đổi hành động gốc. Miễn chờ nếu Gateway đang phục vụ mất phủ. |

Central dùng báo cáo tải còn hạn cho cả đích gốc và đích thay thế. Log ghi `reason=load_tiebreak` khi chọn theo tải và `load_blocked=cooldown|stay|min_gap` khi điều kiện tương ứng chặn phân xử. Ba khóa phụ yêu cầu có biên Q. Để tái lập policy đã công bố, chạy `solve --epsilon .2` và thêm `--action-values` cho bảng thử tải. Trainer mặc định dùng `0,05`. [Kết quả so sánh và lệnh tái lập](docs/MDP_V3_LOAD_REPORT.md)

## Cấu trúc thư mục

Cây dưới đây mô tả các thành phần chính.

```text
PBL3project/
├── build.bat                             # Biên dịch các chương trình trên Windows
├── README.md                             # Tổng quan kiến trúc và vận hành
│
├── bin/
│   ├── udp_proxy.exe                     # Chạy proxy UAV
│   ├── gateway.exe                       # Chạy một phiên gateway A, B hoặc C
│   ├── central.exe                       # Chạy trung tâm định tuyến và handover
│   └── tcpclient.exe                     # Chạy client TCP trên terminal
│
├── src/
│   ├── common/
│   │   ├── config.h                      # Kiểu và thông số cấu hình dùng chung
│   │   ├── config_json.h                 # Bộ đọc JSON dùng chung
│   │   ├── network.h                     # Hàm hỗ trợ socket Winsock
│   │   ├── mavlink_codec.h               # Giải mã và kiểm tra khung MAVLink
│   │   ├── sequence_tracker.h            # Theo dõi số thứ tự và khung thiếu
│   │   ├── time_utils.h                  # Hàm hỗ trợ thời gian và timeout
│   │   ├── qos.h                         # Chính sách chất lượng dịch vụ
│   │   └── envelope.h                    # Định dạng gói nội bộ
│   │
│   ├── proxy/
│   │   ├── udp_proxy.cpp                 # Điều phối vòng nhận/gửi, chuyển tiếp MAVLink hai chiều, gọi các module vị trí, vùng phủ, probe, handover và xuất dữ liệu quan sát
│   │   ├── position_tracker.h            # Lưu mẫu vị trí và vận tốc mới nhất theo UAV, tính tuổi mẫu và nhận diện dữ liệu quá hạn
│   │   ├── coordinate_transform.h        # Chuyển vị trí PX4 sang tọa độ world Gazebo để dùng chung hệ với các trạm
│   │   ├── coverage_model.h              # Tính khoảng cách và đánh giá từng vùng phủ
│   │   ├── coverage_gate.h               # Áp dụng quy tắc cho phép hoặc chặn telemetry, lệnh và probe trên từng đường
│   │   ├── rssi_model.h                  # Ước lượng RSSI mô phỏng riêng cho từng gateway
│   │   ├── link_monitor.h                # Đo RTT, phát hiện timeout và tổng hợp chất lượng theo từng đường
│   │   └── handover_executor.h           # Kiểm tra yêu cầu, đổi đường được chọn, xác nhận kết quả và xử lý yêu cầu đến muộn
│   │
│   ├── gateway/
│   │   ├── gateway.cpp                   # Điều phối chuyển tiếp tại gateway
│   │   ├── uav_manager.h                 # Theo dõi UAV và endpoint
│   │   ├── client_manager.h              # Quản lý client ở chế độ gateway trực tiếp
│   │   ├── statistics.h                  # Tổng hợp thống kê gateway
│   │   ├── probe_handler.h               # Nhận và phản hồi probe
│   │   └── central_link.h                # Trao đổi dữ liệu với central
│   │
│   ├── central/
│   │   ├── central.cpp                   # Điều phối nhận/gửi, gọi các bộ quản lý, chuyển telemetry tới client và định tuyến lệnh về gateway
│   │   ├── gateway_manager.h             # Quản lý đăng ký, theo dõi gateway còn hoạt động và báo cáo các đường ứng viên cho từng UAV
│   │   ├── route_table.h                 # Lưu tuyến đã xác nhận cho từng UAV
│   │   ├── handover_manager.h            # Đánh giá ứng viên, áp dụng hysteresis và thời gian duy trì, tạo yêu cầu chuyển và theo dõi kết quả
│   │   ├── client_manager.h              # Quản lý QGC/TCP client, phân phối telemetry, xử lý gửi từng phần và client chậm
│   │   └── control_policy.h              # Phân biệt client quan sát với client điều khiển, kiểm tra quyền và đích trước khi chuyển lệnh
│   │
│   └── client/
│       └── tcpclient.cpp                 # Nhận và hiển thị telemetry qua TCP
│
├── config/
│   ├── proxy.json                        # Endpoint PX4 và gateway
│   ├── central.json                      # Cổng central, quyền và chính sách handover
│   ├── zones.json                        # Tâm trạm, cao độ và bán kính vùng
│   └── gateways/
│       ├── gateway_a.json                # Định danh và endpoint của A
│       ├── gateway_b.json                # Định danh và endpoint của B
│       └── gateway_c.json                # Định danh và endpoint của C
│
├── simulation/
│   └── worlds/
│       └── map_PBL3.sdf                 # World Giai đoạn 1 với ba vùng 40 m
│
├── dashboard/
│   └── node-red/
│       ├── flows.json                    # Flow nhận và phân phối dữ liệu Node-RED
│       └── uav_view.vue                  # Giao diện UAV và vùng phủ
│
├── scripts/
│   ├── build_udp_proxy.bat               # Biên dịch proxy
│   └── calibrate_proxy_position.py       # Tính phép đổi NED sang world từ mẫu đối chiếu
│
├── logs/
├── tools/
├── tests/
├── docs/
│   └── ketqua/
└── third_party/
    └── mavlink/
```

## Chức năng từng file trong proxy

| File | Dữ liệu xử lý | Chức năng |
| --- | --- | --- |
| `udp_proxy.cpp` | Datagram UDP từ PX4 và gateway, trạng thái đường | Điều phối vòng nhận/gửi, chuyển tiếp MAVLink hai chiều, gọi các module vị trí, vùng phủ, probe, handover và xuất dữ liệu quan sát. |
| `position_tracker.h` | `LOCAL_POSITION_NED`, SYSID, thời điểm nhận | Lưu mẫu vị trí và vận tốc mới nhất theo UAV, tính tuổi mẫu và nhận diện dữ liệu quá hạn. |
| `coordinate_transform.h` | Tọa độ NED, hướng trục và độ lệch gốc | Chuyển vị trí PX4 sang tọa độ world Gazebo để dùng chung hệ với các trạm. |
| `coverage_model.h` | Tọa độ world, tâm và bán kính vùng | Tính khoảng cách ngang và trạng thái trong hoặc ngoài vùng của từng gateway. |
| `coverage_gate.h` | Kết quả vùng, gateway, chiều và loại gói | Áp dụng quy tắc cho phép hoặc chặn telemetry, lệnh và probe trên từng đường. |
| `rssi_model.h` | Khoảng cách 3D tới anten, tham số suy hao | Ước lượng RSSI mô phỏng riêng cho từng gateway. |
| `link_monitor.h` | Probe đang chờ, phản hồi và thời hạn | Đo RTT, phát hiện timeout và tổng hợp chất lượng theo từng đường. |
| `handover_executor.h` | Yêu cầu central, SYSID, phiên và tuyến hiện tại | Kiểm tra yêu cầu, đổi đường được chọn, xác nhận kết quả và xử lý yêu cầu đến muộn. |

## Chức năng từng file trong central

| File | Dữ liệu xử lý | Chức năng |
| --- | --- | --- |
| `central.cpp` | Dữ liệu gateway, kết nối client, sự kiện và timeout | Điều phối nhận/gửi, gọi các bộ quản lý, chuyển telemetry tới client và định tuyến lệnh về gateway. |
| `gateway_manager.h` | Gateway ID, endpoint, phiên và heartbeat | Quản lý đăng ký, theo dõi gateway còn hoạt động và báo cáo các đường ứng viên cho từng UAV. |
| `route_table.h` | SYSID, gateway phục vụ, phiên và trạng thái tuyến | Lưu tuyến đã xác nhận cho từng UAV. Cung cấp tuyến chiều về và cập nhật khi chuyển vùng được xác nhận. |
| `handover_manager.h` | Trạng thái vùng, RSSI, RTT, mất probe và tuyến hiện tại | Đánh giá ứng viên, áp dụng hysteresis và thời gian duy trì, tạo yêu cầu chuyển và theo dõi kết quả. |
| `client_manager.h` | Kết nối và luồng TCP, hàng đợi từng client | Quản lý QGC/TCP client, phân phối telemetry, xử lý gửi từng phần và client chậm. |
| `control_policy.h` | Quyền client, nhóm lệnh và SYSID đích | Phân biệt client quan sát với client điều khiển, kiểm tra quyền và đích trước khi chuyển lệnh. |

## Các nhóm còn lại

| Nhóm | Chức năng |
| --- | --- |
| `src/common/` | Dùng chung kiểu cấu hình, xử lý socket, parser MAVLink, sequence, thời gian, QoS và định dạng gói nội bộ. |
| `src/gateway/` | Nhận/chuyển tiếp MAVLink, quản lý đầu cuối UAV hoặc proxy, trả lời probe, giao tiếp với central và ghi thống kê. `client_manager.h` hỗ trợ luồng dùng gateway trực tiếp. |
| `src/client/` | TCP client theo dõi telemetry trên terminal. |
| `config/` | Mô tả endpoint Proxy, Central, Gateway A/B/C và hình học vùng phủ. |
| `simulation/` và `dashboard/` | Chứa world Gazebo, flow Node-RED và giao diện giám sát. |
| `scripts/`, `tools/`, `tests/` | Hỗ trợ build, vận hành, khảo sát và kiểm tra chức năng. |
| `logs/` và `docs/ketqua/` | Lưu log vận hành và kết quả khảo sát. |
| `third_party/mavlink/` | Thư viện MAVLink dùng để giải mã và kiểm tra khung dữ liệu. |
