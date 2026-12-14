# Nghiệm thu MDP v2 với kernel ngoại sinh

Central có chế độ `mdp` thử nghiệm cho PX4 SITL/Gazebo với Gateway A/B/C. Trong một lượt SITL, Central tra bảng và xác nhận chuyển A → B qua ACK, với bộ đếm dự phòng bằng 0. Trên 180 lượt ngoại tuyến độc lập, MDP v2 giảm mạnh tỷ lệ thiếu hỗ trợ trạng thái, nhưng Reward chiết khấu thấp hơn các đối chứng RSSI và SAW. Ở thời điểm nghiệm thu v2, cấu hình mặc định dùng Proxy RSSI và Central `manual`. Bản hiện tại chọn MDP v3.

## 1. Mô hình và dữ liệu

- Trạng thái là `(g,x)`, trong đó `g∈{A,B,C,NONE}` và mỗi `xᵢ` có 10 giá trị. Mã 0 là ngoài vùng. Mã `1+3·bRSSI+bRT` biểu diễn ba mức RSSI và ba mức RT độc lập. Hai ngưỡng RSSI là −73,333… và −56,666… dBm, hai ngưỡng RT là 10/3 và 20/3 giây. Điểm đúng ngưỡng thuộc ô trên ở cả Python và C++. Các ngưỡng chia đều hai thang chuẩn hóa v1.1 `[-90,−40]` dBm và `[0,10]` giây. Tải hàng đợi không nằm trong state hay Reward MDP v2.
- Với bước 500 ms, `P((g′,x′)|(g,x),a) = 1[g′=a]·Pext(x′|x)`. Học `Pext` từ hai snapshot liên tiếp cùng lượt và SYSID, cách nhau 250–750 ms. Với log Central còn yêu cầu cùng epoch và số thứ tự tăng đúng một. Snapshot thiếu RSSI hoặc RT của Gateway **trong vùng**, vị trí không hợp lệ và đứt quãng đều được loại khỏi các cặp học. Mô hình giả thiết hành động không đổi chuyển động, vùng phủ và kênh RSSI/RT. Tải có thể phụ thuộc Gateway được chọn, nên bị loại khỏi kernel.
- Hàng có ít nhất 12 chuyển tiếp từ tối thiểu hai lượt dùng cộng một Laplace trên các đích đã quan sát cộng đích tất định. Hàng thưa giữ RSSI đại diện, giảm RT đại diện 0,5 giây rồi lượng tử hóa lại. Với các ô rộng 3,33 giây, trung điểm trừ 0,5 giây vẫn ở nguyên ô, nên phép chiếu ngoại suy này thực tế là tự lặp và không dự báo được lúc qua biên hoặc đi vào vùng. Mô hình vẫn dùng chuyển tiếp học được ở các hàng đủ mẫu. State vắng hoàn toàn trong bảng đi qua dự phòng RSSI.
- Với Gateway trong vùng, `u=[clip((RSSI+90)/50)+clip(RT/10)]/2`, dùng tâm ô và `clip` giới hạn trong `[0,1]`. Đặt `k=min(3,1+floor(3u))` và `b=(2k−1)/6`. Công thức kế thừa dạng Reward v1.1, với phần RSSI và RT được chia đều sau khi bỏ tải. Mỗi bước dùng `r=b−λho·1[a≠g]−λloss·1[a=NONE]`, với `b=0` cho NONE và `λloss=1`. Áp cùng chi phí khi chuyển vào hoặc ra khỏi NONE là giả thiết của mục tiêu toán học. Lượt hiệu chỉnh chỉ đo chuyển giữa hai Gateway.
- Value Iteration dùng `γ=0,9` mỗi 500 ms, có thể cấu hình khi gọi `solve`. Hội tụ sau 175 vòng, sai số dư Bellman `8,19×10⁻⁹`, cận sai số giá trị `8,19×10⁻⁸`. Bảng có 126 state ngoại sinh và 504 dòng khi tính cả Gateway đang phục vụ. Đây là bảng cho ba Gateway cụ thể.

Central chỉ xét một snapshot đồng nhất về SYSID, epoch, thứ tự, timestamp và Gateway đang phục vụ. Snapshot quá hạn hoặc thiếu dữ liệu hợp lệ làm Central giữ quyết định. Với bảng và Gateway hợp lệ, Central gửi request qua đường chuyển giao hiện có, giữ tuyến tối thiểu 3 giây và chỉ chọn đích còn sống. Nếu không thấy dòng hợp lệ trong bảng và hết thời gian giữ tuyến, Central chọn Gateway còn sống, trong vùng, có RSSI cao nhất. NONE được ghi nhận khi không có đích và không phát thành lệnh chuyển Gateway trên dây. Thời gian giữ tuyến và chờ ACK thuộc lớp chạy thật bên ngoài state Value Iteration. [Policy và dữ liệu](research/mdp_v2/policy_v2.json) · [Mã selector](../src/central/mdp_selector.h)

### Chi phí gián đoạn dùng để giải MDP

Ba lượt SITL hiệu chỉnh độc lập ở vùng giao A/B. Trace đo `request → ACK` và khoảng từ datagram cuối cùng được Central chấp nhận ở A tới datagram đầu tiên được chấp nhận ở B. Lấy trung vị khoảng liên datagram trước chuyển làm mốc cho từng lượt. Sau đó lấy trung vị phần gián đoạn vượt mốc chia cho 500 ms, thu được `λho=1,55948` đơn vị Reward. ACK được báo riêng để tránh cộng hai lần.

| Lượt | Request → ACK (ms) | Khoảng trống (ms) | Mốc trước chuyển (ms) | Phần vượt mốc (ms) |
| --- | ---: | ---: | ---: | ---: |
| 0 | 59,641 | 659,976 | 11,951 | 648,025 |
| 1 | 0,240 | 791,759 | 12,019 | 779,740 |
| 2 | 24,037 | 836,046 | 8,063 | 827,983 |

Chi phí phản ánh ba quan sát ở một vùng giao, với hỗn hợp bản tin MAVLink mà Central chấp nhận khi có client. Giá trị còn phụ thuộc nhịp phát và cách triển khai mô phỏng. [Kết quả hiệu chỉnh và SHA-256 log nguồn](research/mdp_v2/calibration.json)

## 2. So sánh ngoại tuyến

Seed `20261214203` tạo 600 lượt mới, gồm 300 fit, 120 chọn tham số và 180 đánh giá theo **lượt**. Ba bản ghi Proxy từ các lượt hiệu chỉnh thêm 87 chuyển tiếp vào tập fit. Benchmark ghép năm tuyến waypoint với ba nhóm kịch bản gồm tham chiếu, tải nền kéo dài và một trạm NLoS cố định 15 dB. Mỗi cặp thuật toán gặp cùng quỹ đạo, trạng thái kênh và tải nền. Tải hàng đợi có thể phân kỳ sau khi các thuật toán chọn Gateway khác nhau. RSSI dùng 5 dB và TTT 1 giây như cấu hình Central. SAW chọn H=0,1 và TTT=0 giây trên tập chọn. Thêm lựa chọn tức thời có cùng quy tắc giữ tuyến 3 giây để tách ảnh hưởng của guard.

Một lượt thăm dò ban đầu dùng bảng chỉ học từ mô phỏng và gặp dự phòng trong SITL. Ba log hiệu chỉnh được bổ sung vào fit trước khi chốt seed đánh giá mới. Phép chấm cuối áp đúng chỉ báo đổi association kể cả qua NONE. SHA-256 của policy sau sửa phép chấm trùng byte với bảng đã dùng trong SITL. [Manifest và seed từng lượt](research/mdp_v2/manifest.json)

| Phương pháp | Tổng Reward chiết khấu | Chất lượng link | Handover/lượt | Ping-pong/lượt | Mất kết nối (s/lượt) |
| --- | ---: | ---: | ---: | ---: | ---: |
| RSSI + H + TTT | 3,769 | 0,507 | 2,189 | 0,000 | 0,750 |
| SAW + H + TTT | 3,897 | 0,568 | 2,400 | 0,044 | 0,750 |
| Reward tức thời | 3,735 | 0,499 | 2,128 | 0,000 | 0,750 |
| Reward tức thời, cùng guard | 0,037 | 0,480 | 2,072 | 0,028 | 2,072 |
| **MDP v2** | **0,194** | **0,540** | **2,283** | **0,100** | **2,050** |

`J=Σγᵗrₜ` tính theo lượt, chất lượng link dùng RSSI/RT liên tục chuẩn hóa, bằng 0 khi không chuyển được dữ liệu. Ping-pong là hai lần chuyển liên tiếp theo dạng A→B→A trong tối đa 5 giây, không có đoạn mất liên kết xen giữa trong benchmark. Bootstrap ghép cặp theo lượt, phân tầng theo tuyến và kịch bản, 10.000 mẫu.

| MDP v2 trừ đối chứng | ΔJ và CI 95% | Δ ping-pong/lượt và CI 95% |
| --- | --- | --- |
| RSSI | −3,574 [−3,691; −3,461] | +0,100 [+0,072; +0,128] |
| SAW | −3,703 [−3,811; −3,599] | +0,056 [+0,022; +0,089] |
| Tức thời | −3,541 [−3,664; −3,423] | +0,100 [+0,072; +0,128] |
| Tức thời, cùng guard | +0,157 [+0,136; +0,180] | +0,072 [+0,044; +0,100] |

**Độ phủ.** Trong 11.420 bước có chuyển tiếp hợp lệ, 11.251 (98,52%) tra được hàng đủ số mẫu, 162 (1,42%) dùng hàng back-off và 7 (0,06%) vắng khỏi bảng. Khi gộp back-off với hàng vắng, 169 bước (1,48%) thiếu hỗ trợ thực nghiệm theo ngưỡng đã định. Bảy trường hợp vắng đều ở nhóm NLoS. Con số hơn 97% dự phòng của một ứng viên cũ là trên thiết kế thí nghiệm khác, nên chỉ dùng để mô tả vấn đề độ phủ trước đây. [Kết quả cũ](MDP_FINAL_EVALUATION.md) · [Kết quả mới theo lượt](research/mdp_v2/evaluation.csv)

**Đánh đổi.** Guard 3 giây của MDP có thể chặn chuyển sang Gateway còn phủ khi tuyến cũ đã mất phủ. RSSI hiện có cho phép chuyển trong tình huống đó. Đối chứng tức thời với cùng guard cũng có khoảng 2 giây mất kết nối/lượt, giúp giải thích phần lớn chênh lệch so với các đối chứng chính. Dưới cùng guard, MDP tăng J và chất lượng link, kèm tăng ping-pong. Quét λ theo hệ số `0/0,5/1/2/4` và quét H/TTT cho SAW trên tập chọn. Mỗi điểm dùng cùng λ đo được để chấm. Hệ số 4 giảm khoảng 0,167 handover/lượt so với hệ số 1 ở tập chọn, với chất lượng link giảm từ 0,544 còn 0,491. Không đổi λ đã đo sau khi xem tập đánh giá. [Đồ thị Pareto](research/mdp_v2/pareto.png) · [Kết quả và CI đầy đủ](research/mdp_v2/results.json)

## 3. Đối chiếu PX4 SITL/Gazebo

Hai lượt khoảng 16 giây ở cùng cấu hình `map_PBL3`, X500 đứng tại điểm spawn `(36,0,1)`, SYSID 8, bắt đầu từ A. Đặt A NLoS tổng hợp và đặt gốc world của NED theo điểm spawn để Proxy tính đúng tọa độ. Dùng map đã cài trong PX4 tại thời điểm chạy. Map này chỉ khác bản repo một đoạn chữ `Gateway_C` chèn trong thẻ `cylinder`, tọa độ và bán kính phủ giống nhau. Gateway, Proxy và Central dùng tiến trình thật. Client đo nhận TCP của Central, thay cho giao diện QGC. PLR dưới đây tính trên bản tin `LOCAL_POSITION_NED` ghép bằng `time_boot_ms` giữa relay trước Proxy và client TCP, trong cửa sổ ghi gồm cả khởi động telemetry.

| Quan sát | Central RSSI | Central MDP v2 |
| --- | ---: | ---: |
| Handover xác nhận A → B | 1 | 1 |
| Ping-pong trong 5 s | 0 | 0 |
| Request → ACK | 54,004 ms | 0,299 ms |
| Khoảng trống quanh chuyển tại Central | 687,885 ms | 571,407 ms |
| Khoảng trống giữa hai bản tin NED nhận liên tiếp lớn nhất | 1.823,876 ms | 916,171 ms |
| NED phát / nhận | 17 / 15 | 17 / 16 |
| PLR trong mẫu NED | 11,76% | 5,88% |

Trong lượt MDP, log ghi `serving=A x=3,6,0 action=B reason=table fallback_total=0` rồi `Handover confirmed` và `route[8]=B`. Hai lượt đứng yên xác nhận được giao dịch và đường truyền. Chênh lệch một bản tin và khoảng trống chưa đủ để suy rộng thành lợi ích PLR hoặc độ trễ. Kịch bản bay waypoint A→B→C và điều kiện RF thực tế chưa được nghiệm thu với MDP v2. [Log, packet capture và phép tính](research/mdp_v2/sitl/summary.json) · [Log Central MDP](research/mdp_v2/sitl/mdp/central.log)

Để thử lại vùng giao, dùng `PX4_GZ_MODEL_POSE="36,0,1,0,0,0"`. Trong bản sao cấu hình Proxy đặt `position.transform.world_origin_of_ned_m=[36,0,0]`, `gateways[0].synthetic_channel="nlos"` và `handover.mode="central"`. Giữ `initial_gateway="A"` cho cả hai lượt. Chọn lần lượt `rssi` và `mdp` trong cấu hình Central, đặt `logging.handover_trace_file` khác nhau cho mỗi lượt và thu dữ liệu client như trên. Khớp `px4.expected_sysid` theo instance PX4 đang dùng.

## 4. Tái lập

Các lệnh chạy từ gốc repo. Đầu ra của từng lệnh phải là tên mới. Lệnh `sweep` đầy đủ và cách bật Central MDP nằm trong README. Bảng kèm repo có SHA-256 `61bbf343bc885a39a5b20d56a52382eb02a6d7a53f67a5b992c27ce0a0d90331`. [Hướng dẫn chạy](../README.md#6-thử-handover-mdp-v2-trong-px4-sitl)

Manifest lịch sử giữ hash của `config/proxy.json` tại thời điểm đo. Việc đổi chế độ handover mặc định sang Central thay đổi hash của file cấu hình. Benchmark v2 vẫn đọc các tham số mô hình RSSI, vùng phủ và quỹ đạo như trước.

```bash
mkdir -p out/mdp-v2-cli
v2=docs/research/mdp_v2
python3 scripts/mdp_handover_v2.py prepare out/mdp-v2-cli/observed.json "$v2"/calibration/*-proxy.csv
python3 scripts/mdp_handover_v2.py calibrate out/mdp-v2-cli/calibration.json "$v2"/calibration/calibration-?.csv
python3 scripts/mdp_handover_v2.py fit "$v2/training.json" out/mdp-v2-cli/kernel.json
python3 scripts/mdp_handover_v2.py solve out/mdp-v2-cli/kernel.json out/mdp-v2-cli/calibration.json out/mdp-v2-cli/policy_v2.json
cmp "$v2/policy_v2.json" out/mdp-v2-cli/policy_v2.json
python3 scripts/analyze_mdp_v2_sitl.py "$v2/sitl/rssi" "$v2/sitl/mdp"
```

`prepare` cũng nhận CSV `central_proxy_metrics_*.csv` có đủ schema. Nếu dùng `fit --evaluation`, truyền tệp snapshot chuẩn bị từ **lượt độc lập**. Khi đo lại trong SITL, dùng file trace riêng theo lượt, cùng địa điểm và thời lượng cho hai chế độ, rồi ghép cùng loại bản tin đầu vào và đầu ra như tệp `endpoint.csv`.

## 5. Bàn giao và giới hạn

- **PASS** 18 unit test Python, gồm sáu ca MDP v2 và 12 ca bộ MDP cũ. Unit C++ kiểm ngưỡng và dữ liệu thiếu.
- **PASS** 15 ca hồi quy loopback với Central build từ mã nguồn, gồm chế độ `manual`, giao dịch `auto` cũ, `saw`, `rssi` và MDP qua ba Gateway. Kiểm thử số Gateway thay đổi chạy ở chế độ cũ.
- **PASS** `prepare` đọc cả CSV Proxy và Central, `fit/solve` tái tạo đúng bảng. Hai lượt `sweep` với `PYTHONHASHSEED` khác nhau cho sáu tệp giống từng byte trên cùng môi trường.
- **PASS** Hai lượt SITL đối chiếu ở vùng giao A/B, xác nhận ACK và nhận dữ liệu ở client TCP. Hai bảng policy trước và sau hiệu chỉnh phép chấm trùng byte.
- **NOT RUN** Bay theo waypoint trong Gazebo với chính sách này, đo RF, kiểm định lợi ích PLR trên nhiều lượt SITL, và kiểm chứng mô hình cho số Gateway khác ba.

**Mã và cấu hình mới** gồm `scripts/mdp_handover_v2.py`, `scripts/benchmark_mdp_v2.py`, `scripts/analyze_mdp_v2_sitl.py`, `src/central/mdp_selector.h`, `src/central/handover_trace.h`, `config/central_mdp_v2.json`, `tests/test_mdp_handover_v2.py`, `tests/test_mdp_selector.cpp` và dữ liệu bằng chứng tại `docs/research/mdp_v2/`. Cập nhật `src/central/central.cpp`, `tests/test_gateway_load.py` và `README.md`.

MDP v2 có thể dùng để trình diễn handover thực thi trong SITL. Dữ liệu hiện tại ủng hộ cải thiện độ phủ và một lợi ích Reward nhỏ dưới cùng guard, nhưng không ủng hộ chọn MDP v2 thay RSSI hoặc SAW vì hiệu năng tổng thể. Không gian trạng thái còn gộp vận tốc, hướng và kênh RF theo cách gián tiếp qua RT/RSSI. Kết quả không xác lập tính Markov hoặc hiệu quả trên mạng thực.
