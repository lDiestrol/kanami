# Kanami configuration

English · [Русский](ru/CONFIGURATION.md)

Kanami reads environment variables through `pydantic-settings`. Local
development can use an untracked `.env`. The systemd deployment reads
`/etc/kanami/kanami.env`. Kanami setting names are case-sensitive. Do not put
unknown settings in the project's `.env`.

## Discord

| Variable | Required | Default | Purpose and example |
| --- | --- | --- | --- |
| `DISCORD_TOKEN` | Yes | — | Secret bot token, shown as `replace_me` in examples. Must be non-empty. Never publish or commit it. Regenerate it if exposed. |
| `DISCORD_GUILD_ID` | Yes | — | Positive Discord server ID, shown as `<DISCORD_GUILD_ID>`. Commands and data collection are scoped to this server. |
| `DISCORD_AUDIT_LOG_CHANNEL_ID` | No | feature off | Baseline text channel ID for audit embeds. Without a DB override, omitting it disables general Audit Logging and retention. If return greetings are enabled, ingestion continues for the history that feature needs. |
| `DISCORD_AUTOROLE_ID` | No | feature off | Baseline role ID for new non-bot members. Requires `Manage Roles` and the correct role hierarchy. |
| `DISCORD_ANNIVERSARY_CHANNEL_ID` | No | feature off | Baseline text channel ID for automatic anniversary greetings. Requires `View Channel`, `Send Messages`, and `Embed Links`. |
| `DISCORD_RETURN_CHANNEL_ID` | No | feature off | Baseline text channel ID for return greetings. Requires `View Channel`, `Send Messages`, and `Embed Links`. |
| `DISCORD_GUEST_ROLE_ID` | No | not shown | Stable ID of the Guest role («Гость») for display in `/profile`. |
| `DISCORD_INITIATED_ROLE_ID` | No | not shown | Stable ID of the Initiated role («Посвящённый») for display in `/profile`. |
| `DISCORD_GUARDIAN_ROLE_ID` | No | not shown | Stable ID of the Guardian role («Страж») for display in `/profile`. |
| `DISCORD_PURPLE_ROLE_ID` | No | access denied | Stable ID of the manually assigned Purple role («Фиолетовый»). Allows viewing other members' profiles. |
| `DISCORD_GOLD_ROLE_ID` | No | access denied | Stable ID of the manually assigned Gold role («Золотой»). Allows viewing other members' profiles. |
| `RULES_ACCEPTED_ROLE_ID` | No | role grant off | Stable ID of the role granted after accepting the current PostgreSQL-backed rules. Requires `Manage Roles` and the correct role hierarchy. The role itself is insufficient evidence of acceptance. |
| `MEMBER_RETURN_MIN_ABSENCE_SECONDS` | No | `86400` | Minimum absence for `member.returned`, as a positive number of seconds. The default suppresses leave-and-return cycles shorter than 24 hours. |
| `GAME_TRACKING_ENABLED` | No | `false` | Collects only Discord Activities of type Playing. Requires Presence Intent to be enabled manually in the Discord Developer Portal. Applying a migration does not enable tracking. |
| `GAME_CONFIRM_INTERVAL_SECONDS` | No | `60` | Batch PostgreSQL checkpoint interval for open game sessions, as a positive number of seconds. Kanami does not poll the Discord API for these checkpoints. |
| `DISCORD_BOT_CONTROL_ENABLED` | No | `false` | Enables the restricted loopback HTTP control interface for the bot's own server profile. |
| `DISCORD_BOT_CONTROL_HOST` | No | `127.0.0.1` | Accepts exactly `127.0.0.1`. External binds are prohibited. |
| `DISCORD_BOT_CONTROL_PORT` | No | `8765` | TCP port from 1 to 65535. |
| `DISCORD_BOT_CONTROL_SHARED_SECRET` | When enabled | — | Separate random secret of at least 32 characters. It must differ from the Discord token and match the Web Admin side. |

Do not pass the token as a command-line argument. For a production environment
file, use mode `0640` or stricter and restrict access to `root` and the service group.

Profile v1 role IDs are optional. Authorization does not depend on role display
names. Members can always view their own profile. Viewing another member's
profile requires a role matching the configured `DISCORD_PURPLE_ROLE_ID` or
`DISCORD_GOLD_ROLE_ID`. Omitting the privileged role IDs denies that access.
Profile v1 does not automatically assign those roles or implement progression.

Rules v1 treats `rule_acceptances` as the source of truth.
`RULES_ACCEPTED_ROLE_ID` controls an optional Discord side effect. After the
idempotent write succeeds, the bot attempts to grant the role. A missing or
deleted role, insufficient permissions, or an invalid role hierarchy does
not undo the stored acceptance. After correcting the Discord setup, pressing
the button again safely retries the grant without inserting another acceptance row.

### Game Tracking

By default, Game Tracking is off and Kanami does not request the privileged
Presence Intent. To enable it on a deployed instance:

1. Apply the current Alembic migration.
2. In the Discord Developer Portal, open **Bot → Privileged Gateway Intents**
   and enable **Presence Intent**.
3. Set `GAME_TRACKING_ENABLED=true`.
4. Adjust `GAME_CONFIRM_INTERVAL_SECONDS` if needed.
5. Restart Kanami and check the journal for successful Game startup reconciliation.
6. Start a game and verify that `game_sessions` contains an open row.

Enabling the portal intent alone does not activate the feature, and applying a
migration does not change the runtime configuration. Kanami stores only the
server and user, the game's display name, an optional Discord application ID,
and three UTC session boundaries. It excludes online/idle/dnd and platform
status, Custom Status, Spotify, details/state, party, and Rich Presence secrets.

For its Operations page, standalone Web Admin also reads
`VOICE_CHECKPOINT_INTERVAL_SECONDS`, `GAME_TRACKING_ENABLED`, and
`GAME_CONFIRM_INTERVAL_SECONDS` through shared `RuntimeSettings`. Set them to
the bot process's actual values in the separate Web Admin environment so that
`/admin/system` displays the correct Enabled/Disabled state and checkpoint
interval. These variables give Web Admin neither Discord credentials nor
write access. Setting `GAME_TRACKING_ENABLED=true` on the Web side only changes
the display. The bot process reads its own value from
`/etc/kanami/kanami.env` and runs the tracker.

The four optional IDs below are baselines for server settings. For each setting,
`guild_server_settings` independently stores one of three modes: `env` uses the
baseline, `value` overrides it with a positive Discord ID, and `disabled` turns
off the feature even when an env ID exists. An absent DB row is equivalent to
`env` for all four settings. The migration alone does not change behavior.
The bot applies changes without a restart.

Web Admin uses the same baselines through `RuntimeSettings` for its read-side
display. The bot and Web Admin are separate processes and can use separate
environment files. Web Admin never reads `/etc/kanami/kanami.env` automatically.
If the bot has an ENV baseline, supply the same values to standalone Web Admin.

```dotenv
DISCORD_AUTOROLE_ID=<discord-role-id>
DISCORD_AUDIT_LOG_CHANNEL_ID=<discord-channel-id>
DISCORD_ANNIVERSARY_CHANNEL_ID=<discord-channel-id>
DISCORD_RETURN_CHANNEL_ID=<discord-channel-id>
```

Web Admin uses them to compute and display the effective value from source
`ENV` using SELECT-only queries. If they are omitted, the bot still uses its
own environment and Web Admin shows the corresponding baseline as disabled.
Web Admin's PostgreSQL connection remains read-only for this contract, it does
not receive the Discord bot token, and writes go through loopback Bot Control.
The `value` and `disabled` database overrides take precedence. Mode `env`
restores the baseline configured for both processes.

## PostgreSQL

| Variable | Required | Default | Purpose and example |
| --- | --- | --- | --- |
| `DATABASE_URL` | Yes | — | SQLAlchemy URL must use asyncpg: `postgresql+asyncpg://kanami_app:replace_me@127.0.0.1:5432/discord_stats_prod`. |

Percent-encode reserved URL characters in passwords. Treat the URL as a secret.
Alembic uses the same variable and does not require Discord settings.

### Publishing Rules v1.0 for the first time

Migration `b6e2c8f91a47` creates only the schema. It has no production server ID
and does not insert rules. After `alembic upgrade head` and successful reference
provisioning, verify that the configured server exists in `guilds`, then run
the separate transactional seed. In your local environment, prepare
`RULES_PSQL_URL` for `psql` and set `DISCORD_GUILD_ID` to your server ID. Keep
these values private.

```bash
psql --dbname="$RULES_PSQL_URL" \
  -v guild_id="$DISCORD_GUILD_ID" \
  -f /opt/kanami/scripts/publish_rules_v1.sql
```

`psql` takes a normal PostgreSQL DSN without SQLAlchemy's `+asyncpg` suffix.
The script is for one-time bootstrapping. It locks the existing server row and
inserts the exact v1.0 content and metadata only if the server has no rulesets.
A missing server or any existing version raises an error before `INSERT` and
rolls back the whole transaction. The script never archives or replaces rules.
Publish versions 1.1 and later through the application or Web Admin. Use your
actual `DISCORD_GUILD_ID` when running the seed. The Rules v1 implementation did
not itself deploy or insert production data.

## Web Admin

Web Admin is a separate process. It requires `DATABASE_URL`, an existing
`DISCORD_GUILD_ID` that scopes member lists and details to one server, and a
separate Discord OAuth2 confidential client. It neither needs nor uses the
Discord bot token for OAuth identity. Lifetime voice totals reuse the shared
optional `VOICE_MIN_SESSION_SECONDS`, defaulting to `10`.

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `WEB_ADMIN_HOST` | No | `127.0.0.1` | Literal IP for the separate HTTP process. Loopback requires no opt-in. A specific RFC1918 IPv4 or IPv6 ULA is supported with opt-in. Hostnames, wildcard, link-local, and public IPs are prohibited. |
| `WEB_ADMIN_ALLOW_PRIVATE_BIND` | No | `false` | Explicitly permits binding to a private non-loopback address. It does not affect OAuth redirect or cookie policy and never applies to Bot Control. |
| `WEB_ADMIN_PORT` | No | `8000` | TCP port from 1 to 65535. |
| `WEB_ADMIN_DISCORD_CLIENT_ID` | Yes | — | Positive decimal Discord OAuth2 application ID. |
| `WEB_ADMIN_DISCORD_CLIENT_SECRET` | Yes | — | Non-empty OAuth2 client secret. Store it securely and separately from the bot token. |
| `WEB_ADMIN_DISCORD_REDIRECT_URI` | Yes | — | Exact callback URI with path `/admin/auth/discord/callback`, without credentials, query, or fragment. Must match the Discord Developer Portal. |
| `WEB_ADMIN_ALLOWED_USER_IDS` | No | empty list | Comma-separated permanent OWNER Discord user IDs. Whitespace and empty entries are ignored and duplicates are removed. Active DB grants can add ADMIN access and cannot downgrade OWNER. |
| `WEB_ADMIN_COOKIE_SECURE` | No | `true` | Explicit setting. `false` is allowed only with a loopback HTTP redirect URI for local development or an SSH tunnel. |
| `WEB_ADMIN_SESSION_LIFETIME_SECONDS` | No | `28800` | Absolute server-side session lifetime from 300 to 86400 seconds. No sliding renewal. |
| `WEB_ADMIN_BOT_CONTROL_URL` | No | feature off | Exact base URL `http://127.0.0.1:<port>`, without credentials, path, query, or fragment. Set it only together with the shared secret. |
| `WEB_ADMIN_BOT_CONTROL_SHARED_SECRET` | No | feature off | Separate random secret of at least 32 characters. It must match the bot's value and is set only together with the URL. |

For local `http://localhost:8000` set `WEB_ADMIN_COOKIE_SECURE=false` explicitly.
Use `true` for HTTPS. Startup rejects HTTP with a non-loopback redirect host and
HTTPS with an insecure cookie. The callback URI is never derived from `Host` or
`X-Forwarded-*`. Uvicorn does not trust `Forwarded` or `X-Forwarded-*`.
Configuration controls those security decisions.

OAuth `identify` confirms identity only. Authorization resolves IDs in
`WEB_ADMIN_ALLOWED_USER_IDS` as OWNER, otherwise considers active
`web_admin_access_grants` for ADMIN, then requires current non-bot membership
(`left_at IS NULL`) in `DISCORD_GUILD_ID` based on PostgreSQL. Only then does it
create a session. Invalid, zero, negative, or non-decimal OWNER IDs cause a
startup validation error. Public deployments must use an HTTPS reverse proxy.
A same-host proxy uses loopback. A remote proxy requires
`WEB_ADMIN_ALLOW_PRIVATE_BIND=true` and a firewall permitting TCP/8000 from
the proxy VM only. Sessions and outstanding OAuth transactions live only in
process memory and are lost on restart. Neither a migration nor
`WEB_ADMIN_SESSION_SECRET` is required.

The `/admin/settings/bot-profile` page changes only the nickname and avatar
of the bot's own server member in `DISCORD_GUILD_ID`. Web Admin never receives
`DISCORD_TOKEN`. It talks to the Discord process through fixed loopback
control operations with a Bearer shared secret. All POST forms require the
session's CSRF token. Avatars must be PNG or JPEG, at most 8 MiB. Validation
checks MIME type and content signature. The name and extension do not establish
the format. If control configuration is empty, the profile and editing forms
remain unavailable.

Before every bot profile write, after CSRF validation, Web Admin resolves roles
and checks current membership again. Denial or a database error revokes the
session and prevents the control API call. `GET /admin/health` is public and
returns only general `healthy`/`unhealthy` status. See the
[deployment guide](WEB_ADMIN_DEPLOYMENT.md) (Russian).

For production, the bot and Web Admin must receive **separate environment files
or systemd credentials/drop-ins**. The bot environment contains `DISCORD_TOKEN`
and `DISCORD_BOT_CONTROL_SHARED_SECRET`. The Web Admin environment contains the
OAuth settings and `WEB_ADMIN_BOT_CONTROL_SHARED_SECRET`. It must not contain
`DISCORD_TOKEN`. Generate the shared secret separately from all Discord
credentials, protect it with the same access restrictions, and rotate it by
restarting both processes together. A separate Linux user such as `kanami-web`,
with no access to `/etc/kanami/kanami.env`, is recommended. Use the separate
deployment example for `/etc/kanami/kanami-web-admin.env`. Web Admin must receive
`DISCORD_GUILD_ID`, `REPORT_TIMEZONE`, `VOICE_CHECKPOINT_INTERVAL_SECONDS`,
`GAME_TRACKING_ENABLED`, and `GAME_CONFIRM_INTERVAL_SECONDS` explicitly.
Supplying the shared `VOICE_MIN_SESSION_SECONDS` is recommended too. See
[process and secret separation](WEB_ADMIN_DEPLOYMENT.md#разделение-процессов-и-secrets)
(Russian) for a complete example and Git metadata setup for separate service users.

## Corresponding Source

`KANAMI_SOURCE_URL` is an optional runtime setting shared by Discord and Web
Admin. Set it in both service environments when making an AGPL network source
offer. Use a public HTTPS download URL with a full lowercase commit SHA at the
start of a path segment, for example
`https://example.org/source/0123456789abcdef0123456789abcdef01234567.tar.gz`.
Credentials, query strings and fragments are disallowed. Verify the archive
against the exact running source for each service. The engineering wheel also
checks the configured SHA against its embedded build revision. See the
[release and deployment gates](RELEASE_ARTIFACTS.md#corresponding-source-and-redistribution).

## Reporting and time zone

| Variable | Required | Default | Purpose and example |
| --- | --- | --- | --- |
| `REPORT_TIMEZONE` | No | `UTC` | Valid IANA time zone, for example `Europe/Paris`. Sets the local boundaries for “today” in Discord statistics and Web Dashboard, the anniversary date, the text statistics snapshot on member return, and audit time display. |

## Voice

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `VOICE_MIN_SESSION_SECONDS` | No | `10` | Positive whole-session threshold for statistics. Kanami stores shorter sessions and excludes them from the main reports. |
| `VOICE_CHECKPOINT_INTERVAL_SECONDS` | No | `60` | Positive interval for periodically confirming open voice sessions. |

## Retention

All values are positive whole numbers of days.

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `AUDIT_TRANSIENT_RETENTION_DAYS` | No | `90` | Active retention period for transient audit events. Important events have `expires_at = NULL`. |
| `RAW_MESSAGE_RETENTION_DAYS` | No | `90` | Reserved, validated setting. The raw per-message collector and table are unimplemented. It does not affect persistent `daily_text_activity`. |
| `SERVER_EVENT_RETENTION_DAYS` | No | `365` | Reserved, validated setting. A separate server-event collector and table are unimplemented. |

Voice sessions and intervals are not automatically deleted based on age. The
operator is responsible for backups and any legally required retention policy.

## Logging

| Variable | Required | Default | Purpose and example |
| --- | --- | --- | --- |
| `LOG_LEVEL` | No | `INFO` | One of `CRITICAL`, `ERROR`, `WARNING`, `INFO`, or `DEBUG`. Logs go to stdout and to the systemd journal. |

When investigating problems, keep the token and the full `DATABASE_URL` out of
log messages and public reports.
