# Dữ liệu Thực nghiệm Handover & Kiểm chứng Hệ thống (5 System Tests)

Đường dẫn: `docs/ketqua/handover/`

Thư mục này lưu trữ 5 bộ kết quả gốc đầy đủ (JSON, CSV, báo cáo Markdown và log chuyến bay) dùng trực tiếp để xuất toàn bộ bảng biểu và 5 hình vẽ trong bài báo [paper/main.tex](../../../paper/main.tex) thông qua [scripts/export_paper_figures.py](../../../scripts/export_paper_figures.py).

| Thư mục dữ liệu | Nội dung thí nghiệm | Lệnh tái lập |
| --- | --- | --- |
| [exp_step_a_20261223_003039](exp_step_a_20261223_003039/report.md) | **Bước (a):** So sánh 1 GW vs 3 GW (vùng phủ 2D), chuyển đổi RLF đĩa 40 m → thuần tín hiệu ($Q_{\text{out}}=-75\text{ dBm}$), quét độ nhạy $Q_{\text{out}} \times N_{310}$ ($n=200$, seeds `1001..1200`). | `node scripts/run_step_experiments.js --step a` |
| [exp_step_b_20261223_003057](exp_step_b_20261223_003057/report.md) | **Bước (b):** Khảo sát nhiễu định vị/vận tốc ($\sigma_{\text{pos}}=1.5\text{ m}, \sigma_{\text{vel}}=0.5\text{ m/s}$) và sai lệch bán kính $R_{\text{est}} \in \{35, 40, 45\}\text{ m}$ ($n=200$). | `node scripts/run_step_experiments.js --step b` |
| [exp_step_c_20261223_003109](exp_step_c_20261223_003109/report.md) | **Bước (c) — Test 1:** Tinh chỉnh công bằng 42 ô (seeds `1..100`) → đánh giá mù `T4_mapPBL3` ($n=500$, seeds `1001..1500`) cho 1 GW, `RSSI A3`, `RSSI+RT`, `TOPSIS`, `SAW` và ma trận ablation $2\times 2$ (`A-TTT`, `Skip`), kèm quét tải `K4`. | `node scripts/run_step_experiments.js --step c` |
| [exp_test5_scalability_20261223_163731](exp_test5_scalability_20261223_163731/report.md) | **Test 5:** Khả năng mở rộng 3D NLoS theo số trạm $K \in \{1, 2, 3, 4, 6\}$ trong `map_PBL3` và khoảng cách liên trạm $D \in [40, 140]\text{ m}$ trên vùng rộng $220\times 210\text{ m}$. | `node scripts/run_test5_scalability.js` |
| [exp_sitl_sys_20261223_164132](exp_sitl_sys_20261223_164132/report.md) | **Tests 2, 3 & 4:** 13 chuyến bay PX4 SITL khép kín thật (`5` chuyến `RSSI A3`, `5` chuyến `SAW`, `3` chuyến `SIGKILL gateway_a` giữa chuyến), đo PLR MAVLink v2 thô, gói trùng, độ trễ ACK uplink `2 Hz` và thời gian tự động chuyển dự phòng. | `node scripts/run_sitl_system_tests.js` |
