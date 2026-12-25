"""Проверки базовой логики события Fluffy Winter."""
import asyncio
import tempfile
import unittest
from pathlib import Path

import aiosqlite

import cogs.winter as winter


class WinterSchemaTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db_path = winter.DB_PATH
        winter.DB_PATH = Path(self.temp_dir.name) / "winter-test.db"
        asyncio.run(winter.ensure_schema())

    def tearDown(self):
        winter.DB_PATH = self.original_db_path
        self.temp_dir.cleanup()

    def test_schema_is_created(self):
        async def check():
            async with aiosqlite.connect(str(winter.DB_PATH)) as db:
                async with db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ) as cursor:
                    names = {row[0] for row in await cursor.fetchall()}
            self.assertTrue({
                "winter_event", "winter_participants", "winter_decorations",
                "economy_accounts",
            }.issubset(names))
        asyncio.run(check())

    def test_board_counts_shared_decorations_and_teams(self):
        async def check():
            async with aiosqlite.connect(str(winter.DB_PATH)) as db:
                await db.execute(
                    "INSERT INTO winter_event(guild_id,active) VALUES(7,1)"
                )
                await db.execute(
                    "INSERT INTO winter_participants(guild_id,user_id,team,points,decorations) "
                    "VALUES(7,11,'frost',5,1)"
                )
                await db.execute(
                    "INSERT INTO winter_decorations(guild_id,item_key,amount) "
                    "VALUES(7,'star',1)"
                )
                await db.commit()
            embed = await winter.make_board(7)
            self.assertIn("1/500", embed.description)
            self.assertIn("Звезда", embed.fields[0].value)
            self.assertIn("Ледяные", embed.fields[2].value)
        asyncio.run(check())

    def test_decoration_catalog_has_positive_scores(self):
        self.assertEqual(set(winter.ITEMS), {
            "bauble", "garland", "star", "bow", "snowflake",
        })
        self.assertTrue(all(score > 0 for _, _, score in winter.ITEMS.values()))


if __name__ == "__main__":
    unittest.main()
