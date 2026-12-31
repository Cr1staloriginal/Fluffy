"""Production Discord.py-клиент Fluffy с ограничением на Fluffy Town."""

Этот модуль пока не заменяет production main.py: старые cogs используют discord.
Подключать их к этому клиенту можно только после отдельной миграции каждого cog.
"""
from __future__ import annotations

import logging
import os

import discord
from discord.ext import commands

from config import GUILD_ID
from utils.guild_guard import is_allowed_guild
from migration.log_dispatcher import LogDispatcher

logger = logging.getLogger(__name__)


class _ContextResponse:
    """Совместимый интерфейс ответа для гибридных команд discord.py."""

    def __init__(self, ctx: "FluffyContext") -> None:
        self.ctx = ctx

    def is_done(self) -> bool:
        interaction = self.ctx.interaction
        return interaction.response.is_done() if interaction is not None else False

    async def send_message(self, *args, **kwargs):
        interaction = self.ctx.interaction
        if interaction is not None:
            return await interaction.response.send_message(*args, **kwargs)
        kwargs.pop("ephemeral", None)
        return await self.ctx.send(*args, **kwargs)

    async def defer(self, *, ephemeral: bool = False, thinking: bool = False):
        interaction = self.ctx.interaction
        if interaction is not None:
            return await interaction.response.defer(ephemeral=ephemeral, thinking=thinking)
        self.ctx._fluffy_deferred = True
        return None

    async def send_modal(self, modal):
        interaction = self.ctx.interaction
        if interaction is None:
            raise RuntimeError("Модальные окна доступны только при вызове через Discord interaction.")
        return await interaction.response.send_modal(modal)

    async def edit_message(self, *args, **kwargs):
        interaction = self.ctx.interaction
        if interaction is not None:
            return await interaction.response.edit_message(*args, **kwargs)
        return await self.ctx.send(*args, **kwargs)


class _ContextFollowup:
    """Перенаправляет followup-ответы в Interaction или обычный канал."""

    def __init__(self, ctx: "FluffyContext") -> None:
        self.ctx = ctx

    async def send(self, *args, **kwargs):
        interaction = self.ctx.interaction
        if interaction is not None:
            return await interaction.followup.send(*args, **kwargs)
        kwargs.pop("ephemeral", None)
        return await self.ctx.send(*args, **kwargs)


class FluffyContext(commands.Context):
    """Адаптер, позволяющий старым callback-функциям работать с discord.py Context."""

    @property
    def user(self):
        return self.author

    @property
    def response(self):
        return _ContextResponse(self)

    @property
    def followup(self):
        return _ContextFollowup(self)

    @property
    def id(self) -> int:
        return self.interaction.id if self.interaction is not None else self.message.id

    async def edit_original_response(self, *args, **kwargs):
        if self.interaction is not None:
            return await self.interaction.edit_original_response(*args, **kwargs)
        return await self.send(*args, **kwargs)

    async def original_response(self):
        if self.interaction is not None:
            return await self.interaction.original_response()
        return self.message

    async def delete_original_response(self):
        if self.interaction is not None:
            return await self.interaction.delete_original_response()
        return await self.message.delete()

    def __getattr__(self, name: str):
        interaction = self.interaction
        if interaction is not None and hasattr(interaction, name):
            return getattr(interaction, name)
        raise AttributeError(name)


class FluffyBot(commands.Bot):
    """Клиент Fluffy с ограничением на единственный разрешённый сервер."""

    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.voice_states = True
        super().__init__(
            command_prefix=commands.when_mentioned,
            context_cls=FluffyContext,
            intents=intents,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, roles=True, users=True, replied_user=False
            ),
        )
        self.log_dispatcher = LogDispatcher(self)

    async def setup_hook(self) -> None:
        """Загружает только явно перечисленные Discord.py-расширения."""
        extensions = tuple(
            item.strip()
            for item in os.getenv("FLUFFY_DISCORD_PY_EXTENSIONS", "").split(",")
            if item.strip()
        )
        for extension in extensions:
            try:
                await self.load_extension(extension)
            except Exception:
                logger.exception("Не удалось загрузить Discord.py-расширение %s", extension)
                raise

        if os.getenv("FLUFFY_SKIP_COMMAND_SYNC") == "1":
            logger.info("Синхронизация application-команд пропущена настройкой тестового окружения")
            return

        guild = discord.Object(id=GUILD_ID)
        self.tree.copy_global_to(guild=guild)
        synced = await self.tree.sync(guild=guild)
        logger.info("Синхронизировано application-команд для Fluffy Town: %d", len(synced))

    async def on_ready(self) -> None:
        logger.info("Fluffy Discord.py готов: %s (%s)", self.user, self.user.id if self.user else "?")
        await self.leave_foreign_guilds()

    async def on_guild_join(self, guild: discord.Guild) -> None:
        if is_allowed_guild(guild.id, GUILD_ID):
            logger.info("Подключён разрешённый сервер Fluffy Town (%s)", guild.id)
            return
        logger.warning("Покидаю посторонний сервер %s (%s)", guild.name, guild.id)
        await guild.leave()

    async def leave_foreign_guilds(self) -> None:
        for guild in tuple(self.guilds):
            if not is_allowed_guild(guild.id, GUILD_ID):
                logger.warning("Покидаю посторонний сервер %s (%s)", guild.name, guild.id)
                try:
                    await guild.leave()
                except discord.HTTPException:
                    logger.exception("Не удалось покинуть сервер %s", guild.id)
