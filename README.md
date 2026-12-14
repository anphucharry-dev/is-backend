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
5. Seed (chỉ sau khi đã duyệt): `db/seed/01_roles_permissions.sql`, rồi `db/seed/02_reference_data.sql`.
6. Tạo tài khoản nhân viên: `.venv\Scripts\python -m app.cli create-staff --email admin@san.vn --name "Quản trị" --role Administrator`

## Chạy

```powershell
.venv\Scripts\python -m uvicorn app.main:app --reload
```
Tài liệu API: http://127.0.0.1:8000/docs

## Test

```powershell
.venv\Scripts\python -m pytest
```
Kiểm tra code (lint): `.venv\Scripts\python -m ruff check app tests`

Test integration dùng DB `is_backend_test` (xóa và tạo lại từ `docs/schema.sql` mỗi lần chạy). Nếu chưa cấu hình MySQL, các test này bị skip kèm lý do.

## Cho frontend

Tài liệu bàn giao đầy đủ cho người làm frontend: [`docs/frontend/FRONTEND_M1.md`](docs/frontend/FRONTEND_M1.md) và [`docs/frontend/openapi.json`](docs/frontend/openapi.json). Sau khi đổi endpoint, chạy `.venv\Scripts\python -m app.cli export-openapi` (test sẽ báo nếu quên). Địa chỉ frontend được phép gọi API (CORS) đặt trong `CORS_ORIGINS` của `.env`.

### Thời gian
- **Thời điểm** (`submitted_at`, `decided_at`, `checked_at`, `registered_at`…): chuỗi ISO 8601 **luôn có offset**, theo giờ Việt Nam, ví dụ `"2026-12-14T21:42:05+07:00"`. Dùng thẳng `new Date(s)` hoặc `dayjs(s)` là ra đúng thời điểm, không cần tự cộng hay trừ giờ. Header `Date` của server tính theo GMT, chỉ là cách viết khác của cùng một thời điểm.
- **Ngày** (`expiry_date`, `issue_date`, `valid_until`, `review_due_date`…): `"YYYY-MM-DD"`, là ngày theo lịch Việt Nam, không có giờ và múi giờ. Hiển thị nguyên chuỗi. **Đừng** đưa qua `new Date("2026-12-31")`: trình duyệt sẽ hiểu chuỗi đó là nửa đêm UTC.
- Gửi thời điểm lên API (từ M2 trở đi, nếu có): bắt buộc kèm offset (`+07:00` hoặc `Z`). Chuỗi không có offset sẽ bị từ chối.
- Phía server, DB lưu giờ Việt Nam không kèm múi giờ (Việt Nam không đổi giờ theo mùa nên không mất thông tin). Các job theo thời gian (tự hủy đơn ONLINE sau 30 phút, tự hoàn tất 3 ngày sau DELIVERED, giấy tờ hết hạn) đều tính theo cùng giờ đó (`app/core/clock.py`).

### Lỗi
- Mọi lỗi có dạng `{"error": {"code": "...", "message": "...", "details": ...}}`. Hãy rẽ nhánh theo `code`; `message` là câu tiếng Việt để hiển thị cho người dùng.
- Swagger (`/docs`) liệt kê cho từng endpoint các response 401/403/404/409/422 và mọi `code` có thể trả về, mỗi mã kèm một ví dụ. `422 VALIDATION_ERROR` có `details` là danh sách `{field, message}`.
- Test tự kiểm tra rằng mọi lỗi API trả về đều đã được khai báo, và mọi thời điểm trong response đều có offset.

## Cấu trúc

- `app/core` — config, DB session (1 request = 1 transaction), bảo mật, lỗi, đồng hồ (giờ VN).
- `app/shared` — audit log, phân quyền, notify() (chỉ ghi log, quyết định #12), lưu file.
- `app/models` — map các bảng của `docs/schema.sql`. `tests/integration/test_schema_mapping.py` chặn cột/bảng ngoài schema.
- `app/modules/<module>` — `router.py`, `schemas.py`, `service.py` theo use case.
- `db/seed`, `db/scripts` — seed và script tiện ích.

## Milestone

Lộ trình 7 milestone (ghi trong `docs/business-rules.md`, mục "Decisions 2026-12-14"). Một milestone chỉ xong khi test của nó **và** của mọi milestone trước đều pass; chỉ khi đó mới sang milestone sau.

| | Use case | Kèm theo | Trạng thái |
|---|---|---|---|
| M1 | UC11 Quản lý tài khoản và địa chỉ · UC01 Đăng ký nhà bán | đăng nhập 3 loại tài khoản, phân quyền, audit | xong, 140/140 test pass (2026-12-14) |
| M2 | UC02 Duyệt sản phẩm · UC04 Cập nhật giá và lô | | |
| M3 | UC03 Tìm sản phẩm | chỉ tìm bằng chữ + mã vạch | |
| M4 | UC12 Giỏ hàng và báo giá theo shop · UC05 Đặt hàng | | |
| M5 | UC06 Thanh toán online · UC07 Xử lý giao hàng · UC08 Theo dõi đơn · UC13 Yêu cầu hủy đơn | job tự hủy đơn ONLINE chưa thanh toán thành công sau 30 phút từ lúc đặt; job tự chuyển COMPLETED 3 ngày sau khi DELIVERED | |
| M6 | UC14 Đánh giá sản phẩm · UC09 Giải quyết khiếu nại · UC15 Theo dõi hoàn tiền · UC16 Xử lý sản phẩm/lô có vấn đề | | |
| M7 | UC17 Quản lý quyền và tiêu chí duyệt · UC18 Tạm ngừng/khôi phục quyền bán · UC10 Quản trị và báo cáo | job giấy tờ hết hạn | |
