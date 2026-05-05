# Mobile API Contract

This document captures the minimal backend API surface required by Drift Coach mobile integration.

## Analyze Session

- Endpoint: `POST /api/v1/mobile/analyze`
- Auth: either `Authorization: Bearer <jwt>` or `X-App-Api-Key: <static-key>`
- Contract: OpenAPI schema is available in `/docs` and `/openapi.json` via `MobileAnalyzeRequest` and `MobileAnalyzeResponse`.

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
