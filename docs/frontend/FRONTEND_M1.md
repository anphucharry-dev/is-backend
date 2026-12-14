# Bàn giao M1 cho frontend

Tài liệu này dành cho bạn làm frontend React. Bạn **không cần đọc code Python**: mọi thứ cần để gọi API đều nằm ở đây và trong [`openapi.json`](openapi.json) cùng thư mục. Có thể mở file đó bằng Swagger Editor, Postman hoặc Insomnia, hoặc xem trực tiếp ở `http://localhost:8000/docs` khi backend đang chạy.

> Mọi endpoint, tên trường và mã lỗi trong tài liệu này được lấy từ code M1 và được test tự động đối chiếu với `openapi.json`. Nếu thấy chỗ nào lệch, hãy báo backend. Đừng tự đoán.

Mục lục
1. [Tổng quan](#1-tổng-quan)
2. [Chạy backend trên máy của bạn](#2-chạy-backend-trên-máy-của-bạn)
3. [Đăng nhập và token](#3-đăng-nhập-và-token)
4. [Màn hình ↔ use case ↔ API](#4-màn-hình--use-case--api) (4.4: xem file giấy tờ)
5. [Gửi hồ sơ kèm file (multipart/form-data)](#5-gửi-hồ-sơ-kèm-file-multipartform-data)
6. [Quy tắc kiểm tra dữ liệu trên form](#6-quy-tắc-kiểm-tra-dữ-liệu-trên-form)
7. [Các trạng thái và cách hiển thị](#7-các-trạng-thái-và-cách-hiển-thị)
8. [Định dạng chung: lỗi, ngày giờ, phân trang](#8-định-dạng-chung-lỗi-ngày-giờ-phân-trang)
9. [Kịch bản demo từ đầu đến cuối](#9-kịch-bản-demo-từ-đầu-đến-cuối)
10. [Dành cho người dùng Figma Make](#10-dành-cho-người-dùng-figma-make)
11. [Những điểm M1 chưa có, cần biết](#11-những-điểm-m1-chưa-có-cần-biết)

---

## 1. Tổng quan

Hệ thống là một **sàn thương mại điện tử thực phẩm chay**. Có ba loại người dùng:

| Loại tài khoản | Là ai | Ví dụ việc làm |
|---|---|---|
| `BUYER` | Người mua | Đăng ký, sửa hồ sơ, quản lý địa chỉ giao hàng |
| `SELLER` | Nhà bán (shop) | Đăng ký shop, nộp hồ sơ pháp lý và giấy tờ, theo dõi kết quả duyệt |
| `STAFF` | Nhân viên sàn (moderator, support, admin) | Moderator kiểm tra giấy tờ và duyệt hồ sơ nhà bán |

**M1 (đã xong) gồm:**
- **UC11 – Quản lý tài khoản và địa chỉ (người mua):** đăng ký, đăng nhập, xem/sửa hồ sơ, đổi mật khẩu, thêm/sửa/xóa địa chỉ và chọn địa chỉ mặc định.
- **UC01 – Đăng ký nhà bán và duyệt hồ sơ:** shop đăng ký kèm hồ sơ pháp lý, giấy tờ và danh mục muốn bán. Moderator kiểm tra từng giấy tờ, rồi **duyệt** (APPROVE), **yêu cầu bổ sung** (REQUEST_MORE) hoặc **từ chối** (REJECT). Nếu bị yêu cầu bổ sung, shop nộp **vòng hồ sơ mới**.
- Đăng nhập cho cả 3 loại tài khoản và phân quyền nhân viên.

**CHƯA có API (sẽ làm ở M2–M7):**

| Milestone | Nội dung |
|---|---|
| M2 | Duyệt sản phẩm (UC02), cập nhật giá và lô hàng (UC04) |
| M3 | Tìm kiếm sản phẩm bằng chữ và mã vạch (UC03) |
| M4 | Giỏ hàng, báo giá theo shop (UC12), đặt hàng (UC05) |
| M5 | Thanh toán online (UC06), giao hàng (UC07), theo dõi đơn (UC08), hủy đơn (UC13) |
| M6 | Đánh giá sản phẩm (UC14), khiếu nại (UC09), theo dõi hoàn tiền (UC15), xử lý sản phẩm/lô có vấn đề (UC16) |
| M7 | Quản lý quyền và tiêu chí (UC17), tạm ngừng/khôi phục quyền bán (UC18), quản trị và báo cáo (UC10) |

👉 Với các màn hình như trang chủ, danh sách sản phẩm, giỏ hàng, đơn hàng…: **làm giao diện trước với dữ liệu giả** (mock), để sẵn chỗ gọi API trong `api.js` (xem mục 10). Khi backend xong milestone tương ứng thì chỉ cần thay hàm mock bằng lời gọi thật.

---

## 2. Chạy backend trên máy của bạn

Hướng dẫn cho Windows. Các lệnh chạy trong **PowerShell**, tại thư mục gốc của dự án backend (thư mục có file `pyproject.toml`).

### 2.1. Cài phần mềm (một lần)
1. **Python 3.10 trở lên**: tải ở python.org. Khi cài, nhớ tích **"Add python.exe to PATH"**. Kiểm tra lại: `python --version`.
2. **MySQL 8** (MySQL Installer for Windows), chọn cài kèm **MySQL Workbench**. Ghi nhớ mật khẩu `root` bạn đặt lúc cài.

### 2.2. Tạo database (một lần)
Mở MySQL Workbench và kết nối bằng `root`. Mỗi file dưới đây chỉ chạy **một lần**, theo đúng thứ tự: File → Open SQL Script → chọn file → bấm nút tia sét **Execute all**.

1. `db/scripts/create-app-user.sql`: **trước khi chạy**, thay `DOI_MAT_KHAU_NAY` bằng một mật khẩu bạn tự chọn. Script tạo user `is_app` cho backend.
2. `docs/schema.sql`: tạo database `is_backend` và toàn bộ bảng.
3. `db/seed/01_roles_permissions.sql`: vai trò nhân viên và quyền.
4. `db/seed/02_reference_data.sql`: danh mục sản phẩm, loại giấy tờ, nguyên liệu cần tránh.

> ⚠️ Chạy seed hai lần sẽ bị lỗi trùng hoặc lệch ID. Nếu lỡ chạy nhầm: chạy lại `docs/schema.sql` (lệnh này xóa và tạo lại toàn bộ bảng, **mất hết dữ liệu**), rồi chạy lại hai file seed.

### 2.3. Tạo file `.env` (một lần)
Chép `.env.example` thành `.env` (cùng thư mục) rồi sửa:
```
DATABASE_URL=mysql+pymysql://is_app:<mật khẩu ở bước 2.2>@127.0.0.1:3306/is_backend?charset=utf8mb4
TEST_DATABASE_URL=mysql+pymysql://is_app:<mật khẩu ở bước 2.2>@127.0.0.1:3306/is_backend_test?charset=utf8mb4
JWT_SECRET=<một chuỗi ngẫu nhiên dài>
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```
- Tạo `JWT_SECRET` bằng lệnh: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `CORS_ORIGINS` là địa chỉ của frontend, ngăn cách bằng dấu phẩy và không có dấu `/` ở cuối. Vite mặc định chạy ở `5173`; nếu frontend chạy ở cổng khác thì thêm vào đây rồi **khởi động lại backend**.
- **Không** đưa file `.env` lên GitHub (đã có `.gitignore` chặn sẵn).

### 2.4. Cài thư viện Python (một lần)
```powershell
python -m venv .venv
```
```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
```

### 2.5. Chạy backend (mỗi lần làm việc)
```powershell
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```
Khi thấy dòng `Uvicorn running on http://127.0.0.1:8000` là backend đã chạy. Giữ cửa sổ này mở; bấm `Ctrl+C` để tắt.

### 2.6. Tạo tài khoản moderator (một lần)
Tài khoản nhân viên không tự đăng ký được, phải tạo bằng lệnh. Mở **một cửa sổ PowerShell khác**:
```powershell
.venv\Scripts\python -m app.cli create-staff --email mod1@chaydemo.vn --name "Kiểm duyệt viên 1" --role Moderator
```
Lệnh sẽ hỏi mật khẩu hai lần (ít nhất 8 ký tự; khi gõ sẽ không hiện ký tự). Vai trò có thể là `Moderator`, `Support` hoặc `Administrator`. Muốn gán nhiều vai trò thì lặp lại `--role`. **Chỉ `Moderator` mới duyệt được hồ sơ nhà bán** trong M1.

### 2.7. Mở tài liệu API
Mở `http://localhost:8000/docs` (Swagger). Ở đây bạn có thể thử gọi từng API: bấm **Authorize** và dán token (chỉ dán token, Swagger tự thêm chữ `Bearer`). Kiểm tra nhanh backend còn sống: `http://localhost:8000/health` trả `{"status":"ok"}`.

### 2.8. Lỗi hay gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
|---|---|---|
| Đăng ký nhà bán trả `422` với `error.code` = `UNKNOWN_CATEGORY` hoặc `UNKNOWN_DOCUMENT_TYPE`; hoặc `GET /categories` trả mảng rỗng `[]` | Chưa chạy seed `02_reference_data.sql`, hoặc frontend gửi ID tự đặt ra | Chạy seed (mục 2.2). Luôn lấy ID từ `GET /categories` và `GET /document-types` (mục 6.3), không viết cứng |
| Trình duyệt báo *"blocked by CORS policy"*; tab Network thấy request bị chặn | Địa chỉ frontend không nằm trong `CORS_ORIGINS` | Thêm đúng địa chỉ (ví dụ `http://localhost:5174`) vào `.env` rồi khởi động lại backend. Gõ `localhost` và `127.0.0.1` là **hai địa chỉ khác nhau** |
| Đang dùng bình thường thì bị `401` với `INVALID_TOKEN` | Token hết hạn (120 phút) hoặc sai | Xóa token, chuyển về trang đăng nhập (mục 3.4) |
| `401` với `NOT_AUTHENTICATED` | Quên gửi header `Authorization`, hoặc thiếu chữ `Bearer ` | Xem mục 3.2 |
| `403` với `WRONG_ACCOUNT_KIND` | Dùng token của loại tài khoản này để gọi API của loại khác (ví dụ token BUYER gọi `/sellers/me`) | Mỗi khu vực (người mua / nhà bán / nhân viên) dùng token của chính loại đó |
| `403` với `PERMISSION_DENIED` khi moderator duyệt | Tài khoản staff không có vai trò `Moderator` | Tạo lại bằng lệnh ở mục 2.6 với `--role Moderator` |
| Backend không chạy, báo `Access denied for user 'is_app'` | Mật khẩu trong `.env` khác với mật khẩu đã đặt ở bước 2.2 | Sửa `.env` cho khớp |
| `Unknown database 'is_backend'` | Chưa chạy `docs/schema.sql` | Chạy bước 2.2 |

---

## 3. Đăng nhập và token

### 3.1. Đăng nhập
Mỗi loại tài khoản có một endpoint riêng, cùng dạng dữ liệu gửi:

| Loại | Endpoint |
|---|---|
| Người mua | `POST /auth/buyer/login` |
| Nhà bán | `POST /auth/seller/login` |
| Nhân viên | `POST /auth/staff/login` |

Gửi (JSON):
```json
{ "email": "an@example.com", "password": "Matkhau-123" }
```
Nhận (`200`):
```json
{ "access_token": "eyJhbGciOi...", "token_type": "bearer", "kind": "BUYER" }
```
`kind` là `BUYER`, `SELLER` hoặc `STAFF`. Email không phân biệt chữ hoa/thường.

Lỗi có thể gặp:
- `401 INVALID_CREDENTIALS`: hiển thị *"Email hoặc mật khẩu không đúng."* Backend cố ý không cho biết email có tồn tại hay không.
- `403 ACCOUNT_LOCKED` (chỉ người mua): *"Tài khoản đã bị khóa."*
- `403 ACCOUNT_INACTIVE` (chỉ nhân viên): *"Tài khoản nhân viên đã ngừng hoạt động."*
- `422 VALIDATION_ERROR`: email sai định dạng hoặc thiếu mật khẩu.

> Đăng ký (`POST /buyers`, `POST /sellers/register`) **không** trả token. Sau khi đăng ký thành công, gọi tiếp API đăng nhập (hoặc chuyển người dùng sang trang đăng nhập).

### 3.2. Gửi token
Mọi API cần đăng nhập đều cần header:
```
Authorization: Bearer <access_token>
```
Lưu token ở `localStorage` (cách đơn giản nhất cho đồ án) cùng với `kind` để biết đang đăng nhập loại tài khoản nào.

### 3.3. Thời hạn
Token sống **120 phút** kể từ lúc đăng nhập. M1 **không có** refresh token và **không có** API đăng xuất: đăng xuất = xóa token ở phía frontend.

### 3.4. Xử lý khi gặp 401 / 403
- `401` (bất kỳ `code` nào trong `NOT_AUTHENTICATED`, `INVALID_TOKEN`): xóa token, chuyển về trang đăng nhập đúng loại tài khoản, hiện *"Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại."*
- `403 ACCOUNT_LOCKED` / `ACCOUNT_INACTIVE` khi đang dùng: tài khoản vừa bị khóa. Xóa token và hiện `error.message`.
- `403 WRONG_ACCOUNT_KIND`: lỗi do frontend điều hướng sai, không phải lỗi người dùng.
- `403 PERMISSION_DENIED`: nhân viên không có quyền. Gọi `GET /staff/me` để biết danh sách quyền và ẩn những nút không dùng được.

---

## 4. Màn hình ↔ use case ↔ API

Quy ước: **"Gửi"** là body JSON (trừ khi ghi multipart), **"Nhận"** là body của response thành công. Mọi lỗi đều có dạng `{"error": {"code", "message", "details"}}` (mục 8.1). Cột "Hiển thị" là câu gợi ý cho người dùng; thường chỉ cần hiện `error.message` vì backend đã viết sẵn bằng tiếng Việt.

Các lỗi đăng nhập chung không nhắc lại ở từng màn hình:
- Màn hình của người mua: `401 NOT_AUTHENTICATED`, `401 INVALID_TOKEN`, `403 WRONG_ACCOUNT_KIND`, `403 ACCOUNT_LOCKED`
- Màn hình của nhà bán: `401 NOT_AUTHENTICATED`, `401 INVALID_TOKEN`, `403 WRONG_ACCOUNT_KIND`
- Màn hình của nhân viên: `401 NOT_AUTHENTICATED`, `401 INVALID_TOKEN`, `403 WRONG_ACCOUNT_KIND`, `403 ACCOUNT_INACTIVE`

Cách xử lý xem mục 3.4. `422 VALIDATION_ERROR` có thể xảy ra ở mọi màn hình có form (mục 8.1).

### 4.1. Người mua (UC11)

#### Màn hình: Đăng ký người mua
- **Ai dùng:** khách chưa có tài khoản. **Use case:** UC11.
- **API:** `POST /buyers` (không cần token)
- **Gửi:**
  ```json
  { "full_name": "Nguyễn An", "email": "an@example.com", "phone": "0901234567", "password": "Matkhau-123" }
  ```
  `phone` có thể bỏ trống (`null` hoặc không gửi).
- **Nhận (`201`):** `{ "buyer_id": 1, "full_name": "Nguyễn An", "email": "an@example.com", "phone": "0901234567", "account_status": "ACTIVE" }`
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `409 EMAIL_TAKEN` | "Email này đã có tài khoản. Bạn muốn đăng nhập?" |
  | `422 VALIDATION_ERROR` | Báo lỗi dưới từng ô theo `details[].field` |

#### Màn hình: Đăng nhập người mua
- **API:** `POST /auth/buyer/login`. Xem mục 3.1.

#### Màn hình: Hồ sơ của tôi (người mua)
- **Ai dùng:** người mua đã đăng nhập. **Use case:** UC11.
- **Xem:** `GET /buyers/me` → nhận như response đăng ký ở trên.
- **Sửa:** `PATCH /buyers/me`. **Gửi:** chỉ những trường muốn đổi, ví dụ `{ "full_name": "Nguyễn Văn An" }` hoặc `{ "phone": "0912345678" }`. Gửi `"phone": null` để xóa số điện thoại. Email không đổi được. **Nhận:** hồ sơ mới.
- **Đổi mật khẩu:** `POST /buyers/me/password`. **Gửi:** `{ "current_password": "...", "new_password": "..." }`. **Nhận:** `204` (không có body).
- **Lỗi:**

  | Mã | Khi nào | Hiển thị |
  |---|---|---|
  | `403 WRONG_PASSWORD` | Đổi mật khẩu, nhập sai mật khẩu hiện tại | "Mật khẩu hiện tại không đúng." (Đây **không** phải lỗi phiên đăng nhập, đừng đăng xuất người dùng) |
  | `422 VALIDATION_ERROR` | Số điện thoại sai, mật khẩu mới ngắn | Báo dưới ô tương ứng |

#### Màn hình: Sổ địa chỉ
- **Ai dùng:** người mua. **Use case:** UC11.
- **Danh sách:** `GET /buyers/me/addresses` → mảng `[{ "address_id", "recipient_name", "phone", "street", "ward", "province", "is_default" }]`, xếp theo thứ tự tạo.
- **Thêm:** `POST /buyers/me/addresses`. **Gửi:**
  ```json
  { "recipient_name": "Nguyễn An", "phone": "0901234567", "street": "12 Lê Lợi", "ward": "Phường Bến Nghé", "province": "TP. Hồ Chí Minh", "is_default": false }
  ```
  **Nhận (`201`):** địa chỉ vừa tạo. Địa chỉ **đầu tiên** luôn thành mặc định. Nếu gửi `is_default: true`, địa chỉ mặc định cũ tự bỏ mặc định.
- **Sửa:** `PATCH /buyers/me/addresses/{address_id}`. **Gửi:** chỉ trường muốn đổi. Muốn đổi địa chỉ mặc định thì gửi `{ "is_default": true }` cho **địa chỉ mới**; gửi `false` cho địa chỉ đang mặc định sẽ không có tác dụng.
- **Xóa:** `DELETE /buyers/me/addresses/{address_id}` → `204`. Nếu xóa địa chỉ mặc định, địa chỉ cũ nhất còn lại tự thành mặc định. Sau khi xóa nên gọi lại danh sách.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `404 ADDRESS_NOT_FOUND` | "Không tìm thấy địa chỉ." (có thể địa chỉ đã bị xóa ở tab khác; tải lại danh sách) |
  | `409 ADDRESS_IN_USE` | "Địa chỉ đã được dùng để báo phí giao hàng nên không xóa được." (chỉ xảy ra từ M4) |
  | `422 VALIDATION_ERROR` | Báo dưới ô tương ứng |

### 4.2. Nhà bán (UC01)

#### Màn hình: Đăng ký nhà bán
- **Ai dùng:** chủ shop chưa có tài khoản. **Use case:** UC01.
- **Trước khi hiện form**, gọi 2 API công khai (không cần token) để dựng các ô chọn:
  - `GET /categories`: danh sách danh mục, dùng cho ô chọn nhiều `category_ids`.
  - `GET /document-types?applies_to=SELLER`: các loại giấy của nhà bán. Khi người dùng chọn `business_type`, hiện các giấy có `required_for` chứa loại đó là **bắt buộc**, còn lại là tùy chọn. Giấy có `has_expiry: true` thì ô "Ngày hết hạn" là bắt buộc.

  Cách dùng chi tiết và ví dụ response ở mục 6.3.
- **API:** `POST /sellers/register`, **multipart/form-data** (không cần token). Cách gửi xem mục 5.
- **Gửi:** trường `data` (chuỗi JSON gồm `account`, `application`, `documents`) và các file trong trường `files`.
- **Nhận (`201`):**
  ```json
  { "seller_id": 1, "application_id": 1, "round_no": 1, "selling_status": "PENDING",
    "missing_document_types": [ { "doc_type_id": 1, "type_name": "Giấy chứng nhận đăng ký hộ kinh doanh" } ] }
  ```
  `missing_document_types` liệt kê các giấy **bắt buộc** mà shop chưa nộp. Hồ sơ **vẫn được nộp** dù còn thiếu, nhưng sẽ không được duyệt cho tới khi đủ giấy. Hãy hiển thị danh sách này thật rõ ở trang kết quả.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `409 EMAIL_TAKEN` | "Email đã được dùng cho một nhà bán khác." |
  | `409 SHOP_NAME_TAKEN` | "Tên shop đã có người dùng." (báo dưới ô tên shop) |
  | `409 ACCOUNT_TAKEN` | "Email hoặc tên shop vừa được đăng ký." (hai người bấm cùng lúc) |
  | `422 UNKNOWN_CATEGORY` | "Danh mục không tồn tại." (`details.category_ids` là các ID sai) |
  | `422 UNKNOWN_DOCUMENT_TYPE` | "Loại giấy tờ không tồn tại." |
  | `422 WRONG_DOCUMENT_KIND` | "Giấy tờ này là giấy tờ sản phẩm, không nộp trong hồ sơ nhà bán." |
  | `422 EXPIRY_REQUIRED` | "Loại giấy này cần ngày hết hạn." |
  | `422 EXPIRY_BEFORE_ISSUE` | "Ngày hết hạn trước ngày cấp." |
  | `422 BAD_FILE_INDEX` | "Không có tệp tương ứng với giấy tờ." (lỗi lập trình: `file_index` trỏ ra ngoài danh sách file) |
  | `422 BAD_FILE_TYPE` | "Chỉ nhận tệp PDF, JPG, PNG hoặc WEBP." (`details.filename`) |
  | `422 BAD_FILE_SIZE` | "Tệp rỗng hoặc quá lớn." (tối đa 10 MB mỗi tệp, `details.max_bytes`) |
  | `422 VALIDATION_ERROR` | Báo dưới từng ô; `details[].field` có dạng `account.email`, `application.tax_code`, `documents.0.issue_date` |

  Với 5 lỗi giấy tờ (`UNKNOWN_DOCUMENT_TYPE` … `BAD_FILE_INDEX`), `details.document_index` cho biết giấy tờ thứ mấy (đếm từ 0) bị lỗi.

#### Màn hình: Đăng nhập nhà bán
- **API:** `POST /auth/seller/login`. Xem mục 3.1. Nhà bán đăng nhập được ở **mọi** trạng thái (kể cả `PENDING`, `REJECTED`) để xem kết quả hồ sơ.

#### Màn hình: Hồ sơ của tôi (nhà bán)
- **Ai dùng:** nhà bán đã đăng nhập. **Use case:** UC01.
- Màn hình này ghép từ 3 API:
  1. `GET /sellers/me`: thông tin shop và trạng thái bán hàng.
     ```json
     { "seller_id": 1, "shop_name": "Chay An Nhiên", "email": "annhien@chaydemo.vn", "phone": "0901234567",
       "pickup_address": "12 Lê Lợi, Bến Nghé, TP.HCM",
       "legal_name": null, "tax_code": null, "business_type": null, "representative_name": null,
       "selling_status": "PENDING", "registered_at": "2026-12-14T21:42:05+07:00",
       "granted_categories": [],
       "missing_document_types": [ { "doc_type_id": 1, "type_name": "Giấy chứng nhận đăng ký hộ kinh doanh" } ] }
     ```
     - `legal_name`, `tax_code`, `business_type`, `representative_name` là `null` cho tới khi có một vòng hồ sơ được **duyệt**.
     - `granted_categories` là các danh mục shop **được phép bán**.
     - `missing_document_types` là các **giấy bắt buộc còn thiếu**, tính theo `business_type` của **vòng hồ sơ mới nhất**. Một loại giấy được coi là đã có nếu shop có ít nhất một giấy loại đó đang `VALID` hoặc `UNCHECKED` và chưa hết hạn. Đây là cùng quy tắc với lúc nộp hồ sơ. Mảng rỗng nghĩa là đủ giấy. Khi mảng khác rỗng, hiện cảnh báo kèm nút "Nộp bổ sung".
  2. `GET /sellers/me/applications`: các vòng hồ sơ, **vòng mới nhất đứng đầu**. Mỗi vòng có `application_id`, `round_no`, `status`, `submitted_at`, thông tin pháp lý đã khai, `scopes` (danh mục xin bán và kết quả) và `decisions` (các quyết định của moderator, có `decision_type`, `reason`, `decided_at`, `valid_until`). Hãy hiện **lý do** (`reason`) của quyết định gần nhất, nhất là khi `status` = `NEED_MORE` hoặc `REJECTED`.
  3. `GET /sellers/me/documents`: các giấy tờ đã nộp ở mọi vòng, mỗi giấy có `document_id`, `type_name`, `issue_date`, `expiry_date`, `check_status`, `checked_at`, `verify_source`.
- **Xem lại file đã nộp:** nút "Xem" ở mỗi giấy gọi `GET /documents/{document_id}/file` với token của shop. Cách mở file xem mục 4.4.
- **Lỗi:** các lỗi đăng nhập chung. Khi xem file: `404 DOCUMENT_NOT_FOUND`, `404 FILE_NOT_FOUND` (mục 4.4).

#### Màn hình: Nộp vòng hồ sơ mới (khi bị NEED_MORE hoặc REJECTED)
- **Ai dùng:** nhà bán. **Use case:** UC01 (luồng nộp bổ sung).
- **API:** `POST /sellers/me/applications`, **multipart/form-data**, có token.
- **Gửi:** trường `data` là JSON `{ "application": {...}, "documents": [...] }` và các file trong `files`.
  - `application`: gửi **đầy đủ** lại toàn bộ thông tin pháp lý (giống lúc đăng ký), có thể sửa. Nên điền sẵn form bằng dữ liệu vòng mới nhất từ `GET /sellers/me/applications`.
  - `documents`: **chỉ gửi giấy mới hoặc giấy bổ sung**. Giấy đã nộp ở vòng trước vẫn được dùng tiếp nếu chưa bị đánh dấu `INVALID` và chưa hết hạn.
- **Nhận (`201`):** giống đăng ký (`round_no` tăng lên 1).
- Ghi chú:
  - Nếu vòng trước còn đang `PENDING`, vòng đó tự chuyển thành `SUPERSEDED` (bị thay thế).
  - Shop đang `ACTIVE` nộp vòng mới vẫn bán bình thường theo dữ liệu cũ cho tới khi vòng mới được duyệt.
- **Lỗi:** như màn hình đăng ký nhà bán, trừ 3 lỗi `409` (không có ở đây).

### 4.3. Nhân viên / moderator (UC01)

#### Màn hình: Đăng nhập nhân viên
- **API:** `POST /auth/staff/login` (mục 3.1). Sau khi đăng nhập, gọi `GET /staff/me` để lấy tên, vai trò và quyền:
  ```json
  { "staff_id": 1, "full_name": "Kiểm duyệt viên 1", "email": "mod1@chaydemo.vn",
    "roles": ["Moderator"], "permissions": ["DOCUMENT_CHECK", "PRODUCT_REVIEW", "SELLER_RESTORE", "SELLER_REVIEW", "WORKQUEUE_VIEW"] }
  ```
  Dùng `permissions` để ẩn/hiện menu: cần `SELLER_REVIEW` để xem hàng chờ và ra quyết định, cần `DOCUMENT_CHECK` để kiểm tra giấy tờ.

#### Màn hình: Hàng chờ hồ sơ nhà bán
- **Ai dùng:** moderator. **Use case:** UC01.
- **API:** `GET /staff/seller-applications?status=PENDING`. Tham số `status` không bắt buộc, mặc định là `PENDING`. Có thể truyền `NEED_MORE`, `APPROVED`, `REJECTED`, `SUPERSEDED` để làm các tab lọc.
- **Nhận:** mảng, hồ sơ **nộp sớm nhất đứng đầu**:
  ```json
  [ { "application_id": 3, "seller_id": 1, "shop_name": "Chay An Nhiên", "round_no": 2,
      "business_type": "HOUSEHOLD", "status": "PENDING", "submitted_at": "2026-12-14T21:42:05+07:00" } ]
  ```
- **Lỗi:** `403 PERMISSION_DENIED` (thiếu quyền `SELLER_REVIEW`): hiện "Bạn không có quyền thực hiện thao tác này."

#### Màn hình: Chi tiết hồ sơ
- **API:** `GET /staff/seller-applications/{application_id}`
- **Nhận:** mọi trường của một vòng hồ sơ (như `GET /sellers/me/applications`), cộng thêm:
  - `seller`: `{ seller_id, shop_name, email, phone, selling_status }`
  - `representative_id_no`: số CCCD của người đại diện
  - `documents`: **mọi** giấy tờ của shop (kể cả giấy nộp ở vòng trước), dạng giống `GET /sellers/me/documents`
  - `missing_document_types`: các loại giấy bắt buộc chưa có giấy **đã kiểm tra hợp lệ** và còn hạn. Danh sách này rỗng thì mới duyệt được. Nên làm nút "Duyệt" mờ đi khi danh sách chưa rỗng.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 PERMISSION_DENIED` | "Bạn không có quyền thực hiện thao tác này." |
  | `404 APPLICATION_NOT_FOUND` | "Không tìm thấy hồ sơ." |

#### Màn hình (hoặc hộp thoại): Kiểm tra giấy tờ
- **Xem file giấy tờ:** trước khi đánh giá, moderator mở file bằng `GET /documents/{document_id}/file` (cần quyền `DOCUMENT_CHECK`). Mỗi lần nhân viên tải file đều được ghi nhật ký (audit). Cách hiển thị PDF/ảnh xem mục 4.4.
- **API ghi kết quả:** `POST /staff/documents/{document_id}/check`
- **Gửi:**
  ```json
  { "result": "VALID", "verify_source": "dangkykinhdoanh.gov.vn" }
  ```
  `result` là `VALID` (hợp lệ) hoặc `INVALID` (không hợp lệ). Khi chọn `VALID` **bắt buộc** ghi `verify_source`, tức nguồn tra cứu công khai đã dùng để đối chiếu. Mỗi giấy chỉ kiểm tra **một lần**.
- **Nhận:** giấy tờ sau khi kiểm tra (`check_status`, `checked_at`, `verify_source` đã điền).
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 PERMISSION_DENIED` | Thiếu quyền `DOCUMENT_CHECK` |
  | `404 DOCUMENT_NOT_FOUND` | "Không tìm thấy giấy tờ." |
  | `404 FILE_NOT_FOUND` | Khi mở file: "Không tìm thấy tệp của giấy tờ này." (báo backend) |
  | `409 DOCUMENT_ALREADY_CHECKED` | "Giấy tờ này đã được kiểm tra." (tải lại chi tiết hồ sơ) |
  | `409 DOCUMENT_EXPIRED` | "Giấy tờ đã hết hạn, không thể xác nhận hợp lệ." |
  | `422 VALIDATION_ERROR` | Chọn `VALID` mà chưa nhập nguồn tra cứu |

#### Màn hình (hoặc hộp thoại): Ra quyết định
- **API:** `POST /staff/seller-applications/{application_id}/decision`
- **Gửi**, tùy loại quyết định:
  - **Duyệt:** phải quyết định **từng** danh mục shop xin (lấy từ `scopes` của chi tiết hồ sơ), và cấp ít nhất một danh mục:
    ```json
    { "decision": "APPROVE", "reason": "Hồ sơ đầy đủ.",
      "scopes": [ { "category_id": 1, "status": "GRANTED" }, { "category_id": 6, "status": "REFUSED" } ] }
    ```
  - **Yêu cầu bổ sung:** `{ "decision": "REQUEST_MORE", "reason": "Thiếu giấy chứng nhận đăng ký hộ kinh doanh." }`
  - **Từ chối:** `{ "decision": "REJECT", "reason": "Thông tin pháp lý không khớp." }`

  `reason` luôn bắt buộc (1–500 ký tự) vì shop sẽ đọc lý do này. Chỉ quyết định `APPROVE` mới được gửi `scopes`.
- **Nhận:** vòng hồ sơ sau quyết định (`status` mới, `scopes`, `decisions`).
- **Lỗi:**

  | Mã | Khi nào | Hiển thị |
  |---|---|---|
  | `403 PERMISSION_DENIED` | Thiếu quyền `SELLER_REVIEW` | "Bạn không có quyền thực hiện thao tác này." |
  | `404 APPLICATION_NOT_FOUND` | Sai ID | "Không tìm thấy hồ sơ." |
  | `409 APPLICATION_NOT_PENDING` | Hồ sơ đã được người khác quyết định, hoặc shop đã nộp vòng mới | "Hồ sơ này không còn chờ xét; hãy mở vòng hồ sơ hiện tại." (tải lại hàng chờ) |
  | `409 MISSING_MANDATORY_DOCUMENTS` | Duyệt khi còn thiếu giấy hợp lệ | "Nhà bán chưa có đủ giấy tờ bắt buộc hợp lệ, còn hạn." (`details` là danh sách `{doc_type_id, type_name}` còn thiếu) |
  | `409 TAX_CODE_TAKEN` | Mã số thuế đã thuộc shop khác | "Mã số thuế đã thuộc về một nhà bán khác." |
  | `422 SCOPE_DECISION_REQUIRED` | Duyệt nhưng không quyết định đủ, hoặc thừa, danh mục | "Cần quyết định cấp hoặc từ chối cho đúng từng danh mục nhà bán xin." |
  | `422 NO_CATEGORY_GRANTED` | Duyệt mà từ chối hết danh mục | "Duyệt hồ sơ cần cấp ít nhất một danh mục." (gợi ý: chọn REJECT hoặc REQUEST_MORE) |
  | `422 SCOPES_ONLY_ON_APPROVE` | Gửi `scopes` khi không duyệt | Lỗi lập trình: chỉ gửi `scopes` khi `decision` = `APPROVE` |
  | `422 VALIDATION_ERROR` | Thiếu `reason`, `decision` sai giá trị | Báo dưới ô |

### 4.4. Xem file giấy tờ (nhà bán và moderator)

#### Màn hình (thành phần dùng chung): Xem file giấy tờ
- **Ai dùng:**
  - nhà bán, xem giấy **của chính mình** (màn hình "Hồ sơ của tôi");
  - nhân viên có quyền `DOCUMENT_CHECK`, xem giấy của mọi shop (màn hình "Kiểm tra giấy tờ").

  **Use case:** UC01.
- **API:** `GET /documents/{document_id}/file`, có token. `document_id` lấy từ `GET /sellers/me/documents` hoặc từ `documents` trong chi tiết hồ sơ.
- **Nhận (`200`):** nội dung file, **không phải JSON**. Header `Content-Type` cho biết loại file: `application/pdf`, `image/jpeg`, `image/png` hoặc `image/webp`.
- Trường `file_url` trong dữ liệu giấy tờ chỉ là đường dẫn lưu trữ nội bộ, **không mở trực tiếp được**. Luôn dùng API này.
- Vì API cần header `Authorization`, **không** dùng `<a href>` hay `<img src>` trỏ thẳng vào URL. Thay vào đó, tải về dạng blob rồi tạo URL tạm:
  ```js
  const blob = await downloadDocumentFile(documentId);   // hàm trong api.js (mục 10)
  const url = URL.createObjectURL(blob);
  if (blob.type === "application/pdf") window.open(url, "_blank"); // hoặc <iframe src={url}>
  else setImageSrc(url);                                            // <img src={url}>
  // khi đóng xem trước: URL.revokeObjectURL(url)
  ```
- **Lỗi** (body lỗi vẫn là JSON như mục 8.1):

  | Mã | Khi nào | Hiển thị |
  |---|---|---|
  | `401 NOT_AUTHENTICATED`, `401 INVALID_TOKEN` | Chưa đăng nhập / hết phiên | Xử lý như mục 3.4 |
  | `403 WRONG_ACCOUNT_KIND` | Token người mua | Không hiện nút xem file cho người mua |
  | `403 ACCOUNT_INACTIVE` | Nhân viên bị ngừng hoạt động | Như mục 3.4 |
  | `403 PERMISSION_DENIED` | Nhân viên không có quyền `DOCUMENT_CHECK` | "Bạn không có quyền thực hiện thao tác này." |
  | `404 DOCUMENT_NOT_FOUND` | Sai ID, hoặc nhà bán xem giấy của shop khác | "Không tìm thấy giấy tờ." |
  | `404 FILE_NOT_FOUND` | Giấy có trong hệ thống nhưng file bị mất trên máy chủ | "Không tìm thấy tệp của giấy tờ này." (báo backend) |

---

## 5. Gửi hồ sơ kèm file (multipart/form-data)

`POST /sellers/register` và `POST /sellers/me/applications` nhận **multipart/form-data** gồm hai trường:

| Trường | Kiểu | Nội dung |
|---|---|---|
| `data` | chuỗi (text) | Một chuỗi **JSON**, tạo bằng `JSON.stringify(...)` |
| `files` | file, lặp lại nhiều lần | Các file giấy tờ (PDF, JPG, PNG, WEBP; mỗi file tối đa 10 MB). Có thể không gửi file nào |

Mỗi phần tử trong `documents` có `file_index`: **vị trí của file trong danh sách `files`, đếm từ 0**. Giấy tờ đầu tiên thường có `file_index: 0`, giấy thứ hai `file_index: 1`…

Ví dụ đầy đủ cho đăng ký nhà bán **doanh nghiệp** (cần 2 giấy: đăng ký doanh nghiệp và giấy ATTP có hạn dùng). Các ID trong ví dụ là ID của dữ liệu seed; trong code thật hãy lấy từ `GET /categories` và `GET /document-types` (mục 6.3):

```js
// input: <input type="file" id="giayDkdn" accept=".pdf,.jpg,.jpeg,.png,.webp">
//        <input type="file" id="giayAttp"  accept=".pdf,.jpg,.jpeg,.png,.webp">
const API_URL = import.meta.env.VITE_API_URL; // ví dụ http://localhost:8000

async function dangKyNhaBan() {
  const fileDkdn = document.getElementById("giayDkdn").files[0];
  const fileAttp = document.getElementById("giayAttp").files[0];

  const data = {
    account: {
      shop_name: "Chay Xanh",
      email: "chayxanh@chaydemo.vn",
      password: "Matkhau-123",
      phone: "0901234567",
      pickup_address: "45 Nguyễn Huệ, Bến Nghé, TP.HCM",
    },
    application: {
      legal_name: "Công ty TNHH Chay Xanh",
      tax_code: "0312345678",
      business_type: "ENTERPRISE",
      business_address: "45 Nguyễn Huệ, Bến Nghé, TP.HCM",
      representative_name: "Lê Minh Châu",
      representative_id_no: "079090001234",
      attp_exempt_basis: null,
      category_ids: [1, 2],          // Gia vị và nước chấm, Thực phẩm ăn liền
    },
    documents: [
      { doc_type_id: 2, document_no: "0312345678", issuer: "Sở KH&ĐT TP.HCM",
        issue_date: "2023-05-10", expiry_date: null, review_due_date: null, file_index: 0 },
      { doc_type_id: 3, document_no: "123/2024/ATTP", issuer: "Ban Quản lý ATTP TP.HCM",
        issue_date: "2024-01-15", expiry_date: "2027-01-15", review_due_date: null, file_index: 1 },
    ],
  };

  const form = new FormData();
  form.append("data", JSON.stringify(data));
  form.append("files", fileDkdn); // file_index 0
  form.append("files", fileAttp); // file_index 1

  // KHÔNG tự đặt header Content-Type: trình duyệt tự thêm kèm "boundary".
  const res = await fetch(`${API_URL}/sellers/register`, { method: "POST", body: form });
  const body = await res.json();
  if (!res.ok) {
    // body.error.code, body.error.message, body.error.details
    throw body.error;
  }
  return body; // { seller_id, application_id, round_no, selling_status, missing_document_types }
}
```

Với `POST /sellers/me/applications`, cách gửi giống hệt, chỉ khác hai điểm:
- `data` chỉ gồm `{ application, documents }`, không có `account`.
- Thêm header `Authorization: Bearer <token>` (trong `fetch` thêm `headers: { Authorization: "Bearer " + token }`, vẫn **không** đặt `Content-Type`).

---

## 6. Quy tắc kiểm tra dữ liệu trên form

Backend kiểm tra lại mọi thứ, nhưng frontend nên kiểm tra trước để báo lỗi sớm. Khoảng trắng ở đầu và cuối các ô chữ được backend tự cắt bỏ; ô chỉ có khoảng trắng bị coi là để trống.

### 6.1. Tài khoản
| Trường | Quy tắc |
|---|---|
| `email` | Email hợp lệ, tối đa 100 ký tự. Không phân biệt hoa/thường |
| `password`, `new_password` | 8–72 ký tự |
| `phone` | Bắt đầu bằng `0` hoặc `+84`, theo sau là 9–10 chữ số, **không có dấu cách**. Regex: `^(0\|\+84)\d{9,10}$`. Ví dụ hợp lệ: `0901234567`, `+84901234567` |
| `full_name` (người mua) | 1–100 ký tự |
| `shop_name` | 1–100 ký tự, không trùng shop khác |
| `pickup_address` | 1–255 ký tự |

### 6.2. Hồ sơ pháp lý (`application`)
| Trường | Quy tắc |
|---|---|
| `legal_name` | 1–150 ký tự (tên hộ kinh doanh hoặc doanh nghiệp) |
| `tax_code` | **10 chữ số**, hoặc 10 chữ số + `-` + 3 chữ số (mã chi nhánh). Regex: `^\d{10}(-\d{3})?$`. Ví dụ: `0312345678`, `0312345678-001` |
| `business_type` | `HOUSEHOLD` (hộ kinh doanh) hoặc `ENTERPRISE` (doanh nghiệp) |
| `business_address` | 1–255 ký tự |
| `representative_name` | 1–100 ký tự |
| `representative_id_no` | CCCD/CMND: **9 hoặc 12 chữ số**. Regex: `^\d{9}(\d{3})?$` |
| `attp_exempt_basis` | Không bắt buộc, tối đa 255 ký tự: căn cứ được miễn giấy chứng nhận ATTP (nếu có) |
| `category_ids` | Ít nhất 1 danh mục, ID lấy từ `GET /categories` (mục 6.3). Trùng ID thì tự bỏ |

### 6.3. Danh mục và loại giấy tờ: lấy từ API
**Không viết cứng ID.** Lấy danh sách từ hai API công khai (không cần token); nên gọi một lần khi mở form và lưu lại trong state.

`GET /categories` → danh mục, xếp theo `category_id`:
```json
[ { "category_id": 1, "category_name": "Gia vị và nước chấm" },
  { "category_id": 6, "category_name": "Bánh và đồ ăn vặt" } ]
```

`GET /document-types?applies_to=SELLER` → các loại giấy của nhà bán (bỏ tham số thì trả cả giấy tờ sản phẩm; `applies_to` chỉ nhận `SELLER` hoặc `PRODUCT`):
```json
[ { "doc_type_id": 1, "type_name": "Giấy chứng nhận đăng ký hộ kinh doanh", "applies_to": "SELLER",
    "has_expiry": false, "required_for": ["HOUSEHOLD"] },
  { "doc_type_id": 2, "type_name": "Giấy chứng nhận đăng ký doanh nghiệp", "applies_to": "SELLER",
    "has_expiry": false, "required_for": ["ENTERPRISE"] },
  { "doc_type_id": 3, "type_name": "Giấy chứng nhận cơ sở đủ điều kiện ATTP", "applies_to": "SELLER",
    "has_expiry": true, "required_for": ["ENTERPRISE"] } ]
```
- `required_for`: các `business_type` **bắt buộc** phải có giấy này. Mảng rỗng nghĩa là giấy tùy chọn.
- `has_expiry`: `true` thì khi nộp phải có `expiry_date`.
- Giấy có `applies_to` = `PRODUCT` là giấy tờ sản phẩm (dùng từ M2). Gửi chúng trong hồ sơ nhà bán sẽ bị lỗi `WRONG_DOCUMENT_KIND`; dùng `?applies_to=SELLER` để không hiện chúng.
- Các ví dụ trên là dữ liệu seed của dự án. Quản trị viên có thể đổi trong DB, nên frontend luôn đọc từ API.
- Lỗi: `422 VALIDATION_ERROR` khi `applies_to` khác `SELLER` / `PRODUCT`.

### 6.4. Giấy tờ (`documents[]`)
| Trường | Quy tắc |
|---|---|
| `doc_type_id` | Một `doc_type_id` lấy từ `GET /document-types?applies_to=SELLER` |
| `document_no` | Không bắt buộc, tối đa 50 ký tự (số hiệu giấy) |
| `issuer` | Bắt buộc, 1–150 ký tự (cơ quan cấp) |
| `issue_date` | Bắt buộc, dạng `YYYY-MM-DD` |
| `expiry_date` | `YYYY-MM-DD`. **Bắt buộc** nếu loại giấy có `has_expiry: true`, và không được trước `issue_date` |
| `review_due_date` | Không bắt buộc, `YYYY-MM-DD` (ngày cần xem xét lại) |
| `file_index` | Số nguyên ≥ 0, phải trỏ tới một file có thật trong `files` |
| File | PDF, JPG, PNG hoặc WEBP; không rỗng; tối đa 10 MB |

**Giấy bắt buộc theo `business_type`:** là các loại có `required_for` chứa `business_type` đó. Với dữ liệu seed:
- `HOUSEHOLD` → giấy đăng ký hộ kinh doanh.
- `ENTERPRISE` → giấy đăng ký doanh nghiệp và giấy ATTP (giấy ATTP phải còn hạn).

Thiếu giấy vẫn nộp được, nhưng moderator không duyệt được cho tới khi đủ (mục 4.2). Giấy nộp ở vòng trước được tính tiếp nếu chưa `INVALID` và chưa hết hạn.

### 6.5. Địa chỉ
| Trường | Quy tắc |
|---|---|
| `recipient_name` | 1–100 ký tự |
| `phone` | Như 6.1, **bắt buộc** |
| `street` | 1–255 ký tự |
| `ward` | 1–100 ký tự (phường/xã) |
| `province` | 1–100 ký tự (tỉnh/thành phố) |
| `is_default` | `true` / `false`, không bắt buộc |

### 6.6. Moderator
| Trường | Quy tắc |
|---|---|
| `reason` | Bắt buộc, 1–500 ký tự |
| `verify_source` | Tối đa 255 ký tự; **bắt buộc khi** `result` = `VALID` |

---

## 7. Các trạng thái và cách hiển thị

Màu gợi ý theo tên màu thông dụng (Tailwind / Ant Design đều có): xanh lá = tốt, vàng = đang chờ, cam = cần hành động, đỏ = bị chặn, xám = không còn hiệu lực.

### 7.1. Trạng thái bán hàng của shop (`selling_status`)
| Giá trị | Nhãn tiếng Việt | Màu | Ý nghĩa |
|---|---|---|---|
| `PENDING` | Chờ duyệt | vàng | Mới đăng ký, chưa có vòng hồ sơ nào được duyệt |
| `ACTIVE` | Đang hoạt động | xanh lá | Được bán trong các danh mục ở `granted_categories` |
| `TEMP_SUSPENDED` | Tạm ngừng | cam | Một giấy bắt buộc hết hạn; nộp giấy mới để mở lại (tự động từ M7) |
| `SUSPENDED` | Bị đình chỉ | đỏ | Quản trị viên đình chỉ (M7) |
| `REJECTED` | Bị từ chối | đỏ | Hồ sơ lần đầu bị từ chối; vẫn được nộp vòng mới |

### 7.2. Trạng thái vòng hồ sơ (`status` của application)
| Giá trị | Nhãn | Màu | Shop nên làm gì |
|---|---|---|---|
| `PENDING` | Đang chờ xét | vàng | Chờ moderator |
| `NEED_MORE` | Cần bổ sung | cam | Đọc lý do, nộp vòng mới (nút "Nộp bổ sung") |
| `APPROVED` | Đã duyệt | xanh lá | Bắt đầu bán |
| `REJECTED` | Bị từ chối | đỏ | Đọc lý do; có thể nộp vòng mới |
| `SUPERSEDED` | Đã thay thế | xám | Vòng cũ bị thay bằng vòng nộp sau |

### 7.3. Quyết định (`decision_type` trong `decisions`)
| Giá trị | Nhãn |
|---|---|
| `APPROVE` | Duyệt |
| `REQUEST_MORE` | Yêu cầu bổ sung |
| `REJECT` | Từ chối |

`AUTO_SUSPEND`, `SUSPEND`, `RESTORE` (tạm ngừng tự động, đình chỉ, khôi phục) chỉ xuất hiện từ M7.

### 7.4. Kết quả kiểm tra giấy tờ (`check_status`)
| Giá trị | Nhãn | Màu |
|---|---|---|
| `UNCHECKED` | Chưa kiểm tra | xám/vàng |
| `VALID` | Hợp lệ | xanh lá |
| `INVALID` | Không hợp lệ | đỏ |
| `EXPIRED` | Hết hạn | cam (dùng từ M7) |

Ngoài ra, nếu `expiry_date` đã qua so với hôm nay thì nên hiện thêm nhãn "Đã hết hạn" dù `check_status` vẫn là `VALID`.

### 7.5. Danh mục được xin (`scope_status` trong `scopes`)
| Giá trị | Nhãn | Màu |
|---|---|---|
| `REQUESTED` | Đang xin | vàng |
| `GRANTED` | Được cấp | xanh lá |
| `REFUSED` | Không được cấp | đỏ |

### 7.6. Tài khoản người mua (`account_status`)
| Giá trị | Nhãn |
|---|---|
| `ACTIVE` | Đang hoạt động |
| `LOCKED` | Đã khóa (không đăng nhập được) |

---

## 8. Định dạng chung: lỗi, ngày giờ, phân trang

### 8.1. Lỗi
Mọi lỗi (4xx) có cùng một dạng:
```json
{ "error": { "code": "EMAIL_TAKEN", "message": "Email đã được dùng cho một tài khoản người mua khác.", "details": null } }
```
- `code`: mã cố định, viết hoa. **Rẽ nhánh xử lý theo `code`**, không theo `message`.
- `message`: câu tiếng Việt, hiển thị thẳng cho người dùng được.
- `details`: thêm thông tin, tùy mã lỗi; có thể là `null`.

Riêng `422 VALIDATION_ERROR` (dữ liệu sai định dạng) có `details` là danh sách ô sai:
```json
{ "error": { "code": "VALIDATION_ERROR", "message": "Dữ liệu chưa hợp lệ, vui lòng sửa các trường được nêu.",
  "details": [ { "field": "email", "message": "value is not a valid email address: ..." },
               { "field": "password", "message": "String should have at least 8 characters" } ] } }
```
`field` là đường dẫn tới ô sai, dùng dấu chấm: `email`, `application.tax_code`, `documents.0.expiry_date` (phần tử 0 của `documents`). `message` trong `details` là tiếng Anh, chỉ để lập trình viên đọc; nên tự hiện câu tiếng Việt theo `field` (dùng bảng ở mục 6).

Danh sách đầy đủ mã lỗi của từng API nằm trong `openapi.json` và Swagger (`/docs`), ở phần **Responses** của mỗi endpoint.

Lỗi `500` (lỗi máy chủ) không theo dạng trên và có thể bị trình duyệt chặn vì thiếu header CORS. Gặp lỗi này hãy hiện "Có lỗi hệ thống, vui lòng thử lại" và báo backend.

### 8.2. Ngày giờ
- **Thời điểm** (`submitted_at`, `decided_at`, `checked_at`, `registered_at`): chuỗi ISO 8601 **luôn có múi giờ** Việt Nam, ví dụ `"2026-12-14T21:42:05+07:00"`. Dùng thẳng `new Date(s)` hoặc `dayjs(s)`; hiển thị bằng `toLocaleString("vi-VN")`. Không tự cộng/trừ 7 tiếng.
- **Ngày** (`issue_date`, `expiry_date`, `review_due_date`, `valid_until`): chuỗi `"YYYY-MM-DD"`, là ngày theo lịch Việt Nam. Hiển thị bằng cách tách chuỗi (ví dụ `"2027-01-15"` → `15/01/2027`). **Đừng** dùng `new Date("2027-01-15")`: trình duyệt hiểu chuỗi đó là nửa đêm giờ UTC, ở một số múi giờ sẽ lệch sang ngày hôm trước.
- Gửi ngày lên (form giấy tờ): dạng `"YYYY-MM-DD"`, đúng như giá trị của `<input type="date">`.

### 8.3. Phân trang
M1 **chưa có phân trang**: các API danh sách trả về toàn bộ kết quả trong một mảng. Dữ liệu demo nhỏ nên không cần. Nếu muốn, frontend có thể tự chia trang phía client.

---

## 9. Kịch bản demo từ đầu đến cuối

Shop hộ kinh doanh "Chay An Nhiên" đăng ký nhưng quên giấy, moderator yêu cầu bổ sung, shop nộp vòng 2, moderator kiểm giấy và duyệt, shop thành `ACTIVE`. Kịch bản này được chạy y hệt trong test tự động của backend.

Chuẩn bị: backend chạy theo mục 2, đã tạo moderator `mod1@chaydemo.vn` (mục 2.6).

| Bước | Ai | Gọi API | Kết quả mong đợi |
|---|---|---|---|
| 0 | Shop | `GET /categories` và `GET /document-types?applies_to=SELLER` | Có danh mục 1 "Gia vị và nước chấm", 6 "Bánh và đồ ăn vặt"; giấy 1 có `required_for` = `["HOUSEHOLD"]` |
| 1 | Shop | `POST /sellers/register` (multipart). `data`: `business_type` = `HOUSEHOLD`, `category_ids` = `[1, 6]`, `documents` = `[]`, không gửi file | `201`; `round_no` 1, `selling_status` `PENDING`, `missing_document_types` = giấy 1 |
| 2 | Moderator | `POST /auth/staff/login` rồi `GET /staff/me` | Có token; `permissions` chứa `SELLER_REVIEW`, `DOCUMENT_CHECK` |
| 3 | Moderator | `GET /staff/seller-applications` rồi `GET /staff/seller-applications/{application_id}` | Hồ sơ vòng 1 nằm trong hàng chờ; `missing_document_types` = giấy 1 |
| 4 | Moderator | `POST /staff/seller-applications/{application_id}/decision` với `{"decision": "REQUEST_MORE", "reason": "Thiếu giấy chứng nhận đăng ký hộ kinh doanh."}` | `200`; `status` = `NEED_MORE` |
| 5 | Shop | `POST /auth/seller/login`, `GET /sellers/me` rồi `GET /sellers/me/applications` | `missing_document_types` = giấy 1; vòng 1 `NEED_MORE`, `decisions[0].reason` là lý do ở bước 4 |
| 6 | Shop | `POST /sellers/me/applications` (multipart, có token). `data`: `application` như bước 1, `documents` = một giấy `doc_type_id` 1 với `file_index` 0; `files` = 1 file PDF | `201`; `round_no` 2, `missing_document_types` = `[]` |
| 7 | Moderator | `GET /staff/seller-applications` → lấy `application_id` vòng 2 → `GET /staff/seller-applications/{application_id}` → lấy `documents[0].document_id` | Hồ sơ vòng 2 ở hàng chờ |
| 7b | Moderator | `GET /documents/{document_id}/file` | `200`, `Content-Type: application/pdf`, đúng file shop đã nộp |
| 8 | Moderator | `POST /staff/documents/{document_id}/check` với `{"result": "VALID", "verify_source": "dangkykinhdoanh.gov.vn"}` | `200`; `check_status` = `VALID` |
| 9 | Moderator | `POST /staff/seller-applications/{application_id}/decision` với `{"decision": "APPROVE", "reason": "Hồ sơ đầy đủ.", "scopes": [{"category_id": 1, "status": "GRANTED"}, {"category_id": 6, "status": "REFUSED"}]}` | `200`; `status` = `APPROVED` |
| 10 | Shop | `GET /sellers/me` | `selling_status` = `ACTIVE`; `granted_categories` = Gia vị và nước chấm; `missing_document_types` = `[]` |

Thử thêm các nhánh lỗi:
- Ở bước 4, gửi `APPROVE` kèm `scopes` như bước 9 thay vì `REQUEST_MORE` → `409 MISSING_MANDATORY_DOCUMENTS` (`details` = giấy 1). Nếu gửi `APPROVE` mà **thiếu** `scopes` thì được `422 SCOPE_DECISION_REQUIRED`, vì backend kiểm tra danh mục trước.
- Ở bước 9, gửi lại quyết định lần nữa → `409 APPLICATION_NOT_PENDING`.

---

## 10. Dành cho người dùng Figma Make

Figma Make thường sinh giao diện với **dữ liệu giả viết cứng** trong component. Để nối với backend:

1. **Đặt địa chỉ backend bằng biến môi trường.** Tạo file `.env` ở thư mục gốc dự án React (Vite):
   ```
   VITE_API_URL=http://localhost:8000
   ```
   Trong code đọc bằng `import.meta.env.VITE_API_URL`. Đổi file `.env` thì phải chạy lại `npm run dev`. Không viết cứng `http://localhost:8000` rải rác trong component.
2. **Gom mọi lời gọi API vào một file** `src/api.js`. Component chỉ gọi hàm trong file này, không tự `fetch`. Khi backend đổi gì, chỉ cần sửa một chỗ.
3. **Thay dữ liệu giả từng màn hình một:** tìm mảng hoặc đối tượng mẫu trong component (ví dụ `const applications = [...]`), thay bằng `useState` + `useEffect` gọi hàm trong `api.js`. Nhớ xử lý 3 trạng thái: đang tải, lỗi, có dữ liệu.
4. Với các màn hình chưa có API (sản phẩm, giỏ hàng, đơn hàng…), viết hàm mock **trong `api.js`** trả về dữ liệu giả (ví dụ `export async function getProducts() { return MOCK_PRODUCTS; }`). Sau này chỉ thay thân hàm.

Mẫu `src/api.js` cho toàn bộ M1:

```js
const API_URL = import.meta.env.VITE_API_URL;

// ---- token ---------------------------------------------------------------
export function saveSession({ access_token, kind }) {
  localStorage.setItem("token", access_token);
  localStorage.setItem("kind", kind); // BUYER | SELLER | STAFF
}
export function clearSession() {
  localStorage.removeItem("token");
  localStorage.removeItem("kind");
}
export const currentKind = () => localStorage.getItem("kind");

// ---- gọi API chung -------------------------------------------------------
export class ApiError extends Error {
  constructor(status, error) {
    super(error?.message ?? "Có lỗi hệ thống, vui lòng thử lại.");
    this.status = status;
    this.code = error?.code ?? "UNKNOWN";
    this.details = error?.details ?? null;
  }
}

async function request(method, path, { json, form, auth = true } = {}) {
  const headers = {};
  if (auth && localStorage.getItem("token")) headers.Authorization = `Bearer ${localStorage.getItem("token")}`;
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (form !== undefined) body = form; // FormData: không đặt Content-Type

  let res;
  try {
    res = await fetch(`${API_URL}${path}`, { method, headers, body });
  } catch {
    throw new ApiError(0, { code: "NETWORK", message: "Không kết nối được máy chủ." });
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401) clearSession(); // hết phiên: component chuyển về trang đăng nhập
    throw new ApiError(res.status, data?.error);
  }
  return data;
}

function multipart(data, files = []) {
  const form = new FormData();
  form.append("data", JSON.stringify(data));
  files.forEach((f) => form.append("files", f)); // thứ tự = file_index
  return form;
}

// ---- dữ liệu tham chiếu (công khai) ---------------------------------------
export const getCategories = () => request("GET", "/categories", { auth: false });
export const getDocumentTypes = (appliesTo = "SELLER") =>
  request("GET", `/document-types?applies_to=${appliesTo}`, { auth: false });

// ---- file giấy tờ (nhà bán sở hữu, hoặc nhân viên có DOCUMENT_CHECK) ------
// Trả về Blob (PDF hoặc ảnh). Dùng URL.createObjectURL(blob) để hiển thị (mục 4.4).
export async function downloadDocumentFile(documentId) {
  const res = await fetch(`${API_URL}/documents/${documentId}/file`, {
    headers: { Authorization: `Bearer ${localStorage.getItem("token")}` },
  });
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    if (res.status === 401) clearSession();
    throw new ApiError(res.status, data?.error);
  }
  return res.blob();
}

// ---- đăng nhập -----------------------------------------------------------
export const login = (kind, email, password) => // kind: "buyer" | "seller" | "staff"
  request("POST", `/auth/${kind}/login`, { json: { email, password }, auth: false });

// ---- người mua (UC11) ----------------------------------------------------
export const registerBuyer = (body) => request("POST", "/buyers", { json: body, auth: false });
export const getBuyerMe = () => request("GET", "/buyers/me");
export const updateBuyerMe = (changes) => request("PATCH", "/buyers/me", { json: changes });
export const changePassword = (current_password, new_password) =>
  request("POST", "/buyers/me/password", { json: { current_password, new_password } });
export const listAddresses = () => request("GET", "/buyers/me/addresses");
export const addAddress = (body) => request("POST", "/buyers/me/addresses", { json: body });
export const updateAddress = (id, changes) => request("PATCH", `/buyers/me/addresses/${id}`, { json: changes });
export const deleteAddress = (id) => request("DELETE", `/buyers/me/addresses/${id}`);

// ---- nhà bán (UC01) ------------------------------------------------------
// data = { account, application, documents }; files[i] ứng với documents[].file_index = i
export const registerSeller = (data, files) =>
  request("POST", "/sellers/register", { form: multipart(data, files), auth: false });
export const getSellerMe = () => request("GET", "/sellers/me");
export const listMyApplications = () => request("GET", "/sellers/me/applications");
export const listMyDocuments = () => request("GET", "/sellers/me/documents");
// data = { application, documents }
export const submitRound = (data, files) =>
  request("POST", "/sellers/me/applications", { form: multipart(data, files) });

// ---- moderator (UC01) ----------------------------------------------------
export const getStaffMe = () => request("GET", "/staff/me");
export const listSellerApplications = (status = "PENDING") =>
  request("GET", `/staff/seller-applications?status=${encodeURIComponent(status)}`);
export const getSellerApplication = (id) => request("GET", `/staff/seller-applications/${id}`);
export const checkDocument = (documentId, result, verify_source = null) =>
  request("POST", `/staff/documents/${documentId}/check`, { json: { result, verify_source } });
export const decideApplication = (id, decision, reason, scopes) =>
  request("POST", `/staff/seller-applications/${id}/decision`, {
    json: scopes ? { decision, reason, scopes } : { decision, reason },
  });
```

Dùng trong component:
```jsx
try {
  const s = await login("seller", email, password);
  saveSession(s);
  navigate("/seller/ho-so");
} catch (e) {
  if (e.code === "INVALID_CREDENTIALS") setFormError("Email hoặc mật khẩu không đúng.");
  else setFormError(e.message);
}
```

---

## 11. Những điểm M1 chưa có, cần biết

Đây là giới hạn hiện tại của backend, **không phải lỗi của frontend**.

1. Chưa có quên mật khẩu, refresh token hay API đăng xuất (đăng xuất = xóa token).
2. Chưa có phân trang (mục 8.3).
3. Shop chưa sửa được thông tin tài khoản (tên shop, số điện thoại, địa chỉ lấy hàng) sau khi đăng ký.
