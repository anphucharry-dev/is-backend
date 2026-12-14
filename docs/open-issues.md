# Open issues (ask Phuc before coding these)

> Checked 2026-12-14 against the Doc, the Canva deck and schema.sql. The ERD itself has no known contradiction: the ERD text (§6), the ERD images and schema.sql all give 39 tables, 289 columns and 63 foreign keys. What is below is what the documents DO NOT decide. Claude Code must not invent an answer: write the question here and ask.

## A. Behaviour the documents do not specify
Decided on 2026-12-14 and moved to business-rules.md: when an order is COMPLETED, which statuses can be cancelled, ONLINE + COD payment, the 30-minute unpaid timeout, ACCEPTED → SHIPPING at PICKED_UP.
Also decided on 2026-12-14, see business-rules.md "Decisions 2026-12-14": #6, #7, #12, #13, the erd.md conflict on submitting a version without mandatory documents (§8 wins), and the pending-seller / active-seller questions (B1, B2). #9 and #10 (seed in db/seed/) were approved with two changes, #10a and #10b.

1. **COD and failed delivery.** If a COD shop order's delivery FAILS (buyer refuses or is absent), does it go CANCELLED (cancelled_by SYSTEM) with stock returned, or is a second delivery attempted? Is there a COD limit (maximum order value, or buyers who refused before)?
2. **COD money from the partner.** The model treats COD money as collected when the shop order is DELIVERED. The partner's remittance to the marketplace and the payout to sellers are out of scope (no table). Confirm this is acceptable for the demo.
3. **Partner refuses a waybill cancellation.** Rule: the shop order goes back to ACCEPTED. Confirm the buyer is then told and can only complain after delivery.
4. **Who confirms the PICKED_UP milestone** in the demo: the simulated partner, or the seller entering it by hand (source SELLER).
5. **COMPLAINT transitions (UC09).** The six statuses exist but no transition table.
6. **NEED_MORE on a product version.** Does the seller edit the same version and resubmit, or create version_no + 1? (For seller applications the Doc says every resubmit is a new round.)
7. **Rejected seller** (selling_status REJECTED): may they submit a new round?
8. **Quote lifetime.** How long a DELIVERY_QUOTE stays valid (expires_at value).
9. **Permission catalogue.** Only REFUND_APPROVE is named. The full list of permission codes per role (Moderator, Support, Administrator) and the default max_amount are not defined.
10. **Seed data.** The list of CATEGORY rows, DOCUMENT_TYPE rows (+ seller_requirement, has_expiry), REQUIRED_DOCUMENT pairs and AVOID_ITEM rows (Egg, Milk, Honey, Garlic …, is_animal_product, mandatory) is not written as a table anywhere. Needed before UC01/UC02/UC03 can run.
11. **External partners.** Payment gateway and delivery partner are simulated in the demo (SHIPMENT_EVENT.source SIMULATED, is_simulated flag, UC06 "label the simulated source"). Which real API, if any, is out of scope; build adapters with a fake implementation first.
12. **Notifications** are DFD output flows with no table (ERD §9). Decide how the backend sends them (email, in-app polling, log only for the demo).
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
19. ADDRESS_IN_USE (DELETE /buyers/me/addresses/{address_id}, 409) is declared in OpenAPI but has no test: it happens only when the address is already used by a shipping quote, which arrives with UC12 / UC05. Add the test in M4.
20. M1 gaps found while writing docs/frontend/FRONTEND_M1.md. Resolved on 2026-12-14: GET /categories and GET /document-types (public, required_for from rules.mandatory_seller_doc_types), GET /documents/{document_id}/file (owner seller or staff with DOCUMENT_CHECK; staff downloads audited as DOWNLOAD_FILE), and missing_document_types in GET /sellers/me (rules.missing_at_submission). Still open: a seller cannot edit shop name, phone or pickup address after sign-up.
