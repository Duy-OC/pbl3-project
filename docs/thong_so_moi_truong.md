# Thông số Môi trường Mô phỏng Handover (PBL3)

Tài liệu này tổng hợp và giải thích chi tiết bộ thông số môi trường mô phỏng handover cho hệ thống 3 Gateway, được thiết lập trong [`config/zones.json`](../config/zones.json), [`config/proxy.json`](../config/proxy.json), [`config/env_handover.json`](../config/env_handover.json) và [`src/proxy/rssi_model.h`](../src/proxy/rssi_model.h) *(chưa bao gồm kịch bản quỹ đạo bay)*.

---

## 1. Bảng tổng hợp thông số môi trường

| Nhóm | Thông số | Giá trị mặc định (Quét khảo sát) | Ghi chú |
| :--- | :--- | :--- | :--- |
| **Map** | Tên world | `map_PBL3` | Hệ tọa độ `gazebo_world` ($x$: East, $y$: North, $z$: Up), đơn vị `m` |
| **Map** | Số gateway | 3 (`A`, `B`, `C`) | Tam giác đều cạnh $60\text{ m}$ |
| **Map** | Tọa độ anten A / B / C | $(0; 0; 3{,}6)$ / $(60; 0; 3{,}6)$ / $(30; -51{,}96; 3{,}6)\text{ m}$ | Cao độ anten $z_g = 3{,}6\text{ m}$ |
| **Map** | Mô hình vùng phủ | `hard_radius`, $d_{\text{2D}} \le R$ | Tính theo khoảng cách ngang, gồm cả biên |
| **Map** | Bán kính phủ $R$ | $40\text{ m}$ | Vùng giao nhau mỗi cặp rộng $20\text{ m}$ |
| **Kênh truyền** | Mô hình suy hao | `log_distance` | $\text{RSSI} = \text{RSSI}(d_0) - 10 \cdot n \cdot \log_{10}(d/d_0)$ |
| **Kênh truyền** | Khoảng cách tham chiếu $d_0$ | $1{,}0\text{ m}$ | — |
| **Kênh truyền** | $\text{RSSI}(d_0)$ | $-40\text{ dBm}$ | — |
| **Kênh truyền** | Hệ số suy hao $n$ | $2{,}0$ | Suy hao không gian tự do (LoS) |
| **Kênh truyền** | Shadowing $\sigma_{\text{shad}}$ | $3\text{ dB}$ *(quét: $0, 2, 4, 6\text{ dB}$)* | Log-normal, tương quan theo khoảng cách |
| **Kênh truyền** | Khoảng cách tương quan $d_{\text{corr}}$ | $5\text{ m}$ | Phù hợp map nhỏ ($R = 40\text{ m}$, không dùng $50\text{ m}$) |
| **Kênh truyền** | Fast fading | Rayleigh *(tùy chọn)* | Bật ở chế độ "thực tế" |
| **Đo lường** | Chu kỳ đo $T_{\text{meas}}$ | $100\text{ ms}$ | Khớp `probe.interval_ms = 100` |
| **Đo lường** | Nhiễu đo RSSI $\sigma_{\text{meas}}$ | $1{,}5\text{ dB}$ *(quét: $0, 1, 2, 3\text{ dB}$)* | Nhiễu Gauss độc lập mỗi lần đo |
| **Đo lường** | Hạt giống ngẫu nhiên (`random_seed`) | `1` *(cố định theo `config/proxy.json`)* | Giữ đồng nhất chuỗi nhiễu kênh cho mọi lượt đo |
| **Đo lường** | Làm tròn RSSI | $1\text{ dB}$ | Lượng tử hóa kết quả đo |
| **Đo lường** | Bộ lọc L3 | $k = 4$ ($a = 0{,}5$) | Bộ lọc IIR chuẩn 3GPP |
| **Sự kiện** | Thời gian gián đoạn handover | $50\text{ ms}$ | Thời gian mất/gián đoạn gói khi chuyển Gateway |
| **Sự kiện** | Lỗi handover (RLF) | $d_{\text{2D}}$ tới cell phục vụ $> R$ | UAV ra khỏi vùng phủ mà chưa kịp chuyển cell |
| **Sự kiện** | Thời gian xét ping-pong $T_{\text{crit}}$ | $2\text{ s}$ ($2000\text{ ms}$) | Quay lại cell cũ trong vòng $2\text{ s}$ |
| **UAV** | Độ cao bay | $10\text{ m}$ *(tùy chọn khảo sát: $10, 20\text{ m}$)* | — |
| **UAV** | Tốc độ bay | $2, 5\text{ m/s}$ *(mở rộng: $10\text{ m/s}$)* | K1: $5\text{ m/s}$; K2: $2\text{ m/s}$; K3: $2, 5\text{ m/s}$ |
| **Thuật toán** | Hysteresis | $0\text{ dB}$ (tắt) / $2\text{ dB}$ (RSSI) / $0{,}05$ điểm (SAW, TOPSIS) | Dải quét mở rộng: $0\text{–}6\text{ dB}$ |
| **Thuật toán** | TTT & Minimum Hold | $\text{TTT} = 0\text{ ms}$ (tắt) / $400\text{ ms}$ (bật); `hold = 0 ms` | Dải quét TTT mở rộng: $0, 100, 200, 400, 640\text{ ms}$ |

---

## 2. Giải thích chi tiết từng nhóm thông số

### 2.1. Nhóm Map (Bản đồ & Vùng phủ)
- **Tam giác đều cạnh $60\text{ m}$, bán kính $R = 40\text{ m}$:** Khoảng cách giữa 2 Gateway bất kỳ là $60\text{ m} < 2R = 80\text{ m}$, do đó mỗi cặp Gateway luôn có một vùng giao nhau (overlap) bề rộng $20\text{ m}$ để UAV thực hiện handover mềm/trước khi mất kết nối.
- **Vùng phủ `hard_radius` ($d_{\text{2D}} \le R$):** Ranh giới vùng phủ được xác định bằng khoảng cách ngang 2D trên mặt phẳng $(x, y)$. Khi $d_{\text{2D}} > R$, liên kết bị cắt hoàn toàn.

### 2.2. Nhóm Kênh truyền (Channel Model)
- **Log-Distance Path Loss ($d_0 = 1\text{ m}$, $\text{RSSI}(d_0) = -40\text{ dBm}$, $n = 2{,}0$):** Mô tả suy hao trung bình theo khoảng cách 3D $d_{\text{3D}}$:
  $$\text{PL}(d) = \text{RSSI}(d_0) - 10 n \log_{10}\!\left(\frac{\max(d_0, d_{\text{3D}})}{d_0}\right)$$
  Với $n = 2{,}0$ (truyền sóng LoS ngoài trời), tín hiệu giảm $6\text{ dB}$ mỗi khi khoảng cách tăng gấp đôi.
- **Shadowing tương quan không gian ($\sigma_{\text{shad}} = 3\text{ dB}$, $d_{\text{corr}} = 5\text{ m}$):** Mô phỏng suy hao che khuất chậm theo mô hình tương quan Gudmundson:
  $$X_n = \rho \cdot X_{n-1} + \sqrt{1 - \rho^2} \cdot \sigma_{\text{shad}} \cdot Z_n, \qquad \rho = \exp\!\left(-\frac{\Delta s}{d_{\text{corr}}}\right)$$
  trong đó $\Delta s$ là quãng đường UAV di chuyển giữa 2 chu kỳ đo và $Z_n \sim \mathcal{N}(0, 1)$. Chọn $d_{\text{corr}} = 5\text{ m}$ vì bán kính vùng phủ chỉ $40\text{ m}$ (nếu dùng $50\text{ m}$ như mạng tế bào vĩ mô thì shadowing gần như không đổi trên toàn vùng phủ).
- **Fast fading (Rayleigh — tùy chọn):** Khi bật chế độ "thực tế", công suất kênh nhân thêm biến ngẫu nhiên phân phối mũ $\text{Exp}(1)$ (tương ứng biên độ Rayleigh), gây dao động nhanh $10 \log_{10}(\text{Exp}(1))\text{ dB}$ để kiểm tra độ bền của bộ lọc L3 và TTT.

### 2.3. Nhóm Đo lường (Measurement & Filtering)
- **Chu kỳ đo $100\text{ ms}$:** Mỗi giây hệ thống lấy $10$ mẫu RSSI từ các Gateway (`probe.interval_ms = 100`).
- **Nhiễu đo $\sigma_{\text{meas}} = 1{,}5\text{ dB}$ & Làm tròn $1\text{ dB}$:** Mô phỏng sai số phần cứng thu phát và độ phân giải lượng tử của bộ đo RSSI trước khi đưa vào bộ lọc.
- **Hạt giống ngẫu nhiên (`rssi.random_seed`):** Mặc định `1` trong `config/proxy.json`. Bộ sinh số ngẫu nhiên dùng `random_seed` để tạo chuỗi shadowing $Z_n$ và nhiễu đo RSSI. Giữ cố định `random_seed = 1` trong suốt đợt đo giúp mọi thuật toán (**RSSI**, **SAW**, **TOPSIS**) hoạt động trên cùng một cấu hình môi trường đồng nhất để so sánh công bằng.
- **Bộ lọc L3 ($k = 4 \Rightarrow a = 0{,}5$):** Theo chuẩn 3GPP TS 36.331 / 38.331, hệ số lọc được tính bởi $a = 2^{-k/4} = 2^{-1} = 0{,}5$:
  $$F_n = (1 - a)\, F_{n-1} + a\, M_n = 0{,}5\, F_{n-1} + 0{,}5\, M_n$$
  Bộ lọc IIR này giúp làm mượt nhiễu đo và fast fading trước khi so sánh Hysteresis/TTT, giảm chuyển mạch giả.

### 2.4. Nhóm Sự kiện đánh giá (KPIs & Failure)
- **Thời gian gián đoạn handover ($50\text{ ms}$):** Khoảng thời gian mất kết nối tạm thời khi chuyển tuyến từ Gateway cũ sang Gateway mới.
- **Lỗi handover — Radio Link Failure (RLF: $d_{\text{2D}} > R$):** Xảy ra khi UAV bay ra ngoài bán kính phủ $40\text{ m}$ của Gateway đang phục vụ trước khi quá trình handover hoàn tất (thường xảy ra nếu TTT quá lớn hoặc tốc độ UAV cao).
- **Ping-pong ($T_{\text{crit}} = 2\text{ s}$):** Nếu UAV handover từ cell $A \to B$ rồi quay lại $A$ trong vòng $\le 2\text{ s}$, sự kiện đó bị tính là một lần **ping-pong** (gây lãng phí báo hiệu và gián đoạn liên tục).

### 2.5. Nhóm UAV & Tham số quét Thuật toán
- **Độ cao bay ($10\text{ m}$ / $20\text{ m}$) & Tốc độ ($2, 5, 10\text{ m/s}$):**
  - Tốc độ càng cao ($10\text{ m/s}$), UAV đi hết vùng giao nhau $20\text{ m}$ càng nhanh (chỉ mất $2\text{ s}$), tạo áp lực đánh đổi giữa việc giữ **TTT** nhỏ để tránh RLF và **Hysteresis** đủ lớn để tránh ping-pong.
- **Dải quét Hysteresis ($0\text{–}6\text{ dB}$) & TTT ($0, 100, 200, 400, 640\text{ ms}$):** Dùng để vẽ đường cong đánh đổi (trade-off) giữa **tỷ lệ Ping-Pong**, **tỷ lệ RLF**, và **số lần Handover**.
