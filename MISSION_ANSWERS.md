# Day 14 Lab - Mission Answers

> **Student Name:** Hồ Anh Tú  
> **Student ID:** 2A202603811  
> **Class:** L3B  
> **Date:** 2026-11-26  

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

1. **Hardcode secrets:** `01-localhost-vs-production/develop/app.py:17-18` gán trực tiếp `OPENAI_API_KEY` và `DATABASE_URL` trong source code. Trong `01-localhost-vs-production/production/config.py:27,32`, `Settings` đọc các giá trị này từ environment variables qua `os.getenv`; `config.py:37-46` kiểm tra cấu hình và fail fast nếu thiếu `AGENT_API_KEY` trong production (các dòng `42-43`).
2. **Không quản lý cấu hình tập trung:** `develop/app.py:21-22` đặt cứng `DEBUG = True` và `MAX_TOKENS = 500`. `production/config.py:14-50` gom cấu hình trong dataclass `Settings`, lấy giá trị từ environment variables và xác thực khi khởi tạo.
3. **Logging không có cấu trúc và làm lộ secret:** `develop/app.py:33-34,38` dùng `print()` để ghi log; riêng dòng 34 in `OPENAI_API_KEY`. `production/app.py:28-32` cấu hình logging theo định dạng JSON; `app.py:111-122` chỉ ghi metadata như độ dài câu hỏi/phản hồi và IP client, không ghi nội dung secret.
4. **Thiếu health/readiness endpoints:** `develop/app.py:42-43` không định nghĩa endpoint kiểm tra trạng thái. `production/app.py:135-161` cung cấp `/health` và `/ready`; `app.py:164-173` cung cấp `/metrics` để xuất thông tin cơ bản.
5. **Cấu hình server cố định cho localhost:** `develop/app.py:49-53` chạy với `host="localhost"`, `port=8000`, `reload=True`. `production/app.py:194-199` lấy `host`, `port` và `debug` từ `settings` (`host` mặc định là `0.0.0.0` trong `production/config.py:17`, cổng đọc từ `PORT`); `reload` chỉ bật khi `settings.debug` bật.
6. **Không có xử lý shutdown có kiểm soát:** `develop/app.py` không định nghĩa graceful shutdown. `production/app.py:40-67` dùng `lifespan` để quản lý vòng đời và đặt `is_ready = False` khi bắt đầu shutdown; `app.py:180-189` đăng ký handler cho `SIGTERM`. Handler ghi nhận signal, còn Uvicorn xử lý quá trình dừng; phần `lifespan` cho phép ứng dụng chạy cleanup và cập nhật readiness.

### Exercise 1.2: Test output (develop & production)

**Develop — gửi câu hỏi qua query parameter:**

```bash
curl -i -X POST "http://localhost:8000/ask?question=Hello"
```

Kết quả đã quan sát:

```http
HTTP/1.1 200 OK
```

```json
{"answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

**Production — kiểm tra health, readiness và gửi JSON tới `/ask`:**

```bash
curl -i http://localhost:8000/health
curl -i http://localhost:8000/ready
curl -i -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d '{"question":"Hello"}'
```

Kết quả đã quan sát: cả ba request đều trả về `HTTP/1.1 200 OK`.

- `GET /health`: body có `"status":"ok"`.
- `GET /ready`: `{"ready":true}`.
- `POST /ask`: `{"question":"Hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","model":"gpt-4o-mini"}`.

Ở bản develop, chữ ký endpoint nhận `question` như một query parameter, nên request dùng `?question=Hello`. Bản production nhận `Request` rồi đọc JSON body bằng `await request.json()` (`production/app.py:102-105`), vì vậy câu hỏi được gửi trong body JSON.

### Exercise 1.3: Comparison table & key concepts

| Feature | Develop | Production | Tại sao quan trọng? |
|---|---|---|---|
| Config | `DEBUG`, `MAX_TOKENS`, secrets và địa chỉ server được ghi trực tiếp trong code (`develop/app.py:17-22,49-53`). | `Settings` đọc cấu hình từ environment variables; có validation (`production/config.py:14-50`). | Có thể thay đổi cấu hình theo môi trường mà không sửa source code; secrets không cần nằm trong repository. |
| Health check & Readiness | Không có endpoint health/readiness (`develop/app.py:42-43`). | Có `/health`, `/ready` và `/metrics` (`production/app.py:135-173`). | Nền tảng có thể kiểm tra tiến trình còn sống và load balancer có thể chỉ chuyển traffic tới instance đã sẵn sàng. |
| Logging | `print()` ghi câu hỏi, phản hồi và API key (`develop/app.py:33-38`). | Logging JSON; log request/response metadata, không log secrets (`production/app.py:28-32,111-122`). | Log có cấu trúc dễ tìm kiếm, phân tích; tránh làm lộ thông tin nhạy cảm. |
| Shutdown | Không định nghĩa xử lý shutdown riêng. | Có `lifespan` cleanup và handler nhận `SIGTERM` (`production/app.py:40-67,180-189`). | Cho request đang xử lý cơ hội hoàn tất và cho ứng dụng dọn dẹp tài nguyên khi instance bị dừng. |
| Network/Port & Reload | `localhost:8000`, bật `reload=True` cố định (`develop/app.py:49-53`). | Dùng `settings.host`, `settings.port`; reload theo `settings.debug` (`production/app.py:194-199`). | Bind `0.0.0.0` để nhận kết nối trong container; cổng có thể theo môi trường deploy, còn reload phục vụ chế độ debug. |
| Input validation & CORS | Nhận câu hỏi qua query parameter, không có kiểm tra trường rỗng hay cấu hình CORS. | Đọc JSON body, trả `422` nếu thiếu câu hỏi (`production/app.py:102-108`); cấu hình CORS từ `allowed_origins` (`app.py:76-82`, `config.py:33-35`). | Kiểm tra input giúp API xử lý request sai rõ ràng; CORS giới hạn các web origin được phép gọi API từ trình duyệt. |

**Vì sao hardcode secrets nguy hiểm?** Khi secret nằm trong source code, nó có thể bị lộ qua Git, log, bản build hoặc quyền truy cập repository. Người khác có thể dùng credential đó để truy cập dịch vụ hoặc phát sinh chi phí; đọc secret từ environment variables giúp tách credential khỏi code và thay đổi chúng mà không cần sửa ứng dụng.

**Vì sao cần `/health` và `/ready`?** `/health` cho biết tiến trình còn hoạt động để nền tảng phát hiện và khởi động lại instance bị lỗi. `/ready` cho biết ứng dụng đã sẵn sàng nhận traffic, giúp load balancer tránh gửi request trong lúc khởi động hoặc khi ứng dụng chưa phục vụ được.

**Vì sao graceful shutdown (`SIGTERM` + `lifespan`) quan trọng?** Nền tảng thường gửi `SIGTERM` khi thay thế hoặc dừng instance; shutdown có kiểm soát giúp request đang chạy hoàn tất và cho ứng dụng đóng tài nguyên, cập nhật trạng thái readiness. `lifespan` thực hiện phần cleanup của ứng dụng; handler trong ví dụ ghi nhận signal để Uvicorn tiếp tục quản lý việc dừng.

## Part 2: Docker

### Exercise 2.1: Dockerfile questions

1. **Base image:** `02-docker/develop/Dockerfile:8` dùng `python:3.11`, bản Python đầy đủ có dung lượng khoảng 1 GB.
2. **Working directory:** `WORKDIR /app` tại dòng 11 đặt thư mục làm việc trong container thành `/app`.
3. **Vì sao copy `requirements.txt` trước source code?** Docker build image theo từng layer. Khi `requirements.txt` không đổi, Docker có thể dùng lại layer `pip install`; nếu chỉ source code thay đổi thì không phải cài lại dependencies ở mỗi lần build.
4. **`CMD` và `ENTRYPOINT` khác nhau thế nào?** `CMD` đặt command hoặc arguments mặc định và có thể dễ dàng bị ghi đè khi chạy `docker run`. `ENTRYPOINT` xác định executable chính của container; arguments truyền vào `docker run` được nối thêm thành arguments cho executable đó.

### Exercise 2.2: Build and test develop container

Build image và chạy container:

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -p 8000:8000 my-agent:develop
```

Gửi request đã quan sát:

```bash
curl -i -X POST "http://localhost:8000/ask?question=What%20is%20Docker%3F"
```

Kết quả:

```http
HTTP/1.1 200 OK
```

```json
{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: Multi-stage build & Image size comparison

`02-docker/production/Dockerfile` dùng multi-stage build:

- **Stage 1 — `builder` (`python:3.11-slim`):** cài công cụ build `gcc` và `libpq-dev`, sau đó chạy `pip install --no-cache-dir --user -r requirements.txt` để cài packages vào `/root/.local`.
- **Stage 2 — `runtime` (`python:3.11-slim`):** tạo user không phải root `appuser`; dùng `COPY --from=builder` để lấy packages đã cài từ `/root/.local`; chỉ copy `main.py` và `utils/mock_llm.py` vào ứng dụng; cấu hình `HEALTHCHECK` và khởi chạy bằng `uvicorn`.
- **Vì sao image nhỏ hơn:** stage runtime không mang theo build tools (`gcc`, `libpq-dev`) hay apt lists của stage builder. Base image `python:3.11-slim` cũng nhỏ hơn bản đầy đủ `python:3.11` dùng cho develop.

Kích thước đo được bằng `docker images`:

| Image | Kích thước báo cáo | Content Size |
|---|---:|---:|
| `my-agent:develop` | **1.67 GB (1670 MB)** | 426 MB |
| `my-agent:advanced` | **240 MB** | 57.4 MB |

Theo disk usage được báo cáo, chênh lệch là **-1,430 MB (khoảng 85.6% nhỏ hơn)**, từ 1.67 GB xuống 240 MB.

### Exercise 2.4: Docker Compose stack

```text
Client (host:80/443)
        |
        v
nginx (reverse proxy, rate limit 10r/s, burst 20, security headers)
        |
        v
+--------- internal bridge network (service-name DNS) ---------+
|                                                               |
|  agent:8000 (FastAPI, depends_on redis & qdrant healthy)      |
|       |                                                       |
|       +------------------+                                    |
|       v                  v                                    |
|  redis:6379          qdrant:6333                              |
|       |                  |                                    |
|       v                  v                                    |
|  redis_data          qdrant_data                              |
+---------------------------------------------------------------+
```

Các service giao tiếp qua bridge network của Docker Compose, dùng tên service làm DNS hostname: agent kết nối Redis tại `redis://redis:6379/0` và Qdrant tại `http://qdrant:6333`; Nginx dùng upstream `http://agent_backend`, được cấu hình trỏ tới `agent:8000`. Agent phụ thuộc vào Redis và Qdrant ở trạng thái healthy. Chỉ Nginx publish cổng 80/443 ra host; agent, Redis và Qdrant không publish port trực tiếp ra host.

Kết quả test qua Nginx đã quan sát:

- `GET http://localhost/health` → `HTTP/1.1 200 OK`; header `Server: nginx` và `X-Frame-Options: DENY`; body:

  ```json
  {"status":"ok","uptime_seconds":7.1,"version":"2.0.0","timestamp":"2026-11-26T09:30:20.870880"}
  ```

- `POST http://localhost/ask` với JSON `{"question": "Explain microservices"}` → `HTTP/1.1 200 OK`; body:

  ```json
  {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
  ```

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment

- **Public URL:** https://lab14-production-c15215fe.up.railway.app
- **Screenshots:** [Deployment dashboard](screenshots/dashboard.png), [Service running](screenshots/running.png), [Test results](screenshots/test.png).
- **Kết quả xác minh CP6 đã quan sát:** `/health` trả `200`; `/ready` trả `200`, xác nhận ứng dụng kết nối Redis của Railway; `POST /ask` không có API key trả `401`, còn request có header `X-API-Key` trả `200`. Lệnh `python check_production_ready.py --static-only --public-url https://lab14-production-c15215fe.up.railway.app` cũng xác nhận `/health -> 200`.

### So sánh `railway.toml` và `render.yaml`

`06-lab-complete/railway.toml` là cấu hình TOML theo từng service, chỉ khai báo `[build]` với `builder = "DOCKERFILE"` và `[deploy]` với `healthcheckPath = "/health"`. File này không khai báo database hoặc environment variables; Railway quản lý Redis và biến môi trường ở cấp project/service, trong đó `REDIS_URL` tham chiếu `${{Redis.REDIS_URL}}`.

`06-lab-complete/render.yaml` là YAML Blueprint mô tả `services`, gồm web service dùng Docker và `healthCheckPath: /health`, cùng schema `envVars`. Secret được khai báo bằng `sync: false` hoặc `generateValue: true` để giá trị không nằm trong Git; Blueprint cũng có thể khai báo managed datastores.

Hai nền tảng tổ chức cấu hình khác nhau: Railway tách build/deploy theo service khỏi phần nối service ở cấp project; Render Blueprint tập trung hạ tầng và schema biến môi trường trong một YAML khai báo để có thể triển khai lặp lại.

### Exercise 3.3: GCP Cloud Run (`cloudbuild.yaml` & `service.yaml`)

- Theo mô tả trong `03-cloud-deployment/production-cloud-run/cloudbuild.yaml`, pipeline chạy khi push lên `main` và gồm bốn bước nối tiếp: `test` chạy `pytest tests/` trong `python:3.11-slim`; `build` tạo image tag `$COMMIT_SHA` và `latest` với `--cache-from`; `push` đẩy mọi tag lên `gcr.io/$PROJECT_ID/ai-agent`.
- Bước `deploy` dùng `gcloud run deploy` tại `asia-southeast1`, cấu hình 1–10 instances, RAM `512Mi`, và lấy `OPENAI_API_KEY` từ Secret Manager.
- `03-cloud-deployment/production-cloud-run/service.yaml` khai báo Knative `Service` với `containerConcurrency: 80`, CPU/memory requests và limits, cùng secret `secretKeyRef` cho `OPENAI_API_KEY` và `AGENT_API_KEY`.
- Manifest cũng cấu hình `livenessProbe` tại `/health` và `startupProbe` tại `/ready`.

## Part 4: API Security

### Exercise 4.1: API Key authentication

Trong `04-api-gateway/develop/app.py`, `APIKeyHeader(name="X-API-Key", auto_error=False)` tại dòng 36 đọc API key từ header `X-API-Key`. Dependency `verify_api_key` tại dòng 39–54 kiểm tra key và được inject vào endpoint `POST /ask` qua `Depends(verify_api_key)` tại dòng 70. Thiếu key trả về `401 Unauthorized`; key không đúng trả về `403 Forbidden`.

`API_KEY` được lấy từ `os.getenv("AGENT_API_KEY", ...)` tại dòng 35. Để rotate key, cập nhật `AGENT_API_KEY` trong environment hoặc cài đặt của nền tảng rồi restart hoặc rolling-deploy ứng dụng. Khi cần chuyển đổi không gián đoạn, có thể tạm chấp nhận key cũ và key mới trong giai đoạn chuyển tiếp, sau đó thu hồi key cũ.

Các kết quả `curl -i` đã quan sát khi cấu hình `AGENT_API_KEY=secret-key-123`:

- **Thiếu key:**

  ```http
  HTTP/1.1 401 Unauthorized
  ```

  ```json
  {"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
  ```

- **Key sai (`wrong-key`):**

  ```http
  HTTP/1.1 403 Forbidden
  ```

  ```json
  {"detail":"Invalid API key."}
  ```

- **Key hợp lệ (`secret-key-123`):**

  ```http
  HTTP/1.1 200 OK
  ```

  ```json
  {"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
  ```

### Exercise 4.2 & 4.3: JWT authentication & Rate limiting

**JWT authentication:** Client gửi `POST /auth/token` với username/password demo `student`/`demo123`. Server xác thực thông tin với `DEMO_USERS`, sau đó ký JWT bằng `HS256`; payload có `sub`, `role`, `iat`, `exp` và token hết hạn sau 60 phút. Client gửi token khi gọi `POST /ask` qua header `Authorization: Bearer <REDACTED_JWT_TOKEN>`. Dependency `verify_token` xác thực chữ ký và thời hạn: thiếu hoặc hết hạn trả về `401`, token không hợp lệ trả về `403`. Không ghi JWT thật vào báo cáo.

**Rate limiting:** `04-api-gateway/production/rate_limiter.py` dùng thuật toán **Sliding Window Counter** với `collections.deque` lưu timestamps; mỗi lần kiểm tra sẽ loại bỏ timestamps cũ hơn `window_seconds = 60` (`rate_limiter.py:27,39-40`). `rate_limiter_user` giới hạn **10 requests/minute** và `rate_limiter_admin` giới hạn **100 requests/minute** (`rate_limiter.py:86-87`). Tại `app.py:141`, ứng dụng chọn limiter theo role: admin dùng `rate_limiter_admin`, role còn lại dùng `rate_limiter_user`.

Kết quả `curl -i` đã quan sát:

- **Không gửi token:**

  ```http
  HTTP/1.1 401 Unauthorized
  www-authenticate: Bearer
  ```

  ```json
  {"detail":"Authentication required. Include: Authorization: Bearer <token>"}
  ```

- **Gửi 12 request với token của student:**
  - Request 1 → `HTTP/1.1 200 OK`; `"requests_remaining":9`, `"budget_remaining_usd":1.9e-05`.
  - Request 10 → `HTTP/1.1 200 OK`; `"requests_remaining":0`, `"budget_remaining_usd":0.000191`.
  - Request 11 và 12 → `HTTP/1.1 429 Too Many Requests`; headers `x-ratelimit-limit: 10`, `x-ratelimit-remaining: 0`, `retry-after: 59`; body:

    ```json
    {"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
    ```

### Exercise 4.4: Cost guard

`04-api-gateway/production/cost_guard.py` kiểm tra ngân sách trước khi gọi LLM bằng `check_budget` (dòng 60–91). Nếu vượt ngân sách ngày tổng thể, request bị chặn với `503`; nếu vượt ngân sách ngày của user, trả về `402 Payment Required`. Khi mức dùng đạt 80% ngân sách user, Cost Guard ghi warning log.

Sau khi gọi LLM, `record_usage` (dòng 93–110) cộng dồn input/output tokens và tính USD cost bằng `PRICE_PER_1K_INPUT_TOKENS` và `PRICE_PER_1K_OUTPUT_TOKENS`. Bản demo lưu các bản ghi trong dict `_records` ở bộ nhớ tiến trình, nên dữ liệu không được chia sẻ giữa các instance và không tồn tại sau khi tiến trình khởi động lại. Ở Part 6, Redis giải quyết vấn đề lưu trữ bằng key `budget:{user_id}:{YYYY-MM}` cùng thao tác atomic `INCRBYFLOAT` và `EXPIRE`.

Rate Limit và Cost Guard bảo vệ hai giới hạn khác nhau. Rate Limit kiểm soát số request mỗi phút để bảo vệ throughput và năng lực hệ thống trước burst hoặc DoS; Cost Guard giới hạn tổng chi phí LLM trong ngày/tháng, kể cả khi request đến chậm nhưng đều hoặc mỗi request dùng nhiều tokens.

## Part 5: Scaling & Reliability

### Exercise 5.1 & 5.2: Health checks & Graceful shutdown

**Liveness và readiness trả lời hai câu hỏi khác nhau:**

- `/health` là **Liveness probe**: kiểm tra process/container còn hoạt động không. Trong `05-scaling-reliability/develop/app.py:104-144`, endpoint trả trạng thái cùng các kiểm tra cơ bản như memory; theo cấu hình health check, platform restart container nếu nhận non-200 hoặc timeout.
- `/ready` là **Readiness probe**: kiểm tra instance có thể nhận traffic chưa. Trong bản develop (`app.py:147-168`), `_is_ready = False` khi ứng dụng đang startup hoặc shutdown dẫn tới `503`; khi ready, endpoint trả `{"ready":true,"in_flight_requests":...}`. Bản production (`production/app.py:208-215`) ping Redis và trả `503` nếu Redis không khả dụng. Load balancer ngừng route request mới tới instance chưa ready mà không cần restart process.

**Graceful shutdown:** Khi nhận `SIGTERM`, handler (`develop/app.py:175-187`) ghi log signal 15; Uvicorn tiếp tục gọi shutdown của FastAPI `lifespan`. Lifespan đặt `_is_ready = False`, sau đó chờ tối đa 30 giây để `_in_flight_requests` hoàn tất rồi ghi nhận shutdown hoàn tất (`app.py:41-66`); Uvicorn được cấu hình `timeout_graceful_shutdown=30` (`app.py:193-199`). Như vậy instance ngừng nhận công việc mới và có thời gian xử lý các request đang chạy trước khi thoát.

Kết quả test đã quan sát trên `05-scaling-reliability/develop/app.py`:

- `GET /health` → `200 OK`; response có `"status":"ok"` và `"checks":{"memory":{"status":"ok","used_percent":11.2}}`.
- `GET /ready` → `200 OK`; `{"ready":true,"in_flight_requests":1}`.
- `POST /ask?question=Long%20task` → `200 OK`.
- `kill -TERM $PID` → log đã quan sát:

  ```text
  Shutting down
  🔄 Graceful shutdown initiated...
  ✅ Shutdown complete
  Received signal 15 — uvicorn will handle graceful shutdown
  ```

### Exercise 5.3 - 5.5: Stateless design, Load balancing & Redis session test

Giữ session/history trong RAM, ví dụ bằng in-memory dict, không phù hợp khi scale nhiều instances: mỗi container có RAM riêng. Nếu request đầu tiên tới Instance A nhưng request tiếp theo tới Instance B, B không có state đã lưu ở A và mất session/history của người dùng.

Bản production lưu session trong Redis dưới key `session:{session_id}` với TTL 3600 giây (`05-scaling-reliability/production/app.py:59-90`). Nginx dùng Docker DNS resolver `127.0.0.11` để round-robin các container `agent:8000`; proxy thêm header `X-Served-By` và thử upstream khác khi gặp lỗi, timeout hoặc HTTP 503 (`production/nginx.conf:4-24`). Compose publish Nginx ở host port `8080` (`production/docker-compose.yml:65-74`).

**Chi tiết K5:** API chạy `POST /chat` qua port `8080`, không phải `/ask` qua port `80`. `test_stateless.py` gửi 5 câu hỏi tuần tự trong cùng một session rồi đọc `/chat/{session_id}/history`; bài test này không kill instance (`production/test_stateless.py:17,41-47,51-82`).

Kết quả đã quan sát khi chạy `docker compose -p k5-day14-scaling up -d --build --scale agent=3` và `python test_stateless.py`:

- Có 3 agent containers healthy: `k5-day14-scaling-agent-1`, `k5-day14-scaling-agent-2`, `k5-day14-scaling-agent-3`; `redis-1` healthy; `nginx-1` publish `0.0.0.0:8080->80/tcp`.
- Session ID: `cc4566d6-d567-4fac-9e3b-75ee60710eef`.
- 5 request được phục vụ qua cả 3 instances:
  - Request 1: `[instance-de6000]`
  - Request 2: `[instance-ddb478]`
  - Request 3: `[instance-fd4242]`
  - Request 4: `[instance-de6000]`
  - Request 5: `[instance-ddb478]`
- `GET /chat/cc4566d6-d567-4fac-9e3b-75ee60710eef/history` → `Total messages: 10`; đủ 5 user messages và 5 assistant messages được giữ qua Redis.
- `docker compose logs --tail=5 agent` xác nhận các request `POST /chat` trả `200 OK` được phân phối qua `agent-1`, `agent-2` và `agent-3`.

## Part 6: Final Project — Check Output

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

## AI log

AI đã hỗ trợ phân tích `01-localhost-vs-production/develop/app.py` và `01-localhost-vs-production/production/app.py` cùng `production/config.py`, đối chiếu line number với nội dung file và sắp xếp câu trả lời Part 1. Sinh viên đã tự chạy các local server, thực hiện các lệnh curl và xác nhận các output được ghi ở Exercise 1.2. Với Part 2, AI hỗ trợ đối chiếu chi tiết Dockerfile/Compose và định dạng câu trả lời từ số đo `docker images` cùng output curl qua Nginx do sinh viên đã chạy và xác nhận. Với Part 4, AI hỗ trợ phân tích `auth.py`, `rate_limiter.py`, `cost_guard.py` và định dạng các kết quả curl `401`/`403`/`200`/`429` thực tế của sinh viên, trong đó JWT được che bằng placeholder. Với Part 5, AI hỗ trợ phân tích code trong `05-scaling-reliability/` và tóm tắt output SIGTERM graceful shutdown cùng kết quả `test_stateless.py` thực tế của sinh viên khi chạy 3 instances. Với Part 6, AI hỗ trợ thiết kế và triển khai các TODO trong `06-lab-complete/app/*`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `railway.toml` và `render.yaml`. Sinh viên đã chạy `python check_production_ready.py` (có Docker) trong WSL2 và xác nhận `PASS 12/12 (43/43 checks passed)`. Với Part 3 / CP6, AI hỗ trợ xử lý thông tin triển khai Railway (`PORT=8080`, URL HTTPS và tham chiếu biến Redis) và trình bày `DEPLOYMENT.md` cùng câu trả lời Part 3, gồm so sánh Railway/Render và tóm tắt pipeline Cloud Run. Sinh viên đã deploy lên Railway và xác nhận các trạng thái `200 / 200 / 401 / 200`.

Với Part 7 / CP7 & CP8 (Benchmark & Observability), AI hỗ trợ xử lý vấn đề dependencies trong production Dockerfile (`--prefix=/install`), sắp xếp lệnh load test và eval, phân tích dữ liệu concurrency/tail latency, giải thích nguyên nhân 502 và downstream queuing delay, đồng thời ghi lại thời gian alert firing trong các chaos test. Sinh viên đã tự chạy các lệnh, chụp đủ 4 ảnh dashboard/trace/alert và xác nhận accuracy eval đạt 100% trên golden dataset.



