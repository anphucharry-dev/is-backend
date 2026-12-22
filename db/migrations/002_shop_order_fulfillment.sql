-- Per-shop fulfillment ("Extensions after design (v3.4)" in docs/schema.sql): each shop order is DELIVERY or PICKUP,
-- and orders.fulfillment_type becomes a derived summary (DELIVERY / PICKUP / MIXED) of its shop orders.
-- Needs 001 first. Back up first, then run it against the database you choose (no USE line, so it works on is_backend
-- and is_backend_test alike):
--   mysqldump -u <user> -p --single-transaction --routines --triggers is_backend > var/backups/is_backend-before-002.sql
--   mysql -u <user> -p is_backend < db/migrations/002_shop_order_fulfillment.sql
-- Safe to run more than once: every step checks before it changes anything.

-- 1. shop_order.fulfillment_type, only if it is missing
SET @has_col = (SELECT COUNT(*) FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'shop_order' AND COLUMN_NAME = 'fulfillment_type');
SET @ddl = IF(@has_col = 0,
  'ALTER TABLE shop_order ADD COLUMN fulfillment_type ENUM(''DELIVERY'', ''PICKUP'') NOT NULL DEFAULT ''DELIVERY'' COMMENT ''DELIVERY / PICKUP for this shop; default DELIVERY for backwards compatibility'' AFTER quote_id',
  'DO 0');
PREPARE add_col FROM @ddl;
EXECUTE add_col;
DEALLOCATE PREPARE add_col;

-- 2. Copy each existing order's single choice onto its shop orders. Before 002 every order had one kind for all its
--    shops, so this is exact; MIXED orders (only made after 002) are never touched, and a second run changes nothing.
UPDATE shop_order so
JOIN orders o ON o.order_id = so.order_id
SET so.fulfillment_type = o.fulfillment_type
WHERE o.fulfillment_type IN ('DELIVERY', 'PICKUP') AND so.fulfillment_type <> o.fulfillment_type;

-- 3. orders.fulfillment_type gains MIXED (derived summary; controlled redundancy kept for backward compatibility)
SET @old_type = (SELECT COLUMN_TYPE FROM information_schema.COLUMNS
                 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'orders' AND COLUMN_NAME = 'fulfillment_type');
SET @ddl = IF(@old_type = 'enum(''DELIVERY'',''PICKUP'')',
  'ALTER TABLE orders MODIFY COLUMN fulfillment_type ENUM(''DELIVERY'', ''PICKUP'', ''MIXED'') NOT NULL DEFAULT ''DELIVERY'' COMMENT ''Derived summary of shop_order.fulfillment_type (controlled redundancy kept for backward compatibility)''',
  'DO 0');
PREPARE widen FROM @ddl;
EXECUTE widen;
DEALLOCATE PREPARE widen;
