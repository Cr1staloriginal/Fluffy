"""YouTube audio player for Discord voice channels (requires FFmpeg and PyNaCl)."""
from __future__ import annotations

import asyncio
import logging
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Optional, cast

import discord
from migration.components import embed_to_layout
from discord.ext import commands

try:
    import yt_dlp
except ImportError:  # Keep the rest of the bot usable if the optional dependency is absent.
    yt_dlp = None

logger = logging.getLogger(__name__)
YDL_OPTIONS: Any = {
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch1",
    "source_address": "0.0.0.0",
}


@dataclass
class Track:
    title: str
    webpage_url: str
    requested_by: int


class Music(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.queues: dict[int, deque[Track]] = defaultdict(deque)
        self.current: dict[int, Track] = {}
        self.repeat: dict[int, bool] = defaultdict(bool)
        self.stopping: set[int] = set()
        self._locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    @staticmethod
    def _voice_client(guild: discord.Guild) -> Optional[discord.VoiceClient]:
        return cast(Optional[discord.VoiceClient], guild.voice_client)

    async def _extract_track(self, query: str, requester_id: int) -> Track:
        ydl_module = yt_dlp
        if ydl_module is None:
            raise RuntimeError("Не установлен yt-dlp. Добавь зависимость из requirements.txt и перезапусти бота.")
        target = query.strip()
        if not target:
            raise ValueError("Укажи ссылку на YouTube или поисковый запрос.")
        if not target.startswith(("https://", "http://")):
            target = "ytsearch1:" + target

        def extract() -> tuple[str, str]:
            with ydl_module.YoutubeDL(YDL_OPTIONS) as ydl:
                info = ydl.extract_info(target, download=False)
                entries = info.get("entries")
                if entries:
                    info = next((entry for entry in entries if entry), None)  # type: ignore[assignment]
                if not info:
                    raise ValueError("Ничего не найдено.")
                title = info.get("title") or "Без названия"
                url = info.get("webpage_url") or info.get("original_url") or target
                return str(title), str(url)

        title, url = await asyncio.to_thread(extract)
        return Track(title=title, webpage_url=url, requested_by=requester_id)

    async def _resolve_stream(self, url: str) -> str:
        ydl_module = yt_dlp
        if ydl_module is None:
            raise RuntimeError("Не установлен yt-dlp.")

        def extract() -> str:
            with ydl_module.YoutubeDL(YDL_OPTIONS) as ydl:
                info = ydl.extract_info(url, download=False)
                entries = info.get("entries")
                if entries:
                    info = next((entry for entry in entries if entry), None)  # type: ignore[assignment]
                if not info:
                    raise ValueError("Не удалось получить аудиопоток.")
                stream_url = info.get("url")
                if not isinstance(stream_url, str) or not stream_url:
                    raise ValueError("Не удалось получить аудиопоток.")
                return stream_url

        return await asyncio.to_thread(extract)

    async def _start_track(self, guild: discord.Guild):
        guild_id = guild.id
        async with self._locks[guild_id]:
            voice = self._voice_client(guild)
            if voice is None or not voice.is_connected():
                self.current.pop(guild_id, None)
                return
            if voice.is_playing() or voice.is_paused():
                return
            if not self.queues[guild_id]:
                self.current.pop(guild_id, None)
                return

            track = self.queues[guild_id].popleft()
            self.current[guild_id] = track
            try:
                stream_url = await self._resolve_stream(track.webpage_url)
                source = discord.FFmpegPCMAudio(
                    stream_url,
                    before_options="-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
                    options="-vn",
                )
                voice.play(
                    source,
                    after=lambda error: asyncio.run_coroutine_threadsafe(
                        self._after_track(guild_id, error), self.bot.loop
                    ),
                )
                logger.info("Музыка: воспроизведение %s на сервере %s", track.title, guild_id)
            except Exception:
                logger.exception("Не удалось воспроизвести трек на сервере %s", guild_id)
                self.current.pop(guild_id, None)
                if self.queues[guild_id]:
                    asyncio.create_task(self._start_track(guild))

    async def _after_track(self, guild_id: int, error: Optional[Exception]):
        if error:
            logger.warning("Ошибка аудиоплеера на сервере %s: %s", guild_id, error)
        if guild_id in self.stopping:
            self.stopping.discard(guild_id)
            self.current.pop(guild_id, None)
            return
        current = self.current.get(guild_id)
        if current and self.repeat[guild_id]:
            self.queues[guild_id].appendleft(current)
        guild = self.bot.get_guild(guild_id)
        if guild:
            await self._start_track(guild)

    async def _ensure_voice(self, inter: discord.Interaction) -> discord.VoiceClient:
        guild = inter.guild
        if guild is None:
            raise ValueError("Музыка доступна только на сервере.")
        member = inter.user
        if not isinstance(member, discord.Member) or not member.voice or not member.voice.channel:
            raise ValueError("Сначала зайди в голосовой канал.")
        channel = member.voice.channel
        voice = self._voice_client(guild)
        if voice and voice.is_connected():
            if voice.channel != channel:
                raise ValueError("Я уже нахожусь в другом голосовом канале.")
            return voice
        return cast(discord.VoiceClient, await channel.connect())

    async def _fail(self, inter: discord.Interaction, message: str):
        if inter.response.is_done():
            await inter.followup.send("❌ " + message, ephemeral=True)
        else:
            await inter.response.send_message("❌ " + message, ephemeral=True)

    @commands.hybrid_group(name="музыка", description="🎵 Музыка в голосовом канале")
    async def music(self, inter: discord.Interaction):
        pass

    @music.command(name="плей", description="Добавить трек из YouTube в очередь")
    async def play(self, inter: discord.Interaction, запрос: str):
        await inter.response.defer(ephemeral=True)
        try:
            guild = inter.guild
            if guild is None:
                raise ValueError("Музыка доступна только на сервере.")
            voice = await self._ensure_voice(inter)
            track = await self._extract_track(запрос, inter.user.id)
            guild_id = guild.id
            self.queues[guild_id].append(track)
            position = len(self.queues[guild_id])
            if not voice.is_playing() and not voice.is_paused():
                await self._start_track(guild)
                message = "▶️ Добавлено в очередь: " + track.title
            else:
                message = f"🎶 Добавлено в очередь (позиция {position}): {track.title}"
            await inter.followup.send(message, ephemeral=True)
        except Exception as exc:
            await self._fail(inter, str(exc))

    @music.command(name="пауза", description="Приостановить воспроизведение")
    async def pause(self, inter: discord.Interaction):
        voice = self._voice_client(inter.guild) if inter.guild else None
        if voice and voice.is_playing():
            voice.pause()
            await inter.response.send_message("⏸️ Воспроизведение приостановлено.", ephemeral=True)
        else:
            await inter.response.send_message("Сейчас нечего ставить на паузу.", ephemeral=True)

    @music.command(name="возобновить", description="Продолжить воспроизведение")
    async def resume(self, inter: discord.Interaction):
        voice = self._voice_client(inter.guild) if inter.guild else None
        if voice and voice.is_paused():
            voice.resume()
            await inter.response.send_message("▶️ Воспроизведение продолжено.", ephemeral=True)
        else:
            await inter.response.send_message("Музыка не находится на паузе.", ephemeral=True)

    @music.command(name="пропустить", description="Пропустить текущий трек")
    async def skip(self, inter: discord.Interaction):
        voice = self._voice_client(inter.guild) if inter.guild else None
        if voice and (voice.is_playing() or voice.is_paused()):
            voice.stop()
            await inter.response.send_message("⏭️ Трек пропущен.", ephemeral=True)
        else:
            await inter.response.send_message("Сейчас нечего пропускать.", ephemeral=True)

    @music.command(name="стоп", description="Остановить музыку и очистить очередь")
    async def stop(self, inter: discord.Interaction):
        guild = inter.guild
        if guild is None:
            await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return
        guild_id = guild.id
        self.queues[guild_id].clear()
        self.repeat[guild_id] = False
        voice = self._voice_client(guild)
        if voice:
            self.stopping.add(guild_id)
            if voice.is_playing() or voice.is_paused():
                voice.stop()
            await voice.disconnect(force=True)
        self.current.pop(guild_id, None)
        self.stopping.discard(guild_id)
        await inter.response.send_message("⏹️ Музыка остановлена, очередь очищена.", ephemeral=True)

    @music.command(name="очередь", description="Показать текущий трек и очередь")
    async def queue(self, inter: discord.Interaction):
        if inter.guild is None:
            await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return
        guild_id = inter.guild.id
        lines = []
        current = self.current.get(guild_id)
        if current:
            lines.append("▶️ Сейчас: " + current.title)
        tracks = list(self.queues[guild_id])
        lines.extend(f"{index}. {track.title}" for index, track in enumerate(tracks[:15], 1))
        if len(tracks) > 15:
            lines.append(f"… и ещё {len(tracks) - 15} треков")
        embed = discord.Embed(title="🎵 Очередь Пушистика", description="\n".join(lines) or "Очередь пуста.", color=discord.Color(0xB3D1F3))
        embed.set_footer(text="Повтор включён" if self.repeat[guild_id] else "Повтор выключен")
        await inter.response.send_message(view=embed_to_layout(embed), ephemeral=True)

    @music.command(name="повтор", description="Включить или выключить повтор текущего трека")
    async def repeat_track(self, inter: discord.Interaction):
        guild = inter.guild
        if guild is None:
            await inter.response.send_message("Команда доступна только на сервере.", ephemeral=True)
            return
        guild_id = guild.id
        self.repeat[guild_id] = not self.repeat[guild_id]
        await inter.response.send_message(
            "🔁 Повтор включён." if self.repeat[guild_id] else "➡️ Повтор выключен.",
            ephemeral=True,
        )

    @music.command(name="сейчас", description="Показать текущий трек")
    async def now_playing(self, inter: discord.Interaction):
        guild = inter.guild
        track = self.current.get(guild.id) if guild else None
        if not track:
            await inter.response.send_message("Сейчас ничего не воспроизводится.", ephemeral=True)
            return
        embed = discord.Embed(title="🎧 Сейчас играет", description=f"[{track.title}]({track.webpage_url})", color=discord.Color(0xB3D1F3))
        await inter.response.send_message(view=embed_to_layout(embed))

    def cog_unload(self):
        for guild in self.bot.guilds:
            voice = self._voice_client(guild)
            if voice and voice.is_connected():
                voice.stop()
                asyncio.create_task(voice.disconnect(force=True))


async def setup(bot: commands.Bot):
    await bot.add_cog(Music(bot))
