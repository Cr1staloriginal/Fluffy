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


def embed_to_container(embed: discord.Embed) -> discord.ui.Container:
    """Создаёт V2-контейнер из содержимого старого Embed."""
    colour = getattr(embed, "colour", None)
    container = discord.ui.Container(accent_colour=colour)
    author = getattr(embed.author, "name", None)
    if author:
        container.add_item(discord.ui.TextDisplay(f"**{author}**"))
    title = embed.title
    if title:
        if embed.url:
            title = f"[{title}]({embed.url})"
        container.add_item(discord.ui.TextDisplay(f"# {title}"))
    if embed.description:
        container.add_item(discord.ui.TextDisplay(embed.description))
    for field in embed.fields:
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(f"**{field.name}**\n{field.value}"))
    thumbnail = getattr(embed.thumbnail, "url", None)
    image = getattr(embed.image, "url", None)
    if thumbnail:
        container.add_item(discord.ui.TextDisplay(f"[Миниатюра]({thumbnail})"))
    if image:
        container.add_item(discord.ui.TextDisplay(f"[Изображение]({image})"))
    footer = getattr(embed.footer, "text", None)
    timestamp = embed.timestamp
    footer_parts = [part for part in (footer, timestamp.strftime("%d.%m.%Y %H:%M UTC") if timestamp else None) if part]
    if footer_parts:
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(" · ".join(footer_parts)))
    return container


def embed_to_layout(embed: discord.Embed, *, timeout: float | None = 180) -> discord.ui.LayoutView:
    """Преобразует старый Embed в V2-панель без устаревшего embed payload."""
    view = discord.ui.LayoutView(timeout=timeout)
    view.add_item(embed_to_container(embed))
    return view
