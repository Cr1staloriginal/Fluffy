"""Создание объявлений через модальное окно и Components V2."""
from __future__ import annotations
import discord
from discord import app_commands
from discord.ext import commands

COLOURS = {
    "голубой": discord.Colour.from_rgb(179, 209, 243),
    "синий": discord.Colour.blue(), "зелёный": discord.Colour.green(),
    "красный": discord.Colour.red(), "жёлтый": discord.Colour.gold(),
    "фиолетовый": discord.Colour.purple(), "оранжевый": discord.Colour.orange(),
}

class AnnouncementModal(discord.ui.Modal, title="📢 Создание объявления"):
    title_input = discord.ui.TextInput(label="Заголовок", max_length=256)
    body_input = discord.ui.TextInput(label="Текст объявления", style=discord.TextStyle.paragraph, max_length=2000)
    colour_input = discord.ui.TextInput(label="Цвет (необязательно)", required=False, max_length=20)
    image_input = discord.ui.TextInput(label="Ссылка на изображение (необязательно)", required=False, max_length=500)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        colour = COLOURS.get(str(self.colour_input).strip().lower(), COLOURS["голубой"])
        container = discord.ui.Container(accent_colour=colour)
        container.add_item(discord.ui.TextDisplay(f"# {self.title_input.value}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(self.body_input.value))
        image_url = str(self.image_input).strip()
        if image_url.startswith(("https://", "http://")):
            container.add_item(discord.ui.MediaGallery(discord.MediaGalleryItem(media=image_url)))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(f"-# Объявление · {interaction.user.display_name}"))
        view = discord.ui.LayoutView()
        view.add_item(container)
        await interaction.response.send_message(view=view)

class Announce(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="объявление", description="Создать объявление")
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def announce(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(AnnouncementModal())

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Announce(bot))
