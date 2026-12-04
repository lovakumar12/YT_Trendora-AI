"""Authentication and workspace endpoints."""

import re
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_current_workspace
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User, Workspace
from app.db.session import get_db
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    UserOut,
    WorkspaceOut,
    WorkspacePolicyUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["auth"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:60]}-{uuid.uuid4().hex[:6]}"


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role="admin",
    )
    db.add(user)
    db.flush()

    ws_name = (payload.workspace_name or f"{payload.full_name.strip()}'s Workspace").strip()
    workspace = Workspace(
        owner_id=user.id,
        name=ws_name,
        slug=_slugify(ws_name),
        allow_public_caption_fetch=False,
    )
    db.add(workspace)
    db.commit()
    db.refresh(user)
    db.refresh(workspace)

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        workspace=WorkspaceOut.model_validate(workspace),
    )


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled.")

    workspace = db.scalar(
        select(Workspace)
        .where(Workspace.owner_id == user.id)
        .order_by(Workspace.created_at.asc())
    )
    if workspace is None:
        workspace = Workspace(
            owner_id=user.id,
            name=f"{user.full_name}'s Workspace",
            slug=_slugify(user.full_name),
        )
        db.add(workspace)
        db.commit()
        db.refresh(workspace)

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        workspace=WorkspaceOut.model_validate(workspace),
    )


@router.get("/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.get("/workspaces/current", response_model=WorkspaceOut)
def get_workspace(workspace: Workspace = Depends(get_current_workspace)):
    return WorkspaceOut.model_validate(workspace)


@router.patch("/workspaces/current", response_model=WorkspaceOut)
def update_workspace(
    payload: WorkspacePolicyUpdate,
    workspace: Workspace = Depends(get_current_workspace),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        workspace.name = payload.name.strip()
    workspace.allow_public_caption_fetch = payload.allow_public_caption_fetch
    db.commit()
    db.refresh(workspace)
    return WorkspaceOut.model_validate(workspace)
