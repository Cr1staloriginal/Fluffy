"""Просмотр истории модерации через Components V2."""
from __future__ import annotations
import discord
from discord import app_commands
from discord.ext import commands
from database import get_moderation_case, get_user_moderation_cases

ACTION_LABELS = {"warn":"Предупреждение","ban":"Блокировка","kick":"Исключение",
                 "mute":"Выдача мута","warn_dismissed":"Снятие предупреждения"}

def case_text(case: tuple) -> str:
    case_id, _guild_id, _target_id, moderator_id, action, reason, _source, _link, created_at = case
    moderator = f"<@{moderator_id}>" if moderator_id else "Автомод / система"
    return (f"**#{case_id} · {ACTION_LABELS.get(action, action)}** — {str(created_at or 'неизвестно')[:16]}\n"
            f"Модератор: {moderator}\nПричина: {(reason or 'Причина не указана').replace(chr(10), ' ')[:180]}")

class ModerationCases(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="cases", description="История модерации участника")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def cases(self, interaction: discord.Interaction, member: discord.Member,
                    limit: app_commands.Range[int, 1, 25] = 10) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return
        rows = list(await get_user_moderation_cases(interaction.guild.id, member.id, int(limit)))
        if not rows:
            await interaction.response.send_message(f"У {member.mention} пока нет записей в истории модерации.", ephemeral=True)
            return
        view = discord.ui.LayoutView()
        container = discord.ui.Container(accent_colour=discord.Colour.from_rgb(179, 209, 243))
        container.add_item(discord.ui.TextDisplay(f"# 📚 История модерации: {member.display_name}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay("\n\n".join(case_text(row) for row in rows)[:3900]))
        container.add_item(discord.ui.TextDisplay(f"-# Показано записей: {len(rows)} · Новые сверху"))
        view.add_item(container)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="case", description="Посмотреть отдельную запись модерации")
    @app_commands.default_permissions(moderate_members=True)
    @app_commands.checks.has_permissions(moderate_members=True)
    async def case(self, interaction: discord.Interaction, case_id: int) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return
        row = await get_moderation_case(interaction.guild.id, case_id)
        if row is None:
            await interaction.response.send_message("Запись с таким ID не найдена.", ephemeral=True)
            return
        found_id, _guild_id, target_id, moderator_id, action, reason, source, link, created_at = row
        moderator = f"<@{moderator_id}> ({moderator_id})" if moderator_id else "Автомод / система"
        content = (f"**Участник:** <@{target_id}> ({target_id})\n**Модератор:** {moderator}\n"
                   f"**Причина:** {(reason or 'Не указана')[:900]}\n**Источник:** {(source or 'Не указан')[:150]}\n"
                   f"**Дата:** {str(created_at or 'неизвестно')[:80]}")
        if link:
            content += f"\n**Сообщение:** [Открыть]({link})"
        view = discord.ui.LayoutView()
        container = discord.ui.Container(accent_colour=discord.Colour.from_rgb(179, 209, 243))
        container.add_item(discord.ui.TextDisplay(f"# 📄 Дело #{found_id} · {ACTION_LABELS.get(action, action)}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(content))
        view.add_item(container)
        await interaction.response.send_message(view=view, ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ModerationCases(bot))
