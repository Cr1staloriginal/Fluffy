"""Приветствия, прощания и сообщения после верификации."""
from __future__ import annotations

import os
import random

import discord
from discord.ext import commands


class WelcomePanel(discord.ui.LayoutView):
    """Components V2 панель приветствия с навигацией по серверу."""

    def __init__(self, member: discord.Member, rules_id: int, verify_id: int, guild_id: int):
        super().__init__(timeout=None)
        container = discord.ui.Container(accent_colour=discord.Colour.gold())
        container.add_item(discord.ui.TextDisplay(f"# 👋 Добро пожаловать в {member.guild.name}!"))
        container.add_item(discord.ui.TextDisplay(
            f"{member.mention}, мы всегда рады новым пушистикам! 🐾\n\n"
            "Ознакомься с правилами и пройди верификацию, чтобы получить доступ к серверу."
        ))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(
            f"Участников на сервере: **{member.guild.member_count or '—'}**"
        ))
        links = discord.ui.ActionRow()
        if rules_id:
            links.add_item(discord.ui.Button(
                label="📜 Правила",
                style=discord.ButtonStyle.link,
                url=f"https://discord.com/channels/{guild_id}/{rules_id}",
            ))
        if verify_id:
            links.add_item(discord.ui.Button(
                label="✅ Верификация",
                style=discord.ButtonStyle.link,
                url=f"https://discord.com/channels/{guild_id}/{verify_id}",
            ))
        if links.children:
            container.add_item(links)
        self.add_item(container)


class Welcome(commands.Cog):
    """События входа, выхода и получения роли верификации."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.welcome_channel_id = int(os.getenv("WELCOME_CHANNEL_ID", "0") or 0)
        self.general_channel_id = int(os.getenv("GENERAL_CHANNEL_ID", "0") or 0)
        self.verified_role_id = int(os.getenv("VERIFIED_ROLE_ID", "0") or 0)
        self.rules_channel_id = int(os.getenv("RULES_CHANNEL_ID", "0") or 0)
        self.verify_channel_id = int(os.getenv("VERIFY_CHANNEL_ID", "0") or 0)
        self.default_roles = [
            int(value.strip())
            for value in os.getenv("DEFAULT_ROLES", "").split(",")
            if value.strip().isdigit()
        ]

    async def _get_text_channel(self, channel_id: int) -> discord.TextChannel | None:
        if not channel_id:
            return None
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return None
        return channel if isinstance(channel, discord.TextChannel) else None

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if self.default_roles:
            roles = [
                role for role_id in self.default_roles
                if (role := member.guild.get_role(role_id)) is not None
            ]
            if roles:
                try:
                    await member.add_roles(*roles, reason="Начальные роли при заходе")
                except (discord.Forbidden, discord.HTTPException):
                    pass

        channel = await self._get_text_channel(self.welcome_channel_id)
        if channel is None:
            return
        view = WelcomePanel(
            member,
            self.rules_channel_id,
            self.verify_channel_id,
            member.guild.id,
        )
        await channel.send(view=view, allowed_mentions=discord.AllowedMentions(users=True))

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        channel = await self._get_text_channel(self.welcome_channel_id)
        if channel is None:
            return
        messages = [
            f"😢 {member.mention} покинул наш городок. Будем надеяться, что он вернётся.",
            f"👋 {member.mention} ушёл. Мы будем скучать! Возвращайся скорее!",
            f"🌙 {member.mention} отправился в новое приключение. Удачи тебе!",
            f"🍃 {member.mention} решил покинуть наш уютный уголок. Всего хорошего!",
            f"🕊️ {member.mention} улетел в свободный полёт. Мы будем помнить тебя!",
        ]
        container = discord.ui.Container(accent_colour=discord.Colour.red())
        container.add_item(discord.ui.TextDisplay("# 👋 Участник покинул сервер"))
        container.add_item(discord.ui.TextDisplay(random.choice(messages)))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(
            f"Участников на сервере: **{member.guild.member_count or '—'}**"
        ))
        view = discord.ui.LayoutView()
        view.add_item(container)
        await channel.send(view=view, allowed_mentions=discord.AllowedMentions(users=True))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if not self.verified_role_id or not self.general_channel_id:
            return
        old_roles = {role.id for role in before.roles}
        new_roles = {role.id for role in after.roles}
        if self.verified_role_id not in new_roles - old_roles:
            return
        channel = await self._get_text_channel(self.general_channel_id)
        if channel is None:
            return
        messages = [
            f"🎉 {after.mention} успешно прошёл верификацию! Добро пожаловать! 🐾",
            f"✨ {after.mention} теперь с нами! Устраивайся поудобнее!",
            f"🥳 {after.mention} подтвердил свою личность! Давайте поприветствуем нового пушистика!",
            f"🎊 {after.mention} теперь полноправный участник сервера! Ура!",
            f"🐾 {after.mention} прошёл проверку и теперь с нами!",
        ]
        await channel.send(
            random.choice(messages),
            allowed_mentions=discord.AllowedMentions(users=True),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Welcome(bot))
