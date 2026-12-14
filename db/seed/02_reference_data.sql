-- Approved 2026-12-14 (open issue #10), with ATTP → ENTERPRISE and Hẹ/Kiệu mandatory.
-- Reference data drafted from docs/background.md (§3 giấy tờ ATTP, §6 sản phẩm, "Tổng hợp đề tài" danh mục)
-- and the CATEGORY / AVOID_ITEM comments in docs/schema.sql. Simulated demo data, not legal advice.
--   mysql -u <user> -p is_backend < db/seed/02_reference_data.sql

USE is_backend;
-- DATETIME columns hold Vietnam wall-clock time (README "Cho frontend"). Computed from UTC so the
-- result does not depend on the server's time zone setting.
SET @now_vn = UTC_TIMESTAMP() + INTERVAL 7 HOUR;

-- 6 categories, shelf-stable only (no frozen/chilled; ERD §9)
INSERT INTO category (category_name) VALUES
  ('Gia vị và nước chấm'),
  ('Thực phẩm ăn liền'),
  ('Đồ hộp'),
  ('Đạm thực vật và thực phẩm khô'),
  ('Đồ uống'),
  ('Bánh và đồ ăn vặt');

-- Document types. applies_to SELLER uses seller_requirement; PRODUCT types use NONE.
INSERT INTO document_type (type_name, applies_to, seller_requirement, has_expiry, updated_at) VALUES
  -- Seller identity (background §3 "Nhận diện nhà bán")
  ('Giấy chứng nhận đăng ký hộ kinh doanh',      'SELLER',  'HOUSEHOLD',  FALSE, @now_vn),
  ('Giấy chứng nhận đăng ký doanh nghiệp',       'SELLER',  'ENTERPRISE', FALSE, @now_vn),
  -- Facility food-safety certificate: mandatory for ENTERPRISE by platform rule; households stay exempt
  -- (Decisions 2026-12-14, #10a).
  ('Giấy chứng nhận cơ sở đủ điều kiện ATTP',    'SELLER',  'ENTERPRISE', TRUE,  @now_vn),
  -- Product documents (background §3 "Hồ sơ sản phẩm", "Nguồn gốc", "Căn cứ chay")
  ('Bản tự công bố sản phẩm',                    'PRODUCT', 'NONE',       FALSE, @now_vn),
  ('Giấy tiếp nhận đăng ký bản công bố',         'PRODUCT', 'NONE',       FALSE, @now_vn),
  ('Phiếu kết quả kiểm nghiệm',                  'PRODUCT', 'NONE',       TRUE,  @now_vn),
  ('Hóa đơn / chứng từ nguồn hàng',              'PRODUCT', 'NONE',       FALSE, @now_vn),
  ('Giấy ủy quyền phân phối',                    'PRODUCT', 'NONE',       TRUE,  @now_vn),
  ('Chứng nhận chay / thuần chay',               'PRODUCT', 'NONE',       TRUE,  @now_vn),
  ('Chứng nhận Halal',                           'PRODUCT', 'NONE',       TRUE,  @now_vn),
  ('Chứng nhận FSSC 22000',                      'PRODUCT', 'NONE',       TRUE,  @now_vn);

-- Required documents per category. Ordinary packaged food is self-declared (background §3):
-- mandatory = self-declaration + test report; recommended = source invoice + vegan certificate.
INSERT INTO required_document (category_id, doc_type_id, is_mandatory, updated_at)
SELECT c.category_id, d.doc_type_id, r.is_mandatory, @now_vn
FROM category c
CROSS JOIN (
            SELECT 'Bản tự công bố sản phẩm'       AS type_name, TRUE  AS is_mandatory
  UNION ALL SELECT 'Phiếu kết quả kiểm nghiệm',      TRUE
  UNION ALL SELECT 'Hóa đơn / chứng từ nguồn hàng',  FALSE
  UNION ALL SELECT 'Chứng nhận chay / thuần chay',   FALSE
) AS r
JOIN document_type d ON d.type_name = r.type_name;

-- Ingredients to avoid. Animal products drive Vegan mode; mandatory = every version must declare it.
-- Ngũ vị tân (hành, tỏi, hẹ, kiệu) are all mandatory (Decisions 2026-12-14, #10).
INSERT INTO avoid_item (item_name, is_animal_product, is_mandatory, is_active) VALUES
  ('Trứng',      TRUE,  TRUE,  TRUE),
  ('Sữa',        TRUE,  TRUE,  TRUE),
  ('Mật ong',    TRUE,  TRUE,  TRUE),
  ('Hành',       FALSE, TRUE,  TRUE),
  ('Tỏi',        FALSE, TRUE,  TRUE),
  ('Hẹ',         FALSE, TRUE,  TRUE),
  ('Kiệu',       FALSE, TRUE,  TRUE),
  ('Đậu phộng',  FALSE, FALSE, TRUE),
  ('Đậu nành',   FALSE, FALSE, TRUE),
  ('Gluten (lúa mì)', FALSE, FALSE, TRUE);
