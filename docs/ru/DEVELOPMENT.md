# Разработка

[English](../DEVELOPMENT.md) · Русский

## Быстрый старт

Нужны Python 3.13 и [uv](https://docs.astral.sh/uv/):

Получите HTTPS URL основного репозитория Forgejo у владельца. В команде
замените демонстрационный URL выданным адресом.

```bash
git clone https://forgejo.example.invalid/owner/kanami.git
cd kanami
uv sync
```

Создайте локальный `.env` на основе `.env.example`, если запускаете application.
Не коммитьте реальные credentials.

```bash
uv run python -m discord_stats_bot
```

## Git workflow

Forgejo — единственный основной репозиторий. GitHub — полное публичное зеркало
для чтения, сравнения и независимого review. Разработка и PR ведутся в Forgejo.
Push в Forgejo может сразу сделать промежуточные коммиты доступными на GitHub.
Приватная работа остаётся локальной. Перед push проверяйте всю новую достижимую
историю. Refs, существующие только на GitHub, могут быть перезаписаны или удалены.

Создавайте `feature/*`, `fix/*` и `docs/*` от актуальной `beta`, если задача
не требует другой базы. После review предпочтителен Squash Merge в `beta`.
Принятую `beta` продвигайте в стабильную `main` через merge commit. Hotfix
начинайте от `main` и переносите принятые исправления в `beta`. Публикация,
PR, merge, выпуск релиза и ручной deployment согласуются отдельно.

Git-зеркало переносит refs и объекты Git. Метаданные GitHub Releases и
прикреплённые артефакты выпускаются отдельно. Каналы релизов не определяются
именами веток. GitHub доступен для публичной загрузки исходников.

## Проверки

```bash
uv sync --locked
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv lock --check
git diff --check
```

Обычный test suite не требует PostgreSQL. Integration tests запускаются только
при заданном `TEST_DATABASE_URL` на отдельную disposable test database:

```bash
TEST_DATABASE_URL='postgresql+asyncpg://user:password@127.0.0.1:5432/kanami_test' \
  uv run pytest -m integration
```

Никогда не направляйте integration tests на production database.

GitHub Actions автоматически запускает тот же набор проверок для push и pull
request в `main` на Python 3.13. CI поднимает disposable PostgreSQL 17 и передаёт
`TEST_DATABASE_URL` только на временную CI database, поэтому полный `pytest`
включает PostgreSQL integration tests без production credentials. Приведённые
выше команды приблизительно соответствуют CI; для полного локального прогона
дополнительно задайте `TEST_DATABASE_URL` на отдельную disposable test database.

## Миграции

Application startup не применяет Alembic автоматически:

```bash
DATABASE_URL='postgresql+asyncpg://user:password@127.0.0.1:5432/kanami_dev' \
  uv run alembic upgrade head
uv run alembic history
```

Изменения SQLAlchemy schema должны сопровождаться review Alembic migration и
model/migration tests. Работайте в отдельной ветке по правилам
[Git workflow](REQUIREMENTS.md#git-и-полномочия). Полномочия на Git-операции и
deployment определяются задачей и явными разрешениями владельца.
