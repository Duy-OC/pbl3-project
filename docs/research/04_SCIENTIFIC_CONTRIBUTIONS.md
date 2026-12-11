# Đóng góp đã có và nội dung cần chứng minh

1. **Hiện vật kỹ thuật.** Một hệ PX4 SITL/Gazebo–Proxy–Gateway–Central–QGC có cấu hình Gateway theo ID, cổng phủ mô phỏng, log metric và hai đường quyết định trực tuyến. Có kiểm thử bytes, queue, ACK và nguồn thiếu. [Audit kỹ thuật](../PROJECT_TECHNICAL_AUDIT.md)
2. **Pipeline phân tích ngoại tuyến.** Ghép log có nguồn, lượng tử hóa theo v1.1, đếm chuyển tiếp từ quan sát, giới hạn phép giải ở vùng đủ dữ liệu và trả trạng thái chưa có policy khi thiếu. Fixture kiểm toán tính và truy vấn. [Báo cáo GĐ5](../STAGE_05_REPORT.md)
3. **Cơ sở đối chiếu giả thiết.** CSV 24 cặp vị trí–Gateway kiểm tra hình học và suy hao tổng hợp, có ULog lịch sử để đối chiếu transform. Hai nguồn kiểm tra những khía cạnh khác nhau của mô phỏng. [LoS/NLoS](../STAGE_03_LOS_NLOS_REVIEW.md) · Đối chiếu ULog (`out/pre_stage06_audit/stage01_ulog_replay.json`)

**PENDING** đóng góp thực nghiệm cho bài báo là bộ kịch bản, log có thể công bố theo quyền sử dụng, phép so sánh đối chứng và phân tích độ bất định. Lợi ích về mất gói, thời gian gián đoạn, thông lượng, độ ổn định và tính mới học thuật đều chờ bằng chứng. [Khoảng trống cần kiểm chứng](02_RESEARCH_GAP.md)
