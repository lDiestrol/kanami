# Installing Kanami

English · [Русский](ru/INSTALL.md)

This guide covers the documented deployment on a clean Debian 13 VM with
systemd and a local PostgreSQL instance. It assumes basic Linux knowledge and
`sudo` access.

## Before you start

For a small or medium Discord server, start with 1 vCPU, 1 GB of RAM, and 16 GB
of disk space. We recommend 2 vCPUs, 2 GB of RAM, and 32 GB of disk space. The host
needs DNS and HTTPS access to Discord, GitHub, and the Python package index.
Database size depends on activity, retention, and how much history you keep.

## Set up Discord

1. Create an application in the [Discord Developer Portal](https://discord.com/developers/applications).
2. Create its bot user on the **Bot** page. Store its token in a password manager.
   Keep the token out of shell commands, issues, and Git.
3. Under **Privileged Gateway Intents**, enable **Server Members Intent**.
   **Presence Intent** is required only if you explicitly enable Game Tracking.
   Kanami does not use Message Content Intent.
4. Under **OAuth2 > URL Generator**, choose `bot` and `applications.commands`,
   then invite the application to the server.
5. Do not grant `Administrator`. For basic statistics, let the bot see the
   Voice/Stage channels and server text channels you want to track. If you turn on
   Audit Logging, grant `View Channel`, `Send Messages`, and `Embed Links` in the
   audit channel. Automatic anniversary greetings require the same permissions
   in `DISCORD_ANNIVERSARY_CHANNEL_ID`. Autorole requires `Manage Roles`, and the
   Kanami role must rank above the role it assigns.
6. Enable Developer Mode in Discord, right-click your server, and select
   **Copy Server ID**. Use that value for `DISCORD_GUILD_ID`.

The current runtime enables the guilds, members, moderation, voice states,
and guild messages intents. Message content, typing, and direct message
intents stay disabled. Presences require `GAME_TRACKING_ENABLED=true`.

## Automated installation

Clone the repository as a regular user and review the installer before running it.

```bash
git clone https://github.com/lDiestrol/kanami.git
cd kanami
less scripts/install.sh
sudo ./scripts/install.sh
```

The installer supports Debian 13. It:

- installs `ca-certificates`, `git`, Python and venv support, PostgreSQL, and `openssl`;
- creates the `kanami` system user without interactive login;
- clones the checked-out branch and its Git metadata into `/opt/kanami` and
  preserves its upstream `origin` for updates;
- creates the service home `/var/lib/kanami`, installs a pinned `uv` in
  `/opt/kanami-uv`, stores the cache outside the Git tree in `/var/cache/kanami/uv`,
  and runs `uv sync --frozen --no-dev`;
- on a clean local PostgreSQL instance, creates the `discord_stats_prod`
  database, the `kanami_app` role, and a random hexadecimal password;
- creates `/etc/kanami/kanami.env` with mode `0640` and owner `root:kanami`;
- applies `alembic upgrade head` and installs `kanami.service`.

The script preserves existing configuration, database, role, and installation
tree. If it detects an ambiguous partial PostgreSQL setup, it stops and asks
for manual configuration before any existing password is changed.

The first start is manual. The installer leaves the service stopped while
`DISCORD_TOKEN` and `DISCORD_GUILD_ID` are placeholders.

Use a supported production branch, usually `main`. The installer preserves
the source checkout's branch. A public HTTPS `origin` can be updated without
Git credentials. For a private repository or fork, arrange a deploy key or
other credential mechanism accessible to the `kanami` user, whose home is
`/var/lib/kanami`. Keep PATs, private keys, and tokens out of `kanami.env`, Git,
and command examples.

## Configuration

Open the protected environment file.

```bash
sudoedit /etc/kanami/kanami.env
```

Replace the placeholders with your values in that local file.

```dotenv
DISCORD_TOKEN=<BOT_TOKEN>
DISCORD_GUILD_ID=<DISCORD_GUILD_ID>
```

Keep the generated `DATABASE_URL` unless you are moving PostgreSQL. Optional
Audit Logging, Autorole, and automatic anniversary greetings use separate IDs.
See the [configuration reference](CONFIGURATION.md) for settings and defaults.

Never commit the environment file. If the Discord token is exposed, regenerate
it in the Developer Portal and update the local configuration.

## Manual PostgreSQL setup

Use this section if automatic setup does not suit your deployment or PostgreSQL
is already configured. Run the following in `psql` as a PostgreSQL administrator
and choose a strong random password.

```sql
CREATE ROLE kanami_app LOGIN PASSWORD 'replace_with_a_random_password';
CREATE DATABASE discord_stats_prod OWNER kanami_app;
```

Set the following URL in the configuration without shell quotes. Percent-encode
reserved characters in the password.

```dotenv
DATABASE_URL=postgresql+asyncpg://kanami_app:replace_me@127.0.0.1:5432/discord_stats_prod
```

Kanami requires the SQLAlchemy driver `postgresql+asyncpg`. Application startup
does not create tables. Apply migrations as a separate, required deployment step.

## Migrations and first start

The installer already runs `upgrade head`. Before the first start, you can check
the revision by passing only the database URL to Alembic.

```bash
DATABASE_URL="$(sudo sed -n 's/^DATABASE_URL=//p' /etc/kanami/kanami.env)"
sudo -u kanami env DATABASE_URL="$DATABASE_URL" \
  /opt/kanami/.venv/bin/alembic -c /opt/kanami/alembic.ini current
sudo -u kanami env DATABASE_URL="$DATABASE_URL" \
  /opt/kanami/.venv/bin/alembic -c /opt/kanami/alembic.ini heads
unset DATABASE_URL
```

Enable and start the service.

```bash
sudo systemctl enable --now kanami
systemctl status kanami --no-pager
journalctl -u kanami -n 100 --no-pager
```

The unit runs `/opt/kanami/.venv/bin/discord-stats-bot` as `kanami`, with
`/opt/kanami` as its working directory and `/etc/kanami/kanami.env` as its
`EnvironmentFile`. The unit does not apply migrations.

The main installer leaves the optional `kanami-web` user,
`kanami-web-admin.service`, and `/etc/kanami/kanami-web-admin.env` for the operator
to set up. Use the separate Web Admin environment example. Keep the main bot's
environment file out of the Web Admin service. Set a specific Git `safe.directory`
using the [Web Admin deployment guide](WEB_ADMIN_DEPLOYMENT.md#git-metadata-при-раздельных-service-users)
(Russian).

## Verify the installation

- `systemctl is-active kanami` reports `active`.
- `alembic current` matches the sole revision reported by `alembic heads`.
- The bot appears online in the configured server.
- All 17 slash commands appear in the server after synchronization.
- `/help` responds.
- `/topmessages` responds, and a new server message increments the daily aggregate.
- `journalctl -u kanami` has no traceback, `ERROR`, or `CRITICAL` messages.

If the commands are missing, first check `DISCORD_GUILD_ID`, the
`applications.commands` scope, and the startup log. Keep the token private
when requesting help.

## Updating

This is the existing Git and systemd update path. `update.sh` fast-forwards
the configured checkout and can migrate the database and restart the service.
Review the intended revision and back up PostgreSQL before running it. The
planned Web Admin update center will use verified release artifacts.

For an installed instance:

```bash
sudo /opt/kanami/scripts/update.sh
```

The script checks for a clean Git tree, performs a fast-forward-only pull,
synchronizes locked dependencies, applies Alembic migrations, updates the systemd
unit, restarts the service, and prints the resulting commit. Dependency or
migration failures stop subsequent steps. The script preserves local changes,
user data, and configuration.

Back up PostgreSQL before a significant production update. Automated backup and
restore are planned.
