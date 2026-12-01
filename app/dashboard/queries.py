"""Database queries for the monthly nutrition dashboard."""

from datetime import date

from sqlalchemy import func

from app.db import db
from app.models import Goal, Meal


def get_monthly_meal_totals(user_id: int, start_date: date, end_date: date) -> dict[date, dict]:
    """Aggregate daily meal totals and meal counts for a user within a date range.

    Executes a single GROUP BY query to avoid per-day N+1 queries across a month.

    Args:
        user_id (int): The ID of the user whose meals should be aggregated.
        start_date (date): Inclusive start date of the range.
        end_date (date): Inclusive end date of the range.

    Returns:
        dict[date, dict]: Mapping of ``logged_date`` to aggregated macro totals
            and ``meal_count``.
    """
    rows = (
        db.session.query(
            Meal.logged_date,
            func.sum(Meal.calorie_kcal).label("calories"),
            func.sum(Meal.protein_g).label("proteins"),
            func.sum(Meal.carb_g).label("carbs"),
            func.sum(Meal.fat_g).label("fats"),
            func.count(Meal.id).label("meal_count"),
        )
        .filter(
            Meal.user_id == user_id,
            Meal.logged_date >= start_date,
            Meal.logged_date <= end_date,
        )
        .group_by(Meal.logged_date)
        .all()
    )

    return {
        row.logged_date: {
            "calories": float(row.calories or 0),
            "proteins": float(row.proteins or 0),
            "carbs": float(row.carbs or 0),
            "fats": float(row.fats or 0),
            "meal_count": int(row.meal_count or 0),
        }
        for row in rows
    }


def get_user_goals_ordered(user_id: int) -> list[Goal]:
    """Retrieve all nutritional goals for a user ordered by effective date ascending.

    Args:
        user_id (int): The ID of the user.

    Returns:
        list[Goal]: All goals belonging to the user sorted chronologically.
    """
    return Goal.query.filter(Goal.user_id == user_id).order_by(Goal.effective_date.asc()).all()
