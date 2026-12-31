"""Подача и обработка заявок на вступление через discord.py и Components V2."""
from __future__ import annotations

import datetime
import os
import aiosqlite
import discord
from discord.ext import commands

from database import DB_PATH, log_event
from utils.colors import main_color
from utils.ticket_permissions import is_staff_member

SUBMIT_CHANNEL_ID = int(os.getenv("VERIFY_SUBMIT_CHANNEL_ID", "0") or 0)
VERIFIED_ROLE_ID = int(os.getenv("VERIFIED_ROLE_ID", "0") or 0)
REJECTED_ROLE_ID = int(os.getenv("REJECTED_ROLE_ID", "0") or 0)
MODERATION_ROLE_ID = int(os.getenv("MODERATION_ROLE_ID", "0") or 0)
STAFF_ROLE_NAMES = {"⛑️Верификатор"}


def verification_cooldown_seconds() -> int:
    try:
        return max(10, min(int(os.getenv("VERIFY_SUBMISSION_COOLDOWN_SECONDS", "60")), 3600))
    except (TypeError, ValueError):
        return 60


def is_submission_cooldown_active(submitted_at, now=None, cooldown_seconds: int = 60) -> bool:
    if not submitted_at or cooldown_seconds <= 0:
        return False
    try:
        submitted = submitted_at if isinstance(submitted_at, datetime.datetime) else datetime.datetime.fromisoformat(str(submitted_at).replace("Z", "+00:00"))
        current = now or datetime.datetime.now(datetime.timezone.utc)
        if submitted.tzinfo is None:
            submitted = submitted.replace(tzinfo=datetime.timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=datetime.timezone.utc)
        elapsed = (current - submitted).total_seconds()
        return 0 <= elapsed < cooldown_seconds
    except (TypeError, ValueError, OverflowError):
        return False


async def init_verification_table():
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS verification_applications (
                user_id INTEGER PRIMARY KEY,
                message_id INTEGER,
                channel_id INTEGER,
                submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'pending'
            )
        """)
        await db.commit()


async def save_application(user_id: int, message_id: int, channel_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            """INSERT OR REPLACE INTO verification_applications
               (user_id, message_id, channel_id, status)
               VALUES (?, ?, ?, 'pending')""",
            (user_id, message_id, channel_id),
        )
        await db.commit()


async def get_application(user_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT message_id, channel_id, status, submitted_at FROM verification_applications WHERE user_id = ?",
            (user_id,),
        ) as cur:
            return await cur.fetchone()


async def delete_application(user_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("DELETE FROM verification_applications WHERE user_id = ?", (user_id,))
        await db.commit()


async def update_application_status(user_id: int, status: str):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("UPDATE verification_applications SET status = ? WHERE user_id = ?", (status, user_id))
        await db.commit()


def staff_check(member: discord.Member) -> bool:
    return is_staff_member(member) or any(role.name in STAFF_ROLE_NAMES for role in member.roles)


class VerificationModal(discord.ui.Modal, title="📝 Заявка на вступление"):
    q0 = discord.ui.TextInput(label="Как вы узнали о нашем сервере?", max_length=1000)
    q1 = discord.ui.TextInput(label="Что для вас означает фурри-фэндом?", style=discord.TextStyle.paragraph, max_length=1000)
    q2 = discord.ui.TextInput(label="Как поступите при оскорблениях?", style=discord.TextStyle.paragraph, max_length=1000)
    q3 = discord.ui.TextInput(label="Есть ли у вас фурсона? Расскажите", style=discord.TextStyle.paragraph, max_length=1000)
    q4 = discord.ui.TextInput(label="Ознакомились ли вы с правилами?", max_length=1000)

    async def on_submit(self, interaction: discord.Interaction):
        # Подтверждаем отправку модального окна до любых обращений к БД и Discord API.
        # Иначе медленный запрос может превысить трёхсекундный лимит interaction.
        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            await init_verification_table()
            existing = await get_application(interaction.user.id)
            if existing:
                old_message_id, old_channel_id, status, submitted_at = existing
                cooldown = verification_cooldown_seconds()
                if status == "pending" and is_submission_cooldown_active(
                    submitted_at, cooldown_seconds=cooldown
                ):
                    await interaction.followup.send(
                        f"⏳ Заявка уже отправлена. Повторная отправка будет доступна примерно через {cooldown} секунд.",
                        ephemeral=True,
                    )
                    return

            channel = interaction.client.get_channel(SUBMIT_CHANNEL_ID)
            if channel is None:
                try:
                    channel = await interaction.client.fetch_channel(SUBMIT_CHANNEL_ID)
                except (discord.HTTPException, discord.NotFound, discord.Forbidden):
                    channel = None
            if not isinstance(channel, (discord.TextChannel, discord.Thread)):
                await interaction.followup.send(
                    "❌ Канал для заявок не настроен. Сообщите администрации.",
                    ephemeral=True,
                )
                return

            answers = [
                self.q0.value.strip(),
                self.q1.value.strip(),
                self.q2.value.strip(),
                self.q3.value.strip(),
                self.q4.value.strip(),
            ]
            questions = [
                "1. Как вы узнали о нашем сервере?",
                "2. Что для вас лично означает «фурри-фэндом»?",
                "3. Вас начнут оскорблять в чате — ваши действия?",
                "4. Есть ли у вас фурсона? Если есть, расскажите:",
                "5. Ознакомились ли вы с правилами сервера?",
            ]
            body = "\n\n".join(
                f"**{question}**\n{answer[:1000] or '—'}"
                for question, answer in zip(questions, answers)
            )
            panel = discord.ui.LayoutView(timeout=None)
            panel.add_item(discord.ui.Container(
                discord.ui.TextDisplay(
                    f"## 📩 Новая заявка на вступление\n"
                    f"**Участник:** {interaction.user.mention}\n\n"
                    f"{body}\n\n"
                    f"-# ID пользователя: {interaction.user.id}"
                ),
                discord.ui.Separator(),
                discord.ui.ActionRow(
                    VerificationDecisionButton(interaction.user.id, True),
                    VerificationDecisionButton(interaction.user.id, False),
                ),
                accent_colour=discord.Colour(int(main_color())),
            ))
            allowed = discord.AllowedMentions(roles=True, users=False, everyone=False)
            content = f"<@&{MODERATION_ROLE_ID}>" if MODERATION_ROLE_ID else None
            message = await channel.send(
                content=content,
                view=panel,
                allowed_mentions=allowed,
            )

            # Обновляем запись только после успешной публикации заявки.
            await save_application(interaction.user.id, message.id, channel.id)

            # Удаляем предыдущую карточку только после успешной отправки новой.
            if existing and existing[2] == "pending":
                old_message_id, old_channel_id = existing[0], existing[1]
                old_channel = interaction.client.get_channel(old_channel_id)
                if old_channel is None:
                    try:
                        old_channel = await interaction.client.fetch_channel(old_channel_id)
                    except (discord.HTTPException, discord.NotFound, discord.Forbidden):
                        old_channel = None
                if isinstance(old_channel, (discord.TextChannel, discord.Thread)):
                    try:
                        old_message = await old_channel.fetch_message(old_message_id)
                        await old_message.delete()
                    except (discord.HTTPException, discord.NotFound, discord.Forbidden):
                        pass

            await interaction.followup.send(
                "✅ Ваша заявка отправлена на рассмотрение. Ожидайте ответа модераторов.",
                ephemeral=True,
            )
            await log_event(
                "verification_submit",
                f"{interaction.user.id} submitted application",
            )
        except Exception:
            logger.exception(
                "Ошибка обработки заявки на вступление: guild=%s user=%s channel=%s",
                getattr(interaction.guild, "id", None),
                interaction.user.id,
                SUBMIT_CHANNEL_ID,
            )
            await interaction.followup.send(
                "❌ Не удалось обработать заявку. Администрация уже получила запись об ошибке; попробуйте позже.",
                ephemeral=True,
            )



class VerificationDecisionButton(discord.ui.Button):
    def __init__(self, user_id: int, accept: bool):
        self.user_id = user_id
        self.accept = accept
        super().__init__(
            label="✅ Принять" if accept else "❌ Отклонить",
            style=discord.ButtonStyle.success if accept else discord.ButtonStyle.danger,
            custom_id=f"fluffy:verification:{'accept' if accept else 'reject'}:{user_id}",
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None or not isinstance(interaction.user, discord.Member) or not staff_check(interaction.user):
            await interaction.response.send_message("❌ Обрабатывать заявки может только администрация или модерация.", ephemeral=True)
            return
        await interaction.response.defer()
        guild = interaction.guild
        member = guild.get_member(self.user_id)
        if member is None:
            try:
                member = await guild.fetch_member(self.user_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                member = None
        if member is None:
            await interaction.followup.send("❌ Пользователь больше не найден на сервере.", ephemeral=True)
            return

        if self.accept:
            role = guild.get_role(VERIFIED_ROLE_ID)
            if role is None:
                await interaction.followup.send("❌ Роль для верифицированных не найдена.", ephemeral=True)
                return
            try:
                await member.add_roles(role, reason=f"Заявка одобрена модератором {interaction.user}")
            except (discord.Forbidden, discord.HTTPException):
                await interaction.followup.send("❌ Не удалось выдать роль. Проверьте права и иерархию ролей бота.", ephemeral=True)
                return
            status = "accepted"
            result = f"✅ Заявка {member.mention} одобрена. Выдана роль {role.mention}."
            dm = f"🎉 Ваша заявка на сервер **{guild.name}** одобрена! Добро пожаловать!"
        else:
            role = guild.get_role(REJECTED_ROLE_ID) if REJECTED_ROLE_ID else None
            try:
                if role:
                    await member.add_roles(role, reason=f"Заявка отклонена модератором {interaction.user}")
                elif VERIFIED_ROLE_ID and (verified := guild.get_role(VERIFIED_ROLE_ID)) and verified in member.roles:
                    await member.remove_roles(verified, reason="Заявка отклонена")
            except (discord.Forbidden, discord.HTTPException):
                await interaction.followup.send("❌ Не удалось обновить роли. Проверьте права и иерархию ролей бота.", ephemeral=True)
                return
            status = "rejected"
            result = f"❌ Заявка {member.mention} отклонена."
            if role:
                result += f" Выдана роль {role.mention}."
            dm = f"❌ Ваша заявка на сервер **{guild.name}** отклонена. Вы можете подать новую заявку повторно."

        try:
            await member.send(dm)
        except (discord.Forbidden, discord.HTTPException):
            pass
        await update_application_status(self.user_id, status)
        await log_event(f"verification_{status}", f"{self.user_id} processed by {interaction.user.id}")
        await interaction.followup.send(result)
        try:
            await interaction.message.delete()
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass
        await delete_application(self.user_id)


class VerificationPanelButton(discord.ui.Button):
    def __init__(self):
        super().__init__(label="📩 Подать заявку", style=discord.ButtonStyle.primary, custom_id="fluffy:verification:open")

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(VerificationModal())


class VerificationPanel(discord.ui.LayoutView):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Container(
            discord.ui.TextDisplay(
                "## 📝 Подача заявки на вступление\n"
                "Чтобы присоединиться к нашему серверу, заполните анкету. "
                "Нажмите кнопку ниже и ответьте на вопросы. Модерация рассмотрит заявку в ближайшее время."
            ),
            discord.ui.ActionRow(VerificationPanelButton()),
            accent_colour=discord.Colour(int(main_color())),
        ))


class Verification(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        await init_verification_table()
        self.bot.add_view(VerificationPanel())
        async with aiosqlite.connect(str(DB_PATH)) as db:
            async with db.execute(
                "SELECT user_id FROM verification_applications WHERE status='pending'"
            ) as cur:
                pending = await cur.fetchall()
        for (user_id,) in pending:
            self.bot.add_view(PendingVerificationView(user_id))

    @commands.hybrid_command(name="setup_verification", description="Опубликовать панель подачи заявки")
    @commands.has_permissions(administrator=True)
    async def setup_verification(self, ctx: commands.Context):
        panel = VerificationPanel()
        if ctx.interaction:
            await ctx.interaction.response.send_message(view=panel)
        else:
            await ctx.send(view=panel)

    async def cog_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if isinstance(error, commands.MissingPermissions):
            message = "❌ Команда доступна только администраторам."
            if ctx.interaction and not ctx.interaction.response.is_done():
                await ctx.interaction.response.send_message(message, ephemeral=True)
            else:
                await ctx.send(message, delete_after=10)
            return
        raise error


class PendingVerificationView(discord.ui.LayoutView):
    def __init__(self, user_id: int):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Container(
            discord.ui.TextDisplay(f"## 📩 Заявка пользователя <@{user_id}>"),
            discord.ui.ActionRow(
                VerificationDecisionButton(user_id, True),
                VerificationDecisionButton(user_id, False),
            ),
        ))


async def setup(bot: commands.Bot):
    await bot.add_cog(Verification(bot))
