"""Reports and dashboard figures, calculated in Python from the user's own records (Tool 7)."""

from datetime import date

from fastapi import APIRouter, Query

from api.deps import DB, CurrentUser
from api.expenses import raise_for
from tools import report_tool

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/weekly", summary="Weekly report: totals, categories, daily breakdown, change vs last week")
def weekly(user: CurrentUser, conn: DB, week_of: date | None = None):
    result = report_tool.generate_weekly_report(conn, user["id"], week_of)
    raise_for(result)
    return result.data


@router.get("/monthly", summary="Monthly report: categories, daily spending, 6-month trend, budget vs actual")
def monthly(user: CurrentUser, conn: DB, month: str | None = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$")):
    result = report_tool.generate_monthly_report(conn, user["id"], month)
    raise_for(result)
    return result.data


@router.get("/dashboard", summary="Dashboard summary for the current month")
def dashboard(user: CurrentUser, conn: DB):
    return report_tool.dashboard_summary(conn, user["id"])
