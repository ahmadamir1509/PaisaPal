"""Authentication endpoints: email check, register, login, forgotten password, logout, me."""

from fastapi import APIRouter, HTTPException, Request, Response, status

from config.settings import get_settings
from api.deps import DB, CurrentUser
from schemas.auth import (
    EmailCheckOut,
    EmailRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from memory import short_term
from services import auth_service, password_reset, throttle
from services.email_check import email_problem
from services.mailer import MailFailed

router = APIRouter(prefix="/auth", tags=["Authentication"])


LOGIN_WINDOW = 300  # seconds


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/check-email", response_model=EmailCheckOut, summary="Is this email valid, and is it registered?")
def check_email(body: EmailRequest, request: Request, conn: DB) -> dict:
    # This tells anyone whether an address is registered, so it is limited per computer.
    throttle.hit(f"check:{_client(request)}", 30, 60)
    email = body.email.lower()
    if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        return {"valid": True, "exists": True}
    problem = email_problem(email)
    return {"valid": problem is None, "exists": False, "message": problem}


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, conn: DB) -> dict:
    if problem := email_problem(body.email):
        raise HTTPException(422, problem)
    try:
        return auth_service.register_user(conn, body.email, body.full_name, body.password)
    except auth_service.EmailAlreadyRegistered:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, conn: DB) -> dict:
    key = f"login:{body.email}"
    throttle.check(key, 10, LOGIN_WINDOW)  # slows down password guessing
    try:
        user = auth_service.authenticate(conn, body.email, body.password)
    except auth_service.InvalidCredentials:
        throttle.record(key, LOGIN_WINDOW)
        # Same message for "unknown email" and "wrong password"
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password.")
    except auth_service.AccountDisabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled. Please contact the administrator.")
    throttle.clear(key)
    token, expires_at = auth_service.create_session(conn, user["id"])
    return {"access_token": token, "token_type": "bearer", "expires_at": expires_at, "user": user}


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED, summary="Email a one-time reset code to the account")
def forgot_password(body: EmailRequest, request: Request, conn: DB) -> dict:
    email = body.email.lower()
    if not get_settings().mail_configured:
        raise HTTPException(503, "Sending email is not set up on this server yet (SMTP_USER and SMTP_PASSWORD in backend/.env).")
    throttle.hit(f"forgot:{_client(request)}", 5, LOGIN_WINDOW)
    throttle.hit(f"forgot-mail:{email}", 3, 900)  # nobody's inbox can be flooded
    try:
        password_reset.send_code(conn, email)
    except MailFailed:
        raise HTTPException(502, "The email could not be sent. Please try again in a moment.")
    return {"message": "If this email has an account, a reset code is on its way."}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT, summary="Set a new password with a one-time code")
def reset_password(body: ResetPasswordRequest, request: Request, conn: DB) -> Response:
    throttle.hit(f"reset:{_client(request)}", 15, LOGIN_WINDOW)
    try:
        password_reset.reset_password(conn, body.email.lower(), body.code, body.password)
    except password_reset.InvalidCode:
        raise HTTPException(400, "This code is wrong or has expired. Ask for a new one.")
    throttle.clear(f"login:{body.email.lower()}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: CurrentUser, conn: DB) -> Response:
    auth_service.revoke_session(conn, user["session_id"])
    short_term.clear_user(user["id"])  # conversation (short-term) memory ends with the session
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> dict:
    return user
