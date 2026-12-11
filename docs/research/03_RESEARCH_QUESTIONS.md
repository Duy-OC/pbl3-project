# Câu hỏi nghiên cứu

| Mã | Câu hỏi | Bằng chứng để trả lời | Trạng thái |
| --- | --- | --- | --- |
| RQ1 | RT ước lượng hình học, RSSI tổng hợp và tải queue có được ghi nhất quán khi UAV qua biên hoặc đổi hướng? | Ghép pose, velocity, RT dự báo/quan sát và Gateway/Central. Báo sai số RT, độ đầy đủ và chênh time join theo đường bay. | PENDING SITL đồng bộ. Đã PASS fixture và một ULog lịch sử cho hình học vị trí. |
| RQ2 | Trong điều kiện ghép cặp, RSSI và SAW + H/TTT khác nhau thế nào về gián đoạn telemetry và chi phí chuyển? | Kịch bản đồng thuận và có đánh đổi, log định danh gói, gap, mất gói, throughput và số lần đổi. | PENDING kết quả hiệu năng. Đã PASS giao dịch trong loopback. |
| RQ3 | Trạng thái v1.1 và dữ liệu chuyển tiếp đang có hỗ trợ chính sách MDP ngoại tuyến ở đâu? | Độ phủ trạng thái–hành động, tập khép kín, cỡ mẫu từng hàng, kiểm tra ảnh hưởng lịch sử và kiểm định trên lượt giữ lại. | PENDING dữ liệu có nhãn hành động đủ đại diện. |
| RQ4 | Kết luận thay đổi ra sao khi đổi tải, tốc độ, mẫu log, cấu hình phủ và số Gateway? | Phân tích độ nhạy có baseline cố định, đo CPU/RAM/latency ở cấu hình N được phép chạy. | PENDING benchmark và số liệu lặp. Đã kiểm kết nối 1/3/4 Gateway. |

Các câu hỏi áp dụng cho phân hệ truyền thông của hệ thống quan trắc. Ghi trước kịch bản, cửa sổ đo, phương pháp đối chứng và tiêu chí loại dữ liệu. [Thiết kế phép thử](05_EXPERIMENTAL_METHODOLOGY.md) · [Kế hoạch thống kê](07_STATISTICAL_ANALYSIS.md)
