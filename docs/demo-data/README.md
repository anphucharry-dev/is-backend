# Demo data (simulated) for the vegetarian marketplace

All of this is SIMULATED (rule from background.md: label it "dữ liệu mô phỏng", never fake documents under real company names).
Sellers, brands, manufacturers and the 2xx barcodes (EAN-13 in-store range, no collision with real products) are invented.
Ingredients are typical for each product type, NOT copied from any real label.

- `demo_catalog.json`: 5 sellers, 42 products (6 categories), batches, avoid-item status per product. Source of truth for the loader.
- `products.csv`: the same products for people to read in Excel.
- `labels/`: 2 generated images per product (`<key>_front.png`, `<key>_ingredients.png`) = the FRONT and INGREDIENTS photos UC02 requires, readable by OCR and consistent with the data. Every `_front.png` also carries a real, scannable EAN-13 of the catalog barcode (`scripts/make_demo_label_barcodes.py`, safe to run again), so the image search (`POST /search/by-image`) can be demonstrated with these photos.

- `documents/`: simulated papers of all 11 types (PDF + PNG), `manifest.csv`, sources of the forms (`README.md`) and hand test cases (`TEST_CASES.md`). The loader uploads the same papers with dates counted from the load day.
- `ocr-labels/`: 10 new products that are NOT loaded, for the label scan and the hand test cases.
- `product_photos.json`: photo of each product with its source and licence (page `/nguon-anh`, `scripts/build_photo_credits.py`).

`python -m scripts.export_dataset` packs everything, without accounts or passwords, into `var/export/san-chay-dataset.zip`.

## How to load (after M2, M3)
Write `scripts/load_demo_data.py` that ONLY calls the backend API, in the same order as real users, never INSERTs directly:
1. Per seller: register (UC01) with an application round, upload documents, moderator checks documents and approves the round with the listed scopes. `phoco` stays PENDING with a round that is NEED_MORE (missing business registration).
2. Per product: seller creates the product, uploads the two label images, declares avoid-item status, submits the version; moderator approves (UC02). Then the seller adds batches (UC04); expiry = today + `expiry_in_days`.
3. Statuses come from `expected_review`: APPROVED for most; `p42` goes NEED_MORE then version 2 with the test report; `p41` must NOT be approved.
4. Seller documents with `expiry_in_days` (hatsen ATTP = 10 days) are valid now and will expire during the demo.

## Demo scenarios built in
| Scenario | Where |
|---|---|
| Moderator asks for more documents, seller resubmits | seller `phoco` (round 1 NEED_MORE) |
| Document about to expire, automatic temporary suspension | seller `hatsen`, ATTP in 10 days |
| Declared vegan but label shows milk powder (conflict_flag) | `p41` |
| Missing mandatory product document gives NEED_MORE | `p42` |
| Expired batch cannot be bought | `p40` |
| Lock one batch, the other still sells (UC16) | `p25` (HS25-2611 vs HS25-2612) |
| Name has "sữa" but it is plant-based (filter must not drop it) | `p28`, `p29` |
| 3-in-1 coffee with milk powder is VEGETARIAN, not vegan | `p32` |
| UNKNOWN never passes an exclusion filter | `p08`, `p09` (Hành = UNKNOWN) |
| MAY_CONTAIN shown with a warning in Vegan mode | `p11`, `p24`, `p25`, `p27`, `p39` |
| Garlic/onion-free choice | `p03` (tỏi) vs `p04` (none) |
| Gluten-free choice | `p01` vs `p02`, `p11` vs `p12` |
| Honey / egg / milk = VEGETARIAN only | `p33`, `p37`, `p32` |

Accounts: emails `<seller>@demo.example.com` (`.local` is refused by the API email check); set passwords in the loader from an env variable, not in this file.
