# Field checks: what the seller is told, and a false-alarm run on the demo products

Code: `app/modules/products/field_checks.py` (`version_issues`), `app/modules/products/review_notes.py` (moderator's notes).
Rules: `docs/business-rules.md`, "Decisions 2026-12-24 (field checks and notes per field)".

## The checks

| Severity | Shown as | Field | When |
|---|---|---|---|
| ERROR | "Lỗi, chưa nộp được" | any mandatory field | empty |
| ERROR | | `barcode` | not 8 to 14 digits (cannot be saved today) |
| ERROR | | `image:FRONT`, `image:INGREDIENTS` | no such photo |
| ERROR | | `avoid:<id>` | mandatory item not declared; the status shown by the text is suggested, if any |
| ERROR | | `shop`, `category` | shop not ACTIVE, category not granted |
| NEEDED | "Cần bổ sung trước khi được duyệt" | `doc:<type>` | mandatory paper missing, invalid (with the moderator's reason), expired, or not checked yet (listed as waiting, not as something to fix) |
| WARNING | "Nên kiểm tra lại" | `avoid:<id>` | ingredients, warnings text or label name the item and the declaration says otherwise; "có thể chứa" suggests MAY_CONTAIN; "không chứa" against PRESENT suggests ABSENT |
| WARNING | | `ingredients_text` | the label's list names an avoid item that the typed list leaves out |
| WARNING | | `diet_type` | VEGAN with egg, milk or honey PRESENT; VEGAN while the label says "chay trứng sữa" |
| WARNING | | `barcode` | wrong check digit; differs from the code read on the label |
| WARNING | | `pack_size` | amount on the front label differs |
| WARNING | | `category` | the name starts like a product of another category |
| WARNING | | `price` | more than 5 times the median price on sale in the category (more than 2,000,000đ while fewer than 5 products can be compared) |
| WARNING | | `batch:<id>`, `doc:<type>` | batch with stock, or optional paper, past its date |
| INFO | "Chưa đọc được ảnh" | `image:FRONT`, `image:INGREDIENTS` | the photo could not be read, so nothing was compared; the text says it is not a mistake |

A right check digit is never calculated for the seller: only a code read on the label is suggested. A label field read with less than 60% certainty counts as unread.

## Run on the 42 demo products (2026-12-24)

Made on the QA stack with the real Tesseract readings of the demo labels:
`.venv\Scripts\python -m scripts.qa_stack run -- python -m scripts.list_field_issues`

| Status | Product | Field | Severity | Message | Judgement |
|---|---|---|---|---|---|
| APPROVED (41) | p40 Mứt gừng | Lô CB40-2509 | WARNING | Lô này đã quá hạn sử dụng ngày 04/12/2026 nên không bán được. | True: the demo's expired batch. The seller page hides issues of approved products; the moderator page shows them. |
| PENDING (1) | p41 Bánh quy bơ đậu phộng thuần chay | Sữa | WARNING | Ảnh nhãn có ghi “sữa” nhưng mục này đang khai “Không có”. | True: the planted mistake. |
| PENDING | p41 | Thành phần | WARNING | Ảnh nhãn có ghi “sữa” nhưng ô này không có. | True. |

The other 40 approved products give no message. The first run was worse and led to two corrections, both with a test:

- 5 false warnings on p32, p33 and p37: "CHAY (CÓ TRỨNG/SỮA/MẬT ONG)" on the front was read as an ingredient list. It names the kind of diet.
- The ingredient list was reported as unreadable on almost every label, because the heading "THÀNH PHẦN" stands on its own line without a colon.

**Limits.** The demo labels share a few designs, so this run says little about real packaging. Words are matched against short lists: "mì căn" is not
recognised as gluten, and text typed without accents is not recognised at all. Silence is not proof that a declaration is right.

## Browser test (1440 and 390 px)

A product with five mistakes (no ingredients photo, no test report, gluten declared absent, one wrong barcode digit, price with two extra zeros) was fixed one by one in the
page, submitted, checked by the moderator and approved. A second product was sent back with four notes, one of them containing HTML, which appears as plain text. No page scrolls sideways
at 390 px and the console shows no error.

| Step | Screenshot |
|---|---|
| Five mistakes | `screens/fc-01-five-mistakes-1440.png`, `screens/fc-02-five-mistakes-390.png` |
| All five fixed, paper waiting for its check | `screens/fc-03-all-fixed-1440.png` |
| Moderator writes notes | `screens/fc-04-moderator-notes-1440.png`, `screens/fc-05-moderator-notes-390.png` |
| Seller: more is asked | `screens/fc-06-need-more-1440.png`, `screens/fc-07-need-more-390.png` |
| New draft, one note handled | `screens/fc-08-draft-after-one-fix-1440.png`, `screens/fc-09-draft-after-one-fix-390.png` |
