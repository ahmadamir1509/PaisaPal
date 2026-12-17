"""Shared FastAPI dependencies.

Every protected route declares `user: CurrentUser`. FastAPI then:
  1. reads the "Authorization: Bearer <token>" header,
  2. looks the token up in the sessions table,
  3. returns the logged-in user or answers 401.
Routes then filter every SQL query by user["id"], which is how one user's data
is kept away from another user.
"""

import sqlite3
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from database.db import get_db
from services.auth_service import get_user_for_token

DB = Annotated[sqlite3.Connection, Depends(get_db)]

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    conn: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> dict:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated. Please log in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise unauthorized
    user = get_user_for_token(conn, credentials.credentials)
    if user is None:
        raise unauthorized
    return user


CurrentUser = Annotated[dict, Depends(get_current_user)]


def get_admin(user: CurrentUser) -> dict:
    """The role is read from the database on every request, never from the browser."""
    if user["role"] != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an administrator can do this.")
    return user


AdminUser = Annotated[dict, Depends(get_admin)]
