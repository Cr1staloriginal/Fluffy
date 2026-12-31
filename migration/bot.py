"""Базовый Discord.py-клиент для поэтапной миграции Fluffy.

Этот модуль пока не заменяет production main.py: старые cogs используют disnake.
Подключать их к этому клиенту можно только после отдельной миграции каждого cog.
"""
from __future__ import annotations

import logging
import os

import discord
from discord.ext import commands

from config import GUILD_ID
from utils.guild_guard import is_allowed_guild

logger = logging.getLogger(__name__)


class FluffyBot(commands.Bot):
    """Клиент Fluffy с ограничением на единственный разрешённый сервер."""

    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.voice_states = True
        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            allowed_mentions=discord.AllowedMentions(
                everyone=False, roles=True, users=True, replied_user=False
            ),
        )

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
