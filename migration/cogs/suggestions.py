import discord
from migration.components import embed_to_layout
from discord.ext import commands
import aiosqlite
import os
from database import DB_PATH
from utils.colors import main_color
from utils.ticket_permissions import is_staff_member

STAFF_ROLE_NAMES = [
    "🦊 Хвостик порядка",
    "🦊 Старший хвостик",
    "🐾 Младшая лапка",
    "🐾 Старшая лапка",
    "🐾 Главная лапка"
]

async def init_tables():
    """Создаёт таблицы suggestions и suggestion_votes, если их нет."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'pending'
            )
        """)
        async with db.execute("PRAGMA table_info(suggestions)") as cur:
            columns = {row[1] for row in await cur.fetchall()}
        if "channel_id" not in columns:
            await db.execute("ALTER TABLE suggestions ADD COLUMN channel_id INTEGER")
        if "message_id" not in columns:
            await db.execute("ALTER TABLE suggestions ADD COLUMN message_id INTEGER")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS suggestion_votes (
                suggestion_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                vote TEXT NOT NULL,
                PRIMARY KEY (suggestion_id, user_id)
            )
        """)
        await db.commit()

async def save_suggestion_message(suggestion_id: int, channel_id: int, message_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "UPDATE suggestions SET channel_id = ?, message_id = ? WHERE id = ?",
            (channel_id, message_id, suggestion_id),
        )
        await db.commit()


async def get_votes(suggestion_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT vote, COUNT(*) FROM suggestion_votes WHERE suggestion_id = ? GROUP BY vote", (suggestion_id,)) as cur:
            rows = await cur.fetchall()
            up = 0
            down = 0
            for vote, count in rows:
                if vote == 'up':
                    up = count
                elif vote == 'down':
                    down = count
            return up, down

async def add_or_update_vote(suggestion_id: int, user_id: int, vote: str):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""
            INSERT OR REPLACE INTO suggestion_votes (suggestion_id, user_id, vote)
            VALUES (?, ?, ?)
        """, (suggestion_id, user_id, vote))
        await db.commit()

async def get_author_name(author_id: int, bot):
    user = await bot.get_user(author_id)
    return user.display_name if user else f"User {author_id}"

class SuggestionModal(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="📝 Новая идея", timeout=300)
        self.suggestion_input = discord.ui.TextInput(
            label="Текст идеи",
            style=discord.TextStyle.paragraph,
            placeholder="Опишите вашу идею...",
            custom_id="suggestion_text",
            required=True,
            max_length=1000,
        )
        self.add_item(self.suggestion_input)

    async def on_submit(self, inter: discord.Interaction):
        await inter.response.defer(ephemeral=True, thinking=True)
        await init_tables()
        text = self.suggestion_input.value.strip()
        if not text:
            await inter.followup.send("❌ Текст не может быть пустым.", ephemeral=True)
            return

        async with aiosqlite.connect(str(DB_PATH)) as db:
            cursor = await db.execute("INSERT INTO suggestions (author_id, text) VALUES (?, ?)", (inter.user.id, text))
            await db.commit()
            suggestion_id = cursor.lastrowid

        if suggestion_id is None:
            await inter.followup.send("❌ Не удалось создать предложение.", ephemeral=True)
            return

        embed = discord.Embed(
            title=f"⭐ Идея №{suggestion_id}",
            description=text,
            color=main_color(),
            timestamp=discord.utils.utcnow()
        )
        embed.set_author(name=inter.user.display_name, icon_url=inter.user.display_avatar.url)
        embed.add_field(name="👍", value="0", inline=True)
        embed.add_field(name="👎", value="0", inline=True)
        embed.set_footer(text="Голосуйте кнопками ниже")
        view = SuggestionView(suggestion_id, inter.user.id, embed)
        await inter.response.send_message(view=view)
        message = await inter.original_message()
        await save_suggestion_message(suggestion_id, message.channel.id, message.id)

class SuggestionActionButton(discord.ui.Button):
    def __init__(self, label: str, style: discord.ButtonStyle, custom_id: str, action: str):
        super().__init__(label=label, style=style, custom_id=custom_id)
        self.action = action

    async def callback(self, interaction: discord.Interaction):
        handler = getattr(self.view, f"{self.action}_button", None)
        if handler is not None:
            await handler(self, interaction)


class SuggestionView(discord.ui.LayoutView):
    def __init__(self, suggestion_id: int, author_id: int, embed: discord.Embed | None = None):
        super().__init__(timeout=None)
        self.suggestion_id = suggestion_id
        self.author_id = author_id
        container = embed_to_container(embed) if embed is not None else discord.ui.Container()
        if embed is None:
            container.add_item(discord.ui.TextDisplay(f"## ⭐ Идея №{suggestion_id}"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.ActionRow(
            SuggestionActionButton("👍", discord.ButtonStyle.success, "fluffy:suggestion:upvote", "upvote"),
            SuggestionActionButton("👎", discord.ButtonStyle.danger, "fluffy:suggestion:downvote", "downvote"),
            SuggestionActionButton("🔧 Принять решение", discord.ButtonStyle.primary, "fluffy:suggestion:resolve", "resolve"),
        ))
        self.add_item(container)

    async def update_message(self, inter: discord.Interaction):
        up, down = await get_votes(self.suggestion_id)
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute("SELECT text, author_id FROM suggestions WHERE id = ?", (self.suggestion_id,)) as cur:
                row = await cur.fetchone()
                text = row[0] if row else ""
                author_id = row[1] if row else None
        embed = discord.Embed(
            title=f"⭐ Идея №{self.suggestion_id}",
            description=text,
            color=main_color(),
            timestamp=discord.utils.utcnow()
        )
        if author_id:
            user = inter.bot.get_user(author_id)
            embed.set_author(name=user.display_name if user else f"User {author_id}")
        embed.add_field(name="👍", value=str(up), inline=True)
        embed.add_field(name="👎", value=str(down), inline=True)
        embed.set_footer(text="Голосуйте кнопками ниже")
        await inter.message.edit(view=SuggestionView(self.suggestion_id, self.author_id, embed))

    async def upvote_button(self, button: discord.ui.Button, inter: discord.Interaction):
        await add_or_update_vote(self.suggestion_id, inter.user.id, "up")
        await self.update_message(inter)
        await inter.response.send_message("✅ Ваш голос учтён!", ephemeral=True)

    async def downvote_button(self, button: discord.ui.Button, inter: discord.Interaction):
        await add_or_update_vote(self.suggestion_id, inter.user.id, "down")
        await self.update_message(inter)
        await inter.response.send_message("✅ Ваш голос учтён!", ephemeral=True)

    async def resolve_button(self, button: discord.ui.Button, inter: discord.Interaction):
        member = inter.user
        member_roles = getattr(member, "roles", ())
        is_staff = is_staff_member(member) or any(role.name in STAFF_ROLE_NAMES for role in member_roles)
        if not is_staff:
            await inter.response.send_message("❌ Только персонал может принимать решения.", ephemeral=True)
            return
        await inter.response.send_message(
            "Выберите действие:",
            view=ActionSelectView(self.suggestion_id, inter),
            ephemeral=True
        )


class ActionSelectView(discord.ui.LayoutView):
    def __init__(self, suggestion_id: int, original_inter: discord.Interaction):
        super().__init__(timeout=60)
        self.suggestion_id = suggestion_id
        self.original_inter = original_inter
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay("## Решение по предложению\nВыберите действие:"))
        container.add_item(discord.ui.ActionRow(
            SuggestionActionButton("✅ Принять", discord.ButtonStyle.success, "fluffy:suggestion:accept", "accept"),
            SuggestionActionButton("❌ Отклонить", discord.ButtonStyle.danger, "fluffy:suggestion:reject", "reject"),
        ))
        self.add_item(container)

    async def accept_button(self, button: discord.ui.Button, inter: discord.Interaction):
        await self.resolve_suggestion(inter, "accepted", "✅ Принято!", discord.Color.green())

    async def reject_button(self, button: discord.ui.Button, inter: discord.Interaction):
        await self.resolve_suggestion(inter, "rejected", "❌ Отклонено", discord.Color.red())

    async def resolve_suggestion(self, inter: discord.Interaction, status: str, status_text: str, color):
        await inter.response.defer()
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute("SELECT author_id, text FROM suggestions WHERE id = ?", (self.suggestion_id,)) as cur:
                row = await cur.fetchone()
                if not row:
                    await inter.followup.send("❌ Идея не найдена.", ephemeral=True)
                    return
                author_id, text = row
            await db.execute("UPDATE suggestions SET status = ? WHERE id = ?", (status, self.suggestion_id))
            await db.commit()
        up, down = await get_votes(self.suggestion_id)
        user = inter.bot.get_user(author_id)
        author_name = user.display_name if user else f"User {author_id}"
        try:
            await self.original_inter.message.delete()
        except discord.HTTPException:
            pass
        embed = discord.Embed(
            title=f"⭐ Идея №{self.suggestion_id} — {status_text}",
            description=text,
            color=color,
            timestamp=discord.utils.utcnow()
        )
        embed.add_field(name="Автор", value=f"{author_name} (<@{author_id}>)", inline=False)
        embed.add_field(name="👍 Поддержало", value=str(up), inline=True)
        embed.add_field(name="👎 Против", value=str(down), inline=True)
        embed.set_footer(text=f"Решение принял: {inter.user.display_name}")
        await inter.channel.send(view=embed_to_layout(embed))
        await inter.followup.send(f"✅ Идея #{self.suggestion_id} {status_text.lower()}", ephemeral=True)
        self.stop()


class Suggestions(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        """Restore persistent voting/decision buttons for open suggestions after restart."""
        await init_tables()
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute(
                """SELECT id, author_id, message_id FROM suggestions
                   WHERE status IN ('open', 'pending') AND message_id IS NOT NULL"""
            ) as cur:
                rows = await cur.fetchall()
        for suggestion_id, author_id, message_id in rows:
            self.bot.add_view(
                SuggestionView(suggestion_id, author_id),
                message_id=message_id,
            )

    @commands.hybrid_command(name="идея", description="📝 Предложить идею для сервера")
    async def idea(self, inter: discord.Interaction):
        await init_tables()
        await inter.response.send_modal(SuggestionModal())

async def setup(bot: commands.Bot):
    await bot.add_cog(Suggestions(bot))