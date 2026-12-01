"""Tests for the monthly nutrition dashboard module and routes."""

from datetime import date
from types import SimpleNamespace

import pytest

from app.dashboard.services import (
    build_monthly_dashboard,
    evaluate_metric,
    parse_month_param,
    resolve_goal_for_date_from_list,
)
from app.goals.queries import get_goal_for_date
from app.models import Goal, Meal


@pytest.fixture
def make_goal(db):
    def _make_goal(
        user_id,
        effective_date,
        calorie_kcal=2000,
        protein_g=150,
        carb_g=200,
        fat_g=70,
    ):
        goal = Goal(
            user_id=user_id,
            effective_date=effective_date,
            calorie_kcal=calorie_kcal,
            protein_g=protein_g,
            carb_g=carb_g,
            fat_g=fat_g,
        )
        db.session.add(goal)
        db.session.commit()
        return goal

    return _make_goal


@pytest.fixture
def make_meal(db):
    def _make_meal(
        user_id,
        logged_date,
        name="Meal",
        calorie_kcal=500,
        protein_g=40,
        carb_g=50,
        fat_g=15,
    ):
        meal = Meal(
            user_id=user_id,
            logged_date=logged_date,
            name=name,
            calorie_kcal=calorie_kcal,
            protein_g=protein_g,
            carb_g=carb_g,
            fat_g=fat_g,
        )
        db.session.add(meal)
        db.session.commit()
        return meal

    return _make_meal


class TestParseMonthParam:
    def test_defaults_to_today_when_missing_or_blank(self):
        today = date(2026, 12, 1)
        assert parse_month_param(None, today=today) == (2026, 12)
        assert parse_month_param("", today=today) == (2026, 12)
        assert parse_month_param("   ", today=today) == (2026, 12)

    def test_parses_valid_yyyy_mm(self):
        assert parse_month_param("2026-11") == (2026, 11)
        assert parse_month_param("2027-01") == (2027, 1)

    @pytest.mark.parametrize(
        "bad_value",
        ["invalid", "2026-00", "2026-13", "2026-1", "26-11", "2026/11", "2026-11-01"],
    )
    def test_rejects_invalid_formats(self, bad_value):
        with pytest.raises(ValueError):
            parse_month_param(bad_value)


class TestEvaluateMetric:
    def test_unlogged_day_is_empty(self):
        result = evaluate_metric(0, 2000, is_logged=False)
        assert result["status"] == "empty"
        assert result["bar_width"] == 0.0
        assert result["pct"] is None

    def test_missing_or_zero_target_is_no_goal(self):
        assert evaluate_metric(500, None)["status"] == "no_goal"
        assert evaluate_metric(500, 0)["status"] == "no_goal"
        assert evaluate_metric(500, 0)["bar_width"] == 0.0

    def test_tolerance_band_boundaries(self):
        assert evaluate_metric(1798, 2000)["status"] == "under"
        assert evaluate_metric(1800, 2000)["status"] == "on_target"
        assert evaluate_metric(2000, 2000)["status"] == "on_target"
        assert evaluate_metric(2200, 2000)["status"] == "on_target"

        over = evaluate_metric(2202, 2000)
        assert over["status"] == "over"
        assert over["bar_width"] == 100.0
        assert over["pct"] == 110.1

    def test_decimal_boundary_precision(self):
        # 19.8 / 22 is 0.8999999999999999 in IEEE 754 float, but exact 0.90 in Decimal
        assert evaluate_metric(19.8, 22)["status"] == "on_target"
        assert evaluate_metric(24.2, 22)["status"] == "on_target"


class TestResolveGoalForDateFromList:
    def test_returns_none_for_empty_list(self):
        assert resolve_goal_for_date_from_list([], date(2026, 11, 15)) is None

    def test_falls_back_to_earliest_future_goal(self):
        future = SimpleNamespace(effective_date=date(2026, 12, 10), calorie_kcal=2200)
        later = SimpleNamespace(effective_date=date(2026, 12, 20), calorie_kcal=2400)
        assert resolve_goal_for_date_from_list([future, later], date(2026, 12, 1)) is future

    def test_matches_get_goal_for_date_query_across_mid_month_change(
        self, db, make_user, make_goal
    ):
        user = make_user()
        make_goal(user.id, date(2026, 11, 5), calorie_kcal=2000)
        make_goal(user.id, date(2026, 11, 15), calorie_kcal=2400)

        goals = Goal.query.filter_by(user_id=user.id).order_by(Goal.effective_date.asc()).all()
        for day in (date(2026, 11, 1), date(2026, 11, 5), date(2026, 11, 14), date(2026, 11, 20)):
            assert (
                resolve_goal_for_date_from_list(goals, day).id == get_goal_for_date(user.id, day).id
            )


class TestBuildMonthlyDashboard:
    def test_monthly_aggregation_score_and_averages(self, db, make_user, make_goal, make_meal):
        user = make_user()
        make_goal(
            user.id,
            date(2026, 11, 1),
            calorie_kcal=2000,
            protein_g=150,
            carb_g=200,
            fat_g=70,
        )

        # Day 1: 2 meals totaling 2000 kcal (100% -> on_target)
        make_meal(user.id, date(2026, 11, 1), calorie_kcal=1000, protein_g=80, carb_g=100, fat_g=35)
        make_meal(user.id, date(2026, 11, 1), calorie_kcal=1000, protein_g=70, carb_g=100, fat_g=35)
        # Day 2: 1500 kcal (75% -> under)
        make_meal(
            user.id, date(2026, 11, 2), calorie_kcal=1500, protein_g=120, carb_g=150, fat_g=50
        )
        # Day 3: 2500 kcal (125% -> over)
        make_meal(
            user.id, date(2026, 11, 3), calorie_kcal=2500, protein_g=180, carb_g=250, fat_g=95
        )

        dashboard = build_monthly_dashboard(user.id, 2026, 11, today=date(2026, 12, 1))

        assert dashboard["month_label"] == "November 2026"
        assert dashboard["prev_month"] == "2026-10"
        assert dashboard["next_month"] == "2026-12"
        assert dashboard["is_current_month"] is False

        # Score: 3/30 days logged, 1/3 on calorie target
        assert dashboard["score"]["logged_days"] == 3
        assert dashboard["score"]["total_days"] == 30
        assert dashboard["score"]["logged_pct"] == 10
        assert dashboard["score"]["on_target_days"] == 1
        assert dashboard["score"]["on_target_pct"] == 33

        # Daily average calories across 3 logged days = (2000 + 1500 + 2500) / 3 = 2000
        assert dashboard["monthly_summary"]["calories"]["actual"] == 2000.0
        assert dashboard["monthly_summary"]["calories"]["status"] == "on_target"

        # Verify Monday-first weeks
        for week in dashboard["weeks"]:
            assert len(week) == 7
            assert week[0]["date"].weekday() == 0
            assert week[6]["date"].weekday() == 6

        # Verify individual day statuses
        in_month_days = {
            cell["date"]: cell for week in dashboard["weeks"] for cell in week if cell["in_month"]
        }
        assert in_month_days[date(2026, 11, 1)]["bars"]["calories"]["status"] == "on_target"
        assert in_month_days[date(2026, 11, 2)]["bars"]["calories"]["status"] == "under"
        assert in_month_days[date(2026, 11, 3)]["bars"]["calories"]["status"] == "over"
        assert in_month_days[date(2026, 11, 4)]["bars"]["calories"]["status"] == "empty"

    def test_year_rollover_navigation(self, db, make_user):
        user = make_user()
        jan = build_monthly_dashboard(user.id, 2026, 1, today=date(2026, 1, 15))
        dec = build_monthly_dashboard(user.id, 2026, 12, today=date(2026, 12, 1))

        assert jan["prev_month"] == "2025-12"
        assert jan["next_month"] == "2026-02"
        assert dec["prev_month"] == "2026-11"
        assert dec["next_month"] == "2027-01"

    def test_user_data_isolation(self, db, make_user, make_goal, make_meal):
        user1 = make_user(email="u1@example.com", username="user1")
        user2 = make_user(email="u2@example.com", username="user2")

        make_goal(user2.id, date(2026, 11, 1), calorie_kcal=2000)
        make_meal(user2.id, date(2026, 11, 10), calorie_kcal=2000)

        dashboard = build_monthly_dashboard(user1.id, 2026, 11, today=date(2026, 11, 20))
        assert dashboard["has_goal"] is False
        assert dashboard["score"]["logged_days"] == 0
        assert dashboard["score"]["on_target_days"] == 0


class TestDashboardRoutes:
    def test_unauthenticated_index_renders_landing_page(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert b"Track your meals, know your numbers" in response.data
        assert b"Monthly score" not in response.data

    def test_authenticated_index_renders_dashboard_and_day_links(
        self, client, make_user, make_goal, make_meal
    ):
        user = make_user()
        make_goal(user.id, date(2026, 11, 1), calorie_kcal=2000)
        make_meal(user.id, date(2026, 11, 30), calorie_kcal=1950)

        client.post(
            "/auth/login",
            data={"email_or_username": user.username, "password": "password123"},
        )

        response = client.get("/?month=2026-11")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Summary" in html
        assert "November 2026" in html
        assert "1/30" in html
        assert "days in November you counted calories" in html
        assert "1/1 logged days on target" in html
        assert "/?month=2026-10" in html
        assert "/?month=2026-12" in html
        assert "This month" in html
        assert "/days/2026-11-30/" in html

    def test_future_month_navigation_is_allowed(self, client, make_user):
        user = make_user()
        client.post(
            "/auth/login",
            data={"email_or_username": user.username, "password": "password123"},
        )

        response = client.get("/?month=2028-02")
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "February 2028" in html
        assert "0/29" in html  # 2028 is a leap year

    def test_invalid_month_param_returns_404(self, client, make_user):
        user = make_user()
        client.post(
            "/auth/login",
            data={"email_or_username": user.username, "password": "password123"},
        )

        assert client.get("/?month=not-a-month").status_code == 404
        assert client.get("/?month=2026-13").status_code == 404

    def test_dashboard_without_goal_shows_prompt_banner(self, client, make_user):
        user = make_user()
        client.post(
            "/auth/login",
            data={"email_or_username": user.username, "password": "password123"},
        )

        response = client.get("/?month=2026-11")
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "No daily goal set yet." in html
