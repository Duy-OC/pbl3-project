# K3 — Bay qua vùng giao A/B/C ở các tốc độ (Chưa bật Skip Handover)

## Mục tiêu
Đo hành vi chuyển tuyến (chuỗi gateway xác nhận, số handover, gap telemetry lớn nhất và tỷ lệ mất gói) của 3 thuật toán khi bay qua vùng giao 3 gateway A/B/C ở tốc độ `2 m/s` và `5 m/s` với **H + TTT bật**. *(Nhánh Skip Handover sẽ được bổ sung sau khi triển khai công tắc Skip trong mã nguồn).*

## Quỹ đạo & Cấu hình
- **Tốc độ:** `2 m/s` và `5 m/s`, cao độ `z = 10 m`, `hold = 0`.
- **5 Waypoint (Gazebo world, m):**
  1. `(5, -12)` — Bắt đầu trong vùng A
  2. `(20, -23)` — Tiến vào vùng giao A/C
  3. `(30, -25)` — Tâm vùng giao A/B/C ($d_C \approx 27\text{ m} < d_A = d_B \approx 39\text{ m}$)
  4. `(40, -22)` — Rời A, qua vùng giao B/C
  5. `(55, -10)` — Kết thúc trong vùng B
- **Bộ lọc:** Bật (`H = 2 dB` cho RSSI, `0,05 điểm` cho SAW/TOPSIS; `TTT = 400 ms`; `minimum_hold = 0 ms`).
- **Skip Handover:** Chưa bật.
- **Số lượt đo:** **18 lượt** (3 thuật toán × 2 tốc độ × 3 seed `11, 22, 33`).

| Phương pháp | Tốc độ | Hysteresis H | TTT | Seed | Số lượt |
|---|---:|---:|---:|---|---:|
| RSSI + H + TTT | 2 m/s | 2 dB | 400 ms | 11, 22, 33 | 3 |
| SAW + H + TTT | 2 m/s | 0,05 điểm | 400 ms | 11, 22, 33 | 3 |
| TOPSIS Euclidean + H + TTT | 2 m/s | 0,05 điểm | 400 ms | 11, 22, 33 | 3 |
| RSSI + H + TTT | 5 m/s | 2 dB | 400 ms | 11, 22, 33 | 3 |
| SAW + H + TTT | 5 m/s | 0,05 điểm | 400 ms | 11, 22, 33 | 3 |
| TOPSIS Euclidean + H + TTT | 5 m/s | 0,05 điểm | 400 ms | 11, 22, 33 | 3 |
| **Tổng K3** | | | | | **18** |

## Tệp kết quả lưu tại thư mục này
- `proxy_metrics_K3_*.csv`
- `handover_trace_K3_*.csv`
- `central_K3_*.log`
- `results.json`
