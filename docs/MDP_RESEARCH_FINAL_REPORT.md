# Báo cáo hoàn thiện nghiên cứu MDP · Giai đoạn 5

**Ngày nghiệm thu** 11/12/2026

**Đề tài** Thiết kế và mô phỏng hệ thống mở rộng vùng kết nối UAV bằng cơ chế chuyển giao giữa nhiều Gateway sử dụng PX4.

Công việc thuộc phân hệ truyền thông phục vụ quan trắc môi trường diện rộng bằng UAV. Benchmark chạy ngoại tuyến trên mạng tổng hợp A/B/C, dùng hình học của `map_PBL3.sdf`. Giai đoạn 6 tạm hoãn. Kiến trúc, map, cấu hình chạy và công thức v1.1 được giữ nguyên.

**Kết quả chính.** Tập xây dựng có 350 cặp trạng thái–hành động được quan sát, đủ giải 157/256 trạng thái theo điều kiện khép kín. Cả chín bộ tham số hội tụ trên mô hình tần suất đã học. Tập chọn giữ bộ ban đầu. Trên 100 lượt đánh giá độc lập, chênh điểm thưởng của MDP so với lựa chọn tức thời là −0,001280 điểm/bước, với khoảng bootstrap 95% [−0,003170, +0,000301]. Kết quả chưa cho thấy MDP có lợi thế trong benchmark này. [Kết quả và độ phủ](../out/mdp_research_20261211/results.json)

## 1. Tham số và phạm vi áp dụng

| Nhóm | Giá trị và quy ước |
| --- | --- |
| Vùng phủ và tín hiệu | R = 40 m theo khoảng cách ngang. RSSI dùng khoảng cách 3D, p₀ = −40 dBm, n = 2, d₀ = 1 m, shadowing bằng 0, suy hao bổ sung LoS/NLoS bằng 0/15 dB. |
| RT và Gateway Load | RT ước lượng theo nghiệm giao biên với vận tốc ngang hiện tại, công thức (6). Tải là q/Q với Q = 512 khung lệnh tổng hợp. |
| SAW và rời rạc hóa | RSSI [−90, −40] dBm, RT [0, 10] s, tải dùng 1 − q/Q. Ba trọng số đều bằng 1/3. k ở mức 0 khi xác nhận ngoài phủ, 1–3 theo công thức (21) khi có đủ metric. |
| MDP | (g, k_A, k_B, k_C). Lựa chọn chỉ gồm các Gateway đang khả dụng, hoặc NONE khi cả ba ngoài phủ. 256 trạng thái và 580 cặp trạng thái–hành động tối đa. Thưởng theo (23), xác suất theo tần suất (25), giải theo Bellman (27). |
| Bộ benchmark ban đầu | γ = 0,8, λ_HO = 0,1, λ_loss = 1,0, tolerance = 10⁻⁶, tối đa 10.000 vòng. Các giá trị này phục vụ benchmark tổng hợp, chưa được hiệu chuẩn. |
| Độ nhạy một yếu tố | Giữ các giá trị còn lại ở bộ ban đầu. Mức bổ sung của γ là 0,6/0,9/0,95, của λ_HO là 0/0,2/0,4, của λ_loss là 0,5/2,0. Đây là lưới khảo sát của đợt này vì yêu cầu cung cấp một bộ tham số ban đầu. Chưa khảo sát tương tác giữa các tham số. |

Nguồn toán học là `PBL3_Giai_doan_2_Cong_thuc_thong_nhat_v1_1_MDP.docx`, gồm các công thức (1)–(8), (20)–(27). Nguồn cấu hình và mã ở các liên kết sau. [Vùng phủ](../config/zones.json) · [Proxy](../config/proxy.json) · [Solver](../scripts/mdp_handover.py) · [Đối chiếu v1.1 ở Giai đoạn 5](STAGE_05_REPORT.md)

## 2. Nguồn dữ liệu và cách tách tập

- **Mạng tổng hợp dùng cho MDP.** Có 500 lượt độc lập, seed gốc `20261211`, mỗi lượt có seed riêng. Năm họ quỹ đạo gồm A–B, B–C, C–A qua vùng giao, đoạn phía bắc có che khuất và ca ra ngoài phủ. Mỗi họ chia 60 lượt xây dựng, 20 lượt chọn, 20 lượt đánh giá. Các tệp ghi vị trí và quyết định ở nhịp 0,5 s. Đường bay là đoạn thẳng liên tục với vận tốc từng đoạn, đảo hướng theo seed và có dịch chuyển nhỏ để đổi điều kiện hình học. Đã kiểm tra giao vật cản dọc cả đoạn bay. Sau đoạn giao ba vùng, quỹ đạo C–A đi tiếp về phía C để thu diễn biến ra khỏi vùng giao.
- **Hàng đợi tổng hợp có phụ thuộc vào lựa chọn.** Mỗi Gateway có q ban đầu trong [0,512] và mức phục vụ 48–76 khung/bước. Tải nền là số nguyên 0–31 cộng 62 ở 9 bước đầu của chu kỳ 24 bước hoặc cộng 12 ở phần còn lại, với pha riêng theo Gateway. Lựa chọn tài nguyên làm tăng 24 khung tại Gateway được chọn. Cập nhật q bằng cách cộng tải, trừ phục vụ rồi giới hạn trong [0,512]. Đây là cơ chế sinh tải của benchmark. Mỗi policy được chạy lại với cùng quỹ đạo, q ban đầu và tải nền theo seed. Quá trình cập nhật q được tính lại theo hành động của policy đó.
- **Dữ liệu khám phá.** Bộ thu bốc đều giữa các hành động khả dụng ở từng bước, ghi hành động đã thực hiện và đặt `g(t+1)=a(t)`. Đây là giả thiết chuyển được thực hiện ngay và thành công trong simulator ngoại tuyến. Tập xây dựng ban đầu có 18.950 chuyển tiếp và 316 cặp quan sát nhưng tập khép kín rỗng. Trên 32 lượt nguồn thuộc riêng tập xây dựng, công cụ chạy thêm 68 can thiệp một bước cho 34 cặp còn thiếu. Mỗi can thiệp khởi đầu từ snapshot fit, giữ pose, tải ngoại sinh và q ở thời điểm nguồn, thực thi hành động rồi ghi kết quả cập nhật. Mỗi cặp lấy tối đa tám lượt nguồn khác nhau nếu có. Các chuyển tiếp thêm có mã lượt riêng và cột `source_run,source_step`. Mỗi hàng xác suất dùng đúng tần suất quan sát, kể cả hàng chỉ có một mẫu. Can thiệp bổ sung phụ thuộc vào điều kiện được lấy mẫu trong tập fit và cần được tính đến khi diễn giải.
- **Dữ liệu hình học.** ULog SITL lịch sử `18_02_56.ulg` cung cấp pose ước lượng và pose ground truth Gazebo để đối chiếu LoS/NLoS. ULog chỉ dùng cho phần hình học. Bộ 100 quỹ đạo tổng hợp đánh giá dùng chung nhãn che khuất động trong mô hình mạng, đồng thời ghi lại pose để kiểm tra hình học bằng phép giao mặt hộp đối lập với phép cắt đoạn. Các bản ghi SAW thụ động và fixture UDP Giai đoạn 5.5 được giữ để đối chiếu vai trò bằng chứng.

Việc phân tập thực hiện trước khi sinh quan sát. Policy chỉ học từ tập xây dựng. Lưới tham số chỉ được xếp hạng trên tập chọn. Tập đánh giá được sinh và chạy sau khi ghi tham số và policy đã chọn. Các can thiệp dùng snapshot liên quan nhau của tập xây dựng nên 68 can thiệp này nằm ngoài mẫu số 500 lượt độc lập của tỷ lệ 60/20/20. [Manifest các lượt](../out/mdp_research_20261211/manifest.json) · [Trace can thiệp](../out/mdp_research_20261211/observations_fit_interventions.csv)

## 3. Độ phủ, chất lượng dữ liệu và giả thiết Markov

| Tập | Lượt / can thiệp | Chuyển tiếp hợp lệ | Trạng thái quan sát | Cặp trạng thái–hành động |
| --- | ---: | ---: | ---: | ---: |
| Xây dựng trước can thiệp | 300 | 18.950 | 154 | 316 |
| Can thiệp trong tập xây dựng | 68 | 68 | 50 | 34 |
| Xây dựng sau ghép | 300 + 68 | 19.018 | 157 | 350 |
| Chọn tham số | 100 | 6.321 | 141 | 250, trong đó 246 có trong fit |
| Đánh giá | 100 | 6.053 | 138 | 247, trong đó 244 có trong fit |

Kiểm tra tất cả lượt cho thấy timestamp tăng theo bước, q nằm trong [0,512], hành động khả dụng tại thời điểm lấy mẫu và Gateway phục vụ ở bước sau khớp hành động đã thực hiện. Tập xây dựng sau ghép có 19.386 dòng, gồm 368 dòng cuối lượt. Các dòng cuối giữ pose và mức chất lượng, để trống hành động và bị loại khi đếm chuyển tiếp. Các dòng còn lại đủ trạng thái và nhãn hành động. Kiểm tra căn cước lượt và seed xác nhận các tập tách biệt. [Kiểm tra dữ liệu](../out/mdp_research_20261211/validation.json)

- **Phủ mô hình.** 157 trạng thái giải được và có đủ các hành động khả dụng. 99 trạng thái chưa xuất hiện trong fit. Trong phần đã quan sát, còn 0 trạng thái thiếu hành động và 0 trạng thái bị loại vì successor ngoài tập khép kín. Tổng cộng 350/580 cặp lý thuyết có số đếm. Ma trận thưa có 954 cạnh quan sát. Một hàng có từ 1 đến 3.426 mẫu, trung vị 5. Có 65/350 hàng chỉ có một mẫu và 157/350 hàng có dưới năm mẫu. Vì vậy, trạng thái có quyết định vẫn có thể dựa vào tần suất rất ít mẫu.
- **Chuyển tiếp ngoài tập học.** Trong 6.053 bước khám phá ở tập đánh giá, 6.049 thuộc một cặp đã quan sát khi fit và 5.959 có cả successor đã gặp trong đúng hàng. Có 4 bước gặp cặp mới và 90 bước gặp successor mới của cặp đã biết. 136/138 trạng thái khám phá ở tập đánh giá tra được policy. Số liệu khám phá và số liệu rollout policy thuộc hai quy trình riêng.
- **Tính Markov.** Chẩn đoán theo xu hướng tăng/giảm tổng các mức chất lượng bước trước chưa có cặp nào đạt ngưỡng 30 bước và 5 lượt ở mỗi phía. Chẩn đoán bổ sung theo chuyển động hướng vào/ra khỏi Gateway được chọn có sáu cặp đạt ngưỡng. Khoảng cách biến thiên toàn phần của phân phối successor là 0,060–0,123. Ví dụ với `(C,0,0,2), C`, hai nhóm có 318 và 223 bước từ 40 và 35 lượt, khoảng cách 0,123. Đây là phân tích thăm dò, chưa kiểm định suy luận và còn khác biệt thành phần quỹ đạo. Trạng thái 256 tổ hợp giữ k và Gateway đang phục vụ, còn phương chuyển động, q chi tiết, chu kỳ tải và lịch sử bị nén. Khép kín trên dữ liệu fit cho phép giải bài toán số. Mức độ đủ của biểu diễn trạng thái vẫn cần kiểm chứng trên lượt mới. [Mô hình và trạng thái](../out/mdp_research_20261211/fit_transition_model.json) · [Chẩn đoán Markov](../out/mdp_research_20261211/markov_diagnostic.json)

## 4. Hội tụ, độ nhạy và đánh giá trên tập giữ lại

Value Iteration bắt đầu từ V = 0. Mỗi vòng lặp cập nhật đồng bộ. Điều kiện dừng là Δ = ‖Vₖ − Vₖ₋₁‖∞ ≤ 10⁻⁶. Sau dừng, công cụ tính lại residual r = ‖TV − V‖∞ và cận sai số ‖V* − V‖∞ ≤ r/(1−γ) theo toán tử Bellman của mô hình tần suất đã fit. Cận này đo sai số giải số trong mô hình, còn sai số ước lượng phân phối và sai số trạng thái cần đánh giá riêng. Khi chạm giới hạn vòng lặp, solver báo thất bại và không xuất policy như thể đã hội tụ.

| γ | λ_HO | λ_loss | Vòng | Residual Bellman | Cận sai số value | Quyết định khác bộ đầu /157 | Điểm trên tập chọn |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **0,80** | **0,10** | **1,00** | **63** | **6,54×10⁻⁷** | **3,27×10⁻⁶** | **0** | **0,553502** |
| 0,60 | 0,10 | 1,00 | 28 | 5,12×10⁻⁷ | 1,28×10⁻⁶ | 8 | 0,553479 |
| 0,90 | 0,10 | 1,00 | 131 | 8,44×10⁻⁷ | 8,44×10⁻⁶ | 7 | 0,552219 |
| 0,95 | 0,10 | 1,00 | 267 | 9,40×10⁻⁷ | 1,88×10⁻⁵ | 16 | 0,551821 |
| 0,80 | 0,00 | 1,00 | 63 | 6,54×10⁻⁷ | 3,27×10⁻⁶ | 11 | 0,552293 |
| 0,80 | 0,20 | 1,00 | 63 | 6,54×10⁻⁷ | 3,27×10⁻⁶ | 3 | 0,553276 |
| 0,80 | 0,40 | 1,00 | 63 | 6,54×10⁻⁷ | 3,27×10⁻⁶ | 10 | 0,553261 |
| 0,80 | 0,10 | 0,50 | 63 | 6,54×10⁻⁷ | 3,27×10⁻⁶ | 0 | 0,553502 |
| 0,80 | 0,10 | 2,00 | 63 | 6,54×10⁻⁷ | 3,27×10⁻⁶ | 0 | 0,553502 |

Tập chọn dùng cùng hàm thưởng tham chiếu với λ_HO = 0,1, λ_loss = 1,0 để tính trung bình không chiết khấu mỗi lượt, rồi lấy trung bình đều giữa các lượt. Mọi bộ tham số có cùng tiêu chí. Khi bằng điểm, ưu tiên bộ ban đầu. Bộ ban đầu được giữ lại. Hai mức λ_loss bổ sung làm thay giá trị V nhưng giữ nguyên quyết định trong lưới thử. Thời điểm ngoài phủ của benchmark do đường đi quyết định, còn điểm khi có dịch vụ và tải phụ thuộc lựa chọn. [Lưới tham số và chẩn đoán solver](../out/mdp_research_20261211/selection.json)

| Chính sách trên 100 lượt đánh giá | Điểm thưởng tham chiếu | Bước không có vùng phủ | Đổi giữa hai Gateway | Ping-pong trong 5 s | Bước cần dự phòng |
| --- | ---: | ---: | ---: | ---: | ---: |
| MDP đã chọn, trùng bộ ban đầu | 0,549780 | 141/6.053 | 209 | 19 | 4/6.053 |
| Chọn tức thời theo thưởng v1.1 | 0,551060 | 141/6.053 | 192 | 5 | 0 |

Ở bốn bước ngoài miền policy, rollout dùng cách chọn tức thời và đếm riêng. Đổi tuyến đếm khi cả hai đầu là Gateway khác nhau. Ping-pong là hai lần đổi kế tiếp quay lại Gateway trước trong 5 s, ngắt chuỗi khi qua NONE. Cách chọn tức thời là mốc chẩn đoán benchmark. Hai đối chứng RSSI và SAW + Hysteresis + TTT của hệ thống vẫn nằm trong phạm vi so sánh tiếp theo, chưa được chấm điểm ở lượt này. Bootstrap ghép cặp theo lượt, phân tầng theo họ đường bay và lặp 2.000 lần. Khoảng 95% của chênh lệch điểm chứa 0. Số lần chuyển và ping-pong cao hơn quan sát được thuộc simulator này. [Kết quả từng lượt](../out/mdp_research_20261211/evaluation_per_run.json)

## 5. LoS/NLoS thay đổi theo thời gian

Mỗi ray anten–UAV được đối chiếu với 12 hộp va chạm thân nhà trong `map_PBL3.sdf`. Nhãn hình học lần lượt chọn mức suy hao 0 hoặc 15 dB trong cùng công thức log-distance. Nhãn cố định LoS của cả ba Gateway giữ làm đối chứng. Bản timeline ghi cả pose, vùng phủ, tên vật cản, nhãn, mức suy hao và RSSI tương ứng cho ray từ pose ước lượng và ray từ ground truth. Với ULog, ground truth NED được đổi sang ENU và ghép theo đồng hồ PX4, giới hạn khung nội suy 100 ms. Kiểm tra nhãn ground truth dùng phép cắt sáu mặt hộp. So sánh với phép cắt đoạn theo slab trên chính pose đó để tách sai khác pose khỏi sai khác thuật toán giao. Đếm đổi nhãn ở hai mẫu hợp lệ liền nhau, giới hạn 100 ms cho ULog và 500 ms cho quỹ đạo tổng hợp.

| Nguồn | Mẫu có cả hai nhãn | Khớp | Lần đổi từ pose ước lượng / ground truth | Đổi nhãn có cả hai mẫu trong phủ |
| --- | ---: | ---: | ---: | ---: |
| ULog SITL lịch sử | 174.036 | 173.799 | 8 / 8, gồm B hai lần và C sáu lần | 0 |
| 100 lượt tổng hợp đánh giá | 18.459 | 18.459 | 440 / 440 | 80, gồm A 60 và C 20 |

ULog có 237 cặp lệch nhãn, trong đó 233 pose ước lượng là LoS còn ground truth là NLoS, 4 cặp theo chiều ngược lại. Cả 53.839 cặp cùng trong vùng phủ thuộc A và khớp nhãn LoS. Ghép sự kiện cùng hướng đổi theo thứ tự trong mỗi Gateway, chênh tuyệt đối ở tám mốc từ 32 đến 488 ms. Phép giao mặt hộp và slab trên cùng pose ground truth trùng ở 174.867 mẫu ULog và 18.459 mẫu tổng hợp. Dữ liệu tổng hợp dùng chính pose sinh làm ground truth nên sự trùng nhãn kiểm chứng tính nhất quán hình học giữa hai phép giao, chưa đánh giá sai số ước lượng vị trí.

Trong lượt tổng hợp `north-001`, ray tới A đi qua `building_north_west` ở 4,0 s, RSSI động −86,838 dBm và RSSI cố định −71,838 dBm. Ở 7,5 s ray thoát che, hai RSSI trở về cùng giá trị −71,270 dBm. Hai mốc đổi đều nằm trong vùng phủ, với suy hao bổ sung lần lượt 15 và 0 dB. **15 dB là tham số mô phỏng.** Ground truth ở đây là vị trí và hình học, chưa có phép đo RF hoặc thử vật liệu, phản xạ hay nhiễu xạ. [Tóm tắt LoS/NLoS](../out/mdp_research_20261211/los/los_summary.json) · [Timeline từng mẫu](../out/mdp_research_20261211/los/los_timeline.csv)

## 6. Chi phí, tái lập và trạng thái bàn giao

- **Chi phí.** Với S trạng thái, A hành động tối đa mỗi trạng thái, E cạnh quan sát và I vòng lặp, phần Value Iteration dùng thời gian O(I·(S·A+E)) và bộ nhớ thưa O(S·A+E) ngoài dữ liệu thô. Lọc khép kín có thể duyệt lại đồ thị và loại dần qua tối đa S lượt. Với N Gateway, biểu diễn v1.1 có cận S = (N+1)·4ᴺ và A ≤ N+1. Cài đặt benchmark dành cho N = 3. Với 954 cạnh quan sát, bộ đầu chạy khoảng 26,0 ms wall và 25,9 ms CPU. Chín lần giải có wall 12,3–105,9 ms. Đỉnh cấp phát Python được `tracemalloc` quan sát khi giải lại bộ đầu là 198.752 byte. Phép đo giới hạn ở solver nhận bảng đếm đã có, chưa bao gồm sinh dữ liệu, đọc/ghi, RSS toàn tiến trình hay hiệu năng runtime. [Profile](../out/mdp_research_20261211/profile.json)
- **Tái lập.** Hai lần chạy với `PYTHONHASHSEED` khác nhau cho 13 đầu ra giống từng byte, gồm trace, policy, kết quả và timeline LoS/NLoS. Profile thời gian/bộ nhớ được ghi riêng vì phụ thuộc môi trường chạy. Manifest lưu seed, phiên bản Python và SHA-256 của mã, map, cấu hình. ULog gốc được ghi bằng tên và SHA-256. [Manifest](../out/mdp_research_20261211/manifest.json) · [Kết quả kiểm tra tái lập](../out/mdp_research_20261211/validation.json)
- **Fixture và nghiên cứu.** Fixture UDP Giai đoạn 5.5 có bốn chuyển tiếp trên hai trạng thái để kiểm tra solver và schema. Benchmark này dùng 500 lượt mạng tổng hợp, có tập đánh giá độc lập và ghi rõ các can thiệp. Log SAW thụ động Giai đoạn 5.5 vẫn có 0 chuyển tiếp đủ điều kiện. Policy báo cáo ở đây được học và đánh giá trong generator đã công bố, chưa có bằng chứng hiệu quả trên SITL vận hành hoặc RF thực. [Fixture và log thụ động](STAGE_05_5_REPORT.md#4-mdp-và-dữ-liệu-đủ-điều-kiện)

| Kiểm tra | Trạng thái |
| --- | --- |
| Unit MDP hiện có, mở rộng phép đối chiếu nghiệm giải tích, residual, giới hạn vòng lặp và tập khép kín rỗng | PASS 6/6 |
| Kiểm tra dữ liệu, tách tập, nguồn can thiệp, tần suất và tính trực tiếp lại residual | PASS |
| Chín cấu hình độ nhạy và đánh giá trên tập giữ lại | PASS |
| Đối chiếu hai phép giao trên ULog/tổng hợp và tái chạy độc lập | PASS |
| Đối chứng RSSI và SAW + H/TTT trên cùng kịch bản chạy cả hệ thống, MDP dựa trên hành động ghi trong SITL, thử RF hoặc UAV vật lý | NOT RUN |

**Việc tiếp theo.** Giữ bộ tham số ban đầu làm mốc kỹ thuật. Tăng số lượt độc lập cho các hàng ít mẫu và kiểm tra sai khác phân phối theo hướng, tốc độ và lịch sử queue trước khi đề xuất thay đổi biểu diễn trạng thái. So sánh RSSI, SAW + H/TTT và MDP trên cùng điều kiện simulator với probe và log đầu cuối có ID. Thu một lượt SITL có che khuất trong vùng phủ nếu cần kiểm chứng tích hợp sau này. Khi đó báo riêng tỷ lệ policy đủ dữ liệu, số bước dự phòng và các giao dịch chuyển tuyến có xác nhận. Giai đoạn 6 tiếp tục tạm hoãn theo phạm vi đã chốt.

### Chạy lại và danh sách tệp

Chạy từ thư mục gốc repo bằng Python 3.11 trở lên. Phần ULog cần `pyulog` và bản ghi đã lưu. Đặt tên đầu ra mới nếu đã có thư mục.

```bash
python3 scripts/benchmark_mdp.py out/mdp_research_new --seed 20261211 --runs-per-route 100
python3 scripts/analyze_los_timeline.py "$HOME/PX4-Autopilot/build/px4_sitl_default/rootfs/log/2026-12-04/18_02_56.ulg" \
  out/mdp_research_new/observations_evaluation.csv out/mdp_research_new/los
python3 tests/test_mdp_handover.py
```

- **Tạo mới** [benchmark_mdp.py](../scripts/benchmark_mdp.py), [analyze_los_timeline.py](../scripts/analyze_los_timeline.py) và báo cáo này.
- **Chỉnh sửa** [mdp_handover.py](../scripts/mdp_handover.py) để cấu hình ngưỡng/vòng lặp và ghi chẩn đoán hội tụ, [test_mdp_handover.py](../tests/test_mdp_handover.py) để mở rộng ca kiểm thử solver sẵn có.
- **Bằng chứng cục bộ** CSV quan sát, kết quả, policy, hồ sơ tái lập và timeline trong `out/mdp_research_20261211/`. Mã hoạt động thời gian thực, cấu hình, SDF và tài liệu toán học v1.1 giữ nguyên.
