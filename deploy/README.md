# Bản chạy trên mạng

Nhánh `deploy/online` = nhánh `feature/admin-screens` cộng thêm `Dockerfile`, `.dockerignore` và thư mục `deploy/`.
Không tệp nào của web bị sửa, nên bản chạy trên máy vẫn dùng như cũ.

- `server.py`: một địa chỉ cho cả web. Trang React ở `/`, API ở `/api`.
- `start.py`: lần chạy đầu với database trống thì tạo bảng, 3 tài khoản nhân viên và nạp 42 sản phẩm mẫu. Các lần sau giữ nguyên dữ liệu.
- `requirements.txt`: phiên bản thư viện đã chạy thử.

## Cài trên Railway

1. Tạo project, thêm **MySQL**, rồi thêm repo GitHub này và chọn nhánh `deploy/online`.
2. Biến của service web: `MYSQL_URL` = `${{MySQL.MYSQL_URL}}`, `DEMO_PASSWORD` = mật khẩu chung cho tài khoản demo (từ 8 ký tự, không dùng lại mật khẩu thật).
3. Gắn volume vào service web, mount path `/data`.
4. Tạo tên miền, cổng `8080`.

Tài khoản: `admin@`, `mod@`, `hotro@`, `buyer@demo.example.com` và 5 nhà bán (`anlac@`, `thientam@`, `hatsen@`, `coba@`, `phoco@demo.example.com`).

## Khác với bản trên máy

- `IMAGE_SEARCH_ENGINE=basic`: tìm bằng ảnh chỉ nhận mã vạch và chữ trên nhãn, vì mô hình ảnh cần nhiều bộ nhớ.
- `DEMO_MODE=true`: có các nút mô phỏng thanh toán và vận chuyển. Chỉ dùng cho trình diễn.
- Muốn làm lại dữ liệu: xóa database và volume trên trang quản lý, rồi khởi động lại.
