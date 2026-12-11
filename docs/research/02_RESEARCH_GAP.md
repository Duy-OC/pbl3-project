# Khoảng trống cần kiểm chứng

## Khoảng trống trong bộ dữ liệu dự án

- Cơ chế chuyển tuyến đã hoạt động trên loopback. Nhóm còn thiếu bộ lượt bay SITL có thứ tự thời gian và điều kiện ghép cặp để biết cơ chế nào có lợi khi RSSI, thời gian lưu trú và tải cho các xếp hạng khác nhau. [Nghiệm thu GĐ5](../STAGE_05_REPORT.md)
- Các CSV metric có thể ghép theo Gateway và phiên. Chúng chưa có định danh gói và lịch sử tuyến đầy đủ tại hai đầu để suy mất gói, khoảng trống và thông lượng trên cùng cửa sổ. [Audit kỹ thuật](../PROJECT_TECHNICAL_AUDIT.md)
- MDP đã có pipeline. Log do một đối chứng sinh ra chỉ quan sát hành động đã chọn. Nhóm thiếu dữ liệu cho các hành động thay thế, kết quả có điều kiện theo trạng thái và độ nhạy theo chi phí. [Phạm vi MDP](../STAGE_05_REPORT.md#c-mdp-ngoại-tuyến-và-chi-phí-chuyển-giao)

## Phạm vi vấn đề nghiên cứu

Trong tuyến quan trắc diện rộng, UAV có thể đi qua vùng chồng lấn, đổi hướng hoặc tạm dừng. Phân hệ mạng cần duy trì telemetry và kiểm soát đường lệnh theo mô hình đã đặc tả. Câu hỏi có thể kiểm chứng là tác động của các cách chọn Gateway lên liên tục dữ liệu trong những điều kiện này. Cần so sánh bằng dữ liệu đầu cuối và báo cả ca không đủ bằng chứng.

**PENDING** xác định khoảng trống mang tính học thuật sau khi tổng quan có hệ thống. MDP trong handover và quyết định đa tiêu chí đều đã có công trình liên quan. Phạm vi mới, mức tương đồng và giá trị so sánh trong bối cảnh ứng dụng phải được đối chiếu trước khi đặt tuyên bố đóng góp. [Công trình liên quan](01_RELATED_WORK.md)
