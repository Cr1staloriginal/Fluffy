"""Предупреждения, история варнов и интерактивные действия модераторов."""
from __future__ import annotations

import os
import discord
from discord import app_commands
from discord.ext import commands

from database import add_moderation_case, add_warn, get_user_warns, remove_warn

MOD_LOG_CHANNEL_ID = int(os.getenv("LOG_CH_MOD", "0") or 0)
GUILD_ID = int(os.getenv("GUILD_ID", "0") or 0)


class WarnActionButton(discord.ui.Button):
    def __init__(self, action: str, label: str, style: discord.ButtonStyle, view: "WarnActionView"):
        super().__init__(label=label, style=style)
        self.action = action
        self.parent_view = view

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.parent_view.perform(interaction, self.action)


class WarnActionView(discord.ui.LayoutView):
    def __init__(self, warn_id: int, user_id: int, reason: str, warn_count: int):
        super().__init__(timeout=86400)
        self.warn_id = warn_id
        self.user_id = user_id
        self.reason = reason
        self.warn_count = warn_count
        container = discord.ui.Container(accent_colour=discord.Colour.red())
        container.add_item(discord.ui.TextDisplay(f"# ⚠️ Предупреждение #{warn_count}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(
            f"**Участник:** <@{user_id}>\n**Причина:** {reason[:1500]}\n"
            "Модератор может выбрать дальнейшее действие."
        ))
        row = discord.ui.ActionRow()
        row.add_item(WarnActionButton("ban", "🔨 Забанить", discord.ButtonStyle.danger, self))
        row.add_item(WarnActionButton("kick", "👢 Кикнуть", discord.ButtonStyle.danger, self))
        row.add_item(WarnActionButton("mute", "🔇 Замутить", discord.ButtonStyle.secondary, self))
        row.add_item(WarnActionButton("dismiss", "✅ Снять варн", discord.ButtonStyle.success, self))
        container.add_item(row)
        self.add_item(container)

    async def perform(self, interaction: discord.Interaction, action: str) -> None:
        member = interaction.guild.get_member(self.user_id) if interaction.guild else None
        permissions = interaction.user.guild_permissions
        if action == "ban" and not permissions.ban_members:
            await interaction.response.send_message("❌ Нет права ban_members.", ephemeral=True)
            return
        if action == "kick" and not permissions.kick_members:
            await interaction.response.send_message("❌ Нет права kick_members.", ephemeral=True)
            return
        if action == "mute" and not permissions.manage_roles:
            await interaction.response.send_message("❌ Нет права manage_roles.", ephemeral=True)
            return
        if action == "dismiss" and not (permissions.moderate_members or permissions.manage_messages):
            await interaction.response.send_message("❌ Нужно право moderate_members или manage_messages.", ephemeral=True)
            return
        if interaction.guild is None:
            await interaction.response.send_message("Действие доступно только на сервере.", ephemeral=True)
            return

        await interaction.response.defer()
        guild = interaction.guild
        if action == "dismiss":
            success = await remove_warn(self.warn_id)
            if success:
                await add_moderation_case(guild.id, self.user_id, interaction.user.id,
                                          "warn_dismissed", self.reason, "warn_action")
                result = f"✅ Предупреждение #{self.warn_id} снято."
            else:
                result = f"⚠️ Предупреждение #{self.warn_id} уже отсутствует."
        elif member is None:
            result = "❌ Участник не найден на сервере."
        elif action == "ban":
            await member.ban(reason=f"Решение модератора {interaction.user} ({interaction.user.id}): {self.reason}")
            await add_moderation_case(guild.id, member.id, interaction.user.id, "ban", self.reason, "warn_action")
            result = f"🔨 {member.mention} забанен."
        elif action == "kick":
            await member.kick(reason=f"Решение модератора {interaction.user} ({interaction.user.id}): {self.reason}")
            await add_moderation_case(guild.id, member.id, interaction.user.id, "kick", self.reason, "warn_action")
            result = f"👢 {member.mention} исключён."
        else:
            mute_role = discord.utils.get(guild.roles, name="🔇 Замьючен")
            if mute_role is None:
                mute_role = await guild.create_role(name="🔇 Замьючен")
                for channel in guild.channels:
                    try:
                        await channel.set_permissions(mute_role, send_messages=False, speak=False)
                    except (discord.Forbidden, discord.HTTPException):
                        continue
            await member.add_roles(mute_role, reason=f"Решение модератора {interaction.user}: {self.reason}")
            await add_moderation_case(guild.id, member.id, interaction.user.id, "mute", self.reason, "warn_action")
            result = f"🔇 {member.mention} получил роль мута."
        await interaction.followup.send(result)
        self.disable_all_items()
        if interaction.message:
            await interaction.message.edit(view=self)


class Warns(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def send_warn_to_mod_channel(
        self, user_id: int, reason: str, rule_name: str, message_link: str | None = None
    ) -> None:
        """Создаёт предупреждение автомодерации и отправляет карточку в канал модерации."""
        user_warns = await get_user_warns(user_id)
        warn_count = len(user_warns) + 1
        warn_id = await add_warn(user_id, 0, reason, rule_name, message_link)
        guild = self.bot.get_guild(GUILD_ID)
        if guild is None:
            return
        await add_moderation_case(guild.id, user_id, 0, "warn", reason, rule_name or "automod", message_link or "")
        member = guild.get_member(user_id)
        member_name = member.display_name if member else f"User {user_id}"
        view = WarnActionView(warn_id, user_id, reason, warn_count)
        channel_id = MOD_LOG_CHANNEL_ID
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if channel is None and channel_id:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return
        if channel is None:
            return
        description = f"**Участник:** {member_name} (<@{user_id}>)\n**Правило:** {rule_name}\n**Нарушение:** {reason}"
        container = discord.ui.Container(accent_colour=discord.Colour.red())
        container.add_item(discord.ui.TextDisplay(f"# ⚠️ Предупреждение #{warn_count}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(description[:3500]))
        if message_link:
            container.add_item(discord.ui.TextDisplay(f"[Перейти к сообщению]({message_link})"))
        view.clear_items()
        view.add_item(container)
        row = discord.ui.ActionRow()
        row.add_item(WarnActionButton("ban", "🔨 Забанить", discord.ButtonStyle.danger, view))
        row.add_item(WarnActionButton("kick", "👢 Кикнуть", discord.ButtonStyle.danger, view))
        row.add_item(WarnActionButton("mute", "🔇 Замутить", discord.ButtonStyle.secondary, view))
        row.add_item(WarnActionButton("dismiss", "✅ Снять варн", discord.ButtonStyle.success, view))
        container.add_item(row)
        await channel.send(view=view, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="варны", description="Показать предупреждения участника")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warns(self, interaction: discord.Interaction, member: discord.Member) -> None:
        rows = await get_user_warns(member.id)
        if not rows:
            await interaction.response.send_message(f"✅ У {member.mention} нет предупреждений.", ephemeral=True)
            return
        lines = []
        for index, row in enumerate(rows[:10], 1):
            lines.append(f"**#{row[0]}** · {str(row[6] or 'неизвестно')[:16]} — {(row[3] or 'Без причины')[:180]}")
        view = discord.ui.LayoutView()
        container = discord.ui.Container(accent_colour=discord.Colour.from_rgb(179, 209, 243))
        container.add_item(discord.ui.TextDisplay(f"# 📋 Предупреждения: {member.display_name}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay("\n".join(lines)))
        view.add_item(container)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="снять_варн", description="Снять предупреждение по ID")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def remove_warn_cmd(self, interaction: discord.Interaction, warn_id: int) -> None:
        if await remove_warn(warn_id):
            await interaction.response.send_message(f"✅ Предупреждение #{warn_id} снято.", ephemeral=True)
        else:
            await interaction.response.send_message(f"❌ Предупреждение #{warn_id} не найдено.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Warns(bot))
