from enum import Enum

from pydantic import BaseModel, EmailStr, Field


class AccountTier(str, Enum):
    FREEMIUM = "freemium"
    PAID = "paid"
    ADMIN = "admin"


class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str


class UserPublic(BaseModel):
    user_id: str
    email: EmailStr
    display_name: str
    role: UserRole
    tier: AccountTier
    is_active: bool
    email_verified: bool


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserPublic


class RefreshRequest(BaseModel):
    refresh_token: str


class RevokeRequest(BaseModel):
    refresh_token: str


class EmailActionRequest(BaseModel):
    email: EmailStr


class ConfirmActionRequest(BaseModel):
    token: str


class ResetPasswordConfirmRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8)
