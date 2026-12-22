-- Upgrade script for existing databases (backend-fix, "Extensions after design (v3.4)" in docs/erd.md).
-- Back up first, then run it against the database you choose (it has no USE line, so it works on is_backend and
-- is_backend_test alike). Safe to run more than once: every step checks before it changes anything.
--   mysql -u <user> -p is_backend < db/migrations/001_backend_fix_fulfillment_and_blog.sql

SET @now_vn = UTC_TIMESTAMP() + INTERVAL 7 HOUR;

-- 1. Add fulfillment_type to orders (default DELIVERY so all existing orders remain valid), only if it is missing
SET @has_col = (SELECT COUNT(*) FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'orders' AND COLUMN_NAME = 'fulfillment_type');
SET @ddl = IF(@has_col = 0,
  'ALTER TABLE orders ADD COLUMN fulfillment_type ENUM(''DELIVERY'', ''PICKUP'') NOT NULL DEFAULT ''DELIVERY'' COMMENT ''DELIVERY (giao tận nơi) / PICKUP (nhận tại cửa hàng)'' AFTER payment_method',
  'DO 0');
PREPARE add_col FROM @ddl;
EXECUTE add_col;
DEALLOCATE PREPARE add_col;

-- 2. Create blog_post table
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

-- 3. Add BLOG_MANAGE permission and grant to Moderator & Administrator (INSERT IGNORE on UNIQUE code / PK: idempotent)
INSERT IGNORE INTO permission (permission_code, description) VALUES
  ('BLOG_MANAGE', 'Tạo, sửa, xuất bản và lưu trữ bài viết blog thực phẩm chay');

INSERT IGNORE INTO role_permission (role_id, permission_id, max_amount, updated_at)
SELECT r.role_id, p.permission_id, NULL, @now_vn
FROM role r
JOIN permission p ON p.permission_code = 'BLOG_MANAGE'
WHERE r.role_name IN ('Moderator', 'Administrator');
