# Kế hoạch đo: so sánh RSSI, SAW, TOPSIS và quét H, TTT

Chạy hai phần theo thứ tự: phần 1 so sánh ba thuật toán ở cấu hình cố định, phần 2 quét H và TTT để tìm vùng an toàn. Cả hai phần dùng lại các file CSV đã bay (K1, K2; K3 là tùy chọn nếu bổ sung sau).

**Quy ước chung**

- **K1:** bay xuyên vùng giao AB, 3 tốc độ (2, 5, 10 m/s).
- **K2:** dao động quanh `x = 30 m` trong vùng giao AB, **biên độ cố định `±5 m` (`[25, 0, 10] ↔ [35, 0, 10]`)**, tốc độ 2 m/s.
- **K3 (tùy chọn):** bay A → B → C để đo skip handover, 3 tốc độ (2, 5, 10 m/s). *(Bộ đo hiện tại trên Node-RED gồm K1 và K2; Heatmap vùng an toàn đánh giá 2 điều kiện: Ping-pong K2 và RLF K1).*
- **Số lần chạy:** mỗi trường hợp (một thuật toán, một cặp H và TTT, một file CSV) chạy **200 seed**, cùng seed cho cả ba thuật toán để chênh lệch kết quả đến từ thuật toán, không phải từ nhiễu.
- Mỗi ô trong bảng là trung bình ± khoảng tin cậy 95% qua 200 seed.

---

# HÌNH CHÍNH THỨC: CHỈ VẼ 2 HÌNH CHO MỖI LẦN ĐO

Mỗi lần đo chỉ vẽ **2 hình**: một hình cho biết **kết quả** và một hình cho biết **vì sao**. Tổng cộng 10 hình cho cả bài.

| Lần đo | Hình 1 | Hình 2 |
|---|---|---|
| **Phần 1, K1** (bay xuyên vùng giao) | **S1:** lỗi mất kết nối (%) theo tốc độ, 3 thuật toán cột nhóm | **S3:** box plot vị trí chuyển cell (tốc độ 5 m/s), vạch x = 30 m |
| **Phần 1, K2** (dao động) | **S5:** ping-pong (lần/phút), 3 cột | **K2-a:** chuỗi thời gian cell phục vụ dạng bậc thang, vẽ 3 thuật toán xếp chồng trong một hình |
| **Phần 2, quét H** | **H3:** ping-pong theo H (từ K2), để đọc H_min | **H1:** lỗi mất kết nối theo H (từ K1), để đọc H_max |
| **Phần 2, quét TTT** | **T3:** ping-pong theo TTT (từ K2), để đọc TTT_min | **T1:** lỗi mất kết nối theo TTT (từ K1), để đọc TTT_max |
| **Phần 2, lưới H × TTT** | **Heatmap vùng an toàn**, 3 thuật toán cạnh nhau, ngôi sao ở điểm khuyến nghị | **Cột diện tích vùng an toàn** (số ô xanh mỗi thuật toán) |

**Lý do chọn**

- **K1 và K2:** mỗi phần có một hình số liệu (S1, S5) để so sánh thuật toán và một hình hành vi (S3, K2-a) để người đọc thấy thuật toán chuyển cell như thế nào.
- **Quét H và quét TTT:** mỗi hình cho một đầu của khoảng an toàn (nhỏ quá thì ping-pong, lớn quá thì lỗi mất kết nối). Thiếu một hình thì không đọc được khoảng.
- **Lưới:** heatmap vùng an toàn là kết quả cuối cùng, còn cột diện tích biến vùng xanh thành một con số để so sánh ba thuật toán.

**Ghi chú**

- Skip (K3) không có hình riêng, nó chỉ là một điều kiện trong heatmap vùng an toàn.
- Các hình còn lại trong tài liệu này (S2, S4, S6, K1-a, K1-b, K2-b, H2, H4, T2, T4, heatmap từng chỉ số, đường đánh đổi, nhóm 4) là **tùy chọn**, chỉ đưa vào phụ lục khi cần. Heatmap từng chỉ số nên giữ trong phụ lục vì nó giải thích vùng xanh được tạo ra từ đâu.
- Nếu còn phải rút gọn hơn nữa, giữ ba hình quan trọng nhất của cả bài: S5, heatmap vùng an toàn và cột diện tích vùng an toàn.

---

# PHẦN 1: SO SÁNH BA THUẬT TOÁN

**Cấu hình:** H = 0, TTT = 0 để so sánh bản thân cách ra quyết định của từng thuật toán.

## 1.1. Chạy K1 (bay xuyên vùng giao AB, 3 tốc độ 2, 5, 10 m/s)

**Bảng chung (9 hàng: 3 thuật toán × 3 tốc độ)**

| Thuật toán | Tốc độ | Lỗi mất kết nối (%) | Thời gian handover (ms) | Vị trí chuyển cell x (m) | Số handover mỗi chuyến | Thông lượng | Mất gói (%) |
|---|---|---|---|---|---|---|---|
| RSSI | 2 m/s | | | | | | |
| RSSI | 5 m/s | | | | | | |
| RSSI | 10 m/s | | | | | | |
| SAW | 2 m/s | | | | | | |
| SAW | 5 m/s | | | | | | |
| SAW | 10 m/s | | | | | | |
| TOPSIS | 2 m/s | | | | | | |
| TOPSIS | 5 m/s | | | | | | |
| TOPSIS | 10 m/s | | | | | | |

**Đồ thị riêng cho từng thuật toán (mỗi thuật toán 2 hình)**

| Hình | Nội dung | Cho thấy |
|---|---|---|
| K1-a | Chuỗi thời gian của một seed tiêu biểu: RSSI của A và B (có nhiễu), cell đang phục vụ dạng bậc thang, đánh dấu lúc handover | Thuật toán chuyển lúc nào, nhiễu làm RSSI nhảy ra sao |
| K1-b | Histogram vị trí x nơi xảy ra handover qua 200 seed, vạch đứng ở x = 30 m (trung điểm), mỗi tốc độ một màu | Thuật toán chuyển sớm hay muộn, phân tán nhiều hay ít |

## 1.2. Chạy K2 (dao động giữa vùng giao, một biên độ, tốc độ 2 m/s)

**Bảng chung (3 hàng: 3 thuật toán)**

| Thuật toán | Ping-pong (lần/phút) | Tổng handover (lần/phút) | Khoảng trống telemetry lớn nhất (ms) | Số khoảng trống > 500 ms | Gián đoạn (% thời gian) |
|---|---|---|---|---|---|
| RSSI | | | | | |
| SAW | | | | | |
| TOPSIS | | | | | |

**Đồ thị riêng cho từng thuật toán (mỗi thuật toán 2 hình)**

| Hình | Nội dung | Cho thấy |
|---|---|---|
| K2-a | Chuỗi thời gian một seed: vị trí x của UAV (dao động) và cell phục vụ dạng bậc thang trên cùng trục thời gian | Thấy tận mắt cell chuyển đi chuyển lại theo dao động |
| K2-b | Histogram số ping-pong qua 200 seed | Mức ping-pong điển hình và độ biến động |

## 1.3. Đồ thị so sánh chung cả 3 thuật toán (mỗi hình có 3 màu)

| Hình | Từ quỹ đạo | Trục x | Trục y | Cho thấy |
|---|---|---|---|---|
| S1 | K1 | Tốc độ | Lỗi mất kết nối (%), cột nhóm có thanh sai số | Thuật toán nào chịu tốc độ cao tốt hơn |
| S2 | K1 | Tốc độ | Thời gian handover (ms), đường | Thuật toán nào chuyển nhanh hơn |
| S3 | K1 | Thuật toán | Vị trí x chuyển cell, box plot 3 thuật toán cạnh nhau, vạch x = 30 m | Thuật toán nào chuyển gần điểm lý tưởng hơn |
| S4 | K1 | Tốc độ | Thông lượng và mất gói, cột nhóm | Chất lượng dịch vụ |
| S5 | K2 | Thuật toán | Ping-pong (lần/phút), 3 cột có thanh sai số | Thuật toán nào ổn định hơn |
| S6 | K2 | Thuật toán | Khoảng trống telemetry lớn nhất và số lần > 500 ms, cột nhóm | Ảnh hưởng đến điều khiển UAV |

Chỉ vẽ 2 hình cho mỗi lần đo: K1 vẽ S1 và S3, K2 vẽ S5 và K2-a (xem mục "Hình chính thức"). Các hình còn lại là tùy chọn, đưa vào phụ lục nếu cần.

## 1.4. Số lần chạy của phần 1

| Quỹ đạo | Cách tính | Số lần chạy |
|---|---|---|
| K1 | 3 thuật toán × 3 tốc độ × 200 seed | 1 800 |
| K2 | 3 thuật toán × 200 seed | 600 |

---

# PHẦN 2: QUÉT H VÀ TTT TÌM VÙNG AN TOÀN

Mỗi đồ thị vẽ cho cả ba thuật toán (ba màu), kèm một đường ngang đứt nét là ngưỡng bạn chọn. Mỗi giá trị chạy 200 seed.

## 2.1. Quét H (TTT = 0; H = 0, 1, 2, 3, 4, 5, 6 dB)

| Hình | Từ quỹ đạo | Trục x | Trục y | Mục đích |
|---|---|---|---|---|
| H1 | K1 | H | Lỗi mất kết nối (%), 3 ô nhỏ cho 3 tốc độ | Tìm **H_max** (H lớn quá thì chuyển muộn) |
| H2 | K1 | H | Vị trí x trung bình nơi chuyển cell, vẽ chồng đường lý thuyết x_H | Kiểm tra mô phỏng và thấy H đẩy điểm chuyển về phía biên |
| H3 | K2 | H | Ping-pong (lần/phút) | Tìm **H_min** (H nhỏ quá thì ping-pong) |
| H4 | K2 | H | Tổng handover (lần/phút) và khoảng trống telemetry lớn nhất | Cái giá của ping-pong, thấy handover giảm khi H tăng |

Đọc **H_min từ H3** và **H_max từ H1**: đoạn H nằm dưới ngưỡng ở cả hai hình là khoảng H an toàn của thuật toán đó.

**Số lần chạy:**

| Quỹ đạo | Cách tính | Số lần chạy |
|---|---|---|
| K1 | 3 thuật toán × 7 giá trị H × 3 tốc độ × 200 seed | 12 600 |
| K2 | 3 thuật toán × 7 giá trị H × 200 seed | 4 200 |

## 2.2. Quét TTT (H = 0; TTT = 0, 100, 200, 300, 400, 500 ms)

TTT chỉ lấy bội của 100 ms vì proxy đo mỗi 100 ms, và dừng ở 500 ms vì timeout là 500 ms.

| Hình | Từ quỹ đạo | Trục x | Trục y | Mục đích |
|---|---|---|---|---|
| T1 | K1 | TTT | Lỗi mất kết nối (%), 3 ô nhỏ cho 3 tốc độ | Tìm **TTT_max** |
| T2 | K1 | TTT | Thời gian handover (ms) và vị trí x chuyển cell | Thấy TTT làm chuyển chậm bao nhiêu |
| T3 | K2 | TTT | Ping-pong (lần/phút) | Tìm **TTT_min** |
| T4 | K2 | TTT | Tổng handover (lần/phút) và khoảng trống telemetry lớn nhất | Cái giá của ping-pong |

Cách đọc giống quét H.

**Số lần chạy:**

| Quỹ đạo | Cách tính | Số lần chạy |
|---|---|---|
| K1 | 3 thuật toán × 6 giá trị TTT × 3 tốc độ × 200 seed | 10 800 |
| K2 | 3 thuật toán × 6 giá trị TTT × 200 seed | 3 600 |

## 2.3. Heatmap H × TTT

**Bước 1. Chọn phạm vi lưới** từ kết quả quét riêng: H từ (H_min − 1 bước) đến (H_max + 1 bước), TTT tương tự. Ví dụ H ∈ [2, 4], TTT ∈ [100, 300] thì lưới chỉ có 9 ô.

**Bước 2. Chạy mọi ô** trên các file CSV, mỗi thuật toán riêng, 200 seed mỗi ô.

**Bước 3. Vẽ heatmap từng chỉ số** (mỗi thuật toán một bộ, trục ngang TTT, trục dọc H, màu càng đậm càng xấu):

| Heatmap | Lấy từ | Chỉ số |
|---|---|---|
| HM1 | K2 | Ping-pong (lần/phút) |
| HM2 | K1 | Lỗi mất kết nối (%) |
| HM3 (nếu có K3) | K3 | Skip (%) |

Với HM2 và HM3, mỗi ô lấy **giá trị xấu nhất qua các tốc độ**, vì vùng an toàn phải đạt ngưỡng ở mọi tốc độ. HM1 lấy giá trị của biên độ đã chọn.

**Bước 4. Heatmap vùng an toàn (hình quan trọng nhất).** Mỗi ô tô xanh nếu đạt **tất cả** ngưỡng cùng lúc (ping-pong ≤ ngưỡng, lỗi ≤ ngưỡng, skip ≤ ngưỡng), tô đỏ nếu không. Vẽ ba hình cạnh nhau, mỗi thuật toán một hình, cùng thang trục.

**Bước 5. Chọn điểm khuyến nghị:** đánh dấu ngôi sao tại ô nằm giữa vùng xanh, cách xa ranh giới xanh và đỏ. Đó là cặp (H, TTT) cho thuật toán đó.

## 2.4. Các đồ thị vẽ từ kết quả lưới

Sau khi chạy xong từng ô của lưới, vẽ **bốn nhóm đồ thị**. Nhóm 1 và nhóm 2 chính là các heatmap ở mục 2.3, ở đây tóm tắt lại cùng với hai nhóm còn lại.

**Dữ liệu cần có trước khi vẽ.** Mỗi dòng của bảng kết quả là một ô và một thuật toán, đã gộp qua 200 seed:

| Thuật toán | H | TTT | Ping-pong (K2) | Lỗi mất kết nối (K1, tốc độ xấu nhất) | Skip (K3, tốc độ xấu nhất) | Vùng an toàn? |
|---|---|---|---|---|---|---|

### Nhóm 1: heatmap từng chỉ số (mỗi thuật toán 3 hình)

Trục ngang là TTT, trục dọc là H, màu càng đậm càng xấu. Ghi số vào từng ô để dễ đọc.

| Hình | Lấy từ | Màu thể hiện | Cho thấy |
|---|---|---|---|
| Heatmap ping-pong | K2 | Lần/phút | Vùng H, TTT nhỏ bị ping-pong |
| Heatmap lỗi mất kết nối | K1 | % chuyến lỗi | Vùng H, TTT lớn bị chuyển muộn |
| Heatmap skip | K3 | % chuyến bị skip | Vùng H, TTT lớn bị nhảy cóc cell |

Ba hình này thường có hai vùng xấu nằm ở hai phía đối nhau, và giữa chúng là vùng an toàn.

### Nhóm 2: heatmap vùng an toàn (hình quan trọng nhất)

Mỗi ô tô xanh nếu đạt tất cả ngưỡng cùng lúc, đỏ nếu không (có thể thêm màu vàng cho ô sát ngưỡng). Vẽ **ba hình cạnh nhau, mỗi thuật toán một hình**, cùng thang trục. Đánh dấu ngôi sao ở điểm khuyến nghị. Có thể vẽ đường viền của ba mức ngưỡng (chặt, vừa, lỏng) lên cùng hình.

### Nhóm 3: so sánh ba thuật toán từ lưới

| Hình | Dạng | Cho thấy |
|---|---|---|
| Diện tích vùng an toàn | Cột, 3 cột (số ô xanh mỗi thuật toán) | Thuật toán nào có vùng an toàn rộng hơn, tức dễ chỉnh tham số và bền hơn |
| Đường đánh đổi | Chấm, trục ngang ping-pong, trục dọc lỗi mất kết nối, mỗi chấm một ô, 3 màu cho 3 thuật toán | Thuật toán nào nằm gần góc dưới bên trái hơn (ít cả hai lỗi) |
| Lát cắt theo H (TTT = 0) và theo TTT (H = 0) | Đường, lấy từ hàng và cột ngoài cùng của lưới | Xem lại xu hướng quét riêng, 3 thuật toán cùng hình |

Hình diện tích vùng an toàn là hình dễ kết luận nhất: thuật toán nào có nhiều ô xanh hơn thì ít nhạy với việc chọn H, TTT.

### Nhóm 4: kiểm tra điểm đã chọn

Sau khi chọn điểm khuyến nghị cho mỗi thuật toán, vẽ thêm:

| Hình | Cho thấy |
|---|---|
| Chuỗi thời gian của K2 ở điểm đã chọn so với H = 0, TTT = 0 | Cell phục vụ ổn định hơn nhiều so với lúc chưa dùng H, TTT |
| Cột so sánh chỉ số tại điểm đã chọn (ping-pong, lỗi, skip) | So sánh cuối cùng giữa ba thuật toán |

### Chỉ vẽ 2 hình cho lưới

Hai hình chính thức của lưới:

1. Heatmap vùng an toàn (3 thuật toán cạnh nhau).
2. Cột diện tích vùng an toàn.

Các hình còn lại của mục này (ba heatmap từng chỉ số, đường đánh đổi, nhóm 4) là tùy chọn. Ba heatmap từng chỉ số nên đưa vào phụ lục để người đọc thấy vùng an toàn được tạo ra từ đâu.

## 2.5. Chạy lại phần 1 với điểm đã chọn (Phần 3 trên Node-RED)

Sau khi có điểm khuyến nghị `★` từ Heatmap, chạy lại K1 (2, 5, 10 m/s) và K2 (2 m/s) với `H` và `TTT` đã chọn, mỗi trường hợp 200 seed, để có bảng so sánh cuối cùng giữa ba thuật toán khi đã dùng cấu hình tốt nhất (kèm 2 biểu đồ tóm tắt trên Node-RED: **Độ an toàn** với thanh sai số 95% nét đứt và **Độ trễ** với vạch Timeout proxy 500 ms nét đứt). Phần chạy với H = 0, TTT = 0 vẫn giữ lại làm mốc đối chứng.

---

## Lưu ý

- Nếu SAW và TOPSIS chỉ dùng RSSI làm tiêu chí thì quyết định của chúng gần như trùng với RSSI, và ba đường trên mọi đồ thị sẽ chồng lên nhau. Trong `sim_engine.js`, SAW và TOPSIS dùng 4 tiêu chí: **RSSI**, **thời gian lưu trú ước lượng (RT)**, **tải gateway (Load)** và **độ dốc RSSI theo thời gian**.
- Skip handover (K3) là tùy chọn bổ sung cho phần 2; khi có K3 sẽ vẽ theo H và TTT giống lỗi mất kết nối và là điều kiện thứ ba trong heatmap vùng an toàn.
- Vì K2 chỉ chạy ở một biên độ cố định (`±5 m` quanh `x = 30 m`) nên kết luận về ping-pong chỉ đúng cho biên độ đó. Hãy ghi rõ giá trị biên độ trong báo cáo và nêu đây là một hạn chế.
