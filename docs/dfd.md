# DFD Level 0, 1, 2 and flow dictionary (Vietnamese)

> Source: Google Doc "Copy of Sàn TMDT cho việc ăn chay", tab "DFD — Level 0, 1, 2", exported 2026-12-14. Do not edit here; the Doc is the master.

## DFD — SÀN TMĐT THỰC PHẨM CHAY

### Level 0 · Level 1 · Level 2 · Bảng cân bằng luồng

## 1. Phạm vi và cách đọc

Ranh giới là phần mềm sàn. E1–E7 trao đổi dữ liệu với sàn. E3–E5 thuộc tổ chức vận hành và vẫn là tác nhân ngoài ranh giới phần mềm. E3 xét hồ sơ nhà bán và quyết định duyệt từng phiên bản sản phẩm. E6/E7 là đối tác thanh toán và giao hàng, có thể được mô phỏng trong đồ án.

Phạm vi giữ theo Yêu cầu IS và In/Out Scope của tài liệu này. Sàn tìm được bằng từ khóa và ảnh theo Tab 9. OCR hỗ trợ đối chiếu khai báo và ảnh nhãn. Từ bản web “Phương án và DFD sàn thực phẩm chay”, bộ này tham khảo cách tách lô/tồn, xử lý phản hồi độc lập và theo dõi hoàn tiền.

Theo ký hiệu Gane & Sarson, ô chữ nhật là tác nhân, ô bo góc có mã là tiến trình, ô hở cạnh phải là kho. Mũi tên mang dữ liệu theo chiều ghi trên hình. Ô cùng mã E hoặc D là cùng một tác nhân hoặc kho logic. Một mũi tên có thể ghi nhiều mã nếu các luồng cùng chiều và cùng hai đầu mút.

Mã F chỉ luồng qua ranh giới của sàn. Hậu tố chia nhóm F thành các luồng cụ thể. R và W lần lượt là dữ liệu đọc và ghi kho. I là luồng giữa các tiến trình con trong cùng sơ đồ. Số tiến trình và vị trí các hàng dùng để tra cứu. Mỗi hàng xử lý dữ liệu của nghiệp vụ tương ứng khi có yêu cầu hoặc bản ghi cần xử lý.

## 2. Context Diagram / Level 0

Level 0 có một tiến trình 0, 7 tác nhân và 14 nhóm luồng F01–F14. F01 có ảnh truy vấn. F03/F04 có dữ liệu và kết quả cập nhật giá/lô. F10 trả kết quả quản trị cùng báo cáo. F13 gồm dữ liệu báo phí và các yêu cầu liên quan vận đơn theo trạng thái.

## 3. Các kho dữ liệu dùng chung



|  |  |  |
| :-: | :-: | :-: |
| **Mã và tên kho** | **Dữ liệu lưu** | **Tiến trình ghi và đọc** |
| D1 · Tài khoản và nhà bán | Tài khoản, liên hệ, địa chỉ và hồ sơ nhà bán; tài liệu của nhà bán và trạng thái quyền bán. Ánh xạ quyền truy cập nằm ở D6. | Ghi 1.0, 7.0Đọc 1.0, 2.0, 3.0, 4.0, 6.0, 7.0 |
| D2 · Sản phẩm và bằng chứng | Phiên bản sản phẩm, khai báo, OCR, ảnh nhãn, bằng chứng, giá, quyết định duyệt và trạng thái công bố. Đặc trưng ảnh tìm kiếm lấy từ dữ liệu danh mục. | Ghi 2.0, 6.0, 7.0Đọc 2.0, 3.0, 4.0, 6.0, 7.0 |
| D3 · Giỏ hàng và đơn hàng | Giỏ, phiên báo giá, đơn theo shop, giá/phí đã chốt, tham chiếu lô, trạng thái đơn và dữ liệu yêu cầu giao nhận. | Ghi 4.0Đọc 2.0, 4.0, 5.0, 6.0, 7.0 |
| D4 · Thanh toán và giao nhận | Yêu cầu và phản hồi thanh toán, hoàn tiền, báo phí và vận chuyển, cùng mã tham chiếu, đối chiếu và nguồn xác nhận. | Ghi 5.0Đọc 4.0, 5.0, 6.0, 7.0 |
| D5 · Đánh giá và vụ việc | Đánh giá, phản ánh, bằng chứng, giải trình, hồ sơ đề nghị hoàn và quyết định có thẩm quyền. | Ghi 4.0, 6.0, 7.0Đọc 2.0, 3.0, 4.0, 5.0, 6.0, 7.0 |
| D6 · Quyền và quy tắc | Vai trò và quyền, loại giấy tờ, quy tắc phân loại chay, duyệt, đặt/hủy đơn, hỗ trợ và cấu hình đối tác. | Ghi 7.0Đọc 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0 |
| D7 · Nhật ký nghiệp vụ | Nhật ký người thực hiện, thời điểm, đối tượng, phiên bản, thay đổi và lý do. Người dùng thông thường không sửa/xóa lịch sử. | Ghi 1.0, 2.0, 4.0, 5.0, 6.0, 7.0Đọc 1.0, 2.0, 7.0 |
| D8 · Lô hàng và số lượng | Mã lô, hạn dùng, lượng vật lý, lượng đang giữ theo đơn và trạng thái khóa. Đơn ở D3 tham chiếu lô và phần giữ tương ứng. | Ghi 2.0, 4.0, 6.0Đọc 2.0, 3.0, 4.0, 6.0, 7.0 |



D2 giữ phiên bản và căn cứ kiểm duyệt. D8 giữ lô và lượng. Chỉ lượng còn hạn, được phép bán và chưa giữ cho đơn khác mới khả dụng. D3 lưu thông tin đã chốt của đơn để thay đổi giá hoặc nhãn sau đó không làm đổi nội dung đơn cũ. Kho trong DFD được xác định theo dữ liệu nghiệp vụ.

## 4.1. Level 1 — 1.0 Quản lý tài khoản và xét nhà bán

1.1 tiếp nhận và trả kết quả tài khoản E1. 1.2 xử lý hồ sơ E2 và lưu hồ sơ chờ trước khi gửi E3. Khi E3 trả quyết định, 1.3 lấy hồ sơ đã lưu để xét đúng phiên bản và trả kết quả cho E2.

## 4.2. Level 1 — 2.0 Quản lý và duyệt sản phẩm

Hồ sơ, OCR, đối chiếu và quyết định được liên kết theo phiên bản. Nhánh 2.5 nhận cập nhật giá/lô riêng và giữ các bằng chứng duyệt thuộc D2. D8 lưu lượng và hạn dùng.

## 4.3. Level 1 — 3.0 Tìm và cung cấp thông tin sản phẩm

Từ khóa và ảnh tạo tập ứng viên chung. Tiến trình đọc quyền bán, phiên bản, quy tắc, đánh giá được công khai và lượng khả dụng trước khi trả kết quả.

## 4.4. Level 1 — 4.0 Quản lý giỏ hàng và đơn hàng

Giỏ và phiên phí được lưu riêng với đơn đã xác nhận. Xác nhận của khách, phản hồi shop, yêu cầu hủy và kết quả giao dịch đến vào những thời điểm khác nhau. D3 giữ trạng thái đơn để từng nghiệp vụ có thể xử lý độc lập.

## 4.5. Level 1 — 5.0 Đối soát thanh toán và giao nhận

Yêu cầu được lập từ dữ liệu lưu và ghi vào D4 trước khi gửi. Kết quả của E6 và E7 được xử lý riêng, tham chiếu yêu cầu gốc và lưu trạng thái có căn cứ. 4.5 đọc kết quả này để đồng bộ trạng thái đơn.

## 4.6. Level 1 — 6.0 Xử lý đánh giá và phản ánh

Hồ sơ được lưu ngay khi tiếp nhận. Sau đó giải trình, quyết định xử lý và kết quả hoàn có thể đến riêng. Tiến trình áp quyết định đọc lại bằng chứng và quyền, tiến trình thông báo đọc kết quả mới nhất.

## 4.7. Level 1 — 7.0 Quản trị và tổng hợp báo cáo

Cấu hình, quyết định quản lý và báo cáo là ba nghiệp vụ độc lập. Báo cáo lấy dữ liệu nguồn theo quyền và kỳ, kể cả lúc không có thao tác thay quyền hoặc xử lý vụ việc.

## 5.1. Level 2 — Phân rã 1.0

1.1 · Xử lý tài khoản người mua. Kiểm tra danh tính hoặc quyền sở hữu, thông tin và địa chỉ. Lưu cập nhật hợp lệ rồi trả kết quả hoặc lỗi cho E1.

1.2 · Lập hồ sơ xét nhà bán. Kiểm tra trường bắt buộc và phiên bản. Lưu hồ sơ chờ vào D1, ghép lịch sử hoặc cảnh báo để E3 xem.

1.3 · Ghi nhận quyết định nhà bán. Nhận quyết định độc lập từ E3. Đọc lại hồ sơ chờ và quyền hiện hành, đối chiếu đúng phiên bản rồi lưu trạng thái, ghi dấu vết và trả kết quả cho E2.

Dữ liệu F01a của người mua được xử lý và trả về tại 1.1. 1.2 nhận riêng F03a từ nhà bán. 1.3 nhận F05a từ E3 và đọc hồ sơ đã lưu ở D1 khi quyết định đến sau. Hai nghiệp vụ có thể dùng chung kho D1 nhưng chỉ đọc đúng loại hồ sơ.

## 5.2. Level 2 — Phân rã 2.0 · Tờ 1/2

2.1 · Tiếp nhận phiên bản sản phẩm. Kiểm tra chủ sở hữu, quyền bán và phiên bản. Gắn ảnh gốc và khai báo độc lập vào đúng hồ sơ.

2.2 · Trích thông tin trên nhãn. Đọc chữ/mã và lưu tham chiếu vùng ảnh. Trường thiếu hoặc không đọc được giữ trạng thái chưa rõ.

2.3 · Đối chiếu và lưu hồ sơ chờ. Đối chiếu khai báo với nhãn và quy tắc. Lưu hồ sơ chờ kèm cờ mâu thuẫn, lịch sử và bằng chứng trước khi chuyển dữ liệu để E3 xem.

I21 · 2.1 → 2.2 · Ảnh và phiên bản khai báo. Ảnh gốc, khai báo độc lập, mã phiên bản và ngữ cảnh shop.

I22 · 2.2 → 2.3 · Dữ liệu OCR và khai báo. Vùng chứng cứ, trường đọc được hoặc chưa rõ, khai báo và mã phiên bản.

## 5.2. Level 2 — Phân rã 2.0 · Tờ 2/2

2.4 · Áp dụng quyết định sản phẩm. Đọc lại hồ sơ chờ, quyền duyệt và trạng thái shop khi E3 gửi quyết định. Chỉ công bố phiên bản có hiệu lực, ghi lại lý do và trả kết quả cho E2.

2.5 · Cập nhật giá và lô hàng. Xử lý cập nhật giá/lô theo quyền và chủ sở hữu. Giữ nguyên phần đang được giữ theo đơn, đồng thời bảo toàn quyết định kiểm duyệt. Thay đổi nhãn hoặc thành phần dùng nhánh hồ sơ phiên bản.

## 5.3. Level 2 — Phân rã 3.0

3.1 · Chuẩn hóa truy vấn tìm kiếm. Chuẩn hóa từ khóa hoặc lấy mã, chữ và đặc trưng từ ảnh. Giữ điều kiện ăn chay và mã yêu cầu xem chi tiết.

3.2 · Truy xuất ứng viên. Đối chiếu mã, chữ hoặc đặc trưng ảnh với danh mục và xếp hạng theo tín hiệu nhận diện.

3.3 · Lọc và trình bày kết quả. Đọc trạng thái shop, phiên bản và lô đang có hiệu lực. Thành phần chưa rõ không vượt bộ lọc loại trừ. Phân biệt kết quả khớp định danh và kết quả chỉ giống hình.

I31 · 3.1 → 3.2 · Truy vấn đã chuẩn hóa. Từ khóa hoặc tín hiệu mã/chữ/đặc trưng ảnh, bộ lọc và yêu cầu xem chi tiết.

I32 · 3.2 → 3.3 · Ứng viên và tín hiệu nhận diện. Ứng viên, mức khớp định danh hoặc hình ảnh và bộ lọc cần áp dụng.

## 5.4. Level 2 — Phân rã 4.0 · Tờ 1/3

4.1 · Cập nhật giỏ và lập báo giá. Kiểm quyền và điều kiện giỏ. Lưu phiên báo giá theo đúng giỏ và địa chỉ, gồm dữ liệu cần báo phí khi chưa có kết quả. Giỏ chưa giữ hàng.

4.2 · Xác nhận và ghi đơn. Đọc lại giỏ, báo phí, giá, quyền bán, hạn và lượng khả dụng. Khi khách chấp thuận tổng tiền và dữ liệu vẫn hợp lệ, ghi đơn theo shop cùng việc giữ lượng trong một giao dịch nhất quán. Dùng mã thao tác để tránh tạo đơn trùng.

## 5.4. Level 2 — Phân rã 4.0 · Tờ 2/3

4.3 · Ghi nhận phản hồi nhà bán. Đối chiếu quyền shop và trạng thái đơn trước khi áp dụng xác nhận hoặc lý do từ chối. Ghi yêu cầu giao đủ điều kiện hoặc căn cứ xem xét hủy vào D3.

4.4 · Xử lý yêu cầu hủy đơn. Đọc chủ đơn, căn cứ hủy, chính sách, trạng thái thu và bàn giao. Nếu còn cần xác nhận hủy từ đối tác, lưu yêu cầu chờ và giữ lượng. Khi hủy đủ điều kiện, giải phóng lượng đúng một lần và mở hồ sơ xem xét hoàn nếu đã thu tiền.

## 5.4. Level 2 — Phân rã 4.0 · Tờ 3/3

4.5 · Cập nhật và tra cứu tiến trình đơn. Đọc đơn, hồ sơ hoàn và các kết quả đối tác đã đối chiếu. Ghi chuyển trạng thái hợp lệ, tính lại lượng giữ khi có bàn giao hoặc hủy hợp lệ. Nếu xác nhận thu đến sau hủy, giữ trạng thái đơn đã hủy và ghi hồ sơ hoàn cần quyết định, chống ghi lặp theo mã khoản thu.

## 5.5. Level 2 — Phân rã 5.0 · Tờ 1/2

5.1 · Chuẩn bị yêu cầu đối tác. Đọc phiên báo giá, đơn, yêu cầu giao và khoản hoàn đã duyệt. Đối chiếu khoản thực thu và số đã/đang hoàn. Lưu yêu cầu với mã tham chiếu và số tiền dự kiến.

5.2 · Gửi yêu cầu đối tác. Đọc yêu cầu đã lưu, kiểm tra trạng thái và kênh kết nối. Gửi tới E6 hoặc E7 theo loại yêu cầu, dùng lại khóa chống trùng khi gửi lại. Ghi nhận trạng thái gửi riêng với kết quả đối tác.

## 5.5. Level 2 — Phân rã 5.0 · Tờ 2/2

5.3 · Đối soát thanh toán và hoàn. Xác minh nguồn, mã, số tiền và kết quả hiện hành. Ghi nhận trạng thái chờ, thành công, thất bại hoặc cần kiểm tra theo bằng chứng nhận được. Phản hồi trùng không ghi thu hoặc hoàn lần hai.

5.4 · Đối soát phí và vận chuyển. Ghép đúng phiên báo phí hoặc vận đơn. Kiểm tra trạng thái, thời điểm và mã nguồn trước khi cập nhật. Phí của phiên báo giá cũ không dùng cho giỏ hoặc địa chỉ đã đổi.

## 5.6. Level 2 — Phân rã 6.0 · Tờ 1/2

6.1 · Tiếp nhận đánh giá và phản ánh. Kiểm chủ đơn hoặc mã hồ sơ theo quyền. Đánh giá chỉ nhận từ đơn hoàn tất. Phản ánh gắn đơn và bằng chứng được lưu để nhân viên xử lý tiếp.

6.2 · Tập hợp bằng chứng vụ việc. Đọc hồ sơ, đơn/lô và kết quả thanh toán theo quyền. Ghép giải trình E2 với đúng vụ việc và shop, lưu lại rồi chuyển hồ sơ cần xét cho E4 và yêu cầu giải trình cho E2 khi có căn cứ trong hồ sơ.

## 5.6. Level 2 — Phân rã 6.0 · Tờ 2/2

6.3 · Áp dụng quyết định hỗ trợ. Nhận E4 độc lập từ phiên tiếp nhận. Đọc hồ sơ, bằng chứng, lô, quyền và khoản thực thu/đã hoàn hiện hành. Quyết định đúng quyền được lưu, đề xuất vượt thẩm quyền chờ E5. Hạn chế bán ghi đúng sản phẩm (ẩn sản phẩm) hoặc lô được xác minh.

6.4 · Trả kết quả và tiến trình hỗ trợ. Đọc vụ việc và kết quả hoàn đã đối chiếu. Kiểm người nhận rồi trả đúng phần được phép xem cho người mua và nhà bán. Dữ liệu kết quả hoàn dựa vào trạng thái tiền tại D4.

## 5.7. Level 2 — Phân rã 7.0 · Tờ 1/2

7.1 · Cập nhật quyền và cấu hình. Kiểm thẩm quyền hiện hành, cập nhật đúng phiên bản cấu hình và lưu lý do thay đổi.

7.2 · Áp dụng quyết định quản lý. Đọc trực tiếp quyền, hồ sơ nhà bán, sản phẩm, số tiền và vụ việc liên quan. Kiểm căn cứ và thẩm quyền trước khi ghi quyết định. Mở lại quyền bán cần hồ sơ còn hiệu lực.

## 5.7. Level 2 — Phân rã 7.0 · Tờ 2/2

7.3 · Tổng hợp báo cáo và cảnh báo. Đọc dữ liệu nguồn trực tiếp theo kỳ và quyền. Tách tiền hàng, phí, hủy và hoàn. Tính giao đúng hẹn trên dữ liệu có đủ mốc hẹn và mốc thực giao, đồng thời ghi rõ mẫu số. Cảnh báo dựa trên hồ sơ hoặc lô cần rà soát.

## 6. Bảng cân bằng giữa các cấp

### 6.1. Level 0 và Level 1



|  |  |  |
| :-: | :-: | :-: |
| **Nhóm và chiều tại Level 0** | **Nhánh tại Level 1** | **Dữ liệu tổng hợp** |
| F01 · E1 → 0 | F01a · E1 → 1.0F01b · E1 → 3.0F01c1 · E1 → 4.0F01c2 · E1 → 4.0F01c3 · E1 → 4.0F01c4 · E1 → 4.0F01d · E1 → 6.0 | Tài khoản và địa chỉ, chữ hoặc ảnh, bộ lọc, giỏ và báo giá, đặt/tra cứu/hủy đơn, đánh giá và phản ánh. |
| F02 · 0 → E1 | F02a · 1.0 → E1F02b · 3.0 → E1F02c1 · 4.0 → E1F02c2 · 4.0 → E1F02c3 · 4.0 → E1F02c4 · 4.0 → E1F02d1 · 5.0 → E1F02d2 · 5.0 → E1F02f · 6.0 → E1F02e · 6.0 → E1 | Kết quả tài khoản, thông tin hàng, giá/phí, kết quả đơn/hủy, trạng thái giao dịch và kết quả tiếp nhận hoặc xử lý sau bán. |
| F03 · E2 → 0 | F03a · E2 → 1.0F03b · E2 → 2.0F03e · E2 → 2.0F03c · E2 → 4.0F03d · E2 → 6.0 | Hồ sơ nhà bán, khai báo và ảnh nhãn, giá/lô, xác nhận hoặc từ chối đơn, giải trình. |
| F04 · 0 → E2 | F04g · 1.0 → E2F04a · 1.0 → E2F04h · 2.0 → E2F04b · 2.0 → E2F04f · 2.0 → E2F04c · 4.0 → E2F04d · 6.0 → E2F04e · 6.0 → E2 | Kết quả tiếp nhận và xét hồ sơ, cập nhật giá/lô, đơn của shop, yêu cầu giải trình và kết quả xử lý. |
| F05 · E3 → 0 | F05a · E3 → 1.0F05b · E3 → 2.0 | Quyết định xét nhà bán hoặc sản phẩm, mã phiên bản và lý do. |
| F06 · 0 → E3 | F06a · 1.0 → E3F06b · 2.0 → E3 | Hồ sơ nhà bán hoặc sản phẩm, bằng chứng, cờ đối chiếu và dữ liệu rà soát. |
| F07 · E4 → 0 | F07 · E4 → 6.0 | Kết quả xác minh và quyết định hoặc đề xuất xử lý. |
| F08 · 0 → E4 | F08 · 6.0 → E4 | Hồ sơ vụ việc, đơn/lô, bằng chứng, giải trình và dữ liệu giao dịch. |
| F09 · E5 → 0 | F09a · E5 → 7.0F09b · E5 → 7.0F09c · E5 → 7.0 | Quyền, cấu hình, quyết định quản lý và điều kiện báo cáo. |
| F10 · 0 → E5 | F10a · 7.0 → E5F10b · 7.0 → E5F10 · 7.0 → E5 | Kết quả cấu hình/quyết định, báo cáo, cảnh báo và lịch sử. |
| F11 · 0 → E6 | F11 · 5.0 → E6 | Mã tham chiếu và dữ liệu yêu cầu khởi tạo/tra cứu thanh toán hoặc hoàn. |
| F12 · E6 → 0 | F12 · E6 → 5.0 | Mã tham chiếu, nguồn, số tiền, thời điểm và trạng thái thanh toán hoặc hoàn. |
| F13 · 0 → E7 | F13 · 5.0 → E7 | Yêu cầu báo phí hoặc tạo/hủy/tra cứu vận đơn, kèm dữ liệu cần cho giao nhận. |
| F14 · E7 → 0 | F14 · E7 → 5.0 | Mã phiên phí hoặc vận đơn, phí, thời điểm, trạng thái giao hoặc hủy và lý do ngoại lệ. |



### 6.2. Level 1 và Level 2



|  |  |  |
| :-: | :-: | :-: |
| **Tiến trình cha** | **Luồng qua ranh giới cha** | **Tiến trình con** |
| 1.0 · Quản lý tài khoản và xét nhà bán | 10 vào, 9 ra | 1.1, 1.2, 1.3 |
| 2.0 · Quản lý và duyệt sản phẩm | 16 vào, 10 ra | 2.1, 2.2, 2.3, 2.4, 2.5 |
| 3.0 · Tìm và cung cấp thông tin sản phẩm | 7 vào, 1 ra | 3.1, 3.2, 3.3 |
| 4.0 · Quản lý giỏ hàng và đơn hàng | 33 vào, 19 ra | 4.1, 4.2, 4.3, 4.4, 4.5 |
| 5.0 · Đối soát thanh toán và giao nhận | 14 vào, 10 ra | 5.1, 5.2, 5.3, 5.4 |
| 6.0 · Xử lý đánh giá và phản ánh | 21 vào, 11 ra | 6.1, 6.2, 6.3, 6.4 |
| 7.0 · Quản trị và tổng hợp báo cáo | 17 vào, 9 ra | 7.1, 7.2, 7.3 |



Mỗi dòng ở phụ lục đối chiếu mã, đầu gửi, đầu nhận và nội dung dữ liệu. Khi thay mã tiến trình con bằng mã cha, các luồng F/R/W khôi phục đúng luồng tại Level 1. Bốn luồng I nằm bên trong phần phân rã của 2.0 và 3.0.

## 7. Kiểm tra logic theo tình huống

Tài khoản người mua. F01a → 1.1 → F02a. Chỉ dữ liệu tài khoản hợp lệ được ghi vào D1 qua W11. Hồ sơ nhà bán có luồng F03a và quyền xử lý riêng.

Quyết định đến sau. 1.2 ghi hồ sơ chờ W11b rồi E3 nhận F06a. Khi E3 gửi F05a, 1.3 đọc lại D1 và D6. Tương tự, 2.3 lưu W22a, còn 2.4 đọc R22c và R26b để áp đúng phiên bản sản phẩm và quyền hiện hành.

Giá và lô thay đổi. F03e vào 2.5 độc lập với đợt nộp ảnh. Lô hết hạn hoặc bị khóa tại D8 không khả dụng. 3.3 đọc trạng thái này và 4.2 kiểm lại lượng cùng giá lúc ghi đơn.

Tìm bằng ảnh. F01b mang ảnh hoặc chữ. 3.2 tìm ứng viên từ mã/chữ/đặc trưng. 3.3 gắn nhãn khi chỉ giống hình và dùng dữ liệu phiên bản đã xét để áp bộ lọc.

Báo phí và chốt đơn. 4.1 lưu phiên báo giá ở D3. 5.0 trao đổi với E7, ghi phí theo mã phiên ở D4. 4.2 kiểm phiên, địa chỉ, tổng tiền người mua đã xác nhận và lượng đang có. Hai lượt xác nhận trùng trả về đơn đã ghi, còn hai khách tranh lượng cuối chỉ được giữ phần tồn thực sự còn.

Phản hồi tới sau khi gửi. 5.3 nhận F12 từ E6 và đọc yêu cầu gốc ở D4. 5.4 nhận F14 từ E7 và đọc phiên phí hoặc vận đơn đã lưu. Khi thiếu xác nhận hoặc sai tham chiếu, kết quả giữ ở trạng thái chờ hoặc cần đối soát.

Hủy và hoàn tiền. 4.4 đọc trạng thái giao và khoản thu trước khi hủy. Nếu phải chờ hủy vận đơn thì giữ lượng đến khi có xác nhận đủ điều kiện. 4.5 xử lý kết quả về sau từ D4. Trường hợp đã thu tiền, mở hồ sơ trong D5 để người có quyền quyết định. 5.1 chỉ tạo yêu cầu hoàn theo khoản đã duyệt, sau khi trừ khoản đã hoàn hoặc đang hoàn khỏi thực thu; cập nhật hạn mức và lập yêu cầu phải nhất quán theo giao dịch gốc.

Giải trình và duyệt hỗ trợ. E2 bổ sung F03d khi có hồ sơ ở D5. Khi E4 gửi F07, 6.3 đọc bằng chứng hiện hành và kiểm thẩm quyền. Đề xuất vượt quyền chuyển qua D5 để 7.2 xét. 6.4 dùng kết quả đã đối chiếu trong D4 khi báo tình trạng tiền.

Báo cáo độc lập. F09c vào 7.3. D1–D8 cung cấp dữ liệu theo quyền và kỳ, sau đó F10 trả báo cáo/cảnh báo. Cấu hình và xét quyết định quản lý có luồng vào/ra riêng.

Bộ sơ đồ giữ một tiến trình ở Level 0, 7 tiến trình Level 1 và 27 tiến trình con. Mỗi tiến trình có đầu vào/ra, mỗi kho có luồng ghi/đọc trong toàn mô hình và mọi kết nối đi qua tiến trình. Việc phân rã dừng ở Level 2 với đặc tả dưới từng hình. Chỉ số và tình huống trên dùng để kiểm logic thiết kế của DFD.

## 8. Từ điển và ánh xạ luồng

Mỗi dòng ghi mã luồng, chiều tại Level 1, chiều khi phân rã và tên dữ liệu. Các luồng I được mô tả dưới hình tương ứng.

### 1.0 · Quản lý tài khoản và xét nhà bán

F01a · Thông tin tài khoản  |  L1 E1 → 1.0  |  L2 E1 → 1.1

F02a · Kết quả tài khoản  |  L1 1.0 → E1  |  L2 1.1 → E1

F03a · Hồ sơ nhà bán  |  L1 E2 → 1.0  |  L2 E2 → 1.2

F06a · Hồ sơ nhà bán cần xét  |  L1 1.0 → E3  |  L2 1.2 → E3

F04g · Kết quả tiếp nhận hồ sơ  |  L1 1.0 → E2  |  L2 1.2 → E2

F05a · Quyết định nhà bán  |  L1 E3 → 1.0  |  L2 E3 → 1.3

F04a · Kết quả xét nhà bán  |  L1 1.0 → E2  |  L2 1.3 → E2

R11 · Tài khoản và địa chỉ hiện tại  |  L1 D1 → 1.0  |  L2 D1 → 1.1

R16 · Quy tắc tài khoản  |  L1 D6 → 1.0  |  L2 D6 → 1.1

W11 · Tài khoản và địa chỉ hợp lệ  |  L1 1.0 → D1  |  L2 1.1 → D1

W17a · Lịch sử thay đổi tài khoản  |  L1 1.0 → D7  |  L2 1.1 → D7

R11b · Hồ sơ và giấy tờ hiện có  |  L1 D1 → 1.0  |  L2 D1 → 1.2

R16b · Điều kiện tiếp nhận hồ sơ  |  L1 D6 → 1.0  |  L2 D6 → 1.2

R17 · Lịch sử xét nhà bán  |  L1 D7 → 1.0  |  L2 D7 → 1.2

W11b · Hồ sơ nhà bán chờ xét  |  L1 1.0 → D1  |  L2 1.2 → D1

R11c · Hồ sơ chờ và phiên bản hiện hành  |  L1 D1 → 1.0  |  L2 D1 → 1.3

R16c · Quyền và điều kiện xét duyệt  |  L1 D6 → 1.0  |  L2 D6 → 1.3

W11c · Kết quả và quyền bán  |  L1 1.0 → D1  |  L2 1.3 → D1

W17 · Lịch sử xử lý nhà bán  |  L1 1.0 → D7  |  L2 1.3 → D7

### 2.0 · Quản lý và duyệt sản phẩm

F03b · Khai báo và ảnh nhãn  |  L1 E2 → 2.0  |  L2 E2 → 2.1

F03e · Dữ liệu giá và lô  |  L1 E2 → 2.0  |  L2 E2 → 2.5

F06b · Hồ sơ và cờ đối chiếu  |  L1 2.0 → E3  |  L2 2.3 → E3

F04h · Kết quả tiếp nhận phiên bản  |  L1 2.0 → E2  |  L2 2.3 → E2

F05b · Quyết định sản phẩm  |  L1 E3 → 2.0  |  L2 E3 → 2.4

F04b · Kết quả xét sản phẩm  |  L1 2.0 → E2  |  L2 2.4 → E2

F04f · Kết quả cập nhật giá và lô  |  L1 2.0 → E2  |  L2 2.5 → E2

R21 · Tình trạng nhà bán  |  L1 D1 → 2.0  |  L2 D1 → 2.1

R22 · Phiên bản sản phẩm cũ  |  L1 D2 → 2.0  |  L2 D2 → 2.1

R23 · Đơn liên quan sản phẩm  |  L1 D3 → 2.0  |  L2 D3 → 2.3

R25 · Phản ánh cần xét lại  |  L1 D5 → 2.0  |  L2 D5 → 2.3

R26 · Quy tắc phân loại và đối chiếu  |  L1 D6 → 2.0  |  L2 D6 → 2.3

R27 · Lịch sử duyệt sản phẩm  |  L1 D7 → 2.0  |  L2 D7 → 2.3

W22a · Hồ sơ phiên bản chờ xét  |  L1 2.0 → D2  |  L2 2.3 → D2

R22c · Phiên bản chờ và trạng thái hiện hành  |  L1 D2 → 2.0  |  L2 D2 → 2.4

R21b · Quyền bán của shop hiện tại  |  L1 D1 → 2.0  |  L2 D1 → 2.4

R26b · Quyền duyệt đang hiệu lực  |  L1 D6 → 2.0  |  L2 D6 → 2.4

W22 · Quyết định trên phiên bản  |  L1 2.0 → D2  |  L2 2.4 → D2

W27 · Lịch sử duyệt sản phẩm  |  L1 2.0 → D7  |  L2 2.4 → D7

R21c · Chủ shop và quyền bán  |  L1 D1 → 2.0  |  L2 D1 → 2.5

R22d · Chủ sản phẩm và giá cũ  |  L1 D2 → 2.0  |  L2 D2 → 2.5

R26c · Quyền cập nhật giá và lô  |  L1 D6 → 2.0  |  L2 D6 → 2.5

R28 · Lô và lượng đang giữ  |  L1 D8 → 2.0  |  L2 D8 → 2.5

W23 · Giá đã kiểm tra  |  L1 2.0 → D2  |  L2 2.5 → D2

W28 · Lô và lượng vật lý đã kiểm tra  |  L1 2.0 → D8  |  L2 2.5 → D8

W27b · Lịch sử giá và lô  |  L1 2.0 → D7  |  L2 2.5 → D7

### 3.0 · Tìm và cung cấp thông tin sản phẩm

F01b · Từ khóa, ảnh và bộ lọc  |  L1 E1 → 3.0  |  L2 E1 → 3.1

F02b · Kết quả và chi tiết hàng  |  L1 3.0 → E1  |  L2 3.3 → E1

R32 · Danh mục và đặc trưng ảnh  |  L1 D2 → 3.0  |  L2 D2 → 3.2

R32b · Phiên bản và trạng thái hiện hành  |  L1 D2 → 3.0  |  L2 D2 → 3.3

R31 · Quyền bán hiện tại  |  L1 D1 → 3.0  |  L2 D1 → 3.3

R35 · Đánh giá hợp lệ  |  L1 D5 → 3.0  |  L2 D5 → 3.3

R36 · Quy tắc lọc và hiển thị  |  L1 D6 → 3.0  |  L2 D6 → 3.3

R38 · Lô và lượng khả dụng  |  L1 D8 → 3.0  |  L2 D8 → 3.3

### 4.0 · Quản lý giỏ hàng và đơn hàng

F01c1 · Dữ liệu giỏ và báo giá  |  L1 E1 → 4.0  |  L2 E1 → 4.1

F01c2 · Xác nhận đặt hàng  |  L1 E1 → 4.0  |  L2 E1 → 4.2

F01c3 · Yêu cầu hủy đơn  |  L1 E1 → 4.0  |  L2 E1 → 4.4

F01c4 · Yêu cầu tra cứu đơn  |  L1 E1 → 4.0  |  L2 E1 → 4.5

F02c1 · Giỏ và tổng tiền dự kiến  |  L1 4.0 → E1  |  L2 4.1 → E1

F02c2 · Kết quả đặt hàng  |  L1 4.0 → E1  |  L2 4.2 → E1

F02c3 · Kết quả yêu cầu hủy  |  L1 4.0 → E1  |  L2 4.4 → E1

F02c4 · Tiến trình đơn hiện hành  |  L1 4.0 → E1  |  L2 4.5 → E1

F03c · Xác nhận hoặc từ chối đơn  |  L1 E2 → 4.0  |  L2 E2 → 4.3

F04c · Đơn và trạng thái xử lý của shop  |  L1 4.0 → E2  |  L2 4.3 → E2

R41 · Tài khoản, địa chỉ và quyền bán  |  L1 D1 → 4.0  |  L2 D1 → 4.1

R42a · Phiên bản, giá và trạng thái hiển thị  |  L1 D2 → 4.0  |  L2 D2 → 4.1

R43 · Giỏ và phiên báo giá hiện có  |  L1 D3 → 4.0  |  L2 D3 → 4.1

R44 · Phí theo phiên và địa chỉ  |  L1 D4 → 4.0  |  L2 D4 → 4.1

R46a · Quy tắc giỏ và báo phí  |  L1 D6 → 4.0  |  L2 D6 → 4.1

R48a · Lô và lượng có thể bán  |  L1 D8 → 4.0  |  L2 D8 → 4.1

W43a · Giỏ, phiên báo giá và nhu cầu phí  |  L1 4.0 → D3  |  L2 4.1 → D3

R41b · Chủ giỏ và quyền bán hiện hành  |  L1 D1 → 4.0  |  L2 D1 → 4.2

R42 · Giá và trạng thái lúc chốt  |  L1 D2 → 4.0  |  L2 D2 → 4.2

R43b · Giỏ, báo giá và mã chống trùng  |  L1 D3 → 4.0  |  L2 D3 → 4.2

R44b · Phí hiện hành theo phiên báo giá  |  L1 D4 → 4.0  |  L2 D4 → 4.2

R46 · Quy tắc đặt và giữ hàng  |  L1 D6 → 4.0  |  L2 D6 → 4.2

R48 · Lô hạn và lượng lúc giữ  |  L1 D8 → 4.0  |  L2 D8 → 4.2

W43 · Đơn theo shop và dữ liệu đã chốt  |  L1 4.0 → D3  |  L2 4.2 → D3

W48 · Lượng giữ theo đơn  |  L1 4.0 → D8  |  L2 4.2 → D8

W47 · Dấu vết đặt đơn  |  L1 4.0 → D7  |  L2 4.2 → D7

R41c · Quyền và phạm vi shop  |  L1 D1 → 4.0  |  L2 D1 → 4.3

R43c · Đơn đang chờ shop và trạng thái  |  L1 D3 → 4.0  |  L2 D3 → 4.3

R44c · Điều kiện giao và kết quả thu  |  L1 D4 → 4.0  |  L2 D4 → 4.3

R46c · Quy tắc xác nhận và giao  |  L1 D6 → 4.0  |  L2 D6 → 4.3

W43c · Phản hồi shop và dữ liệu thực hiện  |  L1 4.0 → D3  |  L2 4.3 → D3

W47c · Lịch sử xác nhận hoặc từ chối  |  L1 4.0 → D7  |  L2 4.3 → D7

R41d · Chủ tài khoản và quyền hủy  |  L1 D1 → 4.0  |  L2 D1 → 4.4

R43d · Trạng thái đơn và căn cứ hủy  |  L1 D3 → 4.0  |  L2 D3 → 4.4

R44d · Trạng thái thu và vận đơn  |  L1 D4 → 4.0  |  L2 D4 → 4.4

R46d · Chính sách hủy đơn  |  L1 D6 → 4.0  |  L2 D6 → 4.4

R48d · Lượng giữ thuộc đơn  |  L1 D8 → 4.0  |  L2 D8 → 4.4

R45d · Hồ sơ hoàn hiện có  |  L1 D5 → 4.0  |  L2 D5 → 4.4

W43d · Trạng thái hủy và yêu cầu vận chuyển  |  L1 4.0 → D3  |  L2 4.4 → D3

W48d · Lượng giải phóng khi hủy  |  L1 4.0 → D8  |  L2 4.4 → D8

W45d · Hồ sơ hoàn cần xem xét  |  L1 4.0 → D5  |  L2 4.4 → D5

W47d · Lịch sử xử lý hủy  |  L1 4.0 → D7  |  L2 4.4 → D7

R41e · Chủ tài khoản tra cứu  |  L1 D1 → 4.0  |  L2 D1 → 4.5

R43e · Đơn, trạng thái và mốc đã xử lý  |  L1 D3 → 4.0  |  L2 D3 → 4.5

R44e · Kết quả thu, hoàn và giao đã đối chiếu  |  L1 D4 → 4.0  |  L2 D4 → 4.5

R45e · Đề nghị và kết quả xét hoàn  |  L1 D5 → 4.0  |  L2 D5 → 4.5

R46e · Quy tắc chuyển trạng thái  |  L1 D6 → 4.0  |  L2 D6 → 4.5

R48e · Lượng giữ và lô theo đơn  |  L1 D8 → 4.0  |  L2 D8 → 4.5

W43e · Trạng thái đơn đã cập nhật  |  L1 4.0 → D3  |  L2 4.5 → D3

W48e · Lượng điều chỉnh theo kết quả  |  L1 4.0 → D8  |  L2 4.5 → D8

W45e · Hồ sơ hoàn khi thu được xác nhận muộn  |  L1 4.0 → D5  |  L2 4.5 → D5

W47e · Lịch sử cập nhật tiến trình đơn  |  L1 4.0 → D7  |  L2 4.5 → D7

### 5.0 · Đối soát thanh toán và giao nhận

F11 · Yêu cầu thanh toán hoặc hoàn  |  L1 5.0 → E6  |  L2 5.2 → E6

F12 · Kết quả thanh toán hoặc hoàn  |  L1 E6 → 5.0  |  L2 E6 → 5.3

F13 · Yêu cầu phí hoặc vận chuyển  |  L1 5.0 → E7  |  L2 5.2 → E7

F14 · Phí và kết quả giao nhận  |  L1 E7 → 5.0  |  L2 E7 → 5.4

F02d1 · Thông báo thanh toán và hoàn  |  L1 5.0 → E1  |  L2 5.3 → E1

F02d2 · Thông báo giao nhận  |  L1 5.0 → E1  |  L2 5.4 → E1

R53 · Đơn, phiên phí và nhu cầu giao  |  L1 D3 → 5.0  |  L2 D3 → 5.1

R55 · Khoản hoàn đã được duyệt  |  L1 D5 → 5.0  |  L2 D5 → 5.1

R56 · Điều kiện tạo yêu cầu đối tác  |  L1 D6 → 5.0  |  L2 D6 → 5.1

R54a · Khoản thu, đã hoàn và đang hoàn  |  L1 D4 → 5.0  |  L2 D4 → 5.1

W54a · Yêu cầu có mã đang chờ gửi  |  L1 5.0 → D4  |  L2 5.1 → D4

R54b · Yêu cầu gửi và khóa chống trùng  |  L1 D4 → 5.0  |  L2 D4 → 5.2

R56b · Đối tác và chính sách gửi lại  |  L1 D6 → 5.0  |  L2 D6 → 5.2

W54c · Trạng thái gửi yêu cầu  |  L1 5.0 → D4  |  L2 5.2 → D4

R54 · Giao dịch gốc và kết quả hiện có  |  L1 D4 → 5.0  |  L2 D4 → 5.3

R53c · Chủ đơn và số tiền chốt  |  L1 D3 → 5.0  |  L2 D3 → 5.3

R56c · Quy tắc đối soát thanh toán  |  L1 D6 → 5.0  |  L2 D6 → 5.3

W54b · Kết quả thu hoặc hoàn đã đối chiếu  |  L1 5.0 → D4  |  L2 5.3 → D4

W57 · Lịch sử đối soát thanh toán  |  L1 5.0 → D7  |  L2 5.3 → D7

R54d · Phiên phí và vận đơn hiện có  |  L1 D4 → 5.0  |  L2 D4 → 5.4

R53d · Chủ đơn và dữ liệu giao nhận  |  L1 D3 → 5.0  |  L2 D3 → 5.4

R56d · Quy tắc đối soát giao nhận  |  L1 D6 → 5.0  |  L2 D6 → 5.4

W54d · Phí và trạng thái giao đã đối chiếu  |  L1 5.0 → D4  |  L2 5.4 → D4

W57d · Lịch sử đối soát giao nhận  |  L1 5.0 → D7  |  L2 5.4 → D7

### 6.0 · Xử lý đánh giá và phản ánh

F01d · Đánh giá và phản ánh  |  L1 E1 → 6.0  |  L2 E1 → 6.1

F02f · Kết quả tiếp nhận đánh giá hoặc phản ánh  |  L1 6.0 → E1  |  L2 6.1 → E1

F03d · Giải trình nhà bán  |  L1 E2 → 6.0  |  L2 E2 → 6.2

F04d · Yêu cầu giải trình  |  L1 6.0 → E2  |  L2 6.2 → E2

F08 · Hồ sơ vụ việc và giao dịch  |  L1 6.0 → E4  |  L2 6.2 → E4

F07 · Kết quả xác minh và xử lý  |  L1 E4 → 6.0  |  L2 E4 → 6.3

F02e · Kết quả hỗ trợ và tình trạng hoàn  |  L1 6.0 → E1  |  L2 6.4 → E1

F04e · Kết quả xử lý vụ việc  |  L1 6.0 → E2  |  L2 6.4 → E2

R63 · Chủ đơn và điều kiện đánh giá  |  L1 D3 → 6.0  |  L2 D3 → 6.1

R65a · Đánh giá và vụ việc đã có  |  L1 D5 → 6.0  |  L2 D5 → 6.1

R66a · Quy tắc tiếp nhận  |  L1 D6 → 6.0  |  L2 D6 → 6.1

W65a · Đánh giá và hồ sơ tiếp nhận  |  L1 6.0 → D5  |  L2 6.1 → D5

R61b · Chủ shop và tài khoản liên quan  |  L1 D1 → 6.0  |  L2 D1 → 6.2

R63b · Đơn và các dòng hàng liên quan  |  L1 D3 → 6.0  |  L2 D3 → 6.2

R64 · Lịch sử giao dịch vụ việc  |  L1 D4 → 6.0  |  L2 D4 → 6.2

R65 · Hồ sơ và bằng chứng cần tổng hợp  |  L1 D5 → 6.0  |  L2 D5 → 6.2

R66b · Quyền xem và giải trình  |  L1 D6 → 6.0  |  L2 D6 → 6.2

R68b · Thông tin lô liên quan  |  L1 D8 → 6.0  |  L2 D8 → 6.2

W65c · Giải trình và bằng chứng đã gắn  |  L1 6.0 → D5  |  L2 6.2 → D5

R62 · Phiên bản và trạng thái công bố  |  L1 D2 → 6.0  |  L2 D2 → 6.3

R64c · Khoản thực thu và đã hoặc đang hoàn  |  L1 D4 → 6.0  |  L2 D4 → 6.3

R65b · Hồ sơ, bằng chứng và quyết định hiện tại  |  L1 D5 → 6.0  |  L2 D5 → 6.3

R66 · Quyền xử lý và hạn mức hoàn  |  L1 D6 → 6.0  |  L2 D6 → 6.3

R68 · Lô và trạng thái hạn chế  |  L1 D8 → 6.0  |  L2 D8 → 6.3

W65b · Quyết định hoặc đề xuất xử lý  |  L1 6.0 → D5  |  L2 6.3 → D5

W62 · Trạng thái ẩn sản phẩm  |  L1 6.0 → D2  |  L2 6.3 → D2

W68 · Trạng thái khóa lô  |  L1 6.0 → D8  |  L2 6.3 → D8

W67 · Lịch sử xử lý vụ việc  |  L1 6.0 → D7  |  L2 6.3 → D7

R61d · Danh tính và phạm vi nhận  |  L1 D1 → 6.0  |  L2 D1 → 6.4

R64d · Kết quả hoàn đã xác nhận  |  L1 D4 → 6.0  |  L2 D4 → 6.4

R65d · Kết quả và chủ thể vụ việc  |  L1 D5 → 6.0  |  L2 D5 → 6.4

R66d · Quy tắc hiển thị kết quả  |  L1 D6 → 6.0  |  L2 D6 → 6.4

### 7.0 · Quản trị và tổng hợp báo cáo

F09a · Cấu hình và phân quyền  |  L1 E5 → 7.0  |  L2 E5 → 7.1

F10a · Kết quả cập nhật cấu hình  |  L1 7.0 → E5  |  L2 7.1 → E5

F09b · Quyết định quản lý  |  L1 E5 → 7.0  |  L2 E5 → 7.2

F10b · Kết quả áp dụng quyết định  |  L1 7.0 → E5  |  L2 7.2 → E5

F09c · Điều kiện báo cáo  |  L1 E5 → 7.0  |  L2 E5 → 7.3

F10 · Báo cáo, cảnh báo và lịch sử  |  L1 7.0 → E5  |  L2 7.3 → E5

R76a · Quyền và cấu hình cũ  |  L1 D6 → 7.0  |  L2 D6 → 7.1

W76 · Quyền và quy tắc mới  |  L1 7.0 → D6  |  L2 7.1 → D6

W77a · Lịch sử cấu hình và quyền  |  L1 7.0 → D7  |  L2 7.1 → D7

R71 · Hồ sơ và quyền bán hiện hành  |  L1 D1 → 7.0  |  L2 D1 → 7.2

R72 · Phiên bản và trạng thái hiện hành  |  L1 D2 → 7.0  |  L2 D2 → 7.2

R74b · Số đã thu và đã hoặc đang hoàn  |  L1 D4 → 7.0  |  L2 D4 → 7.2

R75 · Vụ việc và đề xuất chờ quyết định  |  L1 D5 → 7.0  |  L2 D5 → 7.2

R76c · Quyền và điều kiện áp dụng  |  L1 D6 → 7.0  |  L2 D6 → 7.2

W71 · Quyền bán có hiệu lực  |  L1 7.0 → D1  |  L2 7.2 → D1

W72 · Trạng thái phiên bản đã xử lý  |  L1 7.0 → D2  |  L2 7.2 → D2

W75 · Quyết định quản lý vụ việc  |  L1 7.0 → D5  |  L2 7.2 → D5

W77b · Lịch sử quyết định quản lý  |  L1 7.0 → D7  |  L2 7.2 → D7

R71b · Hồ sơ, quyền bán và mốc rà soát  |  L1 D1 → 7.0  |  L2 D1 → 7.3

R72b · Phiên bản và trạng thái duyệt  |  L1 D2 → 7.0  |  L2 D2 → 7.3

R73 · Đơn và mốc giao theo kỳ  |  L1 D3 → 7.0  |  L2 D3 → 7.3

R74 · Dữ liệu thu, hoàn và giao  |  L1 D4 → 7.0  |  L2 D4 → 7.3

R75b · Vụ việc và kết quả xác minh  |  L1 D5 → 7.0  |  L2 D5 → 7.3

R76b · Quyền xem và định nghĩa chỉ số  |  L1 D6 → 7.0  |  L2 D6 → 7.3

R77 · Nhật ký nghiệp vụ  |  L1 D7 → 7.0  |  L2 D7 → 7.3

R78 · Lô, hạn và lượng có thể bán  |  L1 D8 → 7.0  |  L2 D8 → 7.3

### Cơ sở mô hình

Quy ước DFD theo ảnh bài giảng. Phạm vi dựa trên Context Diagram, Yêu cầu IS, In/Out Scope và hai chức năng trọng tâm tại Tab 9. Tham khảo bản web “Phương án và DFD sàn thực phẩm chay” cho một số nghiệp vụ độc lập, dữ liệu lô và xử lý giao dịch.
