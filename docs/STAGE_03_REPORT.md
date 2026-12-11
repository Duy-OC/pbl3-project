# Báo cáo nghiệm thu kỹ thuật Giai đoạn 3 — Proxy

Ngày 09/12/2026. Tài liệu đối chiếu là `PBL3_Giai_doan_2_Cong_thuc_thong_nhat_v1_1_MDP.docx` của nhóm.

Đợt nghiệm thu bổ sung ngày 11/12/2026 đạt 5/5 ca hồi quy Proxy, gồm kiểm tra trường thiếu khi vị trí quá hạn. Đã ghép mẫu Proxy với Gateway và Central qua loopback trên một máy. Việc đối chiếu vị trí, vận tốc và `RT_obs` trên đường bay SITL được ghi là **NOT RUN**. [Nghiệm thu bổ sung Giai đoạn 3 và 4](STAGE_03_04_ACCEPTANCE.md)

**Kết quả:** Đạt kiểm thử mã và UDP loopback cho Proxy. Đã tạo bản build `bin/udp_proxy.exe` chạy qua Wine. Chốt riêng mốc Giai đoạn 3 để nhóm đối chiếu trên lượt PX4 SITL của mình trước khi triển khai Gateway. Phiên kiểm thử vòng lặp dùng PX4 tổng hợp, chưa bay lại SITL với bản build này.

## A. Phạm vi và quyết định triển khai

- Proxy đọc danh sách Gateway từ cấu hình. Nghiệm thu loopback dùng A/B/C và vùng tròn giữ nguyên từ Giai đoạn 1. Số socket phải nằm trong giới hạn `FD_SETSIZE` của Winsock.
- V1.1 mục 2.2 quy định LoS/NLoS lấy từ **nhãn kịch bản tổng hợp**. Proxy nhận `synthetic_channel: "los"` hoặc `"nlos"` theo từng Gateway trong `config/proxy.json`. Nhãn giữ cố định trong một lượt chạy. Hai mức suy hao 0 và 15 dB là tham số giả định. Phần đã nghiệm thu là áp dụng suy hao theo nhãn, còn phân loại vật cản tự động khi Gazebo chạy cần kiểm chứng riêng. [Rà soát LoS/NLoS và dữ liệu ngoại tuyến](STAGE_03_LOS_NLOS_REVIEW.md)
- File `config/proxy.json` mặc định dùng LoS, shadowing bằng 0 và giữ `handover.mode = "rssi"` như đường cơ sở. SAW và MDP thuộc mốc Central. Giai đoạn 3 xuất metric, phép đo và nhãn để các giai đoạn sau dùng.

## B. Đối chiếu công thức và mã nguồn

| Mục v1.1 | Cách triển khai | Tệp |
| --- | --- | --- |
| (1)–(3) Vị trí và vùng phủ | Giữ khoảng cách ngang, khoảng cách 3D và biên tròn lấy cả điểm biên. Vị trí NED dùng cả phép quay và tịnh tiến. Vận tốc ENU chỉ dùng phép quay và đổi dấu trục đứng. | `src/proxy/coverage_model.h`, `src/proxy/coordinate_transform.h` |
| (4) RSSI | Giữ log-distance. Trừ `ΔL` đúng một lần khi Proxy tự tính RSSI từ khoảng cách và nhãn tổng hợp. | `src/proxy/rssi_model.h`, `src/proxy/proxy_config.h` |
| (5) RT quan sát | Script đọc một CSV của từng lượt. Lấy thời điểm của mẫu hợp lệ đầu tiên ngoài vùng trừ thời điểm mẫu đang xét. Nếu chuỗi kết thúc hoặc thiếu vị trí trước khi quan sát ra vùng, xuất cận dưới `rt_obs_lower_bound_s`. Dùng mốc `elapsed_ms` trong cùng lượt và độ phân giải mẫu CSV khoảng 500 ms. | `scripts/observe_proxy_rt.py` |
| (6), (7) RT ước lượng và `u_T` | Tìm nghiệm lớn hơn của phương trình giao biên tròn từ vị trí và vận tốc ngang ENU. Để trống nếu ngoài vùng, thiếu vị trí/vận tốc hoặc vận tốc ngang bằng 0. Chuẩn hóa bằng `clip(RT_est/10, 0, 1)`. | `src/proxy/residence_time.h` |
| (9)–(11) Probe và RTT | Ghép phản hồi với probe đã gửi, loại bản lặp, sai sequence/timestamp, sai Gateway/SYSID hoặc phản hồi từ mốc timeout 500 ms trở đi. Cửa sổ 2 s dùng thời điểm Proxy ghi nhận kết quả. Chỉ probe đã có kết quả mới vào mẫu số. Probe gửi lỗi hoặc còn chờ chưa được tính. | `src/proxy/link_monitor.h`, `src/proxy/udp_proxy.cpp` |
| Ghi bằng chứng | Mỗi khoảng 500 ms tạo một dòng cho mỗi Gateway, kể cả khi ở ngoài vùng. CSV gồm mốc thời gian, SYSID, trạng thái vị trí, XYZ, vận tốc, khoảng cách, nhãn/suy hao, RSSI, `rt_est_s`, `u_t`, số probe đã có kết quả, số phản hồi hợp lệ, `rtt_mean_ms` và `probe_loss_ratio`. Ô thiếu để trống. | `src/proxy/metrics_csv.h`, `src/proxy/udp_proxy.cpp` |

Định dạng gói `LinkReport` của Giai đoạn 1 vẫn được dùng để chạy cùng Gateway/Central hiện có. Gói cũ truyền RTT cuối và còn quy ước giá trị mặc định cũ. **CSV Giai đoạn 3 là nguồn của RTT trung bình và của trạng thái thiếu dữ liệu theo v1.1.** Schema trực tuyến cần bổ sung mốc thời gian và biểu diễn metric thiếu trước khi dùng bộ metric Proxy để chấm điểm. [Đối chiếu schema và timestamp](STAGE_03_04_ACCEPTANCE.md#c-schema-đơn-vị-thiếu-và-quá-hạn)

## C. Kết quả kiểm tra

| Kiểm tra | Kết quả | Bằng chứng |
| --- | --- | --- |
| Unit test công thức (1)–(4), (6), (7), (9)–(11) | PASS | `test_proxy_metrics.cpp` chạy trên G++ native. Kiểm tra dấu trục NED → ENU, biên 40 m, RSSI LoS/NLoS ở 10 m lần lượt −60/−75 dBm, RT 6 s cho mẫu cách tâm 10 m đang đi ra 5 m/s, `u_T = 0.6` và các ca đứng yên/ngoài vùng. Với hai RTT 20 và 30 ms cùng một timeout, test xác nhận `RTT_mean = 25 ms`, loss `1/3`. |
| Regression bộ đọc vị trí MAVLink | PASS | `test_position_tracker.cpp` đạt các ca MAVLink v1/v2, CRC, SYSID, mẫu thiếu/lỗi và dấu thời gian. |
| Build Proxy Windows | PASS | MinGW-w64 C++17 trên Ubuntu, dùng mã đúng commit submodule MAVLink. Bản build đã đặt ở `bin/udp_proxy.exe`. |
| Regression UDP A/B/C và CSV | PASS 4/4 | Chạy `tests/test_proxy_coverage.py` qua Wine. Ba ca kiểm tra cổng vùng phủ hai chiều và một ca kiểm tra CSV khi chưa có vị trí, có RT/RSSI hợp lệ, thiếu probe và sau khi ra vùng. Ca CSV cũng chạy script để xác nhận (5) từ mốc ra vùng ghi trong log. |
| Probe qua Gateway đang chạy | PASS | Proxy mới và ba instance Gateway chạy Wine trên loopback. Dòng CSV hợp lệ của A có 5 phản hồi hợp lệ, loss 0, RTT trung bình khoảng 0,253 ms. Đây là số đo lần chạy thử trên cùng máy. |
| PX4 SITL/Gazebo với bản mới | Chờ lượt chạy nghiệm thu của nhóm | Test UDP dùng nguồn MAVLink tổng hợp. Cần log thử khi X500 di chuyển thật trong trình mô phỏng để so `RT_est` với `RT_obs` dọc quỹ đạo. |

Mẫu CSV từ bài thử probe nằm trong out/stage03_validation (`out/stage03_validation/`). Thư mục `out/` và các bản build trong `bin/` được Git bỏ qua.

## D. Cách nhóm kiểm tra Giai đoạn 3

Chạy các Gateway, Central và PX4/Gazebo theo cách đã dùng ở Giai đoạn 1. Khởi động Proxy từ thư mục gốc dự án:

```bash
wine64 bin/udp_proxy.exe --config config/proxy.json --gateway A
```

Proxy cập nhật cùng một bảng và hiện đường dẫn CSV của lượt chạy dưới `out/proxy_metrics/`. Khi UAV di chuyển, mở CSV và chọn ID Gateway cần kiểm tra:

1. Trong vùng và có vận tốc ngang, xác nhận có `rt_est_s` và `u_t`. Khi ra ngoài vùng, `in_range` là 0 và ô RT ước lượng trống.
2. Để thử phương trình (4), dùng một lượt `los` và một lượt `nlos` với cùng vị trí tham chiếu. Với các tham số mặc định, RSSI của cùng Gateway giảm 15 dB trong lượt NLoS.
3. Trong vùng có Gateway trả lời probe, đối chiếu `probe_n_sent`, `probe_n_ok`, `rtt_mean_ms` và `probe_loss_ratio`. Khi thiếu mẫu, CSV để trống số đo tương ứng.

Sau lượt thử, thay tên file đầu vào bằng file Proxy vừa in:

```bash
python3 scripts/observe_proxy_rt.py out/proxy_metrics/<ten-file>.csv out/rt_observed.csv
```

`rt_obs_s` là nhãn quan sát để đối chiếu dự báo. Cột cận dưới dành cho đoạn log chưa xác nhận ra vùng. Script yêu cầu tệp đầu ra mới để giữ CSV gốc.

## E. Mốc tiếp theo để kiểm tra từng phần

| Mốc | Đầu ra cần xem trước khi chuyển tiếp |
| --- | --- |
| 3. Proxy | Báo cáo này, CSV mẫu A/B/C và lượt replay hoặc SITL đối chiếu RT khi ra vùng. |
| 4. Gateway | Theo dõi phân loại lệnh, dung lượng theo loại khung, dữ liệu thiếu và kiểm thử loopback trong [Báo cáo Giai đoạn 4](STAGE_04_REPORT.md). |
| 5a. Central và đối chứng | Báo cáo riêng xác nhận chuẩn hóa, SAW ba tiêu chí đồng trọng số, Hysteresis/TTT theo đơn vị điểm và luồng chuyển giao. Giữ RSSI làm đối chứng. Các ngưỡng Hysteresis của SAW cần được chọn trên dữ liệu phù hợp. |
| 5b. MDP ngoại tuyến | Là nhánh nghiên cứu chính. Dùng trạng thái, reward và phép đếm `N(s,a,s′)` của v1.1. Các hàng chưa có quan sát vẫn là chưa xác định. Cần dữ liệu, chi phí và `γ` để giải policy và báo kết quả. |
| 6. Dashboard | Có thể dựng giao diện khi schema metric của Giai đoạn 4 ổn định. Nghiệm thu với dữ liệu thật từ luồng tích hợp, phân biệt số liệu probe, mất telemetry, trạng thái thiếu dữ liệu và lịch sử chuyển tuyến. |

**Cách chia đề xuất:** Dùng chung schema để nối Giai đoạn 3 và 4, rồi nghiệm thu từng phần. Giai đoạn 5 tách đối chứng khỏi nhánh MDP để báo đúng phần đã kiểm chứng. Giai đoạn 6 có thể tiến hành cùng lúc với nghiên cứu MDP sau khi schema và nguồn sự kiện đã ổn định.
