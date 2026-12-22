# ERD — vegetarian food marketplace (final, v3.3 with COD)

> Source: Google Doc "Copy of Sàn TMDT cho việc ăn chay", tab "ERD (EN)", exported 2026-12-14. Do not edit here; the Doc is the master.

## Diagrams

- ![ERD-0 overview (39 entities, 63 relationships)](img/erd0.png)
- ![ERD1 sellers, documents, staff](img/erd1.png)
- ![ERD2 products and review](img/erd2.png)
- ![ERD3 cart, orders, delivery, payment](img/erd3.png)
- ![ERD4 complaints, refunds, measures, audit](img/erd4.png)
- ![Relational schema](img/schema.png)
- ![Normalisation](img/normalization.png)

The images are the same model as the text and as schema.sql (checked 2026-12-14). If a picture and the text ever disagree, the text and schema.sql win.

## **Entity Relationship Diagram (ERD)**

This section models the data the vegetarian food marketplace must store. It is built from the 18 use cases in the Use Case Modelling (EN) tab, the activity diagrams AD01 to AD10, the requirements YC-01 to YC-10 and FR-001 to FR-040, and the data stores D1 to D8 of the DFD. It answers two questions only: what data the system manages, and how that data is related. Processing, screens and the order of steps stay in the DFD, use case and activity diagrams.

The model is drawn in crow's foot notation at the logical level. Every entity has a primary key, every relationship is carried by a foreign key on the "many" side, and every many-to-many relationship is resolved by an associative entity. It has 39 entities and 63 relationships, normalised to third normal form (3NF). Every step of a use case or activity diagram that saves, reads or changes data can be traced to an entity in section 4.

### **1. How the ERD was built**

**Step 1 — Identify the entities.** Each noun the use cases must remember across sessions became a candidate: buyer, address, seller, application round, document, product, product version, label photo, batch, cart item, delivery quote, order, stock reservation, payment, shipment, review, complaint, measure, refund, value read from a label, staff, role. A noun that is only a value of something else (price, status, phone) became an attribute.

**Step 2 — Choose a primary key.** Each of the 31 non-associative entities uses a surrogate integer key (…_id) that never changes, because natural values such as tax code, email or waybill code can be corrected later. Natural values that must stay unique keep a UNIQUE constraint. The eight associative entities use a composite key made of their two foreign keys.

**Step 3 — Handle each relationship.** 1:M → the foreign key goes in the table on the many side. M:N → an associative entity: STAFF_ROLE (staff × role), ROLE_PERMISSION (role × permission), SELLER_SCOPE (application round × category), REQUIRED_DOCUMENT (category × document type), VERSION_DOCUMENT (product version × document), VERSION_AVOID_STATUS (product version × item to avoid), CART_ITEM (buyer × product) and STOCK_RESERVATION (order line × batch). ORDER_LINE has its own key because reviews, complaints and reservations point to it. The only 1 : 0..1 relationships are DELIVERY_QUOTE → SHOP_ORDER and ORDER_LINE → PRODUCT_REVIEW.

**Step 4 — Assign the remaining attributes.** Each attribute is placed in the table whose whole key it depends on. For example, the price a buyer paid depends on the order line, so unit_price is in ORDER_LINE, while today's price depends on the product alone and is current_price in PRODUCT.

**Step 5 — Re-check against cardinality and the process models.** A mandatory parent side ("exactly one") makes the foreign key NOT NULL; an optional parent side ("zero or one") allows NULL. Each use case and activity diagram was then walked step by step to check that the data it writes or reads has a place. The attribute dictionary in section 6 marks NULL / NOT NULL for every column.

### **2. ERD overview**

*Figure ERD-0. All 39 entities and 63 relationships. Relationship names are shown where space allows; all of them are listed in section 5.*

The model has four areas that share a few hub entities. Sellers and criteria: SELLER, SELLER_APPLICATION, SELLER_SCOPE, SELLER_DECISION, DOCUMENT, DOCUMENT_TYPE, REQUIRED_DOCUMENT, CATEGORY. Catalogue: PRODUCT, PRODUCT_VERSION, VERSION_IMAGE, OCR_FIELD, VERSION_DECISION, VERSION_DOCUMENT, AVOID_ITEM, VERSION_AVOID_STATUS, BATCH. Buying and fulfilment: BUYER, ADDRESS, CART_ITEM, DELIVERY_QUOTE, ORDER, SHOP_ORDER, ORDER_LINE, STOCK_RESERVATION, PAYMENT_TXN, SHIPMENT, SHIPMENT_EVENT. After-sales and administration: PRODUCT_REVIEW, COMPLAINT, COMPLAINT_EVIDENCE, MEASURE, REFUND, STAFF, STAFF_ROLE, ROLE, PERMISSION, ROLE_PERMISSION, AUDIT_LOG. ORDER_LINE is the central link: it ties what was bought to the approved version, the batches it was taken from, and any review or complaint about it.

### **3. Detailed ERDs**

#### **ERD 1 — Sellers, application rounds, documents and review criteria**

*Figure ERD-1. Seller onboarding, suspension and review criteria (UC01, UC17, UC18).*

Each time a seller submits or resubmits the profile, a new SELLER_APPLICATION round is stored with the legal details as submitted and the categories requested (SELLER_SCOPE). The moderator decides on exactly that round (AD06: "current version and rights OK?"), and the decision is kept in SELLER_DECISION. SELLER holds the login, the profile as last approved and the current selling_status. Documents keep who checked them, when, and which public register was looked up. An expired mandatory document creates an AUTO_SUSPEND decision that names that document; only the administrator can suspend permanently.

#### **ERD 2 — Product catalogue, label versions, batches and the dietary filter**

*Figure ERD-2. Product review, label data, stock and the dietary filter (UC02–UC04).*

Content that needs approval (name, ingredients, warnings, diet type) lives in PRODUCT_VERSION, so each review round in VERSION_DECISION is tied to the version the moderator saw. A version has several label photos (front, ingredient panel, barcode), each with its own OCR text. A certificate is linked to versions through VERSION_DOCUMENT, so one Halal or self-declaration document can prove many versions. For each ingredient a buyer may avoid, VERSION_AVOID_STATUS records PRESENT, MAY_CONTAIN, ABSENT or UNKNOWN; "contains" and "may contain" are never treated as the same. Price and stock do not need re-approval, so they live in PRODUCT and BATCH.

#### **ERD 3 — Buyers, cart, delivery quotes, orders, stock reservation, payment and delivery**

*Figure ERD-3. Buying and fulfilment (UC05–UC08, UC11–UC13).*

A fee quote is stored per shop and address (DELIVERY_QUOTE), and each shop order uses exactly one valid quote, so a fee is never reused for a changed cart or address. One checkout (ORDER) is split into one SHOP_ORDER per shop. Each ORDER_LINE is held from one or more batches through STOCK_RESERVATION, and each reservation is released or fulfilled exactly once. Payments and waybills store the marketplace's own request_ref before anything is sent, so retries, duplicate answers and late payments can be matched; the partner's reference stays empty until it answers.

#### **ERD 4 — After-sales, measures, refunds, staff, permissions and audit**

*Figure ERD-4. Reviews, complaints, problem products, refunds and administration (UC09, UC10, UC14–UC17).*

A refund decision (REFUND) is separate from the money actually returned (PAYMENT_TXN with txn_type = REFUND). Hiding a product or locking a batch is a MEASURE that records who proposed it, who decided it (support staff within their authority, otherwise the administrator) and when it was lifted, so a seller cannot undo it. Authority limits such as the largest refund support staff may approve are stored in ROLE_PERMISSION.max_amount. A staff member can hold several roles. AUDIT_LOG is linked to its actor (buyer, seller or staff; all three empty for SYSTEM or PARTNER actions such as AUTO_SUSPEND). Only the changed record stays as entity_name + entity_id, because it can be in any table. Notifications are output flows in the DFD (e.g. F02d1, F04b), not a data store, so they are not an entity.

### **4. Entities and primary keys**



|  |  |  |  |  |
| :-: | :-: | :-: | :-: | :-: |
| **#** | **Entity** | **One record represents** | **Primary key** | **Use cases · DFD store** |
| 1 | BUYER | A customer account | buyer_id | UC11 · D1 |
| 2 | ADDRESS | One saved delivery address | address_id | UC11 · D1 |
| 3 | SELLER | One shop, its login and current selling right | seller_id | UC01, UC18 · D1 |
| 4 | SELLER_APPLICATION | One submitted round of the seller profile | application_id | UC01 · D1 |
| 5 | SELLER_SCOPE | One category licence applied for in one round | application_id, category_id | UC01, UC02 · D1 |
| 6 | SELLER_DECISION | One decision on a seller | decision_id | UC01, UC18 · D1, D7 |
| 7 | DOCUMENT_TYPE | One kind of accepted document | doc_type_id | UC17 · D6 |
| 8 | CATEGORY | One product category | category_id | UC02, UC03 · D2 |
| 9 | REQUIRED_DOCUMENT | One document type required for one category | category_id, doc_type_id | UC17 · D6 |
| 10 | DOCUMENT | One uploaded document | document_id | UC01, UC02, UC18 · D1, D2 |
| 11 | PRODUCT | One sellable item of a shop | product_id | UC02–UC04 · D2 |
| 12 | PRODUCT_VERSION | One submitted version of a product file | version_id | UC02, UC03, UC16 · D2 |
| 13 | VERSION_IMAGE | One label photo of a version | image_id | UC02, UC03 · D2 |
| 14 | OCR_FIELD | One value read from a label photo, with its region | field_id | UC02 · D2 (2.2, I22) |
| 15 | VERSION_DECISION | One review round on a version | decision_id | UC02 · D2, D7 |
| 16 | VERSION_DOCUMENT | One document proving one version | version_id, document_id | UC02 · D2 |
| 17 | AVOID_ITEM | One ingredient buyers may avoid | avoid_item_id | UC02, UC03, UC17 · D6 |
| 18 | VERSION_AVOID_STATUS | One item-to-avoid status of one version | version_id, avoid_item_id | UC02, UC03 · D2 |
| 19 | BATCH | One lot of a product | batch_id | UC04, UC05, UC16 · D8 |
| 20 | CART_ITEM | One product in one buyer's cart | buyer_id, product_id | UC12 · D3 |
| 21 | DELIVERY_QUOTE | One delivery fee quote | quote_id | UC05, UC12 · D3 |
| 22 | ORDER | One checkout | order_id | UC05 · D3 |
| 23 | SHOP_ORDER | The part of a checkout one shop fulfils | shop_order_id | UC05, UC07, UC08, UC13 · D3 |
| 24 | ORDER_LINE | One product version in one shop order | line_id | UC05, UC14, UC16 · D3 |
| 25 | STOCK_RESERVATION | Quantity of one line held from one batch | line_id, batch_id | UC05, UC13 · D8 |
| 26 | PAYMENT_TXN | One charge or refund transfer at the gateway | txn_id | UC06, UC15 · D4 |
| 27 | SHIPMENT | One waybill request | shipment_id | UC07, UC08, UC13 · D4 |
| 28 | SHIPMENT_EVENT | One delivery milestone | event_id | UC07, UC08, UC10 · D4 |
| 29 | PRODUCT_REVIEW | One rating of a purchased product | review_id | UC14 · D5 |
| 30 | COMPLAINT | One complaint case | complaint_id | UC09, UC16 · D5 |
| 31 | COMPLAINT_EVIDENCE | One evidence file | evidence_id | UC09 · D5 |
| 32 | MEASURE | One hide or lock restriction | measure_id | UC16 · D5, D8 |
| 33 | REFUND | One refund case | refund_id | UC09, UC13, UC15 · D5 |
| 34 | STAFF | One internal user | staff_id | UC10, UC17 · D6 |
| 35 | STAFF_ROLE | One role held by one staff member | staff_id, role_id | UC17 · D6 |
| 36 | ROLE | One staff role | role_id | UC17 · D6 |
| 37 | PERMISSION | One grantable action | permission_id | UC17 · D6 |
| 38 | ROLE_PERMISSION | One permission granted to one role | role_id, permission_id | UC16, UC17 · D6 |
| 39 | AUDIT_LOG | One recorded change | log_id | UC01, UC02, UC16–UC18 · D7 |

Every DFD data store maps to entities: D1 Accounts and sellers → BUYER, ADDRESS, SELLER, SELLER_APPLICATION, SELLER_SCOPE, SELLER_DECISION, seller DOCUMENTs; D2 Products and evidence → CATEGORY, PRODUCT, PRODUCT_VERSION, VERSION_IMAGE, OCR_FIELD, VERSION_DECISION, VERSION_DOCUMENT, VERSION_AVOID_STATUS, product DOCUMENTs; D3 Carts and orders → CART_ITEM, DELIVERY_QUOTE, ORDER, SHOP_ORDER, ORDER_LINE; D4 Payments and delivery → PAYMENT_TXN, SHIPMENT, SHIPMENT_EVENT; D5 Reviews and cases → PRODUCT_REVIEW, COMPLAINT, COMPLAINT_EVIDENCE, MEASURE, REFUND; D6 Permissions and rules → STAFF, STAFF_ROLE, ROLE, PERMISSION, ROLE_PERMISSION, DOCUMENT_TYPE, REQUIRED_DOCUMENT, AVOID_ITEM; D7 Audit log → AUDIT_LOG; D8 Lots and stock → BATCH, STOCK_RESERVATION. Notifications to buyers, sellers and staff are DFD output flows, not a store, so the ERD has no notification entity.

### **5. Relationships and business rules**

Cardinality is written parent : child. "1" = exactly one, "0..1" = zero or one, "0..*" = zero or many, "1..*" = one or many. The foreign key is always in the child table.



|  |  |  |  |  |
| :-: | :-: | :-: | :-: | :-: |
| **#** | **Relationship** | **Card.** | **Foreign key** | **Business rule** |
| 1 | ROLE is held in STAFF_ROLE | 1 : 0..* | STAFF_ROLE.role_id | With STAFF, resolves STAFF M:N ROLE. A role can exist before anyone holds it. |
| 2 | STAFF holds STAFF_ROLE | 1 : 1..* | STAFF_ROLE.staff_id | Every staff account holds at least one role and may hold several (e.g. support staff who also moderate). |
| 3 | ROLE has ROLE_PERMISSION | 1 : 0..* | ROLE_PERMISSION.role_id | With PERMISSION, resolves ROLE M:N PERMISSION. max_amount sets the authority limit of a grant. |
| 4 | PERMISSION is granted in ROLE_PERMISSION | 1 : 0..* | ROLE_PERMISSION.permission_id | Revoking a permission deletes the row; the change is written to AUDIT_LOG. |
| 5 | BUYER saves ADDRESS | 1 : 0..* | ADDRESS.buyer_id | A buyer may save several addresses, at most one with is_default = true. |
| 6 | BUYER puts in cart CART_ITEM | 1 : 0..* | CART_ITEM.buyer_id | With PRODUCT, resolves BUYER M:N PRODUCT for the cart. Adding the same product again changes quantity. |
| 7 | PRODUCT is in CART_ITEM | 1 : 0..* | CART_ITEM.product_id | A product can be in many carts. The cart reserves nothing (UC12). |
| 8 | BUYER requests DELIVERY_QUOTE | 1 : 0..* | DELIVERY_QUOTE.buyer_id | Quotes are requested for the buyer's own cart only. |
| 9 | ADDRESS is quoted for DELIVERY_QUOTE | 1 : 0..* | DELIVERY_QUOTE.address_id | A quote is valid only for the address it was made for; a new address needs a new quote (DFD 5.4). |
| 10 | SELLER ships from DELIVERY_QUOTE | 1 : 0..* | DELIVERY_QUOTE.seller_id | One quote per shop in the cart, from that shop's pickup_address. |
| 11 | DELIVERY_QUOTE prices SHOP_ORDER | 1 : 0..1 | SHOP_ORDER.quote_id | Each shop order uses exactly one QUOTED, unexpired quote whose cart_signature matches its lines; a quote is used at most once. |
| 12 | BUYER places ORDER | 1 : 0..* | ORDER.buyer_id | A buyer places zero or many checkouts; every checkout belongs to exactly one buyer. |
| 13 | ORDER is split into SHOP_ORDER | 1 : 1..* | SHOP_ORDER.order_id | A checkout is split into one shop order per shop, so it has at least one. UNIQUE (order_id, seller_id). |
| 14 | SELLER fulfils SHOP_ORDER | 1 : 0..* | SHOP_ORDER.seller_id | Each shop order is fulfilled by exactly one shop, which accepts or rejects it (UC07). |
| 15 | SHOP_ORDER contains ORDER_LINE | 1 : 1..* | ORDER_LINE.shop_order_id | A shop order has at least one line, at most one per product version. |
| 16 | PRODUCT_VERSION is sold in ORDER_LINE | 1 : 0..* | ORDER_LINE.version_id | The line keeps the approved version the buyer saw, and through it the product; later label changes do not change past orders. |
| 17 | ORDER_LINE is held by STOCK_RESERVATION | 1 : 1..* | STOCK_RESERVATION.line_id | With BATCH, resolves ORDER_LINE M:N BATCH. A line is held from one or more batches; the reserved quantities add up to the line quantity. |
| 18 | BATCH supplies STOCK_RESERVATION | 1 : 0..* | STOCK_RESERVATION.batch_id | A batch supplies many lines. Each reservation is released or fulfilled exactly once (status changes from RESERVED only). |
| 19 | SELLER lists PRODUCT | 1 : 0..* | PRODUCT.seller_id | A shop lists zero or many products; a product belongs to one shop and never moves. |
| 20 | CATEGORY groups PRODUCT | 1 : 0..* | PRODUCT.category_id | Every product is in exactly one category, which must be GRANTED in the seller's current scope and decides the required documents. |
| 21 | PRODUCT has PRODUCT_VERSION | 1 : 1..* | PRODUCT_VERSION.product_id | A product exists only with at least one version (the first draft). Editing ingredients, diet type or label creates a new version (FR-016). |
| 22 | PRODUCT is stocked in BATCH | 1 : 0..* | BATCH.product_id | A product can have many batches. Expired or locked batches add nothing to the available quantity. |
| 23 | SELLER submits SELLER_APPLICATION | 1 : 1..* | SELLER_APPLICATION.seller_id | Registration creates round 1; every resubmission after REQUEST_MORE, renewal or profile change is a new round. At most one PENDING round per seller. |
| 24 | SELLER_APPLICATION requests SELLER_SCOPE | 1 : 1..* | SELLER_SCOPE.application_id | With CATEGORY, resolves SELLER_APPLICATION M:N CATEGORY. A round applies for at least one category licence, as on Shopee. |
| 25 | CATEGORY is requested in SELLER_SCOPE | 1 : 0..* | SELLER_SCOPE.category_id | The granted scope is the GRANTED rows of the latest APPROVED round. |
| 26 | SELLER receives SELLER_DECISION | 1 : 0..* | SELLER_DECISION.seller_id | A shop has a history of decisions; selling_status always equals the result of the latest one. |
| 27 | SELLER_APPLICATION is decided by SELLER_DECISION | 0..1 : 0..* | SELLER_DECISION.application_id (NULL allowed) | APPROVE, REQUEST_MORE and REJECT are made on one round, and only on the current PENDING round. Suspensions and restorations have no round. |
| 28 | STAFF makes SELLER_DECISION | 0..1 : 0..* | SELLER_DECISION.staff_id (NULL allowed) | Made by one staff member with the right permission, or by SYSTEM (NULL) only for AUTO_SUSPEND. A permanent SUSPEND is made by the administrator only (UC18). |
| 29 | DOCUMENT triggers SELLER_DECISION | 0..1 : 0..* | SELLER_DECISION.trigger_document_id (NULL allowed) | An AUTO_SUSPEND names the mandatory document that expired. |



|  |  |  |  |  |
| :-: | :-: | :-: | :-: | :-: |
| **#** | **Relationship** | **Card.** | **Foreign key** | **Business rule** |
| 30 | SELLER uploads DOCUMENT | 1 : 0..* | DOCUMENT.seller_id | Every document has one owner shop. A round cannot be approved until the shop holds every mandatory seller document for its business_type, VALID and unexpired. |
| 31 | SELLER_APPLICATION is submitted with DOCUMENT | 0..1 : 0..* | DOCUMENT.application_id (NULL allowed) | Optional: seller documents record the round they were first submitted with and stay usable in later rounds until they expire. |
| 32 | DOCUMENT_TYPE classifies DOCUMENT | 1 : 0..* | DOCUMENT.doc_type_id | Every document has exactly one type, which says whether an expiry date is required. |
| 33 | STAFF checks DOCUMENT | 0..1 : 0..* | DOCUMENT.checked_by (NULL allowed) | The moderator who checked the document and the public source looked up; NULL until checked. |
| 34 | CATEGORY requires REQUIRED_DOCUMENT | 1 : 0..* | REQUIRED_DOCUMENT.category_id | With DOCUMENT_TYPE, resolves CATEGORY M:N DOCUMENT_TYPE: product review criteria per category (UC17). |
| 35 | DOCUMENT_TYPE is required in REQUIRED_DOCUMENT | 1 : 0..* | REQUIRED_DOCUMENT.doc_type_id | A document type can be required in many categories. |
| 36 | PRODUCT_VERSION is proven by VERSION_DOCUMENT | 1 : 0..* | VERSION_DOCUMENT.version_id | With DOCUMENT, resolves PRODUCT_VERSION M:N DOCUMENT. A version can be APPROVED only with a VALID linked document for each mandatory document type of its category; a missing one makes it NEED_MORE (section 8). |
| 37 | DOCUMENT proves VERSION_DOCUMENT | 1 : 0..* | VERSION_DOCUMENT.document_id | One certificate (e.g. Halal, self-declaration) can prove many versions and is reused by a new version without uploading it again. |
| 38 | PRODUCT_VERSION shows VERSION_IMAGE | 1 : 0..* | VERSION_IMAGE.version_id | A draft may have no photo yet; submission needs at least FRONT and INGREDIENTS. |
| 39 | PRODUCT_VERSION is decided by VERSION_DECISION | 1 : 0..* | VERSION_DECISION.version_id | Every review round is kept; review_status equals the latest decision. Only the current PENDING version can be decided. |
| 40 | STAFF makes VERSION_DECISION | 1 : 0..* | VERSION_DECISION.staff_id | Only a moderator with the permission decides a version. |
| 41 | PRODUCT_VERSION declares VERSION_AVOID_STATUS | 1 : 0..* | VERSION_AVOID_STATUS.version_id | With AVOID_ITEM, resolves PRODUCT_VERSION M:N AVOID_ITEM. A draft may have no rows; submission needs one row for each mandatory item. |
| 42 | AVOID_ITEM is declared in VERSION_AVOID_STATUS | 1 : 0..* | VERSION_AVOID_STATUS.avoid_item_id | Adding a new item (e.g. garlic) is a data change, not a table change. |
| 43 | ORDER is paid by PAYMENT_TXN | 1 : 0..* | PAYMENT_TXN.order_id | A checkout can have zero or many gateway transactions (retries, refunds). Only a matched SUCCESS charge counts as paid. |
| 44 | REFUND is transferred by PAYMENT_TXN | 0..1 : 0..* | PAYMENT_TXN.refund_id (NULL allowed) | A refund case is paid out by zero or many REFUND transactions; it is COMPLETED only when one is SUCCESS. |
| 45 | SHOP_ORDER is refunded by REFUND | 1 : 0..* | REFUND.shop_order_id | Refunds are decided per shop order; their total never exceeds what was collected for it. |
| 46 | COMPLAINT leads to REFUND | 0..1 : 0..* | REFUND.complaint_id (NULL allowed) | Optional: a refund opened from a complaint keeps its id; one opened by a cancellation has none. |
| 47 | STAFF decides REFUND | 0..1 : 0..* | REFUND.decided_by (NULL allowed) | Decided by support staff within max_amount, otherwise ESCALATED and decided by the administrator. |
| 48 | SHOP_ORDER is shipped by SHIPMENT | 1 : 0..* | SHIPMENT.shop_order_id | Zero shipments (not yet accepted) or several (a cancelled or failed waybill followed by a new one). |
| 49 | SHIPMENT records SHIPMENT_EVENT | 1 : 0..* | SHIPMENT_EVENT.shipment_id | Every milestone belongs to one waybill and keeps its source; the latest confirmed one is shown in UC08. |
| 50 | ORDER_LINE is reviewed in PRODUCT_REVIEW | 1 : 0..1 | PRODUCT_REVIEW.line_id | At most one review per order line, only after the shop order is COMPLETED and only by its buyer. |
| 51 | SHOP_ORDER is subject of COMPLAINT | 1 : 0..* | COMPLAINT.shop_order_id | Every complaint is about one shop order of the complaining buyer. |
| 52 | ORDER_LINE is subject of COMPLAINT | 0..1 : 0..* | COMPLAINT.line_id (NULL allowed) | Optional: when the problem is one product, the complaint points to that line, its version and batches (UC16). |
| 53 | COMPLAINT is supported by COMPLAINT_EVIDENCE | 1 : 0..* | COMPLAINT_EVIDENCE.complaint_id | Zero or many files; a complaint without evidence stays NEED_EVIDENCE. |
| 54 | STAFF handles COMPLAINT | 0..1 : 0..* | COMPLAINT.assigned_to (NULL allowed) | Handled by one support staff member at a time; NULL until assigned. |
| 55 | COMPLAINT justifies MEASURE | 0..1 : 0..* | MEASURE.complaint_id (NULL allowed) | Optional: the complaint whose verified evidence justifies the measure. |
| 56 | PRODUCT is hidden by MEASURE | 0..1 : 0..* | MEASURE.product_id (NULL allowed) | A HIDE_PRODUCT measure names the product. The seller cannot undo it; only lifting the measure clears staff_hidden. |
| 57 | BATCH is locked by MEASURE | 0..1 : 0..* | MEASURE.batch_id (NULL allowed) | A LOCK_BATCH measure names the batch. Exactly one of product_id or batch_id is set, matching action. |
| 58 | STAFF proposes MEASURE | 1 : 0..* | MEASURE.proposed_by | Support staff propose every measure. |
| 59 | STAFF decides MEASURE | 0..1 : 0..* | MEASURE.decided_by (NULL allowed) | Decided by the proposer within their authority, otherwise ESCALATED to the administrator (DFD 6.3, 7.2). |
| 60 | BUYER is actor in AUDIT_LOG | 0..1 : 0..* | AUDIT_LOG.buyer_id (NULL allowed) | Buyer actions that must be traceable: account changes, placing or cancelling an order (DFD W17a, W47, W47d). Set only when actor_type = BUYER. |
| 61 | SELLER is actor in AUDIT_LOG | 0..1 : 0..* | AUDIT_LOG.seller_id (NULL allowed) | Seller actions such as a price or batch change, a new product version or accepting/rejecting an order (DFD W27b, W47c). Set only when actor_type = SELLER. |
| 62 | STAFF is actor in AUDIT_LOG | 0..1 : 0..* | AUDIT_LOG.staff_id (NULL allowed) | Every staff decision (approve, reject, suspend, measure, refund, permission change). All three actor FKs are NULL for SYSTEM / PARTNER actions such as AUTO_SUSPEND. |
| 63 | VERSION_IMAGE yields OCR_FIELD | 1 : 0..* | OCR_FIELD.image_id | A photo may yield no readable value. A field that cannot be read is stored as UNREADABLE and treated as unknown, never guessed (DFD 2.2). |

### **6. Attribute dictionary**

Each entity is listed as a relational schema: attribute, MySQL type, key, and whether it may be empty. Columns not marked NULL are NOT NULL; PK columns are also unique. ENUM values and other rules follow the dash. Money is stored in VND without decimals.

**BUYER**  *—  A customer account (UC11).*
buyer_id  INT  [PK]
full_name  VARCHAR(100)
email  VARCHAR(100) — UNIQUE, login
phone  VARCHAR(15)  [NULL]
password_hash  VARCHAR(255)
account_status  ENUM — ACTIVE / LOCKED (FR-039)
created_at  DATETIME

**ADDRESS**  *—  A saved delivery address of a buyer (UC11). Multi-valued, so it has its own table (1NF).*
address_id  INT  [PK]
buyer_id  INT  [FK] — → BUYER
recipient_name  VARCHAR(100)
phone  VARCHAR(15)
street  VARCHAR(255) — House number, street
ward  VARCHAR(100)
province  VARCHAR(100)
is_default  BOOLEAN

**SELLER**  *—  An independent shop: its login, the profile as last approved, and the current selling right (UC01, UC18).*
seller_id  INT  [PK]
shop_name  VARCHAR(100) — UNIQUE
email  VARCHAR(100) — UNIQUE, login
password_hash  VARCHAR(255)
phone  VARCHAR(15)
legal_name  VARCHAR(150)  [NULL] — Copied from the last APPROVED application; NULL before the first approval
tax_code  VARCHAR(20)  [NULL] — UNIQUE. As above
business_type  ENUM  [NULL] — HOUSEHOLD / ENTERPRISE. As above
representative_name  VARCHAR(100)  [NULL] — As above
pickup_address  VARCHAR(255) — Where the delivery partner collects goods (F13 fee quote)
selling_status  ENUM — PENDING / ACTIVE / TEMP_SUSPENDED / SUSPENDED / REJECTED
registered_at  DATETIME

**SELLER_APPLICATION**  *—  One submitted round of the seller profile: what the moderator reviews and decides on (UC01, AD06, DFD 1.2–1.3). A resubmission after "request more" is a new round.*
application_id  INT  [PK]
seller_id  INT  [FK] — → SELLER. UNIQUE (seller_id, round_no)
round_no  INT — 1, 2, 3 ... per seller
legal_name  VARCHAR(150) — As submitted in this round
tax_code  VARCHAR(20)
business_type  ENUM — HOUSEHOLD / ENTERPRISE; decides the mandatory seller documents
business_address  VARCHAR(255)
representative_name  VARCHAR(100)
representative_id_no  VARCHAR(20) — ID card number of the representative
attp_exempt_basis  VARCHAR(255)  [NULL] — Legal basis when exempt from the food-safety certificate
status  ENUM — PENDING / NEED_MORE / APPROVED / REJECTED / SUPERSEDED
submitted_at  DATETIME

**SELLER_SCOPE**  *—  Associative entity resolving SELLER_APPLICATION M:N CATEGORY: the category licence a seller applies for in a round and whether the moderator granted it, as with Shopee's category licence for conditional categories. A seller may list products only in GRANTED categories ("cấp quyền bán trong phạm vi đã xác minh", CHỌN LỌC tab, slide 27).*
application_id  INT  [PK/FK] — → SELLER_APPLICATION
category_id  INT  [PK/FK] — → CATEGORY
scope_status  ENUM — REQUESTED / GRANTED / REFUSED

**SELLER_DECISION**  *—  Every decision on a seller: approve, request more, reject (UC01), automatic temporary suspension, suspension, restoration (UC18). The history behind SELLER.selling_status.*
decision_id  INT  [PK]
seller_id  INT  [FK] — → SELLER
application_id  INT  [FK · NULL] — → SELLER_APPLICATION. Required for APPROVE / REQUEST_MORE / REJECT
staff_id  INT  [FK · NULL] — → STAFF. NULL only for AUTO_SUSPEND (SYSTEM)
trigger_document_id  INT  [FK · NULL] — → DOCUMENT whose expiry caused AUTO_SUSPEND
decision_type  ENUM — APPROVE / REQUEST_MORE / REJECT / AUTO_SUSPEND / SUSPEND / RESTORE
reason  VARCHAR(500) — Reason is mandatory
valid_until  DATE  [NULL] — Set on APPROVE: the earliest expiry among mandatory documents
decided_at  DATETIME

**DOCUMENT_TYPE**  *—  A kind of document the marketplace accepts (business licence, food-safety certificate, self-declaration, Halal, FSSC 22000 ...). Configurable (NFR-010).*
doc_type_id  INT  [PK]
type_name  VARCHAR(100) — UNIQUE
applies_to  ENUM — SELLER / PRODUCT
seller_requirement  ENUM — For SELLER types: NONE / ALL / HOUSEHOLD / ENTERPRISE, i.e. which sellers must hold it
has_expiry  BOOLEAN — Whether an expiry date is required
updated_at  DATETIME — Concurrency check in UC17

**CATEGORY**  *—  Product category within the shelf-stable scope: seasonings and sauces, instant foods, canned foods, dried plant protein, beverages, cakes and snacks.*
category_id  INT  [PK]
category_name  VARCHAR(100) — UNIQUE

**REQUIRED_DOCUMENT**  *—  Associative entity resolving CATEGORY M:N DOCUMENT_TYPE: the product review criteria the administrator edits in UC17.*
category_id  INT  [PK/FK] — → CATEGORY
doc_type_id  INT  [PK/FK] — → DOCUMENT_TYPE
is_mandatory  BOOLEAN — Mandatory or only recommended
updated_at  DATETIME — Concurrency check in UC17

**DOCUMENT**  *—  One uploaded document, owned by a seller. Seller documents are first submitted with an application round; product documents are linked to versions through VERSION_DOCUMENT and can be reused.*
document_id  INT  [PK]
seller_id  INT  [FK] — → SELLER (owner)
doc_type_id  INT  [FK] — → DOCUMENT_TYPE
application_id  INT  [FK · NULL] — → SELLER_APPLICATION round it was first submitted with. NULL for product documents
document_no  VARCHAR(50)  [NULL]
issuer  VARCHAR(150) — Issuing body
issue_date  DATE
expiry_date  DATE  [NULL] — Required when the type has_expiry
review_due_date  DATE  [NULL] — Stored separately from expiry (YC-02)
file_url  VARCHAR(255)
check_status  ENUM — UNCHECKED / VALID / INVALID / EXPIRED
checked_by  INT  [FK · NULL] — → STAFF. NULL until checked
checked_at  DATETIME  [NULL]
verify_source  VARCHAR(255)  [NULL] — Public register the moderator looked up, e.g. the food-safety portal
uploaded_at  DATETIME

**PRODUCT**  *—  The stable identity of one sellable item (one pack size) of a shop. Content that needs approval lives in PRODUCT_VERSION.*
product_id  INT  [PK]
seller_id  INT  [FK] — → SELLER
category_id  INT  [FK] — → CATEGORY. Must be GRANTED in the seller's current scope
current_price  DECIMAL(12,0) — VND, > 0. Price changes do not need re-review (UC04)
seller_hidden  BOOLEAN — Hidden by the seller; the seller can show it again
staff_hidden  BOOLEAN — TRUE while an APPLIED HIDE_PRODUCT measure is not lifted; only MEASURE changes it
created_at  DATETIME

**PRODUCT_VERSION**  *—  One submitted version of the product file: label content, ingredients, diet type and current review status (UC02).*
version_id  INT  [PK]
product_id  INT  [FK] — → PRODUCT. UNIQUE (product_id, version_no)
version_no  INT — 1, 2, 3 ... per product
product_name  VARCHAR(150)
brand  VARCHAR(100)  [NULL]
manufacturer  VARCHAR(150) — Manufacturer or responsible organisation printed on the label
origin  VARCHAR(100) — Country of origin
barcode  VARCHAR(20)  [NULL] — Optional EAN/UPC
pack_size  VARCHAR(50) — e.g. 250 g
ingredients_text  TEXT — As declared by the seller
warnings_text  VARCHAR(500)  [NULL] — Allergen and "may contain" warnings as printed
storage_instructions  VARCHAR(255)
diet_type  ENUM — VEGAN / VEGETARIAN
conflict_flag  BOOLEAN — Declaration ≠ label (from OCR)
review_status  ENUM — DRAFT / PENDING / NEED_MORE / APPROVED / REJECTED / SUPERSEDED
submitted_at  DATETIME  [NULL] — NULL while DRAFT

**VERSION_IMAGE**  *—  One label photo of a version: front, ingredient panel, barcode (Tab 9, UC02). Multi-valued, so it has its own table.*
image_id  INT  [PK]
version_id  INT  [FK] — → PRODUCT_VERSION
face  ENUM — FRONT / INGREDIENTS / BARCODE / OTHER
file_url  VARCHAR(255)
ocr_text  TEXT  [NULL] — Full text read from this photo; a hint for the moderator, never a decision
image_vector  VARBINARY(2048)  [NULL] — Feature vector from a pre-trained image model (e.g. CLIP) for image search (Tab 9, DFD 3.2, R32). NULL until computed
uploaded_at  DATETIME

**OCR_FIELD**  *—  One value read by OCR or the barcode reader from one label photo, with the region it came from, so the moderator can open the original area (Tab 9; DFD 2.2, I22). A photo yields several values, so they have their own table.*
field_id  BIGINT  [PK]
image_id  INT  [FK] — → VERSION_IMAGE
field_name  ENUM — NAME / BRAND / PACK_SIZE / INGREDIENTS / WARNING / VEGAN_CLAIM / BARCODE
read_value  TEXT  [NULL] — NULL when the field could not be read
read_status  ENUM — READ / UNREADABLE (kept as "unknown", never guessed)
confidence  DECIMAL(4,3)  [NULL] — Reader confidence 0–1
box_x  INT  [NULL] — Left edge of the region in pixels; NULL for a barcode-only read
box_y  INT  [NULL]
box_w  INT  [NULL]
box_h  INT  [NULL]

**VERSION_DECISION**  *—  One review round on one version: approve, request more or reject, with the moderator and reason (UC02, AD01).*
decision_id  INT  [PK]
version_id  INT  [FK] — → PRODUCT_VERSION
staff_id  INT  [FK] — → STAFF (moderator)
decision_type  ENUM — APPROVE / REQUEST_MORE / REJECT
reason  VARCHAR(500)
decided_at  DATETIME

**VERSION_DOCUMENT**  *—  Associative entity resolving PRODUCT_VERSION M:N DOCUMENT: which documents prove a version. One certificate can prove many versions.*
version_id  INT  [PK/FK] — → PRODUCT_VERSION
document_id  INT  [PK/FK] — → DOCUMENT (applies_to = PRODUCT)
linked_at  DATETIME

**AVOID_ITEM**  *—  One ingredient a buyer may want to avoid (egg, milk, honey, onion, garlic, peanut ...). The administrator maintains the list (UC17).*
avoid_item_id  INT  [PK]
item_name  VARCHAR(50) — UNIQUE, e.g. Egg, Garlic
is_animal_product  BOOLEAN — TRUE for egg, milk, honey: used by Vegan mode
is_mandatory  BOOLEAN — TRUE = every version must declare it before submission
is_active  BOOLEAN — Inactive items are hidden from the filter

**VERSION_AVOID_STATUS**  *—  Associative entity resolving PRODUCT_VERSION M:N AVOID_ITEM: whether one version contains one item to avoid (UC02, UC03).*
version_id  INT  [PK/FK] — → PRODUCT_VERSION
avoid_item_id  INT  [PK/FK] — → AVOID_ITEM
status  ENUM — PRESENT / MAY_CONTAIN / ABSENT / UNKNOWN, declared by the seller
label_conflict  BOOLEAN — OCR of the label contradicts the declaration

**BATCH**  *—  A lot of one product with its own expiry date and quantity (UC04). Available quantity is derived, not stored.*
batch_id  INT  [PK]
product_id  INT  [FK] — → PRODUCT. UNIQUE (product_id, batch_code)
batch_code  VARCHAR(50) — Printed lot code
expiry_date  DATE
quantity_on_hand  INT — ≥ 0, declared by the seller
is_locked  BOOLEAN — TRUE while an APPLIED LOCK_BATCH measure is not lifted
updated_at  DATETIME

**CART_ITEM**  *—  Associative entity resolving BUYER M:N PRODUCT: what is in the buyer's cart (UC12). Nothing is reserved yet.*
buyer_id  INT  [PK/FK] — → BUYER
product_id  INT  [PK/FK] — → PRODUCT
quantity  INT — > 0
price_at_add  DECIMAL(12,0) — Price shown when added; a different current_price asks the buyer to confirm again (YC-05)
added_at  DATETIME

**DELIVERY_QUOTE**  *—  One fee quote from the delivery partner for one shop's part of the cart and one address (UC12, UC05, DFD 4.1–4.2).*
quote_id  INT  [PK]
buyer_id  INT  [FK] — → BUYER
address_id  INT  [FK] — → ADDRESS
seller_id  INT  [FK] — → SELLER (pickup point)
cart_signature  VARCHAR(64) — Hash of the products and quantities quoted; a changed cart needs a new quote
request_ref  VARCHAR(64) — UNIQUE, made by the marketplace before sending
partner_ref  VARCHAR(64)  [NULL] — UNIQUE. NULL until the partner answers
fee  DECIMAL(12,0)  [NULL] — NULL until QUOTED
status  ENUM — AWAITING / QUOTED / FAILED / EXPIRED
requested_at  DATETIME
expires_at  DATETIME  [NULL]

**ORDER**  *—  One checkout by a buyer (UC05). Split into one SHOP_ORDER per shop. The delivery address is copied at the time of purchase.*
order_id  INT  [PK]
buyer_id  INT  [FK] — → BUYER
request_key  VARCHAR(64) — UNIQUE. A resubmitted request returns the same order
ship_name  VARCHAR(100) — Snapshot
ship_phone  VARCHAR(15) — Snapshot
ship_address  VARCHAR(255) — Snapshot of the full address
payment_method  ENUM — ONLINE / COD, chosen at checkout. COD is collected by the delivery partner on delivery
placed_at  DATETIME

**SHOP_ORDER**  *—  The part of an order that one shop fulfils, with its own code, quote, status and cancellation (UC05, UC07, UC13).*
shop_order_id  INT  [PK] — Shown to users as the order code
order_id  INT  [FK] — → ORDER. UNIQUE (order_id, seller_id)
seller_id  INT  [FK] — → SELLER
quote_id  INT  [FK] — → DELIVERY_QUOTE. UNIQUE; the fee charged is that quote's fee
status  ENUM — PLACED / ACCEPTED / REJECTED / SHIPPING / DELIVERED / COMPLETED / CANCEL_PENDING / CANCELLED
reject_reason  VARCHAR(255)  [NULL] — Required when REJECTED
cancelled_by  ENUM  [NULL] — BUYER / SELLER / SYSTEM / STAFF. Required when CANCELLED (FR-038)
cancel_reason  VARCHAR(255)  [NULL] — Required when CANCELLED
status_updated_at  DATETIME

**ORDER_LINE**  *—  One product version bought in one shop order, with the price at the time of purchase.*
line_id  INT  [PK]
shop_order_id  INT  [FK] — → SHOP_ORDER. UNIQUE (shop_order_id, version_id)
version_id  INT  [FK] — → PRODUCT_VERSION approved at purchase; gives the product
quantity  INT — > 0
unit_price  DECIMAL(12,0) — Price at purchase

**STOCK_RESERVATION**  *—  Associative entity resolving ORDER_LINE M:N BATCH: how much of a line is held from each batch (DFD D8, W48). Released or fulfilled exactly once.*
line_id  INT  [PK/FK] — → ORDER_LINE
batch_id  INT  [PK/FK] — → BATCH of the same product
quantity  INT — > 0
status  ENUM — RESERVED / RELEASED / FULFILLED
reserved_at  DATETIME
closed_at  DATETIME  [NULL] — When released or fulfilled

**PAYMENT_TXN**  *—  One money movement through the payment gateway: a charge (UC06) or a refund transfer (UC15).*
txn_id  INT  [PK]
order_id  INT  [FK] — → ORDER
refund_id  INT  [FK · NULL] — → REFUND. Required when txn_type = REFUND
txn_type  ENUM — CHARGE / REFUND
request_ref  VARCHAR(64) — UNIQUE idempotency key, saved before the request is sent (DFD 5.1, W54a)
gateway_ref  VARCHAR(64)  [NULL] — UNIQUE. NULL until the gateway answers; a duplicate answer is recorded once
amount  DECIMAL(12,0) — > 0
send_status  ENUM — NOT_SENT / SENT / SEND_FAILED
result_status  ENUM — PENDING / SUCCESS / FAILED / NEEDS_CHECK
is_simulated  BOOLEAN — Demo data is labelled
requested_at  DATETIME
confirmed_at  DATETIME  [NULL] — When the gateway result was matched

**SHIPMENT**  *—  A waybill request to the delivery partner for one shop order (UC07). A cancelled or failed waybill can be followed by a new one.*
shipment_id  INT  [PK]
shop_order_id  INT  [FK] — → SHOP_ORDER
request_ref  VARCHAR(64) — UNIQUE idempotency key, saved before sending
waybill_code  VARCHAR(50)  [NULL] — UNIQUE. NULL until the partner confirms
partner_name  VARCHAR(100)
send_status  ENUM — NOT_SENT / SENT / SEND_FAILED
promised_at  DATETIME  [NULL] — Promised delivery time, for the on-time KPI
status  ENUM — REQUESTED / CREATED / IN_TRANSIT / DELIVERED / FAILED / CANCEL_REQUESTED / CANCELLED
created_at  DATETIME

**SHIPMENT_EVENT**  *—  One delivery milestone with its time and source (UC07, UC08). The actual delivery time is the DELIVERED event.*
event_id  INT  [PK]
shipment_id  INT  [FK] — → SHIPMENT
milestone  ENUM — PICKED_UP / IN_TRANSIT / DELIVERED / FAILED / CANCELLED
event_time  DATETIME — Time reported by the source
source  ENUM — PARTNER / SELLER (entered manually) / SIMULATED (demo)
recorded_at  DATETIME

**PRODUCT_REVIEW**  *—  A rating by a buyer for a product they bought in a completed order (UC14).*
review_id  INT  [PK]
line_id  INT  [FK] — → ORDER_LINE. UNIQUE: one review per line
rating  TINYINT — 1–5
comment  VARCHAR(1000)  [NULL]
is_visible  BOOLEAN
created_at  DATETIME

**COMPLAINT**  *—  A complaint case raised by the buyer on a shop order, optionally about one order line (UC09, UC16).*
complaint_id  INT  [PK]
shop_order_id  INT  [FK] — → SHOP_ORDER
line_id  INT  [FK · NULL] — → ORDER_LINE of the same shop order; gives the version and batches
tracking_code  VARCHAR(20) — UNIQUE, given to the buyer
issue_type  ENUM — WRONG_DESCRIPTION / INGREDIENT / DAMAGED / NOT_RECEIVED / OTHER
description  VARCHAR(1000)
status  ENUM — OPEN / NEED_EVIDENCE / AWAITING_SELLER / ESCALATED / RESOLVED / CLOSED
assigned_to  INT  [FK · NULL] — → STAFF (support). NULL until assigned
seller_explanation  VARCHAR(1000)  [NULL] — Filled when the seller is asked
verification  ENUM — UNVERIFIED / CONFIRMED / NOT_CONFIRMED. Default UNVERIFIED
resolution  VARCHAR(1000)  [NULL]
submitted_at  DATETIME
resolved_at  DATETIME  [NULL]

**COMPLAINT_EVIDENCE**  *—  One evidence file attached to a complaint (photo, video, document). Multi-valued, so it has its own table.*
evidence_id  INT  [PK]
complaint_id  INT  [FK] — → COMPLAINT
file_url  VARCHAR(255)
submitted_by  ENUM — BUYER / SELLER / STAFF
uploaded_at  DATETIME

**MEASURE**  *—  One restriction on a product or batch: hide product or lock batch (UC16, AD09). Keeps who proposed it, who decided, and when it was lifted.*
measure_id  INT  [PK]
complaint_id  INT  [FK · NULL] — → COMPLAINT that gave the evidence. NULL for a proactive measure
action  ENUM — HIDE_PRODUCT / LOCK_BATCH
product_id  INT  [FK · NULL] — → PRODUCT. Required for HIDE_PRODUCT
batch_id  INT  [FK · NULL] — → BATCH. Required for LOCK_BATCH
proposed_by  INT  [FK] — → STAFF (support staff)
decided_by  INT  [FK · NULL] — → STAFF. Same person within their authority, the administrator when escalated
status  ENUM — PROPOSED / ESCALATED / APPLIED / REJECTED / LIFTED
reason  VARCHAR(500)
proposed_at  DATETIME
decided_at  DATETIME  [NULL]
lifted_at  DATETIME  [NULL]

**REFUND**  *—  A refund case for one shop order: the decision to refund, separate from the money actually returned (PAYMENT_TXN).*
refund_id  INT  [PK]
shop_order_id  INT  [FK] — → SHOP_ORDER
complaint_id  INT  [FK · NULL] — → COMPLAINT. NULL when opened by a cancellation or a late payment
amount  DECIMAL(12,0) — ≤ amount collected − already refunded
reason  VARCHAR(255)
status  ENUM — UNDER_REVIEW / ESCALATED / APPROVED / REJECTED / COMPLETED / FAILED
decided_by  INT  [FK · NULL] — → STAFF. NULL while under review
opened_at  DATETIME
decided_at  DATETIME  [NULL]

**STAFF**  *—  An internal user of the operator: moderator, support staff or administrator.*
staff_id  INT  [PK]
full_name  VARCHAR(100)
email  VARCHAR(100) — UNIQUE, login
password_hash  VARCHAR(255) — Never plain text (NFR-005)
is_active  BOOLEAN

**STAFF_ROLE**  *—  Associative entity resolving STAFF M:N ROLE: one person may hold more than one role (In/Out Scope tab).*
staff_id  INT  [PK/FK] — → STAFF
role_id  INT  [PK/FK] — → ROLE
assigned_at  DATETIME

**ROLE**  *—  A staff role (Moderator, Support staff, Administrator). UC17 grants or revokes permissions per role.*
role_id  INT  [PK] — Surrogate key
role_name  VARCHAR(30) — UNIQUE. Moderator / Support / Administrator
description  VARCHAR(255)  [NULL]

**PERMISSION**  *—  One action that can be granted, e.g. "approve product version", "lock batch", "approve refund", "view reports".*
permission_id  INT  [PK]
permission_code  VARCHAR(50) — UNIQUE, e.g. REFUND_APPROVE
description  VARCHAR(255)  [NULL]

**ROLE_PERMISSION**  *—  Associative entity resolving ROLE M:N PERMISSION, with the authority limit of that grant (UC16, UC17).*
role_id  INT  [PK/FK] — → ROLE
permission_id  INT  [PK/FK] — → PERMISSION
max_amount  DECIMAL(12,0)  [NULL] — Authority limit in VND, e.g. the largest refund support staff may approve. NULL = no limit
updated_at  DATETIME — UC17 saves only if this is unchanged since the administrator opened it

**AUDIT_LOG**  *—  Append-only history of who changed what, when and why (FR-040, NFR-007). The actor is a real foreign key (at most one of buyer_id, seller_id, staff_id, matching actor_type); the changed record can be in any of the 39 tables, so it is named by entity_name + entity_id instead of a foreign key.*
log_id  BIGINT  [PK]
actor_type  ENUM — BUYER / SELLER / STAFF / SYSTEM / PARTNER
buyer_id  INT  [FK · NULL] — → BUYER. Set only when actor_type = BUYER
seller_id  INT  [FK · NULL] — → SELLER. Set only when actor_type = SELLER
staff_id  INT  [FK · NULL] — → STAFF. Set only when actor_type = STAFF; all three NULL for SYSTEM / PARTNER
entity_name  VARCHAR(50) — e.g. PRODUCT_VERSION
entity_id  VARCHAR(50)
action  VARCHAR(50) — e.g. APPROVE, LOCK, PRICE_CHANGE
old_value  TEXT  [NULL]
new_value  TEXT  [NULL]
reason  VARCHAR(500)  [NULL]
logged_at  DATETIME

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

### **10. Extensions after design (v3.4)**

The 39 entities above are the design as handed in. Two additions came later with the backend-fix-v2 branch. The owner accepted them on 2026-12-22 as extensions, so they are listed here and §4–§8 stay as they were. `docs/schema.sql` creates them in its own "Extensions after design (v3.4)" section; existing databases get them from `db/migrations/001_backend_fix_fulfillment_and_blog.sql` and `002_shop_order_fulfillment.sql`.

  - **SHOP_ORDER.fulfillment_type** (DELIVERY | PICKUP, default DELIVERY), chosen per shop at checkout (migration 002). **ORDER.fulfillment_type** (DELIVERY | PICKUP | MIXED) is a derived summary of its shop orders: controlled redundancy kept for backward compatibility. It is written once, in the transaction that creates the shop orders, and never updated, so it cannot disagree with them; a test checks that it always equals their summary. This is the one deliberate exception to 3NF in the schema. PICKUP means the buyer collects the goods at the shop's ship-from address (SELLER.pickup_address). There is no new status and no new table. The pickup code is the PICKUP quote's partner_ref (`PICKUP-…`, DELIVERY_QUOTE), shown only to the buyer. The seller enters it to move the shop order ACCEPTED → DELIVERED. A PICKUP shop order never has a SHIPMENT; a DELIVERY shop order of the same order ships as usual.
  - **BLOG_POST** (post_id PK, slug UNIQUE, title, summary, content, category, cover_image_url, author_staff_id → STAFF, status DRAFT | PUBLISHED | ARCHIVED, published_at, created_at, updated_at). Vegetarian food articles and guides. The public sees PUBLISHED posts only. Writing needs the new permission BLOG_MANAGE (Moderator, Administrator). Relationship: STAFF 1 — 0..n BLOG_POST (author, optional).

