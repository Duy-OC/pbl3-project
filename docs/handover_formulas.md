# Tổng hợp và giải thích chi tiết các công thức trong hệ thống Handover (PBL3)

Tài liệu này trích xuất toàn bộ các công thức toán học và quy tắc ra quyết định đang được cài đặt trực tiếp trong mã nguồn C++ (`src/proxy/`, `src/central/`) và Python (`scripts/`), kèm theo giá trị tham số thực tế từ các file cấu hình (`config/`).

---

## 1. Chuyển đổi tọa độ, khoảng cách và mô hình vùng phủ (Coverage)

### 1.1. Chuyển đổi hệ tọa độ NED sang Gazebo World
- **Nguồn:** `CoordinateTransform::apply` và `CoordinateTransform::applyVelocity` — [`src/proxy/coordinate_transform.h`](../src/proxy/coordinate_transform.h#L26-L50)
- **Đầu vào:** Tọa độ/vận tốc cục bộ của UAV theo chuẩn PX4 `LOCAL_POSITION_NED` là $(N, E, D)$ (North, East, Down), gốc tọa độ thế giới $\mathbf{O} = (O_x, O_y, O_z)$, góc xoay yaw $\psi = \text{northYawRad}$, độ lệch cao độ $\Delta z_0 = \text{altitudeOffset}$.

**Công thức vận tốc trong hệ World (Z-up):**
$$\begin{aligned}
v_x &= \cos(\psi)\cdot v_N + \sin(\psi)\cdot v_E \\
v_y &= \sin(\psi)\cdot v_N - \cos(\psi)\cdot v_E \\
v_z &= -v_D
\end{aligned}$$

**Công thức vị trí trong hệ World:**
$$\begin{aligned}
x &= O_x + \cos(\psi)\cdot N + \sin(\psi)\cdot E \\
y &= O_y + \sin(\psi)\cdot N - \cos(\psi)\cdot E \\
z &= O_z + \Delta z_0 - D
\end{aligned}$$

**Giải thích:**
- PX4 dùng hệ trục **NED** (North-East-Down, trục Z hướng xuống), còn Gazebo World dùng hệ trục **ENU/Z-up** (trục Z hướng lên), nên $z$ đổi dấu từ $-D$.
- Do hướng Bắc của NED có thể lệch một góc $\psi$ so với trục $X$ của Gazebo World (trong `config/proxy.json`, $\psi = \frac{\pi}{2} \approx 1.5708\text{ rad}$, tức trục North trùng với trục $+Y$ và trục East trùng với trục $+X$), phép quay 2D được áp dụng trước khi cộng vào gốc $\mathbf{O}$.

---

### 1.2. Khoảng cách 2D, 3D và điều kiện vùng phủ
- **Nguồn:** `GatewayZone` & `CoverageModel::evaluateOne` — [`src/proxy/coverage_model.h`](../src/proxy/coverage_model.h#L10-L55)
- Với vị trí UAV $\mathbf{p} = (x, y, z)$ và vị trí anten Gateway $g$ là $\mathbf{g} = (x_g, y_g, z_g)$ với bán kính phủ $R_g$:

**Khoảng cách ngang (Horizontal Distance):**
$$d_{\text{2D}}(g) = \sqrt{(x - x_g)^2 + (y - y_g)^2}$$

**Khoảng cách không gian 3D (3D Distance):**
$$d_{\text{3D}}(g) = \sqrt{(x - x_g)^2 + (y - y_g)^2 + (z - z_g)^2}$$

**Điều kiện nằm trong vùng phủ (`inRange`):**
$$\text{inRange}(g) = \Big( d_{\text{2D}}(g) \le R_g \Big)$$

**Giải thích & Tham số thực tế (`config/zones.json`):**
- Hệ thống sử dụng mô hình **hard radius** theo mặt phẳng ngang (`horizontal`), lấy dấu $\le$ (`boundary_inclusive: true`).
- Cả 3 Gateway đều có $R_g = 40.0\text{ m}$ và độ cao anten $z_g = 3.6\text{ m}$:
  - Gateway A: $(0.0,\; 0.0,\; 3.6)$
  - Gateway B: $(60.0,\; 0.0,\; 3.6)$
  - Gateway C: $(30.0,\; -51.96152423,\; 3.6)$
- Nếu `inRange(g) == false`, `CoverageGate::allow` ([`src/proxy/coverage_gate.h`](../src/proxy/coverage_gate.h#L28-L43)) sẽ chặn cả Telemetry, Command và Probe qua Gateway $g$.

---

## 2. Công thức ước lượng RSSI (Log-Distance Path Loss + Shadowing)

- **Nguồn:** `RssiModel::estimateDbm` — [`src/proxy/rssi_model.h`](../src/proxy/rssi_model.h#L32-L44)

$$\text{RSSI}(d) = \text{RSSI}(d_0) - 10 \cdot n \cdot \log_{10}\!\left(\frac{\max(d_0,\, d_{\text{3D}})}{d_0}\right) - L_{\text{add}} + X_\sigma$$

Trong đó:
- $d_0 = \max(0.01,\; \text{referenceDistanceM})$: khoảng cách tham chiếu ($\text{m}$).
- $d_{\text{3D}}$: khoảng cách 3D từ UAV đến anten Gateway ($\text{m}$). Hàm $\max(d_0, d_{\text{3D}})$ đảm bảo khi UAV bay sát anten ($d_{\text{3D}} < d_0$), RSSI không vượt quá giá trị tham chiếu $\text{RSSI}(d_0)$.
- $\text{RSSI}(d_0) = \text{referenceRssiDbm}$: cường độ tín hiệu tại khoảng cách $d_0$ ($\text{dBm}$).
- $n = \text{pathLossExponent}$: hệ số suy hao đường truyền (Path Loss Exponent).
- $L_{\text{add}} = \text{additionalLossDb}$: suy hao bổ sung ($\text{dB}$), mặc định $0.0\text{ dB}$ (hoặc dùng để mô phỏng che khuất NLOS).
- $X_\sigma \sim \mathcal{N}(0, \sigma^2)$: nhiễu Gauss mô phỏng hiệu ứng che khuất ngẫu nhiên (Log-normal shadowing), chỉ cộng vào khi $\sigma = \text{shadowingStddevDb} > 0$.

**Tham số thực tế (`config/proxy.json`):**
- $d_0 = 1.0\text{ m}$, $\text{RSSI}(d_0) = -40.0\text{ dBm}$, $n = 2.0$ (không gian tự do), $\sigma = 0.0\text{ dB}$ (tắt nhiễu ngẫu nhiên để đảm bảo tính lặp lại khi đo).
- Với cấu hình này, tại rìa vùng phủ ngang $d_{\text{2D}} = 40\text{ m}$ (giả sử $\Delta z \approx 0 \Rightarrow d_{\text{3D}} \approx 40\text{ m}$):
  $$\text{RSSI}(40) \approx -40 - 10 \cdot 2 \cdot \log_{10}(40) \approx -72.04\text{ dBm}$$

---

## 3. Công thức ước lượng thời gian lưu trú (Residence Time — RT)

- **Nguồn:** `ResidenceTime::estimate` — [`src/proxy/residence_time.h`](../src/proxy/residence_time.h#L18-L37)

Giả sử UAV đang ở trong vùng phủ ($d_{\text{2D}} \le R$) với vị trí tương đối so với tâm Gateway là $(\Delta x, \Delta y) = (x - x_g,\; y - y_g)$ và vector vận tốc ngang $\mathbf{v} = (v_x, v_y) \neq \mathbf{0}$.

UAV tiếp tục chuyển động thẳng đều theo phương $\mathbf{v}$ sẽ rời khỏi đường tròn bán kính $R$ sau $t > 0$ giây khi:
$$(\Delta x + v_x t)^2 + (\Delta y + v_y t)^2 = R^2$$

Khai triển thành phương trình bậc 2 theo $t$:
$$a t^2 + b t + c = 0$$

Với các hệ số được tính trong code:
$$\begin{aligned}
a &= v_x^2 + v_y^2 > 0 \\
b &= 2(\Delta x \cdot v_x + \Delta y \cdot v_y) \\
c &= (d_{\text{2D}} - R)(d_{\text{2D}} + R) = d_{\text{2D}}^2 - R^2 \le 0
\end{aligned}$$

Nghiệm dương (thời gian còn lại đến khi ra khỏi vùng phủ, đơn vị giây) được tính bằng công thức ổn định số học (tránh lỗi triệt tiêu dấu phẩy động khi $b > 0$):
$$\text{RT} = \begin{cases}
\dfrac{-2c}{b + \sqrt{b^2 - 4ac}}, & \text{nếu } b > 0 \\[10pt]
\dfrac{-b + \sqrt{b^2 - 4ac}}{2a}, & \text{nếu } b \le 0
\end{cases}$$

**Giá trị tiện ích chuẩn hóa (`utility`):**
$$U_{\text{RT}} = \operatorname{clamp}\!\left(\frac{\text{RT}}{10.0},\; 0.0,\; 1.0\right)$$

**Giải thích:**
- Khi $d_{\text{2D}} \le R$ và $a > 0$, ta luôn có $c \le 0 \Rightarrow \Delta = b^2 - 4ac \ge b^2 \ge 0$, phương trình luôn có ít nhất một nghiệm không âm.
- Khi $b > 0$ (UAV đang bay hướng ra xa tâm Gateway), $-b + \sqrt{b^2 - 4ac}$ có thể rất nhỏ khi $|4ac| \ll b^2$, gây mất độ chính xác số thực; do đó code dùng dạng nhân liên hợp $\frac{-2c}{b + \sqrt{b^2 - 4ac}}$ (tương đương về mặt đại số).
- Nếu UAV đứng yên ($a = 0$) hoặc đang ngoài vùng phủ ($d_{\text{2D}} > R$), hàm trả về `std::nullopt`.

---

## 4. Công thức Handover theo RSSI, Hysteresis, TTT và Minimum Hold

Hệ thống có 2 nơi cài đặt logic Hysteresis + Time-To-Trigger (TTT):
1. `HandoverManager::evaluate` — [`src/central/handover_manager.h`](../src/central/handover_manager.h#L94-L206) (dùng cho chế độ `rssi` chuẩn, ví dụ `config/central_a1_rssi.json`).
2. `Saw::Selector::evaluate` khi bật cờ `useRssi = true` — [`src/central/saw_handover.h`](../src/central/saw_handover.h#L49-L119).

### 4.1. Kiểm tra sức khỏe liên kết hiện tại (`currentHealthy`)
Trong `HandoverManager::evaluate`, Gateway phục vụ hiện tại $g_{\text{curr}}$ được coi là **khỏe** (`currentHealthy == true`) khi thỏa đồng thời 4 điều kiện:
1. Có dữ liệu metrics mới (chưa quá hạn $\text{age} \le \text{metricsStaleTimeoutMs}$, mặc định $1500\text{ ms}$).
2. $\text{inRange}(g_{\text{curr}}) \neq 0$ (nằm trong vùng phủ).
3. $\text{linkUp}(g_{\text{curr}}) \neq 0$.
4. $\text{consecutiveTimeouts}(g_{\text{curr}}) < N_{\text{timeout}}$ (mặc định $N_{\text{timeout}} = 3$).

### 4.2. Lọc ứng viên hợp lệ (`candidates`)
Một Gateway ứng viên $g \neq g_{\text{curr}}$ chỉ được xét nếu thỏa:
$$\text{inRange}(g) \neq 0 \quad \land \quad \text{RTT}(g) \le \text{RTT}_{\max} \quad \land \quad \text{ProbeLoss}(g) \le L_{\max}$$
*(Tham số trong `config/central_a1_rssi.json`: $\text{RTT}_{\max} = 150\text{ ms}$, $L_{\max} = 0.2$).*

### 4.3. Công thức Hysteresis (Độ trễ biên độ tín hiệu)
Nếu liên kết hiện tại vẫn đang khỏe (`currentHealthy == true`), ứng viên $g$ chỉ được chấp nhận khi RSSI của nó vượt RSSI hiện tại ít nhất một ngưỡng **Hysteresis** $H$:
$$\text{RSSI}(g) \ge \text{RSSI}(g_{\text{curr}}) + H$$

Trong các ứng viên thỏa mãn, chọn ứng viên tốt nhất:
$$g^* = \arg\max_{g} \text{RSSI}(g)$$

*(Tham số trong `config/central_a1_rssi.json`: $H = \text{rssi\_hysteresis\_db} = 5.0\text{ dB}$).*

### 4.4. Công thức Minimum Hold (Thời gian giữ tối thiểu)
Nếu liên kết hiện tại đang khỏe (`currentHealthy == true`) và thời gian kể từ lần chuyển mạch gần nhất $t_{\text{switched}}$ chưa đủ ngưỡng giữ tối thiểu $T_{\text{hold}}$:
$$t_{\text{now}} - t_{\text{switched}} < T_{\text{hold}}$$
thì **hủy bộ đếm ứng viên** và **không cho phép handover**.
*(Trong `central_a1_rssi.json`: $T_{\text{hold}} = 0\text{ ms}$; mặc định trong struct là $3000\text{ ms}$).*

### 4.5. Công thức Time-To-Trigger (TTT — Thời gian duy trì điều kiện)
- **Trường hợp 1 — Liên kết hiện tại mất/lỗi (`!currentHealthy`):** Chuyển mạch **ngay lập tức** sang $g^*$ (Immediate Failover), bỏ qua cả Minimum Hold và TTT.
- **Trường hợp 2 — Liên kết hiện tại vẫn khỏe (`currentHealthy`):**
  - Khi ứng viên tốt nhất $g^*$ mới xuất hiện (hoặc thay đổi so với chu kỳ trước), hệ thống ghi nhận mốc thời gian bắt đầu $t_{\text{since}} = t_{\text{now}}$.
  - Khi $g^*$ giữ vững vị trí ứng viên tốt nhất liên tục đủ khoảng thời gian $\text{TTT}$:
    $$t_{\text{now}} - t_{\text{since}} \ge \text{TTT}$$
    thì mới phát lệnh chuyển mạch sang $g^*$.
  - Nếu ở bất kỳ bước đánh giá nào không còn ứng viên thỏa Hysteresis, $t_{\text{since}}$ bị xóa (`triggerCandidate_.erase`), buộc phải đếm lại từ đầu.

*(Tham số trong `config/central_a1_rssi.json`: $\text{TTT} = \text{time\_to\_trigger\_ms} = 1000\text{ ms}$).*

**Ý nghĩa:**
- **Hysteresis ($H$)** ngăn hiện tượng chuyển mạch qua lại liên tục (*ping-pong*) do dao động RSSI quanh ranh giới giữa hai Gateway.
- **TTT** đảm bảo tín hiệu ứng viên thực sự ổn định trong một khoảng thời gian (ví dụ 1 giây) chứ không phải do nhiễu tức thời.
- **Minimum Hold** ép UAV bám vào Gateway mới vừa chuyển tới một khoảng thời gian tối thiểu trước khi xét chuyển tiếp.

---

## 5. Công thức SAW (Simple Additive Weighting)

- **Nguồn:** `Saw::score` và `Saw::Selector::evaluate` — [`src/central/saw_handover.h`](../src/central/saw_handover.h#L15-L119)

### 5.1. Chuẩn hóa 3 tiêu chí thành phần về $[0, 1]$
Điều kiện hợp lệ của Gateway $g$ tại thời điểm đánh giá: vị trí `Valid`, `inRange == true`, `rssiDbm` hữu hạn, `residenceSeconds >= 0`, và `commandCapacity > 0` với `commandQueued <= commandCapacity`.

1. **Điểm cường độ tín hiệu ($S_{\text{signal}}$):**
   $$S_{\text{signal}}(g) = \operatorname{clamp}\!\left(\frac{\text{RSSI}(g) + 90.0}{50.0},\; 0.0,\; 1.0\right)$$
   *(Ánh xạ tuyến tính dải $\text{RSSI} \in [-90\text{ dBm}, -40\text{ dBm}]$ về $[0, 1]$).*

2. **Điểm thời gian lưu trú ($S_{\text{time}}$):**
   $$S_{\text{time}}(g) = \operatorname{clamp}\!\left(\frac{\text{RT}(g)}{10.0},\; 0.0,\; 1.0\right)$$
   *(Ánh xạ tuyến tính dải $\text{RT} \in [0\text{ s}, 10\text{ s}]$ về $[0, 1]$).*

3. **Điểm tải khả dụng của Gateway ($S_{\text{load}}$):**
   $$S_{\text{load}}(g) = 1.0 - \frac{q_{\text{cmd}}(g)}{C_{\text{cmd}}(g)}$$
   Trong đó $q_{\text{cmd}} = \text{commandQueued}$ là số lệnh đang chờ trong hàng đợi và $C_{\text{cmd}} = \text{commandCapacity}$ là sức chứa hàng đợi của Gateway.

### 5.2. Tổng điểm SAW (Trọng số đều $w_1 = w_2 = w_3 = \frac{1}{3}$)
$$S_{\text{SAW}}(g) = \frac{S_{\text{signal}}(g) + S_{\text{time}}(g) + S_{\text{load}}(g)}{3.0}$$

### 5.3. Điều kiện chuyển mạch của SAW
Chọn Gateway có điểm SAW cao nhất:
$$g^* = \arg\max_{g} S_{\text{SAW}}(g)$$

- Nếu Gateway hiện tại $g_{\text{curr}}$ vẫn đang khả dụng (`servingAvailable == true`):
  - Kiểm tra Minimum Hold: $t_{\text{now}} - t_{\text{switched}} \ge T_{\text{hold}}$.
  - Kiểm tra **Hysteresis theo điểm SAW** ($H_{\text{SAW}}$):
    $$S_{\text{SAW}}(g^*) > S_{\text{SAW}}(g_{\text{curr}}) \quad \land \quad S_{\text{SAW}}(g^*) - S_{\text{SAW}}(g_{\text{curr}}) \ge H_{\text{SAW}}$$
  - Kiểm tra **TTT** theo dấu thời gian `unixTimeMs` của gói metrics (`stamp`):
    $$\text{stamp} - \text{since} \ge \text{TTT}$$
- Nếu Gateway hiện tại mất kết nối/ra khỏi vùng phủ (`!servingAvailable`): chuyển ngay lập tức sang $g^*$ mà không cần chờ Hysteresis hay TTT.

*(Tham số thực tế trong `config/central_a2_saw.json`: $H_{\text{SAW}} = 0.1$, $\text{TTT} = 1000\text{ ms}$, $T_{\text{hold}} = 0\text{ ms}$).*

---

## 6. Công thức MDP (Markov Decision Process — v2, v3 Blackout-Aware) & Immediate

- **Nguồn C++ (thực thi online):** `Mdp::encode`, `Mdp::encodeV3`, `Mdp::Selector` — [`src/central/mdp_selector.h`](../src/central/mdp_selector.h#L76-L403)
- **Nguồn Python (huấn luyện offline):** [`scripts/mdp_handover_v3.py`](../scripts/mdp_handover_v3.py) và `value_iteration` — [`scripts/mdp_offline.py`](../scripts/mdp_offline.py)

### 6.1. Mã hóa trạng thái rời rạc (State Encoding)

Với mỗi Gateway $i \in \{A, B, C\}$, trạng thái liên kết $x_i$ được rời rạc hóa từ `(inRange, rssiDbm, residenceSeconds)`:

- **Phiên bản MDP v3 (`encodeV3`, dùng cho cả A3 Immediate và A4 MDP):**
  - Các ngưỡng mặc định (`Bins` trong `mdp_handover_v3.py`):
    - Ngưỡng RSSI: $E_{\text{rssi}} = (-76.0,\; -66.0,\; -56.0)\text{ dBm}$ (chia làm 4 mức $0..3$).
    - Ngưỡng RT: $E_{\text{rt}} = (1.0,\; 2.5,\; 5.0)\text{ s}$ (chia làm 4 mức $0..3$; nếu thiếu RT thì gán mức $3$).
  - Công thức mã hóa $x_i \in \{0, 1, \dots, 16\}$:
    $$x_i = \begin{cases}
    0, & \text{nếu } \text{inRange} = \text{false} \\
    1 + 4 \cdot \operatorname{idx}(E_{\text{rssi}}, \text{RSSI}) + \operatorname{idx}(E_{\text{rt}}, \text{RT}), & \text{nếu } \text{inRange} = \text{true}
    \end{cases}$$
    *(trong đó $\operatorname{idx}(E, v)$ là số lượng ngưỡng $\le v$, tương đương `std::upper_bound` / `bisect_right`).*
  - Vector trạng thái toàn hệ thống tại một bước thời gian ($\Delta t = 500\text{ ms}$):
    $$\mathbf{x} = (x_A, x_B, x_C), \qquad s = (g_{\text{curr}},\; \text{blk},\; \mathbf{x})$$
    với $\text{blk} \in \{0, 1\}$ là cờ **blackout** (bằng $1$ nếu vừa nhận ACK handover cho $g_{\text{curr}}$ trong vòng `blackout_after_ack_ms`).

- *(Phiên bản MDP v2 `encode` dùng lưới $3 \times 3$ với 2 ngưỡng RSSI và 2 ngưỡng RT: $x_i = 1 + 3\cdot \text{bin}(\text{RSSI}) + \text{bin}(\text{RT}) \in \{0..9\}$).*

### 6.2. Hàm lợi ích tức thời (Reward) và phương trình Bellman (MDP v3)
- **Nguồn:** `Bins.benefit`, `mdp_rows`, `action_values` — [`scripts/mdp_handover_v3.py`](../scripts/mdp_handover_v3.py#L39-L176)

1. **Lợi ích tín hiệu tại trạng thái $x_g$ (`benefit`):**
   Với $x_g > 0$, gọi $i = \lfloor (x_g - 1) / 4 \rfloor \in \{0, 1, 2, 3\}$ là chỉ số bin RSSI, và dải biên mở rộng $E' = (-90,\; e_0,\; e_1,\; e_2,\; -40)$:
   $$b(x_g) = \begin{cases}
   0, & \text{nếu } x_g = 0 \\
   \dfrac{\frac{E'_i + E'_{i+1}}{2} + 90}{50}, & \text{nếu } x_g > 0
   \end{cases}$$

2. **Phần thưởng tức thời $R(s, a)$ khi chọn hành động $a \in \{A, B, C\}$:**
   $$R\big((g_{\text{curr}}, \text{blk}, \mathbf{x}),\; a\big) = \begin{cases}
   b(x_{g_{\text{curr}}}), & \text{nếu } a = g_{\text{curr}} \text{ và } \text{blk} = 0 \text{ (giữ nguyên, không blackout)} \\
   0, & \text{nếu } a = g_{\text{curr}} \text{ và } \text{blk} = 1 \text{ (giữ nguyên trong bước blackout)} \\
   -\epsilon, & \text{nếu } a \neq g_{\text{curr}} \text{ (chuyển mạch, chịu chi phí } \epsilon \ge 0\text{)}
   \end{cases}$$

3. **Xác suất chuyển trạng thái có xét Blackout ($p_2$):**
   - Trong bước chuyển $a \neq g_{\text{curr}}$, trạng thái tiếp theo $(a, \text{blk}', \mathbf{y})$ có phân phối xác suất:
     $$P\big((a, \text{blk}', \mathbf{y}) \mid (g_{\text{curr}}, \text{blk}, \mathbf{x}), a\big) = P(\mathbf{y} \mid \mathbf{x}) \cdot w(\text{blk}')$$
     với $w(1) = p_2$ (xác suất bị gián đoạn bước thứ 2 sau handover) và $w(0) = 1 - p_2$.
   - Giá trị $p_2$ được hiệu chỉnh từ dữ liệu đo thực tế (`calibration` trong `mdp_handover_v3.py`):
     $$p_2 = \operatorname{mean}\!\left(\operatorname{clip}\!\left(\frac{\text{gap\_ms}}{500} - 1,\; 0,\; 1\right)\right)$$

4. **Phương trình Bellman Value Iteration:**
   $$Q(s, a) = R(s, a) + \gamma \sum_{s'} P(s' \mid s, a)\, V(s'), \qquad V(s) = \max_{a} Q(s, a), \qquad \pi^*(s) = \arg\max_{a} Q(s, a)$$
   *(Hệ số chiết khấu mặc định $\gamma = 0.9$, sai số hội tụ $10^{-8}$; trường hợp **A3 Immediate** dùng chính sách khi không xét phạt/tính toán dài hạn tương ứng `policy_immediate.json`, còn **A4 MDP** dùng `policy_v3.json`).*

### 6.3. Cơ chế Load Tie-Break trên MDP v3 (nếu cấu hình)
- **Nguồn:** `Mdp::Selector::chooseByLoad` — [`src/central/mdp_selector.h`](../src/central/mdp_selector.h#L369-L403)
- Gọi $a^* = \text{row.action}$ là hành động tối ưu từ bảng MDP với giá trị $Q_{\text{best}} = Q(s, a^*)$, và $\rho(g) = \frac{q_{\text{cmd}}(g)}{C_{\text{cmd}}(g)}$ là độ chiếm dụng hàng đợi của Gateway $g$.
- Một Gateway thay thế $g \neq a^*$ có thể được chọn thay cho $a^*$ nếu thỏa đồng thời:
  1. $Q_{\text{best}} - Q(s, g) \le \text{load\_tiebreak\_q\_margin}$ (giá trị Q gần tương đương).
  2. Không trong thời gian `cooldown` (khi `inRange == true` và $t_{\text{now}} - t_{\text{switched}} < \text{cooldownMs}$).
  3. Nếu `mayLeaveServing == false`, thì không được rời nếu $a^* = g_{\text{curr}}$.
  4. Tải của $g$ thấp hơn đáng kể so với $a^*$:
     $$\rho(g) < \rho(a^*) \quad \land \quad \rho(g) \le \rho(a^*) - \text{minLoadGap}$$
  5. Trong các Gateway thỏa mãn, chọn Gateway có $(\rho(g),\, Q_{\text{best}} - Q(s, g))$ nhỏ nhất.
