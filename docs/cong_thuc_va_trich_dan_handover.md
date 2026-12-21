# Hệ thống Công thức Toán học & Trích dẫn Khoa học — Thuật toán `ARTS-SAW` & Chuyển giao Đa Gateway cho UAV (PBL3)

Tài liệu này tổng hợp toàn bộ hệ thống công thức toán học đang được cài đặt đồng nhất giữa mã nguồn C++ (`src/proxy/`, `src/central/`) và bộ mô phỏng kiểm chứng 200 seed (`dashboard/node-red/sim_engine.js`), trình bày theo quy chuẩn bài báo khoa học: mọi phương trình đều được đánh số liên tục, phân biệt rõ **công thức gốc kế thừa từ tài liệu khoa học** với **biến đổi/cài đặt cho hệ thống UAV PX4 SITL**, và gắn số trích dẫn `[1]–[12]` kèm liên kết DOI/URL trực tiếp ở cuối tài liệu.

> **Thuật toán đề xuất tổng hợp — `ARTS-SAW` (*Adaptive Residence-Time & Skip-enabled SAW*):** Kết hợp 3 tầng thống nhất trên cùng 3 tiêu chí $(\text{RSSI}_{\text{L3}}\text{ có 3D NLoS},\; RT,\; \text{Load})$ với trọng số đồng nhất $w = (\tfrac{1}{3}, \tfrac{1}{3}, \tfrac{1}{3})$:
> 1. **Tầng 1 — SAW chuẩn hóa biên cố định** *(Phương trình 12, 14)*: bất biến theo số trạm $m \in \{2, 3\}$, tránh hiệu ứng méo thang đo (*scale distortion*) của TOPSIS khi có trạm ngoại lai quá tải ở $m=3$, độ phức tạp $O(N)$.
> 2. **Tầng 2 — Load-Aware Skip Handover** *(Phương trình 23–24)*: chiết khấu $RT_{\text{eff}} = RT(1 - \beta L)$ với $T_{\text{skip}} = T_{\min,\text{alt}} = 6.0\text{ s}$, nhảy cóc bỏ qua trạm lướt ngắn/quá tải kèm chốt an toàn $T_{\text{safe}} = 0.8\text{ s}$.
> 3. **Tầng 3 — Hysteresis + RT-Adaptive TTT** *(Phương trình 19–19b)*: lấy $(H, TTT_{\text{base}})$ tối ưu từ bước quét vùng an toàn 200 seed và co giãn tự động $TTT_{\text{eff}} \in [100, 640]\text{ ms}$ theo $RT_{\text{curr}} / 6.0\text{ s}$.

---

## 1. Mô hình Không gian, Vùng phủ và Chuyển đổi Tọa độ

### 1.1. Chuyển đổi hệ tọa độ PX4 NED sang Gazebo World (ENU/Z-up)
- **Cài đặt:** [`src/proxy/coordinate_transform.h`](../src/proxy/coordinate_transform.h)
- Từ vector vị trí $(N, E, D)$ và vận tốc $(v_N, v_E, v_D)$ trong bản tin PX4 `LOCAL_POSITION_NED`, gốc tọa độ $\mathbf{O} = (O_x, O_y, O_z)$, góc xoay phương Bắc $\psi$ (`world_yaw_of_ned_rad`, mặc định $\psi = \pi/2\text{ rad}$) và độ lệch cao độ $\Delta z_0$:

$$\begin{aligned}
x &= O_x + \cos(\psi)\,N + \sin(\psi)\,E, & v_x &= \cos(\psi)\,v_N + \sin(\psi)\,v_E \\
y &= O_y + \sin(\psi)\,N - \cos(\psi)\,E, & v_y &= \sin(\psi)\,v_N - \cos(\psi)\,v_E \\
z &= O_z + \Delta z_0 - D, & v_z &= -v_D
\end{aligned} \tag{1}$$

### 1.2. Khoảng cách Euclid 2D, 3D và điều kiện vùng phủ
- **Nguồn kế thừa:** Khoảng cách Euclid 3D giữa trạm mặt đất và UAV theo mô hình liên kết không–đất chuẩn [1].
- **Cài đặt:** [`src/proxy/coverage_model.h`](../src/proxy/coverage_model.h), [`config/zones.json`](../config/zones.json)
- Với vị trí UAV $\mathbf{p} = (x, y, z)$ và vị trí anten Gateway $g \in \{A, B, C\}$ là $\mathbf{g} = (x_g, y_g, z_g)$, bán kính phủ ngang $R_g = 40\text{ m}$ (bố trí tam giác đều cạnh $60\text{ m}$, dải giao rộng $20\text{ m}$):

$$d_{\text{2D}}(g) = \sqrt{(x - x_g)^2 + (y - y_g)^2}, \qquad d_{\text{3D}}(g) = \sqrt{(x - x_g)^2 + (y - y_g)^2 + (z - z_g)^2} \tag{2}$$

$$\text{inRange}(g) = \mathbb{I}\!\left(d_{\text{2D}}(g) \le R_g\right) \tag{3}$$

*(Nếu $\text{inRange}(g) = 0$, [`CoverageGate`](../src/proxy/coverage_gate.h) chặn chuyển tiếp telemetry, command và probe qua Gateway $g$.)*

---

## 2. Mô hình Kênh truyền và Lọc Đo đạc RSSI

### 2.1. Mô hình suy hao Log-Distance Path Loss & Log-Normal Shadowing
- **Nguồn gốc:** Mô hình truyền sóng không gian tự do / suy hao theo khoảng cách logarit kèm che khuất log-normal [1], [2].
- **Cài đặt:** [`src/proxy/rssi_model.h`](../src/proxy/rssi_model.h), [`config/proxy.json`](../config/proxy.json), [`config/env_handover.json`](../config/env_handover.json)

$$\text{RSSI}_g(d_{\text{3D}}) = \text{RSSI}(d_0) - 10\,n\,\log_{10}\!\left(\frac{\max(d_0,\, d_{\text{3D}})}{d_0}\right) - L_{\text{add}} + X_\sigma \tag{4}$$

Trong đó $d_0 = 1.0\text{ m}$, $\text{RSSI}(d_0) = -40.0\text{ dBm}$, hệ số suy hao $n = 2.0$, và $X_\sigma \sim \mathcal{N}(0, \sigma^2)$.

### 2.1b. Mô hình che khuất tòa nhà 3D động (Dynamic 3D LoS/NLoS Ray-Box)
- **Nguồn gốc:** Kiểm tra giao cắt tia 3D với hộp giới hạn trục (Slab Ray–AABB intersection — Kay–Kajiya / Williams) giữa UAV $\mathbf{p} = (x, y, z)$ và anten Gateway $\mathbf{g} = (x_g, y_g, z_g)$ qua tập 12 tòa nhà $\mathcal{B}$ trong `map_PBL3.sdf` (suy hao NLoS đô thị tham chiếu bối cảnh [2]).
- **Cài đặt:** `ObstacleModel::segmentIntersectsBox` ([`src/proxy/obstacle_model.h`](../src/proxy/obstacle_model.h)), [`src/proxy/udp_proxy.cpp`](../src/proxy/udp_proxy.cpp), [`config/proxy.json`](../config/proxy.json) (`rssi.dynamic_nlos`):

$$\begin{aligned}
t_{\min} &= \max_{u \in \{x,y,z\}} \min\!\left(\frac{b_{u,\min} - p_u}{g_u - p_u},\; \frac{b_{u,\max} - p_u}{g_u - p_u}\right), \qquad
t_{\max} = \min_{u \in \{x,y,z\}} \max\!\left(\frac{b_{u,\min} - p_u}{g_u - p_u},\; \frac{b_{u,\max} - p_u}{g_u - p_u}\right) \\[4pt]
L_{\text{add}}(g) &= \begin{cases}
L_{\text{NLoS}} = 15.0\text{ dB}, & \text{nếu } \exists\, b \in \mathcal{B}:\; \max(0, t_{\min}) \le \min(1, t_{\max}) \\
0.0\text{ dB}, & \text{ngược lại (LoS)}
\end{cases}
\end{aligned} \tag{4b}$$

### 2.2. Shadowing tương quan không gian & Bộ lọc Layer-3 (3GPP)
- **Nguồn gốc:** Mô hình tương quan hàm mũ Gudmundson cho shadowing theo quãng đường di chuyển $\Delta s$ và bộ lọc Layer-3 (L3) theo chuẩn 3GPP TS 38.331 [3].
- **Cài đặt đồng nhất (C++ 10 Hz & mô phỏng 200 seed):** [`src/proxy/rssi_model.h`](../src/proxy/rssi_model.h), [`src/proxy/udp_proxy.cpp`](../src/proxy/udp_proxy.cpp), [`dashboard/node-red/sim_engine.js`](../dashboard/node-red/sim_engine.js), [`config/proxy.json`](../config/proxy.json)

$$X_g(t) = \rho_s\,X_g(t - \Delta t) + \sqrt{1 - \rho_s^2}\,\sigma\,\varepsilon_t, \qquad \rho_s = \exp\!\left(-\frac{\Delta s}{d_{\text{corr}}}\right), \qquad \varepsilon_t \sim \mathcal{N}(0, 1) \tag{5}$$

$$F_g(t) = (1 - a)\,F_g(t - \Delta t) + a\,M_g(t), \qquad a = \frac{1}{2^{k/4}} \tag{6}$$

*(Tham số cấu hình đồng bộ trong `config/proxy.json`: $d_{\text{corr}} = 5.0\text{ m}$, $\sigma = 3.0\text{ dB}$, nhiễu đo $\sigma_{\text{meas}} = 1.5\text{ dB}$, bước làm tròn $1.0\text{ dB}$, hệ số lọc 3GPP $k = 4 \Rightarrow a = 0.5$, chu kỳ lấy mẫu & báo cáo $\Delta t = 100\text{ ms}$ / 10 Hz.)*

---

## 3. Ước lượng Thời gian Lưu trú (Residence Time — RT) và Tải Gateway

### 3.1. Công thức gốc từ tài liệu (UMLB-HO)
- **Nguồn gốc:** K. M. Addali *et al.* [4], [5] ước lượng thời gian lưu trú còn lại ($\text{RT}$) trong cell phục vụ dựa trên tốc độ suy giảm RSRP ($\rho$) tới ngưỡng biên cell ($R_D$) và thời gian lưu trú tại cell đích ($\text{STN}$):

$$R_D = \frac{1}{k}\sum_{i=1}^{k} M_{A3_s,i}, \qquad \rho = \frac{R_{P_1} - R_{P_2}}{t_2 - t_1} > 0, \qquad \tau_{\text{RT}} = \frac{R_{P_2} - R_D}{\rho}, \qquad \text{STN} = \frac{D}{V} \tag{7}$$

và mức chiếm dụng tải tế bào trung bình qua tỷ lệ khối tài nguyên vật lý ($\overline{\text{RBUR}}$) [4], [5]:

$$\overline{\text{RBUR}_i^t} = \frac{1}{T \cdot N_{\text{PRB}}} \sum_{\tau \in (t - T,\, t)} RB_i^\tau \tag{8}$$

*(Lưu ý học thuật: công thức gốc $\rho$ ở (7) đã được giữ đúng dấu dương theo bài gốc [4], [5] khi $R_{P_1} > R_{P_2}$ và $t_2 > t_1$.)*

### 3.2. Biến đổi và cài đặt chính xác hình học trong PBL3
Vì UAV trong PX4 cung cấp trực tiếp tọa độ $(x, y)$ và vận tốc ngang $\mathbf{v} = (v_x, v_y)$, hệ thống PBL3 tính nghiệm hình học chính xác thời gian cắt biên hình tròn bán kính $R_g$ ([`src/proxy/residence_time.h`](../src/proxy/residence_time.h)), tránh sai số do nhiễu đạo hàm RSSI. Đặt $\Delta x = x - x_g$, $\Delta y = y - y_g$, giải phương trình $(\Delta x + v_x t)^2 + (\Delta y + v_y t)^2 = R_g^2$:

$$a = v_x^2 + v_y^2 > 0, \qquad b = 2(\Delta x\,v_x + \Delta y\,v_y), \qquad c = (d_{\text{2D}} - R_g)(d_{\text{2D}} + R_g) \le 0 \tag{9}$$

$$\text{RT}(g) = \begin{cases}
\dfrac{-2c}{b + \sqrt{b^2 - 4ac}}, & \text{nếu } b > 0 \\[8pt]
\dfrac{-b + \sqrt{b^2 - 4ac}}{2a}, & \text{nếu } b \le 0
\end{cases} \tag{10}$$

Tải của Gateway $g$ (thay cho $\overline{\text{RBUR}}$ ở lớp vật lý 5G) được định nghĩa bằng tỷ lệ chiếm dụng hàng đợi lệnh ([`src/central/saw_handover.h`](../src/central/saw_handover.h), [`src/central/topsis_handover.h`](../src/central/topsis_handover.h)):

$$\rho_{\text{load}}(g) = \frac{q_{\text{cmd}}(g)}{C_{\text{cmd}}(g)} \in [0, 1] \tag{11}$$

với $q_{\text{cmd}}(g)$ là số lệnh đang nằm trong hàng đợi và $C_{\text{cmd}}(g) = 512$ là dung lượng hàng đợi tối đa của Gateway $g$.

---

## 4. Các Thuật toán Lựa chọn Gateway (RSSI, SAW, TOPSIS)

### 4.1. Chuẩn hóa ma trận 3 tiêu chí lợi ích về $[0, 1]$
- **Cài đặt:** `Saw::score` ([`src/central/saw_handover.h`](../src/central/saw_handover.h)) và `Topsis::extractCriteria` ([`src/central/topsis_handover.h`](../src/central/topsis_handover.h))
- Với mỗi Gateway $g$ hợp lệ (`Valid`, `inRange == true`, tải còn tươi), trích xuất 3 tiêu chí lợi ích $\mathbf{x}_g = (x_{g,1},\; x_{g,2},\; x_{g,3})$:

$$x_{g,1} = \operatorname{clamp}\!\left(\frac{\text{RSSI}_g + 90.0}{50.0},\; 0,\; 1\right), \qquad x_{g,2} = \operatorname{clamp}\!\left(\frac{\text{RT}(g)}{10.0},\; 0,\; 1\right), \qquad x_{g,3} = 1 - \rho_{\text{load}}(g) \tag{12}$$

### 4.2. Thuật toán 1 — RSSI (Baseline, chuẩn sự kiện A3)
- **Nguồn gốc:** Cơ chế chuyển giao sự kiện A3 chuẩn 3GPP TS 38.331 [3], cũng là baseline trong [8].
- **Cài đặt:** `Saw::Selector` (`useRssi = true`) và `HandoverManager::evaluate` ([`src/central/saw_handover.h`](../src/central/saw_handover.h), [`src/central/handover_manager.h`](../src/central/handover_manager.h))

$$U_{\text{RSSI}}(g) = \text{RSSI}_g, \qquad g^* = \arg\max_{g \in \mathcal{C}} U_{\text{RSSI}}(g) \tag{13}$$

### 4.3. Thuật toán 2 — SAW (Simple Additive Weighting)
- **Nguồn gốc:** F. Ciardiello và A. Genovese (2023), mục 3.1 [6].
- **Cài đặt:** [`src/central/saw_handover.h`](../src/central/saw_handover.h) với trọng số đều $w_1 = w_2 = w_3 = \frac{1}{3}$:

$$U_{\text{SAW}}(g) = \sum_{j=1}^{3} w_j\, x_{g,j} = \frac{x_{g,1} + x_{g,2} + x_{g,3}}{3} \tag{14}$$

### 4.4. Thuật toán 3 — TOPSIS (Technique for Order of Preference by Similarity to Ideal Solution)
- **Nguồn gốc:** F. Ciardiello và A. Genovese (2023), mục 3.2 [6].
- **Cài đặt:** `Topsis::rank` ([`src/central/topsis_handover.h`](../src/central/topsis_handover.h)) trên tập $m = |\mathcal{C}|$ Gateway ứng viên khả dụng:

1. **Chuẩn hóa vector và nhân trọng số** ($\sum_{j=1}^{3} w_j = 1$, mặc định $w_j = 1/3$):
   $$r_{i,j} = \frac{x_{i,j}}{\sqrt{\sum_{k=1}^{m} x_{k,j}^2}}, \qquad v_{i,j} = w_j\, r_{i,j} \tag{15}$$
2. **Xác định nghiệm lý tưởng dương (PIS) và lý tưởng âm (NIS):**
   $$v_j^{+} = \max_{i=1,\dots,m} v_{i,j}, \qquad v_j^{-} = \min_{i=1,\dots,m} v_{i,j} \tag{16}$$
3. **Khoảng cách phân tách** (hỗ trợ cả 3 chuẩn khoảng cách theo [6]; mặc định trong cấu hình là **Euclidean**):
   $$S_i^{+} = \sqrt{\sum_{j=1}^{3}(v_j^{+} - v_{i,j})^2}, \qquad S_i^{-} = \sqrt{\sum_{j=1}^{3}(v_{i,j} - v_j^{-})^2} \tag{17}$$
   *(Hỗ trợ mở rộng: Manhattan $S_i^{\pm} = \sum_j |v_{i,j} - v_j^{\pm}|$ và Tchebychev $S_i^{\pm} = \max_j |v_{i,j} - v_j^{\pm}|$.)*
4. **Hệ số gần kề tương đối (Closeness Coefficient):**
   $$U_{\text{TOPSIS}}(i) = \frac{S_i^{-}}{S_i^{-} + S_i^{+}} \in [0, 1] \tag{18}$$

---

## 5. Bộ lọc Chống Dao động Hợp nhất (Hysteresis, TTT, Minimum Hold & Failover)

- **Nguồn gốc:** Sự kiện A3 với Hysteresis và Time-To-Trigger theo chuẩn 3GPP TS 38.331 [3] và phân tích đánh đổi ping-pong / RLF trong [8].
- **Cài đặt:** `Hysteresis::Gate::evaluate` ([`src/central/hysteresis_filter.h`](../src/central/hysteresis_filter.h)) — dùng chung cho cả RSSI, SAW và TOPSIS.

Khi liên kết hiện tại $g_{\text{curr}}$ còn khả dụng (`servingAvailable == true`), ứng viên $g^*$ chỉ được kích hoạt handover khi thỏa đồng thời:

$$\begin{cases}
t_{\text{now}} - t_{\text{switched}} \ge T_{\text{hold}} & \text{(Minimum Hold)} \\
U(g^*) > U(g_{\text{curr}}) \;\land\; U(g^*) - U(g_{\text{curr}}) \ge H_{\text{score}} & \text{(Score Hysteresis)} \\
\text{RSSI}_{g^*} - \text{RSSI}_{g_{\text{curr}}} \ge H_{\text{dB}} \quad (\text{nếu } H_{\text{dB}} > 0) & \text{(RSSI Hysteresis)} \\
t_{\text{stamp}} - t_{\text{since}}(g^*) \ge \text{TTT} & \text{(Time-To-Trigger)}
\end{cases} \tag{19}$$

- **Immediate Failover:** Khi `!servingAvailable` ($d_{\text{2D}}(g_{\text{curr}}) > R_{g_{\text{curr}}}$ hoặc Gateway chết), bỏ qua mọi ngưỡng ở (19) để chuyển ngay sang Gateway khả dụng tốt nhất.

### 5.1. Mở rộng: Time-To-Trigger Thích ứng theo Thời gian Lưu trú (`RT-Adaptive TTT`)
- **Cơ sở khoa học:** Kế thừa nguyên lý tự điều chỉnh $\text{TTT}$ theo động học UAV của SOHT trong [8] (Eq. 8), giải quyết trực tiếp đánh đổi giữa chống ping-pong ở tốc độ chậm (S1) và tránh RLF ở tốc độ cao (S2).
- **Cài đặt (đề xuất PBL3):** `Hysteresis::AdaptiveTttConfig` ([`src/central/hysteresis_filter.h`](../src/central/hysteresis_filter.h)), [`config/central.json`](../config/central.json) (`handover.adaptive_ttt`):

$$\text{TTT}_{\text{eff}} = \operatorname{clamp}\!\left(\text{TTT}_{\text{base}} \cdot \frac{\text{RT}(g_{\text{curr}})}{\text{RT}_{\text{ref}}},\;\; \text{TTT}_{\min},\;\; \text{TTT}_{\max}\right) \tag{19b}$$

*(Tham số mặc định: $\text{TTT}_{\text{base}} = 400\text{ ms}$, $\text{RT}_{\text{ref}} = 6.0\text{ s}$, $\text{TTT}_{\min} = 100\text{ ms}$, $\text{TTT}_{\max} = 640\text{ ms}$. Khi UAV bay chậm / còn sâu trong vùng phủ, $\text{RT}(g_{\text{curr}})$ lớn kéo $\text{TTT}_{\text{eff}} \to 640\text{ ms}$ để khử ping-pong; khi UAV bay nhanh hoặc sắp chạm biên, $\text{RT}(g_{\text{curr}})$ nhỏ tự co $\text{TTT}_{\text{eff}} \to 100\text{ ms}$ để chuyển tuyến kịp trước khi xảy ra RLF.)*

---

## 6. Thuật toán Skip Handover (`PBL3-Skip`)

### 6.1. Công thức gốc từ các bài báo khoa học
1. **Topology-Aware & Velocity-Aware Handover Skipping — R. Arshad *et al.* (2016, 2017) [7], [9] & E. Demarchou *et al.* (2018) [10]:**
   Mỗi lần handover gây chi phí gián đoạn báo hiệu $d_{\text{HO}}$; với tần suất handover $H$ (tỷ lệ với vận tốc $v$), thông lượng hữu ích giảm theo:
   $$D_{\text{HO}} = \min\!\big(H \cdot d_{\text{HO}},\; 1\big), \qquad R_{\text{eff}} = R_0\,(1 - D_{\text{HO}}) \tag{20}$$
   Do đó khi dây cung đi qua một cell trung gian quá ngắn (thời gian lưu trú $T_{\text{dwell}} = L / v$ nhỏ), bỏ qua cell trung gian giúp giảm mạnh $H$ và nâng cao $R_{\text{eff}}$.
2. **Ngưỡng bỏ qua thích ứng theo tải và thời gian lưu trú — Addali *et al.* [4], [5] & kiến trúc MEC Skip Handover (ECE Capstone 2021):**
   $$TH_{\text{skip}} = a\left(\frac{\text{STN}}{\text{RT}}\right) + b\left(\overline{\text{RBUR}_i^t}\right) \tag{21}$$
3. **Chấm điểm hướng tới phía trước theo quỹ đạo UAV (CASH) — A. Saboor *et al.* (2025) [8]:**
   Kết hợp điều kiện chống handover sớm A3T (Eq. 10 trong [8]) và điểm hình học ưu tiên trạm nằm xa hơn phía trước dọc trục bay (Eq. 11 trong [8]):
   $$R_{bc}(t) > R_{bs}(t) + \Delta \;\land\; R_{bs}(t) \le \tau_{\min} + \delta, \qquad \text{score}_i = \frac{x_i - x_{\text{UAV}}}{1 + |y_i - y_{\text{AC}}|} \tag{22}$$

### 6.2. Biến đổi & Cài đặt thuật toán `PBL3-Skip` trong mã nguồn
- **Cài đặt:** `Hysteresis::SkipConfig` & `Hysteresis::Gate::evaluate` ([`src/central/hysteresis_filter.h`](../src/central/hysteresis_filter.h)), [`src/central/central.cpp`](../src/central/central.cpp), [`config/central.json`](../config/central.json), [`dashboard/node-red/handover_runner.js`](../dashboard/node-red/handover_runner.js).
- Gọi $g^*$ là ứng viên đứng đầu theo thuật toán nền (RSSI / SAW / TOPSIS). Thay vì dùng ngưỡng $TH_{\text{skip}}$ không tường minh và dễ chia cho 0 khi $\text{RT}(g_{\text{curr}}) \to 0$, `PBL3-Skip` định nghĩa **thời gian lưu trú hiệu dụng có phạt tải** của ứng viên $g^*$:

$$\text{RT}_{\text{eff}}(g^*) = \text{RT}(g^*) \cdot \max\!\big(0,\; 1 - \beta\,\rho_{\text{load}}(g^*)\big) \tag{23}$$

Tìm tập ứng viên thay thế an toàn $\mathcal{A} = \{g \in \mathcal{C} \setminus \{g_{\text{curr}}, g^*\} : \text{RT}(g) \ge T_{\text{min\_alt}} \;\land\; \rho_{\text{load}}(g) \le L_{\max}\}$ và $g_{\text{alt}} = \arg\max_{g \in \mathcal{A}} U(g)$.

Ứng viên $g^*$ bị xác định là **lưu trú ngắn / không đáng chuyển** (`shortDwell == true`) khi:

$$\text{shortDwell}(g^*) \iff \Big(\text{RT}_{\text{eff}}(g^*) < T_{\text{skip}}\Big) \;\lor\; \Big(g_{\text{alt}} \text{ tồn tại} \;\land\; \text{RT}_{\text{eff}}(g^*) < \alpha \cdot \text{RT}(g_{\text{alt}})\Big) \tag{24}$$

Khi $\text{shortDwell}(g^*) = \text{true}$, quy tắc quyết định gồm 3 nhánh đảm bảo **không bao giờ gây RLF không cần thiết**:
1. **Nhảy cóc sang đích dài hạn (`skip_to_alt`):** Nếu tồn tại $g_{\text{alt}} \in \mathcal{A}$ (áp dụng cho cả chuyển chủ động lẫn failover khi $g_{\text{curr}}$ vừa rời vùng phủ) $\Rightarrow$ loại $g^*$ khỏi tập ứng viên để hệ thống chuyển thẳng $g_{\text{curr}} \to g_{\text{alt}}$ (ví dụ `A → B`, bỏ qua `C` trong K3).
2. **Giữ trạm hiện tại (`hold_and_skip`):** Nếu chưa có $g_{\text{alt}}$, nhưng liên kết hiện tại còn khả dụng và $\text{RT}(g_{\text{curr}}) \ge T_{\text{safe\_stay}}$ $\Rightarrow$ giữ nguyên $g_{\text{curr}}$ và hủy bộ đếm ứng viên $g^*$.
3. **An toàn dự phòng (Safety Fallback):** Nếu không thỏa cả (1) và (2) (ví dụ $g_{\text{curr}}$ đã ra khỏi vùng phủ và $g^*$ là trạm duy nhất khả dụng) $\Rightarrow$ **không skip**, cho phép chuyển sang $g^*$ ngay để duy trì kết nối.

| Tham số trong `config/central.json` | Ký hiệu | Giá trị mặc định | Ý nghĩa |
|---|---|---:|---|
| `skip_handover.enabled` | — | `false` (bật/tắt qua UI & K3) | Công tắc bật/tắt `PBL3-Skip` |
| `skip_handover.min_residence_s` | $T_{\text{skip}}$ | `6.0 s` | Ngưỡng thời gian lưu trú hiệu dụng tối thiểu (đồng nhất $T_{\min,\text{alt}} = RT_{\text{ref}} = 6.0\text{ s}$) |
| `skip_handover.alt_rt_ratio` | $\alpha$ | `0.6` | Tỷ số $\text{RT}_{\text{eff}}(g^*) / \text{RT}(g_{\text{alt}})$ để nhảy cóc trực tiếp khi $g_{\text{alt}}$ đã vào vùng phủ |
| `skip_handover.min_alt_residence_s` | $T_{\text{min\_alt}}$ | `6.0 s` | Thời gian lưu trú tối thiểu của trạm đích nhảy cóc $g_{\text{alt}}$ |
| `skip_handover.safe_stay_s` | $T_{\text{safe\_stay}}$ | `0.8 s` | Ngưỡng an toàn để giữ $g_{\text{curr}}$ khi chưa vào vùng phủ $g_{\text{alt}}$ |
| `skip_handover.load_weight` | $\beta$ | `0.5` | Trọng số phạt tải hàng đợi (ánh xạ từ $\overline{\text{RBUR}}$ trong [4], [5]) |
| `skip_handover.max_alt_load` | $L_{\max}$ | `0.85` | Không nhảy cóc sang $g_{\text{alt}}$ nếu tải vượt 85% |

---

## 7. Chỉ số Đánh giá Hiệu năng (KPIs) và Phạm vi Bảo mật

### 7.1. Các công thức chỉ số đánh giá (K1–K4, 200 seed)
- **Cài đặt:** [`dashboard/node-red/sim_engine.js`](../dashboard/node-red/sim_engine.js), [`dashboard/node-red/handover_runner.js`](../dashboard/node-red/handover_runner.js), [`scripts/fly_mission.py`](../scripts/fly_mission.py)
- *(Ghi chú tiền xử lý quỹ đạo K1, K3: hình học 3D thu từ chuyến bay PX4 SITL thực trong `recordings/*.csv` được chuẩn hóa vận tốc theo độ dài cung (*arc-length speed-normalized resampling*) ở chu kỳ $\Delta t = 100\text{ ms}$ để đánh giá công bằng ở $v \in \{2, 5, 10\}\text{ m/s}$; các gói telemetry mô phỏng tại $50\text{ Hz}$, $72\text{ B/gói}$, trễ xác nhận chuyển giao $t_{\text{ack}} \sim \mathcal{U}(25, 45)\text{ ms}$ và gián đoạn chuyển tuyến $45 + t_{\text{ack}}\text{ ms}$.)*

$$\text{PLR (\%)} = \frac{N_{\text{in}} - N_{\text{unique}}}{N_{\text{in}}} \times 100\%, \qquad \text{RLF (\%)} = \frac{1}{N_{\text{seed}}}\sum_{s=1}^{N_{\text{seed}}} \mathbb{I}\!\left(\exists\, t:\; \neg\,\text{inRange}(g_{\text{curr}}^{(s)}(t))\right) \times 100\% \tag{25}$$

$$\text{Ping-Pong} = \sum_{k=2}^{N_{\text{HO}}} \mathbb{I}\!\left(g_{\text{to}}^{(k)} = g_{\text{from}}^{(k-1)} \;\land\; g_{\text{from}}^{(k)} = g_{\text{to}}^{(k-1)} \;\land\; t_{\text{ack}}^{(k)} - t_{\text{ack}}^{(k-1)} \le T_{\text{crit}}\right) \tag{26}$$

*(Với $T_{\text{crit}} = 2000\text{ ms}$, $N_{\text{seed}} = 200$; **Outage (%)** là tỷ lệ mẫu mất kết nối/chuyển tuyến trên toàn chuyến; kiểm định ý nghĩa thống kê dùng **McNemar's test** cho biến nhị phân RLF và **Wilcoxon signed-rank test** cho các chỉ số Ping-Pong, số Handover, độ trễ HO và % thời gian ở trạm quá tải.)*

### 7.2. Ghi chú về cơ chế an toàn và bảo mật
- Trong phạm vi mô phỏng PBL3, hệ thống áp dụng các cơ chế kiểm soát cơ bản: khóa điều khiển đơn (`Single-Controller Policy` trong [`control_policy.h`](../src/central/control_policy.h)), danh sách Gateway hợp lệ + kiểm tra `centralEpoch` khi xác nhận `HandoverAck` ([`central.cpp`](../src/central/central.cpp)), và bảo toàn 13 byte chữ ký MAVLink v2 khi chuyển tiếp ([`mavlink_codec.h`](../src/common/mavlink_codec.h)).
- Các kiến trúc bảo mật mật mã đầy đủ cho bàn giao quyền điều khiển UAV ngoài thực tế (tách *Security Module* / *Handover Authority* trên SIL [11] hoặc xác thực nhóm nhẹ dùng phép chiếu không gian con + nonce chống Replay/MitM/Impersonation [12]) được tham chiếu làm hướng mở rộng cho triển khai thực địa.

---

## Tài liệu Tham khảo (References — IEEE Style)

- **[1]** T. S. Rappaport, *Wireless Communications: Principles and Practice*, 2nd ed. Upper Saddle River, NJ, USA: Prentice Hall, 2002. *(Nền tảng mô hình suy hao Log-Distance Path Loss và Log-Normal Shadowing.)*
- **[2]** R. Viana *et al.*, "Increasing reliability on UAV fading scenarios," *IEEE Access*, 2021. *(Bối cảnh truyền thông UAV dưới fading & khoảng cách Euclid 3D giữa trạm mặt đất và UAV.)*
- **[3]** 3GPP, *"NR; Radio Resource Control (RRC) protocol specification,"* 3GPP TS 38.331, Release 16/17. [Online]. Available: https://www.3gpp.org/specifications-technologies/specifications-by-series *(Chuẩn hóa sự kiện A3, Hysteresis, Time-To-Trigger và bộ lọc đo lường Layer-3.)*
- **[4]** K. M. Addali, S. Y. Bani Melhem, Y. Khamayseh, Z. Zhang, and M. Kadoch, "Dynamic mobility load balancing for 5G small-cell networks based on utility functions," *IEEE Access*, vol. 7, pp. 126998–127011, 2019. DOI: [10.1109/ACCESS.2019.2939936](https://doi.org/10.1109/ACCESS.2019.2939936)
- **[5]** K. M. Addali, Z. Chang, J.-Z. Lu, R.-K. Liu, and M. Kadoch, "Mobility load balancing with handover minimization for 5G small cell networks," in *Proc. IEEE Int. Wireless Commun. Mobile Comput. (IWCMC)*, 2020. DOI: [10.1109/IWCMC48107.2020.9148221](https://doi.org/10.1109/IWCMC48107.2020.9148221)
- **[6]** F. Ciardiello and A. Genovese, "A comparison between TOPSIS and SAW methods," *Annals of Operations Research*, vol. 325, pp. 967–994, 2023. DOI: [10.1007/s10479-023-05339-w](https://doi.org/10.1007/s10479-023-05339-w)
- **[7]** R. Arshad, H. ElSawy, S. Sorour, T. Y. Al-Naffouri, and M.-S. Alouini, "Handover management in 5G and beyond: A topology aware skipping approach," *IEEE Access*, vol. 4, pp. 9073–9081, 2016. DOI: [10.1109/ACCESS.2016.2642538](https://doi.org/10.1109/ACCESS.2016.2642538)
- **[8]** A. Saboor, Z. Cui, A. Colpaert, E. Vinogradov, and S. Pollin, "CASH: Context-aware smart handover for reliable UAV connectivity on aerial corridors," *arXiv preprint arXiv:2508.03862v1*, Aug. 2025. [Online]. Available: https://arxiv.org/abs/2508.03862
- **[9]** R. Arshad, H. ElSawy, S. Sorour, T. Y. Al-Naffouri, and M.-S. Alouini, "Velocity-aware handover management in two-tier cellular networks," *IEEE Trans. Wireless Commun.*, vol. 16, no. 3, pp. 1851–1867, Mar. 2017. DOI: [10.1109/TWC.2017.2655517](https://doi.org/10.1109/TWC.2017.2655517)
- **[10]** E. Demarchou, C. Psomas, and I. Krikidis, "Mobility management in ultra-dense networks: Handover skipping techniques," *IEEE Access*, vol. 6, pp. 11921–11930, 2018. DOI: [10.1109/ACCESS.2018.2810318](https://doi.org/10.1109/ACCESS.2018.2810318)
- **[11]** Ê. Vasconcelos Filho, F. Gomes, S. Monteiro, R. Severino, S. Penna, A. Koubaa, and E. Tovar, "A drone secure handover architecture validated in a software in the loop environment," *J. Phys.: Conf. Ser.*, vol. 2526, no. 1, art. 012083, 2023. DOI: [10.1088/1742-6596/2526/1/012083](https://doi.org/10.1088/1742-6596/2526/1/012083)
- **[12]** O. Gerenli, G. Karabulut-Kurt, and E. Ozdemir, "Lightweight group handover for uncrewed aerial vehicles (UAVs)," in *Proc. IEEE 22nd Int. Conf. Mobile Ad-Hoc and Smart Systems (MASS)*, 2025. DOI: [10.1109/MASS66014.2025.00100](https://doi.org/10.1109/MASS66014.2025.00100)
- *(Tham khảo mở rộng trong thư mục dự án)* Neetu R.R *et al.*, "Analysis of handover rate and coverage performance of mobile users in UAV networks," *IEEE VTC2024-Spring*, 2024, DOI: [10.1109/VTC2024-SPRING62846.2024.10683128](https://doi.org/10.1109/VTC2024-SPRING62846.2024.10683128); X. Du, S. Zhang, and F. C.-M. Lau, "Handover-aware trajectory optimization for cellular-connected UAV," *IEEE Wireless Commun. Lett.*, vol. 14, no. 7, pp. 1849–1853, Jul. 2025, DOI: [10.1109/LWC.2025.3546724](https://doi.org/10.1109/LWC.2025.3546724); K. Ozaki and S. Fujio, "Study on improvement of handover in relay communication systems using UAV," *IEEE ICOIN*, 2025, DOI: [10.1109/ICOIN63865.2025.10992834](https://doi.org/10.1109/ICOIN63865.2025.10992834).
