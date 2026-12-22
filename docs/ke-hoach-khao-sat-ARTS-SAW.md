# KẾ HOẠCH KHẢO SÁT VÀ PHÁT TRIỂN THUẬT TOÁN ARTS-SAW

**Adaptive Residence-Time & Skip-enabled Simple Additive Weighting**  
**Dự án PBL3 — MAVLink Gateway cho UAV trong môi trường đô thị 3D**

> Đây là kế hoạch nghiên cứu, không phải báo cáo kết quả thực nghiệm đã xác minh. Các thông số dự kiến cần được đối chiếu với cấu hình đã khảo sát. Không yêu cầu chỉnh sửa codebase để lập tài liệu này.

## I. Lộ trình nghiên cứu tổng thể

Phát triển từng thành phần, đánh giá bằng đối chứng trước khi kết hợp thành thuật toán hoàn chỉnh. Sau phần 1, chỉ tập trung vào thuật toán nền đã chọn trong phần 2–4; giả định đó là SAW.

| Phần | Nội dung | Đầu ra |
|---|---|---|
| 1 | So sánh RSSI, SAW và TOPSIS | Chọn thuật toán nền |
| 2 | Fixed Hysteresis và Fixed TTT (chỉ SAW) | Heatmap, bộ tham số baseline |
| 3 | Adaptive TTT | Cơ chế điều chỉnh TTT |
| 4 | Residence Time và Load-Aware Skip Handover | Mô hình RT và chính sách Skip an toàn |
| 5 | ARTS-SAW hoàn chỉnh | Ablation Study, so sánh tổng thể, kiểm chứng PX4 SITL |

```mermaid
flowchart TD
  A["1. RSSI vs SAW vs TOPSIS"] --> B["2. Heatmap H–TTT của thuật toán đã chọn"]
  B --> C["3. Fixed TTT vs Adaptive TTT"]
  B --> D["4. Residence Time + Load-Aware Skip"]
  C --> E["5. ARTS-SAW + Ablation + SITL"]
  D --> E
```

Adaptive Hysteresis không phải thành phần bắt buộc; chỉ khảo sát bổ sung nếu H cố định bộc lộ hạn chế mà Adaptive TTT chưa giải quyết được.

## II. Thiết lập môi trường khảo sát chung

### 2.1. Thông số môi trường mô phỏng

| Thông số | Giá trị dự kiến/kế thừa |
|---|---|
| Môi trường | PX4 SITL + Gazebo |
| Map | `map_PBL3.sdf` |
| Gateway | 3 (A, B, C) |
| Tòa nhà | 12 |
| Bán kính vùng phủ | 40 m |
| Độ cao UAV | 10 m |
| Tốc độ UAV | 2, 5, 10 m/s |
| Chu kỳ cập nhật metric | 100 ms (10 Hz) |
| RSSI tham chiếu | −40 dBm tại 1 m |
| Path Loss Exponent | 2 |
| Shadowing STD | 3 dB |
| Correlation Distance | 5 m |
| Measurement Noise | 1,5 dB |
| NLoS Attenuation | 15 dB |
| RSSI Rounding | 1 dB |
| L3 Filter Coefficient | 0,5 |
| Tải Gateway mặc định | 0% |
| Seed Monte Carlo | 200 mỗi cấu hình |

Đối chiếu tọa độ, vùng phủ 2D/3D, mô hình LoS/NLoS, timeout và các thông số với cấu hình thực tế. Các tọa độ minh họa bên dưới không thay thế quỹ đạo CSV đã ghi từ SITL. Cần xác nhận không va chạm và có vùng chuyển giao khả dụng.

### 2.2. Các kịch bản khảo sát

#### K1 — Handover thông thường

- Quỹ đạo đề xuất: (5, 0, 10) → (55, 0, 10), từ A sang B.
- Tốc độ: 2, 5, 10 m/s.
- Gateway ban đầu: A; đích: B; tải các Gateway 0%.
- Mục tiêu: đo độ trễ, RLF, tính liên tục của telemetry.

#### K2 — Ping-pong tại biên vùng phủ

- Quỹ đạo: di chuyển chậm, dao động nhỏ quanh vùng giao A/B.
- Tốc độ: 2 m/s; thời gian quan sát đề xuất 60–120 s; tải 0%.
- Nên bổ sung đoạn giữ vị trí hoặc bay song song biên để phân biệt ảnh hưởng nhiễu với nhu cầu chuyển vùng thật.
- Mục tiêu: đo ping-pong và độ ổn định. Không mặc định mọi A → B → A đều là ping-pong.

#### K3 — Chuyển giao qua Gateway có thời gian lưu trú ngắn

- Quỹ đạo minh họa: (5, −15, 10) → (55, −15, 10), qua vùng giao A–C–B.
- Tốc độ: 2, 5, 10 m/s; C là Gateway trung gian; tải mặc định 0%.
- Mục tiêu: kiểm tra Residence Time và Skip.
- Kiểm tra trace thực tế có thời gian hiện diện ở C đủ ngắn tại tốc độ cao và có trường hợp C hữu ích tại tốc độ thấp; nếu không, điều chỉnh quỹ đạo mô phỏng trước khi đo.

#### K4 — Gateway quá tải

- Tái sử dụng quỹ đạo K3.
- Tốc độ: 5, 10 m/s.
- Load A, B = 0%; Load C thay đổi 0–95%, trường hợp trọng tâm 85%.
- Mục tiêu: đánh giá khả năng tránh Gateway quá tải.

#### K5 — Kiểm tra an toàn Skip Handover

- Tái sử dụng quỹ đạo K3; tốc độ 5, 10 m/s.
- Trong một khoảng thời gian xác định, chỉ C khả dụng do A/B mất kết nối hoặc ngoài vùng phủ. Đảm bảo C thực sự có thể duy trì liên kết.
- Mục tiêu: kiểm tra Safety Guard không bỏ qua C khi không còn phương án thay thế.
- Kịch bản bổ sung, không nhất thiết tạo map mới.

### 2.3. Tổng hợp kịch bản

| Kịch bản | 2 m/s | 5 m/s | 10 m/s | Vấn đề |
|---|:---:|:---:|:---:|---|
| K1 | ✓ | ✓ | ✓ | Handover thông thường |
| K2 | ✓ | — | — | Ping-pong |
| K3 | ✓ | ✓ | ✓ | RT và Skip |
| K4 | — | ✓ | ✓ | Quá tải |
| K5 | — | ✓ | ✓ | Unsafe Skip |

### 2.4. Quy trình đo chung

1. Bay trên PX4 SITL + Gazebo để ghi trace vị trí, vận tốc, thời gian và các dữ liệu cần thiết.
2. Phát lại trace trong mô hình offline với các seed điều kiện kênh truyền.
3. Các thuật toán trong cùng một cặp so sánh dùng cùng trace, seed và điều kiện ngoại sinh. Tạo chuỗi nhiễu chung trước khi chạy các chính sách để tránh thay đổi chuỗi ngẫu nhiên do thứ tự gọi.
4. Ghi kết quả từng lượt, tổng hợp trung bình, trung vị, P95 và khoảng tin cậy phù hợp. Dùng tập seed đánh giá riêng với tập tuning.
5. Chạy SITL tích hợp ở phần 5 để xác minh hành vi hệ thống. 200 seed offline không phải 200 chuyến bay PX4 độc lập.

---

# PHẦN 1. KHẢO SÁT RSSI, SAW VÀ TOPSIS

## 1.1. Mục tiêu

Chọn thuật toán nền phù hợp nhất cho mạng UAV đa Gateway. So sánh phương pháp cơ bản, chưa bổ sung Hysteresis, TTT hoặc Skip.

## 1.2. Phương pháp đối chứng

| Thành phần | RSSI | SAW | TOPSIS |
|---|:---:|:---:|:---:|
| RSSI | ✓ | ✓ | ✓ |
| Load | — | ✓ | ✓ |
| RT trong điểm | — | — | — |
| Hysteresis | — | — | — |
| TTT | — | — | — |
| Adaptive | — | — | — |
| Skip | — | — | — |

SAW và TOPSIS dùng cùng tiêu chí, trọng số và dữ liệu đầu vào. Nếu loại RT khỏi baseline để đánh giá riêng ở phần 4, cần khảo sát lại kết quả tương ứng; không tái sử dụng trực tiếp kết quả cũ nếu bộ tiêu chí khác nhau. Trong K1/K2 tải bằng nhau, cần nhận thức rằng SAW chỉ có RSSI và Load có thể cho cùng thứ hạng như RSSI; K4 giúp kiểm tra lợi ích đa tiêu chí.

## 1.3. Công thức

### RSSI

$$
G^*=\arg\max_{i\in\mathcal G} RSSI_i
$$

### SAW

Chuẩn hóa tiêu chí về cùng thang điểm, với tiêu chí lợi ích có giá trị lớn hơn tốt hơn:

$$
r_{ij}\in[0,1]
$$

$$
Q_i=\sum_{j=1}^{m}w_jr_{ij},\qquad \sum_{j=1}^{m}w_j=1
$$

$$
G^*=\arg\max_{i\in\mathcal G} Q_i
$$

Ví dụ chuẩn hóa RSSI bằng biên vật lý cố định:

$$
r_{\mathrm{RSSI},i}=\operatorname{clip}\left(\frac{RSSI_i-RSSI_{\min}}{RSSI_{\max}-RSSI_{\min}},0,1\right),\qquad r_{\mathrm{Load},i}=1-L_i
$$

Biên RSSI và trọng số phải được công bố và giữ nhất quán; nếu chưa có thiết lập, có thể thử trọng số RSSI và Load bằng nhau (1/2 mỗi tiêu chí).

### TOPSIS

$$
v_{ij}=w_jr_{ij}
$$

Xác định nghiệm lý tưởng dương và âm (với tiêu chí đã quy đổi thành lợi ích):

$$
A^+=\{v_1^+,\ldots,v_m^+\},\qquad A^-=\{v_1^-,\ldots,v_m^-\}
$$

$$
v_j^+=\max_i v_{ij},\qquad v_j^-=\min_i v_{ij}
$$

$$
D_i^+=\sqrt{\sum_{j=1}^{m}(v_{ij}-v_j^+)^2},\qquad
D_i^-=\sqrt{\sum_{j=1}^{m}(v_{ij}-v_j^-)^2}
$$

$$
C_i=\frac{D_i^-}{D_i^++D_i^-},\qquad G^*=\arg\max_{i\in\mathcal G} C_i
$$

Xử lý trường hợp mẫu số bằng 0 và chỉ có một Gateway khả dụng. Ghi rõ cách chuẩn hóa, chuẩn khoảng cách và lựa chọn nghiệm lý tưởng thực tế để so sánh công bằng.

## 1.4. Kịch bản và số lượt đo

| Kịch bản | Tốc độ | Thuật toán | Seed |
|---|---|---|---:|
| K1 | 2 m/s | RSSI, SAW, TOPSIS | 200 |
| K1 | 5 m/s | RSSI, SAW, TOPSIS | 200 |
| K1 | 10 m/s | RSSI, SAW, TOPSIS | 200 |
| K2 | 2 m/s | RSSI, SAW, TOPSIS | 200 |
| K3 | 5 m/s | RSSI, SAW, TOPSIS | 200 |
| K4 | 5 m/s, C tải 85% | RSSI, SAW, TOPSIS | 200 |

$$
N_1=6\times3\times200=3600
$$

## 1.5. Thông số so sánh

| Chỉ số | Đơn vị | Mong muốn |
|---|---|---|
| Number of Handover (HO) | lần | Giảm HO thừa |
| Ping-pong (PP) | lần/phút | Thấp |
| RLF Rate | % lượt | Thấp |
| Packet Loss | % | Thấp |
| Throughput | gói/s | Cao |
| Overload Exposure | % thời gian | Thấp |
| Computation Time | µs | Thấp |

## 1.6. Biểu đồ đề xuất

| Hình | Loại | Kịch bản | Trục X | Trục Y / nhóm |
|---|---|---|---|---|
| 1.1 | Line chart | K1 | Thời gian (s) | Throughput (gói/s), 3 đường RSSI/SAW/TOPSIS |
| 1.2 | Grouped bar | K2 | Thuật toán | PP/phút, kèm CI |
| 1.3 | Line chart | K1 | Vận tốc 2, 5, 10 m/s | RLF (%), 3 đường |
| 1.4 | Time series | K3, K4 | Thời gian (s) | Điểm A/B/C và mốc HO, mỗi thuật toán một panel |

Thông lượng/loss cần có nguồn dữ liệu gói hoặc mô hình truyền gói kiểm chứng; nếu chưa có, dùng tỷ lệ thời gian kết nối như một chỉ số riêng, không gọi là throughput.

## 1.7. Bảng kết quả mẫu

Lập riêng cho từng kịch bản/tốc độ.

| Thuật toán | HO | PP/min | RLF (%) | Loss (%) | Overload (%) |
|---|---:|---:|---:|---:|---:|
| RSSI | — | — | — | — | — |
| SAW | — | — | — | — | — |
| TOPSIS | — | — | — | — | — |

## 1.8. Tiêu chí kết luận

Ưu tiên duy trì kết nối, sau đó ổn định quyết định và độ phức tạp tính toán. Dự kiến chọn SAW theo kết quả đã báo cáo, nhưng không khẳng định SAW luôn vượt trội sau tuning chỉ dựa trên phần này. Nếu chọn khác SAW, điều chỉnh phần 2–4 theo thuật toán được chọn.

---

# PHẦN 2. KHẢO SÁT FIXED HYSTERESIS VÀ FIXED TTT

## 2.1. Mục tiêu

Tìm bộ tham số cố định phù hợp nhất cho SAW đã được chọn. **Chỉ vẽ Heatmap của SAW, không khảo sát lại hai thuật toán còn lại trong phần này.** Baseline mạnh và hợp lý là điều kiện để kết luận Adaptive TTT có lợi ích thật sự.

## 2.2. Nguyên lý

$$
\Delta Q(t)=Q_{\mathrm{target}}(t)-Q_{\mathrm{current}}(t)
$$

$$
\Delta Q(t)>H
$$

Điều kiện cần được duy trì liên tục trong thời gian TTT (với cùng Gateway ứng viên). H đo độ chênh lệch điểm, TTT đo thời gian duy trì. Quy định chung cách reset timer, xử lý dữ liệu stale và phục hồi khi mất Gateway hiện tại.

## 2.3. Bảng tham số

| Tham số | Giá trị |
|---|---|
| Thuật toán | SAW |
| H | 0; 0,02; 0,04; 0,06; 0,08; 0,10; 0,12 |
| TTT | 0, 100, 200, 300, 400, 600 ms |
| Tổng tổ hợp | 42 |
| Seed mỗi tổ hợp | 200 |
| Adaptive H, Adaptive TTT, Skip | Tắt |

## 2.4. Kịch bản đo

| Kịch bản | Vận tốc | Mục tiêu |
|---|---|---|
| K1 | 2 m/s | Handover chậm |
| K1 | 5 m/s | Handover thông thường |
| K1 | 10 m/s | RLF, chuyển giao quá muộn |
| K2 | 2 m/s | Ping-pong |

$$
N_2=42\times4\times200=33\,600
$$

Đây là số lượt chạy offline, không phải số chuyến bay SITL.

## 2.5. Chỉ số

| Chỉ số | Vai trò |
|---|---|
| PP/phút | Ổn định |
| RLF Rate | Phát hiện H/TTT quá lớn |
| HO Delay | Khả năng phản ứng |
| Packet Loss | Chất lượng telemetry |
| HO Count | Chuyển giao thừa |

## 2.6. Biểu đồ Heatmap

Tất cả heatmap có trục ngang TTT (ms), trục dọc H, mỗi ô là một tổ hợp trên 200 seed. Hiển thị giá trị và chú giải thang màu; đánh dấu bộ tham số được chọn.

| Hình | Giá trị ô | Kịch bản | Mục đích |
|---|---|---|---|
| 2.1 — Heatmap PP | PP/phút | K2, 2 m/s | Tìm vùng hạn chế PP |
| 2.2 — Heatmap RLF | RLF (%) | K1, 10 m/s (kiểm tra thêm các tốc độ còn lại) | Tìm vùng duy trì liên kết |
| 2.3 — Heatmap Delay | Delay Avg hoặc P95 (ms) | K1, từng vận tốc | Tìm vùng phản ứng nhanh |
| 2.4 — Heatmap khả thi | Đạt/Không đạt | Giao ràng buộc của các kịch bản | Chọn bộ H–TTT |
| 2.5 — Pareto (tùy chọn) | X: PP/phút; Y: Delay | Các tổ hợp khả thi | Phân tích đánh đổi |

Không tô màu giả như kết quả đã đo; vùng khả thi phải lấy từ dữ liệu.

## 2.7. Quy tắc lựa chọn

1. Ấn định ngưỡng RLF và PP trước khi phân tích. Có thể dùng mục tiêu RLF tối thiểu và PP gần 0; ngưỡng chấp nhận cụ thể cần chốt với yêu cầu đề tài.
2. Loại tổ hợp vi phạm RLF/PP ở các kịch bản mục tiêu.
3. Ưu tiên Packet Loss thấp (nếu có dữ liệu gói).
4. Ưu tiên Delay thấp và có vùng lân cận tham số ổn định. Nếu không có tổ hợp đạt, báo cáo đánh đổi thay vì làm đẹp Heatmap.

## 2.8. Bảng kết quả mẫu

| H | TTT (ms) | PP/min | RLF (%) | Delay (ms) | Loss (%) | Đạt |
|---:|---:|---:|---:|---:|---:|---|
| 0,00 | 0 | — | — | — | — | — |
| 0,00 | 100 | — | — | — | — | — |
| … | … | … | … | … | … | … |
| 0,06 | 300 | — | — | — | — | — |
| … | … | … | … | … | … | … |
| 0,12 | 600 | — | — | — | — | — |

## 2.9. Kết luận

Chọn $H_{\mathrm{base}}$ và $TTT_{\mathrm{base}}$. Ứng viên theo kết quả đã báo cáo:

$$
H_{\mathrm{base}}=0.06,\qquad TTT_{\mathrm{base}}=300\ \mathrm{ms}
$$

Chỉ tái sử dụng nếu cấu hình SAW, bộ tiêu chí, trọng số và mô hình không đổi. Nếu muốn so sánh ARTS-SAW với RSSI/TOPSIS được tuning ở phần 5 thì tuning riêng hai baseline tại đó; không nhất thiết trình bày heatmap của chúng.

---

# PHẦN 3. KHẢO SÁT ADAPTIVE TTT

## 3.1. Mục tiêu

Đánh giá TTT thích ứng có cải thiện hiệu suất hơn Fixed TTT hay không. Cố định H theo phần 2; không Skip, không RT trong điểm SAW. RT ở đây chỉ dùng cho việc điều chỉnh TTT.

## 3.2. Hạn chế Fixed TTT

$$
d=v\times TTT
$$

| Vận tốc | Quãng đường trong 300 ms |
|---:|---:|
| 2 m/s | 0,6 m |
| 5 m/s | 1,5 m |
| 10 m/s | 3,0 m |

Hai UAV có cùng vận tốc nhưng cách biên và hướng bay khác nhau có thể có RT còn lại khác nhau; TTT theo tốc độ không phân biệt được hai tình huống đó.

## 3.3. Phương pháp đối chứng và công thức

| Mã | Phương pháp | H | TTT |
|---|---|---|---|
| T1 | SAW Fixed | Cố định | Cố định |
| T2 | SAW Speed-Adaptive | Cố định | Theo vận tốc |
| T3 | SAW RT-Adaptive | Cố định | Theo RT còn lại của Gateway hiện tại |

### T1 — Fixed TTT

$$
TTT=TTT_{\mathrm{base}}
$$

### T2 — Speed-Adaptive TTT

$$
TTT_v=\operatorname{clip}\left(TTT_{\mathrm{base}}\frac{v_{\mathrm{ref}}}{\max(v,\epsilon)},TTT_{\min},TTT_{\max}\right)
$$

### T3 — RT-Adaptive TTT

$$
TTT_{RT}=\operatorname{clip}\left(TTT_{\mathrm{base}}\frac{RT_{\mathrm{curr}}}{RT_{\mathrm{ref}}},TTT_{\min},TTT_{\max}\right)
$$

Trong đó $\epsilon>0$ tránh chia cho 0, $RT_{\mathrm{curr}}$ là RT còn lại ước lượng bằng mô hình hình học ở phần 4A. Hàm clip giới hạn giá trị trong khoảng min/max. Khi đứng yên cần xử lý RT bằng giới hạn dự đoán nhất quán.

## 3.4. Tham số

| Tham số | Giá trị dự kiến |
|---|---|
| H | Theo phần 2 |
| TTT base | 300 ms |
| TTT min | 100 ms |
| TTT max | 640 ms |
| Vận tốc tham chiếu | 5 m/s |
| RT reference | 4, 6, 8 s |
| Skip | Tắt |
| RT trong SAW Score | Tắt |

Ứng viên RT reference 6 s: RT = 2 s cho TTT 100 ms; RT = 6 s cho 300 ms; RT = 12 s cho 600 ms. Với chu kỳ metric 100 ms, ghi cả TTT tính toán và thời gian chờ thực tế; TTT 640 ms có thể chỉ được kiểm tra đạt tại tick tiếp theo.

## 3.5. Kịch bản đo

| Kịch bản | Vận tốc | Mục tiêu |
|---|---|---|
| K1 | 2 m/s | Ổn định |
| K1 | 5 m/s | Điều kiện thông thường |
| K1 | 10 m/s | Giảm độ trễ |
| K2 | 2 m/s | Không tăng PP |
| K3 | 10 m/s | Vùng giao phức tạp |
| K1 mở rộng | Thay đổi 2–10 m/s | Thích ứng trong cùng chuyến bay |

200 seed/cấu hình. Nếu chọn 1 cấu hình mỗi T1/T2/T3, có 6 × 3 × 200 = 3.600 lượt. Nếu quét cả ba RT reference cho T3, có 5 cấu hình (T1, T2, 3 biến thể T3), tổng 6 × 5 × 200 = 6.000 lượt. Kịch bản thay đổi vận tốc cần có trace bổ sung. Ước lượng và kiểm tra độ hợp lý của RT trước khi chạy T3; đánh giá sai số RT đầy đủ ở phần 4A.

## 3.6. Chỉ số

| Chỉ số | Ưu tiên |
|---|---|
| HO Delay Avg | Chính |
| HO Delay P95 | Chính |
| RLF Rate | Chính |
| PP/phút | Ràng buộc |
| Packet Loss | Bổ sung |
| Telemetry Interruption | Bổ sung |

## 3.7. Biểu đồ

| Hình | Loại | Trục X | Trục Y / nhóm |
|---|---|---|---|
| 3.1 | Line chart công thức | RT còn lại (s) | TTT (ms), đường Fixed và RT-Adaptive |
| 3.2 | Grouped bar | Vận tốc (m/s) | HO Delay (ms), nhóm T1/T2/T3 |
| 3.3 | CDF | HO Delay (ms) | Xác suất tích lũy, 3 đường |
| 3.4 | Grouped bar, hai panel | T1/T2/T3 | RLF (%) tại K1; PP/phút tại K2 |
| 3.5 | Time series, các panel cùng trục thời gian | Time (s) | RT, TTT hiệu dụng và mốc HO |

CDF càng lệch về trái thường biểu thị delay thấp hơn; cần báo cáo thêm số HO thành công và RLF để tránh thiên lệch chỉ phân tích ca thành công.

## 3.8. Bảng kết quả

| Phương pháp | Delay Avg (ms) | Delay P95 (ms) | PP/min | RLF (%) | Loss (%) |
|---|---:|---:|---:|---:|---:|
| Fixed TTT | — | — | — | — | — |
| Speed-Adaptive TTT | — | — | — | — | — |
| RT-Adaptive TTT | — | — | — | — | — |

## 3.9. Kết luận

Chọn phương pháp có delay thấp hơn nhưng không làm tăng đáng kể RLF, loss hoặc PP. Nếu Adaptive TTT không mang lại lợi ích, giữ Fixed TTT. Adaptive Hysteresis chỉ kiểm tra thêm nếu cần (Fixed H/Fixed TTT; Adaptive H/Fixed TTT; Fixed H/Adaptive TTT; Adaptive H/Adaptive TTT), không phải phần bắt buộc.

---

# PHẦN 4. KHẢO SÁT RESIDENCE TIME VÀ LOAD-AWARE SKIP HANDOVER

## 4.1. Mục tiêu

Hạn chế chuyển giao không cần thiết khi UAV đi qua vùng phủ trong thời gian ngắn, tránh Gateway quá tải và bảo đảm an toàn liên kết. Gộp Residence Time và Skip vào một phần vì RT là thông tin dự đoán, Skip là quyết định dựa trên thông tin đó. Vẫn dùng các đối chứng để tách đóng góp từng cơ chế.

```mermaid
flowchart TD
  IN["Vị trí, vector vận tốc, vùng phủ"] --> RT["Ước lượng Residence Time"]
  RT --> SCORE["SAW + RT"]
  RT --> SKIP["Load-Aware Skip"]
  SCORE --> SKIP
  SKIP --> SAFE["Safety Guard"]
  SAFE --> DEC["Quyết định chuyển giao"]
```

## 4.2. Phần 4A — Ước lượng Residence Time

### Công thức

Gọi $\mathbf p$ là vị trí hiện tại của UAV, $\mathbf v$ là vector vận tốc, $\mathbf g_i$ là vị trí Gateway, $R_i$ là bán kính vùng phủ. Sử dụng hệ tọa độ và mô hình vùng phủ nhất quán (2D hoặc 3D theo cấu hình).

$$
\mathbf p(t)=\mathbf p+\mathbf vt
$$

Điểm giao biên vùng phủ:

$$
\|\mathbf p+\mathbf vt-\mathbf g_i\|^2=R_i^2
$$

Đặt:

$$
a=\|\mathbf v\|^2
$$

$$
b=2(\mathbf p-\mathbf g_i)\cdot\mathbf v
$$

$$
c=\|\mathbf p-\mathbf g_i\|^2-R_i^2
$$

$$
at^2+bt+c=0
$$

Nếu UAV đang ở trong vùng phủ và có vận tốc khác 0, thời gian dự kiến còn lại trước khi thoát vùng phủ là nghiệm không âm:

$$
RT_i=\frac{-b+\sqrt{b^2-4ac}}{2a}
$$

Xử lý riêng UAV đứng yên, ngoài vùng phủ, không giao với biên, dữ liệu vị trí stale hoặc vận tốc gần 0. Có thể giới hạn RT bằng một chân trời dự đoán cố định đã công bố. RT hình học giả định vận tốc không đổi trong khoảng dự đoán, không bảo đảm kết nối vô tuyến thực tế trong toàn bộ thời gian đó.

### Kiểm tra độ chính xác

| Chỉ số | Đơn vị | Ý nghĩa |
|---|---|---|
| MAE | s | Sai số tuyệt đối trung bình |
| RMSE | s | Căn sai số bình phương trung bình |
| Prediction Bias | s | Dự đoán thừa/thiếu |
| RT thực tế | s | Thời gian hình học còn trong vùng phủ theo trace |

$$
MAE=\frac{1}{n}\sum_{k=1}^{n}|\widehat{RT}_k-RT_k|
$$

$$
RMSE=\sqrt{\frac{1}{n}\sum_{k=1}^{n}(\widehat{RT}_k-RT_k)^2}
$$

$$
Bias=\frac{1}{n}\sum_{k=1}^{n}(\widehat{RT}_k-RT_k)
$$

Kịch bản K1 và K3 ở 2, 5, 10 m/s: 6 trace/cấu hình quỹ đạo cơ bản. Nếu vị trí và vận tốc giữ nguyên theo trace thì RT hình học không thay đổi khi đổi seed nhiễu RSSI; không cần nhân 200 seed để tuyên bố 1.200 mẫu độc lập. Chỉ dùng dữ liệu tương lai của CSV để xây dựng ground truth đánh giá, không để thuật toán đọc vị trí tương lai. Mẫu chưa thoát vùng trước khi trace kết thúc phải được đánh dấu censored hoặc xử lý theo chân trời dự đoán chung.

## 4.3. Phần 4B — RT trong SAW và Skip Handover

| Mã | Phương pháp | RT Score | Skip | Load-Aware Skip |
|---|---|:---:|:---:|:---:|
| S1 | SAW baseline | — | — | — |
| S2 | SAW + RT | ✓ | — | — |
| S3 | SAW + RT + Skip | ✓ | ✓ | — |
| S4 | SAW + RT + Load-Aware Skip | ✓ | ✓ | ✓ |

Giữ cùng Fixed H và Fixed TTT từ phần 2 để cô lập đóng góp của RT và Skip. Adaptive TTT được kết hợp ở phần 5. Vì thêm RT thay đổi phân bố điểm SAW, báo cáo chính sách giữ H cố định; kiểm tra độ nhạy/tuning bổ sung trên tập riêng ở phần 5 nếu cần. Safety Guard cơ bản giữ chung cho các biến thể Skip.

| Cặp đối chứng | Đóng góp |
|---|---|
| S2 so với S1 | RT trong điểm SAW |
| S3 so với S2 | Skip Handover |
| S4 so với S3 | Load-Aware Skip |

## 4.4. SAW có Residence Time

$$
r_{\mathrm{RT},i}=\min\left(\frac{RT_i}{RT_{\mathrm{ref}}},1\right)
$$

$$
Q_i=w_1r_{\mathrm{RSSI},i}+w_2r_{\mathrm{RT},i}+w_3(1-L_i)
$$

$$
w_1+w_2+w_3=1
$$

Trọng số ứng viên ban đầu:

$$
w_1=w_2=w_3=\frac13
$$

Khi quét trọng số RT, có thể phân bổ đều phần trọng số còn lại cho RSSI và Load, giữ cùng biên chuẩn hóa cố định. Khi $w_2=0$, đây chính là đối chứng SAW không RT nếu trọng số còn lại giống S1. Ghi riêng RT reference chuẩn hóa điểm và RT reference điều chỉnh TTT, dù có thể chọn cùng 6 s.

## 4.5. Load-Aware Skip Handover

$$
RT_{\mathrm{eff},i}=RT_i(1-\alpha L_i)
$$

Trong đó $RT_i$ là thời gian lưu trú dự đoán, $L_i\in[0,1]$ là tải Gateway, $\alpha$ là hệ số chiết khấu tải.

Điều kiện ứng viên có thể bỏ qua:

$$
RT_{\mathrm{eff},i}<T_{\mathrm{skip}}
$$

Ví dụ $RT=8$ s, $L=0.85$, $\alpha=0.5$:

$$
RT_{\mathrm{eff}}=8(1-0.5\times0.85)=4.6\ \mathrm{s}
$$

Nếu ngưỡng Skip là 6 s, C là ứng viên có thể bỏ qua **chỉ khi** thỏa Safety Guard. RT hiệu dụng là đại lượng đánh giá lợi ích có xét tải, không phải thời gian phủ sóng vật lý thực tế.

## 4.6. Safety Guard

```mermaid
flowchart TD
  A["Gateway ứng viên"] --> B{"RT hiệu dụng ngắn?"}
  B -- Không --> E["Handover thông thường nếu đủ điều kiện"]
  B -- Có --> C{"Có phương án thay thế an toàn?"}
  C -- Không --> E
  C -- Có --> D["Cho phép Skip và theo dõi liên kết"]
```

Kiểm tra Gateway thay thế có khả dụng đúng thời điểm và đáp ứng RT tối thiểu; nếu chờ Gateway thay thế xuất hiện thì liên kết hiện tại phải duy trì đến lúc đó, có dự trữ cho TTT và thời gian thực thi HO. Ngưỡng an toàn 0,8 s là ứng viên ban đầu, không phải bảo đảm tuyệt đối. Không Skip nếu C là Gateway duy nhất có thể duy trì liên kết. Cơ chế phục hồi khi liên kết hiện tại thực sự mất phải được áp dụng nhất quán.

## 4.7. Tham số khảo sát

| Tham số | Giá trị |
|---|---|
| Skip Threshold | 2, 4, 6, 8, 10 s |
| Minimum Alternative RT | Ban đầu 6 s |
| Safety Stay Time | Ban đầu 0,8 s |
| Load Discount Factor | 0; 0,25; 0,5; 0,75 |
| Gateway C Load | 0%, 25%, 50%, 75%, 85%, 95% |
| RT Weight | 0; 0,2; 1/3; 0,5 |
| H | Theo phần 2 |
| TTT | Fixed TTT theo phần 2 |

Khảo sát từng nhóm tham số thay vì quét toàn bộ tích Descartes. Gợi ý: chọn trọng số RT qua S1/S2 trước, quét Skip Threshold qua S2/S3, sau đó quét hệ số tải qua S3/S4. Kiểm chứng lại một số tổ hợp tốt trên seed độc lập; có thể khảo sát thêm độ nhạy ngưỡng an toàn và RT thay thế.

## 4.8. Kịch bản thực nghiệm

| Kịch bản | Vận tốc | Load C | Mục tiêu |
|---|---|---:|---|
| K3a | 2 m/s | 0% | C có thể hữu ích |
| K3b | 5 m/s | 0% | Chuyển giao ngắn |
| K3c | 10 m/s | 0% | Skip khi bay nhanh |
| K4a | 5 m/s | 0, 25, 50, 75, 85, 95% | Độ nhạy tải |
| K4b | 10 m/s | 85% | Tốc độ cao + quá tải |
| K5 | 5, 10 m/s | Thay đổi, chỉ C khả dụng một đoạn | Unsafe Skip |

Mỗi cấu hình 200 seed. Ma trận đối chứng cơ bản có 3 + 6 + 1 + 2 = 12 điều kiện, 4 phương pháp: 12 × 4 × 200 = 9.600 lượt offline trước khi quét tham số; K4a tải 0% trùng K3b có thể tái sử dụng nếu các điều kiện khác hoàn toàn giống nhau. Lượt quét tham số tính theo số cấu hình thực tế nhân 200.

## 4.9. Chỉ số đánh giá

| Chỉ số | Đơn vị | Mong muốn |
|---|---|---|
| HO Count | lần | Giảm |
| Short-Stay Handover | lần | Giảm |
| Skip Count | lần | Phù hợp |
| Beneficial Skip Rate | % | Cao |
| Unsafe Skip Rate | % | 0 trong tập kiểm thử |
| RLF Rate | % | Không tăng |
| Packet Loss | % | Không tăng |
| Overload Exposure | % thời gian | Giảm |
| Residence Time sau HO | s | Phù hợp |

## 4.10. Biểu đồ đề xuất

| Hình | Loại | Trục X | Trục Y / nhóm |
|---|---|---|---|
| 4.1 | Scatter plot | RT thực tế (s) | RT dự báo (s), đường chuẩn $y=x$ |
| 4.2 | Gateway timeline (step chart) | Thời gian (s) | Gateway A/C/B/Disconnected, 4 panel S1–S4 |
| 4.3 | Grouped bar | 2, 5, 10 m/s | HO Count, 4 nhóm S1–S4 (K3) |
| 4.4 | Line chart | Load C (%) | Overload Exposure (%), S1–S4 (K4) |
| 4.5 | Line chart | Skip Threshold (s) | Skip Rate và Unsafe Skip (tách panel nếu cần) |
| 4.6 | Grouped bar | S1–S4 | Unsafe Skip và RLF (K5), mỗi chỉ số một panel |

Hình 4.2 minh họa trường hợp chuyển A → C → B so với A → B, nhưng cần thể hiện cả khoảng mất kết nối, không tự động coi ít HO là tốt hơn. Chọn seed minh họa theo quy tắc công bố trước, tránh chỉ chọn ca thuận lợi.

## 4.11. Bảng kết quả

| Phương pháp | HO | Short HO | Skip (%) | Unsafe Skip (%) | RLF (%) | Overload (%) |
|---|---:|---:|---:|---:|---:|---:|
| SAW | — | — | N/A | N/A | — | — |
| SAW + RT | — | — | N/A | N/A | — | — |
| SAW + RT + Skip | — | — | — | — | — | — |
| SAW + RT + Load-Aware Skip | — | — | — | — | — | — |

## 4.12. Kết luận

- S2 tốt hơn S1 nếu RT giúp giảm chuyển giao ngắn/thừa mà không gây suy giảm kết nối đáng kể.
- S3 tốt hơn S2 nếu Skip mang lại lợi ích bổ sung.
- S4 tốt hơn S3 nếu chiết khấu tải giảm Overload Exposure mà không làm tăng RLF/Packet Loss không chấp nhận được.
- Safety Guard phải được kiểm tra trong K5, không chỉ K3/K4.
- Không đặt mục tiêu Skip C 100% mọi trường hợp; khi bay chậm hoặc C là lựa chọn duy nhất, kết nối C có thể là đúng.

---

# PHẦN 5. ĐÁNH GIÁ ARTS-SAW HOÀN CHỈNH

## 5.1. Mục tiêu

Kết hợp các thành phần đã chứng minh hữu ích. Đánh giá tổng thể, phân tích đóng góp từng cơ chế qua Ablation Study và kiểm chứng triển khai thực tế trên hệ thống.

## 5.2. Kiến trúc dự kiến

```mermaid
flowchart TD
  I["RSSI, Position, Velocity, Load"] --> RT["Residence Time Estimation"]
  RT --> S["Tầng 1: Fixed-Bound SAW (RSSI + RT + Load)"]
  S --> SK["Tầng 2: Load-Aware Skip + Safety Guard"]
  SK --> T["Tầng 3: Fixed Hysteresis + Adaptive TTT"]
  T --> H["Handover Decision"]
```

## 5.3. Bảng tham số hoàn chỉnh

| Tham số | Giá trị ứng viên |
|---|---:|
| Hysteresis | 0,06 |
| TTT base | 300 ms |
| TTT min | 100 ms |
| TTT max | 640 ms |
| RT reference | 6 s |
| Skip Threshold | 6 s |
| Minimum Alternative RT | 6 s |
| Safety Stay Time | 0,8 s |
| Load Discount Factor | 0,5 |
| RSSI Weight | 1/3 |
| RT Weight | 1/3 |
| Load Weight | 1/3 |

Không mặc định các giá trị trên tối ưu. Chốt theo kết quả phần 2–4; kiểm tra tương tác giữa các thành phần và dùng tập seed đánh giá độc lập.

## 5.4. Thuật toán đối chứng

### Nhóm 1 — So sánh với phương pháp truyền thống

| Mã | Thuật toán |
|---|---|
| A1 | RSSI |
| A2 | TOPSIS |
| A3 | SAW + Fixed H + Fixed TTT |
| A4 | ARTS-SAW |

Nếu muốn kết luận ARTS-SAW tốt hơn RSSI và TOPSIS đã được tối ưu, tuning hai phương pháp này ở giai đoạn cuối. Không bắt buộc vẽ heatmap riêng. Nếu không tuning, ghi rõ đây là baseline chưa tuning và giới hạn kết luận.

### Nhóm 2 — Ablation Study

| Mã | Thuật toán | RT Score | Adaptive TTT | Load-Aware Skip |
|---|---|:---:|:---:|:---:|
| B1 | SAW tuned | — | — | — |
| B2 | SAW + RT | ✓ | — | — |
| B3 | SAW + RT + Adaptive TTT | ✓ | ✓ | — |
| B4 | SAW + RT + Load-Aware Skip | ✓ | — | ✓ |
| B5 | ARTS-SAW | ✓ | ✓ | ✓ |

- B2 – B1: đóng góp RT vào điểm.
- B3 – B2: đóng góp Adaptive TTT khi đã có RT Score.
- B4 – B2: đóng góp Load-Aware Skip.
- B5 – B4: đóng góp Adaptive TTT khi đã có Skip.
- B5 – B3: đóng góp Skip khi đã có Adaptive TTT.
- B5 – B1: hiệu quả tổng thể.

### Nhóm 3 — Đối chứng bổ sung (không bắt buộc)

ARTS-SAW vs ARTS-TOPSIS, cùng tiêu chí và cơ chế cải tiến, kiểm tra vai trò phương pháp chấm điểm. Sử dụng H tương ứng thang điểm của từng thuật toán, không ép cùng H.

## 5.5. Kịch bản và số lượt chạy

| Kịch bản | Vận tốc | Seed |
|---|---|---:|
| K1 | 2, 5, 10 m/s | 200 |
| K2 | 2 m/s | 200 |
| K3 | 2, 5, 10 m/s | 200 |
| K4 | 5, 10 m/s (C tải 85%) | 200 |
| K5 | 5, 10 m/s | 200 |

11 điều kiện cơ bản; 7 thuật toán duy nhất khi gộp nhóm 1–2 (RSSI, TOPSIS, B1–B5): 11 × 7 × 200 = 15.400 lượt offline. Nếu thêm ARTS-TOPSIS thì 17.600 lượt. Không chạy lại điều kiện trùng nếu có cùng seed đánh giá và cấu hình.

## 5.6. Chỉ số tổng hợp

| Nhóm | Chỉ số |
|---|---|
| Độ ổn định | PP, HO Count |
| Độ tin cậy | RLF Rate, Packet Loss |
| Độ trễ | HO Delay Avg, HO Delay P95 |
| Chất lượng telemetry | Throughput, Jitter, Interruption |
| Hiệu quả Skip | Beneficial Skip, Unsafe Skip |
| Tải Gateway | Overload Exposure |
| Chi phí thuật toán | Computation Time |

## 5.7. Biểu đồ đề xuất

| Hình | Loại | Kịch bản | Trục và nhóm |
|---|---|---|---|
| 5.1 | Grouped bar | K3 | X: vận tốc/phương pháp; Y: HO Count, B1–B5 |
| 5.2 | Grouped bar | K2 | X: thuật toán; Y: PP/min |
| 5.3 | Line chart | K1 | X: vận tốc; Y: RLF (%) |
| 5.4 | CDF | K1, K3 | X: Delay (ms); Y: xác suất tích lũy |
| 5.5 | Boxplot/strip plot | K1–K5 nếu có dữ liệu gói | X: thuật toán; Y: Packet Loss (%) |
| 5.6 | Grouped bar | K4 | X: thuật toán; Y: Overload Exposure (%) |
| 5.7 | Time series (bổ sung) | K1/K3 SITL | Time vs Throughput, đường baseline và ARTS-SAW |
| 5.8 | Gateway timeline (bổ sung) | K3/K5 | Time vs Gateway phục vụ, gồm Disconnected |

Các biểu đồ là thiết kế đề xuất, không phải kết quả giả định để điền vào báo cáo. Thêm khoảng tin cậy khi tổng hợp, ghi số lượt và điều kiện.

## 5.8. Bảng kết quả tổng hợp

Lập riêng cho từng kịch bản/tốc độ.

| Thuật toán | HO | PP/min | RLF (%) | Delay (ms) | Loss (%) |
|---|---:|---:|---:|---:|---:|
| RSSI | — | — | — | — | — |
| TOPSIS | — | — | — | — | — |
| SAW tuned | — | — | — | — | — |
| SAW + RT | — | — | — | — | — |
| SAW + RT + Adaptive TTT | — | — | — | — | — |
| SAW + RT + Skip | — | — | — | — | — |
| ARTS-SAW | — | — | — | — | — |
| ARTS-TOPSIS (tùy chọn) | — | — | — | — | — |

## 5.9. Kiểm định thống kê

| Chỉ số | Kiểm định đề xuất |
|---|---|
| RLF nhị phân theo lượt ghép cặp | McNemar (exact nếu ít cặp bất đồng) |
| HO Count | Wilcoxon signed-rank |
| PP | Wilcoxon signed-rank |
| HO Delay tổng hợp theo lượt | Wilcoxon signed-rank |
| Packet Loss | Wilcoxon signed-rank |
| Overload Exposure | Wilcoxon signed-rank |

Cùng trace, seed và điều kiện ngoại sinh cho các cặp. Báo cáo khoảng tin cậy, độ lớn hiệu ứng và hiệu chỉnh nhiều phép kiểm định (ví dụ Holm). Không coi các mẫu 100 ms trong cùng một lượt là các lượt độc lập. Xử lý các lượt không có HO hoặc HO thất bại riêng, không đơn giản gán delay = 0.

## 5.10. Kiểm chứng End-to-End PX4 SITL

| Kịch bản | Vận tốc | Thuật toán | Lượt mỗi thuật toán |
|---|---|---|---:|
| K1 | 10 m/s | SAW, ARTS-SAW | 3 |
| K2 | 2 m/s | SAW, ARTS-SAW | 3 |
| K3 | 5 m/s | SAW, ARTS-SAW | 3 |
| K3 | 10 m/s | SAW, ARTS-SAW | 3 |
| K4 | 5 m/s | SAW, ARTS-SAW | 3 |
| K5 | 5 m/s | ARTS-SAW | 3 |

$$
N_{SITL}=5\times2\times3+3=33\ \text{lượt bay}
$$

Ba lượt/cấu hình kiểm chứng tích hợp, không thay thế thống kê 200 seed. K5 là kiểm tra an toàn riêng; có thể bổ sung 3 lượt SAW nếu cần đối chứng trực tiếp (tổng 36). Đo telemetry thực tế, log chuyển giao và đối chiếu hành vi C++ với mô hình offline.

---

# III. CHUẨN HÓA CHỈ SỐ

| Chỉ số | Định nghĩa |
|---|---|
| HO Count | Số lần thay đổi Gateway phục vụ thành công; không tính kết nối ban đầu |
| Ping-pong | A → B → A trong cửa sổ đã quy định (ví dụ 2 s) và không có nhu cầu chuyển vùng thực sự |
| RLF Rate | Tỷ lệ lượt có ít nhất một sự kiện mất liên kết theo ngưỡng cố định |
| Packet Loss | Tỷ lệ gói telemetry không nhận được |
| Throughput | Gói hoặc bit hữu ích nhận được trên đơn vị thời gian |
| HO Delay | Thời gian từ mốc đủ điều kiện ứng viên được quy định chung đến khi chuyển giao hoàn tất |
| Telemetry Interruption | Khoảng gián đoạn nhận telemetry trong quá trình HO |
| Overload Exposure | Tỷ lệ thời gian kết nối Gateway có tải vượt ngưỡng |
| Short-Stay HO | HO thành công sau đó thời gian phục vụ ngắn hơn ngưỡng công bố trước |
| Unsafe Skip | Quyết định Skip làm mất phương án duy trì liên kết an toàn |
| Beneficial Skip | Skip tránh được HO thừa mà vẫn đáp ứng điều kiện an toàn/chất lượng |

$$
RLF_{\mathrm{rate}}=\frac{N_{\mathrm{runs\ with\ RLF}}}{N_{\mathrm{runs}}}\times100\%
$$

$$
PLR=\frac{N_{\mathrm{lost}}}{N_{\mathrm{sent}}}\times100\%
$$

$$
Throughput=\frac{N_{\mathrm{received}}}{T}
$$

$$
PP_{\mathrm{rate}}=\frac{60N_{\mathrm{PP}}}{T_{\mathrm{seconds}}}
$$

$$
OE=\frac{T_{\mathrm{overloaded}}}{T_{\mathrm{observation}}}\times100\%
$$

$$
HO\ Delay=t_{\mathrm{completed}}-t_{\mathrm{eligible}}
$$

$$
Unsafe\ Skip\ Rate=\frac{N_{\mathrm{unsafe\ skip}}}{N_{\mathrm{actual\ skip}}}\times100\%
$$

$$
Beneficial\ Skip\ Rate=\frac{N_{\mathrm{beneficial\ skip}}}{N_{\mathrm{actual\ skip}}}\times100\%
$$

Skip Rate cần công bố mẫu số (ví dụ số cơ hội Skip xác định độc lập, hoặc tỷ lệ lượt tránh C trong K3). Nếu mẫu số bằng 0, báo N/A. Xác định ngưỡng RLF (thời gian liên kết gián đoạn), overload, cửa sổ PP, short-stay, mốc HO đủ điều kiện và khoảng quan sát trước khi chạy. Tách thời gian quyết định/TTT và thời gian thực thi HO khỏi gián đoạn telemetry. Mô hình chỉ có RSSI, vị trí, RT và Load không thể tự động suy ra loss, throughput, jitter hoặc RTT thực; chỉ báo cáo chúng nếu đo trên SITL hoặc từ mô hình truyền gói đã xác định và kiểm chứng.

# IV. TỔNG HỢP QUÁ TRÌNH NGHIÊN CỨU

### 4.1. Ma trận phát triển

| Thành phần | Phần 1 | Phần 2 | Phần 3 | Phần 4 | Phần 5 |
|---|:---:|:---:|:---:|:---:|:---:|
| RSSI, SAW, TOPSIS | ✓ | — | — | — | Đối chứng |
| SAW | ✓ | ✓ | ✓ | ✓ | ✓ |
| Fixed H | — | ✓ | ✓ | ✓ | ✓ |
| Fixed TTT | — | ✓ | Đối chứng | ✓ | Đối chứng |
| Adaptive TTT | — | — | ✓ | — | ✓ |
| RT Estimation | — | — | ✓ | ✓ | ✓ |
| RT trong SAW | — | — | — | ✓ | ✓ |
| Skip | — | — | — | ✓ | ✓ |
| Load-Aware Skip | — | — | — | ✓ | ✓ |
| Safety Guard | — | — | — | ✓ | ✓ |

### 4.2. Ma trận kịch bản

| Kịch bản | Phần 1 | Phần 2 | Phần 3 | Phần 4 | Phần 5 |
|---|:---:|:---:|:---:|:---:|:---:|
| K1 | ✓ | ✓ | ✓ | RT | ✓ |
| K2 | ✓ | ✓ | ✓ | — | ✓ |
| K3 | ✓ | — | ✓ | ✓ | ✓ |
| K4 | ✓ | — | — | ✓ | ✓ |
| K5 | — | — | — | ✓ | ✓ |

### 4.3. Câu hỏi nghiên cứu và đầu ra

| Phần | Câu hỏi | Kết quả |
|---|---|---|
| 1 | Thuật toán nền nào phù hợp? | Chọn một thuật toán (dự kiến SAW) |
| 2 | H và TTT nào phù hợp? | Heatmap và baseline |
| 3 | Adaptive TTT có cần thiết? | Cơ chế TTT phù hợp |
| 4A | Residence Time dự đoán có chính xác? | Mô hình RT |
| 4B | RT và Skip giảm HO thừa thế nào? | Chính sách Skip an toàn |
| 5 | Thuật toán kết hợp có hiệu quả? | ARTS-SAW hoàn chỉnh |

# V. CHECKLIST THỰC HIỆN

Hai phần đầu được đánh dấu theo tiến độ đã báo cáo, không phải xác minh độc lập. Nếu thay đổi bộ tiêu chí SAW, trọng số hoặc mô hình, rà soát và thực hiện lại các thí nghiệm bị ảnh hưởng.

- [x] **Phần 1:** So sánh RSSI, SAW, TOPSIS (đã báo cáo).
- [x] **Phần 2:** Heatmap H và TTT của SAW (đã báo cáo).
- [ ] **Phần 3.1:** So sánh Fixed TTT và Speed-Adaptive TTT.
- [ ] **Phần 3.2:** Khảo sát RT-Adaptive TTT.
- [ ] **Phần 4.1:** Kiểm tra sai số dự đoán Residence Time.
- [ ] **Phần 4.2:** Đánh giá RT trong điểm SAW.
- [ ] **Phần 4.3:** Khảo sát Skip Handover.
- [ ] **Phần 4.4:** Khảo sát Load-Aware Skip và Safety Guard.
- [ ] **Phần 5.1:** Kết hợp ARTS-SAW.
- [ ] **Phần 5.2:** Ablation Study.
- [ ] **Phần 5.3:** Kiểm định thống kê.
- [ ] **Phần 5.4:** Kiểm chứng End-to-End PX4 SITL.

Checklist chuẩn hóa dữ liệu trước khi đo:

- [ ] Đối chiếu map, trace, tọa độ Gateway và thông số kênh.
- [ ] Chốt tiêu chí/trọng số, xử lý Gateway không khả dụng, quy tắc tie-break.
- [ ] Chốt định nghĩa HO, PP, RLF, Skip và các ngưỡng trước khi phân tích.
- [ ] Chuẩn bị tập seed tuning và tập seed đánh giá độc lập.
- [ ] Ghi log tham số, seed, kịch bản, thời gian, Gateway phục vụ, RSSI, Load, RT dự đoán, điểm, H/TTT, sự kiện HO/Skip/RLF; thu dữ liệu gói nếu đo loss/throughput.
- [ ] Lưu bảng mỗi lượt, bảng tổng hợp và biểu đồ có đơn vị/chú giải.
- [ ] Đối chiếu kết quả offline với SITL, phân tích sai lệch nếu có.

# VI. CÁC BIỂU ĐỒ QUAN TRỌNG NHẤT CHO BÀI BÁO

Không cần đưa hết biểu đồ vào bài báo; lưu kết quả chi tiết trong tài liệu thực nghiệm.

| Hình | Nội dung | Nguồn |
|---|---|---|
| Figure 1 | Kiến trúc hệ thống và map Gateway | Môi trường |
| Figure 2 | So sánh RSSI, SAW, TOPSIS | Phần 1 |
| Figure 3 | Heatmap H–TTT của SAW | Phần 2 |
| Figure 4 | Adaptive TTT và Handover Delay | Phần 3 |
| Figure 5 | Residence Time và Gateway timeline | Phần 4 |
| Figure 6 | Ablation Study ARTS-SAW | Phần 5 |
| Figure 7 | Kiểm chứng PX4 SITL | Phần 5 |

# VII. KẾT LUẬN VÀ BƯỚC TIẾP THEO

Kế hoạch chọn thuật toán nền một lần, tối ưu H và TTT của thuật toán đã chọn, khảo sát TTT thích ứng, rồi nghiên cứu chung Residence Time và Load-Aware Skip. Phần cuối mới kết hợp các cơ chế có hiệu quả và quay lại đối chứng với baseline phù hợp.

Bước tiếp theo là phần 3 nếu kết quả phần 1–2 hiện có sử dụng đúng bộ tiêu chí SAW cần phát triển. Nếu SAW hiện tại đã chứa RT, không cần loại bỏ RT khỏi codebase ngay; sử dụng biến thể đối chứng có/không RT trong mô hình khảo sát và kiểm tra lại khả năng tái sử dụng thông số H/TTT.

K5, kịch bản thay đổi tốc độ, các phạm vi quét tham số, số lượt chạy bổ sung và cách định nghĩa chỉ số chi tiết là đề xuất nghiên cứu. Các biểu đồ trong tài liệu được đặc tả dưới dạng bảng và sơ đồ Mermaid để có thể triển khai bằng dữ liệu đo thực tế; không chứa giá trị kết quả giả định. Chưa kiểm chứng độc lập codebase hoặc kết quả thực nghiệm; không chỉnh sửa mã nguồn, không commit và không push.
