# Giấy tờ mô phỏng

**Tất cả là dữ liệu mô phỏng, không có giá trị pháp lý.** Mỗi trang có dòng chữ chéo "DỮ LIỆU MÔ PHỎNG" và chân trang
"Không có giá trị pháp lý". Không có quốc huy, quốc hiệu, con dấu, chữ ký, logo chứng nhận, công ty, phòng kiểm nghiệm hay số
định danh thật. Số giấy bắt đầu bằng `MP-`, mã số thuế dạng `99000000xx`, số định danh toàn số 0 ở đầu.

| Thư mục / tệp | Nội dung |
|---|---|
| `sellers/` | Giấy đăng ký và giấy ATTP của 5 nhà bán demo, cộng 2 nhà bán chưa nạp (`moclan`, `sontra`) để đăng ký bằng tay |
| `products/` | Bản tự công bố và phiếu kiểm nghiệm của 42 sản phẩm, cộng ví dụ cho các loại còn lại |
| `cases/` | Giấy tờ cho 10 sản phẩm mới (`q01`–`q10`) và các giấy cố ý sai |
| `manifest.csv` | Mỗi tệp một dòng: loại, chủ, số, nơi cấp, ngày, kết quả kiểm tra mong đợi, lý do |
| `TEST_CASES.md` | Các ca kiểm thử: tệp dùng, giá trị cần gõ, thao tác, kết quả mong đợi |

Mỗi giấy có một bản PDF và một bản PNG. Tạo lại (hạt giống cố định, chạy lại ra đúng các tệp này với cùng phông chữ và phiên bản Pillow):

```powershell
.venv\Scripts\python -m scripts.demo_documents
```

Tệp vượt 10 MB không lưu trong git; tạo vào `var/demo-documents/`:

```powershell
.venv\Scripts\python -m scripts.demo_documents --oversize
```

## Ngày tháng

- **Tệp trong thư mục này** dùng ngày cố định. Bản "hợp lệ" cấp ngày 22/10/2026 hoặc 21/11/2026; loại có hạn thì hết hạn từ
  31/12/2027 trở đi, nên vẫn hợp lệ suốt năm 2027.
- **`scripts/load_demo_data.py`** vẽ lại cùng các giấy đó với ngày tính từ hôm nạp: cấp trước 60 ngày, hết hạn sau 365 ngày
  (giấy ATTP của `hatsen` sau 10 ngày, để trình diễn tạm dừng bán). Ngày in trên giấy luôn trùng ngày gửi lên hệ thống.
- **"Sắp hết hạn"** (`cases/sontra_attp_sap-het-han`) hết hạn 15/01/2027. Sau ngày đó, tạo bản mới hết hạn sau 10 ngày:

```powershell
.venv\Scripts\python -m scripts.demo_documents --near-expiry 10
```

## Nguồn biểu mẫu (tra cứu ngày 23/12/2026)

| Giấy | Căn cứ | Nguồn đã đọc | Mức xác nhận |
|---|---|---|---|
| Đăng ký hộ kinh doanh | Mẫu số 7, Phụ lục II, Thông tư 68/2025/TT-BTC (01/7/2025) | [Bản chép Phụ lục II](https://docs.google.com/document/d/18i9-4mHosm8fvGzebLzkf7PtOmRuiumF2be3RJVLJIs/export?format=pdf) | Đã đọc đủ các mục. Bỏ giới tính, ngày sinh, dân tộc, nơi thường trú để không tạo hồ sơ cá nhân giả đầy đủ |
| Đăng ký doanh nghiệp (TNHH một thành viên) | Mẫu số 38, Phụ lục I, Thông tư 68/2025/TT-BTC | [LuatVietnam](https://luatvietnam.vn/bieu-mau/mau-giay-chung-nhan-dang-ky-cong-ty-tnhh-mot-thanh-vien-571-103409-article.html), [lawfirm.vn](https://lawfirm.vn/bieu-mau/giay-chung-nhan-dang-ky-doanh-nghiep-cong-ty-tnhh-mot-thanh-vien/) | Hai bản chép giống nhau. Cũng bỏ các mục cá nhân như trên |
| Sửa đổi hai mẫu trên | [Thông tư 121/2026/TT-BTC](https://cdn.thuvienphapluat.vn/uploads/Hoidapphapluat/2026/TTTT/260824/Th%C3%B4ng-t%C6%B0-121-2026-TT-BTC.pdf) (8/2026), [trang Chính phủ](https://vanban.chinhphu.vn/?pageid=27160&docid=219269) | Đã đọc Điều 1 | Chỉ thay mẫu 1–5, 10, 12, 27, 30 và bỏ mẫu 11 của Phụ lục I, nên mẫu 38 và mẫu 7 hộ kinh doanh không đổi. Ngày hiệu lực: các nguồn ghi 21/8 hoặc 24/8/2026, **chưa xác nhận** |
| Cơ sở đủ điều kiện ATTP | Mẫu 05a, Thông tư 43/2018/TT-BCT (15/11/2018); hiệu lực 3 năm (Điều 7) | [Luật Minh Khuê](https://luatminhkhue.vn/van-ban/thong-tu-43-2018-tt-bct.aspx) | Đã đọc mẫu của ngành Công Thương. Ngành Y tế và Nông nghiệp có mẫu riêng, **chưa đối chiếu** |
| Bản tự công bố sản phẩm | Mẫu số 01, Phụ lục I, Nghị định 15/2018/NĐ-CP (02/2/2018) | [VNRAS](https://vnras.com/phu-luc-nghi-dinh-15-2018-nd-cp-chi-tiet-luat-toan-thuc-pham/) | Đã đọc đủ mục I–IV |
| Giấy tiếp nhận đăng ký bản công bố | Mẫu số 03, Phụ lục I, Nghị định 15/2018/NĐ-CP | như trên | Đã đọc đủ |
| Phiếu kết quả kiểm nghiệm | Điều 5, Nghị định 15/2018: trong 12 tháng tính đến ngày nộp, phòng được chỉ định hoặc đạt ISO 17025 | [Thư viện Pháp luật](https://thuvienphapluat.vn/van-ban/the-thao-y-te/nghi-dinh-15-2018-nd-cp-huong-dan-luat-an-toan-thuc-pham-341254.aspx) (đoạn trích) | Nghị định **không có mẫu phiếu**; các cột là cách trình bày thường gặp. Chỉ tiêu, giới hạn và kết quả đều bịa |
| Hóa đơn, ủy quyền phân phối | — | — | **Không theo mẫu nhà nước nào**; chỉ gồm thông tin sàn cần đối chiếu |
| Chứng nhận chay, Halal, FSSC 22000 | — | — | Do tổ chức tư nhân cấp, mỗi nơi một mẫu; **chưa xác nhận** trường bắt buộc nào |

**Nghị định 46/2026/NĐ-CP đang tạm ngưng:** đã kiểm tra, đúng. Nghị quyết 09/2026/NQ-CP (04/02/2026) ngưng đến hết 15/4/2026, rồi
Nghị quyết 15/2026/NQ-CP (06/4/2026) kéo dài đến khi Luật An toàn thực phẩm (sửa đổi) có hiệu lực; trong thời gian đó vẫn áp dụng
Nghị định 15/2018/NĐ-CP. Nguồn: [Cổng phổ biến pháp luật Thái Nguyên](https://pbgdplthainguyen.gov.vn/news/gioi-thieu-noi-dung-van-ban-phap-luat-moi/chinh-phu-tam-ngung-hieu-luc-nghi-dinh-46-2026-nd-cp-tiep-tuc-ap-dung-nghi-dinh-15-2018-nd-cp-trong-quan-ly-an-toan-thuc-pham-1722.html),
[Báo Nhân Dân](https://nhandan.vn/tiep-tuc-tam-ngung-ap-dung-nghi-dinh-so-462026nd-cp-ve-an-toan-thuc-pham-post954080.html). Luật sửa đổi đã
có hiệu lực hay chưa: **chưa xác nhận**.

**Khác quy định thật.** Ngày hết hạn trên phiếu kiểm nghiệm là quy ước của sàn demo (mọi giấy loại này phải có ngày hết hạn), dài hơn
mốc 12 tháng của Nghị định 15/2018 để tệp dùng được hết năm 2027. Đây không phải tư vấn pháp lý.
