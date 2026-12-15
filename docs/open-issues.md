# Open issues (ask Phuc before coding these)

> Checked 2026-12-14 against the Doc, the Canva deck and schema.sql. The ERD itself has no known contradiction: the ERD text (§6), the ERD images and schema.sql all give 39 tables, 289 columns and 63 foreign keys. What is below is what the documents DO NOT decide. Claude Code must not invent an answer: write the question here and ask.

## A. Behaviour the documents do not specify
Decided on 2026-12-14 and moved to business-rules.md: when an order is COMPLETED, which statuses can be cancelled, ONLINE + COD payment, the 30-minute unpaid timeout, ACCEPTED → SHIPPING at PICKED_UP.
Also decided on 2026-12-14, see business-rules.md "Decisions 2026-12-14": #6, #7, #12, #13, the erd.md conflict on submitting a version without mandatory documents (§8 wins), and the pending-seller / active-seller questions (B1, B2). #9 and #10 (seed in db/seed/) were approved with two changes, #10a and #10b.

1. (Decided 2026-12-15, see business-rules.md "Decisions 2026-12-15 (before M5)".) **COD and failed delivery.** If a COD shop order's delivery FAILS (buyer refuses or is absent), does it go CANCELLED (cancelled_by SYSTEM) with stock returned, or is a second delivery attempted? Is there a COD limit (maximum order value, or buyers who refused before)?
2. **COD money from the partner.** The model treats COD money as collected when the shop order is DELIVERED. The partner's remittance to the marketplace and the payout to sellers are out of scope (no table). Confirm this is acceptable for the demo.
3. (Decided 2026-12-15, see business-rules.md "Decisions 2026-12-15 (before M5)".) **Partner refuses a waybill cancellation.** Rule: the shop order goes back to ACCEPTED. Confirm the buyer is then told and can only complain after delivery.
4. (Decided 2026-12-15, see business-rules.md "Decisions 2026-12-15 (before M5)".) **Who confirms the PICKED_UP milestone** in the demo: the simulated partner, or the seller entering it by hand (source SELLER).
5. **COMPLAINT transitions (UC09).** The six statuses exist but no transition table.
6. **NEED_MORE on a product version.** Does the seller edit the same version and resubmit, or create version_no + 1? (For seller applications the Doc says every resubmit is a new round.)
7. **Rejected seller** (selling_status REJECTED): may they submit a new round?
8. **Quote lifetime.** How long a DELIVERY_QUOTE stays valid (expires_at value).
9. **Permission catalogue.** Only REFUND_APPROVE is named. The full list of permission codes per role (Moderator, Support, Administrator) and the default max_amount are not defined.
10. **Seed data.** The list of CATEGORY rows, DOCUMENT_TYPE rows (+ seller_requirement, has_expiry), REQUIRED_DOCUMENT pairs and AVOID_ITEM rows (Egg, Milk, Honey, Garlic …, is_animal_product, mandatory) is not written as a table anywhere. Needed before UC01/UC02/UC03 can run.
11. **External partners.** Payment gateway and delivery partner are simulated in the demo (SHIPMENT_EVENT.source SIMULATED, is_simulated flag, UC06 "label the simulated source"). Which real API, if any, is out of scope; build adapters with a fake implementation first.
12. (Decided 2026-12-15, see business-rules.md "Decisions 2026-12-15 (before M5)".) **Notifications** are DFD output flows with no table (ERD §9). Decide how the backend sends them (email, in-app polling, log only for the demo).
13. **Image search.** Basic level = text + OCR/barcode; advanced = image-vector similarity (VERSION_IMAGE.image_vector). Which level the demo must reach is not fixed (Tab 9).

## B. Not cross-checked line by line
14. The 187 flows of the DFD flow dictionary (dfd.md §8) were not each matched to a table column. Spot checks found no gap; treat a DFD flow that needs data with no column as a question.
15. FR-001..FR-040 and NFR-001..NFR-018 full wording exists only as images on Canva slides 16–26. This package has their names and traceability (use-cases.md, last section) and the YC requirements (requirements.md). Export those slides as PNG/PDF yourself if Claude Code needs the exact wording.

## C. Images not yet updated for COD
16. The ERD3 diagram and relational-schema images inside the Google Doc ERD tab and on Canva (ERD3 slide, schema slide) still show ORDER without payment_method. The new images are in this folder (img/erd3.png, img/schema.png). The text of the Doc is already updated.

## D. Naming differences (no effect on the database)
17. Actor names differ between the context diagram (slide 29) and the DFD slides: E5 "Platform manager" vs "Manager / Admin", E6 "Payment service" vs "Payment Provider", E7 "Shipping provider" vs "Delivery Provider". Use the ERD/UC names in code: administrator, payment gateway, delivery partner.
18. The DFD tab is in Vietnamese and calls data stores D1–D8; the ERD maps them to tables (erd.md §4).

## E. Test gaps
19. Resolved in M4 (test_cart.py tests both cases). ADDRESS_IN_USE (DELETE /buyers/me/addresses/{address_id}, 409) was declared in OpenAPI without a test: it happens only when the address is already used by a shipping quote, which arrives with UC12 / UC05. Add the test in M4.
20. M1 gaps found while writing the frontend handoff document (removed 2026-12-15). Resolved on 2026-12-14: GET /categories and GET /document-types (public, required_for from rules.mandatory_seller_doc_types), GET /documents/{document_id}/file (owner seller or staff with DOCUMENT_CHECK; staff downloads audited as DOWNLOAD_FILE), and missing_document_types in GET /sellers/me (rules.missing_at_submission). Still open: a seller cannot edit shop name, phone or pickup address after sign-up.

## F. M2 (UC02 + UC04): questions found while planning, 2026-12-15
All decided on 2026-12-15 (#22 extended, #28 changed for SUSPENDED sellers), see business-rules.md "Decisions 2026-12-15". Kept below for the record.
21. **OCR engine.** UC02 step 3 says the marketplace reads the label by OCR, and `p41` in docs/demo-data needs OCR to set `conflict_flag` ("bột sữa" on a label declared Sữa = ABSENT). The docs do not fix the engine. Options: (a) an `OcrAdapter` interface with a real engine (Tesseract `vie` or PaddleOCR) that is optional; when the engine is not installed, every field is UNREADABLE; tests use a fake adapter; (b) a clearly labelled SIMULATED adapter only; (c) no OCR in M2 (`ocr_text` NULL, no OCR_FIELD rows, conflict never set). Barcode reading needs a library too (pyzbar plus the zbar DLL).
22. **Label-conflict rule.** How the system decides `VERSION_AVOID_STATUS.label_conflict` from the OCR text. Proposal: a fixed keyword list per animal avoid item (for example Sữa: "bột sữa", "sữa bột", "whey", "casein", "lactose", "bơ sữa"), applied only when the seller declared ABSENT. Plant milks ("sữa đậu nành", "sữa dừa", `p28`/`p29`) do not match. `conflict_flag` = any row with label_conflict. It only warns the moderator and never blocks or decides (§8, Tab 9).
23. **Price and batches before approval.** May the seller add batches (UC04) to a product whose version is not yet APPROVED? Proposal: yes. The product cannot be bought until §8 holds, and the demo loader adds batches right after submission.
24. **Batch already expired at creation.** `p40` needs a batch with expiry 20 days ago, created through the API. Proposal: allow it; it is simply never sellable (§8).
25. **Which batch fields the seller may change.** Proposal: `quantity_on_hand` and `expiry_date` may change; `batch_code` cannot; no delete (later STOCK_RESERVATION rows point to batches); `quantity_on_hand` may not drop below the RESERVED quantity (UC04 step 2); `is_locked` only through MEASURE (UC16).
26. **Product category after creation.** CATEGORY is on PRODUCT, not on the version. Proposal: fixed at creation; changing the category means a new product.
27. **Drafts.** Proposal: at most one DRAFT version per product. A new DRAFT (version_no + 1, copied from the latest version) may be opened whatever the state of the latest version; deleting a version is not allowed.
28. **Suspended or rejected seller and products.** B1 covers PENDING only. Proposal: sellers in any status may edit drafts, price and batches; submitting (DRAFT → PENDING) needs ACTIVE and a GRANTED category (B1).
29. **Re-check at decision time (UC02 step 4, AD01).** Proposal: APPROVE is refused unless the seller is ACTIVE and the category is still GRANTED; REQUEST_MORE and REJECT are always allowed on the current PENDING version.
30. **Who may see label photos.** Proposal for M2: the owner seller and staff with PRODUCT_REVIEW, through `GET /product-images/{image_id}/file` (same safe file serving as documents). Photos of approved versions become public in M3 (UC03 detail page).

## G. M3 (UC03 + demo-data loader): questions found while planning, 2026-12-15
All decided on 2026-12-15, see business-rules.md "Decisions 2026-12-15 (M3)".
31. **Search fields and ranking.** UC03 says "finds and ranks candidates" but not how. Proposal: a keyword matches product_name, brand or manufacturer of the approved version (utf8mb4_0900_ai_ci, so case and accents are ignored: "sua dau nanh" finds "Sữa đậu nành"); ingredients_text is not searched, so "sữa" does not return products that only list milk. Ranking: exact barcode, then name starts with the keyword, then name contains it, then brand/manufacturer; ties by newest approval. The buyer can sort by price instead (UC03 step 4).
32. **Pagination.** No list has pagination yet. Proposal: `page` (from 1) and `page_size` (default 20, max 100), with `total` in the response.
33. **Expiry date on the detail page.** UC03 says the detail page shows "the expiry date", but a product can have several batches. Proposal: show the earliest expiry among sellable batches (the batch sold first), plus total available quantity.
34. **"Content the marketplace has verified" on the detail page.** Proposal: the names of the VALID linked product documents (type, issuer, expiry), the checked-at date, and the avoid-item table with MAY_CONTAIN warnings; no files, numbers or seller legal data.
35. **Demo loader accounts.** Staff cannot be created through the API (only `python -m app.cli create-staff`). Proposal: the loader requires one existing moderator, given by DEMO_MOD_EMAIL / DEMO_MOD_PASSWORD, and uses DEMO_SELLER_PASSWORD for all demo sellers (environment variables, never in files). Seller documents are placeholder PDFs marked "DỮ LIỆU MÔ PHỎNG". The `p41` conflict only shows when Tesseract is installed.

## H. M4 (UC12 cart and quotes + UC05 place order): questions found while planning, 2026-12-15
36. **Quote lifetime (#8, still open).** Proposal: a QUOTED quote expires 30 minutes after it is answered (expires_at = requested_at + 30 min); an expired one is marked EXPIRED when read, and the buyer requests a new quote.
37. **Delivery partner (#11).** Proposal: an adapter like OCR, with a simulated partner that answers at once using a flat fee: 20 000 VND same province as the pickup address, 35 000 VND otherwise (province = last comma part of the address). A test fake can return FAILED or AWAITING. No real partner API.
38. **Cart signature.** Proposal: SHA-256 of the sorted "product_id:quantity:current_price" of that shop's cart lines, so a change in quantity, items or price needs a new quote.
39. **Which batches are reserved.** Proposal: earliest expiry first (FEFO), unlocked and unexpired, splitting one line across batches when needed (STOCK_RESERVATION allows several rows per line).
40. **Price confirmation (YC-05).** Proposal: if current_price differs from cart_item.price_at_add, checkout returns 409 PRICE_CHANGED with the new prices; the buyer calls "confirm prices", which sets price_at_add = current_price, then gets a new quote.
41. **Unpurchasable items in the cart.** Proposal: adding needs a purchasable product and quantity ≤ sellable quantity; the cart view flags lines that became unpurchasable or short; checkout refuses the whole cart (409 with the line list), nothing is created.
42. **ONLINE in M4.** Proposal: M4 records payment_method ONLINE and leaves the shop orders PLACED; the CHARGE, the 30-minute cancel job and seller ACCEPT come in M5.
All decided on 2026-12-15 (#37 changed), see business-rules.md "Decisions 2026-12-15 (M4)".
43. **For M5.** The auto-cancel job (ONLINE, CHARGE not SUCCESS 30 minutes after placed_at) must also sweep ONLINE orders placed before the job existed (orders created in M4).

## I. M5a (UC06 pay online + 30-minute cancel job): questions found while planning, 2026-12-15
44. **Retry after a failed payment.** ERD says one CHARGE per ORDER. Proposal: a new CHARGE may be created only when every earlier CHARGE of the order is FAILED or SEND_FAILED, and only within the 30 minutes; at most one CHARGE is PENDING or SUCCESS at a time.
45. **Simulated gateway flow.** Proposal: POST /buyers/me/orders/{order_id}/payments creates the CHARGE (request_ref saved first, amount = grand total of the order) and returns a simulated payment page reference; the demo endpoint POST /demo/payments/{txn_id}/result {SUCCESS|FAILED} plays the buyer finishing payment and makes the gateway send its callback. The callback endpoint POST /payments/gateway/callback is public but signed (HMAC-SHA256 with GATEWAY_SECRET from .env).
46. **Amount or reference mismatch** in a callback: the transaction becomes NEEDS_CHECK, the order is not changed; staff reconcile later (no screen in M5a).
47. **Late payment refund amount.** Proposal: one REFUND per shop order of the cancelled order, amount = its lines (quantity × unit_price) + its quote fee, reason "Thanh toán đến sau khi đơn đã hủy".
48. **Scheduler.** Proposal: APScheduler (new dependency) BackgroundScheduler started with the app, the cancel job every minute; SCHEDULER_ENABLED=false in tests, which call the job function directly; also `python -m app.cli run-jobs` to run it once.
All decided on 2026-12-15, see business-rules.md "Decisions 2026-12-15 (M5a)".
49. **For M6 (Support).** An order whose CHARGE is NEEDS_CHECK is still auto-cancelled at 30 minutes (the job logs a warning). Reconciling NEEDS_CHECK transactions belongs to M6 Support.

## J. M5b (UC07, UC13, UC08 + 3-day completion job): questions found while planning, 2026-12-15
50. **When the waybill is requested.** Proposal: after ACCEPTED the seller calls "request waybill" once the goods are packed (UC07 step 2). The simulated partner answers at once with a waybill_code (SHIPMENT CREATED, promised_at = created_at + 3 days). request_ref saved before sending; a SEND_FAILED shipment can be requested again.
51. **Partner answer to a waybill cancellation.** Proposal: the simulated partner does not answer at once, so the shop order shows CANCEL_PENDING; the demo endpoint POST /demo/shipments/{id}/cancellation {CONFIRM|REFUSE} plays the partner (DEMO_MODE only). A test fake can answer at once.
52. **Milestone order.** Proposal: PICKED_UP only from CREATED (shop order ACCEPTED → SHIPPING); IN_TRANSIT after PICKED_UP; DELIVERED or FAILED after PICKED_UP/IN_TRANSIT; anything else 409. event_time is the source's time (with offset, not in the future), recorded_at is now. The seller may record only PICKED_UP (source SELLER); the demo endpoint records any milestone (source SIMULATED).
53. **Seller side.** Proposal: the seller can REJECT only a PLACED shop order (reason required) and ACCEPT a PLACED one (ONLINE only after CHARGE SUCCESS). No seller cancellation after ACCEPTED in M5b (cancelled_by SELLER stays unused until asked). REJECTED releases reservations; an ONLINE paid order opens a REFUND UNDER_REVIEW.
54. **Completion.** Proposal: the buyer confirms receipt of a DELIVERED shop order; the job completes it 3 days after the DELIVERED event's event_time. DELIVERED sets the reservations FULFILLED.
55. **Tracking (UC08).** Proposal: GET /buyers/me/orders/{id} adds per shop order the shipment (waybill, status, promised_at) and its milestone history with source labels; the latest milestone is the last event by event_time.
All decided on 2026-12-15, see business-rules.md "Decisions 2026-12-15 (M5b)".
56. **Known limitation (#53).** A shop cannot cancel a shop order after ACCEPTED (cancelled_by SELLER stays unused). If needed later: decide the reasons, who pays the delivery fee, and the effect on the seller-caused cancellation KPI (UC10).
