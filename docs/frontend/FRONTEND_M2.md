# Bàn giao M2 cho frontend: sản phẩm (UC02) và giá, lô hàng (UC04)

Tài liệu này nối tiếp [`FRONTEND_M1.md`](FRONTEND_M1.md). Cách chạy backend, đăng nhập, gửi token, định dạng lỗi và ngày giờ **giữ nguyên như M1** (mục 2, 3, 8 của M1). Ở đây chỉ mô tả phần mới. Mọi endpoint, tên trường và mã lỗi lấy từ code M2 và được test tự động đối chiếu với [`openapi.json`](openapi.json).

Mục lục
1. [M2 có gì](#1-m2-có-gì)
2. [Vòng đời một sản phẩm](#2-vòng-đời-một-sản-phẩm)
3. [Màn hình ↔ use case ↔ API](#3-màn-hình--use-case--api)
4. [Gửi ảnh nhãn và giấy tờ sản phẩm (multipart)](#4-gửi-ảnh-nhãn-và-giấy-tờ-sản-phẩm-multipart)
5. [Các trạng thái và cách hiển thị](#5-các-trạng-thái-và-cách-hiển-thị)
6. [Kịch bản demo M2](#6-kịch-bản-demo-m2)
7. [Những điểm M2 chưa có](#7-những-điểm-m2-chưa-có)

---

## 1. M2 có gì

- **UC02 – Duyệt sản phẩm:** nhà bán tạo sản phẩm, nhập nội dung nhãn, khai báo nguyên liệu cần tránh, tải ảnh nhãn và giấy tờ, rồi nộp. Hệ thống đọc ảnh nhãn bằng OCR và **cảnh báo** khi nhãn mâu thuẫn với khai báo. Moderator xem ảnh gốc và quyết định: **duyệt** (APPROVE), **yêu cầu bổ sung** (REQUEST_MORE) hoặc **từ chối** (REJECT).
- **UC04 – Cập nhật giá và lô hàng:** đổi giá (không cần duyệt lại), thêm lô (mã lô, hạn dùng, số lượng), sửa số lượng và hạn dùng.
- **Sản phẩm có mua được không:** mọi sản phẩm trả về `is_purchasable` và `purchase_blocks` (lý do chưa mua được). M3 (tìm kiếm) và M5 (đặt hàng) dùng đúng quy tắc này.

**Ai làm gì:**

| Tài khoản | Việc trong M2 |
|---|---|
| `SELLER` | Tạo và sửa sản phẩm, ảnh nhãn, giấy tờ, lô hàng, giá; nộp phiên bản |
| `STAFF` có quyền `PRODUCT_REVIEW` (vai trò Moderator) | Xem hàng chờ, xem chi tiết kèm OCR và cảnh báo, ra quyết định |
| `STAFF` có quyền `DOCUMENT_CHECK` | Kiểm tra giấy tờ sản phẩm, dùng lại API của M1 |

Administrator **không** có quyền duyệt sản phẩm theo mặc định.

---

## 2. Vòng đời một sản phẩm

- **Sản phẩm** (`product`) là một mặt hàng cố định của shop, ứng với **một quy cách đóng gói** (ví dụ "Nước tương 500 ml"). Giá, ẩn/hiện và các lô hàng gắn với sản phẩm. **Danh mục cố định** từ lúc tạo; muốn đổi danh mục thì tạo sản phẩm mới.
- **Phiên bản** (`version`) là nội dung cần duyệt: tên, nhãn, thành phần, loại chay, khai báo nguyên liệu cần tránh, ảnh nhãn, giấy tờ. Đánh số `version_no` 1, 2, 3...
- **Bản nháp** (`DRAFT`): chỉ sửa được bản nháp. Mỗi sản phẩm có **tối đa một** bản nháp.
- Muốn sửa một phiên bản đã nộp (đang chờ, đã duyệt, bị yêu cầu bổ sung hay bị từ chối) thì **mở bản nháp mới**. Bản nháp mới được chép từ phiên bản gần nhất, kể cả ảnh, kết quả OCR, khai báo và giấy tờ.
- **Nộp** biến bản nháp thành `PENDING`. Phiên bản cũ đang `PENDING` hoặc `NEED_MORE` chuyển thành `SUPERSEDED`.
- **Duyệt** biến phiên bản thành `APPROVED`; phiên bản `APPROVED` cũ (nếu có) chuyển thành `SUPERSEDED`.
- **Quan trọng:** sản phẩm chỉ mua được khi **phiên bản nộp gần nhất** đang `APPROVED`. Vì vậy khi shop nộp phiên bản 2, sản phẩm **tạm ngừng bán** dù phiên bản 1 vẫn `APPROVED`, cho đến khi phiên bản 2 được duyệt. Hãy báo trước cho shop ở nút "Nộp".

---

## 3. Màn hình ↔ use case ↔ API

### 3.1. Dữ liệu dùng chung

#### Màn hình (thành phần dùng chung): Danh sách nguyên liệu cần tránh
- **API:** `GET /avoid-items` (công khai, không cần token).
- **Nhận:** `[ { "avoid_item_id": 1, "item_name": "Trứng", "is_animal_product": true, "is_mandatory": true }, ... ]`
- Dùng để vẽ bảng khai báo trong form sản phẩm: mỗi dòng một nguyên liệu, chọn một trong `PRESENT` (có), `MAY_CONTAIN` (có thể chứa), `ABSENT` (không có), `UNKNOWN` (chưa rõ). Những dòng `is_mandatory` = true **phải** khai báo trước khi nộp. Có thể đánh dấu dòng `is_animal_product` bằng biểu tượng riêng.

Danh mục và loại giấy tờ dùng lại `GET /categories` và `GET /document-types?applies_to=PRODUCT` của M1.

### 3.2. Nhà bán: sản phẩm (UC02)

#### Màn hình: Danh sách sản phẩm của shop
- **API:** `GET /sellers/me/products`
- **Nhận:** mảng, sản phẩm mới nhất đứng đầu. Mỗi phần tử:
  ```json
  { "product_id": 5, "category": { "category_id": 1, "category_name": "Gia vị và nước chấm" },
    "current_price": 32000, "seller_hidden": false, "staff_hidden": false, "created_at": "2026-12-15T09:10:00+07:00",
    "latest_version": { "version_id": 9, "version_no": 2, "product_name": "Nước tương nấm", "diet_type": "VEGAN",
                        "review_status": "PENDING", "conflict_flag": false, "submitted_at": "2026-12-15T09:30:00+07:00" },
    "approved_version_no": 1, "available_quantity": 360,
    "is_purchasable": false, "purchase_blocks": ["LATEST_VERSION_NOT_APPROVED"] }
  ```
- Nên hiện cột "Đang bán / Chưa bán được". Khi `is_purchasable` là false, hiện lý do theo bảng 5.4.

#### Màn hình: Tạo sản phẩm
- **API:** `POST /sellers/me/products`
- **Gửi** (JSON):
  ```json
  { "category_id": 1, "current_price": 32000,
    "version": { "product_name": "Nước tương nấm", "brand": "Chay An", "manufacturer": "Cơ sở Chay An",
                 "origin": "Việt Nam", "barcode": null, "pack_size": "500 ml",
                 "ingredients_text": "Nước, đậu nành, muối, đường", "warnings_text": "Chứa đậu nành",
                 "storage_instructions": "Nơi khô ráo", "diet_type": "VEGAN",
                 "avoid_statuses": [ { "avoid_item_id": 1, "status": "ABSENT" }, { "avoid_item_id": 2, "status": "ABSENT" } ] } }
  ```
  - `current_price`: số nguyên VND, lớn hơn 0.
  - `brand`, `barcode`, `warnings_text` không bắt buộc. `barcode` gồm 8–14 chữ số.
  - `diet_type`: `VEGAN` (thuần chay) hoặc `VEGETARIAN` (chay, có thể có trứng/sữa/mật ong).
  - Danh mục không cần đã được cấp lúc tạo (shop đang chờ duyệt vẫn tạo nháp được), nhưng **phải được cấp** mới nộp được.
- **Nhận (201):** chi tiết sản phẩm (như màn hình Chi tiết sản phẩm), phiên bản 1 ở trạng thái `DRAFT`.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 SELLER_SUSPENDED` | "Shop đang bị đình chỉ: chỉ được xem, không được thay đổi sản phẩm." |
  | `422 UNKNOWN_CATEGORY` | "Danh mục không tồn tại." |
  | `422 UNKNOWN_AVOID_ITEM` | "Nguyên liệu cần tránh không tồn tại hoặc đã ngừng dùng." (tải lại danh sách) |
  | `422 VALIDATION_ERROR` | Báo dưới từng ô theo `details` |

#### Màn hình: Chi tiết sản phẩm
- **API:** `GET /sellers/me/products/{product_id}`
- **Nhận:** các trường như danh sách, cộng thêm:
  - `versions`: mọi phiên bản, mới nhất đứng đầu (`version_id`, `version_no`, `product_name`, `diet_type`, `review_status`, `conflict_flag`, `submitted_at`).
  - `batches`: các lô (xem 3.4).
- **Lỗi:** `404 PRODUCT_NOT_FOUND`: "Không tìm thấy sản phẩm." Sản phẩm của shop khác cũng trả lỗi này.
- **Nút trên màn hình:**
  - "Sửa nội dung": nếu phiên bản mới nhất là `DRAFT` thì mở nó; nếu không thì gọi "Mở bản nháp mới".
  - "Đổi giá / Ẩn sản phẩm": xem 3.4.

#### Màn hình (hoặc nút): Mở bản nháp mới
- **API:** `POST /sellers/me/products/{product_id}/versions` (không cần body).
- **Nhận (201):** bản nháp mới (dạng như màn hình Sửa bản nháp), `version_no` = số lớn nhất + 1.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 SELLER_SUSPENDED` | Như trên |
  | `404 PRODUCT_NOT_FOUND` | "Không tìm thấy sản phẩm." |
  | `409 DRAFT_EXISTS` | "Sản phẩm đã có một bản nháp; hãy sửa bản nháp đó." `details.version_id` là bản nháp đang có: mở luôn bản đó |

#### Màn hình: Sửa bản nháp
- **Xem:** `GET /sellers/me/versions/{version_id}`. Xem được mọi phiên bản của shop, kể cả phiên bản đã nộp (chỉ đọc).
- **Sửa:** `PATCH /sellers/me/versions/{version_id}`. Chỉ gửi trường muốn đổi, ví dụ `{ "ingredients_text": "...", "avoid_statuses": [ { "avoid_item_id": 4, "status": "UNKNOWN" } ] }`.
  - `avoid_statuses` chỉ thay các nguyên liệu được liệt kê, giữ nguyên các nguyên liệu khác.
  - Không xóa được trường bắt buộc (gửi `null` sẽ bị `422`); gửi `"brand": null` thì xóa thương hiệu.
- **Nhận** (cả xem và sửa), các trường của phiên bản:
  - nội dung nhãn: `product_name`, `brand`, `manufacturer`, `origin`, `barcode`, `pack_size`, `ingredients_text`, `warnings_text`, `storage_instructions`, `diet_type`;
  - `avoid_statuses`: `[ { avoid_item_id, item_name, is_animal_product, status, label_conflict } ]`. `label_conflict` = true khi OCR thấy nhãn mâu thuẫn với khai báo;
  - `images`: ảnh nhãn kèm kết quả OCR (xem 3.3);
  - `documents`: giấy tờ sản phẩm đã gắn (dạng như `GET /sellers/me/documents`);
  - `decisions`: các quyết định của moderator (`decision_type`, `reason`, `decided_at`);
  - `label_check`: `{ conflict_flag, avoid_conflicts: [ { avoid_item_id, item_name, declared, keywords } ], vegetarian_claims }`, chi tiết ở 3.3;
  - `missing_document_types`: giấy bắt buộc của danh mục **chưa gắn** (hoặc chỉ có bản không hợp lệ hay hết hạn);
  - `missing_avoid_items`: nguyên liệu bắt buộc **chưa khai báo**. Phải rỗng mới nộp được.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 SELLER_SUSPENDED` | Như trên |
  | `404 VERSION_NOT_FOUND` | "Không tìm thấy phiên bản sản phẩm." |
  | `409 VERSION_NOT_DRAFT` | "Chỉ sửa hoặc nộp được phiên bản đang là bản nháp." (mở bản nháp mới) |
  | `422 UNKNOWN_AVOID_ITEM` | Như trên |
  | `422 VALIDATION_ERROR` | Báo dưới từng ô |

#### Màn hình (thành phần): Ảnh nhãn và kết quả OCR
- **Tải ảnh:** `POST /sellers/me/versions/{version_id}/images`, multipart (xem mục 4). Mỗi lần tải một ảnh, kèm `face`:
  - `FRONT`: mặt trước;
  - `INGREDIENTS`: bảng thành phần;
  - `BARCODE`: mã vạch;
  - `OTHER`: ảnh khác.

  Phải có ít nhất một ảnh `FRONT` và một ảnh `INGREDIENTS` mới nộp được. Chỉ nhận JPG, PNG, WEBP.
- **Xóa ảnh (chỉ bản nháp):** `DELETE /sellers/me/versions/{version_id}/images/{image_id}`.
- **Nhận** (cả tải và xóa): cả phiên bản như màn hình Sửa bản nháp. Mỗi ảnh trong `images` có:
  - `image_id`, `face`, `file_url`, `uploaded_at`;
  - `ocr_text`: toàn bộ chữ đọc được, hoặc `null` nếu máy chủ không có OCR;
  - `ocr_fields`: `[ { field_name, read_value, read_status, confidence, box_x, box_y, box_w, box_h } ]`.
    - `read_status` là `READ` (đọc được) hoặc `UNREADABLE` (không đọc được, **không đoán**).
    - Khung `box_*` là vùng chữ trên ảnh gốc, tính bằng pixel: có thể vẽ khung đè lên ảnh để người xem bấm vào.
    - `NAME` và `BRAND` hiện luôn là `UNREADABLE`; người xem đọc trên ảnh.
- **Xem ảnh:** `GET /product-images/{image_id}/file`, cần token của nhà bán chủ sản phẩm hoặc nhân viên có `PRODUCT_REVIEW`. Cách hiển thị giống file giấy tờ ở mục 4.4 của M1 (tải blob rồi `URL.createObjectURL`).
- **Cảnh báo mâu thuẫn** (`label_check`). Đây **chỉ là cảnh báo**: shop vẫn nộp được, moderator quyết định.
  - `avoid_conflicts`: nhãn có từ khóa động vật (trứng, sữa, mật ong) trong khi shop khai `ABSENT` hoặc `UNKNOWN`. Ví dụ shop khai Sữa = `ABSENT` nhưng nhãn ghi "bột sữa". Sữa thực vật (sữa đậu nành, sữa dừa, sữa hạt...) không bị tính.
  - `vegetarian_claims`: shop khai `VEGAN` nhưng nhãn ghi tuyên bố chỉ dành cho chay thường, như "chay trứng sữa", "lacto", "ovo".
  - `conflict_flag` = true khi có ít nhất một trong hai loại trên. Nên hiện băng cảnh báo màu vàng.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 SELLER_SUSPENDED` | Như trên |
  | `404 VERSION_NOT_FOUND` | "Không tìm thấy phiên bản sản phẩm." |
  | `404 IMAGE_NOT_FOUND` | "Không tìm thấy ảnh nhãn." |
  | `404 FILE_NOT_FOUND` | Khi mở ảnh: "Không tìm thấy tệp." (báo backend) |
  | `409 VERSION_NOT_DRAFT` | Như trên |
  | `422 BAD_FILE_TYPE` | "Ảnh nhãn chỉ nhận JPG, PNG hoặc WEBP." |
  | `422 BAD_FILE_SIZE` | "Tệp rỗng hoặc quá lớn." |
  | `422 VALIDATION_ERROR` | Thiếu `face` hoặc `file`, hoặc `face` sai giá trị |

#### Màn hình (thành phần): Giấy tờ sản phẩm
- **Tải giấy:** `POST /sellers/me/product-documents`, multipart với `data` (JSON) và `file` (xem mục 4). Loại giấy lấy từ `GET /document-types?applies_to=PRODUCT`. Loại có `has_expiry` thì bắt buộc nhập ngày hết hạn. Giấy mới ở trạng thái `UNCHECKED`; moderator kiểm tra bằng `POST /staff/documents/{document_id}/check` như ở M1.
- **Danh sách giấy của shop:** `GET /sellers/me/documents` (M1), gồm cả giấy nhà bán và giấy sản phẩm (giấy sản phẩm có `application_id` = null).
- **Gắn giấy vào bản nháp:** `PUT /sellers/me/versions/{version_id}/documents` với `{ "document_ids": [12, 15] }`. Danh sách gửi lên **thay toàn bộ** danh sách cũ; gửi `[]` để bỏ hết. Một giấy gắn được vào nhiều phiên bản và nhiều sản phẩm.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 SELLER_SUSPENDED` | Như trên |
  | `404 VERSION_NOT_FOUND` | "Không tìm thấy phiên bản sản phẩm." |
  | `404 DOCUMENT_NOT_FOUND` | "Không tìm thấy giấy tờ." (giấy không thuộc shop) |
  | `409 VERSION_NOT_DRAFT` | Như trên |
  | `422 UNKNOWN_DOCUMENT_TYPE` | "Loại giấy tờ không tồn tại." |
  | `422 WRONG_DOCUMENT_KIND` | Chọn nhầm loại giấy nhà bán (giấy nhà bán nộp trong hồ sơ shop) |
  | `422 EXPIRY_REQUIRED` | "Loại giấy này cần ngày hết hạn." |
  | `422 EXPIRY_BEFORE_ISSUE` | "Ngày hết hạn trước ngày cấp." |
  | `422 BAD_FILE_TYPE` | "Chỉ nhận tệp PDF, JPG, PNG hoặc WEBP." |
  | `422 BAD_FILE_SIZE` | "Tệp rỗng hoặc quá lớn." |
  | `422 VALIDATION_ERROR` | Báo dưới từng ô |

#### Màn hình (hoặc nút): Nộp phiên bản
- **API:** `POST /sellers/me/versions/{version_id}/submit` (không cần body).
- **Điều kiện:**
  - shop đang `ACTIVE`;
  - danh mục đã được cấp;
  - có ảnh `FRONT` và ảnh `INGREDIENTS`;
  - đã khai báo mọi nguyên liệu bắt buộc.

  **Thiếu giấy tờ bắt buộc vẫn nộp được**: `missing_document_types` trong kết quả liệt kê giấy còn thiếu, và moderator sẽ yêu cầu bổ sung. Nên hiện danh sách này trước khi bấm nộp.
- **Nhận:** phiên bản với `review_status` = `PENDING` và `submitted_at`.
- **Lỗi:**

  | Mã | Khi nào | Hiển thị |
  |---|---|---|
  | `403 SELLER_SUSPENDED` | Shop bị đình chỉ | Như trên |
  | `404 VERSION_NOT_FOUND` | Sai ID | "Không tìm thấy phiên bản sản phẩm." |
  | `409 VERSION_NOT_DRAFT` | Đã nộp rồi | Như trên |
  | `409 SELLER_NOT_ACTIVE` | Shop đang chờ duyệt, bị từ chối hoặc tạm ngừng | "Shop chưa được quyền bán (trạng thái khác ACTIVE)." |
  | `409 CATEGORY_NOT_GRANTED` | Danh mục chưa được cấp | "Danh mục của sản phẩm chưa được cấp trong phạm vi bán hiện tại của shop." |
  | `422 MISSING_LABEL_PHOTOS` | Thiếu ảnh | "Cần ít nhất ảnh mặt trước (FRONT) và ảnh thành phần (INGREDIENTS)." `details.missing_faces` là các mặt còn thiếu |
  | `422 MISSING_AVOID_DECLARATIONS` | Chưa khai đủ | "Chưa khai báo đủ các nguyên liệu cần tránh bắt buộc." `details` là danh sách `{avoid_item_id, item_name}` |
  | `422 VALIDATION_ERROR` | ID không phải số | Lỗi lập trình |

### 3.3. Moderator: duyệt sản phẩm (UC02)

#### Màn hình: Hàng chờ sản phẩm
- **API:** `GET /staff/product-versions?status=PENDING`. `status` mặc định là `PENDING`; có thể là `NEED_MORE`, `APPROVED`, `REJECTED`, `SUPERSEDED` để làm các tab. Bản nháp không bao giờ hiện với nhân viên.
- **Nhận:** mảng, nộp sớm nhất đứng đầu:
  ```json
  [ { "version_id": 9, "product_id": 5, "version_no": 2, "product_name": "Bánh quy bơ đậu phộng", "diet_type": "VEGAN",
      "conflict_flag": true, "review_status": "PENDING", "submitted_at": "2026-12-15T09:30:00+07:00",
      "seller": { "seller_id": 3, "shop_name": "Bếp Chay Cô Ba", "selling_status": "ACTIVE" },
      "category": { "category_id": 6, "category_name": "Bánh và đồ ăn vặt" }, "missing_document_count": 0 } ]
  ```
  Nên làm nổi bật dòng có `conflict_flag` hoặc `missing_document_count` > 0.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 PERMISSION_DENIED` | Thiếu quyền `PRODUCT_REVIEW`: "Bạn không có quyền thực hiện thao tác này." |
  | `422 VALIDATION_ERROR` | `status` sai giá trị |

#### Màn hình: Chi tiết phiên bản cần duyệt
- **API:** `GET /staff/product-versions/{version_id}`
- **Nhận:** mọi trường của phiên bản (như màn hình Sửa bản nháp phía shop), cộng thêm:
  - `seller`: `{ seller_id, shop_name, selling_status }`; `category`; `current_price`;
  - `approval_blocks`: mã lỗi mà nút "Duyệt" sẽ gặp nếu bấm lúc này (rỗng = duyệt được). Có thể gồm `SELLER_NOT_ACTIVE`, `CATEGORY_NOT_GRANTED`, `MISSING_MANDATORY_DOCUMENTS`, `VEGAN_ANIMAL_PRESENT`. Nên làm mờ nút "Duyệt" và giải thích;
  - `previous_approved_version_id`: phiên bản đang bán hiện tại (nếu có), để so sánh.
- **Gợi ý giao diện:** đặt ảnh gốc (vẽ khung OCR từ `box_*`) cạnh nội dung shop khai báo; hiện `label_check` thành băng cảnh báo; mở và kiểm tra từng giấy tờ bằng `GET /documents/{document_id}/file` và `POST /staff/documents/{document_id}/check` (M1, cần `DOCUMENT_CHECK`).
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 PERMISSION_DENIED` | Như trên |
  | `404 VERSION_NOT_FOUND` | "Không tìm thấy phiên bản sản phẩm." |

#### Màn hình (hoặc hộp thoại): Quyết định phiên bản
- **API:** `POST /staff/product-versions/{version_id}/decision`
- **Gửi:** `{ "decision": "APPROVE", "reason": "Nhãn rõ, khai báo khớp." }`. `decision` là `APPROVE`, `REQUEST_MORE` hoặc `REJECT`. `reason` luôn bắt buộc (1–500 ký tự) vì shop sẽ đọc.
- **Nhận:** chi tiết phiên bản sau quyết định (như màn hình chi tiết).
- **Lỗi:**

  | Mã | Khi nào | Hiển thị |
  |---|---|---|
  | `403 PERMISSION_DENIED` | Thiếu quyền | Như trên |
  | `404 VERSION_NOT_FOUND` | Sai ID | "Không tìm thấy phiên bản sản phẩm." |
  | `409 VERSION_NOT_PENDING` | Người khác đã quyết định, hoặc shop đã nộp phiên bản mới | "Phiên bản này không còn chờ duyệt; hãy mở phiên bản hiện tại." `details.current_pending_version_id` là phiên bản đang chờ (nếu có) |
  | `409 SELLER_NOT_ACTIVE` | Duyệt khi shop không còn `ACTIVE` | "Shop chưa được quyền bán (trạng thái khác ACTIVE)." |
  | `409 CATEGORY_NOT_GRANTED` | Duyệt khi danh mục không còn được cấp | "Danh mục của sản phẩm chưa được cấp..." |
  | `409 MISSING_MANDATORY_DOCUMENTS` | Duyệt khi thiếu giấy bắt buộc **đã kiểm tra hợp lệ**, còn hạn | `details` là danh sách `{doc_type_id, type_name}`; gợi ý chọn REQUEST_MORE |
  | `409 VEGAN_ANIMAL_PRESENT` | Khai `VEGAN` nhưng có trứng/sữa/mật ong ở `PRESENT` | `details` là danh sách `{avoid_item_id, item_name}`; gợi ý REJECT hoặc REQUEST_MORE |
  | `422 VALIDATION_ERROR` | Thiếu `reason`, `decision` sai | Báo dưới ô |

  `REQUEST_MORE` và `REJECT` luôn được phép với phiên bản đang chờ.

### 3.4. Nhà bán: giá, ẩn/hiện, lô hàng (UC04)

#### Màn hình (hoặc hộp thoại): Giá và ẩn/hiện
- **API:** `PATCH /sellers/me/products/{product_id}` với `{ "current_price": 35000 }` và/hoặc `{ "seller_hidden": true }`.
- Đổi giá **không** cần duyệt lại và không tạo phiên bản mới; mỗi lần đổi đều được ghi nhật ký. Ẩn thì sản phẩm thôi bán cho đến khi shop hiện lại.
- **Nhận:** chi tiết sản phẩm.
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 SELLER_SUSPENDED` | Như trên |
  | `404 PRODUCT_NOT_FOUND` | "Không tìm thấy sản phẩm." |
  | `422 VALIDATION_ERROR` | Giá ≤ 0, hoặc gửi trường không được đổi (ví dụ `category_id`) |

#### Màn hình: Lô hàng
- **Danh sách:** nằm trong `batches` của `GET /sellers/me/products/{product_id}`. Mỗi lô:
  ```json
  { "batch_id": 1, "batch_code": "AL01-2611", "expiry_date": "2027-04-14", "quantity_on_hand": 300,
    "reserved_quantity": 0, "available_quantity": 300, "is_locked": false, "is_expired": false,
    "is_sellable": true, "updated_at": "2026-12-15T10:00:00+07:00" }
  ```
  - `available_quantity` = tồn kho trừ phần đang giữ cho đơn hàng (giữ chỗ bắt đầu có từ M4).
  - `is_sellable` = chưa khóa, chưa hết hạn và còn hàng. Lô `is_expired` hoặc `is_locked` không được bán; lô bị khóa (do nhân viên, UC16 ở M6) thì shop không mở khóa được.
- **Thêm lô:** `POST /sellers/me/products/{product_id}/batches` với `{ "batch_code": "AL01-2611", "expiry_date": "2027-04-14", "quantity_on_hand": 300 }`. Thêm được cả khi sản phẩm chưa được duyệt. Lô đã hết hạn vẫn nhập được (để ghi nhận) nhưng không bao giờ được bán.
- **Sửa lô:** `PATCH /sellers/me/batches/{batch_id}`, chỉ đổi được `quantity_on_hand` và `expiry_date`. Mã lô không đổi được; lô không xóa được (đặt số lượng 0 thay vì xóa).
- **Lỗi:**

  | Mã | Hiển thị |
  |---|---|
  | `403 SELLER_SUSPENDED` | Như trên |
  | `404 PRODUCT_NOT_FOUND` | "Không tìm thấy sản phẩm." |
  | `404 BATCH_NOT_FOUND` | "Không tìm thấy lô hàng." |
  | `409 BATCH_CODE_TAKEN` | "Mã lô đã có ở sản phẩm này." |
  | `409 QUANTITY_BELOW_RESERVED` | "Số lượng tồn không được thấp hơn số lượng đã giữ cho đơn hàng." (`details.reserved_quantity`) |
  | `422 VALIDATION_ERROR` | Số lượng âm, ngày sai định dạng, gửi `batch_code` khi sửa |

---

## 4. Gửi ảnh nhãn và giấy tờ sản phẩm (multipart)

Cả hai dùng `multipart/form-data` như mục 5 của M1. Khác biệt: mỗi lần gửi **một** tệp, trong trường tên `file`.

```js
// Ảnh nhãn: trường `face` + `file`
const fd = new FormData();
fd.append("face", "INGREDIENTS");
fd.append("file", fileInput.files[0]);
await fetch(`${API}/sellers/me/versions/${versionId}/images`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: fd });

// Giấy tờ sản phẩm: trường `data` (chuỗi JSON) + `file`
const fd2 = new FormData();
fd2.append("data", JSON.stringify({ doc_type_id: 9, document_no: "KN-001", issuer: "Trung tâm kiểm nghiệm",
                                    issue_date: "2026-01-10", expiry_date: "2027-01-10", review_due_date: null }));
fd2.append("file", pdfInput.files[0]);
await fetch(`${API}/sellers/me/product-documents`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: fd2 });
```

Không tự đặt header `Content-Type`; trình duyệt tự thêm boundary.

---

## 5. Các trạng thái và cách hiển thị

### 5.1. Trạng thái phiên bản (`review_status`)

| Giá trị | Hiển thị gợi ý |
|---|---|
| `DRAFT` | "Bản nháp" (xám) |
| `PENDING` | "Chờ duyệt" (vàng) |
| `NEED_MORE` | "Cần bổ sung" (cam): đọc lý do trong `decisions`, mở bản nháp mới để bổ sung |
| `APPROVED` | "Đã duyệt" (xanh) |
| `REJECTED` | "Bị từ chối" (đỏ): có thể mở bản nháp mới và nộp lại |
| `SUPERSEDED` | "Đã thay bằng phiên bản mới hơn" (xám nhạt) |

### 5.2. Loại chay (`diet_type`)
`VEGAN`: "Thuần chay". `VEGETARIAN`: "Chay (có thể có trứng, sữa, mật ong)".

### 5.3. Khai báo nguyên liệu (`status` trong `avoid_statuses`)
`PRESENT`: "Có". `MAY_CONTAIN`: "Có thể chứa" (chép cảnh báo nhiễm chéo trên nhãn). `ABSENT`: "Không có". `UNKNOWN`: "Chưa rõ". Ở M3, `UNKNOWN` sẽ không bao giờ lọt qua bộ lọc tránh nguyên liệu.

### 5.4. Lý do chưa mua được (`purchase_blocks`)

| Mã | Hiển thị gợi ý |
|---|---|
| `SELLER_NOT_ACTIVE` | "Shop chưa được quyền bán" |
| `CATEGORY_NOT_GRANTED` | "Danh mục chưa được cấp cho shop" |
| `SELLER_HIDDEN` | "Bạn đang ẩn sản phẩm này" |
| `STAFF_HIDDEN` | "Sàn đang tạm ẩn sản phẩm" |
| `LATEST_VERSION_NOT_APPROVED` | "Phiên bản mới nhất chưa được duyệt" |
| `NO_SELLABLE_BATCH` | "Không có lô nào còn hạn, chưa khóa và còn hàng" |

### 5.5. Kết quả OCR (`read_status`)
`READ`: hiện giá trị, kèm độ tin cậy `confidence` (0–1). `UNREADABLE`: hiện "Không đọc được, xem ảnh gốc".

---

## 6. Kịch bản demo M2

Chạy tiếp sau kịch bản M1 (mục 9 của M1): shop đã `ACTIVE` và được cấp danh mục.

1. Shop mở `GET /avoid-items`, rồi tạo sản phẩm "Nước tương nấm" (`POST /sellers/me/products`), danh mục đã được cấp, khai Trứng/Sữa/Mật ong/Hành/Tỏi/Hẹ/Kiệu = `ABSENT`.
2. Shop tải ảnh mặt trước và ảnh thành phần (`POST /sellers/me/versions/{version_id}/images`). Kết quả OCR hiện ngay; nếu máy chủ chưa cài OCR thì các trường là `UNREADABLE`.
3. Shop bấm nộp (`POST /sellers/me/versions/{version_id}/submit`) và thấy danh sách giấy còn thiếu, nếu có.
4. Moderator mở hàng chờ (`GET /staff/product-versions`), xem chi tiết, kiểm tra giấy tờ, rồi duyệt.
5. Shop thêm lô (`POST /sellers/me/products/{product_id}/batches`). Danh sách sản phẩm hiện `is_purchasable` = true.
6. Shop đổi thành phần: mở bản nháp mới, sửa, nộp. Sản phẩm chuyển "Chưa bán được" với lý do `LATEST_VERSION_NOT_APPROVED`, dù phiên bản 1 vẫn `APPROVED`. Moderator duyệt phiên bản 2, sản phẩm bán lại.
7. Nhánh lỗi:
   - Sản phẩm khai `VEGAN` nhưng nhãn ghi "bột sữa": hàng chờ có `conflict_flag`; moderator từ chối (demo `p41`, cần máy chủ cài Tesseract).
   - Danh mục bánh thiếu "Phiếu kết quả kiểm nghiệm": bấm duyệt sẽ gặp `MISSING_MANDATORY_DOCUMENTS`; moderator chọn REQUEST_MORE, shop tải phiếu và nộp phiên bản 2 (demo `p42`).
   - Đổi giá: không cần duyệt lại, sản phẩm vẫn bán.

---

## 7. Những điểm M2 chưa có

1. **Người mua chưa xem được sản phẩm**: trang tìm kiếm và trang chi tiết công khai là M3. Ảnh nhãn hiện chỉ shop chủ và moderator xem được; ảnh của phiên bản đã duyệt sẽ công khai ở M3.
2. **OCR** cần cài Tesseract trên máy chạy backend (README, mục "OCR (Tesseract)"). Chưa có tìm kiếm bằng ảnh (Decision #13).
3. **Khóa lô và ẩn sản phẩm do nhân viên** (`is_locked`, `staff_hidden`) chỉ đổi được ở M6 (UC16); M2 chỉ hiển thị.
4. Chưa có phân trang (như M1).
