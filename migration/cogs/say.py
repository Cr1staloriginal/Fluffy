"""Административные команды публикации сообщений."""
from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.colors import main_color, accent_color


class Say(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="скажи", description="Отправить текст от имени Fluffy")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(сообщение="Текст для публикации", канал="Канал назначения")
    async def say(
        self,
        interaction: discord.Interaction,
        сообщение: str,
        канал: Optional[discord.TextChannel] = None,
    ) -> None:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("⛔ Команда доступна администраторам.", ephemeral=True)
            return
        target = канал or interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message("❌ Не удалось определить текстовый канал.", ephemeral=True)
            return
        if not interaction.guild or not interaction.guild.me:
            await interaction.response.send_message("❌ Команда доступна только на сервере.", ephemeral=True)
            return
        if not target.permissions_for(interaction.guild.me).send_messages:
            await interaction.response.send_message("❌ У бота нет прав на отправку в этот канал.", ephemeral=True)
            return
        await interaction.response.send_message(f"✅ Сообщение отправлено в {target.mention}.", ephemeral=True)
        await target.send(сообщение, allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="скажи_embed", description="Опубликовать оформленную карточку")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        заголовок="Заголовок карточки",
        описание="Текст карточки",
        цвет="Основной или акцентный цвет",
        канал="Канал назначения",
        картинка="Ссылка на изображение",
    )
    @app_commands.choices(цвет=[
        app_commands.Choice(name="Основной", value="основной"),
        app_commands.Choice(name="Акцентный", value="акцентный"),
    ])
    async def say_embed(
        self,
        interaction: discord.Interaction,
        заголовок: str,
        описание: str,
        цвет: app_commands.Choice[str],
        канал: Optional[discord.TextChannel] = None,
        картинка: Optional[str] = None,
    ) -> None:
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("⛔ Команда доступна администраторам.", ephemeral=True)
            return
        target = канал or interaction.channel
        if not isinstance(target, discord.TextChannel):
            await interaction.response.send_message("❌ Не удалось определить текстовый канал.", ephemeral=True)
            return
        if not interaction.guild or not interaction.guild.me:
            await interaction.response.send_message("❌ Команда доступна только на сервере.", ephemeral=True)
            return
        if not target.permissions_for(interaction.guild.me).send_messages:
            await interaction.response.send_message("❌ У бота нет прав на отправку в этот канал.", ephemeral=True)
            return

        raw_colour = accent_color() if цвет.value == "акцентный" else main_color()
        panel = discord.ui.LayoutView()
        container = discord.ui.Container(accent_colour=discord.Colour(int(raw_colour)))
        container.add_item(discord.ui.TextDisplay(f"# {заголовок}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(описание))
        if картинка and картинка.startswith(("https://", "http://")):
            container.add_item(
                discord.ui.MediaGallery(
                    discord.MediaGalleryItem(media=картинка)
                )
            )
        panel.add_item(container)
        await interaction.response.send_message(f"✅ Карточка отправлена в {target.mention}.", ephemeral=True)
        await target.send(view=panel, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Say(bot))
