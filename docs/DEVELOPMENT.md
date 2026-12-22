# Development

English · [Русский](ru/DEVELOPMENT.md)

## Quick start

Install Python 3.13 and [uv](https://docs.astral.sh/uv/).

Get the primary Forgejo HTTPS clone URL from the owner and substitute it
for the example URL in this command.

```bash
git clone https://forgejo.example.invalid/owner/kanami.git
cd kanami
uv sync
```

Create a local `.env` from `.env.example` if you need to run the application.
Keep real credentials out of Git.

```bash
uv run python -m discord_stats_bot
```

## Git workflow

Forgejo is the sole primary repository. GitHub is the full public mirror and a
read-only source for comparison and independent review. Develop and open PRs on
Forgejo. A Forgejo push may immediately expose intermediate commits on GitHub.
Keep private work local and review the complete newly reachable history before
pushing. GitHub-only refs may be overwritten or deleted by the mirror.

Start `feature/*`, `fix/*` or `docs/*` from current `beta` unless the task
requires a different baseline. Prefer Squash Merge into `beta` after review.
Promote an accepted `beta` to stable `main` by merge commit. Start hotfixes from
`main` and carry accepted fixes back to `beta`. Obtain separate approval for
the required publication, PR, merges, release and manual deployment.

Git mirroring transfers Git refs and objects. GitHub Release metadata and
attached assets must be published separately. Release channels are independent
of branch names. GitHub remains available for public source downloads.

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
