# QA report: the website used as real people use it

2026-12-23, branch `feature/demo-dataset-ocr-qa`. Chrome driven by a script (clicks, typing, file choosers) at 1440 px and 390 px against
an isolated copy: `scripts/qa_stack.py`, database `is_backend_test`, ports 8010 and 5180, throwaway accounts. Simulated data only.

Written before any fix; the **Status** column and Q22–Q23 were added afterwards (24 December).

Severity: **High** = blocks a user or leaves wrong data; **Medium** = the user is misled or stuck until they guess; **Low** = cosmetic or rare.

| Id | Role | Steps | Expected | Actual | Severity | Screenshot | Status |
|---|---|---|---|---|---|---|---|
| Q01 | Buyer | Pay online, double-click "Thanh toán thành công" on the demo gateway | Order "Đã thanh toán" | The second click is taken as a second, different answer: the paid order turns to "Đang đối soát" | High | [order](screens/before-order-paid.png) | Fixed: the simulated gateway repeats its first answer. Test `test_pressing_the_demo_button_twice_repeats_the_first_answer` |
| Q02 | Seller | Moderator asks for more papers; seller signs in to send them | A way to send a new round, as the sign-up page promises ("Có thể nộp sau, từ trang tổng quan") | No form anywhere: `POST /sellers/me/applications` is never called by the site | High | [dashboard](screens/before-seller-dashboard-missing.png) | Fixed: "Nộp hồ sơ bổ sung" on the overview, same fields as sign-up. [after](screens/after-seller-resubmit.png) |
| Q03 | Moderator | Open an application whose paper is unchecked, invalid, expired or absent | Told which case it is; "Duyệt" unavailable with the reason and the next step | Always "Còn thiếu ..."; "Duyệt" is chosen by default and fails only after sending | High | [missing](screens/before-mod-missing.png) | Fixed: four cases, next step, "Duyệt" closed with the reason. [after](screens/after-mod-missing.png) Tests `test_the_detail_says_why_each_mandatory_paper_blocks_approval`, `reviewView.test.ts` |
| Q04 | Moderator | Click "Không hợp lệ" by mistake | Asked to confirm and to give a reason | Recorded at once, cannot be undone, no reason kept | High | [invalid](screens/before-mod-invalid-by-mistake.png) | Fixed: confirmation and required reason, kept in the audit log and shown to the seller. No undo was added. [after](screens/after-mod-invalid-dialog.png) Test `test_invalid_needs_a_reason_which_is_audited_and_shown` |
| Q05 | Buyer | Checkout while the delivery quote fails | The error and a way to retry | "Đang chờ báo giá…" for ever, order button greyed out without a word | High | [checkout](screens/before-checkout-quote-failed.png) | Fixed: the error and "Thử lại". [after](screens/after-checkout-quote-failed.png) |
| Q06 | Moderator | Click "Hợp lệ" without a checking source | Told that the source is required | "Dữ liệu chưa hợp lệ, vui lòng sửa các trường được nêu." with no field named | Medium | [invalid](screens/before-mod-invalid-by-mistake.png) | Fixed: the field says the source is needed. [after](screens/after-mod-unchecked.png) |
| Q07 | Moderator | Read the list and the detail of an application | Vietnamese words | `HOUSEHOLD`, `ENTERPRISE`, "(verify_source)" | Medium | [missing](screens/before-mod-missing.png) | Fixed |
| Q08 | Moderator | Choose which categories to grant | A clear choice for each | An empty box "Từ chối nhóm này": easy to tick meaning "yes" | Medium | [missing](screens/before-mod-missing.png) | Fixed: Cấp / Từ chối for each category, nothing chosen in advance, "Cấp tất cả". [after](screens/after-mod-scopes.png) Test `reviewView.test.ts` |
| Q09 | Buyer | Open the payment page of an order that was cancelled, or whose 30 minutes are over | Told that nothing can be paid | "ĐẶT HÀNG THÀNH CÔNG", a QR code and a running countdown | Medium | [pay](screens/before-pay-cancelled-order.png) | Fixed: cancelled, expired, paid and under reconciliation each say so. [after](screens/after-pay-cancelled-order.png) Test `payView.test.ts` |
| Q10 | Seller | "Thêm sản phẩm", fill the form, forget the category or price, press the button | Told what is missing | Nothing happens | Medium | [form](screens/before-new-product-silent.png) | Fixed: both are part of the form, the browser points at the empty one |
| Q11 | Seller | Type a pack size of 51 to 100 characters | Stopped at the limit, or the field named | The box accepts 100, the server 50; the error does not name the field | Medium | [form](screens/before-new-product-long-pack.png) | Fixed: limit 50, the field is named. [after](screens/after-product-errors.png) Test `client.test.ts` |
| Q12 | Moderator | Product review with papers unchecked, invalid, expired or absent | As Q03 | As Q03; the reason shown speaks of the seller ("Nhà bán chưa có đủ giấy tờ") | Medium | | Fixed as Q03. [after](screens/after-mod-product-missing.png) Test `test_the_detail_says_why_each_product_paper_blocks_approval` |
| Q13 | Buyer | Review a line, look at the order again | "Đã đánh giá" | The button "Đánh giá" and its form are offered again; sending ends in an error | Medium | [order](screens/before-review-second.png) | Fixed: "Đã đánh giá". Test `test_the_order_says_which_lines_are_reviewed` |
| Q14 | Support, Administrator | Sign in | Only pages the role can use | Both moderator tabs are offered and only show an error | Low | [support](screens/before-support-lands.png) | Fixed: tabs follow the permissions; other roles are told they have no screen yet. [after](screens/after-support.png) |
| Q15 | Seller | Open a complaint | The buyer's file is the buyer's | The buyer's evidence is labelled "Bạn" (you), the seller's own "Cửa hàng" | Low | [complaint](screens/before-seller-complaint.png) | Fixed: "Người mua" / "Bạn" |
| Q16 | Guest | Search "đậu   hũ" with extra spaces between the words | Same results as "đậu hũ" | 0 results | Low | | Fixed. Test `test_extra_spaces_between_words_do_not_matter` |
| Q17 | Guest | Open a link to the search page with 300 characters (the box itself stops at 100) | Cut, or a clear message | A load error | Low | | Fixed: cut to 100 characters |
| Q18 | Seller | Act twice quickly near the bottom of the page | Every button can be pressed | For some seconds a toast lies over the button and takes the click | Low | [invalid](screens/before-mod-invalid-by-mistake.png) | Fixed: toasts let clicks through |
| Q19 | Guest, 390 px | Open the blog and the seller sign-up | No sideways scrolling | The page is 4 px too wide | Low | [sign-up](screens/before-m390-register.png) | Fixed: 0 px on five pages checked again |
| Q20 | Seller | The session expires on "Đơn hàng", sign in again | Back on "Đơn hàng", told why | Lands on the overview, no word about the expired session | Low | | Fixed for sellers and staff; the sign-in page says the session expired. [after](screens/after-session-expired.png) |
| Q21 | Seller | Upload a paper above 10 MB | The limit is stated | "Tệp rỗng hoặc quá lớn." | Low | | Fixed: "Tệp rỗng hoặc lớn hơn 10 MB." |
| Q22 | Seller | Send a form with a wrong barcode or a text that is too long | The error in Vietnamese | English text of the validator: "String should have at most 50 characters" | Medium | | Fixed: the usual checks are translated. Test `client.test.ts` |
| Q23 | Seller | Moderator marks a product "Cần bổ sung"; the seller opens it and adds the paper | The paper is added and the product sent again | The page offers to edit, attach and submit, and the server refuses each one ("Chỉ sửa hoặc nộp được phiên bản đang là bản nháp"): no way forward | High | [product](screens/before-version-need-more.png) | Fixed: "Tạo phiên bản để bổ sung" with an explanation; refused and expired papers are no longer offered. [after](screens/after-version-need-more.png) Test `versionView.test.ts` |

Q22 and Q23 were found while retesting. **All 23 are fixed and were tried again in the browser; none is left open.** Fixes that live only in page markup (Q05–Q07,
Q10, Q14, Q15, Q18, Q19, Q20) have no automated test, because the project has no component test tool; they were checked in the browser only.

## Tried and found working

- **Guest and buyer:** sign-up with accents, wrong password, search with and without accents and in capitals, `%` and `<b>` as text, diet filter,
  product page, blog with "Mua nguyên liệu", cart with three shops, first address at checkout, delivery, pickup and mixed orders, COD, online
  payment failing and then succeeding, the 30-minute limit passing (the job cancels the order), image search with a photo, a car and a label, two clicks on "Đặt hàng" (one order), cancelling, tracking, receipt, review with `<script>` shown as text, complaint with a file.
- **Seller:** sign-up of both kinds, refused file type and size with the typed values kept, duplicate email, scan of a new label, draft with
  photos attached, submission, price, hide and show, batches, accepting orders, waybill and milestones, wrong and right pickup code (capitals do not matter), another shop's product refused, answering a complaint after support asked (through the API, support has no screen).
- **Moderator:** opening files, the vegan-with-milk warning, the 19 cases of `docs/demo-data/documents/TEST_CASES.md` (all end as written there).
- **Everyone:** unknown addresses and numbers, refresh and Back on the search, order and payment pages, a buyer opening seller or staff pages (sent
  to the right sign-in), an expired buyer session. No JavaScript error and no broken picture on 32 pages at both widths.

## Missing screens

On 2026-12-23 staff still needed Swagger for measures, refunds of cancelled orders, payment reconciliation, suspending and restoring sellers, staff
roles, criteria, reports and work queues. All of these have pages under `/admin` since 2026-12-25 (last section). Still without a page: writing blog
posts, notifications for buyers and sellers (FR-030), creating or deactivating staff accounts (`app.cli create-staff`).

## Left as they are, worth knowing

- **Wrong kind of paper (TC09) and a declaration that differs from the label (TC18)** are not detected: the moderator has to read the file.
- **`UNKNOWN` avoid items** can be submitted and approved. The filters stay safe: a product with an unknown item never passes a filter on that item, nor Vegan mode for eggs, milk and honey. That is the current rule.
- **Label scan mistakes are sometimes confident**, for example "Ơặng Ty" for "Công ty" in capitals; the form asks the seller to check each suggestion.
- **The buyer does not see the shop's answer to a complaint**: deliberate, the explanation is for Support (owner's decision, `docs/open-issues.md` #95).
- A test case of mine was wrong, not the site: five cases shared one tax code, and a tax code belongs to one approved shop. They now have their own papers.

## Retest 2026-12-24: stock at delivery, decision per category, taking over a case

Real browser at 1440 and 390 px on a simulated 30-day history (own test database); pictures `screens/rc-*.png`. No page error, no sideways scrolling.

- **Moderator, application:** nothing chosen in advance; "Cấp tất cả"; "Chưa cấp" opens its reason; an unchecked paper and a tax code of another shop close "Duyệt" before the click, with the reason; the sentence above the button is the one the shop reads. HTML in a reason is shown as text.
- **Shop:** status per category, reason in red, "Xin lại" keeps the categories it sells in; a second round that is refused again takes nothing away. The identity number is typed again in each round (as before).
- **Stock:** available stays the same when an order is delivered; a page opened before the delivery cannot overwrite the new number.
- **Complaint:** the buyer does not see the file of the shop's answer; a case of an inactive colleague shows "Nhận thay vụ này".
- **Simulated history:** 45 batches, 14 270 entered, 360 delivered, 13 910 on hand: every batch equals entered minus delivered. `correct-batch-stock` finds nothing to correct there.

## The staff area `/admin`, 2026-12-25 (branch `feature/admin-screens`)

Contract: `docs/qa/ADMIN_PLAN.md`. Checked on an isolated stack (`scripts/qa_stack.py`, own MySQL, simulated data) with `scripts/browser_checks/admin_*.mjs`
at 1440 and 390 px, the new pages also at 1024 px. Pictures: `screens/admin-<page>-<width>.png`.

**What was tried:** every task of UC10, UC15, UC16, UC17 and UC18 as Moderator, Support and Administrator; direct addresses without the right; double
clicks; two people on the same item; a server that stops answering while text is typed; keyboard only; loading, empty and error states; and a walk by
somebody who goes only by what the screen says.

**Faults found on the way and fixed (the main ones)**

| Id | Where | What was wrong | Severity |
|---|---|---|---|
| A01 | Checkout (older code) | An order was still placed when the shop was suspended or the product hidden during the checkout | High |
| A02 | Audit log (older endpoint) | Private values (phone, address, tax code) could be read | Medium |
| A03 | Photo of a measured product | Could show a photo that was not approved | Medium |
| A04 | Overview, audit log | A date typed on the keyboard emptied the box | Medium |
| A05 | Sellers | A suspended shop had a green label | Medium |
| A06 | New measure | The confirmation did not say how many orders are affected; the batch the buyer received was not chosen | Medium |
| A07 | Payments | The page announced a cancellation that could not happen when all shop orders were closed | Medium |
| A08 | Criteria | Two people saving the same name, or the same paper for a category, at once gave a server error | Low |
| A09 | Permissions | Rights in no visible order; "Thử lại" needed three presses | Medium |
| A10 | Complaints, refunds, log | No product name in the lists; codes instead of words in the log; "đang xử lý lại" on a refund that waits for staff | Medium |
| A11 | All staff pages | The keyboard focus was lost after an action; buttons of long dialogs were cut off on a phone | Medium |

**Left open:** `docs/open-issues.md` 101 and 102. Issues 100, 103 and 104 and the header were settled in the last round (below).
**Not tried:** a screen reader; a real refund or payment partner (both are simulated).

## Last round on the staff area, 2026-12-25 (open issues 100, 103, 104, header)

Rules: `docs/business-rules.md`, "Decisions 2026-12-25". All numbers below belong to the code that was committed.

| What | Result |
|---|---|
| Whole backend suite | 1,834 passed, 0 failed, 0 skipped (77 files, four parallel parts, each with its own database) |
| Frontend | type check, lint and build clean; 136 tests passed |
| Races between the cancel job, reconciling and the gateway's answer | 10 tests, 20 rounds, all passed. With the job's second look at the payment removed (in memory only), 4 of the 10 fail, so they do catch that fault |
| Browser, 1440 and 390 px (overview also 1024, header at 12 widths from 320) | 1,072 checks passed, 0 failed |
| Header of guest, buyer and seller against the version before | 48 pairs of pictures at 390, 550, 850 and 1440 px, identical |

**Faults found in this round and fixed**

| Id | Where | What was wrong | Severity |
|---|---|---|---|
| B01 | Header | A long staff name made the page scroll sideways at some widths; the scripts had missed it, a check was added | Medium |
| B02 | "Không cần biện pháp" | The empty answer of the server was labelled as JSON | Low |
| B03 | Start page data | `oldest_ids` of the new card followed the number of the complaint, not the time of the conclusion | Low |
| B04 | New measure | The way back from the new list led to the complaint list | Low |
| B05 | Đối soát | One announcement did not say that another payment being checked holds the order | Low |
| B06 | Header | Strip on two lines at 490 to 560 px, a stray line on the phone, the search box too short | Low |

**A test that depended on the hour.** The first full run had one failure, `test_simulate_sales.py::test_a_month_of_sales_...`. The version committed before failed in the same way at the same moment:
the simulated history changes with the hour and weekday it ends on, and around 20:00 that day it held no cancelled order, which the test asks for. The test now
ends its history at a fixed time; nothing it checks was removed. The suite was then run again as a whole.

**Not checked:** on the page, the Đối soát texts that appear only after 30 minutes (the browser stack cannot move its clock; the rule behind them is covered by backend tests);
other browsers than Chrome; a real phone; a screen reader; a real payment partner. **Still open:** issues 101 and 102.
Pictures: all `screens/admin-*.png` retaken; new are `admin-waiting-*` and `admin-dialog-no-measure-*`.
