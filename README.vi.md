<p align="center"><img src="docs/presentation/images/banner-vi.png" alt="Tư vấn truy vấn chậm và index MariaDB: Tìm các câu SELECT tốn kém nhất và đề xuất index, không thay đổi gì trong database"></p>

# Tư vấn truy vấn chậm và index MariaDB

[English](README.md) · **Tiếng Việt**

Công cụ dòng lệnh chỉ đọc cho lập trình viên và người quản trị MariaDB. `vdb-sqa` thu thập các câu SELECT tốn kém, chạy `EXPLAIN`, áp dụng mười quy tắc rồi xuất báo cáo Markdown hoặc JSON kèm đề xuất index, và không bao giờ tự chạy đề xuất đó. Nếu muốn, một mô hình trên cổng AI HiTechCloud giải thích báo cáo đã che dữ liệu bằng tiếng Việt hoặc tiếng Anh. Đã kiểm thử trên MariaDB 10.11, 11.4 và 11.8. Cần Python 3.10 trở lên.

> Dự án độc lập của HiTechCloud. Không phải sản phẩm chính thức của, và không được MariaDB Foundation hay MariaDB plc bảo trợ. MariaDB là nhãn hiệu của MariaDB plc / MariaDB Foundation.

**Showcase**: [tính năng, luồng xử lý, thành phần](docs/presentation/SHOWCASE.vi.md) · **Bài giới thiệu**: [PowerPoint](docs/presentation/vdb-mariadb-slow-query-advisor-vi.pptx), [PDF](docs/presentation/vdb-mariadb-slow-query-advisor-vi.pdf)

<p align="center"><img src="docs/presentation/images/features-vi.png" alt="Báo cáo có những gì: Ba nguồn dữ liệu; Chặn chặt, chỉ đọc; Quy tắc theo kế hoạch; Dọn dẹp index; Markdown hoặc JSON; Giải thích bằng AI (tuỳ chọn)"></p>

## Cách hoạt động

<p align="center"><img src="docs/presentation/images/flow-vi.png" alt="Thu thập → Lọc an toàn → Giải thích → Áp quy tắc → Báo cáo"></p>

## Công cụ kiểm tra gì

| Quy tắc | Nguồn | Ý nghĩa |
|---|---|---|
| `FULL_TABLE_SCAN` | kế hoạch | `access_type=ALL` trên nhiều dòng |
| `FULL_INDEX_SCAN` | kế hoạch | `access_type=index` quét toàn bộ chỉ mục |
| `FILESORT` | kế hoạch | ORDER BY / GROUP BY cần thêm bước sắp xếp |
| `TEMPORARY_TABLE` | kế hoạch | GROUP BY / DISTINCT / UNION tạo bảng tạm |
| `MISSING_COMPOSITE_INDEX` | kế hoạch + SQL | chỉ mục ghép đề xuất: cột so sánh bằng, rồi ORDER BY (hoặc một cột khoảng) |
| `ROWS_EXAMINED_RATIO` | thống kê | đọc nhiều hơn ≥100 lần số dòng trả về |
| `NO_INDEX_USED` | performance_schema | số lần chạy không dùng được chỉ mục tốt |
| `TMP_DISK_TABLE` | performance_schema | bảng tạm bị ghi ra đĩa |
| `REDUNDANT_INDEX` | information_schema | chỉ mục trùng hoặc là tiền tố trái của chỉ mục khác |
| `UNUSED_INDEX` | performance_schema | không có lượt đọc nào từ khi khởi động máy chủ |

Đầu vào: `performance_schema.events_statements_summary_by_digest` (câu mẫu lấy từ
`events_statements_history[_long]`), bảng `mysql.slow_log`, hoặc file slow query log.

## Chỉ đọc ngay từ thiết kế

* Chỉ một câu `SELECT` / `WITH … SELECT` / `UNION` thuần được EXPLAIN. Từ chối `INSERT`, `UPDATE`,
  `DELETE`, DDL, nhiều câu lệnh, `SELECT … INTO`, `FOR UPDATE`, `:=` và các hàm như `SLEEP()`,
  `BENCHMARK()`, `GET_LOCK()`, `LOAD_FILE()`.
* Phiên chạy `SET SESSION TRANSACTION READ ONLY`; mọi `EXPLAIN` nằm trong
  `START TRANSACTION READ ONLY … ROLLBACK`.
* `--analyze` dùng `ANALYZE FORMAT=JSON`, tức là **thực thi** câu SELECT, có giới hạn bằng
  `SET STATEMENT max_statement_time=…`. Nên chạy trên bản sao đọc (replica).
* Các câu `ALTER TABLE` đề xuất chỉ là văn bản trong báo cáo.
* Dùng một tài khoản riêng với quyền tối thiểu ([examples/advisor-user.sql](examples/advisor-user.sql)):

```sql
GRANT SELECT ON shop.* TO 'sqa_reader'@'%';
GRANT SELECT ON performance_schema.* TO 'sqa_reader'@'%';
GRANT SELECT ON mysql.slow_log TO 'sqa_reader'@'%';   -- chỉ cần cho --slow-log-table
```

## Bắt đầu nhanh

```bash
pip install https://github.com/hitechcloudvn/vdb-mariadb-slow-query-advisor/releases/download/v0.1.0/vdb_mariadb_slow_query_advisor-0.1.0-py3-none-any.whl
export SQA_DSN='mariadb://sqa_reader:<mật-khẩu>@<your-vdb-host>:3306/shop?ssl_ca=/duong-dan/ca.pem'
vdb-sqa --schema shop                         # báo cáo Markdown ra màn hình
vdb-sqa --schema shop --format json -o report.json
vdb-sqa --slow-log /duong-dan/slow.log --no-digest --schema shop
vdb-sqa --schema shop --explain "SELECT * FROM orders WHERE customer_id = 42"
```

Thông tin kết nối vDB MariaDB (host, cổng, người dùng, chứng chỉ CA) lấy trong cổng khách hàng
<https://my.hitechcloud.vn>. Khi có `ssl_ca`, chứng chỉ và tên máy chủ đều được xác minh.

Cần bật `performance_schema` để có thống kê digest và kiểm tra chỉ mục không dùng (MariaDB mặc định
tắt). Câu mẫu có giá trị thật (cần cho `EXPLAIN`) lấy từ `events_statements_history_long`, đòi hỏi
bật các consumer `events_statements_current` và `events_statements_history_long`. Nếu không bật
performance_schema, hãy dùng slow query log (`--slow-log-table` hoặc `--slow-log FILE`). Với máy chủ
được quản lý, hãy liên hệ bộ phận hỗ trợ của nhà cung cấp để đổi tham số máy chủ.

### Chạy thử với bộ dữ liệu mẫu

```bash
docker run -d --name sqa-demo -p 3306:3306 -e MARIADB_ROOT_PASSWORD=<mật-khẩu-root> mariadb:11.4 \
  --performance-schema=ON --performance-schema-consumer-events-statements-current=ON \
  --performance-schema-consumer-events-statements-history-long=ON
mariadb -h127.0.0.1 -uroot -p < examples/seed.sql
mariadb -h127.0.0.1 -uroot -p < examples/workload.sql
SQA_DSN='mariadb://root:<mật-khẩu-root>@127.0.0.1:3306/shop' vdb-sqa --schema shop
```

Kết quả mong đợi: quét toàn bảng + filesort trên `orders` với đề xuất
``ALTER TABLE `orders` ADD INDEX `idx_orders_customer_id_status_created_at` (`customer_id`, `status`, `created_at`);``,
bảng tạm cho `GROUP BY`, các chỉ mục trùng và chỉ mục `idx_country` không dùng trên `customers`.

## Giải thích bằng AI (tuỳ chọn)

```bash
export HITECHCLOUD_AI_KEY=...                 # lấy tại https://ai-hub.hitechcloud.vn
export HITECHCLOUD_AI_CHAT_MODEL=<id mô hình> # xem bằng GET /models; không viết cứng tên mô hình
vdb-sqa --schema shop --ai --lang vi          # hoặc --lang en
```

Chỉ báo cáo **đã che** được gửi tới `https://ai-hub.hitechcloud.vn/gateway/v1/chat/completions`
(đổi bằng `HITECHCLOUD_AI_URL`): mọi giá trị literal được thay bằng `?`; tên bảng và cột được giữ.
Cổng AI tương thích OpenAI và đang được triển khai dần; tài liệu: <https://developers.hitechcloud.vn/ai-hub>.

## Dùng với AI agent và máy chủ MCP chính thức của MariaDB

Xem [docs/mcp.vi.md](docs/mcp.vi.md): dùng plugin AI chính thức của MariaDB
([mariadb/ai-plugins](https://github.com/mariadb/ai-plugins)) để agent truy cập cơ sở dữ liệu, và
dùng công cụ này để có báo cáo chỉ đọc, tất định cho agent phân tích.

## Phát triển

[![CI](https://github.com/hitechcloudvn/vdb-mariadb-slow-query-advisor/actions/workflows/ci.yml/badge.svg)](https://github.com/hitechcloudvn/vdb-mariadb-slow-query-advisor/actions/workflows/ci.yml)

Đã kiểm thử trên MariaDB **10.11, 11.4 và 11.8**, các bản LTS mà
[vDB MariaDB](https://hitechcloud.vn/vdb-mariadb/) cung cấp.

```bash
pip install -e '.[dev]'
ruff check . && ruff format --check . && mypy
pytest -m "not integration"
SQA_TEST_ROOT_DSN='mariadb://root:<mật-khẩu>@127.0.0.1:3306' pytest -m integration
```

CI chạy kiểm thử tích hợp trên MariaDB 10.11, 11.4 và 11.8 với bộ tải mẫu và tải lên một báo cáo
ví dụ cho mỗi phiên bản.

## Giấy phép

Apache-2.0, xem [LICENSE](LICENSE).

## Tài liệu dự án

[Giấy phép](LICENSE) · [Chính sách bảo mật](SECURITY.md) · [Đóng góp](CONTRIBUTING.md) · [Quy tắc ứng xử](CODE_OF_CONDUCT.md) · [Hỗ trợ](SUPPORT.md) · [Nhật ký thay đổi](CHANGELOG.md)
