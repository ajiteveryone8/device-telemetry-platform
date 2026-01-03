\
import os
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

def _env(name: str, default: str = "") -> str:
    v = os.getenv(name, default)
    return v if v is not None else default

DATABASE_URL = _env("DATABASE_URL", "postgresql://telemetry:telemetry@postgres:5432/telemetry")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

app = FastAPI(title="Device Telemetry Dashboard", version="1.0.0")
templates = Jinja2Templates(directory="app/templates")

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    with Session(engine) as db:
        devices = db.execute(text("""
            SELECT device_id, last_seen, status
            FROM devices
            ORDER BY last_seen DESC
            LIMIT 100
        """)).mappings().all()

        alerts = db.execute(text("""
            SELECT device_id, ts, severity, message
            FROM alerts
            ORDER BY ts DESC
            LIMIT 50
        """)).mappings().all()

    return templates.TemplateResponse("index.html", {
        "request": request,
        "devices": devices,
        "alerts": alerts,
    })

@app.get("/device/{device_id}", response_class=HTMLResponse)
def device_view(request: Request, device_id: str):
    to_ts = datetime.now(timezone.utc)
    from_ts = to_ts - timedelta(hours=6)

    with Session(engine) as db:
        dev = db.execute(text("""
            SELECT device_id, last_seen, status
            FROM devices
            WHERE device_id = :id
        """), {"id": device_id}).mappings().first()

        rows = db.execute(text("""
            SELECT ts, cpu_temp, voltage, current, fps, errors
            FROM telemetry
            WHERE device_id = :id AND ts BETWEEN :from_ts AND :to_ts
            ORDER BY ts ASC
        """), {"id": device_id, "from_ts": from_ts, "to_ts": to_ts}).mappings().all()

        alerts = db.execute(text("""
            SELECT ts, severity, message
            FROM alerts
            WHERE device_id = :id
            ORDER BY ts DESC
            LIMIT 100
        """), {"id": device_id}).mappings().all()

    return templates.TemplateResponse("device.html", {
        "request": request,
        "device": dev,
        "rows": rows,
        "alerts": alerts,
        "from_ts": from_ts.isoformat(),
        "to_ts": to_ts.isoformat(),
    })

@app.get("/health")
def health():
    return {"ok": True}
