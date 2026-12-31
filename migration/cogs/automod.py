import discord
from discord.ext import commands
import os
import re
import time
import unicodedata
from urllib.parse import urlsplit
from collections import defaultdict
from database import add_warn

# ---------------------- ИГНОРИРУЕМЫЕ КАНАЛЫ ----------------------
# Игнорируемые по ID (точное совпадение)
IGNORED_CHANNEL_IDS = {1473318583089234022, 1473324895546114324, 1473323793517772853, 1473324108791152794, 1473336508835434707, 1473333063760089149, 1473333954059964418, 1518685822268997744, 1436317914386010195}
# Дополнительные исключения по названиям каналов. По умолчанию список пуст.
IGNORED_CHANNEL_NAMES: tuple[str, ...] = ()


def _parse_id_set(raw_value: str | None) -> set[int]:
    """Parse comma/semicolon separated Discord IDs; ignore malformed entries."""
    result: set[int] = set()
    for item in (raw_value or "").replace(";", ",").split(","):
        value = item.strip()
        if value.isdecimal():
            parsed = int(value)
            if parsed > 0:
                result.add(parsed)
    return result


ENV_IGNORED_CHANNEL_IDS = _parse_id_set(os.getenv("AUTOMOD_IGNORED_CHANNEL_IDS"))
ENV_IGNORED_ROLE_IDS = _parse_id_set(os.getenv("AUTOMOD_IGNORED_ROLE_IDS"))


def is_ignored_member(role_ids) -> bool:
    """Return True when a member has a role explicitly exempted from AutoMod."""
    return any(
        str(role_id).isdecimal() and int(role_id) in ENV_IGNORED_ROLE_IDS
        for role_id in role_ids
    )


def is_ignored_channel(channel_id: int, channel_name: str | None) -> bool:
    name = (channel_name or "").casefold()
    return channel_id in (IGNORED_CHANNEL_IDS | ENV_IGNORED_CHANNEL_IDS) or any(
        excluded.casefold() in name for excluded in IGNORED_CHANNEL_NAMES if excluded
    )


def spam_bucket_key(guild_id: int, user_id: int) -> tuple[int, int]:
    """Keep message-rate tracking isolated between Discord servers."""
    return guild_id, user_id


def domain_matches(host: str, domain: str) -> bool:
    """Match a hostname against a domain without accepting lookalike suffixes."""
    host = (host or "").casefold().rstrip(".")
    domain = (domain or "").casefold().strip().rstrip(".")
    # Значения с путями не являются доменами, поэтому не должны совпадать с этим фильтром.
    if not host or not domain or "/" in domain:
        return False
    return host == domain or host.endswith("." + domain)


def is_allowed_domain(host: str, allowed_domains) -> bool:
    """Return whether a URL host belongs to an explicitly trusted domain."""
    return any(domain_matches(host, domain) for domain in allowed_domains)


def is_scam_domain(host: str, scam_domains) -> bool:
    """Return whether a URL host matches a blocked domain entry."""
    return any(domain_matches(host, domain) for domain in scam_domains)


def is_gif_url(url: str) -> bool:
    """Allow direct GIF media files regardless of their hosting domain."""
    try:
        return (urlsplit(url).path or "").casefold().endswith(".gif")
    except ValueError:
        return False

# ---------------------- ПУТИ К ФАЙЛАМ (опционально) ----------------------
WORDS_FILE = os.path.join(os.path.dirname(__file__), "..", "words.txt")
DATA_WORDS_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "words.txt")
ALLOWED_WORDS_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "allowed_words.txt")
SCAM_DOMAINS_FILE = os.path.join(os.path.dirname(__file__), "..", "scam_domains.txt")
POLITICS_WORDS_FILE = os.path.join(os.path.dirname(__file__), "..", "politics_words.txt")

# ---------------------- ВСТРОЕННЫЕ СПИСКИ (максимальное покрытие) ----------------------

# 1. ЗАПРЕЩЁННЫЕ СЛОВА (мат, оскорбления, дискриминация)
BUILTIN_BAD_WORDS = [
    "бзд", "бля", "елд", "говн", "жоп", "муд", "перд", "пизд", "хуй", "шлюх", "хер", "манд", "гонд",
    "еб", "мудак", "тварь", "сук", "бляд", "блуд", "бздюх", "дроч", "ебал", "ебен", "еби", "ебн",
    "ебт", "ебич", "ебуч", "заеб", "изъеб", "наеб", "объеб", "оеб", "отъеб", "перееб", "подъеб",
    "поеб", "приеб", "проеб", "разъеб", "съеб", "уеб", "хуев", "хуин", "хуйл", "хуйн", "хуйс",
    "хуйц", "хуйч", "хуйш", "хуяк", "хуяр", "хуяс", "хуят", "пиздобол", "пиздюк", "пиздяк",
    "пиздярин", "пиздятина", "пиздячий", "блядво", "блядеха", "блядина", "блядист", "блядище",
    "блядки", "блядов", "блядский", "блядство", "блядствовать", "блядун", "блядюга", "блядюра",
    "блядюшка", "блядюшник", "дурак", "идиот", "тупой", "тупица", "дебил", "урод", "козёл", "сволочь",
    "мерзавец", "неадекват", "псих", "чокнутый", "шизоид", "шизофреник", "олигофрен", "даун",
    "имбицил", "кретин", "балбес", "болван", "дуралей", "недоумок", "придурок", "обалдуй", "олух",
    "простофиля", "растяпа", "рохля", "тюфяк", "флегма", "хам", "нахал", "грубиян", "невежа", "неуч",
    "бездарь", "посредственность", "ничтожество", "фашист", "фашизм", "расист", "расизм", "нацист",
    "нацизм", "гомофоб", "гомофобия", "ксенофоб", "ксенофобия", "черножопый", "чернозадый", "жид",
    "жидов", "хохол", "хохлы", "москаль", "москали", "чурка", "чурки", "узкоглазый", "узкоглазые",
    "гомик", "гомосек", "гомосексуалист", "лесби", "лесбиянка", "педераст", "пидор", "пидорас",
    "мудила", "мудак", "мудачьё"
]

# 2. ФИШИНГОВЫЕ И СОКРАЩЁННЫЕ ДОМЕНЫ (100+)
BUILTIN_SCAM_DOMAINS = [
    "bit.ly", "goo.gl", "tinyurl.com", "clck.ru", "is.gd", "rb.gy", "cutt.ly", "t.co",
    "gg.gg", "v.gd", "u.to", "x.co", "shorturl.at", "ow.ly", "buff.ly", "adf.ly",
    "shorte.st", "bitly.com", "tiny.cc", "url4short.com", "dis.gd", "soo.gd",
    "qr.ae", "s.id", "n9.cl", "vurl.com", "shink.in", "j.mp", "su.pr", "wp.me", "bit.do",
    "1link.in", "lnkd.in", "db.tt", "tny.im", "bc.vc", "chilp.it", "cli.gs", "cur.lv",
    "digg.com/u", "fb.me", "fd.cm", "fur.ly", "gizmo.do", "hackurls.com", "href.li",
    "huff.to", "iki.sh", "kl.am", "kutt.it", "link.tl", "lru.jp", "maper.info",
    "merky.de", "minilien.com", "moourl.com", "msft.social", "mzl.la", "n.pr",
    "nanourl.com", "not.my", "novel.li", "nowlinks.net", "o-x.fr", "om.ly",
    "on.cnn.com", "on.mktw.net", "onforb.es", "ow.gy", "p.pw", "p.tl", "pare.link",
    "pep.si", "pixly.net", "plista.com", "po.st", "post.ly", "pp.gg",
    "prettylinkpro.com", "q.gs", "qps.ru", "qr.net", "qu.tc", "qxp.ru", "r.spr.ly",
    "read.bi", "redir.ec", "ref.so", "redirect.is", "reg.vg", "reut.rs", "ri.ms",
    "s.coop", "s.id", "s7y.us", "sa.si", "scrnch.me", "short.est", "short.ie",
    "short.to", "shortlink.co.uk", "shorturl.com", "shout.to", "shrinkify.com",
    "shrinkster.com", "shrtco.de", "sina.lt", "skinn.it", "sl.ink", "slnk.eu",
    "smf.is", "sn.im", "snipr.com", "snipurl.com", "snurl.com", "sp2.ro", "spot.lt",
    "sq.co", "srnk.net", "srs.li", "surl.com.au", "t2mio.com", "ta.gd", "tagmast.er",
    "tcrn.ch", "telegra.ph", "theinventory.com", "tidd.ly", "tiny.pl",
    "tinyarrows.com", "tl.gd", "tny.com", "togoto.us", "toi.sg", "tr.im", "trk.li",
    "tru.io", "tsa.me", "tw.gs", "twirl.at", "twit.ac", "twit.la", "twurl.nl", "u.bb",
    "u.ikscp.com", "u.nu", "u.to", "u6e.de", "ub0.cc", "ucam.me", "ucr.li", "ug.to",
    "un.ly", "v.gd", "valv.es", "vaza.me", "vbly.com", "viralurl.com", "vox.com",
    "waa.ai", "wapo.st", "wbs.im", "wepr.ovh", "www.yourls.org", "x.co", "x.pr", "xm.si",
    "xs.ax", "y.ahoo.it", "yfrog.com", "yhoo.it", "zip.net", "zpr.io", "zy.ly",
    "discord.gift", "discordapp.com/gift",
    "free-nitro", "nitro-gift", "discord-nitro", "steam-gift"
]

# 3. ПОЛИТИЧЕСКИЕ И РЕЛИГИОЗНЫЕ ТЕМЫ
BUILTIN_POLITICS_WORDS = [
    "путин", "навальный", "зеленский", "коммунизм", "капитализм",
    "социализм", "ислам", "христианство", "буддизм", "религия",
    "политика", "нацизм", "фашизм", "расизм", "ксенофобия",
    "гомофобия", "трансфобия", "секта", "церковь", "идеология",
    "коммунист", "капиталист", "социалист", "анархист", "монархист",
    "либерал", "консерватор", "националист", "патриот", "космополит"
]

# 4. NSFW И ВЗРОСЛЫЙ КОНТЕНТ
BUILTIN_NSFW_WORDS = [
    "порно", "порн", "секс", "эротика", "фетиш", "фетишизм", "голый", "обнажённый",
    "инцест", "педофилия", "педофил", "зоофилия", "зоофил", "некрофилия", "некрофил",
    "содомия", "извращение", "извращенец", "разврат", "развратный", "пошлость",
    "пошлый", "непристойность", "непристойный", "вульгарный",
    "18+", "nsfw", "porn", "xxx", "adult", "hentai", "ecchi", "yuri", "yaoi"
]

# 5. ЖЕСТОКОСТЬ И НАСИЛИЕ
BUILTIN_VIOLENCE_WORDS = [
    "насилие", "насиловать", "изнасилование", "жестокость", "жестокий", "садизм",
    "садист", "мазохизм", "мазохист", "самоубийство", "суицид", "суицидальный",
    "смерть", "убить", "убийство", "убийца", "убивать", "киллер", "маньяк",
    "зоофилия", "зоофил", "педофилия", "педофил", "некрофилия", "некрофил",
    "кровь", "кровопролитие", "расчленёнка", "расчленение", "пытки", "пытать",
    "издевательство", "издеваться", "глумиться"
]

# 6. НЕЗАКОННАЯ ДЕЯТЕЛЬНОСТЬ
BUILTIN_ILLEGAL_WORDS = [
    "пират", "пиратство", "пиратка", "взлом", "взломать", "хак", "хаки", "хакинг",
    "фишинг", "фишеры", "вирус", "вирусы", "вредонос", "вредоносный", "троян",
    "читы", "чит", "читер", "читеры", "читерство", "читерский", "кряк", "крякнутый", "кейген", "взломанная",
    "воровство", "кража", "скам", "мошенничество", "мошенник", "махинация",
    "финансовая пирамида", "лохотрон", "развод", "кидалово", "фрод"
]

# 7. ЛИЧНЫЕ ДАННЫЕ (шаблоны)
PHONE_PATTERN = re.compile(r'\b(?:\+7|8)?[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}\b')
EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b')

# ---------------------- ЗАГРУЗКА ИЗ ФАЙЛОВ (если есть) ----------------------

def _load_words(path: str, builtins: list[str], fallback_path: str | None = None) -> list[str]:
    """Merge custom entries with built-ins; a missing optional file must not disable defaults."""
    entries = list(builtins)
    candidates = [path]
    if fallback_path:
        candidates.append(fallback_path)
    for candidate in candidates:
        if not os.path.isfile(candidate):
            continue
        try:
            with open(candidate, "r", encoding="utf-8") as f:
                entries.extend(
                    line.strip().lower()
                    for line in f
                    if line.strip() and not line.lstrip().startswith("#")
                )
            break
        except OSError:
            # Встроенные списки остаются активными, даже если дополнительный файл не удалось прочитать.
            continue
    return list(dict.fromkeys(entries))


def load_bad_words():
    return _load_words(WORDS_FILE, BUILTIN_BAD_WORDS, DATA_WORDS_FILE)


def load_scam_domains():
    return _load_words(SCAM_DOMAINS_FILE, BUILTIN_SCAM_DOMAINS)


def load_politics_words():
    return _load_words(POLITICS_WORDS_FILE, BUILTIN_POLITICS_WORDS)

def normalize_for_filter(value: str) -> str:
    return unicodedata.normalize('NFKC', value).casefold().replace('ё', 'е')

def matches_blocked_term(content: str, term: str) -> bool:
    term = normalize_for_filter(term.strip())
    if not term:
        return False
    return re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', normalize_for_filter(content), flags=re.UNICODE) is not None

# ---------------------- НАСТРОЙКИ ФИЛЬТРОВ ----------------------
MAX_CAPS_PERCENT = 70
MAX_REPEAT_CHARS = 10
MAX_REPEAT_WORDS = 5
MAX_MENTIONS = 5
MAX_EMOJIS = 10
MAX_ZALGO_CHARS = 3
MESSAGE_SPAM_LIMIT = 5
SPAM_WINDOW = 5

# ---------------------- ОСНОВНОЙ КОГ ----------------------
class AutoMod(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bad_words = load_bad_words()
        self.scam_domains = load_scam_domains()
        self.politics_words = load_politics_words()
        self.allowed_words = {normalize_for_filter(word) for word in _load_words(ALLOWED_WORDS_FILE, [])}
        self.user_messages = defaultdict(list)
        self.allowlist_domains = [
            "youtube.com", "youtu.be", "discord.com", "discord.gg",
            # Официальные домены Discord для медиафайлов, вложений и встроенных изображений.
            "cdn.discordapp.com", "media.discordapp.net", "images-ext-1.discordapp.net",
            # Популярные сервисы с GIF-анимациями.
            "tenor.com", "giphy.com", "klipy.com",
            "github.com", "gitlab.com", "stackoverflow.com",
            "wikipedia.org", "ru.wikipedia.org", "google.com"
        ]

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        bot_member = message.guild.me
        if bot_member is None or not message.channel.permissions_for(bot_member).manage_messages:
            return

        # ===== ИГНОРИРУЕМ УКАЗАННЫЕ КАНАЛЫ =====
        if is_ignored_channel(message.channel.id, getattr(message.channel, "name", None)):
            return
        if is_ignored_member(role.id for role in getattr(message.author, "roles", ())):
            return

        content = message.content
        if not content:
            return

        violation = None
        rule_name = None
        rule_number = None
        lowered = content.lower()

        # ---------- 1. ПОЛИТИКА, РЕЛИГИЯ, ИДЕОЛОГИИ (1.4) ----------
        for word in self.politics_words:
            if normalize_for_filter(word) not in self.allowed_words and matches_blocked_term(lowered, word):
                violation = f"Запрещённая тема: {word}"
                rule_name = "📜 Правило 1.4: Политика, религия и идеологии запрещены"
                rule_number = "1.4"
                break

        # ---------- 2. NSFW (2.1) ----------
        if not violation:
            for word in BUILTIN_NSFW_WORDS:
                if word not in self.allowed_words and matches_blocked_term(lowered, word):
                    violation = f"NSFW контент: {word}"
                    rule_name = "📜 Правило 2.1: Сервер полностью SFW"
                    rule_number = "2.1"
                    break

        # ---------- 3. СПАМ И ФЛУД (2.2) ----------
        if not violation:
            # Повтор символов
            for i in range(len(content) - MAX_REPEAT_CHARS):
                seq = content[i:i+MAX_REPEAT_CHARS+1]
                if len(set(seq)) == 1:
                    violation = f"Повтор символа '{seq[0]}' более {MAX_REPEAT_CHARS} раз"
                    rule_name = "📜 Правило 2.2: Спам, флуд и оффтоп запрещены"
                    rule_number = "2.2"
                    break
            # Повтор слов
            if not violation:
                words = content.split()
                for i in range(len(words) - MAX_REPEAT_WORDS + 1):
                    if len(set(words[i:i+MAX_REPEAT_WORDS])) == 1:
                        violation = f"Повтор слова '{words[i]}' более {MAX_REPEAT_WORDS} раз"
                        rule_name = "📜 Правило 2.2: Спам, флуд и оффтоп запрещены"
                        rule_number = "2.2"
                        break
            # Частые сообщения (спам по времени)
            if not violation:
                now = time.time()
                bucket = spam_bucket_key(message.guild.id, message.author.id)
                self.user_messages[bucket].append(now)
                self.user_messages[bucket] = [
                    timestamp for timestamp in self.user_messages[bucket]
                    if now - timestamp < SPAM_WINDOW
                ]
                if len(self.user_messages[bucket]) > MESSAGE_SPAM_LIMIT:
                    violation = f"Спам ({len(self.user_messages[bucket])} сообщений за {SPAM_WINDOW} сек)"
                    rule_name = "📜 Правило 2.2: Спам, флуд и оффтоп запрещены"
                    rule_number = "2.2"

        # ---------- 4. ЛИЧНЫЕ ДАННЫЕ (2.4) ----------
        if not violation:
            if PHONE_PATTERN.search(content) or EMAIL_PATTERN.search(content):
                violation = "Распространение личных данных"
                rule_name = "📜 Правило 2.4: Запрещено распространять личные данные других людей"
                rule_number = "2.4"

        # ---------- 5. РЕКЛАМА (2.5) ----------
        if not violation:
            ad_pattern = re.compile(r'(?i)(?:\bреклама\b|\bпромо\b|\bсамопиар\b|discord\.gg/|discord\.com/invite/)')
            if ad_pattern.search(content) and len(content) < 100:
                violation = "Реклама или само-промо"
                rule_name = "📜 Правило 2.5: Реклама и само-промо запрещены без разрешения"
                rule_number = "2.5"

        # ---------- 6. НЕЗАКОННАЯ ДЕЯТЕЛЬНОСТЬ (4.1) ----------
        if not violation:
            for word in BUILTIN_ILLEGAL_WORDS:
                if word not in self.allowed_words and matches_blocked_term(lowered, word):
                    violation = f"Обсуждение незаконной деятельности: {word}"
                    rule_name = "📜 Правило 4.1: Запрещена любая незаконная деятельность"
                    rule_number = "4.1"
                    break

        # ---------- 7. ССЫЛКИ (4.4) ----------
        if not violation:
            urls = re.findall(r'https?://[^\s<>]+', content, flags=re.IGNORECASE)
            for url in urls:
                try:
                    host = urlsplit(url.rstrip('.,!?)]}')).hostname
                    host = host.casefold().rstrip('.') if host else None
                except ValueError:
                    host = None
                if not host:
                    violation = 'Некорректная ссылка'
                elif is_scam_domain(host, self.scam_domains):
                    violation = f'Сокращённая или подозрительная ссылка: {host}'
                elif is_gif_url(url):
                    # Прямые GIF-файлы разрешены с любых доменов, но подозрительные домены по-прежнему блокируются выше.
                    continue
                elif not is_allowed_domain(host, self.allowlist_domains):
                    violation = f'Ссылка с неразрешённого домена: {host}'
                if violation:
                    rule_name = '📜 Правило 4.4: Ссылки разрешены только с разрешения администрации'
                    rule_number = '4.4'
                    break

        # ---------- 8. ОСКОРБЛЕНИЯ (1.1) ----------
        if not violation:
            for word in self.bad_words:
                if word not in self.allowed_words and matches_blocked_term(lowered, word):
                    violation = f"Оскорбление: {word}"
                    rule_name = "📜 Правило 1.1: Относись с уважением к каждому"
                    rule_number = "1.1"
                    break

        # ---------- 9. ДИСКРИМИНАЦИЯ (1.10) ----------
        if not violation:
            discrimination_words = ["фашист", "расист", "нацист", "гомофоб", "ксенофоб", 
                                   "черножоп", "жид", "хохол", "москаль", "чурка", "узкоглазый"]
            for word in discrimination_words:
                if word not in self.allowed_words and matches_blocked_term(lowered, word):
                    violation = f"Дискриминационное высказывание: {word}"
                    rule_name = "📜 Правило 1.10: Запрещены проявления фашизма, расизма, ксенофобии и любой дискриминации"
                    rule_number = "1.10"
                    break

        # ---------- 10. ЖЕСТОКОСТЬ/НАСИЛИЕ (1.7) ----------
        if not violation:
            for word in BUILTIN_VIOLENCE_WORDS:
                if word not in self.allowed_words and matches_blocked_term(lowered, word):
                    violation = f"Романтизация жестокости/насилия: {word}"
                    rule_name = "📜 Правило 1.7: Запрещена романтизация жестокости, насилия, само-харма и зоофилии"
                    rule_number = "1.7"
                    break

        # ---------- 11. КАПС ----------
        if not violation and len(content) > 10:
            caps_count = sum(1 for c in content if c.isupper())
            caps_percent = caps_count / len(content) * 100
            if caps_percent > MAX_CAPS_PERCENT:
                violation = f"Капс ({caps_percent:.0f}% заглавных)"
                rule_name = "📜 Правило 1.1: Относись с уважением к каждому"
                rule_number = "1.1"

        # ---------- 12. ЭМОДЗИ ----------
        if not violation:
            emoji_pattern = re.compile(r'<a?:\w+:\d+>|[^\w\s]')
            emojis = emoji_pattern.findall(content)
            if len(emojis) > MAX_EMOJIS:
                violation = f"Слишком много эмодзи/смайликов ({len(emojis)})"
                rule_name = "📜 Правило 2.3: Контент публикуйте строго по тематике каналов"
                rule_number = "2.3"

        # ---------- 13. УПОМИНАНИЯ ----------
        if not violation and len(message.mentions) > MAX_MENTIONS:
            violation = f"Массовое упоминание ({len(message.mentions)} упоминаний)"
            rule_name = "📜 Правило 2.2: Спам, флуд и оффтоп запрещены"
            rule_number = "2.2"

        # ---------- 14. ZALGO ----------
        if not violation:
            zalgo_pattern = re.compile(r'[\u0300-\u036f\u0488-\u0489]')
            zalgo_chars = zalgo_pattern.findall(content)
            if len(zalgo_chars) > MAX_ZALGO_CHARS:
                violation = f"Чрезмерное использование Zalgo-символов ({len(zalgo_chars)})"
                rule_name = "📜 Правило 2.3: Не используйте странные символы"
                rule_number = "2.3"

        # ---------- 15. ПИНГ АДМИНИСТРАЦИИ (6.3) ----------
        if not violation:
            admin_roles = ['Хвостик порядка', 'Старший хвостик', 'Младшая лапка', 'Старшая лапка', 'Главная лапка']
            for role in message.role_mentions:
                if role.name in admin_roles:
                    violation = f"Пинг администрации (@{role.name}) без причины"
                    rule_name = "📜 Правило 6.3: Не пингуйте администрацию без веской причины"
                    rule_number = "6.3"
                    break

        # ---------- ВЫНОСИМ ВАРН ----------
        if violation:
            try:
                await message.delete()
            except:
                pass

            panel = discord.ui.LayoutView(timeout=30)
            container = discord.ui.Container(
                discord.ui.TextDisplay(
                    f"{message.author.mention} ⚠️ **Нарушение правил!**\n"
                    f"📋 **{rule_name}**\n"
                    f"❌ {violation}\n"
                    f"🔔 Вам выдано предупреждение. Администрация рассмотрит наказание."
                ),
                accent_colour=discord.Colour.orange(),
            )
            panel.add_item(container)
            await message.channel.send(view=panel, delete_after=10)

            warns_cog = self.bot.get_cog("Warns")
            send_warn = getattr(warns_cog, "send_warn_to_mod_channel", None) if warns_cog else None
            if send_warn:
                await send_warn(
                    user_id=message.author.id,
                    reason=f"{rule_number} - {violation}",
                    rule_name=rule_name,
                    message_link=message.jump_url
                )

async def setup(bot: commands.Bot):
    await bot.add_cog(AutoMod(bot))