"""Цветовая палитра Fluffy для discord.py."""

import discord

COLOR_MAIN = 0xB3D1F3
COLOR_ACCENT = 0xFFF7D5


def main_color() -> discord.Colour:
    """Возвращает основной нежно-голубой цвет Fluffy."""
    return discord.Colour(COLOR_MAIN)


def accent_color() -> discord.Colour:
    """Возвращает дополнительный кремовый цвет Fluffy."""
    return discord.Colour(COLOR_ACCENT)
