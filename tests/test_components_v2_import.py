"""Проверка доступности базовых Components V2 в установленном discord.py."""

import discord


def test_components_v2_primitives_are_available():
    assert hasattr(discord.ui, "LayoutView")
    assert hasattr(discord.ui, "Container")
    assert hasattr(discord.ui, "TextDisplay")
    assert hasattr(discord.ui, "Separator")
    assert hasattr(discord.ui, "ActionRow")
