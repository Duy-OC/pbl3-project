# Nghiệm thu MDP v3 cho handover PBL3

MDP v3 là chế độ handover mặc định trong Central. Trên 300 lượt đánh giá ngoại tuyến, MDP v3 tăng tổng chất lượng nhận chiết khấu `J` khoảng **0,85%** so với RSSI cùng điều kiện, với ΔJ **+0,0261** và CI 95% **[+0,0172; +0,0363]**. Chênh lệch ping-pong **+0,020 lần/lượt** có CI **[−0,010; +0,050]**. Các kết quả nghiên cứu v1.1, v2 và v3 được lưu theo từng thí nghiệm.

## Mô hình và tích hợp

- State `(g,blk,x)` gồm Gateway đang phục vụ, chỉ báo blackout và các ô liên kết của A/B/C. Mỗi Gateway có mã ngoài vùng `0` và mã trong vùng `1+4·bRSSI+bRT`. Biên RSSI là −76, −66, −56 dBm và biên RT là 1, 2,5, 5 giây. Điểm đúng ngưỡng thuộc ô phía trên. RT không xác định ở một snapshot trong vùng và có RSSI hợp lệ được mã hóa vào ô RT cao nhất. Snapshot vị trí sai và RSSI thiếu không tạo mã liên kết hợp lệ.
- Khi giữ Gateway, bước có `blk=0` nhận chất lượng `b=clip((RSSI_tâm_ô+90)/50,0,1)` nếu vẫn phủ, bước có `blk=1` nhận 0. Bước sau đặt `blk=0`. Khi chuyển, Reward của bước là `−ε`, Gateway kế tiếp là đích, blackout kéo sang bước kế tiếp với xác suất `p₂`. RT chỉ dùng để dự báo. Mô hình bỏ `λho`.
- Học `Pext` từ các snapshot cách 250–750 ms trong cùng lượt, Central còn yêu cầu sequence liền kề trong cùng epoch. Hàng có tối thiểu 12 mẫu từ hai lượt nguồn dùng cộng một trên các đích quan sát và đích back-off. Hàng thưa giữ RSSI đại diện và giảm RT 0,5 giây. Với RT ở ô đầu, cách chiếu này đưa liên kết ra ngoài vùng. State chưa có dòng dùng dự phòng RSSI. Value Iteration dùng `γ=0,9`, hội tụ ở vòng 167 với sai số dư Bellman `8,68×10⁻⁹`.
- Central đọc phiên bản và các biên trực tiếp từ policy JSON. Với v3, Central bỏ thời gian giữ tuyến cố định, khóa giao dịch mới trong lúc request trước còn chờ ACK hoặc hết thời hạn, và tính `blk` từ thời điểm ACK chấp nhận gần nhất. Khi Gateway hiện tại mất phủ, đích còn phủ được xét ngay nếu giao dịch đang rảnh và snapshot đủ mới. Nếu không có đích còn phủ, Central ghi trạng thái và chờ. Khi chuyển ở SITL, Central không tự chèn blackout vào telemetry.
- `config/central.json` chọn policy v3 và `config/proxy.json` giao quyền quyết định cho Central. Policy v2 vẫn được parser hỗ trợ cùng guard cũ.

## Hiệu chỉnh từ dữ liệu bay

Có hai chuyến hiệu chỉnh tách trước đánh giá, mỗi chuyến bay ba vòng A→B→C→A. Chuyến đầu đặt A NLoS và dùng giới hạn tốc độ sẵn có của airframe. Chuyến sau dùng kênh sạch và giới hạn 8 m/s. Dữ liệu hình học dùng hai log Proxy. Tập fit lấy log Proxy của chuyến NLoS và CSV Central của chuyến sạch để mỗi chuyến chỉ được tính một lần. Hai nguồn cho 327 chuyển tiếp hợp lệ.

Từ 18 giao dịch đã xác nhận, thời gian trống giữa datagram cuối ở Gateway cũ và datagram đầu ở Gateway mới có trung vị **313,971 ms**. Với mỗi khoảng trống `d`, dùng `clip(d/500−1,0,1)` làm xác suất nội suy vào bước blackout thứ hai, rồi lấy trung bình trên các lần chuyển. Thu được **p₂ = 0,11072**. Ngưỡng runtime **8 ms** là trung vị thời gian ACK → datagram đầu ở đích, làm tròn lên ms. Nó có thể nhỏ hơn nhiều so với khoảng trống tổng vì có phần gián đoạn trước ACK. Có mẫu dưới 500 ms và trên 1.000 ms, vì vậy mô hình một hoặc hai bước chỉ là phép xấp xỉ. Hiệu chỉnh này sử dụng datagram chuyển tiếp trong SITL, với cỡ mẫu 18 và phổ bản tin của lần chạy cụ thể. [Dữ liệu hiệu chỉnh](research/mdp_v3/calibration.json)

Bộ sinh dùng quỹ đạo waypoint ngẫu nhiên, tốc độ 3–8 m/s, đoạn dừng và một Gateway suy hao thêm 15 dB trong đúng một phần ba lượt fit và đánh giá. Hình học dùng vòng bán kính 40 m, ăng-ten cao 3,6 m, log-distance với `p₀=−40 dBm`, `n=2`, `d₀=1 m`, và nghiệm đi ra khỏi đường tròn như Proxy. Từ các snapshot SITL khi UAV đang di chuyển, lấy cao độ world đại diện **24,989 m** cho bộ sinh, giữ nguyên cao độ ăng-ten. Tính lại các metric ở tọa độ đo cho 0 bất đồng vùng phủ, sai số tuyệt đối trung vị RSSI `2,7×10⁻⁹` dB và RT `4,0×10⁻¹⁰` s trên 407 cặp trong vùng.

| Chỉ số phân phối | Hai chuyến SITL | 30 lượt sinh ở cao độ tham chiếu | 30 lượt sinh sau hiệu chỉnh cao độ |
| --- | ---: | ---: | ---: |
| RSSI trung vị (dBm) | −69,06 | −68,49 | −70,62 |
| RT trung vị (s) | 6,01 | 6,48 | 6,48 |
| Dịch chuyển trung vị hai snapshot (m) | 3,91 | 2,48 | 2,48 |

RT P90 của hai chuyến SITL là 545,33 giây, chủ yếu do các snapshot vận tốc rất nhỏ vẫn có nghiệm hữu hạn. Bộ sinh có RT P90 13,09 giây cho các mẫu có RT hữu hạn. Cả hai đều vào ô RT cao nhất từ 5 giây. Chuyến bay giới hạn tốc độ và quỹ đạo ngẫu nhiên có phân phối khác nhau, đặc biệt khi gộp cả chuyến không giới hạn 8 m/s. Kết quả xác nhận công thức hình học tại vị trí đo và cho biết khoảng cách giữa hai phân phối. [Phân phối và sai số](research/mdp_v3/generator_validation.json)

## Đánh giá ngoại tuyến

Khóa 1.500 lượt fit, 200 lượt chọn ε và 300 lượt đánh giá độc lập với seed riêng. Tất cả phương pháp có cùng quỹ đạo, lịch rút blackout, thời gian bước và được chuyển ngay nếu đang mất phủ và có đích. RSSI giữ `H=5` dB, TTT 1 giây, với guard cố định đặt 0 như các đối chứng khác. SAW lấy `H=0,1`, TTT 0 từ cấu hình đánh giá v2, với tải hàng đợi bằng 0 trong benchmark này. Tức thời dùng quy tắc tham chiếu chọn RSSI chuẩn hóa cao hơn 0,02 khi tuyến hiện tại còn phủ. Mỗi lần chuyển ở mọi phương pháp tạo một hoặc hai bước blackout theo cùng `p₂`. Các đối chứng dùng cùng định nghĩa ping-pong A→B→A trong tối đa 5 giây và cùng bắt đầu từ A.

Chọn **ε=0,2** trên tập chọn bằng cách tối đa hóa chất lượng nhận chiết khấu `J`, dùng ít handover hơn để phân xử khi hòa. `J` dùng chung cho mọi phương pháp và không trừ ε. Bảng kết quả số còn có `J_net` khi trừ cùng ε đã chọn cho mỗi chuyển giao ở mọi phương pháp. Ở tập chọn, ε 0,1 và 0,2 gần như đồng hạng về `J`, chênh khoảng `1,25×10⁻⁷`. Hàng vắng trong tập đánh giá là **1/71.700** chuyển tiếp, 92 bước tra hàng back-off, 71.607 bước tra hàng đủ mẫu. [Manifest](research/mdp_v3/manifest.json) · [Pareto trên tập chọn](research/mdp_v3/pareto.png)

| Phương pháp | `J` | Chất lượng nhận | Handover/lượt | Ping-pong/lượt | Mất kết nối (s/lượt) |
| --- | ---: | ---: | ---: | ---: | ---: |
| RSSI + H + TTT | 3,07585 | 0,33975 | 7,093 | 0,237 | 11,955 |
| SAW + H + TTT | 3,00598 | 0,33615 | 8,080 | 0,663 | 12,460 |
| Tức thời | 3,09408 | 0,34294 | 7,537 | 0,437 | 12,178 |
| **MDP v3** | **3,10198** | **0,34145** | **6,923** | **0,257** | **11,875** |

Bootstrap ghép cặp 10.000 mẫu theo lượt. Dấu dương là giá trị MDP cao hơn đối chứng.

| Đối chứng | ΔJ [CI 95%] | Δ chất lượng | Δ handover | Δ ping-pong | Δ mất kết nối (s) |
| --- | --- | --- | --- | --- | --- |
| RSSI | +0,0261 [0,0172; 0,0363] | +0,00170 [0,00140; 0,00201] | −0,170 [−0,233; −0,107] | +0,020 [−0,010; 0,050] | −0,080 [−0,123; −0,035] |
| SAW | +0,0960 [0,0737; 0,1209] | +0,00530 [0,00434; 0,00630] | −1,157 [−1,330; −0,987] | −0,407 [−0,500; −0,320] | −0,585 [−0,697; −0,477] |
| Tức thời | +0,0079 [0,00037; 0,0165] | −0,00149 [−0,00178; −0,00120] | −0,613 [−0,727; −0,503] | −0,180 [−0,237; −0,127] | −0,303 [−0,383; −0,225] |

So với RSSI, nhóm kênh sạch (200 lượt) có ΔJ **+0,00361** [0,00100; 0,00730], Δ chất lượng +0,00050, Δ handover −0,245, Δ ping-pong −0,005 và Δ mất kết nối −0,14 s. Nhóm NLoS (100 lượt) có ΔJ **+0,07119** [0,04595; 0,09870], Δ chất lượng +0,00410, Δ handover −0,020, Δ ping-pong +0,070 và Δ mất kết nối +0,04 s. CI của Δ thời gian mất kết nối NLoS là [−0,04; +0,12] s. Độ lợi `J` tập trung ở nhóm NLoS trong benchmark và phụ thuộc mô hình kênh, waypoint, cách lượng tử hóa và phân phối blackout. [Các CI theo từng nhóm và đối chứng](research/mdp_v3/results.json) · [Kết quả theo lượt](research/mdp_v3/evaluation.csv)

## Đối chiếu PX4 SITL/Gazebo

Hai instance SITL riêng dùng world `map_PBL3`, X500, trần tốc độ ngang 8 m/s, điểm đích ở cao độ 25 m và cùng seed Gazebo/Proxy `1`. Mỗi vòng qua B→C→A với điểm bắt đầu A. Các tọa độ đích là tâm Gateway trong hệ tọa độ mô phỏng, sai số đến đích được chấp nhận dưới 2 m. Kịch bản nghiệm thu dùng kênh sạch. RSSI giữ H và TTT như trên, hai chế độ dùng cùng quy tắc chuyển khẩn. Dữ liệu đánh giá được thu sau khi khóa policy. Tuyến bay cùng hình học với lượt hiệu chỉnh nên bằng chứng SITL phản ánh tuyến đã biết.

Tác vụ offboard dùng kết nối loopback riêng cho cả hai chế độ. Dữ liệu đem chấm đi qua relay → Proxy → Gateway → Central → TCP client. PLR ghép `LOCAL_POSITION_NED` bằng `time_boot_ms` và cửa sổ nhận 1 giây kể từ lúc phát. Gián đoạn telemetry được báo bằng khoảng cách giữa hai NED thật sự nhận, đồng thời báo khoảng trống quanh giao dịch từ trace Central. [PX4 Offboard](https://docs.px4.io/main/en/flight_modes/offboard) · [PX4/Gazebo](https://docs.px4.io/main/en/sim_gazebo_gz/)

Phiên thu đầu dừng giữa vòng 10 vì hết thời lượng chạy lệnh. Cả hai chế độ đã hoàn thành chín vòng ở phiên đó. Vòng thứ mười của mỗi chế độ chạy trong một phiên mới với cùng cấu hình và seed. Phần vòng dở được lưu trong log và loại khỏi thống kê ở cả hai phía.

| Chỉ số tổng trên 10 vòng | RSSI | MDP v3 |
| --- | ---: | ---: |
| Handover đã nhận ACK | 30 | 30 |
| Ping-pong | 0 | 0 |
| NED phát / nhận trong 1 s | 2.480 / 2.361 | 2.477 / 2.363 |
| PLR | 4,80% | 4,60% |
| Khoảng giữa NED nhận, trung vị | 100,00 ms | 100,00 ms |
| Khoảng giữa NED nhận, lớn nhất | 1.099,95 ms | 1.099,83 ms |
| Khoảng trống quanh handover ở Central, trung vị | 368,12 ms | 293,98 ms |

Central MDP xác nhận đủ 30 giao dịch. Log quyết định ghi tra bảng và không có dòng dự phòng trong cả hai phiên. Chênh PLR quan sát được là khoảng −0,20 điểm phần trăm và chiều chênh lệch thay đổi ở vòng bù. Kết quả SITL xác nhận thực thi và đường telemetry, với bằng chứng còn hạn chế về lợi thế PLR hay độ ổn định vì các vòng liên tiếp dùng chung một tuyến và chỉ có hai lần khởi động mỗi chế độ. [Tổng hợp và số liệu từng vòng](research/mdp_v3/sitl/summary.json) · [Manifest SITL](research/mdp_v3/sitl/manifest.json)

## Tái lập và bàn giao

Bảng bàn giao có SHA-256 `62416300c64942323211a87ef0b7fcd1619f261f21f9d6dfe1ccde0e41cd5fe9`. Các lệnh dùng Python 3.10 trở lên với NumPy và Matplotlib. Script SITL dùng thêm pymavlink, Podman với container PX4, và Wine. Đầu ra của mỗi lệnh dùng đường dẫn mới.

```bash
v3=docs/research/mdp_v3
python3 scripts/mdp_handover_v3.py calibrate out/mdp-v3-calibration.json "$v3"/fit/*/handover-*.csv
python3 scripts/benchmark_mdp_v3.py out/mdp-v3-rebuild \
  --calibration "$v3/calibration.json" \
  --geometry-logs "$v3"/fit/*/proxy-*.csv \
  --observations "$v3/fit/nlos/proxy-nlos.csv" "$v3/fit/clean/links-clean.csv"
cmp "$v3/policy_v3.json" out/mdp-v3-rebuild/policy_v3.json
```

Có thể giải riêng với `fit`/`solve` sau khi giải nén `training.json.gz`, dùng `solve --epsilon .2`. Để chạy hai chế độ SITL như trong nghiệm thu, dùng Central đã build lại, container PX4 có mạng host và PX4 SITL build có map PBL3. Lệnh dưới dùng hai instance riêng, có thể mở hai terminal chạy song song.

```bash
px4_build="$HOME/PX4-Autopilot/build/px4_sitl_default"
python3 scripts/sitl_mdp_v3.py out/mdp-v3-sitl/rssi --px4 "$px4_build" \
  --central bin/central.exe --mode rssi --instance 7 --laps 10 --seed 1
python3 scripts/sitl_mdp_v3.py out/mdp-v3-sitl/mdp --px4 "$px4_build" \
  --central bin/central.exe --mode mdp --instance 8 --laps 10 --seed 1 \
  --policy docs/research/mdp_v3/policy_v3.json
python3 scripts/analyze_mdp_v3_sitl.py --rssi out/mdp-v3-sitl/rssi --mdp out/mdp-v3-sitl/mdp
```

**File mới** gồm `scripts/mdp_handover_v3.py`, `scripts/benchmark_mdp_v3.py`, `scripts/sitl_mdp_v3.py`, `scripts/analyze_mdp_v3_sitl.py`, `tests/test_mdp_handover_v3.py`, `config/central_mdp_v3.json`, báo cáo này và các hiện vật dưới `docs/research/mdp_v3/`. **File sửa** là `src/central/mdp_selector.h`, `src/central/central.cpp`, `src/central/handover_manager.h`, `tests/test_mdp_selector.cpp`, `tests/test_gateway_load.py` và `README.md`.

- **PASS** 21 unit test Python, gồm ba ca v3. Nghiệm giải tích kiểm cả hai biên `p₂=0/1` và một xác suất nội suy. Unit C++ kiểm bin v2/v3 và RT thiếu.
- **PASS** 16 ca hồi quy tích hợp loopback, gồm MDP v2, MDP v3 với blackout sau ACK và chuyển khẩn, cùng các chế độ Central cũ.
- **PASS** Tái lập bảng v3, tập dữ liệu fit, kết quả theo lượt, thống kê và kiểm chứng hình học giống từng byte. Chạy riêng CLI `fit`/`solve` cũng cho đúng bảng.
- **PASS** 10 vòng SITL cho mỗi chế độ, với 30 lần chuyển nhận ACK và đo NED đầu-cuối cho mỗi chế độ.
- **NOT RUN** Đo RF thực, nghiệm thu SITL với nhiều tuyến và nhiều seed, và đánh giá SITL NLoS ngoài hai chuyến hiệu chỉnh.

Để trình diễn thuật toán handover của đề tài trong SITL, dùng cấu hình v3. Kết quả ngoại tuyến cho thấy lợi ích nhỏ theo `J` với các quy tắc đánh giá đã khóa. Cần thêm các kịch bản SITL độc lập để kết luận về độ lợi PLR hoặc hiệu quả trên hệ thống thực.
