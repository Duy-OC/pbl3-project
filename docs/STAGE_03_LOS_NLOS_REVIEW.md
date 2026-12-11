# Rà soát LoS/NLoS trước Giai đoạn 4

Ngày 11/12/2026. Phạm vi gồm bản đồ PBL3, mô hình tổng hợp ở mục 2.1–2.3 của v1.1 và hành vi Proxy hiện tại.

Kiểm tra trước Giai đoạn 5 tái tạo CSV đúng nội dung đã lưu (**PASS**). Đối chiếu LOS sát mép nhà trên SITL, đổi nhãn theo pose khi Gazebo chạy và hiệu chuẩn RF có trạng thái **NOT RUN**. [Nghiệm thu bổ sung](STAGE_03_04_ACCEPTANCE.md)

## Kết luận

Map hiện tại đủ để xây dựng ca đường truyền trực tiếp bị che, giải che theo độ cao và so sánh các liên kết trong vùng chồng lấn. Phép giao với khối nhà phù hợp để **gán nhãn hình học cho dữ liệu tổng hợp**. Độ lớn 15 dB là tham số giả định trong v1.1. Proxy hiện lấy nhãn cố định theo Gateway từ `synthetic_channel`, nên bay qua vật cản trong Gazebo sẽ giữ nhãn đã cấu hình.

| Thành phần | Vai trò và phạm vi |
| --- | --- |
| Hình học | Dùng tọa độ ENU và độ cao anten 3,6 m từ `zones.json`. Tính khoảng cách ngang \(r_i\), khoảng cách 3D \(d_i\) và giao của đoạn anten–UAV với 12 khối `body_collision` của các tòa nhà. Đây là phép giao đoạn thẳng với hộp tĩnh, theo từng liên kết. |
| Truyền sóng | Áp dụng đúng (4) của v1.1, \(p_i = p_0 - 10n\log_{10}(\max(d_i,d_0)/d_0) - \Delta L_i\). Số liệu đầu ra là RSSI tổng hợp theo dBm. ITU-R P.1411 mô tả các mô hình LoS/NLoS ngoài trời phụ thuộc môi trường và các hiệu ứng đa đường. ITU-R P.526 trình bày vai trò của miền Fresnel và nhiễu xạ. [P.1411-13](https://www.itu.int/rec/R-REC-P.1411-13-202509-I/en) · [P.526-16](https://www.itu.int/rec/R-REC-P.526-16-202511-I/en) |
| Giả thiết mô phỏng | Dùng \(p_0=-40\) dBm, \(n=2\), \(d_0=1\) m, shadowing 0 dB và \(\Delta L_i\) là 0 hoặc 15 dB. Vùng phủ danh định lấy \(r_i\leq40\) m, độc lập với nhãn và RSSI. Trong lượt thử này, mọi tòa nhà bị cắt đều gán cùng một mức 15 dB trên mỗi liên kết, kể cả khi cắt nhiều nhà. |

## Đánh giá ngoại tuyến

Script lấy vị trí anten, bán kính và tham số log-distance từ cấu hình dự án. Nó kiểm tra 8 vị trí UAV tổng hợp với A/B/C, ghi cả điểm trong và ngoài vùng. Mỗi cặp vị trí–Gateway có hai kết quả RSSI đối chứng dùng đúng cùng khoảng cách và một cột chọn RSSI bằng nhãn hình học. Script chỉ dùng thư viện chuẩn Python.

```bash
python3 scripts/evaluate_los_nlos.py > /tmp/pbl3_los_nlos.csv
diff -u docs/STAGE_03_LOS_NLOS_SYNTHETIC.csv /tmp/pbl3_los_nlos.csv
```

| Vị trí UAV (m) | Liên kết trong vùng | Nhãn hình học và RSSI tổng hợp |
| --- | --- | --- |
| `(-4,36,5)` | A | LoS, −71,186 dBm |
| `(-12,36,5)` | A | NLoS do nhà tây bắc, −86,590 dBm |
| `(-12,36,20)` | A | LoS sau khi tăng độ cao, −72,327 dBm |
| `(30,0,5)` | A và B | Cả hai LoS, −69,552 dBm |
| `(20,-27,5)` | A và C | A NLoS do nhà trung tâm phía tây, −85,534 dBm. C LoS, −68,604 dBm. |
| `(40,-27,5)` | B và C | B NLoS do nhà trung tâm phía đông, −85,534 dBm. C LoS, −68,604 dBm. |
| `(30,-17.32,5)` | A, B và C | Cả ba LoS, xấp xỉ −70,799 dBm |
| `(-45,0,5)` | Ngoài cả ba vùng | Vẫn có kết quả hình học và RSSI tổng hợp trong CSV. Cổng vùng phủ sẽ chặn lưu lượng theo cấu hình Proxy. |

CSV có 24 dòng dữ liệu. Trong 12 cặp nằm trong vùng, phép giao cho 9 LoS và 3 NLoS. Hai cột đối chứng chênh 15,000 dB ở cả 24 cặp, vì chúng dùng cùng khoảng cách và thay đúng tham số \(\Delta L_i\). Chênh lệch giữa hai vị trí hoặc hai anten còn bao gồm thay đổi khoảng cách. Bộ tọa độ được chọn để bao phủ ca kiểm thử, nên tỷ lệ 3/12 chỉ mô tả bộ mẫu này.

## Giới hạn và nội dung cần kiểm chứng

- Phép giao chỉ dùng khối va chạm thân nhà. Cây trong map là mô hình hiển thị và bị loại khỏi tập vật cản. Kết quả bỏ qua giao cận biên theo miền Fresnel, vật liệu, xuyên tường, nhiễu xạ, phản xạ và fading. Cần bổ sung dữ liệu tần số, cấu hình anten và vật liệu hoặc phép đo độc lập nếu muốn hiệu chuẩn suy hao cho một liên kết vô tuyến cụ thể.
- Bộ dữ liệu ngoại tuyến kiểm chứng sự nhất quán giữa tọa độ, nhãn hình học và công thức tổng hợp. Kiểm chứng trên SITL cần phát lại các tọa độ, đối chiếu phép biến đổi NED → ENU và kiểm tra các điểm sát mép nhà. Tự đổi nhãn theo đường bay trong Proxy cần nguồn nhãn hình học lúc chạy.
- RTT và mất probe hiện đo bằng gói trên hệ thống mạng mô phỏng, tách khỏi mức suy hao tổng hợp 15 dB. Cần phép đo riêng để kết luận về độ trễ, mất gói hoặc chất lượng RF ngoài thực địa.

## Nguồn và tệp

- `PBL3_Giai_doan_2_Cong_thuc_thong_nhat_v1_1_MDP.docx`, mục 2.1–2.3 và phương trình (4). Tài liệu nội bộ của nhóm quy định công thức và các tham số.
- [ns-3 Model Library, LogDistancePropagationLossModel](https://www.nsnam.org/docs/models/html/propagation.html#logdistancepropagationlossmodel) mô tả dạng suy hao theo khoảng cách và mốc tham chiếu. Nguồn này hỗ trợ dạng mô hình, còn mức 15 dB lấy từ tài liệu nhóm.
- Đầu vào gồm [map_PBL3.sdf](../simulation/worlds/map_PBL3.sdf), [zones.json](../config/zones.json) và [proxy.json](../config/proxy.json). SDF trong repo trùng nội dung với bản trong thư mục world của PX4 tại thời điểm rà soát.
- Tệp cập nhật là [STAGE_03_REPORT.md](STAGE_03_REPORT.md). Tệp mới gồm báo cáo này, [script đánh giá](../scripts/evaluate_los_nlos.py) và [CSV tổng hợp](STAGE_03_LOS_NLOS_SYNTHETIC.csv).
