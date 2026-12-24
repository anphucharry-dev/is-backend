# Field checks: what the seller is told, and a false-alarm run on the demo products

Code: `app/modules/products/field_checks.py` (`version_issues`), `app/modules/products/review_notes.py` (moderator's notes).
Words for meat, fish and the like: `app/modules/products/meat.py`.
Rules: `docs/business-rules.md`, "Decisions 2026-12-24 (field checks and notes per field)" and "Decisions 2026-12-24 (withdraw, category, batches, non-vegetarian words)".

## The checks

| Severity | Shown as | Field | When |
|---|---|---|---|
| ERROR | "Lỗi, chưa nộp được" | any mandatory field | empty |
| ERROR | | `barcode` | not 8 to 14 digits (cannot be saved today) |
| ERROR | | `image:FRONT`, `image:INGREDIENTS` | no such photo |
| ERROR | | `avoid:<id>` | mandatory item not declared; the status shown by the text is suggested, if any |
| ERROR | | `shop`, `category` | shop not ACTIVE, category not granted |
| NEEDED | "Cần bổ sung trước khi được duyệt" | `doc:<type>` | mandatory paper missing, invalid (with the moderator's reason), expired, or not checked yet (listed as waiting, not as something to fix) |
| SERIOUS | "Cảnh báo mạnh" | `ingredients_text`, `warnings_text`, `image:<side>` | names meat, poultry, fish, seafood, fish sauce, shrimp paste, oyster sauce, gelatin, lard or bone broth, whatever the declared diet; never blocks |
| WARNING | "Nên kiểm tra lại" | `avoid:<id>` | ingredients, warnings text or label name the item and the declaration says otherwise; "có thể chứa" suggests MAY_CONTAIN; "không chứa" against PRESENT suggests ABSENT |
| WARNING | | `ingredients_text` | the label's list names an avoid item that the typed list leaves out |
| WARNING | | `diet_type` | VEGAN with egg, milk or honey PRESENT; VEGAN while the label says "chay trứng sữa" |
| WARNING | | `barcode` | wrong check digit; differs from the code read on the label |
| WARNING | | `pack_size` | amount on the front label differs |
| WARNING | | `category` | the name starts like a product of another category; the suggestion moves the product when that category is granted and still open to change |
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

Run again after the withdraw, category and word changes: the same three messages, no other. No demo product is marked for a non-vegetarian word, and only p41 has "Nhãn mâu thuẫn" (p32, p33 and p37 no longer do).

The other 40 approved products give no message. The first run was worse and led to two corrections, both with a test:

- 5 false warnings on p32, p33 and p37: "CHAY (CÓ TRỨNG/SỮA/MẬT ONG)" on the front was read as an ingredient list. It names the kind of diet.
- The ingredient list was reported as unreadable on almost every label, because the heading "THÀNH PHẦN" stands on its own line without a colon.

**Limits.** The demo labels share a few designs, so this run says little about real packaging. Words are matched against short lists: "mì căn" is not
recognised as gluten, and text typed without accents is not recognised at all. Silence is not proof that a declaration is right.
The non-vegetarian words are a list too: a word that is not in it ("lòng", "huyết", "ếch", a fish named without "cá") is not seen, and an unusual vegetarian name without "chay" can be flagged by mistake.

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

### Withdraw, category, price, batches, words

| Step | Screenshot |
|---|---|
| Category in the wrong group, with "Dùng gợi ý" | `screens/wd-01-category-1440.png`, `screens/wd-19-category-390.png` |
| High price asks once more | `screens/wd-02-price-1440.png`, `screens/wd-03-price-390.png` |
| A warning does not stretch the field beside it | `screens/wd-04-grid-1440.png` |
| Waiting for a decision, "Rút lại để sửa" | `screens/wd-05-pending-1440.png`, `screens/wd-06-pending-390.png` |
| Withdrawn: the form opens in place | `screens/wd-07-withdrawn-1440.png`, `screens/wd-08-withdrawn-390.png` |
| Moderator with the old page decides | `screens/wd-09-moderator-withdrawn-1440.png`, `screens/wd-10-moderator-withdrawn-390.png` |
| Fish sauce in the ingredients: seller | `screens/wd-11-words-1440.png`, `screens/wd-12-words-390.png` |
| The same: queue and moderator's page | `screens/wd-13-queue-1440.png`, `screens/wd-14-moderator-1440.png`, `screens/wd-15-moderator-390.png` |
| Batch: correct code and date; or why not | `screens/wd-16-batch-1440.png`, `screens/wd-17-batch-ordered-1440.png`, `screens/wd-18-batch-ordered-390.png` |
