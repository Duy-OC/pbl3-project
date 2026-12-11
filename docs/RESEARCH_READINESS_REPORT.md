# Báo cáo sẵn sàng nghiên cứu

**Tên đề tài giữ nguyên**

Thiết kế và mô phỏng hệ thống mở rộng vùng kết nối UAV bằng cơ chế chuyển giao giữa nhiều Gateway sử dụng PX4.

**Phạm vi nghiên cứu**

Ứng dụng định hướng là quan trắc môi trường diện rộng bằng UAV. Hiện vật của nhóm là phân hệ truyền thông MAVLink, quản lý kết nối và chuyển giao đa Gateway trong PX4 SITL/Gazebo. Phần đo, hiệu chuẩn và diễn giải dữ liệu môi trường thuộc hệ quan trắc tổng thể. Hồ sơ phục vụ thiết kế bài báo và kiểm chứng trên mô phỏng. Tuyên bố tính mới, ưu thế thuật toán, khả năng triển khai RF hoặc mức cải thiện đầu cuối đều đang **PENDING**.

## Sẵn sàng đến đâu

| Mốc | Mức hiện tại | Phần cần thêm |
| --- | --- | --- |
| GĐ1 — X500 và dữ liệu | Bằng chứng SITL lịch sử, ULog tái tính PASS | Lượt bay mới có log cùng thời gian để đo chuyển giao |
| GĐ2 — Mô hình | Đã chốt v1.1, rà đối chiếu công thức trong mã | Nguồn quan sát, hiệu chuẩn chi phí và giả thiết nghiên cứu |
| GĐ3 — Proxy | Unit, loopback, metric và LoS/NLoS ngoại tuyến PASS | Vận tốc và RT trên quỹ đạo, nhãn vật cản lúc chạy nếu cần nghiên cứu |
| GĐ4 — Gateway | Tải, độ trễ gửi, đối chiếu CSV và 1/3/4 Gateway PASS loopback | Lượt SITL với tải và độ trễ biến đổi, log đồng bộ |
| GĐ5 — Central/MDP | RSSI/SAW chuyển tuyến có ACK trên loopback. MDP giải và tra được policy fixture. | Đối chứng ghép cặp và dữ liệu MDP có nhãn đủ action. MDP hiện ngoại tuyến. |

Cơ sở kỹ thuật đủ để chuẩn bị nguồn hiển thị GĐ6 và chương trình pilot. Nghiệm thu hiệu năng cho bài báo đợi bộ thử SITL đồng bộ. [Đối chiếu từng mục và trạng thái kiểm thử](PROJECT_TECHNICAL_AUDIT.md)

## Kiểm kê dữ liệu và chỉ số

| Dữ liệu | Đã có | Giới hạn hoặc dữ liệu cần bổ sung |
| --- | --- | --- |
| PX4/Gazebo | ULog lịch sử có vị trí NED và ground truth. Tái ghép 58.012 mẫu theo timestamp PX4. | Một lượt hình học. Cần quỹ đạo đã chốt, vận tốc, điểm qua biên và mốc UTC chung với mạng trong mỗi lượt mới. |
| Proxy CSV | Vị trí, vận tốc, tuổi, trạng thái, phủ, RSSI, RT, probe, elapsed/Unix | Dùng cho RT, kiểm tra công thức và đồ thị metric. Cần chỉ rõ lượt/phiên khi ghép và xử lý quá hạn. LoS/NLoS runtime là nhãn cấu hình. |
| Tải Gateway và Central | q, Q, số khung gửi, độ trễ, phiên, sequence và giờ nhận | Phù hợp đo tải snapshot, chờ và xử lý ở Gateway. Cần đo xung/đỉnh nếu dùng kết luận nghẽn, và có log đầu nhận để kết luận giao hàng. |
| CSV Proxy tại Central | Epoch, sequence, nguồn/nhận, SYSID, Gateway, tuyến Proxy và các metric | Đủ đầu vào đánh giá mức đủ dữ liệu và ghép offline. Cần trace quyết định/ACK/route có ID và timestamp trước khi dùng làm căn cứ hành động MDP. |
| Console, trạng thái và lịch sử lưu | Các yêu cầu/ACK nhìn được, các ca tích hợp đạt, bộ đếm loại lỗi. Thư mục kết quả lịch sử có schema phiên bản cũ. | Cần sự kiện đổi tuyến có cấu trúc, lý do phục hồi, ID gói telemetry xuyên suốt và log tại client đích. Dữ liệu cũ phải gắn nhãn phiên bản. |
| Nhãn hành động và policy | Fixture tổng hợp, log SAW thụ động, pipeline chuẩn bị/giải/tra | Log thụ động của lượt SAW thiếu hành động quy chiếu nên không tạo chuyển tiếp dùng được. Cần hành động có thời điểm, trạng thái trước/sau, ACK và trường hợp giữ tuyến. |

Có thể báo cáo ngay kiểm chứng cơ chế, đối chiếu hình học một lượt, đồng nhất dữ liệu tải và các giới hạn mô phỏng với nhãn bằng chứng phù hợp. PLR, gap, throughput, tỷ lệ ACK thành công, ping-pong và độ trễ xử lý hoàn chỉnh cần phép đo đầu cuối ở cùng cửa sổ. Các số liệu fixture dùng để kiểm tra công cụ. [Kết quả hiện có](research/09_RESULTS_DISCUSSION.md)

## Kết quả kiểm thử và điều kiện trước GĐ7

| Phép kiểm | Kết quả |
| --- | --- |
| Build phân hệ và unit vị trí, Proxy metric, SAW | PASS |
| Gateway–Central–Proxy qua Wine | PASS 11/11 |
| Proxy regression qua Wine | PASS 5/5 |
| MDP ngoại tuyến | PASS 6/6 |
| ULog GĐ1 và tái lập bộ LoS/NLoS | PASS |
| SITL mới cho toàn bộ GĐ5, PowerShell gốc, đồng bộ nhiều máy, RF | NOT RUN |
| So sánh hiệu năng cùng kịch bản, đánh giá policy trên tập giữ lại, benchmark mở rộng | PENDING dữ liệu và thiết kế pilot |

Trước GĐ7, chốt schema và provenance của dashboard GĐ6, bổ sung trace gửi/nhận và đổi tuyến, kiểm chứng ghép đồng hồ, thực hiện pilot SITL, rồi khóa quy trình dữ liệu và phân tích. Nếu pilot chưa đủ hành động cho MDP, vẫn có thể nghiệm thu đối chứng RSSI/SAW trong phạm vi đủ số liệu, với MDP giữ trạng thái PENDING. [Thiết kế thực nghiệm](research/05_EXPERIMENTAL_METHODOLOGY.md) · [Thống kê](research/07_STATISTICAL_ANALYSIS.md) · [Độ nhạy](research/08_SENSITIVITY_ANALYSIS.md)

## Tệp bàn giao

| Loại | Tệp |
| --- | --- |
| Cập nhật | [STAGE_05_REPORT.md](STAGE_05_REPORT.md), bổ sung kiểm thử lại, phạm vi và các điều kiện còn thiếu |
| Tạo mới | [PROJECT_TECHNICAL_AUDIT.md](PROJECT_TECHNICAL_AUDIT.md) và báo cáo này |
| Tạo mới, thư mục nghiên cứu | [01 công trình liên quan](research/01_RELATED_WORK.md), [02 khoảng trống](research/02_RESEARCH_GAP.md), [03 câu hỏi](research/03_RESEARCH_QUESTIONS.md), [04 đóng góp](research/04_SCIENTIFIC_CONTRIBUTIONS.md), [05 phương pháp](research/05_EXPERIMENTAL_METHODOLOGY.md), [06 độ phức tạp](research/06_COMPLEXITY_ANALYSIS.md), [07 thống kê](research/07_STATISTICAL_ANALYSIS.md), [08 độ nhạy](research/08_SENSITIVITY_ANALYSIS.md), [09 kết quả](research/09_RESULTS_DISCUSSION.md), [10 hạn chế](research/10_LIMITATIONS.md), [references.bib](research/references.bib) |
| Bằng chứng kiểm tra | `out/pre_stage06_audit/` gồm CSV tái tạo LoS/NLoS, JSON ULog, manifest SHA-256, log Wine/native, bảng quan sát và policy tái chạy, cùng cấu hình/log/CSV từng ca trong `gateway_integration/`. Đây là đầu ra cục bộ bị Git bỏ qua. |

Phạm vi sửa đổi đợt này là tài liệu. Hồ sơ bằng chứng thử lại tách khỏi tài liệu và build người dùng đang chạy. Manifest (`out/pre_stage06_audit/manifest_sha256.json`)
