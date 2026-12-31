"""Базовые компоненты интерфейса Discord Components V2 для Fluffy.

Модуль добавляется до переноса команд, чтобы новые интерфейсы можно было
разрабатывать и проверять отдельно от действующего ядра на disnake.
"""

from __future__ import annotations

import discord


class FluffyLayoutView(discord.ui.LayoutView):
    """Базовое представление Fluffy на основе Discord Components V2."""

    def __init__(self, *, timeout: float | None = 180):
        super().__init__(timeout=timeout)

    def add_text_container(
        self,
        text: str,
        *,
        accent_colour: discord.Colour | None = None,
    ) -> discord.ui.Container:
        """Добавляет контейнер с текстовым блоком и возвращает его."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Текст контейнера не должен быть пустым.")

        container = discord.ui.Container(
            discord.ui.TextDisplay(text.strip()),
            accent_colour=accent_colour,
        )
        self.add_item(container)
        return container
