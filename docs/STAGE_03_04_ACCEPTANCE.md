# Nghiệm thu bổ sung Giai đoạn 3 và 4 trước Giai đoạn 5

Ngày 11/12/2026. Đối chiếu [báo cáo Proxy](STAGE_03_REPORT.md), [rà soát LoS/NLoS](STAGE_03_LOS_NLOS_REVIEW.md), [báo cáo Gateway](STAGE_04_REPORT.md) và `PBL3_Giai_doan_2_Cong_thuc_thong_nhat_v1_1_MDP.docx`, đặc biệt các mục 2, 3.2, 4.1 và 8. Các phép thử ở đây dùng mạng loopback và MAVLink tổng hợp, với công thức v1.1 và cơ chế chọn tuyến hiện hành.

## A. Tải hàng đợi và tác động của chu kỳ lấy mẫu

Trong bài thử bậc tải, client TCP đưa lệnh MAVLink qua Central vào Gateway A. Dùng tùy chọn giữ lệnh trong hàng để phân lập từng mức. Tại mỗi mức, kiểm tra `q_i`, `Q_i`, tỷ số CSV và bản Central đã chấp nhận. Bài thử tải đầy riêng kiểm tra phân loại MAVLink 1/2, từ chối lệnh vượt sức chứa, bản tin đọc dùng phần dung lượng riêng, thứ tự FIFO và số khung đã gửi sau khi xả.

| Số khung lệnh chờ `q_i` | Sức chứa `Q_i` | Tải `L_i` |
| ---: | ---: | ---: |
| 0 | 512 | 0 |
| 32 | 512 | 0,0625 |
| 128 | 512 | 0,25 |
| 256 | 512 | 0,50 |
| 384 | 512 | 0,75 |
| 512 | 512 | 1 |

CSV ghi mức chiếm tại thời điểm lấy mẫu. Bài thử gửi sáu đợt, mỗi đợt 12 lệnh, ngay sau mẫu hàng rỗng và đặt tùy chọn giữ lệnh 80 ms. UAV giả lập đếm số khung nhận được. Nếu `q_i=0` ở tất cả mẫu giữa hai mốc nhưng bộ đếm `sent_command_samples` tăng 12, đợt tải đã được xử lý giữa các mốc và bị bỏ qua trong chuỗi `q_i`. Bộ đếm cho biết số khung gửi thành công, còn đỉnh hàng đợi trong khoảng giữa hai mẫu vẫn chưa xác định.

Lượt thử cuối nhận đủ 72 lệnh. Cả 6/6 đợt nằm giữa các mẫu `q_i`. Trong ca xung ngắn, 12 khoảng cách mẫu trải từ 603 đến 632 ms, trung vị 605,5 ms. Ca bậc tải có 10 khoảng cách từ 500 đến 690 ms, trung vị 601,5 ms. Đây là quan sát của vòng lặp hiện tại trong môi trường Wine, không phải giới hạn của lịch lấy mẫu.

Đối chứng ngoại tuyến quét toàn bộ 500 vị trí bắt đầu cách nhau 1 ms của một xung tải trong chu kỳ lấy mẫu lý tưởng. Xung tính từ đầu mút đóng đến đầu mút mở. Kết quả dưới đây mô tả độ nhạy theo pha, với các khoảng cách mẫu đúng 500 ms.

| Thời lượng xung | Số pha có ít nhất một mẫu trong xung | Số pha bị bỏ qua |
| ---: | ---: | ---: |
| 50 ms | 50/500 | 450/500 |
| 100 ms | 100/500 | 400/500 |
| 250 ms | 250/500 | 250/500 |
| 500 ms | 500/500 | 0/500 |
| 1.000 ms | 500/500 | 0/500 |

Lịch chạy của Gateway dùng vòng lặp sự kiện và đồng hồ đơn điệu. Chu kỳ 500 ms là mốc danh định. Khoảng cách mẫu thực tế có thể dài hơn, nên xung kéo dài đúng 500 ms cũng có thể rơi giữa hai mốc. Nếu cần đánh giá đỉnh, thời gian đầy queue hoặc tích phân tải, cần thu sự kiện vào/ra hàng hoặc bổ sung thống kê theo cửa sổ. Đợt này giữ chu kỳ hiện hành và ghi thêm `elapsed_ms` để kiểm tra khoảng cách mẫu thực tế.

## B. Đối chiếu CSV và timestamp

- **Gateway → Central.** Ghép chính xác bằng `gateway_id, session_id, report_seq` trong cùng lượt. So sánh thời điểm nguồn, `q_i`, `Q_i`, tỷ số, số mẫu gửi và hai giá trị độ trễ. CSV Central chỉ ghi datagram được chấp nhận. `udp_sent=1` ở Gateway là lệnh gửi UDP được hệ điều hành chấp nhận. Các dòng thiếu phía Central cần kiểm tra riêng vì có thể mất trên đường truyền hoặc bị bộ nhận loại.
- **Thời gian Gateway.** `unix_time_ms` là giờ hệ thống tại nguồn lúc lấy mẫu. `elapsed_ms` là thời gian đơn điệu tính từ mốc khởi tạo Gateway, dùng cho khoảng cách mẫu và thứ tự trong một file. Hai độ trễ lũy kế cũng lấy trên đồng hồ đơn điệu của Gateway.
- **Thời gian Central.** `unix_time_ms` vẫn là giá trị do Gateway gửi. `received_unix_ms` là giờ hệ thống khi Central xử lý mẫu nhận được. `elapsed_ms` thuộc đồng hồ đơn điệu riêng của Central, lấy quanh lần `recvfrom` trả datagram. Không dùng sự chênh giữa hai `elapsed_ms` của các tiến trình để đo độ trễ. Chênh lệch hai timestamp Unix còn phụ thuộc sai lệch đồng hồ, độ phân giải ms và lịch xử lý ở user space.
- **Thời gian Proxy.** `unix_ms` là giờ máy chạy Proxy tại lúc xuất mẫu. `elapsed_ms` thuộc riêng lượt Proxy. `px4_boot_ms` là mốc tính từ lúc PX4 khởi động, có thể reset. `position_age_ms` là tuổi của vị trí tính bằng đồng hồ đơn điệu tại Proxy.
- **Ghép ba nguồn.** Ghi rõ bộ file cùng lượt và ID Gateway. Dùng khóa phiên và sequence để xác nhận Central đã nhận bản tải từ Gateway. Bài thử cùng máy minh họa phép ghép theo UTC ms bằng mẫu tải gần nhất về quá khứ, đã có ở Central vào thời điểm mẫu Proxy và nằm trong ngưỡng quá hạn tải hiện có 3.000 ms. Chưa dùng phép ghép này làm quy tắc chấm điểm. Các file cũ chỉ có timestamp cần giữ riêng theo lượt. Khi nhiều máy, cần kiểm tra lệch và trôi giờ bằng cơ chế đồng bộ hoặc mốc chung trước khi ghép. Tránh nối mẫu qua các lần khởi động lại. Với nhiều UAV, khóa mẫu Proxy còn cần định danh lượt và `sysid`, còn tải Gateway là theo toàn Gateway.

Đối chiếu chính xác cả 75 dòng Central trong bốn ca có Gateway thật, gồm 11 dòng bậc tải, 6 dòng ca một Gateway, 24 dòng ca bốn Gateway và 34 dòng ca A/B/C. Tất cả khớp CSV Gateway và các trường dữ liệu chung. Chênh giữa timestamp Unix nhận và timestamp Unix nguồn nằm trong 0–1 ms trên máy này. Các ca một và bốn Gateway tạo 20 cặp ghép Proxy–Gateway–Central, có tuổi mẫu tải từ 116 đến 131 ms.

## C. Schema, đơn vị, thiếu và quá hạn

| Trường hoặc nhóm | Nguồn và đơn vị | Giá trị thiếu và thời hạn |
| --- | --- | --- |
| Vị trí, vận tốc, khoảng cách | Proxy CSV, ENU m, m/s, khoảng cách ngang và 3D bằng m | `position_status` phân biệt `NO_POSITION`, `STALE`, `TRANSFORM_NOT_CONFIGURED`, `VALID`. Tọa độ world và metric cần vị trí để trống khi vị trí thiếu hoặc quá hạn. Cấu hình hiện tại dùng 3.000 ms kể từ khi nhận vị trí. |
| Phủ sóng, nhãn và RSSI | Proxy CSV, `in_range` 0/1, `synthetic_channel` theo cấu hình, suy hao bổ sung dB, RSSI dBm | `in_range=0` có nghĩa là vị trí hợp lệ ở ngoài vùng. Ô trống biểu thị chưa đánh giá được. Nhãn và suy hao theo kịch bản vẫn được xuất khi thiếu vị trí, còn RSSI để trống. |
| `rt_est_s`, `u_t`, `rt_obs_s` | Proxy CSV và script hậu xử lý, giây cho RT, `u_t` không đơn vị | RT ước lượng thiếu khi không có vị trí/vận tốc hợp lệ, UAV đứng yên theo phương ngang hoặc ngoài vùng. RT quan sát chỉ có khi ghi được lần ra vùng và dùng để đối chiếu. |
| Probe | Proxy CSV, RTT trung bình ms, loss tỷ lệ 0–1, số probe theo gói | `probe_n_ok=0` thì RTT trung bình trống. `probe_n_sent=0` thì loss trống. Hai số đếm phản ánh probe đã có kết quả trong cửa sổ 2 s. Timeout 500 ms và chu kỳ 100 ms giữ theo v1.1. |
| `GatewayLoadReport` mã 10 | Gateway gửi Central, `q,Q` theo khung, tải tỷ lệ 0–1 dẫn xuất từ `q/Q`, byte order mạng | Mẫu hợp lệ có `Q>0` và `0 ≤ q ≤ Q`. `q=0` là hàng rỗng. Mẫu vắng/hết hạn hiện `-` ở Central. Tải quá hạn khi thời gian kể từ lần nhận hợp lệ vượt `gateway_timeout_ms` hoặc Gateway hết hạn theo lần nhận bản tin cập nhật trạng thái gần nhất. Telemetry và heartbeat có thể cập nhật trạng thái này, còn gói tải chạy riêng. Tuổi này tính theo lúc **nhận**, nên một datagram đến rất muộn vẫn cần kiểm tra tuổi nguồn trước khi dùng cho phân tích. |
| Hai độ trễ Gateway | Gateway/Central CSV, ms, trung bình lũy kế của các khung gửi thành công | Khi `sent_command_samples=0`, hai giá trị đệm trên dây tương ứng với ô trống ở CSV. Khi đã có mẫu, số 0 là giá trị có thể ghi được ở độ phân giải đang dùng. |
| `LinkReport` mã 7 | Proxy → Gateway → Central, RSSI dBm, RTT **cuối** ms, loss tỷ lệ và cờ trạng thái cũ | Payload 22 byte dùng `-120` cho RSSI thiếu và `0` cho một số trường thiếu. Nó không mang `rt_est_s`, `u_t`, thời gian nguồn hay RTT **trung bình**. Ngưỡng độ mới của nhánh Central cũ là 1.500 ms và dùng thời điểm nhận. Dùng CSV Proxy cho dữ liệu v1.1 trong phân tích ngoại tuyến. |

Điểm còn thiếu cho Giai đoạn 5 là schema trực tuyến biểu diễn đầy đủ nguồn Proxy, trạng thái hiện diện từng metric và tuổi của từng mẫu. Tải Gateway theo phiên đã có schema trên dây. Để ghép trực tuyến, cần quy định rõ phiên Proxy, mốc thời gian, số mẫu RTT/loss, cách báo thiếu/quá hạn, và cách xử lý mẫu ngoài vùng. Bản tin `LinkReport` cũ vẫn phục vụ luồng hiện hành. V1.1 yêu cầu giữ dữ liệu thiếu riêng với dữ liệu xác nhận không khả dụng. Mẫu thiếu cần được ghi nhận trước khi tính điểm hoặc xây chuỗi trạng thái.

## D. LoS/NLoS và số lượng Gateway

- Chạy lại script ngoại tuyến cho CSV trùng nội dung với bản đã lưu. Trong 24 cặp vị trí–Gateway, 12 cặp nằm trong vùng gồm 9 LoS và 3 NLoS theo giao với khối thân nhà. Hai cột đối chứng chênh đúng 15 dB ở cùng vị trí. Đây là mức suy hao giả định của v1.1. Map trong repo và bản trong thư mục world của PX4 trùng nội dung khi đối chiếu. [Rà soát LoS/NLoS](STAGE_03_LOS_NLOS_REVIEW.md)
- Giới hạn còn lại gồm kiểm tra sát mép vật cản và tọa độ khi bay, nguồn nhãn hình học theo thời gian thực, vật liệu, cây, nhiễu xạ, phản xạ, miền Fresnel, cùng dữ liệu RF độc lập để hiệu chuẩn. Proxy khi chạy vẫn dùng nhãn tổng hợp cố định theo Gateway. RTT và loss trên loopback là các số đo mạng của bài thử.
- A/B/C vẫn là cấu hình thí nghiệm v1.1. Dùng thêm cấu hình tạm **1 Gateway** với `GW07` và **4 Gateway** với `GW07/B002/C003/D004` để thử đăng ký, probe, tọa độ ENU, log và việc Central nhận đủ tải. Proxy, Gateway và Central đều kiểm tra ID theo giới hạn 1–4 byte của trường trên dây. Proxy bác ID trùng trong cấu hình endpoint hoặc vùng. Với build Winsock mặc định, một Proxy giữ một socket PX4 và tối đa `FD_SETSIZE-1` socket Gateway, tức 63 nếu `FD_SETSIZE=64`. Đợt này thử 1, 3 và 4 Gateway. Bài toán MDP ba tài nguyên của v1.1 giữ nguyên phạm vi.

## E. Kiểm chứng còn lại trên SITL/Gazebo

1. Chạy PX4/Gazebo world `map_PBL3`, Central, Gateway A/B/C và Proxy cùng lượt. Lưu riêng CSV Proxy, CSV từng Gateway và CSV Central. Ghi lại thời điểm bắt đầu cùng cấu hình và `SYSID`.
2. Lấy `LOCAL_POSITION_NED` và pose X500 ở Gazebo cho các đoạn bay theo Đông, Bắc và lên cao. So vị trí, dấu vận tốc NED → ENU và độ tuổi mẫu. Khi bay ra khỏi A, đối chiếu `rt_est_s` trước lúc ra với `rt_obs_s` hậu xử lý và giữ các mẫu bị cắt cụt theo hướng dẫn Giai đoạn 3.
3. Chạy đoạn LoS và đoạn khuất nhà theo các tọa độ trong báo cáo ngoại tuyến. Ghi lại nhãn cấu hình và đối chiếu hình học riêng. Nếu test suy hao tổng hợp, chạy hai lượt cùng vị trí và đổi nhãn có chủ đích. Đối chiếu vật cản theo thời gian thực cần chức năng phân loại khi chạy.
4. Ghi một lượt tải thấp và một lượt có đợt gửi lệnh chỉ trong môi trường giả lập. Ghép Gateway/Central bằng khóa phiên, rồi so với mốc Proxy. Ghi số mẫu thiếu, độ lệch ghép và khoảng cách lấy mẫu. Các giá trị này là điều kiện để chuẩn bị đầu vào Giai đoạn 5.

## F. Kết quả nghiệm thu

| Nhóm nghiệm thu | Kết quả | Ghi chú |
| --- | --- | --- |
| Công thức tải và sức chứa ở 6 mức | PASS | Khớp `q/Q` giữa mạng tổng hợp, CSV Gateway và CSV Central. Bài xả tải xác nhận nhận 512 lệnh, loại lượng vượt ngưỡng và nhận được bản tin đọc. |
| Chu kỳ lấy mẫu Gateway | PASS | Đã đo khoảng cách mẫu và xác nhận tải ngắn có thể rơi giữa các mẫu. Kết quả không bảo đảm bắt được đỉnh. |
| Ghép log cùng máy và kiểm tra schema tải | PASS | 75 dòng Gateway/Central trùng. Kiểm thử xác nhận mẫu quá hạn trong lúc heartbeat vẫn UP, mẫu sai phiên/cũ không thay kết quả và ô trống khác với 0. |
| LoS/NLoS ngoại tuyến và độ lặp | PASS | Tái tạo 24 dòng và đối chiếu lại đầu vào SDF cùng các giả thiết. |
| Số lượng Gateway | PASS | Thử cấu hình 1, 3, 4 Gateway. Ở lượt đầu, hai ca ID mới FAIL vì fixture đặt yaw 0 trong khi kỳ vọng hệ ENU với yaw π/2. Sửa fixture, giữ nguyên công thức tọa độ, hai ca chạy lại đều PASS. |
| Unit test | PASS | `test_position_tracker.cpp` và `test_proxy_metrics.cpp` trên G++ native. |
| Integration test | PASS | `test_gateway_load.py` 9/9 và `test_proxy_coverage.py` 5/5 qua Wine, dùng header MAVLink commit `6a7760569ce6d46c56f93163703543d4345e940a`. |
| PowerShell nguyên bản | NOT RUN | Máy thử thiếu PowerShell. Ca relay tương đương kiểm tra bằng Python/Wine và đã đạt. |
| SITL/Gazebo trực tiếp, đồng bộ nhiều máy, đo RF | NOT RUN | Còn phần kiểm chứng ở mục E, gồm NED/ENU thực, RT trên đường bay, nhãn vật cản khi chạy và ghép nhiều đồng hồ. Phép đo RF là bài kiểm chứng riêng nếu dùng để hiệu chuẩn suy hao. |

Bằng chứng gồm CSV và log từng bài thử (`out/stage04_acceptance_final/`), trong đó `sampling_result.txt` ghi kết quả xung ngắn và `causal_sync.csv` ghi khóa ghép ba nguồn. Tái chạy từ thư mục dự án với một đường dẫn bằng chứng mới.

```bash
python3 tests/test_gateway_load.py --wine wine64 --evidence-dir out/stage04_acceptance_replay
python3 scripts/evaluate_los_nlos.py > /tmp/pbl3_los_nlos_replay.csv
diff -u docs/STAGE_03_LOS_NLOS_SYNTHETIC.csv /tmp/pbl3_los_nlos_replay.csv
```

Tải đã nghiệm thu theo phương trình (8). Hợp đồng metric trực tuyến của Proxy, ngưỡng ghép dựa trên dữ liệu SITL và hiệu quả quyết định vẫn là công việc Giai đoạn 5. Kết quả thử tải và phép ghép ở đây chưa cung cấp phân phối chuyển trạng thái.

## G. Tệp thay đổi trong đợt nghiệm thu bổ sung

- **Cập nhật báo cáo** [STAGE_03_REPORT.md](STAGE_03_REPORT.md), [STAGE_03_LOS_NLOS_REVIEW.md](STAGE_03_LOS_NLOS_REVIEW.md) và [STAGE_04_REPORT.md](STAGE_04_REPORT.md).
- **Chỉnh mã và cấu hình** [gateway.cpp](../src/gateway/gateway.cpp), [central.cpp](../src/central/central.cpp), [gateway_manager.h](../src/central/gateway_manager.h), [envelope.h](../src/common/envelope.h), [proxy_config.h](../src/proxy/proxy_config.h) và [central.json](../config/central.json).
- **Chỉnh kiểm thử** [test_gateway_load.py](../tests/test_gateway_load.py) và [test_proxy_coverage.py](../tests/test_proxy_coverage.py).
- **Tệp mới** gồm báo cáo này và [gateway_load_csv.h](../src/common/gateway_load_csv.h). Bộ ghi CSV dùng chung được chuyển từ `src/gateway/load_metrics_csv.h` để cả Gateway và Central dùng chung cách mã hóa cột. Các file chạy thử nằm trong `out/`. Bản build Central, Gateway và Proxy tương ứng nằm trong `bin/`.
