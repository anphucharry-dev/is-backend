# Backend docs — vegetarian food marketplace (IS project, UEH)

Copy this whole folder to `C:\Projects\is-backend\docs\` and start Claude Code in `C:\Projects\is-backend`.

## What is in here

| File | What it is | Language |
|---|---|---|
| `schema.sql` | **MySQL 8.0** DDL generated from the final ERD (v3.3 with COD): creates database `is_backend` with 39 tables, 289 columns, 63 FKs, 25 UNIQUE, 17 CHECK, inline ENUMs, column comments, and append-only triggers on audit_log. Tested on MySQL 8.0 (loads with no error, CHECK and trigger verified). | SQL |
| `erd.md` | Final ERD v3.2: how it was built, entity list, 63 relationships, full attribute dictionary, normalisation, integrity rules, decisions. Images in `img/erd*.png`. | EN |
| `business-rules.md` | Integrity rules, every status enum, the state changes the documents state (with source), permissions. | EN |
| `use-cases.md` | 18 use cases (actors, pre/post-conditions, main and alternative flows), include/extend, FR traceability. Images `img/uc*.png`, `img/ov*.png`. | EN |
| `activity-diagrams.md` | AD01–AD10. Images `img/ad*.png`. | EN |
| `open-issues.md` | Questions the documents do not answer. Read before coding order, cancellation, payment, complaints, seed data. | EN |
| `requirements.md` | YC-01..YC-10, context diagram, in/out scope, OCR and search (Tab 9). | VN |
| `dfd.md` | DFD level 0/1/2, balance checks, flow dictionary. | VN |
| `background.md` | Domain research: vegetarian buyers, food-safety documents, marketplace needs, demo scenarios. | VN |

## Source precedence (when two files disagree)

`schema.sql` > `erd.md` > `business-rules.md` > `use-cases.md` > `activity-diagrams.md` > `dfd.md` / `requirements.md` > `background.md`.

If a conflict matters, do not choose silently: add it to `open-issues.md` and ask.

## Fixed facts Claude Code must not change
- Table `orders` (logical ORDER), FK name `order_id`. Associative tables use composite PKs.
- 7 external actors: buyer, seller, moderator, support staff, administrator, payment gateway, delivery partner. Staff share one STAFF table with roles.
- Dietary filter: Vegan / Non-vegan mode + per-ingredient avoid list; avoid status is PRESENT / MAY_CONTAIN / ABSENT / UNKNOWN; UNKNOWN never passes a filter.
- Only the LATEST SUBMITTED product version, if APPROVED, makes a product purchasable.
- Database is MySQL 8.0 (InnoDB, utf8mb4). Money is DECIMAL(12,0) in VND. Idempotency keys (`request_key`, `request_ref`) are saved before calling outside.
- Rules that span several tables (business-rules.md Part A) are enforced in the service layer inside one DB transaction, with tests.
- MySQL has no partial unique index, so the backend itself must guarantee: at most one PENDING and one APPROVED product_version per product, and at most one PENDING seller_application per seller (lock with SELECT ... FOR UPDATE, and test it).

## Suggested first prompt for Claude Code

> Read every file in `docs/` starting with `docs/README.md`. Follow the source precedence there. Do not add tables, columns or statuses that are not in `docs/schema.sql`. Before writing code, list the questions from `docs/open-issues.md` that block the first milestone and ask me. Then propose the backend stack and folder structure and wait for my OK.

Claude Code cannot open the Google Doc or the Canva deck; this folder is its only source. The Doc stays the master copy: if the ERD changes there, export again.
