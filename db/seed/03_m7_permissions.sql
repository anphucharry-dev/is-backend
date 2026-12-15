-- M7 (open-issues #75). Adds two permissions and their grants to a database that was seeded before M7.
-- Safe to run more than once, and safe on a fresh database that already ran 01_roles_permissions.sql.
-- Does not touch existing grants, staff accounts or any other table.
--   mysql -u <user> -p is_backend < db/seed/03_m7_permissions.sql
-- (MySQL Workbench: open this file, choose the is_backend schema as default, run it with the lightning button.)

USE is_backend;
SET @now_vn = UTC_TIMESTAMP() + INTERVAL 7 HOUR;

INSERT IGNORE INTO permission (permission_code, description) VALUES
  ('PAYMENT_RECONCILE', 'Đối soát giao dịch NEEDS_CHECK (UC15, open-issues #49)'),
  ('MEASURE_ESCALATED', 'Quyết định biện pháp vượt thẩm quyền: áp dụng / từ chối ESCALATED, gỡ ẩn sản phẩm (UC16)');

INSERT IGNORE INTO role_permission (role_id, permission_id, max_amount, updated_at)
SELECT r.role_id, p.permission_id, NULL, @now_vn
FROM (
            SELECT 'Support' AS role_name, 'PAYMENT_RECONCILE' AS code
  UNION ALL SELECT 'Administrator', 'PAYMENT_RECONCILE'
  UNION ALL SELECT 'Administrator', 'MEASURE_ESCALATED'
) AS g
JOIN role r       ON r.role_name = g.role_name
JOIN permission p ON p.permission_code = g.code;
