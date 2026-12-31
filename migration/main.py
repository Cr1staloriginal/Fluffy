"""Production-точка запуска Fluffy на discord.py и Components V2."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from database import init_db
from migration.bot import FluffyBot

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("fluffy")


DEFAULT_EXTENSIONS = (
    "migration.cogs.info",
    "migration.cogs.welcome",
    "migration.cogs.activity",
    "migration.cogs.voice_logs",
    "migration.cogs.status_rotator",
    "migration.cogs.announce",
    "migration.cogs.reputation",
    "migration.cogs.custom_commands",
    "migration.cogs.moderation_cases",
    "migration.cogs.warns",
    "migration.cogs.automod",
    "migration.cogs.verification",
    "migration.cogs.antiraid",
    "migration.cogs.tickets",
    "migration.cogs.restore_db",
    "migration.cogs.progression",
    "migration.cogs.audit_logs",
    "migration.cogs.seasonal",
    "migration.cogs.auto_messages",
    "migration.cogs.economy",
    "migration.cogs.suggestions",
    "migration.cogs.giveaways",
    "migration.cogs.music",
    "migration.cogs.integrations",
    "migration.cogs.temporary_voice",
    "migration.cogs.winter",
    "migration.cogs.help_cog",
    "migration.cogs.server_settings",
    "migration.cogs.user_commands",
    "migration.cogs.logs",
)


async def main() -> None:
    """Инициализирует базу и запускает production-клиент."""
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN не задан в .env или переменных окружения.")

    guild_id = int(os.getenv("GUILD_ID", "0") or 0)
    if guild_id <= 0:
        raise RuntimeError("GUILD_ID не задан или некорректен.")

    os.environ["FLUFFY_DISCORD_PY_EXTENSIONS"] = ",".join(DEFAULT_EXTENSIONS)
    await init_db()

    bot = FluffyBot()
    try:
        await bot.start(TOKEN)
    finally:
        if not bot.is_closed():
            await bot.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Остановка по Ctrl+C")
    except RuntimeError as exc:
        logger.error("%s", exc)
        raise
