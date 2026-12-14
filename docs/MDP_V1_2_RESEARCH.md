# MDP v1.2 — Kiểm chứng biểu diễn trạng thái và độ tin cậy của xác suất chuyển tiếp

**Kết luận lựa chọn ngày 12/12/2026.** Giữ **policy v1.1** làm mốc quyết định handover. Chọn **v1.2 rút gọn** cho việc dự báo chuyển tiếp trong các thí nghiệm ngoại tuyến tiếp theo. Bản rút gọn giảm Brier từ 0,249554 xuống 0,245194 so với cùng biểu diễn thô được học lại trên dữ liệu mới. Bản chi tiết đạt 0,243709, nhưng khoảng tin cậy của phần cải thiện thêm so với bản rút gọn chứa 0. Khi thực sự chọn Gateway, bản chi tiết cho đúng chuỗi hành động của v1.1 ở cả 150 lượt đánh giá. Bản rút gọn thay đổi quyết định ở 26 lượt, với 79 lần ping-pong so với 29 của v1.1. Bằng chứng này chưa đủ để thay policy điều khiển. [Số liệu tổng hợp](../out/mdp_v12_20261212/results.json)

## 1. Dữ liệu và đối chứng

Nghiên cứu xét phân hệ truyền thông A/B/C phục vụ quan trắc môi trường bằng UAV. Mỗi lượt là một quỹ đạo và một quá trình hàng đợi tổng hợp với seed riêng. Dữ liệu mới giữ hình học PBL3, gồm năm họ đường bay và ba chế độ tải. Mỗi tổ hợp đường bay × tải có 50 lượt, chia 30/10/10 theo **nguyên lượt**. Seed gốc là 2026121202. Bộ sinh loại 700 seed của hai đợt trước. [Danh mục lượt, tham số và mã băm nguồn](../out/mdp_v12_20261212/manifest.json)

| Tập | Lượt | Chuyển tiếp | Công dụng |
| --- | ---: | ---: | --- |
| Xây dựng mô hình | 450 | 28.675 | Đếm chuyển tiếp và số lượt nguồn của mỗi cặp trạng thái – hành động |
| Chọn mô hình | 150 | 9.400 | Chọn ngưỡng hỗ trợ theo Brier và cố định policy trước đánh giá |
| Đánh giá | 150 | 9.473 | Chấm dự báo, đo sai khác do gộp trạng thái và phát lại từng policy |

Mỗi bước dài 0,5 s. Hàng đợi cập nhật theo `q′ᵢ = clip(qᵢ + bᵢ + uᵢ − cᵢ + 24·1[a=i], 0, 512)` khung. Trong từng lượt, dung lượng phục vụ của mỗi Gateway cố định ở số nguyên lấy đều từ 54 đến 74 và hàng đợi đầu lấy đều từ 0 đến 512. Nhiễu đến mỗi bước lấy đều từ 0 đến 18. Tải nền ổn định có b = 46. Tải bùng đồng thời có b = 72 trong 7/20 bước, còn lại 22. Tải bùng lệch pha có b = 76 trong 9/24 bước, còn lại 18, lệch 8 bước giữa hai Gateway kế tiếp. Đây là lựa chọn thiết kế của benchmark. Ở lượt thu dữ liệu, hành động lấy đều trong các hành động khả dụng. Khi đánh giá policy, mỗi phương pháp có cùng quỹ đạo, hàng đợi đầu và tải ngoại sinh, rồi tự cập nhật hàng đợi theo hành động của mình. [Mã bộ sinh và chính sách thu dữ liệu](../scripts/research_mdp_v12.py)

Có hai mốc so sánh riêng. **v1.1 lưu trữ** dùng đúng bảng xác suất, policy và giá trị của đợt nghiên cứu trước. **Bản thô học lại** dùng cùng cách biểu diễn v1.1 nhưng ước lượng lại trên đúng 450 lượt mà hai bản v1.2 sử dụng. So với bản thô học lại giúp đánh giá đóng góp của các trường trạng thái mới. So với v1.1 lưu trữ còn bao gồm ảnh hưởng của việc học trên phân phối tải mới. [Nghiên cứu v1.1](MDP_RESEARCH_FINAL_REPORT.md) · [Kiểm chứng v1.1](MDP_MODEL_VALIDATION.md)

## 2. Bảng đối chiếu công thức và biểu diễn

| Đại lượng | Công thức hoặc quy tắc áp dụng | Căn cứ |
| --- | --- | --- |
| Phủ sóng và RSSI | Trong phủ khi khoảng cách ngang ≤ 40 m. RSSI = p₀ − 10n log₁₀(max(d,d₀)/d₀) − L, với d là khoảng cách 3D, p₀ = −40 dBm, n = 2, d₀ = 1 m. L bằng 0/15 dB theo giao cắt hình học LoS/NLoS. | v1.1 cho cả ba biểu diễn. 15 dB là giả thiết mô phỏng. |
| RT và tải | RT là thời gian tới điểm ra khỏi đường tròn, theo nghiệm của ‖(p−c) + v·RT‖² = 40² trong mặt phẳng ngang. Tải = q/512. | v1.1. Quỹ đạo benchmark có RT hợp lệ cho các liên kết trong phủ. |
| SAW và mức k | SAW = (clip((RSSI+90)/50,0,1) + clip(RT/10,0,1) + 1−q/512)/3. Trong phủ, k = 1 + min(2,⌊3·SAW⌋). Ngoài phủ đã xác nhận, k = 0. | v1.1. Mức 0 có ý nghĩa địa lý riêng. |
| Hành động và reward | Chọn Gateway có k > 0. Nếu tất cả ngoài phủ, hành động duy nhất là NONE và r = −λ_loss. Với Gateway a, r = (2kₐ−1)/6 − λ_ho·1[g là Gateway và g≠a]. | v1.1, với g là Gateway đang phục vụ hoặc NONE. |
| Xác suất | P̂(s′∣s,a) = N(s,a,s′)/N(s,a) khi N(s,a)>0. Với hàng chưa quan sát, dùng quy tắc dự phòng ở mục 3. | Ước lượng theo tần suất của v1.1. |
| Bellman | V(s) ← maxₐ {r(s,a) + γ Σₛ′ P̂(s′∣s,a)V(s′)}. γ = 0,8, λ_ho = 0,1, λ_loss = 1,0. Dừng khi thay đổi cực đại ≤ 10⁻⁶, giới hạn 10.000 vòng. | Phương trình và bộ tham số mốc v1.1. Nhóm giới hạn tập hành động đủ dữ liệu và dùng giá trị biên ở mục 3. |
| Mất thông tin do gộp | TV(p,q) = ½ Σⱼ abs(pⱼ−qⱼ) trên **cùng các lớp kế tiếp**. TV = 0 khi hai phân phối quan sát trùng nhau. | Nhóm dùng TV để chẩn đoán thực nghiệm điều kiện bảo toàn xác suất theo khối trong nghiên cứu của Givan và cộng sự. |
| Chất lượng dự báo | Brier đa lớp = Σⱼ(pⱼ−1[y=j])² cho một chuyển tiếp. Thang 0–2, càng nhỏ càng tốt. Trung bình theo bước trong lượt, sau đó lấy trung bình các lượt. | Dạng tổn thất của quy tắc điểm bậc hai. Cách lấy trung bình theo lượt do nhóm chọn. |

Bellman và chiết khấu theo thời gian được trình bày trong giáo trình CS188. Với việc gộp trạng thái, Givan, Dean và Greig xét tính tương đương theo cả phần thưởng lẫn khối xác suất chuyển vào từng lớp cho từng hành động. Trong benchmark này, các trạng thái con cùng lớp thô có cùng thưởng tức thời cho cùng hành động theo chính công thức r. Phần cần kiểm tra bằng dữ liệu là phân phối kế tiếp. Brier đánh giá toàn bộ phân phối xác suất dự báo. [UC Berkeley CS188, Markov Decision Processes](https://inst.eecs.berkeley.edu/~cs188/textbook/mdp/markov-decision-processes.html) · [Givan, Dean & Greig, 2003](https://www.sciencedirect.com/science/article/pii/S0004370202003764) · [Gneiting & Raftery, 2007](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf) · [Mã metric và reward](../scripts/mdp_handover.py)

| Phiên bản | Trạng thái dùng để đếm và giải | Thông tin được giữ |
| --- | --- | --- |
| v1.1 lưu trữ và bản thô học lại | S₄ = (g,k_A,k_B,k_C) | Gateway đang phục vụ và mức chất lượng của từng trạm A/B/C (mỗi trạm có bốn mức). Tối đa 4⁴ = 256 tổ hợp trước ràng buộc khả thi. |
| v1.2 rút gọn | S₆ = (S₄, hⱼ, 1[qⱼ≥256]) | Hướng chuyển động tương đối và cờ tải cao của Gateway đại diện j. Chọn j có k cao nhất, hòa thì ưu tiên g rồi thứ tự A/B/C. Khi cả ba ngoài phủ, hai trường mới bằng 0. |
| v1.2 chi tiết | S₁₂ = (S₆,h_A,h_B,h_C,b_A,b_B,b_C) | Hướng và dải hàng đợi của cả ba trạm, kể cả trạm ngoài phủ. hᵢ = sign((p−cᵢ)·v) trên mặt phẳng ngang (−1 tiến gần, +1 đi xa, 0 trung tính). bᵢ = min(3,⌊4qᵢ/512⌋). |

## 3. Độ phủ và độ tin cậy của các hàng xác suất

Mỗi *hàng* ứng với một cặp (s,a). Nhiều bước liên tiếp của cùng một chuyến có thể làm số mẫu tăng dù số lượt nguồn vẫn là một. Hai cột cuối cho thấy điều này rõ nhất ở bản chi tiết. [Bảng đếm, ID lượt nguồn và trạng thái kế tiếp](../out/mdp_v12_20261212/transition_rows.json)

| Tập xây dựng | Trạng thái thấy | Cặp (s,a) | Bộ (s,a,s′) | Trung vị mẫu / lượt nguồn mỗi hàng | Hàng chỉ 1 mẫu | Hàng chỉ 1 lượt nguồn |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Thô học lại | 161 | 340 | 1.020 | 7 / 6,5 | 40 | 44 |
| Rút gọn | 253 | 489 | 1.453 | 6 / 5 | 81 | 89 |
| Chi tiết | 3.471 | 4.342 | 10.223 | 2 / 1 | 1.834 | 2.203 |

Trong tập đánh giá, lần lượt **18, 22 và 914 bước** gặp cặp (s,a) chưa từng thấy ở độ phân giải tương ứng. Với bản chi tiết, trong 553 lần bước đánh giá đi vào hàng chỉ có một mẫu huấn luyện, có 173 lần xuất hiện lớp thô kế tiếp mà hàng đó chưa từng ghi nhận (31,3%). Với hàng có ít nhất 8 mẫu từ 3 lượt, tỷ lệ này là 84/6.296 (1,33%). Đó là tần suất quan sát ở hai nhóm có thể khác nhau về độ khó. [Kết quả kiểm tra độ phủ trên tập đánh giá](../out/mdp_v12_20261212/results.json)

**Quy tắc khi ít dữ liệu.** Khi dự báo, thử hàng ở độ phân giải được yêu cầu, rồi lùi theo chi tiết → rút gọn → thô cho đến khi có hàng đủ hỗ trợ. Ở mức thô chỉ cần đã quan sát, nếu vẫn thiếu thì bỏ chấm và đếm riêng. Khi giải policy, cả hành động mốc lẫn hành động cạnh tranh phải đủ mẫu và đủ lượt nguồn. Solver loại hàng có đích chưa có cả giá trị cục bộ lẫn giá trị biên v1.1. Nếu mất hành động mốc, loại cả trạng thái. Khi ra khỏi miền giải, solver dùng V₁.₁ của trạng thái thô tương ứng. Khi phát lại, hệ thống dùng quyết định v1.1 ngoài bảng cục bộ, chọn theo thưởng tức thời nếu v1.1 thiếu hàng, và có thể trở lại bảng cục bộ ở bước sau. Vì vậy giá trị biên là một xấp xỉ, nhất là khi tải mới khác tải của v1.1. Ý tưởng dựa vào policy mốc khi bằng chứng yếu được gợi từ SPIBB. Ngưỡng hai chiều và cách xử lý biên là thiết kế của nhóm, chưa có bảo đảm cải thiện an toàn của định lý SPIBB. [Laroche, Trichelair & Tachet des Combes, 2019](https://proceedings.mlr.press/v97/laroche19a.html) · [Mã dự báo và giải](../scripts/research_mdp_v12.py)

## 4. Sai khác do gộp và độ nhạy với ngưỡng

Trên tập đánh giá, với cùng hành động và trạng thái cha, chiếu trạng thái kế tiếp về mức cha rồi so phân phối của từng trạng thái con với phân phối gộp. Cha dùng tất cả quan sát. Chỉ so ở nhóm có ít nhất hai con mà mỗi con có ≥12 bước từ ≥5 lượt. Hai con cùng cha được so thêm trực tiếp với nhau vì mẫu của mỗi con cũng góp vào phân phối gộp. [TV của từng nhóm và từng cặp](../out/mdp_v12_20261212/aggregation_tv.json)

| Phép chiếu | Nhóm cha–hành động | Con đủ mẫu | Cặp con | TV con–cha TB theo số bước | TV giữa hai con, trung vị / lớn nhất |
| --- | ---: | ---: | ---: | ---: | ---: |
| Rút gọn → thô | 10 | 26 | 25 | 0,0564 | 0,1062 / 0,3333 |
| Chi tiết → thô | 11 | 137 | 1.664 | 0,0934 | 0,1053 / 0,3846 |
| Chi tiết → rút gọn | 19 | 135 | 618 | 0,1166 | 0,1462 / 0,4286 |

Hai ngữ cảnh cùng mức SAW có thể cho phân phối kế tiếp khác nhau trong mẫu. Độ lớn TV còn chịu sai số tần suất hữu hạn và sự chọn lọc các nhóm đủ dữ liệu. Hàng cuối dùng tập lớp đích khác hai hàng đầu. Đây là chẩn đoán mô tả, chưa có khoảng tin cậy cho từng TV hoặc phép chứng minh tính Markov. Pha tải, tốc độ phục vụ và độ dài hàng đợi chính xác vẫn có thể mang thông tin tương lai sau khi biết S₁₂.

| Ngưỡng (mẫu, lượt nguồn) | Brier tập chọn, rút gọn | Brier tập chọn, chi tiết | Số trạng thái policy khác mốc, thô / rút gọn / chi tiết |
| --- | ---: | ---: | ---: |
| (1,1) | 0,252811 | 0,267439 | 16 / 33 / 93 |
| (8,3) | **0,252210** | 0,251441 | 2 / 7 / 0 |
| (20,6) | 0,253102 | **0,250701** | 0 / 4 / 0 |
| (40,10) | 0,253060 | 0,251255 | 0 / 0 / 0 |

Brier của bản thô trên tập chọn là 0,255759 ở cả bốn ngưỡng. Ngưỡng policy thô đặt trước ở (8,3). Hai ngưỡng dùng tiếp là (8,3) cho rút gọn và (20,6) cho chi tiết theo Brier tập chọn. Khi nhận cả hàng có một mẫu, Brier của bản chi tiết tăng lên 0,267439. Độ nhạy ở đây chỉ liên quan tới hỗ trợ thống kê, với γ và các chi phí cố định. [Kết quả bốn ngưỡng trên tập chọn](../out/mdp_v12_20261212/selection.json)

## 5. Brier Score trên dữ liệu độc lập

Cả ba phương pháp dự báo cùng biến đích S₄ ở bước kế tiếp trên cùng 9.455/9.473 bước của 150 lượt. Có 18 bước thiếu cả hàng thô. Bảng ghi số lần dùng từng mức dự báo để có thể tách lợi ích của thông tin chi tiết khỏi lợi ích của cơ chế lùi mức.

| Phương pháp | Dùng thô / rút gọn / chi tiết | Brier | Δ so với thô học lại | Khoảng tin cậy 95% của Δ |
| --- | ---: | ---: | ---: | --- |
| Thô học lại | 9.455 / 0 / 0 | 0,249554 | mốc | — |
| Rút gọn | 243 / 9.212 / 0 | 0,245194 | −0,004359 | [−0,006065; −0,002739] |
| Chi tiết | 704 / 3.985 / 4.766 | 0,243709 | −0,005845 | [−0,007104; −0,004563] |

Bản chi tiết dùng đúng hàng S₁₂ ở 50,4% số bước được chấm. Chênh lệch **chi tiết trừ rút gọn** là −0,001485, khoảng 95% [−0,003011; +0,000120]. Khoảng này còn phù hợp với cả một lợi ích nhỏ và sự ngang bằng. Trên **9.449 bước có thêm dự báo của v1.1 lưu trữ**, Brier lần lượt bằng 0,251642 (v1.1), 0,249072 (thô học lại) và 0,243222 (chi tiết). So với v1.1 lưu trữ, Δ của bản chi tiết là −0,008419 [−0,010968; −0,005830]. Hai phép so dùng mẫu số khác nhau. [Kết quả tổng hợp](../out/mdp_v12_20261212/results.json) · [Điểm theo từng lượt](../out/mdp_v12_20261212/evaluation_per_run.json)

Các khoảng cho chênh lệch Brier, reward và hành vi dùng bootstrap **ghép cặp theo lượt**, lấy lại mẫu trong từng nhóm đường bay × tải, 10.000 lần, seed 781221, khoảng phân vị 95%. Mỗi lượt có trọng số bằng nhau. Các khoảng phản ánh biến thiên giữa lượt với mô hình đã học cố định. Việc lấy mẫu lại tập huấn luyện và hiệu chỉnh nhiều phép so vẫn còn mở.

## 6. Policy thực sự thay đổi bao nhiêu quyết định?

Mỗi phương pháp thực hiện 9.473 quyết định trên 150 lượt. Bảng phân biệt hai câu hỏi. Cột **khác tại cùng trạng thái** đối chiếu hành động vừa chọn với điều v1.1 sẽ chọn ngay tại trạng thái mà phương pháp đang gặp. Cột **khác theo thời điểm** đối chiếu với hành động thực sự của một lượt v1.1 chạy riêng ở cùng thời điểm. Chỉ một quyết định khác cũng có thể làm thay đổi hàng đợi hoặc Gateway đang phục vụ ở bước sau.

| Phương pháp | Khác tại cùng trạng thái | Khác theo thời điểm | Lượt có khác biệt / 150 | Reward TB | Tổng thưởng chiết khấu TB từ đầu lượt | Handover | Ping-pong |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v1.1 lưu trữ | 0 | 0 | 0 | 0,527608 | 1,778020 | 323 | 29 |
| Chọn thưởng tức thời | 49 | 64 | 20 | 0,527264 | 1,778476 | 286 | 3 |
| Thô học lại | 8 | 8 | 5 | 0,527537 | 1,778013 | 326 | 25 |
| Rút gọn | **32** | **59** | **26** | 0,528018 | 1,778216 | 377 | 79 |
| Chi tiết | **0** | **0** | **0** | 0,527608 | 1,778020 | 323 | 29 |

Cả năm phương pháp có 207 bước NONE. Handover đếm lần đổi giữa hai Gateway. Ping-pong đếm hai lần đổi kế tiếp quay về Gateway trước trong 5 s, ngắt chuỗi khi qua NONE. Reward TB và tổng thưởng chiết khấu là hai đại lượng riêng, đều lấy trung bình theo lượt. Với bản rút gọn so v1.1, Δ reward TB là +0,000410 [−0,000312; +0,001210] và Δ tổng thưởng chiết khấu là +0,000196 [−0,000125; +0,000601]. Ping-pong tăng trung bình 0,333 lần/lượt [0,220; 0,453]. [Kết quả ghép cặp](../out/mdp_v12_20261212/results.json)

**Cách kiểm tra số quyết định.** Đọc CSV đánh giá theo từng run_id, lấy hàng đợi đầu lượt, vị trí, vận tốc và lượng đến ròng đã ghi. Với mỗi policy, khởi đầu g = NONE, lần lượt mã hóa trạng thái, chọn hành động rồi cập nhật hàng đợi. Bỏ dòng cuối lượt vì dòng đó chỉ cung cấp trạng thái đích. Đếm chênh lệch ở cùng chỉ số bước giữa hai chuỗi hành động. Khi kiểm tra lại từ các tệp đã lưu, reward TB từng lượt của cả năm phương pháp khớp kết quả gốc trong sai số 10⁻¹². Bộ đếm có sẵn của phương pháp tức thời dùng chính nó làm dự phòng nội bộ, nên con số 49 ở bảng được tính bằng cách tra trực tiếp **policy v1.1** tại từng trạng thái của phương pháp tức thời. [CSV đánh giá](../out/mdp_v12_20261212/observations_evaluation.csv) · [Ba policy cục bộ](../out/mdp_v12_20261212/policies.json) · [Policy v1.1 lưu trữ](../out/mdp_research_20261211/policy_selected.json)

### Vì sao dự báo tốt hơn mà policy chi tiết giữ nguyên?

1. **Dự báo và quyết định cần lượng bằng chứng khác nhau.** Một hàng đủ mẫu đã cho phép phát dự báo. Để thay quyết định, phải so được ít nhất hai hành động ngay tại cùng trạng thái. Trong 297 trạng thái chi tiết giữ lại, chỉ **11** có từ hai hành động đủ điều kiện. Ở 286 trạng thái còn lại, chỉ có hành động mốc.
2. **Brier ghi nhận thay đổi của cả phân phối.** Bellman xét phần thưởng tức thời cộng giá trị tương lai kỳ vọng. Phần thưởng tức thời chỉ phụ thuộc S₄ và hành động. Một thay đổi xác suất có thể làm Brier giảm mà vẫn giữ nguyên hành động có giá trị lớn nhất. Ở cả 11 trạng thái có lựa chọn, solver chọn hành động mốc theo quy tắc tối đa hóa, ưu tiên mốc nếu hòa. Kết quả lưu trữ chưa phân tách các trường hợp hòa và khoảng cách giá trị rất nhỏ.
3. **Có thể dùng bảng mới mà vẫn chọn như cũ.** Trong 9.473 bước, bản chi tiết tra được policy cục bộ 4.927 lần và dùng dự phòng 4.546 lần. Không lần nào thay đổi hành động. Khi áp cùng ngưỡng (8,3) cho cả ba biểu diễn, bản chi tiết tra cục bộ 6.321 lần và vẫn thay đổi 0 quyết định. Kết quả không thể giải thích chỉ bằng việc chọn ngưỡng (20,6). [Chẩn đoán solver và phép so cùng ngưỡng](../out/mdp_v12_20261212/results.json)

## 7. Chi phí, giới hạn và quyết định sử dụng

| Phương pháp | Trạng thái giải / có ≥2 hành động / khác mốc | Hàng giữ lại | Vòng lặp | Residual Bellman | Đếm / giải (ms) | Đỉnh cấp phát Python (byte) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Thô học lại | 89 / 58 / 2 | 156 | 40 | 7,00×10⁻⁷ | 10,73 / 6,80 | 766.024 |
| Rút gọn | 131 / 77 / 7 | 217 | 42 | 7,58×10⁻⁷ | 11,73 / 10,80 | 1.091.080 |
| Chi tiết | 297 / 11 / 0 | 308 | 42 | 6,41×10⁻⁷ | 13,33 / 25,41 | 3.608.176 |

Với độ dài vector trạng thái cố định, đếm T chuyển tiếp tăng tuyến tính theo T. Bộ đếm thưa lưu các cạnh đã thấy và các cặp hàng–lượt nguồn. Mỗi vòng Bellman duyệt các hàng và cạnh được giữ. Residual nhỏ thể hiện solver đã hội tụ trên mô hình tần suất với điều kiện biên đã chọn. Nó không định lượng sai số của xác suất chuyển thật. Số đo thời gian là một lần chạy Python trên Linux, đỉnh cấp phát chỉ bao gồm đếm và giải, chưa đo toàn bộ bộ nhớ tiến trình hoặc độ trễ vận hành. [Kết quả đo tài nguyên](../out/mdp_v12_20261212/profile.json)

**Lựa chọn theo mục đích.** Đối với **dự báo trạng thái kế tiếp**, chọn bản rút gọn để tiếp tục nghiên cứu vì mức giảm Brier so với bản thô lặp lại trên tập giữ riêng, phần lớn bước được chấm ở chính mức rút gọn, và chi phí bộ nhớ thấp hơn bản chi tiết. Nếu chỉ xét Brier tập chọn, ứng viên đứng đầu là bản chi tiết. Giữ bản này làm đối chứng để tìm những ngữ cảnh mà hướng và tải của trạm còn lại có giá trị. Đối với **quyết định handover**, tiếp tục dùng v1.1 làm mốc. Dữ liệu hiện tại chưa chứng minh bản rút gọn tăng thưởng, trong khi số ping-pong tăng. Bản chi tiết cho hành vi đồng nhất với mốc ở tập này.

**Phạm vi suy luận.** Kết quả chỉ bao phủ ba Gateway, năm họ quỹ đạo và ba chế độ tải tổng hợp. Benchmark có thông tin hàng đợi và hình học sạch, chưa kiểm chứng sai số đo, thiếu metric hay mạng RF thực. PENDING cho kết luận về tính Markov chính xác, khả năng chuyển sang chế độ tải khác, độ ổn định khi lấy tập huấn luyện mới và so sánh vận hành với RSSI hoặc SAW + Hysteresis + TTT. Bước nghiên cứu có giá trị nhất là tăng số **lượt độc lập cho nhiều hành động tại cùng trạng thái** ở những vùng có lựa chọn, sau đó đánh giá lại bằng một tập lượt giữ riêng.

## 8. Kiểm chứng và bàn giao

| Kiểm chứng | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Tách lượt, tính liên tục hàng đợi, hành động khả thi, TV/Brier, hỗ trợ và điều kiện biên | PASS | Bản kiểm tra đã lưu xác nhận 750 lượt và số chuyển tiếp theo ba tập. |
| Toàn vẹn sau gián đoạn | PASS | Đối chiếu lại SHA-256 của 10 tệp dữ liệu/kết quả v1.2, 8 tệp nguồn/cấu hình trong manifest và 13 tệp đối chứng v1.1 với mã băm lưu trước đó. |
| Đối chiếu hành động trên CSV | PASS | Kiểm tra lại chuỗi hành động ghép cặp từ dữ liệu có sẵn và reward TB của 150 lượt cho từng phương pháp. |
| SITL, RF thực và tích hợp chương trình điều khiển | NOT RUN | Phạm vi nghiên cứu ngoại tuyến. |

Mã nghiên cứu ở [research_mdp_v12.py](../scripts/research_mdp_v12.py). Ba tập dữ liệu nằm ở [tập xây dựng](../out/mdp_v12_20261212/observations_fit.csv), [tập chọn](../out/mdp_v12_20261212/observations_selection.csv) và [tập đánh giá](../out/mdp_v12_20261212/observations_evaluation.csv). Danh mục và mã băm nằm trong [manifest](../out/mdp_v12_20261212/manifest.json) và [kết quả kiểm tra](../out/mdp_v12_20261212/validation.json). Thư mục out/ là dữ liệu cục bộ được Git bỏ qua. Lần tiếp tục sau gián đoạn chỉ bổ sung báo cáo này và đối chiếu dữ liệu đã lưu.
