"""Dashboard module for monthly nutrition tracking and adherence overview."""

from app.dashboard.services import build_monthly_dashboard, parse_month_param

__all__ = ["build_monthly_dashboard", "parse_month_param"]
