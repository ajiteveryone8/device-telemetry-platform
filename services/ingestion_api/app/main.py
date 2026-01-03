\
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Dict, Any

import boto3
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

def _env(name: str, default: str = "") -> str:
    v = os.getenv(name, default)
    return v if v is not None else default

AWS_ENDPOINT_URL = _env("AWS_ENDPOINT_URL", "")
AWS_REGION = _env("AWS_REGION", "us-east-1")
SQS_QUEUE_NAME = _env("SQS_QUEUE_NAME", "telemetry-queue")

session = boto3.session.Session(
    aws_access_key_id=_env("AWS_ACCESS_KEY_ID", "test"),
    aws_secret_access_key=_env("AWS_SECRET_ACCESS_KEY", "test"),
    region_name=AWS_REGION,
)

sqs = session.client("sqs", endpoint_url=AWS_ENDPOINT_URL or None)

app = FastAPI(title="Device Telemetry Ingestion API", version="1.0.0")

class Metrics(BaseModel):
    cpu_temp: float | None = None
    voltage: float | None = None
    current: float | None = None
    fps: float | None = None
    errors: int | None = None
    extra: Dict[str, Any] = Field(default_factory=dict)

class TelemetryIn(BaseModel):
    device_id: str = Field(min_length=1, max_length=80)
    ts: datetime
    metrics: Metrics

@app.get("/health")
def health():
    return {"ok": True, "time": datetime.now(timezone.utc).isoformat()}

@app.post("/telemetry")
def post_telemetry(payload: TelemetryIn):
    # Validate time is timezone-aware
    if payload.ts.tzinfo is None:
        raise HTTPException(status_code=400, detail="ts must be timezone-aware (e.g., 2026-01-02T10:05:20Z)")

    message_id = str(uuid.uuid4())
    envelope = {
        "message_id": message_id,
        "received_at": datetime.now(timezone.utc).isoformat(),
        "telemetry": json.loads(payload.model_dump_json()),
    }

    # Resolve queue URL once per request (small, simple)
    try:
        qurl = sqs.get_queue_url(QueueName=SQS_QUEUE_NAME)["QueueUrl"]
        sqs.send_message(QueueUrl=qurl, MessageBody=json.dumps(envelope))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to enqueue telemetry to SQS: {e}") from e

    return {"accepted": True, "message_id": message_id}
