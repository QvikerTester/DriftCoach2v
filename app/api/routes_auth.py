from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import get_current_user, require_admin
from app.core.config import settings
from app.models.auth import (
    AccountTier,
    ConfirmActionRequest,
    EmailActionRequest,
    RefreshRequest,
    ResetPasswordConfirmRequest,
    RevokeRequest,
    TokenResponse,
    UserCreate,
    UserPublic,
)
from app.services.auth import (
    consume_user_action_token,
    create_access_token,
    create_refresh_token,
    hash_password,
    issue_user_action_token,
    revoke_refresh_token,
    validate_refresh_token,
    verify_password,
)
from app.storage.repository import repo

router = APIRouter(prefix="/auth", tags=["auth"])


def _auth_error(detail: str = "Authentication failed.") -> HTTPException:
    return HTTPException(status_code=401, detail=detail)


def _to_user_public(row) -> UserPublic:
    return UserPublic(
        user_id=row.user_id,
        email=row.email,
        display_name=row.display_name,
        role=row.role,
        tier=row.tier,
        is_active=row.is_active,
        email_verified=row.email_verified,
    )


@router.post("/register", response_model=TokenResponse)
def register(payload: UserCreate) -> TokenResponse:
    existing = repo.get_user_by_email(payload.email)
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already exists.")

    repo.create_user(
        user_id=str(uuid4()),
        email=payload.email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
        role="user",
        tier=AccountTier.FREEMIUM.value,
    )
    created = repo.get_user_by_email(payload.email)
    if created is None:
        raise HTTPException(status_code=500, detail="User creation failed.")
    user_public = _to_user_public(created)
    access_token = create_access_token(user_public)
    refresh_token = create_refresh_token(user_public)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token, user=user_public)


@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends()) -> TokenResponse:
    user = repo.get_user_by_email(form_data.username)
    if user is None or not verify_password(form_data.password, user.password_hash):
        raise _auth_error("Invalid credentials.")
    user_public = _to_user_public(user)
    access_token = create_access_token(user_public)
    refresh_token = create_refresh_token(user_public)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token, user=user_public)


@router.get("/me", response_model=UserPublic)
def me(current_user=Depends(get_current_user)) -> UserPublic:
    return _to_user_public(current_user)


@router.post("/upgrade-to-paid")
def upgrade_to_paid(current_user=Depends(get_current_user)) -> dict[str, str]:
    if current_user.tier == AccountTier.ADMIN.value:
        return {"status": "ok", "tier": AccountTier.ADMIN.value}
    repo.update_user_tier(current_user.user_id, AccountTier.PAID.value)
    return {"status": "ok", "tier": AccountTier.PAID.value}


@router.post("/admin/set-tier/{user_id}")
def admin_set_tier(user_id: str, tier: AccountTier, _admin=Depends(require_admin)) -> dict[str, str]:
    repo.update_user_tier(user_id=user_id, tier=tier.value)
    return {"status": "ok", "user_id": user_id, "tier": tier.value}


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest) -> TokenResponse:
    row = validate_refresh_token(payload.refresh_token)
    if row is None:
        raise _auth_error("Invalid refresh token.")
    user = repo.get_user_by_id(row.user_id)
    if user is None or not user.is_active:
        raise _auth_error("Invalid user.")
    user_public = _to_user_public(user)
    access_token = create_access_token(user_public)
    refresh_token = create_refresh_token(user_public)
    revoke_refresh_token(payload.refresh_token)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token, user=user_public)


@router.post("/revoke")
def revoke(payload: RevokeRequest) -> dict[str, str]:
    revoke_refresh_token(payload.refresh_token)
    return {"status": "revoked"}


@router.post("/email/verification/request")
def request_email_verification(payload: EmailActionRequest) -> dict[str, str]:
    user = repo.get_user_by_email(payload.email)
    if user is None:
        return {"status": "ok", "detail": "If account exists, verification email token was generated."}
    token = issue_user_action_token(user_id=user.user_id, action_type="email_verify", ttl_minutes=60)
    if settings.auth_expose_action_tokens:
        return {"status": "ok", "verification_token": token}
    return {"status": "ok", "detail": "If account exists, verification message was queued."}


@router.post("/email/verification/confirm")
def confirm_email_verification(payload: ConfirmActionRequest) -> dict[str, str]:
    action = consume_user_action_token(payload.token, action_type="email_verify")
    if action is None:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token.")
    repo.set_user_email_verified(action.user_id, True)
    return {"status": "verified"}


@router.post("/password-reset/request")
def request_password_reset(payload: EmailActionRequest) -> dict[str, str]:
    user = repo.get_user_by_email(payload.email)
    if user is None:
        return {"status": "ok", "detail": "If account exists, password reset token was generated."}
    token = issue_user_action_token(user_id=user.user_id, action_type="password_reset", ttl_minutes=30)
    if settings.auth_expose_action_tokens:
        return {"status": "ok", "reset_token": token}
    return {"status": "ok", "detail": "If account exists, password reset message was queued."}


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: ResetPasswordConfirmRequest) -> dict[str, str]:
    action = consume_user_action_token(payload.token, action_type="password_reset")
    if action is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token.")
    repo.update_user_password_hash(action.user_id, hash_password(payload.new_password))
    return {"status": "password_updated"}
