import hashlib
import secrets
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from redis.exceptions import RedisError

from services.api.app.job_queue import connection as redis_connection
from services.api.app.passwords import hash_password, verify_password
from services.api.app.review_store import connection

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)

# Used to perform password verification even when an account is absent.
DUMMY_HASH = hash_password(secrets.token_urlsafe(24))


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def check_login_limit(email: str, address: str):
    # Count attempts atomically. Expiration is set only when absent.
    identities = [
        ("email", email, 5),
        ("address", address, 30),
    ]
    try:
        client = redis_connection()
        blocked = False
        for kind, identity, limit in identities:
            key = f"auth:login:{kind}:{token_digest(identity)}"
            with client.pipeline(transaction=True) as pipeline:
                pipeline.incr(key)
                pipeline.expire(key, 900, nx=True)
                count, _ = pipeline.execute()
            blocked = blocked or count > limit

        if blocked:
            raise HTTPException(
                429,
                "Too many login attempts. Try again in 15 minutes.",
                headers={"Retry-After": "900"},
            )
    except RedisError:
        raise HTTPException(503, "Login is temporarily unavailable.")


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response):
    email = body.email.strip().lower()
    address = request.client.host if request.client else "unknown"
    check_login_limit(email, address)

    try:
        with connection() as conn:
            user = conn.execute(
                "SELECT id, email, password_hash FROM app_users WHERE email = %s",
                (email,),
            ).fetchone()

            valid = verify_password(
                body.password,
                user["password_hash"] if user else DUMMY_HASH,
            )
            if not valid or user is None:
                raise HTTPException(401, "Incorrect email or password.")

            token = secrets.token_urlsafe(32)
            conn.execute(
                """
                INSERT INTO user_sessions (token_hash, user_id, expires_at)
                VALUES (%s, %s, NOW() + INTERVAL '8 hours')
                """,
                (token_digest(token), user["id"]),
            )
    except psycopg.Error:
        raise HTTPException(503, "Login database is unavailable.")

    response.headers["Cache-Control"] = "no-store"
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": 28800,
        "user": {"id": str(user["id"]), "email": user["email"]},
    }


def current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer)
    ],
):
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or len(credentials.credentials) != 43
    ):
        raise HTTPException(
            401, "Please sign in.", headers={"WWW-Authenticate": "Bearer"}
        )

    try:
        with connection() as conn:
            user = conn.execute(
                """
                SELECT u.id, u.email
                FROM user_sessions s
                JOIN app_users u ON u.id = s.user_id
                WHERE s.token_hash = %s AND s.expires_at > NOW()
                """,
                (token_digest(credentials.credentials),),
            ).fetchone()
    except psycopg.Error:
        raise HTTPException(503, "Login database is unavailable.")

    if user is None:
        raise HTTPException(
            401,
            "Session expired or invalid. Please sign in.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.get("/me")
def me(
    response: Response,
    user: Annotated[dict, Depends(current_user)],
):
    response.headers["Cache-Control"] = "no-store"
    return {"id": str(user["id"]), "email": user["email"]}


@router.post("/logout")
def logout(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer)
    ],
    user: Annotated[dict, Depends(current_user)],
):
    try:
        with connection() as conn:
            conn.execute(
                "DELETE FROM user_sessions WHERE token_hash = %s AND user_id = %s",
                (token_digest(credentials.credentials), user["id"]),
            )
    except psycopg.Error:
        raise HTTPException(503, "Login database is unavailable.")
    return {"logged_out": True}
