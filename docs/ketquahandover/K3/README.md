# Kịch bản K3 · B mạnh sóng nhưng đường truyền xấu

## Mục tiêu
Đánh giá vai trò của **RTT** và **packet loss** trong quyết định chuyển tuyến (so sánh A1 chỉ dùng RSSI với A2–A4 có xét RTT và loss).

## Thiết lập Gazebo và liên kết
- **File quỹ đạo mặc định:** `config/plans/K1_K3.plan`
- **Lịch suy giảm:** `config/k3_schedule.json` (chạy qua `scripts/udp_fault_relay.py`).
- **Quỹ đạo & liên kết:** UAV bay từ A → B; khi vào vùng giao, B có RSSI mạnh hơn A nhưng bị tiêm trễ RTT (`+240..300 ms`) và rớt gói (`35–45%`) theo lịch suy giảm.
- **Thuật toán đối chiếu:** `A1` (RSSI + H + TTT), `A2` (SAW + H + TTT), `A3` (Reward tức thời), `A4` (MDP v3).

## Tiêu chí đánh giá
- Gateway được chọn trong giai đoạn B suy giảm.
- Thời gian phản ứng (`t_đổi_tuyến − t_bắt_đầu_suy_giảm`).
- `RTT p95 (ms)` và `Loss toàn chuyến (%)` đầu cuối.

## Cấu trúc lưu kết quả
Mỗi lần chạy cho từng thuật toán được lưu nối tiếp vào `docs/ketquahandover/K3/<A1|A2|A3|A4>/run_XX/`:
- `central.log`: Log thực thi của `central.exe`.
- `relay.log`: Log của `udp_fault_relay.py` tiêm trễ/rớt gói theo `k3_schedule.json`.
- `handover_trace.csv`: Lịch sử yêu cầu và xác nhận handover.
- `central_metrics/*.csv`: Các file CSV metric của Central và Proxy trong lượt đo.
- `central.json`: File cấu hình đã dùng cho lượt đo.
