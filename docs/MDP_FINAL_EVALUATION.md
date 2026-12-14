# Đánh giá cuối cùng của MDP ngoại tuyến

## Giao thức

Dùng 1.050 seed mới, chia theo lượt. Mỗi ô trong 15 tổ hợp đường bay × tải có 30 lượt fit, 10 lượt chọn, 15 lượt xác nhận cùng bộ sinh và 15 lượt thử đổi quy luật tải. Tổng theo bốn tập là 450/150/225/225. Tập fit có 27.918 bước, gồm 450 chuyển tiếp vào terminal. Hai tập đánh giá có 14.170 và 14.047 bước. Sau chẩn đoán miền khép kín bằng một lô seed riêng, khóa độ sâu 4 bước (2 s), ngưỡng 8 mẫu từ ≥3 lượt và chọn ứng viên có J cao nhất trên tập chọn, hòa theo thứ tự thô, rút gọn, chi tiết. [Manifest](research/mdp_final/manifest.json) · [Mã thực nghiệm](../scripts/evaluate_mdp_final.py)

Giữ các tham số v1.1 khi fit. Đối chứng gồm Reward tức thời, SAW + H/TTT và ba policy lưu từ manifest GĐ5.7. Ngoại sinh và queue ban đầu giống nhau trong cùng lượt ghép cặp. Queue chạy riêng sau hành động. Tập đổi tải dùng nhu cầu hai mức với xác suất chuyển 0,09 khi đang thấp và 0,16 khi đang cao, sức phục vụ 46–70 khung và cùng họ quỹ đạo. Ba nhãn tải cũ dùng để giữ phân tầng và cùng dùng luật tải thay thế. Các giá trị là điều kiện stress test đã khóa, không phải xác suất MDP được suy diễn hay tham số RF. [Dữ liệu từng lượt](research/mdp_final/evaluation_per_run.csv)

Kiểm chứng lợi ích yêu cầu cận dưới 95% của ΔJ lớn hơn 0 và cận trên của Δ ping-pong không dương so với tức thời ở **cả hai** tập. Bootstrap ghép cặp 10.000 lần trong mỗi ô cho policy, với toàn bộ lượt là một đơn vị và trọng số lượt bằng nhau. Khoảng này điều kiện trên các mô hình đã fit, chưa phản ánh biến thiên do lấy lại tập học. [Thống kê và khoảng](research/mdp_final/results.json)

## Policy trên hai tập độc lập

| Phương pháp | J cùng bộ sinh | Reward TB | Đổi tuyến/lượt | Ping-pong/lượt | J khi đổi tải | Ping-pong/lượt khi đổi tải |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reward tức thời | 1,819488 | 0,531647 | 1,9378 | 0,0311 | 1,753660 | 0,0222 |
| SAW + H/TTT | 1,781489 | 0,518933 | 1,8533 | 0,0089 | 1,712917 | 0,0044 |
| v1.1 lưu trữ | 1,819250 | 0,532000 | 2,0844 | 0,1422 | 1,752795 | 0,2311 |
| v1.2 rút gọn lưu trữ | 1,818907 | 0,532968 | 2,5822 | 0,6178 | 1,752603 | 0,3511 |
| v1.2 chi tiết lưu trữ | 1,819250 | 0,532000 | 2,0844 | 0,1422 | 1,752795 | 0,2311 |
| Cả ba ứng viên 4 bước | 1,819488 | 0,531647 | 1,9378 | 0,0311 | 1,753660 | 0,0222 |

Ba ứng viên hòa trên tập chọn. Biểu diễn thô đi tiếp theo quy tắc đã khóa. Nó dùng dự phòng ở **13.848/14.170** và **13.742/14.047** bước. Những bước tra được bảng cũng chọn giống tức thời. ΔJ và Δ ping-pong bằng 0 ở từng lượt, do đó ứng viên không đạt điều kiện lợi ích. V1.2 rút gọn lưu trữ tăng reward trung bình trên tập cùng bộ sinh, nhưng ΔJ = −0,000581, CI 95% [−0,001011, −0,000219], và Δ ping-pong/lượt = +0,5867, CI [+0,4533, +0,7289]. Khi đổi tải, ΔJ = −0,001057, CI [−0,001941, −0,000377]. V1.1 lưu trữ có ΔJ tương ứng −0,000238 và −0,000865, cả hai khoảng nằm dưới 0. [Tập chọn](research/mdp_final/selection.json) · [Bảng policy ứng viên](research/mdp_final/policies.json) · [Kết quả](research/mdp_final/results.json)

V1.2 rút gọn có q/Q trạm chọn 0,5221 so với 0,5307 của tức thời trong tập cùng bộ sinh. Khi đổi tải, thứ tự đảo chiều với 0,6673 và 0,6658. Các phương pháp có cùng số bước NONE vì mặt nạ phủ do hình học và NONE chỉ dùng khi cả ba trạm ngoài vùng. Chấm lại policy đã khóa ở γ=0,95, v1.2 rút gọn nhỉnh hơn về J ở tập cùng quy luật (8,88887 so với 8,88411) và kém trên tập đổi tải (8,29637 so với 8,31392). Với γ=0,6, v1.2 rút gọn vẫn thấp hơn trên cả hai tập. Hai gamma bổ sung chỉ dùng chấm, không fit lại hay chọn theo kết quả. [Bảng độ nhạy](research/mdp_final/results.json)

Oracle 4 bước ở **điểm giao đầu tiên** trên cùng tiền tố của quy tắc tức thời, biết trước lịch ngoại sinh, có J cửa sổ tốt hơn ở 3/180 lượt đủ điều kiện, Δ trung bình 0,002296. Khi đổi tải là 4/180, Δ trung bình 0,002948. Đây là lợi ích tối đa trong cửa sổ quan sát với quyền biết tương lai. Kết quả cho thấy có bài toán tuần tự trong simulator, song tần suất cơ hội ghi nhận ở cửa sổ này thấp. Ràng buộc học và độ phủ còn giới hạn việc tận dụng các cơ hội hiếm.

## Tái lập

```bash
python3 tests/test_mdp_handover.py
python3 tests/test_mdp_offline.py
OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=999 python3 scripts/evaluate_mdp_final.py out/mdp_final_replay
```

Hai lượt với PYTHONHASHSEED khác nhau cho cùng manifest, kết quả chọn, policy và hai CSV. JSON thống kê trùng sau khi bỏ phần thời gian/bộ nhớ đo theo lần chạy. CSV chuyển tiếp gồm tập fit và hai tập đánh giá. Giải nén gzip trước khi đối chiếu mã băm CSV gốc trong results.json. [Manifest](research/mdp_final/manifest.json) · [Chuyển tiếp đã lưu](research/mdp_final/observed_transitions.csv.gz) · [Dữ liệu theo lượt](research/mdp_final/evaluation_per_run.csv)

### Tái lập hồ sơ GĐ5.7

Manifest cũ yêu cầu SDF có SHA-256 `c36a731053602d98ac3915f59a78aceb10869a37932ea15f745e468886054b39`. Workspace hiện có chỉnh văn bản cục bộ trong cylinder vùng phủ C. Để chạy bản cũ, sao mã nghiên cứu, config và manifest GĐ5.7 sang thư mục tạm. Dùng `git show ac30c14fa642:simulation/worlds/map_PBL3.sdf` để lấy world gốc và ghi vào đúng đường dẫn bên trong bản sao tạm. Giữ bước xác minh SHA-256 của runner. Từ thư mục tạm, dùng Python có NumPy và Matplotlib.

```bash
MPLCONFIGDIR=/tmp/pbl3-mdp-mpl OPENBLAS_NUM_THREADS=1 python3 scripts/compare_algorithms.py \
  out/replayed_57 --manifest docs/research/stage_05_7/experiment_manifest.json
```

Đã tái chạy 2.400 dòng. Kết quả từng lượt và thống kê trùng chính xác ngoài phần đo CPU và bộ nhớ. Đợt nghiên cứu mới ghi hash world hiện hành riêng. [Hồ sơ GĐ5.7](STAGE_05_7_REPORT.md)
