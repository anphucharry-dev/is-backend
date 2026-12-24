# Business rules for the backend

> Built from the Doc's ERD tab (§7–§9), the use cases UC01–UC18 and the activity diagrams, exported 2026-12-14.
> Part A is copied word for word from the Doc. Part B lists every status column. Part C lists only the state changes the documents actually state, each with its source. Anything the documents do not say is in `open-issues.md` and must be asked, not guessed.

## Part A. Rules from the ERD tab (verbatim)

### **7. Normalisation check**

**1NF — atomic values, no repeating groups.** Multi-valued facts have their own tables: addresses (ADDRESS), application rounds (SELLER_APPLICATION), requested categories (SELLER_SCOPE), documents (DOCUMENT), versions (PRODUCT_VERSION), label photos (VERSION_IMAGE), the values read from each photo (OCR_FIELD, one row per field instead of name/brand/ingredients columns in one blob), review rounds (VERSION_DECISION), batches (BATCH), batch reservations (STOCK_RESERVATION), delivery milestones (SHIPMENT_EVENT), evidence files (COMPLAINT_EVIDENCE) and staff roles (STAFF_ROLE). The ingredients to avoid are rows of VERSION_AVOID_STATUS, not columns such as egg_status or garlic_status, and the approved scope is rows of SELLER_SCOPE, not a list in one text column.

**2NF — no partial dependency.** Each non-key attribute of an associative entity needs the whole key: CART_ITEM.quantity and price_at_add depend on (buyer, product); STOCK_RESERVATION.quantity and status on (line, batch); SELLER_SCOPE.scope_status on (round, category); REQUIRED_DOCUMENT.is_mandatory on (category, document type); ROLE_PERMISSION.max_amount on (role, permission); VERSION_AVOID_STATUS.status on (version, item); VERSION_DOCUMENT.linked_at, STAFF_ROLE.assigned_at likewise. All other entities have a single-column key.

**3NF — no transitive dependency.** Facts that can be reached through a key are not copied, except the two keys listed in (d) below: the product of an order line is found through its version; the delivery fee of a shop order is its quote's fee; the buyer of a complaint or review is found through SHOP_ORDER → ORDER → BUYER; the goods total of a shop order is the sum of its lines; the available quantity of a batch is quantity_on_hand minus its RESERVED reservations; the actual delivery time is the DELIVERED event; report figures (UC10) are queries, not tables.

Deliberate choices that look like redundancy but are not: (a) ship_name/phone/address in ORDER, unit_price and version_id in ORDER_LINE, and the legal details in SELLER_APPLICATION are historical facts at the time they were submitted, not copies of current values; SELLER keeps the values of the last approved round so that the current shop profile is read in one place. (b) Status columns (selling_status, review_status, SHOP_ORDER.status, SHIPMENT.status, REFUND.status) and the flags staff_hidden and is_locked store the current state for fast filtering (NFR-018), while SELLER_DECISION, VERSION_DECISION, MEASURE, SHIPMENT_EVENT, PAYMENT_TXN and AUDIT_LOG keep the history; both are written in the same transaction. (c) ORDER_LINE stores version_id but not product_id or batch_id, because the product follows from the version and the batches from STOCK_RESERVATION; this keeps ORDER_LINE in BCNF. (d) Two foreign keys are kept on purpose although they can be reached through another key: SHOP_ORDER.seller_id (also reachable through quote_id → DELIVERY_QUOTE.seller_id) and DELIVERY_QUOTE.buyer_id (also reachable through address_id → ADDRESS.buyer_id). They let a seller's order list and a buyer's quote list be read without a join. This is controlled redundancy: section 8 requires a shop order, its quote and the address to have the same buyer and seller, so the copies cannot disagree.

### **8. Integrity rules the diagram cannot show**

  - Purchasable product: the seller is ACTIVE, the product's category is GRANTED in the seller's current scope, the product is neither seller_hidden nor staff_hidden, its latest submitted version (the highest version_no with submitted_at set) is APPROVED, so editing ingredients, diet type or label takes it off sale until the new version is approved (FR-016), and at least one batch is unlocked, not expired and has available quantity > 0. Search (UC03) and order confirmation (UC05) both re-check this.
  - Dietary filter (UC03). Vegan mode shows only versions with diet_type = VEGAN where every AVOID_ITEM with is_animal_product = TRUE is ABSENT or MAY_CONTAIN; MAY_CONTAIN is shown with a warning. Non-vegan mode also shows VEGETARIAN products. For each ingredient the buyer ticks to avoid, only ABSENT passes. UNKNOWN or a missing row never passes an exclusion filter.
  - Submission of a version (UC02) needs: at least a FRONT and an INGREDIENTS photo, and one VERSION_AVOID_STATUS row for each active mandatory AVOID_ITEM. A version can be APPROVED only with a VERSION_DOCUMENT link to a VALID document for each mandatory document type of its category (REQUIRED_DOCUMENT); the system lists any missing one at submission, and the moderator sets the version NEED_MORE until it is supplied, so it is never sold without it. A label_conflict row sends the version to the moderator with a warning. A version with diet_type = VEGAN cannot be APPROVED while any AVOID_ITEM with is_animal_product = TRUE is PRESENT (UC02: declared vegan but the label shows milk powder).
  - At most one PENDING version per product and one PENDING application round per seller. Submitting a new one marks the older pending one SUPERSEDED. A decision is accepted only for the current pending version or round (AD01, AD06). When a version is APPROVED, the product's previous APPROVED version becomes SUPERSEDED, so a product has at most one APPROVED version; order lines keep pointing to the version that was bought.
  - An application round can be APPROVED only when the seller holds every DOCUMENT_TYPE whose seller_requirement is ALL or matches the round's business_type, VALID and unexpired. valid_until is the earliest expiry among them. When one expires, the system writes AUTO_SUSPEND with trigger_document_id, and selling_status becomes TEMP_SUSPENDED; a moderator records RESTORE once a valid replacement is checked.
  - A shop order uses one DELIVERY_QUOTE with status QUOTED, expires_at in the future, the same buyer, address and seller, and a cart_signature equal to its lines. Otherwise the buyer must get a new quote.
  - STOCK_RESERVATION: each batch belongs to the product of the line's version, the reserved quantities of a line add up to its quantity, and no batch goes below zero. A CANCEL_PENDING shop order keeps its reservations until the waybill cancellation is confirmed; a valid cancellation sets them RELEASED, delivery sets them FULFILLED, each once.
  - ORDER.request_key, DELIVERY_QUOTE.request_ref, PAYMENT_TXN.request_ref and SHIPMENT.request_ref are unique and saved before sending, so a resubmitted request returns the record already created. partner_ref, gateway_ref and waybill_code are unique when present, so a duplicate answer is recorded once.
  - A payment that arrives after cancellation keeps the shop order CANCELLED and opens a REFUND in UNDER_REVIEW. REFUND.amount ≤ amount collected − amount already refunded for that shop order; the amount collected is the sum of its lines (quantity × unit_price) plus its quote's fee, counted only when the order's CHARGE transaction is SUCCESS (payment_method ONLINE) or, for a COD order, when the shop order is DELIVERED. A COD order has no CHARGE transaction; a refund after delivery is still paid out as a PAYMENT_TXN (REFUND). A REFUND becomes COMPLETED only when a linked PAYMENT_TXN (REFUND) is SUCCESS. PAYMENT_TXN.refund_id is set exactly when txn_type = REFUND, and that refund's shop order belongs to the transaction's ORDER. Order lifecycle (decided 2026-12-14): an ONLINE order whose CHARGE is not SUCCESS within 30 minutes of placed_at is CANCELLED by SYSTEM and its reservations RELEASED; the shop can ACCEPT an ONLINE shop order only after the CHARGE is SUCCESS, a COD shop order at once. The shop order becomes SHIPPING at the PICKED_UP milestone. The buyer can cancel at once while it is PLACED, or ACCEPTED with no waybill; ACCEPTED with a waybill goes CANCEL_PENDING until the partner confirms the waybill cancellation; from SHIPPING on there is no cancellation, only a complaint (UC09) or refund (UC15). A DELIVERED shop order becomes COMPLETED when the buyer confirms receipt, or by SYSTEM 3 days after the DELIVERED event.
  - A refund or measure above the authority of support staff (ROLE_PERMISSION.max_amount, or a permission they do not hold) is set ESCALATED and decided by the administrator. A MEASURE sets exactly one of product_id (HIDE_PRODUCT) or batch_id (LOCK_BATCH); applying or lifting it updates staff_hidden or is_locked in the same transaction.
  - Rows that reach the same owner by two paths must agree: an order line's version belongs to a product of the shop order's seller; a document linked through VERSION_DOCUMENT is owned by the product's seller and its type applies_to PRODUCT; SELLER_DECISION.application_id, SELLER_DECISION.trigger_document_id and DOCUMENT.application_id belong to the same seller as the row. If COMPLAINT.line_id is set, the line belongs to the complaint's shop order. If REFUND.complaint_id is set, the complaint is about the same shop order. PRODUCT_REVIEW is allowed only when the shop order is COMPLETED and it is written by the buyer of its order.
  - On-time delivery (UC10) counts only shipments with promised_at and a DELIVERED event; the seller-caused cancellation rate counts shop orders with cancelled_by = SELLER or status REJECTED.
  - Staff actions require the matching PERMISSION through one of the staff member's roles. Every approve, reject, suspend, restore, measure, refund decision or price change also writes an AUDIT_LOG row; the affected user is told through the DFD output flows. AUDIT_LOG accepts inserts only, with a CHECK that the actor FK matches actor_type.

### **9. Decisions and remaining notes**

These points record what the group decided where the Google Doc, the Canva deck and the use cases differed, and what is deliberately left out of the database.

  - **Who approves a seller.** The moderator decides (UC01, AD06, DFD 1.3). The model has seven external actors, as in the context diagram and DFD; there is no separate verification-source actor. The moderator looks up public registers and records the source in DOCUMENT.verify_source.
  - **Automatic suspension.** An expired mandatory document leads to an automatic TEMPORARY suspension (AUTO_SUSPEND, staff_id NULL). A permanent suspension is made by the administrator only (UC18).
  - **Dietary filter.** Vegan / Non-vegan mode plus a list of ingredients to avoid (UC02, UC03, YC-03, FR-013, FR-019), stored in AVOID_ITEM and VERSION_AVOID_STATUS. The name "Non-vegan" means vegetarian products that may contain egg, milk or honey, not meat; diet_type uses VEGAN / VEGETARIAN.
  - **Scope. Only packaged, shelf-stable food is sold, so CATEGORY has no frozen or chilled category. As on Shopee, a seller needs a category licence (SELLER_SCOPE, granted by the moderator) before listing in a category, and each product still needs its own documents (VERSION_DOCUMENT). A problem product is hidden at product level, as Shopee locks a listing, and a batch is locked on its own (UC16; DFD 6.3 and W62 use the same wording).**
  - **Pack sizes.** Each pack size is a separate PRODUCT, because price, stock and label differ by size.
  - **Table names.** ORDER is a reserved word in SQL (ORDER BY). The logical model keeps the name ORDER; the physical table is created as ORDERS, and the foreign keys keep the name order_id.
  - **Not stored as entities. A separate cart header (one cart per buyer), saved filter preferences (UC03 applies filters per search), report tables (UC10 figures are queries), notifications (DFD output flows with no data store), and the cancellation policy and partner settings of D6 (fixed business rules in section 8 and application configuration; Shopee also applies fixed cancellation rules by order status).**

## Part B. Status and type columns (all ENUMs in schema.sql)

| Column | Values and notes |
|---|---|
| BUYER.account_status | ACTIVE / LOCKED (FR-039) |
| SELLER.business_type | HOUSEHOLD / ENTERPRISE. As above |
| SELLER.selling_status | PENDING / ACTIVE / TEMP_SUSPENDED / SUSPENDED / REJECTED |
| SELLER_APPLICATION.business_type | HOUSEHOLD / ENTERPRISE; decides the mandatory seller documents |
| SELLER_APPLICATION.status | PENDING / NEED_MORE / APPROVED / REJECTED / SUPERSEDED |
| SELLER_SCOPE.scope_status | REQUESTED / GRANTED / REFUSED |
| SELLER_DECISION.decision_type | APPROVE / REQUEST_MORE / REJECT / AUTO_SUSPEND / SUSPEND / RESTORE |
| DOCUMENT_TYPE.applies_to | SELLER / PRODUCT |
| DOCUMENT_TYPE.seller_requirement | For SELLER types: NONE / ALL / HOUSEHOLD / ENTERPRISE, i.e. which sellers must hold it |
| DOCUMENT.check_status | UNCHECKED / VALID / INVALID / EXPIRED |
| PRODUCT_VERSION.diet_type | VEGAN / VEGETARIAN |
| PRODUCT_VERSION.review_status | DRAFT / PENDING / NEED_MORE / APPROVED / REJECTED / SUPERSEDED |
| VERSION_IMAGE.face | FRONT / INGREDIENTS / BARCODE / OTHER |
| OCR_FIELD.field_name | NAME / BRAND / PACK_SIZE / INGREDIENTS / WARNING / VEGAN_CLAIM / BARCODE |
| OCR_FIELD.read_status | READ / UNREADABLE (kept as "unknown", never guessed) |
| VERSION_DECISION.decision_type | APPROVE / REQUEST_MORE / REJECT |
| VERSION_AVOID_STATUS.status | PRESENT / MAY_CONTAIN / ABSENT / UNKNOWN, declared by the seller |
| DELIVERY_QUOTE.status | AWAITING / QUOTED / FAILED / EXPIRED |
| ORDER.payment_method | ONLINE / COD, chosen at checkout. COD is collected by the delivery partner on delivery |
| SHOP_ORDER.status | PLACED / ACCEPTED / REJECTED / SHIPPING / DELIVERED / COMPLETED / CANCEL_PENDING / CANCELLED |
| SHOP_ORDER.cancelled_by | BUYER / SELLER / SYSTEM / STAFF. Required when CANCELLED (FR-038) |
| STOCK_RESERVATION.status | RESERVED / RELEASED / FULFILLED |
| PAYMENT_TXN.txn_type | CHARGE / REFUND |
| PAYMENT_TXN.send_status | NOT_SENT / SENT / SEND_FAILED |
| PAYMENT_TXN.result_status | PENDING / SUCCESS / FAILED / NEEDS_CHECK |
| SHIPMENT.send_status | NOT_SENT / SENT / SEND_FAILED |
| SHIPMENT.status | REQUESTED / CREATED / IN_TRANSIT / DELIVERED / FAILED / CANCEL_REQUESTED / CANCELLED |
| SHIPMENT_EVENT.milestone | PICKED_UP / IN_TRANSIT / DELIVERED / FAILED / CANCELLED |
| SHIPMENT_EVENT.source | PARTNER / SELLER (entered manually) / SIMULATED (demo) |
| COMPLAINT.issue_type | WRONG_DESCRIPTION / INGREDIENT / DAMAGED / NOT_RECEIVED / OTHER |
| COMPLAINT.status | OPEN / NEED_EVIDENCE / AWAITING_SELLER / ESCALATED / RESOLVED / CLOSED |
| COMPLAINT.verification | UNVERIFIED / CONFIRMED / NOT_CONFIRMED. Default UNVERIFIED |
| COMPLAINT_EVIDENCE.submitted_by | BUYER / SELLER / STAFF |
| MEASURE.action | HIDE_PRODUCT / LOCK_BATCH |
| MEASURE.status | PROPOSED / ESCALATED / APPLIED / REJECTED / LIFTED |
| REFUND.status | UNDER_REVIEW / ESCALATED / APPROVED / REJECTED / COMPLETED / FAILED |
| AUDIT_LOG.actor_type | BUYER / SELLER / STAFF / SYSTEM / PARTNER |

## Part C. State changes the documents state

Each line is `FROM → TO : trigger (source)`. A change that is not listed here is not specified. Do not add one without asking (see open-issues.md).

### SELLER_APPLICATION.status and SELLER.selling_status (UC01, AD06, UC18, ERD §8–§9)
- new round → PENDING : every submit or resubmit (also after NEED_MORE) creates a new SELLER_APPLICATION round with round_no + 1 (ERD §3, UC01). A new submission marks an older PENDING round SUPERSEDED (§8).
- PENDING → APPROVED / NEED_MORE / REJECTED : moderator decision APPROVE / REQUEST_MORE / REJECT, written as SELLER_DECISION (UC01, AD06). APPROVE requires every DOCUMENT_TYPE whose seller_requirement is ALL or matches business_type, VALID and unexpired (§8).
- SELLER.selling_status PENDING → ACTIVE when a round is APPROVED; SELLER keeps the values of the last approved round (§7a).
- SELLER.selling_status → REJECTED when the round is REJECTED: inferred from the enum name only. A REJECTED seller may submit a new round (Decisions 2026-12-14, #7).
- ACTIVE → TEMP_SUSPENDED : a mandatory document expires; system writes SELLER_DECISION AUTO_SUSPEND with trigger_document_id and staff_id NULL (§8, §9, UC18).
- TEMP_SUSPENDED → ACTIVE : moderator records RESTORE once a valid replacement document is checked (§8).
- → SUSPENDED : administrator only, never automatic (UC18, §9). SUSPENDED → ACTIVE : administrator RESTORE (UC18).
- Each SELLER_SCOPE row: REQUESTED → GRANTED / REFUSED by the moderator. A product may be listed only in a GRANTED category (§8, §9).

### PRODUCT_VERSION.review_status (UC02, AD01, §8)
- DRAFT → PENDING : seller submits. Needs at least a FRONT and an INGREDIENTS photo and one VERSION_AVOID_STATUS row per active mandatory AVOID_ITEM. submitted_at is set here.
- PENDING → APPROVED / NEED_MORE / REJECTED : moderator decision (VERSION_DECISION). APPROVED needs a VALID linked document for each mandatory REQUIRED_DOCUMENT of the category; VEGAN cannot be APPROVED while an animal item is PRESENT. A missing mandatory document → NEED_MORE.
- PENDING → SUPERSEDED : a newer version is submitted, or the seller withdraws it ("Rút lại để sửa", approved by the owner 2026-12-24), which opens a new DRAFT copied from it. A PENDING version is never edited and never goes back to DRAFT. APPROVED → SUPERSEDED : a newer version of the same product is APPROVED (at most one APPROVED).
- Purchasable only while the LATEST SUBMITTED version is APPROVED, so a new submission takes the product off sale (FR-016). A price change does not need re-review (UC04).
- OCR never approves anything and never infers "vegan" from a photo; unreadable fields stay UNREADABLE/unknown (OCR_FIELD, Tab 9).

### DOCUMENT.check_status (§8, UC01)
- UNCHECKED → VALID / INVALID : moderator check, source written in verify_source. A reason is required when a paper is marked INVALID ("Không hợp lệ"); it is kept in the audit log (AUDIT_LOG.reason) and shown to the seller (owner's decision 2026-12-24). VALID → EXPIRED : expiry_date passes (triggers AUTO_SUSPEND if it is a mandatory seller document).

### DELIVERY_QUOTE.status (UC12, §8)
- AWAITING → QUOTED (fee set) / FAILED. QUOTED → EXPIRED after expires_at. A shop order needs a QUOTED, unexpired quote with the same buyer, address, seller and cart_signature.

### Payment method and SHOP_ORDER.status (UC05, UC06, UC07, UC13, UC14; decided by Phuc 2026-12-14, written into ERD §8)
- ORDER.payment_method is ONLINE or COD, chosen at checkout (UC05 step 4). One method per ORDER (all its shop orders).
- (confirm) → PLACED : UC05 creates one shop order per seller and reserves stock in the same transaction; ORDER.request_key makes a resubmit return the same order.
- **ONLINE:** one CHARGE PAYMENT_TXN for the ORDER (UC06). If the CHARGE is not SUCCESS within **30 minutes** of placed_at, every shop order of the ORDER → CANCELLED (cancelled_by SYSTEM) and its reservations → RELEASED. The shop can ACCEPT only after the CHARGE is SUCCESS.
- **COD:** no CHARGE transaction (UC06 is skipped). The shop can ACCEPT at once. The delivery partner collects the money on delivery; the money counts as collected when the shop order is DELIVERED. A refund after delivery is still paid out as a PAYMENT_TXN (REFUND).
- PLACED → ACCEPTED : shop accepts (UC07). PLACED → REJECTED : shop rejects with reject_reason (UC07).
- ACCEPTED → SHIPPING : at the PICKED_UP shipment milestone. SHIPPING → DELIVERED : DELIVERED milestone.
- DELIVERED → COMPLETED : the buyer confirms receipt, or SYSTEM after **3 days** from the DELIVERED event. A PRODUCT_REVIEW needs COMPLETED (UC14).
- **Buyer cancellation (UC13):**
  - PLACED → CANCELLED at once.
  - ACCEPTED with no waybill (no SHIPMENT with a waybill_code) → CANCELLED at once.
  - ACCEPTED with a waybill → CANCEL_PENDING; the SHIPMENT goes CANCEL_REQUESTED; partner confirms → CANCELLED, partner refuses → back to ACCEPTED. Reservations are kept while CANCEL_PENDING.
  - SHIPPING, DELIVERED, COMPLETED → no cancellation; only a complaint (UC09) or refund (UC15).
  - Every cancellation sets cancelled_by and cancel_reason and releases the reservations exactly once.
- Money already collected on a CANCELLED or REJECTED shop order (ONLINE paid, or a payment arriving after cancellation) opens a REFUND in UNDER_REVIEW (UC06, §8).
- Not decided: what happens to a COD shop order when delivery FAILS (see open-issues.md).

### STOCK_RESERVATION.status (§8)
- RESERVED → RELEASED (valid cancellation) or RESERVED → FULFILLED (delivery), each exactly once. Available = quantity_on_hand − RESERVED quantities; never below zero.

### SHIPMENT (UC07, UC08, UC13)
- status REQUESTED → CREATED (waybill_code from partner) → IN_TRANSIT → DELIVERED or FAILED; CANCEL_REQUESTED → CANCELLED when the partner confirms. send_status NOT_SENT → SENT / SEND_FAILED. Each milestone is a SHIPMENT_EVENT with source PARTNER, SELLER (manual) or SIMULATED (demo).

### PAYMENT_TXN (UC06, UC15)
- send_status NOT_SENT → SENT / SEND_FAILED. result_status PENDING → SUCCESS / FAILED, or NEEDS_CHECK while awaiting reconciliation. request_ref saved before sending; gateway_ref unique, a duplicate answer recorded once.

### REFUND.status (UC15, UC16, §8)
- created UNDER_REVIEW → APPROVED / REJECTED, or ESCALATED when above the support staff's max_amount or permission; the administrator then decides. APPROVED → COMPLETED only when a linked REFUND transaction is SUCCESS; → FAILED when it fails. amount ≤ collected − already refunded.

### MEASURE.status (UC16, §8)
- PROPOSED → APPLIED / REJECTED, or ESCALATED above authority (administrator decides). APPLIED → LIFTED. Applying or lifting sets PRODUCT.staff_hidden or BATCH.is_locked in the same transaction.

### COMPLAINT.status (UC09)
- Values: OPEN / NEED_EVIDENCE / AWAITING_SELLER / ESCALATED / RESOLVED / CLOSED. UC09 describes the steps (evidence, seller explanation as an «extend», escalation to the administrator); the exact transition table is NOT written down (open issue). verification defaults to UNVERIFIED.

## Part D. Permissions
- Staff roles: Moderator, Support, Administrator (ROLE). A staff action needs the matching PERMISSION through one of the staff member's roles; ROLE_PERMISSION.max_amount limits refunds (§8). Only one permission code is named in the docs (REFUND_APPROVE); the proposed full catalogue is in db/seed/01_roles_permissions.sql (Decisions 2026-12-14, #9, approved).
- Buyers and sellers are separate account tables (BUYER, SELLER) with their own login email; staff are in STAFF.
- Every approve, reject, suspend, restore, measure, refund decision or price change writes an AUDIT_LOG row in the same transaction. AUDIT_LOG is append-only (BEFORE UPDATE/DELETE triggers in schema.sql).

## Decisions 2026-12-14

Decided by Phuc on 2026-12-14. These close the matching items in open-issues.md.

- **A. Product version submission with missing documents** (conflict inside erd.md: relationship #36 vs §8). §8 wins: a version can be submitted without every mandatory document of its category; the system lists the missing ones at submission and the moderator sets the version NEED_MORE until they are supplied. It can never be APPROVED without them.
- **#6. NEED_MORE on a product version.** The seller does not edit the NEED_MORE version. Resubmitting creates a new version with version_no + 1; the NEED_MORE version becomes SUPERSEDED.
- **#7. Rejected seller.** A seller whose selling_status is REJECTED may submit a new application round (round_no + 1).
- **#9. Permission catalogue.** Drafted in db/seed/01_roles_permissions.sql. Support may approve refunds up to 500 000 VND (ROLE_PERMISSION.max_amount); above that the refund is ESCALATED to the administrator. Approved 2026-12-14 (see #10a, #10b).
- **#10. Seed data.** CATEGORY, DOCUMENT_TYPE, REQUIRED_DOCUMENT and AVOID_ITEM rows drafted from background.md in db/seed/02_reference_data.sql. Approved 2026-12-14 (see #10a, #10b).
- **#12. Notifications.** No table. The backend calls a single function notify(recipient, event, payload) that only writes a log line in the demo.
- **#13. Image search.** M3 implements text search plus barcode lookup only. Image-vector similarity (VERSION_IMAGE.image_vector) is not built; image_vector stays NULL. *Updated 2026-12-23: exact product (barcode / OCR) + "Sản phẩm tương tự" (CLIP on product photos and product types; image_vector filled on approval), see "Decisions 2026-12-23 (FR-018 similar products)".*
- **B1. Pending seller and products.** A seller whose selling_status is PENDING may create DRAFT product versions. Submitting a version (DRAFT → PENDING) requires selling_status ACTIVE and the product's category GRANTED in the seller's current scope.
- **B2. Active seller submitting a new round.** An ACTIVE seller who submits a new application round stays ACTIVE; SELLER keeps the legal details and scope of the last APPROVED round until the new round is APPROVED. If the new round gets NEED_MORE or REJECTED, the seller stays ACTIVE on the old data.
- **#10a. Facility food-safety certificate (platform rule).** "Giấy chứng nhận cơ sở đủ điều kiện ATTP" is a mandatory seller document for ENTERPRISE sellers (DOCUMENT_TYPE.seller_requirement = ENTERPRISE, has_expiry). This is a platform rule, stricter than NĐ 15/2018 Điều 12; HOUSEHOLD sellers stay exempt. Its expiry drives the ACTIVE → TEMP_SUSPENDED rule for enterprises.
- **#10b. Ngũ vị tân.** Hành, tỏi, hẹ, kiệu are all mandatory AVOID_ITEMs: every submitted version declares each of them.
- **#9/#10 seed approved** with the two changes above (db/seed/).

- **Time convention.** DATETIME columns hold Vietnam wall-clock time without zone (UTC+7, no daylight saving); the app's MySQL sessions run with time_zone +07:00 and the seed files compute the time from UTC_TIMESTAMP(). Every datetime in an API response is ISO 8601 with its offset (2026-12-14T21:42:05+07:00); date-only fields (expiry_date, valid_until, ...) stay YYYY-MM-DD and are Vietnam calendar dates. Datetimes sent to the API must carry an offset. Scheduled jobs (30-minute auto-cancel, 3-day auto-complete, document expiry) use the same clock (app/core/clock.py): deadlines are computed from clock.now() / clock.today() against the stored values.
- **API errors.** Every endpoint declares in OpenAPI its 401/403/404/409/422 responses with every error.code it can return; tests fail if the API returns an undeclared code.
- **Roadmap (7 milestones).** Extends the M1–M3 split above to seven milestones; M1–M3 stay as they were.
  - M1 = UC11 + UC01, with authentication for buyer, seller and staff, permissions and audit.
  - M2 = UC02 + UC04.
  - M3 = UC03 (text search and barcode lookup, #13).
  - M4 = UC12 + UC05.
  - M5 = UC06 + UC07 + UC08 + UC13, with two scheduled jobs: cancel an ONLINE order whose CHARGE is not SUCCESS 30 minutes after placed_at (shop orders CANCELLED by SYSTEM, reservations RELEASED), and complete a DELIVERED shop order 3 days after the DELIVERED event (§ order lifecycle above).
  - M6 = UC14 + UC09 + UC15 + UC16.
  - M7 = UC17 + UC18 + UC10, with the scheduled job for expired documents (ACTIVE → TEMP_SUSPENDED, AUTO_SUSPEND).
  - Rule: a milestone is finished only when its tests pass, together with every earlier milestone's tests. Work on the next milestone starts only after that.

## Decisions 2026-12-15 (M2: UC02 + UC04)

Decided by Phuc on 2026-12-15. These close open-issues.md #21–#30.

- **is_purchasable (§8).** One function decides whether a product can be bought: seller ACTIVE; category GRANTED in the seller's current scope; neither seller_hidden nor staff_hidden; the latest submitted version (highest version_no with submitted_at set) is APPROVED; at least one batch that is not locked, not expired (expiry_date ≥ today) and has available quantity > 0 (quantity_on_hand − RESERVED). Submitting version 2 takes the product off sale even though version 1 is still APPROVED; approving version 2 puts it back. M3 (search) and M5 reuse this function.
- **#21 OCR.** An OCR adapter: Tesseract with Vietnamese data (`vie`) when installed; otherwise every expected field of the photo is stored UNREADABLE (never guessed). Tests use a fake adapter. README explains how to install Tesseract on Windows. The `p41` demo needs Tesseract.
- **#22 Label conflict.** A fixed keyword list per animal AVOID_ITEM (egg, milk, honey). `label_conflict` is set when the label text contains a keyword and the seller declared the item ABSENT or UNKNOWN. Plant milks ("sữa đậu nành", "sữa dừa", "sữa hạt" and the like) never match. `conflict_flag` is also set when diet_type is VEGAN and the OCR VEGAN_CLAIM is a vegetarian-only claim (for example "chay trứng sữa", "lacto", "ovo"). Both only warn the moderator; nothing is decided automatically. *Updated 2026-12-24: read live by the field checks, see "Decisions 2026-12-24 (withdraw, category, batches, non-vegetarian words)".*
- **#23** The seller may add batches before the product is approved. **#24** A batch may be created already expired; it is never sellable. **#25** The seller may change `quantity_on_hand` of a batch at any time; `batch_code` and `expiry_date` only while the batch has no reservation and no order line (*updated 2026-12-24; before, the expiry date was always open and the code never*); batches are not deleted; `quantity_on_hand` may not drop below the RESERVED quantity; `is_locked` changes only through MEASURE (UC16).
- **#26** *(updated 2026-12-24)* The seller may change a product's category while the product never had an APPROVED version, only to a category granted to the shop, and not while a version is PENDING (withdraw it first). The required papers follow the new category. **#27** At most one DRAFT version per product; a new DRAFT (version_no + 1, copied from the latest version, including its photos, OCR results and document links) may be opened whatever the state of the latest version; versions are never deleted.
- **#28** A SUSPENDED seller may only read: no draft, price, batch or document changes. Other statuses (PENDING, ACTIVE, TEMP_SUSPENDED, REJECTED) may edit drafts, price and batches; submitting needs ACTIVE and a GRANTED category (B1).
- **#29** APPROVE re-checks that the seller is ACTIVE and the category still GRANTED; REQUEST_MORE and REJECT are always allowed on the current PENDING version.
- **#30** Label photos are served only to the owner seller and staff with PRODUCT_REVIEW in M2 (`GET /product-images/{image_id}/file`); photos of approved versions become public in M3.


## Decisions 2026-12-15 (M3: UC03 + demo loader)

Decided by Phuc on 2026-12-15. These close open-issues.md #31–#35.

- **#31 Search.** A keyword matches product_name, brand or manufacturer of the approved version, ignoring case and accents, with "đ" treated as "d" (handled in the query, not in the data). ingredients_text is not searched. Ranking: exact barcode, then name starts with the keyword, then name contains it, then brand/manufacturer; ties by newest approval. Every sort (relevance, price ascending, price descending) ends with product_id as tiebreaker, so pages are stable.
- **#32 Pagination.** `page` (from 1), `page_size` (default 20, max 100), `total` in the response.
- **#33** The detail page shows the earliest expiry among sellable batches and the total available quantity.
- **#34** "Verified content" on the detail page: VALID linked product documents (type, issuer, expiry), checked-at date, and the avoid-item table with MAY_CONTAIN warnings. No files, document numbers or seller legal data.
- **Dietary filter, missing rows.** A missing VERSION_AVOID_STATUS row counts as UNKNOWN: in Vegan mode a missing row for any animal-product avoid item excludes the product, and for a ticked ingredient a missing row excludes it (§8 "UNKNOWN or a missing row never passes an exclusion filter").
- **#35 Demo loader.** scripts/load_demo_data.py uses the API only. It needs one existing moderator (DEMO_MOD_EMAIL / DEMO_MOD_PASSWORD) and DEMO_SELLER_PASSWORD for the demo sellers, all from environment variables. Seller documents are placeholder PDFs marked "DỮ LIỆU MÔ PHỎNG". It prints a summary at the end and exits non-zero if any step fails.

## Decisions 2026-12-15 (M4: UC12 + UC05)

Decided by Phuc on 2026-12-15. These close open-issues.md #36–#42 (and #8, #11 for the demo).

- **#36 Quote lifetime.** A QUOTED quote expires 30 minutes after it is answered. A quote found past expires_at is marked EXPIRED; the buyer requests a new one.
- **#37 Simulated delivery partner.** Adapter with a simulated partner that answers at once: 20 000 VND when the buyer's province equals the shop's pickup province, else 35 000 VND. The buyer's province is ADDRESS.province; only SELLER.pickup_address is parsed (last comma segment). Both are normalised (accents stripped, "Tỉnh", "Thành phố", "TP." removed, case ignored). A pickup province that cannot be read gets the inter-province fee; quoting never fails because of it.
- **#38 cart_signature** = SHA-256 of the sorted "product_id:quantity:current_price" of that shop's cart lines.
- **#39 Reservation** takes unlocked, unexpired batches with the earliest expiry first (FEFO), splitting a line across batches when needed.
- **#40 Price changed.** Checkout returns 409 PRICE_CHANGED with the new prices; POST /buyers/me/cart/confirm-prices sets price_at_add = current_price; then a new quote is needed (the signature includes the price).
- **#41** Only a purchasable product can be added, with quantity ≤ its sellable quantity. The cart flags lines that became unpurchasable, short or repriced; checkout refuses the whole cart and creates nothing.
- **#42** M4 records payment_method ONLINE and leaves shop orders PLACED; CHARGE, the 30-minute cancel job and ACCEPT come in M5.
- **Order transaction.** Locks the buyer's CART_ITEM rows FOR UPDATE first, then the BATCH rows by batch_id. A second confirm with another request_key finds the cart empty: 422 CART_EMPTY.
- **request_key.** Same buyer: 200 with the order already created (the first create is 201). Owned by another buyer: 409 REQUEST_KEY_TAKEN; their order is never returned.
- **Quotes and addresses.** Deleting an address deletes its delivery quotes that no shop order uses; 409 ADDRESS_IN_USE only if a shop order uses one. A quote used by a shop order is never used again (shop_order.quote_id is UNIQUE).
- **Order code** shown to users = shop_order_id. ORDER.ship_address = "street, ward, province".

## Decisions 2026-12-15 (before M5: open-issues #1, #3, #4, #12)

Decided by Phuc on 2026-12-15. M5 is split into M5a (UC06 + 30-minute cancel job) and M5b (UC07, UC13, UC08 + 3-day completion job).

- **#1 Delivery FAILED** (COD or ONLINE): the shop order becomes CANCELLED, cancelled_by SYSTEM, cancel_reason "delivery failed", reservations RELEASED. No second attempt, no COD limit. An ONLINE shop order whose CHARGE was SUCCESS also opens a REFUND in UNDER_REVIEW. "No cancellation from SHIPPING on" applies to buyers only.
- **#3 Partner refuses a waybill cancellation:** the shop order goes back to ACCEPTED; the buyer can only complain after delivery.
- **#4 PICKED_UP and other milestones:** a demo endpoint advances shipment milestones with source SIMULATED; the seller may also record PICKED_UP by hand (source SELLER).
- **#12 Notifications:** log only (notify()); the frontend polls statuses. No email.

## Decisions 2026-12-15 (M5a: UC06 + 30-minute cancel job)

Decided by Phuc on 2026-12-15. These close open-issues.md #44–#48.

- **#44** A new CHARGE may be created only when every earlier CHARGE of the order is FAILED or SEND_FAILED, and only before placed_at + 30 min; at most one CHARGE is PENDING, SUCCESS or NEEDS_CHECK.
- **#45 Simulated gateway.** POST /buyers/me/orders/{order_id}/payments creates the CHARGE (request_ref saved first, amount = grand total from the database). The gateway answers on POST /payments/gateway/callback, signed with HMAC-SHA256 over the raw body (GATEWAY_SECRET), compared with hmac.compare_digest. POST /demo/payments/{txn_id}/result plays the buyer finishing payment; /demo/* routes exist only when DEMO_MODE=true (default false), only the order's buyer may call them, and the amount always comes from the database.
- **#46** Amount or reference mismatch → NEEDS_CHECK, order unchanged. A second SUCCESS on an order already paid → NEEDS_CHECK, no state change.
- **#47** Late payment: one REFUND per shop order, amount = its lines + its quote fee, reason "Thanh toán đến sau khi đơn đã hủy", status UNDER_REVIEW.
- **#48** APScheduler BackgroundScheduler runs the cancel job every minute (SCHEDULER_ENABLED, off in tests); `python -m app.cli run-jobs` runs it once.
- **Deadline in the callback.** The callback itself checks placed_at + 30 min: a SUCCESS confirmed at or after the deadline is a late payment (the shop orders are cancelled by SYSTEM if not yet cancelled, and a REFUND is opened), whether or not the job has run.
- **Job.** After locking each ORDER row the job re-reads the CHARGE status and skips the order if it became SUCCESS. An order with a NEEDS_CHECK CHARGE is still cancelled; the job logs a warning.
- **Lock order everywhere:** ORDERS → PAYMENT_TXN → SHOP_ORDER (then STOCK_RESERVATION).

## Decisions 2026-12-15 (M5b: UC07, UC13, UC08 + 3-day completion job)

Decided by Phuc on 2026-12-15. These close open-issues.md #50–#55.

- **#50 Waybill.** After ACCEPTED the seller requests a waybill; request_ref is saved before sending; the simulated partner answers at once with a waybill_code (SHIPMENT CREATED, promised_at = created_at + 3 days). At most one shipment per shop order that is not CANCELLED or FAILED (a SEND_FAILED request does not count); a second request is 409, the same request_ref returns the existing shipment.
- **#51** The simulated partner does not answer a waybill cancellation at once (the shop order shows CANCEL_PENDING); POST /demo/shipments/{id}/cancellation {CONFIRM|REFUSE} plays the partner (DEMO_MODE only, called by the shop's seller).
- **#52 Milestones.** PICKED_UP only from a CREATED shipment of an ACCEPTED shop order; IN_TRANSIT after PICKED_UP; DELIVERED or FAILED after PICKED_UP. A milestone already recorded for the shipment → 409. event_time must be ≥ the previous event's event_time and not in the future. The seller may record only PICKED_UP (source SELLER); the demo endpoint records PICKED_UP, IN_TRANSIT, DELIVERED, FAILED (source SIMULATED, called by the shop's seller).
- **Shipment status mapping.** PICKED_UP and IN_TRANSIT → IN_TRANSIT; DELIVERED → DELIVERED; FAILED → FAILED; partner-confirmed cancellation → CANCELLED (with a CANCELLED event). Partner refusal → back to CREATED.
- **#53** The seller can ACCEPT (ONLINE only after a SUCCESS CHARGE) or REJECT (reason required) only a PLACED shop order. REJECTED releases the reservations.
- **#54** DELIVERED sets the reservations FULFILLED. The buyer confirms receipt (DELIVERED → COMPLETED), or the job completes the shop order 3 days after the DELIVERED event's event_time.
- **#55** The buyer's order view shows, per shop order, its shipments (waybill, status, promised_at) and milestone history with sources; the latest milestone is the last event by event_time.
- **Multi-shop money.** The CHARGE amount = lines + fee of the shop orders that are not CANCELLED or REJECTED when the charge is created (409 NOTHING_TO_PAY if none). A shop order is "included in the charge" unless it was already CANCELLED or REJECTED before the charge was requested. Timestamps have one-second precision, so the order of events is read from AUDIT_LOG.log_id: excluded when its CANCEL/REJECT audit row comes before the charge's CREATE row. After a SUCCESS, every included shop order that is CANCELLED or REJECTED gets one REFUND (UNDER_REVIEW); a later cancellation, rejection or failed delivery of an included shop order of a paid order also opens one. The callback treats REJECTED like CANCELLED.
- **30-minute job** cancels only shop orders still PLACED; it never overwrites REJECTED.
- **Deliberate limitation: event order from AUDIT_LOG.log_id.** The ERD is frozen: PAYMENT_TXN has no column naming the shop orders it paid for, and DATETIME columns keep whole seconds, so "shop order closed before the charge was created" cannot be read from timestamps. The code compares AUDIT_LOG.log_id instead: the CHARGE CREATE row and the SHOP_ORDER CANCEL/REJECT row. This is safe because (1) `record()` adds the audit row to the same session, so it is inserted in the same transaction as the state change and commits or rolls back with it; (2) create_charge, reject, buyer cancel, the cancel job and the callback all hold the ORDERS row lock (FOR UPDATE, first in the lock order) while they write, so the two transactions run one after the other and the later one gets the larger auto-increment log_id. If the ERD is reopened, a CHARGE ↔ SHOP_ORDER link table would replace this. The same frozen-ERD limitation applies to complaint staff notes, which are read from AUDIT_LOG.reason (see "Staff notes to a party" under M6a).

## Decisions 2026-12-15 (M6a: UC14 reviews, UC09 complaints)

Decided by Phuc on 2026-12-15; they close open-issues #5, #57, #58, #59.

- **#57 Reviews.** One review per order line, only by the buyer of that line, only when its shop order is COMPLETED (404 `ORDER_LINE_NOT_FOUND` for another buyer's line, 409 `SHOP_ORDER_NOT_COMPLETED`, 409 `REVIEW_EXISTS`). Rating 1–5, comment ≤ 1000. The public list `GET /products/{id}/reviews` shows rating, comment, date and a masked buyer name (first letter of the full name + `***`), never email or phone, and only reviews with `is_visible`. The product page gains `review_average` (one decimal, null without reviews) and `review_count`, both over visible reviews only. Reviews stay public while a product is out of stock; a product hidden by the seller or by staff has no public reviews page (404). No staff action on `is_visible` in M6.
- **#58 Complaint eligibility.** A buyer may complain about a shop order that is DELIVERED or COMPLETED. NOT_RECEIVED is also allowed while the shop order is SHIPPING and now > `promised_at` of its live shipment (not CANCELLED/FAILED). No time window. Otherwise 409 `COMPLAINT_NOT_ALLOWED`. `line_id`, when given, must be a line of that shop order (404 `ORDER_LINE_NOT_FOUND`). At most one unfinished complaint (not RESOLVED or CLOSED) per shop order and line (409 `COMPLAINT_EXISTS`); the check runs under the SHOP_ORDER row lock.
- **First status.** NOT_RECEIVED starts OPEN with or without files (no photo can prove a missing parcel). Every other type starts OPEN with at least one file and NEED_EVIDENCE without. At most 5 files per request (422 `TOO_MANY_FILES`).
- **#59 / #5 COMPLAINT transitions.** OPEN → NEED_EVIDENCE (staff asks for evidence), AWAITING_SELLER (staff asks the seller), ESCALATED, RESOLVED. NEED_EVIDENCE → OPEN when the buyer adds evidence. AWAITING_SELLER → OPEN when the seller explains. NEED_EVIDENCE or AWAITING_SELLER → OPEN when the assigned staff member resumes the case (the buyer or seller never answers). ESCALATED → RESOLVED. Any unfinished state → CLOSED (the buyer withdraws, or the assigned staff member closes with a reason). RESOLVED and CLOSED are final. Anything else is 409 `COMPLAINT_STATUS_CONFLICT`. The complaint row is locked FOR UPDATE before the status is read. RESOLVED needs `verification` CONFIRMED or NOT_CONFIRMED and a resolution text; `resolved_at` is set on RESOLVED and CLOSED.
- **Assignment.** Staff with COMPLAINT_HANDLE may claim an unassigned unfinished case (409 `COMPLAINT_ASSIGNED` if someone else has it; claiming one's own case again changes nothing). Every other staff action (request evidence, ask the seller, escalate, resume, resolve, close) requires being the assignee, otherwise 409 `NOT_ASSIGNEE`. Reading the queue and the detail needs only COMPLAINT_HANDLE. ESCALATED waits for the administrator's refund or measure decision (M6b); the administrator holds no COMPLAINT_HANDLE, so the assignee records the result.
- **Evidence files.** Same type and size limits and path-traversal protection as DOCUMENT (`storage.read_uploads`, `save`, `resolve`; PDF, JPG, PNG, WEBP; `MAX_UPLOAD_BYTES`). `GET /complaint-evidence/{id}/file` serves a file only to the buyer who raised the complaint, the seller of that shop order, and staff with COMPLAINT_HANDLE (404 `EVIDENCE_NOT_FOUND` for anyone else, 403 for staff without the permission); staff downloads are audited. Files are `private, no-store`.
- **Staff notes to a party (ERD frozen, no column).** COMPLAINT has no field for what staff tell the buyer or the shop, so the note of each action is kept as the `reason` of its AUDIT_LOG row and read back from there: the buyer's complaint detail shows the notes of REQUEST_EVIDENCE, the seller's shows the notes of ASK_SELLER, each newest first (by log_id) with its time in +07:00 (`staff_notes`). The notes of ESCALATE and RESUME are internal: only staff see them, never the buyer or the seller. Same reasoning as the log_id limitation under M5b; a note column on COMPLAINT or a COMPLAINT_NOTE table would replace this if the ERD is reopened.
- **Who sees what.** The seller's view shows the tracking code, type, description, evidence, status, verification and resolution, never the buyer's name, phone or address. Staff see the buyer id and the order. Every state change writes an AUDIT_LOG row (entity COMPLAINT / PRODUCT_REVIEW) in the same transaction and calls `notify()`.

## Decisions 2026-12-15 (M6b: UC15 refunds, #49 reconciliation, UC16 measures)
- **What was collected is computed, not stored (ERD frozen).** For a shop order: ONLINE counts (lines + quote fee) only when a SUCCESS CHARGE covered it, read with `included_in_charge` from AUDIT_LOG.log_id ordering as in M5b (a shop order closed before the charge was requested was never covered); COD counts once the shop order is DELIVERED or COMPLETED. A refund is allowed while `amount ≤ collected − refunds that are not REJECTED or FAILED` (#60). Several partial refunds are allowed.
- **Opening.** The assignee of a complaint in OPEN, ESCALATED or RESOLVED opens a refund (UNDER_REVIEW) for that complaint's shop order (#67). Refunds opened by cancellation or late payment (M5a/M5b) use the same approve/reject path. The same staff member may open and approve (open-issues #72).
- **Approval.** Needs REFUND_APPROVE. Above the holder's max_amount an approve moves the refund to ESCALATED (HTTP 200); an ESCALATED refund is decided only by a holder with no limit (the administrator), others get 403. Approve creates a REFUND PAYMENT_TXN through the gateway adapter `create_refund` (request_ref saved first); a send failure makes the txn SEND_FAILED/FAILED and the refund FAILED. The signed callback settles it: SUCCESS → refund COMPLETED, FAILED → refund FAILED; any answer that does not add up → txn NEEDS_CHECK, refund stays APPROVED (#74). Retry (FAILED → APPROVED) creates a new REFUND txn and checks the cap again under the same locks, within the retrier's limit (#71).
- **Lock order (#65).** Every refund write locks ORDERS → PAYMENT_TXN (all of the order's) → SHOP_ORDER → REFUND (→ COMPLAINT when opened from one).
- **Reconciliation (#49, #62).** `GET /staff/payments` lists NEEDS_CHECK transactions; `POST /staff/payments/{id}/reconcile` settles one once. CONFIRM_SUCCESS on a CHARGE runs the same code as the callback's SUCCESS (`apply_charge_success`): the 30-minute deadline is judged by when the answer arrived (`confirmed_at`), not when staff settle it; late → shop orders cancelled by SYSTEM and refunds opened. If the order already has another SUCCESS charge it is refused (409 DUPLICATE_PAYMENT, #66); staff use MARK_FAILED and the money is returned at the gateway. REFUND_APPROVE is used for this temporarily; UC17 can add a dedicated permission.
- **Measures (#63, #68–#70).** Support (MEASURE_PROPOSE / MEASURE_DECIDE) applies a LOCK_BATCH only when its linked complaint is RESOLVED with verification CONFIRMED and the batch belongs to a product of that complaint's shop order. Everything else, and every HIDE_PRODUCT, moves to ESCALATED when Support applies it; only the role Administrator applies or rejects an ESCALATED measure, applies a PROPOSED one directly, and lifts a HIDE_PRODUCT. Support lifts a LOCK_BATCH. One live (PROPOSED, ESCALATED, APPLIED) measure per product or batch. Applying or lifting sets `staff_hidden` / `is_locked` in the same transaction; existing reservations and orders are not cancelled (#73).

## Decisions 2026-12-15 (M7: UC17 permissions and criteria, UC18 selling rights, UC10 work queues and reports)
- **Real permissions replace the two shortcuts (#75, resolves #62/#68).** `PAYMENT_RECONCILE` (Support, Administrator) guards payment reconciliation; `MEASURE_ESCALATED` (Administrator) guards the measures beyond Support's remit. No code compares a role name any more (`has_role` is gone; a test greps `app/` for it). A database created before M7 gets both through `db/seed/03_m7_permissions.sql` (idempotent, `INSERT IGNORE`); seed 01 already contains them for new databases.
- **Roles and grants (UC17, #76, #77).** Everything needs `PERMISSION_MANAGE`. A grant is created or its limit changed with PUT, removed with POST .../revoke, each with a reason and an audit row (entity ROLE_PERMISSION, actions GRANT / CHANGE_LIMIT / REVOKE; STAFF_ROLE ASSIGN / REMOVE). A limit (`max_amount`) exists only for `REFUND_APPROVE` and must be > 0, else 422 `LIMIT_NOT_APPLICABLE`. Edits carry the version the editor opened (`expected_updated_at`): a different one gives 409 `STALE_VERSION`. A change that would leave nobody holding PERMISSION_MANAGE is refused (409 `LAST_PERMISSION_MANAGER`), checked under a lock on the PERMISSION_MANAGE permission row so two administrators cannot remove each other at once. Permissions are read from the tables on every request, so a change applies at once. Every UC17 write sets `updated_at = GREATEST(now, previous + 1 second)` so two edits in one second still get different versions (#82).
- **Selling rights (UC18, #78, #79, owner's change 2).** Suspend (SELLER_SUSPEND, Administrator): ACTIVE or TEMP_SUSPENDED → SUSPENDED, a SELLER_DECISION SUSPEND with the reason. Restore needs every mandatory document VALID and unexpired (else 409 `RESTORE_NOT_ELIGIBLE` listing `missing_documents`): TEMP_SUSPENDED → ACTIVE by `SELLER_RESTORE` (the Moderator "records RESTORE once a valid replacement is checked"), SUSPENDED → ACTIVE only with `SELLER_SUSPEND` (the Administrator). The Administrator gets no moderation rights. Checking a replacement document never restores a seller by itself. Both write a SELLER_DECISION (RESTORE carries `valid_until`), an audit STATUS_CHANGE with the reason and a notification; the seller row is locked FOR UPDATE.
- **Daily document job.** `expire_documents` (00:05): a VALID document with `expiry_date < today` becomes EXPIRED (audit by SYSTEM). If it leaves a mandatory seller document uncovered and the seller is ACTIVE, the seller becomes TEMP_SUSPENDED with an `AUTO_SUSPEND` decision (staff NULL, trigger_document_id set). Idempotent; SUSPENDED sellers and UNCHECKED documents are not touched; the expiry day itself is still valid.
- **Criteria (UC17, #81, owner's changes 3–4).** Document types (create, edit name / requirement / has_expiry; `applies_to` is fixed) and required documents per category (set, change `is_mandatory`, remove) are versioned by `updated_at`; an edit never rewrites documents or declarations already filed. PRODUCT types need requirement NONE; required documents accept PRODUCT types only. Avoid items have no `updated_at` (ERD frozen), so no STALE_VERSION there, and are never deleted: `is_active = false` retires one. Creating an avoid item, turning `is_animal_product` or `is_mandatory` on, or reactivating one first returns 409 `IMPACT_CONFIRM_REQUIRED` with `{products_leaving_vegan_filter, products_missing_for_avoid_filter, affected_products}` when that count is above 0 (approved = latest APPROVED version, shop ACTIVE, product not hidden; a missing declaration never passes); repeating with `confirm_impact = true` applies it.
- **Work queues and reports (UC10, #80).** `GET /staff/work-queues` (WORKQUEUE_VIEW) returns only the queues the caller may act on, with a count and the 10 oldest ids. Reports (REPORT_VIEW): period = `orders.placed_at` as Vietnam dates, both ends inclusive, at most 366 days (422 `INVALID_PERIOD`). Goods value excludes CANCELLED/REJECTED shop orders and unpaid ONLINE orders, which are shown as `pending_payment`. Per shop: on-time rate is delivered-on-time over delivered-with-a-promise (denominators shown, rate null when 0), seller cancellations include rejections, verified complaints are CONFIRMED ones. `GET /staff/audit-log` (AUDIT_VIEW) is read-only, newest first, paged (page_size at most 200).

## Decisions 2026-12-15 (FR-018 image search, basic level; open-issue #13)
- **Level.** Barcode + OCR only; no image-vector similarity (VERSION_IMAGE.image_vector stays unused). No image-search endpoint existed before. *Superseded on 2026-12-23 by "FR-018 image search v2" below; this level is still what `IMAGE_SEARCH_ENGINE=basic` (or a machine without the model) runs.*
- **Endpoint.** `POST /search/by-image` (public like the text search; multipart `photo`, JPG/PNG/WEBP, same size limit as other uploads; optional `diet` and `avoid` query parameters as in `GET /products/search`). Response `{matched_by: "BARCODE" | "TEXT" | null, message, items, total}`; nothing found gives an empty list, `matched_by` null and `message` "Không tìm thấy". An unreadable file is 422 `BAD_IMAGE`; the photo is never stored.
- **Order.** (1) A retail barcode decoded from the photo (zxing-cpp; 6–14 digits, UPC-A also tried with a leading zero) is matched exactly against the product barcode: `BARCODE`. (2) If no code is readable or none matches a product the buyer can buy, the photo goes through the existing OCR adapter and the words are compared with each product name: a product matches when at least 60% of the words of its name (at least two, accents and case ignored, small OCR mistakes tolerated) are read in the photo: `TEXT`, best match first. Without Tesseract the text step finds nothing.
- **Filters.** Both steps use `catalog.search`, so a product that cannot be bought (shop not ACTIVE, hidden, no stock rule) and the Vegan / non-Vegan and avoid-item rules (only ABSENT passes an avoid filter; missing rows never pass) behave exactly as in the text search.

## Decisions 2026-12-23 (FR-018 similar products, Shopee-style; open issue #13)
Replaces the VISUAL step of "FR-018 image search v2" below; barcode, OCR, model, vectors, webcam and offline rules there still hold.
- **Result.** `POST /search/by-image` returns two lists. `items` (with `matched_by` BARCODE / TEXT / VISION) is the exact product, found as before at the basic level: a barcode in the photo, else the label words read by OCR, else the optional Vision API. The web shows it first as "Đúng sản phẩm này". `similar` holds up to 8 products that look like the photo, one entry per product, best first, each with `similarity` 0-1; the web shows them as "Sản phẩm tương tự" (photo, name, shop, price, %). An exact product is never repeated in `similar`. Only when both are empty: `message` "Không tìm thấy sản phẩm tương tự…". The old `VISUAL` value and `scores` are gone.
- **What "similar" compares.** Product photos only (`VERSION_IMAGE` face OTHER of APPROVED versions), never the FRONT / INGREDIENTS labels, which all share one design. Score = 0.2 × image + 0.8 × 2.5 × text. *image* is the cosine similarity with the product's closest product photo (max over all its OTHER photos). *text* is the cosine similarity with the CLIP text vector of the product's type, taking the best of 2-3 English descriptions ("a photo of soy sauce", "a bottle of soy sauce"). A product with no product photo uses its text part for both. The type comes from the product name by keyword rules in code (`app/modules/imagesearch/product_types.py`, 24 types; no column, no schema change). Products under the **floor 0.63** are dropped, so a car or a face returns nothing. Candidates come from `catalog.search`, so only buyable products appear, with the diet / avoid filters.
- **Text model.** The text tower of the same OpenCLIP ViT-B/32 (same pinned revision, MIT) runs in numpy, like the image tower. `download-image-model` now also fetches it (254 MB at the source, stored as float16: 127 MB on disk) plus the tokenizer (1.4 MB). It is checked against a reference vector from PyTorch/transformers (cosine 0.99999). The ~70 description vectors are computed once and cached in `var/models/` (120 KB). The text tower is then released, so a running backend does not keep it.
- **Default.** `IMAGE_SEARCH_ENGINE=clip` (exact + similar) is the default again. `basic` gives the exact product only; so does `clip` on a machine without the model.
- **Evaluation without leakage (2026-12-23).** 49 Pexels photos (free licence), none of them a catalogue photo or from the same shoot (ids checked against `docs/demo-data/product_photos.json`, and neighbouring ids too). 39 are food photos of our types (soy sauce, chili sauce, fish sauce, tofu, mushrooms, nori, nuts and sesame, plant milk, tea, coconut, coffee, cookies, rice crackers, candy, banana chips, noodles, mooncake, sesame oil, curry). 10 are unrelated (car, dog, laptop, person, steak, grilled chicken, bicycle, building, shoes, cat). Ids, labels (relevant types) and the tune / test split are in `tests/fixtures/image_search_external/photos.csv`; the photos stay out of git (`scripts/fetch_image_search_external.py` downloads them to `var/eval/`). `scripts/eval_image_search.py --external` reports *hit@3 by type* (at least one of the first 3 similar products has a relevant type), *precision@3* (share of the 3 slots that are relevant) and the share of unrelated photos that return nothing. For every step the floor is chosen on the tune half (22 food + 5 unrelated) and reported on the test half (17 food + 5 unrelated):

  | step | floor | test hit@3 (type) | test precision@3 | test unrelated → nothing | kept |
  |---|---|---|---|---|---|
  | 0. image only, product photos | 0.593 | 64.7% (11/17) | 27.5% | 100% (5/5) | base |
  | a1. + text prototypes, mean of descriptions | 0.618 | 82.4% (14/17) | 51.0% | 100% (5/5) | improved by a2 |
  | a2. + text prototypes, best description, text alone when no product photo | 0.632 | **100% (17/17)** | 60.8% | 100% (5/5) | **yes** |
  | b. type-first: only products of the query's top-1 type | 0.632 | 88.2% (15/17) | 56.9% | 100% (5/5) | no (worse) |
  | b. type-first: top-2 types | 0.632 | 100% (17/17) | 60.8% | 100% (5/5) | no (no gain) |
  | c. multi-reference: max over all product photos | — | same as a2 | — | — | built in; no effect on the demo data (each product has at most one product photo) |
  | d. larger CLIP (ViT-L/14) | — | not tried: a2 already ≥ 90% | — | — | — |

  The image/text weight (0.8) was chosen on the tune half from 0, 0.1, … 1.0, and so were the floor and the two a2 changes (both came from looking at tune-half misses only). The margin is thin: the best unrelated photo scores 0.611 (a steak), the weakest food photo 0.638. At 0.65 the test hit@3 drops to 88%; at 0.60 one tune unrelated photo gets results. With 17 + 5 test photos one photo is 6 points (food) or 20 points (unrelated), so these numbers are indicative, not precise.
  *Measured again after all 42 products got a photo (same day):* Pexels 40104203 became the catalogue photo of p02, so it left the test half and 15949775 (soy sauce poured next to sushi) took its place. Image only 64.7%, a1 82.4%, a2 100% (17/17), type-first top-1 88.2%, unrelated 5/5 at every step. The margin is thinner: weakest food photo 0.630 (the floor is 0.63), best unrelated 0.611.
- **Exact product, reported apart** (it is only expected when the pack's barcode or text is visible). Synthetic label shots (`tests/fixtures/image_search_eval`, same-source): exact top-1 64.8% (57/88), all of it from label shots: label 27/30, label crops 30/30, product photos 0/28. Leakage-free hold-out (`--holdout`, 234 queries): exact top-1 36.3%, top-3 43.6%, identical to `basic` (FRONT labels 40/40 clean and 37/40 webcam, product photos 0/74 since they show no text); a label of a product removed from the catalogue gives a wrong exact match in 35.0% (28/80) and never brings similar products (labels are not compared). No claim of 90% is made for the exact product.
- **RAM and disk (measured, Windows, 2026-12-23).** Backend process after the first image search: +379 MB private (the image tower, as before). The first search on a machine without the cached description vectors loads the text tower once: +385 MB, and it is released afterwards. Disk: 351 MB image tower + 127 MB text tower + 1.4 MB tokenizer, all in `var/models/`, never committed. Latency: computing the photo vector adds ~0.15 s; a whole search (with OCR) has a median of 1.9 s on the synthetic set (eval run on a busy machine).

## Decisions 2026-12-23 (FR-018 image search v2: barcode -> visual similarity -> OCR re-rank; open issue #13)
*Superseded for the visual part by "FR-018 similar products" above: labels are no longer compared, there is no VISUAL match.*
- **Order.** (1) A barcode in the photo is an exact match, unchanged (`BARCODE`). (2) The photo's vector is compared (cosine similarity) with `VERSION_IMAGE.image_vector` of the photos of the APPROVED version of every product the buyer can buy; a product scores its closest photo; the 5 closest are the candidates. (3) The OCR words of the photo re-rank them: a candidate whose name is read (same rule as the TEXT step: ≥ 60% of the name's words, at least two) gains 0.10. (4) Candidates are offered (`matched_by = VISUAL`, best first, `scores` in the same order) only when the best is visually ≥ 0.62 on its own, or ≥ 0.50 and its name is read; then every candidate ≥ 0.50 (or whose name is read) is listed. (5) Otherwise the OCR words are matched against every product name as at the basic level (`TEXT`), but a product that has vectors must also be ≥ 0.50 alike. (6) Then the optional Vision API, then "Không tìm thấy sản phẩm phù hợp với ảnh. Hãy thử chụp rõ nhãn hoặc mã vạch hơn." OCR is skipped when the best candidate is ≥ 0.72 and 0.05 ahead of the next (it could not change the answer; saves ~1 s).
- **Same filters.** Candidates come from `catalog.search`, so only buyable products (APPROVED latest version, shop ACTIVE, not hidden) appear, with the same diet / avoid rules as the text search.
- **Model.** OpenCLIP ViT-B/32 trained on LAION-2B (`laion/CLIP-ViT-B-32-laion2B-s34B-b79K`, MIT licence, revision `1a25a446712b`), image tower only, run in numpy on the CPU. Chosen over DINOv2-small (Apache-2.0) and OpenAI CLIP ViT-B/32 (MIT) by the evaluation set: top-1 88/88 vs 31/88 and 66/88 as a pure image retriever. The weights are downloaded once from the authors' Hugging Face page by `python -m app.cli download-image-model` (HTTP range requests fetch only the image tower, ~350 MB) and checked against a reference vector computed with the original PyTorch model; they are never committed. No external API is called and the buyer's photo is never stored or sent anywhere.
- **Vector.** 512 float32, little-endian, unit length = 2048 bytes, exactly `VARBINARY(2048)`: no schema change. Computed for every photo of a version (FRONT, INGREDIENTS, OTHER) when the moderator approves it; a new draft copies the vectors of the photos it copies; `python -m app.cli rebuild-image-vectors [--all]` fills the missing ones (the demo reset runs it). A version not yet approved has no vectors.
- **Switch.** `IMAGE_SEARCH_ENGINE=basic` (default since the leakage-free evaluation below) or `clip` (option). Missing or broken weights never stop the app: the model loads lazily on the first image search and, if it cannot, the search runs at the basic level (logged once).
- **OCR for search photos.** The photo is levelled first (tilt found by a projection profile, ±16°), contrast-stretched and upscaled up to 2x, and read with Tesseract `--psm 11` (sparse text); the photo as sent is read too when that finds fewer than 3 words. The label OCR of UC02 (moderator hints) is unchanged.
- **Webcam.** The web page asks the camera for 1280x720 (`ideal`, so a smaller camera still opens); at 640x480 a printed EAN-13 has ~1.5 px per bar and cannot be decoded.
- **Measured (synthetic, same-source)** on `tests/fixtures/image_search_eval` (88 webcam-like shots of 30 demo products + 5 not on the marketplace; every shot is a degraded copy of an image that is itself indexed, so this over-states accuracy): before 26.1% top-1, after the OCR fixes 64.8%, with visual similarity 94.3% (top-3 the same); false matches 1 of 5.
- **Measured (leakage-free hold-out, 2026-12-23)** with `scripts/eval_image_search.py --holdout`: for each of the 40 buyable demo products (all have 2-3 approved photos: FRONT label, INGREDIENTS label, product photo) each photo in turn has its vector removed and is the query, as it is and as a webcam-like shot (234 queries); false matches = the FRONT label of a product removed from the catalogue (80 queries).

  | engine | top-1 | top-3 | false matches | median latency |
  |---|---|---|---|---|
  | `clip` | 17.1% (40/234) | 17.1% | 85.0% (68/80) | 1241 ms |
  | `basic` (**default since 2026-12-23**) | 36.3% (85/234) | 43.6% (102/234) | 35.0% (28/80) | 1489 ms |
  | `clip` + union re-rank, look-only if no name read (experiment, reverted) | 29.1% (68/234) | 37.6% (88/234) | 87.5% (70/80) | 1662 ms |
  | `clip` + union re-rank, look-only if no text at all (experiment, reverted) | 29.1% (68/234) | 37.6% (88/234) | 35.0% (28/80) | 2103 ms |

  The experiment re-ranked the union of the OCR text-search matches and the visual top 5, put products named in the photo first, and allowed a look-only match only when OCR found nothing and similarity ≥ VISUAL_ACCEPT. Synthetic set: 94.3% (no name read) and 68.2% (no text at all) top-1, 1/5 false matches each. The bar was hold-out top-1 above `basic` with false matches no higher, and neither version met it. Webcam FRONT shots reach 28/40 (`basic` 37/40) because among labels of the same design the look decides the order while a read name adds only TEXT_WEIGHT 0.10. The experiment was reverted. `IMAGE_SEARCH_ENGINE=basic` became the default and `clip` stays as an option.

  By photo: clean FRONT labels are found by their barcode in both engines (40/40). Webcam FRONT shots: `clip` 0/40, `basic` 37/40. INGREDIENTS and product photos: `clip` 0/154, `basic` 8/154. The cause is the demo labels: all 40 share one design, so a FRONT label is ~0.66 similar to every other product's FRONT label. With its own FRONT vector gone, the right product drops out of the visual top 5, which the OCR re-rank never sees, and a look-alike label is offered. The same design is why a removed product's label is "found" as another product. So with this catalogue the visual step only helps when the product's own FRONT photo is indexed: the realistic case (seller uploads the FRONT, buyer photographs the same FRONT) is between the two tables, and only the manual webcam test (`docs/image-search-manual-test.md`) measures it.
- **Thresholds ±0.05** (`--sweep`; VISUAL_ACCEPT 0.62, VISUAL_FLOOR 0.50, both set on the synthetic set):

  | ACCEPT | FLOOR | synthetic top-1 | synthetic false | hold-out top-1 | hold-out false |
  |---|---|---|---|---|---|
  | 0.62 | 0.50 | 94.3% | 1/5 | 17.1% | 85.0% |
  | 0.57 | 0.50 | 96.6% | 3/5 | 17.1% | 95.0% |
  | 0.67 | 0.50 | 90.9% | 1/5 | 18.4% | 72.5% |
  | 0.62 | 0.45 | 94.3% | 1/5 | 17.9% | 87.5% |
  | 0.62 | 0.55 | 93.2% | 1/5 | 17.1% | 82.5% |

  Top-3 equals top-1 in every row. FLOOR barely matters. ACCEPT trades accuracy against false matches, and no setting in this range fixes the hold-out result.
- **RAM (measured).** Backend process memory before vs after the first image search (Windows, `Get-Process`): `clip` +380 MB private (+357 MB working set), `basic` +11 MB. Weights are 351 MB float32; the encoder keeps only its own copies, so the file buffer is freed after loading (before that fix: +715 MB).
- **Offline.** Once `download-image-model` has run, start-up and search open no network connection (model from `var/models/`, Tesseract and barcode reader local, vectors in MySQL). The optional Vision API step runs only with `VISION_PROVIDER` + `VISION_API_KEY` set. Checked by `test_with_the_model_downloaded_the_search_never_opens_a_network_connection`.

## Decisions 2026-12-22 (v3.4 extensions: PICKUP, blog, image search, OCR autofill)

Accepted by the owner as extensions after the 39-table design (erd.md §10). PICKUP adds no status; its columns are `shop_order.fulfillment_type` and the derived `orders.fulfillment_type` (see "Per-shop choice").

- **Quote.** `POST /buyers/me/quotes` and `POST /buyers/me/orders` take `fulfillment_type` (DELIVERY default, so old payloads stay DELIVERY). A PICKUP quote has fee 0, partner_ref `PICKUP-<16 hex>` and each shop's `pickup_address`. An order only uses a quote of its own kind, so a DELIVERY order can never reuse a free PICKUP quote (QUOTE_REQUIRED). The buyer still picks a saved address; it gives the contact name and phone.
- **Pickup code.** The quote's partner_ref. It appears only in the buyer's order detail (`GET /buyers/me/orders/{id}` → `shop_orders[].pickup_code`), never in order lists or seller views. The pickup address shown is the seller's ship-from address (`pickup_address`).
- **Seller confirms collection.** `POST /sellers/me/shop-orders/{id}/pickup-confirm {code}`: PICKUP orders only (else 409 NOT_PICKUP_ORDER), status ACCEPTED only, ONLINE orders need a SUCCESS charge (PAYMENT_NOT_CONFIRMED). The code is compared case-insensitively and the `PICKUP-` prefix may be left out; a wrong code is 422 PICKUP_CODE_INVALID. Success: reservations are fulfilled, ACCEPTED → DELIVERED (SHIPPING is skipped), audit action PICKUP_CONFIRM with the seller as actor. COD cash counts as collected at that moment.
- **No shipment.** Booking a waybill or recording a milestone for a PICKUP order is 409 PICKUP_NO_SHIPMENT.
- **Per-shop choice (migration 002, 2026-12-22).** Each shop order is DELIVERY or PICKUP on its own (`shop_order.fulfillment_type`); every rule in this list reads the shop order, not the order. Quotes and orders take an optional `shops: {seller_id: DELIVERY | PICKUP}`; a shop left out uses `fulfillment_type`, so old payloads still mean one kind for all shops. A seller in `shops` that is not in the cart is 422 SHOP_NOT_IN_CART. At order time each shop uses only its LATEST unused quote for that address and cart, and that quote must be QUOTED, unexpired and of the chosen kind; otherwise 409 QUOTE_REQUIRED. So switching a shop's tab needs a new quote, and an older quote of the other kind never stands in. `orders.fulfillment_type` is a derived summary (DELIVERY / PICKUP / MIXED), written once with the shop orders and never updated: controlled redundancy kept for backward compatibility. Totals need no change: each shop's fee is its own quote's fee (0 for PICKUP), the ONLINE charge is their sum, and a refund covers one shop order's goods plus its own fee.
- **No-show.** Job `cancel_pickup_no_shows` (every 10 minutes): a PICKUP shop order still ACCEPTED 3 days after acceptance is CANCELLED by SYSTEM with reason "pickup not collected", reservations are released, and a paid ONLINE order gets a REFUND (reason NO_SHOW). COD has nothing to refund.
- **After DELIVERED** nothing changes: the buyer confirms receipt or the 3-day job completes it. The buyer may cancel at PLACED/ACCEPTED at once (no carrier to ask). A NOT_RECEIVED complaint is not allowed on PICKUP (409 COMPLAINT_NOT_ALLOWED); other reasons are.
- **Blog.** `GET /blog/posts` and `/blog/posts/{slug}` show PUBLISHED posts only. Staff CRUD under `/staff/blog/posts` needs BLOG_MANAGE (Moderator, Administrator); Support gets 403.
- **OCR autofill.** `POST /ocr/autofill` needs a signed-in seller (anonymous 401, staff 403 WRONG_ACCOUNT_KIND) and keeps the upload limits (size, image types).
- **Vision fallback for image search.** `VISION_PROVIDER` defaults to `none`. `VISION_API_KEY` is read only from `.env` as a secret, sent in the `x-goog-api-key` header (never in the URL), and never logged. Image search results may carry `matched_by = VISION`.


## Decisions 2026-12-24 (field checks and notes per field)

Asked for by the owner. No status, transition, blocking rule or column changes.

- **One function, both pages.** `field_checks.version_issues` returns `{field, label, severity, message, suggestion, suggested_value, waiting}` for the seller's and the moderator's page (`field_issues`). ERROR repeats only what submitting or saving already refuses; NEEDED repeats what already blocks APPROVE for papers (submitting stays allowed, Decision A); WARNING and INFO never block. VEGAN with an animal item PRESENT is a WARNING although it still blocks APPROVE (§8). Full list: `docs/qa/FIELD_CHECKS.md`.
- **Suggestions.** A suggested value reaches the form only when the seller clicks "Dùng gợi ý", and is saved only with the form. A photo that cannot be read gives INFO, never a mistake. `POST /sellers/me/versions/{id}/field-checks` checks unsaved values and writes nothing.
- **Notes per field.** With REQUEST_MORE or REJECT the moderator may add `field_notes` (at most 30, one per field, 300 characters each, next to a field, avoid item, photo side, kind of product paper, price or category). They are kept as JSON in AUDIT_LOG.new_value of that decision, with the price at that moment, and shown as plain text. `last_review` returns the latest such decision with its notes for that version and for the drafts opened after it, until the next decision.
- **"Đã sửa, chờ duyệt lại".** A note is marked when the field differs from the version the moderator looked at (photos: the files of that side; papers: the papers of that kind; price: the price at the decision). Changing it back removes the mark. The mark says that something changed, not that it is right. A note on the category is marked when the category differs from the one at the decision (updated 2026-12-24).

## Decisions 2026-12-24 (withdraw, category, batches, non-vegetarian words)

Approved by the owner. No column or status is added.

- **Withdraw.** `POST /sellers/me/versions/{id}/withdraw`, in one transaction under the product lock: the PENDING version becomes SUPERSEDED and a DRAFT copied from it is opened (#27). Audit action WITHDRAW. If the moderator decided first, or it was already withdrawn: 409 VERSION_NOT_WITHDRAWABLE; if a draft is already open: 409 DRAFT_EXISTS. Nothing changes in either case. A moderator who decides on a withdrawn version gets 409 VERSION_WITHDRAWN; the page says when it was withdrawn and links to the queue. A TEMP_SUSPENDED shop may withdraw but not submit; a SUSPENDED shop may do neither (#28).
- **Sale after a withdrawal.** The withdrawn version stays the latest submitted one, so an older APPROVED version stays off sale until the new draft is submitted and approved (FR-016, unchanged).
- **Category.** 409 CATEGORY_LOCKED_APPROVED once any version was approved (also when it is SUPERSEDED now), 409 CATEGORY_LOCKED_PENDING while one waits for a decision, so the moderator decides on the category they see. Audit action CATEGORY_CHANGE. "Dùng gợi ý" is offered only for a granted category while the change is open.
- **High price.** `GET /sellers/me/price-guide` gives the limit of the price warning. Above it the page asks once more before saving. The API itself refuses nothing.
- **Batches.** `sellable_quantity` is 0 for an expired or locked batch. A correction of code or expiry date with stock reserved, or with any order line that ever reached the batch, is 409 BATCH_IN_USE with the reason.
- **Non-vegetarian words.** Meat, poultry, fish, seafood, fish sauce, shrimp paste, oyster sauce, gelatin, lard and bone broth in the ingredients, the warnings or the label give a SERIOUS message to seller and moderator, whatever the declared diet, and a mark in the queue. It never blocks and never rejects. A "có thể chứa" clause gives an ordinary WARNING instead. Denials ("không chứa thịt"), vegetarian imitations ("chả cá chay", "ruốc nấm") and look-alikes ("nấm đùi gà") do not count.
- **Label flags (#22).** `label_conflict` and `conflict_flag` are computed when the page is read, with the same reading of the label as the seller's messages; the stored columns are no longer shown. "Chay (có trứng/sữa/mật ong)" names a diet, so it conflicts only with a VEGAN declaration.

## Decisions 2026-12-24 (text limits, shop reviews, tab badges)

Asked for by the owner. No status, transition or column changes.

- **Text limits.** `app/shared/limits.py` and `frontend/src/lib/limits.ts` hold the same numbers (a test compares them): complaint, shop explanation and staff resolution 10–1000 characters; reason of a buyer's cancellation or a shop's rejection 3–255; staff notes and reasons on applications, products, papers and complaints 3–500; refund reason 3–255; password 8–72; pickup code 4–40. Spaces around the text do not count and a line break counts as one character. Reasons typed only in Swagger (permissions, criteria, measures, selling rights) keep their minimum of 1.
- **Reviews for the shop.** `GET /sellers/me/reviews`: visible reviews of the shop's own products, newest first, buyer name masked as on the public page. The average and the count per star follow the product filter, not the star filter. Read only.
- **Tab badges.** `GET /sellers/me/badges` and `GET /staff/badges` count what needs that person's action now. Orders: PLACED (an ONLINE order only once it is paid, because the shop cannot accept it before) and ACCEPTED deliveries not yet handed to the carrier; an accepted PICKUP order waits for the buyer and does not count. Products: the newest version is NEED_MORE or REJECTED. Overview: the newest application is NEED_MORE, plus each kind of shop paper whose longest-lasting copy (checked or waiting to be checked) has expired or expires within 30 days. Staff numbers follow the permission of the tab.
- **Renewing a paper.** An APPROVED shop with such a paper sees "Nộp hồ sơ bổ sung" on its overview; the API always allowed that round, and the approved round stays in force until the new one is decided.

## Decisions 2026-12-24 (the Moderator decides complaints, financial report, simulated history)

**Owner's decision 2026-12-24: the Moderator now decides complaints.** The code goes first; the report's use cases and diagrams follow later (the list is open-issues #97). No schema change, no new status or transition.

- **Permissions.** The Moderator role gets `COMPLAINT_HANDLE` and `REFUND_APPROVE` with `max_amount` 500 000 (`db/seed/01_roles_permissions.sql`; for a database that already exists `db/seed/04_moderator_complaints.sql`, or `python -m app.cli grant-moderator-complaints`, repeatable and audited). Support keeps its rights. The code asks for the permission, never for the role. This replaces "Support" with "a member of staff who holds the permission" in the rules above on complaints and refunds; measures (`MEASURE_PROPOSE`, `MEASURE_DECIDE`) and payment reconciliation stay as they were.
- **The shop's answer.** Once per complaint, while it is OPEN or AWAITING_SELLER (before, only when asked): "Đồng ý với khiếu nại" or "Không đồng ý", an explanation, optional files. AWAITING_SELLER goes back to OPEN, OPEN stays OPEN. The choice is `agrees` in the AUDIT_LOG row of the EXPLAIN action, the explanation is COMPLAINT.seller_explanation as before. Agreeing never refunds and never decides. A second answer is refused with `COMPLAINT_ALREADY_ANSWERED`, and so is asking the shop again after it answered. The COMPLAINT row is locked first, so an answer and a decision that arrive together are taken one after the other: an answer that comes after the decision is refused.
- **Who reads a case.** `COMPLAINT_HANDLE` reads every case. `REFUND_APPROVE` alone (the Administrator) reads only the cases that have a refund, with their files, and decides the refund there; the complaint itself is still decided by its assignee. The buyer and the shop see the status, the result and the refunds of their case. The shop's explanation and its choice stay hidden from the buyer (open-issues #95).
- **Refund from a case.** The assignee proposes an amount up to what was collected for that shop order minus what is refunded or being refunded. Within the limit a holder of `REFUND_APPROVE` approves it; above it, approving makes it ESCALATED and only a holder without that limit approves or rejects.
- **Tab badges, changed.** The shop's "Khiếu nại" counts the cases it can still answer (OPEN or AWAITING_SELLER, no answer yet). The staff tab "Khiếu nại" counts what that person can do now: cases nobody has claimed, own cases that wait for neither the buyer nor the shop, and refunds within the person's authority to decide.
- **Financial report of the shop** (`GET /sellers/me/finance`, Vietnam calendar days, up to 366 days, compared with the period of the same length just before):
  - gross sales = goods value of DELIVERED and COMPLETED shop orders on the day they were delivered (the DELIVERED milestone, or the pickup confirmation), without the delivery fee;
  - refunds = refunds of those orders, on the day the money was returned (REFUND COMPLETED); net revenue = gross sales − refunds, so a day can be negative;
  - a refund for an order cancelled before delivery was never revenue: it is shown apart and not subtracted;
  - cancellation rate = CANCELLED and REJECTED ÷ all shop orders placed in the period, whoever cancelled;
  - goods in progress = orders not delivered yet at this moment (an ONLINE order once paid), never part of a period.
  - The page says "Chưa trừ giá vốn và chi phí" and shows no profit: the system has no cost data.
- **Simulated sales history** (`scripts/simulate_sales.py`). About 30 days of orders made by calling the API inside the command while the clock answers with the simulated time, in strict time order; nothing is inserted by SQL. It refuses a database that already holds newer activity than the start of the history, because orders would then be older than the approval of the shops and products and the audit log would go back in time. The consistent way is `--new-database`: a separate database whose demo shops opened 31 days ago. In demo mode the report says "Dữ liệu mô phỏng".
