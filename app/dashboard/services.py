"""Service logic for computing monthly dashboard calendar, adherence bars, and scores."""

import calendar
from datetime import date
from decimal import Decimal

from app.dashboard.queries import get_monthly_meal_totals, get_user_goals_ordered
from app.models import Goal

TOLERANCE_LOW = Decimal("0.90")
TOLERANCE_HIGH = Decimal("1.10")
WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def parse_month_param(month_str: str | None, today: date | None = None) -> tuple[int, int]:
    """Parse an optional ``YYYY-MM`` query string into ``(year, month)``.

    Args:
        month_str (str | None): Raw query parameter value.
        today (date | None): Reference date used when ``month_str`` is absent.

    Returns:
        tuple[int, int]: Parsed ``(year, month)`` pair.

    Raises:
        ValueError: If ``month_str`` is not a valid ``YYYY-MM`` calendar month.
    """
    if today is None:
        today = date.today()

    if month_str is None or not month_str.strip():
        return today.year, today.month

    parts = month_str.strip().split("-")
    if len(parts) != 2 or len(parts[0]) != 4 or len(parts[1]) != 2:
        raise ValueError("Invalid month format. Expected YYYY-MM.")

    if not (parts[0].isdigit() and parts[1].isdigit()):
        raise ValueError("Invalid month format. Expected YYYY-MM.")

    year, month = int(parts[0]), int(parts[1])
    if year < 1 or year > 9999 or month < 1 or month > 12:
        raise ValueError("Month out of range.")

    return year, month


def resolve_goal_for_date_from_list(goals: list[Goal], target_date: date) -> Goal | None:
    """Resolve the effective goal for ``target_date`` from chronologically sorted goals.

    Mirrors ``app.goals.queries.get_goal_for_date``:
    - Latest goal with ``effective_date <= target_date``.
    - Fallback to the earliest goal with ``effective_date > target_date``.
    - ``None`` if the user has no goals.
    """
    if not goals:
        return None

    selected = None
    for goal in goals:
        if goal.effective_date <= target_date:
            selected = goal
        else:
            break

    return selected if selected is not None else goals[0]


def evaluate_metric(actual: float, target: float | None, is_logged: bool = True) -> dict:
    """Evaluate a nutritional metric against its target using the ±10% tolerance band.

    Status rules when ``is_logged`` is True and ``target > 0``:
    - ``ratio < 0.90`` -> ``"under"`` (amber)
    - ``0.90 <= ratio <= 1.10`` -> ``"on_target"`` (green)
    - ``ratio > 1.10`` -> ``"over"`` (red)

    Args:
        actual (float): Logged value for the metric.
        target (float | None): Effective goal value for the metric.
        is_logged (bool): Whether at least one meal was logged.

    Returns:
        dict: Evaluation dict with ``actual``, ``target``, ``pct``, ``bar_width``,
            and ``status`` keys.
    """
    rounded_actual = round(float(actual), 1)
    rounded_target = round(float(target), 1) if target is not None else None

    if not is_logged:
        return {
            "actual": 0.0,
            "target": rounded_target,
            "pct": None,
            "bar_width": 0.0,
            "status": "empty",
        }

    if target is None or target <= 0:
        return {
            "actual": rounded_actual,
            "target": rounded_target,
            "pct": None,
            "bar_width": 0.0,
            "status": "no_goal",
        }

    ratio = Decimal(str(actual)) / Decimal(str(target))
    pct = round(float(ratio * Decimal("100")), 1)
    bar_width = round(min(max(pct, 0.0), 100.0), 1)

    if ratio < TOLERANCE_LOW:
        status = "under"
    elif ratio <= TOLERANCE_HIGH:
        status = "on_target"
    else:
        status = "over"

    return {
        "actual": rounded_actual,
        "target": rounded_target,
        "pct": pct,
        "bar_width": bar_width,
        "status": status,
    }


def _format_day_tooltip(day_date: date, totals: dict, goal: Goal | None, is_logged: bool) -> str:
    """Build a concise hover tooltip summarizing a day's logged macros vs goal."""
    date_label = day_date.strftime("%Y-%m-%d")
    if not is_logged:
        return f"{date_label} — No meals logged (click to add)"

    if goal is None:
        return (
            f"{date_label} — {round(totals['calories'])} kcal · "
            f"P {round(totals['proteins'], 1)}g · "
            f"C {round(totals['carbs'], 1)}g · "
            f"F {round(totals['fats'], 1)}g"
        )

    return (
        f"{date_label} — {round(totals['calories'])}/{goal.calorie_kcal} kcal · "
        f"P {round(totals['proteins'], 1)}/{goal.protein_g}g · "
        f"C {round(totals['carbs'], 1)}/{goal.carb_g}g · "
        f"F {round(totals['fats'], 1)}/{goal.fat_g}g"
    )


def _adjacent_months(year: int, month: int) -> tuple[str, str]:
    """Return ``(prev_month, next_month)`` formatted as ``YYYY-MM``."""
    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    return f"{prev_year:04d}-{prev_month:02d}", f"{next_year:04d}-{next_month:02d}"


def build_monthly_dashboard(user_id: int, year: int, month: int, today: date | None = None) -> dict:
    """Assemble all data required to render the monthly nutrition dashboard.

    Args:
        user_id (int): Authenticated user's ID.
        year (int): Target calendar year.
        month (int): Target calendar month (1–12).
        today (date | None): Optional override for today's date (useful for tests).

    Returns:
        dict: Structured dashboard context including navigation metadata,
            monthly score, daily-average summary bars, and Monday-first calendar weeks.
    """
    if today is None:
        today = date.today()

    total_days = calendar.monthrange(year, month)[1]
    first_day = date(year, month, 1)
    last_day = date(year, month, total_days)

    daily_totals = get_monthly_meal_totals(user_id, first_day, last_day)
    goals = get_user_goals_ordered(user_id)

    prev_month, next_month = _adjacent_months(year, month)
    is_current_month = year == today.year and month == today.month

    cal = calendar.Calendar(firstweekday=0)
    raw_weeks = cal.monthdatescalendar(year, month)

    weeks = []
    logged_day_entries = []
    on_target_days = 0

    for raw_week in raw_weeks:
        week_cells = []
        for cell_date in raw_week:
            in_month = cell_date.month == month
            if not in_month:
                week_cells.append(
                    {
                        "date": cell_date,
                        "day_num": cell_date.day,
                        "in_month": False,
                        "is_today": cell_date == today,
                        "is_future": cell_date > today,
                        "is_logged": False,
                        "meal_count": 0,
                        "totals": None,
                        "goal": None,
                        "bars": None,
                        "is_on_target": False,
                        "tooltip": "",
                    }
                )
                continue

            totals = daily_totals.get(
                cell_date,
                {"calories": 0.0, "proteins": 0.0, "carbs": 0.0, "fats": 0.0, "meal_count": 0},
            )
            is_logged = totals["meal_count"] > 0
            goal = resolve_goal_for_date_from_list(goals, cell_date)

            bars = {
                "calories": evaluate_metric(
                    totals["calories"], goal.calorie_kcal if goal else None, is_logged=is_logged
                ),
                "protein": evaluate_metric(
                    totals["proteins"], goal.protein_g if goal else None, is_logged=is_logged
                ),
                "carbs": evaluate_metric(
                    totals["carbs"], goal.carb_g if goal else None, is_logged=is_logged
                ),
                "fat": evaluate_metric(
                    totals["fats"], goal.fat_g if goal else None, is_logged=is_logged
                ),
            }

            is_on_target = is_logged and bars["calories"]["status"] == "on_target"

            cell = {
                "date": cell_date,
                "day_num": cell_date.day,
                "in_month": True,
                "is_today": cell_date == today,
                "is_future": cell_date > today,
                "is_logged": is_logged,
                "meal_count": totals["meal_count"],
                "totals": totals,
                "goal": goal,
                "bars": bars,
                "is_on_target": is_on_target,
                "tooltip": _format_day_tooltip(cell_date, totals, goal, is_logged),
            }
            week_cells.append(cell)

            if is_logged:
                logged_day_entries.append(cell)
                if is_on_target:
                    on_target_days += 1

        weeks.append(week_cells)

    logged_days = len(logged_day_entries)
    logged_pct = round((logged_days / total_days) * 100) if total_days else 0
    on_target_pct = round((on_target_days / logged_days) * 100) if logged_days else 0

    if logged_days > 0:
        avg_calories = (
            sum(entry["totals"]["calories"] for entry in logged_day_entries) / logged_days
        )
        avg_proteins = (
            sum(entry["totals"]["proteins"] for entry in logged_day_entries) / logged_days
        )
        avg_carbs = sum(entry["totals"]["carbs"] for entry in logged_day_entries) / logged_days
        avg_fats = sum(entry["totals"]["fats"] for entry in logged_day_entries) / logged_days

        logged_goals = [entry["goal"] for entry in logged_day_entries if entry["goal"] is not None]
        if logged_goals:
            goal_calories = sum(g.calorie_kcal for g in logged_goals) / len(logged_goals)
            goal_proteins = sum(g.protein_g for g in logged_goals) / len(logged_goals)
            goal_carbs = sum(g.carb_g for g in logged_goals) / len(logged_goals)
            goal_fats = sum(g.fat_g for g in logged_goals) / len(logged_goals)
        else:
            goal_calories = goal_proteins = goal_carbs = goal_fats = None

        monthly_summary = {
            "calories": evaluate_metric(avg_calories, goal_calories, is_logged=True),
            "protein": evaluate_metric(avg_proteins, goal_proteins, is_logged=True),
            "carbs": evaluate_metric(avg_carbs, goal_carbs, is_logged=True),
            "fat": evaluate_metric(avg_fats, goal_fats, is_logged=True),
        }
    else:
        ref_date = today if is_current_month else last_day
        ref_goal = resolve_goal_for_date_from_list(goals, ref_date)
        monthly_summary = {
            "calories": evaluate_metric(
                0.0, ref_goal.calorie_kcal if ref_goal else None, is_logged=False
            ),
            "protein": evaluate_metric(
                0.0, ref_goal.protein_g if ref_goal else None, is_logged=False
            ),
            "carbs": evaluate_metric(0.0, ref_goal.carb_g if ref_goal else None, is_logged=False),
            "fat": evaluate_metric(0.0, ref_goal.fat_g if ref_goal else None, is_logged=False),
        }

    return {
        "year": year,
        "month": month,
        "month_str": f"{year:04d}-{month:02d}",
        "month_name": first_day.strftime("%B"),
        "month_label": first_day.strftime("%B %Y"),
        "prev_month": prev_month,
        "next_month": next_month,
        "current_month": f"{today.year:04d}-{today.month:02d}",
        "is_current_month": is_current_month,
        "has_goal": bool(goals),
        "weekdays": WEEKDAY_LABELS,
        "weeks": weeks,
        "score": {
            "logged_days": logged_days,
            "total_days": total_days,
            "logged_pct": logged_pct,
            "on_target_days": on_target_days,
            "on_target_pct": on_target_pct,
        },
        "monthly_summary": monthly_summary,
    }
