-- Demo schema and data that produce known advisor findings.
-- Requires the Sequence engine (bundled with MariaDB) for seq_1_to_N tables.
CREATE DATABASE IF NOT EXISTS shop CHARACTER SET utf8mb4 COLLATE utf8mb4_uca1400_vietnamese_ai_ci;
USE shop;

DROP TABLE IF EXISTS orders, customers;

CREATE TABLE customers (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  email VARCHAR(190) NOT NULL,
  name VARCHAR(100) NOT NULL,
  country CHAR(2) NOT NULL,
  KEY idx_email (email),
  KEY idx_email_dup (email),
  KEY idx_email_name (email, name),
  KEY idx_country (country)
) ENGINE=InnoDB;

CREATE TABLE orders (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  customer_id INT UNSIGNED NOT NULL,
  status VARCHAR(16) NOT NULL,
  total DECIMAL(10,2) NOT NULL,
  created_at DATETIME NOT NULL
) ENGINE=InnoDB;

INSERT INTO customers (email, name, country)
SELECT CONCAT('user', seq, '@example.com'), CONCAT('Khách hàng ', seq), ELT(1 + seq % 3, 'VN', 'SG', 'JP')
FROM seq_1_to_2000;

INSERT INTO orders (customer_id, status, total, created_at)
SELECT 1 + seq % 2000, ELT(1 + seq % 4, 'new', 'paid', 'shipped', 'cancelled'), seq % 500,
       '2026-01-01' + INTERVAL seq MINUTE
FROM seq_1_to_20000;

ANALYZE TABLE customers, orders;
