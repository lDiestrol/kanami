# Development

English · [Русский](ru/DEVELOPMENT.md)

## Quick start

Install Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/lDiestrol/kanami.git
cd kanami
uv sync
```

Create a local `.env` from `.env.example` if you need to run the application.
Keep real credentials out of Git.

```bash
uv run python -m discord_stats_bot
```

## Checks

```bash
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv lock --check
git diff --check
```

The regular test suite can run without PostgreSQL. Integration tests run only
when `TEST_DATABASE_URL` points to a separate disposable test database.

```bash
TEST_DATABASE_URL='postgresql+asyncpg://user:password@127.0.0.1:5432/kanami_test' \
  uv run pytest -m integration
```

Never point integration tests at a production database.

GitHub Actions runs this set of checks for pushes and pull requests targeting
`main` on Python 3.13. CI starts a disposable PostgreSQL 17 instance and sets
`TEST_DATABASE_URL` to that instance, so the full pytest run includes
PostgreSQL integration tests without production credentials. For the equivalent
local run, set `TEST_DATABASE_URL` to your own disposable test database.

## Migrations

Application startup does not run Alembic.

```bash
DATABASE_URL='postgresql+asyncpg://user:password@127.0.0.1:5432/kanami_dev' \
  uv run alembic upgrade head
uv run alembic history
```

SQLAlchemy schema changes require review of the corresponding Alembic migration
and model and migration tests. Work on a separate branch and follow the
[Git workflow](REQUIREMENTS.md#git-and-authority). Git operations and deployment
depend on the task and the owner's explicit authorization.
