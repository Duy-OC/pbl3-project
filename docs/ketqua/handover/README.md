# Kết quả đo Handover (K1, K2, K3)

Đường dẫn: `docs/ketqua/handover`

Thư mục này lưu trữ mô tả kịch bản, file log, file CSV và kết quả tổng hợp cho 3 kịch bản đo thuật toán Handover (**RSSI**, **SAW**, **TOPSIS Euclidean**), **chưa bao gồm Skip Handover**.

## Cấu trúc thư mục

- [K1](K1/README.md) — Bay chéo A → B ở `5 m/s`, so sánh tỷ lệ mất telemetry (`9` lượt: 3 thuật toán × 3 seed `11, 22, 33`).
- [K2](K2/README.md) — Bay tiến lùi dọc đường trung trực `x = 30` trong vùng giao A/B ở `2 m/s`, đánh giá tác động của `H + TTT` lên hiện tượng ping-pong (`18` lượt: 3 thuật toán × 2 cấu hình lọc × 3 seed `11, 22, 33`).
- [K3](K3/README.md) — Bay qua vùng giao A/B/C ở `2 m/s` và `5 m/s` với `H + TTT` bật, chưa bật Skip Handover (`18` lượt: 3 thuật toán × 2 tốc độ × 3 seed `11, 22, 33`).

## Tệp lưu trong mỗi thư mục kịch bản

Mỗi thư mục `K1/`, `K2/`, `K3/` lưu các tệp sau cho từng lượt đo:
- `proxy_metrics_<run_id>.csv`: Vị trí world XYZ, khoảng cách/vùng phủ A/B/C, RSSI, thời gian lưu trú ước lượng (`rt_est_s`), RTT probe và gateway đang phục vụ.
- `handover_trace_<run_id>.csv`: Chuỗi sự kiện yêu cầu/xác nhận handover (ACK) và lý do chuyển tuyến từ Central.
- `central_<run_id>.log`: Nhật ký hoạt động của Central trong lượt đo.
- `results.json`: Kết quả tổng hợp các lượt đo của kịch bản (dùng cho Dashboard Node-RED).
