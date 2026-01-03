# Device Telemetry Platform (Docker + AWS) — Python

A production-style reference project to ingest telemetry from devices (serial/USB/Wi‑Fi/BLE/PLC **via an edge agent**), buffer reliably with **SQS**, store **hot/queryable** data in **PostgreSQL**, archive **raw** payloads in **S3**, and visualize health + alerts in a lightweight dashboard.

This repository is designed to run **fully on localhost** (no AWS account required) using **Docker Compose + LocalStack**, and then be deployed to **AWS EC2/ECS** with the **same containers and code**.

> **Local → AWS migration principle:**  
> Code stays the same. Only endpoints, credentials, and infrastructure change.

---

## Architecture

![Architecture](docs/images/architecture.png)

**Data flow**
1. **Edge Agent (real devices)** reads serial/USB/Wi‑Fi/BLE/PLC data and sends JSON telemetry.
2. **Ingestion API (FastAPI)** validates and enqueues telemetry to **SQS**.
3. **Processor Worker** consumes from SQS and:
   - writes raw payloads to **S3** (compressed JSON)
   - writes latest state + alerts to **PostgreSQL**
4. **Dashboard UI** reads PostgreSQL and shows device status and alerts.

---

## Tech Stack

### Services
- **FastAPI** – Ingestion API + Dashboard API
- **Python 3.11**
- **boto3** – AWS SDK (S3, SQS)
- **PostgreSQL** – hot/queryable data
- **Jinja2 + Chart.js** – simple dashboard UI

### Local Development
- **Docker + Docker Compose**
- **LocalStack** (S3 + SQS emulation)

### AWS (Production)
- **EC2** (container host)
- **SQS** (buffer / back‑pressure)
- **S3** (raw telemetry archive)
- **RDS PostgreSQL**
- **CloudWatch** (logs / metrics)

---

## Repository Layout

```
device-telemetry-platform/
├── docker-compose.yml
├── .env.example
├── README.md
├── docs/
│   └── images/architecture.png
├── infra/
│   └── localstack/
│       └── init-aws.sh
├── services/
│   ├── ingestion_api/
│   ├── processor/
│   └── dashboard_api/
└── edge/
   └── agent_stub/   # placeholder for real-device agent
```

---

## Quickstart (Localhost)

### Prerequisites
- Docker Desktop (Windows/macOS) or Docker Engine (Linux)
- Ports available:
  - `4566` – LocalStack
  - `5432` – PostgreSQL
  - `8081` – Dashboard
  - `8082` – Ingestion API (configurable)

> ⚠️ Port `8080` is often already in use (Traefik, CVAT, etc.).  
> Ingestion port is configurable via `.env`.

---

### 1) Start the stack
```bash
docker compose up -d --build
```

### 2) Check services
- Ingestion API (Swagger): http://localhost:8082/docs
- Dashboard UI: http://localhost:8081
- LocalStack endpoint: http://localhost:4566

---

### 3) Initialize LocalStack resources (important)

SQS queues and S3 buckets are **region‑scoped**.  
They **must be created in the same AWS region** as used by the application.

Example (recommended):
```bash
AWS_DEFAULT_REGION=us-east-1 awslocal sqs create-queue --queue-name telemetry-queue
AWS_DEFAULT_REGION=us-east-1 awslocal s3 mb s3://telemetry-raw
```

Verify:
```bash
AWS_DEFAULT_REGION=us-east-1 awslocal sqs list-queues
AWS_DEFAULT_REGION=us-east-1 awslocal s3 ls
```

---

### 4) Send sample telemetry

**POST** `http://localhost:8082/telemetry`

```json
{
  "device_id": "DEV-001",
  "ts": "2026-01-02T10:05:20Z",
  "metrics": {
    "cpu_temp": 90,
    "voltage": 11.4,
    "current": 0.42,
    "fps": 20,
    "errors": 1
  }
}
```

Expected response:
```json
{ "accepted": true, "message_id": "<uuid>" }
```

Open dashboard: http://localhost:8081

---

## Environment Variables

Local development uses `.env` (copied from `.env.example`):

```env
AWS_REGION=us-east-1
AWS_ENDPOINT_URL=http://localstack:4566
SQS_QUEUE_NAME=telemetry-queue
S3_BUCKET=telemetry-raw
DATABASE_URL=postgresql://telemetry:telemetry@postgres:5432/telemetry
INGESTION_PORT=8082
DASHBOARD_PORT=8081
```

On AWS:
- `AWS_ENDPOINT_URL` must be **empty**
- Credentials come from **IAM Role**

---

## Local → AWS Deployment (Professional Guide)

### Recommended first deployment: EC2 + Docker Compose

#### 1) Create AWS resources
- SQS queue: `telemetry-queue`
- S3 bucket: `telemetry-raw-prod`
- RDS PostgreSQL
- EC2 (Ubuntu) with IAM Role:
  - `sqs:GetQueueUrl,ReceiveMessage,DeleteMessage,SendMessage`
  - `s3:PutObject`
  - RDS access

#### 2) Configure `.env` on EC2
```env
AWS_REGION=us-east-1
AWS_ENDPOINT_URL=
SQS_QUEUE_NAME=telemetry-queue
S3_BUCKET=telemetry-raw-prod
DATABASE_URL=postgresql://<user>:<pass>@<rds-endpoint>:5432/telemetry
```

#### 3) Run
```bash
docker compose up -d
```

No code changes required.

---

## Replacing Simulator with Real Devices

In production, telemetry is produced by an **Edge Agent**:
- Reads serial / TCP / BLE / PLC
- Normalizes data into telemetry JSON
- Buffers offline (disk / SQLite)
- Retries with backoff
- Posts to ingestion API

Only the **producer** changes — cloud pipeline stays identical.

---

## Common Mistakes & Fixes (Appendix)

### 1) Telemetry accepted but dashboard shows no devices
**Cause:** SQS or S3 created in a different region.

**Fix:**
```bash
AWS_DEFAULT_REGION=us-east-1 awslocal sqs list-queues
AWS_DEFAULT_REGION=us-east-1 awslocal s3 ls
```

Recreate missing resources in the correct region.

---

### 2) `NonExistentQueue` error
**Cause:** Region mismatch between app and SQS.

**Fix:** Ensure `.env` and queue creation use the same `AWS_REGION`.

---

### 3) SQS messages consumed but no data written to database
**Cause:** Processor failed during S3 write.

**Fix:**
```bash
AWS_DEFAULT_REGION=us-east-1 awslocal s3 mb s3://telemetry-raw
docker compose restart processor
```

---

### 4) Port already allocated (8080)
**Cause:** Another service bound to 8080.

**Fix:** Change ports in `.env`:
```env
INGESTION_PORT=8082
```

---

## Why This Project Matters

This project demonstrates:
- Asynchronous ingestion with back‑pressure
- Queue‑based processing
- Hot vs cold data separation
- LocalStack‑to‑AWS parity
- Real operational failure modes and fixes

It reflects **real production telemetry / IoT / medical device platforms**.

---

## Roadmap
- Device authentication (API keys / mTLS)
- Edge agent with offline buffering
- DLQ + retry strategy
- Terraform / CloudFormation
- Metrics & observability
- Multi‑region support

---

## License
MIT
