# K2 — Đánh giá Hysteresis + TTT về hiện tượng Ping-Pong

## Mục tiêu
Đo sự thay đổi số lần ping-pong (A→B→A hoặc B→A→B trong $\le 2\text{ s}$) và chi phí gap/mất gói khi bật đồng thời **Hysteresis (H)** và **Time-To-Trigger (TTT)** cho từng thuật toán.

## Quỹ đạo & Cấu hình
- **Tốc độ:** `2 m/s`, cao độ `z = 10 m`, bay xuyên qua các waypoint (`hold = 0`).
- **5 Waypoint (Gazebo world, m) dọc đường trung trực A/B (`x = 30`):**
  `(30, -10, 10) → (30, 15, 10) → (30, -10, 10) → (30, 15, 10) → (30, -10, 10)`
- **Đặc điểm:** Toàn bộ tuyến nằm ngay giữa tâm vùng phủ chung A/B (`x = 30`, $d_A = d_B \approx 30\text{–}33{,}5\text{ m} \le 40\text{ m}$) và ngoài vùng phủ C ($d_C \ge 41{,}96\text{ m} > 40\text{ m}$), tổng quãng đường `100 m` (~`50 s` ở `2 m/s`), giúp đo hiện tượng ping-pong thuần túy do dao động kênh truyền.
- **Skip Handover:** Tắt.
- **Số lượt đo:** **18 lượt** (3 thuật toán × 2 cấu hình lọc × 3 seed `11, 22, 33`).

| Phương pháp | Tốc độ | Hysteresis H | TTT | Seed | Số lượt |
|---|---:|---:|---:|---|---:|
| RSSI | 2 m/s | 0 dB | 0 ms | 11, 22, 33 | 3 |
| RSSI + H + TTT | 2 m/s | 2 dB | 400 ms | 11, 22, 33 | 3 |
| SAW | 2 m/s | 0 dB | 0 ms | 11, 22, 33 | 3 |
| SAW + H + TTT | 2 m/s | 2 dB | 400 ms | 11, 22, 33 | 3 |
| TOPSIS Euclidean | 2 m/s | 0 dB | 0 ms | 11, 22, 33 | 3 |
| TOPSIS Euclidean + H + TTT | 2 m/s | 2 dB | 400 ms | 11, 22, 33 | 3 |
| **Tổng K2** | | | | | **18** |

## Tệp kết quả lưu tại thư mục này
- `proxy_metrics_K2_*.csv`
- `handover_trace_K2_*.csv`
- `central_K2_*.log`
- `results.json`
