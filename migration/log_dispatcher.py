"""Маршрутизация журналов Discord с отправкой через Components V2."""
from __future__ import annotations

import asyncio
import logging
import os
import random
import re

import discord

from migration.components import embed_to_layout

logger = logging.getLogger(__name__)

CATEGORY_ENV = {
    "members": "LOG_CH_MEMBERS",
    "messages": "LOG_CH_MESSAGES",
    "tickets": "LOG_CH_TICKETS",
    "voice": "LOG_CH_VOICE",
    "mod": "LOG_CH_MOD",
}

CHANNEL_NAME_HINTS = {
    "members": ("участники",),
    "messages": ("сообщения",),
    "tickets": ("тикеты",),
    "voice": ("голосовые-каналы", "голосовые каналы", "голосовые"),
    "mod": ("модерация",),
}


class LogDispatcher:
    """Единый безопасный отправщик логов с повторными попытками."""

    def __init__(self, bot: discord.Client):
        self.bot = bot
        self.channels = {key: int(os.getenv(env, "0") or 0) for key, env in CATEGORY_ENV.items()}
        self._locks: dict[int, asyncio.Lock] = {}

    @staticmethod
    def _event_env_name(category: str, event: str | None) -> str | None:
        if not event:
            return None
        normalized = re.sub(r"[^A-Z0-9]+", "_", str(event).upper()).strip("_")
        return f"LOG_CH_{category.upper()}_{normalized}" if normalized else None

    def set_channel(self, category: str, channel_id: int) -> None:
        if category not in CATEGORY_ENV:
            raise ValueError(f"Unknown log category: {category}")
        self.channels[category] = max(0, int(channel_id))

    async def _resolve(self, channel_id: int):
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                logger.warning("Канал журнала %s недоступен", channel_id, exc_info=True)
                return None
        if not hasattr(channel, "send") or not hasattr(channel, "permissions_for"):
            logger.error("Цель журнала %s не является каналом для сообщений", channel_id)
            return None
        return channel

    async def send(
        self,
        category: str,
        embed: discord.Embed | None = None,
        *,
        content: str | None = None,
        view: discord.ui.LayoutView | None = None,
        event: str | None = None,
    ) -> bool:
        if category not in CATEGORY_ENV:
            logger.error("Неизвестная категория журнала %r", category)
            return False

        event_env = self._event_env_name(category, event)
        event_channel_id = int(os.getenv(event_env, "0") or 0) if event_env else 0
        channel_id = event_channel_id or self.channels.get(category, 0)
        if not channel_id:
            hints = CHANNEL_NAME_HINTS.get(category, ())
            matches = [
                channel
                for guild in self.bot.guilds
                for channel in guild.text_channels
                if any(hint in channel.name.casefold() for hint in hints)
            ]
            if len(matches) == 1:
                channel_id = matches[0].id
                self.channels[category] = channel_id
                logger.info("Автоматически найден канал журнала %s: %s (%s)", category, matches[0].name, channel_id)
            elif len(matches) > 1:
                logger.warning("Найдено несколько каналов журнала %s; задайте %s", category, CATEGORY_ENV[category])
                return False
            else:
                logger.debug("Канал журнала не задан и не найден: %s", category)
                return False

        channel = await self._resolve(channel_id)
        if channel is None:
            return False
        guild = getattr(channel, "guild", None)
        me = getattr(guild, "me", None) if guild else None
        if me and not channel.permissions_for(me).send_messages:
            logger.warning("Нет права отправки сообщений в канал журнала %s", channel_id)
            return False

        if embed is not None:
            if view is not None:
                logger.warning("Получены одновременно Embed и View; Embed преобразован в Components V2")
            view = embed_to_layout(embed)
        lock = self._locks.setdefault(channel_id, asyncio.Lock())
        async with lock:
            for attempt in range(3):
                try:
                    await channel.send(
                        content=content,
                        view=view,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    return True
                except discord.Forbidden:
                    logger.error("Discord запретил отправку журнала в %s", channel_id, exc_info=True)
                    return False
                except discord.HTTPException as exc:
                    status = getattr(exc, "status", 0)
                    if attempt == 2 or status not in (429, 500, 502, 503, 504):
                        logger.exception("Не удалось отправить журнал %s в %s", category, channel_id)
                        return False
                    await asyncio.sleep(min(6.0, 0.75 * (2 ** attempt)) + random.uniform(0.0, 0.2))
                except (AttributeError, TypeError):
                    logger.exception("Некорректное содержимое журнала или канал %s", channel_id)
                    return False
        return False
