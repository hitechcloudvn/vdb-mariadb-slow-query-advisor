<p align="center"><img src="images/banner-en.png" alt="Slow query and index advisor for MariaDB"></p>

# Slow query and index advisor for MariaDB: showcase

**English** · [Tiếng Việt](SHOWCASE.vi.md) · [Back to README](../../README.md)

Finds the most expensive SELECT statements and proposes indexes, without changing the database.

Download: [PowerPoint](vdb-mariadb-slow-query-advisor-en.pptx) · [PDF](vdb-mariadb-slow-query-advisor-en.pdf)

## From a slow page to a concrete index

| Before | With this project |
| --- | --- |
| Someone reads the slow log line by line | Statements are grouped by fingerprint and sorted by cost |
| Indexes are added by guesswork | Each candidate follows the query: equality columns, then ORDER BY or a range |
| Old indexes are kept because nobody dares to drop them | Duplicate, prefix and unused indexes are listed as text |

## What the report contains

<img src="images/features-en.png" alt="Three sources; Strict read-only guard; Plan rules; Index hygiene; Markdown or JSON; Optional AI explanation">

## How a report is made

<img src="images/flow-en.png" alt="Collect → Guard → Explain → Apply rules → Report">

## Inside the tool

| Part | What it does |
| --- | --- |
| sources.py, fingerprint.py | Read statements and group similar ones |
| safety.py | Decides which SQL may be explained |
| plan.py, rules.py | Read the plan and produce findings |
| indexes.py, usage.py | Index candidates, redundant and unused indexes |
| report.py, ai.py | Markdown, JSON and the optional explanation |
| examples/ | Reader account, demo data and workload |
| docs/mcp.md | Using the report with AI agents |

## Get your first report

1. Create the reader account from examples/advisor-user.sql
2. Set SQA_DSN with ssl_ca so the server is verified
3. Run vdb-sqa --schema with your database name

```bash
BASE=https://github.com/hitechcloudvn
REL=$BASE/vdb-mariadb-slow-query-advisor/releases/download
W=vdb_mariadb_slow_query_advisor-0.1.0-py3-none-any.whl
pip install $REL/v0.1.0/$W

export SQA_DSN='mariadb://<user>:<pw>@<host>/shop?ssl_ca=ca.pem'
vdb-sqa --schema shop
vdb-sqa --schema shop --format json -o report.json
vdb-sqa --slow-log slow.log --no-digest --schema shop
```

## Requirements and limits

- **Needs statistics.** performance_schema is off by default in MariaDB. Without it, use the slow query log
- **--analyze runs the SELECT.** It executes the query with a time limit. Use it on a replica
- **Suggestions need review.** An index speeds up reads and slows writes. Test before you apply it
- **AI gateway is in rollout.** The explanation is optional and needs your own key and model id

## Deck preview

[<img src="images/deck-en.png" alt="Deck preview">](vdb-mariadb-slow-query-advisor-en.pdf)
