# Kịch bản K1 · Chuyển vùng bình thường (A → B)

## Mục tiêu
Kiểm tra khả năng chuyển tuyến cơ bản giữa hai gateway trong điều kiện đường truyền nền tương đương.

## Thiết lập Gazebo và liên kết
- **File quỹ đạo mặc định:** `config/plans/K1_K3.plan`
- **Quỹ đạo:** UAV bay thẳng từ vùng phủ Gateway A `(0, 0)` sang vùng phủ Gateway B `(60, 0)` ở tốc độ và độ cao cố định (`25 m`).
- **Đặc tính liên kết:** RSSI của Gateway A giảm dần, RSSI của Gateway B tăng dần; RTT và packet loss nền của hai tuyến tương đương.
- **Thuật toán đối chiếu:** `A1` (RSSI + H + TTT), `A2` (SAW + H + TTT), `A3` (Reward tức thời), `A4` (MDP v3).

## Tiêu chí đánh giá
- Thời điểm chuyển tuyến (`HO / chuyến ≈ 1`).
- Tỷ lệ handover thành công / thất bại (`HO fail %`).
- Chất lượng telemetry đầu cuối: `Loss toàn chuyến (%)`, `Khoảng trống p95 (ms)`, `RTT p95 (ms)`.

## Cấu trúc lưu kết quả
Mỗi lần chạy cho từng thuật toán được lưu nối tiếp vào `docs/ketquahandover/K1/<A1|A2|A3|A4>/run_XX/`:
- `central.log`: Log thực thi của `central.exe`.
- `handover_trace.csv`: Lịch sử yêu cầu và xác nhận handover.
- `central_metrics/*.csv`: Các file CSV metric của Central và Proxy trong lượt đo.
- `central.json`: File cấu hình đã dùng cho lượt đo.
