# Device Telemetry Platform (Docker + AWS) — Python Edition

A production-style reference project to ingest telemetry from devices (serial/USB/Wi‑Fi/BLE/PLC **via an edge agent**), buffer reliably with **SQS**, store **hot/queryable** data in **PostgreSQL**, archive **raw** payloads in **S3**, and visualize health + alerts in a lightweight dashboard.

This repo is designed to run **fully on localhost** (no AWS account required) using:
- **Docker Compose**
- **LocalStack** (S3 + SQS emulation)
- **PostgreSQL**

> **Local → AWS migration:** You keep the same code and switch endpoints/credentials (LocalStack → AWS), plus deploy containers to EC2/ECS.

---

## Architecture

![Architecture](docs/images/architecture.png)

**Data flow**
1. **Edge Agent (real devices)** reads device interfaces and posts JSON telemetry to the **Ingestion API**.
2. Ingestion validates and **enqueues** telemetry to **SQS**.
3. **Processor** long-polls SQS, then:
   - writes raw payload to **S3** (gzipped JSON)
   - writes latest/aggregates/alerts to **PostgreSQL**
4. **Dashboard** reads PostgreSQL and renders device status, recent telemetry, and alerts.

---

## Tech Stack

### Services (Python)
- **FastAPI** (Ingestion API + Dashboard API/UI)
- **boto3** (S3/SQS client)
- **PostgreSQL** (SQLAlchemy + psycopg2)
- **Jinja2 + Chart.js** (simple dashboard UI)

### Local Cloud Emulation
- **LocalStack**: S3 + SQS

### Deploy on AWS (Phase 1)
- **EC2** (runs containers)
- **S3** (raw telemetry archive)
- **SQS** (buffer)
- **RDS PostgreSQL** (queryable store)
- **CloudWatch** (logs/metrics)

---

## Repo Layout

```
device-telemetry-platform/
├── docker-compose.yml
├── .env.example
├── docs/
│   └── images/architecture.png
├── infra/
│   └── localstack/init-aws.sh
├── services/
│   ├── ingestion_api/
│   ├── processor/
│   └── dashboard_api/
└── edge/
   └── agent_stub/   # placeholder for real-device agent (serial/wifi/bt/plc)
```

---

## Quickstart (Localhost)

### Prerequisites
- Docker Desktop (Windows/macOS) or Docker Engine (Linux)
- Ports available: `5432`, `4566`, `8080`, `8081`

### 1) Start everything
```bash
docker compose up -d --build
```

### 2) Check services
- Ingestion API (Swagger): http://localhost:8080/docs
- Dashboard UI: http://localhost:8081
- LocalStack (AWS endpoint): http://localhost:4566

### 3) Send sample telemetry (no simulator required)
You can POST from any real device agent, or just try curl:

```bash
curl -X POST http://localhost:8080/telemetry   -H "Content-Type: application/json"   -d '{
    "device_id":"DEV-001",
    "ts":"2026-01-02T10:05:20Z",
    "metrics":{"cpu_temp":61.2,"voltage":12.8,"current":0.42,"fps":60,"errors":0}
  }'
```

Open Dashboard: http://localhost:8081

---

## LocalStack resources created automatically

On startup, LocalStack auto-creates:
- S3 bucket: `telemetry-raw`
- SQS queue: `telemetry-queue`

(see `infra/localstack/init-aws.sh`)

---

## Database schema (simplified)

Tables:
- `devices` — known devices + latest status
- `telemetry` — time-series rows (device_id, ts, metrics subset)
- `alerts` — warnings/critical events (threshold breaches)

The processor creates tables automatically on startup (no migration step required for local demo).

---

## How to replace “simulator” with real device data

This project intentionally treats the simulator as optional.

### Real setup
Run an **Edge Agent** on the device PC / gateway:
- reads serial/USB/Wi‑Fi/BLE/PLC
- maps raw signals → standard telemetry JSON
- adds device identity (device_id)
- buffers offline and retries
- posts to `INGEST_URL/telemetry`

**Why this scales:** the cloud pipeline stays identical regardless of device type; only the edge adapters differ.

See `edge/agent_stub/README.md` for guidance.

---

## Local → AWS migration (high level)

### What changes
- LocalStack endpoint URLs → real AWS endpoints
- Credentials: dummy local → IAM Role (EC2/ECS)
- PostgreSQL: local container → RDS endpoint

### What does NOT change
- Telemetry contract
- Ingestion API routes
- SQS buffering logic
- Processor business logic
- S3 key structure

---

## Deploy to AWS (EC2 reference)

**1) Create AWS resources**
- S3 bucket: `telemetry-raw`
- SQS queue: `telemetry-queue`
- RDS PostgreSQL (private or restricted)
- EC2 (Ubuntu) with IAM Role allowing:
  - `s3:PutObject` on bucket
  - `sqs:ReceiveMessage/DeleteMessage/GetQueueUrl/SendMessage`
  - (optional) `sns:Publish`

**2) On EC2**
- install docker + compose plugin
- copy this repo
- set env vars to AWS (remove LocalStack endpoint override)
- `docker compose up -d --build`

---

## Environment variables

Local uses `.env` created from `.env.example` (compose loads it automatically):

- `AWS_ENDPOINT_URL` — `http://localstack:4566` locally; **empty** on AWS
- `AWS_REGION` — default `us-east-1`
- `S3_BUCKET` — `telemetry-raw`
- `SQS_QUEUE_NAME` — `telemetry-queue`
- `DATABASE_URL` — Postgres connection string

---

## Troubleshooting

### Dashboard shows no devices
Send a telemetry POST to ingestion. The processor populates DB.

### LocalStack not ready
Wait a few seconds after `docker compose up`. The init script runs when LocalStack is ready.

---

## License
MIT (feel free to use as a template)
