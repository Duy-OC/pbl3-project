# Tổng kiểm tra kỹ thuật Giai đoạn 1–5

## Phạm vi và kết luận

Tên đề tài trong hồ sơ gốc là “Thiết kế và mô phỏng hệ thống mở rộng vùng kết nối UAV bằng cơ chế chuyển giao giữa nhiều Gateway sử dụng PX4.” Bối cảnh là quan trắc môi trường diện rộng bằng UAV. Dự án triển khai phân hệ truyền thông và quản lý kết nối đa Gateway. Đo môi trường, hiệu chuẩn cảm biến và chất lượng dữ liệu quan trắc nằm ngoài phạm vi.

Đã đối chiếu các checklist Proxy, Gateway và Central trong hồ sơ trao đổi, báo cáo từng giai đoạn, mục 6 và 8.7 của tài liệu toán học v1.1, cùng checklist theo Issue trong repo. Checklist Issue lưu bằng chứng lịch sử trên nhiều phiên bản. Lượt thử hai UAV ở đó dùng đường chạy Gateway cũ, nên phạm vi thử nghiệm hiện tại vẫn là một UAV qua Central. [Checklist lịch sử](TRINH_TU_KIEM_THU_THEO_ISSUE.md)

| Giai đoạn | Đã triển khai hoặc chốt | Đã thử và phạm vi nghiệm thu | Việc còn mở |
| --- | --- | --- | --- |
| 1 — Nền mô phỏng | X500, world PBL3, A/B/C, QGC qua TCP Central, relay MAVLink | PASS lịch sử SITL → A → Central → TCP/QGC. Tái tính ULog lịch sử PASS. | NOT RUN đường bay mới với toàn bộ bản GĐ5. Thiếu log đồng bộ để đo chất lượng chuyển tuyến. [Báo cáo GĐ1](STAGE_01_REPORT.md) |
| 2 — Phương pháp | V1.1 chốt mô hình, metric, đối chứng, mô hình MDP ứng viên | PASS đối chiếu công thức đã hiện thực và unit test tương ứng. | PENDING dữ liệu cho xác suất, gamma, chi phí và kết quả đánh giá. |
| 3 — Proxy | NED → ENU, vùng phủ, RSSI, RT, probe, CSV và phân lớp vật cản ngoại tuyến | PASS parser, metric, UDP và tái lập 24 dòng LoS/NLoS. | NOT RUN vận tốc và RT trên đường bay mới. Phân lớp vật cản lúc chạy còn PENDING. [Báo cáo GĐ3](STAGE_03_REPORT.md) · [LoS/NLoS](STAGE_03_LOS_NLOS_REVIEW.md) |
| 4 — Gateway | Đăng ký, chuyển tiếp, hàng lệnh hạn mức 512, tải và độ trễ gửi | PASS loopback sáu mức tải, giới hạn khung, mẫu quá hạn và CSV đối chiếu. Có thử 1/3/4 Gateway. | NOT RUN tải biến đổi trong SITL, đo dài hạn và đồng bộ nhiều máy. [Báo cáo GĐ4](STAGE_04_REPORT.md) · [Nghiệm thu bổ sung](STAGE_03_04_ACCEPTANCE.md) |
| 5 — Central | Metric mới, RSSI, SAW + H/TTT, yêu cầu và ACK, MDP ngoại tuyến | PASS loopback hai ca A → B, xác nhận lệnh sau chuyển ở ca SAW và truy vấn MDP trên fixture. | NOT RUN so sánh ba chính sách cùng đường bay trên SITL. PENDING tập hành động để ước lượng MDP. [Báo cáo GĐ5](STAGE_05_REPORT.md) |

## Đối chiếu từng mục checklist

| Mục | Trạng thái có bằng chứng |
| --- | --- |
| GĐ1 — World và X500 | PASS lịch sử cho bản đồ và SITL. PASS đối chiếu lại tâm, bán kính A/B/C với JSON và kiểm tra bản SDF tại PX4. |
| GĐ1 — Cấu hình Proxy, Gateway C, Central và tọa độ | PASS đọc cấu hình, UDP/TCP loopback, đăng ký C và hình học ULog lịch sử. NOT RUN tích hợp SITL với toàn bộ bản GĐ5. |
| GĐ2 — Nguồn, bảng ký hiệu, mô hình | PASS đối chiếu tài liệu và công thức đã hiện thực. PENDING dữ liệu thực nghiệm, tham số chính sách và tuyên bố hiệu quả. |
| GĐ3.1 vị trí/vận tốc | PASS unit và ULog vị trí lịch sử. NOT RUN đối chiếu vận tốc trên đường bay mới. |
| GĐ3.2 và 3.3 vùng phủ/RSSI | PASS A/B/C, kiểm tra điểm tại biên và RSSI theo tham số v1.1. |
| GĐ3.4 vật cản | PASS ngoại tuyến. Runtime dùng nhãn tổng hợp cố định. |
| GĐ3.5–7 metric, unit và CSV | PASS RT, u_T, probe, trạng thái thiếu và hậu xử lý RT quan sát. v1.1 dùng RT và u_T cho mục từng ghi RT/STN. |
| GĐ4.1–2 khởi động và MAVLink | PASS ba Gateway đăng ký, TCP/UDP và đối chiếu frame. |
| GĐ4.3–5 queue, độ trễ và trao đổi | PASS loopback nhiều mức, mẫu quá hạn và giá trị Gateway/Central trùng. |
| GĐ4.6 hồi quy | PASS trên bộ tích hợp hiện hành. |
| GĐ5.1–3 đầu vào, chuẩn hóa, SAW | PASS schema loại 11, tải loại 10, ba tiêu chí, phân biệt mẫu thiếu. |
| GĐ5.4–5 MDP và chi phí | PASS fixture cho công thức, solver và tra cứu. PENDING hiệu chuẩn và policy thực nghiệm. |
| GĐ5.6–8 H/TTT, unit, tích hợp | PASS hai đường A → B trong fixture riêng. NOT RUN so sánh hiệu năng trong điều kiện ghép cặp. |

PASS gắn với phạm vi bài thử. NOT RUN là phép thử chưa thực hiện. PENDING là chức năng hoặc dữ liệu đang thiếu. Checklist gốc giữ nguyên trạng thái.

## Đối chiếu công thức v1.1 với mã

| Công thức | Hiện thực và đơn vị | Kết luận |
| --- | --- | --- |
| (1)–(3) khoảng cách và vùng phủ | Khoảng cách ngang và 3D theo m. Trong vùng nếu r ≤ R. | Khớp. Vị trí thiếu hoặc quá hạn không sinh nhãn trong/ngoài vùng hợp lệ. [coverage_model.h](../src/proxy/coverage_model.h) · [coverage_gate.h](../src/proxy/coverage_gate.h) |
| (4) RSSI | Log-distance theo dBm, p₀ = −40 dBm, n = 2, d₀ = 1 m, shadowing mặc định 0. Suy hao thêm 0/15 dB theo nhãn. | Khớp ở cấu hình v1.1. RSSI và cổng bán kính được tính riêng. [rssi_model.h](../src/proxy/rssi_model.h) · [udp_proxy.cpp](../src/proxy/udp_proxy.cpp) |
| (5) RT quan sát | Dùng mẫu hợp lệ đầu tiên ngoài vùng, đổi chênh `elapsed_ms` sang giây. | Khớp theo độ phân giải log, có cận dưới khi kết thúc sớm. Khoảng hụt mẫu không được biểu diễn trong CSV có thể nối nhầm đoạn. [observe_proxy_rt.py](../scripts/observe_proxy_rt.py) |
| (6)–(7) RT dự báo và u_T | Nghiệm dương ra biên với vận tốc ngang ENU, giây, clip theo 10 s | Khớp. Khi đứng yên ngang, RT để trống và SAW thiếu tiêu chí. [residence_time.h](../src/proxy/residence_time.h) |
| (8) tải Gateway | q/Q, q và Q theo số khung lệnh UDP, Q = 512 | Khớp. Hạn mức khung khác tách riêng trong FIFO chung. Giá trị tức thời khác mức dùng CPU. [gateway.cpp](../src/gateway/gateway.cpp) · [gateway_load_csv.h](../src/common/gateway_load_csv.h) |
| (9)–(11) RTT và mất probe | Monotonic, RTT ms, loss 0–1. Chỉ probe đã có kết quả vào mẫu số. | Khớp cửa sổ 2 s. Legacy loại 7 xuất RTT cuối, loại 11 xuất RTT trung bình và số mẫu. [link_monitor.h](../src/proxy/link_monitor.h) · [envelope.h](../src/common/envelope.h) |
| (12)–(14), (20) chuẩn hóa và SAW | RSSI [−90,−40] dBm, RT [0,10] s, tải 1−q/Q, mỗi thành phần 1/3 | Khớp. Thiếu một tiêu chí thì thiếu điểm. RTT/loss có vai trò quan sát. [saw_handover.h](../src/central/saw_handover.h) |
| (15)–(16), (21)–(27) MDP | Mức 0 và 1–3, A/B/C, reward theo trung điểm trừ chi phí, đếm chuyển tiếp, Bellman | Khớp trong tập trạng thái khép kín đủ quan sát. Tham số của fixture chỉ phục vụ kiểm thử. [mdp_handover.py](../scripts/mdp_handover.py) |
| (17)–(19) chỉ số đầu cuối | PLR, gap telemetry và throughput đã có định nghĩa v1.1 | PENDING bộ dữ liệu có ID gửi/nhận và cửa sổ đo. Bộ đếm hiện có phục vụ chẩn đoán. [Phương pháp thực nghiệm](research/05_EXPERIMENTAL_METHODOLOGY.md) |

## Kiến trúc, schema, đơn vị và timestamp

- Luồng PX4 SITL ↔ Proxy ↔ Gateway theo ID ↔ Central ↔ QGC/TCP. Mặc định là Proxy `rssi` với Central `manual`. Đối chứng RSSI của Central và SAW dùng Proxy `central` và hai chế độ riêng của Central. Central `auto` cũ tham chiếu loại 7 và có điều kiện RTT/loss. Manifest cần phân biệt các đường chạy này. [central.cpp](../src/central/central.cpp) · [handover_executor.h](../src/proxy/handover_executor.h)
- Envelope phiên bản 1 có header 28 byte, ID Gateway tối đa 4 byte và byte order mạng. Loại 7 có 22 byte, loại 10 có 32 byte, loại 11 có 39 byte. Handover hỗ trợ dạng 5 và 13 byte. Loại 11 có mask hiện diện. Mặt quản lý mô phỏng gửi metric từ Gateway ngoài vùng; data và probe chịu cổng vùng phủ theo cấu hình. Đây là giả thiết ảnh hưởng đến thử mất kết nối. [envelope.h](../src/common/envelope.h) · [udp_proxy.cpp](../src/proxy/udp_proxy.cpp)
- `source_epoch` là Unix **µs** lúc khởi động Proxy và dùng như định danh. `source_unix_ms` và `received_unix_ms` dùng **ms**. `elapsed_ms` thuộc đồng hồ đơn điệu của từng tiến trình. `px4_boot_ms` thuộc phiên PX4. ULog `timestamp` trong phép ghép hình học dùng µs cùng đồng hồ PX4. Ghép CSV tải bằng Gateway ID, session và sequence. Ghép mẫu Proxy bằng epoch, SYSID, sequence và Gateway ID. Cần đo sai lệch đồng hồ trước khi trộn log nhiều máy. [CSV tải](../src/common/gateway_load_csv.h) · [CSV Central](../src/central/proxy_metrics_csv.h) · [CSV Proxy](../src/proxy/metrics_csv.h)
- `sent_command_samples` xác nhận gửi ở socket Gateway. `telemetry_rx` đếm envelope Central nhận, `client_tx_bytes` tăng theo lượng dự tính chuyển tới client, `ho_acks` tăng trước bước xác minh. Central còn có đường phục hồi tuyến dựa trên telemetry và mốc im lặng 500 ms. Log chỉ số cần phân biệt yêu cầu, ACK hợp lệ, phục hồi tự động, giao gói và thực thi lệnh. [central.cpp](../src/central/central.cpp) · [route_table.h](../src/central/route_table.h)
- Bộ chọn cần bằng chứng còn mới về Gateway phục vụ và các Gateway online trong snapshot. Mất báo cáo của Gateway đang phục vụ có thể chặn quyết định dù ứng viên khác còn dữ liệu. Cần ca riêng cho mất thiết bị, mặt điều khiển hoặc dữ liệu định vị, ngoài ca ra khỏi vòng phủ. [saw_handover.h](../src/central/saw_handover.h)
- MDP `prepare` lấy tải cùng phiên đã nhận ở mốc nhận cuối của nhóm. Bộ đếm nối `step+1` trong cùng lượt, trong khi chu kỳ thật có jitter. `active_gateway` là lựa chọn tại Proxy. Nghiên cứu cần ghi rõ hành động, tuyến thực sự chuyển telemetry và nguyên nhân thay đổi. [mdp_handover.py](../scripts/mdp_handover.py)

## Vị trí cố định A/B/C và giới hạn mở rộng

| Vị trí | Phân loại |
| --- | --- |
| Cấu hình Proxy, Central và Gateway | A/B/C là mặc định thí nghiệm. Đường chạy `--config` duyệt ID động và có kiểm tra hợp lệ. |
| `build.bat`, profile Gateway A/B, mặc định Central A/B | Preset legacy. Thử nghiệm đa Gateway dùng `gateway.exe` và cấu hình từng ID. |
| Proxy/Winsock và Central/SYSID | Proxy dùng một endpoint PX4 và một SYSID cấu hình, tối đa `FD_SETSIZE−1` Gateway socket. Giá trị 63 với FD_SETSIZE=64 là giới hạn cấu trúc. Central dùng một UDP socket cho Gateway, nhưng đường lệnh client gán `targetSysid=1`. [Proxy](../src/proxy/udp_proxy.cpp) · [Central](../src/central/central.cpp#L367) |
| World, Node-RED, tile QGC | World và giao diện Node-RED có ba vị trí cố định. Tile QGC đọc động `zones.json`. Node-RED hiện nhận JSON mẫu, nối dữ liệu chạy thực thuộc GĐ6. [Node-RED](../dashboard/node-red/README.md) · [tile QGC](../scripts/serve_qgc_coverage.py) |
| MDP ngoại tuyến | A/B/C, tên cột và 256 trạng thái cố định theo v1.1. Fixture 4 Gateway kiểm transport/metric, còn benchmark mở rộng và MDP cho N khác thuộc PENDING. [Phân tích độ phức tạp](research/06_COMPLEXITY_ANALYSIS.md) |

## Kiểm thử lại

| Phép thử | Kết quả | Phạm vi |
| --- | --- | --- |
| Build MinGW-w64 Central, Gateway, Proxy và unit SAW | PASS | Cây mã tạm, đúng commit MAVLink đã ghim |
| Unit vị trí, metric Proxy và SAW | PASS | 3 chương trình gồm parser, metric, ngưỡng và TTT |
| MDP | PASS 6/6 | Unit/CLI đạt. Tái tạo policy fixture trùng byte. Lượt SAW loopback ghép được 14 snapshot, cho 0 chuyển tiếp vì thiếu nhãn hành động. |
| Tích hợp Gateway–Central–Proxy | PASS 11/11 | Wine loopback, gồm RSSI/SAW A → B, tải, log, quá hạn và 1/3/4 Gateway |
| Hồi quy Proxy | PASS 5/5 | Vùng phủ, CSV, trạng thái quá hạn và relay UDP |
| SDF và LoS/NLoS | PASS | CSV trùng kết quả đã lưu. SDF repo và thư mục PX4 trùng byte. |
| ULog lịch sử | PASS | 58.012 mẫu xy/z hợp lệ trong khoảng timestamp ground truth. P95 sai số ngang 0,470262 m. Có 4.149 mẫu cùng ngoài cả ba vòng. |
| PowerShell gốc, SITL mới, đa đồng hồ, RF | NOT RUN | PowerShell thiếu. SITL mới, đồng bộ nhiều máy và đo RF cần phép thử riêng. |

Bản kiểm thử dùng Ubuntu 26.04.1 LTS, Wine 10.0, MinGW-w64 GCC 13 Posix, G++ native 15.2.0 và Python 3.14.4. Build và chạy thử trong thư mục tạm với MAVLink commit `6a7760569ce6d46c56f93163703543d4345e940a`. Manifest ghi commit nền và SHA-256 của nội dung thực tế vì nguồn có thay đổi cục bộ. Log Wine (`out/pre_stage06_audit/wine_tests.log`) · Log native (`out/pre_stage06_audit/native_tests.log`) · ULog (`out/pre_stage06_audit/stage01_ulog_replay.json`) · Manifest (`out/pre_stage06_audit/manifest_sha256.json`)

Lượt kiểm toán cũng ghép lại 75 dòng tải lịch sử của GĐ3–4 theo Gateway ID, session và sequence. Tất cả các trường chung trùng khớp giữa CSV Gateway và Central. Với ULog, lọc xy/z hợp lệ và giá trị hữu hạn trong khoảng ground truth, nội suy ground truth theo `timestamp` của PX4 rồi đổi trục về ENU. Số liệu P95 là phân vị sai số ngang trong lượt này. [Nguồn bằng chứng tải GĐ3–4](STAGE_03_04_ACCEPTANCE.md#f-kết-quả-nghiệm-thu)

## Các việc cần bổ sung trước Giai đoạn 7

1. Chốt nguồn hiển thị GĐ6 để tách trạng thái Gateway online, UAV trong vùng, metric thiếu/quá hạn, quyết định và tuyến đã xác nhận.
2. Thu sự kiện và ID gói đầu cuối, timestamp, byte nhận hợp lệ, nguyên nhân đổi tuyến. Kiểm thử ghép file và dữ liệu thiếu, khởi động lại, đồng bộ nhiều đồng hồ nếu phân tán.
3. Lấy pilot SITL đồng bộ trên đường bay đã khai báo. Khóa điều kiện đối chứng, mốc tải, cửa sổ đo và quy tắc xử lý thiếu.
4. Thu chuỗi có nhãn hành động để kiểm tra độ phủ trạng thái–hành động, tính Markov, gamma và chi phí. Tách tập xây mô hình, tập chọn tham số và tập đánh giá.
5. Lưu log thô, manifest, script xử lý và báo cáo cả ca kết quả âm hoặc chưa kết luận được.

Danh sách tệp thay đổi và tệp mới nằm trong [Báo cáo sẵn sàng nghiên cứu](RESEARCH_READINESS_REPORT.md).
