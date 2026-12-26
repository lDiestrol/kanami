from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from discord_stats_bot.discord import DiscordStatsClient, build_kanami_help_embed
from tests.support.discord import make_interaction


class NoOpDependency:
    pass


def make_client(source_url: str | None = None) -> DiscordStatsClient:
    return DiscordStatsClient(
        guild_id=10,
        reference_provisioner=NoOpDependency(),  # type: ignore[arg-type]
        voice_reconciler=NoOpDependency(),  # type: ignore[arg-type]
        voice_event_handler=NoOpDependency(),  # type: ignore[arg-type]
        corresponding_source_url=source_url,
    )


def test_help_embed_lists_only_current_commands() -> None:
    embed = build_kanami_help_embed()
    text = "\n".join(
        [embed.title or "", embed.description or ""]
        + [f"{field.name}\n{field.value}" for field in embed.fields]
    )

    for command in (
        "/stats",
        "/top",
        "/topmessages",
        "/channels",
        "/channelstats",
        "/together",
        "/serverstats",
        "/activity",
        "/achievements",
        "/anniversaries",
        "/rules",
        "/rules-status",
        "/help",
        "/health",
        "/move",
    ):
        assert command in text
    assert "/leaderboard" not in text
    assert "профиль своей или выбранной голосовой активности за период" in text
    assert "TOP-10 участников по количеству сообщений" in text
    assert "Управлять сервером" in text
    assert embed.footer.text is not None
    assert "Discord" in embed.footer.text


def test_help_is_registered_for_configured_guild_only() -> None:
    client = make_client()

    assert client.tree.get_command("help", guild=client._command_guild) is not None
    assert client.tree.get_command("help") is None


def test_move_is_registered_only_when_a_handler_is_supplied() -> None:
    client = DiscordStatsClient(
        guild_id=10,
        reference_provisioner=NoOpDependency(),  # type: ignore[arg-type]
        voice_reconciler=NoOpDependency(),  # type: ignore[arg-type]
        voice_event_handler=NoOpDependency(),  # type: ignore[arg-type]
        voice_move_command_handler=NoOpDependency(),  # type: ignore[arg-type]
    )

    command = client.tree.get_command("move", guild=client._command_guild)
    assert command is not None
    assert client.tree.get_command("move") is None
    assert tuple(parameter.name for parameter in command.parameters) == (
        "member",
        "destination",
    )
    assert command.default_permissions is None
    assert command.guild_only is True
    serialized = command.to_dict(client.tree)
    assert [(option["name"], option["type"]) for option in serialized["options"]] == [
        ("member", discord.AppCommandOptionType.user.value),
        ("destination", discord.AppCommandOptionType.channel.value),
    ]
    assert serialized["options"][1]["channel_types"] == [
        discord.ChannelType.voice.value
    ]


def test_move_is_not_registered_without_a_handler() -> None:
    client = make_client()

    assert client.tree.get_command("move", guild=client._command_guild) is None
    assert client.tree.get_command("move") is None


@pytest.mark.asyncio
async def test_move_command_forwards_original_invocation_to_handler() -> None:
    handler = MagicMock()
    handler.handle = AsyncMock()
    client = DiscordStatsClient(
        guild_id=10,
        reference_provisioner=NoOpDependency(),  # type: ignore[arg-type]
        voice_reconciler=NoOpDependency(),  # type: ignore[arg-type]
        voice_event_handler=NoOpDependency(),  # type: ignore[arg-type]
        voice_move_command_handler=handler,  # type: ignore[arg-type]
    )
    command = client.tree.get_command("move", guild=client._command_guild)
    interaction = make_interaction()
    member = MagicMock(spec=discord.Member)
    destination = MagicMock(spec=discord.VoiceChannel)

    await command.callback(client, interaction, member, destination)  # type: ignore[union-attr,arg-type]

    handler.handle.assert_awaited_once_with(interaction, member, destination)


def test_client_has_static_online_help_game_presence() -> None:
    client = make_client()

    assert client.status is discord.Status.online
    assert isinstance(client.activity, discord.Game)
    assert client.activity.name == "/help • команды бота"


@pytest.mark.asyncio
@pytest.mark.parametrize("offer_source", [False, True])
async def test_help_responds_ephemeral_without_database_handler(
    offer_source: bool,
) -> None:
    url = f"https://example.org/source/{'a' * 40}.tar.gz"
    client = make_client(url if offer_source else None)
    interaction = make_interaction()

    await client._handle_help_command(interaction)  # type: ignore[arg-type]

    assert len(interaction.response.messages) == 1
    args, message = interaction.response.messages[0]
    assert args == ()
    assert message["ephemeral"] is True
    assert message["embed"].title == "Kanami — статистика сервера"
    fields = message["embed"].fields
    assert any(url in field.value for field in fields) is offer_source
    allowed_mentions = message["allowed_mentions"]
    assert allowed_mentions.everyone is False
    assert allowed_mentions.users is False
    assert allowed_mentions.roles is False
