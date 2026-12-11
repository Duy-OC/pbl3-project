# Báo cáo nghiệm thu kỹ thuật Giai đoạn 4 — Gateway

Ngày 11/12/2026. Đối chiếu phương trình (8), mục 3.2 của tài liệu toán học v1.1. Phạm vi thực nghiệm là ba instance A/B/C. Gateway gửi metric theo ID cấu hình, Central nhận theo tập Gateway đã khai báo.

Đợt nghiệm thu bổ sung xác nhận sáu mức tải, đối chiếu chính xác 75 dòng Gateway/Central, thử 1/3/4 Gateway và chạy lại tích hợp đạt 9/9. Lượt SITL/Gazebo có tải biến đổi được ghi là **NOT RUN**. [Nghiệm thu bổ sung Giai đoạn 3 và 4](STAGE_03_04_ACCEPTANCE.md)

## A. Thống kê hàng đợi và độ trễ

- Đơn vị của `q_i` và `Q_i` là khung MAVLink chờ gửi UDP xuống UAV. Loại lệnh được xác định bằng `isCommand` hiện có, gồm `COMMAND_LONG` và `COMMAND_INT`. Một lệnh gửi nhiều đích chiếm một khung cho mỗi đích. Mỗi lần thử lại được đưa vào hàng đợi như một khung mới.
- `Q_i = 512` khung lệnh mỗi Gateway. Gateway phục vụ theo thứ tự FIFO hiện có và cấp giới hạn độc lập 512 cho các khung UDP khác dùng chung bộ đệm. Giới hạn tổng của bộ đệm là 1024 khung. Heartbeat, bản tin đọc MAVLink và yêu cầu handover dùng phần dung lượng ngoài lệnh. Telemetry về Central và probe đi qua các đường xử lý riêng.
- `q_i` tăng khi một khung lệnh vào hàng đợi và giảm khi khung rời hàng đợi do gửi thành công, lỗi gửi cuối, hủy vì mất tuyến hoặc mất client. Thử lại vì socket tạm thời chưa ghi được giữ khung trong hàng đợi. Tải `L_i = q_i / Q_i` thuộc [0, 1].
- Mỗi lệnh gửi thành công có hai thời lượng đo bằng đồng hồ đơn điệu. `mean_queue_delay_ms` lấy từ lúc xếp hàng đến lúc bắt đầu lần gửi thành công. `mean_dispatch_processing_ms` lấy từ lúc bắt đầu kiểm tra tuyến cho lần gửi đó đến khi `sendto` trả đủ số byte. Đây là hai trung bình lũy kế từ khi tiến trình bắt đầu. Chỉ số thứ hai giới hạn ở đoạn xử lý khi lấy lệnh ra để gửi, gồm lời gọi hệ điều hành.
- Giữ RTT và mất probe theo định nghĩa Proxy của Giai đoạn 3. Độ trễ Gateway được ghi để quan sát. Công thức tải vẫn chỉ phụ thuộc `q_i/Q_i`.

## B. Trao đổi dữ liệu

Gateway lấy mẫu theo chu kỳ danh định 500 ms, dùng cùng một bản chụp để ghi CSV và gửi UDP. Mỗi lần chạy theo cấu hình A/B/C có CSV riêng tại `out/gateway_metrics/`. Một dòng có `unix_time_ms`, `gateway_id`, số khung lệnh, dung lượng, tải, số mẫu gửi thành công và hai độ trễ. Các cột độ trễ để trống khi số mẫu bằng 0. `sendto` thành công xác nhận hệ điều hành đã nhận datagram để gửi. Việc UAV nhận hoặc thực thi cần đo ở đầu nhận.

CSV Gateway và CSV mẫu được Central chấp nhận tại `out/central_metrics/` dùng chung schema. Ghép hai file theo `gateway_id,session_id,report_seq`. Central lưu thêm giờ nhận `received_unix_ms`. Cột `elapsed_ms` thuộc đồng hồ đơn điệu riêng của tiến trình ghi file. [Đối chiếu CSV và timestamp](STAGE_03_04_ACCEPTANCE.md#b-đối-chiếu-csv-và-timestamp)

Envelope phiên bản 1 có thêm loại bản tin `GatewayLoadReport` mã 10, `sysid = 0` vì tải gắn với Gateway. Payload 32 byte theo thứ tự dưới đây. Số trên dây dùng byte order mạng.

| Trường | Kiểu | Ý nghĩa |
| --- | --- | --- |
| `commandQueued`, `commandCapacity` | 2 × UInt32 | Số khung hiện tại và giới hạn |
| `sentCommandSamples` | UInt64 | Số lần gửi khung lệnh thành công của phiên |
| `unixTimeMs` | UInt64 | Thời điểm lấy mẫu theo giờ Unix của Gateway |
| `meanQueueDelayMs`, `meanDispatchProcessingMs` | 2 × Float32 | Thời lượng theo ms. Khi số mẫu bằng 0, hai trường có giá trị đệm 0 và được hiểu là thiếu. |

Central chỉ nhận mẫu từ phiên và endpoint của Gateway đang hoạt động, bỏ bản trùng, cũ hoặc sai payload và dùng thời điểm nhận để kiểm tra độ mới. Thời hạn mẫu dùng `gateway_timeout_ms` hiện có, bằng 3000 ms ở cấu hình dự án. Báo cáo tải đi độc lập với heartbeat. Dòng trạng thái Central hiện `queue[A]=q/Q`, hoặc `queue[A]=-` khi thiếu hay hết hạn.

`LinkReport` mã 7 giữ định dạng hiện có. RSSI, RT ước lượng, RTT trung bình và mất probe theo v1.1 có trong CSV của Proxy. Đồng bộ các mẫu này với tải Gateway và đưa chúng vào bộ điểm Central thuộc Giai đoạn 5. Với một máy mô phỏng, có thể dùng thời gian Unix để ghép gần nhất theo Gateway. Khi chạy nhiều máy, cần kiểm tra sai lệch đồng hồ trước khi ghép log.

## C. Checklist và kết quả

| Việc đối chiếu | Bằng chứng kiểm thử |
| --- | --- |
| Ba Gateway khởi động độc lập | A/B/C đồng thời đăng ký Central và xuất CSV theo ID riêng. Central nhận đủ ba nguồn tải `0/512`. |
| Chuyển tiếp MAVLink | Kiểm thử TCP/UDP chuyển heartbeat UAV lên client và một khung lệnh từ client qua Central/Gateway A xuống UAV giả lập. So sánh trực tiếp byte đầu và cuối. |
| Chiếm dụng hàng đợi | Giữ có chủ đích 512 khung gồm MAVLink 1 `COMMAND_LONG` và MAVLink 2 `COMMAND_INT`. Mẫu đầy cho `L_i=1`. Gateway loại 12 lệnh vượt ngưỡng, tiếp tục nhận một bản tin đọc ngoài ngưỡng lệnh và giữ thứ tự FIFO. Sau khi xả, `q_i=0` và số lệnh gửi thành công bằng 512. |
| Độ trễ và tải | Ở ca giữ hàng đợi 2400 ms, độ chờ trung bình đạt từ 2400 ms trong kiểm thử. Trung bình xử lý gửi hữu hạn và không âm. Khi chưa gửi lệnh thành công, CSV để trống hai giá trị. Khi mất tuyến, lệnh đang chờ bị hủy và số mẫu gửi thành công vẫn bằng 0. |
| Dữ liệu Gateway–Central | So sánh mẫu hàng đợi đầy giữa CSV và datagram. Central giữ tải từ phiên đã đăng ký khi có mẫu cũ, sai phiên hoặc vượt dung lượng. Khi dừng heartbeat, luồng gói tải không giữ được Gateway ở trạng thái UP. |
| Hồi quy | Build Gateway, Central và Proxy bằng MinGW-w64 với MAVLink đúng commit submodule. Kiểm thử tích hợp Gateway đạt **4/4**, kiểm thử Proxy đạt **5/5**, hai chương trình unit test vị trí và metric đều đạt. Ca relay không cấu hình tái hiện các phép thử PowerShell bằng Python trên Linux. |

Các bài tích hợp dùng MAVLink tổng hợp qua loopback trên Ubuntu/Wine. Độ trễ 2400 ms đến từ tùy chọn giữ hàng đợi của bài thử. Lượt bay SITL có tải biến đổi và phép đo đầu cuối tại UAV vẫn cần để nghiệm thu vận hành.

## D. Chạy và kiểm chứng

Các bản build đã kiểm thử nằm trong `bin/`. Chạy Central và A/B/C trong bốn terminal riêng từ thư mục gốc. Lệnh Gateway dùng cùng một `gateway.exe` với ba cấu hình.

```bash
wine64 bin/central.exe --config config/central.json
wine64 bin/gateway.exe --config config/gateways/gateway_a.json
wine64 bin/gateway.exe --config config/gateways/gateway_b.json
wine64 bin/gateway.exe --config config/gateways/gateway_c.json
```

Mở thêm terminal Proxy và chạy theo mục D của báo cáo Giai đoạn 3 khi thử với PX4/Gazebo. Xem `queue[A]`, `queue[B]` và `queue[C]` ở Central, rồi đối chiếu CSV từng Gateway. [Báo cáo Giai đoạn 3](STAGE_03_REPORT.md#d-cách-nhóm-kiểm-tra-giai-đoạn-3)

Chạy bài thử tích hợp độc lập bằng các cổng loopback được cấp riêng.

```bash
python3 tests/test_gateway_load.py --wine wine64
```

## E. Tệp đã thay đổi

- [gateway.cpp](../src/gateway/gateway.cpp) và [statistics.h](../src/gateway/statistics.h) cập nhật phân loại hàng đợi, đo thời lượng và hiển thị số khung lệnh.
- [config.h](../src/common/config.h) và [envelope.h](../src/common/envelope.h) bổ sung giới hạn lệnh và bản tin tải.
- [central.cpp](../src/central/central.cpp) và [gateway_manager.h](../src/central/gateway_manager.h) nhận và hiển thị mẫu hợp lệ.
- Cấu hình [Gateway A](../config/gateways/gateway_a.json), [Gateway B](../config/gateways/gateway_b.json) và [Gateway C](../config/gateways/gateway_c.json) bật ghi CSV vào `out/gateway_metrics/`.
- [udp_proxy.cpp](../src/proxy/udp_proxy.cpp) và [test_proxy_coverage.py](../tests/test_proxy_coverage.py) sửa lỗi khởi động chế độ relay bằng tham số vị trí. Hồi quy chạy payload 256, 60.000 và 0 byte hai chiều, kiểm tra cổng nguồn phản hồi và endpoint UAV đã học.

Tệp tạo mới của Giai đoạn 4 gồm báo cáo này, bộ ghi CSV và [bài kiểm thử tích hợp](../tests/test_gateway_load.py). Bộ ghi CSV đã được chuyển vào mã dùng chung trong đợt nghiệm thu bổ sung. [Gateway Load CSV](../src/common/gateway_load_csv.h) · [Rà soát LoS/NLoS](STAGE_03_LOS_NLOS_REVIEW.md)
