-- Run ONCE as root in MySQL Workbench, before `python -m scripts.simulate_sales --new-database is_backend_history`.
-- Lets the app's own MySQL account create and use that ONE extra database (simulated sales history). Nothing is created here.
GRANT ALL PRIVILEGES ON is_backend_history.* TO 'is_app'@'localhost', 'is_app'@'127.0.0.1';
