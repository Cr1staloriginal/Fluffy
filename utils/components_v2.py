"""Общие строительные блоки интерфейсов Discord Components V2."""

from __future__ import annotations

import discord


FLUFFY_BLUE = 0xB3D1F3
FLUFFY_CREAM = 0xFFF7D5


class FluffyPanel(discord.ui.LayoutView):
    """Базовая панель Fluffy на Components V2."""

    def __init__(
        self,
        title: str,
        description: str,
        *,
        accent_color: int = FLUFFY_BLUE,
        timeout: float | None = 180,
    ) -> None:
        super().__init__(timeout=timeout)
        container = discord.ui.Container(accent_colour=discord.Colour(accent_color))
        container.add_item(discord.ui.TextDisplay(f"## {title}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(description))
        self.add_item(container)


class ConfirmPanel(discord.ui.LayoutView):
    """V2-панель подтверждения опасного действия."""

    def __init__(
        self,
        *,
        prompt: str,
        on_confirm,
        on_cancel=None,
        timeout: float = 60,
    ) -> None:
        super().__init__(timeout=timeout)
        self.on_confirm_callback = on_confirm
        self.on_cancel_callback = on_cancel

        container = discord.ui.Container(accent_colour=discord.Colour(0xE0A45B))
        container.add_item(discord.ui.TextDisplay(f"## Подтверждение\n{prompt}"))
        row = discord.ui.ActionRow()
        row.add_item(ConfirmButton())
        row.add_item(CancelButton())
        container.add_item(row)
        self.add_item(container)

    async def finish(self, interaction: discord.Interaction, confirmed: bool) -> None:
        if confirmed:
            await self.on_confirm_callback(interaction)
        elif self.on_cancel_callback is not None:
            await self.on_cancel_callback(interaction)
        if not interaction.response.is_done():
            await interaction.response.edit_message(view=None)
        self.stop()


class ConfirmButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(label="Подтвердить", style=discord.ButtonStyle.danger)

    async def callback(self, interaction: discord.Interaction) -> None:
        view = self.view
        if isinstance(view, ConfirmPanel):
            await view.finish(interaction, True)


class CancelButton(discord.ui.Button):
    def __init__(self) -> None:
        super().__init__(label="Отмена", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction) -> None:
        view = self.view
        if isinstance(view, ConfirmPanel):
            await view.finish(interaction, False)
