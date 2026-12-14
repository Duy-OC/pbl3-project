# Giai đoạn 5.7 — Nghiệm thu so sánh đối chứng ngoại tuyến

**Trạng thái: hoàn thành so sánh ngoại tuyến của tám phương pháp.** Trên 300 lượt đánh giá mới với ba Gateway A/B/C, kết quả ủng hộ dùng **Reward v1.1 tức thời làm mốc quyết định**, giữ **SAW + H/TTT làm mốc ưu tiên ổn định** và **MDP v1.1 làm mốc nghiên cứu tuần tự**. MDP v1.2 rút gọn có reward trung bình cao nhất nhưng tạo 187 lần ping-pong. Mốc tức thời có 12 lần, đạt J chiết khấu cao nhất, và chênh lệch reward trung bình giữa hai phương pháp có khoảng tin cậy chứa 0. Phạm vi kết luận là phân hệ truyền thông đa Gateway trong mô phỏng quan trắc môi trường diện rộng bằng UAV. [Bảng kết quả và phân tích đủ tám phương pháp](ALGORITHM_COMPARISON.md)

## 1. Đối chiếu đặc tả và khóa thí nghiệm

Đã đọc tài liệu GĐ2 v1.1, phần benchmark và lựa chọn policy v1.1, kiểm chứng độc lập v1.1 và nghiên cứu gộp trạng thái v1.2. Đặc tả GĐ2 nằm trong tệp cục bộ `PBL3_Giai_doan_2_Cong_thuc_thong_nhat_v1_1_MDP.docx`, SHA-256 `2dae18bc687f1a3594918c9008ea5f9848eed7b8009dc20c95de207ca934ae06`. Công thức (4), (6)–(8), (14), (20)–(23) và mục tiêu chiết khấu dùng cùng cách hiện thực với các báo cáo trước. [Benchmark gốc](MDP_RESEARCH_FINAL_REPORT.md) · [Kiểm chứng mô hình](MDP_MODEL_VALIDATION.md) · [Nghiên cứu v1.2](MDP_V1_2_RESEARCH.md)

| Thành phần | Quyết định trong phép so |
| --- | --- |
| Dữ liệu xây dựng và chọn tham số | v1.1 dùng policy của đợt 500 lượt trước, v1.2 dùng các policy của đợt 750 lượt trước. Đợt kiểm chứng v1.1 có thêm 200 lượt. Toàn bộ 1.450 seed cũ được loại khỏi danh sách sinh lượt 5.7. |
| Dữ liệu đánh giá | 20 lượt cho mỗi kết hợp AB, BC, CA, north, outage với steady, bursts, staggered. Toàn bộ 300 lượt mới chỉ dùng đánh giá. |
| So sánh ghép cặp | Một đối tượng kịch bản mỗi lượt được chia cho tám phương pháp. Mỗi lần phát lại bắt đầu với đúng q đầu, g = NONE, sau đó cập nhật q riêng theo hành động. |
| MDP đóng băng | γ = 0,8, λ_HO = 0,1, λ_loss = 1, tolerance = 10⁻⁶, tối đa 10.000 vòng trong lần giải đã công bố. GĐ5.7 chỉ tra policy. |
| H/TTT | RSSI dùng 5 dB, 1 s và thời gian giữ 3 s theo v1.1. SAW dùng 0,05 điểm và 1 s theo ca GĐ5. Đây là lựa chọn trước đánh giá, chưa có kết quả hiệu chuẩn hai ngưỡng. |
| Thống kê | Reward TB, J, ping-pong và handover được chốt làm các chỉ số chính. Seed lượt 57001212, bootstrap ghép cặp phân tầng 10.000 lần với seed 57001000. Đơn vị độc lập là lượt. |

Danh mục seed, tham số, phiên bản Python/NumPy và SHA-256 nguồn được ghi trước khi phát lại. Manifest bàn giao còn chứa các cặp trạng thái – hành động của ba policy đóng băng, đủ để tái chạy mà không cần nạp lại kho dữ liệu huấn luyện cục bộ. Tổng hợp dùng SD mẫu (mẫu số n−1). So sánh hậu nghiệm theo nhóm không được dùng để đổi tham số. [Manifest thực nghiệm](research/stage_05_7/experiment_manifest.json)

## 2. Kiểm thử và kiểm tra bằng chứng

| Kiểm tra | Kết quả | Bằng chứng |
| --- | --- | --- |
| Hồi quy mã MDP có sẵn | PASS | 6/6 kiểm thử trong test_mdp_handover.py. |
| Hành vi đối chứng theo điểm | PASS | Ca thử xác nhận thời gian giữ tuyến, TTT 1 s, reset khi ứng viên mất điều kiện, đạt đúng ngưỡng 5 dB, hụt ngưỡng, mất tuyến, NONE và TTT của SAW. |
| Độ phủ phép so | PASS | 300 seed mới, 15 nhóm, 2.400 dòng lượt–phương pháp. Mỗi phương pháp có 18.943 quyết định. Tổng thời gian các đoạn kết nối khớp số bước có tuyến × 0,5 s trong từng lượt. |
| Hành vi policy đã công bố | PASS | So lại 1.200 lượt–phương pháp (ba MDP và tức thời) bằng hàm run_policies của nghiên cứu trước. Reward, J, handover, ping-pong, số bước NONE khớp trong sai số 10⁻¹². |
| Tái lập độc lập từ manifest | PASS | Phát lại sang thư mục mới với PYTHONHASHSEED=371. Manifest, 2.400 hàng kết quả sau khi bỏ cột thời gian CPU, các thống kê và khoảng bootstrap phi thời gian đều khớp. |
| PLR, RTT, throughput, telemetry gap | NOT RUN | Thiếu định danh và mốc gửi/nhận/byte cần cho (9), (17)–(19). |
| SITL toàn tuyến, RF thực, CPU/RAM vận hành | NOT RUN | Chỉ đo chi phí chọn hành động trong Python và bộ nhớ policy ngoại tuyến. |

SHA-256 của manifest bàn giao là `140af00db7f944b230d3171ddd4ff43c40a83c35763afe66b2bc647a04163efd`. Thời gian CPU và đỉnh cấp phát phụ thuộc môi trường, nên không dùng làm điều kiện trùng bit khi tái lập.

## 3. Tái lập từ thư mục gốc

Trong môi trường có Python, NumPy và Matplotlib, dùng một thư mục đích mới. Phiên bản chính xác của Python và NumPy ở trong manifest. Lần thực nghiệm dùng Matplotlib 3.11.2.

```bash
MPLCONFIGDIR=/tmp/pbl3-57-mpl OPENBLAS_NUM_THREADS=1 \
  python3 scripts/compare_algorithms.py out/stage_05_7_replay \
  --manifest docs/research/stage_05_7/experiment_manifest.json
python3 tests/test_mdp_handover.py
```

Trình chạy kiểm SHA-256 mã nguồn và cấu hình trước khi dùng bộ seed và các bảng policy trong manifest. Nếu đã có các kho dữ liệu nghiên cứu cũ trong out/, có thể bỏ tùy chọn --manifest để dựng lại danh mục từ tài sản v1.1/v1.2 đã lưu. Tệp CSV chứa mỗi dòng cho một lượt–phương pháp, kèm chuỗi thời lượng các đoạn, số lần dự phòng theo đích, các metric liên kết và chi phí CPU. JSON thống kê lưu 28 chênh lệch ghép cặp và kết quả của từng tổ hợp kịch bản.

## 4. Bàn giao và điều kiện sử dụng

| Loại | Tệp |
| --- | --- |
| Báo cáo mới | STAGE_05_7_REPORT.md và [ALGORITHM_COMPARISON.md](ALGORITHM_COMPARISON.md) |
| Công cụ mới | [scripts/compare_algorithms.py](../scripts/compare_algorithms.py) |
| Dữ liệu mới | [algorithm_comparison.csv](research/stage_05_7/algorithm_comparison.csv), [statistical_analysis.json](research/stage_05_7/statistical_analysis.json), [experiment_manifest.json](research/stage_05_7/experiment_manifest.json) |
| Biểu đồ mới | [Reward, J và ping-pong](research/stage_05_7/reward_stability.png), [phân phối thời gian giữ kết nối](research/stage_05_7/connection_duration.png) |
| Tài liệu nghiên cứu cập nhật | [Phương pháp](research/05_EXPERIMENTAL_METHODOLOGY.md), [chi phí tính toán](research/06_COMPLEXITY_ANALYSIS.md), [thống kê](research/07_STATISTICAL_ANALYSIS.md), [kết quả](research/09_RESULTS_DISCUSSION.md), [giới hạn](research/10_LIMITATIONS.md) |

Có thể sử dụng kết quả cho phần thực nghiệm hàng đợi tổng hợp của bài báo. Giới hạn quan trọng là giả thiết về thời gian và tải ngoại sinh, chi phí chuyển được mô hình hóa trong reward, tỷ lệ các họ kịch bản do nhóm chọn, và số lần handover là số lần đổi lựa chọn trong simulator. Để phát biểu về chất lượng telemetry, nhóm còn cần log đầu cuối ghép theo gói, thời gian đổi tuyến có ACK và bộ lượt độc lập phù hợp. Hồ sơ này chốt phương pháp để bước sau có mốc so sánh rõ ràng.
