# Plan and contract: the staff area `/admin` (UC10, UC15, UC16, UC17, UC18)

2026-12-24, branch `feature/admin-screens`. Only the lead changes this file. Field names, error codes and button labels below are frozen for a package once it starts. No schema change, no new status or transition, no change to who may do what. All new endpoints are additive.

## Pages, routes, permissions

`any` = one of them is enough. The server repeats every check.

| Group | Menu label | Route | Shown with |
|---|---|---|---|
| Tổng quan | Tổng quan | `/admin` | `WORKQUEUE_VIEW` or `REPORT_VIEW` |
| Xét duyệt | Hồ sơ người bán | `/admin/ho-so-nguoi-ban(/:id)` | `SELLER_REVIEW` |
| Xét duyệt | Phiên bản sản phẩm | `/admin/phien-ban-san-pham(/:id)` | `PRODUCT_REVIEW` |
| Xử lý | Khiếu nại | `/admin/khieu-nai(/:id)` | any `COMPLAINT_HANDLE`, `REFUND_APPROVE` |
| Xử lý | Sản phẩm vi phạm | `/admin/san-pham-vi-pham(/:id)` | any `MEASURE_PROPOSE`, `MEASURE_DECIDE` |
| Xử lý | (no menu item) | `/admin/san-pham-vi-pham/moi?khieu-nai=ID` | `MEASURE_PROPOSE` |
| Xử lý | Hoàn tiền & đối soát | `/admin/hoan-tien?muc=hoan-tien\|doi-soat` | any `REFUND_APPROVE` (tab Hoàn tiền), `PAYMENT_RECONCILE` (tab Đối soát) |
| Quản lý | Người bán | `/admin/nguoi-ban(/:id)` | any `SELLER_SUSPEND`, `SELLER_RESTORE` |
| Quản lý | Phân quyền | `/admin/phan-quyen?muc=vai-tro\|nhan-vien` | `PERMISSION_MANAGE` |
| Quản lý | Tiêu chí duyệt | `/admin/tieu-chi?muc=giay-to\|nhom-hang\|nguyen-lieu` | `CRITERIA_MANAGE` |
| Quản lý | Nhật ký | `/admin/nhat-ky` | `AUDIT_VIEW` |

- `/admin` without those permissions goes to the first page the person may open. No permission at all: a friendly empty page.
- A page without its permission shows the heading "Bạn không có quyền xem trang này" and a link back, and sends no data request.
- Menu: `nav[aria-label="Khu quản trị"]`, group headings, icon and text. Under 1024 px: one button "Menu" (`aria-expanded`) opens the same list.
- Filters, tab and page number live in the address (`trang`, `trang-thai`, `tim`, `tu`, `den`, `muc`).

## Shared rules

- Paging: `page >= 1`, `page_size` 1–50 (default 20). A page answer is `{items, total, page, page_size}` plus what is listed. Bad input: 422 `VALIDATION_ERROR`. No login: 401 `NOT_AUTHENTICATED`. No permission: 403 `PERMISSION_DENIED`. `q` is trimmed, 1–100 characters; `%` and `_` are plain text.
- No query per row on a new list endpoint. Buyers are never named or addressed in a new answer.
- Shared components: `ConfirmDialog` (native `<dialog>`, focus kept, Escape closes, button repeats the verb), `ReasonField` (3–4 clickable reasons, then editable, 3–500 characters, refund 3–255), `NoPermission`, tables that become cards under 720 px. Quiet button in dialogs: "Quay lại".
- The existing pages Hồ sơ người bán, Phiên bản sản phẩm and Khiếu nại follow the same rules: `ReasonField`, a button named after the choice, a confirmation before a final decision ("Duyệt hồ sơ", "Từ chối hồ sơ", "Yêu cầu bổ sung", "Duyệt sản phẩm", "Từ chối sản phẩm", "Kết luận khiếu nại đúng", "Kết luận khiếu nại không đúng", "Đóng khiếu nại").
- A failed background read never removes a page that already has data: a line with "Thử lại" stands above it and typed text stays.
- Signing out on purpose forgets the page; only an expired session or a typed address comes back to it.
- The server keeps its minimum of 1 character for reasons of measures, selling rights, permissions and criteria; the page asks for 3.

## Package 0 · navigation, identity, badges

- `GET /staff/me` adds `refund_limit: int|null`. (`refund_limit` is null both without a limit and without `REFUND_APPROVE`; read it with `permissions`.)
- `GET /staff/badges` adds, each null without the permission: `sellers` (`SELLER_RESTORE`: TEMP_SUSPENDED shops that have all papers), `measures` (`MEASURE_DECIDE`: PROPOSED, plus ESCALATED with `MEASURE_ESCALATED`), `refunds` (`REFUND_APPROVE`: UNDER_REVIEW, plus ESCALATED without a limit, plus FAILED within the limit), `payments` (`PAYMENT_RECONCILE`: NEEDS_CHECK). The item "Hoàn tiền & đối soát" shows `refunds + payments`.

## Package 1 · Tổng quan (UC10)

- `GET /staff/work-queues`: each queue adds `todo_count: int` (what this person can act on now, same rule as the badges; equal to `count` where nothing is narrower) and `items` (at most 10 of those, oldest first): `{id, title, detail: str|null, since: datetime, status: str|null, target: {kind, id}}` (`status` = the status code of the case, so a refund opens the right tab). `kind`: `application`, `version`, `seller`, `complaint`, `refund`, `payment`, `measure`. `count` and `oldest_ids` keep their meaning. `todo_count` is not a subset of `count` (a FAILED refund this person may retry counts in the first only): never write "x trên y", and open the tab that holds the case. Expiring papers are something to follow, not to do: the shop must send a new one first. A paper opens the version it belongs to, else the shop's newest application, else the shop.
- `GET /staff/reports/daily?from&to` (`REPORT_VIEW`, 422 `INVALID_PERIOD`): `{period, days: [{date, placed, goods_value, cancelled_shop_orders, pending_orders, pending_value, refunds: [{status, count, amount}]}]}`. One row per calendar day, also empty days. Same definitions as the overview; every column adds up to it.
- Page: headings "Việc cần làm", "Báo cáo toàn sàn", "Từng cửa hàng". Nothing to do: "Hiện không có việc nào đang chờ bạn." Periods: Hôm nay, 7 ngày, 30 ngày, Tháng này, Tùy chọn. Main numbers: Đơn đặt, Giá trị hàng bán, Đơn hủy, Đã hoàn tiền (COMPLETED; the other statuses under it). Apart: Chờ thanh toán, "không cộng vào giá trị hàng bán". Each has "Cách tính": Đơn đặt counts whole orders, Đơn hủy counts the shop orders cancelled or refused (so it can be larger), refunds go by the day they were opened. Shop table: "18/20 đơn (90%)", without data "Chưa có dữ liệu".

## Package 2 · Người bán (UC18)

- `GET /staff/sellers/search?q&status&page&page_size` (any `SELLER_SUSPEND`, `SELLER_RESTORE`; declared before `/{seller_id}`): items `{seller_id, shop_name, email, business_type, selling_status, application_status}` (`application_status`: the newest round).
- `GET /staff/sellers/{id}` adds `application_id` and `application_status` (newest round), `applies_to` on each paper, `email`, `registered_at`, `categories: [str]` (granted now), `products_on_sale: int` (what buyers can find now), `open_orders: int` (PLACED, ACCEPTED, SHIPPING, CANCEL_PENDING), `actions: {suspend: bool, restore: bool}` (status and this person's permission; papers are separate), `decisions[].staff_name: str|null`, `missing_documents[].state` (`NOT_SUBMITTED`, `UNCHECKED`, `INVALID`, `EXPIRED`).
- Suspend and restore: the existing endpoints. Checked in the code: a suspended shop can still accept, ship and hand over its open orders, and they are not cancelled. Restoring returns the products that were on sale and are not hidden for another reason.
- Status words: Đang bán, Tạm dừng, Bị đình chỉ, Chờ duyệt, Bị từ chối.
- "Đình chỉ cửa hàng" → dialog: "{n} sản phẩm sẽ không còn hiện với người mua. {m} đơn đang mở không bị hủy: cửa hàng vẫn phải xử lý tiếp. Có thể khôi phục sau." "Khôi phục cửa hàng": with missing papers the button is closed and the papers are listed beside it. `RESTORE_NOT_ELIGIBLE`, `SELLER_STATUS_CONFLICT` reload the page and keep the text.
- The shop's overview shows the reason of a suspension: `GET /sellers/me` adds `suspension: {decision_type, reason, decided_at}|null` while TEMP_SUSPENDED or SUSPENDED.
- A shop that is already "Tạm dừng": the dialog says "Sản phẩm của cửa hàng hiện đã không hiển thị." instead of the number.
- `suspension` is the newest SUSPEND or AUTO_SUSPEND decision, not the newest decision of any kind.
- Race: checkout locks CART → PRODUCT shared (by id) → quote → BATCH (by id) → SELLER shared (by id) last, reads them again after the lock (`populate_existing`) and checks availability on those rows. A suspension or a hide that commits first refuses the order (`CART_HAS_UNAVAILABLE_ITEMS`); one that comes second waits. SELLER is last because every other writer takes its shared SELLER lock last (foreign key of the audit row). `_expire_stale_quotes` stays before the quote locks.

## Package 3 · Sản phẩm vi phạm (UC16)

- `GET /staff/measures/targets?q&complaint_id&page&page_size` (`MEASURE_PROPOSE`; one of `q` (2–100 characters: product name, barcode, shop name) or `complaint_id` is required; 404 `COMPLAINT_NOT_FOUND`): items `{product_id, product_name, barcode, seller_id, shop_name, image_id, staff_hidden, live_measure_id, open_orders: int, hide_now: bool, in_case: bool, batches: [{batch_id, batch_code, expiry_date, quantity_on_hand, is_locked, live_measure_id, open_orders: int, lock_now: bool, in_case: bool}]}`. `open_orders` = the open orders the confirmation names, counted as in `orders` below. `hide_now` and `lock_now` say whether this person's step applies at once. With `complaint_id`: the products of that shop order, the product complained about first.
- `POST /staff/measures/submit` (`MEASURE_PROPOSE`), body as `POST /staff/measures`: 201 with the detail below. Proposes and, when the person also holds `MEASURE_DECIDE`, applies in the same transaction through the existing rules, so the result is APPLIED, ESCALATED, or PROPOSED without `MEASURE_DECIDE`. Errors as `POST /staff/measures`, plus 409 `CASE_PRODUCT_MISMATCH` when the product (or the batch's product) is not in the shop order of the case.
- `GET /staff/measures/board?tab=pending|active|ended&page&page_size` (any `MEASURE_PROPOSE`, `MEASURE_DECIDE`): items `{measure_id, action, status, product_id, product_name, seller_id, shop_name, batch_id, batch_code, image_id, complaint_id, tracking_code, reason, proposed_by_name, proposed_at, decided_by_name, decided_at, lifted_at}` plus `counts: {pending, active, ended}`.
- `GET /staff/measures/{id}/detail` (same readers): a board item plus `decision_reason`, `lift_reason`, `lifted_by_name` (all three from the audit log), `case: null|{complaint_id, tracking_code, issue_type, status, verification, description, resolution, seller_explanation, seller_agrees, evidence: [{evidence_id, submitted_by, uploaded_at}], can_open: bool}`, `orders: [{shop_order_id, status, quantity, placed_at, open: bool}]` (every order that was not cancelled or refused, open first, at most 200; for a batch: its RESERVED and FULFILLED reservations and their quantity; `open` = PLACED, ACCEPTED, SHIPPING, CANCEL_PENDING), `open_orders`, `delivered_orders`, `actions: {apply, reject, lift}`.
- `GET /staff/measures/{id}/photo` (same readers): the front photo of the product of this measure, also while it is hidden, taken from the newest version that has an APPROVE decision (never one that is pending, refused, withdrawn or a draft); 404 `IMAGE_NOT_FOUND` without one. Only the product of the measure, no other photo. The public image rule does not change.
- `GET /staff/measures/{id}/evidence/{evidence_id}/file` (same readers; the file must belong to the measure's case, else 404 `EVIDENCE_NOT_FOUND`; audited `COMPLAINT_EVIDENCE / DOWNLOAD_FILE`). UC16 asks the person who decides to look at the evidence; the Administrator may not open a case without a refund, so the page of the measure shows only this part, without naming the buyer. `case` and its files are given only when the product is in that case's shop order. This widens who can read these files; it is written in business-rules.md and told to the owner.
- Labels: "Đề xuất biện pháp" (on a RESOLVED and CONFIRMED complaint; without `MEASURE_PROPOSE`: "Nhân viên hỗ trợ sẽ quyết định biện pháp."), "Ẩn cả sản phẩm", "Khóa một lô", "Khóa lô ngay", "Ẩn sản phẩm ngay" (only when `hide_now`), "Gửi quản trị viên quyết định", tabs Chờ quyết định / Đang áp dụng / Đã kết thúc, "Áp dụng biện pháp", "Từ chối đề xuất", "Gỡ biện pháp".
- Confirmations. Hide: "Người mua không còn tìm thấy và không đặt được sản phẩm này. {n} đơn đang mở không bị hủy. Cửa hàng thấy biện pháp này ở mục Biện pháp. Có thể gỡ sau." Lock: "Lô {mã} không bán được nữa. Sản phẩm vẫn bán nếu còn lô khác. {n} đơn đã giữ hàng từ lô này không bị hủy. Có thể gỡ sau." Reject: "Sản phẩm giữ nguyên như hiện nay. Không mở lại được đề xuất này, nhưng có thể đề xuất mới." Lift: "Sản phẩm bán lại được nếu cửa hàng đang hoạt động, không tự ẩn sản phẩm và còn lô bán được."

- The staff complaint list gets `product_names: [str]`, the staff complaint `live_measures` (measures in force or waiting on the products it is about), so the page does not offer a second one.

## Package 4 · Hoàn tiền & đối soát (UC15, open-issues #99b)

- `GET /staff/refunds/board?tab=todo|moving|done|failed&page&page_size` (`REFUND_APPROVE`): items `{refund_id, order_id, shop_order_id, shop_name, amount, status, reason, source, opened_at, decided_at, decided_by_name, complaint_id, tracking_code, product_names: [str], payments: [PaymentOut]}`, `counts: {todo, moving, done, failed}`, `viewer` (as on the case page). `source`: `COMPLAINT`, `BUYER_CANCELLED`, `SHOP_REFUSED`, `DELIVERY_FAILED`, `PICKUP_MISSED`, `LATE_PAYMENT`, `OTHER`. todo = UNDER_REVIEW, ESCALATED; moving = APPROVED; done = COMPLETED, REJECTED; failed = FAILED.
- `GET /staff/payments/board?page&page_size` (`PAYMENT_RECONCILE`): NEEDS_CHECK items `{txn_id, txn_type, order_id, refund_id, refund_status, shop_names: [str], amount, reported_amount: int|null, causes: [str], requested_at, confirmed_at, is_simulated, request_ref, gateway_ref: str|null, if_confirmed, if_failed, other_payouts: int}` (`other_payouts`: other payout attempts of the same refund, 0 for a charge; the double-payment warning shows when it is above 0 or the refund is not APPROVED).
  - `causes`: every NEEDS_CHECK reason since the last RECONCILE: `AMOUNT_DIFFERS`, `SECOND_ANSWER`, `REFERENCE_REUSED`, `ALREADY_PAID`, `UNEXPECTED_ANSWER`, `OTHER`.
  - `if_confirmed: {outcome, orders_kept, orders_cancelled, refunds_opened}` worked out from the rows as they are now with the same rules as the code (arrival = `confirmed_at`, else the first NEEDS_CHECK row in AUDIT_LOG; only shop orders the charge covered; none that already has a refund). `outcome`: `ORDER_PAID`; `LATE` (open shop orders are cancelled and refunds opened); `ALREADY_CLOSED` (in time, but every shop order is closed already: refunds only); `MIXED` (some kept, some already closed); `BLOCKED_ALREADY_PAID` (button closed); `REFUND_COMPLETED`; `REFUND_UNCHANGED` (the refund is not APPROVED: its status stays).
  - `if_failed: {outcome}`, for a charge the first that fits: `STAYS_PAID` (another payment succeeded: the extra money goes back at the gateway), `BECOMES_UNPAID` (it was SUCCESS before a second answer), `NOTHING_LEFT` (no shop order is PLACED any more: nothing is paid by this and no shop order is cancelled by it), `UNPAID_WILL_CANCEL` (the payment window is over: the job cancels the PLACED ones), `OTHER_CHARGE_OPEN` (another charge is PENDING or NEEDS_CHECK, so no new one can be started), `CAN_PAY_AGAIN`. For a payout: `REFUND_FAILED` (can be sent again), `REFUND_UNCHANGED`.
  - Words: the system does not know whether the gateway's answer was "paid", so never "Cổng báo đã nhận": "Cổng trả lời với số tiền X, khác Y của đơn. Hãy kiểm tra ở cổng xem tiền đã về chưa." Confirming records the full Y as paid; the dialog says so. A payout of a refund that is FAILED or was sent again: warn "Kiểm tra kỹ để không chuyển tiền hai lần."
- The simulated payout answers once: a second press repeats the recorded answer under the same lock as the buyer's demo button (as Q01).
- An ESCALATED refund for a person with a limit: "Đang chờ quản trị viên quyết định", no buttons.
- Confirmations. Approve: "Hoàn {số tiền} cho người mua. Sau khi duyệt không rút lại được." Above the limit: "Khoản này vượt hạn mức của bạn. Quản trị viên sẽ quyết định; bạn không quyết định được nữa." Reject: "Người mua không nhận được khoản này. Không mở lại được." Retry: "Gửi lại lệnh chuyển {số tiền}."
- Decisions: the existing approve, reject, retry, reconcile and demo endpoints, unchanged.
- The refund card is one component used by the complaint page and this page. Labels: tabs Cần quyết định, Đang chuyển, Xong, Lỗi; "Duyệt hoàn tiền", "Chuyển quản trị viên", "Từ chối", "Chuyển tiền lại"; "Tiền đã về", "Giao dịch không thành công"; "Mô phỏng" on the simulated payout result.

## Package 5 · Phân quyền (UC17)

- Existing endpoints only. The page works out from roles and accounts who would be left with `PERMISSION_MANAGE`, and closes the button with the reason; the server still decides (`LAST_PERMISSION_MANAGER`).
- `STALE_VERSION`: the new version is loaded, the typed reason and limit stay, and the form says "Người khác vừa sửa quyền này, đây là bản mới nhất".
- `GRANT_NOT_FOUND` and `ROLE_ASSIGNMENT_CONFLICT` reload and keep the reason too.
- The limit of refund approval is a choice, "Không giới hạn" or "Tối đa" with an amount; an empty amount is an error, never "unlimited".
- Removing one's own right or role: a warning before the click, "Bạn sẽ mất quyền này ngay và không tự cấp lại được" (when no other role gives it).
- Confirmations say how many active people the change reaches and that it applies at once, without signing in again.
- Labels: tabs Vai trò, Nhân viên; "Cấp quyền", "Thu hồi quyền", "Đổi hạn mức", "Thêm vai trò", "Gỡ vai trò". One line: accounts are created in the command line.

## Package 6 · Tiêu chí duyệt (UC17)

- Existing endpoints only. The first call never carries `confirm_impact: true`; it is sent only after the numbers of `IMPACT_CONFIRM_REQUIRED` were shown.
- Labels: tabs Loại giấy tờ, Giấy tờ theo nhóm hàng, Nguyên liệu cần tránh; "Thêm loại giấy tờ", "Thêm giấy tờ", "Chuyển thành bắt buộc", "Chuyển thành không bắt buộc", "Bỏ khỏi nhóm hàng", "Thêm nguyên liệu", "Ngừng dùng", "Dùng lại", "Vẫn áp dụng".
- On the paper tabs: "Không sửa giấy tờ đã nộp và không gỡ sản phẩm đang bán. Áp dụng cho mọi lần duyệt từ bây giờ, kể cả hồ sơ đang chờ." (Papers are read when a decision is made, so the task file's "new submissions only" is not what the code does.) On the ingredients tab: "Bộ lọc của người mua đổi ngay. Lời khai của sản phẩm đã nộp không bị sửa."

## Package 7 · Nhật ký (`AUDIT_VIEW`)

- `GET /staff/audit-log/view?staff_id&actor_type&kind&from&to&page&page_size`: items `{log_id, logged_at, actor_type, actor_name: str|null, entity_name, entity_id, subject: str|null, action, old_value, new_value, reason}`. Buyers appear as "Người mua #id", without a name, also in `subject`. Free text (`reason`, resolutions, notes) cannot be cleaned by key and is shown as written. `kind` is an `entity_name`.
- `GET /staff/audit-log/people`: `[{staff_id, full_name}]`.
- Values whose key names a password, token, secret, hash, identity number, tax code, phone, email, address, street, ward, province, recipient, full_name, legal_name, representative_name or file_url are replaced by "(đã ẩn)", at any depth, here and in the existing `GET /staff/audit-log`.
- The sentence is made in `frontend/src/lib/auditView.ts`; an unknown action gives "{người} đã thay đổi {đối tượng}".

## Demo accounts

`scripts/reset_demo.py` also creates `admin@demo.example.com` (Administrator) and `hotro@demo.example.com` (Support) through `create-staff`, which asks for each password itself.

## Last round, 2026-12-25 (owner's decisions on open issues 100, 103, 104)

**1. An order whose payment is being checked is not cancelled.**
- `cancel_unpaid_orders` leaves an order alone while any of its CHARGEs is SUCCESS or NEEDS_CHECK, read again after the locks (ORDERS → PAYMENT_TXN → SHOP_ORDER).
- Confirmed, and the answer had arrived before `placed_at` + 30 min: the PLACED shop orders stay and go on. The answer arrived later: they are cancelled and refunds opened, as before.
- Marked failed after the 30 minutes: reconciling changes no shop order; the next run of the job cancels the PLACED ones and releases their stock, once.
- `confirmed_at` of a charge is when its answer arrived, now also for a reused `gateway_ref` (which itself stays null). A repeat of such an answer keeps the first time; a later answer with a usable reference sets its own time. Older rows without it: the time of their first NEEDS_CHECK row in AUDIT_LOG. Settling never uses the time of settling.
- `if_failed`: `OTHER_CHARGE_OPEN` also after the 30 minutes while another charge of the order is NEEDS_CHECK, because the job then waits for that one.

**2. Confirmed complaints without a measure.** Permission `MEASURE_PROPOSE`; no schema change.
- Waiting = complaint RESOLVED + CONFIRMED, no MEASURE row with its `complaint_id` (whatever its status), no AUDIT_LOG row COMPLAINT / `NO_MEASURE`. No date limit.
- Work queue `complaints_without_measure` in `GET /staff/work-queues`, after `complaints_open`: count = todo_count; items oldest conclusion first, `since` = `resolved_at`, target `complaint`. The menu badge keeps its meaning (measures to decide).
- `GET /staff/measures/waiting-complaints?page&page_size` → `{items, total, page, page_size}`, oldest conclusion first; item `{complaint_id, tracking_code, issue_type, product_names, shop_name, resolution, resolved_at}`. No buyer data.
- `POST /staff/complaints/{complaint_id}/no-measure` `{reason}` (1–500) → 204. 404 `COMPLAINT_NOT_FOUND`; 409 `COMPLAINT_NOT_WAITING` when it is not waiting (not concluded as right, has a measure, already marked). Writes COMPLAINT / NO_MEASURE with the reason; the complaint itself does not change. A measure can still be proposed later.
- Page `/admin/san-pham-vi-pham?muc=chua-co-bien-phap`, tab "Khiếu nại đúng, chưa có biện pháp (n)", only for `MEASURE_PROPOSE`: product, conclusion, shop; "Đề xuất biện pháp" (opens the form with the complaint) and "Không cần biện pháp" (dialog with a reason of 3+ characters).
- The note on a case for people who may not propose says that Support decides and does not have to be told.

**3. "Chuyển cấp" is not offered any more** on an OPEN complaint. The endpoint stays. A case that is ESCALATED already keeps its actions (conclude, close).

**4. Header and overview.** With a staff session and no buyer session, on every page: the staff member's name and "Đăng xuất" instead of "Đăng nhập" / "Đăng ký", no "Giao đến" and no cart. On a phone (480 px and below) "Kênh Người Bán" makes room for the name. With a buyer session as well, the buyer's header as before. A guest sees no change. The five figures of Tổng quan stand 3 + 2 on a wide screen, 1 + 2 + 2 at two columns, below each other on a phone.
