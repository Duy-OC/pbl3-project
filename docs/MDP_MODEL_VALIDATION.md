# Kiểm chứng mô hình MDP của PBL3

## Kiểm toán độc lập ngày 14/12/2026

Đối chiếu đặc tả GĐ2 v1.1, mục 8, với mã chuẩn hóa metric, reward, đếm chuyển tiếp, chọn tham số, đánh giá v1.1/v1.2 và bộ đối chứng GĐ5.7. Kết luận tách ba vấn đề là cấu trúc bài toán, tính đúng của solver và chất lượng policy trên lượt mới. [Cơ sở lý thuyết](MDP_THEORETICAL_REVIEW.md) · [Kết quả mới](MDP_FINAL_EVALUATION.md)

| Phát hiện | Xử lý và phép kiểm chứng |
| --- | --- |
| Hành động làm đổi hàng đợi và trạm phục vụ, nên có cấu trúc tuần tự. Vị trí, pha tải, queue thật và điểm kết thúc bị bỏ khi gộp. | Đo Brier trên cùng đích kế tiếp với ba biểu diễn và thêm lịch sử một bước. Dùng oracle bốn bước trong cửa sổ giao vùng để đo tiềm năng khi biết lịch tương lai. |
| Các biểu diễn v1.1/v1.2 dùng chuyển tiếp gộp. Hai hiện thực có thể giống state nhưng khác đích. | Với biểu diễn chi tiết, có 625 cặp (s,a) trong tập xác nhận có ít nhất hai lượt với đích thô khác. Sự đa dạng đích tự nó có thể do ngẫu nhiên. Trong bộ sinh có lịch ngoại sinh cố định theo seed và bước, hai snapshot đầy đủ từ hai lượt này tạo phản ví dụ cho việc gộp **chính xác** quá trình hộp trắng. Điều đó chưa chứng minh hoặc bác bỏ tính Markov thống kê của quá trình gộp dưới mọi phân phối. |
| Lượt fit v1.1/v1.2 dùng trạng thái quan sát cuối làm successor thông thường, trong khi rollout dừng ở đó. Tập con khép kín có thể loại trạng thái chỉ vì đích cuối chưa từng có hành động. | Pipeline mới phân biệt đích terminal ⊥ thật ở bước cuối cùng của lượt mô phỏng với đích không quan sát được. Giá trị tiếp diễn của ⊥ là 0. Khoảng trống hoặc thiếu hành động không được dùng làm terminal giả. Trong thử nghiệm này cờ kết thúc là từ bộ sinh. |
| Solver v1.2 tối ưu gói hành động có hỗ trợ, nhưng dùng giá trị v1.1 cố định cho đích ngoài miền. Lúc rollout, policy thực tế lại có thể quay vào miền V1.2. | Kiểm chứng với kernel không gán giá trị ngoài miền. Tại độ sâu d>1, chỉ giữ hành động nếu tất cả đích đã quan sát đều có giá trị ở d−1 hoặc là ⊥. Giữ hành động tức thời trong tập so để tạo mốc tại cùng độ sâu. Ngoài miền đủ hỗ trợ, dùng dự phòng tức thời. Kernel đánh giá mô hình hóa xác suất kết thúc có điều kiện theo state gộp, chưa thêm thời gian còn lại. |
| V1.1 tính trên miền khép kín nhưng cho phép hàng có rất ít mẫu. V1.2 rút gọn dự báo khá hơn chưa chứng tỏ xếp hạng hành động đáng tin. | Đếm mức phủ theo số lượt độc lập, lọc 8 mẫu và 3 lượt nguồn. Kiểm tra miền tĩnh khép kín và miền có thể giải với H=4. Với cả ba ứng viên, không có lựa chọn thay thế được so ở d=4. |
| Một số xếp hạng v1.1 cũ dùng reward trung bình để chọn tham số khi policy được giải theo J chiết khấu. | Khóa mục tiêu chọn bằng J ở tập chọn, chấm J và reward trung bình riêng trên các lượt giữ riêng. Đo ping-pong, đổi tuyến, NONE và q/Q riêng. Giá trị gamma/chi phí vẫn là tham số benchmark. |
| Hỗ trợ của các hàng phụ thuộc policy thu dữ liệu. Hành động yêu cầu trong SITL có thể khác hành động được xác nhận. | Pipeline mới học từ hành động thật sự thực thi bởi bộ sinh. Khi hành động là a, tuyến g ở đích quan sát là a theo quy luật simulator. Kết quả fit chỉ áp dụng simulator. Chưa dùng hành động yêu cầu hoặc suy từ log thụ động để xây cơ sở thực chứng. |

Ví dụ phản chiếu phép gộp là cặp chi tiết ('B',0,2,0,1,1,−1,1,−1,3,3,0) và cùng chọn B tại bước 32 của evaluation-ab-steady-02 và bước 39 của evaluation-ab-steady-03. Đích thô lần lượt là (B,0,2,0) và (B,2,2,0). Log bổ sung cho phép truy lại state, hành động, đích mã hóa và đích trước khi gán terminal. [Ví dụ và bảng kiểm tra](research/mdp_final/results.json) · [Chuyển tiếp đã lưu](research/mdp_final/observed_transitions.csv.gz)

### Độ phủ, dự báo và độ phức tạp

| Biểu diễn | Trạng thái / hàng (s,a) | Trung vị mẫu / lượt nguồn mỗi hàng | Hàng từ 1 lượt | Trạng thái đủ hai lựa chọn ở độ sâu 1 / 2 / 3 / 4 |
| --- | ---: | ---: | ---: | ---: |
| Thô | 160 / 337 | 7 / 6 | 39 | 57 / 18 / 4 / 0 |
| Rút gọn | 251 / 477 | 7 / 6 | 84 | 82 / 24 / 6 / 0 |
| Chi tiết | 3.458 / 4.339 | 2 / 2 | 2.120 | 49 / 0 / 0 / 0 |

Miền tĩnh khép kín còn 0, 0 và 11 trạng thái theo thứ tự. Miền 11 trạng thái chỉ có một hành động mỗi trạng thái và residual 7,66×10⁻⁷. Quy hoạch lùi 4 bước giữ được 3, 6 và 12 trạng thái, mọi hành động bảng cuối cùng trùng mốc. Ở bước cuối dự báo của một cửa sổ dùng V₀=0, nên không cần giá trị đích ngoài cửa sổ. Policy tra bảng lặp lại ở mỗi bước, do đó được chấm như một policy rolling horizon đầy đủ trong simulator. Một lần đo xây kernel và giải cho cả ba biểu diễn tốn khoảng 40,5 ms và đỉnh cấp phát Python 907.008 byte ngoài bảng đếm đã nạp. Số đo phần cứng là mô tả theo máy và chưa bao hàm chi phí tạo dữ liệu. [Kết quả solver và đo tài nguyên](research/mdp_final/results.json)

| Brier dự báo đích thô | Cùng bộ sinh | Đổi tải |
| --- | ---: | ---: |
| Thô | 0,268183 | 0,248733 |
| Rút gọn | 0,264316 | 0,244150 |
| Chi tiết | 0,261883 | 0,246170 |
| Thô + k và g ở bước trước | 0,267135 | 0,248899 |

Cùng chấm 13.711 bước và 13.531 bước tương ứng trên các bước có hàng thô, lịch sử và đích chưa terminal. Biểu diễn mở rộng chỉ dùng hàng riêng khi đạt ngưỡng, còn lại dùng xác suất thô. Bản chi tiết đạt điểm thấp nhất trên tập cùng bộ sinh nhưng chỉ có 6.879/13.531 bước dùng bảng riêng ở tập đổi tải, so với 13.014 của bản rút gọn. Ngữ cảnh trễ giảm Brier 0,001048 trên tập cùng bộ sinh, CI 95% của chênh lệch [−0,002094, −0,000047]. Khi đổi tải, CI chứa 0. Khoảng này là bootstrap ghép theo lượt có điểm dự báo, không phân tầng. Đây là bằng chứng dự báo trong hai môi trường, chưa phải chứng minh tính Markov hay lợi ích ra quyết định. [Thống kê dự báo](research/mdp_final/results.json)

### Kiểm chứng solver

| Kiểm tra | Kết quả |
| --- | --- |
| Nghiệm chuỗi có terminal, gamma bằng 0 và cận residual | PASS |
| Bài toán đầu tư có reward trễ. Liệt kê mọi policy và giải hệ tuyến tính bằng NumPy để đối chiếu | PASS |
| Từ chối hàng sai chuẩn, xác suất âm, successor ngoài miền và không hội tụ | PASS |
| Ngăn học hàng có một nguồn dù số mẫu lớn, không tự điền giá trị ngoài biên | PASS |
| Giá trị hữu hạn theo độ sâu và xử lý successor chưa quan sát tại biên | PASS |
| Đối chiếu solver lịch sử và solver mới trên cùng kernel tiếp diễn | PASS |
| Hồi quy lịch sử | PASS 6/6 |
| Kiểm chứng chất lượng MDP bằng trace SITL đầu cuối | NOT RUN |

[Mã kiểm thử mới 6/6](../tests/test_mdp_offline.py) · [Solver và quy hoạch lùi](../scripts/mdp_offline.py) · [Quyết định sử dụng](MDP_FINAL_MODEL.md)

## Hồ sơ kiểm chứng v1.1 đã công bố

Phần dưới lưu nguyên nội dung đợt kiểm chứng cũ. Quyết định sử dụng hiện nay nằm trong MDP_FINAL_MODEL.md.


**Ngày** 12/12/2026

**Kết luận.** Giữ v1.1 làm mốc đối chứng. Trên 200 lượt tổng hợp mới, policy MDP đã khóa vẫn chưa cho thấy lợi thế về điểm thưởng trung bình và có 52 lần ping-pong so với 9 lần của lựa chọn tức thời. Có bằng chứng trực tiếp rằng trạng thái `(g, k_A, k_B, k_C)` gộp các lịch sử hàng đợi có chuyển tiếp khác nhau. Nếu cần cải thiện khả năng dự báo cho quyết định tuần tự, ưu tiên thử một phiên bản trạng thái mở rộng riêng và kiểm tra trên lượt giữ lại. Kết quả hiện tại chưa tạo căn cứ để sửa công thức SAW, hàm thưởng hoặc bộ tham số của v1.1.

## 1. Thiết kế đối chiếu

- Nạp nguyên bảng 350 cặp, policy và giá trị Bellman đã lưu. Giữ γ = 0,8, λ_HO = 0,1, λ_loss = 1,0, chu kỳ 0,5 s. Công cụ kiểm SHA-256 của mã và cấu hình benchmark theo manifest cũ. Chạy lại 100 lượt đánh giá cũ và đối chiếu từng lượt với bảng gốc.
- Tạo 200 lượt mới bằng seed gốc `20261212`, 40 lượt cho mỗi họ quỹ đạo, với seed lượt tách khỏi cả 500 seed của đợt trước. Hai policy chạy trên cùng pose, tải ngoại sinh, pha phục vụ và queue ban đầu. Queue mỗi policy tiếp tục tiến hóa theo hành động riêng. Policy giữ nguyên từ lúc bắt đầu, dữ liệu mới dùng để đánh giá. Tệp khám phá ở tập mới dùng để kiểm tra phân phối và thông tin bị mất, tách với hai rollout policy.
- Mốc tức thời chọn theo cùng phần thưởng rời rạc v1.1 và cùng chi phí đổi Gateway, ưu tiên giữ Gateway khi bằng điểm. Đây là mốc chẩn đoán. RSSI thuần và SAW + Hysteresis + TTT cần phép so sánh riêng. Khoảng bootstrap ghép cặp dùng 2.000 lần lấy mẫu theo lượt và giữ tỷ trọng năm họ quỹ đạo. Các kết quả mô tả generator hiện tại với seed độc lập. Thiết kế chưa kiểm tra generator khác hay vận hành SITL/RF. [Báo cáo benchmark gốc](MDP_RESEARCH_FINAL_REPORT.md) · [Manifest kiểm chứng](../out/mdp_model_validation_20261212/manifest.json) · [Trace khám phá mới](../out/mdp_model_validation_20261212/independent_behavior.csv)

## 2. Chất lượng thống kê của 350 cặp

Fit có 19.018 chuyển tiếp, gồm 18.950 bước khám phá và 68 can thiệp từ snapshot. Gộp can thiệp về lượt nguồn khi đếm độ đa dạng. Mười hàng đông nhất chiếm 13.732 bước, khoảng 72,2%. Ví dụ hàng `((A,2,0,0), A)` có 3.426 bước từ 240 lượt nguồn, trong khi 65 hàng chỉ có một bước. Có 67 hàng từ một lượt nguồn và 172 hàng từ dưới năm lượt nguồn. Trung vị là 5 lượt nguồn mỗi hàng. Chỉ số tập trung `(Σ n_r)² / Σ n_r²` có trung vị 4,06. Chỉ số này mô tả phần đóng góp tập trung vào các lượt nào, chưa ước lượng cỡ mẫu hiệu dụng sau tự tương quan.

| Bước fit mỗi cặp | Số cặp | Bước khám phá mới thuộc cặp này | Successor mới trong các bước đó |
| ---: | ---: | ---: | ---: |
| 1 | 65 | 79 | 45 (57,0%) |
| 2–4 | 92 | 183 | 36 (19,7%) |
| 5–19 | 107 | 604 | 61 (10,1%) |
| ≥20 | 86 | 11.603 | 62 (0,53%) |

Trong 12.482 bước khám phá mới, 13 bước gặp cặp chưa có trong fit. Thêm 204 bước gặp successor mới dù cặp đã có. Với 44 cặp có ít nhất 30 bước ở cả fit và tập mới, trung vị khoảng cách biến thiên toàn phần giữa hai phân phối thực nghiệm là 0,079, lớn nhất 0,159. Khi bỏ lượt nguồn đóng góp nhiều nhất, 67 hàng mất toàn bộ dữ liệu. Trong 283 hàng còn dữ liệu, 49 hàng dịch chuyển phân phối ít nhất 0,20. Đây là phép đo độ nhạy của bảng đếm, chưa tách biến động do mẫu ít khỏi thay đổi do quỹ đạo và trạng thái bị nén. Các hàng thưa không cản solver hội tụ, nhưng có thể làm sai xếp hạng hành động. [Thống kê từng cặp](../out/mdp_model_validation_20261212/pair_statistics.json)

## 3. Phân loại 99 trạng thái ngoài tập xây dựng

Các nhóm dưới đây loại trừ nhau. Khoanh vùng khả thi bằng vị trí, quy tắc khởi tạo/chuyển Gateway và khoảng queue. Bao biên chạy trên 700 lịch gồm 500 lượt gốc và 200 lượt mới. Kết quả loại trừ theo lịch mẫu áp dụng cho các lịch cố định đó. Chứng minh cấu trúc áp dụng cho quy tắc quỹ đạo của generator.

| Nhóm | Số trạng thái | Căn cứ |
| --- | ---: | --- |
| Có quan sát ngoài fit | 9 | Cả 9 xuất hiện trong trace khám phá mới, 4 đã có trong tập chọn hoặc đánh giá gốc. Ví dụ `(A,1,1,2)`. |
| Bất khả thi theo cấu trúc `NONE` + phủ cả ba | 27 | Mọi điểm trong giao ba vùng nằm trong tam giác tâm trạm và cách ít nhất một trạm ≤34,641 m. Từ ngoài cả ba vùng cần dịch ngang hơn 5,359 m để đến một điểm như vậy, vượt cận 3,75 m mỗi mẫu. Mọi đầu mút có thể khởi tạo của năm họ cũng nằm ngoài giao ba vùng ngay cả với dịch chuyển cho phép. |
| Bị loại bởi mặt nạ phủ và tuyến ở bước trước | 28 | Trong các lịch mẫu đã xét, không có bước nào có mặt nạ phủ đó và Gateway phục vụ hợp lệ theo phủ ở bước trước. Bước đầu dùng `NONE`. |
| Bị loại bởi khoảng điểm dù cho queue chạy hết [0,512] | 22 | Với hình học và vận tốc của từng mẫu, RSSI và RT đã cố định. Hai biên q cho cận của mức chất lượng. Tổ hợp yêu cầu nằm ngoài cận ở mọi mẫu có mặt nạ và g tương ứng. |
| Bị loại sau khi thêm cận queue | 8 | Lan truyền cận từng hàng đợi theo cập nhật tải, rồi siết cận theo hành động bước trước. Đây là bao ngoài theo từng queue. |
| Còn trong bao ngoài, chưa quan sát | 5 | Từng mức riêng vượt qua các cận. Tính khả thi đồng thời của bộ ba và lịch sử hành động vẫn chưa xác nhận. |

Ràng buộc g áp dụng cho phủ ở bước trước. Trạng thái g là Gateway vừa mất phủ ở bước hiện tại vẫn có thể xuất hiện. Tỷ lệ 157/256 dùng mẫu số tổ hợp lý thuyết. Tỷ lệ này không biểu thị phần trăm các trạng thái khả thi đã thu được. [Danh sách 99 trạng thái và cận hình học](../out/mdp_model_validation_20261212/unseen_states.json)

## 4. Mất thông tin khi rời rạc hóa SAW

Trên 15.721 mẫu liên kết khả dụng trong trace khám phá mới, sai lệch giữa điểm SAW và trung điểm đại diện của mức có MAE **0,08035**, RMSE **0,09351** và cực đại **0,16666** trên thang [0,1]. Trong 4.047 cặp Gateway cùng khả dụng, 814 cặp cùng mức dù điểm SAW có thể cách nhau đến **0,31818**. Có 425/814 cặp cùng mức chênh ít nhất 0,10 điểm. Rời rạc hóa giữ thứ tự nghiêm ngặt khi hai điểm rơi vào hai mức khác nhau. Trong cùng mức, nó xóa khoảng cách và thứ tự.

Tại đúng các snapshot đã ghi, nếu dùng điểm SAW liên tục để xếp lựa chọn tức thời và giữ nguyên chi phí đổi 0,1, khuyến nghị khác ở **242/3.021** bước có nhiều Gateway, khoảng 8,0%. Trong những bước đó, khoảng cách điểm liên tục sau chi phí trung bình là 0,08329. Đây là phép so chẩn đoán trên cùng snapshot, chưa chạy policy mới hay đo lợi ích của việc tăng số mức. Score liên tục còn gộp tín hiệu, RT và tải. Chỉ tăng số mức cũng chưa khôi phục các thành phần hoặc lịch sử của chúng. [Chẩn đoán lượng tử hóa](../out/mdp_model_validation_20261212/quantization.json)

## 5. Kiểm chứng giả thiết Markov

**Phản ví dụ trực tiếp.** Trong lượt mới `validation-ab-001`, tại bước 37, hai lịch sử hành động khả thi đạt cùng `s=(B,0,1,0)`, cùng vị trí, vận tốc và tải ngoại sinh. Giữ nguyên hành động B ở cả hai nhánh. Hai queue nguồn lần lượt là `[136,512,0]` và `[222,512,0]`. Sau cập nhật, A vừa vào phủ, queue khác nhau `125` và `211`, tạo `s'=(B,3,1,0)` và `s'=(B,2,1,0)`. Có **279 bộ lượt–bước–hành động** có ít nhất một cặp lịch sử như vậy. Điều này bác bỏ tính gộp Markov chính xác của phép chiếu đối với mọi lịch sử trong simulator. Mô hình tần suất gộp vẫn có thể làm xấp xỉ hữu ích cho phân phối khám phá cụ thể. [Ví dụ replay và chẩn đoán](../out/mdp_model_validation_20261212/markov.json) · [Givan, Dean và Greig về tương đương trạng thái](https://www.sciencedirect.com/science/article/pii/S0004370202003764)

**Kiểm tra dự báo trên lượt mới.** Trong cùng họ quỹ đạo và cùng `(s,a)`, so bảng phân phối gộp với bảng phân theo hướng tiến gần hay ra xa Gateway được chọn, hoặc theo việc bộ mức chất lượng vừa đổi ở bước trước. Ước lượng hai bảng từ trace khám phá fit gốc, loại can thiệp. Mỗi nhóm cần ít nhất 30 bước và 5 lượt ở cả fit và tập mới. Dùng Brier đa lớp, càng thấp càng tốt. Độ chênh lấy trung bình theo lượt, với cùng tập bước được chấm cho hai bảng.

| Thông tin bổ sung dùng để chẩn đoán | Ô đủ dữ liệu | Bước chấm mới | Δ Brier có điều kiện − gộp [bootstrap 95%] |
| --- | ---: | ---: | --- |
| Hướng chuyển động theo Gateway được chọn | 19 | 8.104 | −0,006752 [−0,008398, −0,005195] |
| Bộ mức chất lượng vừa đổi hay giữ nguyên | 10 | 5.521 | +0,000244 [−0,000838, +0,001430] |

Hướng chuyển động bổ sung thông tin dự báo trong các ô có đủ số liệu. Dấu hiệu đổi mức một bước chưa cải thiện dự báo rõ. Các ô đạt ngưỡng tập trung vào liên kết đơn khả dụng, nên phép đo này chưa chứng minh hướng chuyển động sẽ cải thiện quyết định trong vùng giao Gateway. Hai bảng chỉ phục vụ chẩn đoán. Policy rollout vẫn dùng trạng thái v1.1. [Kết quả theo họ quỹ đạo](../out/mdp_model_validation_20261212/markov.json) · [Gneiting và Raftery về Brier đa lớp](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf)

## 6. Mục tiêu chiết khấu và kết quả độc lập

Solver tối ưu tổng chiết khấu trên mô hình chuyển tiếp đã fit. Điểm công bố gốc chia tổng thưởng cho số bước của từng lượt rồi lấy trung bình các lượt. Hai mục tiêu gán trọng số khác nhau. Với γ = 0,8, khoảng 89,3% khối lượng chiết khấu vô hạn nằm trong 10 bước đầu, tương ứng 5 s. Để kiểm tra sự khác biệt này, chấm cả tổng chiết khấu hữu hạn từ bước đầu và điểm chiết khấu chuẩn hóa `Σγᵗrₜ / Σγᵗ` trên cùng rollout. Mục tiêu solver còn dựa trên chuyển tiếp gộp và kéo dài vô hạn, trong khi rollout kết thúc ở điểm cuối quỹ đạo. [Định nghĩa chiết khấu](https://inst.eecs.berkeley.edu/~cs188/textbook/mdp/markov-decision-processes.html)

| Chỉ tiêu | 100 lượt gốc, MDP / tức thời | 200 lượt độc lập, MDP / tức thời |
| --- | ---: | ---: |
| Điểm trung bình không chiết khấu | 0,549780 / 0,551060 | 0,531631 / 0,531915 |
| Tổng chiết khấu hữu hạn, trung bình theo lượt | 1,913675 / 1,914673 | 1,685185 / 1,686313 |
| Điểm chiết khấu chuẩn hóa | 0,385501 / 0,385701 | 0,339838 / 0,340063 |
| Đổi Gateway | 209 / 192 | 451 / 381 |
| Ping-pong trong 5 s | 19 / 5 | 52 / 9 |
| Bước ngoài phủ | 141 / 141 | 295 / 295 |
| Bước cần dự phòng của MDP | 4 | 20 |

Trên 200 lượt mới, chênh trung bình không chiết khấu là **−0,000285** [−0,001005, +0,000459]. Chênh tổng chiết khấu hữu hạn là **−0,001128** [−0,002046, −0,000413]. Cả hai theo chiều MDP trừ tức thời. Chênh lệch nhỏ và vẫn theo cùng chiều khi kiểm tra chiết khấu. Việc MDP chưa cho thấy lợi thế xuất hiện dưới cả hai cách chấm. Trên tập mới, MDP thu thêm khoảng **+0,000108** điểm/bước trước phí đổi, nhưng trả thêm **0,000393** điểm/bước phí đổi khi tính theo trọng số lượt. Khoảng bootstrap mô tả cùng họ generator đã chọn, chưa bao phủ sai khác giữa các môi trường. [Kết quả ghép cặp và điểm từng lượt](../out/mdp_model_validation_20261212/paired_results.json)

## 7. Vì sao MDP có nhiều ping-pong hơn

- **Có thể giữ tuyến ở lần đổi đầu.** Cả 52 sự kiện mới bắt đầu khi Gateway đang phục vụ còn trong vùng phủ. 50 lần quay lại cũng còn lựa chọn giữ tuyến. Không có sự kiện nào trong 52 sự kiện sử dụng dự phòng ở hai quyết định đổi. Chênh lệch là **+0,215 sự kiện/lượt** với khoảng bootstrap 95% [+0,130, +0,305]. Trung vị thời gian quay lại của MDP là 0,5 s. Có 33 sự kiện thuộc họ C–A qua vùng giao, 19 thuộc họ ra ngoài phủ.
- **Lợi ích tương lai trong mô hình lấn át chi phí đổi.** 41/52 lần đổi đầu khác lựa chọn tức thời tại đúng trạng thái mà MDP gặp. 31/52 lần đổi đầu có thưởng ngay thấp hơn giữ tuyến, trong đó 17 lần có hai Gateway cùng mức. Có 41/52 lần mà hàng của hành động được chọn có dưới 5 bước fit. 21/52 successor thực tế chưa có trong hàng trạng thái–hành động tương ứng. Những dấu hiệu này liên hệ các lần đổi dư với dự báo trên hàng thưa. Chúng chưa tách riêng ảnh hưởng của mẫu ít và phần trạng thái bị gộp.
- **Đối chiếu replay giữ tuyến.** Từ snapshot ngay trước mỗi lần đổi, chạy nhánh chọn Gateway đã ghi và nhánh giữ Gateway, sau bước đầu cả hai dùng cùng policy MDP đã khóa. Giữ nguyên tải ngoại sinh và quỹ đạo, tính tổng thưởng chiết khấu đến cuối lượt. Trong 52 lần đổi đầu, **34 lần** đổi cho điểm thấp hơn giữ, trung vị chênh **−0,020**. Đây là kết quả có điều kiện trên các tình huống đã thành ping-pong. 18 lần còn lại có lợi trong replay. Khi đã xảy ra lần đổi đầu, quay lại có thể là cách phục hồi có lợi, nên phạt toàn bộ lần quay lại sẽ gộp cả phục hồi.
- **Ví dụ tái lập.** `validation-ca-002`, bước 19, `(C,2,2,1)`: mô hình cho Q(B)=3,733 và Q(C)=2,975. Hàng chọn B chỉ có một quan sát. Successor thực tế là `(B,2,2,1)` và chưa được thấy trong hàng. Sau 0,5 s, policy quay về C dù B còn khả dụng và thưởng tức thời giảm 0,433 so với giữ B. Khi replay quyết định bước 19, chênh tổng chiết khấu đổi B trừ giữ C là −0,0424. Chuỗi đổi qua lại B ↔ C với cùng bộ mức (2,2,1), tính cả hai chiều bắt đầu, chiếm 20/52 sự kiện mới. [Từng cặp ping-pong, hỗ trợ và replay](../out/mdp_model_validation_20261212/ping_pong.json)

## 8. Quyết định đối với v1.1

**Giữ nguyên v1.1 làm mốc đối chứng.** Điểm yếu có bằng chứng nằm ở độ tin cậy của một số hàng dùng để chọn hành động và mức độ đầy đủ của trạng thái. Value Iteration vẫn giải được bài toán Bellman trên bảng đã fit. Phép kiểm chứng chưa chỉ ra lý do sửa công thức thưởng, trọng số SAW, γ hay hệ số chi phí để cải thiện điểm.

Nếu mục tiêu tiếp theo là dự báo và chọn tuyến tốt hơn, thử riêng một ứng viên mở rộng trạng thái với hướng chuyển động và thông tin queue trước khi chọn cách chia mức mới. Ghi thêm lượt độc lập cho các cặp trong vùng giao, nhất là những hàng phát sinh B ↔ C. Lặp phép so giữ tuyến trên tất cả quyết định đủ điều kiện, đo trên các họ quỹ đạo hoặc generator ngoài mẫu, rồi so với RSSI và SAW + Hysteresis + TTT trên cùng điều kiện. Chỉ cân nhắc sửa mô hình nghiên cứu chính sau khi phần mở rộng cải thiện dự báo và chất lượng quyết định trên dữ liệu giữ lại. Dashboard tiếp tục tạm hoãn.

### Tái lập

Công cụ mới đọc bộ bằng chứng cũ và xuất CSV/JSON vào một thư mục mới. Các khoảng lấy mẫu, seed và hàm điểm nằm trong mã. Chạy từ thư mục gốc.

```bash
python3 scripts/validate_mdp_model.py out/mdp_research_20261211 out/mdp_model_validation_new
python3 tests/test_mdp_handover.py
```

Tái tạo nguyên 100 lượt đánh giá gốc. Hai lần chạy công cụ với `PYTHONHASHSEED` khác nhau cho tám tệp đầu ra giống từng byte. Bộ kiểm thử MDP hiện có đạt 6/6. Các thay đổi của đợt này gồm báo cáo, công cụ kiểm chứng và bằng chứng cục bộ. [Mã kiểm chứng](../scripts/validate_mdp_model.py) · [Manifest đầu vào](../out/mdp_model_validation_20261212/manifest.json)
