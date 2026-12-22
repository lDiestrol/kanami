# Kanami documentation

English · [Русский](ru/README.md)

The tables below show current language coverage. English under `docs/` is
the canonical presentation for the paired technical documentation. Russian
under `docs/ru/` preserves the same meaning. Existing unpaired material stays in
its original language until it is reviewed and translated.

| Category | Document | English | Russian | Coverage |
| --- | --- | --- | --- | --- |
| A. User documentation | Product overview | [README](../README.md) | [README (RU)](../README.ru.md) | Paired |
| B. Installation and operations | Installation and updates | [Install](INSTALL.md) | [Установка](ru/INSTALL.md) | Paired |
| B. Installation and operations | Configuration reference | [Configuration](CONFIGURATION.md) | [Конфигурация](ru/CONFIGURATION.md) | Paired |
| B. Installation and operations | Web Admin deployment | — | [Развёртывание](WEB_ADMIN_DEPLOYMENT.md) | Translation backlog |
| C. Architecture and development | Development guide | [Development](DEVELOPMENT.md) | [Разработка](ru/DEVELOPMENT.md) | Paired |
| C. Architecture and development | Architecture overview | — | [Архитектура](ARCHITECTURE.md) | Review and translate by section |
| D. Requirements and roadmap | Requirements registry | [Requirements](REQUIREMENTS.md) | [Требования](ru/REQUIREMENTS.md) | Paired |
| D. Requirements and roadmap | Roadmap | [Roadmap](ROADMAP.md) | [Roadmap](ru/ROADMAP.md) | Paired |
| D. Requirements and roadmap | Project status | — | [Статус](STATUS.md) | Review and translate by section |
| E. ADRs and technical contracts | Documentation privacy policy | [Documentation privacy](DOCUMENTATION_PRIVACY.md) | [Публичность документации](ru/DOCUMENTATION_PRIVACY.md) | Paired |
| E. ADRs and technical contracts | ADRs | — | — | This baseline has no ADR files. Create translations as agreed ADRs are introduced. |
| F. Historical verification | Smoke reports | — | [Historical results](STATUS.md#исторические-результаты-и-незакрытые-проверки-по-подсистемам) | Preserve original evidence. Translate individual reports on demand. |

## Keeping translations in sync

Update both members of an affected pair in the same change whenever published
behavior, requirements, or contracts change. Keep the same requirement and ADR
IDs. Keep commands, paths, API routes, configuration names, class names,
capability and SQL identifiers, and literal values in their original form.
Share machine-readable schemas and configuration examples across languages
instead of maintaining translated copies of those assets.

Review the pair for equivalent obligations and prohibitions, defaults, privilege
boundaries, approval gates, migration and rollback limits, implementation status,
and acceptance criteria. Check local links and anchors in both versions. For
F-02, propose a check that verifies paired files and reciprocal language links,
compares unique requirement IDs and ADR IDs when present, and validates local
links and anchors. A reviewer still compares meaning and records whether a
one-language edit is purely editorial.

Follow the [documentation privacy policy](DOCUMENTATION_PRIVACY.md) when adding
examples or historical evidence.
