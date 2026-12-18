# K1 — So sánh RSSI, SAW và TOPSIS về mất telemetry

## Mục tiêu
Đo ảnh hưởng của thuật toán chọn gateway (**RSSI**, **SAW**, **TOPSIS Euclidean**) lên tỷ lệ mất telemetry và khoảng trống (gap) truyền dẫn khi UAV bay từ vùng phủ A sang B.

## Quỹ đạo & Cấu hình
- **Tọa độ Gazebo world (m):** `(5, 10, 10) → (55, −8, 10)` (dài $\approx 53{,}1\text{ m}$).
- **Tốc độ:** `5 m/s`, cao độ `10 m`, `SYSID = 1`.
- **Bộ lọc:** Tắt (`H = 0`, `TTT = 0 ms`, `minimum_hold = 0 ms`).
- **Skip Handover:** Tắt.
- **Số lượt đo:** **9 lượt** (3 thuật toán × 3 seed `11, 22, 33`).

| Phương pháp | Tốc độ | Hysteresis H | TTT | Seed | Số lượt |
|---|---:|---:|---:|---|---:|
| RSSI | 5 m/s | 0 dB | 0 ms | 11, 22, 33 | 3 |
| SAW | 5 m/s | 0 điểm | 0 ms | 11, 22, 33 | 3 |
| TOPSIS Euclidean | 5 m/s | 0 điểm | 0 ms | 11, 22, 33 | 3 |
| **Tổng K1** | | | | | **9** |

## Tệp kết quả lưu tại thư mục này
- `proxy_metrics_K1_*.csv`
- `handover_trace_K1_*.csv`
- `central_K1_*.log`
- `results.json`
