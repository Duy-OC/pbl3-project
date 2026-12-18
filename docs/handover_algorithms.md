# Các thuật toán Handover: RSSI, SAW, TOPSIS và Cơ chế Hysteresis / TTT

Tài liệu này trình bày chi tiết công thức toán học, nguyên lý hoạt động, công dụng, ưu/nhược điểm và cách triển khai trong mã nguồn cho 3 thuật toán lựa chọn Gateway (**RSSI**, **SAW**, **TOPSIS**) cùng bộ lọc chống dao động (**Hysteresis**, **Time-To-Trigger — TTT**, **Minimum Hold**).

> **Tài liệu tham chiếu:**
> - Công thức nền tảng trong hệ thống: [`docs/handover_formulas.md`](handover_formulas.md)
> - Bài báo tham khảo cho SAW & TOPSIS: *Ciardiello, F., & Genovese, A. (2023). "A comparison between TOPSIS and SAW methods", Annals of Operations Research, 325:967–994.* (`s10479-023-05339-w`)

---

## 1. Cơ chế ổn định chuyển mạch: Hysteresis, TTT và Minimum Hold

Trước khi xét riêng từng thuật toán, cả **RSSI**, **SAW** và **TOPSIS** đều sử dụng chung 3 cơ chế bảo vệ khi liên kết hiện tại $g_{\text{curr}}$ vẫn đang khả dụng (`servingAvailable == true`):

### 1.1. Hysteresis (Ngưỡng trễ biên độ / điểm số)
- **Công thức:**
  - Với **RSSI**: $\text{RSSI}(g^*) \ge \text{RSSI}(g_{\text{curr}}) + H_{\text{dB}}$ (mặc định $H_{\text{dB}} = 5.0\text{ dB}$).
  - Với **SAW / TOPSIS**: $U(g^*) > U(g_{\text{curr}}) \;\land\; U(g^*) - U(g_{\text{curr}}) \ge H_{\text{score}}$ (mặc định $H_{\text{score}} = 0.1$).
- **Công dụng:** Tạo một "vùng đệm" quanh ranh giới giữa 2 Gateway để tránh hiện tượng **ping-pong** (UAV chuyển qua lại liên tục khi tín hiệu hoặc điểm số hai bên xấp xỉ nhau).

### 1.2. Time-To-Trigger (TTT — Thời gian duy trì điều kiện)
- **Công thức:**
  - Khi ứng viên tốt nhất $g^*$ bắt đầu thỏa mãn Hysteresis, ghi nhận mốc $t_{\text{since}}$.
  - Chỉ phát lệnh handover khi điều kiện duy trì liên tục:
    $$t_{\text{now}} - t_{\text{since}} \ge \text{TTT}$$
    (mặc định $\text{TTT} = 1000\text{ ms}$). Nếu $g^*$ thay đổi hoặc mất điều kiện, $t_{\text{since}}$ bị đặt lại.
- **Công dụng:** Lọc bỏ các đỉnh nhiễu tức thời (ví dụ sụt tín hiệu thoáng qua 1–2 chu kỳ), đảm bảo xu hướng vượt trội của Gateway mới là ổn định theo thời gian.

### 1.3. Minimum Hold & Immediate Failover
- **Minimum Hold:** Không cho phép handover lại nếu $t_{\text{now}} - t_{\text{switched}} < T_{\text{hold}}$ khi liên kết hiện tại còn khỏe.
- **Immediate Failover:** Nếu liên kết hiện tại bị mất hoặc ra khỏi vùng phủ (`!servingAvailable`), hệ thống **bỏ qua** Hysteresis, TTT và Minimum Hold để chuyển ngay lập tức sang Gateway khả dụng tốt nhất.

---

## 2. Thuật toán 1: RSSI (Received Signal Strength Indicator)

- **Mã nguồn:** [`src/central/saw_handover.h`](../src/central/saw_handover.h) (`useRssi = true`), [`src/central/handover_manager.h`](../src/central/handover_manager.h)
- **Cấu hình:** `"mode": "rssi"` trong [`config/central.json`](../config/central.json)

### Công thức
Mỗi Gateway $i$ trong vùng phủ (`inRange == true`) được đánh giá trực tiếp bằng cường độ tín hiệu thu (tính từ mô hình Log-Distance Path Loss trong `RssiModel::estimateDbm`):
$$U_{\text{RSSI}}(i) = \text{RSSI}_i = \text{RSSI}(d_0) - 10 \cdot n \cdot \log_{10}\!\left(\frac{\max(d_0, d_{\text{3D},i})}{d_0}\right) - L_{\text{add}} + X_\sigma$$
Chọn $g^* = \arg\max_i U_{\text{RSSI}}(i)$, chuyển mạch khi $\text{RSSI}(g^*) - \text{RSSI}(g_{\text{curr}}) \ge H_{\text{dB}}$ duy trì đủ $\text{TTT}$.

### Công dụng & Đặc điểm
- **Công dụng:** Làm thuật toán cơ sở (baseline) đơn giản nhất cho bài toán handover dựa trên khoảng cách/cường độ sóng.
- **Ưu điểm:** Độ phức tạp $O(m)$, phản ứng nhanh, chỉ phụ thuộc vào vị trí/khoảng cách tới Gateway.
- **Nhược điểm:** Không xét hướng bay (Residence Time) và không xét tải hàng đợi (Gateway Load) — có thể chọn Gateway gần nhưng UAV sắp bay ra khỏi vùng phủ hoặc Gateway đang nghẽn lệnh.

---

## 3. Thuật toán 2: SAW (Simple Additive Weighting)

- **Mã nguồn:** `Saw::score` & `Saw::Selector` — [`src/central/saw_handover.h`](../src/central/saw_handover.h)
- **Cấu hình:** `"mode": "saw"` trong [`config/central.json`](../config/central.json)

### Công thức (theo Section 3.1, Ciardiello & Genovese 2023)
Mỗi Gateway $i$ được đánh giá trên $n = 3$ tiêu chí lợi ích đã chuẩn hóa về $[0, 1]$:
1. **Cường độ tín hiệu:** $r_{i,1} = \operatorname{clamp}\!\left(\dfrac{\text{RSSI}_i + 90.0}{50.0},\; 0,\; 1\right)$
2. **Thời gian lưu trú (Residence Time):** $r_{i,2} = \operatorname{clamp}\!\left(\dfrac{\text{RT}_i}{10.0},\; 0,\; 1\right)$
3. **Độ rảnh tải hàng đợi:** $r_{i,3} = 1.0 - \dfrac{q_{\text{cmd},i}}{C_{\text{cmd},i}}$

Điểm tổng hợp SAW với trọng số $w_j \ge 0$ ($\sum_{j=1}^3 w_j = 1$, mặc định $w_1 = w_2 = w_3 = \frac{1}{3}$):
$$U_{\text{SAW}}(i) = \sum_{j=1}^{3} w_j r_{i,j} = \frac{r_{i,1} + r_{i,2} + r_{i,3}}{3}$$

### Công dụng & Đặc điểm
- **Công dụng:** Cân bằng đa tiêu chí (tín hiệu + thời gian bám vùng phủ + tải Gateway) bằng tổng trọng số tuyến tính.
- **Ưu điểm:** Tính toán cực nhẹ, có tính cộng tuyến tính (additive) và **không bị hiện tượng đảo thứ hạng (rank reversal)** khi thêm/bớt Gateway ứng viên.
- **Nhược điểm:** Các tiêu chí bù trừ tuyến tính hoàn toàn (một tiêu chí rất cao có thể che lấp một tiêu chí rất tệ).

---

## 4. Thuật toán 3: TOPSIS (Technique for Order of Preference by Similarity to Ideal Solution)

- **Mã nguồn:** `Topsis::rank` & `Topsis::Selector` — [`src/central/topsis_handover.h`](../src/central/topsis_handover.h)
- **Cấu hình:** `"mode": "topsis"` trong [`config/central.json`](../config/central.json)

### Công thức (theo Section 3.2 & Section 4, Ciardiello & Genovese 2023)
Cho $m$ Gateway khả dụng (alternatives) và $n = 3$ tiêu chí lợi ích $x_{ij} = r_{ij} \in [0, 1]$ ($j \in \{1, 2, 3\}$ tương ứng Signal, Residence Time, Available Load):

1. **Chuẩn hóa vector (Vector Normalization — Section 4):**
   $$r'_{ij} = \frac{x_{ij}}{\sqrt{\sum_{k=1}^{m} x_{kj}^2}}$$
2. **Ma trận chuẩn hóa có trọng số (Step 1):**
   $$v_{ij} = w_j \cdot r'_{ij}, \qquad \sum_{j=1}^{3} w_j = 1$$
3. **Xác định Giải pháp Lý tưởng Dương (PIS $v^*$) và Lý tưởng Âm (NIS $v^{**}$) (Step 2):**
   Vì cả 3 tiêu chí đều là tiêu chí lợi ích ($j \in J^+$):
   $$v_j^* = \max_{i=1..m} v_{ij}, \qquad v_j^{**} = \min_{i=1..m} v_{ij}$$
4. **Tính khoảng cách tới PIS ($S_i^*$) và NIS ($S_i^{**}$) (Step 3):**
   Hỗ trợ cả 3 chuẩn khoảng cách Minkowski được nghiên cứu trong bài báo:
   - **Euclidean** (`"euclidean"`, mặc định):
     $$S_i^* = \sqrt{\sum_{j=1}^{3} (v_j^* - v_{ij})^2}, \qquad S_i^{**} = \sqrt{\sum_{j=1}^{3} (v_{ij} - v_j^{**})^2}$$
   - **Manhattan** (`"manhattan"`, cho kết quả gần SAW nhất theo kết luận bài báo):
     $$S_i^* = \sum_{j=1}^{3} |v_j^* - v_{ij}|, \qquad S_i^{**} = \sum_{j=1}^{3} |v_{ij} - v_j^{**}|$$
   - **Tchebychev** (`"tchebychev"`):
     $$S_i^* = \max_{j=1..3} |v_j^* - v_{ij}|, \qquad S_i^{**} = \max_{j=1..3} |v_{ij} - v_j^{**}|$$
5. **Hệ số tiệm cận (Closeness Coefficient — Step 4):**
   $$U_{\text{TOPSIS}}(i) = \frac{S_i^{**}}{S_i^{**} + S_i^*} \in [0, 1]$$
   Gateway có $U_{\text{TOPSIS}}(i)$ lớn nhất (gần PIS nhất và xa NIS nhất) là ứng viên tốt nhất.

### Công dụng & Đặc điểm
- **Công dụng:** Ra quyết định handover đa tiêu chí có tính đến hình học tương đối giữa các Gateway đang cạnh tranh tại cùng thời điểm (gần điểm tốt nhất và xa điểm tệ nhất).
- **Ưu điểm:** Phản ánh tốt sự đánh đổi giữa các tiêu chí khi có nhiều Gateway ứng viên; khoảng cách Manhattan giúp TOPSIS giữ tính ổn định gần giống SAW và giảm thiểu đảo thứ hạng (*rank reversal*).
- **Nhược điểm:** Chi phí tính toán cao hơn SAW một chút (cần duyệt ma trận $m \times n$ hai lượt để chuẩn hóa vector và tìm PIS/NIS) và có thể nhạy cảm khi số lượng Gateway ứng viên thay đổi đột ngột (rank reversal).

---

## 5. Bảng so sánh nhanh

| Tiêu chí | RSSI | SAW | TOPSIS |
| :--- | :--- | :--- | :--- |
| **Số tiêu chí xét** | 1 (RSSI) | 3 (RSSI, RT, Load) | 3 (RSSI, RT, Load) |
| **Chuẩn hóa dữ liệu** | Không | Min-Max tuyến tính $[0,1]$ | Min-Max $[0,1]$ + Vector norm |
| **Cơ chế xếp hạng** | Giá trị lớn nhất | Tổng trọng số $\sum w_j r_{ij}$ | Tiệm cận PIS/NIS $\frac{S_i^{**}}{S_i^{**}+S_i^*}$ |
| **Chống Ping-Pong** | Hysteresis ($\text{dB}$) + TTT | Hysteresis (score) + TTT | Hysteresis (score) + TTT |
| **Rank Reversal** | Không | Không | Có thể xảy ra (ít nhất với Manhattan) |
