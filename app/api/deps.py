from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.models.auth import AccountTier, UserRole
from app.services.auth import decode_access_token
from app.storage.repository import repo

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        if not user_id:
            raise credentials_error
    except Exception as exc:  # noqa: BLE001
        raise credentials_error from exc

    user = repo.get_user_by_id(user_id)
    if user is None or not user.is_active:
        raise credentials_error
    return user


def require_paid_or_admin(user=Depends(get_current_user)):
    if user.tier not in {AccountTier.PAID.value, AccountTier.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Paid tier required for this endpoint.")
    return user


def require_admin(user=Depends(get_current_user)):
    if user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=403, detail="Admin role required.")
    return user


PERMISSIONS: dict[str, set[str]] = {
    "session:create": {UserRole.USER.value, UserRole.ADMIN.value},
    "session:ingest": {UserRole.USER.value, UserRole.ADMIN.value},
    "review:basic": {UserRole.USER.value, UserRole.ADMIN.value},
    "review:coaching": {UserRole.ADMIN.value, UserRole.USER.value},
    "garage:manage": {UserRole.USER.value, UserRole.ADMIN.value},
    "ops:deadletters": {UserRole.ADMIN.value},
    "analysis:start": {UserRole.USER.value, UserRole.ADMIN.value},
    "analysis:read": {UserRole.USER.value, UserRole.ADMIN.value},
    "session:raw_read": {UserRole.USER.value, UserRole.ADMIN.value},
    "map:manage": {UserRole.USER.value, UserRole.ADMIN.value},
    "map:promote": {UserRole.USER.value, UserRole.ADMIN.value},
}


def require_permission(permission: str, paid_required: bool = False):
    def _checker(user=Depends(get_current_user)):
        allowed_roles = PERMISSIONS.get(permission, set())
        if user.role not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Missing permission: {permission}")
        if paid_required and user.tier not in {AccountTier.PAID.value, AccountTier.ADMIN.value}:
            raise HTTPException(status_code=403, detail="Paid tier required.")
        return user

    return _checker


def require_session_owner(session_id: str, user=Depends(get_current_user)):
    if user.role == UserRole.ADMIN.value:
        return user
    session = repo.get_session(session_id)
    if session is None or session.owner_user_id != user.user_id:
        raise HTTPException(status_code=403, detail="Session access denied.")
    return user
