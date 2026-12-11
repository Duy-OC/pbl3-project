# Kết quả đã có và phạm vi diễn giải

| Bằng chứng | Kết quả | Diễn giải |
| --- | --- | --- |
| ULog GĐ1 đã tái tính | 58.012 mẫu xy/z hợp lệ trùng miền thời gian ground truth, 4.149 mẫu cùng ngoài cả ba vòng, P95 ngang 0,470262 m | Re-analysis của một lượt SITL lịch sử, có giá trị cho transform và hình học của lượt đó. ULog replay (`out/pre_stage06_audit/stage01_ulog_replay.json`) |
| LoS/NLoS ngoại tuyến | 24 cặp vị trí–Gateway. Trong 12 cặp trong phủ có 9 LoS, 3 NLoS theo phép giao. Cùng vị trí, hai cột RSSI lệch 15 dB. CSV tái tạo trùng bản lưu. | Kiểm tra nhãn hình học và giả thiết log-distance. [Rà soát LoS/NLoS](../STAGE_03_LOS_NLOS_REVIEW.md) |
| Queue và CSV | Sáu mức q/Q. Nghiệm thu GĐ3–4 đối chiếu chính xác 75 dòng tải và phát hiện 6/6 xung ngắn nằm giữa mốc mẫu trong ca thử đó. | Kiểm chứng đếm và đồng nhất dữ liệu. Tải snapshot có điểm mù giữa mẫu. [Nghiệm thu GĐ3–4](../STAGE_03_04_ACCEPTANCE.md) |
| Logic đổi tuyến | RSSI và SAW đều A → B trong các fixture riêng. Ca SAW kiểm tra lệnh đến UAV giả lập sau ACK. | Kiểm chứng đường thực thi và định tuyến trên loopback. Điều kiện fixture khác nhau nên chưa so hiệu năng. [Báo cáo GĐ5](../STAGE_05_REPORT.md) |
| MDP | 5 chuyển tiếp tổng hợp, 2/256 trạng thái có quyết định ở bộ fixture. Log SAW thụ động thiếu nhãn sinh 0 chuyển tiếp dùng được cho MDP. | Chứng minh hành vi solver và cơ chế báo thiếu dữ liệu. Mức phủ mẫu và policy từ dữ liệu SITL còn thiếu. [Báo cáo GĐ5](../STAGE_05_REPORT.md) |
| Hồi quy bản hiện tại | Build PASS, 3 chương trình unit PASS, MDP 6/6, Gateway–Central–Proxy 11/11, Proxy 5/5 | Đánh giá chức năng ở môi trường thử đang có. [Audit](../PROJECT_TECHNICAL_AUDIT.md) |

**PENDING** bảng PLR, gap, throughput, ping-pong, ACK latency, hiệu ứng ghép cặp, độ phân tán và độ ổn định theo seed/tải trong SITL. Khi có dữ liệu, thảo luận song song các ca cải thiện, tương đương, kém và thiếu kết luận. Giới hạn ngoại suy theo giả thiết mô phỏng, tải và bộ quỹ đạo đã đo.
