"""Репутация участников с ограничением повторной выдачи."""
from __future__ import annotations
import aiosqlite
import discord
from discord import app_commands
from discord.ext import commands
from database import DB_PATH

class Reputation(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute("""CREATE TABLE IF NOT EXISTS reputation_scores (
                guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
                score INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (guild_id, user_id))""")
            await db.execute("""CREATE TABLE IF NOT EXISTS reputation_gives (
                guild_id INTEGER NOT NULL, giver_id INTEGER NOT NULL, target_id INTEGER NOT NULL,
                last_given_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, giver_id))""")
            await db.commit()

    @app_commands.command(name="репутация", description="Показать репутацию участника")
    async def reputation(self, interaction: discord.Interaction, участник: discord.Member | None = None) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return
        target = участник or interaction.user
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute("SELECT score FROM reputation_scores WHERE guild_id=? AND user_id=?",
                                  (interaction.guild.id, target.id)) as cursor:
                row = await cursor.fetchone()
        view = discord.ui.LayoutView()
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay("# 🌟 Репутация"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(f"**{target.display_name}**: **{row[0] if row else 0}**"))
        view.add_item(container)
        await interaction.response.send_message(view=view, ephemeral=True)

    @app_commands.command(name="плюс", description="Повысить репутацию участника")
    async def give_reputation(self, interaction: discord.Interaction, участник: discord.Member) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return
        if участник.id == interaction.user.id:
            await interaction.response.send_message("Нельзя повышать репутацию самому себе 🙂", ephemeral=True)
            return
        if участник.bot:
            await interaction.response.send_message("Репутацию можно выдавать участникам, а не ботам.", ephemeral=True)
            return
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute("BEGIN IMMEDIATE")
            async with db.execute("""SELECT target_id FROM reputation_gives
                WHERE guild_id=? AND giver_id=? AND datetime(last_given_at)>datetime('now','-1 day')""",
                (interaction.guild.id, interaction.user.id)) as cursor:
                recent = await cursor.fetchone()
            if recent:
                await db.rollback()
                await interaction.response.send_message("Ты уже выдавал репутацию за последние 24 часа. Попробуй позже 🌙", ephemeral=True)
                return
            await db.execute("""INSERT INTO reputation_scores(guild_id,user_id,score) VALUES(?,?,1)
                ON CONFLICT(guild_id,user_id) DO UPDATE SET score=score+1""", (interaction.guild.id, участник.id))
            await db.execute("""INSERT INTO reputation_gives(guild_id,giver_id,target_id,last_given_at)
                VALUES(?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(guild_id,giver_id) DO UPDATE SET
                target_id=excluded.target_id,last_given_at=CURRENT_TIMESTAMP""",
                (interaction.guild.id, interaction.user.id, участник.id))
            await db.commit()
        await interaction.response.send_message(
            f"💖 {interaction.user.mention} повысил репутацию {участник.mention} на **+1**!",
            allowed_mentions=discord.AllowedMentions(users=True, roles=False, everyone=False))

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Reputation(bot))
