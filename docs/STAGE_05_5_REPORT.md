# Báo cáo nghiệm thu Giai đoạn 5.5

**Tên đề tài**

Thiết kế và mô phỏng hệ thống mở rộng vùng kết nối UAV bằng cơ chế chuyển giao giữa nhiều Gateway sử dụng PX4.

Bối cảnh là phân hệ truyền thông đa Gateway cho quan trắc môi trường diện rộng bằng UAV. Phạm vi gồm replay dữ liệu SITL đã lưu, kiểm thử loopback, đối chiếu v1.1 và công cụ phân tích ngoại tuyến trước GĐ6. Công thức, trọng số, tham số mặc định và mã chạy C++ được giữ nguyên. Nguồn đối chiếu gồm tài liệu toán học v1.1 và các báo cáo [LoS/NLoS](STAGE_03_LOS_NLOS_REVIEW.md), [GĐ4](STAGE_04_REPORT.md), [GĐ5](STAGE_05_REPORT.md), [tổng kiểm tra kỹ thuật](PROJECT_TECHNICAL_AUDIT.md) và [sẵn sàng nghiên cứu](RESEARCH_READINESS_REPORT.md).

## 1. LoS/NLoS biến thiên theo dữ liệu đã ghi

`replay_los_nlos.py` đọc chuỗi pose từ CSV Proxy hoặc ULog PX4. Mỗi mẫu, script kiểm tra giao đoạn thẳng anten–UAV với các khối va chạm thân nhà trong `map_PBL3.sdf`. Giao một hoặc nhiều nhà cho nhãn NLoS và suy hao bổ sung 15 dB. Không giao cho nhãn LoS và 0 dB. RSSI sau đó tính bằng cùng công thức log-distance (4). Hai nhánh dùng đúng cùng pose, khoảng cách và tham số RF tổng hợp. Nhánh đối chứng lấy nhãn cố định từ `synthetic_channel`. CSV có cờ vùng phủ riêng, hai nhãn, hai mức suy hao và RSSI tương ứng, cùng danh sách nhà chắn.

Hình học xác định tia trực tiếp có bị che. Tập xét gồm 12 hộp tĩnh của các `body_collision`, bỏ qua phần cây hiển thị. Bản SDF trong repo và bản PX4 đang dùng có cùng SHA-256. 15 dB là mức giả định của v1.1 phục vụ nghiên cứu mô phỏng, áp dụng một lần cho mỗi liên kết. Replay đặt shadowing bằng 0 theo cấu hình v1.1 đang dùng. Mức suy hao và kết quả RSSI đều là giá trị mô phỏng. Các vật liệu, phản xạ, nhiễu xạ, điện từ chuyên sâu và hiệu chuẩn RF nằm ngoài phạm vi này. Nhãn runtime của Proxy tiếp tục phục vụ nhánh đối chứng cố định. Nhánh nghiên cứu động ở đây chạy ngoại tuyến trên cùng dữ liệu vị trí. [Map PBL3](../simulation/worlds/map_PBL3.sdf) · [Phạm vi hình học và tài liệu RF](STAGE_03_LOS_NLOS_REVIEW.md)

| Nguồn | Số mẫu Gateway | Chuyển nhãn liền nhau | NLoS trong vòng phủ |
| --- | ---: | ---: | ---: |
| ULog lịch sử `18_02_56.ulg` | 174.876 dòng, 174.045 dòng có nhãn | 8, gồm B hai lần và C sáu lần | 0 trên 53.854 mẫu trong phủ |
| CSV Proxy đã có `proxy_metrics_1797000017164_340.csv` | 8.889 dòng, 8.886 dòng có nhãn | 2, ở C | 0 trên 3.023 mẫu trong phủ |

Ở ULog, 174.036 cặp có cả nhãn từ pose ước lượng và nhãn hình học từ ground truth nội suy trên đồng hồ PX4. Hai nhãn trùng 173.799 cặp. Trong 237 cặp lệch, 233 cặp pose ước lượng cho LoS và ground truth cho NLoS, 4 cặp theo chiều ngược lại. Ground truth dùng đối chiếu vị trí và phép giao hình học. 831 dòng ULog thiếu nhãn từ pose ước lượng. CSV Proxy có ba dòng thiếu nhãn. Các đoạn thiếu pose, pose trong khối nhà hoặc gián đoạn quá ngưỡng đã khai báo không tạo chuyển nhãn giả.

Hai lượt ghi trên chưa quan sát được NLoS trong vùng phủ. Ca kiểm thử có kiểm soát dùng ba pose `(-4,36,5)`, `(-12,36,5)`, `(-12,36,20)`. Cả ba ở trong vòng A và cho chuỗi LoS → NLoS → LoS. Kiểm thử xác nhận RSSI giảm đúng 15 dB so với đối chứng cùng vị trí tại mẫu NLoS. Ca này kiểm chứng thuật toán hình học. Lượt bay SITL có chủ đích qua vùng khuất trong phủ vẫn **NOT RUN**. CSV và bản tóm tắt chỉ số (`out/stage05_5/los_summary.json`)

Dữ liệu Proxy dùng `source_time_us` quy từ `elapsed_ms`, thuộc đồng hồ của lượt Proxy. ULog dùng µs theo đồng hồ PX4, ground truth NED được đổi sang ENU trước khi đối chiếu. Cửa sổ phân đoạn của hai replay dùng giới hạn gián đoạn tương ứng 750 ms và 100 ms. Giới hạn nội suy ground truth ULog là 100 ms. Đây là các lựa chọn xử lý bản ghi cho hai nguồn, không phải tham số ΔL hoặc ngưỡng RF.

## 2. Kiểm chứng chất lượng mạng

| Metric | Nguồn hiện tại | Vai trò và giới hạn |
| --- | --- | --- |
| RSSI | Tính từ khoảng cách 3D và nhãn suy hao tổng hợp | Mô phỏng dBm. Nhãn/power không trực tiếp đặt mất gói hoặc làm chậm probe. Vùng danh định là cổng riêng. |
| RTT | Đo ProbePing/ProbePong bằng đồng hồ đơn điệu của Proxy | ms, chỉ tính reply hợp lệ. Loopback gồm thời gian xử lý và lập lịch. |
| Probe Loss | Tỷ lệ probe timeout trong tập đã có kết quả | 0–1. Probe chưa có kết quả hoặc gửi lỗi không thuộc mẫu số. Phép đo riêng với PLR telemetry. |
| Gateway Load | Đếm q và Q của hàng đợi lệnh UDP | Tỷ số q/Q tại mốc lấy mẫu, Q = 512. Probe được phản hồi qua nhánh riêng, ngoài hàng đợi lệnh. |

Đã chạy một ca Wine với Proxy/Gateway thật và bộ relay kiểm thử trên loopback. Bộ relay chỉ tác động phản hồi probe. Mỗi dòng là mẫu ổn định cuối một pha; hai giờ Unix nguồn và Gateway cùng được lưu. Số liệu từng pha (`out/stage05_5/gateway_tests/test_independent_probe_and_queue_controls/quality_phases.json`)

| Pha được điều khiển | RSSI dBm | RTT trung bình ms | Mất probe | q/Q |
| --- | ---: | ---: | ---: | ---: |
| Khoảng cách 10 m | −60,00 | 0,393 | 0/18 | 0/512 |
| Chuyển sang 20 m | −66,02 | 0,348 | 0/18 | 0/512 |
| Giữ 20 m, trễ Pong 45 ms | −66,02 | 46,102 | 0/18 | 0/512 |
| Trễ Pong và bỏ số sequence chẵn | −66,02 | 46,106 | 10/19 | 0/512 |
| Bỏ can thiệp Pong, giữ 64 khung lệnh | −66,02 | 0,341 | 0/18 | 64/512 |

Các pha cho thấy trong cấu hình hiện tại có thể đổi riêng một nguồn metric. Kết quả phụ thuộc điều kiện giữ hàng và lịch loopback, chưa chứng minh tính độc lập thống kê, quan hệ nhân quả trên RF hay hiệu năng khi các hàng đợi thật chia sẻ tài nguyên. Tài liệu v1.1 dùng RSSI, RT và tải để tính SAW, còn RTT và loss giữ vai trò quan sát. Không suy ra hàm RSSI–RTT, RSSI–loss hoặc load–RTT từ thử nghiệm này.

## 3. Công cụ đánh giá hiệu năng

`analyze_network_performance.py` cần manifest và sự kiện JSONL cùng một lượt, một luồng telemetry và cùng đồng hồ thời gian ms. Manifest có `schema_version`, `run_id`, `start_ms`, `stop_ms`, `ping_pong_ms` và `captures`. Với mỗi kênh `tx`, `rx`, `probe`, `route`, `resource`, khai báo `complete`, `partial` hoặc `missing`. Mỗi sự kiện có `event_id`, `run_id`, `kind` và `t_ms`. ID sự kiện lặp giống nhau được quy về một dòng, ID lặp xung đột hoặc khác lượt bị bác. Sự kiện ngoài cửa sổ start, stop) được loại khỏi phép tính. File nguồn không bị ghi đè. [Ví dụ manifest (`out/stage05_5/independent_udp/manifest.json`) · Ví dụ raw JSONL (`out/stage05_5/independent_udp/events.jsonl`)

| Chỉ số | Trường bổ sung và cách tính | Trường hợp chưa xác định |
| --- | --- | --- |
| PLR (17) | Tx/Rx có `packet_id`, `payload_bytes` và `outcome`. Tx tách `expected`, `sent`, `send_failed`. Rx tách `valid`, `invalid` và cần `gateway_id` cho gói hợp lệ. G là ID đã gửi, H là ID nhận hợp lệ. Khử trùng theo ID rồi lấy (G − phần giao)/G. | G rỗng, hoặc thiếu trace đầy đủ tại một đầu. Gói đang bay qua biên cửa sổ có thể làm khác kết quả. Cần khóa cửa sổ hoặc guard thời gian theo thiết kế thí nghiệm. |
| Throughput (19) | 8 lần số byte payload hợp lệ nhận được chia thời lượng cửa sổ s. Khử trùng cùng ID trong cửa sổ và cùng luồng. | Rx thiếu hoặc chỉ có trace một phần. Đây là byte payload tại đầu nhận, không phải byte dự kiến xếp hàng. |
| RTT mean và P95 | Mỗi sự kiện probe có `gateway_id`, `outcome` và `rtt_ms` khi `ok`. Một ID cho một probe đã ghi nhận. RTT mean tính trên sample `ok`, P95 dùng nearest rank. Timeout dùng cho probe loss, pending và gửi lỗi báo riêng. | Thiếu phản hồi hợp lệ hoặc dữ liệu raw. Các trung bình trượt trong CSV Proxy không cung cấp P95 từng probe. |
| Gap telemetry (18) | Sự kiện route có `to_gateway`, `from_gateway` khi đổi và `outcome`. Với từng lần đổi, lấy Rx hợp lệ đầu tuyến mới trừ Rx cuối tuyến cũ bằng đồng hồ đầu nhận. Ghép trước/sau mốc xác nhận trong hai chặng lân cận. | Thiếu mốc ở một đầu, mất dữ liệu hoặc capture chưa đủ. Gap còn chứa khoảng phát giữa các gói. |
| Handover và ping-pong | Đếm thay đổi tuyến đã `confirmed` hoặc `recovered`, báo số riêng theo nguồn. `initial` và `rejected` có bộ đếm riêng. Đếm cặp đổi liên tiếp A→B rồi B→A trong cửa sổ khai báo. | Chưa có trace tuyến đầy đủ. Các lần thử gửi hay ACK trùng không dùng thay số thay đổi tuyến thực. |
| CPU và RAM | Sự kiện resource có `process_session`, `cpu_ms` lũy kế và `rss_bytes`. Xuất chênh CPU, tỷ lệ theo một lõi và RSS lớn nhất trong các mẫu. | Cần ≥2 mốc trong cùng phiên cho chênh CPU. RSS lấy mẫu có thể bỏ qua đỉnh. Bộ đếm lùi hoặc thời gian trùng bị bác. |

Đối chiếu mã cho thấy `client_tx_bytes` phản ánh số byte Central dự kiến chuyển cho client, `telemetry_rx` đếm envelope Central đã nhận, `ho_acks` đếm gói ACK trước khi xác thực, còn `sent_command_samples` đếm lần Gateway gửi thành công ở socket. Các bộ đếm này dùng để chẩn đoán. Chúng không thay trace ID gói tại client/PX4 và sự kiện xác nhận tuyến. [Central](../src/central/central.cpp) · [Gateway](../src/gateway/gateway.cpp)

**Kiểm chứng bằng dữ liệu thu thật trong fixture.** Một fixture UDP Python độc lập gửi 9 gói, chủ động bỏ chuyển tiếp một gói và nhận đúng 8 gói ở đầu nhận. Analyzer cho PLR 11,11%, 88 byte nhận, 2 lần đổi và 1 ping-pong với cửa sổ 5 s. Kết quả còn có throughput, hai gap và mean/P95 theo Gateway từ hai phản hồi mỗi Gateway. Thời lượng lượt rất ngắn, đủ kiểm tra công cụ, chưa đủ cho benchmark mạng. Số liệu CPU/RAM của fixture cũng được thu thật. Đo bổ sung một process Python chạy solver trên fixture ghi khoảng 63,15 ms wall, 62,11 ms CPU và 17.567.744 byte peak RSS trên Linux. Mốc này bao gồm import và xuất JSON. Đo tài nguyên dài hạn của Proxy/Gateway/Central và solver trên dữ liệu lớn còn **NOT RUN**. Kết quả fixture (`out/stage05_5/independent_udp/performance.json`) · Process solver (`out/stage05_5/independent_udp/mdp_process_usage.json`)

## 4. MDP và dữ liệu đủ điều kiện

Đã đối chiếu với v1.1. Mức 0 dùng cho liên kết được xác nhận không khả dụng. Một metric thiếu tạo trạng thái thiếu, khác mức 0. Các mức 1–3 dùng điểm SAW. Chi phí thưởng/phạt giữ theo (23), đếm chuyển tiếp liền bước trong cùng lượt theo (25), Bellman theo (27). Solver chỉ giải tập khép kín trong đó mọi hành động khả dụng đều có phân phối quan sát và các trạng thái kế tiếp đều nằm trong tập. Lệnh `audit` báo độ phủ các hàng trước khi cần gamma hay chi phí. `train` vẫn yêu cầu ba tham số do người chạy cung cấp.

- Log SAW thụ động hiện có 14 hàng, 9 thiếu trạng thái đầy đủ, 14 thiếu nhãn hành động. Phân theo lý do đầu tiên có 9 cặp thiếu trạng thái, 4 cặp thiếu hành động và 1 mốc cuối lượt. Vì vậy còn 0 chuyển tiếp, 0 hàng trạng thái–hành động quan sát và 0 trạng thái khép kín. Ghép được CSV chưa đủ để biết hành động đã thực hiện. Các hành động thay thế trong cùng trạng thái cũng chưa được quan sát. Audit log thụ động (`out/stage05_5/passive_mdp_audit.json`)
- Fixture UDP độc lập ghi nhãn từ 4 lần thử có ACK trên 2 trạng thái. Hai trạng thái đủ các hành động khả dụng và lọt tập khép kín. Mỗi hàng có đúng một quan sát. Trường hợp toán học kiểm thử `gamma=0, lambda_ho=0, lambda_loss=0` chọn B ở cả hai trạng thái vì B có lợi ích tức thời cao hơn. Đây là oracle kiểm tra implementation. Tần suất fixture do chính những lần thử có gắn nhãn tạo ra. Các giá trị trên không được gán vào cấu hình nghiên cứu. Audit fixture (`out/stage05_5/independent_udp/mdp_audit.json`) · Policy kiểm thử (`out/stage05_5/independent_udp/policy_gamma_zero_fixture.json`)
- Hai trạng thái kiểm thử không đánh giá được giả thiết Markov. Trạng thái rời rạc hiện bỏ qua vận tốc biến đổi, lịch sử tải, pha lấy mẫu và giao dịch đang chờ. Khi có đủ dữ liệu, kiểm tra cùng (s,a) dưới các lịch sử/quỹ đạo khác nhau, báo cỡ mẫu từng hàng và giữ các lượt riêng cho kiểm tra. Tránh lấy log của một policy để suy hành động chưa thực hiện. Cần kiểm tra khoảng thời gian giữa `step` khi ghép log có jitter. Hiện bộ đếm chặn bước không kề và lượt khác, chưa xác nhận cùng cadence chỉ dựa trên chỉ số step.

Với N Gateway, ngoại suy biểu diễn g và bốn mức mỗi Gateway cho S=(N+1)·4^N trạng thái, tối đa N+1 lựa chọn biểu diễn. Cài đặt v1.1 khóa A/B/C, S=256. Dùng E là số cạnh (s,a,s′) quan sát và I vòng Bellman, một vòng xử lý cận O(SN+E) theo cách liệt kê hành động hiện tại. Cấu trúc thưa giữ O(S+E) cho mô hình sau khi đếm, cộng bộ nhớ log đầu vào. Phần lọc tập khép kín có thể lặp đến S lần, và tính tổng theo hàng trong mã đang thực hiện lặp theo đích ở bước chuẩn hóa/xuất. Trường hợp dày có E tới O(S²(N+1)). Đây là phân tích lý thuyết, không suy benchmark N từ hai trạng thái fixture. [Độ phức tạp bổ sung](research/06_COMPLEXITY_ANALYSIS.md)

## 5. Nghiệm thu

| Phép kiểm | Kết quả | Ghi chú |
| --- | --- | --- |
| Replay ULog/Proxy và LoS/NLoS ngoại tuyến | PASS | So với ground truth hình học và kiểm chuỗi trong vòng phủ trên fixture. CSV tĩnh 24 mẫu tái tạo trùng. |
| Công cụ ngoại tuyến, đơn vị, sự kiện lặp/khác phiên, mất mốc gap và fixture UDP | PASS 6/6 | Kiểm tra ID, cửa sổ, throughput/PLR, P95, ping-pong, mốc thiếu, replay và MDP trên UDP. |
| Unit vị trí, metric Proxy, SAW và H/TTT | PASS | 3 chương trình, trong đó SAW chạy qua Wine. |
| Unit MDP | PASS 6/6 | Công thức, điều kiện thiếu, ghép tải, giải và truy vấn CLI. |
| Gateway–Central–Proxy qua Wine | PASS 13/13 | Gồm năm pha kiểm soát metric, Gateway B thực sự dừng, load quá hạn dù còn heartbeat, mẫu sai phiên, chuyển tuyến và hồi quy. |
| Hồi quy Proxy qua Wine | PASS 5/5 | Relay hai chiều, phủ A/B/C, vị trí quá hạn, metric thiếu. |
| LoS/NLoS trong phủ với lượt bay SITL mới, mất Central hoặc Proxy khi đang chạy, failover từ Gateway đang phục vụ bị dừng | NOT RUN | Ca dừng B kiểm chứng heartbeat, tải vắng và A còn online. Nó chưa nghiệm thu phục hồi tuyến đang phục vụ khi tiến trình mất. |
| Trace đầu cuối SITL, hiệu năng theo N, dữ liệu MDP có nhãn đủ hành động, kiểm chứng RF | NOT RUN | Bộ tool nhận trace đã có. Thu log để đánh giá khoa học thuộc pilot GĐ7. RF là phạm vi kiểm chứng riêng nếu mở rộng nghiên cứu. |

Các log và SHA-256 tái lập nằm trong thư mục bằng chứng. Kiểm thử Wine dùng các binary audit trên cùng nội dung C++ như đợt trước. Test generator đã bọc MAVLink sequence theo 8 bit và giữ boot time tăng để cấp đủ mẫu cho ca kéo dài. Unit và fixture (`out/stage05_5/native_tests.log`) · Tích hợp Wine (`out/stage05_5/wine_tests.log`) · Manifest SHA-256 (`out/stage05_5/manifest_sha256.json`)

CSV tải ghép bằng (`gateway_id`, `session_id`, `report_seq`). Metric Proxy nhận tại Central ghép bằng (`source_epoch`, `sysid`, `sample_seq`, `gateway_id`). `source_epoch` là định danh phiên theo Unix µs, `source_unix_ms` và `received_unix_ms` là timestamp theo ms. `elapsed_ms` chỉ so được trong cùng tiến trình và `px4_boot_ms` thuộc phiên PX4. Gateway Load có chu kỳ 500 ms và thời hạn mặc định 3.000 ms tại Central. Tải thiếu hoặc quá hạn vẫn là giá trị vắng. Dữ liệu nhiều máy cần đo độ lệch đồng hồ trước khi ghép thời gian để suy delay hoặc gap. [Đối chiếu phiên và timestamp](PROJECT_TECHNICAL_AUDIT.md#kiến-trúc-schema-đơn-vị-và-timestamp)

## 6. Tái chạy và điều kiện chuyển giai đoạn

Hai replay và lệnh audit cuối dùng log lịch sử lưu cục bộ. Người mới clone có thể tạo lại trace loopback bằng dòng đầu rồi chạy analyzer.

```bash
python3 tests/test_stage05_5.py --evidence-dir out/stage05_5/independent_udp
python3 scripts/replay_los_nlos.py --ulog "$HOME/PX4-Autopilot/build/px4_sitl_default/rootfs/log/2026-12-04/18_02_56.ulg" --max-gap-ms 100 --reference-gap-ms 100 --output out/los_replay_new.csv
python3 scripts/replay_los_nlos.py --proxy-csv out/proxy_metrics/proxy_metrics_1797000017164_340.csv --max-gap-ms 750 --output out/proxy_los_replay_new.csv
python3 scripts/analyze_network_performance.py out/stage05_5/independent_udp/manifest.json out/stage05_5/independent_udp/events.jsonl out/performance_new.json
python3 scripts/mdp_handover.py audit out/pre_stage06_audit/passive_observations.csv out/mdp_support_new.json
```

Dùng đường dẫn đầu vào của lượt cần phân tích và tên đầu ra mới mỗi lần chạy. ULog cần `pyulog`. Trên Linux, dùng `python3 tests/test_stage05_5.py --evidence-dir out/stage05_5/replay_new` để thu lại fixture UDP. Chạy `python3 tests/test_gateway_load.py --wine wine64 --evidence-dir out/stage05_5/wine_replay_new` khi có binary Windows tương ứng trong `bin/`.

- **Trước GĐ6.** Dùng nguồn và phiên có định danh khi đưa vào dashboard. Phân biệt vùng phủ, trạng thái Gateway, nhãn hình học ngoại tuyến, nhãn mô phỏng đang áp dụng, mẫu thiếu/quá hạn, yêu cầu và ACK. RTT mean hiện có trong CSV nguồn. P95, PLR và throughput chỉ hiện khi có trace phù hợp hoặc hiển thị thiếu dữ liệu. Việc hiển thị policy phải ghi rõ policy fixture hay policy từ dữ liệu.
- **Trước GĐ7.** Thu quỹ đạo SITL cả trong vùng khuất và thoát che theo cao độ, đối chiếu NED/ENU và mốc thời gian cùng với pose. Thu ID gói đầu cuối, số byte, timestamp và sự kiện tuyến có nguồn. Thử mất Central, Proxy và Gateway đang phục vụ, ghi phục hồi và gián đoạn. Thu chuỗi hành động thực sự quan sát được cho MDP, tách tập xây dựng và đánh giá, rồi mới chốt tham số, phân tích độ nhạy và so sánh hiệu năng.

### Tệp thay đổi và tệp mới

- **Mới** `docs/STAGE_05_5_REPORT.md`, [replay_los_nlos.py](../scripts/replay_los_nlos.py), [analyze_network_performance.py](../scripts/analyze_network_performance.py), [test_stage05_5.py](../tests/test_stage05_5.py).
- **Chỉnh** [evaluate_los_nlos.py](../scripts/evaluate_los_nlos.py) dùng chung phép tính log-distance, [mdp_handover.py](../scripts/mdp_handover.py) thêm audit support, [test_gateway_load.py](../tests/test_gateway_load.py) thêm ca kiểm soát metric và dừng Gateway, [test_proxy_coverage.py](../tests/test_proxy_coverage.py) sửa sequence của generator kiểm thử.
- **Bằng chứng cục bộ** `out/stage05_5/` có hai CSV replay, CSV tĩnh tái tạo, tóm tắt LoS/NLoS, audit MDP, trace và policy fixture, báo cáo tài nguyên, log kiểm thử và manifest SHA-256. Các artefact này tách khỏi mã chạy và cấu hình mặc định.
