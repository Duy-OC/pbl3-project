# Phân tích độ nhạy

Giữ cấu hình v1.1 làm bản đối chiếu chính. Thử độ nhạy trên các bản cấu hình/tập dữ liệu ghi riêng, với yếu tố và mốc cố định trước trên tập pilot. Các mức thử dưới đây là nhóm biến cần khảo sát, chưa xác lập là tham số tối ưu.

| Yếu tố | Cách khảo sát dự kiến | Kết quả hiện có |
| --- | --- | --- |
| Nhãn LoS/NLoS và suy hao | Giữ cùng vị trí để so nhãn 0/15 dB. Khi có số liệu RF hoặc nguồn tham số phù hợp, mới khảo sát biến thiên suy hao và cơ chế theo vật cản lúc chạy. | Đã tái tạo chênh 15 dB theo giả thiết trên 24 cặp. PENDING hiệu chuẩn. |
| Quỹ đạo, tốc độ, vùng chồng lấn | So ca thẳng, đổi hướng, biên, hover. Thay bán kính hoặc vị trí chỉ trong các kịch bản đánh dấu riêng. | Một ULog lịch sử cho transform và kết quả hình học. PENDING sai số RT và độ nhạy chuyển tuyến. |
| Queue, lịch lấy mẫu và tải nền | Thử từ rỗng đến đầy, tải dồn, thời lượng xung và pha so với lịch lấy mẫu. Tách mức tức thời, cực đại và tổng khung xử lý. | PASS sáu mức. Tài liệu GĐ3–4 đã ghi ca các đợt ngắn rơi giữa mẫu q. PENDING phân bố trong SITL. [Nghiệm thu GĐ3–4](../STAGE_03_04_ACCEPTANCE.md) |
| Hysteresis, TTT và hold | Giữ RSSI mặc định 5 dB/1 s/3 s cho baseline. Khảo sát H theo điểm và TTT của SAW trên pilot riêng, ghi tỷ lệ trễ đổi và ping-pong. | PASS hành vi unit/integration theo tham số thử. PENDING vùng tham số theo đường bay. |
| Gamma, chi phí đổi/mất lựa chọn | Khi có bộ đếm đáng tin, cố định dữ liệu từng lần, thay gamma và từng chi phí, báo tỉ lệ policy đổi và các trạng thái quyết định được. | Fixture 5 chuyển tiếp cho thấy tăng chi phí thử từ 0,1 lên 2 đổi quyết định của (A,1,3,0) từ B sang A với cùng gamma 0,8 và chi phí mất 1. Đây là kiểm tra code. [Nghiệm thu GĐ5](../STAGE_05_REPORT.md) |
| Độ tuổi mẫu, độ lệch, N | Ghi tỉ lệ mất snapshot, sai biệt load join, xuất hiện stale và CPU/RAM theo các cấu hình N mà tầng kết nối hỗ trợ. | PASS 1/3/4 về tương thích. PENDING hiệu suất và sai lệch đồng hồ. |

**PENDING** dải quét, số lượt lặp, tiêu chí lựa chọn tham số và độ bất định thực nghiệm. Nếu thay nhiều yếu tố, dùng ma trận và phân tầng đã khai báo để tách ảnh hưởng tương tác. [Phương án thống kê](07_STATISTICAL_ANALYSIS.md)
