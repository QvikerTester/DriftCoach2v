# Mobile API Contract

This document is the source-of-truth contract for DriftCoach mobile integration with `DriftCoach2v`.

## Analyze Session

- Endpoint: `POST /api/v1/mobile/analyze`
- Auth:
  - Production: requires either `Authorization: Bearer <jwt>` or `X-App-Api-Key: <static-key>`
  - Development: can allow unauthenticated calls when `MOBILE_ALLOW_UNAUTHENTICATED=true`
- Contract: OpenAPI schema is available in `/docs` and `/openapi.json` via `MobileAnalyzeRequest` and `MobileAnalyzeResponse`.
- Response compatibility:
  - `score` keys are stable: `overall`, `angle`, `smoothness`, `line`, `speed`
  - `tips` is always a list of objects with `id`, `severity`, `title`, `body`, and optional `anchor`
  - On AI/provider failure, backend must return deterministic fallback response instead of 5xx

### Curl (happy path)

```bash
curl -X POST "http://127.0.0.1:8000/api/v1/mobile/analyze" \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "sessionId":"sess_box_20260505_001",
    "trackName":"Yas Marina Drift Pad",
    "car":"Nissan 370Z",
    "durationSec":92,
    "topSpeedKmh":108,
    "maxG":1.28,
    "maxSlipAngleDeg":43,
    "path":[
      {"t":0.0,"x":0.0,"y":0.0,"speed":42,"g":0.31,"slipAngle":12,"rpm":4200,"throttle":38},
      {"t":0.2,"x":1.1,"y":0.5,"speed":48,"g":0.47,"slipAngle":16,"rpm":4400,"throttle":42},
      {"t":0.4,"x":2.5,"y":1.4,"speed":56,"g":0.63,"slipAngle":21,"rpm":4700,"throttle":47},
      {"t":0.6,"x":4.0,"y":2.9,"speed":61,"g":0.71,"slipAngle":24,"rpm":5000,"throttle":53},
      {"t":0.8,"x":5.1,"y":4.5,"speed":58,"g":0.68,"slipAngle":22,"rpm":4900,"throttle":50}
    ]
  }'
```

### Expected response shape

```json
{
  "score": {
    "overall": 77.14,
    "angle": 84.5,
    "smoothness": 71.2,
    "line": 75.0,
    "speed": 80.0
  },
  "tips": [
    {
      "id": "angle-rhythm",
      "anchor": 4,
      "severity": "good",
      "title": "Solid angle rhythm",
      "body": "Your slip-angle window is stable enough to build longer linked drifts."
    }
  ]
}
```

## Track Map Sync (Optional)

- Endpoint: `POST /api/v1/maps/upsert`
- Returns: `mapVersionId`
- Purpose: allow mobile to sync local track map and then call existing ingest finish pipeline with map linkage.

## App Logic Parity Checklist

- `POST /api/v1/mobile/analyze` contract remains backward compatible with app payload/response.
- `POST /api/v1/maps/upsert` returns `mapVersionId` and accepts mobile map points.
- Auth behavior matches environment policy (strict in production, optional bypass only in development when explicitly enabled).
- CORS origins are set via `CORS_ALLOWED_ORIGINS` for app runtime environments.

## Box/Device Protocol Expectations

The mobile app also depends on on-device Box endpoints. These are documented here for parity tracking:

- WebSocket telemetry stream: `ws://<box-ip>:8080/telemetry`
- WebSocket status stream: `ws://<box-ip>:8080/status`
- Control command contract: `ping`, `start`, `stop`, `calibrate`, `obdScan`
- Planned log recovery endpoint: `GET http://<box-ip>:8080/logs/{sessionId}`

Note: Box protocol endpoints are device/edge interfaces, not routes exposed by the cloud FastAPI service.
