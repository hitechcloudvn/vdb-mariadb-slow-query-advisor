-- Least-privilege account for the advisor (replace the password and schema).
CREATE USER IF NOT EXISTS 'sqa_reader'@'%' IDENTIFIED BY '<strong-password>';
GRANT SELECT ON shop.* TO 'sqa_reader'@'%';                     -- EXPLAIN needs SELECT on the tables
GRANT SELECT ON performance_schema.* TO 'sqa_reader'@'%';       -- digests, samples, index usage
GRANT SELECT ON mysql.slow_log TO 'sqa_reader'@'%';             -- only for --slow-log-table
