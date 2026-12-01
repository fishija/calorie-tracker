# AGENTS.md — Calorie Tracker (`llm-calorie-tracker`)

> **Purpose:** Concise, verified technical reference and agent instructions for this repository. Reflects the repository state as verified from source files, lockfile, Alembic migrations, Docker configs, and static checks.

---

## 1. Project Overview

- **Package Name / Version:** `llm-calorie-tracker` `0.1.0` (MIT License)
- **Summary:** Server-rendered Python **Flask** web application for daily calorie and macronutrient tracking, featuring multimodal **LLM-powered nutrition estimation** (Google Gemini default, Anthropic Claude option) from text descriptions and meal/nutrition-label photos.
- **Core Capabilities:**
  - User registration, login (by username or email), and session management (`Flask-Login`).
  - Effective-dated daily nutritional goals (calories, protein, carbs, fat) with historical preservation and live macro-percentage calculation.
  - Daily meal logging (CRUD), daily macro totals with progress bars, and multi-photo attachments.
  - Bidirectional meal copying (`from` another day into a target day, or `to` one/multiple dates or date ranges).
  - Multimodal AI meal estimation modal (supports newly uploaded photos + existing saved meal photos on edit).

---

## 2. Verified File Structure

```text
calorie-tracker/
├── .github/
│   └── workflows/
│       └── build.yml               # Builds & pushes production Docker image to GHCR on push to main
├── app/
│   ├── __init__.py                 # Application factory create_app(), LoginManager, blueprint registration
│   ├── context_processors.py       # Injects random food emoji (current_food_icon) into templates
│   ├── db.py                       # Shared SQLAlchemy (db) and Flask-Migrate (migrate) instances
│   ├── models.py                   # ORM models: User, Goal, Meal, MealPhoto
│   ├── routes.py                   # main_bp: landing page (/) and DB health check (/health)
│   ├── auth/
│   │   ├── forms.py                # RegisterForm, LoginForm
│   │   └── routes.py               # auth_bp (/auth): /register, /login, /logout
│   ├── dashboard/
│   │   ├── __init__.py             # Exports build_monthly_dashboard(), parse_month_param()
│   │   ├── queries.py              # Single-query monthly meal totals & ordered user goals
│   │   └── services.py             # Calendar grid, ±10% tolerance bars, daily averages & score
│   ├── goals/
│   │   ├── forms.py                # StrictIntegerField, GoalForm
│   │   ├── queries.py              # get_todays_goal(), get_goal_for_date()
│   │   └── routes.py               # goals_bp (/goals): /
│   ├── llm/
│   │   ├── estimator.py            # estimate_meal(), _estimate_gemini(), _estimate_claude()
│   │   ├── prompts.py              # ESTIMATE_MEAL_SYSTEM_PROMPT (4-scenario nutrition prompt)
│   │   └── schemas.py              # Pydantic MealEstimation structured output schema
│   ├── meals/
│   │   ├── forms.py                # CommaSeparatedListField, CopyMealsForm, MealForm
│   │   ├── queries.py              # get_meals_for_date()
│   │   ├── routes.py               # meals_bp: day view, add/edit/delete, copy, uploads, AI estimate
│   │   ├── services.py             # compute_totals()
│   │   └── utils.py                # make_unique_filename(), uploaded_files_to_bytes(), stored_files_to_bytes()
│   ├── static/
│   │   ├── css/style.css           # Custom theme & component overrides on top of Bootstrap 5
│   │   └── js/
│   │       ├── copy_meals.js       # Date chip picker & date-range helper for copy_meals (to mode)
│   │       ├── estimate_with_ai.js # Multipart AJAX POST to /meals/estimate_with_ai + modal wiring
│   │       └── goal_percentages.js # Live macro kcal % and total % color-coded calculation
│   └── templates/
│       ├── base.html               # Layout shell, navbar, flashes, Bootstrap 5.0.2 + Popper 2.9.2 CDN
│       ├── index.html              # Unauthenticated landing / authenticated monthly dashboard
│       ├── auth/
│       │   ├── login.html
│       │   └── register.html
│       ├── goals/
│       │   └── index.html          # Daily goal form + macro % indicators + goal history table
│       └── meals/
│           ├── _ai_estimate_modal.html
│           ├── _meal_checklist.html
│           ├── add_meal.html
│           ├── copy_meals.html
│           ├── day_view.html
│           └── edit_meal.html
├── migrations/                     # Alembic / Flask-Migrate environment + 6 linear migration revisions
├── tests/
│   ├── conftest.py                 # Session-scoped Postgres test DB lifecycle + app/client/db/make_user
│   ├── test_auth.py                # Auth forms & routes (21 tests)
│   ├── test_dashboard.py           # Dashboard tolerance math, aggregation & routes (24 tests)
│   ├── test_goals.py               # Goal forms, queries & routes (15 tests)
│   ├── test_llm.py                 # Gemini client mocking & structured parsing (4 tests)
│   ├── test_meals.py               # Meal forms, queries, routes, copy, AI estimate, services, utils (46 tests)
│   └── test_models.py              # Password hashing, unique constraints, cascade/orphan deletion (6 tests)
├── AGENTS.md                       # This document
├── config.py                       # Env/secret loading, LLMProvider/ModelConfig, Dev/Prod/Test configs
├── wsgi.py                         # WSGI entry point exposing `app = create_app()`
├── pyproject.toml                  # Project metadata, dependencies (runtime/dev/prod), Ruff config
├── uv.lock                         # Locked dependency graph (59 packages)
├── Dockerfile                      # Multi-stage build: base -> development / production
├── entrypoint.sh                   # Prod container entrypoint (runs migrations, then Gunicorn)
├── docker-compose.yml              # Base stack: postgres:16-alpine (`db`) + `app` on port 8001
├── docker-compose.override.yml     # Dev override: bind mount, dev target, dev uploads/venv volumes
├── docker-compose.prod.yml         # Prod override: prod target, prod uploads volume
├── .env.sample                     # Environment variable template (`.env` is gitignored)
├── .python-version                 # Pins Python 3.14
└── README.md                       # Quick-start and usage documentation
```

**Workspace artifacts / non-source notes:**
- `instance/` is an empty directory (leftover from Flask instance-relative config).
- `uploads/` is gitignored and stores runtime uploaded meal images.
- `app/llm/__pycache__/tools.cpython-314.pyc` exists as a stale compiled bytecode file for a previously removed `tools.py` module.

---

## 3. Architecture & Routing

### Application Factory & Configuration
- `wsgi.py` calls `app.create_app()` which selects a config class from `config.py` using `FLASK_ENV` (defaults to `"development"`).
- `_get_secret(name, default=None)` in `config.py` supports Docker-style secret files via `<NAME>_FILE` env vars, falling back to `os.environ`.
- Database URIs resolve `DATABASE_URL` (or `TEST_DATABASE_URL` in testing) first, otherwise build `postgresql+psycopg://{user}:{password}@{host}/{db_name}` from `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` (default `"db"`), and `POSTGRES_DB` (or `POSTGRES_TEST_DB`, default `"app_test"`).
- `UPLOAD_FOLDER` defaults to `<repo_root>/uploads` and is auto-created at app startup.
- `TestingConfig` sets `TESTING = True` and `WTF_CSRF_ENABLED = False`, and targets a dedicated throwaway PostgreSQL database (never SQLite) to preserve SQL dialect parity with production.

### Blueprint & Route Map

| Blueprint | Endpoint | Methods | URL Rule | Auth | Notes |
|-----------|----------|---------|----------|------|-------|
| `main` | `main.index` | `GET` | `/` | Public | Landing page when anonymous; monthly nutrition dashboard (`?month=YYYY-MM`) when signed in |
| `main` | `main.health` | `GET` | `/health` | Public | Executes `SELECT 1`, returns `{"status": "ok"}` |
| `auth` | `auth.register` | `GET, POST` | `/auth/register` | Public | Creates `User`, logs in, redirects to `main.index` |
| `auth` | `auth.login` | `GET, POST` | `/auth/login` | Public | Email or username (case-insensitive) + password, safe `next` redirect |
| `auth` | `auth.logout` | `GET` | `/auth/logout` | Required | Logs out user, redirects to `auth.login` |
| `goals` | `goals.index` | `GET, POST` | `/goals/` | Required | Upserts today's goal (`effective_date = date.today()`) + displays history |
| `meals` | `meals.index` | `GET` | `/days/` | Required | Redirects to `/days/<today>/` |
| `meals` | `meals.day_view` | `GET, POST` | `/days/<date_str>/` | Required | Daily macro totals vs effective goal + meal list |
| `meals` | `meals.add_meal` | `GET, POST` | `/days/<date_str>/meals/add` | Required | Creates `Meal` + saves uploaded `MealPhoto` files |
| `meals` | `meals.copy_meals` | `GET, POST` | `/days/<date_str>/meals/copy` | Required | `mode=from` or `mode=to`; clones meal macros/text (not photos) |
| `meals` | `meals.edit_meal` | `GET, POST` | `/meals/<int:meal_id>/edit` | Required | Updates meal, deletes removed photos from disk/DB, adds new photos |
| `meals` | `meals.delete_meal` | `POST` | `/meals/<int:meal_id>/delete` | Required | Removes photo files from disk and deletes `Meal` |
| `meals` | `meals.estimate_with_ai` | `POST` | `/meals/estimate_with_ai` | Required | Accepts `description`, `new_photos`, `existing_photo_ids`; returns `MealEstimation` JSON |
| `meals` | `meals.uploaded_file` | `GET` | `/uploads/<path:filename>` | Required | Serves uploaded image from `UPLOAD_FOLDER` |

---

## 4. Database Schema & Migrations

### Models (`app/models.py`)
1. **`users` (`User`, `UserMixin`)**: `id`, `username` (`String(32)`, unique, indexed), `email` (`String(255)`, unique, indexed), `password_hash` (`String(255)` via Werkzeug), `created_at` (UTC naive `DateTime`).
2. **`goals` (`Goal`)**: `id`, `user_id` (`FK -> users.id`), `effective_date` (`Date`), `calorie_kcal`, `protein_g`, `carb_g`, `fat_g` (all `Integer`), `created_at`.
   - Constraint: `UniqueConstraint("user_id", "effective_date", name="uq_user_goal_date")`.
   - Lookup rule (`get_goal_for_date`): latest goal with `effective_date <= selected_date`, falling back to earliest goal with `effective_date > selected_date`, or `None`.
3. **`meals` (`Meal`)**: `id`, `user_id` (`FK -> users.id`), `logged_date` (`Date`), `name` (`String(255)`), `calorie_kcal`, `protein_g`, `carb_g`, `fat_g` (`Numeric(6, 1)`), `description` (`Text`, nullable), `created_at`.
   - Relationship: `photos = db.relationship("MealPhoto", backref="meal", cascade="all, delete-orphan")`.
4. **`meal_photos` (`MealPhoto`)**: `id`, `meal_id` (`FK -> meals.id`), `filename` (`String(255)`), `uploaded_at`.

### Migration Chain (`migrations/versions/`)
Verified linear chain with a single head (`6febd7a71687`):
1. `6b1e21e3bcc4` — `create users table`
2. `55ba37b9aea2` — `create goals table`
3. `1eb4e7a5b887` — `create meals table` (creates `meals` and `meal_photos`)
4. `39a6a58e6864` — `normalize goals and meals tables` (`effective_date` DateTime -> Date, `updated_at` -> `created_at`)
5. `4f99878da8ec` — `state uniqueconstraint in goals table` (`uq_user_goal_date`)
6. `6febd7a71687` *(head)* — `meals: convert integer values to numeric` (`Numeric(6, 1)`)

---

## 5. LLM Integration (`app/llm/`)

- **Configuration (`config.py`):** `Config.MODEL_CFG` is a Pydantic `ModelConfig(provider, api_key, model_name)` currently set to `LLMProvider.GOOGLE`, `GOOGLE_API_KEY`, `model_name="gemini-3.8-flash"`.
- **Prompt (`app/llm/prompts.py`):** `ESTIMATE_MEAL_SYSTEM_PROMPT` defines 4 prioritized scenarios (nutrition facts label -> packaged meal photo -> general food photo -> text only), defaults to European recipes/portion norms unless overridden, and mandates always returning a best-effort estimate with `confidence`, `assumptions`, and `source_type`.
- **Structured Output (`app/llm/schemas.py`):** `MealEstimation(BaseModel)` with fields: `meal_summary: str`, `calorie_kcal: float`, `protein_g: float`, `fat_g: float`, `carb_g: float`, `confidence: str`, `assumptions: str`, `source_type: str`.
- **Execution (`app/llm/estimator.py`):**
  - **Google Gemini (`_estimate_gemini`):** Calls `genai.Client(api_key=...).interactions.create(...)` with JSON schema `response_format` and parses via `MealEstimation.model_validate_json(interaction.output_text)`.
  - **Anthropic Claude (`_estimate_claude`):** Calls `anthropic.Anthropic(api_key=...).messages.parse(..., output_format=MealEstimation)` *(see Known Gaps below regarding image handling)*.
- **Client Flow:** `app/static/js/estimate_with_ai.js` gathers `#description`, `#new_photos`, and unchecked `remove_photos` checkboxes (`existing_photo_ids` on the edit page), POSTs `FormData` to `/meals/estimate_with_ai`, renders `_ai_estimate_modal.html`, and populates the macro form fields on accept.

---

## 6. Dependencies & Toolchain Verification

All direct dependencies declared in `pyproject.toml` match `uv.lock` (59 total locked packages) and are verified in use:

| Group | Package | Constraint | Locked | Usage |
|-------|---------|------------|--------|-------|
| Runtime | `flask` | `>=3.1.3` | `3.1.3` | Core WSGI web framework, blueprints, Jinja2 templates |
| Runtime | `flask-sqlalchemy` | `>=3.1.1` | `3.1.1` | ORM integration (`app/db.py`, `app/models.py`) |
| Runtime | `flask-migrate` | `>=4.1.0` | `4.1.0` | Alembic schema migrations (`migrations/`) |
| Runtime | `flask-login` | `>=0.6.3` | `0.6.3` | Session auth, `@login_required`, `UserMixin` |
| Runtime | `flask-wtf` | `>=1.3.0` | `1.3.0` | Forms, CSRF tokens, file validators (`wtforms` transitive) |
| Runtime | `email-validator` | `>=2.3.0` | `2.3.0` | Required by WTForms `Email()` validator in `RegisterForm` |
| Runtime | `werkzeug` | `>=3.1.8` | `3.1.8` | Password hashing, `secure_filename`, test helpers |
| Runtime | `psycopg[binary]` | `>=3.3.4` | `3.3.4` | PostgreSQL driver (`postgresql+psycopg://`) + test DB admin |
| Runtime | `pydantic` | `>=2.13.4` | `2.13.4` | `ModelConfig` (`config.py`) & `MealEstimation` (`app/llm/schemas.py`) |
| Runtime | `google-genai` | `>=2.22.0` | `2.22.0` | Gemini Interactions API client (`app/llm/estimator.py`) |
| Runtime | `anthropic` | `>=0.116.0` | `0.116.0` | Claude Messages Parse API client (`app/llm/estimator.py`) |
| Runtime | `python-dotenv` | `>=1.2.2` | `1.2.2` | `.env` loading in `config.py` |
| Dev | `pytest` | `>=9.1.1` | `9.1.1` | Test suite (`tests/`, 116 collected tests) |
| Dev | `ruff` | `>=0.15.21` | `0.15.21` | Linting (`E`, `F`, `I`, `N`) & formatting (`line-length = 100`, `py314`) |
| Prod | `gunicorn` | `>=26.0.0` | `26.0.0` | Production WSGI server in `entrypoint.sh` (not installed in dev `.venv`) |
| Frontend CDN | Bootstrap + Popper | `5.0.2` / `2.9.2` | Pinned w/ SRI | Loaded via jsDelivr in `app/templates/base.html` |

---

## 7. Build, Deployment & Verification Status

### Build & Runtime Setup
- **Python & Package Manager:** Python `3.14` + `uv` (`ghcr.io/astral-sh/uv:0.11.23` in `Dockerfile`).
- **Docker Stages (`Dockerfile`):**
  - `base`: `python:3.14-slim`, copies `uv`, `pyproject.toml`, `uv.lock`.
  - `development`: `uv sync --frozen`, runs `flask run --host 0.0.0.0 --port 8001 --debug`.
  - `production`: `uv sync --group prod --frozen --no-dev`, copies `app/`, `config.py`, `wsgi.py`, `migrations/`, `entrypoint.sh`.
- **Docker Compose:**
  - Dev: `docker compose up -d` (combines `docker-compose.yml` + `docker-compose.override.yml`), exposes port `8001`.
  - Prod: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up`.
- **CI/CD (`.github/workflows/build.yml`):** On push to `main`, builds the `production` Docker target via Buildx and pushes `:latest` and `:<sha>` to `ghcr.io/<repo>`.

### Verification Results (Latest Scan)
- **Byte-compilation (`python -m compileall`):** Passed for `app/`, `config.py`, `wsgi.py`, `tests/`.
- **Lint & Format (`ruff check .`, `ruff format --check .`):** Passed (`All checks passed!`, 27 files formatted).
- **App Initialization (`import wsgi`, `flask routes`):** Passed (`<Flask 'app'>`, 4 blueprints, 15 routes).
- **Migrations (`flask db heads` / `history`):** Passed (single head `6febd7a71687`, 6 linear revisions).
- **Test Collection (`pytest --collect-only`):** 116 tests collected across 6 test modules.
- **Test Execution Note:** `tests/conftest.py` runs an `autouse=True` session fixture (`_test_database`) that connects to PostgreSQL (`POSTGRES_HOST`, defaulting to Docker service `db`) to drop/recreate `app_test`. Running `pytest` outside the Docker network requires a live local PostgreSQL instance with `POSTGRES_HOST=localhost` or `TEST_DATABASE_URL` configured, or running inside Docker via `docker compose exec app uv run pytest`.

---

## 8. Agentic Guidelines & Known Technical Gaps

### Working Conventions for Agents
- **Environment & Secrets:** Never read, print, or commit `.env`. Use `.env.sample` for variable reference.
- **Code Style:** Always run `ruff check .` and `ruff format --check .` after Python edits (`line-length = 100`, double quotes, `E/F/I/N` rules).
- **Schema Changes:** Update `app/models.py` and generate a matching Alembic migration (`flask db migrate -m "..."`). Do not edit existing applied migrations.
- **Ownership Enforcement:** Every user-scoped route/query must filter by `current_user.id`.

### Verified Gaps & Gotchas to Keep in Mind
1. **`_estimate_claude` ignores images (`app/llm/estimator.py`):** Builds a `content` list for `image_bytes_list`, then passes `messages=[{"role": "user", "content": prompt}]` instead of combining `content` + the text prompt.
2. **Production `entrypoint.sh` vs `prod` dependency group:** `Dockerfile` installs `gunicorn` via `uv sync --group prod --frozen --no-dev`, but `entrypoint.sh` invokes `uv run --no-dev ...` without `--group prod` or `--no-sync`, which can trigger a re-sync that drops the `prod` group at container start.
3. **Import-time LLM secret validation (`config.py`):** `Config.MODEL_CFG` instantiates `ModelConfig(api_key=_get_secret("GOOGLE_API_KEY"), ...)` at class definition time; missing `GOOGLE_API_KEY` raises a Pydantic `ValidationError` on import (even for non-LLM tasks or testing).
4. **Type / MIME mismatches in image encoding (`app/meals/utils.py`, `app/llm/estimator.py`):** `uploaded_files_to_bytes()` and `stored_files_to_bytes()` are annotated `-> list[bytes]` but return base64-encoded `list[str]`. Both estimator functions hardcode `image/jpeg` even though `MealForm` also accepts `.png`.
5. **Upload route ownership check (`app/meals/routes.py`):** `GET /uploads/<path:filename>` requires `@login_required` but does not verify that `filename` belongs to a `MealPhoto` owned by `current_user`.
6. **Username case-insensitivity check on registration (`app/auth/routes.py`):** Compares `db.func.lower(User.username) == username` without lowercasing `username` first; mixed-case duplicate usernames can bypass the pre-check (and `RegisterForm` caps username at 25 chars vs `String(32)` in DB).
7. **CSRF scope:** `CSRFProtect` is not registered app-wide; `FlaskForm` routes have CSRF tokens, whereas raw `POST` endpoints (`POST /meals/<id>/delete` and `POST /meals/estimate_with_ai`) do not validate CSRF tokens.
8. **`estimate_with_ai` response header (`app/meals/routes.py`):** Returns `meal_estimation.model_dump_json()` (a plain `str`), so Flask serves `text/html` instead of `application/json` (worked around by `response.json()` in JS and `get_json(force=True)` in tests).
9. **Minor UI / docs polish items:**
   - `app/static/js/copy_meals.js` queries `input[name="meal_ids"]` instead of WTForms' `input[name="meals"]` (disabled submit toggle is currently commented out).
   - `copy_meals` does not guard against an invalid `?mode=` value (leaving `from_date` unbound).
   - `.env.sample` comment states Postgres vars are "used in production only", whereas dev and test configs also use PostgreSQL.
   - `.github/workflows/build.yml` builds and pushes Docker images without running `ruff` or `pytest`.
