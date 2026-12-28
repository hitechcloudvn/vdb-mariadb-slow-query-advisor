-- Slow-ish statements the advisor should flag.
USE shop;
SELECT id, total FROM orders WHERE customer_id = 42 AND status = 'paid' ORDER BY created_at DESC LIMIT 10;
SELECT id, total FROM orders WHERE customer_id = 7 AND status = 'paid' ORDER BY created_at DESC LIMIT 10;
SELECT id, total FROM orders WHERE customer_id = 1999 AND status = 'paid' ORDER BY created_at DESC LIMIT 10;
SELECT status, COUNT(*) FROM orders GROUP BY status;
SELECT status, COUNT(*) FROM orders GROUP BY status;
SELECT c.email, o.total FROM orders o JOIN customers c ON c.id = o.customer_id
  WHERE o.created_at >= '2026-01-05' AND o.created_at < '2026-01-06';
SELECT c.email, o.total FROM orders o JOIN customers c ON c.id = o.customer_id
  WHERE o.created_at >= '2026-01-07' AND o.created_at < '2026-01-08';
