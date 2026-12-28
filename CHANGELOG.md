# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-29

### Added
- Sources: `performance_schema.events_statements_summary_by_digest` (with samples from statement history), `mysql.slow_log`, slow query log files.
- Read-only guard: single plain SELECT only; read-only session and transactions; `max_statement_time` for `ANALYZE`.
- `EXPLAIN` / `ANALYZE FORMAT=JSON` plan summary (full scans, filesort, temporary tables).
- Rules: full table/index scan, filesort, temporary tables, rows examined vs sent, no index used, on-disk temporary tables, composite index candidates (equality → ORDER BY or range), redundant/duplicate and unused indexes.
- Markdown and JSON reports, `--redact`, optional `--ai` explanation (Vietnamese/English) through the HiTechCloud AI gateway.
- Seeded demo workload and integration tests on MariaDB 10.11, 11.4 and 11.8.
