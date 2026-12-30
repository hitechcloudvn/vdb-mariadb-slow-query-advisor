<p align="center"><img src="docs/presentation/images/banner-en.png" alt="Slow query and index advisor for MariaDB: Finds the most expensive SELECT statements and proposes indexes, without changing the database"></p>

# Slow query and index advisor for MariaDB

**English** · [Tiếng Việt](README.vi.md)

A read-only command line tool for developers and administrators who run MariaDB. `vdb-sqa` collects the costly SELECT statements, runs `EXPLAIN`, applies ten rules and writes a Markdown or JSON report with index suggestions, which it never executes. If you want, a model on the HiTechCloud AI gateway explains the redacted report in Vietnamese or English. Tested on MariaDB 10.11, 11.4 and 11.8. Python 3.10 or later.

> Independent project by HiTechCloud. Not an official product of, and not endorsed by, the MariaDB Foundation or MariaDB plc. MariaDB is a trademark of MariaDB plc / MariaDB Foundation.

**Showcase**: [features, flow, components](docs/presentation/SHOWCASE.md) · **Overview deck**: [PowerPoint](docs/presentation/vdb-mariadb-slow-query-advisor-en.pptx), [PDF](docs/presentation/vdb-mariadb-slow-query-advisor-en.pdf)

<p align="center"><img src="docs/presentation/images/features-en.png" alt="What the report contains: Three sources; Strict read-only guard; Plan rules; Index hygiene; Markdown or JSON; Optional AI explanation"></p>

## How it works

<p align="center"><img src="docs/presentation/images/flow-en.png" alt="Collect → Guard → Explain → Apply rules → Report"></p>

## What it checks

| Rule | Source | Meaning |
|---|---|---|
| `FULL_TABLE_SCAN` | plan | `access_type=ALL` over many rows |
| `FULL_INDEX_SCAN` | plan | `access_type=index` over many entries |
| `FILESORT` | plan | ORDER BY / GROUP BY needs an extra sort |
| `TEMPORARY_TABLE` | plan | GROUP BY / DISTINCT / UNION materialise rows |
| `MISSING_COMPOSITE_INDEX` | plan + SQL | candidate index: equality columns, then ORDER BY (or one range column) |
| `ROWS_EXAMINED_RATIO` | statistics | examines ≥100× more rows than it returns |
| `NO_INDEX_USED` | performance_schema | executions without a (good) index |
| `TMP_DISK_TABLE` | performance_schema | temporary tables spilled to disk |
| `REDUNDANT_INDEX` | information_schema | duplicate or leftmost-prefix index |
| `UNUSED_INDEX` | performance_schema | no reads since server start |

Inputs: `performance_schema.events_statements_summary_by_digest` (samples from
`events_statements_history[_long]`), the `mysql.slow_log` table, or a slow query log file.

## Read-only by design

* Only a single plain `SELECT` / `WITH … SELECT` / `UNION` is ever explained. `INSERT`, `UPDATE`,
  `DELETE`, DDL, multiple statements, `SELECT … INTO`, `FOR UPDATE`, `:=` and functions such as
  `SLEEP()`, `BENCHMARK()`, `GET_LOCK()`, `LOAD_FILE()` are refused.
* The session runs `SET SESSION TRANSACTION READ ONLY`; every `EXPLAIN` runs in
  `START TRANSACTION READ ONLY … ROLLBACK`.
* `--analyze` uses `ANALYZE FORMAT=JSON`, which **executes** the SELECT, bounded by
  `SET STATEMENT max_statement_time=…`. Use it on a replica.
* Suggested `ALTER TABLE` statements are text in the report only.
* Use a dedicated least-privilege account ([examples/advisor-user.sql](examples/advisor-user.sql)):

```sql
GRANT SELECT ON shop.* TO 'sqa_reader'@'%';
GRANT SELECT ON performance_schema.* TO 'sqa_reader'@'%';
GRANT SELECT ON mysql.slow_log TO 'sqa_reader'@'%';   -- only for --slow-log-table
```

## Quick start

```bash
pip install https://github.com/hitechcloudvn/vdb-mariadb-slow-query-advisor/releases/download/v0.1.0/vdb_mariadb_slow_query_advisor-0.1.0-py3-none-any.whl
export SQA_DSN='mariadb://sqa_reader:<password>@<your-vdb-host>:3306/shop?ssl_ca=/path/to/ca.pem'
vdb-sqa --schema shop                         # Markdown report to stdout
vdb-sqa --schema shop --format json -o report.json
vdb-sqa --slow-log /path/to/slow.log --no-digest --schema shop
vdb-sqa --schema shop --explain "SELECT * FROM orders WHERE customer_id = 42"
```

Connection details (host, port, user, CA certificate) for vDB MariaDB come from the customer
portal <https://my.hitechcloud.vn>. With `ssl_ca` the server certificate and host name are verified.

`performance_schema` must be `ON` for digest statistics and unused-index checks (it is off by
default in MariaDB). Sample statements with real values (needed for `EXPLAIN`) come from
`events_statements_history_long`, which needs the consumers `events_statements_current` and
`events_statements_history_long` enabled. Without performance_schema, use the slow query log (`--slow-log-table` or `--slow-log FILE`).
On a managed server, ask the provider's support to change server parameters.

### Try it locally with the demo workload

```bash
docker run -d --name sqa-demo -p 3306:3306 -e MARIADB_ROOT_PASSWORD=<root-password> mariadb:11.4 \
  --performance-schema=ON --performance-schema-consumer-events-statements-current=ON \
  --performance-schema-consumer-events-statements-history-long=ON
mariadb -h127.0.0.1 -uroot -p < examples/seed.sql
mariadb -h127.0.0.1 -uroot -p < examples/workload.sql
SQA_DSN='mariadb://root:<root-password>@127.0.0.1:3306/shop' vdb-sqa --schema shop
```

Expected: a full scan + filesort on `orders` with the suggestion
``ALTER TABLE `orders` ADD INDEX `idx_orders_customer_id_status_created_at` (`customer_id`, `status`, `created_at`);``,
a temporary table for the `GROUP BY`, duplicate indexes and the unused `idx_country` on `customers`.

## AI explanation (optional)

```bash
export HITECHCLOUD_AI_KEY=...                 # from https://ai-hub.hitechcloud.vn
export HITECHCLOUD_AI_CHAT_MODEL=<model id>   # list with GET /models; nothing is hard-coded
vdb-sqa --schema shop --ai --lang vi          # or --lang en
```

Only a **redacted** report is sent to `https://ai-hub.hitechcloud.vn/gateway/v1/chat/completions`
(`HITECHCLOUD_AI_URL` overrides): every literal is replaced by `?`; table and column names remain.
The gateway is OpenAI-compatible and in rollout; docs: <https://developers.hitechcloud.vn/ai-hub>.

## With AI agents and the official MariaDB MCP server

See [docs/mcp.md](docs/mcp.md): use the official MariaDB AI plugins
([mariadb/ai-plugins](https://github.com/mariadb/ai-plugins)) for agent access to the database and
this tool for a deterministic, read-only report the agent can reason about.

## Development

[![CI](https://github.com/hitechcloudvn/vdb-mariadb-slow-query-advisor/actions/workflows/ci.yml/badge.svg)](https://github.com/hitechcloudvn/vdb-mariadb-slow-query-advisor/actions/workflows/ci.yml)

Tested on MariaDB **10.11, 11.4 and 11.8**, the LTS versions offered by
[vDB MariaDB](https://hitechcloud.vn/en/vdb-mariadb/).

```bash
pip install -e '.[dev]'
ruff check . && ruff format --check . && mypy
pytest -m "not integration"
SQA_TEST_ROOT_DSN='mariadb://root:<password>@127.0.0.1:3306' pytest -m integration
```

CI runs the integration suite against MariaDB 10.11, 11.4 and 11.8 with the seeded workload and
uploads an example report per version.

## License

Apache-2.0, see [LICENSE](LICENSE).

## Project documents

[License](LICENSE) · [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Support](SUPPORT.md) · [Changelog](CHANGELOG.md)
