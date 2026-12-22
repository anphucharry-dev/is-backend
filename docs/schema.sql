-- Vegetarian food marketplace: MySQL 8.0 schema (InnoDB, utf8mb4)
-- GENERATED from the verified ERD model v3.3 (39 tables, 289 columns, 63 FKs). Do not edit by hand.
-- Logical entity ORDER is created as table `orders` (ORDER is a reserved word).
-- Needs MySQL 8.0.16 or later (CHECK constraints are enforced from 8.0.16).
-- Run in MySQL Workbench (File > Open SQL Script > Execute all) or: mysql -u root -p < schema_mysql.sql

CREATE DATABASE IF NOT EXISTS is_backend CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE is_backend;

-- ROLE: A staff role (Moderator, Support staff, Administrator). UC17 grants or revokes permissions per role.
CREATE TABLE role (
  role_id INT NOT NULL AUTO_INCREMENT COMMENT 'Surrogate key',
  role_name VARCHAR(30) NOT NULL UNIQUE COMMENT 'UNIQUE. Moderator / Support / Administrator',
  description VARCHAR(255),
  PRIMARY KEY (role_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A staff role (Moderator, Support staff, Administrator). UC17 grants or revokes permissions per role.';

-- PERMISSION: One action that can be granted, e.g. "approve product version", "lock batch", "approve refund", "view reports".
CREATE TABLE permission (
  permission_id INT NOT NULL AUTO_INCREMENT,
  permission_code VARCHAR(50) NOT NULL UNIQUE COMMENT 'UNIQUE, e.g. REFUND_APPROVE',
  description VARCHAR(255),
  PRIMARY KEY (permission_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One action that can be granted, e.g. "approve product version", "lock batch", "approve refund", "view reports".';

-- ROLE_PERMISSION: Associative entity resolving ROLE M:N PERMISSION, with the authority limit of that grant (UC16, UC17).
CREATE TABLE role_permission (
  role_id INT NOT NULL COMMENT '→ ROLE',
  permission_id INT NOT NULL COMMENT '→ PERMISSION',
  max_amount DECIMAL(12,0) COMMENT 'Authority limit in VND, e.g. the largest refund support staff may approve. NULL = no limit',
  updated_at DATETIME NOT NULL COMMENT 'UC17 saves only if this is unchanged since the administrator opened it',
  PRIMARY KEY (role_id, permission_id),
  FOREIGN KEY (role_id) REFERENCES role (role_id),
  FOREIGN KEY (permission_id) REFERENCES permission (permission_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving ROLE M:N PERMISSION, with the authority limit of that grant (UC16, UC17).';

-- STAFF: An internal user of the operator: moderator, support staff or administrator.
CREATE TABLE staff (
  staff_id INT NOT NULL AUTO_INCREMENT,
  full_name VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE COMMENT 'UNIQUE, login',
  password_hash VARCHAR(255) NOT NULL COMMENT 'Never plain text (NFR-005)',
  is_active BOOLEAN NOT NULL,
  PRIMARY KEY (staff_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='An internal user of the operator: moderator, support staff or administrator.';

-- STAFF_ROLE: Associative entity resolving STAFF M:N ROLE: one person may hold more than one role (In/Out Scope tab).
CREATE TABLE staff_role (
  staff_id INT NOT NULL COMMENT '→ STAFF',
  role_id INT NOT NULL COMMENT '→ ROLE',
  assigned_at DATETIME NOT NULL,
  PRIMARY KEY (staff_id, role_id),
  FOREIGN KEY (staff_id) REFERENCES staff (staff_id),
  FOREIGN KEY (role_id) REFERENCES role (role_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving STAFF M:N ROLE: one person may hold more than one role (In/Out Scope tab).';

-- BUYER: A customer account (UC11).
CREATE TABLE buyer (
  buyer_id INT NOT NULL AUTO_INCREMENT,
  full_name VARCHAR(100) NOT NULL,
  email VARCHAR(100) NOT NULL UNIQUE COMMENT 'UNIQUE, login',
  phone VARCHAR(15),
  password_hash VARCHAR(255) NOT NULL,
  account_status ENUM('ACTIVE', 'LOCKED') NOT NULL COMMENT 'ACTIVE / LOCKED (FR-039)',
  created_at DATETIME NOT NULL,
  PRIMARY KEY (buyer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A customer account (UC11).';

-- ADDRESS: A saved delivery address of a buyer (UC11). Multi-valued, so it has its own table (1NF).
CREATE TABLE address (
  address_id INT NOT NULL AUTO_INCREMENT,
  buyer_id INT NOT NULL COMMENT '→ BUYER',
  recipient_name VARCHAR(100) NOT NULL,
  phone VARCHAR(15) NOT NULL,
  street VARCHAR(255) NOT NULL COMMENT 'House number, street',
  ward VARCHAR(100) NOT NULL,
  province VARCHAR(100) NOT NULL,
  is_default BOOLEAN NOT NULL,
  PRIMARY KEY (address_id),
  FOREIGN KEY (buyer_id) REFERENCES buyer (buyer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A saved delivery address of a buyer (UC11). Multi-valued, so it has its own table (1NF).';

-- SELLER: An independent shop: its login, the profile as last approved, and the current selling right (UC01, UC18).
CREATE TABLE seller (
  seller_id INT NOT NULL AUTO_INCREMENT,
  shop_name VARCHAR(100) NOT NULL UNIQUE COMMENT 'UNIQUE',
  email VARCHAR(100) NOT NULL UNIQUE COMMENT 'UNIQUE, login',
  password_hash VARCHAR(255) NOT NULL,
  phone VARCHAR(15) NOT NULL,
  legal_name VARCHAR(150) COMMENT 'Copied from the last APPROVED application; NULL before the first approval',
  tax_code VARCHAR(20) UNIQUE COMMENT 'UNIQUE. As above',
  business_type ENUM('HOUSEHOLD', 'ENTERPRISE') COMMENT 'HOUSEHOLD / ENTERPRISE. As above',
  representative_name VARCHAR(100) COMMENT 'As above',
  pickup_address VARCHAR(255) NOT NULL COMMENT 'Where the delivery partner collects goods (F13 fee quote)',
  selling_status ENUM('PENDING', 'ACTIVE', 'TEMP_SUSPENDED', 'SUSPENDED', 'REJECTED') NOT NULL COMMENT 'PENDING / ACTIVE / TEMP_SUSPENDED / SUSPENDED / REJECTED',
  registered_at DATETIME NOT NULL,
  PRIMARY KEY (seller_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='An independent shop: its login, the profile as last approved, and the current selling right (UC01, UC18).';

-- SELLER_APPLICATION: One submitted round of the seller profile: what the moderator reviews and decides on (UC01, AD06, DFD 1.2–1.3). A resubmission after "request more" is a new round.
CREATE TABLE seller_application (
  application_id INT NOT NULL AUTO_INCREMENT,
  seller_id INT NOT NULL COMMENT '→ SELLER. UNIQUE (seller_id, round_no)',
  round_no INT NOT NULL COMMENT '1, 2, 3 ... per seller',
  legal_name VARCHAR(150) NOT NULL COMMENT 'As submitted in this round',
  tax_code VARCHAR(20) NOT NULL,
  business_type ENUM('HOUSEHOLD', 'ENTERPRISE') NOT NULL COMMENT 'HOUSEHOLD / ENTERPRISE; decides the mandatory seller documents',
  business_address VARCHAR(255) NOT NULL,
  representative_name VARCHAR(100) NOT NULL,
  representative_id_no VARCHAR(20) NOT NULL COMMENT 'ID card number of the representative',
  attp_exempt_basis VARCHAR(255) COMMENT 'Legal basis when exempt from the food-safety certificate',
  status ENUM('PENDING', 'NEED_MORE', 'APPROVED', 'REJECTED', 'SUPERSEDED') NOT NULL COMMENT 'PENDING / NEED_MORE / APPROVED / REJECTED / SUPERSEDED',
  submitted_at DATETIME NOT NULL,
  PRIMARY KEY (application_id),
  UNIQUE (seller_id, round_no),
  FOREIGN KEY (seller_id) REFERENCES seller (seller_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One submitted round of the seller profile: what the moderator reviews and decides on (UC01, AD06, DFD 1.2–1.3). A resubmission after "request more" is a new round.';

-- CATEGORY: Product category within the shelf-stable scope: seasonings and sauces, instant foods, canned foods, dried plant protein, beverages, cakes and snacks.
CREATE TABLE category (
  category_id INT NOT NULL AUTO_INCREMENT,
  category_name VARCHAR(100) NOT NULL UNIQUE COMMENT 'UNIQUE',
  PRIMARY KEY (category_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Product category within the shelf-stable scope: seasonings and sauces, instant foods, canned foods, dried plant protein, beverages, cakes and snacks.';

-- SELLER_SCOPE: Associative entity resolving SELLER_APPLICATION M:N CATEGORY: the category licence a seller applies for in a round and whether the moderator granted it, as with Shopee's category licence for conditional categories. A seller may list products only in GRANTED categories ("cấp quyền bán trong phạm vi đã xác minh", CHỌN LỌC tab, slide 27).
CREATE TABLE seller_scope (
  application_id INT NOT NULL COMMENT '→ SELLER_APPLICATION',
  category_id INT NOT NULL COMMENT '→ CATEGORY',
  scope_status ENUM('REQUESTED', 'GRANTED', 'REFUSED') NOT NULL COMMENT 'REQUESTED / GRANTED / REFUSED',
  PRIMARY KEY (application_id, category_id),
  FOREIGN KEY (application_id) REFERENCES seller_application (application_id),
  FOREIGN KEY (category_id) REFERENCES category (category_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving SELLER_APPLICATION M:N CATEGORY: the category licence a seller applies for in a round and whether the moderator granted it, as with Shopee''s category licence for conditional categories. A seller may list products only in GRANTED categories ("cấp quyền bán trong phạm vi đã xác minh", CHỌN LỌC tab, slide 27).';

-- DOCUMENT_TYPE: A kind of document the marketplace accepts (business licence, food-safety certificate, self-declaration, Halal, FSSC 22000 ...). Configurable (NFR-010).
CREATE TABLE document_type (
  doc_type_id INT NOT NULL AUTO_INCREMENT,
  type_name VARCHAR(100) NOT NULL UNIQUE COMMENT 'UNIQUE',
  applies_to ENUM('SELLER', 'PRODUCT') NOT NULL COMMENT 'SELLER / PRODUCT',
  seller_requirement ENUM('NONE', 'ALL', 'HOUSEHOLD', 'ENTERPRISE') NOT NULL COMMENT 'For SELLER types: NONE / ALL / HOUSEHOLD / ENTERPRISE, i.e. which sellers must hold it',
  has_expiry BOOLEAN NOT NULL COMMENT 'Whether an expiry date is required',
  updated_at DATETIME NOT NULL COMMENT 'Concurrency check in UC17',
  PRIMARY KEY (doc_type_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A kind of document the marketplace accepts (business licence, food-safety certificate, self-declaration, Halal, FSSC 22000 ...). Configurable (NFR-010).';

-- DOCUMENT: One uploaded document, owned by a seller. Seller documents are first submitted with an application round; product documents are linked to versions through VERSION_DOCUMENT and can be reused.
CREATE TABLE document (
  document_id INT NOT NULL AUTO_INCREMENT,
  seller_id INT NOT NULL COMMENT '→ SELLER (owner)',
  doc_type_id INT NOT NULL COMMENT '→ DOCUMENT_TYPE',
  application_id INT COMMENT '→ SELLER_APPLICATION round it was first submitted with. NULL for product documents',
  document_no VARCHAR(50),
  issuer VARCHAR(150) NOT NULL COMMENT 'Issuing body',
  issue_date DATE NOT NULL,
  expiry_date DATE COMMENT 'Required when the type has_expiry',
  review_due_date DATE COMMENT 'Stored separately from expiry (YC-02)',
  file_url VARCHAR(255) NOT NULL,
  check_status ENUM('UNCHECKED', 'VALID', 'INVALID', 'EXPIRED') NOT NULL COMMENT 'UNCHECKED / VALID / INVALID / EXPIRED',
  checked_by INT COMMENT '→ STAFF. NULL until checked',
  checked_at DATETIME,
  verify_source VARCHAR(255) COMMENT 'Public register the moderator looked up, e.g. the food-safety portal',
  uploaded_at DATETIME NOT NULL,
  PRIMARY KEY (document_id),
  FOREIGN KEY (seller_id) REFERENCES seller (seller_id),
  FOREIGN KEY (doc_type_id) REFERENCES document_type (doc_type_id),
  FOREIGN KEY (application_id) REFERENCES seller_application (application_id),
  FOREIGN KEY (checked_by) REFERENCES staff (staff_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One uploaded document, owned by a seller. Seller documents are first submitted with an application round; product documents are linked to versions through VERSION_DOCUMENT and can be reused.';

-- SELLER_DECISION: Every decision on a seller: approve, request more, reject (UC01), automatic temporary suspension, suspension, restoration (UC18). The history behind SELLER.selling_status.
CREATE TABLE seller_decision (
  decision_id INT NOT NULL AUTO_INCREMENT,
  seller_id INT NOT NULL COMMENT '→ SELLER',
  application_id INT COMMENT '→ SELLER_APPLICATION. Required for APPROVE / REQUEST_MORE / REJECT',
  staff_id INT COMMENT '→ STAFF. NULL only for AUTO_SUSPEND (SYSTEM)',
  trigger_document_id INT COMMENT '→ DOCUMENT whose expiry caused AUTO_SUSPEND',
  decision_type ENUM('APPROVE', 'REQUEST_MORE', 'REJECT', 'AUTO_SUSPEND', 'SUSPEND', 'RESTORE') NOT NULL COMMENT 'APPROVE / REQUEST_MORE / REJECT / AUTO_SUSPEND / SUSPEND / RESTORE',
  reason VARCHAR(500) NOT NULL COMMENT 'Reason is mandatory',
  valid_until DATE COMMENT 'Set on APPROVE: the earliest expiry among mandatory documents',
  decided_at DATETIME NOT NULL,
  PRIMARY KEY (decision_id),
  FOREIGN KEY (seller_id) REFERENCES seller (seller_id),
  FOREIGN KEY (application_id) REFERENCES seller_application (application_id),
  FOREIGN KEY (staff_id) REFERENCES staff (staff_id),
  FOREIGN KEY (trigger_document_id) REFERENCES document (document_id),
  CHECK (staff_id IS NOT NULL OR (decision_type = 'AUTO_SUSPEND' AND trigger_document_id IS NOT NULL)),
  CHECK (decision_type NOT IN ('APPROVE','REQUEST_MORE','REJECT') OR application_id IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Every decision on a seller: approve, request more, reject (UC01), automatic temporary suspension, suspension, restoration (UC18). The history behind SELLER.selling_status.';

-- REQUIRED_DOCUMENT: Associative entity resolving CATEGORY M:N DOCUMENT_TYPE: the product review criteria the administrator edits in UC17.
CREATE TABLE required_document (
  category_id INT NOT NULL COMMENT '→ CATEGORY',
  doc_type_id INT NOT NULL COMMENT '→ DOCUMENT_TYPE',
  is_mandatory BOOLEAN NOT NULL COMMENT 'Mandatory or only recommended',
  updated_at DATETIME NOT NULL COMMENT 'Concurrency check in UC17',
  PRIMARY KEY (category_id, doc_type_id),
  FOREIGN KEY (category_id) REFERENCES category (category_id),
  FOREIGN KEY (doc_type_id) REFERENCES document_type (doc_type_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving CATEGORY M:N DOCUMENT_TYPE: the product review criteria the administrator edits in UC17.';

-- PRODUCT: The stable identity of one sellable item (one pack size) of a shop. Content that needs approval lives in PRODUCT_VERSION.
CREATE TABLE product (
  product_id INT NOT NULL AUTO_INCREMENT,
  seller_id INT NOT NULL COMMENT '→ SELLER',
  category_id INT NOT NULL COMMENT '→ CATEGORY. Must be GRANTED in the seller''s current scope',
  current_price DECIMAL(12,0) NOT NULL COMMENT 'VND, > 0. Price changes do not need re-review (UC04)',
  seller_hidden BOOLEAN NOT NULL COMMENT 'Hidden by the seller; the seller can show it again',
  staff_hidden BOOLEAN NOT NULL COMMENT 'TRUE while an APPLIED HIDE_PRODUCT measure is not lifted; only MEASURE changes it',
  created_at DATETIME NOT NULL,
  PRIMARY KEY (product_id),
  FOREIGN KEY (seller_id) REFERENCES seller (seller_id),
  FOREIGN KEY (category_id) REFERENCES category (category_id),
  CHECK (current_price > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='The stable identity of one sellable item (one pack size) of a shop. Content that needs approval lives in PRODUCT_VERSION.';

-- PRODUCT_VERSION: One submitted version of the product file: label content, ingredients, diet type and current review status (UC02).
CREATE TABLE product_version (
  version_id INT NOT NULL AUTO_INCREMENT,
  product_id INT NOT NULL COMMENT '→ PRODUCT. UNIQUE (product_id, version_no)',
  version_no INT NOT NULL COMMENT '1, 2, 3 ... per product',
  product_name VARCHAR(150) NOT NULL,
  brand VARCHAR(100),
  manufacturer VARCHAR(150) NOT NULL COMMENT 'Manufacturer or responsible organisation printed on the label',
  origin VARCHAR(100) NOT NULL COMMENT 'Country of origin',
  barcode VARCHAR(20) COMMENT 'Optional EAN/UPC',
  pack_size VARCHAR(50) NOT NULL COMMENT 'e.g. 250 g',
  ingredients_text TEXT NOT NULL COMMENT 'As declared by the seller',
  warnings_text VARCHAR(500) COMMENT 'Allergen and "may contain" warnings as printed',
  storage_instructions VARCHAR(255) NOT NULL,
  diet_type ENUM('VEGAN', 'VEGETARIAN') NOT NULL COMMENT 'VEGAN / VEGETARIAN',
  conflict_flag BOOLEAN NOT NULL COMMENT 'Declaration ≠ label (from OCR)',
  review_status ENUM('DRAFT', 'PENDING', 'NEED_MORE', 'APPROVED', 'REJECTED', 'SUPERSEDED') NOT NULL COMMENT 'DRAFT / PENDING / NEED_MORE / APPROVED / REJECTED / SUPERSEDED',
  submitted_at DATETIME COMMENT 'NULL while DRAFT',
  PRIMARY KEY (version_id),
  UNIQUE (product_id, version_no),
  FOREIGN KEY (product_id) REFERENCES product (product_id),
  CHECK ((review_status = 'DRAFT') = (submitted_at IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One submitted version of the product file: label content, ingredients, diet type and current review status (UC02).';

-- VERSION_IMAGE: One label photo of a version: front, ingredient panel, barcode (Tab 9, UC02). Multi-valued, so it has its own table.
CREATE TABLE version_image (
  image_id INT NOT NULL AUTO_INCREMENT,
  version_id INT NOT NULL COMMENT '→ PRODUCT_VERSION',
  face ENUM('FRONT', 'INGREDIENTS', 'BARCODE', 'OTHER') NOT NULL COMMENT 'FRONT / INGREDIENTS / BARCODE / OTHER',
  file_url VARCHAR(255) NOT NULL,
  ocr_text TEXT COMMENT 'Full text read from this photo; a hint for the moderator, never a decision',
  image_vector VARBINARY(2048) COMMENT 'Feature vector from a pre-trained image model (e.g. CLIP) for image search (Tab 9, DFD 3.2, R32). NULL until computed',
  uploaded_at DATETIME NOT NULL,
  PRIMARY KEY (image_id),
  FOREIGN KEY (version_id) REFERENCES product_version (version_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One label photo of a version: front, ingredient panel, barcode (Tab 9, UC02). Multi-valued, so it has its own table.';

-- OCR_FIELD: One value read by OCR or the barcode reader from one label photo, with the region it came from, so the moderator can open the original area (Tab 9; DFD 2.2, I22). A photo yields several values, so they have their own table.
CREATE TABLE ocr_field (
  field_id BIGINT NOT NULL AUTO_INCREMENT,
  image_id INT NOT NULL COMMENT '→ VERSION_IMAGE',
  field_name ENUM('NAME', 'BRAND', 'PACK_SIZE', 'INGREDIENTS', 'WARNING', 'VEGAN_CLAIM', 'BARCODE') NOT NULL COMMENT 'NAME / BRAND / PACK_SIZE / INGREDIENTS / WARNING / VEGAN_CLAIM / BARCODE',
  read_value TEXT COMMENT 'NULL when the field could not be read',
  read_status ENUM('READ', 'UNREADABLE') NOT NULL COMMENT 'READ / UNREADABLE (kept as "unknown", never guessed)',
  confidence DECIMAL(4,3) COMMENT 'Reader confidence 0–1',
  box_x INT COMMENT 'Left edge of the region in pixels; NULL for a barcode-only read',
  box_y INT,
  box_w INT,
  box_h INT,
  PRIMARY KEY (field_id),
  FOREIGN KEY (image_id) REFERENCES version_image (image_id),
  CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One value read by OCR or the barcode reader from one label photo, with the region it came from, so the moderator can open the original area (Tab 9; DFD 2.2, I22). A photo yields several values, so they have their own table.';

-- VERSION_DECISION: One review round on one version: approve, request more or reject, with the moderator and reason (UC02, AD01).
CREATE TABLE version_decision (
  decision_id INT NOT NULL AUTO_INCREMENT,
  version_id INT NOT NULL COMMENT '→ PRODUCT_VERSION',
  staff_id INT NOT NULL COMMENT '→ STAFF (moderator)',
  decision_type ENUM('APPROVE', 'REQUEST_MORE', 'REJECT') NOT NULL COMMENT 'APPROVE / REQUEST_MORE / REJECT',
  reason VARCHAR(500) NOT NULL,
  decided_at DATETIME NOT NULL,
  PRIMARY KEY (decision_id),
  FOREIGN KEY (version_id) REFERENCES product_version (version_id),
  FOREIGN KEY (staff_id) REFERENCES staff (staff_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One review round on one version: approve, request more or reject, with the moderator and reason (UC02, AD01).';

-- VERSION_DOCUMENT: Associative entity resolving PRODUCT_VERSION M:N DOCUMENT: which documents prove a version. One certificate can prove many versions.
CREATE TABLE version_document (
  version_id INT NOT NULL COMMENT '→ PRODUCT_VERSION',
  document_id INT NOT NULL COMMENT '→ DOCUMENT (applies_to = PRODUCT)',
  linked_at DATETIME NOT NULL,
  PRIMARY KEY (version_id, document_id),
  FOREIGN KEY (version_id) REFERENCES product_version (version_id),
  FOREIGN KEY (document_id) REFERENCES document (document_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving PRODUCT_VERSION M:N DOCUMENT: which documents prove a version. One certificate can prove many versions.';

-- AVOID_ITEM: One ingredient a buyer may want to avoid (egg, milk, honey, onion, garlic, peanut ...). The administrator maintains the list (UC17).
CREATE TABLE avoid_item (
  avoid_item_id INT NOT NULL AUTO_INCREMENT,
  item_name VARCHAR(50) NOT NULL UNIQUE COMMENT 'UNIQUE, e.g. Egg, Garlic',
  is_animal_product BOOLEAN NOT NULL COMMENT 'TRUE for egg, milk, honey: used by Vegan mode',
  is_mandatory BOOLEAN NOT NULL COMMENT 'TRUE = every version must declare it before submission',
  is_active BOOLEAN NOT NULL COMMENT 'Inactive items are hidden from the filter',
  PRIMARY KEY (avoid_item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One ingredient a buyer may want to avoid (egg, milk, honey, onion, garlic, peanut ...). The administrator maintains the list (UC17).';

-- VERSION_AVOID_STATUS: Associative entity resolving PRODUCT_VERSION M:N AVOID_ITEM: whether one version contains one item to avoid (UC02, UC03).
CREATE TABLE version_avoid_status (
  version_id INT NOT NULL COMMENT '→ PRODUCT_VERSION',
  avoid_item_id INT NOT NULL COMMENT '→ AVOID_ITEM',
  status ENUM('PRESENT', 'MAY_CONTAIN', 'ABSENT', 'UNKNOWN') NOT NULL COMMENT 'PRESENT / MAY_CONTAIN / ABSENT / UNKNOWN, declared by the seller',
  label_conflict BOOLEAN NOT NULL COMMENT 'OCR of the label contradicts the declaration',
  PRIMARY KEY (version_id, avoid_item_id),
  FOREIGN KEY (version_id) REFERENCES product_version (version_id),
  FOREIGN KEY (avoid_item_id) REFERENCES avoid_item (avoid_item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving PRODUCT_VERSION M:N AVOID_ITEM: whether one version contains one item to avoid (UC02, UC03).';

-- BATCH: A lot of one product with its own expiry date and quantity (UC04). Available quantity is derived, not stored.
CREATE TABLE batch (
  batch_id INT NOT NULL AUTO_INCREMENT,
  product_id INT NOT NULL COMMENT '→ PRODUCT. UNIQUE (product_id, batch_code)',
  batch_code VARCHAR(50) NOT NULL COMMENT 'Printed lot code',
  expiry_date DATE NOT NULL,
  quantity_on_hand INT NOT NULL COMMENT '≥ 0, declared by the seller',
  is_locked BOOLEAN NOT NULL COMMENT 'TRUE while an APPLIED LOCK_BATCH measure is not lifted',
  updated_at DATETIME NOT NULL,
  PRIMARY KEY (batch_id),
  UNIQUE (product_id, batch_code),
  FOREIGN KEY (product_id) REFERENCES product (product_id),
  CHECK (quantity_on_hand >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A lot of one product with its own expiry date and quantity (UC04). Available quantity is derived, not stored.';

-- CART_ITEM: Associative entity resolving BUYER M:N PRODUCT: what is in the buyer's cart (UC12). Nothing is reserved yet.
CREATE TABLE cart_item (
  buyer_id INT NOT NULL COMMENT '→ BUYER',
  product_id INT NOT NULL COMMENT '→ PRODUCT',
  quantity INT NOT NULL COMMENT '> 0',
  price_at_add DECIMAL(12,0) NOT NULL COMMENT 'Price shown when added; a different current_price asks the buyer to confirm again (YC-05)',
  added_at DATETIME NOT NULL,
  PRIMARY KEY (buyer_id, product_id),
  FOREIGN KEY (buyer_id) REFERENCES buyer (buyer_id),
  FOREIGN KEY (product_id) REFERENCES product (product_id),
  CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving BUYER M:N PRODUCT: what is in the buyer''s cart (UC12). Nothing is reserved yet.';

-- DELIVERY_QUOTE: One fee quote from the delivery partner for one shop's part of the cart and one address (UC12, UC05, DFD 4.1–4.2).
CREATE TABLE delivery_quote (
  quote_id INT NOT NULL AUTO_INCREMENT,
  buyer_id INT NOT NULL COMMENT '→ BUYER',
  address_id INT NOT NULL COMMENT '→ ADDRESS',
  seller_id INT NOT NULL COMMENT '→ SELLER (pickup point)',
  cart_signature VARCHAR(64) NOT NULL COMMENT 'Hash of the products and quantities quoted; a changed cart needs a new quote',
  request_ref VARCHAR(64) NOT NULL UNIQUE COMMENT 'UNIQUE, made by the marketplace before sending',
  partner_ref VARCHAR(64) UNIQUE COMMENT 'UNIQUE. NULL until the partner answers',
  fee DECIMAL(12,0) COMMENT 'NULL until QUOTED',
  status ENUM('AWAITING', 'QUOTED', 'FAILED', 'EXPIRED') NOT NULL COMMENT 'AWAITING / QUOTED / FAILED / EXPIRED',
  requested_at DATETIME NOT NULL,
  expires_at DATETIME,
  PRIMARY KEY (quote_id),
  FOREIGN KEY (buyer_id) REFERENCES buyer (buyer_id),
  FOREIGN KEY (address_id) REFERENCES address (address_id),
  FOREIGN KEY (seller_id) REFERENCES seller (seller_id),
  CHECK (status <> 'QUOTED' OR fee IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One fee quote from the delivery partner for one shop''s part of the cart and one address (UC12, UC05, DFD 4.1–4.2).';

-- ORDER: One checkout by a buyer (UC05). Split into one SHOP_ORDER per shop. The delivery address is copied at the time of purchase.
CREATE TABLE orders (
  order_id INT NOT NULL AUTO_INCREMENT,
  buyer_id INT NOT NULL COMMENT '→ BUYER',
  request_key VARCHAR(64) NOT NULL UNIQUE COMMENT 'UNIQUE. A resubmitted request returns the same order',
  ship_name VARCHAR(100) NOT NULL COMMENT 'Snapshot',
  ship_phone VARCHAR(15) NOT NULL COMMENT 'Snapshot',
  ship_address VARCHAR(255) NOT NULL COMMENT 'Snapshot of the full address',
  payment_method ENUM('ONLINE', 'COD') NOT NULL COMMENT 'ONLINE / COD, chosen at checkout. COD is collected by the delivery partner on delivery',
  placed_at DATETIME NOT NULL,
  PRIMARY KEY (order_id),
  FOREIGN KEY (buyer_id) REFERENCES buyer (buyer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One checkout by a buyer (UC05). Split into one SHOP_ORDER per shop. The delivery address is copied at the time of purchase.';

-- SHOP_ORDER: The part of an order that one shop fulfils, with its own code, quote, status and cancellation (UC05, UC07, UC13).
CREATE TABLE shop_order (
  shop_order_id INT NOT NULL AUTO_INCREMENT COMMENT 'Shown to users as the order code',
  order_id INT NOT NULL COMMENT '→ ORDER. UNIQUE (order_id, seller_id)',
  seller_id INT NOT NULL COMMENT '→ SELLER',
  quote_id INT NOT NULL UNIQUE COMMENT '→ DELIVERY_QUOTE. UNIQUE; the fee charged is that quote''s fee',
  status ENUM('PLACED', 'ACCEPTED', 'REJECTED', 'SHIPPING', 'DELIVERED', 'COMPLETED', 'CANCEL_PENDING', 'CANCELLED') NOT NULL COMMENT 'PLACED / ACCEPTED / REJECTED / SHIPPING / DELIVERED / COMPLETED / CANCEL_PENDING / CANCELLED',
  reject_reason VARCHAR(255) COMMENT 'Required when REJECTED',
  cancelled_by ENUM('BUYER', 'SELLER', 'SYSTEM', 'STAFF') COMMENT 'BUYER / SELLER / SYSTEM / STAFF. Required when CANCELLED (FR-038)',
  cancel_reason VARCHAR(255) COMMENT 'Required when CANCELLED',
  status_updated_at DATETIME NOT NULL,
  PRIMARY KEY (shop_order_id),
  UNIQUE (order_id, seller_id),
  FOREIGN KEY (order_id) REFERENCES orders (order_id),
  FOREIGN KEY (seller_id) REFERENCES seller (seller_id),
  FOREIGN KEY (quote_id) REFERENCES delivery_quote (quote_id),
  CHECK (status <> 'REJECTED' OR reject_reason IS NOT NULL),
  CHECK (status <> 'CANCELLED' OR (cancelled_by IS NOT NULL AND cancel_reason IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='The part of an order that one shop fulfils, with its own code, quote, status and cancellation (UC05, UC07, UC13).';

-- ORDER_LINE: One product version bought in one shop order, with the price at the time of purchase.
CREATE TABLE order_line (
  line_id INT NOT NULL AUTO_INCREMENT,
  shop_order_id INT NOT NULL COMMENT '→ SHOP_ORDER. UNIQUE (shop_order_id, version_id)',
  version_id INT NOT NULL COMMENT '→ PRODUCT_VERSION approved at purchase; gives the product',
  quantity INT NOT NULL COMMENT '> 0',
  unit_price DECIMAL(12,0) NOT NULL COMMENT 'Price at purchase',
  PRIMARY KEY (line_id),
  UNIQUE (shop_order_id, version_id),
  FOREIGN KEY (shop_order_id) REFERENCES shop_order (shop_order_id),
  FOREIGN KEY (version_id) REFERENCES product_version (version_id),
  CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One product version bought in one shop order, with the price at the time of purchase.';

-- STOCK_RESERVATION: Associative entity resolving ORDER_LINE M:N BATCH: how much of a line is held from each batch (DFD D8, W48). Released or fulfilled exactly once.
CREATE TABLE stock_reservation (
  line_id INT NOT NULL COMMENT '→ ORDER_LINE',
  batch_id INT NOT NULL COMMENT '→ BATCH of the same product',
  quantity INT NOT NULL COMMENT '> 0',
  status ENUM('RESERVED', 'RELEASED', 'FULFILLED') NOT NULL COMMENT 'RESERVED / RELEASED / FULFILLED',
  reserved_at DATETIME NOT NULL,
  closed_at DATETIME COMMENT 'When released or fulfilled',
  PRIMARY KEY (line_id, batch_id),
  FOREIGN KEY (line_id) REFERENCES order_line (line_id),
  FOREIGN KEY (batch_id) REFERENCES batch (batch_id),
  CHECK (quantity > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Associative entity resolving ORDER_LINE M:N BATCH: how much of a line is held from each batch (DFD D8, W48). Released or fulfilled exactly once.';

-- COMPLAINT: A complaint case raised by the buyer on a shop order, optionally about one order line (UC09, UC16).
CREATE TABLE complaint (
  complaint_id INT NOT NULL AUTO_INCREMENT,
  shop_order_id INT NOT NULL COMMENT '→ SHOP_ORDER',
  line_id INT COMMENT '→ ORDER_LINE of the same shop order; gives the version and batches',
  tracking_code VARCHAR(20) NOT NULL UNIQUE COMMENT 'UNIQUE, given to the buyer',
  issue_type ENUM('WRONG_DESCRIPTION', 'INGREDIENT', 'DAMAGED', 'NOT_RECEIVED', 'OTHER') NOT NULL COMMENT 'WRONG_DESCRIPTION / INGREDIENT / DAMAGED / NOT_RECEIVED / OTHER',
  description VARCHAR(1000) NOT NULL,
  status ENUM('OPEN', 'NEED_EVIDENCE', 'AWAITING_SELLER', 'ESCALATED', 'RESOLVED', 'CLOSED') NOT NULL COMMENT 'OPEN / NEED_EVIDENCE / AWAITING_SELLER / ESCALATED / RESOLVED / CLOSED',
  assigned_to INT COMMENT '→ STAFF (support). NULL until assigned',
  seller_explanation VARCHAR(1000) COMMENT 'Filled when the seller is asked',
  verification ENUM('UNVERIFIED', 'CONFIRMED', 'NOT_CONFIRMED') NOT NULL DEFAULT 'UNVERIFIED' COMMENT 'UNVERIFIED / CONFIRMED / NOT_CONFIRMED. Default UNVERIFIED',
  resolution VARCHAR(1000),
  submitted_at DATETIME NOT NULL,
  resolved_at DATETIME,
  PRIMARY KEY (complaint_id),
  FOREIGN KEY (shop_order_id) REFERENCES shop_order (shop_order_id),
  FOREIGN KEY (line_id) REFERENCES order_line (line_id),
  FOREIGN KEY (assigned_to) REFERENCES staff (staff_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A complaint case raised by the buyer on a shop order, optionally about one order line (UC09, UC16).';

-- REFUND: A refund case for one shop order: the decision to refund, separate from the money actually returned (PAYMENT_TXN).
CREATE TABLE refund (
  refund_id INT NOT NULL AUTO_INCREMENT,
  shop_order_id INT NOT NULL COMMENT '→ SHOP_ORDER',
  complaint_id INT COMMENT '→ COMPLAINT. NULL when opened by a cancellation or a late payment',
  amount DECIMAL(12,0) NOT NULL COMMENT '≤ amount collected − already refunded',
  reason VARCHAR(255) NOT NULL,
  status ENUM('UNDER_REVIEW', 'ESCALATED', 'APPROVED', 'REJECTED', 'COMPLETED', 'FAILED') NOT NULL COMMENT 'UNDER_REVIEW / ESCALATED / APPROVED / REJECTED / COMPLETED / FAILED',
  decided_by INT COMMENT '→ STAFF. NULL while under review',
  opened_at DATETIME NOT NULL,
  decided_at DATETIME,
  PRIMARY KEY (refund_id),
  FOREIGN KEY (shop_order_id) REFERENCES shop_order (shop_order_id),
  FOREIGN KEY (complaint_id) REFERENCES complaint (complaint_id),
  FOREIGN KEY (decided_by) REFERENCES staff (staff_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A refund case for one shop order: the decision to refund, separate from the money actually returned (PAYMENT_TXN).';

-- PAYMENT_TXN: One money movement through the payment gateway: a charge (UC06) or a refund transfer (UC15).
CREATE TABLE payment_txn (
  txn_id INT NOT NULL AUTO_INCREMENT,
  order_id INT NOT NULL COMMENT '→ ORDER',
  refund_id INT COMMENT '→ REFUND. Required when txn_type = REFUND',
  txn_type ENUM('CHARGE', 'REFUND') NOT NULL COMMENT 'CHARGE / REFUND',
  request_ref VARCHAR(64) NOT NULL UNIQUE COMMENT 'UNIQUE idempotency key, saved before the request is sent (DFD 5.1, W54a)',
  gateway_ref VARCHAR(64) UNIQUE COMMENT 'UNIQUE. NULL until the gateway answers; a duplicate answer is recorded once',
  amount DECIMAL(12,0) NOT NULL COMMENT '> 0',
  send_status ENUM('NOT_SENT', 'SENT', 'SEND_FAILED') NOT NULL COMMENT 'NOT_SENT / SENT / SEND_FAILED',
  result_status ENUM('PENDING', 'SUCCESS', 'FAILED', 'NEEDS_CHECK') NOT NULL COMMENT 'PENDING / SUCCESS / FAILED / NEEDS_CHECK',
  is_simulated BOOLEAN NOT NULL COMMENT 'Demo data is labelled',
  requested_at DATETIME NOT NULL,
  confirmed_at DATETIME COMMENT 'When the gateway result was matched',
  PRIMARY KEY (txn_id),
  FOREIGN KEY (order_id) REFERENCES orders (order_id),
  FOREIGN KEY (refund_id) REFERENCES refund (refund_id),
  CHECK (amount > 0),
  CHECK ((txn_type = 'REFUND') = (refund_id IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One money movement through the payment gateway: a charge (UC06) or a refund transfer (UC15).';

-- SHIPMENT: A waybill request to the delivery partner for one shop order (UC07). A cancelled or failed waybill can be followed by a new one.
CREATE TABLE shipment (
  shipment_id INT NOT NULL AUTO_INCREMENT,
  shop_order_id INT NOT NULL COMMENT '→ SHOP_ORDER',
  request_ref VARCHAR(64) NOT NULL UNIQUE COMMENT 'UNIQUE idempotency key, saved before sending',
  waybill_code VARCHAR(50) UNIQUE COMMENT 'UNIQUE. NULL until the partner confirms',
  partner_name VARCHAR(100) NOT NULL,
  send_status ENUM('NOT_SENT', 'SENT', 'SEND_FAILED') NOT NULL COMMENT 'NOT_SENT / SENT / SEND_FAILED',
  promised_at DATETIME COMMENT 'Promised delivery time, for the on-time KPI',
  status ENUM('REQUESTED', 'CREATED', 'IN_TRANSIT', 'DELIVERED', 'FAILED', 'CANCEL_REQUESTED', 'CANCELLED') NOT NULL COMMENT 'REQUESTED / CREATED / IN_TRANSIT / DELIVERED / FAILED / CANCEL_REQUESTED / CANCELLED',
  created_at DATETIME NOT NULL,
  PRIMARY KEY (shipment_id),
  FOREIGN KEY (shop_order_id) REFERENCES shop_order (shop_order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A waybill request to the delivery partner for one shop order (UC07). A cancelled or failed waybill can be followed by a new one.';

-- SHIPMENT_EVENT: One delivery milestone with its time and source (UC07, UC08). The actual delivery time is the DELIVERED event.
CREATE TABLE shipment_event (
  event_id INT NOT NULL AUTO_INCREMENT,
  shipment_id INT NOT NULL COMMENT '→ SHIPMENT',
  milestone ENUM('PICKED_UP', 'IN_TRANSIT', 'DELIVERED', 'FAILED', 'CANCELLED') NOT NULL COMMENT 'PICKED_UP / IN_TRANSIT / DELIVERED / FAILED / CANCELLED',
  event_time DATETIME NOT NULL COMMENT 'Time reported by the source',
  source ENUM('PARTNER', 'SELLER', 'SIMULATED') NOT NULL COMMENT 'PARTNER / SELLER (entered manually) / SIMULATED (demo)',
  recorded_at DATETIME NOT NULL,
  PRIMARY KEY (event_id),
  FOREIGN KEY (shipment_id) REFERENCES shipment (shipment_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One delivery milestone with its time and source (UC07, UC08). The actual delivery time is the DELIVERED event.';

-- PRODUCT_REVIEW: A rating by a buyer for a product they bought in a completed order (UC14).
CREATE TABLE product_review (
  review_id INT NOT NULL AUTO_INCREMENT,
  line_id INT NOT NULL UNIQUE COMMENT '→ ORDER_LINE. UNIQUE: one review per line',
  rating TINYINT NOT NULL COMMENT '1–5',
  comment VARCHAR(1000),
  is_visible BOOLEAN NOT NULL,
  created_at DATETIME NOT NULL,
  PRIMARY KEY (review_id),
  FOREIGN KEY (line_id) REFERENCES order_line (line_id),
  CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='A rating by a buyer for a product they bought in a completed order (UC14).';

-- COMPLAINT_EVIDENCE: One evidence file attached to a complaint (photo, video, document). Multi-valued, so it has its own table.
CREATE TABLE complaint_evidence (
  evidence_id INT NOT NULL AUTO_INCREMENT,
  complaint_id INT NOT NULL COMMENT '→ COMPLAINT',
  file_url VARCHAR(255) NOT NULL,
  submitted_by ENUM('BUYER', 'SELLER', 'STAFF') NOT NULL COMMENT 'BUYER / SELLER / STAFF',
  uploaded_at DATETIME NOT NULL,
  PRIMARY KEY (evidence_id),
  FOREIGN KEY (complaint_id) REFERENCES complaint (complaint_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One evidence file attached to a complaint (photo, video, document). Multi-valued, so it has its own table.';

-- MEASURE: One restriction on a product or batch: hide product or lock batch (UC16, AD09). Keeps who proposed it, who decided, and when it was lifted.
CREATE TABLE measure (
  measure_id INT NOT NULL AUTO_INCREMENT,
  complaint_id INT COMMENT '→ COMPLAINT that gave the evidence. NULL for a proactive measure',
  action ENUM('HIDE_PRODUCT', 'LOCK_BATCH') NOT NULL COMMENT 'HIDE_PRODUCT / LOCK_BATCH',
  product_id INT COMMENT '→ PRODUCT. Required for HIDE_PRODUCT',
  batch_id INT COMMENT '→ BATCH. Required for LOCK_BATCH',
  proposed_by INT NOT NULL COMMENT '→ STAFF (support staff)',
  decided_by INT COMMENT '→ STAFF. Same person within their authority, the administrator when escalated',
  status ENUM('PROPOSED', 'ESCALATED', 'APPLIED', 'REJECTED', 'LIFTED') NOT NULL COMMENT 'PROPOSED / ESCALATED / APPLIED / REJECTED / LIFTED',
  reason VARCHAR(500) NOT NULL,
  proposed_at DATETIME NOT NULL,
  decided_at DATETIME,
  lifted_at DATETIME,
  PRIMARY KEY (measure_id),
  FOREIGN KEY (complaint_id) REFERENCES complaint (complaint_id),
  FOREIGN KEY (product_id) REFERENCES product (product_id),
  FOREIGN KEY (batch_id) REFERENCES batch (batch_id),
  FOREIGN KEY (proposed_by) REFERENCES staff (staff_id),
  FOREIGN KEY (decided_by) REFERENCES staff (staff_id),
  CHECK ((action = 'HIDE_PRODUCT' AND product_id IS NOT NULL AND batch_id IS NULL) OR (action = 'LOCK_BATCH' AND batch_id IS NOT NULL AND product_id IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='One restriction on a product or batch: hide product or lock batch (UC16, AD09). Keeps who proposed it, who decided, and when it was lifted.';

-- AUDIT_LOG: Append-only history of who changed what, when and why (FR-040, NFR-007). The actor is a real foreign key (at most one of buyer_id, seller_id, staff_id, matching actor_type); the changed record can be in any of the 39 tables, so it is named by entity_name + entity_id instead of a foreign key.
CREATE TABLE audit_log (
  log_id BIGINT NOT NULL AUTO_INCREMENT,
  actor_type ENUM('BUYER', 'SELLER', 'STAFF', 'SYSTEM', 'PARTNER') NOT NULL COMMENT 'BUYER / SELLER / STAFF / SYSTEM / PARTNER',
  buyer_id INT COMMENT '→ BUYER. Set only when actor_type = BUYER',
  seller_id INT COMMENT '→ SELLER. Set only when actor_type = SELLER',
  staff_id INT COMMENT '→ STAFF. Set only when actor_type = STAFF; all three NULL for SYSTEM / PARTNER',
  entity_name VARCHAR(50) NOT NULL COMMENT 'e.g. PRODUCT_VERSION',
  entity_id VARCHAR(50) NOT NULL,
  action VARCHAR(50) NOT NULL COMMENT 'e.g. APPROVE, LOCK, PRICE_CHANGE',
  old_value TEXT,
  new_value TEXT,
  reason VARCHAR(500),
  logged_at DATETIME NOT NULL,
  PRIMARY KEY (log_id),
  FOREIGN KEY (buyer_id) REFERENCES buyer (buyer_id),
  FOREIGN KEY (seller_id) REFERENCES seller (seller_id),
  FOREIGN KEY (staff_id) REFERENCES staff (staff_id),
  CHECK ((actor_type = 'BUYER'  AND buyer_id IS NOT NULL AND seller_id IS NULL AND staff_id IS NULL) OR (actor_type = 'SELLER' AND seller_id IS NOT NULL AND buyer_id IS NULL AND staff_id IS NULL) OR (actor_type = 'STAFF'  AND staff_id IS NOT NULL AND buyer_id IS NULL AND seller_id IS NULL) OR (actor_type IN ('SYSTEM','PARTNER') AND buyer_id IS NULL AND seller_id IS NULL AND staff_id IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Append-only history of who changed what, when and why (FR-040, NFR-007). The actor is a real foreign key (at most one of buyer_id, seller_id, staff_id, matching actor_type); the changed record can be in any of the 39 tables, so it is named by entity_name + entity_id instead of a foreign key.';

-- AUDIT_LOG is append-only (ERD §8, NFR-007)
DELIMITER $$
CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log FOR EACH ROW
BEGIN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit_log is append-only'; END$$
CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log FOR EACH ROW
BEGIN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'audit_log is append-only'; END$$
DELIMITER ;

-- Not enforceable by MySQL itself (no partial unique index), so the backend must enforce them
-- inside one transaction with SELECT ... FOR UPDATE, and test them:
--   * at most one PENDING and at most one APPROVED product_version per product
--   * at most one PENDING seller_application per seller
-- Rules that span several tables are in docs/business-rules.md (service layer).

-- =====================================================================
-- Extensions after design (v3.4)
-- Not part of the 39-table ERD (docs/erd.md §4–§8). Added after the design with the
-- backend-fix-v2 branch and accepted by the owner on 2026-12-22. Existing databases get them
-- from db/migrations/001_backend_fix_fulfillment_and_blog.sql and 002_shop_order_fulfillment.sql
-- (each safe to run twice).
-- =====================================================================

-- 1. SHOP_ORDER.fulfillment_type: DELIVERY (giao tận nơi) or PICKUP (nhận tại cửa hàng), chosen per
--    shop at checkout (migration 002). This is the value every rule reads. No new status:
--    a PICKUP shop order goes PLACED -> ACCEPTED -> DELIVERED (seller enters the pickup code)
--    -> COMPLETED, and never has a SHIPMENT (business-rules.md, "Decisions 2026-12-22").
--    ORDERS.fulfillment_type is a DERIVED summary of its shop orders: DELIVERY or PICKUP when
--    all of them have that kind, else MIXED. Controlled redundancy kept for backward compatibility
--    (old API clients and reports read it): it is written once, in the transaction that creates
--    the shop orders, and never updated, so it cannot drift from them. Every other table stays in 3NF.
ALTER TABLE orders
  ADD COLUMN fulfillment_type ENUM('DELIVERY', 'PICKUP', 'MIXED') NOT NULL DEFAULT 'DELIVERY'
  COMMENT 'Derived summary of shop_order.fulfillment_type (controlled redundancy kept for backward compatibility)'
  AFTER payment_method;
ALTER TABLE shop_order
  ADD COLUMN fulfillment_type ENUM('DELIVERY', 'PICKUP') NOT NULL DEFAULT 'DELIVERY'
  COMMENT 'DELIVERY / PICKUP for this shop; default DELIVERY for backwards compatibility' AFTER quote_id;

-- 2. BLOG_POST: vegetarian food articles and guides. The public reads PUBLISHED posts; staff with BLOG_MANAGE write them.
CREATE TABLE IF NOT EXISTS blog_post (
  post_id INT NOT NULL AUTO_INCREMENT,
  slug VARCHAR(120) NOT NULL UNIQUE,
  title VARCHAR(200) NOT NULL,
  summary VARCHAR(500),
  content TEXT NOT NULL,
  category VARCHAR(60) NOT NULL DEFAULT 'GUIDE' COMMENT 'GUIDE / RECIPE / NUTRITION / NEWS',
  cover_image_url VARCHAR(500),
  author_staff_id INT COMMENT '→ STAFF',
  status ENUM('DRAFT', 'PUBLISHED', 'ARCHIVED') NOT NULL DEFAULT 'DRAFT',
  published_at DATETIME,
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  PRIMARY KEY (post_id),
  FOREIGN KEY (author_staff_id) REFERENCES staff (staff_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Vegetarian food blog articles and guides (added in backend-fix).';

-- 3. PERMISSION BLOG_MANAGE (seed data, not a table): granted to Moderator and Administrator.
