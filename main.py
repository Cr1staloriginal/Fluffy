"""Production-точка входа Fluffy на discord.py и Components V2."""

import asyncio
import logging

from migration.main import main


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("Остановка по Ctrl+C")
