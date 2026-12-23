# Tìm bằng ảnh — kiểm thử thủ công bằng webcam (FR-018, #13)

Mục đích: đo tìm bằng ảnh với **camera thật**, bổ sung cho hai phép đo tự động trong `docs/business-rules.md`
("Decisions 2026-12-23"): bộ ảnh giả lập (*synthetic, same-source*) và phép đo không rò rỉ (`--holdout`).

## Chuẩn bị

- Backend `http://localhost:8000` (`DEMO_MODE=true`, `IMAGE_SEARCH_ENGINE=basic`, mặc định), web `http://localhost:5173`. Muốn so với `clip`: khởi động lại backend với `IMAGE_SEARCH_ENGINE=clip` (cần mô hình và vector ảnh: `python -m app.cli rebuild-image-vectors --all`) và ghi kết quả vào cột riêng.
- Mở từng file dưới đây trên điện thoại (độ sáng màn hình tối đa), hoặc in ra.
- Trên web: bấm biểu tượng camera trong ô tìm kiếm → **Dùng webcam** → đưa ảnh vào khung, cách ~20–30 cm → **Chụp**. Sau mỗi lần: **Chụp lại**.
- Ghi kết quả: **top-1** (ứng viên đầu tiên đúng), **in top-3** (đúng nhưng ở vị trí 2–3), **wrong** (có ứng viên nhưng không có sản phẩm đúng), **not found** (thông báo "Không tìm thấy…"). Ghi % độ giống của ứng viên đầu tiên (nếu có).

Lưu ý: nhãn và ảnh dưới đây chính là ảnh đã được lập chỉ mục, nên phép thử này đo camera thật + ánh sáng thật trên ảnh đã biết (gần với trường hợp người bán tải đúng mặt trước mà người mua chụp). Nếu có bao bì thật của các sản phẩm này, chụp bao bì thật sẽ cho con số sát thực tế hơn.

## 10 sản phẩm demo (đang bán)

| # | product_id | Sản phẩm | Cửa hàng | Nhãn mặt trước (PNG) | Ảnh sản phẩm |
|---|---|---|---|---|---|
| 1 | 1 | Nước tương đậu nành lên men tự nhiên | Vườn Chay An Lạc | `C:\Projects\is-backend\docs\demo-data\labels\p01_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p01.jpg` |
| 2 | 3 | Tương ớt chay | Vườn Chay An Lạc | `C:\Projects\is-backend\docs\demo-data\labels\p03_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p03.jpg` |
| 3 | 10 | Dầu mè nguyên chất | Vườn Chay An Lạc | `C:\Projects\is-backend\docs\demo-data\labels\p10_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p10.jpg` |
| 4 | 11 | Mì ăn liền chay vị nấm | Thiện Tâm Foods | `C:\Projects\is-backend\docs\demo-data\labels\p11_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p11.jpg` |
| 5 | 17 | Đậu hũ sốt cà đóng hộp | Thiện Tâm Foods | `C:\Projects\is-backend\docs\demo-data\labels\p17_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p17.jpg` |
| 6 | 21 | Nấm hương khô | Hạt Sen Organic | `C:\Projects\is-backend\docs\demo-data\labels\p21_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p21.jpg` |
| 7 | 25 | Hạt điều rang muối | Hạt Sen Organic | `C:\Projects\is-backend\docs\demo-data\labels\p25_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p25.jpg` |
| 8 | 28 | Sữa đậu nành nguyên chất | Hạt Sen Organic | `C:\Projects\is-backend\docs\demo-data\labels\p28_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p28.jpg` |
| 9 | 34 | Bánh quy yến mạch thuần chay | Bếp Chay Cô Ba | `C:\Projects\is-backend\docs\demo-data\labels\p34_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p34.jpg` |
| 10 | 38 | Chuối sấy giòn | Bếp Chay Cô Ba | `C:\Projects\is-backend\docs\demo-data\labels\p38_front.png` | `C:\Projects\is-backend\frontend\public\img\products\p38.jpg` |

## Kết quả

Mỗi sản phẩm chụp hai lần: nhãn (L) và ảnh sản phẩm (P).

| # | product | result (top-1 / in top-3 / wrong / not found) | similarity % |
|---|---|---|---|
| 1L | Nước tương đậu nành lên men tự nhiên — nhãn | | |
| 1P | Nước tương đậu nành lên men tự nhiên — ảnh | | |
| 2L | Tương ớt chay — nhãn | | |
| 2P | Tương ớt chay — ảnh | | |
| 3L | Dầu mè nguyên chất — nhãn | | |
| 3P | Dầu mè nguyên chất — ảnh | | |
| 4L | Mì ăn liền chay vị nấm — nhãn | | |
| 4P | Mì ăn liền chay vị nấm — ảnh | | |
| 5L | Đậu hũ sốt cà đóng hộp — nhãn | | |
| 5P | Đậu hũ sốt cà đóng hộp — ảnh | | |
| 6L | Nấm hương khô — nhãn | | |
| 6P | Nấm hương khô — ảnh | | |
| 7L | Hạt điều rang muối — nhãn | | |
| 7P | Hạt điều rang muối — ảnh | | |
| 8L | Sữa đậu nành nguyên chất — nhãn | | |
| 8P | Sữa đậu nành nguyên chất — ảnh | | |
| 9L | Bánh quy yến mạch thuần chay — nhãn | | |
| 9P | Bánh quy yến mạch thuần chay — ảnh | | |
| 10L | Chuối sấy giòn — nhãn | | |
| 10P | Chuối sấy giòn — ảnh | | |

### Mặt hàng không có trên sàn

Chụp 5 bao bì thực phẩm bất kỳ ở nhà (không bán trên Sàn Chay). Kết quả đúng là **not found**; mọi ứng viên được hiện ra là nhận nhầm (ghi tên ứng viên đầu tiên).

| # | item (not on the marketplace) | result (not found / wrong: tên ứng viên) | similarity % |
|---|---|---|---|
| N1 | | | |
| N2 | | | |
| N3 | | | |
| N4 | | | |
| N5 | | | |
