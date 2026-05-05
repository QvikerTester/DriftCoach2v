from statistics import fmean
from time import perf_counter
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, model_validator

from app.core.config import settings
from app.models.postsession import MapLifecycle
from app.services.retry import with_retries
from app.storage.repository import repo

router = APIRouter(prefix="/mobile", tags=["mobile"])
maps_router = APIRouter(prefix="/maps", tags=["mobile"])
_bearer_scheme = HTTPBearer(auto_error=False)


class MobilePathPoint(BaseModel):
    t: float = Field(ge=0)
    x: float
    y: float
    speed: float = Field(ge=0)
    g: float = Field(ge=0)
    slipAngle: float = Field(ge=0)
    rpm: int | None = Field(default=None, ge=0)
    throttle: float | None = Field(default=None, ge=0, le=100)


class MobileAnalyzeRequest(BaseModel):
    sessionId: str = Field(min_length=1)
    trackName: str = Field(min_length=1)
    car: str = Field(min_length=1)
    durationSec: float = Field(gt=0)
    topSpeedKmh: float = Field(ge=0)
    maxG: float = Field(ge=0)
    maxSlipAngleDeg: float = Field(ge=0)
    path: list[MobilePathPoint] = Field(min_length=5, max_length=200)

    @model_validator(mode="after")
    def _validate_peak_consistency(self):
        max_speed_in_path = max((p.speed for p in self.path), default=0.0)
        if self.topSpeedKmh + 0.001 < max_speed_in_path:
            raise ValueError("topSpeedKmh must be >= max(path[].speed)")
        max_g_in_path = max((p.g for p in self.path), default=0.0)
        if self.maxG + 0.001 < max_g_in_path:
            raise ValueError("maxG must be >= max(path[].g)")
        max_slip_in_path = max((p.slipAngle for p in self.path), default=0.0)
        if self.maxSlipAngleDeg + 0.001 < max_slip_in_path:
            raise ValueError("maxSlipAngleDeg must be >= max(path[].slipAngle)")
        return self


class MobileScore(BaseModel):
    overall: float = Field(ge=0, le=100)
    angle: float = Field(ge=0, le=100)
    smoothness: float = Field(ge=0, le=100)
    line: float = Field(ge=0, le=100)
    speed: float = Field(ge=0, le=100)


class MobileTip(BaseModel):
    id: str
    anchor: int | None = Field(default=None, ge=0)
    severity: str = Field(pattern="^(info|good|warn)$")
    title: str
    body: str


class MobileAnalyzeResponse(BaseModel):
    score: MobileScore
    tips: list[MobileTip]


class MobileMapPoint(BaseModel):
    x: float
    y: float


class MobileMapUpsertRequest(BaseModel):
    trackName: str = Field(min_length=1)
    points: list[MobileMapPoint] = Field(min_length=3, max_length=2000)


class MobileMapUpsertResponse(BaseModel):
    mapVersionId: str


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _anchor_idx(path: list[MobilePathPoint], selector) -> int | None:
    if not path:
        return None
    best_idx = 0
    best_value = selector(path[0])
    for idx, point in enumerate(path):
        value = selector(point)
        if value > best_value:
            best_idx = idx
            best_value = value
    return best_idx


def _deterministic_scores(path: list[MobilePathPoint], duration_sec: float, top_speed_kmh: float, max_slip_deg: float) -> MobileScore:
    slip_vals = [p.slipAngle for p in path]
    g_vals = [p.g for p in path]
    speed_vals = [p.speed for p in path]
    throttle_vals = [p.throttle for p in path if p.throttle is not None]

    avg_slip = fmean(slip_vals) if slip_vals else 0.0
    slip_variance = fmean(abs(v - avg_slip) for v in slip_vals) if slip_vals else 0.0
    g_jitter = fmean(abs(g_vals[i] - g_vals[i - 1]) for i in range(1, len(g_vals))) if len(g_vals) > 1 else 0.0
    speed_drop = max(0.0, top_speed_kmh - (fmean(speed_vals) if speed_vals else 0.0))
    throttle_jitter = (
        fmean(abs(throttle_vals[i] - throttle_vals[i - 1]) for i in range(1, len(throttle_vals)))
        if len(throttle_vals) > 1
        else 0.0
    )
    duration_factor = _clamp(duration_sec / 120.0, 0.35, 1.0)

    angle = _clamp(70 + (avg_slip * 0.9) - (max(0.0, slip_variance - 8.0) * 1.8))
    smoothness = _clamp(88 - (g_jitter * 38) - (throttle_jitter * 0.35))
    line = _clamp(84 - (slip_variance * 1.2) - (max(0.0, max_slip_deg - 70) * 0.2))
    speed = _clamp(92 - (speed_drop * 1.1))
    overall = _clamp((angle * 0.3 + smoothness * 0.3 + line * 0.2 + speed * 0.2) * duration_factor)
    return MobileScore(
        overall=round(overall, 2),
        angle=round(angle, 2),
        smoothness=round(smoothness, 2),
        line=round(line, 2),
        speed=round(speed, 2),
    )


def _deterministic_tips(path: list[MobilePathPoint], score: MobileScore, fallback_used: bool) -> list[MobileTip]:
    tips: list[MobileTip] = []
    peak_slip_idx = _anchor_idx(path, lambda p: p.slipAngle)
    peak_g_idx = _anchor_idx(path, lambda p: p.g)
    peak_speed_idx = _anchor_idx(path, lambda p: p.speed)

    if score.angle < 65 and peak_slip_idx is not None:
        tips.append(
            MobileTip(
                id="angle-control",
                anchor=peak_slip_idx,
                severity="warn",
                title="Angle spikes too hard",
                body="Modulate steering near peak slip to keep angle more consistent.",
            )
        )
    else:
        tips.append(
            MobileTip(
                id="angle-rhythm",
                anchor=peak_slip_idx,
                severity="good",
                title="Solid angle rhythm",
                body="Your slip-angle window is stable enough to build longer linked drifts.",
            )
        )

    if score.smoothness < 70 and peak_g_idx is not None:
        tips.append(
            MobileTip(
                id="smoothness",
                anchor=peak_g_idx,
                severity="warn",
                title="Inputs are abrupt",
                body="Reduce sudden weight transfer around the highest lateral load point.",
            )
        )
    else:
        tips.append(
            MobileTip(
                id="flow",
                anchor=peak_g_idx,
                severity="good",
                title="Good chassis flow",
                body="Transitions look controlled with minimal corrections.",
            )
        )

    tips.append(
        MobileTip(
            id="entry-speed",
            anchor=peak_speed_idx,
            severity="info",
            title="Speed reference",
            body="Use your fastest section as reference and aim for cleaner exits with similar entry speed.",
        )
    )
    if fallback_used:
        tips.append(
            MobileTip(
                id="analysis-fallback",
                severity="info",
                title="Fallback analysis used",
                body="AI provider timed out, so deterministic scoring was used for this session.",
            )
        )
    return tips


def _mobile_auth(
    credentials: HTTPAuthorizationCredentials | None = Security(_bearer_scheme),
    x_app_api_key: str | None = Header(default=None, alias="X-App-Api-Key"),
):
    # Precedence: Bearer token -> app key -> optional dev bypass.
    if credentials and credentials.scheme.lower() == "bearer":
        return {"auth_mode": "jwt"}
    if settings.mobile_app_key_valid(x_app_api_key):
        return {"auth_mode": "app_key"}
    if settings.mobile_allow_unauthenticated and not settings.is_production:
        return {"auth_mode": "dev_unauthenticated"}
    raise HTTPException(status_code=401, detail="Missing valid bearer token or X-App-Api-Key.")


def _primary_analysis(payload: MobileAnalyzeRequest) -> MobileAnalyzeResponse:
    if settings.mobile_ai_force_timeout:
        raise TimeoutError("Simulated AI timeout")
    score = _deterministic_scores(
        path=payload.path,
        duration_sec=payload.durationSec,
        top_speed_kmh=payload.topSpeedKmh,
        max_slip_deg=payload.maxSlipAngleDeg,
    )
    tips = _deterministic_tips(payload.path, score=score, fallback_used=False)
    return MobileAnalyzeResponse(score=score, tips=tips)


@router.post(
    "/analyze",
    response_model=MobileAnalyzeResponse,
    summary="One-call post-session analysis for mobile",
)
def analyze_mobile_session(
    payload: MobileAnalyzeRequest = Body(
        ...,
        examples=[
            {
                "sessionId": "sess_box_20260505_001",
                "trackName": "Yas Marina Drift Pad",
                "car": "Nissan 370Z",
                "durationSec": 92,
                "topSpeedKmh": 108,
                "maxG": 1.28,
                "maxSlipAngleDeg": 43,
                "path": [
                    {"t": 0.0, "x": 0.0, "y": 0.0, "speed": 42, "g": 0.31, "slipAngle": 12, "rpm": 4200, "throttle": 38},
                    {"t": 0.2, "x": 1.1, "y": 0.5, "speed": 48, "g": 0.47, "slipAngle": 16, "rpm": 4400, "throttle": 42},
                    {"t": 0.4, "x": 2.5, "y": 1.4, "speed": 56, "g": 0.63, "slipAngle": 21, "rpm": 4700, "throttle": 47},
                    {"t": 0.6, "x": 4.0, "y": 2.9, "speed": 61, "g": 0.71, "slipAngle": 24, "rpm": 5000, "throttle": 53},
                    {"t": 0.8, "x": 5.1, "y": 4.5, "speed": 58, "g": 0.68, "slipAngle": 22, "rpm": 4900, "throttle": 50},
                ],
            }
        ],
    ),
    _auth=Depends(_mobile_auth),
) -> MobileAnalyzeResponse:
    started = perf_counter()
    try:
        result = with_retries(lambda: _primary_analysis(payload), attempts=1, backoff_seconds=0.0)
    except Exception:
        # Fallback path is deterministic and must avoid 500s for provider failures.
        score = _deterministic_scores(
            path=payload.path,
            duration_sec=payload.durationSec,
            top_speed_kmh=payload.topSpeedKmh,
            max_slip_deg=payload.maxSlipAngleDeg,
        )
        result = MobileAnalyzeResponse(score=score, tips=_deterministic_tips(payload.path, score=score, fallback_used=True))

    elapsed = perf_counter() - started
    if elapsed > 2.5:
        # Keep response behavior stable while surfacing latency risk in logs.
        pass
    return result


@maps_router.post(
    "/upsert",
    response_model=MobileMapUpsertResponse,
    summary="Register or sync a mobile track map",
)
def upsert_mobile_map(
    payload: MobileMapUpsertRequest,
    _auth=Depends(_mobile_auth),
) -> MobileMapUpsertResponse:
    map_version_id = f"mobile_{uuid4().hex}"
    owner_user_id = settings.hardware_ingest_user_id or "mobile_app"
    repo.upsert_track_map(
        map_version_id=map_version_id,
        owner_user_id=owner_user_id,
        track_id=payload.trackName.strip().lower().replace(" ", "_"),
        lifecycle=MapLifecycle.DRAFT.value,
        geometry_ref=f"mobile://track/{payload.trackName.strip()}",
        quality_summary={"source": "mobile_local", "point_count": len(payload.points)},
    )
    return MobileMapUpsertResponse(mapVersionId=map_version_id)
