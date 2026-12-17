"""Session endpoints and shared FastAPI guards."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from models.contracts import LoginRequest, Principal, SessionToken
from services.accounts import SESSION_SECONDS, AccountStore
from services.settings import settings

router = APIRouter(prefix="/api/session", tags=["Session"])
accounts = AccountStore(settings.data_dir / "accounts.sqlite")
bearer = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Principal:
    user = accounts.resolve(credentials.credentials) if credentials else None
    if not user:
        raise HTTPException(401, "Sign in required.", headers={"WWW-Authenticate": "Bearer"})
    return user


def administrator(user: Principal = Depends(current_user)) -> Principal:
    if not user.admin:
        raise HTTPException(403, "Administrator access required.")
    return user


@router.post("")
def login(body: LoginRequest, response: Response) -> SessionToken:
    token = accounts.login(body.username, body.password.get_secret_value())
    if not token:
        raise HTTPException(401, "Invalid username or password.")
    response.headers["Cache-Control"] = "no-store"
    return SessionToken(access_token=token, expires_in=SESSION_SECONDS)


@router.get("")
def identity(user: Principal = Depends(current_user)) -> Principal:
    return user


@router.delete("", status_code=204)
def logout(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Response:
    if credentials:
        accounts.logout(credentials.credentials)
    return Response(status_code=204)
