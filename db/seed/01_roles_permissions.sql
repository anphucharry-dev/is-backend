-- Approved 2026-12-14 (open issue #9).
-- Roles, permission catalogue and grants. Run after docs/schema.sql:
--   mysql -u <user> -p is_backend < db/seed/01_roles_permissions.sql
-- Rule (context diagram E5): the administrator does NOT get moderation or support
-- permissions by default; one person who needs several jobs holds several roles (STAFF_ROLE).

USE is_backend;
-- DATETIME columns hold Vietnam wall-clock time (README "Cho frontend"). Computed from UTC so the
-- result does not depend on the server's time zone setting.
SET @now_vn = UTC_TIMESTAMP() + INTERVAL 7 HOUR;

INSERT INTO role (role_name, description) VALUES
  ('Moderator',     'Kiểm duyệt nhà bán, giấy tờ, phiên bản sản phẩm; quyết định khiếu nại và hoàn tiền trong hạn mức (UC01, UC02, UC09, UC15)'),
  ('Support',       'Hỗ trợ khách hàng: khiếu nại, hoàn tiền trong hạn mức, đề xuất/quyết định biện pháp (UC09, UC15, UC16)'),
  ('Administrator', 'Quản trị: phân quyền, tiêu chí, báo cáo, đình chỉ/khôi phục, quyết định vụ việc vượt quyền (UC10, UC17, UC18)');

INSERT INTO permission (permission_code, description) VALUES
  -- UC01, UC02 (Moderator)
  ('SELLER_REVIEW',      'Quyết định vòng hồ sơ nhà bán: duyệt / yêu cầu bổ sung / từ chối, cấp phạm vi danh mục'),
  ('DOCUMENT_CHECK',     'Kiểm tra giấy tờ: VALID / INVALID, ghi nguồn đối chiếu'),
  ('PRODUCT_REVIEW',     'Quyết định phiên bản sản phẩm: duyệt / yêu cầu bổ sung / từ chối'),
  ('SELLER_RESTORE',     'Khôi phục nhà bán TEMP_SUSPENDED khi đã có giấy thay thế hợp lệ (§8)'),
  -- UC10 work queues (every role)
  ('WORKQUEUE_VIEW',     'Xem hàng đợi công việc theo vai trò'),
  -- UC09, UC15, UC16 (Support)
  ('COMPLAINT_HANDLE',   'Nhận, xác minh, ghi kết quả khiếu nại'),
  ('REFUND_APPROVE',     'Duyệt hoàn tiền; giới hạn bởi ROLE_PERMISSION.max_amount'),
  ('MEASURE_PROPOSE',    'Đề xuất ẩn sản phẩm / khóa lô'),
  ('MEASURE_DECIDE',     'Áp dụng, từ chối hoặc gỡ biện pháp ẩn sản phẩm / khóa lô'),
  -- UC10, UC17, UC18 (Administrator)
  ('SELLER_SUSPEND',     'Đình chỉ (SUSPENDED) và khôi phục từ SUSPENDED (UC18)'),
  ('PERMISSION_MANAGE',  'Cấp / thu hồi quyền của vai trò, gán vai trò cho nhân viên (UC17)'),
  ('CRITERIA_MANAGE',    'Sửa loại giấy tờ, giấy bắt buộc theo danh mục, danh sách nguyên liệu cần tránh (UC17)'),
  ('REPORT_VIEW',        'Xem báo cáo vận hành (UC10)'),
  ('AUDIT_VIEW',         'Xem nhật ký nghiệp vụ'),
  -- M7 (db/seed/03_m7_permissions.sql adds these to a database seeded before M7)
  ('PAYMENT_RECONCILE',  'Đối soát giao dịch NEEDS_CHECK (UC15, open-issues #49)'),
  ('MEASURE_ESCALATED',  'Quyết định biện pháp vượt thẩm quyền: áp dụng / từ chối ESCALATED, gỡ ẩn sản phẩm (UC16)'),
  -- backend-fix: basic food blog management
  ('BLOG_MANAGE',        'Tạo, sửa, xuất bản và lưu trữ bài viết blog thực phẩm chay');

-- Grants. max_amount only matters for REFUND_APPROVE; NULL = no limit.
INSERT INTO role_permission (role_id, permission_id, max_amount, updated_at)
SELECT r.role_id, p.permission_id, g.max_amount, @now_vn
FROM (
            SELECT 'Moderator' AS role_name, 'SELLER_REVIEW'     AS code, NULL   AS max_amount
  UNION ALL SELECT 'Moderator',     'DOCUMENT_CHECK',    NULL
  UNION ALL SELECT 'Moderator',     'PRODUCT_REVIEW',    NULL
  UNION ALL SELECT 'Moderator',     'SELLER_RESTORE',    NULL
  UNION ALL SELECT 'Moderator',     'WORKQUEUE_VIEW',    NULL
  UNION ALL SELECT 'Support',       'COMPLAINT_HANDLE',  NULL
  UNION ALL SELECT 'Support',       'REFUND_APPROVE',    500000
  UNION ALL SELECT 'Support',       'MEASURE_PROPOSE',   NULL
  UNION ALL SELECT 'Support',       'MEASURE_DECIDE',    NULL
  UNION ALL SELECT 'Support',       'WORKQUEUE_VIEW',    NULL
  UNION ALL SELECT 'Administrator', 'REFUND_APPROVE',    NULL
  UNION ALL SELECT 'Administrator', 'MEASURE_DECIDE',    NULL
  UNION ALL SELECT 'Administrator', 'SELLER_RESTORE',    NULL
  UNION ALL SELECT 'Administrator', 'SELLER_SUSPEND',    NULL
  UNION ALL SELECT 'Administrator', 'PERMISSION_MANAGE', NULL
  UNION ALL SELECT 'Administrator', 'CRITERIA_MANAGE',   NULL
  UNION ALL SELECT 'Administrator', 'REPORT_VIEW',       NULL
  UNION ALL SELECT 'Administrator', 'AUDIT_VIEW',        NULL
  UNION ALL SELECT 'Administrator', 'WORKQUEUE_VIEW',    NULL
  UNION ALL SELECT 'Support',       'PAYMENT_RECONCILE', NULL
  UNION ALL SELECT 'Administrator', 'PAYMENT_RECONCILE', NULL
  UNION ALL SELECT 'Administrator', 'MEASURE_ESCALATED', NULL
  UNION ALL SELECT 'Moderator',     'BLOG_MANAGE',       NULL
  -- Owner's decision 2026-12-24 (db/seed/04_moderator_complaints.sql adds these to a database seeded before it)
  UNION ALL SELECT 'Moderator',     'COMPLAINT_HANDLE',  NULL
  UNION ALL SELECT 'Moderator',     'REFUND_APPROVE',    500000
  UNION ALL SELECT 'Administrator', 'BLOG_MANAGE',       NULL
) AS g
JOIN role r       ON r.role_name = g.role_name
JOIN permission p ON p.permission_code = g.code;

-- Staff accounts are NOT seeded here (no password hashes in SQL files).
-- Create them with: python -m app.cli create-staff --email ... --role Administrator
