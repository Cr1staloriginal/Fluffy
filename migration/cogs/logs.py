"""Member and message audit events for Fluffy Town."""
from __future__ import annotations

import logging
from typing import Any

import discord
from discord.ext import commands

from database import log_event
from utils.colors import main_color, accent_color

logger = logging.getLogger(__name__)


def _value(value, limit=1000):
    """Return a non-empty Embed field value within Discord's 1024-char limit."""
    text = str(value or "").strip()
    if not text:
        return "*пусто*"

    # Discord не принимает поля Embed длиннее 1024 символов. Оставляем запас
    # для пометки об обрезке и дополнительно ограничиваем слишком большие значения.
    safe_limit = max(1, min(int(limit), 1000))
    if len(text) <= safe_limit:
        return text
    return text[: safe_limit - 1].rstrip() + "…"


class Logs(commands.Cog):
    def __init__(self, bot: commands.Bot):
        # log_dispatcher добавляется в объект бота во время запуска приложения.
        self.bot: Any = bot

    async def _actor(self, guild, action, target_id):
        try:
            async for entry in guild.audit_logs(limit=8, action=action):
                if getattr(entry.target, "id", None) == target_id:
                    age = (discord.utils.utcnow() - entry.created_at).total_seconds()
                    if 0 <= age <= 12:
                        return entry.user
        except (discord.Forbidden, discord.HTTPException):
            logger.debug("Audit log unavailable for guild %s", guild.id, exc_info=True)
        return None

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        embed = discord.Embed(
            title="📥 Новый участник",
            description=f"{member.mention}\n**Аккаунт:** {member}\n**ID:** {member.id}",
            color=main_color(),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="Создан аккаунт", value=discord.utils.format_dt(member.created_at, "F"), inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"Участников на сервере: {member.guild.member_count or '—'}")
        await self.bot.log_dispatcher.send("members", embed, event="member_join")
        await log_event("member_join", str(member.id))

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        actor = await self._actor(member.guild, discord.AuditLogAction.kick, member.id)
        embed = discord.Embed(
            title="📤 Участник покинул сервер",
            description=f"**Участник:** {member} (<@{member.id}>)\n**ID:** {member.id}",
            color=discord.Color.orange(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        if actor:
            embed.add_field(name="Возможный инициатор", value=f"{actor.mention} ({actor.id})", inline=False)
            embed.set_footer(text="Событие сопоставлено с Audit Log: вероятно, Kick")
        else:
            embed.set_footer(text="Выход или Kick — инициатор не подтверждён")
        await self.bot.log_dispatcher.send("members", embed, event="member_remove")
        await log_event("member_remove", str(member.id))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.display_name != after.display_name:
            embed = discord.Embed(title="✏️ Изменён ник", color=main_color(), timestamp=discord.utils.utcnow())
            embed.add_field(name="Участник", value=f"{after.mention} ({after.id})", inline=False)
            embed.add_field(name="Было", value=_value(before.display_name), inline=False)
            embed.add_field(name="Стало", value=_value(after.display_name), inline=False)
            await self.bot.log_dispatcher.send("members", embed, event="member_nickname")
            await log_event("member_nickname", f"{after.id}|{before.display_name}->{after.display_name}")

        if before.roles != after.roles:
            added = [r for r in after.roles if r not in before.roles and r.name != "@everyone"]
            removed = [r for r in before.roles if r not in after.roles and r.name != "@everyone"]
            actor = await self._actor(after.guild, discord.AuditLogAction.member_role_update, after.id)
            embed = discord.Embed(title="🎭 Изменены роли участника", color=accent_color(), timestamp=discord.utils.utcnow())
            embed.add_field(name="Участник", value=f"{after.mention} ({after.id})", inline=False)
            if added:
                embed.add_field(name="➕ Добавлены", value=_value(", ".join(r.mention for r in added)), inline=False)
            if removed:
                embed.add_field(name="➖ Сняты", value=_value(", ".join(r.mention for r in removed)), inline=False)
            embed.add_field(
                name="Кто изменил",
                value=f"{actor.mention} ({actor.id})" if actor else "Не удалось достоверно определить",
                inline=False,
            )
            await self.bot.log_dispatcher.send("members", embed, event="member_roles")
            await log_event("member_roles", f"{after.id}|+{','.join(str(r.id) for r in added)}|-{','.join(str(r.id) for r in removed)}")

        if before.avatar != after.avatar:
            embed = discord.Embed(title="🖼️ Изменён аватар участника", color=main_color(), timestamp=discord.utils.utcnow())
            embed.add_field(name="Участник", value=f"{after.mention} ({after.id})", inline=False)
            embed.set_thumbnail(url=after.display_avatar.url)
            await self.bot.log_dispatcher.send("members", embed, event="member_avatar")
            await log_event("member_avatar", str(after.id))

        before_timeout = getattr(before, "communication_disabled_until", None)
        after_timeout = getattr(after, "communication_disabled_until", None)
        if before_timeout != after_timeout:
            embed = discord.Embed(title="⏱️ Изменён Timeout", color=discord.Color.orange(), timestamp=discord.utils.utcnow())
            embed.add_field(name="Участник", value=f"{after.mention} ({after.id})", inline=False)
            until = discord.utils.format_dt(after_timeout, "F") if after_timeout else "Timeout отсутствует"
            embed.add_field(name="Состояние", value=until, inline=False)
            await self.bot.log_dispatcher.send("mod", embed, event="member_timeout_state")
            await log_event("member_timeout_state", f"{after.id}|{after_timeout}")

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.guild is None or message.author is None or message.author.bot:
            return
        embed = discord.Embed(title="🗑️ Сообщение удалено", color=discord.Color.orange(), timestamp=discord.utils.utcnow())
        embed.add_field(name="Автор", value=f"{message.author.mention} ({message.author.id})", inline=False)
        embed.add_field(name="Канал", value=getattr(message.channel, "mention", str(message.channel.id)), inline=False)
        embed.add_field(name="Содержимое", value=_value(message.content, 1500), inline=False)
        if message.attachments:
            embed.add_field(name="Вложения", value=_value("\n".join(a.url for a in message.attachments)), inline=False)
        if message.embeds:
            embed.add_field(name="Встроенные объекты", value=f"Количество: {len(message.embeds)}", inline=False)
        embed.set_footer(text=f"Сообщение ID: {message.id}")
        await self.bot.log_dispatcher.send("messages", embed, event="message_delete")
        await log_event("message_delete", f"{message.author.id}|{message.id}|{message.content or ''}")

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        # Удаления из кэша уже обрабатываются через on_message_delete с полным содержимым.
        if payload.guild_id is None or payload.cached_message is not None:
            return
        channel = self.bot.get_channel(payload.channel_id)
        channel_label = getattr(channel, "mention", f"канал {payload.channel_id}")
        embed = discord.Embed(
            title="🗑️ Сообщение удалено (не было в кеше)",
            description="Discord сообщил об удалении, но содержимое сообщения недоступно в кеше бота.",
            color=discord.Color.orange(),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="Канал", value=channel_label, inline=False)
        embed.set_footer(text=f"Сообщение ID: {payload.message_id}")
        await self.bot.log_dispatcher.send("messages", embed, event="message_delete_uncached")
        await log_event("message_delete_uncached", f"{payload.guild_id}|{payload.channel_id}|{payload.message_id}")

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload):
        if payload.guild_id is None:
            return
        cached_count = len(getattr(payload, "cached_messages", ()) or ())
        missing_count = len(payload.message_ids) - cached_count
        if missing_count <= 0:
            return
        channel = self.bot.get_channel(payload.channel_id)
        channel_label = getattr(channel, "mention", f"канал {payload.channel_id}")
        embed = discord.Embed(
            title="🧹 Массовое удаление (часть сообщений не в кеше)",
            description="Для части удалённых сообщений содержимое недоступно.",
            color=discord.Color.dark_orange(),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="Всего удалено", value=str(len(payload.message_ids)), inline=True)
        embed.add_field(name="Не было в кеше", value=str(missing_count), inline=True)
        embed.add_field(name="Канал", value=channel_label, inline=False)
        await self.bot.log_dispatcher.send("messages", embed, event="message_bulk_delete_uncached")
        await log_event(
            "message_bulk_delete_uncached",
            f"{payload.guild_id}|{payload.channel_id}|{len(payload.message_ids)}|{missing_count}",
        )

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if before.guild is None or before.author is None or before.author.bot:
            return
        if before.content == after.content and before.attachments == after.attachments:
            return
        embed = discord.Embed(title="✏️ Сообщение изменено", color=discord.Color.blue(), timestamp=discord.utils.utcnow())
        embed.add_field(name="Автор", value=f"{before.author.mention} ({before.author.id})", inline=False)
        embed.add_field(name="Канал", value=getattr(before.channel, "mention", str(before.channel.id)), inline=False)
        embed.add_field(name="До изменения", value=_value(before.content, 1400), inline=False)
        embed.add_field(name="После изменения", value=_value(after.content, 1400), inline=False)
        if before.attachments != after.attachments:
            embed.add_field(name="Вложения после изменения", value=_value("\n".join(a.url for a in after.attachments)), inline=False)
        embed.add_field(name="Ссылка", value=f"[Открыть сообщение]({after.jump_url})", inline=False)
        embed.set_footer(text=f"Сообщение ID: {after.id}")
        await self.bot.log_dispatcher.send("messages", embed, event="message_edit")
        await log_event("message_edit", f"{before.author.id}|{after.id}|{before.content or ''}->{after.content or ''}")

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]):
        messages = [m for m in messages if m.guild is not None and m.author is not None and not m.author.bot]
        if not messages:
            return
        embed = discord.Embed(title="🧹 Массовое удаление сообщений", color=discord.Color.dark_orange(), timestamp=discord.utils.utcnow())
        embed.add_field(name="Количество", value=str(len(messages)), inline=True)
        embed.add_field(name="Канал", value=getattr(messages[0].channel, "mention", str(messages[0].channel.id)), inline=True)
        embed.add_field(name="Уникальных авторов", value=str(len({m.author.id for m in messages})), inline=True)
        sample = "\n".join(f"• {m.author} ({m.author.id}): {(m.content or '[без текста]')[:120]}" for m in messages[:8])
        embed.add_field(name="Примеры", value=_value(sample), inline=False)
        await self.bot.log_dispatcher.send("messages", embed, event="message_bulk_delete")
        await log_event("message_bulk_delete", f"{len(messages)}|{messages[0].channel.id}")


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Logs(bot))
