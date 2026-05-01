from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

import jwt
from passlib.context import CryptContext

from app.core.config import settings
from app.models.auth import AccountTier, UserPublic, UserRole
from app.storage.repository import repo

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_access_token(user: UserPublic) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_exp_minutes)
    payload = {
        "sub": user.user_id,
        "email": user.email,
        "role": user.role.value,
        "tier": user.tier.value,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def _hash_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def create_refresh_token(user: UserPublic) -> str:
    raw = f"{uuid4()}:{user.user_id}:{datetime.now(timezone.utc).timestamp()}"
    token_hash = _hash_token(raw)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=30)).replace(tzinfo=None)
    repo.save_refresh_token(token_id=str(uuid4()), user_id=user.user_id, token_hash=token_hash, expires_at=expires_at)
    return raw


def validate_refresh_token(raw_token: str):
    token_hash = _hash_token(raw_token)
    row = repo.get_refresh_token(token_hash)
    if row is None or row.is_revoked or row.expires_at < datetime.utcnow():
        return None
    return row


def revoke_refresh_token(raw_token: str) -> None:
    repo.revoke_refresh_token(_hash_token(raw_token))


def issue_user_action_token(user_id: str, action_type: str, ttl_minutes: int) -> str:
    raw = f"{action_type}:{uuid4()}:{user_id}"
    token_hash = _hash_token(raw)
    expires_at = datetime.utcnow() + timedelta(minutes=ttl_minutes)
    repo.save_action_token(
        token_id=str(uuid4()),
        user_id=user_id,
        action_type=action_type,
        token_hash=token_hash,
        expires_at=expires_at,
    )
    return raw


def consume_user_action_token(raw_token: str, action_type: str):
    token_hash = _hash_token(raw_token)
    row = repo.get_action_token(token_hash=token_hash, action_type=action_type)
    if row is None or row.is_used or row.expires_at < datetime.utcnow():
        return None
    repo.mark_action_token_used(row.token_id)
    return row


def ensure_bootstrap_admin() -> None:
    existing = repo.get_user_by_email(settings.bootstrap_admin_email)
    if existing is not None:
        return
    repo.create_user(
        user_id=str(uuid4()),
        email=settings.bootstrap_admin_email,
        password_hash=hash_password(settings.bootstrap_admin_password),
        display_name="Platform Admin",
        role=UserRole.ADMIN.value,
        tier=AccountTier.ADMIN.value,
    )
    created = repo.get_user_by_email(settings.bootstrap_admin_email)
    if created is not None:
        repo.set_user_email_verified(created.user_id, True)
