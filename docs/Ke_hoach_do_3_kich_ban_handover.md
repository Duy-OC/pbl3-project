# Kế hoạch đo ba kịch bản handover cho bài báo PBL3

**Tổng cộng 63 lượt đo chính.** Mỗi dòng trong các bảng cấu hình chạy đúng **3 lượt**, lần lượt với seed **11, 22, 33**. Các kịch bản dưới đây đánh số riêng cho bài báo. K3 trong tài liệu này đánh giá Skip Handover.

## Điều kiện chung

- Tọa độ waypoint theo Gazebo world, đơn vị mét. Một UAV, SYSID 1, cao độ 10 m. Tâm phủ A (0, 0), B (60, 0), C (30, −51,96), bán kính ngang 40 m.
- Xác nhận tuyến A trước khi bắt đầu đoạn đo. Ghi mốc START tại waypoint đầu, END khi đến waypoint cuối và vận tốc thực trong đoạn đo. Đặt minimum hold = 0 cho mọi cấu hình. Giữ tập bản tin MAVLink, tải nền, probe và mô hình kênh giống nhau trong từng cặp đối chứng.
- Bật trace Central bằng `logging.handover_trace_file`, dùng file mới mỗi lượt. Áp seed tại `rssi.random_seed` trong cấu hình Proxy và đặt lại trạng thái giữa các lượt. Lưu cấu hình thực tế của Central và Proxy.
- RSSI lấy H/TTT/hold từ `handover.automatic` khi `handover.mode = "rssi"`. SAW lấy từ `handover.saw`, TOPSIS lấy từ `handover.topsis`. TOPSIS dùng `distance_metric = "euclidean"` và ba trọng số bằng nhau. Các giá trị H/TTT bên dưới là giá trị đề xuất để chốt trước đợt đo.

## K1. So sánh RSSI, SAW và TOPSIS về mất telemetry

**Mục tiêu:** Đo ảnh hưởng của phương pháp chọn gateway lên tỷ lệ mất telemetry khi UAV chuyển từ A sang B.

**Quỹ đạo:** Bay chéo **(5, 10, 10) → (55, −8, 10)** ở **5 m/s**. Đường bay dài khoảng **53,1 m**, đi từ A qua vùng giao A/B rồi sang B. Gateway C nằm ngoài vùng phủ dọc đoạn này. Giữ tải nền cố định. RSSI là baseline.

| Phương pháp | Tốc độ | Hysteresis H | TTT | Skip | Số lượt |
|---|---:|---:|---:|---|---:|
| RSSI | 5 m/s | 0 dB | 0 ms | Tắt | 3 |
| SAW | 5 m/s | 0 điểm | 0 ms | Tắt | 3 |
| TOPSIS Euclidean | 5 m/s | 0 điểm | 0 ms | Tắt | 3 |
| **Tổng K1** | | | | | **9** |

**Thu mỗi lượt:** Số gói MAVLink đủ điều kiện tại đầu vào Proxy, số gói duy nhất nhận được tại TCP client, mốc handover đã xác nhận.

**Chỉ số chính:** Tỷ lệ mất telemetry = (số gói đầu vào − số gói duy nhất ghép được tại đầu thu) / số gói đầu vào × 100%. Dùng cùng tập bản tin ở hai điểm đo, xử lý gói trùng và chừa thời gian đợi gói đến muộn. Đồ thị chính gồm ba nhóm thuật toán, hiển thị đủ ba lượt mỗi nhóm.

## K2. Đánh giá Hysteresis + TTT về ping-pong

**Mục tiêu:** Với từng thuật toán, đo số lần ping-pong thay đổi bao nhiêu khi bật đồng thời Hysteresis và TTT.

**Quỹ đạo:** Bay tiến lùi dọc đường trung trực `x = 30` (giữa tâm vùng giao A/B) ở **2 m/s**, z = **10 m** cho mọi waypoint. Đưa UAV đến waypoint 1 với tuyến A đã xác nhận. Giữ nguyên nhiễu giữa hai nhánh của cùng seed.

| Waypoint | x (m) | y (m) |
|---:|---:|---:|
| 1 | 30 | −10 |
| 2 | 30 | 15 |
| 3 | 30 | −10 |
| 4 | 30 | 15 |
| 5 | 30 | −10 |

Toàn bộ tuyến nằm ngay trên đường cách đều `x = 30` trong vùng phủ chung A/B ($d_A = d_B \approx 30\text{–}33{,}5\text{ m} \le 40\text{ m}$) và ngoài vùng phủ C ($d_C \ge 41{,}96\text{ m} > 40\text{ m}$), tổng quãng đường `100 m` (~`50 s` ở `2 m/s`). Dùng waypoint bay xuyên qua, thời gian giữ tại waypoint bằng 0. Do $d_A = d_B$ dọc suốt tuyến, mọi dao động tuyến đều phản ánh trực tiếp tác động của nhiễu kênh truyền và khả năng khử ping-pong của Hysteresis + TTT.

| Phương pháp | Tốc độ | Hysteresis H | TTT | Skip | Số lượt |
|---|---:|---:|---:|---|---:|
| RSSI | 2 m/s | 0 dB | 0 ms | Tắt | 3 |
| RSSI + H + TTT | 2 m/s | 2 dB | 400 ms | Tắt | 3 |
| SAW | 2 m/s | 0 dB | 0 ms | Tắt | 3 |
| SAW + H + TTT | 2 m/s | 2 dB | 400 ms | Tắt | 3 |
| TOPSIS Euclidean | 2 m/s | 0 dB | 0 ms | Tắt | 3 |
| TOPSIS Euclidean + H + TTT | 2 m/s | 2 dB | 400 ms | Tắt | 3 |
| **Tổng K2** | | | | | **18** |

**Thu mỗi lượt:** Gateway phục vụ theo thời gian và mốc xác nhận của từng handover.

**Chỉ số chính:** Số ping-pong mỗi chuyến. Đếm một lần tại mốc quay lại nếu A→B→A hoặc B→A→B có hai lần chuyển được xác nhận cách nhau tối đa **2 giây**. Ghi số 0 khi không có sự kiện. Vẽ hai cột H/TTT tắt và bật cho mỗi thuật toán, kèm ba điểm đo. Phép thử đánh giá tác động kết hợp của H và TTT.

## K3. Đánh giá Skip Handover khi đi qua gateway trung gian

**Mục tiêu:** Với mỗi thuật toán và tốc độ, kiểm tra bật Skip có giảm số lần chuyển tuyến đã xác nhận hay không. Mỗi cặp đối chứng giữ H, TTT và mọi điều kiện khác giống nhau.

**Quỹ đạo:** Bay theo đường gấp khúc nhẹ dưới đây. Chạy riêng ở **2 m/s** và **5 m/s**. Mọi waypoint có z = **10 m**. Dùng waypoint bay xuyên qua, thời gian giữ bằng 0.

| Waypoint | x (m) | y (m) | Vai trò |
|---:|---:|---:|---|
| 1 | 5 | −10 | Bắt đầu trong vùng A |
| 2 | 18 | −17 | Tiến gần C khi vẫn còn tuyến A |
| 3 | 37 | −20 | Đi qua dải A/B/C giao nhau trên đoạn 2→3 |
| 4 | 46 | −15 | Đổi hướng về phía B |
| 5 | 55 | −7 | Kết thúc trong vùng B |

Trên đường hình học, C có lúc gần UAV hơn A và B khi cả ba vùng cùng phủ. Đây là cơ hội để quan sát **A→C→B** khi Skip tắt. Với Skip bật, tuyến **A→B** có thể xảy ra nếu B đã khả dụng và điều kiện bỏ qua C được thỏa. So sánh từng cặp cùng tốc độ. Lưu hướng bay và tốc độ thực ở đoạn 2→3 và tại các góc, vì chúng ảnh hưởng đến dự đoán thời gian lưu trú.

| Phương pháp | Tốc độ | Hysteresis H | TTT | Skip | Số lượt |
|---|---:|---:|---:|---|---:|
| RSSI + H + TTT | 2 m/s | 2 dB | 400 ms | Tắt | 3 |
| RSSI + H + TTT + Skip | 2 m/s | 2 dB | 400 ms | Bật | 3 |
| SAW + H + TTT | 2 m/s | 2 dB | 400 ms | Tắt | 3 |
| SAW + H + TTT + Skip | 2 m/s | 2 dB | 400 ms | Bật | 3 |
| TOPSIS Euclidean + H + TTT | 2 m/s | 2 dB | 400 ms | Tắt | 3 |
| TOPSIS Euclidean + H + TTT + Skip | 2 m/s | 2 dB | 400 ms | Bật | 3 |
| RSSI + H + TTT | 5 m/s | 2 dB | 400 ms | Tắt | 3 |
| RSSI + H + TTT + Skip | 5 m/s | 2 dB | 400 ms | Bật | 3 |
| SAW + H + TTT | 5 m/s | 2 dB | 400 ms | Tắt | 3 |
| SAW + H + TTT + Skip | 5 m/s | 2 dB | 400 ms | Bật | 3 |
| TOPSIS Euclidean + H + TTT | 5 m/s | 2 dB | 400 ms | Tắt | 3 |
| TOPSIS Euclidean + H + TTT + Skip | 5 m/s | 2 dB | 400 ms | Bật | 3 |
| **Tổng K3** | | | | | **36** |

**Chuẩn bị trước lượt chính:** Triển khai công tắc Skip và log lý do quyết định. Chạy thử để kiểm tra có tình huống C là đích của thuật toán gốc, nhưng thời gian lưu trú dự đoán ở C ngắn và B đã đủ điều kiện nhận tuyến. Chỉ bỏ qua C nếu tuyến A còn đủ thời gian duy trì để chuyển trực tiếp sang B. Chốt ngưỡng lưu trú và điều kiện khả dụng trước đợt đo. Nếu nhánh Skip tắt đã đi A→B, ghi đó là tuyến do thuật toán gốc chọn. K3 phụ thuộc vào việc triển khai Skip trong mã.

**Thu mỗi lượt:** Chuỗi tuyến thực tế theo ACK, số lần chuyển xác nhận, ứng viên trước Skip, quyết định Skip, thời gian lưu trú dự đoán và mốc xác nhận. Lưu thêm tỷ lệ mất telemetry và gap lớn nhất để kiểm tra chi phí của quyết định bỏ qua gateway.

**Chỉ số chính:** Số handover đã xác nhận mỗi chuyến, bỏ qua mốc xác lập tuyến A ban đầu. So sánh Skip tắt và bật trong từng cặp cùng thuật toán, cùng tốc độ, cùng seed.

## Mẫu ghi kết quả từng lượt

| Kịch bản | Phương pháp | Tốc độ đặt/thực | H | TTT | Skip | Seed | Chuỗi gateway xác nhận | Chỉ số chính | Ghi chú |
|---|---|---|---|---|---|---:|---|---|---|
| | | | | | | | | | |

Lưu riêng ba lượt cho từng cấu hình. Báo cáo cả giá trị từng lượt và trung bình kèm min–max. Lượt chạy thử dùng để kiểm tra thiết lập và không tính vào 63 lượt chính.

