# So sánh tám phương pháp chọn Gateway trên benchmark hàng đợi PBL3

**Chọn Reward v1.1 tức thời làm phương pháp tham chiếu cho quyết định ngoại tuyến.** Trên 300 lượt mới, phương pháp này có tổng thưởng chiết khấu trung bình cao nhất, 1,748457, và chỉ có 12 lần ping-pong. MDP v1.2 rút gọn đạt reward trung bình cao nhất, 0,534680, với 187 lần ping-pong. Khi cần ưu tiên tránh chuyển đi rồi quay lại, **SAW + Hysteresis + TTT** có reward cao nhất trong ba phương pháp quan sát được 0 ping-pong. MDP v1.1 tiếp tục là đối tượng nghiên cứu tuần tự. Nghiên cứu hiện tại chưa đủ bằng chứng để ưu tiên dùng MDP cho handover. [Kết quả từng lượt](research/stage_05_7/algorithm_comparison.csv) · [Khoảng tin cậy và các phép so ghép cặp](research/stage_05_7/statistical_analysis.json)

## 1. Phương pháp và điều kiện so sánh

| Phương pháp | Quy tắc quyết định trên một mẫu 0,5 s |
| --- | --- |
| RSSI | Chọn RSSI lớn nhất trong số các trạm trong phủ. |
| RSSI + H/TTT | Giữ tuyến ít nhất 3 s khi còn khả dụng. Sau đó, cùng ứng viên phải hơn hoặc bằng 5 dB liên tục trong ít nhất 1 s. |
| SAW | Chọn điểm SAW liên tục lớn nhất theo (20), bao gồm RSSI, RT ước lượng và 1−q/Q, mỗi thành phần trọng số 1/3. |
| SAW + H/TTT | Cùng ứng viên phải có điểm cao hơn hiện tại ít nhất 0,05 liên tục trong 1 s. Dùng ngưỡng thử đã công bố ở GĐ5, thời gian giữ tối thiểu riêng bằng 0. |
| MDP v1.1 | Tra policy lưu trữ theo (g,k_A,k_B,k_C). Thiếu hàng thì chọn theo reward tức thời. |
| MDP v1.2 rút gọn | Tra bảng đã chốt ở ngưỡng 8 mẫu từ 3 lượt, dùng thêm hướng và cờ tải cao của trạm đại diện. Khi thiếu hàng, tra v1.1 rồi tới reward tức thời. |
| MDP v1.2 chi tiết | Tra bảng đã chốt ở ngưỡng 20 mẫu từ 6 lượt, dùng thêm hướng và dải hàng đợi của cả ba trạm. Trình tự dự phòng giống bản rút gọn. |
| Reward v1.1 tức thời | Chọn hành động khả dụng có r(s,a) lớn nhất, có tính chi phí đổi tuyến. Điểm chất lượng được rời rạc hóa như MDP. |

Mọi phương pháp bắt đầu ở NONE. Nếu cả ba ngoài phủ thì chọn NONE. Hai phương pháp H/TTT bỏ chờ khi tuyến hiện tại hết khả dụng. TTT tính từ mẫu đầu ứng viên thỏa ngưỡng, đặt lại khi ứng viên đổi hoặc điều kiện mất. Các bộ chọn theo điểm và reward ưu tiên trạm hiện tại khi hòa, sau đó theo A/B/C. Các bảng MDP dùng đúng hành động đã lưu. Một handover là lần đổi giữa hai Gateway khác nhau trong mô phỏng. Ping-pong là quay về trạm trước qua hai lần đổi liên tiếp cách nhau ≤5 s, chuỗi bị ngắt bởi NONE. [Đặc tả GĐ5](STAGE_05_REPORT.md) · [Mã thực nghiệm](../scripts/compare_algorithms.py)

Năm họ quỹ đạo × ba chế độ tải × 20 lượt tạo 300 cặp điều kiện so sánh. Cùng lượt sử dụng cùng seed, quỹ đạo, vận tốc, che khuất, tốc độ phục vụ, lượng đến ngoại sinh từng bước và q ban đầu. Khi chọn Gateway i, hàng đợi của i nhận thêm 24 khung theo bộ sinh đã công bố. Vì thế diễn biến q sau khi các quyết định khác nhau là **kết quả** của policy. Mỗi phương pháp được chấm ở 18.943 bước, có 18.510 bước có kết nối và 433 bước NONE. Dòng cuối mỗi quỹ đạo cung cấp điểm kết thúc cửa sổ. [Manifest, tham số và policy đóng băng](research/stage_05_7/experiment_manifest.json)

## 2. Reward, chuyển giao và dự phòng

Reward ở bước chọn Gateway a bằng (2kₐ−1)/6 trừ 0,1 khi đổi giữa hai Gateway. Bước NONE nhận −1. Reward trung bình và J = Σₜ 0,8ᵗrₜ được tính riêng trong từng lượt, sau đó lấy trung bình với trọng số các lượt bằng nhau. Handover và ping-pong trong bảng là tổng trên 300 lượt. Một bước dự phòng là bước MDP không tra được chính bảng của phiên bản đang thử. Việc giải quyết đồng điểm, hết phủ hoặc chuyển khẩn ở các bộ chọn theo điểm thuộc logic chính của chúng.

| Phương pháp | Reward TB | Trung vị reward | SD reward | J chiết khấu TB | Handover | Ping-pong | Dự phòng / tổng bước |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RSSI | 0,503718 | 0,5256 | 0,1057 | 1,685915 | 516 | 0 | 0/18943 |
| RSSI + H/TTT | 0,472365 | 0,4790 | 0,0969 | 1,653329 | 480 | 0 | 0/18943 |
| SAW | 0,531624 | 0,5575 | 0,1100 | 1,745742 | 636 | 55 | 0/18943 |
| SAW + H/TTT | 0,519615 | 0,5436 | 0,1099 | 1,709565 | 546 | 0 | 0/18943 |
| MDP v1.1 | 0,534018 | 0,5605 | 0,1112 | 1,747887 | 653 | 71 | 6/18943 |
| v1.2 rút gọn | 0,534680 | 0,5604 | 0,1121 | 1,747714 | 789 | 187 | 646/18943 |
| v1.2 chi tiết | 0,534018 | 0,5605 | 0,1112 | 1,747887 | 653 | 71 | 8753/18943 |
| Reward tức thời | 0,534078 | 0,5605 | 0,1117 | 1,748457 | 572 | 12 | 0/18943 |

Bản rút gọn dự phòng 640 bước sang v1.1 và 6 bước tới reward tức thời. Bản chi tiết lần lượt là 8.747 và 6 bước. Bản chi tiết và v1.1 có các kết quả hành vi trùng nhau theo lượt. Điều này phù hợp với việc policy chi tiết đã đóng băng không chọn khác mốc trong các trạng thái được giải ở nghiên cứu trước. Số bước dự phòng phụ thuộc độ phủ bảng, nên tự nó chưa cho biết chất lượng đường truyền. [Phân tích độ phủ của v1.2](MDP_V1_2_RESEARCH.md)

### Các chênh lệch đáng chú ý

Các khoảng dưới đây là khoảng tin cậy phân vị 95% của **chênh lệch trung bình theo lượt**, bootstrap ghép cặp 10.000 lần, lấy lại nguyên lượt trong từng nhóm đường bay × tải. Tất cả tám phương pháp dùng chung lượt lấy mẫu lại. JSON có trung bình, trung vị, SD mẫu và khoảng cho cả 28 cặp. Khoảng chưa hiệu chỉnh đa so sánh. Không có ngưỡng lợi ích thực tiễn tối thiểu đã được hiệu chuẩn.

| Chênh lệch (phương pháp đầu trừ phương pháp sau) | Reward TB [95%] | J chiết khấu [95%] | Ping-pong/lượt [95%] |
| --- | --- | --- | --- |
| Tức thời − MDP v1.1 | +0,000060 [−0,000299; +0,000406] | +0,000570 [+0,000173; +0,001069] | −0,197 [−0,273; −0,127] |
| Tức thời − v1.2 rút gọn | −0,000601 [−0,001450; +0,000183] | +0,000742 [+0,000310; +0,001293] | −0,583 [−0,707; −0,467] |
| Tức thời − SAW + H/TTT | +0,014464 [+0,013027; +0,015941] | +0,038892 [+0,032231; +0,045771] | +0,040 [+0,020; +0,060] |
| MDP v1.1 − SAW + H/TTT | +0,014404 [+0,013024; +0,015799] | +0,038322 [+0,031655; +0,045196] | +0,237 [+0,160; +0,317] |

MDP hơn SAW + H/TTT về thưởng trong bộ sinh này. Khi so với quy tắc tức thời cũng dùng chính reward v1.1, lợi thế về reward trung bình chưa được xác lập và giá trị J quan sát còn nghiêng nhẹ về quy tắc tức thời. Độ lớn của chênh lệch J chỉ ở mức phần nghìn điểm. Cả so sánh với phương pháp đơn giản cùng mục tiêu và so sánh với phương pháp ưu tiên ổn định đều cần thiết cho bài báo.

![Trung bình và khoảng tin cậy cho reward, J và ping-pong](research/stage_05_7/reward_stability.png)

## 3. Chất lượng liên kết và Gateway Load

RSSI và nhãn LoS/NLoS do hình học và mô hình log-distance sinh ra, với suy hao bổ sung giả định 0/15 dB. RT là thời gian dự báo đến biên phủ theo vận tốc ngang, đơn vị giây. SAW là điểm liên tục, k=3 là mức rời rạc cao nhất. Các chỉ số liên kết và q/Q trạm chọn được tính trước khi cập nhật queue, trên bước có kết nối, rồi trung bình đều theo lượt. Tải cả ba trạm lấy trung bình q/512 của cả ba ở mọi bước, kể cả NONE.

| Phương pháp | RSSI dBm | RT ước lượng s | SAW | NLoS % | Mức k=3 % | q/Q trạm chọn | q/Q cả ba |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RSSI | -70,76 | 13,95 | 0,53106 | 7,87 | 24,55 | 0,53724 | 0,38554 |
| RSSI + H/TTT | -70,97 | 12,72 | 0,50154 | 8,26 | 21,42 | 0,54436 | 0,38687 |
| SAW | -71,03 | 15,25 | 0,55481 | 8,45 | 27,85 | 0,52641 | 0,38263 |
| SAW + H/TTT | -70,85 | 14,62 | 0,54454 | 8,06 | 26,38 | 0,52745 | 0,38381 |
| MDP v1.1 | -70,99 | 15,08 | 0,55485 | 8,32 | 28,53 | 0,51800 | 0,38207 |
| v1.2 rút gọn | -71,00 | 15,00 | 0,55496 | 8,32 | 28,89 | 0,51289 | 0,38118 |
| v1.2 chi tiết | -70,99 | 15,08 | 0,55485 | 8,32 | 28,53 | 0,51800 | 0,38207 |
| Reward tức thời | -70,99 | 15,09 | 0,55486 | 8,32 | 28,44 | 0,51874 | 0,38218 |

RSSI thuần cho công suất lớn nhất và tỷ lệ NLoS thấp nhất. SAW thuần cho RT ước lượng trung bình dài nhất. Bản rút gọn có tải trung bình thấp nhất, điểm SAW và tỷ lệ k=3 cao nhất trong bảng. Chênh lệch điểm SAW giữa một số phương pháp nhỏ ở chữ số thập phân thứ tư. Việc đạt mức trung bình cao nhất chỉ mô tả thứ hạng của mẫu.

**PLR, RTT, throughput và telemetry gap đều chưa đo.** CSV hàng đợi thiếu tập ID gói gửi/nhận ghép được cho (17), cặp thời điểm gửi/trả lời probe cho (9)–(10), byte nhận và cửa sổ cho (19), cùng hai dấu thời gian ở đầu nhận để tính (18). Số bước NONE và thời gian giữ tuyến chỉ là trạng thái lựa chọn trong mô hình.

## 4. Thời gian giữ kết nối và chi phí tính toán

Một đoạn kết nối bắt đầu khi chọn Gateway và kết thúc khi đổi sang Gateway khác, sang NONE hoặc hết lượt. Độ dài quan sát bằng số bước liên tiếp nhân 0,5 s. Có 240 đoạn cuối bị kiểm duyệt phải ở **mỗi** phương pháp. Biểu đồ và phân vị gộp mọi đoạn với độ dài quan sát, vì vậy là phân phối trong cửa sổ thử. Cột trung bình theo lượt cho mỗi lượt cùng trọng số. CSV lưu cả danh sách thời lượng và cờ kiểm duyệt để có thể đổi cách phân tích.

| Phương pháp | Số đoạn | P25 / P50 / P95 đoạn (s) | Độ dài TB theo lượt (s) | CPU µs/quyết định | Bảng policy (byte) | Đỉnh cấp phát tạm TB (byte) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| RSSI | 816 | 6,88 / 11,00 / 21,50 | 11,17 | 1,29 | 0 | 320 |
| RSSI + H/TTT | 780 | 7,00 / 11,50 / 22,00 | 11,48 | 1,42 | 0 | 320 |
| SAW | 936 | 5,00 / 9,50 / 20,50 | 9,75 | 1,65 | 0 | 320 |
| SAW + H/TTT | 846 | 6,50 / 10,50 / 21,00 | 10,67 | 1,82 | 0 | 320 |
| MDP v1.1 | 953 | 5,00 / 9,00 / 20,50 | 9,81 | 2,25 | 17981 | 600 |
| v1.2 rút gọn | 1089 | 2,50 / 7,50 / 20,00 | 9,01 | 6,12 | 36083 | 752 |
| v1.2 chi tiết | 953 | 5,00 / 9,00 / 20,50 | 9,81 | 6,17 | 70351 | 752 |
| Reward tức thời | 872 | 6,50 / 10,00 / 21,00 | 10,39 | 3,27 | 0 | 600 |

RSSI + H/TTT cho ít handover nhất và giữ tuyến lâu nhất theo trung vị quan sát. RSSI thuần dùng ít CPU nhất trong lần đo Python này. Đã xoay thứ tự tám phương pháp giữa các lượt và đo thời gian CPU luồng quanh phần chọn hành động, bao gồm tạo đặc trưng cần thiết và gọi đồng hồ. Hình học, sinh RSSI/RT, cập nhật queue và ghi log nằm ngoài cửa sổ đo. Bản rút gọn dùng bộ mã hóa chung của v1.2 rồi lấy sáu trường đầu. Chi phí trình thông dịch và cách hiện thực có thể đổi thứ hạng CPU khi chuyển ngôn ngữ.

Bộ nhớ bảng là kích thước sâu của các bảng tra cần cho một phương pháp, gồm bảng v1.1 khi dùng dự phòng, khử trùng đối tượng theo định danh. Số 0 nghĩa là không cần giữ bảng policy đã học. Cột cuối lấy đỉnh tăng cấp phát Python trong một lần quyết định, lấy cực đại trong lượt đầu của từng nhóm rồi trung bình 15 nhóm. Hai phép đo có phạm vi khác nhau. Chi phí huấn luyện, bộ nhớ toàn tiến trình và độ trễ trên UAV chưa được đo trong giai đoạn này. [Chi phí giải ngoại tuyến đã đo ở v1.2](MDP_V1_2_RESEARCH.md)

![Phân phối tích lũy thời lượng kết nối quan sát](research/stage_05_7/connection_duration.png)

## 5. Ảnh hưởng của kịch bản

Mỗi hàng có 20 lượt mới. Các cột Δ lấy phương pháp tương ứng trừ phương pháp tức thời trong cùng lượt. JSON chứa kết quả của cả tám phương pháp cho từng nhóm, cùng khoảng 95% của bốn chênh lệch chính so với tức thời. Phân tích nhóm mang tính thăm dò.

| Đường bay / tải | Reward tức thời | Δ reward v1.1 | Δ reward rút gọn | Δ reward SAW + H/TTT | Ping-pong v1.1 / rút gọn / tức thời |
| --- | ---: | ---: | ---: | ---: | ---: |
| ab/bursts | 0,5958 | 0,0000 | 0,0003 | -0,0167 | 0,00 / 0,30 / 0,00 |
| ab/staggered | 0,5956 | 0,0000 | 0,0067 | -0,0170 | 0,00 / 1,15 / 0,00 |
| ab/steady | 0,5752 | 0,0000 | -0,0000 | -0,0159 | 0,00 / 0,30 / 0,00 |
| bc/bursts | 0,6380 | 0,0000 | 0,0002 | -0,0229 | 0,00 / 0,60 / 0,00 |
| bc/staggered | 0,5991 | 0,0000 | -0,0006 | -0,0208 | 0,00 / 0,60 / 0,00 |
| bc/steady | 0,5542 | 0,0000 | -0,0001 | -0,0245 | 0,00 / 0,10 / 0,00 |
| ca/bursts | 0,6354 | -0,0015 | -0,0009 | -0,0162 | 0,65 / 1,30 / 0,00 |
| ca/staggered | 0,6043 | -0,0020 | 0,0012 | -0,0182 | 0,50 / 1,60 / 0,15 |
| ca/steady | 0,6080 | -0,0003 | -0,0005 | -0,0180 | 0,80 / 1,35 / 0,00 |
| north/bursts | 0,4712 | 0,0000 | 0,0000 | 0,0000 | 0,00 / 0,00 / 0,00 |
| north/staggered | 0,4920 | 0,0000 | 0,0000 | 0,0000 | 0,00 / 0,00 / 0,00 |
| north/steady | 0,4373 | 0,0000 | 0,0000 | 0,0000 | 0,00 / 0,00 / 0,00 |
| outage/bursts | 0,4140 | 0,0011 | 0,0014 | -0,0142 | 0,50 / 0,60 / 0,00 |
| outage/staggered | 0,4229 | 0,0014 | 0,0013 | -0,0164 | 0,60 / 0,75 / 0,15 |
| outage/steady | 0,3683 | 0,0004 | -0,0000 | -0,0161 | 0,50 / 0,70 / 0,30 |

Ở tuyến phía bắc, cả tám phương pháp đạt cùng reward trong cả ba chế độ tải. Ở AB với tải lệch pha, bản rút gọn tăng khoảng 0,0068 điểm so với tức thời và tạo trung bình 1,15 ping-pong/lượt, trong khi tức thời có 0. Ở CA với tải lệch pha, bản rút gọn có 1,60 ping-pong/lượt so với 0,15 của tức thời. Trên tuyến có đoạn ngoài phủ, nhiều chênh lệch reward giữa các MDP và tức thời nhỏ dù tần suất đổi qua lại vẫn khác. Một chuyến A → B thành công do đó chưa phân biệt được hiệu quả của các thuật toán.

## 6. Quyết định cho nghiên cứu

- **Mốc quyết định tổng thể:** chọn Reward tức thời cho benchmark cùng mục tiêu v1.1. Phương pháp có J cao nhất, reward trung bình sát đầu bảng, ít ping-pong hơn cả ba MDP và không cần học bảng. Đây là lựa chọn theo sự đánh đổi quan sát được. Chưa có bằng chứng về một phương pháp tốt nhất cho mọi mục tiêu.
- **Khi ưu tiên ổn định:** giữ SAW + H/TTT làm đối chứng đa tiêu chí có 0 ping-pong quan sát và reward cao nhất trong nhóm đạt 0. RSSI + H/TTT thích hợp làm mốc ít lần đổi tuyến nhất. RSSI thuần thích hợp làm mốc cường độ tín hiệu và chi phí xử lý thấp.
- **Vai trò MDP:** giữ v1.1 làm mốc nghiên cứu tuần tự, v1.2 rút gọn cho nghiên cứu dự báo đã được đánh giá bằng Brier và v1.2 chi tiết để chẩn đoán gộp trạng thái. GĐ5.7 đánh giá quyết định. Brier tốt hơn ở thí nghiệm trước chưa tạo ra lợi ích handover đủ lớn trong đợt này.
- **Có thể đưa vào bài báo:** giao thức ghép cặp, mức sử dụng dự phòng, phân phối thời gian giữ tuyến, hiệu ứng và khoảng bất định theo kịch bản. Nêu rõ reward đánh giá có cấu trúc giống mục tiêu của MDP và của quy tắc tức thời. Tần suất năm họ đường bay và ba kiểu tải là thiết kế của nhóm. Tham số H/TTT chưa hiệu chuẩn. Tính khái quát sang họ đường bay khác, mạng có dữ liệu thiếu, giao dịch handover có ACK hoặc RF thực còn cần bằng chứng độc lập.
