# MDP v3 kèm tiêu chí phụ theo tải

**MDP v3 kèm tiêu chí phụ theo tải. Tải không nằm trong state hay Reward.** Bảng hành động, điểm Q, bộ giải và cấu hình MDP v3 mặc định vẫn dùng hiện vật đã nghiệm thu. Chỉ cấu hình thử tải có thêm ba điều kiện phân xử. [Cấu hình thử tải](../config/central_mdp_v3_load.json) · [Nghiệm thu MDP v3](MDP_V3_REPORT.md)

## Quy tắc và cấu hình

| Khóa trong `handover.mdp` | Giá trị của cấu hình thử tải | Điều kiện |
| --- | ---: | --- |
| `load_tiebreak_q_margin` | 0,02 | Khoảng cách Q tối đa tới hành động gốc của bảng. Giá trị hữu hạn, không âm. |
| `load_tiebreak_min_load_gap` | 0,10 | Chênh lệch tải tối thiểu `tải_gốc − tải_ứng_viên`, trên thang `q/Q` từ 0 đến 1. |
| `load_tiebreak_may_leave_serving` | `false` | Giữ Gateway hiện tại khi bảng chọn ở lại. |
| `load_tiebreak_cooldown_ms` | 5.000 ms | Chặn thay đổi bằng tải trong khoảng này kể từ `switchedAt`. Miền số nguyên là 0–600.000. |

Ba khóa phụ lấy các giá trị trong bảng khi có `load_tiebreak_q_margin` mà bỏ trống các khóa phụ. Cấu hình có khóa phụ nhưng thiếu biên Q, giá trị sai kiểu hoặc ngoài miền bị từ chối lúc khởi động. Khi không đặt biên Q, Central chạy MDP v3 theo bảng như trước.

Central chỉ xét các Gateway còn sống, còn phủ và có điểm Q. Cả đích gốc và đích đem ra so đều phải có báo cáo tải hợp lệ trong phiên Gateway hiện tại và còn hạn. Tải là số lệnh đang xếp hàng chia cho dung lượng hàng đợi `q/Q`. Central kiểm tra cooldown trước, sau đó kiểm tra bảng có chọn ở lại hay không, rồi mới xét chênh tải. Sau khi qua các chặn, tải nhỏ nhất được ưu tiên và Q cao hơn dùng để phân xử tải bằng nhau. Một ứng viên phải có tải thấp hơn đích gốc ngay cả khi `min_load_gap=0`, để giữ lại đúng hành vi lịch sử khi chủ động bật.

Nếu bảng đã chọn chuyển, Gateway đang phục vụ có thể được giữ lại khi vẫn đủ điều kiện, nằm trong biên Q và có tải thấp hơn đủ mức. Mất phủ của Gateway đang phục vụ bỏ qua cooldown. Khóa request đang chờ ACK vẫn áp dụng. Log có `reason=load_tiebreak` khi tải đổi hành động và có `load_blocked=cooldown|stay|min_gap` khi một ứng viên có Q gần và tải khả dụng bị chặn. Central giữ các trường chẩn đoán `table_action`, `q_gap`, `table_load` và `selected_load`.

## So sánh ngoại tuyến

Quét 18 cấu hình trên 200 lượt chọn cho mỗi kịch bản tải. Lưới gồm biên Q 0,01/0,02/0,05, chênh tải 0/0,05/0,10 và bật hoặc tắt quyền cho tải kéo UAV rời trạm. Cooldown của toàn bộ lưới là 5.000 ms. Manifest được ghi trước khi chạy lưới. Điều kiện tuyển là tổng handover và ping-pong trên tập chọn gộp đều không tăng so với MDP gốc. Mỗi kịch bản có cùng số lượt. Trong số cấu hình đạt điều kiện, chọn cấu hình giảm tải trung bình của Gateway được chọn nhiều nhất. Nếu hòa, chọn `may_leave_serving=false`, rồi chênh tải lớn hơn, rồi thứ tự lưới đã khóa.

Ba kịch bản là tải thấp, một Gateway có tải nền cao, và hai Gateway có tải nền cao. Benchmark dùng một UAV và mô hình hàng đợi thử với cùng quỹ đạo, tải nền, khả năng phục vụ và lịch rút blackout giữa hai thuật toán trong mỗi cặp. Đây là dữ liệu tổng hợp, không phải lưu lượng PX4 đã đo. Mỗi kịch bản dùng 300 lượt đánh giá. Seed quỹ đạo và seed tải của tập chọn độc lập với tập đánh giá. Các khoảng tin cậy bootstrap 95% lấy 10.000 mẫu theo cặp lượt. [Manifest đã khóa](research/mdp_v3_load/guarded/manifest.json) · [Kết quả chọn](research/mdp_v3_load/guarded/selection.json)

Tập chọn có **18/18** cấu hình đạt điều kiện. Cấu hình được chọn dùng biên Q **0,05**, chênh tải **0**, `may_leave_serving=false` và cooldown **5 giây**. Tải Gateway được chọn giảm **0,223 điểm phần trăm** trên tập chọn. Handover/lượt giảm từ 7,185 xuống 7,180, ping-pong/lượt từ 0,245 xuống 0,240. Đây là cấu hình dùng để đánh giá, tách với cấu hình thử tải được bàn giao (biên Q 0,02 và chênh tải 0,10). Bản chạy thử phát hiện dải seed tải theo lượt bị chồng giữa hai tập. Bản nghiệm thu dùng các dải không giao nhau và chạy lại từ bước chọn với cùng lưới và tiêu chí đã định.

Các ô Δ là cấu hình so sánh trừ MDP gốc, kèm CI 95%. Cấu hình lịch sử dùng biên Q 0,02, chênh tải 0, cho phép tải kéo rời trạm và cooldown 0.

| Kịch bản | Cấu hình | ΔJ | Δ tải (điểm %) | Δ handover/lượt | Δ ping-pong/lượt | Δ mất kết nối (s/lượt) | Số lần tải tự kích hoạt |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| Tải thấp | Lịch sử | 0 [0; 0] | 0 [0; 0] | 0 [0; 0] | 0 [0; 0] | 0 [0; 0] | 0 |
| Tải thấp | Đã chọn | 0 [0; 0] | 0 [0; 0] | 0 [0; 0] | 0 [0; 0] | 0 [0; 0] | 0 |
| Một GW tải cao | Lịch sử | +0,0005 [−0,0007; +0,0023] | −0,651 [−0,944; −0,393] | +0,013 [−0,020; +0,047] | −0,003 [−0,017; +0,007] | +0,008 [−0,008; +0,025] | 0 |
| Một GW tải cao | Đã chọn | −0,0001 [−0,0009; +0,0007] | −0,667 [−0,958; −0,412] | +0,010 [−0,027; +0,043] | −0,007 [−0,020; +0,007] | +0,005 [−0,015; +0,023] | 0 |
| Hai GW tải cao | Lịch sử | −0,0010 [−0,0041; +0,0015] | −0,657 [−0,946; −0,407] | +0,040 [+0,003; +0,077] | 0 [0; 0] | +0,023 [+0,003; +0,043] | 0 |
| Hai GW tải cao | Đã chọn | −0,0017 [−0,0046; +0,0003] | −0,662 [−0,951; −0,411] | +0,037 [−0,003; +0,077] | −0,003 [−0,010; 0] | +0,020 [−0,002; +0,042] | 0 |

[Số liệu từng lượt](research/mdp_v3_load/guarded/evaluation.csv) · [Thống kê đầy đủ](research/mdp_v3_load/guarded/results.json)

Số lần **tải tự kích hoạt chuyển** chỉ tính khi bảng chọn ở lại và tiêu chí tải làm quyết định thành chuyển. Việc tiêu chí tải đổi đích của một lần chuyển vốn đã được bảng yêu cầu vẫn có thể thay đổi chuỗi trạng thái và số handover về sau. Vì vậy, điều kiện không tăng handover trên tập chọn không bảo đảm cùng kết quả trên tập đánh giá.

Ở hai kịch bản tải cao, cấu hình được chọn giảm tải Gateway chọn khoảng 0,66–0,67 điểm phần trăm, với CI 95% nằm dưới 0. Ở tải thấp không thấy thay đổi. Trên tập đánh giá, số handover trung bình của cấu hình được chọn tăng nhẹ ở hai kịch bản tải cao. CI của handover, ping-pong, ΔJ và thời gian mất kết nối của cấu hình này đều chứa 0. Cấu hình lịch sử tăng handover và thời gian mất kết nối ở kịch bản hai Gateway tải cao. Không quan sát lần tải tự kích hoạt chuyển ở cả hai cấu hình trên bộ quỹ đạo đánh giá này. Ca loopback chủ động bật quyền rời trạm vẫn xác nhận hành vi đó có thể xảy ra. Dữ liệu ủng hộ một mức giảm tải hàng đợi nhỏ trong mô hình thử. Hiệu quả đối với chất lượng nhận và độ ổn định tuyến chưa được xác lập.

## Kiểm thử và giới hạn

| Mục | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Parser và unit C++ | PASS | Từ chối tham số sai kiểu, NaN, ngoài miền và khóa phụ thiếu biên Q. Kiểm riêng giữ trạm, chủ động cho phép rời, biên tải, cooldown, đổi đích, tải cũ/thiếu, mất phủ và hủy một lần chuyển. |
| Loopback mới | PASS | Bảng chọn ở lại A thì mặc định giữ A. Ca chủ động cho phép rời, chênh tải 0 và cooldown 0 chuyển A → B. Ca bảng chọn B nhưng C tải nhẹ hơn và Q gần chọn C, nhận ACK qua Gateway thật trong loopback. |
| Hồi quy Central/Proxy/Gateway | PASS | 20/20 ca, gồm cấu hình mặc định MDP v3, MDP v2 và các chế độ `manual/auto/saw/rssi`. |
| Python, C++ và Dashboard | PASS | 21 unit Python, 6 ca Giai đoạn 5.5, 5 ca Proxy UDP, 4 bộ C++ và 4 ca observer. Browser mở đủ năm trang ở ba độ phân giải qua Node-RED loopback. |
| Tái lập policy và benchmark tải | PASS | `cmp` khớp byte policy v2, v3 và v3 có điểm Q. Hai lượt benchmark cuối khớp manifest, tập chọn, CSV đánh giá và thống kê. |
| Bay waypoint SITL có tải và nhiều UAV | NOT RUN | Kết quả loopback và benchmark chưa kiểm chứng tải lệnh trong các chuyến bay này. |
| Script PowerShell native Windows | NOT RUN | Môi trường Ubuntu không có PowerShell. Ca UDP Python tương đương đã chạy qua Wine, gồm datagram 256/60.000/0 byte và kiểm tra endpoint. |

## Chạy và tái lập

Chạy Central thử tải và Proxy ở hai terminal riêng cùng PX4 SITL và ba Gateway.

```bash
wine64 bin/central.exe --config config/central_mdp_v3_load.json
wine64 bin/udp_proxy.exe --config config/proxy.json --gateway A
```

Tái lập từ gốc repo. Trainer mặc định dùng ε = 0,05. Policy đã công bố dùng ε = 0,2, vì vậy truyền `--epsilon .2` khi gọi `solve`.

```bash
v3=docs/research/mdp_v3
mkdir -p out/mdp-v3-load
gzip -dc "$v3/training.json.gz" > out/mdp-v3-load/training.json
python3 scripts/mdp_handover_v3.py fit out/mdp-v3-load/training.json out/mdp-v3-load/kernel.json
python3 scripts/mdp_handover_v3.py solve out/mdp-v3-load/kernel.json "$v3/calibration.json" \
  out/mdp-v3-load/base.json --epsilon .2
python3 scripts/mdp_handover_v3.py solve out/mdp-v3-load/kernel.json "$v3/calibration.json" \
  out/mdp-v3-load/scored.json --epsilon .2 --action-values
cmp "$v3/policy_v3.json" out/mdp-v3-load/base.json
cmp docs/research/mdp_v3_load/policy_v3_load.json out/mdp-v3-load/scored.json
python3 scripts/benchmark_mdp_v3_load.py out/mdp-v3-load/evaluation
```
