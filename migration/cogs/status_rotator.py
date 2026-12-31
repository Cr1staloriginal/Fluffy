"""Сезонная ротация статуса Fluffy."""
from __future__ import annotations

import logging
import os
import random

import discord
from discord.ext import commands, tasks

from database import get_random_phrase_by_season
from utils.seasons import get_current_season, get_season_name

logger = logging.getLogger(__name__)


class StatusRotator(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.guild_id = int(os.getenv("GUILD_ID", "0") or 0)
        self.current_season = None

    async def cog_load(self) -> None:
        if not self.status_loop.is_running():
            self.status_loop.start()

    async def cog_unload(self) -> None:
        self.status_loop.cancel()

    async def update_status(self) -> None:
        guild = self.bot.get_guild(self.guild_id) if self.guild_id else (
            self.bot.guilds[0] if self.bot.guilds else None
        )
        if guild is None:
            return
        members = [member for member in guild.members if not member.bot]
        if not members:
            return
        season = get_current_season()
        if season != self.current_season:
            self.current_season = season
            logger.info("Сезон статуса изменён: %s", get_season_name(season))
        phrase = await get_random_phrase_by_season(season)
        nickname = random.choice(members).display_name
        text = phrase.format(nick=nickname) if "{nick}" in phrase else f"{phrase} {nickname}"
        await self.bot.change_presence(activity=discord.Game(name=text[:128]))

    @tasks.loop(minutes=30)
    async def status_loop(self) -> None:
        try:
            await self.update_status()
        except Exception:
            logger.exception("Ошибка обновления сезонного статуса")

    @status_loop.before_loop
    async def before_status_loop(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(StatusRotator(bot))
