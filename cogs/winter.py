"""Событие Fluffy Winter: общая ёлка, команды и награды."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import aiosqlite
import disnake
from disnake.ext import commands

from database import DB_PATH

logger = logging.getLogger(__name__)
TEAMS = {"frost": ("❄️", "Ледяные"), "flame": ("🔥", "Огненные"), "stars": ("🌌", "Звёздные")}
ITEMS = {
    "bauble": ("🔴", "Шарик", 1),
    "garland": ("💡", "Гирлянда", 3),
    "star": ("⭐", "Звезда", 5),
    "bow": ("🎀", "Бантик", 2),
    "snowflake": ("❄️", "Снежинка", 1),
}
TREE_GOAL = 500
COOLDOWN = 10
PARTICIPATION_REWARD = 100
TEAM_REWARD = 250
TOP_REWARDS = (500, 300, 150)


async def ensure_schema():
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("PRAGMA busy_timeout=5000")
        await db.execute("""CREATE TABLE IF NOT EXISTS winter_event (
            guild_id INTEGER PRIMARY KEY, active INTEGER NOT NULL DEFAULT 0,
            board_channel_id INTEGER, board_message_id INTEGER,
            participant_role_id INTEGER, winner_role_id INTEGER, top_role_id INTEGER,
            finished_at TEXT)""")
        await db.execute("""CREATE TABLE IF NOT EXISTS winter_participants (
            guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL, team TEXT NOT NULL,
            points INTEGER NOT NULL DEFAULT 0, decorations INTEGER NOT NULL DEFAULT 0,
            last_action_at TEXT, PRIMARY KEY(guild_id, user_id))""")
        await db.execute("""CREATE TABLE IF NOT EXISTS winter_decorations (
            guild_id INTEGER NOT NULL, item_key TEXT NOT NULL, amount INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(guild_id, item_key))""")
        await db.execute("""CREATE TABLE IF NOT EXISTS economy_accounts (
            guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
            balance INTEGER NOT NULL DEFAULT 0 CHECK(balance >= 0), last_daily TEXT,
            PRIMARY KEY(guild_id, user_id))""")
        await db.commit()


async def get_event(guild_id):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT active, board_channel_id, board_message_id, participant_role_id, winner_role_id, top_role_id "
            "FROM winter_event WHERE guild_id=?", (guild_id,)
        ) as cur:
            return await cur.fetchone()


def build_tree(counts):
    """Собирает симметричную ёлку с украшениями внутри моноширинного блока."""
    widths = (1, 3, 5, 7, 9)
    branches = [["🌲"] * width for width in widths]

    pool = []
    for key, (emoji, _, _) in ITEMS.items():
        pool.extend([emoji] * min(max(0, int(counts.get(key, 0))), 25))

    # Заполняем ёлку снизу вверх, каждый ярус — от центра к краям.
    slots = []
    for row_index in range(len(widths) - 1, -1, -1):
        width = widths[row_index]
        center = width // 2
        order = [center]
        for offset in range(1, center + 1):
            order.extend((center - offset, center + offset))
        slots.extend((row_index, column) for column in order)

    for (row_index, column), decoration in zip(slots, pool):
        branches[row_index][column] = decoration

    rows = [
        " " * (9 - width) + "".join(branch)
        for width, branch in zip(widths, branches)
    ]
    tree = [" " * 8 + "⭐", *rows, " " * 8 + "🪵"]

    # Кодовый блок сохраняет пробелы и не даёт Discord сместить ярусы.
    return "```\n" + "\n".join(tree) + "\n```"

async def make_board(guild_id):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT active FROM winter_event WHERE guild_id=?", (guild_id,)) as cur:
            event = await cur.fetchone()
        async with db.execute("SELECT item_key, amount FROM winter_decorations WHERE guild_id=?", (guild_id,)) as cur:
            counts = dict(await cur.fetchall())
        async with db.execute(
            "SELECT team, SUM(points), COUNT(*) FROM winter_participants WHERE guild_id=? GROUP BY team ORDER BY SUM(points) DESC",
            (guild_id,)
        ) as cur:
            teams = await cur.fetchall()
        async with db.execute(
            "SELECT COALESCE(SUM(decorations),0), COALESCE(SUM(points),0), COUNT(*) "
            "FROM winter_participants WHERE guild_id=?", (guild_id,)
        ) as cur:
            total, points, people = await cur.fetchone()
    total = int(total or 0)
    percent = min(100, round(total / TREE_GOAL * 100))
    bar = "🟩" * round(percent / 10) + "⬜" * (10 - round(percent / 10))
    embed = disnake.Embed(
        title="🎄 Fluffy Winter — наряжаем общую ёлку!",
        description=f"Выбери команду через /winter join, затем нажимай кнопки ниже.\n\n"
                    f"{build_tree(counts)}\n"
                    f"**Прогресс:** {percent}% · {total}/{TREE_GOAL} украшений\n{bar}",
        color=disnake.Color.from_rgb(139, 173, 235),
    )
    embed.add_field(name="Украшения", value="\n".join(
        f"{emoji} **{name}:** {counts.get(key, 0)}" for key, (emoji, name, _) in ITEMS.items()
    ), inline=True)
    embed.add_field(name="Участники", value=f"🐾 **{people}**", inline=True)
    embed.add_field(name="Командный зачёт", value="\n".join(
        f"{TEAMS[t][0]} **{TEAMS[t][1]}** — {score or 0} очков · {members} участ."
        for t, score, members in teams
    ) or "Пока никто не присоединился.", inline=False)
    embed.set_footer(text="Событие активно · 10 секунд между действиями" if event and event[0] else "Событие завершено или ещё не запущено")
    return embed


class WinterBoard(disnake.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    async def put(self, inter, key):
        await self.cog.apply_decoration(inter, key)

    @disnake.ui.button(label="Шарик", emoji="🔴", style=disnake.ButtonStyle.primary, custom_id="fluffy_winter:bauble", row=0)
    async def bauble(self, button, inter):
        await self.put(inter, "bauble")

    @disnake.ui.button(label="Гирлянда", emoji="💡", style=disnake.ButtonStyle.primary, custom_id="fluffy_winter:garland", row=0)
    async def garland(self, button, inter):
        await self.put(inter, "garland")

    @disnake.ui.button(label="Звезда", emoji="⭐", style=disnake.ButtonStyle.success, custom_id="fluffy_winter:star", row=0)
    async def star(self, button, inter):
        await self.put(inter, "star")

    @disnake.ui.button(label="Бантик", emoji="🎀", style=disnake.ButtonStyle.secondary, custom_id="fluffy_winter:bow", row=1)
    async def bow(self, button, inter):
        await self.put(inter, "bow")

    @disnake.ui.button(label="Снежинка", emoji="❄️", style=disnake.ButtonStyle.secondary, custom_id="fluffy_winter:snowflake", row=1)
    async def snowflake(self, button, inter):
        await self.put(inter, "snowflake")


class Winter(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.view = WinterBoard(self)

    async def cog_load(self):
        await ensure_schema()
        self.bot.add_view(self.view)
        logger.info("Fluffy Winter: схема и постоянные кнопки загружены")

    @commands.slash_command(name="winter", description="🎄 Зимнее событие Fluffy Town")
    async def winter(self, inter):
        pass

    @winter.sub_command(name="join", description="Присоединиться к зимней команде")
    async def join(self, inter, команда: str = commands.Param(choices=[
        disnake.OptionChoice("Ледяные ❄️", "frost"),
        disnake.OptionChoice("Огненные 🔥", "flame"),
        disnake.OptionChoice("Звёздные 🌌", "stars"),
    ])):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        event = await get_event(inter.guild.id)
        if not event or not event[0]:
            return await inter.response.send_message("Событие сейчас не активно.", ephemeral=True)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute("SELECT team FROM winter_participants WHERE guild_id=? AND user_id=?",
                                  (inter.guild.id, inter.author.id)) as cur:
                existing = await cur.fetchone()
            if existing:
                return await inter.response.send_message(
                    f"Ты уже в команде {TEAMS[existing[0]][1]}. Сменить её во время события нельзя.", ephemeral=True)
            await db.execute("INSERT INTO winter_participants(guild_id,user_id,team) VALUES(?,?,?)",
                             (inter.guild.id, inter.author.id, команда))
            await db.commit()
        await inter.response.send_message(
            f"{TEAMS[команда][0]} Ты присоединился к команде **{TEAMS[команда][1]}**!", ephemeral=True)
        await self.refresh(inter.guild.id)

    @winter.sub_command(name="decorate", description="Повесить украшение на общую ёлку")
    async def decorate(self, inter, украшение: str = commands.Param(choices=[
        disnake.OptionChoice("Шарик 🔴", "bauble"),
        disnake.OptionChoice("Гирлянда 💡", "garland"),
        disnake.OptionChoice("Звезда ⭐", "star"),
        disnake.OptionChoice("Бантик 🎀", "bow"),
        disnake.OptionChoice("Снежинка ❄️", "snowflake"),
    ])):
        await self.apply_decoration(inter, украшение)

    async def apply_decoration(self, inter, key):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        event = await get_event(inter.guild.id)
        if not event or not event[0]:
            return await inter.response.send_message("Событие сейчас не активно.", ephemeral=True)
        if key not in ITEMS:
            return await inter.response.send_message("Неизвестное украшение.", ephemeral=True)
        now = datetime.now(timezone.utc)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute("BEGIN IMMEDIATE")
            async with db.execute(
                "SELECT last_action_at FROM winter_participants WHERE guild_id=? AND user_id=?",
                (inter.guild.id, inter.author.id)
            ) as cur:
                row = await cur.fetchone()
            if not row:
                await db.rollback()
                return await inter.response.send_message("Сначала выбери команду: /winter join.", ephemeral=True)
            previous = datetime.fromisoformat(row[0]) if row[0] else None
            if previous and (now - previous).total_seconds() < COOLDOWN:
                wait = max(1, COOLDOWN - int((now - previous).total_seconds()))
                await db.rollback()
                return await inter.response.send_message(f"Подожди ещё **{wait} сек.**", ephemeral=True)
            emoji, name, score = ITEMS[key]
            await db.execute(
                "UPDATE winter_participants SET points=points+?, decorations=decorations+1,last_action_at=? "
                "WHERE guild_id=? AND user_id=?", (score, now.isoformat(), inter.guild.id, inter.author.id))
            await db.execute(
                "INSERT INTO winter_decorations(guild_id,item_key,amount) VALUES(?,?,1) "
                "ON CONFLICT(guild_id,item_key) DO UPDATE SET amount=amount+1", (inter.guild.id, key))
            await db.commit()
        await inter.response.send_message(f"{emoji} Украшение **{name}** добавлено! +{score} очков.", ephemeral=True)
        await self.refresh(inter.guild.id)

    async def refresh(self, guild_id):
        event = await get_event(guild_id)
        if not event or not event[1] or not event[2]:
            return
        channel = self.bot.get_channel(event[1])
        try:
            if channel is None:
                channel = await self.bot.fetch_channel(event[1])
            message = await channel.fetch_message(event[2])
            await message.edit(embed=await make_board(guild_id), view=self.view)
        except (disnake.NotFound, disnake.Forbidden, disnake.HTTPException):
            logger.exception("Не удалось обновить панель Fluffy Winter")

    @winter.sub_command(name="panel", description="Опубликовать общую ёлку")
    @commands.has_permissions(manage_guild=True)
    async def panel(self, inter):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        event = await get_event(inter.guild.id)
        if not event or not event[0]:
            return await inter.response.send_message("Сначала запусти /winter start.", ephemeral=True)
        await inter.response.send_message(embed=await make_board(inter.guild.id), view=self.view)
        message = await inter.original_message()
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute("UPDATE winter_event SET board_channel_id=?,board_message_id=? WHERE guild_id=?",
                             (message.channel.id, message.id, inter.guild.id))
            await db.commit()

    @winter.sub_command(name="status", description="Состояние общей ёлки")
    async def status(self, inter):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        await inter.response.send_message(embed=await make_board(inter.guild.id), ephemeral=True)

    @winter.sub_command(name="profile", description="Личная зимняя статистика")
    async def profile(self, inter):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute("SELECT team,points,decorations FROM winter_participants WHERE guild_id=? AND user_id=?",
                                  (inter.guild.id, inter.author.id)) as cur:
                row = await cur.fetchone()
        if not row:
            return await inter.response.send_message("Ты ещё не участвуешь. Начни с /winter join.", ephemeral=True)
        await inter.response.send_message(
            f"{TEAMS[row[0]][0]} **{TEAMS[row[0]][1]}**\nУкрашений: **{row[2]}** · Очков: **{row[1]}**",
            ephemeral=True)

    @winter.sub_command(name="top", description="Личный рейтинг зимнего события")
    async def top(self, inter):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute(
                "SELECT user_id,team,points,decorations FROM winter_participants WHERE guild_id=? "
                "ORDER BY points DESC,decorations DESC LIMIT 10", (inter.guild.id,)
            ) as cur:
                rows = await cur.fetchall()
        embed = disnake.Embed(title="🏆 Личный рейтинг Fluffy Winter", color=disnake.Color.gold())
        embed.description = "\n".join(
            f"**{i}.** {TEAMS[t][0]} <@{uid}> — **{pts}** очков · {decor} украш."
            for i, (uid, t, pts, decor) in enumerate(rows, 1)
        ) or "Пока рейтинга нет."
        await inter.response.send_message(embed=embed)

    @winter.sub_command(name="start", description="Запустить зимнее событие")
    @commands.has_permissions(manage_guild=True)
    async def start(self, inter):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute("SELECT active FROM winter_event WHERE guild_id=?", (inter.guild.id,)) as cur:
                row = await cur.fetchone()
            if row and row[0]:
                return await inter.response.send_message("Событие уже запущено.", ephemeral=True)
            await db.execute(
                "INSERT INTO winter_event(guild_id,active,finished_at) VALUES(?,1,NULL) "
                "ON CONFLICT(guild_id) DO UPDATE SET active=1,board_channel_id=NULL,board_message_id=NULL,finished_at=NULL",
                (inter.guild.id,))
            await db.execute("DELETE FROM winter_participants WHERE guild_id=?", (inter.guild.id,))
            await db.execute("DELETE FROM winter_decorations WHERE guild_id=?", (inter.guild.id,))
            await db.commit()
        await inter.response.send_message(
            "🎄 **Fluffy Winter запущен!** Участники выбирают команду через /winter join, "
            "администрация публикует ёлку через /winter panel.", ephemeral=True)

    @winter.sub_command(name="roles", description="Настроить роли зимних наград")
    @commands.has_permissions(administrator=True)
    async def roles(self, inter, роль_участника: disnake.Role, роль_победителя: disnake.Role, роль_топа: disnake.Role):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        roles = (роль_участника, роль_победителя, роль_топа)
        if any(r.is_default() or r.managed for r in roles) or inter.guild.me is None or any(
            r >= inter.guild.me.top_role for r in roles
        ):
            return await inter.response.send_message("Подними роль бота выше обычных наградных ролей.", ephemeral=True)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute(
                "INSERT INTO winter_event(guild_id,participant_role_id,winner_role_id,top_role_id) VALUES(?,?,?,?) "
                "ON CONFLICT(guild_id) DO UPDATE SET participant_role_id=excluded.participant_role_id,"
                "winner_role_id=excluded.winner_role_id,top_role_id=excluded.top_role_id",
                (inter.guild.id, роль_участника.id, роль_победителя.id, роль_топа.id))
            await db.commit()
        await inter.response.send_message("✅ Роли наград сохранены.", ephemeral=True)

    @winter.sub_command(name="finish", description="Завершить событие и выдать награды")
    @commands.has_permissions(administrator=True)
    async def finish(self, inter):
        if inter.guild is None:
            return await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
        await inter.response.defer(ephemeral=True)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            await db.execute("BEGIN IMMEDIATE")
            async with db.execute(
                "SELECT active,participant_role_id,winner_role_id,top_role_id FROM winter_event WHERE guild_id=?",
                (inter.guild.id,)
            ) as cur:
                settings = await cur.fetchone()
            if not settings or not settings[0]:
                await db.rollback()
                return await inter.edit_original_response("Активного события нет.")
            async with db.execute(
                "SELECT user_id,team,points FROM winter_participants WHERE guild_id=? ORDER BY points DESC",
                (inter.guild.id,)
            ) as cur:
                participants = await cur.fetchall()
            if not participants:
                await db.rollback()
                return await inter.edit_original_response("Никто не участвовал — награды не выданы.")
            totals = {}
            for _, team, points in participants:
                totals[team] = totals.get(team, 0) + points
            winner = max(totals, key=totals.get)
            for place, (uid, team, _) in enumerate(participants):
                reward = PARTICIPATION_REWARD + (TEAM_REWARD if team == winner else 0)
                if place < len(TOP_REWARDS):
                    reward += TOP_REWARDS[place]
                await db.execute(
                    "INSERT INTO economy_accounts(guild_id,user_id,balance) VALUES(?,?,?) "
                    "ON CONFLICT(guild_id,user_id) DO UPDATE SET balance=balance+excluded.balance",
                    (inter.guild.id, uid, reward))
            await db.execute("UPDATE winter_event SET active=0,finished_at=? WHERE guild_id=?",
                             (datetime.now(timezone.utc).isoformat(), inter.guild.id))
            await db.commit()
        participant_role = inter.guild.get_role(settings[1]) if settings[1] else None
        winner_role = inter.guild.get_role(settings[2]) if settings[2] else None
        top_role = inter.guild.get_role(settings[3]) if settings[3] else None
        top_ids = {row[0] for row in participants[:3]}
        role_errors = 0
        for uid, team, _ in participants:
            member = inter.guild.get_member(uid)
            if member is None:
                try:
                    member = await inter.guild.fetch_member(uid)
                except (disnake.NotFound, disnake.Forbidden, disnake.HTTPException):
                    role_errors += 1
                    continue
            add = [r for r in (participant_role, winner_role if team == winner else None,
                               top_role if uid in top_ids else None) if r is not None]
            if add:
                try:
                    await member.add_roles(*add, reason="Награды события Fluffy Winter")
                except (disnake.Forbidden, disnake.HTTPException):
                    role_errors += 1
        await self.refresh(inter.guild.id)
        await inter.edit_original_response(
            f"🎉 Fluffy Winter завершён! Победила команда **{TEAMS[winner][1]}**. "
            f"Монеты начислены {len(participants)} участникам. Ошибок выдачи ролей: {role_errors}.")

def setup(bot):
    bot.add_cog(Winter(bot))
