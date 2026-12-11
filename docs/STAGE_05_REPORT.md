# Báo cáo nghiệm thu Giai đoạn 5 — Central và thuật toán chuyển Gateway

Đối chiếu tài liệu toán học v1.1, mục 4, 5 và 8, cùng [nghiệm thu đầu vào Giai đoạn 3–4](STAGE_03_04_ACCEPTANCE.md). Phạm vi chạy thử gồm A/B/C qua Wine và MAVLink tổng hợp. Central có hai chế độ đối chứng trực tuyến. MDP có chuỗi chuẩn bị dữ liệu, ước lượng, giải và tra chính sách ngoại tuyến.

## A. Bộ metric và luồng chuyển tuyến

Proxy ở chế độ `central` gửi `ProxyMetricsReport` loại 11, payload 39 byte. Các Gateway chuyển tiếp bản tin cho Central. Trường định danh trên header gồm SYSID, ID Gateway, ID đang phục vụ và sequence chung cho cùng lượt lấy mẫu.

| Trường | Đơn vị hoặc biểu diễn | Vai trò |
| --- | --- | --- |
| Phiên Proxy, thời gian nguồn | UInt64, mốc khởi động theo Unix µs và thời điểm mẫu theo Unix ms | Ghép và phân biệt mẫu qua các lần chạy |
| Trạng thái vị trí, vùng phủ và mask hiện diện | Mã vị trí 0 thiếu, 1 hợp lệ, 2 quá hạn, 3 thiếu hiệu chỉnh. Cờ hiện diện cho từng metric. | Tách thiếu vị trí, ngoài vùng và vị trí hợp lệ |
| RSSI và RT ước lượng | dBm và giây. Hai trường Float32 có cờ hiện diện. | Hai đầu vào chấm điểm SAW |
| RTT trung bình và số probe đã xử lý/phản hồi | ms và số gói. Loss dẫn xuất từ hai số đếm. | Quan sát riêng |
| Tải Gateway từ `GatewayLoadReport` loại 10 | `q/Q`, với `q` và `Q` theo khung lệnh | Đầu vào tải của SAW |

Ở Central, các Gateway đang hoạt động cần cung cấp cùng snapshot Proxy trước khi so sánh. Các mẫu quá hạn, khác phiên hoặc khác sequence được loại khỏi phép so sánh. Tải phải còn mới theo cả thời điểm Central nhận và thời điểm nguồn. Dùng `metrics_stale_timeout_ms` hiện có, mặc định 1.500 ms. Các lần chạy kiểm chứng dùng chung một đồng hồ hệ thống. CSV `out/central_metrics/central_proxy_metrics_*.csv` ghi mẫu Proxy Central thực sự nhận, cùng phiên Gateway và thời gian nhận. CSV Gateway Load tiếp tục ghi ở cùng thư mục.

Gateway học endpoint điều khiển của Proxy từ báo cáo metric. Central gửi yêu cầu theo Gateway đích, kèm định danh phiên Proxy và giao dịch. Proxy kiểm tra phiên, SYSID, vị trí và vùng phủ trước khi áp dụng. Yêu cầu lặp của cùng giao dịch được trả lại kết quả cũ. Central đối chiếu ACK rồi cập nhật tuyến. Gói điều khiển handover và báo cáo metric dùng đường quản lý mô phỏng. Telemetry, lệnh và probe tiếp tục chịu điều kiện vùng phủ tương ứng. Nếu vị trí tuyến hiện tại thiếu, bộ chọn giữ trạng thái cho đến khi có đủ bằng chứng mới.

## B. Hai phương pháp đối chứng

- **RSSI ở Central.** So sánh RSSI theo dBm với thiết lập đối chứng v1.1 mặc định `H=5 dB`, `TTT=1 s`, giữ tuyến tối thiểu 3 s. Trọng tâm là tín hiệu và vùng phủ. Chế độ RSSI tự chọn của Proxy vẫn dùng được để tái lập các lượt trước.
- **SAW + Hysteresis + TTT.** Chuẩn hóa RSSI từ −90 đến −40 dBm, RT từ 0 đến 10 s và tải bằng `1-q/Q`. Điểm là trung bình ba giá trị theo công thức (14) và (20), mỗi tiêu chí trọng số 1/3. RTT và loss có cột quan sát riêng. H dùng đơn vị điểm [0,1]. H và TTT phải được khai báo khi bật chế độ `saw`. TTT chỉ tích lũy qua các mẫu mới liên tiếp có cùng ứng viên thỏa điều kiện. Ca thử dùng `H=0,05` và `TTT=1.000 ms` để kiểm tra hành vi, với trạng thái thiếu hoặc quá hạn làm mất điều kiện so sánh.

Để thử Central, dùng cặp cấu hình `Proxy handover.mode=central` và `Central handover.mode=rssi` hoặc `saw`. Với `saw`, điền `handover.saw.hysteresis_score` và `handover.saw.time_to_trigger_ms`. Đặt cùng ID ban đầu ở Central và lệnh `--gateway` của Proxy để đối chiếu kịch bản. Cấu hình mặc định trong repo vẫn khởi động Central ở `manual` và Proxy ở `rssi`.

## C. MDP ngoại tuyến và chi phí chuyển giao

`scripts/mdp_handover.py` dùng trạng thái `(g,k_A,k_B,k_C)`, mức 0 cho liên kết được xác nhận ngoài vùng, mức 1–3 theo công thức (21) và ô trống cho metric thiếu. Hành động là Gateway khả dụng hoặc `NONE` khi cả ba có mức 0. Phần thưởng dùng `(2k-1)/6`, chi phí chuyển giữa hai Gateway là `lambda_ho`, còn mất lựa chọn có phần thưởng `-lambda_loss`. Tham số `gamma` là hệ số chiết khấu. Cả ba cần chỉ định khi giải để giữ đúng vai trò tham số nghiên cứu. Timer H/TTT thuộc các đối chứng.

1. `prepare` ghép hai CSV Central của một lượt thành các bước A/B/C, dựa trên phiên Gateway và các mẫu tải đã tới trước thời điểm nhận đủ dữ liệu của bước đó. Lựa chọn thử nghiệm được ghi bằng một tệp nhãn, với các cột `source_epoch,sysid,sample_seq,action`. Một dòng thiếu nhãn vẫn có thể dùng làm trạng thái kế tiếp của bước có nhãn.
2. `train` đếm chuyển tiếp giữa hai bước kề nhau trong cùng lượt và chỉ ước lượng các hàng có quan sát. Khoảng trống, trạng thái thiếu và hành động chưa ghi đều được thống kê. Việc giải Bellman giới hạn ở tập trạng thái mà mọi hành động khả dụng và các trạng thái kế tiếp đều có đủ quan sát. Policy xuất lý do `unobserved_action` hoặc `unresolved_successor` cho các trạng thái ngoài phần giải được.
3. `query` tra quyết định theo trạng thái. `action: null` nghĩa là chưa giải được từ dữ liệu. `action: "NONE"` là hành động đã giải của trạng thái không có Gateway khả dụng.

Ví dụ từ bộ chuyển tiếp thiết kế để kiểm tra chương trình, với 5 chuyển tiếp, `gamma=0,8`, `lambda_ho=0,1`, `lambda_loss=1`, hai trạng thái có quyết định. Tại `(A,1,3,0)`, kết quả chọn B. Tại `(A,3,1,0)`, kết quả để trống vì thiếu quan sát. Các giá trị chi phí và chiết khấu này thuộc bài kiểm thử, chưa được hiệu chuẩn cho đường bay. Quan sát tổng hợp (`out/stage05_validation/synthetic_mdp_observations.csv`) · Policy kết quả (`out/stage05_validation/synthetic_mdp_policy.json`)

Giữ nguyên các chuyển tiếp và tăng chi phí thử `lambda_ho` lên 2 thì trạng thái `(A,1,3,0)` chọn giữ A. Log chạy SAW qua loopback tạo được 14 snapshot khi ghép theo phiên và sequence. Bản ghi đó thiếu nhãn hành động nghiên cứu, nên bộ ước lượng ghi 0 chuyển tiếp và kết quả có 0/256 trạng thái giải được. Policy chi phí thử cao (`out/stage05_validation/synthetic_high_cost_policy.json`) · Quan sát ghép từ loopback (`out/stage05_validation/passive_observations.csv`)

```bash
python3 scripts/mdp_handover.py query out/stage05_validation/synthetic_mdp_policy.json --serving A --levels 1 3 0
```

Lệnh ghép log của một lượt, sau khi có file ghi hành động thử nghiệm và ngưỡng tuổi tải cho bộ dữ liệu đó:

```bash
python3 scripts/mdp_handover.py prepare <central_proxy.csv> <central_load.csv> <observations.csv> --actions <actions.csv> --max-load-age-ms 1500
python3 scripts/mdp_handover.py train <observations.csv> <policy.json> --gamma <gamma> --lambda-ho <chi-phi-doi> --lambda-loss <chi-phi-mat-ket-noi>
```

## D. Kết quả và công việc cần kiểm chứng

| Checklist | Kết quả | Bằng chứng |
| --- | --- | --- |
| 1. Bộ metric đầu vào | PASS | Schema loại 11, tiếp nhận phiên và mẫu đồng bộ, CSV dữ liệu nhận ở Central. |
| 2–3. Chuẩn hóa và điểm đa tiêu chí | PASS | Unit test SAW theo v1.1, kiểm tra thiếu RT và RTT độc lập với điểm. |
| 4. Mô hình MDP | PASS với dữ liệu tổng hợp | Nhập quan sát, đếm chuyển tiếp, giải Bellman và tra chính sách. Trạng thái không đủ dữ liệu trả về quyết định trống. |
| 5. Chi phí chuyển giao | PASS cho hàm chi phí. Hiệu chuẩn NOT RUN. | Unit test kiểm tra giữ tuyến, đổi Gateway, mất lựa chọn và trường hợp bắt đầu chưa có Gateway. |
| 6. Hysteresis và TTT | PASS | Kiểm tra ngưỡng theo đúng đơn vị, chờ đủ TTT và reset bộ đếm khi thiếu dữ liệu. |
| 7–8. Tổng hợp và tích hợp | PASS | Hai ca RSSI/SAW đều xác nhận A → B qua Central–Gateway–Proxy. Ca SAW còn xác nhận lệnh MAVLink đến đầu UAV giả lập sau khi đổi tuyến. |
| SITL/Gazebo và hiệu năng thuật toán | NOT RUN | Tập log có hành động đủ đại diện, hiệu chuẩn chi phí và phép so sánh PLR, khoảng trống telemetry, thông lượng, ping-pong vẫn cần thu trong các lượt mô phỏng có kiểm soát. |

Bước nghiệm thu SITL là phát lại đường bay cố định trong vùng chồng lấn, lưu ba CSV và sự kiện chuyển tuyến, kiểm tra đầu cuối sau mỗi lần đổi, rồi chạy lại với từng phương pháp đối chứng. Để nghiên cứu MDP, cần các lượt thử mà hành động thực hiện và thời điểm được ghi rõ, kể cả giữ tuyến. Nhật ký của một chính sách đơn lẻ chỉ cung cấp các hành động đã xảy ra trong nhật ký đó.

Kiểm thử đạt 11/11 ca Gateway/Central, 5/5 ca hồi quy Proxy, 6/6 ca MDP, một chương trình unit test SAW và hai chương trình unit test vị trí/metric. Build bằng MinGW-w64 với commit MAVLink `6a7760569ce6d46c56f93163703543d4345e940a`. Các bản đã kiểm thử nằm trong `bin/`. Log tích hợp (`out/stage05_validation/full/`)

## E. Tệp

- **Tạo mới** [saw_handover.h](../src/central/saw_handover.h), [proxy_metrics_csv.h](../src/central/proxy_metrics_csv.h), [mdp_handover.py](../scripts/mdp_handover.py), [test_saw.cpp](../tests/test_saw.cpp), [test_mdp_handover.py](../tests/test_mdp_handover.py) và báo cáo này.
- **Chỉnh sửa** [central.cpp](../src/central/central.cpp), [gateway_manager.h](../src/central/gateway_manager.h), [handover_manager.h](../src/central/handover_manager.h), [route_table.h](../src/central/route_table.h), [envelope.h](../src/common/envelope.h), [gateway.cpp](../src/gateway/gateway.cpp), [udp_proxy.cpp](../src/proxy/udp_proxy.cpp), [proxy_config.h](../src/proxy/proxy_config.h), [central.json](../config/central.json), [test_gateway_load.py](../tests/test_gateway_load.py) và [test_proxy_coverage.py](../tests/test_proxy_coverage.py).

## F. Kiểm thử lại trước Giai đoạn 6

| Nội dung | Kết quả |
| --- | --- |
| Build lại Central, Gateway, Proxy và unit SAW trong thư mục tạm | PASS |
| Unit vị trí, metric Proxy và SAW | PASS 3/3 chương trình |
| MDP offline | PASS 6/6. Policy fixture tái tạo trùng byte. |
| Luồng Gateway–Central–Proxy và hồi quy Proxy | PASS 11/11 và 5/5 qua Wine loopback |
| SITL cùng kịch bản cho các đối chứng, policy MDP trên dữ liệu có nhãn đủ đại diện | NOT RUN |

Log SAW thụ động của đợt chạy lại có 14 snapshot ghép được. Vì thiếu nhãn hành động nghiên cứu, pipeline dùng 0 chuyển tiếp và giải được 0/256 trạng thái. Hai quyết định trong policy fixture là bằng chứng kiểm thử solver. Các bộ đếm tổng như `ho_acks` đứng trước bước kiểm tra ACK và `client_tx_bytes` biểu diễn số byte dự tính chuyển cho client. Để so hiệu năng, cần trace giao dịch và dữ liệu nhận thực tế tại đầu cuối. Log Wine (`out/pre_stage06_audit/wine_tests.log`) · Log native (`out/pre_stage06_audit/native_tests.log`) · Policy dữ liệu thụ động (`out/pre_stage06_audit/passive_policy.json`)

GĐ6 cần phân biệt metric thiếu/quá hạn, vùng phủ, lựa chọn và tuyến đã xác nhận trên dashboard. Trước GĐ7 cần khóa điều kiện RSSI/SAW ghép cặp, thu log có ID gói và đồng hồ chung, lấy pilot đủ đại diện cho chi phí/gamma và tách tập xây mô hình khỏi tập đánh giá. [Tổng kiểm tra GĐ1–5](PROJECT_TECHNICAL_AUDIT.md) · [Sẵn sàng nghiên cứu](RESEARCH_READINESS_REPORT.md)
