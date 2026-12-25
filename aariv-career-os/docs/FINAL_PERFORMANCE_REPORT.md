# AARIV Career OS — Final Performance & Reliability Report

**Measurement Date (UTC):** 2026-12-24 / 2026-12-25  
**Benchmark Harness:** [`infrastructure/monitoring/benchmark_performance.py`](../infrastructure/monitoring/benchmark_performance.py)  
**Environment:** FastAPI (`Python 3.12.16`) + PostgreSQL 16 (`pgvector`, Docker container `aariv-career-os-postgres`) + Next.js `15.5.31` production bundle (`npm run build` / `npm run start`), SQLAlchemy connection pool (`pool_size=5, max_overflow=10`).

---

## 1. API & Engine Latencies

| Endpoint / Operation | Iterations | Min (ms) | Median (ms) | Max (ms) | Notes |
|---|---:|---:|---:|---:|---|
| `GET /api/v1/health/live` | 10 | 8.08 | **9.19** | 13.60 | Lightweight liveness check |
| `GET /api/v1/health/ready` | 10 | 11.73 | **13.83** | 22.88 | Live PostgreSQL + `pgvector` check |
| `POST /api/v1/auth/register` | 1 | 391.91 | **391.91** | 391.91 | Argon2id (`time_cost=3, memory=64 MiB`) |
| `POST /api/v1/auth/login` | 3 | 186.18 | **213.12** | 214.67 | Deliberate brute-force resistance |
| `GET /api/v1/dashboard/summary` | 10 | 38.68 | **41.60** | 118.52 | Live DB telemetry + audit snippet |
| `GET /api/v1/system/readiness-audit` | 5 | 37.71 | **39.10** | 385.93 | 15 live system & verification checks |
| `GET /api/v1/opportunities` | 10 | 34.33 | **38.23** | 50.97 | Indexed filtering & sorting |
| `POST /api/v1/opportunities/{id}/evaluate-eligibility` | 5 | 41.93 | **45.67** | 55.48 | Deterministic Python rules + DB record |
| `POST /api/v1/funding/calculate` | 10 | 21.90 | **23.55** | 27.04 | Exact `Decimal` calculation |
| `POST /api/v1/resumes` (2-page PDF, isolated PyMuPDF) | 1 | 3884.21 | **3884.21** | 3884.21 | Spawned OS subprocess (`RLIMIT_CPU=8s`) |
| `POST /api/v1/resumes` (10-page PDF, isolated PyMuPDF) | 1 | 4381.51 | **4381.51** | 4381.51 | Linear scaling (+0.5s for +8 pages) |
| Application prep + extraction + evidence drafting | 1 | 383.47 | **383.47** | 383.47 | Deterministic drafting & claim checks |
| `POST /api/v1/inbox/seed-samples` (4 emails) | 1 | 141.87 | **141.87** | 141.87 | Classification, PI quarantine, alert emit |
| `GET /api/v1/notifications` | 10 | 24.94 | **30.79** | 143.60 | Indexed per-user notification history |
| `GET /api/v1/account/export` | 5 | 39.68 | **47.96** | 67.36 | Full portable JSON archive |
| `DELETE /api/v1/account` | 1 | 71.97 | **71.97** | 71.97 | Transactional FK cascade |

---

## 2. Concurrency, Memory & Frontend Bundle Size

- **Concurrent Read Stress Test:** 8 concurrent threads × 5 authenticated `/api/v1/dashboard/summary` calls = **40/40 HTTP `200`** in **1,810.82 ms** (`22.1 req/s`), 0 errors, 0 pool timeouts.
- **Peak Backend RSS Memory:** **218.6 MB** (fits comfortably within Render Free Tier's `512 MB` RAM limit with `--workers 1`).
- **Next.js 15.5.31 Production Build (`2026-12-25`):**
  - Compile time: **3.4 s**, **15/15 static prerendered pages**, **0 TypeScript/lint errors**.
  - Shared First Load JS: **103 kB**.
  - Per-route First Load JS: **104 kB – 118 kB** (`/`: `115 kB`, `/opportunities`: `118 kB`, `/applications`: `118 kB`, `/inbox`: `118 kB`, `/notifications`: `118 kB`, `/profile`: `117 kB`, `/resumes`: `116 kB`, `/automation`: `116 kB`, `/funding`: `115 kB`, `/settings`: `115 kB`, `/login`: `111 kB`, `/register`: `111 kB`).
- **Backup & Restore Timing (`2026-12-25`):** Encrypted `pg_dump` + Fernet encryption + isolated restore verification into `aariv_career_os_restore_test` completed in **~4 seconds** total (`24 tables`, `25 FKs`, `0 orphans`).

---

## 3. Known Bottlenecks & Free-Tier Reliability Trade-Offs

1. **Isolated PDF Parsing (~3.9–4.4 s):** Intentional security boundary using `multiprocessing` spawn with CPU/memory/wall-clock limits to contain untrusted PDFs. Appropriate for infrequent resume uploads.
2. **Free-Tier Cold Starts (Not Measured Locally):** Render Free Web Services spin down after 15 minutes of inactivity and Neon Free PostgreSQL scales to zero after 5 minutes; first request after idle will experience 15–60 seconds wake-up latency.
3. **Database Contention Caution:** Single-instance local testing showed PostgreSQL deadlocks only when two independent test harnesses truncated/migrated the same DB concurrently; normal sequential HTTP/worker traffic showed zero contention.
