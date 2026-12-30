<p align="center"><img src="images/banner-vi.png" alt="Tư vấn truy vấn chậm và index MariaDB"></p>

# Showcase: Tư vấn truy vấn chậm và index MariaDB

[English](SHOWCASE.md) · **Tiếng Việt** · [Về README](../../README.vi.md)

Tìm các câu SELECT tốn kém nhất và đề xuất index, không thay đổi gì trong database.

Tải về: [PowerPoint](vdb-mariadb-slow-query-advisor-vi.pptx) · [PDF](vdb-mariadb-slow-query-advisor-vi.pdf)

## Từ trang web chậm đến một index cụ thể

| Trước đây | Với dự án này |
| --- | --- |
| Có người ngồi đọc slow log từng dòng | Câu lệnh được gom theo mẫu và xếp theo mức tốn kém |
| Thêm index theo cảm tính | Mỗi đề xuất bám theo truy vấn: cột so sánh bằng, rồi ORDER BY hoặc một khoảng |
| Index cũ để nguyên vì không ai dám xoá | Liệt kê index trùng, index là tiền tố và index không dùng |

## Báo cáo có những gì

<img src="images/features-vi.png" alt="Ba nguồn dữ liệu; Chặn chặt, chỉ đọc; Quy tắc theo kế hoạch; Dọn dẹp index; Markdown hoặc JSON; Giải thích bằng AI (tuỳ chọn)">

## Báo cáo được tạo thế nào

<img src="images/flow-vi.png" alt="Thu thập → Lọc an toàn → Giải thích → Áp quy tắc → Báo cáo">

## Bên trong công cụ

| Thành phần | Nhiệm vụ |
| --- | --- |
| sources.py, fingerprint.py | Đọc câu lệnh và gom các câu giống nhau |
| safety.py | Quyết định câu SQL nào được EXPLAIN |
| plan.py, rules.py | Đọc kế hoạch và tạo phát hiện |
| indexes.py, usage.py | Đề xuất index, index thừa và không dùng |
| report.py, ai.py | Markdown, JSON và phần giải thích tuỳ chọn |
| examples/ | Tài khoản đọc, dữ liệu và tải demo |
| docs/mcp.vi.md | Dùng báo cáo với AI agent |

## Lấy báo cáo đầu tiên

1. Tạo tài khoản đọc từ examples/advisor-user.sql
2. Đặt SQA_DSN kèm ssl_ca để xác minh máy chủ
3. Chạy vdb-sqa --schema với tên database của bạn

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

## Yêu cầu và giới hạn

- **Cần có số liệu thống kê.** performance_schema mặc định tắt trong MariaDB. Nếu không bật, hãy dùng slow query log
- **--analyze có chạy SELECT.** Tuỳ chọn này thực thi truy vấn, có giới hạn thời gian. Nên dùng trên replica
- **Đề xuất cần được duyệt.** Index giúp đọc nhanh nhưng làm ghi chậm hơn. Hãy thử trước khi áp dụng
- **Cổng AI đang triển khai dần.** Phần giải thích là tuỳ chọn, cần khoá và id mô hình của bạn

## Xem trước bài giới thiệu

[<img src="images/deck-vi.png" alt="Xem trước bài giới thiệu">](vdb-mariadb-slow-query-advisor-vi.pdf)
