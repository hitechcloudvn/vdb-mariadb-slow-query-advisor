> **English** | [Tiếng Việt](mcp.vi.md)

# Using the advisor alongside the official MariaDB MCP server

The official MariaDB AI plugins ([mariadb/ai-plugins](https://github.com/mariadb/ai-plugins),
<https://ai-plugins.mariadb.org>) give coding agents skills and an MCP server inside `mariadb-shell`.
This advisor is a separate, independent command-line tool. They complement each other:

| | Official MariaDB MCP (mariadb-shell) | vdb-sqa |
|---|---|---|
| Purpose | interactive database access for an agent | repeatable read-only performance report |
| Output | tool calls in the agent session | Markdown/JSON file you can review, diff and keep |
| Writes | controlled by its own configuration | never (SELECT-only guard + read-only session) |

The older `MariaDB/mcp` Python server is deprecated (since 3 Nov 2026); use the official plugins.

## 1. Install the official plugins

Claude Code:

```text
/plugin marketplace add mariadb/ai-plugins
/plugin install dev@mariadb
```

Codex:

```bash
codex plugin marketplace add mariadb/ai-plugins
codex plugin add dev@mariadb
```

Configure once with `mariadb-shell -- mcp setup` (connection allow-list, passwords in the shell
secret store, allowed paths). Follow the upstream recommendation of a dedicated least-privilege
account per MCP connection — the `sqa_reader` account from
[examples/advisor-user.sql](../examples/advisor-user.sql) is a good fit for performance work.

## 2. Produce a report the agent can read

```bash
vdb-sqa --schema shop --format json --redact -o reports/shop-$(date +%F).json
```

Add the `reports/` directory to the allowed paths in `mariadb-shell -- mcp setup` (or open the file
directly in your agent) and ask, for example:

> Read reports/shop-2026-12-29.json. For each HIGH finding, check the table definition and the
> query plan with the MariaDB tools, and propose a migration. Do not run any DDL.

## 3. Verify before applying

* Re-run `vdb-sqa --explain "<query>"` after creating the index on a staging copy or replica.
* Apply DDL through your normal migration process, not through the agent.
* Re-run the advisor after a full business cycle before dropping "unused" indexes.
