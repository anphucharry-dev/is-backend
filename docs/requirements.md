# Requirements: YC-01..YC-10, context diagram, in/out scope (Vietnamese)

> Source: Google Doc "Copy of Sàn TMDT cho việc ăn chay", tab "Yêu cầu IS", "Context Diagram", "In/Out Scope", "Tab 9", exported 2026-12-14. Do not edit here; the Doc is the master.

## Thu thập yêu cầu IS cho sàn TMĐT thực phẩm chay



## Bối cảnh và phạm vi

Sàn cho nhiều nhà bán độc lập tham gia nhưng cần xét duyệt trước khi bán. Đồ án nên bắt đầu với thực phẩm bao gói sẵn, bảo quản thường; có thể dùng giao dịch mô phỏng. Những bước kiểm tra thực tế vẫn cần người phụ trách, phần mềm không tự chứng nhận thực phẩm chỉ từ một ảnh hoặc file giấy tờ.

Người trong đơn vị vận hành sàn là Internal: quản trị, kiểm duyệt, chăm sóc khách hàng và kỹ thuật. Người mua, nhà bán độc lập, đơn vị giao hàng và thanh toán là External. Nhà bán có tài khoản trên sàn vẫn thuộc External.

## YC-01. Quản lý dữ liệu tập trung

Thông tin không nên nằm rải rác trong tin nhắn, file giấy và nhiều bảng khác nhau. Sàn cần một nơi lưu và tra cứu dữ liệu dùng chung.

  - **Hồ sơ người mua:** Lưu thông tin tài khoản, liên hệ và địa chỉ nhận hàng để người mua không phải nhập lại mỗi lần đặt đơn.
  - **Hồ sơ nhà bán:** Lưu tên, địa chỉ, người liên hệ và trạng thái được phép bán của từng nhà bán.
  - **Giấy tờ và thông tin sản phẩm:** Gắn mỗi giấy tờ với đúng nhà bán hoặc sản phẩm; lưu rõ tài liệu đã được kiểm tra hay chưa.
  - **Liên kết dữ liệu:** Từ một nhà bán hoặc sản phẩm có thể tìm được các đơn hàng và phản ánh liên quan.

Ví dụ: Khi khách phản ánh về một gói thực phẩm, nhân viên có thể tìm được shop bán, thông tin sản phẩm và đơn hàng trong cùng hệ thống.

## YC-02. Tiếp nhận và kiểm duyệt nhà bán

Sàn cần biết ai đang bán hàng và hồ sơ của họ có đáp ứng yêu cầu tham gia hay không.

  - **Nộp và bổ sung hồ sơ:** Nhà bán gửi thông tin và giấy tờ; nhân viên chỉ rõ phần thiếu hoặc cần làm rõ.
  - **Duyệt có lý do:** Nhân viên được phân quyền quyết định duyệt, từ chối hoặc yêu cầu bổ sung; hệ thống lưu lý do và người quyết định.
  - **Theo dõi hồ sơ sau duyệt:** Nhắc khi tài liệu cần kiểm tra lại hoặc giấy có hạn sắp hết hạn. Ngày rà soát và ngày hết hạn được lưu riêng.
  - **Quản lý quyền bán:** Có thể tạm ngừng hoặc mở lại quyền bán khi có quyết định; điều kiện và loại hồ sơ cần nộp có thể được cập nhật.

Ví dụ: Một shop đã đăng ký tài khoản nhưng chưa hoàn tất xét duyệt thì chưa được mở bán. Có nhiều đánh giá tốt cũng không thay thế được hồ sơ bắt buộc.

## YC-03. Quản lý và kiểm duyệt sản phẩm chay

Duyệt một nhà bán không có nghĩa mọi sản phẩm của họ đều đúng loại chay. Sàn cần kiểm tra từng sản phẩm.

  - **Thông tin sản phẩm rõ ràng:** Nhà bán nhập tên, quy cách, giá, thành phần, ảnh nhãn, cách bảo quản và số lượng đang có.
  - **Phân loại cách ăn:** Ghi rõ có trứng, sữa, mật ong và nguyên liệu người dùng cần tránh hay không. Nếu chưa biết thì ghi “chưa rõ”.
  - **Duyệt trước khi cho bán:** Nhân viên kiểm tra thông tin và căn cứ liên quan; chỉ sản phẩm đủ điều kiện mới được hiển thị để mua.
  - **Theo dõi thay đổi và hạn dùng:** Thay đổi thành phần phải được kiểm tra lại; số lượng hàng và hạn dùng cần được cập nhật để tránh bán hàng không còn phù hợp.

Ví dụ: Bánh có mật ong có thể phù hợp với một số cách ăn chay nhưng không được xuất hiện trong kết quả “thuần chay”.

## YC-04. Tìm kiếm và hỗ trợ chọn sản phẩm

Người mua cần tìm đúng món phù hợp mà không phải mở từng shop để hỏi lại thành phần.

  - **Tìm theo nhu cầu:** Tìm bằng tên món, từ khóa hoặc danh mục như gia vị, thực phẩm khô, sữa thực vật.
  - **Lọc theo cách ăn:** Lọc theo thuần chay, có/không trứng, sữa, mật ong hoặc nguyên liệu cần kiêng.
  - **Xem thông tin cần thiết:** Hiển thị thành phần, giá, hạn dùng, cách bảo quản và nội dung đã được sàn kiểm tra.
  - **So sánh dễ hơn:** Cho phép sắp xếp theo giá mà vẫn giữ các điều kiện ăn chay đã chọn.

Ví dụ: Khách tìm “mì”, bật không trứng và không sữa; hệ thống chỉ trả các sản phẩm có dữ liệu đã kiểm tra đáp ứng lựa chọn đó.

## YC-05. Quản lý giỏ hàng và đơn hàng

Sau khi tìm được hàng phù hợp, người mua cần đặt hàng bằng các bước quen thuộc và biết rõ mình đang trả tiền cho những gì.

  - **Giỏ hàng dễ sửa:** Cho thêm, bỏ sản phẩm và thay đổi số lượng.
  - **Giá và phí rõ trước khi đặt:** Hiển thị tiền hàng, phí giao và tổng tiền; nếu mua ở nhiều nhà bán thì cho biết các phần đơn tương ứng.
  - **Kiểm tra lại khi xác nhận:** Kiểm tra giá, số lượng còn và quyền bán; nếu thay đổi so với giỏ cũ thì báo lại cho khách.
  - **Theo dõi và hủy đơn:** Người mua xem được tiến trình đơn của mình và yêu cầu hủy trong những trạng thái được sàn cho phép.

Ví dụ: Giá sản phẩm tăng sau khi khách thêm vào giỏ thì sàn phải báo giá mới trước khi khách xác nhận, không âm thầm tính thêm.

## YC-06. Thanh toán, giao hàng và thông báo

Sàn cần nối việc đặt hàng với xác nhận của nhà bán, thanh toán và giao nhận, thay vì mỗi bên theo dõi một nơi.

  - **Theo dõi thanh toán:** Lưu đơn đã thanh toán, chưa thanh toán hoặc cần hoàn tiền; thông tin thanh toán phải gắn đúng đơn.
  - **Nhà bán xử lý đơn:** Nhà bán xác nhận có thể giao hoặc từ chối với lý do rõ ràng.
  - **Cập nhật giao hàng:** Lưu trạng thái đang chuẩn bị, đang giao, đã giao và thời điểm cập nhật; nhận từ dịch vụ giao hàng hoặc người có quyền.
  - **Thông báo đúng người:** Báo cho người mua hoặc nhà bán khi có thay đổi quan trọng về hồ sơ, đơn hàng và kết quả hỗ trợ.

Ví dụ: Nếu đồ án chưa kết nối dịch vụ thật, nhóm có thể mô phỏng thanh toán và giao hàng nhưng phải ghi rõ. Không cần mặc định kết nối ERP hay có đội giao hàng riêng.

## YC-07. Chăm sóc sau bán và xử lý vi phạm

Kiểm tra đầu vào chưa đủ. Sàn cần tiếp nhận vấn đề sau khi khách mua và theo dõi cách nhà bán khắc phục.

  - **Đánh giá từ người đã mua:** Đánh giá gắn với đơn đã hoàn tất, không chỉ là bình luận không rõ nguồn.
  - **Phản ánh có thông tin:** Khách gửi vấn đề, ảnh và đơn liên quan để nhân viên có cơ sở xử lý.
  - **Giải quyết và hoàn tiền:** Ghi nhận giải trình của nhà bán, kết quả xử lý và việc hoàn tiền nếu được chấp thuận.
  - **Ngăn tiếp tục bán khi cần:** Có thể tạm ẩn sản phẩm hoặc khóa lô liên quan; tìm các đơn bị ảnh hưởng để xử lý tiếp.

Ví dụ: Một phản ánh mới chưa được coi ngay là gian lận đã xác minh. Nhân viên cần kiểm tra và ghi kết quả trước khi kết luận.

## YC-08. Báo cáo và theo dõi hoạt động

Người quản lý cần nhìn thấy việc đang tồn đọng và những vấn đề lặp lại để quyết định cần xử lý trước.

  - **Báo cáo công việc:** Xem hồ sơ chờ duyệt, sản phẩm bị tạm ngừng, giấy tờ cần rà soát và phản ánh chưa xử lý.
  - **Báo cáo mua bán:** Tổng hợp số đơn, giá trị hàng đã bán, đơn hủy và hoàn tiền theo thời gian.
  - **Theo dõi nhà bán:** Xem giao hàng đúng hẹn, hủy đơn do nhà bán và phản ánh đã xác minh; số liệu cần có kỳ thống kê rõ.

Ví dụ: Một shop thường xuyên giao chậm có thể cần hỗ trợ hoặc kiểm tra thêm. Điểm dịch vụ cao vẫn không được dùng để bỏ qua điều kiện sản phẩm chay.

## YC-09. Phân quyền và lưu lịch sử

Mỗi người chỉ được xem và sửa phần việc của mình. Những quyết định quan trọng cần có lịch sử để tra cứu.

  - **Phân quyền rõ ràng:** Người mua xem đơn của mình; nhà bán quản lý shop mình; nhân viên duyệt hồ sơ theo quyền được giao.
  - **Bảo vệ thông tin riêng:** Giấy tờ định danh, địa chỉ và thông tin giao dịch không được công khai cho người không liên quan.
  - **Lưu lịch sử thay đổi:** Ghi ai đã duyệt, sửa hoặc khóa thông tin, vào lúc nào và vì sao; người dùng thông thường không được xóa lịch sử này.

Ví dụ: Nhà bán không thể tự chuyển hồ sơ sang “đã duyệt” hoặc mở giấy tờ riêng của một shop khác.

## YC-10. Yêu cầu về chất lượng và cách hệ thống vận hành

Yêu cầu IS bao gồm cả việc hệ thống cần làm và chất lượng khi thực hiện những việc đó. Với sàn thực phẩm chay, có chức năng tìm kiếm hoặc duyệt sản phẩm thôi chưa đủ: người mua còn cần thao tác thuận tiện, dữ liệu đúng và thông tin kiểm duyệt được áp dụng kịp thời.

Các nhu cầu dưới đây là cơ sở của 18 NFR trong Sheet. Chúng gắn với các nghiệp vụ YC-01–YC-09; mã NFR cho biết dòng chi tiết tương ứng.

  - **YC-10A. Tốc độ và tải sử dụng:** Người mua cần tìm hàng nhanh; nhiều người mua cùng truy cập không được làm sàn liên tục báo lỗi. Liên quan YC-04, YC-05 → NFR-001, NFR-002.
  - **YC-10B. Dễ dùng và dễ tiếp cận:** Quy trình mua hàng cần ít bước, rõ bằng tiếng Việt và dùng được trên điện thoại, máy tính. Người dùng có thể thao tác bằng bàn phím; khi nhập sai, họ biết sửa ở đâu và không phải điền lại toàn bộ. Liên quan YC-02–YC-05 → NFR-003, NFR-009, NFR-012, NFR-017.
  - **YC-10C. Bảo mật, riêng tư và truy vết:** Sàn giữ giấy tờ, địa chỉ và lịch sử mua bán nên phải bảo vệ dữ liệu, giới hạn quyền ở mọi lần truy cập và không công khai thông tin cá nhân riêng. Quyết định duyệt hoặc khóa phải truy được người thực hiện và không bị người dùng thông thường sửa lịch sử. Liên quan YC-09 → NFR-004, NFR-005, NFR-007, NFR-016.
  - **YC-10D. Dữ liệu và hoạt động đáng tin cậy:** Nhiều khách mua cùng lúc hoặc bấm lại không được làm trùng đơn hay sai tồn kho. Dữ liệu cần có bản sao để khôi phục khi lỗi. Lỗi kết nối thanh toán/giao hàng không được làm ngừng xem sản phẩm hoặc khiến giao dịch chưa xác nhận thành “thành công”. Khi triển khai thật cần xác định mức thời gian sàn hoạt động. Liên quan YC-01, YC-05, YC-06 → NFR-006, NFR-008, NFR-011, NFR-015.
  - **YC-10E. Dễ cập nhật danh mục và quy định:** Đơn vị vận hành cần thêm hoặc đổi loại giấy tờ, danh sách nguyên liệu phân loại chay bằng cấu hình, tránh phải sửa chương trình cho từng thay đổi danh mục. Liên quan YC-02, YC-03 → NFR-010.
  - **YC-10F. Có thể mở rộng:** Khi có thêm nhà bán và sản phẩm, nhóm cần có thể tăng tài nguyên mà không phải xây lại toàn bộ hệ thống. Đây là hướng phát triển sau phiên bản đồ án. Liên quan YC-04 → NFR-013.
  - **YC-10G. Trao đổi dữ liệu với dịch vụ ngoài:** Thanh toán và giao hàng cần dùng đúng mã đơn, số tiền, thời gian và tiếng Việt khi trao đổi với sàn. Đồ án có thể mô phỏng kết nối theo định dạng thống nhất; chưa cần tích hợp dịch vụ thật. Liên quan YC-06 → NFR-014.
  - **YC-10H. Trạng thái kiểm duyệt cập nhật kịp thời:** Khi sản phẩm bị tạm ngừng bán, người mua cần sớm thấy trạng thái mới. Lần xác nhận đặt hàng phải kiểm tra trạng thái có hiệu lực mới nhất để không bán tiếp sản phẩm đã bị ngừng. Liên quan YC-03, YC-07 → NFR-018.

Phạm vi áp dụng: Must là yêu cầu cần cho phiên bản đầu; Should là đề xuất có thể làm sau. Các mốc về tốc độ, tải, sao lưu, khôi phục và cập nhật trạng thái trong Sheet là mục tiêu ban đầu để nhóm chốt theo nguồn lực. Mục tiêu độ sẵn sàng theo tháng và mở rộng quy mô dành cho giai đoạn triển khai sau. Đây là bản đề xuất từ bối cảnh đề tài, chưa phải yêu cầu đã được xác nhận qua phỏng vấn hay kết quả hệ thống đã đạt.





## Context Diagram




### 1. Ranh giới hệ thống và cách đọc sơ đồ

Khối P0 là phần mềm sàn TMĐT thực phẩm chay, gồm các khả năng quản lý dữ liệu, kiểm duyệt, tìm mua, xử lý đơn, theo dõi giao dịch, hỗ trợ và báo cáo. Ở mức ngữ cảnh, các khả năng này được gom thành một hệ thống; cơ sở dữ liệu và các màn hình không được vẽ thành tác nhân riêng.

Các ô E1–E7 là những bên gửi dữ liệu vào hoặc nhận dữ liệu từ P0. E3–E5 là Internal vì thuộc đơn vị vận hành sàn. Tuy nhiên, họ là con người sử dụng phần mềm nên vẫn nằm ngoài ranh giới P0. E1, E2, E6, E7 là External vì nằm ngoài đơn vị vận hành sàn.

Mỗi cặp mũi tên thể hiện hai chiều trao đổi riêng. Ví dụ, hồ sơ do nhà bán gửi vào khác với kết quả duyệt do hệ thống trả ra. F01–F14 là mã nhóm luồng, không phải số thứ tự của quy trình. Một nhóm luồng có thể gồm nhiều lần gửi ở các thời điểm khác nhau.

E6 và E7 thể hiện vai trò kết nối logic với đối tác. Trong đồ án, nhóm có thể dùng dịch vụ mô phỏng hoặc người được phân quyền nhập kết quả; cần đánh dấu nguồn dữ liệu. Khi có kết nối thật, vai trò của đối tác và chiều dữ liệu vẫn như sơ đồ. Công cụ mô phỏng không được trình bày như một đối tác thật đã kết nối.

### 2. Giải thích từng tác nhân và luồng dữ liệu

#### E1. Người mua — External

Người mua cần tìm đúng thực phẩm phù hợp cách ăn, đặt hàng và được hỗ trợ khi có vấn đề. Có thể tra cứu trước khi đăng nhập; các thao tác gắn tài khoản hoặc giao dịch cần tuân theo quyền truy cập.

  - **F01 · Người mua → P0:** Thông tin tài khoản và địa chỉ nhận hàng; từ khóa hoặc ảnh truy vấn, bộ lọc cách ăn và nguyên liệu cần tránh; sản phẩm và số lượng trong giỏ; xác nhận đặt hàng, yêu cầu tra cứu hoặc hủy đơn; đánh giá sau mua; phản ánh kèm mã đơn và bằng chứng.
  - **F02 · P0 → Người mua:** Kết quả tài khoản, kết quả tìm kiếm, thông tin thành phần và nội dung kiểm duyệt; giá và phí trước xác nhận; mã đơn, tiến trình đơn, trạng thái thanh toán/giao nhận; kết quả xử lý phản ánh, tình trạng hoàn tiền và thông báo liên quan.

Liên quan: YC-01, YC-04–YC-07; FR-001, FR-018–FR-027, FR-030–FR-034.

#### E2. Nhà bán — External

Nhà bán chịu trách nhiệm cung cấp thông tin về doanh nghiệp/hộ kinh doanh, sản phẩm và hàng có thể giao. Có tài khoản nhà bán không đồng nghĩa đã có quyền mở bán.

  - **F03 · Nhà bán → P0:** Hồ sơ đăng ký và tài liệu bổ sung; thông tin sản phẩm, thành phần, ảnh nhãn và cách bảo quản; giá, số lượng, lô và hạn dùng; xác nhận hoặc từ chối đơn; giải trình và bằng chứng khi bị phản ánh.
  - **F04 · P0 → Nhà bán:** Kết quả xét duyệt và lý do; phần hồ sơ cần bổ sung; nhắc giấy tờ đến hạn rà soát; trạng thái sản phẩm/quyền bán và kết quả cập nhật giá/lô; đơn của shop cần xử lý; yêu cầu giải trình và kết quả hỗ trợ có liên quan.

Liên quan: YC-01–YC-03, YC-05–YC-07; FR-002–FR-017, FR-024, FR-028, FR-030, FR-033.

#### E3. Nhân viên kiểm duyệt — Internal

Nhân viên được phân quyền xem bằng chứng và ra quyết định nghiệp vụ. Phần mềm tổ chức hồ sơ và áp dụng quyết định; phần mềm không tự kết luận sản phẩm là chay chỉ từ một ảnh.

  - **F05 · Kiểm duyệt → P0:** Yêu cầu bổ sung; kết quả duyệt/từ chối nhà bán hoặc sản phẩm; lý do và kết luận kiểm tra; quyết định kiểm tra lại hoặc tạm ngừng theo quyền được cấp.
  - **F06 · P0 → Kiểm duyệt:** Hồ sơ và sản phẩm chờ xét; giấy tờ gắn đúng đối tượng; lịch sử thay đổi và quyết định; cảnh báo tài liệu đến hạn; phản ánh hoặc đơn liên quan cần tra cứu để xét lại.

Liên quan: YC-02, YC-03, YC-07–YC-09; FR-005–FR-016, FR-035, FR-036, FR-039, FR-040.

#### E4. Nhân viên hỗ trợ — Internal

Nhân viên hỗ trợ tiếp nhận vụ việc, làm rõ thông tin và ghi nhận phương án xử lý. Quyền xử lý phản ánh không tự động bao gồm quyền duyệt nhà bán hoặc quyết định mọi khoản hoàn tiền.

  - **F07 · Hỗ trợ → P0:** Ghi nhận giải trình và kết quả xác minh; cập nhật tiến trình xử lý; đề xuất hoặc quyết định xử lý/hoàn tiền theo thẩm quyền; yêu cầu tạm ẩn sản phẩm hoặc khóa lô nếu được cấp quyền.
  - **F08 · P0 → Hỗ trợ:** Phản ánh của khách, mã đơn và hàng liên quan; ảnh/bằng chứng, giải trình nhà bán; lịch sử giao dịch và hỗ trợ; các đơn có thể bị ảnh hưởng và tình trạng hoàn tiền cần theo dõi.

Liên quan: YC-01, YC-07, YC-09; FR-005, FR-032–FR-036, FR-039, FR-040.

#### E5. Quản lý / quản trị viên — Internal

Quản lý theo dõi hoạt động và quyết định các vấn đề thuộc thẩm quyền. Quản trị viên quản lý quyền và cấu hình. Đây là hai vai trò được gom trong một tác nhân để sơ đồ dễ đọc; không mặc định một người có tất cả quyền.

  - **F09 · Quản lý/quản trị → P0:** Cấp hoặc thu hồi quyền; cấu hình loại giấy tờ và danh mục phân loại; quyết định ngừng/mở lại quyền bán; khoảng thời gian và điều kiện tra cứu báo cáo; quyết định xử lý cần thẩm quyền quản lý.
  - **F10 · P0 → Quản lý/quản trị:** Kết quả cập nhật quyền/cấu hình và áp dụng quyết định; báo cáo đơn, giá trị hàng đã bán, hủy và hoàn tiền; việc chờ xử lý; chỉ số giao đúng hẹn, hủy do nhà bán, phản ánh đã xác minh; cảnh báo và lịch sử thao tác quan trọng.

Liên quan: YC-02, YC-08–YC-10; FR-010, FR-011, FR-036–FR-040; NFR-004, NFR-007, NFR-010.

#### E6. Dịch vụ thanh toán — External, có thể mô phỏng

Dịch vụ thanh toán xử lý giao dịch tiền theo cơ chế của đối tác. P0 liên kết kết quả với đơn hàng và theo dõi trạng thái; việc khách bấm “đã trả tiền” không đủ để sàn tự coi giao dịch là thành công.

  - **F11 · P0 → Dịch vụ thanh toán:** Mã đơn/mã giao dịch, số tiền, thông tin cần để đối chiếu hoặc khởi tạo thanh toán; dữ liệu yêu cầu hoàn tiền đã được chấp thuận khi phương án kết nối hỗ trợ. Trong đồ án, đây có thể là dữ liệu gửi tới bộ mô phỏng.
  - **F12 · Dịch vụ thanh toán → P0:** Mã tham chiếu và kết quả chờ/thành công/thất bại; số tiền, thời điểm giao dịch và trạng thái hoàn tiền. Kết quả phải gắn đúng đơn; chưa có xác nhận thì không chuyển thành thành công.

Liên quan: YC-06, YC-07, YC-10D, YC-10G; FR-027, FR-034; NFR-005, NFR-014, NFR-015. Truyền lệnh thanh toán/hoàn tiền thật là phần tích hợp sau nếu nhóm chỉ làm bản mô phỏng.

#### E7. Đơn vị giao hàng — External, có thể mô phỏng

Đơn vị giao hàng thực hiện việc lấy và giao hàng. P0 theo dõi dữ liệu vận chuyển; không trực tiếp điều xe, bố trí tuyến hoặc thực hiện giao nhận vật lý.

  - **F13 · P0 → Đơn vị giao hàng:** Mã phiên báo phí hoặc thông tin đơn cần giao, nơi lấy và nơi nhận, người liên hệ cần thiết, thông tin kiện hàng và yêu cầu tạo, hủy hoặc tra cứu vận đơn. Chỉ gửi dữ liệu cần cho giao nhận.
  - **F14 · Đơn vị giao hàng → P0:** Mã vận đơn, phí giao nếu lấy từ đối tác, trạng thái và thời điểm giao; kết quả giao thành công/không thành công và lý do. Khi chưa kết nối thật, người được phân quyền hoặc bộ mô phỏng cung cấp dữ liệu này.

Liên quan: YC-05, YC-06, YC-08, YC-10G; FR-023, FR-029, FR-038; NFR-014–NFR-016.

### 3. Những ranh giới cần hiểu đúng

  - Duyệt nhà bán và duyệt sản phẩm là hai quyết định riêng. Một shop được tham gia không làm toàn bộ sản phẩm của shop tự động đủ điều kiện bán.
  - Tài liệu được lưu trong hệ thống chưa đồng nghĩa tài liệu đã được xác thực. Nhân viên phải kiểm tra nguồn, đối tượng áp dụng và thời hạn khi có. Thiếu hoặc mâu thuẫn thông tin thì giữ trạng thái chưa rõ/cần bổ sung.
  - Đơn vị cấp chứng nhận và phòng kiểm nghiệm chưa được vẽ thành tác nhân vì bộ yêu cầu hiện tại chưa có trao đổi dữ liệu trực tiếp với họ. Giấy tờ vào P0 qua nhà bán; việc liên hệ xác minh bên ngoài do người phụ trách thực hiện. Chỉ thêm tác nhân này khi nhóm quyết định có luồng trao đổi trực tiếp.
  - Thông báo trong phạm vi hiện tại có thể là thông báo trên sàn. Chưa mặc định tích hợp thêm dịch vụ SMS, email hay tổng đài. Sơ đồ cũng không mô tả dòng tiền trực tiếp giữa khách, ngân hàng và nhà bán, vì đó là hoạt động ngoài phần mềm sàn.




## In/Out Scope

1. In Scope — Phần thuộc hệ thống

#### IN-01. Quản lý dữ liệu dùng chung

Lưu tài khoản, địa chỉ nhận hàng, hồ sơ nhà bán, sản phẩm và giấy tờ liên quan. Liên kết nhà bán/sản phẩm với đơn và phản ánh để nhân viên tra cứu đúng vụ việc. Hồ sơ của các nhà bán vẫn tách quyền truy cập.

Cơ sở: YC-01 · FR-001–FR-005.

#### IN-02. Tiếp nhận và quản lý quyền bán

Cho nhà bán nộp và bổ sung hồ sơ; cho người có quyền duyệt/từ chối, ghi lý do và ngừng/mở lại quyền bán. Theo dõi ngày cần rà soát và hạn của giấy tờ khi có. Quản lý danh sách hồ sơ cần nộp bằng cấu hình trong phạm vi đã định.

Cơ sở: YC-02 · FR-006–FR-011.

#### IN-03. Quản lý và kiểm duyệt từng sản phẩm

Lưu thành phần, ảnh nhãn, cách bảo quản, giá, quy cách và cách ăn phù hợp. Ghi riêng trạng thái có / có thể có / không có / chưa rõ cho trứng, sữa, mật ong và nguyên liệu cần tránh; thông tin ảnh hưởng đến duyệt phải được kiểm tra lại khi sửa. Quản lý số lượng và hạn dùng theo lô ở mức dữ liệu; chặn lô hết hạn hoặc bị khóa, chỉ cho mua sản phẩm đã duyệt thuộc nhà bán đang có quyền bán.

Cơ sở: YC-03 · FR-012–FR-017.

#### IN-04. Tìm và chọn hàng theo nhu cầu ăn chay

Tìm theo từ khóa/danh mục, lọc theo cách ăn và nguyên liệu cần tránh; sắp xếp theo giá mà giữ bộ lọc. Trang sản phẩm thể hiện thông tin thiết yếu và nội dung đã được kiểm tra. Dữ liệu chưa rõ không được tự coi là đáp ứng bộ lọc loại trừ.

Cơ sở: YC-04 · FR-018–FR-021.

#### IN-05. Giỏ hàng và đơn theo từng nhà bán

Thêm/bỏ sản phẩm, sửa số lượng, hiển thị tiền hàng, phí và tổng tiền. Khi xác nhận phải kiểm tra lại giá, hàng còn và quyền bán; lưu thông tin tại lúc mua và phần đơn theo từng shop. Theo dõi tiến trình, hủy theo trạng thái cho phép và trả lại số lượng đã giữ; tránh tạo đơn trùng hoặc bán vượt tồn.

Cơ sở: YC-05 · FR-022–FR-026; NFR-006, NFR-018.

#### IN-06. Theo dõi thanh toán, giao nhận và thông báo

Ghi nhận trạng thái thanh toán đúng đơn, nhà bán xác nhận/từ chối giao, trạng thái và thời điểm giao nhận. Thông báo đúng người khi hồ sơ/đơn/vụ việc thay đổi. Bản đồ án có thể dùng dữ liệu mô phỏng và nhập có phân quyền; cần ghi rõ nguồn, không biến dữ liệu chưa xác nhận thành giao dịch thành công.

Cơ sở: YC-06 · FR-027–FR-030; NFR-014, NFR-015.

#### IN-07. Đánh giá, phản ánh và xử lý sau bán

Cho người mua đã hoàn tất đơn đánh giá; tiếp nhận phản ánh có mã đơn và bằng chứng. Lưu giải trình, kết quả xác minh, cách xử lý, yêu cầu hoàn tiền đã được chấp thuận và kết quả liên quan. Cho người có quyền tạm ẩn sản phẩm/khóa lô, tìm các đơn bị ảnh hưởng; phần mềm không tự kết luận gian lận chỉ từ một phản ánh.

Cơ sở: YC-07 · FR-031–FR-035.

#### IN-08. Báo cáo phục vụ vận hành

Tổng hợp hồ sơ chờ duyệt, tài liệu cần rà soát, phản ánh chưa xử lý, số đơn, giá trị hàng đã bán, hủy và hoàn tiền theo kỳ. Theo dõi giao đúng hẹn, hủy do nhà bán và phản ánh đã xác minh khi dữ liệu đủ. Đây là báo cáo vận hành dựa trên giao dịch của sàn, không phải hệ thống kế toán đầy đủ.

Cơ sở: YC-08 · FR-036–FR-038.

#### IN-09. Phân quyền và lịch sử quyết định

Cấp/thu hồi quyền theo vai trò, giới hạn dữ liệu được xem/sửa và lưu người thực hiện, thời điểm, lý do của thay đổi quan trọng. Kiểm duyệt, hỗ trợ và quản trị chỉ làm phần được cấp quyền. Bảo vệ giấy tờ, địa chỉ và lịch sử; không công khai dữ liệu cá nhân riêng trong đánh giá hoặc báo cáo tổng hợp.

Cơ sở: YC-09 · FR-039–FR-040; NFR-004, NFR-005, NFR-007, NFR-016.

#### IN-10. Chất lượng của các chức năng trên

Phân tích đầy đủ 18 NFR theo YC-10A–YC-10H: tốc độ/tải, dễ dùng, bảo mật, dữ liệu đáng tin cậy, cấu hình, mở rộng, kết nối và cập nhật kiểm duyệt. Phiên bản đầu ưu tiên các dòng Must; các dòng Should là đề xuất bổ sung theo nguồn lực. Những mốc chưa đo là mục tiêu cần chốt, không phải cam kết đã đạt; độ sẵn sàng theo tháng và mở rộng 10.000 sản phẩm thuộc giai đoạn triển khai sau.

Cơ sở: YC-10A–YC-10H · NFR-001–NFR-018.

### 2. Out of Scope — Phần không thuộc phiên bản đồ án

#### OUT-01. Kiểm nghiệm và cấp chứng nhận thực phẩm

Không xây phòng kiểm nghiệm, không tự cấp giấy chứng nhận hoặc tự xác minh mọi giấy tờ bằng một thuật toán. Kiểm tra thực địa, thử thành phần và xác minh với đơn vị cấp giấy do người/tổ chức có năng lực thực hiện. Trong sàn chỉ lưu bằng chứng, kết quả xét duyệt và lịch sử; giấy an toàn thực phẩm không tự chứng minh thành phần là chay.

#### OUT-02. Sản xuất, kho và vận chuyển vật lý

Không điều hành sản xuất, thu mua nguyên liệu, kho của nhà bán, chuỗi lạnh, đội xe hoặc tối ưu tuyến. Nhà bán và đối tác chịu trách nhiệm bảo quản, đóng gói, lấy và giao hàng. Sàn vẫn quản lý số lượng, lô, hạn dùng và trạng thái giao nhận ở mức dữ liệu; không mở rộng phiên bản đầu sang món nấu theo yêu cầu hoặc thực phẩm cần bảo quản lạnh.

#### OUT-03. Nghiệp vụ tiền tệ của ngân hàng/đơn vị thanh toán

Không xây ví điện tử, hệ thống ngân hàng, giữ tiền ký quỹ, cấp tín dụng, quyết toán hay cơ chế chia tiền tự động cho nhiều nhà bán. Việc thu/chuyển/hoàn tiền thật do đối tác thực hiện. Sàn theo dõi yêu cầu đã được chấp thuận và kết quả gắn đúng đơn; mô phỏng không được ghi như tiền đã thực chuyển.

#### OUT-04. Kết nối dịch vụ thật bắt buộc

Phiên bản đồ án chưa cam kết ký hợp đồng và tích hợp thật với cổng thanh toán, hãng vận chuyển, SMS/email hoặc cơ quan cấp chứng nhận. Phần ghi nhận trạng thái và định dạng trao đổi vẫn thuộc In Scope. Nếu triển khai thật, nhóm cần chọn đối tác và bổ sung đặc tả kết nối, xác thực và xử lý sai lệch; việc này chưa được coi là đã hoàn thành.

#### OUT-05. ERP và quản trị doanh nghiệp đầy đủ

Không làm hệ thống kế toán, hóa đơn thuế, nhân sự, lương, mua hàng hoặc đồng bộ mọi ERP của nhà bán. Báo cáo đơn, hủy, hoàn và dịch vụ nhà bán có trong sàn chỉ phục vụ vận hành theo phạm vi IN-08.

#### OUT-06. Tính năng thương mại chưa có trong bộ yêu cầu

Chưa đưa vào phiên bản đầu các tính năng livestream, đấu giá, quảng cáo trả phí, sàn quốc tế, AI tự duyệt thực phẩm, blockchain truy xuất hoặc hệ thống khuyến mãi phức tạp. Ý tưởng “giống Shopee” được dùng để định hướng thao tác mua hàng quen thuộc; không có nghĩa sao chép toàn bộ tính năng Shopee.

#### OUT-07. Tư vấn y khoa và bảo đảm an toàn tuyệt đối

Không chẩn đoán, kê chế độ ăn hay bảo đảm một sản phẩm phù hợp mọi bệnh lý/dị ứng. Sàn trình bày dữ liệu thành phần và bằng chứng có thể kiểm tra theo quy tắc đã thống nhất. Khái niệm “uy tín” không được thay thành lời hứa mọi sản phẩm luôn an toàn hoặc không bao giờ có gian lận.

#### OUT-08. Cam kết quy mô và vận hành thật ngay trong đồ án

Không coi các mục tiêu 99% thời gian hoạt động theo tháng hoặc 10.000 sản phẩm là năng lực đã có của bản demo. NFR-011 và NFR-013 vẫn nằm trong phần phân tích để định hướng triển khai sau; việc đo trong môi trường thật, trực vận hành và cam kết dịch vụ chỉ thực hiện ở giai đoạn đó.

### 3. Ví dụ kiểm tra ranh giới phạm vi

  - Shop gửi giấy tờ: tải lên và lưu đúng hồ sơ nằm trong sàn; gọi đơn vị cấp giấy hoặc đến nơi sản xuất để xác minh là việc bên ngoài. Kết quả xác minh được người có quyền ghi lại trong sàn.
  - Khách mua sản phẩm: tìm kiếm, kiểm tra quyền bán, tạo đơn và giữ số lượng nằm trong sàn; đóng gói và chở hàng do nhà bán/đơn vị giao hàng làm. Mã vận đơn và trạng thái được đưa trở lại sàn.
  - Phát hiện lô có vấn đề: lưu phản ánh, khóa lô để không bán tiếp, tìm đơn bị ảnh hưởng và thông báo nằm trong sàn; lấy lại hàng vật lý và hoàn tiền thực tế do các bên phụ trách làm. Sàn theo dõi kết quả, không chỉ ghi “đã xử lý” khi chưa có căn cứ.

### 4. Các giả định cần nhóm thống nhất

  - Nhóm đóng vai trò xây hệ thống cho đơn vị vận hành sàn; không mặc định sàn sở hữu toàn bộ hàng hoặc tự làm nhà vận chuyển.
  - Danh mục giấy tờ, tiêu chuẩn xét duyệt, nhóm ăn chay, quy tắc hủy và thẩm quyền hoàn tiền phải được nhóm chốt. Các mô tả trên là phạm vi đề xuất, chưa phải chính sách pháp lý hoặc nghiệp vụ đã được bên ngoài xác nhận.
  - Một người trong bản demo có thể đảm nhận nhiều vai trò, nhưng quyền kiểm duyệt, hỗ trợ và quản trị vẫn phải phân biệt trong mô hình.
  - Dữ liệu mô phỏng phải được đánh dấu. Các luồng với E6/E7 cần thử cả chờ xử lý, thất bại và mất kết nối, không chỉ tình huống thành công.



user chụp hình sản phẩm, có label, so với hồ sơ cty đăng kí => approve cho lên sàn

tìm kiếm bằng hình ảnh

vegan và vegaterian

## Tab 9

## Phát triển hai chức năng trọng tâm của sàn

Đặc tả thiết kế dựa trên hai yêu cầu gốc trong ảnh đính kèm. FR-014 phục vụ nhà bán và nhân viên kiểm duyệt. FR-018 phục vụ người mua. Phạm vi đề xuất cho đồ án là thực phẩm bao gói sẵn có nhãn đọc được và có dữ liệu mẫu trong danh mục sàn.

## FR-014 — Kiểm duyệt sản phẩm từ ảnh bao bì và thông tin khai báo

Nhà bán có thể bắt đầu bằng việc chụp bao bì. Hệ thống tự đọc thông tin, điền nháp các trường nhận diện được và đánh dấu mục cần kiểm tra. Nhà bán xác nhận thông tin, bổ sung phần thiếu và nộp hồ sơ. Nhân viên kiểm duyệt xem bằng chứng và quyết định duyệt, yêu cầu bổ sung hoặc từ chối.

### Dữ liệu đầu vào và cơ chế đối chiếu

**1. Thu ảnh theo từng mặt.** Yêu cầu ảnh mặt trước để nhận diện tên và phiên bản, ảnh mặt có bảng thành phần và cảnh báo, ảnh mã vạch nếu có. Một ảnh đủ dùng khi chứa toàn bộ thông tin cần thiết và đọc rõ. Nếu ảnh nhòe, lóa hoặc mất góc, báo chính xác vùng cần chụp lại. Trường không có trên ảnh được ghi là chưa đọc được.

**2. Đọc ảnh thành dữ liệu có cấu trúc.** OCR là công nghệ đọc chữ trong ảnh. Hệ thống phát hiện vùng chữ, chỉnh xoay/cắt ảnh và trích tên, thương hiệu, quy cách, danh sách thành phần, cảnh báo và tuyên bố chay nếu có. Mã vạch được đọc bằng bộ giải mã riêng. Mỗi giá trị đi kèm ảnh và vùng chữ gốc để nhân viên bấm xem. Có thể thử PaddleOCR có hỗ trợ tiếng Việt và một thư viện đọc mã vạch EAN/UPC.

**3. So sánh theo từng trường.** Chuẩn hóa chữ hoa/thường và đơn vị trước khi đối chiếu, chẳng hạn 0,25 kg và 250 g. Kiểm tra riêng tên, phiên bản, quy cách, thành phần và loại chay khai báo. Trường thành phần cần giữ nguyên câu gốc và ngữ cảnh. Ví dụ, “có chứa sữa” và “có thể chứa sữa” là hai loại thông tin khác nhau, cần áp dụng đúng quy tắc của sàn.

**4. Giữ nguồn dữ liệu tách biệt.** Lưu ảnh gốc, kết quả OCR, khai báo của nhà bán và giá trị đã được nhân viên xác nhận. Nếu nhà bán dùng dữ liệu OCR để điền nháp rồi xác nhận, sự trùng khớp chỉ cho thấy dữ liệu được chép nhất quán từ ảnh. Để phát hiện mâu thuẫn thực sự, đối chiếu các trường đã khai báo độc lập, tuyên bố của nhà bán, giấy tờ áp dụng hoặc dữ liệu tham chiếu đã xác minh khi có.

### Kết quả sàng lọc và quyền quyết định

**Đủ thông tin để xét.** Các trường bắt buộc đã có, ảnh rõ và chưa phát hiện mâu thuẫn theo bộ quy tắc. Hệ thống đưa hồ sơ vào hàng chờ xét và hiển thị lý do. Nhân viên kiểm tra vùng ảnh gốc và giấy tờ cần thiết rồi quyết định.

**Cần bổ sung.** Thiếu ảnh bảng thành phần, chữ đọc không chắc, nguồn phụ gia chưa rõ hoặc giấy tờ cần thiết chưa đủ. Hệ thống chỉ ra trường cần bổ sung để nhà bán chụp lại hoặc cung cấp tài liệu phù hợp. Hồ sơ tiếp tục ở trạng thái chờ.

**Có mâu thuẫn.** Ví dụ, nhà bán khai “thuần chay” nhưng ảnh nhãn ghi “bột sữa”. Hệ thống gắn cờ tại dòng chữ tương ứng và chặn chuyển sang bán. Nhân viên kiểm tra OCR, phiên bản bao bì và tài liệu rồi yêu cầu sửa hồ sơ, bổ sung hoặc từ chối theo chính sách.

Khi duyệt, lưu người duyệt, thời điểm, lý do và phiên bản hồ sơ đã xét. Nếu nhà bán đổi thành phần, loại chay hoặc bao bì làm thay đổi bằng chứng, tạo phiên bản mới và kích hoạt xét lại theo FR-016. Chỉ phiên bản có quyết định hợp lệ mới được đưa vào danh mục tìm kiếm theo điều kiện của sàn.

### Khả thi với đồ án

Khả thi ở mức tự động đọc, điền nháp, phát hiện một số mâu thuẫn rõ và ưu tiên hồ sơ cần xem. Có thể dùng mô hình OCR huấn luyện sẵn cùng bộ quy tắc đơn giản, thử trên vài nhóm hàng như mì, bánh và đồ uống đóng gói. Một ảnh mặt trước, mã vạch hoặc logo “vegan” riêng lẻ chỉ là dữ liệu nhận diện. Ảnh chỉ phản ánh phần nhãn nhìn thấy. Xác minh nguồn gốc nguyên liệu, hồ sơ và độ tin cậy của ảnh cần bằng chứng bổ sung.

Bản demo nên có ảnh rõ và ảnh lỗi, nhãn thiếu, phiên bản bao bì khác nhau, khai báo mâu thuẫn và trường hợp cảnh báo “có thể chứa”. So sánh dữ liệu OCR với dữ liệu chép tay theo từng trường, đồng thời ghi nhận mâu thuẫn quan trọng bị bỏ sót. Nếu OCR không đọc được, nhà bán nhập tay và nhân viên xem ảnh gốc. Giữ bước quyết định của nhân viên trong phạm vi FR-014.

## FR-018 — Tìm kiếm bằng từ khóa và bằng hình ảnh

Giữ tìm kiếm theo từ khóa, tên và danh mục làm chức năng cơ bản. Thêm nút máy ảnh để người mua chụp hoặc tải ảnh, cắt vùng sản phẩm rồi xem ứng viên phù hợp trong danh mục sàn. Nếu mục tiêu là tìm đúng sản phẩm, ưu tiên mã và thông tin nhận diện. Nếu mục tiêu là tìm sản phẩm tương tự, xếp hạng theo độ liên quan và hiển thị rõ loại kết quả.

### Hai luồng tìm kiếm

**Từ khóa.** Chuẩn hóa dấu tiếng Việt, chữ hoa/thường và khoảng trắng phục vụ tra cứu. Tìm trên tên, thương hiệu, mã sản phẩm, danh mục và từ đồng nghĩa đã kiểm soát. Ưu tiên trùng mã hoặc tên đầy đủ, rồi mở rộng sang các kết quả gần nghĩa. Áp dụng bộ lọc loại chay và thành phần trên dữ liệu đã được xác minh theo FR-019.

**Hình ảnh, bước 1.** Cắt ảnh vào một sản phẩm để giảm nhiễu từ phông nền và vật thể khác. Nếu thấy mã vạch, đọc mã và tra danh mục. Nếu thấy chữ, OCR tên, thương hiệu, hương vị hoặc dung tích để tạo truy vấn từ khóa. Mã vạch và chữ trên ảnh là tín hiệu nhận diện, cần đối chiếu với biến thể trong danh mục.

**Hình ảnh, bước 2.** Mã hóa ảnh truy vấn và ảnh danh mục bằng cùng mô hình đã huấn luyện sẵn như CLIP. Mỗi ảnh thành một dãy số gọi là vector đặc trưng. Hệ thống dùng độ tương đồng cosine để xếp ảnh danh mục theo mức gần với ảnh người dùng. Có thể tính sẵn vector ảnh danh mục và so trực tiếp bằng NumPy với danh mục nhỏ. Chỉ cần cân nhắc chỉ mục tìm kiếm vector khi danh mục lớn hơn hoặc đo được truy vấn đã chậm.

**Hình ảnh, bước 3.** Xếp hạng theo thứ tự bằng chứng. Ưu tiên ứng viên có mã khớp và thông tin phiên bản nhất quán, tiếp theo là ứng viên khớp tên/thương hiệu và có ảnh gần. Nếu chỉ gần về hình, gắn nhãn “Tương tự về hình ảnh”. Sản phẩm cùng nhóm nhưng bao bì khác có thể xuất hiện trong mục “Cùng danh mục”, dựa trên danh mục đã lưu. Khi tín hiệu mâu thuẫn hoặc yếu, yêu cầu người mua xác nhận phiên bản, chụp rõ hơn hoặc tìm bằng chữ.

### Điều kiện hiển thị và ví dụ

Chỉ trả các sản phẩm đang đủ điều kiện hiển thị theo trạng thái danh mục. Kiểm tra lại trạng thái ngay trước khi trả kết quả để hồ sơ vừa bị tạm ngừng không xuất hiện từ dữ liệu tìm kiếm cũ. Loại chay và bộ lọc thành phần lấy từ dữ liệu sản phẩm đã xét. Nếu người dùng bật bộ lọc loại trừ, mặt hàng có thành phần chưa rõ không được coi là phù hợp.

Ví dụ, người mua chụp hộp bánh có bao bì giống hai biến thể cacao và cacao sữa. Nếu mã vạch hoặc chữ trên ảnh khớp rõ với một biến thể trong danh mục, ưu tiên biến thể đó. Nếu ảnh chỉ cho thấy màu hộp, hiển thị các ứng viên đủ điều kiện với nhãn “Tương tự về hình ảnh”. Khi bật bộ lọc thuần chay, chỉ giữ ứng viên có trạng thái thuần chay đã được xác minh.

### Khả thi với đồ án

**Triển khai theo hai mức.** Mức cơ bản gồm tìm bằng chữ và tìm từ ảnh qua OCR hoặc mã vạch. Mức nâng cao thêm xếp hạng theo độ giống hình ảnh bằng mô hình có sẵn. Nếu mới hoàn thành mức cơ bản, mô tả demo là “đọc mã/chữ từ ảnh để tra cứu”, vì tính năng gợi ý theo hình dáng và màu sắc cần bước so vector riêng.

Thử với danh mục nhỏ có nhiều góc chụp và cả các biến thể bao bì gần giống. Tách ảnh truy vấn do người dùng chụp khỏi ảnh danh mục để tránh kết quả quá lạc quan. Có thể đo tỷ lệ tìm thấy đúng sản phẩm trong 5 kết quả đầu, mức liên quan của gợi ý và thời gian phản hồi. Ghi riêng ảnh chứa sản phẩm ngoài danh mục để kiểm tra trường hợp hệ thống nên trả “chưa tìm thấy”.

## Cách ghép hai chức năng trong bản demo

Giao diện nhận ảnh và hiển thị kết quả cho từng vai trò. Lớp xử lý thực hiện OCR, đối chiếu, lưu quyết định hoặc xếp hạng tìm kiếm. Lớp dữ liệu lưu hồ sơ theo phiên bản, ảnh bằng chứng, trạng thái duyệt và vector ảnh danh mục. Quy trình trình diễn có thể đi từ nhà bán nộp ảnh, nhân viên xử lý một mâu thuẫn, sản phẩm được duyệt rồi người mua tìm thấy bằng chữ hoặc ảnh. Có thể thêm tình huống tạm ngừng bán để kiểm tra tác động đến kết quả tìm kiếm.

### Tài liệu kỹ thuật tham khảo

[PaddleOCR — Nhận dạng chữ đa ngôn ngữ, gồm tiếng Việt](https://www.paddleocr.ai/v3.3.0/en/version3.x/algorithm/PP-OCRv5/PP-OCRv5_multi_languages.html)

[Google ML Kit — Đọc mã vạch EAN và UPC](https://developers.google.com/ml-kit/vision/barcode-scanning)

[OpenAI CLIP — Mô hình mã hóa ảnh huấn luyện sẵn
](https://github.com/openai/CLIP)
