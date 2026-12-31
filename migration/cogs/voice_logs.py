"""Подробный журнал голосовых событий."""
from __future__ import annotations

import logging

import discord
from discord.ext import commands

from database import log_event

logger = logging.getLogger(__name__)


class VoiceLogs(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(
        self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState
    ) -> None:
        if self.bot.user and member.id == self.bot.user.id:
            return
        changes: list[str] = []
        title, colour = "🎙️ Изменение голосового состояния", discord.Colour.blurple()
        if before.channel != after.channel:
            if before.channel is None:
                title, colour = "📥 Вход в голосовой канал", discord.Colour.green()
                changes.append(f"Канал: {after.channel.mention}")
            elif after.channel is None:
                title, colour = "📤 Выход из голосового канала", discord.Colour.orange()
                changes.append(f"Канал: {before.channel.mention}")
            else:
                title, colour = "🔀 Переход между голосовыми каналами", discord.Colour.gold()
                changes.extend([
                    f"Откуда: {before.channel.mention}",
                    f"Куда: {after.channel.mention}",
                ])
        flags = (
            (before.mute, after.mute, "🔇 Серверный микрофон"),
            (before.deaf, after.deaf, "🔕 Серверный звук"),
            (before.self_mute, after.self_mute, "🎙️ Собственный микрофон"),
            (before.self_deaf, after.self_deaf, "🔊 Собственный звук"),
            (before.self_stream, after.self_stream, "🖥️ Демонстрация экрана"),
            (before.self_video, after.self_video, "📷 Камера"),
            (before.suppress, after.suppress, "🎤 Статус выступления"),
        )
        for old, new, label in flags:
            if old != new:
                changes.append(f"{label}: {'включено' if new else 'выключено'}")
        if not changes:
            return
        embed = discord.Embed(
            title=title,
            description="\n".join(changes),
            colour=colour,
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="Участник", value=f"{member.mention} ({member.id})", inline=False)
        embed.set_footer(text=f"Участник ID: {member.id}")
        dispatcher = getattr(self.bot, "log_dispatcher", None)
        if dispatcher is not None:
            await dispatcher.send("voice", embed)
        try:
            await log_event("voice_state", f"{member.id}|{';'.join(changes)}")
        except Exception:
            logger.exception("Не удалось сохранить голосовое событие пользователя %s", member.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VoiceLogs(bot))
