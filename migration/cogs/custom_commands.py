"""Пользовательские текстовые команды сервера."""
from __future__ import annotations
import re
import discord
from discord import app_commands
from discord.ext import commands
from database import create_custom_command, delete_custom_command, get_custom_command, list_custom_commands

NAME_PATTERN = re.compile(r"^[a-z0-9_-]{1,32}$")

class CustomCommands(commands.GroupCog, group_name="команда", group_description="Управление пользовательскими командами"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="создать", description="Создать пользовательскую команду")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def create(self, interaction: discord.Interaction, имя: str, ответ: str) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Команды можно создавать только на сервере.", ephemeral=True)
            return
        name = имя.strip().lower()
        if not NAME_PATTERN.fullmatch(name):
            await interaction.response.send_message("Имя: латинские буквы, цифры, дефис или подчёркивание (1–32 символа).", ephemeral=True)
            return
        if not ответ.strip():
            await interaction.response.send_message("Ответ не может быть пустым.", ephemeral=True)
            return
        created = await create_custom_command(interaction.guild.id, name, ответ.strip()[:2000], interaction.user.id)
        message = f"✅ Команда {name} создана." if created else f"❌ Команда {name} уже существует."
        await interaction.response.send_message(message, ephemeral=True)

    @app_commands.command(name="вызвать", description="Выполнить пользовательскую команду")
    async def invoke(self, interaction: discord.Interaction, имя: str) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Эта команда доступна только на сервере.", ephemeral=True)
            return
        response = await get_custom_command(interaction.guild.id, имя.strip().lower())
        if response is None:
            await interaction.response.send_message("Такая пользовательская команда не найдена.", ephemeral=True)
            return
        await interaction.response.send_message(response[:2000], allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="список", description="Показать пользовательские команды")
    async def list_commands(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Эта команда доступна только на сервере.", ephemeral=True)
            return
        rows = await list_custom_commands(interaction.guild.id)
        description = "\n".join(f"• {name} — {response[:90]}" for name, response in rows[:25])
        if not rows:
            description = "Пока нет команд. Администратор может создать их через /команда создать."
        view = discord.ui.LayoutView()
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay("# 🧩 Пользовательские команды"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(description))
        if len(rows) > 25:
            container.add_item(discord.ui.TextDisplay(f"-# Показаны первые 25 из {len(rows)} команд"))
        view.add_item(container)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="удалить", description="Удалить пользовательскую команду")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def delete(self, interaction: discord.Interaction, имя: str) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Команды можно удалять только на сервере.", ephemeral=True)
            return
        deleted = await delete_custom_command(interaction.guild.id, имя.strip().lower())
        await interaction.response.send_message(
            f"✅ Команда {имя} удалена." if deleted else f"❌ Команда {имя} не найдена.", ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(CustomCommands(bot))
