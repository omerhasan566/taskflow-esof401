# TaskFlow API — ESOF401 Final Project (From Code to Production)

**Course:** ESOF401 — Software Deployment and Maintenance (2026–27)  
**Instructor:** Volkan Abur, PhD, PMP  
**Student:** Ömer Hasan (`20222022566`)

## Overview
TaskFlow is a lightweight FastAPI task management microservice built to demonstrate a complete 4-phase modern delivery and observability workflow using free, industry-standard open-source tools:

1. **Packaging:** Docker & Docker Compose (`Dockerfile`, `docker-compose.yml`)
2. **Deployment (CI/CD):** GitHub Actions (`.github/workflows/ci-cd.yml`) — Build, Pytest, Docker Buildx, Smoke Test, and GHCR publish
3. **Monitoring:** Prometheus (`prometheus/prometheus.yml`, `prometheus/alert_rules.yml`) & auto-provisioned Grafana dashboards (`grafana/provisioning/`)
4. **Logging (Bonus 4th Phase):** Grafana Loki & Promtail (`loki/loki-config.yml`, `promtail/promtail-config.yml`) with structured JSON logs

## Architecture
![System Architecture](docs/architecture_diagram.png)

## Quick Start (Reproducible Setup)

### Prerequisites
- Docker Desktop (or Docker Engine + Docker Compose v2)
- Python 3.12+ (optional, for running tests or the traffic script locally)

### 1. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your student ID and local Grafana password (`.env` is ignored by Git so secrets are never committed):

```bash
cp .env.example .env
```

### 2. Start the Full Stack
```bash
docker compose up --build -d
```

Verify that all 5 containers are running:
```bash
docker compose ps
```

### 3. Access the Services
| Service | URL | Purpose |
| :--- | :--- | :--- |
| **TaskFlow API (Swagger UI)** | http://localhost:8000/docs | Interactive API documentation |
| **Health Endpoint** | http://localhost:8000/health | Application status & student info |
| **Prometheus Metrics** | http://localhost:8000/metrics | Raw exposition metrics |
| **Prometheus UI & Alerts** | http://localhost:9090 | Targets, PromQL queries, Alert rules |
| **Grafana Dashboard & Loki** | http://localhost:3000 | Pre-configured dashboard (`ESOF401` folder) & Loki log search |

### 4. Generate Mixed Traffic (Normal, Slow, 404 & 500 Errors)
```bash
python3 scripts/generate_traffic.py
```

Wait ~10 seconds, then open Grafana (`http://localhost:3000`), navigate to **Dashboards -> ESOF401 -> ESOF401 TaskFlow Observability - Omer Hasan**, and inspect the live request rate, p95 latency, 5xx error counter, and Loki log stream.

To filter error logs in **Grafana -> Explore -> Loki**, run:
```logql
{job="taskflow", level="ERROR"}
```
or for warnings:
```logql
{job="taskflow", level="WARNING"}
```

### 5. Run Automated Tests Locally
```bash
pip install -r requirements.txt
pytest -v
```

### 6. Stop & Clean Up
```bash
docker compose down -v
```

## Project Structure
```text
.
├── .github/workflows/ci-cd.yml         # CI/CD pipeline (build, test, package, smoke test, GHCR)
├── app/main.py                         # FastAPI application, JSON logging, /health & /metrics
├── docs/architecture_diagram.png       # System architecture diagram
├── grafana/provisioning/               # Auto-provisioned Prometheus/Loki datasources & dashboard
├── loki/loki-config.yml                # Grafana Loki v3 TSDB configuration
├── prometheus/
│   ├── prometheus.yml                  # Scrape configuration
│   └── alert_rules.yml                 # ServiceDown & HighErrorRate alert rules
├── promtail/promtail-config.yml        # Shared-volume JSON log shipper to Loki
├── scripts/generate_traffic.py         # Traffic simulator (2xx, 404, slow, 500)
├── tests/test_app.py                   # Automated pytest suite
├── Dockerfile                          # Non-root Python 3.12 container image
├── docker-compose.yml                  # Multi-container orchestration
├── .env.example                        # Environment variable template (no secrets in Git)
└── requirements.txt                    # Python dependencies
```
