# API Changes & Upgrade Guide — `backend-fix`

Bản `backend-fix` được tách trực tiếp từ `is-backend-main` và **giữ nguyên 100% thư mục `frontend/`** để merge PR vào `main` cùng `frontend-fix` không gây xung đột Git.

## 1. Cam kết tương thích ngược
- **Không đổi tên, không xóa** bất kỳ endpoint, field hay mã lỗi nào hiện có.
- Mọi endpoint cũ (`GET /products/search`, `POST /buyers/me/quotes`, `POST /buyers/me/orders`, `POST /search/by-image`, ...) đều chạy bình thường với payload cũ của `frontend-fix`.

## 2. Nâng cấp Database (bắt buộc cho DB `is_backend` đã tạo sẵn)
```sql
mysql -u <user> -p is_backend < db/migrations/001_backend_fix_fulfillment_and_blog.sql
```
*(Nếu tạo mới DB từ đầu, chỉ cần chạy lại `docs/schema.sql` và `db/seed/01_roles_permissions.sql` như cũ.)*

## 3. Danh sách thay đổi API (cho thành viên Frontend)

### A. Giao tận nơi / Nhận tại cửa hàng (`fulfillment_type`)
- `POST /buyers/me/quotes`: thêm field tùy chọn `fulfillment_type`: `"DELIVERY" | "PICKUP"` (mặc định `"DELIVERY"`). Khi `"PICKUP"`, phí vận chuyển tự động là `0`.
- `POST /buyers/me/orders`: thêm field tùy chọn `fulfillment_type`: `"DELIVERY" | "PICKUP"` (mặc định `"DELIVERY"`).
- `QuoteSetOut`, `OrderOut`, `SellerShopOrderOut`: trả thêm `fulfillment_type`.

### B. Blog thực phẩm chay (mới)
- Công khai:
  - `GET /blog/posts?category=&q=&page=&page_size=` (chỉ trả bài `PUBLISHED`).
  - `GET /blog/posts/{slug_or_id}` (chấp nhận `post_id` hoặc `slug`).
- Nhân viên (cần quyền `BLOG_MANAGE`, mặc định cấp cho `Moderator` & `Administrator`):
  - `GET /staff/blog/posts?status=&category=&q=&page=&page_size=`
  - `POST /staff/blog/posts`
  - `PATCH /staff/blog/posts/{post_id}`
  - `DELETE /staff/blog/posts/{post_id}`
- Mã lỗi mới: `BLOG_POST_NOT_FOUND` (404), `BLOG_SLUG_TAKEN` (409).

### C. Tìm kiếm bằng ảnh nâng cấp (`POST /search/by-image`)
- Pipeline 3 tầng: **Barcode (`zxingcpp`) → OCR có tiền xử lý ảnh (grayscale + autocontrast + upscale) so khớp tên/shop/danh mục → tùy chọn Vision API (Gemini)**.
- `ImageSearchOut` giữ nguyên `matched_by`, `message`, `items`, `total`; `matched_by` hỗ trợ thêm `"VISION"`; bổ sung 3 field tùy chọn: `detected_text`, `detected_keywords`, `engine_used`.

### D. OCR Auto-fill cho Người bán / Sản phẩm (`POST /ocr/autofill`)
- Multipart form:
  - `doc_kind`: `"CERTIFICATE"` (GPKD/ATTP) | `"PRODUCT_LABEL"` (bao bì + mã vạch) | `"EXPIRY_DATE"` (NSX/HSD/lô).
  - `file`: ảnh JPG/PNG/WEBP.
- Trả về `{ doc_kind, fields, raw_text, engine_used, warnings }`. Mọi trường trả về chỉ là **gợi ý** để frontend tự điền form cho người dùng kiểm tra lại.

## 4. Tùy chọn bật Vision API (nhận diện rau củ quả / bao bì trần)
Mặc định chạy offline (`VISION_PROVIDER=none`). Nếu muốn bật nhận diện ảnh kiểu Shopee qua Gemini Vision, thêm vào `.env`:
```env
VISION_PROVIDER=gemini
VISION_API_KEY=<your-gemini-api-key>
VISION_MODEL=gemini-2.5-flash
```
