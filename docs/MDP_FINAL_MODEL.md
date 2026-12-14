# Quyết định cuối cùng về MDP ngoại tuyến

**Ngày 14/12/2026, chưa chọn policy MDP nào làm mô hình chính thức của PBL3.** Reward v1.1 tức thời là quy tắc tham chiếu chính cho quyết định trong benchmark. Quy tắc chọn hành động có r(s,a) lớn nhất, nếu hòa ưu tiên trạm đang phục vụ rồi thứ tự Gateway trong mã. SAW + Hysteresis + TTT tiếp tục là đối chứng ưu tiên ổn định. V1.1, v1.2 rút gọn và v1.2 chi tiết là các mốc lịch sử. [Mã đối chứng](../scripts/benchmark_mdp.py) · [Kết quả kiểm chứng](MDP_FINAL_EVALUATION.md)

| Tiêu chí | Bằng chứng |
| --- | --- |
| Tính đúng toán học | Solver mới khớp nghiệm giải tích và nghiệm đánh giá policy bằng hệ tuyến tính. Có kiểm tra terminal, xác suất không hợp lệ, giới hạn hội tụ và biên thiếu hỗ trợ. |
| Phù hợp của trạng thái | Thêm ngữ cảnh giúp dự báo cùng lớp đích. Trạng thái chi tiết vẫn bỏ biến tải và hình học, chưa có căn cứ xác nhận tính Markov. |
| Độ tin cậy | Fit có 27.918 bước. Bản chi tiết có 2.120/4.339 hàng chỉ từ một lượt. Cả ba biểu diễn đều thiếu trạng thái có hai lựa chọn đủ dữ liệu ở độ sâu 4. |
| Tổng quát hóa | Hai tập mới 225 lượt mỗi tập. Ứng viên xác nhận có hành vi giống hệt tức thời. V1.1 và v1.2 lịch sử có J thấp hơn và nhiều ping-pong hơn tức thời trên cả hai tập. |
| Chi phí | Tức thời quét các Gateway khả dụng và không cần học bảng. Với mô hình thưa, một lần quy hoạch lùi duyệt tối đa O(H·E) cạnh và dùng O(S+E) bộ nhớ, chưa kể bộ đếm lượt nguồn. Giải vô hạn cần thêm bước lọc miền và O(I·E) cho I vòng Bellman. |
| Giải thích và tái lập | Quy tắc tham chiếu truy được từ mức k, trạm phục vụ và phí đổi. Manifest, policy, dữ liệu từng lượt và kiểm chứng nghiệm có thể chạy lại. |

## Chuẩn chung cho nghiên cứu tiếp

Dùng [mdp_offline.py](../scripts/mdp_offline.py) làm bộ công cụ kiểm chứng ngoại tuyến. Ký hiệu s, a, r, P̂ thống nhất với v1.1. Kết thúc lượt ghi thành trạng thái hấp thụ ⊥ với V(⊥)=0. Bảng chuyển học từ hành động đã thực thi trong bộ sinh. Kiểm tra xác suất, miền được hỗ trợ và lựa chọn thay thế trước khi diễn giải nghiệm. Công cụ lập kế hoạch 4 bước là ứng viên đã được thử, chưa phải policy chính.

### Công thức thực thi trong benchmark

| Đại lượng | Đặc tả |
| --- | --- |
| Điểm liên kết | Sᵢ = [clip((RSSIᵢ+90)/50,0,1) + clip(RTᵢ/10,0,1) + 1−qᵢ/512]/3. Vùng phủ ngang 40 m. RSSI theo log-distance với p₀ = −40 dBm, n = 2, d₀ = 1 m và suy hao giả định 0/15 dB. |
| Biểu diễn thô | s = (g,k_A,k_B,k_C), với kᵢ=0 khi xác nhận ngoài phủ và kᵢ=1+min(2,⌊3Sᵢ⌋) khi trong phủ. Metric thiếu tách khỏi trạng thái ngoài phủ. |
| Reward | Khi chọn a trong phủ, r(s,a) = (2kₐ−1)/6 − 0,1·I(g và a là hai Gateway khác nhau). Nếu không có Gateway trong phủ, chọn NONE và nhận −1. Sau NONE, UAV vẫn có thể kết nối lại ở bước sau. |
| Kernel | P̂(s′∣s,a) = N(s,a,s′)/Σᵤ N(s,a,u) trên hàng có dữ liệu. Đích ⊥ chỉ dùng khi thực sự kết thúc lượt. |
| Kiểm tra quy hoạch lùi | V_d(s) = maxₐ[r(s,a)+0,8·Σₛ′P̂(s′∣s,a)V_{d−1}(s′)]. V₀ và V_d(⊥) bằng 0. Khi d>1, chỉ so các hành động có mọi đích thuộc miền đã giải ở d−1 hoặc là ⊥. |

Để mở lại việc chọn MDP, cần dữ liệu độc lập cho nhiều hành động trong cùng ngữ cảnh, dự báo đủ tin cậy để thay đổi thứ hạng hành động và chênh lệch có ích lặp lại trên môi trường giữ riêng. Mục tiêu chất lượng đầu cuối còn cần ID gói, timestamp, byte nhận và hành động/chuyển tuyến đã xác nhận. [Căn cứ toán học](MDP_THEORETICAL_REVIEW.md) · [Độ phủ và tái lập](MDP_FINAL_EVALUATION.md)
