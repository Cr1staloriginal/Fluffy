import aiosqlite
from pathlib import Path
import os
import datetime
from typing import Any, Optional

BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/database.db")
DB_PATH = Path(DATABASE_PATH).expanduser()
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH


async def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(str(DB_PATH)) as db:
        # Режим WAL повышает параллельность чтения и записи при большом количестве коротких подключений бота.
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA synchronous=NORMAL")
        await db.execute("PRAGMA busy_timeout=5000")

        # ===== ТАБЛИЦА users =====
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER UNIQUE,
                username TEXT,
                display_name TEXT DEFAULT '',
                verified INTEGER DEFAULT 0,
                points INTEGER DEFAULT 0,
                messages_sent INTEGER DEFAULT 0,
                voice_minutes INTEGER DEFAULT 0,
                cookies_received INTEGER DEFAULT 0,
                voice_join_time TIMESTAMP,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        async with db.execute("PRAGMA table_info(users)") as cur:
            columns = [row[1] for row in await cur.fetchall()]
            if 'display_name' not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN display_name TEXT DEFAULT ''")
            if 'messages_sent' not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN messages_sent INTEGER DEFAULT 0")
            if 'voice_minutes' not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN voice_minutes INTEGER DEFAULT 0")
            if 'cookies_received' not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN cookies_received INTEGER DEFAULT 0")
            if 'voice_join_time' not in columns:
                await db.execute("ALTER TABLE users ADD COLUMN voice_join_time TIMESTAMP")

        # ===== ТАБЛИЦА phrases (с сезоном) =====
        await db.execute("""
            CREATE TABLE IF NOT EXISTS phrases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT,
                season TEXT DEFAULT 'default',
                UNIQUE(text, season)
            )
        """)
        async with db.execute("PRAGMA table_info(phrases)") as cur:
            cols = [row[1] for row in await cur.fetchall()]
            if 'season' not in cols:
                await db.execute("ALTER TABLE phrases ADD COLUMN season TEXT DEFAULT 'default'")

        # ===== Остальные таблицы =====
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bot_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT,
                payload TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                channel_id INTEGER,
                status TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS warns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL,
                reason TEXT,
                rule_name TEXT,
                message_link TEXT,
                date TEXT,
                action_taken TEXT DEFAULT 'pending'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS moderation_cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL DEFAULT 0,
                action TEXT NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                source TEXT DEFAULT '',
                message_link TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                source_ref TEXT UNIQUE
            )
        """)
        # Один раз переносим существующие предупреждения, чтобы история модерации сразу содержала старые записи.
        legacy_guild_id = int(os.getenv("GUILD_ID", "0") or 0)
        await db.execute(
            """INSERT OR IGNORE INTO moderation_cases
               (guild_id, target_id, moderator_id, action, reason, source,
                message_link, created_at, source_ref)
               SELECT ?, user_id, moderator_id, 'warn', COALESCE(reason, ''),
                      COALESCE(rule_name, 'legacy warning'),
                      COALESCE(message_link, ''),
                      COALESCE(date, CURRENT_TIMESTAMP),
                      'legacy_warn:' || id
               FROM warns""",
            (legacy_guild_id,),
        )
        await db.execute("""
            CREATE TABLE IF NOT EXISTS birthdays (
                user_id INTEGER PRIMARY KEY,
                birthday TEXT NOT NULL,
                set_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                author_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'open',
                channel_id INTEGER,
                message_id INTEGER
            )
        """)
        async with db.execute("PRAGMA table_info(suggestions)") as cur:
            cols = [row[1] for row in await cur.fetchall()]
            if 'channel_id' not in cols:
                await db.execute("ALTER TABLE suggestions ADD COLUMN channel_id INTEGER")
            if 'message_id' not in cols:
                await db.execute("ALTER TABLE suggestions ADD COLUMN message_id INTEGER")

        await db.execute("""
            CREATE TABLE IF NOT EXISTS suggestion_votes (
                suggestion_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                vote TEXT NOT NULL,
                PRIMARY KEY (suggestion_id, user_id)
            )
        """)
        # Настройки отдельных серверов: данные разделяются по guild_id.
        await db.execute("""
            CREATE TABLE IF NOT EXISTS guild_settings (
                guild_id INTEGER NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, key)
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS custom_commands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                response TEXT NOT NULL,
                creator_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(guild_id, name)
            )
        """)

        # Индексы ускоряют частые фильтры и не затрагивают существующие записи.
        await db.execute("CREATE INDEX IF NOT EXISTS idx_warns_user_date ON warns(user_id, date DESC)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_moderation_cases_target_date ON moderation_cases(guild_id, target_id, created_at DESC)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_moderation_cases_moderator_date ON moderation_cases(guild_id, moderator_id, created_at DESC)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_birthdays_date ON birthdays(birthday)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_suggestions_status_created ON suggestions(status, created_at)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_logs_event_created ON logs(event_type, created_at)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_tickets_user_status ON tickets(user_id, status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_phrases_season ON phrases(season)")
        await db.commit()

    await load_phrases_from_file()


async def load_phrases_from_file() -> None:
    """Загружает фразы из templates.txt в таблицу phrases (season='default')."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT COUNT(*) FROM phrases WHERE season = 'default'") as cur:
            row = await cur.fetchone()
            count = row[0] if row else 0
        if count > 0:
            print("[DB] Дефолтные фразы уже загружены.")
            return

    templates_path = Path(__file__).parent / "templates.txt"
    if not templates_path.exists():
        print("[DB] templates.txt не найден")
        return

    with open(templates_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and "{nick}" in line]

    async with aiosqlite.connect(str(DB_PATH)) as db:
        for line in lines:
            await db.execute(
                "INSERT OR IGNORE INTO phrases (text, season) VALUES (?, 'default')",
                (line,)
            )
        await db.commit()
    print(f"[DB] Загружено {len(lines)} дефолтных фраз.")


# ========== РАБОТА С ФРАЗАМИ ==========
async def get_random_phrase() -> str:
    return await get_random_phrase_by_season("default")


async def add_phrase(text: str) -> None:
    await add_phrase_by_season(text, "default")


async def add_phrase_by_season(text: str, season: str = "default") -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT OR IGNORE INTO phrases (text, season) VALUES (?, ?)",
            (text, season)
        )
        await db.commit()


async def get_random_phrase_by_season(season: str = "default") -> str:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT text FROM phrases WHERE season = ? ORDER BY RANDOM() LIMIT 1",
            (season,)
        ) as cur:
            row = await cur.fetchone()
            if row:
                return row[0]
        async with db.execute(
            "SELECT text FROM phrases WHERE season = 'default' ORDER BY RANDOM() LIMIT 1"
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else "🐾 {nick} приветствует тебя!"


async def load_seasonal_phrases_from_file(file_path: str, season: str) -> int:
    if not os.path.exists(file_path):
        print(f"[DB] Файл {file_path} не найден")
        return 0
    with open(file_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and "{nick}" in line]
    if not lines:
        return 0
    async with aiosqlite.connect(str(DB_PATH)) as db:
        for line in lines:
            await db.execute(
                "INSERT OR IGNORE INTO phrases (text, season) VALUES (?, ?)",
                (line, season)
            )
        await db.commit()
    print(f"[DB] Загружено {len(lines)} фраз сезона '{season}'.")
    return len(lines)


async def clear_phrases_by_season(season: str) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("DELETE FROM phrases WHERE season = ?", (season,))
        await db.commit()


# ========== ФУНКЦИИ ДЛЯ ПОЛЬЗОВАТЕЛЕЙ ==========
async def ensure_user(user_id: int, username: str = "", display_name: str = "") -> None:
    """Create or refresh a user stats row."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""INSERT INTO users (user_id, username, display_name) VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,
            display_name=excluded.display_name, last_seen=CURRENT_TIMESTAMP""",
            (user_id, username, display_name))
        await db.commit()


async def update_user_display_name(user_id: int, display_name: str) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""INSERT INTO users (user_id, display_name) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET display_name=excluded.display_name,
            last_seen=CURRENT_TIMESTAMP""", (user_id, display_name))
        await db.commit()


async def add_coins(user_id: int, amount: int) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        await db.execute("UPDATE users SET points = points + ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def get_coins(user_id: int) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT points FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


async def set_coins(user_id: int, amount: int) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        await db.execute("UPDATE users SET points = ? WHERE user_id = ?", (amount, user_id))
        await db.commit()


async def increment_messages(user_id: int, delta: int = 1) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        await db.execute("UPDATE users SET messages_sent = messages_sent + ? WHERE user_id = ?", (delta, user_id))
        await db.commit()


async def add_voice_minutes(user_id: int, minutes: int) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        await db.execute("UPDATE users SET voice_minutes = voice_minutes + ? WHERE user_id = ?", (minutes, user_id))
        await db.commit()


async def add_cookies(user_id: int, delta: int = 1) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        await db.execute("UPDATE users SET cookies_received = cookies_received + ? WHERE user_id = ?", (delta, user_id))
        await db.commit()


async def set_voice_join_time(user_id: int, timestamp: Optional[float]) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        await db.execute("UPDATE users SET voice_join_time = ? WHERE user_id = ?", (timestamp, user_id))
        await db.commit()


async def get_voice_join_time(user_id: int) -> Optional[float]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT voice_join_time FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else None


async def get_user_stats(user_id: int) -> Optional[tuple[int, int, int]]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT messages_sent, voice_minutes, cookies_received FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return tuple(row) if row is not None else None


# ========== ВАРНЫ ==========
async def add_warn(user_id: int, moderator_id: int, reason: str, rule_name: Optional[str] = None, message_link: Optional[str] = None) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute("""
            INSERT INTO warns (user_id, moderator_id, reason, rule_name, message_link, date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (user_id, moderator_id, reason, rule_name, message_link, datetime.datetime.now().isoformat()))
        await db.commit()
        return int(cursor.lastrowid) if cursor.lastrowid is not None else 0


async def get_user_warns(user_id: int) -> list[Any]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT * FROM warns WHERE user_id = ? ORDER BY date DESC", (user_id,)) as cur:
            return list(await cur.fetchall())


async def remove_warn(warn_id: int) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute("DELETE FROM warns WHERE id = ?", (warn_id,))
        await db.commit()
        return cursor.rowcount > 0


async def add_moderation_case(
    guild_id: int,
    target_id: int,
    moderator_id: int,
    action: str,
    reason: str = "",
    source: str = "",
    message_link: str = "",
) -> int:
    """Append an immutable moderation-history entry and return its case ID."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute(
            """INSERT INTO moderation_cases
               (guild_id, target_id, moderator_id, action, reason, source, message_link)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                int(guild_id), int(target_id), int(moderator_id),
                str(action)[:40], str(reason)[:2000], str(source)[:120],
                str(message_link)[:500],
            ),
        )
        await db.commit()
        return int(cursor.lastrowid) if cursor.lastrowid is not None else 0


async def get_moderation_case(guild_id: int, case_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            """SELECT id, guild_id, target_id, moderator_id, action, reason,
                      source, message_link, created_at
               FROM moderation_cases WHERE guild_id = ? AND id = ?""",
            (int(guild_id), int(case_id)),
        ) as cur:
            return await cur.fetchone()


async def get_user_moderation_cases(guild_id: int, target_id: int, limit: int = 10):
    safe_limit = max(1, min(int(limit), 25))
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            """SELECT id, guild_id, target_id, moderator_id, action, reason,
                      source, message_link, created_at
               FROM moderation_cases
               WHERE guild_id = ? AND target_id = ?
               ORDER BY id DESC LIMIT ?""",
            (int(guild_id), int(target_id), safe_limit),
        ) as cur:
            return await cur.fetchall()


# ========== ДНИ РОЖДЕНИЯ ==========
async def set_birthday(user_id: int, birthday: str) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT OR REPLACE INTO birthdays (user_id, birthday) VALUES (?, ?)",
            (user_id, birthday)
        )
        await db.commit()


async def get_birthday(user_id: int) -> Optional[str]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT birthday FROM birthdays WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else None


async def delete_birthday(user_id: int) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute("DELETE FROM birthdays WHERE user_id = ?", (user_id,))
        await db.commit()
        return cursor.rowcount > 0


async def get_today_birthdays(today: str) -> list[int]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT user_id FROM birthdays WHERE birthday = ?", (today,)) as cur:
            rows = await cur.fetchall()
            return [row[0] for row in rows]


# ========== ПРЕДЛОЖЕНИЯ ==========
async def add_suggestion(author_id: int, text: str) -> int:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute("INSERT INTO suggestions (author_id, text) VALUES (?, ?)", (author_id, text))
        await db.commit()
        return cursor.lastrowid if cursor.lastrowid is not None else 0


async def get_suggestion(suggestion_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT * FROM suggestions WHERE id = ?", (suggestion_id,)) as cur:
            return await cur.fetchone()


async def update_suggestion_message(suggestion_id: int, channel_id: int, message_id: int):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("UPDATE suggestions SET channel_id = ?, message_id = ? WHERE id = ?", (channel_id, message_id, suggestion_id))
        await db.commit()


async def add_vote(suggestion_id: int, user_id: int, vote: str):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("""
            INSERT OR REPLACE INTO suggestion_votes (suggestion_id, user_id, vote)
            VALUES (?, ?, ?)
        """, (suggestion_id, user_id, vote))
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


async def close_suggestion(suggestion_id: int, status: str):
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute("UPDATE suggestions SET status = ? WHERE id = ?", (status, suggestion_id))
        await db.commit()


# ========== ЛОГИРОВАНИЕ ==========
async def log_event(event_type: str, payload: str) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            "INSERT INTO logs (event_type, payload) VALUES (?, ?)",
            (event_type, payload)
        )
        await db.commit()

# ========== ПОСТОЯННЫЕ НАСТРОЙКИ БОТА ==========
async def get_setting(key: str, default: Optional[str] = None) -> Optional[str]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute("SELECT value FROM bot_settings WHERE key = ?", (key,)) as cur:
            row = await cur.fetchone()
            return row[0] if row else default


async def set_setting(key: str, value: str) -> None:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            """INSERT INTO bot_settings (key, value) VALUES (?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value,
               updated_at=CURRENT_TIMESTAMP""",
            (key, str(value)),
        )
        await db.commit()


# ========== НАСТРОЙКИ СЕРВЕРОВ ==========
async def get_guild_setting(guild_id: int, key: str, default: Optional[str] = None) -> Optional[str]:
    """Get a setting scoped to one Discord server."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT value FROM guild_settings WHERE guild_id = ? AND key = ?",
            (int(guild_id), key),
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else default


async def set_guild_setting(guild_id: int, key: str, value: str) -> None:
    """Create or update a setting scoped to one Discord server."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        await db.execute(
            """INSERT INTO guild_settings (guild_id, key, value) VALUES (?, ?, ?)
               ON CONFLICT(guild_id, key) DO UPDATE SET
               value = excluded.value, updated_at = CURRENT_TIMESTAMP""",
            (int(guild_id), key, str(value)),
        )
        await db.commit()


async def get_guild_settings(guild_id: int) -> dict[str, str]:
    """Return all settings configured for a Discord server."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT key, value FROM guild_settings WHERE guild_id = ? ORDER BY key",
            (int(guild_id),),
        ) as cur:
            return {key: value for key, value in await cur.fetchall()}


async def delete_guild_setting(guild_id: int, key: str) -> bool:
    """Delete one setting for a Discord server."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute(
            "DELETE FROM guild_settings WHERE guild_id = ? AND key = ?",
            (int(guild_id), key),
        )
        await db.commit()
        return cursor.rowcount > 0


# ========== CUSTOM COMMANDS ==========
async def create_custom_command(guild_id: int, name: str, response: str, creator_id: int) -> bool:
    """Create a server-specific custom response command. Returns False if name exists."""
    async with aiosqlite.connect(str(DB_PATH)) as db:
        try:
            await db.execute(
                "INSERT INTO custom_commands (guild_id, name, response, creator_id) VALUES (?, ?, ?, ?)",
                (int(guild_id), name.lower(), response, int(creator_id)),
            )
            await db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False


async def get_custom_command(guild_id: int, name: str) -> Optional[str]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT response FROM custom_commands WHERE guild_id = ? AND name = ?",
            (int(guild_id), name.lower()),
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else None


async def list_custom_commands(guild_id: int) -> list[tuple[str, str]]:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        async with db.execute(
            "SELECT name, response FROM custom_commands WHERE guild_id = ? ORDER BY name",
            (int(guild_id),),
        ) as cur:
            rows = await cur.fetchall()
            return [(row[0], row[1]) for row in rows]


async def delete_custom_command(guild_id: int, name: str) -> bool:
    async with aiosqlite.connect(str(DB_PATH)) as db:
        cursor = await db.execute(
            "DELETE FROM custom_commands WHERE guild_id = ? AND name = ?",
            (int(guild_id), name.lower()),
        )
        await db.commit()
        return cursor.rowcount > 0
