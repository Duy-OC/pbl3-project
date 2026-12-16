# Kịch bản K2 · Dao động ở biên (A–B)

## Mục tiêu
Đánh giá khả năng chống hiệu ứng **ping-pong** khi UAV hoạt động tại vùng giao thoa giữa hai gateway.

## Thiết lập Gazebo và liên kết
- **File quỹ đạo mặc định:** `config/plans/K2.plan`
- **Quỹ đạo:** UAV bay qua lại quanh vùng biên giữa Gateway A và Gateway B (`x ≈ 25..35 m`).
- **Đặc tính liên kết:** Cả hai tuyến A và B đều khả dụng nhưng thứ tự chất lượng / RSSI thay đổi ngắn hạn do nhiễu biên.
- **Thuật toán đối chiếu:** `A1` (RSSI + H + TTT), `A2` (SAW + H + TTT), `A3` (Reward tức thời), `A4` (MDP v3).

## Tiêu chí đánh giá
- Số lần handover mỗi chuyến (`HO / chuyến`).
- Tỷ lệ ping-pong: `HPR (%) = (Số lần quay lại GW cũ trong ≤ 5000 ms) / (Tổng HO thành công) × 100`.
- Chất lượng telemetry toàn chuyến: `Loss toàn chuyến (%)`, `Khoảng trống p95 (ms)`, `RTT p95 (ms)`.

## Cấu trúc lưu kết quả
Mỗi lần chạy cho từng thuật toán được lưu nối tiếp vào `docs/ketquahandover/K2/<A1|A2|A3|A4>/run_XX/`:
- `central.log`: Log thực thi của `central.exe`.
- `handover_trace.csv`: Lịch sử yêu cầu và xác nhận handover.
- `central_metrics/*.csv`: Các file CSV metric của Central và Proxy trong lượt đo.
- `central.json`: File cấu hình đã dùng cho lượt đo.
