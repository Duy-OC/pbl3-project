# Phương pháp thực nghiệm

## Thiết kế và phạm vi

Thiết kế theo từng lượt mô phỏng. Một cấu hình ghép cặp gồm cùng world, quỹ đạo, tốc độ, nguồn gói, SYSID, tải ngoài, điều kiện phủ, seed, giai đoạn khởi động và cửa sổ đo. Chạy đối chứng RSSI tại Central và SAW + H/TTT trên cùng đường Proxy–Gateway–Central. Chế độ RSSI cũ tại Proxy và Central legacy `auto` chỉ dùng nếu ghi rõ là đối chứng phụ vì khác logic và nguồn đo. Nếu có đủ policy MDP, đánh giá trên cùng điều kiện ngoại sinh. Thu lại tải trong từng lần chạy vì chính sách có thể làm thay đổi queue. [Hai đối chứng hiện hành](../STAGE_05_REPORT.md#b-hai-phương-pháp-đối-chứng)

### Ma trận phép thử dự kiến

| Bậc kiểm chứng | Kịch bản | Điều kiện và mục đích |
| --- | --- | --- |
| Mạng tổng hợp | Một Gateway, bộ ba và bộ bốn ID, biên phủ, thiếu mẫu, quá hạn, khởi động lại, mức tải và xung tải | Kiểm tra giao diện, đơn vị, giữ tuyến hoặc từ chối đúng theo điều kiện đã ghi trước. Lượt kích tải đứng yên với `test-hold-udp-ms` là kiểm thử cơ chế. |
| SITL đối chứng hình học | Đi thẳng A–C, quay đầu, đi ngoài cả ba vòng, dừng/hover | Với đoạn thẳng A–C giữa hai tâm, B cách đoạn gần nhất khoảng 52 m với cấu hình hiện tại. Ghi trước điều kiện B không đủ phủ trên đoạn đó. So RT với lần ra biên và ghi cận dưới khi lượt kết thúc sớm. |
| SITL có xung đột tiêu chí | Chồng lấn, tín hiệu mạnh ở liên kết sắp rời vùng, tải lệnh tăng ở một Gateway | Đăng ký trước điều kiện đầu vào, cường độ/nhịp tải, quãng đường và quy tắc tính kết quả. Kịch bản cần lặp được và giữ tải ngoại sinh cùng quy luật ở các chế độ. |
| SITL suy giảm | Mất probe, mất tuyến dữ liệu, Gateway ngừng gửi, pose quá hạn, ACK trễ/lặp hoặc mất, nhánh phục hồi | Tách sự cố mặt quản lý với mặt dữ liệu. Đối chiếu quyết định, ACK, tuyến cuối và gói cùng lượt, thay vì ghép bảng trạng thái của các lượt khác nhau. |
| Xác minh độ khái quát | Thay đổi nhiễu mô phỏng, hình học hoặc số Gateway trong phép phân tích độ nhạy, đo nhiều đồng hồ nếu phân tán | Phân lớp theo cấu hình. Thực địa hoặc RF vật lý là nhánh xác minh riêng. |

LoS/NLoS ở baseline lấy từ nhãn tổng hợp. Phép cắt vật cản hiện chạy ngoại tuyến. Các phép thử muốn gắn nhãn với thời điểm né nhà cần xác minh quỹ đạo và nhãn trước khi đưa ra kết luận về đường truyền. [LoS/NLoS](../STAGE_03_LOS_NLOS_REVIEW.md)

## Dữ liệu xây mô hình và dữ liệu đánh giá

- Tách theo lượt/đường bay hoặc nhóm quỹ đạo và seed ngay từ manifest. Dùng tập xây dựng để đếm chuyển tiếp. Dùng tập pilot/chọn tham số riêng cho H/TTT của SAW, độ lệch ghép, chi phí và gamma. Giữ tập đánh giá đến khi khóa mã, tham số, mục tiêu chính và cách xử lý thiếu.
- Chia theo lượt liên tục. Các cửa sổ lân cận của cùng lượt dùng chung điều kiện và có tự tương quan. Với MDP, thu cả hành động giữ tuyến và hành động chuyển hợp lệ trong môi trường mô phỏng. Ghi hành động đã yêu cầu, kết quả xác nhận và trạng thái kế tiếp. Hành động vắng thông tin để trống. Khoảng hở hoặc restart chấm dứt chuỗi chuyển tiếp.
- Mỗi lượt ghép cặp dùng quỹ đạo và tải ngoài giống nhau, có thể hoán đổi thứ tự chạy để giảm ảnh hưởng nền máy. Dùng cùng kịch bản RNG định nghĩa trước. RSSI có thể bị xử lý ở số bước khác nhau nên seed giống nhau chưa chắc tạo cùng nhiễu theo thời gian. Khi cần đối chứng kiểm soát, lưu trace ngoại sinh theo thời điểm và Gateway. Queue phụ thuộc chính sách được đo lại.

## Ghi log và phép đo

Mỗi lượt lưu phiên bản mã nguồn/submodule, SHA-256 của build và cấu hình, phiên bản hệ điều hành/Wine/PX4/Gazebo, bản SDF, mode lựa chọn, mốc giờ, seed, quỹ đạo, nhịp gói, tải và quy tắc lỗi. Log lưu phiên, SYSID, stream, Gateway, thời gian nguồn/nhận, mốc UTC và monotonic, ACK và nguyên nhân đổi. Duy trì dữ liệu gốc để truy lại sau bước ghép. [Kiểm kê hiện có](../RESEARCH_READINESS_REPORT.md)

| Chỉ số v1.1 | Dữ liệu bắt buộc và cách đọc |
| --- | --- |
| PLR (17) | Tập ID gói gửi G và nhận H ở cùng luồng/cửa sổ, loại bản lặp. MAVLink sequence có thể vòng hoặc reset nên cần nhận diện stream và phiên, hoặc gắn định danh một lần tại nguồn thử. G rỗng thì kết quả thiếu. Ghi cả reorder và dữ liệu hụt. |
| Khoảng trống telemetry (18) | Nhận gói hợp lệ cuối từ tuyến cũ và gói đầu từ tuyến mới bằng cùng đồng hồ của đầu nhận. Giữ trường hợp chưa thấy đầu mút ở trạng thái thiếu/cắt cụt. Mỗi gap bao gồm nhịp phát. |
| Thông lượng (19) | Byte dữ liệu nhận hợp lệ trong cửa sổ đã khai báo. Chốt tầng đo và quy tắc byte/frame lặp. Dùng timestamp tại đầu nhận. |
| Đổi tuyến, ping-pong, ACK | Khóa giao dịch và phiên, tuyến cũ/mới, trạng thái ACK, lý do phục hồi. Đếm đổi thành công riêng với yêu cầu/lỗi. Nếu dùng cửa sổ ping-pong 5 s minh họa của v1.1, khai báo trước và xử lý sự kiện chạm biên lượt. |
| RTT, probe loss, tải, RT | Dùng đúng đơn vị và định nghĩa v1.1. Báo thêm số mẫu probe, số xung tải bỏ lỡ và quy tắc xử lý dự báo thiếu. |

**PENDING** triển khai bộ log đầu cuối, chọn pilot SITL, trích dữ liệu theo khóa và khóa ngưỡng kiểm chứng trước GĐ7. GĐ6 đọc metric và provenance; dashboard nên được kiểm riêng hoặc chạy thụ động đồng nhất khi đo. [Thống kê](07_STATISTICAL_ANALYSIS.md)

## Tái lập các kiểm tra kỹ thuật hiện có

Build lại từ nguồn có SHA-256 trong manifest với MinGW-w64 C++17 và đúng commit MAVLink. Chạy trên Wine với prefix thử riêng. Từ thư mục gốc, dùng đường dẫn bằng chứng chưa có để lưu ca chạy mới.

```bash
python3 tests/test_mdp_handover.py
python3 tests/test_gateway_load.py --wine wine64 --evidence-dir out/audit_replay_new
python3 scripts/evaluate_los_nlos.py > /tmp/pbl3_los_replay.csv
diff -u docs/STAGE_03_LOS_NLOS_SYNTHETIC.csv /tmp/pbl3_los_replay.csv
```

Test Proxy nhận đường dẫn chương trình qua `--exe`. Trong lượt kiểm toán Wine, trình gọi chuyển đường dẫn JSON POSIX sang dạng ổ `Z:\` và chuyển tiếp nguyên các tham số còn lại. Lưu log cùng config và manifest để truy được suite, build và dữ liệu thuộc một lượt. [Kết quả kiểm thử và manifest](../PROJECT_TECHNICAL_AUDIT.md#kiểm-thử-lại)

## So sánh mạng tổng hợp đã thực hiện ở GĐ5.7

Ba policy MDP đã khóa và năm quy tắc đơn giản được phát lại trên 300 lượt đánh giá mới. Mỗi ô đường bay × tải có 20 lượt, dùng chung tải ngoại sinh nhưng cập nhật hàng đợi riêng theo hành động. H/TTT được ấn định từ v1.1 và ca SAW của GĐ5. Đơn vị so sánh là lượt. [Giao thức và hướng dẫn tái lập](../STAGE_05_7_REPORT.md)
