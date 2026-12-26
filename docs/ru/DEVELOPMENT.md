# Разработка

[English](../DEVELOPMENT.md) · Русский

## Быстрый старт

Нужны Python 3.13 и [uv](https://docs.astral.sh/uv/):

Получите SSH URL основного репозитория Forgejo у владельца. В команде
замените демонстрационный URL выданным адресом.

```bash
git clone ssh://git@forgejo.example.invalid/owner/kanami.git
cd kanami
uv sync
```

Создайте локальный `.env` на основе `.env.example`, если запускаете application.
Не коммитьте реальные credentials.

```bash
uv run python -m discord_stats_bot
```

## Git workflow

Forgejo — единственный основной репозиторий, он приватный. GitHub — полное
публичное зеркало для чтения, сравнения и независимого review, а также
площадка для публичных релизов. Разработка и PR ведутся в Forgejo.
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
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv lock --check
git diff --check origin/beta
```

Обычный test suite не требует PostgreSQL. Integration tests запускаются только
при заданном `TEST_DATABASE_URL` на отдельную disposable test database:

```bash
TEST_DATABASE_URL='postgresql+asyncpg://user:password@127.0.0.1:5432/kanami_test' \
  uv run --locked pytest -m integration
```

Никогда не направляйте integration tests на production database.

GitHub Actions использует push из зеркала Forgejo для `main`, `beta`,
`feature/**`, `fix/**`, `hotfix/**` и `docs/**`. GitHub PR в `main` или
`beta` запускают все проверки для внутренних веток и форков. GitHub PR и push
могут дать два отдельных запуска. Обновление ветки или PR отменяет её
устаревшие запуски.

Обязательный job использует Python 3.13, зависимости из lockfile и
изолированный PostgreSQL 17. Он запускает весь pytest, включая интеграционные
тесты PostgreSQL, Ruff lint и проверку форматирования, валидацию lockfile и
проверку whitespace в Git diff. Автоматического deployment нет.

Перед merge в Forgejo проверьте локальные результаты, затем сравните SHA
ветки с GitHub и подтвердите успешный запуск по push для этого SHA. Если зеркало
ещё не синхронизировано или Actions не запустился, CI остаётся неподтверждённым.
Запуск от зеркала подтверждён для интегрированного F-02. Для следующих
изменений проверяйте тот же тип запуска. Markdown-ссылки, обязательные документы
и смысловое соответствие RU/EN проверяются локально.

При изменении версионирования соблюдайте [контракт метаданных](RELEASE_METADATA.md)
и обновляйте оба [CHANGELOG](../../CHANGELOG.ru.md). Версию во время выполнения
получайте из метаданных установленного дистрибутива.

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
