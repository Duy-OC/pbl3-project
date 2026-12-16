# Kịch bản K4b · B là tuyến cần thiết ở đoạn giữa

## Mục tiêu
Kiểm tra khả năng chuyển kịp thời sang gateway trung gian B khi tuyến cũ A mất phủ trước lúc tuyến đích C khả dụng.

## Thiết lập Gazebo và liên kết
- **File quỹ đạo mặc định:** `config/plans/K4b.plan`
- **Quỹ đạo:** UAV bay theo lộ trình `A → sâu vào B → C`.
- **Đặc tính liên kết:** Ở đoạn giữa hành trình, UAV đi ra ngoài bán kính phủ `40 m` của Gateway A trong khi Gateway C chưa khả dụng; chỉ có Gateway B phục vụ được.
- **Thuật toán đối chiếu:** `A1` (RSSI + H + TTT), `A2` (SAW + H + TTT), `A3` (Reward tức thời), `A4` (MDP v3).

## Tiêu chí đánh giá
- Khả năng chuyển kịp sang B trước khi A mất phủ (tránh rớt kết nối).
- Ưu tiên `Loss toàn chuyến (%)` và `Khoảng trống p95 (ms)`.
- Tỷ lệ `HO fail (%)` và `RTT p95 (ms)`.

## Cấu trúc lưu kết quả
Mỗi lần chạy cho từng thuật toán được lưu nối tiếp vào `docs/ketquahandover/K4b/<A1|A2|A3|A4>/run_XX/`:
- `central.log`: Log thực thi của `central.exe`.
- `handover_trace.csv`: Lịch sử yêu cầu và xác nhận handover.
- `central_metrics/*.csv`: Các file CSV metric của Central và Proxy trong lượt đo.
- `central.json`: File cấu hình đã dùng cho lượt đo.
