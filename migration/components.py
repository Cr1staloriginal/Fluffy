"""Переиспользуемые панели Discord Components V2."""
from __future__ import annotations

import discord


class FluffyPanel(discord.ui.LayoutView):
    """Базовая панель с контейнером и текстовым содержимым."""

    def __init__(
        self,
        title: str,
        description: str,
        *,
        accent_colour: discord.Colour | None = None,
        timeout: float | None = 180,
    ) -> None:
        super().__init__(timeout=timeout)
        container = discord.ui.Container(accent_colour=accent_colour)
        container.add_item(discord.ui.TextDisplay(f"# {title}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(description))
        self.add_item(container)


class ConfirmButton(discord.ui.Button):
    """Кнопка подтверждения для панели Components V2."""

    def __init__(self, *, custom_id: str = "fluffy:confirm") -> None:
        super().__init__(
            label="Подтвердить",
            style=discord.ButtonStyle.success,
            custom_id=custom_id,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message("Действие подтверждено.", ephemeral=True)


class CancelButton(discord.ui.Button):
    """Кнопка отмены для панели Components V2."""

    def __init__(self, *, custom_id: str = "fluffy:cancel") -> None:
        super().__init__(
            label="Отмена",
            style=discord.ButtonStyle.secondary,
            custom_id=custom_id,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message("Действие отменено.", ephemeral=True)


class ConfirmPanel(discord.ui.LayoutView):
    """Панель подтверждения с кнопками в отдельном ActionRow."""

    def __init__(self, prompt: str, *, timeout: float | None = 120) -> None:
        super().__init__(timeout=timeout)
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay(f"## Подтверждение\n{prompt}"))
        container.add_item(discord.ui.Separator())
        row = discord.ui.ActionRow()
        row.add_item(ConfirmButton())
        row.add_item(CancelButton())
        container.add_item(row)
        self.add_item(container)
