"""Routes module for defining application endpoints."""

from flask import Blueprint, abort, jsonify, render_template, request
from flask_login import current_user
from sqlalchemy import text

from app.dashboard import build_monthly_dashboard, parse_month_param
from app.db import db

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Render the landing page or authenticated monthly nutrition dashboard."""
    if not current_user.is_authenticated:
        return render_template("index.html", dashboard=None)

    try:
        year, month = parse_month_param(request.args.get("month"))
    except ValueError:
        abort(404, description="Invalid month format. Use YYYY-MM.")

    dashboard = build_monthly_dashboard(current_user.id, year, month)
    return render_template("index.html", dashboard=dashboard)


@main_bp.route("/health")
def health():
    """Health check endpoint returning the status of the application."""
    db.session.execute(text("SELECT 1"))
    return jsonify({"status": "ok"})
