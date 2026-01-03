\
import gzip
import json
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict

import boto3
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models import Base, Device, Telemetry, Alert

def _env(name: str, default: str = "") -> str:
    v = os.getenv(name, default)
    return v if v is not None else default

AWS_ENDPOINT_URL = _env("AWS_ENDPOINT_URL", "")
AWS_REGION = _env("AWS_REGION", "us-east-1")
SQS_QUEUE_NAME = _env("SQS_QUEUE_NAME", "telemetry-queue")
S3_BUCKET = _env("S3_BUCKET", "telemetry-raw")

DATABASE_URL = _env("DATABASE_URL", "postgresql://telemetry:telemetry@postgres:5432/telemetry")

# Simple thresholds (can be moved to config)
THRESHOLDS = {
    "cpu_temp_warn": 75.0,
    "cpu_temp_crit": 85.0,
    "voltage_warn": 12.0,
    "voltage_crit": 11.5,
    "fps_warn": 25.0,
}

session = boto3.session.Session(
    aws_access_key_id=_env("AWS_ACCESS_KEY_ID", "test"),
    aws_secret_access_key=_env("AWS_SECRET_ACCESS_KEY", "test"),
    region_name=AWS_REGION,
)
sqs = session.client("sqs", endpoint_url=AWS_ENDPOINT_URL or None)
s3 = session.client("s3", endpoint_url=AWS_ENDPOINT_URL or None)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

def ensure_db():
    Base.metadata.create_all(engine)

def _s3_key(device_id: str, ts: datetime) -> str:
    date = ts.astimezone(timezone.utc).date().isoformat()
    hour = ts.astimezone(timezone.utc).strftime("%H")
    # Partition-friendly key
    return f"device_id={device_id}/date={date}/hour={hour}/{ts.isoformat()}Z.json.gz"

def classify(metrics: Dict[str, Any]) -> tuple[str, list[str]]:
    status = "OK"
    reasons: list[str] = []

    cpu = metrics.get("cpu_temp")
    v = metrics.get("voltage")
    fps = metrics.get("fps")
    errs = metrics.get("errors")

    if errs is not None and errs > 0:
        status = "WARN"
        reasons.append(f"errors={errs}")

    if cpu is not None:
        if cpu >= THRESHOLDS["cpu_temp_crit"]:
            status = "CRITICAL"
            reasons.append(f"cpu_temp={cpu}C")
        elif cpu >= THRESHOLDS["cpu_temp_warn"] and status != "CRITICAL":
            status = "WARN"
            reasons.append(f"cpu_temp={cpu}C")

    if v is not None:
        if v <= THRESHOLDS["voltage_crit"]:
            status = "CRITICAL"
            reasons.append(f"voltage={v}V")
        elif v <= THRESHOLDS["voltage_warn"] and status != "CRITICAL":
            status = "WARN"
            reasons.append(f"voltage={v}V")

    if fps is not None and fps < THRESHOLDS["fps_warn"] and status != "CRITICAL":
        status = "WARN"
        reasons.append(f"fps={fps}")

    return status, reasons

def process_one(envelope: Dict[str, Any]) -> None:
    telemetry = envelope.get("telemetry") or {}
    device_id = telemetry.get("device_id")
    ts_str = telemetry.get("ts")
    metrics = (telemetry.get("metrics") or {})

    if not device_id or not ts_str:
        return

    # Pydantic serialized datetime ISO; parse robustly
    try:
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
    except Exception:
        ts = datetime.now(timezone.utc)

    # Archive raw telemetry to S3
    raw_bytes = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    gz = gzip.compress(raw_bytes)
    key = _s3_key(device_id, ts)

    s3.put_object(Bucket=S3_BUCKET, Key=key, Body=gz, ContentType="application/json", ContentEncoding="gzip")

    # Store hot/queryable rows in Postgres
    status, reasons = classify(metrics)

    with Session(engine) as db:
        # Upsert device
        dev = db.get(Device, device_id)
        if dev is None:
            dev = Device(device_id=device_id, last_seen=ts, status=status)
            db.add(dev)
        else:
            dev.last_seen = ts
            dev.status = status

        # Insert telemetry row
        t = Telemetry(
            device_id=device_id,
            ts=ts,
            cpu_temp=metrics.get("cpu_temp"),
            voltage=metrics.get("voltage"),
            current=metrics.get("current"),
            fps=metrics.get("fps"),
            errors=metrics.get("errors"),
        )
        db.add(t)

        # Alerts if WARN/CRITICAL
        if status in ("WARN", "CRITICAL") and reasons:
            msg = " ; ".join(reasons)
            db.add(Alert(device_id=device_id, ts=ts, severity=status, message=msg))

        db.commit()

def main():
    ensure_db()

    # Resolve queue URL once, then long-poll
    qurl = sqs.get_queue_url(QueueName=SQS_QUEUE_NAME)["QueueUrl"]

    print("[processor] Started. Long-polling SQS...")
    while True:
        try:
            resp = sqs.receive_message(
                QueueUrl=qurl,
                MaxNumberOfMessages=10,
                WaitTimeSeconds=20,
                VisibilityTimeout=60,
            )
            msgs = resp.get("Messages", [])
            if not msgs:
                continue

            for m in msgs:
                body = m.get("Body", "{}")
                try:
                    envelope = json.loads(body)
                    process_one(envelope)
                except Exception as e:
                    # Avoid crash loop; log and continue
                    print(f"[processor] Error processing message: {e}")
                finally:
                    # Always delete to prevent infinite poison loop in this demo.
                    # In production you may send to a DLQ on repeated failures.
                    try:
                        sqs.delete_message(QueueUrl=qurl, ReceiptHandle=m["ReceiptHandle"])
                    except Exception as e:
                        print(f"[processor] Failed to delete message: {e}")

        except Exception as e:
            print(f"[processor] Loop error: {e}")
            time.sleep(2)

if __name__ == "__main__":
    main()
