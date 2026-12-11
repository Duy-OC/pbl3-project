# Kế hoạch phân tích thống kê

**PENDING kết quả thống kê so sánh.** Bằng chứng hiện có là hồi quy, ULog hình học đơn lẻ, đối chiếu đồng nhất CSV và fixture thuật toán. Chúng chưa cung cấp phân phối hiệu năng giữa các phương pháp.

- Đơn vị lặp là **lượt bay/trace có seed hoặc điều kiện độc lập**. Mẫu 500 ms và nhiều sự kiện trong một lượt phụ thuộc nhau. Ghép cặp RSSI, SAW và khi đủ chính sách, MDP trên cùng kịch bản, cùng quỹ đạo và quy luật tải, sau đó tính chênh lệch theo cặp. Báo số lượt, số lượt loại, số cặp đầy đủ và tổng gói gửi/nhận.
- Chọn trước một kết quả chính phù hợp câu hỏi nghiên cứu, chẳng hạn mất telemetry theo v1.1. Báo thêm gap, throughput, số switch thành công và ping-pong trên các cửa sổ giống nhau. Với gap, báo cả số cơ hội handover và tỷ lệ có hai mốc nhận. Lượt không xuất hiện switch cần phân tích như một loại kết cục của chính sách.
- Báo trung vị, IQR và đuôi phân phối có đủ mẫu, hoặc trung bình và phân tán khi phù hợp. Trình bày chênh lệch theo kịch bản và khoảng tin cậy theo cặp. Với mất gói, phân biệt tỷ lệ tổng theo số gói và tỷ lệ trung bình theo lượt; hai tổng hợp dùng trọng số khác nhau. Phù hợp hơn cả là giữ cụm theo lượt hoặc theo cặp khi bootstrap, khi số lượt độc lập đủ. Chọn thủ tục chính thức và cỡ mẫu từ pilot chứ chưa ghi một cỡ mẫu tùy ý.
- Ghép RT dự báo với RT quan sát theo cùng Gateway/lượt và tách ca không thấy lần ra vùng. Tính sai số trên phần có hai mốc, báo tỷ lệ bị kiểm duyệt và giữ cận dưới. Kiểm tra sai lệch khi đoạn đổi hướng, hover và quay đầu làm tăng xác suất thiếu.
- Cho MDP, công bố số mẫu từng hàng (s,a), số đích quan sát, tỷ lệ trạng thái đủ action và tỷ lệ thuộc tập khép kín. Cần kiểm tra độ nhạy theo việc bỏ cả lượt và khả năng dự báo trên lượt giữ lại. Sự khác biệt của phân phối trạng thái kế tiếp theo lịch sử với cùng (s,a) là tín hiệu kiểm tra giả thiết Markov. Hàng thiếu vẫn để trống, kể cả khi một phép thử thu được số thực nghiệm ít.
- Giữ nguyên quy tắc chọn endpoint chính, ngưỡng đạt và cách xử lý loại nhiều phép so sánh trước khi xem tập đánh giá. Mức ý nghĩa, phương án xử lý đa kiểm định, độ lớn hiệu ứng quan tâm và số lượt vẫn **PENDING** đến khi có pilot và kế hoạch khóa.

[Xem thiết kế và định nghĩa chỉ số](05_EXPERIMENTAL_METHODOLOGY.md) · [Kết quả thực sự có](09_RESULTS_DISCUSSION.md)
