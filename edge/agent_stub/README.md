# Edge Agent (Stub)

In production, the simulator is replaced by an **Edge Agent** that runs on the device PC or a gateway.

Responsibilities:
- Read device interfaces: Serial/USB/Wi‑Fi/BLE/PLC
- Convert readings to the standard telemetry JSON schema
- Add identity (`device_id`), timestamps, and optional sequence counters
- Buffer offline (disk queue) and retry
- POST to ingestion endpoint: `POST {INGEST_URL}/telemetry`

Telemetry JSON example:
```json
{
  "device_id":"VNG-CLINIC-IND-0007",
  "ts":"2026-01-02T10:05:20Z",
  "metrics":{"cpu_temp":61.2,"voltage":12.8,"current":0.42,"fps":60,"errors":0}
}
```

Suggested implementation patterns:
- Python service + pyserial/bleak + local SQLite queue
- Windows Service wrapper (if needed)
- Gateway container on an edge PC/RPi (if you control environment)
