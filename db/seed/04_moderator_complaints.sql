-- Owner's decision 2026-12-24: the Moderator decides complaints (UC09) and approves refunds up to 500 000 đ (UC15).
-- Adds two grants to a database that was seeded before this decision. Support and Administrator keep theirs.
-- Safe to run more than once, and safe on a fresh database that already ran 01_roles_permissions.sql: a grant that is
-- already there keeps its limit, also when an administrator changed it.
--   .venv\Scripts\python -m app.cli grant-moderator-complaints      (uses DATABASE_URL, shows the result)
-- or mysql -u <user> -p is_backend < db/seed/04_moderator_complaints.sql

USE is_backend;
SET @now_vn = UTC_TIMESTAMP() + INTERVAL 7 HOUR;

INSERT IGNORE INTO role_permission (role_id, permission_id, max_amount, updated_at)
SELECT r.role_id, p.permission_id, g.max_amount, @now_vn
FROM (
            SELECT 'Moderator' AS role_name, 'COMPLAINT_HANDLE' AS code, NULL AS max_amount
  UNION ALL SELECT 'Moderator', 'REFUND_APPROVE', 500000
) AS g
JOIN role r       ON r.role_name = g.role_name
JOIN permission p ON p.permission_code = g.code;
