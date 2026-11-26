# Deployment Information

## Public URL

https://lab14-production-c15215fe.up.railway.app

## Platform

Railway — service `lab14` và managed `Redis` trong cùng Railway project; ứng dụng được deploy từ `06-lab-complete/`.

## Test Commands

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://lab14-production-c15215fe.up.railway.app/health
# Expected: 200

curl -sS -o /dev/null -w '%{http_code}\n' https://lab14-production-c15215fe.up.railway.app/ready
# Expected: 200

curl -X POST https://lab14-production-c15215fe.up.railway.app/ask -H "Content-Type: application/json" -d '{"question": "Hello"}'
# Expected: 401

curl -X POST https://lab14-production-c15215fe.up.railway.app/ask -H "X-API-Key: YOUR_KEY" -H "Content-Type: application/json" -d '{"user_id": "test", "question": "Hello"}'
# Expected: 200
```

## Environment Variables Set

- `PORT` — Railway cấp tự động (8080).
- `REDIS_URL` — tham chiếu Redis service: `${{Redis.REDIS_URL}}`.
- `AGENT_API_KEY`
- `ENVIRONMENT`
- `RATE_LIMIT_PER_MINUTE`
- `DAILY_BUDGET_USD`
- `MONTHLY_BUDGET_USD`

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
