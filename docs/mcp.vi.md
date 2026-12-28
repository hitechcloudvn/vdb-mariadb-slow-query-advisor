> [English](mcp.md) | **Tiếng Việt**

# Dùng công cụ cùng máy chủ MCP chính thức của MariaDB

Plugin AI chính thức của MariaDB ([mariadb/ai-plugins](https://github.com/mariadb/ai-plugins),
<https://ai-plugins.mariadb.org>) cung cấp skill và máy chủ MCP bên trong `mariadb-shell` cho các
coding agent. Công cụ tư vấn này là một chương trình dòng lệnh độc lập. Hai thứ bổ sung cho nhau:

| | MCP chính thức của MariaDB (mariadb-shell) | vdb-sqa |
|---|---|---|
| Mục đích | agent truy cập cơ sở dữ liệu tương tác | báo cáo hiệu năng chỉ đọc, chạy lặp lại được |
| Đầu ra | lệnh gọi công cụ trong phiên agent | file Markdown/JSON để xem lại, so sánh, lưu trữ |
| Ghi dữ liệu | theo cấu hình của chính nó | không bao giờ (chỉ cho SELECT + phiên chỉ đọc) |

Máy chủ Python cũ `MariaDB/mcp` đã ngừng phát triển (từ 3/11/2026); hãy dùng plugin chính thức.

## 1. Cài plugin chính thức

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

Cấu hình một lần bằng `mariadb-shell -- mcp setup` (danh sách kết nối được phép, mật khẩu trong kho
bí mật của shell, các đường dẫn được phép). Làm theo khuyến nghị của upstream: mỗi kết nối MCP dùng
một tài khoản riêng với quyền tối thiểu — tài khoản `sqa_reader` trong
[examples/advisor-user.sql](../examples/advisor-user.sql) phù hợp cho việc tối ưu hiệu năng.

## 2. Tạo báo cáo cho agent đọc

```bash
vdb-sqa --schema shop --format json --redact -o reports/shop-$(date +%F).json
```

Thêm thư mục `reports/` vào danh sách đường dẫn được phép trong `mariadb-shell -- mcp setup` (hoặc mở
file trực tiếp trong agent) rồi yêu cầu, ví dụ:

> Đọc reports/shop-2026-12-29.json. Với mỗi vấn đề mức HIGH, hãy kiểm tra định nghĩa bảng và kế hoạch
> truy vấn bằng công cụ MariaDB, rồi đề xuất migration. Không chạy bất kỳ câu DDL nào.

## 3. Kiểm chứng trước khi áp dụng

* Chạy lại `vdb-sqa --explain "<câu truy vấn>"` sau khi tạo chỉ mục trên bản staging hoặc replica.
* Áp dụng DDL qua quy trình migration thông thường, không để agent tự chạy.
* Chạy lại công cụ sau trọn một chu kỳ nghiệp vụ trước khi xoá các chỉ mục "không dùng".
