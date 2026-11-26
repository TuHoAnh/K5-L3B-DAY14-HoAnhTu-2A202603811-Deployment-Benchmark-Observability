# Benchmark & Observability Report — Day 14

**Họ tên:** Hồ Anh Tú  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Windows WSL2 (Ubuntu), Python 3.14.4, Docker Desktop

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Khớp mặc định `--slo-p95-ms 500` của `load_test.py`, giúp giới hạn độ trễ ở nhóm request chậm hơn phần lớn traffic. |
| Error rate `/ask` | < 2.0 % | Khớp mặc định `--slo-error-rate 0.02` của `load_test.py`; giới hạn tỷ lệ request lỗi trong bài load test. |
| Accuracy trên golden dataset | ≥ 80 % | Khớp quality gate mặc định `--min-accuracy 0.8` của `eval/run_eval.py`. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---:|---:|---:|---:|---:|---|
| 1 | 4.13 | 192.5 | 223.2 | 1708.7 | 0.33% | PASS |
| 10 | 39.89 | 191.4 | 219.7 | 1688.0 | 2.00% | PASS |
| 50 | 106.05 | 192.4 | 225.1 | 1702.0 | 1.00% | PASS |
| 100 | 77.65 | 284.5 | 2000.2 | 2214.3 | 2.00% | FAIL (p95 > 500ms) |

**Nhận xét:** RPS không tăng tuyến tính theo concurrency. Throughput tăng từ `4.13` ở concurrency 1 lên `106.05` ở concurrency 50, sau đó giảm còn `77.65` ở concurrency 100 trong khi p95 tăng vọt lên `2000.2 ms`. Kết quả phù hợp với contention trong tiến trình đơn và việc request xếp hàng ở event loop khi tải đồng thời cao.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| 0 | 190.0 | 219.5 | 231.1 |
| 0.03 (mặc định) | 230.2 | 218.1 | 1692.8 |
| 0.1 | 325.3 | 1683.1 | 1716.4 |

**Nhận xét:** p95 và p99 nhạy với tail latency hơn average. Khi `MOCK_SLOW_RATE` tăng lên `0.1`, average tăng từ `190.0 ms` lên `325.3 ms`, còn p95 tăng khoảng `7.7×` lên `1683.1 ms`; vì vậy SLO nên nhắm tới percentile như p95/p99 thay vì chỉ dùng trung bình.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---:|---:|---:|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | TBD |
| Avg tokens / câu | 57.5 | 109.0 | TBD |
| Tổng cost (USD) | $0.00041 | $0.00076 | TBD |
| Cost / câu đúng (USD) | $0.00040995 | $0.00003619 | TBD |
| Quality gate | FAIL | PASS | TBD |

**Những câu v2 trả lời sai ban đầu và cách đã bổ sung vào `KNOWLEDGE_BASE`:**

| ID | Keyword bị thiếu | Bổ sung trong KB |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry kích hoạt bằng `jwt`; câu trả lời phân biệt JWT và API key, nêu token, chữ ký và thời hạn hết hạn. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry kích hoạt bằng `hpa`; câu trả lời nêu CPU, memory và custom metrics mà Kubernetes HPA dùng để scale. |

Cột Agent v2 sau khi sửa KB đang để `TBD`; chưa có kết quả eval sau thay đổi để điền các chỉ số này.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:** Agent v2 tăng average tokens mỗi request gần gấp đôi (`109.0` so với `57.5`) và p95 tăng khoảng `27 ms` (`220.9` so với `194.1 ms`) do retrieval và prompt lớn hơn. Đổi lại, accuracy tăng từ `4.3%` lên `91.3%`, còn cost cho mỗi câu trả lời đúng giảm khoảng `11×` (`$0.00003619` so với `$0.00040995`).

### CI quality gate

Trong GitHub Actions, thêm bước `python eval/run_eval.py --min-accuracy 1.0 --baseline reports/eval_v2.json` và đặt workflow check làm required trước khi merge. Lệnh trả exit code khác `0` nếu accuracy thấp hơn `100%` hoặc có regression so với baseline, nhờ đó CI có thể chặn merge khi chất lượng giảm.

---

## 4. Observability stack (production)

### 4.1 Screenshot

- [ ] Dashboard Grafana khi đang có tải (thấy rõ Golden Signals)
- [ ] Một trace chậm trong Jaeger (thấy span nào chiếm thời gian)
- [ ] Một trace lỗi trong Jaeger (có event `exception`)
- [ ] Trang Alerts của Prometheus với ít nhất 1 alert đang **firing**

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | | | |
| B | `MOCK_SLOW_RATE=0.3` | | | |
| C | `LLM_MODEL=mock-llm-large` | | | |
| D | `docker pause` 1 instance | | | |
| E | `AGENT_VERSION=v1` | | | |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

...

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất bạn tìm được:

- `trace_id`: ...
- Tổng thời gian: ... ms
- Span chiếm nhiều thời gian nhất: ... (... ms, ...%)
- Dòng log tương ứng (grep theo `trace_id`):

```json

```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | | | | | |
| 3 | | | | | |

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

...

---

## 6. Kết luận

- 3 điều bạn học được về benchmark & observability:
  1. ...
  2. ...
  3. ...
- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?

...


