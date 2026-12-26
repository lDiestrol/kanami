# Kanami

English · [Русский](README.ru.md)

Kanami is a self-hosted Discord bot for tracking server activity over time. The
bot and its separate Web Admin application are written in Python. PostgreSQL
stores the data, and Alembic manages schema migrations.

## Features

- Voice and Stage channel statistics, leaderboards, and time spent together.
- Daily text activity based on message and reply counts. Kanami does not read or
  store message content. It does not track typing or direct messages.
- Optional game activity tracking, member anniversaries, return greetings,
  and automatic roles. Game tracking requires an explicitly enabled Presence Intent.
- Member profiles, achievements, rules publication and acceptance, and an audit
  trail for supported member, moderation, and voice events.
- A browser-based Web Admin for analytics, operational health, rules, member
  profiles, and supported server settings.

## System requirements

The documented deployment uses Debian 13, systemd, and PostgreSQL on the same
host. You need a Discord application with a bot user, plus network access to
Discord, GitHub, and the Python package index. Development uses Python 3.13 and
`uv`.

| Small or medium server | vCPU | RAM | Disk |
| --- | ---: | ---: | ---: |
| Starting point | 1 | 1 GB | 16 GB |
| Recommended | 2 | 2 GB | 32 GB |

Disk usage depends on activity, retention settings, and audit and statistics history.

1. [Install Kanami](docs/INSTALL.md) and configure the Discord application.
2. Follow the [configuration reference](docs/CONFIGURATION.md) to set up the bot
   and enable optional features.
3. To expose Web Admin, follow the [deployment guide](docs/WEB_ADMIN_DEPLOYMENT.md)
   (Russian).

## Slash commands

The standard bot entry point registers 17 commands in the server configured by
`DISCORD_GUILD_ID`.

| Command | Purpose |
| --- | --- |
| `/help` | Show command help. |
| `/profile [user]` | Show a member profile. |
| `/stats [user] [period]` | Show voice activity for a member. |
| `/games [user] [period]` | Show tracked game activity for a member. |
| `/top [period]` | Rank members by voice activity. |
| `/channels [period]` | Rank voice and Stage channels. |
| `/channelstats <channel> [period]` | Show statistics for a channel. |
| `/together <user1> <user2>` | Show time two members spent together in voice channels. |
| `/serverstats [period]` | Show server-wide voice activity. |
| `/activity [period]` | Show when the server is most active. |
| `/topmessages [period]` | Rank members by message count. |
| `/achievements [user]` | Show a member's achievements. |
| `/anniversaries` | Show upcoming member anniversaries. |
| `/rules` | Show the published rules and an acceptance button. |
| `/rules-status` | Show private rules, publication, and acceptance metrics. |
| `/health` | Show private, read-only diagnostics. |
| `/move <member> <destination>` | Move a connected member to another voice channel. |

Available periods vary by command. `/rules-status` and `/health` require
Discord's `Manage Server` permission (`manage_guild`).

`/move` requires the `voice.move` capability, which is disabled by default.
The caller needs `View Channel` and `Connect` in both channels. The bot needs
those permissions and `Move Members` in both channels. You cannot move yourself.
The destination must be another regular voice channel in the same server.
Stage and AFK channels are unsupported as destinations.

## Web Admin and architecture

The bot connects to Discord through the Gateway. Web Admin runs separately,
authenticates with Discord OAuth2, and checks local authorization before opening
a session. It does not receive the bot token. Operations requiring live Discord
access go through a restricted, authenticated loopback Bot Control interface.
Web Admin binds to loopback by default. Public deployment requires an HTTPS
reverse proxy. See the [Web Admin settings](docs/CONFIGURATION.md#web-admin) and
the [architecture overview](docs/ARCHITECTURE.md) (Russian).

The documented installation updates through the systemd updater script.
Installer v2 and Docker-first are suspended. The supported release profile is
Debian 13 amd64, systemd, CPython 3.13 and PostgreSQL 17. The F-04 release
infrastructure is integrated in `beta`, while formal acceptance remains open,
including GitHub-hosted Release CI. The Rust Lifecycle Service and updates from
Web Admin are planned. The [roadmap](docs/ROADMAP.md) and
[project status](docs/STATUS.md) (Russian) track those stages.

## Development and documentation

Development and PRs use the private primary [Forgejo](docs/DEVELOPMENT.md#git-workflow) repository. [GitHub](https://github.com/lDiestrol/kanami) is the full public mirror and hosts public releases.

- [Development guide](docs/DEVELOPMENT.md) — setup, tests, lint, and migrations.
- [Requirements](docs/REQUIREMENTS.md) — product contracts and Git workflow.
- [Documentation guide](docs/README.md) — language policy and translation backlog.
- [Documentation privacy](docs/DOCUMENTATION_PRIVACY.md) — safe examples and publication rules.

## License and source code

Copyright (c) 2026 lDiestrol. Kanami versions after the licensing transition
are licensed under [GNU AGPL version 3 only](LICENSE) (`AGPL-3.0-only`).
Recipients retain the [MIT permissions](LICENSE-MIT) for material previously
made available under MIT. Third-party components retain their own licenses
and notices. See [NOTICE](NOTICE).

For a deployed instance with the source offer configured, use `/help` in Discord
or the Web Admin Dashboard to obtain the source for that deployment. The build
and publication requirements are in [Release artifacts](docs/RELEASE_ARTIFACTS.md#corresponding-source-and-redistribution).
