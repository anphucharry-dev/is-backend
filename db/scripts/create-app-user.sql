-- Run ONCE as root in MySQL Workbench (File > Open SQL Script > Execute all).
-- Replace DOI_MAT_KHAU_NAY with a password you choose, then put the same password in .env.
-- Creates a dedicated account for the backend and its tests; root stays out of the app.

CREATE USER IF NOT EXISTS 'is_app'@'localhost' IDENTIFIED BY 'DOI_MAT_KHAU_NAY';
CREATE USER IF NOT EXISTS 'is_app'@'127.0.0.1' IDENTIFIED BY 'DOI_MAT_KHAU_NAY';

-- App database (docs/schema.sql creates it) and the test database (tests drop and recreate it).
GRANT ALL PRIVILEGES ON is_backend.*      TO 'is_app'@'localhost', 'is_app'@'127.0.0.1';
GRANT ALL PRIVILEGES ON is_backend_test.* TO 'is_app'@'localhost', 'is_app'@'127.0.0.1';
FLUSH PRIVILEGES;

-- schema.sql creates two triggers on audit_log. With binary logging on (MySQL 8 default),
-- a non-SUPER account may create triggers only when this is ON:
SET PERSIST log_bin_trust_function_creators = 1;
