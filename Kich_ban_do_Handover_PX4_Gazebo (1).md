# Kịch bản đo và so sánh thuật toán handover trên PX4–Gazebo

Mô hình thử nghiệm gồm PX4 SITL, Gazebo, Proxy, các Gateway A/B/C, Central và client MAVLink. Mục tiêu là đánh giá quyết định chuyển gateway và chất lượng telemetry mà client thực nhận.

## 1. Thuật toán và đường chuẩn

| Mã | Thuật toán | Quy tắc quyết định |
|---|---|---|
| A1 | RSSI + Hysteresis + TTT | Chuyển nếu RSSI ứng viên vượt RSSI gateway hiện tại ít nhất H_RSSI dB liên tục trong T ms. Dùng A1 làm baseline chính. |
| A2 | SAW + Hysteresis + TTT | Chuẩn hóa RSSI, RTT, loss về cùng thang điểm. Chuyển nếu điểm SAW ứng viên vượt điểm gateway hiện tại ít nhất H_SAW liên tục trong T ms. |
| A3 | Reward tức thời | Chọn giữ tuyến hoặc chuyển sang ứng viên khả dụng để tối đa hóa reward của bước hiện tại. |
| A4 | MDP | Chọn hành động để tối đa hóa tổng reward kỳ vọng qua nhiều bước. Dùng A3 làm baseline trực tiếp. |

Dùng chung điểm chất lượng cho A2–A4:

```text
Q(g) = w_R × q_RSSI(g) + w_D × q_RTT(g) + w_L × q_loss(g)
reward(s, g) = Q(g) − lambda × I(g khác gateway hiện tại)
```

Các điểm q nằm trong [0, 1] và điểm cao tương ứng với chất lượng tốt. Trọng số không âm và có tổng bằng 1. A2 dùng Q để so điểm. A3 và A4 dùng cùng reward, tập hành động, quy tắc khả dụng và thông tin quan sát tại thời điểm quyết định. Trạng thái có thể gồm gateway hiện tại, chất lượng ứng viên và xu hướng RSSI hoặc vị trí, hướng bay nếu có.

| Cặp so sánh | Câu hỏi thực nghiệm |
|---|---|
| A1 và A2 | Dùng thêm RTT và loss để chọn gateway cải thiện chất lượng đầu cuối thế nào? |
| A2 và A3 | Hai chính sách hoàn chỉnh xử lý dao động biên và chi phí chuyển khác nhau thế nào? Có thể chạy thêm A3 với lambda = 0 để đo riêng ảnh hưởng của phí chuyển. |
| A3 và A4 | Xét các bước tương lai mang lại lợi ích gì khi hai phương pháp dùng cùng trạng thái quan sát, hành động và reward? |

## 2. Bộ kịch bản chung

**Chạy đủ A1, A2, A3 và A4 ở mọi điều kiện trong mỗi kịch bản được chọn.**

| Mã | Thiết lập Gazebo và liên kết | Kết quả cần đối chiếu giữa bốn thuật toán |
|---|---|---|
| K1 · Chuyển vùng bình thường | Bay thẳng A → B ở tốc độ và độ cao cố định. RSSI của A giảm, RSSI của B tăng. RTT và loss nền hai tuyến tương đương. | Thời điểm chuyển, tỷ lệ thành công, khoảng trống telemetry và loss. |
| K2 · Dao động ở biên | Bay qua lại gần biên A–B. Hai tuyến đều khả dụng nhưng thứ tự chất lượng thay đổi ngắn hạn. Dùng cùng quỹ đạo và seed nhiễu. | Handover/chuyến, ping-pong và chất lượng telemetry toàn chuyến. |
| K3 · B mạnh sóng nhưng đường truyền xấu | Khi UAV trong vùng giao, B có RSSI mạnh hơn A. Tạo suy giảm ngắn và suy giảm kéo dài trên B. Có thể chạy thêm hai biến thể riêng cho RTT và loss. | Gateway được chọn, thời gian phản ứng, RTT p95 và loss đầu cuối. |
| K4a · B tốt ngắn hạn và có thể bỏ qua | Bay A → B → C. B có điểm chất lượng cao trong thời gian ngắn. A còn khả dụng đến khi C đủ tốt. | Chuỗi A → C hoặc A → B → C, số lần chuyển và gián đoạn telemetry. |
| K4b · B là tuyến cần thiết | Giữ đoạn đầu gần K4a, sau đó bố trí một đoạn A đã suy giảm và C chưa khả dụng, trong khi B còn phục vụ được. | Có vào B kịp thời không, loss toàn chuyến và khoảng trống telemetry. |

Chạy K4a ở vài tốc độ hoặc quỹ đạo để thay đổi thời gian B có lợi. Với K4b, bảo đảm có tín hiệu quan sát được trước thời điểm cần chuyển, ví dụ xu hướng RSSI hoặc vị trí và hướng bay. Cho A3 và A4 cùng quan sát các tín hiệu đó.

Bộ chạy ưu tiên gồm **K1, K2, K4a và K4b**. Bổ sung K3 để đánh giá vai trò của RTT và loss.

## 3. Quy trình thực hiện

1. Chốt topology, quỹ đạo, tốc độ, độ cao, chu kỳ đo, chu kỳ quyết định, tải telemetry, thời gian đo và cơ chế chuyển tuyến.
2. Chốt ngưỡng RSSI theo dB và ngưỡng SAW theo thang điểm SAW. Dùng cùng TTT cho A1/A2 trong phép so sánh chính. Chốt trọng số, lambda, timeout, ngưỡng ping-pong và độ dài cửa sổ đo trước khi chạy đánh giá.
3. Chỉnh tham số và học hoặc ước lượng mô hình MDP trên các lượt riêng. Giữ lại quỹ đạo hoặc seed chưa dùng để đánh giá. Mọi thuật toán chỉ quan sát dữ liệu đến thời điểm quyết định.
4. Chạy các thuật toán theo từng nhóm ghép cặp, dùng cùng trạng thái ban đầu, quỹ đạo, seed nhiễu, lịch suy giảm ngoại sinh và tải. Có thể bắt đầu với 10 nhóm lượt cho mỗi điều kiện rồi tăng nếu kết quả còn biến động.
5. Đồng bộ mốc thời gian khi ghép log giữa các tiến trình. Ghi cả lượt timeout và lượt mất kết nối đến hết phép đo.

## 4. Log cần thu

| Nơi ghi | Trường dữ liệu |
|---|---|
| Gazebo | run_id, sysid, thời gian, vị trí, vận tốc. |
| Proxy hoặc bộ đo liên kết | Thời gian, sysid, ID gateway, RSSI, RTT, loss theo cửa sổ đo, trạng thái khả dụng. |
| Bộ ra quyết định | handover_id, gateway hiện tại và ứng viên, giá trị RSSI/SAW/reward, hành động, thời điểm yêu cầu. |
| Central | handover_id, thời điểm tuyến có hiệu lực, kết quả thành công hoặc timeout. |
| Đầu phát và client | run_id, sysid, sequence ID riêng cho luồng đo, thời điểm phát/nhận, gateway chuyển tiếp nếu xác định được. |

Probe dùng để quyết định phải đo được các gateway ứng viên theo cùng cơ chế, chu kỳ và cửa sổ ước lượng. RTT và loss đầu cuối được đo trên luồng đi qua gateway thực sự được chọn. Có thể phát luồng telemetry kiểm thử định kỳ mỗi 50 ms qua cùng đường chuyển tiếp để đo khoảng trống tại client. Chu kỳ 50 ms là giá trị minh họa.

## 5. Chỉ số và cách tính

| Chỉ số | Cách tính |
|---|---|
| Handover/chuyến | Số lần tuyến thực sự đổi gateway, báo cáo theo từng UAV. |
| Handover thất bại (HFR) | Số yêu cầu thất bại chia tổng yêu cầu đã kích hoạt. Chốt điều kiện hoàn tất và timeout, ví dụ tuyến đã có hiệu lực và client nhận được gói qua gateway đích trong hạn. |
| Ping-pong (HPR) | Số lần quay trở lại gateway cũ trong ngưỡng đã chốt chia tổng số handover thành công. |
| Thời gian cập nhật tuyến | Thời điểm tuyến có hiệu lực trừ thời điểm yêu cầu chuyển, tính bằng ms. |
| Khoảng trống telemetry | Với mỗi chuyến, lấy khoảng trống nhận dài nhất trên toàn cửa sổ đo của từng sysid, kể cả khi không có handover. Lấy p95 của các giá trị theo chuyến trong cùng điều kiện. Ghi riêng lượt mất luồng đến hết chuyến và tỷ lệ vượt ngưỡng gián đoạn đã chốt. Có thể đo thêm khoảng trống quanh handover để chẩn đoán. |
| Loss toàn chuyến | Số sequence ID đã phát mà client không nhận trong hạn chia tổng số gói phát. Có thể tính thêm loss quanh handover để chẩn đoán. |
| RTT đầu cuối p95 | Phân vị 95 của RTT trên đường đo đầu cuối. Ghi số mẫu nhận được và số probe timeout. |
| Thời gian phản ứng | Thời điểm đổi tuyến có hiệu lực trừ thời điểm bắt đầu đợt suy giảm. Ghi riêng những lượt không có chuyển tuyến. |

Ghi **N/A** khi mẫu số bằng 0 hoặc không có mẫu cho chỉ số theo sự kiện. Luôn báo cáo loss và khoảng trống telemetry trên toàn chuyến. Với luồng phát mỗi 50 ms, khoảng cách 200 ms giữa hai gói nhận là **khoảng trống 200 ms**, tương ứng **150 ms vượt chu kỳ phát**.

## 6. Bảng kết quả chung

Mỗi hàng tương ứng với một thuật toán, một kịch bản và một mức điều kiện. Lặp bốn hàng A1–A4 cho mỗi điều kiện. Các ô trống dành cho số liệu thực nghiệm.

| Kịch bản | Thuật toán | Số lượt | HO/chuyến | Ping-pong (%) | HO fail (%) | Loss toàn chuyến (%) | Khoảng trống p95 (ms) | RTT p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| K4a | A1 | — | — | — | — | — | — | — |
| K4a | A2 | — | — | — | — | — | — | — |
| K4a | A3 | — | — | — | — | — | — | — |
| K4a | A4 | — | — | — | — | — | — | — |

Ghi kèm số lượt mất luồng đến hết chuyến. Nếu số lượt ít, trình bày thêm từng điểm đo hoặc trung vị để thể hiện độ biến động.

## 7. Ba biểu đồ chính

| Hình | Cách trình bày |
|---|---|
| 1 · Handover và ping-pong | Biểu đồ cột theo kịch bản, mỗi nhóm có bốn cột A1–A4. Hai ô lần lượt vẽ HO/chuyến và tỷ lệ ping-pong. |
| 2 · Chất lượng telemetry | Biểu đồ cột theo kịch bản, mỗi nhóm có bốn cột A1–A4. Hai ô lần lượt vẽ loss toàn chuyến và p95 của khoảng trống nhận dài nhất mỗi chuyến. |
| 3 · Diễn biến quyết định tại K4a và K4b | Trục X là thời gian. Dùng bốn hàng A1–A4 để vẽ gateway đang phục vụ. Đánh dấu đoạn B tốt ngắn ở K4a, đoạn chỉ B dùng được ở K4b và các khoảng mất telemetry. |

## 8. Tiêu chí kết luận

Ưu tiên loss toàn chuyến và khoảng trống telemetry. Dùng số handover và ping-pong để đánh giá các lần chuyển dư thừa khi chất lượng dịch vụ đạt yêu cầu.

- So **A4 với A3** để đánh giá lợi ích của việc xét nhiều bước tương lai khi cùng quan sát, hành động và reward.
- So **A4 với A2** để đánh giá giá trị bổ sung so với chính sách đa tiêu chí có TTT.
- Kết luận chọn MDP nếu A4 giảm chuyển dư thừa ở K4a, chuyển sang B kịp ở K4b và giữ chất lượng telemetry trong giới hạn đã chốt khi đối chiếu với A2 và A3.
