# Benchmark & Observability Report — Day 14

**Họ tên:** Hồ Anh Tú  
**MSSV:** 2A202603811  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Windows WSL2 (Ubuntu), Python 3.14.4, Docker Desktop

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Phù hợp ngưỡng tối đa chấp nhận được cho trải nghiệm người dùng tương tác trực tiếp; khớp ngưỡng mặc định của `load_test.py`. |
| Error rate `/ask` | < 2.0 % | Đảm bảo tính sẵn sàng cao, cho phép dung sai tối đa 2% lỗi upstream tạm thời (error budget 2%). |
| Accuracy trên golden dataset | ≥ 80 % | Ngưỡng quality gate bắt buộc trong CI nhằm đảm bảo câu trả lời của agent đạt chuẩn trước khi release. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---:|---:|---:|---:|---:|---|
| 1 | 4.13 | 192.5 | 223.2 | 1708.7 | 0.33% | PASS |
| 10 | 39.89 | 191.4 | 219.7 | 1688.0 | 2.00% | PASS |
| 50 | 106.05 | 192.4 | 225.1 | 1702.0 | 1.00% | PASS |
| 100 | 77.65 | 284.5 | 2000.2 | 2214.3 | 2.00% | FAIL (p95 > 500ms) |

**Nhận xét:** RPS không tăng tuyến tính theo concurrency. Khi tăng concurrency từ 1 đến 50, RPS tăng từ `4.13` lên `106.05 req/s` nhờ tận dụng I/O async. Ở concurrency 100, RPS giảm còn `77.65 req/s` và p95 tăng lên `2000.2 ms` vì tài nguyên CPU/event loop của tiến trình đơn bị quá tải, gây nghẽn hàng đợi (queuing delay).

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| 0 | 190.0 | 219.5 | 231.1 |
| 0.03 | 230.2 | 218.1 | 1692.8 |
| 0.1 | 325.3 | 1683.1 | 1716.4 |

**Nhận xét:** p95 và p99 nhạy nhất với các request chậm bất thường. Average chỉ tăng từ `190 ms` lên `325.3 ms` (khoảng `1.7×`), trong khi p95 tăng từ `219.5 ms` lên `1683.1 ms` (khoảng `7.7×`). Dùng average làm SLO sẽ che giấu trải nghiệm tồi tệ của nhóm 5–10% người dùng gặp tail latency.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---:|---:|---:|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 57.5 | 109.0 | 112.8 |
| Tổng cost (USD) | $0.00041 | $0.00076 | $0.000783 |
| Cost / câu đúng (USD) | $0.00040995 | $0.00003619 | $0.00003406 |
| Quality gate | FAIL | PASS | PASS (0 regression) |

**Những câu v2 trả lời sai ban đầu và cách sửa trong `KNOWLEDGE_BASE`:**

| ID | Keyword bị thiếu | Cách sửa |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry về JWT authentication, gồm các khái niệm token, thời gian hết hạn và xác thực chữ ký. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry về autoscaling (HPA), giải thích scale ngang dựa trên ngưỡng CPU, memory và custom metrics. |

**Nhận xét trade-off:** Agent v2 sử dụng nhiều token hơn (`112.8` so với `57.5` token/câu) và thêm khoảng `20 ms` latency do bước retrieval context. Đổi lại, accuracy tăng từ `4.3%` lên `100%`, giúp cost cho mỗi câu đúng giảm khoảng `12×`, từ `$0.00040995` xuống `$0.00003406`.

### Quality gate trong CI

Trong GitHub Actions, chạy `python eval/run_eval.py --url http://localhost:8002 --min-accuracy 1.0 --baseline reports/eval_v2.json` như một workflow step sau khi agent khởi động. Script trả exit code `1` nếu accuracy không đạt `100%` hoặc có regression so với baseline; cấu hình workflow check là required để tự động chặn merge PR khi chất lượng giảm.

---

## 4. Observability stack (production)

### 4.1 Screenshot

- [x] [Dashboard Grafana khi đang có tải (Golden Signals)](screenshots/grafana-dashboard.png)
- [x] [Một trace chậm trong Jaeger](screenshots/jaeger-slow-trace..png)
- [x] [Một trace lỗi trong Jaeger (event `exception`)](screenshots/jaeger-error-trace.png)
- [x] [Trang Alerts của Prometheus với ít nhất 1 alert đang firing](screenshots/prometheus-alert-firing.png)

### 4.2 Thí nghiệm “phá hệ thống”

| # | Thay đổi | Alert / kết quả | Thời gian từ lúc đổi → firing | Panel phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | ~76s (for: 1m) | Error rate (đỏ > 5%) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` | ~136s (for: 2m) | Latency p95 và Latency & Traffic |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` (pending) | ~60s | Cost burn rate (USD/giờ tăng mạnh) |
| D | `docker pause` 1 instance | `AgentInstanceDown` | ~45s (for: 30s) | Instances up (giảm từ 3 xuống 2) |
| E | `AGENT_VERSION=v1` | Không có alert nào firing | N/A | Bảng version và retrieval hit ratio |

Thí nghiệm E không làm alert firing vì chất lượng câu trả lời giảm nhưng không gây HTTP 5xx hay tăng latency; request vẫn trả HTTP 200 nên các metric hạ tầng không đổi. Trong production, phát hiện loại regression này bằng synthetic eval định kỳ trên golden dataset, phản hồi người dùng (thumbs up/down) và LLM-as-judge đánh giá mẫu ngẫu nhiên.

### 4.3 Debug bằng trace

- `trace_id`: `ac489ac77324e2f25016055f64bb62b3`
- Tổng thời gian: `1701.2 ms` (~1.7s)
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (`1678.0 ms`, ~98.6%)
- Log JSON tương ứng:

```json
{"ts": "2026-11-26T17:11:26.475372+00:00", "level": "INFO", "service": "observable-agent", "instance": "bc1fad0854db", "event": "llm_call", "trace_id": "ac489ac77324e2f25016055f64bb62b3", "span_id": "77a941c6ed72dfb5", "request_id": "7858bdde39fa", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 73, "output_tokens": 35, "cost_usd": 3.2e-05, "llm_ms": 1678.0}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | Aggregated RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 59.09 | 64.88 | 200 | 730 | 1700 | 71 (1.00%) |
| 3 | 60.11 | 66.29 | 190 | 220 | 1700 | 87 (1.10%) |

**Giải thích kết quả:** Scale từ 1 lên 3 instances cải thiện p95 từ `730 ms` xuống `220 ms` và phân bổ tải qua nhiều containers, giảm thời gian nghẽn hàng đợi (queue time). p99 vẫn khoảng `1700 ms` vì tail latency chủ yếu đến từ thời gian xử lý upstream của mock LLM (khoảng `1500 ms` ở slow request); tăng số application instances không rút ngắn thời gian phản hồi của upstream. Số failures đo được là `71 (1.00%)` ở một instance và `87 (1.10%)` ở ba instances.

---

## 6. Kết luận

**Ba điều học được về benchmark và observability:**

1. Percentile (p95, p99) phản ánh trải nghiệm người dùng tốt hơn latency trung bình khi hệ thống có tail latency.
2. Eval tự động bằng golden dataset trong CI là chốt chặn quan trọng để phát hiện regression logic của AI trước khi release.
3. Metrics giúp phát hiện bất thường, traces định vị span gây nghẽn, còn logs hỗ trợ tìm nguyên nhân chi tiết; ba tín hiệu bổ trợ cho nhau.

**Metric và alert nên bổ sung khi đưa agent lên production thật:**

- Theo dõi tỉ lệ cache hit/miss của Redis session và vector database.
- Đếm lỗi upstream LLM `429` để có thể kích hoạt circuit breaker.
- Cảnh báo khi số token trung bình mỗi request tăng đột biến, dấu hiệu có thể đến từ prompt injection hoặc vòng lặp không dừng.

