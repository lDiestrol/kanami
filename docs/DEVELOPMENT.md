# Development

English · [Русский](ru/DEVELOPMENT.md)

## Quick start

Install Python 3.13 and [uv](https://docs.astral.sh/uv/).

Get the primary Forgejo SSH clone URL from the owner and substitute it
for the example URL in this command.

```bash
git clone ssh://git@forgejo.example.invalid/owner/kanami.git
cd kanami
uv sync
```

Create a local `.env` from `.env.example` if you need to run the application.
Keep real credentials out of Git.

```bash
uv run python -m discord_stats_bot
```

## Git workflow

Forgejo is the sole primary repository and is private. GitHub is the full
public mirror for comparison and independent review, and hosts public releases.
Develop and open PRs on Forgejo. A Forgejo push may immediately expose
intermediate commits on GitHub.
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
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv lock --check
git diff --check origin/beta
```

The regular test suite can run without PostgreSQL. Integration tests run only
when `TEST_DATABASE_URL` points to a separate disposable test database.

```bash
TEST_DATABASE_URL='postgresql+asyncpg://user:password@127.0.0.1:5432/kanami_test' \
  uv run --locked pytest -m integration
```

Never point integration tests at a production database.

GitHub Actions uses pushes from the Forgejo mirror for `main`, `beta`,
`feature/**`, `fix/**`, `hotfix/**` and `docs/**`. GitHub pull requests into
`main` or `beta` run the full checks for both internal branches and forks.
A GitHub PR and a push may each produce a run. Updates to the same branch
or PR cancel its outdated runs.

The required job uses Python 3.13, locked dependencies and an isolated
PostgreSQL 17 service. It runs the full pytest suite, including PostgreSQL
integration tests, Ruff lint and format checks, lockfile validation and Git diff
whitespace checks. There is no automated deployment.

Before merging in Forgejo, review local results, then compare the source SHA
with GitHub and confirm a successful push run for that SHA. If the mirror has
not synchronized or Actions has no run, CI is still unverified. The integrated
F-02 confirmed the mirror trigger. Markdown links, required documentation and RU/EN meaning are reviewed
locally.

For versioning changes, follow the [release metadata contract](RELEASE_METADATA.md)
and update both [CHANGELOGs](../CHANGELOG.md). Use the installed distribution
metadata for the runtime version.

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
