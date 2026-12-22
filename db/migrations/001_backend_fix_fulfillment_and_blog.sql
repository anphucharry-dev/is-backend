-- Upgrade script for existing is_backend databases (backend-fix).
-- Safe to run once after backing up is_backend:
--   mysql -u <user> -p is_backend < db/migrations/001_backend_fix_fulfillment_and_blog.sql

USE is_backend;
SET @now_vn = UTC_TIMESTAMP() + INTERVAL 7 HOUR;

-- 1. Add fulfillment_type to orders (default DELIVERY so all existing orders remain valid)
ALTER TABLE orders
  ADD COLUMN fulfillment_type ENUM('DELIVERY', 'PICKUP') NOT NULL DEFAULT 'DELIVERY'
    COMMENT 'DELIVERY (giao tận nơi) / PICKUP (nhận tại cửa hàng)'
    AFTER payment_method;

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

-- 3. Add BLOG_MANAGE permission and grant to Moderator & Administrator
INSERT IGNORE INTO permission (permission_code, description) VALUES
  ('BLOG_MANAGE', 'Tạo, sửa, xuất bản và lưu trữ bài viết blog thực phẩm chay');

INSERT IGNORE INTO role_permission (role_id, permission_id, max_amount, updated_at)
SELECT r.role_id, p.permission_id, NULL, @now_vn
FROM role r
JOIN permission p ON p.permission_code = 'BLOG_MANAGE'
WHERE r.role_name IN ('Moderator', 'Administrator');
