# Kịch bản K4a · B tốt ngắn hạn và có thể bỏ qua

## Mục tiêu
So sánh **A4 (MDP)** với **A1–A3** trong tình huống có gateway trung gian tốt nhưng chỉ tồn tại trong thời gian ngắn.

## Thiết lập Gazebo và liên kết
- **File quỹ đạo mặc định:** `config/plans/K4a.plan`
- **Quỹ đạo:** UAV bay theo lộ trình `A → sượt B → C`.
- **Đặc tính liên kết:** Gateway B chỉ có chất lượng cao hơn trong một khoảng thời gian ngắn, trong khi Gateway A vẫn còn khả dụng cho tới khi Gateway C đủ tốt.
- **Thuật toán đối chiếu:** `A1` (RSSI + H + TTT), `A2` (SAW + H + TTT), `A3` (Reward tức thời), `A4` (MDP v3).

## Tiêu chí đánh giá
- Chuỗi chuyển tuyến thực tế: kỳ vọng A4 chọn `A → C` (1 HO) thay vì `A → B → C` (2 HO) để giảm chi phí chuyển `λ`.
- Số handover mỗi chuyến (`HO / chuyến`) và tỷ lệ `ping-pong (%)`.
- Gián đoạn telemetry: `Loss toàn chuyến (%)`, `Khoảng trống p95 (ms)`, `RTT p95 (ms)`.

## Cấu trúc lưu kết quả
Mỗi lần chạy cho từng thuật toán được lưu nối tiếp vào `docs/ketquahandover/K4a/<A1|A2|A3|A4>/run_XX/`:
- `central.log`: Log thực thi của `central.exe`.
- `handover_trace.csv`: Lịch sử yêu cầu và xác nhận handover.
- `central_metrics/*.csv`: Các file CSV metric của Central và Proxy trong lượt đo.
- `central.json`: File cấu hình đã dùng cho lượt đo.
