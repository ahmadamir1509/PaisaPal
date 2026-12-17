"""PaisaPal FastAPI application entry point.

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m uvicorn main:app --reload --port 8000
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import admin, agent, ai, approvals, auth, budgets, expenses, goals, health, memory, recurring, reports
from config.settings import get_settings
from database.db import init_db

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("paisapal")

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()  # creates the SQLite tables automatically on first start
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Personal Budget and Expense Agent with Long-Term Memory",
    lifespan=lifespan,
)

# Only the React dev server origins listed in CORS_ORIGINS may call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return readable validation messages: {"detail": "...", "errors": [{"field", "message"}]}."""
    errors = []
    for err in exc.errors():
        field = ".".join(str(p) for p in err["loc"] if p not in ("body", "query", "path", "header"))
        message = err["msg"].removeprefix("Value error, ")
        errors.append({"field": field or None, "message": message})
    first = errors[0] if errors else {"field": None, "message": "Invalid request."}
    detail = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
    return JSONResponse(status_code=422, content={"detail": detail, "errors": errors})


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    # Log the technical details on the server; never send them (or any user data) to the client.
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server. Please try again."})


app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(expenses.router, prefix="/api")
app.include_router(budgets.router, prefix="/api")
app.include_router(goals.router, prefix="/api")
app.include_router(recurring.router, prefix="/api")
app.include_router(memory.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(agent.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(approvals.router, prefix="/api")
app.include_router(admin.router, prefix="/api")


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"message": "PaisaPal API is running. Open /docs for the API documentation."}
