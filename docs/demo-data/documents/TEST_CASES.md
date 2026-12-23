# Ca kiểm thử giấy tờ

Dữ liệu mô phỏng. Đường dẫn tính từ `docs/demo-data/documents/`, nhãn từ `docs/demo-data/ocr-labels/`. Cần một tài khoản nhân viên
có vai trò Moderator (`python -m app.cli create-staff`). Mỗi ca đăng ký một cửa hàng riêng vì email và tên cửa hàng không được trùng.

## Bảng A — hộ kinh doanh (Mộc Lan)

| Ô trong form | Giá trị |
|---|---|
| Tên cửa hàng | Tiệm Chay Mộc Lan |
| Email đăng nhập | moclan@demo.example.com |
| Mật khẩu | tự đặt, từ 8 ký tự (không ghi vào tệp nào) |
| Điện thoại | 0900000011 |
| Địa chỉ lấy hàng | 27 Đường Mô Phỏng 3, P. An Bình, TP. Cần Thơ |
| Loại hình | Hộ kinh doanh |
| Tên pháp lý | Hộ kinh doanh Tiệm Chay Mộc Lan |
| Mã số thuế | 9900000011 |
| Địa chỉ kinh doanh | 27 Đường Mô Phỏng 3, P. An Bình, TP. Cần Thơ |
| Người đại diện | Đỗ Thị Mộc Lan |
| Số CCCD/CMND người đại diện | 000000000011 |
| Căn cứ miễn giấy ATTP | Kinh doanh thực phẩm bao gói sẵn, bảo quản ở điều kiện thường (căn cứ mô phỏng) |
| Ngành hàng muốn bán | Gia vị và nước chấm, Thực phẩm ăn liền, Đạm thực vật và thực phẩm khô, Bánh và đồ ăn vặt |

## Bảng B — doanh nghiệp (Sơn Trà)

| Ô trong form | Giá trị |
|---|---|
| Tên cửa hàng | Sơn Trà Vegan |
| Email đăng nhập | sontra@demo.example.com |
| Mật khẩu | tự đặt, từ 8 ký tự (không ghi vào tệp nào) |
| Điện thoại | 0900000012 |
| Địa chỉ lấy hàng | Lô M7, Khu Mô Phỏng Hòa Khánh, TP. Đà Nẵng |
| Loại hình | Doanh nghiệp |
| Tên pháp lý | Công ty TNHH Thực phẩm Chay Sơn Trà (mô phỏng) |
| Mã số thuế | 9900000012 |
| Địa chỉ kinh doanh | Lô M7, Khu Mô Phỏng Hòa Khánh, TP. Đà Nẵng |
| Người đại diện | Huỳnh Quốc Sơn |
| Số CCCD/CMND người đại diện | 000000000012 |
| Căn cứ miễn giấy ATTP | (để trống) |
| Ngành hàng muốn bán | Đồ hộp, Đồ uống, Đạm thực vật và thực phẩm khô |

## Bảng E — ca kết thúc bằng "Duyệt"

Một mã số thuế chỉ thuộc về một cửa hàng đã duyệt, nên các ca này có tên pháp lý và mã số thuế riêng. Các ô khác lấy từ Bảng A hoặc B.

| Ca | Bảng gốc | Tên cửa hàng | Email | Tên pháp lý | Mã số thuế |
|---|---|---|---|---|---|
| TC06 | B | Sơn Trà Vegan TC06 | sontra.tc06@demo.example.com | Công ty TNHH Thực phẩm Chay Sơn Trà Sáu (mô phỏng) | 9900000016 |
| TC13 | A | Tiệm Chay Mộc Lan TC13 | moclan.tc13@demo.example.com | Hộ kinh doanh Tiệm Chay Mộc Lan Mười Ba | 9900000023 |
| TC14 | A | Tiệm Chay Mộc Lan TC14 | moclan.tc14@demo.example.com | Hộ kinh doanh Tiệm Chay Mộc Lan Mười Bốn | 9900000024 |

## Bảng C — thông tin gõ kèm mỗi giấy

| Tệp | Loại giấy | Số giấy | Nơi cấp | Ngày cấp | Ngày hết hạn |
|---|---|---|---|---|---|
| `sellers/moclan_dang-ky-ho-kinh-doanh.pdf` | Giấy chứng nhận đăng ký hộ kinh doanh | MP-HKD-MOCLAN-2026 | Cơ quan đăng ký kinh doanh cấp xã (mô phỏng) | 22/10/2026 | (không có) |
| `sellers/sontra_dang-ky-doanh-nghiep.pdf` | Giấy chứng nhận đăng ký doanh nghiệp | MP-DN-SONTRA-2026 | Cơ quan đăng ký kinh doanh cấp tỉnh (mô phỏng) | 22/10/2026 | (không có) |
| `sellers/sontra_attp.pdf` | Giấy chứng nhận cơ sở đủ điều kiện ATTP | MP-ATTP-SONTRA-2026 | Cơ quan quản lý an toàn thực phẩm (mô phỏng) | 22/10/2026 | 21/10/2029 |
| `cases/sontra_attp_het-han.pdf` | Giấy chứng nhận cơ sở đủ điều kiện ATTP | MP-ATTP-SONTRA-2023 | Cơ quan quản lý an toàn thực phẩm (mô phỏng) | 30/06/2023 | 30/06/2026 |
| `cases/tc06_dang-ky-doanh-nghiep.pdf` | Giấy chứng nhận đăng ký doanh nghiệp | MP-DN-TC06-2026 | Cơ quan đăng ký kinh doanh cấp tỉnh (mô phỏng) | 21/11/2026 | (không có) |
| `cases/tc06_attp_sap-het-han.pdf` | Giấy chứng nhận cơ sở đủ điều kiện ATTP | MP-ATTP-TC06-2024 | Cơ quan quản lý an toàn thực phẩm (mô phỏng) | 15/01/2024 | 15/01/2027 |
| `cases/tc13_dang-ky-ho-kinh-doanh.pdf` | Giấy chứng nhận đăng ký hộ kinh doanh | MP-HKD-TC13-2026 | Cơ quan đăng ký kinh doanh cấp xã (mô phỏng) | 21/11/2026 | (không có) |
| `cases/tc14_dang-ky-ho-kinh-doanh.pdf` | Giấy chứng nhận đăng ký hộ kinh doanh | MP-HKD-TC14-2026 | Cơ quan đăng ký kinh doanh cấp xã (mô phỏng) | 21/11/2026 | (không có) |
| `cases/moclan_dang-ky-ho-kinh-doanh_sai-ten.pdf` | Giấy chứng nhận đăng ký hộ kinh doanh | MP-HKD-MOCLAN-2026 | Cơ quan đăng ký kinh doanh cấp xã (mô phỏng) | 21/11/2026 | (không có) |
| `cases/moclan_dang-ky-ho-kinh-doanh_sai-ma-so-thue.pdf` | Giấy chứng nhận đăng ký hộ kinh doanh | MP-HKD-MOCLAN-2026 | Cơ quan đăng ký kinh doanh cấp xã (mô phỏng) | 21/11/2026 | (không có) |
| `cases/moclan_dang-ky-ho-kinh-doanh_mo-khong-doc-duoc.pdf` | Giấy chứng nhận đăng ký hộ kinh doanh | MP-HKD-MOCLAN-2026 | Cơ quan đăng ký kinh doanh cấp xã (mô phỏng) | 21/11/2026 | (không có) |
| `cases/q01_tu-cong-bo.pdf` | Bản tự công bố sản phẩm | MP-TCB-Q01-2026 | Hộ kinh doanh Tiệm Chay Mộc Lan | 21/11/2026 | (không có) |
| `cases/q01_kiem-nghiem.pdf` | Phiếu kết quả kiểm nghiệm | MP-KN-Q01-2026 | Phòng kiểm nghiệm MP-LAB (mô phỏng) | 21/11/2026 | 31/12/2027 |
| `cases/q02_tu-cong-bo.pdf` | Bản tự công bố sản phẩm | MP-TCB-Q02-2026 | Công ty TNHH Thực phẩm Chay Sơn Trà (mô phỏng) | 21/11/2026 | (không có) |
| `cases/q02_kiem-nghiem.pdf` | Phiếu kết quả kiểm nghiệm | MP-KN-Q02-2026 | Phòng kiểm nghiệm MP-LAB (mô phỏng) | 21/11/2026 | 31/12/2027 |
| `cases/q03_tu-cong-bo.pdf` | Bản tự công bố sản phẩm | MP-TCB-Q03-2026 | Hộ kinh doanh Tiệm Chay Mộc Lan | 21/11/2026 | (không có) |
| `cases/q03_kiem-nghiem_het-han.pdf` | Phiếu kết quả kiểm nghiệm | MP-KN-Q03-2025 | Phòng kiểm nghiệm MP-LAB (mô phỏng) | 20/05/2025 | 20/05/2026 |
| `cases/q04_tu-cong-bo_khac-thanh-phan.pdf` | Bản tự công bố sản phẩm | MP-TCB-Q04-2026 | Công ty TNHH Thực phẩm Chay Sơn Trà (mô phỏng) | 21/11/2026 | (không có) |
| `cases/q04_kiem-nghiem.pdf` | Phiếu kết quả kiểm nghiệm | MP-KN-Q04-2026 | Phòng kiểm nghiệm MP-LAB (mô phỏng) | 21/11/2026 | 31/12/2027 |
| `cases/q07_tu-cong-bo.pdf` | Bản tự công bố sản phẩm | MP-TCB-Q07-2026 | Hộ kinh doanh Tiệm Chay Mộc Lan | 21/11/2026 | (không có) |
| `cases/q07_kiem-nghiem.pdf` | Phiếu kết quả kiểm nghiệm | MP-KN-Q07-2026 | Phòng kiểm nghiệm MP-LAB (mô phỏng) | 21/11/2026 | 31/12/2027 |

Mọi tệp khác: xem `manifest.csv`.

## Bảng D — sản phẩm mới

| Ô trong form | q01 | q02 | q03 | q04 | q07 |
|---|---|---|---|---|---|
| Ngành hàng | Gia vị và nước chấm | Đạm thực vật và thực phẩm khô | Bánh và đồ ăn vặt | Đồ uống | Bánh và đồ ăn vặt |
| Giá bán (đồng) | 38000 | 62000 | 55000 | 32000 | 65000 |
| Tên sản phẩm | Nước tương gừng ủ chum | Ruốc nấm đùi gà cay sả ớt | Bánh quy óc chó yến mạch | Sữa hạt sen hạnh nhân | Bánh bông lan mật ong |
| Thương hiệu | Mộc Lan | Sơn Trà | Mộc Lan | Sơn Trà | Mộc Lan |
| Nhà sản xuất | Cơ sở Tiệm Chay Mộc Lan (mô phỏng) | Công ty TNHH Thực phẩm Chay Sơn Trà (mô phỏng) | Cơ sở Tiệm Chay Mộc Lan (mô phỏng) | Công ty TNHH Thực phẩm Chay Sơn Trà (mô phỏng) | Cơ sở Tiệm Chay Mộc Lan (mô phỏng) |
| Xuất xứ | Việt Nam | Việt Nam | Việt Nam | Việt Nam | Việt Nam |
| Quy cách đóng gói | 300 ml | 150 g | 200 g | 330 ml | 250 g |
| Mã vạch | 2000000900018 | 2000000900025 | 2000000900032 | 2000000900049 | 2000000900070 |
| Loại chay | Thuần chay (Vegan) | Thuần chay (Vegan) | Thuần chay (Vegan) | Thuần chay (Vegan) | Chay |
| Thành phần | Nước, đậu nành (25%), muối, đường, lúa mì, gừng (3%) | Nấm đùi gà (65%), đường, nước tương (đậu nành, lúa mì), ớt, sả, dầu thực vật, muối | Bột mì, yến mạch (20%), đường mía, dầu dừa, hạt óc chó (12%), sữa yến mạch, bột nở | Nước, hạt sen (8%), hạnh nhân (5%), đường thốt nốt, muối | Bột mì, trứng gà (20%), sữa tươi, bơ sữa, đường, mật ong (5%), bột nở |
| Cảnh báo | Chứa đậu nành và lúa mì | Chứa đậu nành và lúa mì. Có thể chứa vết đậu phộng | Chứa lúa mì và hạt óc chó. Có thể chứa sữa và trứng | Chứa hạnh nhân | Chứa lúa mì, trứng và sữa. Có thể chứa vết đậu phộng |
| Bảo quản | Để nơi khô ráo, thoáng mát; đậy kín sau khi mở nắp | Bảo quản nơi khô ráo, tránh ánh nắng trực tiếp | Nơi khô ráo, thoáng mát, dùng trong 7 ngày sau khi mở gói | Bảo quản ở nhiệt độ thường; giữ lạnh sau khi mở và dùng trong 24 giờ | Nơi khô ráo, thoáng mát, tránh ánh nắng; dùng ngay sau khi mở gói |
| Trứng | Chưa rõ | Chưa rõ | Có thể chứa | Không có | Có |
| Sữa | Chưa rõ | Chưa rõ | Có thể chứa | Không có | Có |
| Mật ong | Chưa rõ | Chưa rõ | Chưa rõ | Không có | Có |
| Hành | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ |
| Tỏi | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ |
| Hẹ | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ |
| Kiệu | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ | Chưa rõ |
| Đậu phộng | Chưa rõ | Có thể chứa | Chưa rõ | Chưa rõ | Có thể chứa |
| Đậu nành | Có | Có | Chưa rõ | Chưa rõ | Chưa rõ |
| Gluten (lúa mì) | Có | Có | Có | Chưa rõ | Có |

Bảy mục đầu (Trứng đến Kiệu) bắt buộc phải khai; “Chưa rõ” vẫn nộp được.

## Các ca

Đã chạy bằng trình duyệt ngày 24/12/2026 (`docs/qa/QA_REPORT.md`).

| Ca | Tình huống | Tệp | Giá trị | Thao tác | Kết quả mong đợi |
|---|---|---|---|---|---|
| TC01 | Hộ kinh doanh hợp lệ | `sellers/moclan_dang-ky-ho-kinh-doanh.pdf` | Bảng A | Bán hàng → Trở thành người bán → điền Bảng A → chọn tệp, điền số giấy, nơi cấp, ngày cấp → Gửi hồ sơ. Nhân viên: Hồ sơ người bán → Xem → Mở tệp → gõ Nguồn đối chiếu → Hợp lệ → Cấp tất cả → Duyệt → ghi chú → Gửi quyết định | Cửa hàng Đang hoạt động, bán được 4 nhóm hàng |
| TC02 | Doanh nghiệp hợp lệ | `sellers/sontra_dang-ky-doanh-nghiep.pdf`, `sellers/sontra_attp.pdf` | Bảng B | Như TC01, chọn Loại hình Doanh nghiệp, nộp hai giấy, đánh dấu Hợp lệ cả hai | Cửa hàng Đang hoạt động; giấy ATTP hiện hạn 21/10/2029 |
| TC03 | Thiếu giấy đăng ký | không có | Bảng A, email `moclan.tc03@demo.example.com`, tên cửa hàng thêm “TC03” | Gửi hồ sơ không kèm tệp. Nhân viên mở hồ sơ | Hồ sơ vẫn gửi được. Trang duyệt ghi giấy đăng ký hộ kinh doanh “chưa nộp”, nút Duyệt bị khóa kèm lý do; chỉ Yêu cầu bổ sung hoặc Từ chối được |
| TC04 | Doanh nghiệp thiếu giấy ATTP | `sellers/sontra_dang-ky-doanh-nghiep.pdf` | Bảng B, email `sontra.tc04@demo.example.com`, tên cửa hàng thêm “TC04” | Chỉ nộp giấy đăng ký. Nhân viên đánh dấu Hợp lệ giấy đăng ký | Giấy ATTP “chưa nộp”; Duyệt bị khóa |
| TC05 | Giấy ATTP đã hết hạn | `cases/sontra_attp_het-han.pdf` và giấy đăng ký | Bảng B, email `sontra.tc05@demo.example.com`, tên cửa hàng thêm “TC05” | Nộp hai giấy, ngày hết hạn 30/06/2026. Nhân viên mở hồ sơ | Giấy ATTP “hết hạn”; Duyệt bị khóa dù đã đánh dấu Hợp lệ |
| TC06 | Giấy ATTP sắp hết hạn | `cases/tc06_dang-ky-doanh-nghiep.pdf`, `cases/tc06_attp_sap-het-han.pdf` | Bảng B và E | Nộp trước 15/01/2027 (sau đó dùng `--near-expiry`, xem README). Đánh dấu Hợp lệ cả hai, Cấp tất cả, Duyệt | Duyệt được. Khi giấy qua hạn, việc chạy định kỳ chuyển giấy sang Hết hạn và cửa hàng sang Tạm ngưng bán |
| TC07 | Tên trên giấy khác hồ sơ | `cases/moclan_dang-ky-ho-kinh-doanh_sai-ten.pdf` | Bảng A, email `moclan.tc07@demo.example.com`, tên cửa hàng thêm “TC07” | Nhân viên mở tệp, so tên “Hoa Mộc” với “Mộc Lan” → Không hợp lệ… → nhập lý do → Xác nhận không hợp lệ | Giấy “không hợp lệ”; Duyệt bị khóa; hướng dẫn yêu cầu người bán nộp giấy khác |
| TC08 | Mã số thuế khác hồ sơ | `cases/moclan_dang-ky-ho-kinh-doanh_sai-ma-so-thue.pdf` | Bảng A, email `moclan.tc08@demo.example.com`, tên cửa hàng thêm “TC08” | Như TC07, so mã 9900000099 với 9900000011 | Như TC07 |
| TC09 | Nhầm loại giấy | `products/p10_hoa-don-nguon-hang.pdf` | Bảng A, email `moclan.tc09@demo.example.com`, tên cửa hàng thêm “TC09” | Nộp hóa đơn vào ô giấy đăng ký hộ kinh doanh. Nhân viên mở tệp | Hệ thống không tự nhận ra loại giấy: nhân viên đánh dấu Không hợp lệ, lý do “nhầm loại giấy” |
| TC10 | Bản quét không đọc được | `cases/moclan_dang-ky-ho-kinh-doanh_mo-khong-doc-duoc.png` | Bảng A, email `moclan.tc10@demo.example.com`, tên cửa hàng thêm “TC10” | Nhân viên mở tệp | Không đọc được chữ → Không hợp lệ → Yêu cầu bổ sung |
| TC11 | Loại tệp không hỗ trợ | `cases/moclan_dang-ky-ho-kinh-doanh_khong-ho-tro.gif` | Bảng A, email `moclan.tc11@demo.example.com`, tên cửa hàng thêm “TC11” | Trong hộp chọn tệp, đổi sang “Tất cả tệp” rồi chọn tệp GIF, Gửi hồ sơ | Báo “Chỉ nhận tệp PDF, JPG, PNG hoặc WEBP.”; chưa tạo tài khoản, dữ liệu đã gõ còn nguyên |
| TC12 | Tệp quá dung lượng | `var/demo-documents/moclan_dang-ky-ho-kinh-doanh_qua-dung-luong.png` (tạo bằng `--oversize`) | như TC11, đổi “TC11” thành “TC12” | Chọn tệp, Gửi hồ sơ | Báo tệp quá lớn (tối đa 10 MB); chưa tạo tài khoản, dữ liệu đã gõ còn nguyên |
| TC13 | Chỉ cấp một phần nhóm hàng | `cases/tc13_dang-ky-ho-kinh-doanh.pdf` | Bảng A và E | Đánh dấu giấy Hợp lệ. Chọn Từ chối ở “Bánh và đồ ăn vặt”, Cấp ba nhóm còn lại → Duyệt | Cửa hàng hoạt động; ô Ngành hàng khi thêm sản phẩm không có “Bánh và đồ ăn vặt” |
| TC14 | Yêu cầu bổ sung, nộp lại, duyệt | lần đầu không tệp; lần sau `cases/tc14_dang-ky-ho-kinh-doanh.pdf` | Bảng A và E | Đăng ký không kèm giấy. Nhân viên Yêu cầu bổ sung. Người bán đăng nhập → Tổng quan → đọc lý do → **Nộp hồ sơ bổ sung** → gõ lại số CCCD, chọn tệp → Gửi hồ sơ bổ sung. Nhân viên mở vòng 2 → Hợp lệ → Cấp tất cả → Duyệt | Vòng 1 “Cần bổ sung”, vòng 2 “Đã duyệt”, cửa hàng Đang hoạt động |
| TC15 | Từ chối hồ sơ | tài khoản của TC07 | — | Chọn Từ chối, nhập ghi chú, Gửi quyết định | Người bán thấy hồ sơ bị từ chối và lý do; cửa hàng chưa bán được; vẫn nộp được hồ sơ mới |
| TC16 | Sản phẩm thiếu phiếu kiểm nghiệm | `cases/q02_tu-cong-bo.pdf`, nhãn `ocr-labels/q02_front.png`, `q02_ingredients.png` | cửa hàng Sơn Trà (TC02), Bảng D cột q02 | Thêm sản phẩm → tải hai ảnh nhãn → gắn bản tự công bố → Nộp duyệt. Nhân viên mở phiên bản | Nộp được, có cảnh báo còn thiếu. Phiếu kiểm nghiệm “chưa nộp”, Duyệt bị khóa. Cần bổ sung → người bán mở sản phẩm → **Tạo phiên bản để bổ sung** → tải `cases/q02_kiem-nghiem.pdf` → Nộp duyệt → duyệt được |
| TC17 | Phiếu kiểm nghiệm hết hạn | `cases/q03_tu-cong-bo.pdf`, `cases/q03_kiem-nghiem_het-han.pdf`, nhãn q03 | cửa hàng Mộc Lan (TC01), Bảng D cột q03 | Như TC16, nộp cả hai giấy | Phiếu kiểm nghiệm “hết hạn” 20/05/2026; Duyệt bị khóa |
| TC18 | Thành phần trên bản công bố khác nhãn | `cases/q04_tu-cong-bo_khac-thanh-phan.pdf`, `cases/q04_kiem-nghiem.pdf`, nhãn q04 | cửa hàng Sơn Trà (TC02), Bảng D cột q04 | Nhân viên mở bản tự công bố, so với ảnh nhãn | Bản công bố có “sữa bột”, nhãn không có → Không hợp lệ, lý do “thành phần khác nhãn” (nhân viên phải tự đọc: hệ thống chỉ đọc ảnh nhãn) |
| TC19 | Khai thuần chay nhưng nhãn có sữa | `cases/q07_tu-cong-bo.pdf`, `cases/q07_kiem-nghiem.pdf`, nhãn q07 | cửa hàng Mộc Lan (TC01), Bảng D cột q07 nhưng chọn Thuần chay, khai Trứng, Sữa, Mật ong “Không có” | Nộp duyệt. Nhân viên mở phiên bản | Cảnh báo “Nhãn có dấu hiệu mâu thuẫn” ở Trứng, Sữa, Mật ong → Từ chối hoặc Yêu cầu bổ sung. (Sản phẩm demo p41 cũng là ca này, đang chờ duyệt sau khi nạp demo.) |
