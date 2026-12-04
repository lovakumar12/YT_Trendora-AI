"""Authentication and workspace schemas."""

from datetime import datetime
import uuid
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    workspace_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    allow_public_caption_fetch: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class WorkspacePolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    allow_public_caption_fetch: bool


class UserOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    workspace: WorkspaceOut
