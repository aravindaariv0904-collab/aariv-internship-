# AARIV Career OS — Phase 9 Performance & Reliability Report

**Measured Date:** 2026-12-24  
**Benchmark Script:** `infrastructure/monitoring/benchmark_performance.py`  
**Test Conditions:** Single-process FastAPI (`TestClient` ASGI in-process) connected to local PostgreSQL 16 (`pgvector 1.0.0`, Docker container `aariv-career-os-postgres`), Python 3.12.16, Linux VM, Argon2id (`time_cost=3, memory_cost=65536`), isolated subprocess PyMuPDF extractor, SQLAlchemy connection pool (`pool_size=5, max_overflow=10`).

---

## 1. Measured API & Workflow Latencies

| Operation | Iterations | Min (ms) | Median (ms) | Max (ms) | Assessment |
|---|---:|---:|---:|---:|---|
| `GET /api/v1/health/live` | 10 | 8.08 | **9.19** | 13.60 | Fast liveness probe |
| `GET /api/v1/health/ready` (DB + pgvector) | 10 | 11.73 | **13.83** | 22.88 | Healthy DB probe |
| `POST /api/v1/auth/register` (Argon2id) | 1 | 391.91 | **391.91** | 391.91 | Expected Argon2id cost |
| `POST /api/v1/auth/login` (Argon2id) | 3 | 186.18 | **213.12** | 214.67 | Strong brute-force resistance |
| `GET /api/v1/dashboard/summary` | 10 | 38.68 | **41.60** | 118.52 | Responsive (<50ms median) |
| `GET /api/v1/system/readiness-audit` | 5 | 37.71 | **39.10** | 385.93 | Fast live 11-check audit |
| `GET /api/v1/opportunities` (filter + sort) | 10 | 34.33 | **38.23** | 50.97 | Responsive indexed queries |
| `POST /api/v1/opportunities/{id}/evaluate-eligibility` | 5 | 41.93 | **45.67** | 55.48 | Deterministic Python speed |
| `POST /api/v1/funding/calculate` | 10 | 21.90 | **23.55** | 27.04 | Exact `Decimal` calculation |
| `POST /api/v1/resumes` + isolated PyMuPDF (2-page PDF) | 1 | 3884.21 | **3884.21** | 3884.21 | Dominated by spawned subprocess startup (security isolation) |
| `POST /api/v1/resumes` + isolated PyMuPDF (10-page PDF) | 1 | 4381.51 | **4381.51** | 4381.51 | Scales linearly (+0.5s for +8 pages); well inside 10s cap |
| Application prep + question extraction + drafting | 1 | 383.47 | **383.47** | 383.47 | Fast deterministic drafting |
| `POST /api/v1/inbox/seed-samples` (classify + notify) | 1 | 141.87 | **141.87** | 141.87 | 4 emails classified + lock-screen alerts |
| `GET /api/v1/notifications` | 10 | 24.94 | **30.79** | 143.60 | Fast indexed history |
| `GET /api/v1/account/export` | 5 | 39.68 | **47.96** | 67.36 | Full portable JSON export |
| `DELETE /api/v1/account` (cascade) | 1 | 71.97 | **71.97** | 71.97 | Clean FK cascade removal |

---

## 2. Concurrency, Memory & Frontend Bundle Metrics

- **Concurrent Read Stress (8 threads × 5 requests = 40 authenticated `/dashboard/summary` calls):**
  - Success rate: **40 / 40 (`100% HTTP 200`)**
  - Total wall time: **1,810.82 ms** (`22.1 req/s`)
  - Zero deadlocks, zero connection pool exhaustion errors.
- **Peak Backend Process RSS Memory:** **218.6 MB** (includes in-process FastAPI + PyMuPDF + SQLAlchemy + benchmark driver; fits within Render Free Tier's `512 MB` RAM limit with `--workers 1`).
- **Frontend Production Build (`next build`, Next.js 15.5.31):**
  - Shared First Load JS: **103 kB**
  - Route First Load JS range: **104 kB – 118 kB** across all 15 static prerendered routes (`/inbox`: `118 kB`, `/notifications`: `118 kB`, `/opportunities`: `118 kB`, `/settings`: `115 kB`).

---

## 3. Bottleneck Analysis & Recommendations

1. **Isolated PDF Extraction (~3.9–4.4s):** Caused intentionally by spawning a fresh OS subprocess (`multiprocessing` spawn + `RLIMIT_CPU=8s` + 10s wall timeout) per upload to contain malicious PDFs. Because resume uploads are infrequent user actions, keeping process isolation is the right security trade-off; no premature optimization needed.
2. **Free-Tier Cold Starts (Not Measured Locally):** Cloud free tiers (Render Free Web Service + Neon Free PostgreSQL) will add 15–60s cold-start latency after 15 minutes of inactivity. The frontend should expect occasional cold-start delays on first wake-up.
