"""Учёт сообщений, голосовой активности и печенек."""
from __future__ import annotations

import logging
import time

import aiosqlite
import discord
from discord.ext import commands

from database import (
    DB_PATH,
    add_cookies,
    add_voice_minutes,
    ensure_user,
    get_voice_join_time,
    increment_messages,
    set_voice_join_time,
)

logger = logging.getLogger(__name__)


class Activity(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        # После перезапуска нельзя точно восстановить длительность голосовых сессий.
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute(
                "UPDATE users SET voice_join_time = NULL WHERE voice_join_time IS NOT NULL"
            )
            await db.commit()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        try:
            await ensure_user(
                message.author.id, str(message.author), message.author.display_name
            )
            await increment_messages(message.author.id)
        except Exception:
            logger.exception("Не удалось учесть сообщение пользователя %s", message.author.id)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if member.bot:
            return
        now = time.time()
        if before.channel is None and after.channel is not None:
            await set_voice_join_time(member.id, now)
            return
        if before.channel is not None and after.channel is None:
            await self._finish_voice_session(member.id, now)
            return
        if before.channel is not None and after.channel is not None and before.channel != after.channel:
            await self._finish_voice_session(member.id, now, restart_at=now)

    async def _finish_voice_session(
        self, user_id: int, now: float, *, restart_at: float | None = None
    ) -> None:
        joined_at = await get_voice_join_time(user_id)
        if joined_at:
            minutes = max(0, int((now - joined_at) // 60))
            if minutes:
                await add_voice_minutes(user_id, minutes)
        await set_voice_join_time(user_id, restart_at)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await set_voice_join_time(member.id, None)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent) -> None:
        if str(payload.emoji) != "🍪" or (self.bot.user and payload.user_id == self.bot.user.id):
            return
        channel = self.bot.get_channel(payload.channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(payload.channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return
        if not hasattr(channel, "fetch_message"):
            return
        try:
            message = await channel.fetch_message(payload.message_id)
            if message.author and not message.author.bot:
                await add_cookies(message.author.id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            logger.exception("Не удалось начислить печеньку за реакцию")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Activity(bot))
