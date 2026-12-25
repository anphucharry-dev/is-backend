# Tiến độ giao diện web (Phase 2)

## F1 restyle (duyệt hàng)
- Header 2 tầng: thanh trên (Kênh Người Bán, Trở thành người bán, Đơn mua, tài khoản) và thanh chính (tìm kiếm + camera, "Phổ biến", Giao đến, giỏ hàng có số lượng và tổng tiền).
- Trang chủ: danh mục (kèm số sản phẩm từ API) + banner phẳng + 4 lối tắt lọc thật; hàng Bán chạy, Mới lên sàn (ẩn nếu dưới 5) và mỗi danh mục 5 sản phẩm.
- Backend: `sold_count`, `is_new`, `is_vegan` trong danh sách/chi tiết sản phẩm, `sort=best_selling`; demo loader tạo đơn mẫu qua API.
- Ảnh banner/danh mục: chưa có, xem `frontend/public/img/CREDITS.md`.
- Kiểm: typecheck, lint, vitest, build; ảnh chụp 1440/390 trong `docs/screenshots/f1/`.

## F2 mua hàng
- Giỏ hàng theo cửa hàng (cờ giá đổi, hết hàng, xác nhận giá mới), sổ địa chỉ, đặt hàng với phí giao theo từng cửa hàng và chọn ONLINE/COD; `request_key` tạo một lần cho mỗi lần đặt.
- Trang thanh toán mô phỏng (mở giao dịch, chọn thành công/thất bại qua `/demo/payments/*`), đơn mua có lọc theo trạng thái, chi tiết đơn có mốc giao hàng.
- Hủy đơn kèm lý do, xác nhận đã nhận hàng, đánh giá từng dòng hàng, khiếu nại có tệp bằng chứng (gửi, bổ sung, rút), danh sách hoàn tiền.
- Không đổi backend; thông báo lỗi tiếng Việt theo `error.code`; ngày giờ hiển thị theo +07:00.
- Kiểm: typecheck, lint, vitest, build; chạy thật luồng giỏ → đặt → thanh toán online; ảnh chụp trong `docs/screenshots/f2/`.

## F3 kênh người bán
- `/kenh-nguoi-ban`: đăng nhập cửa hàng bằng mật khẩu của chính cửa hàng (token riêng `sanchay.seller`), hoặc đăng ký cửa hàng kèm giấy tờ (`/ban-hang/dang-ky`).
- Sản phẩm: tạo, khai báo thành phần và 10 mục cần tránh, ảnh nhãn, giấy tờ sản phẩm, nộp duyệt; đổi giá, ẩn/hiện; lô hàng.
- Đơn: nhận hoặc từ chối, tạo vận đơn, báo đã lấy hàng (PICKED_UP); giải trình khiếu nại; xem biện pháp (chỉ đọc).
- Màu nhấn xanh ngọc #0E7490 trên cùng hệ bố cục; không có giao diện quản trị.
- Kiểm: typecheck, lint, vitest, build; chạy thật nhận đơn → vận đơn → lấy hàng và đăng ký cửa hàng mới; ảnh chụp trong `docs/screenshots/f3/`.

## Vòng sửa sau F3 (phase2-fixes)
- Phí giao: chuẩn hóa tỉnh/thành nhận thêm TP.HCM, TPHCM, HCM, Sài Gòn, HN, ĐN...; địa chỉ lấy hàng của cả 5 nhà bán demo cho đúng khóa tỉnh (có test).
- Trang chủ: hàng "Bán chạy" / "Mới lên sàn" từng chụp lúc chưa tải xong (9 truy vấn cùng lúc mất tới ~2,7 s), không phải lỗi request; hàng lỗi giờ hiện dòng báo nhỏ kèm "Thử lại". Bỏ nhãn "Mới lên sàn" trên thẻ, chỉ còn hàng 10 sản phẩm mới nhất.
- Tổng quan người bán chỉ liệt kê giấy tờ gắn với vòng hồ sơ (`application_id`), giấy tờ sản phẩm nằm ở trang sản phẩm. Sửa lời gọi `/sellers/me/versions/undefined` sau khi tạo sản phẩm.
- Khu quản trị `/admin` (token nhân viên riêng, màu xám): duyệt hồ sơ người bán (kiểm tra từng giấy tờ, duyệt / yêu cầu bổ sung / từ chối) và duyệt phiên bản sản phẩm (ảnh nhãn cạnh bảng khai báo). Chỉ dùng API sẵn có.
- `scripts/reset_demo.ps1` (+ `.py`) đặt lại DB demo; ảnh chụp luồng thật trong `docs/screenshots/fix/`.

## Gộp nhánh (merge/integration, 2026-12-22)
- Gộp `frontend-fix` (đã có trong main) và `backend-fix-v2` (blog, hình thức nhận hàng, tìm ảnh bằng Vision, OCR điền form). Không xung đột, không mất thay đổi.
- Migration 001 chạy lại được nhiều lần; đã chạy trên `is_backend` và `is_backend_test` sau khi sao lưu.
- Nhận tại cửa hàng: trang đặt hàng báo giá lại khi đổi "Giao tận nơi / Nhận tại cửa hàng" (phí 0, hiện địa chỉ từng cửa hàng); chi tiết đơn của người mua hiện mã nhận hàng; người bán nhập mã để xác nhận khách đã nhận. Không tạo vận đơn cho đơn nhận tại cửa hàng.
- Bảo mật: `/ocr/autofill` cần đăng nhập người bán; khóa Vision chỉ ở `.env`, gửi qua header.
- Ảnh chụp kiểm tra: `docs/screenshots/merge/`.


## Báo lỗi ngay dưới từng ô (feature/demo-dataset-ocr-qa, 2026-12-24)
- Trang sản phẩm của người bán và trang duyệt hiện lỗi, giấy còn thiếu và cảnh báo ngay dưới từng ô, kèm cách sửa; đầu trang có "Còn N mục cần sửa", bấm vào mục là tới ô. Đang gõ cũng được kiểm tra (chưa lưu).
- Kiểm duyệt viên ghi chú ngắn cạnh từng ô, ảnh, giấy tờ khi yêu cầu bổ sung hoặc từ chối; người bán thấy ghi chú cả khi đã mở bản nháp mới, ô đã đổi hiện "Đã sửa, chờ duyệt lại".
- Không đổi schema: ghi chú nằm trong `AUDIT_LOG.new_value`. Danh sách kiểm tra, kết quả trên 42 sản phẩm và ảnh chụp: `docs/qa/FIELD_CHECKS.md`.

## Rút lại để sửa (feature/demo-dataset-ocr-qa, 2026-12-24)
- Bản đang chờ duyệt có nút "Rút lại để sửa", bản bị trả lại hoặc từ chối có "Sửa và nộp lại": một lần bấm mở bản nháp đã điền sẵn, ghi "Chưa nộp lại", nộp bằng "Nộp duyệt lại". Kiểm duyệt viên đang mở bản cũ được báo và có đường về danh sách.
- Đổi được ngành hàng khi sản phẩm chưa từng được duyệt; giá hiện dạng tiền khi gõ và hỏi lại nếu quá cao; lô hết hạn hoặc bị khóa ghi "bán được 0", sửa được mã lô và hạn dùng khi lô chưa dính đơn.
- Cảnh báo mạnh khi thành phần, cảnh báo hoặc nhãn có từ chỉ thịt, cá, hải sản, nước mắm, gelatin...; không chặn nộp, không tự từ chối. Cờ "Nhãn mâu thuẫn" dùng cùng cách đọc nhãn với người bán.
- Không đổi schema. Quy tắc: `docs/business-rules.md`; kết quả trên 42 sản phẩm và ảnh chụp: `docs/qa/FIELD_CHECKS.md`.

## Sao, đánh giá, ảnh nhỏ, bộ đếm chữ, số trên tab (feature/demo-dataset-ocr-qa, 2026-12-24)
- Đánh giá bằng 5 ngôi sao bấm được (radio thật, vùng bấm 48 px), không chọn sẵn; cùng một kiểu sao ở mọi nơi có điểm đánh giá.
- Kênh người bán có tab "Đánh giá" (chỉ đọc), ảnh nhỏ trước tên sản phẩm (tải khi cuộn tới), số việc cần làm trên các tab; khu quản trị cũng có số trên tab.
- Ô có độ dài tối thiểu ghi rõ trước khi gõ và đếm trực tiếp; nút đang đóng nói lý do. Giới hạn giống nhau ở giao diện và máy chủ.
- Ảnh chụp 1440 và 390 px: `docs/qa/screens/ra-*.png`.

## Báo cáo tài chính, khiếu nại trọn vòng, lịch sử bán hàng mô phỏng (feature/demo-dataset-ocr-qa, 2026-12-24)
- Kiểm duyệt viên quyết định khiếu nại (quyết định của chủ dự án 2026-12-24): tab "Khiếu nại" ở `/admin` có hàng đợi, nhận vụ, lời hai bên và tệp, đơn và lô, diễn biến, kết luận, khung hoàn tiền; vượt 500.000đ thì quản trị viên quyết định ngay trên cùng trang. Phần báo cáo cần sửa theo: `docs/open-issues.md` #97.
- Người bán trả lời khiếu nại một lần (đồng ý / không đồng ý, giải thích, tệp) và luôn thấy bước tiếp theo; người mua thấy trạng thái, kết luận và khoản hoàn.
- Tab "Báo cáo tài chính" của người bán: 7 / 30 / 90 ngày hoặc tự chọn, so với kỳ trước, biểu đồ vẽ bằng SVG/CSS của dự án (không thêm thư viện), bảng cùng số liệu.
- `scripts/simulate_sales.py`: khoảng 30 ngày bán hàng mô phỏng qua API với đồng hồ mô phỏng, trong một database riêng.
- Không đổi schema. Database cũ: `python -m app.cli grant-moderator-complaints`. Ảnh chụp: `docs/qa/screens/rb-*.png`.

## Tồn kho khi giao, quyết định theo ngành hàng, nhận thay khiếu nại (feature/demo-dataset-ocr-qa, 2026-12-24)
- Giao hàng hoặc khách nhận tại cửa hàng thì trừ `BATCH.quantity_on_hand` đúng một lần, trong cùng transaction, có audit; "có thể bán" không tăng lại sau khi giao. Database cũ: `python -m app.cli correct-batch-stock` (liệt kê, hỏi xác nhận, chạy lại được).
- Hồ sơ người bán: "Cấp" hoặc "Chưa cấp" (kèm lý do) cho từng ngành hàng, ghi chú chung không bắt buộc khi duyệt, câu kết quả ngay trên nút, báo mã số thuế đã thuộc cửa hàng khác. Người bán thấy trạng thái từng ngành và "Xin lại"; ngành đang bán không bao giờ mất khi xin thêm.
- Tệp trong câu trả lời của cửa hàng ẩn với người mua; vụ của nhân viên đã ngừng hoạt động có thể được nhận thay.
- Không đổi schema. Ảnh chụp 1440 và 390 px: `docs/qa/screens/rc-*.png`. Dừng thêm tính năng ở nhánh này, chờ chủ dự án duyệt.

## Khu quản trị `/admin` (feature/admin-screens, 2026-12-25)
- Bảy trang mới: Tổng quan (việc đang chờ, báo cáo theo ngày), Người bán (tìm, đình chỉ, khôi phục), Sản phẩm vi phạm (ẩn sản phẩm, khóa lô, gỡ biện pháp), Hoàn tiền & đối soát, Phân quyền, Tiêu chí duyệt, Nhật ký. Menu và số trên menu theo quyền; vào thẳng địa chỉ không có quyền thì trang nói rõ.
- Ba trang cũ (hồ sơ, phiên bản, khiếu nại) dùng chung lý do gợi ý, nút mang tên hành động, hộp xác nhận nói trước kết quả.
- Sửa lỗi: đơn không còn được tạo khi cửa hàng bị đình chỉ hoặc sản phẩm bị ẩn đúng lúc khách đặt hàng.
- `scripts/reset_demo.py` tạo thêm tài khoản quản trị viên và hỗ trợ. Không đổi schema, trạng thái hay quyền.
- Hợp đồng ở `docs/qa/ADMIN_PLAN.md`, kết quả kiểm tra ở `docs/qa/QA_REPORT.md`.

### Vòng cuối (2026-12-25)
- Đơn đang chờ đối soát không bị tự hủy; hạn 30 phút tính theo lúc cổng trả lời (#100).
- Nhân viên hỗ trợ có thẻ việc và danh sách "Khiếu nại đúng, chưa có biện pháp", kèm "Không cần biện pháp" (#103). Nút "Chuyển cấp" đã ẩn, API vẫn giữ (#104).
- Khi chỉ có nhân viên đăng nhập, đầu trang hiện tên và "Đăng xuất", không có địa chỉ và giỏ hàng.
- 1.834 test máy chủ và 136 test giao diện đều đạt. Không đổi schema.
