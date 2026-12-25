# is-backend — sàn TMĐT thực phẩm chay

Backend cho đồ án IS (UEH). Nguồn nghiệp vụ: `docs/` (đọc `docs/README.md` trước; thứ tự ưu tiên nguồn ở đó).
Stack: Python 3.10+ · FastAPI · SQLAlchemy 2 (map vào bảng có sẵn, không tự tạo bảng) · MySQL 8 · pytest.

## Cài đặt lần đầu

1. Trong MySQL Workbench (tài khoản root): sửa mật khẩu rồi chạy `db/scripts/create-app-user.sql`.
2. Chép `.env.example` thành `.env`, điền cùng mật khẩu đó và một `JWT_SECRET` ngẫu nhiên.
3. Tạo môi trường Python:
   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -e ".[dev]"
   ```
4. Tạo DB `is_backend`: mở `docs/schema.sql` trong Workbench → Execute all.
5. Seed (chỉ sau khi đã duyệt): `db/seed/01_roles_permissions.sql`, rồi `02_reference_data.sql`, `03_m7_permissions.sql`, `04_moderator_complaints.sql`. Database đã có sẵn: chạy `.venv\Scripts\python -m app.cli grant-moderator-complaints` để kiểm duyệt viên xử lý được khiếu nại.
6. Tạo tài khoản nhân viên: `.venv\Scripts\python -m app.cli create-staff --email admin@san.vn --name "Quản trị" --role Administrator`
7. (Không bắt buộc) Cài Tesseract để đọc ảnh nhãn: xem mục "OCR (Tesseract)" bên dưới.

## OCR (Tesseract)

Ảnh nhãn sản phẩm (UC02) được đọc bằng Tesseract với dữ liệu tiếng Việt (`vie`). OCR chỉ là gợi ý cho moderator, không tự duyệt gì. Khi chưa cài Tesseract, backend vẫn chạy bình thường nhưng mọi trường OCR là `UNREADABLE`, nên **kịch bản demo `p41`** (khai thuần chay, nhãn ghi "bột sữa", hệ thống bật cảnh báo `conflict_flag`) **chỉ chạy được khi đã cài Tesseract**.

Cài trên Windows:
1. Cài bản Tesseract cho Windows của UB Mannheim, bằng một trong hai cách:
   - tải bộ cài từ https://github.com/UB-Mannheim/tesseract/wiki; khi cài, ở bước *Choose Components* mở *Additional language data* và tích **Vietnamese**;
   - hoặc dùng winget:
     ```powershell
     winget install UB-Mannheim.TesseractOCR
     ```
2. Kiểm tra có tiếng Việt (phải thấy dòng `vie`):
   ```powershell
   & "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
   ```
   Nếu thiếu `vie` (thường gặp khi cài bằng winget), tải `vie.traineddata` từ https://github.com/tesseract-ocr/tessdata và chép vào `C:\Program Files\Tesseract-OCR\tessdata` (cần quyền Administrator). Không có quyền Administrator: chép `vie.traineddata` cùng hai thư mục `configs` và `tessconfigs` (lấy từ `tessdata` của Tesseract) vào một thư mục của bạn, rồi đặt `TESSDATA_DIR` trong `.env` (backend và test sẽ dùng thư mục đó).
3. Backend tự tìm `tesseract` trong PATH, rồi tới `C:\Program Files\Tesseract-OCR\tesseract.exe`. Cài ở chỗ khác thì đặt `TESSERACT_CMD` trong `.env`. Muốn tắt OCR, đặt `OCR_ENGINE=none`.
4. Kiểm tra bằng test thật: `.venv\Scripts\python -m pytest tests/unit/test_ocr_tesseract.py`. Test này bị skip khi chưa có Tesseract kèm `vie`.

Các test khác không gọi Tesseract; chúng dùng bộ OCR giả (`tests/fakes.py`).

## Bộ dữ liệu demo và giấy tờ mô phỏng

- 42/42 sản phẩm có ảnh; nguồn và giấy phép ở trang `/nguon-anh` và `frontend/public/img/products/CREDITS.md`.
- Giấy tờ mô phỏng đủ 11 loại, giá trị để đăng ký bằng tay hai nhà bán mới và 19 ca kiểm thử: `docs/demo-data/documents/` (đọc `README.md`, `TEST_CASES.md` ở đó).
- Đóng gói gửi giảng viên (không có tài khoản, mật khẩu, bản sao CSDL): `.venv\Scripts\python -m scripts.export_dataset` → `var/export/san-chay-dataset.zip`.
- Kiểm thử bằng trình duyệt mà không đụng DB demo: `python -m scripts.qa_stack reset | start | load | stop` (DB `*_test`, cổng 8010 và 5180, thư mục tải lên riêng). Không chạy pytest khi các máy chủ này đang bật.

## Quét nhãn để điền form sản phẩm

Người bán mở "Thêm sản phẩm" (hoặc một bản nháp), chọn ảnh mặt trước và mặt thành phần rồi bấm **Quét nhãn**. `POST /ocr/label-scan` (chỉ tài
khoản người bán) đọc mã vạch và chữ bằng Tesseract ngay trên máy chủ, không gửi ảnh ra ngoài, rồi gợi ý 10 ô của form và nguyên liệu cần tránh.

- Mọi giá trị là gợi ý được đánh dấu để kiểm tra. Ô đọc không đủ chắc chắn được để trống và liệt kê ở "Chưa đọc được". Ô người bán đã nhập
  không bị ghi đè: form hỏi giữ lại hay dùng theo nhãn. Ngành hàng và giá do người bán nhập.
- Nguyên liệu cần tránh: "Có" khi bảng thành phần nêu tên; "Có thể chứa" khi cảnh báo "có thể chứa" nêu tên; "Không có" chỉ khi nhãn ghi "không chứa ..."; còn lại "Chưa rõ".
- Khi lưu, ảnh vừa quét trở thành ảnh nhãn của phiên bản.
- Độ chính xác trên nửa giữ lại (5 sản phẩm mới, nhãn do máy vẽ): 95,0% ô đúng với nhãn sạch, 92,0% với nhãn nghiêng, mờ, tối. Bảng từng ô: `docs/demo-data/ocr-labels/README.md`.
- **Giấy tờ khi đăng ký bán hàng chưa quét được:** lúc đó người bán chưa có tài khoản, mà các endpoint OCR đều cần đăng nhập và không nên mở công khai.

## Tìm bằng ảnh (FR-018, #13)

`POST /search/by-image` (nút camera trên web) trả hai danh sách:
- **"Đúng sản phẩm này"** (`items`, `matched_by`): mã vạch trong ảnh, hoặc chữ trên bao bì đọc bằng OCR (Tesseract), hoặc Vision API nếu đã bật.
- **"Sản phẩm tương tự"** (`similar`, tối đa 8, kiểu Shopee): các sản phẩm trên sàn trông giống ảnh. Ảnh có thể là ảnh sản phẩm trên mạng, một món ăn hay một gói hàng.

Cách tính độ giống: so ảnh với **ảnh sản phẩm** (mặt OTHER, không so với nhãn vì mọi nhãn demo cùng một mẫu thiết kế) và với mô tả tiếng Anh của **loại sản phẩm** ("a photo of soy sauce"…), bằng mô hình **OpenCLIP ViT-B/32** (LAION-2B, giấy phép MIT). Dưới ngưỡng 0,63 thì bỏ, nên ảnh xe hơi hay khuôn mặt không ra gì. Hai danh sách đều rỗng thì hiện "Không tìm thấy sản phẩm tương tự". Ảnh người dùng chụp không được lưu và không gửi đi đâu; mô hình chạy trên CPU bằng numpy (không cần torch).

![Ảnh bánh quy: sản phẩm tương tự](docs/screenshots/image-search/tuong-tu-banh-quy-1440.png)

**Ghi chú cho đồng đội — sau khi pull nhánh này** (một lần trên mỗi máy):
```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
```
```powershell
.venv\Scripts\python -m app.cli download-image-model
```
sau đó **một trong hai**: nạp lại demo (xóa dữ liệu đang có)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\reset_demo.ps1
```
hoặc giữ dữ liệu và chỉ tính vector cho mọi ảnh đã duyệt:
```powershell
.venv\Scripts\python -m app.cli rebuild-image-vectors --all
```
`download-image-model` tải vào `var/models/` (từ trang Hugging Face của tác giả, phiên bản cố định, có kiểm tra vector tham chiếu): phần xử lý ảnh ~350 MB, phần xử lý chữ ~127 MB (lưu float16) và bộ tách từ, rồi tính sẵn vector của các mô tả loại sản phẩm. Chưa tải mô hình thì tìm bằng ảnh vẫn chạy, chỉ có "Đúng sản phẩm này" (như `IMAGE_SEARCH_ENGINE=basic`).

**Chạy offline:** sau khi đã tải mô hình, khởi động backend và tìm bằng ảnh không gọi mạng: mô hình đọc từ `var/models/`, OCR (Tesseract) và mã vạch chạy tại máy, vector nằm trong MySQL. Chỉ `download-image-model` dùng mạng, và bước dự phòng Vision API chỉ chạy khi đã đặt `VISION_PROVIDER` + `VISION_API_KEY` trong `.env` (mặc định tắt). Test `test_with_the_model_downloaded_the_search_never_opens_a_network_connection` chặn mọi kết nối ngoài loopback để kiểm tra điều này.
- File mô hình nằm ở `var/models/` (đổi bằng `IMAGE_MODEL_DIR`), không bao giờ commit. RAM đo được: tiến trình backend tăng ~380 MB (private bytes) sau lượt tìm bằng ảnh đầu tiên; phần xử lý chữ chỉ nạp một lần để tính vector mô tả rồi giải phóng (Windows, 2026-12-23). Một lượt tìm (kể cả OCR) trung vị ~1,9 s.
- Vector ảnh (`VERSION_IMAGE.image_vector`, 512 số float32 = 2048 byte) được tính khi moderator duyệt một phiên bản; `rebuild-image-vectors` tính các vector còn thiếu (thêm `--all` để tính lại tất cả), `scripts/reset_demo.py` tự chạy lệnh này sau khi nạp demo.
- `IMAGE_SEARCH_ENGINE=clip` (mặc định: đúng sản phẩm + sản phẩm tương tự) hoặc `basic` (chỉ đúng sản phẩm). Loại sản phẩm lấy từ tên theo luật từ khóa trong `app/modules/imagesearch/product_types.py`.
- **Đo chất lượng, không rò rỉ** (2026-12-23): 49 ảnh Pexels không thuộc danh mục (39 ảnh đồ ăn cùng loại với sản phẩm trên sàn + 10 ảnh không liên quan), danh sách và nhãn ở `tests/fixtures/image_search_external/photos.csv`, tải ảnh bằng `.venv\Scripts\python scripts\fetch_image_search_external.py` (ảnh không commit). Ngưỡng chọn trên nửa "tune", báo cáo trên nửa "test" (17 ảnh đồ ăn + 5 ảnh không liên quan): **hit@3 theo loại 100% (17/17)** (chỉ so ảnh: 64,7%), precision@3 60,8%, ảnh không liên quan không ra gì 5/5. Chạy lại: `.venv\Scripts\python scripts\eval_image_search.py --external` (thêm `--details` để xem từng ảnh). "Đúng sản phẩm này" đo riêng, chỉ khi thấy được bao bì: bộ ảnh giả lập nhãn (`tests/fixtures/image_search_eval/`, chạy script không tham số) 64,8% top-1. Chi tiết, bảng từng bước và giới hạn ở `docs/business-rules.md` ("FR-018 similar products").

## Chạy

```powershell
.venv\Scripts\python -m uvicorn app.main:app --reload
```
Tài liệu API: http://127.0.0.1:8000/docs

## Giao diện web (frontend)

`frontend/` là giao diện khách hàng và người bán (React + Vite + TypeScript, tiếng Việt, thương hiệu tạm "Sàn Chay"). Cần Node.js LTS. Có ba mốc: F1 duyệt sản phẩm (tìm bằng chữ và bằng ảnh, lọc chế độ ăn, đăng ký/đăng nhập); F2 mua hàng (giỏ, địa chỉ, báo giá phí giao, đặt hàng ONLINE và COD, trang thanh toán mô phỏng, đơn mua và theo dõi giao hàng, hủy, xác nhận nhận hàng, đánh giá, khiếu nại, hoàn tiền); F3 kênh người bán (đăng ký cửa hàng, vào kênh bằng mật khẩu của cửa hàng, sản phẩm + ảnh nhãn + khai báo + nộp duyệt, lô hàng, nhận/từ chối đơn, vận đơn và lấy hàng, giải trình khiếu nại). Kênh người bán dùng token riêng (`sanchay.seller`), không bao giờ cấp theo email của tài khoản mua hàng.

```powershell
.venv\Scripts\python -m uvicorn app.main:app
```
```powershell
cd frontend; npm install; npm run dev
```
Mở http://localhost:5173. Kiểm tra toàn bộ: `npm run check` (typecheck, lint, vitest, build). Muốn có đơn mẫu và mục "Bán chạy", đặt `DEMO_BUYER_EMAIL` và `DEMO_BUYER_PASSWORD` trong `.env` rồi chạy bộ nạp demo (không in mật khẩu). Ảnh banner/danh mục: xem `frontend/public/img/CREDITS.md`. Địa chỉ API đặt bằng `VITE_API_URL` (xem `frontend/.env.example`, mặc định http://localhost:8000). Bật `DEMO_MODE=true` ở backend nếu cần các route `/demo/*`.

Khi API đổi: `npm run gen:api` (trong `frontend/`) sinh lại kiểu từ `docs/openapi.json` và bảng thông báo lỗi tiếng Việt theo `error.code` (`scripts/export_error_messages.py`).

### Khu quản trị (`/admin`)

Đăng nhập ở tab "Nhân viên". Menu chỉ hiện mục mà tài khoản có quyền, kèm số việc đang chờ:

| Trang | Địa chỉ | Vai trò có sẵn dùng được |
|---|---|---|
| Tổng quan | `/admin` | cả ba (báo cáo: Administrator) |
| Hồ sơ người bán | `/admin/ho-so-nguoi-ban` | Moderator |
| Phiên bản sản phẩm | `/admin/phien-ban-san-pham` | Moderator |
| Khiếu nại | `/admin/khieu-nai` | Moderator, Support; Administrator với vụ có khoản hoàn |
| Sản phẩm vi phạm | `/admin/san-pham-vi-pham` | Support, Administrator |
| Hoàn tiền & đối soát | `/admin/hoan-tien` | cả ba (đối soát: Support, Administrator) |
| Người bán | `/admin/nguoi-ban` | Moderator (khôi phục), Administrator |
| Phân quyền | `/admin/phan-quyen` | Administrator |
| Tiêu chí duyệt | `/admin/tieu-chi` | Administrator |
| Nhật ký | `/admin/nhat-ky` | Administrator |

Tạo tài khoản nhân viên vẫn dùng lệnh `app.cli create-staff` (mật khẩu gõ tại prompt). Bài blog và thông báo cho người mua, người bán chưa có trang.

## Dữ liệu demo

`scripts/load_demo_data.py` nạp 5 nhà bán và 42 sản phẩm mô phỏng (`docs/demo-data`) **chỉ qua API**, theo đúng thứ tự người dùng thật làm. Backend phải đang chạy, đã nạp seed (`db/seed`), và đã có sẵn một moderator tạo bằng `app.cli create-staff`. Mật khẩu chỉ đặt trong biến môi trường, không ghi vào file:
```powershell
$env:DEMO_MOD_EMAIL = "mod@san.vn"; $env:DEMO_MOD_PASSWORD = Read-Host; $env:DEMO_SELLER_PASSWORD = Read-Host
```
```powershell
.venv\Scripts\python -m scripts.load_demo_data --base-url http://localhost:8000
```
### Đặt lại dữ liệu demo

Muốn xóa sạch và nạp lại từ đầu, **tự chạy** (script không chạy tự động và hỏi gõ lại tên database trước khi xóa):
```powershell
powershell -ExecutionPolicy Bypass -File scripts\reset_demo.ps1
```
Script xóa và tạo lại database trong `DATABASE_URL` (từ chối database `*_test`), chạy `docs/schema.sql` và `db/seed` 01–04, dọn thư mục tệp tải lên, rồi gọi `app.cli create-staff` cho ba tài khoản: moderator, `admin@demo.example.com` (Administrator) và `hotro@demo.example.com` (Support). Mật khẩu gõ tại prompt, không lưu. Sau đó nhắc bạn khởi động lại backend với `DEMO_MODE=true` và chạy bộ nạp demo; mật khẩu cho bộ nạp lấy từ biến môi trường `DEMO_*` hoặc gõ tại prompt, chỉ truyền cho tiến trình nạp, không ghi vào file.

Bộ nạp: cuối cùng in tóm tắt; mã thoát 1 nếu có bước lỗi, 2 nếu thiếu biến môi trường. Chạy lại sẽ bỏ qua phần đã có. Kịch bản `p41` chỉ hiện cảnh báo mâu thuẫn khi máy đã cài Tesseract.

### Lịch sử bán hàng mô phỏng (cho tab "Báo cáo tài chính")

Lệnh dưới tạo khoảng 30 ngày đơn hàng mô phỏng **qua mã API** với đồng hồ mô phỏng, trong một database riêng (`is_backend_history`); không đụng tới `is_backend`. Lý do cần database riêng: cửa hàng và sản phẩm demo trong `is_backend` mới được duyệt gần đây, đơn của 30 ngày trước sẽ có ngày trước khi được duyệt. Chạy một lần `db/scripts/grant-history-database.sql` bằng root trong MySQL Workbench, rồi:
```powershell
.venv\Scripts\python -m scripts.simulate_sales --new-database is_backend_history
```
Lệnh hỏi gõ lại tên database và đặt một mật khẩu chung cho các tài khoản mô phỏng. Sau đó chạy backend với database đó (tắt backend cũ trước, cùng cổng 8000):
```powershell
.venv\Scripts\python -m scripts.simulate_sales --serve is_backend_history
```

### Sửa tồn kho của các lần giao cũ

Từ 2026-12-24, giao hàng tự trừ tồn của lô. Database đã có đơn giao trước đó thì khởi động lại backend bằng mã mới, rồi chạy:
```powershell
.venv\Scripts\python -m app.cli correct-batch-stock
```
Lệnh liệt kê các lô chưa trừ, chỉ sửa sau khi bạn gõ lại tên database, và chạy lại bao nhiêu lần cũng không trừ hai lần. Lô mà cửa hàng đã tự sửa số sau khi giao chỉ được liệt kê; muốn trừ cả các lô đó thì thêm `--include-edited`. Database khác trên cùng máy chủ: `--database is_backend_history`.

## Job định kỳ và chế độ demo

- Job tự hủy đơn ONLINE chưa thanh toán sau 30 phút chạy mỗi phút trong app (APScheduler) khi `SCHEDULER_ENABLED=true`. Chạy tay một lần: `.venv\Scripts\python -m app.cli run-jobs`.
- Cổng thanh toán là mô phỏng; callback ký bằng `GATEWAY_SECRET` (đặt trong `.env`).
- Job tự hoàn tất đơn DELIVERED sau 3 ngày chạy mỗi 10 phút trong cùng scheduler.
- Các route `/demo/*` (giả lập người mua thanh toán xong, các mốc giao hàng, đối tác trả lời yêu cầu hủy vận đơn) chỉ có khi `DEMO_MODE=true`.

## Test

```powershell
.venv\Scripts\python -m pytest
```
Kiểm tra code (lint): `.venv\Scripts\python -m ruff check app tests`

Mô tả API: [`docs/openapi.json`](docs/openapi.json). Sau khi đổi endpoint, chạy `.venv\Scripts\python -m app.cli export-openapi` (test báo nếu file đã cũ).

Test integration dùng DB `is_backend_test` (xóa và tạo lại từ `docs/schema.sql` mỗi lần chạy). Nếu chưa cấu hình MySQL, các test này bị skip kèm lý do.

## Cấu trúc

- `app/core` — config, DB session (1 request = 1 transaction), bảo mật, lỗi, đồng hồ (giờ VN).
- `app/shared` — audit log, phân quyền, notify() (chỉ ghi log, quyết định #12), lưu file.
- `app/integrations` — kết nối bên ngoài; M2 có bộ đọc OCR (Tesseract hoặc không có OCR).
- `app/models` — map các bảng của `docs/schema.sql`. `tests/integration/test_schema_mapping.py` chặn cột/bảng ngoài schema.
- `app/modules/<module>` — `router.py`, `schemas.py`, `service.py` theo use case.
- `db/seed`, `db/scripts` — seed và script tiện ích.

## Milestone

Lộ trình 7 milestone (ghi trong `docs/business-rules.md`, mục "Decisions 2026-12-14"). Một milestone chỉ xong khi test của nó **và** của mọi milestone trước đều pass; chỉ khi đó mới sang milestone sau.

| | Use case | Kèm theo | Trạng thái |
|---|---|---|---|
| M1 | UC11 Quản lý tài khoản và địa chỉ · UC01 Đăng ký nhà bán | đăng nhập 3 loại tài khoản, phân quyền, audit | xong, 140/140 test pass (2026-12-14) |
| M2 | UC02 Duyệt sản phẩm · UC04 Cập nhật giá và lô | OCR nhãn (Tesseract, chỉ cảnh báo), `is_purchasable` dùng chung cho M3/M5 | xong, 270 test pass + 2 skip (test Tesseract thật, máy chưa cài) (2026-12-15) |
| M3 | UC03 Tìm sản phẩm | chỉ tìm bằng chữ + mã vạch; bộ nạp demo qua API | xong, 266 test pass + 2 skip (Tesseract chưa cài) (2026-12-15) |
| M4 | UC12 Giỏ hàng và báo giá theo shop · UC05 Đặt hàng | đối tác giao hàng mô phỏng (phí cố định theo tỉnh), giữ hàng FEFO | xong, 303 test pass + 2 skip (Tesseract chưa cài) (2026-12-15) |
| M5a | UC06 Thanh toán online | cổng thanh toán mô phỏng (callback ký HMAC), job tự hủy đơn ONLINE chưa thanh toán sau 30 phút (APScheduler) | xong, 324 test pass + 2 skip (Tesseract chưa cài) (2026-12-15) |
| M5b | UC07 Xử lý giao hàng · UC08 Theo dõi đơn · UC13 Yêu cầu hủy đơn | vận đơn và mốc giao hàng mô phỏng, job tự chuyển COMPLETED 3 ngày sau khi DELIVERED | xong, 354 test pass + 2 skip (Tesseract chưa cài) (2026-12-15) |
| M6a | UC14 Đánh giá sản phẩm · UC09 Giải quyết khiếu nại | đánh giá công khai (tên che), khiếu nại có bằng chứng riêng tư, hàng đợi hỗ trợ, người phụ trách | xong, 398 test pass + 2 skip (Tesseract chưa cài) (2026-12-15) |
| M6b | UC15 Theo dõi hoàn tiền · đối soát NEEDS_CHECK · UC16 Xử lý sản phẩm/lô có vấn đề | hoàn tiền từ khiếu nại có hạn mức và chuyển tiền qua cổng mô phỏng, đối soát giao dịch cần kiểm tra, ẩn sản phẩm / khóa lô | xong, 453 test pass + 2 skip (Tesseract chưa cài) (2026-12-15) |
| M7 | UC17 Quản lý quyền và tiêu chí duyệt · UC18 Tạm ngừng/khôi phục quyền bán · UC10 Quản trị và báo cáo | job giấy tờ hết hạn | xong, 511 test pass + 2 skip (Tesseract chưa cài) (2026-12-15). Database cũ: chạy một lần `db/seed/03_m7_permissions.sql` (idempotent) |
| FR-018 | Tìm sản phẩm bằng ảnh (mức cơ bản, #13) | `POST /search/by-image`: mã vạch trong ảnh khớp chính xác, nếu không thì OCR chữ trên bao bì so với tên sản phẩm; cùng bộ lọc với tìm bằng chữ | xong, 522 test pass, 0 skip (Tesseract có `vie`; nhãn demo mang mã vạch EAN-13 quét được) (2026-12-15) |
| F1 | Giao diện duyệt hàng + nhãn "Đã bán", "Mới lên sàn", "Thuần chay" | `sold_count`, `is_new`, `is_vegan`, `sort=best_selling`; bộ nạp demo tạo đơn mẫu | xong, 550 test pass, 0 skip (2026-12-15) |
| FR-018 v2 | Tìm bằng ảnh: mã vạch → độ giống hình ảnh → OCR xếp lại (#13) | OpenCLIP ViT-B/32 (MIT) chạy numpy trên CPU, vector lưu ở `VERSION_IMAGE.image_vector`, `IMAGE_SEARCH_ENGINE=clip\|basic`, 3 ứng viên "Có phải sản phẩm này?"; bộ ảnh giả lập (synthetic, same-source) top-1 26,1% → 94,3%; đo không rò rỉ (`--holdout`) `clip` 17,1%, `basic` 36,3% | xong, 595 test pass, 0 skip (2026-12-23) |
| FR-018 tương tự | Tìm bằng ảnh kiểu Shopee: "Đúng sản phẩm này" (mã vạch / OCR) + tối đa 8 "Sản phẩm tương tự" (#13) | so với ảnh sản phẩm (không so nhãn) và mô tả loại sản phẩm bằng phần chữ của OpenCLIP (numpy), ngưỡng 0,63; 49 ảnh Pexels ngoài danh mục: hit@3 theo loại 64,7% → 100% (17/17), ảnh không liên quan 5/5 không ra gì; mặc định `IMAGE_SEARCH_ENGINE=clip` | xong, 616 test pass, 0 skip (2026-12-23) |
