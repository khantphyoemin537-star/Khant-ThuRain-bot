# ============================================================
# 🏛️  BOD MANAGER v2  —  main.py (standalone)
# ============================================================
# ✅ Multi-group      : works in every group it is added to (per-group settings in MongoDB)
# ✅ Premium emoji    : every message AND every inline button uses the premium-emoji registry
# ✅ Inline buttons   : /settings panel, help menu, action buttons, report buttons
# ✅ Welcome (photo)  : member / bot joins -> profile photo + premium-emoji caption + "Start bot" button
# ✅ DM intro         : /start in DM explains everything in Burmese with inline buttons
# ✅ AFK              : works for EVERY group owner (not only the bot owner), saved in MongoDB
# ✅ Manager tools    : /lock /unlock /slowmode /approve /filter /ping, Clean Service, and / . , ! command prefixes (Burmese + English words)
# ✅ Strict media guard: /strictmedia on|off (bot owner only, per group) deletes photos/videos/stickers/GIFs/files incl. admins' (voice, bots, via-bot, bot owner exempt)
# ✅ Sticker/GIF guard: /delsg (owner) deletes every sticker & GIF except via-inline-bot ones; /allow /unallow /allowed = exceptions
# ✅ Runtime emoji    : /emojiid, /setemoji, /emojis  (no code edits needed to add emoji IDs)
#
# Requires : Python 3.10+  |  telethon  |  motor
# Env vars : API_ID, API_HASH, BOT_TOKEN, MONGO_URI            (required)
#            OWNER_ID, OWNER_USERNAME, OFFICIAL_GROUP_ID, PORT (optional)
#
# Premium emoji / button icons only render when the bot OWNER account has
# Telegram Premium. Without it, the fallback emoji is shown instead.
# ============================================================

import os
import re
import json
import time as _tm
import asyncio
import traceback
import unicodedata
import urllib.request
import urllib.error
from collections import defaultdict, deque
from datetime import datetime, timezone
from html import escape as esc, unescape as _unesc

from telethon import TelegramClient, events
from telethon.tl.functions.channels import (
    EditBannedRequest, GetParticipantsRequest, EditAdminRequest, ToggleSlowModeRequest,
)
from telethon.tl.functions.messages import UpdatePinnedMessageRequest, EditChatDefaultBannedRightsRequest
from telethon.tl.types import (
    ChatBannedRights, ChannelParticipantsAdmins, ChatAdminRights,
    MessageEntityUrl, MessageEntityTextUrl, MessageEntityMention,
    ChannelParticipantCreator, ChatParticipantCreator, MessageEntityCustomEmoji,
)
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ReturnDocument


# ============================================================
# ⚙️  CONFIG  (secrets come from environment variables only)
# ============================================================
def _req(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise SystemExit(f"❌ Missing required environment variable: {name}")
    return v

API_ID    = int(_req("API_ID"))
API_HASH  = _req("API_HASH")
BOT_TOKEN = _req("BOT_TOKEN")
MONGO_URI = _req("MONGO_URI")

# ============================================================
# 🌐  DATA CENTER  (used ONLY to authorize a brand-new session)
# ============================================================
# Default DC5. Override with Render env vars if needed. An already-authorized session is never modified.
AUTH_DC_ID   = int(os.environ.get("AUTH_DC_ID", "5"))
AUTH_DC_IP   = os.environ.get("AUTH_DC_IP", "91.108.56.130").strip()
AUTH_DC_PORT = int(os.environ.get("AUTH_DC_PORT", "443"))

OWNER_ID          = int(os.environ.get("OWNER_ID", "6015356597"))
OWNER_USERNAME    = os.environ.get("OWNER_USERNAME", "Hello_Im_DexterMorgan")
OFFICIAL_GROUP_ID = int(os.environ.get("OFFICIAL_GROUP_ID", "-1004478099253"))

MUTE_DAILY_LIMIT        = 30
KICK_BAN_SECONDS        = 60
ADMIN_CACHE_TTL         = 120
WELCOME_DEFAULT         = True       # welcome is ON in every group by default (/welcome off to disable)
DEFAULT_WARN_LIMIT      = 3
REPORT_COOLDOWN_SECONDS = 3 * 60 * 60
REPORT_REMINDER_SECONDS = 3 * 60 * 60
AFK_REPLY_COOLDOWN      = 60
BADWORD_WINDOW_SECONDS  = 5 * 60
BADWORD_MUTE_DURATION   = 60 * 60
FLOOD_MESSAGES          = 4         # messages ...
FLOOD_WINDOW            = 6         # ... within this many seconds => flood
FLOOD_MUTE_SECONDS      = 0          # 0 = permanent until an admin unmutes (or set e.g. 3600 for 1 hour)
WELCOME_CAPTION_MAX     = 1000       # photo captions are limited to 1024 characters
WELCOME_MAX_PER_EVENT   = 10         # welcome at most this many people per join event
OWNER_DISPLAY_NAME      = "Morgan"   # name shown in AFK replies for the bot owner
NOTICE_TTL              = 12         # short notices delete themselves
LINK_NOTICE_TTL         = 60         # "link removed" notice (carries the copy-able /mute line for admins)
PURGE_MAX               = 1000
ADMIN_PING_LIMIT        = 25
DELSG_EXEMPT_ADMINS     = False      # True -> admins may also send stickers/GIFs while /delsg is ON (False = only owner + /allow list)
DELSG_NOTICE           = False      # True -> post a short "sticker deleted" notice (with an owner "Allow" button); False = delete silently
DELSG_NOTICE_TTL        = 30         # "sticker deleted" notice lives this many seconds (carries the owner "Allow" button)
DELSG_USER_COOLDOWN     = 60         # at most one notice per member per this many seconds
DELSG_CHAT_COOLDOWN     = 8          # ... and one per group per this many seconds (raid protection)

# False -> a missing premium ID falls back to the normal emoji (recommended).
# True  -> missing premium IDs render nothing (the old "strict" rule).
STRICT_EMOJI = False


# ============================================================
# 🚫  BADWORDS (defaults — each group can add its own with /addword)
# ============================================================
BADWORDS = [
    'ဖာသယ်မ',
    'ဖာသည်မ',
    'ဖာသယ်မသား',
    'ဖာသည်မသား',
    'လီး',
    'မှန်းထု',
    'မှန်lshaး',
    'လိုး',
    'မအေလိုး',
    'ငါလိုးမသား',
]

BADWORD_SAFE_CONTEXTS = [
    'ရည်မှန်းချက်',
    'ရည်မှန်း',
    'ခန့်မှန်းချက်',
    'ခန့်မှန်း',
    'ခန့်မှန်းတွက်',
    'ခန့်မှန်းပြ',
    'မှန်းဆချက်',
    'မှန်းဆ',
    'မှန်းဆတွက်',
    'လီးလာ',
    'တစ်လီး',
    'နှစ်လီး',
    'သုံးလီး',
    'စာရင်းလီး',
    'လီးစား',
]
_BADWORD_SAFE_SORTED = sorted(BADWORD_SAFE_CONTEXTS, key=len, reverse=True)

# Burmese text triggers (copied verbatim from the original file)
MUTE_TRIGGERS   = [
    'မြုလိုက်',
    'မြုလိုက်ပါ',
    'mute',
    'mutethatgay',
]
UNMUTE_TRIGGERS = [
    'ပြန်ဖွင့်',
    'ပြန်ဖွင့်ပါ',
    'ပြန်ဖွင့်',
    'ပြန်ဖွင့်ပါ',
    'unmute',
]
TRG_LOCK   = ('စာပိတ်',)
TRG_UNLOCK = ('စာဖွင့်',)
TRG_BAN    = ('ဘန်း', 'ဘန်း ',)
TRG_KICK   = ('ကစ်', 'ကစ် ',)
TRG_TRACK  = 'ဖျက်မယ်'

AFK_MM_MSG = ("{name} လောလောဆယ် AFK ဖြစ်နေပါတယ်။\n\n"
              "ပြောစရာရှိတာ ချန်ထားခဲ့ပါ။ Online ပြန်တက်လာရင် Reply ပြန်ပေးပါလိမ့်မယ်။")
# ============================================================
# 🔧  PYTHON 3.14+ EVENT LOOP
# ============================================================
try:
    _loop = asyncio.get_running_loop()
except RuntimeError:
    _loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_loop)


# ============================================================
# ✨  PREMIUM EMOJI REGISTRY
# ============================================================
# Fallback (normal) emoji for every key. Keys are what the code uses: pe("crown").
EMOJI_FALLBACK = {
    # --- IDs already known ---
    "mute": "🔇", "unmute": "🔊", "warn": "⚠️", "ban": "🚫", "kick": "👢", "lock": "🔒",
    "unlock": "🔓", "check": "✅", "cross": "❌", "clock": "⏳", "alert": "🚨", "pin": "📌",
    "delete": "🗑️", "fire": "🔥", "eyes": "👀", "target": "🎯", "stats": "📊", "info": "ℹ️",
    "id": "🆔", "admin": "👥", "book": "📖", "link": "🔗", "afk": "📴", "online": "🟢",
    "offline": "🔴", "sleep": "😴",
    # --- slots that had no ID in the old file ---
    "bot": "🤖", "shield": "🛡️", "crown": "👑", "star": "⭐", "sparkle": "✨", "party": "🎉",
    "heart": "❤️", "wave": "👋", "trophy": "🏆", "key": "🔑", "gear": "⚙️", "rocket": "🚀",
    "ghost": "👻",
    # --- new slots (fill them with /setemoji) ---
    "home": "🏛️", "user": "👤", "back": "⬅️", "close": "✖️", "plus": "➕", "minus": "➖",
    "bolt": "⚡", "bell": "🔔", "pencil": "📝", "broom": "🧹", "mailbox": "📭", "globe": "🌐",
    "chat": "💬", "refresh": "🔄", "list": "📋", "tools": "🧰", "human": "🧑",
}

# Keys that reuse another key's premium emoji until you give them their own.
EMOJI_ALIAS = {
    "on": "check", "off": "cross", "ok": "check", "rules": "book", "report": "alert",
    "users": "admin", "trash": "delete", "time": "clock", "danger": "alert", "hammer": "ban",
}

# Premium custom-emoji IDs (copied from the original file).
PREMIUM_EMOJI: dict = {k: None for k in EMOJI_FALLBACK}
PREMIUM_EMOJI.update({
    "mute": 6039505337151655702,
    "unmute": 6039454987250044861,
    "warn": 5461098492216752942,
    "ban": 5368562433981947135,
    "kick": 6177127866115822461,
    "lock": 6037249452824072506,
    "unlock": 6037496202990194718,
    "check": 5305670334513427489,
    "cross": 5447544503143504937,
    "clock": 5215327832040811010,
    "alert": 5212969852045634932,
    "pin": 5422357698228290320,
    "delete": 6039522349517115015,
    "fire": 5402406965252989103,
    "eyes": 5350732341109081597,
    "target": 6032949275732742941,
    "stats": 5231200819986047254,
    "info": 5456309534962234647,
    "id": 5465465194056525619,
    "admin": 5373110220232870002,
    "book": 6181489083282363892,
    "link": 6240200624793720535,
    "afk": 5449875850046481967,
    "online": 5217449524410199951,
    "offline": 5444965061749644170,
    "sleep": 5462990652943904884,
})
BUILTIN_EMOJI = dict(PREMIUM_EMOJI)       # used by /resetemoji


def _resolve(key: str):
    k = EMOJI_ALIAS.get(key, key)
    return k, PREMIUM_EMOJI.get(k), EMOJI_FALLBACK.get(k, "")

def pe(key: str, fallback: str = "") -> str:
    """Premium emoji as an HTML <tg-emoji> tag (Bot API HTML)."""
    k, pid, fb = _resolve(key)
    fb = fb or fallback or "▫️"
    if pid:
        return f'<tg-emoji emoji-id="{pid}">{fb}</tg-emoji>'
    return "" if STRICT_EMOJI else fb

def head(key: str, title: str) -> str:
    """Standard message heading: premium emoji + bold title."""
    return f"{pe(key)} <b>{title}</b>".strip()

_TGEMOJI_RE = re.compile(r'<tg-emoji emoji-id="\d+">(.*?)</tg-emoji>', re.S)
def _plain_emoji(text: str) -> str:
    return _TGEMOJI_RE.sub(r"\1", text)

def _to_plain(text: str) -> str:
    return _unesc(re.sub(r"</?[a-zA-Z][^>]*>", "", text))


# ============================================================
# 🌐  BOT API CLIENT  (native <tg-emoji>, button icons & styles)
# ============================================================
API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/"
_bg_tasks: set = set()

def spawn(coro):
    t = asyncio.get_running_loop().create_task(coro)
    _bg_tasks.add(t)
    t.add_done_callback(_bg_tasks.discard)
    return t

def _encode_multipart(fields: dict, file: tuple):
    """Build a multipart/form-data body (needed to upload a photo through the Bot API)."""
    boundary = "----bodmanager" + os.urandom(12).hex()
    field, filename, content, mime = file
    chunks = []
    for k, v in fields.items():
        if isinstance(v, bool):
            v = "true" if v else "false"
        elif isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False)
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8"))
    chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                  f"Content-Type: {mime}\r\n\r\n".encode("utf-8") + content + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"

def _api_sync(method: str, payload: dict, file: tuple | None = None) -> dict:
    if file:
        data, ctype = _encode_multipart(payload, file)
    else:
        data, ctype = json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json"
    req = urllib.request.Request(API_URL + method, data=data, headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=40 if file else 25) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:
            return {"ok": False, "description": f"HTTP {e.code}"}
    except Exception as e:
        return {"ok": False, "description": type(e).__name__}

async def api(method: str, _file: tuple | None = None, **payload) -> dict:
    """Call a Bot API method. _file = (field, filename, bytes, mime) switches to a multipart upload."""
    payload = {k: v for k, v in payload.items() if v is not None}
    res: dict = {}
    for attempt in range(2):
        res = await asyncio.to_thread(_api_sync, method, payload, _file)
        if res.get("ok"):
            return res
        wait = (res.get("parameters") or {}).get("retry_after")
        if wait and attempt == 0:
            await asyncio.sleep(min(int(wait), 30))
            continue
        break
    desc = res.get("description", "")
    if "not modified" not in desc.lower():
        print(f"⚠️ Bot API {method}: {desc}")
    return res


# ---------- inline keyboard helpers ----------
def btn(text: str, data: str | None = None, *, url: str | None = None,
        icon: str | None = None, style: str | None = None) -> dict:
    """One inline button. icon = premium-emoji key, style = primary|success|danger."""
    b: dict = {"text": text}
    if icon:
        _, pid, fb = _resolve(icon)
        if pid:
            b["icon_custom_emoji_id"] = str(pid)
            b["_fb"] = fb
        elif not STRICT_EMOJI and fb:
            b["text"] = f"{fb} {text}"
    if style:
        b["style"] = style
    if url:
        b["url"] = url
    else:
        assert data and len(data.encode()) <= 64, f"bad callback data: {data!r}"
        b["callback_data"] = data
    return b

def _finalize_kb(kb, strip: bool = False):
    out = []
    for row in kb:
        r = []
        for b in row:
            b = dict(b)
            fb = b.pop("_fb", None)
            if strip:
                if b.pop("icon_custom_emoji_id", None) and fb and not STRICT_EMOJI:
                    b["text"] = f"{fb} {b['text']}"
                b.pop("style", None)
            r.append(b)
        out.append(r)
    return out

_FATAL = ("chat not found", "forbidden", "kicked", "blocked", "not enough rights", "no rights",
          "administrator rights", "deactivated", "need to be", "have no rights", "not found")

async def _attempt(method: str, base: dict, text: str, kb, text_key: str = "text", file: tuple | None = None):
    """Try the rich version first, then degrade (no icons -> no custom emoji -> plain text).
    text_key = "text" for sendMessage/editMessageText, "caption" for sendPhoto."""
    first_kb = _finalize_kb(kb) if kb else kb          # kb == [] means "remove buttons"
    variants = [(text, first_kb, "HTML")]
    if kb:
        stripped = _finalize_kb(kb, strip=True)
        if stripped != first_kb:
            variants.append((text, stripped, "HTML"))
    t2 = _plain_emoji(text)
    if t2 != text:
        variants.append((t2, variants[-1][1], "HTML"))
    variants.append((_to_plain(t2), variants[-1][1], None))
    res: dict = {}
    for t, k, pm in variants:
        payload = {**base, text_key: t, "parse_mode": pm}
        if k is not None:
            payload["reply_markup"] = {"inline_keyboard": k}
        res = await api(method, _file=file, **payload)
        if res.get("ok"):
            return res
        d = (res.get("description") or "").lower()
        if "not modified" in d or any(f in d for f in _FATAL):
            break
    return res

async def tg_send(chat_id, text: str, kb=None, reply_to: int | None = None,
                  ttl: int | None = None, silent: bool = False):
    base = {"chat_id": chat_id, "link_preview_options": {"is_disabled": True},
            "disable_notification": True if silent else None}
    if reply_to:
        base["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    res = await _attempt("sendMessage", base, text[:4096], kb)
    msg = res.get("result") if res.get("ok") else None
    if msg and ttl:
        spawn(_delete_later(chat_id, msg["message_id"], ttl))
    return msg

async def tg_send_photo(chat_id, photo: bytes, caption: str, kb=None, reply_to: int | None = None,
                        ttl: int | None = None):
    """Send a photo (raw bytes) with an HTML caption (premium emoji kept) and optional inline buttons.
    Returns the message dict, or None if it failed (callers then fall back to plain text)."""
    base = {"chat_id": chat_id}
    if reply_to:
        base["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    res = await _attempt("sendPhoto", base, caption, kb, text_key="caption",
                         file=("photo", "profile.jpg", photo, "image/jpeg"))
    msg = res.get("result") if res.get("ok") else None
    if msg and ttl:
        spawn(_delete_later(chat_id, msg["message_id"], ttl))
    return msg

async def tg_edit(chat_id, message_id: int, text: str, kb=None):
    base = {"chat_id": chat_id, "message_id": message_id, "link_preview_options": {"is_disabled": True}}
    return await _attempt("editMessageText", base, text[:4096], kb if kb is not None else [])

async def tg_delete(chat_id, message_id: int):
    try:
        await api("deleteMessage", chat_id=chat_id, message_id=message_id)
    except Exception:
        pass

async def _delete_later(chat_id, message_id: int, delay: int):
    await asyncio.sleep(delay)
    await tg_delete(chat_id, message_id)

async def reply(event, text: str, kb=None, ttl: int | None = None):
    return await tg_send(event.chat_id, text, kb, reply_to=event.id, ttl=ttl)

async def notice(event, text: str, kb=None):
    """Short message that cleans itself up."""
    return await reply(event, text, kb, ttl=NOTICE_TTL)


# ============================================================
# 🧾  TEXT HELPERS  (+ Telegram entities -> HTML, keeps premium emoji)
# ============================================================
def make_mention(name: str, user_id: int) -> str:
    return f'<a href="tg://user?id={user_id}">{esc(name or "User")}</a>'

def code(text) -> str:
    return f"<code>{esc(str(text))}</code>"

def today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def clean_invisible(text: str) -> str:
    if not text:
        return ""
    try:
        return "".join(c for c in text if unicodedata.category(c) != "Cf")
    except Exception:
        return text

def norm_text(text: str) -> str:
    """Normalise for trigger matching: strip invisibles, unify Burmese asat/aukmyit order, collapse spaces."""
    t = clean_invisible(text or "").replace("\u103a\u1037", "\u1037\u103a")
    return " ".join(t.split()).lower()

def fmt_mute(seconds: int) -> str:
    """Duration for display; 0 (or anything Telegram treats as forever) = Permanent."""
    return "Permanent" if (not seconds or int(seconds) > MAX_MUTE_SECONDS) else fmt_secs(seconds)

def fmt_secs(seconds: int) -> str:
    seconds = int(seconds)
    h, m, s = seconds // 3600, (seconds % 3600) // 60, seconds % 60
    parts = []
    if h: parts.append(f"{h}h")
    if m: parts.append(f"{m}m")
    if s: parts.append(f"{s}s")
    return " ".join(parts) if parts else "0s"

MAX_MUTE_SECONDS = 366 * 86400      # Telegram treats a restriction longer than 366 days as permanent
_DUR_RE = re.compile(r"^(\d+)\s*([smhdw])$", re.I)
_DUR_MULT = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
def parse_duration(tok: str) -> int | None:
    m = _DUR_RE.match((tok or "").strip())
    if not m:
        return None
    secs = int(m.group(1)) * _DUR_MULT[m.group(2).lower()]
    return max(60, min(secs, 366 * 86400))

_ENT_TAGS = {
    "MessageEntityBold": ("<b>", "</b>"), "MessageEntityItalic": ("<i>", "</i>"),
    "MessageEntityUnderline": ("<u>", "</u>"), "MessageEntityStrike": ("<s>", "</s>"),
    "MessageEntityCode": ("<code>", "</code>"), "MessageEntityPre": ("<pre>", "</pre>"),
    "MessageEntitySpoiler": ("<tg-spoiler>", "</tg-spoiler>"),
    "MessageEntityBlockquote": ("<blockquote>", "</blockquote>"),
}

def _entity_tags(ent):
    name = type(ent).__name__
    if name == "MessageEntityBlockquote" and getattr(ent, "collapsed", False):
        return ("<blockquote expandable>", "</blockquote>")
    if name in _ENT_TAGS:
        return _ENT_TAGS[name]
    if name == "MessageEntityTextUrl":
        return (f'<a href="{esc(ent.url, quote=True)}">', "</a>")
    if name == "MessageEntityMentionName":
        return (f'<a href="tg://user?id={ent.user_id}">', "</a>")
    if name == "MessageEntityCustomEmoji":
        return (f'<tg-emoji emoji-id="{ent.document_id}">', "</tg-emoji>")
    return None

def entities_to_html(text: str, items) -> str:
    """items = [(offset_utf16, length_utf16, entity)] -> Bot API HTML (formatting + premium emoji kept)."""
    if not text:
        return ""
    u = text.encode("utf-16-le")
    total = len(u) // 2
    def sl(a, b):
        return esc(u[a * 2:b * 2].decode("utf-16-le", "ignore"))
    spans = []
    for off, ln, ent in items:
        tags = _entity_tags(ent)
        if tags and ln > 0 and off >= 0 and off + ln <= total:
            spans.append((off, off + ln, tags))
    spans.sort(key=lambda s: (s[0], -s[1]))
    out, stack, pos = [], [], 0
    def close_to(limit):
        nonlocal pos
        while stack and stack[-1][0] <= limit:
            end, cl = stack.pop()
            if end > pos:
                out.append(sl(pos, end))
                pos = end
            out.append(cl)
    for s, e, (op, cl) in spans:
        close_to(s)
        if s > pos:
            out.append(sl(pos, s))
            pos = s
        out.append(op)
        stack.append((e, cl))
    close_to(total)
    if pos < total:
        out.append(sl(pos, total))
    return "".join(out)

def message_html(message) -> str:
    items = [(e.offset, e.length, e) for e in (getattr(message, "entities", None) or [])]
    return entities_to_html(message.message or "", items).strip()

def html_from(message, start_py: int) -> str:
    """HTML of the message text from character `start_py` on (formatting + premium emoji preserved)."""
    raw = message.message or ""
    start16 = len(raw[:start_py].encode("utf-16-le")) // 2
    items = [(e.offset - start16, e.length, e) for e in (message.entities or []) if e.offset >= start16]
    return entities_to_html(raw[start_py:], items).strip()

def args_html(message) -> str:
    """HTML of everything after the command word (formatting + premium emoji preserved)."""
    raw = message.message or ""
    m = re.match(r"\s*\S+\s*", raw)
    return html_from(message, m.end() if m else len(raw))

async def rich_arg(event) -> str:
    """Formatted text from the command arguments, or from the replied message."""
    txt = args_html(event.message)
    if txt:
        return txt
    if event.is_reply:
        r = await event.get_reply_message()
        if r and (r.message or "").strip():
            return message_html(r)
    return ""

def render_template(tmpl: str, **kw) -> str:
    for k, v in kw.items():
        tmpl = tmpl.replace("{" + k + "}", str(v))
    return tmpl


# ============================================================
# 🗄️  DATABASE & CLIENT
# ============================================================
_mongo = AsyncIOMotorClient(MONGO_URI, io_loop=_loop)
db = _mongo["group_manager"]

tracked_bots_col    = db["tracked_bots"]
mute_daily_col      = db["mute_daily"]
warns_col           = db["warns"]
settings_col        = db["group_settings"]
report_cooldown_col = db["report_cooldown"]
emoji_col           = db["emoji_map"]
captcha_col         = db["captcha_pending"]   # legacy: only read once to free members left over from the old captcha
afk_col             = db["afk_users"]
approved_col        = db["approved_users"]
filters_col         = db["filters"]
sg_allowed_col      = db["sg_allowed_users"]   # /allow list for stickers & GIFs (per group)

bot = TelegramClient("manager_bot_session", API_ID, API_HASH, loop=_loop)
_my_id = None
_my_username = None

def configure_fresh_session_dc(client, dc_id: int = AUTH_DC_ID, dc_ip: str = AUTH_DC_IP, dc_port: int = AUTH_DC_PORT):
    """Point a FRESH session at the chosen DC before start(); an authorized session is left untouched.
    "Fresh" = no auth key yet. (Do not test session.dc_id: Telethon may already fill a new session with
    its default DC, so dc_id can be set even though nothing has been authorized.)"""
    try:
        sess = client.session
        if getattr(sess, "auth_key", None) is None:
            sess.set_dc(dc_id, dc_ip, dc_port)
            print(f"🔧 Fresh session → DC{dc_id} ({dc_ip}:{dc_port})")
        else:
            print(f"ℹ️ Session already authorized on DC{getattr(sess, 'dc_id', '?')} — DC override skipped")
    except Exception as e:
        print(f"⚠️ DC configuration failed: {type(e).__name__}: {e}")

async def _ensure_me():
    global _my_id, _my_username
    if _my_id is None:
        me = await bot.get_me()
        _my_id, _my_username = me.id, me.username
    return _my_id


# ============================================================
# ⚙️  PER-GROUP SETTINGS
# ============================================================
SETTING_DEFAULTS = {
    "antilink": False, "antimedia": False, "badwords": False, "antiflood": False,
    "welcome": WELCOME_DEFAULT, "reminder": False, "cleanservice": False,
    "blockchinese": False, "delsg": False, "strictmedia": False,
    "warn_limit": DEFAULT_WARN_LIMIT, "warn_action": "mute",
    "rules": "", "welcome_text": "", "words": [],
}
# The official group keeps the behaviour it had before the multi-group upgrade.
LEGACY_DEFAULTS = {"antilink": True, "antimedia": True, "badwords": True, "reminder": True}

_settings_cache: dict[int, tuple[float, dict]] = {}

async def get_settings(chat_id: int) -> dict:
    now = _tm.time()
    hit = _settings_cache.get(chat_id)
    if hit and hit[0] > now:
        return hit[1]
    s = dict(SETTING_DEFAULTS)
    s["words"] = []
    if chat_id == OFFICIAL_GROUP_ID:
        s.update(LEGACY_DEFAULTS)
    try:
        doc = await settings_col.find_one({"chat_id": chat_id})
    except Exception:
        doc = None
    if doc:
        s.update({k: v for k, v in doc.items() if k != "_id"})
    s["chat_id"] = chat_id
    _settings_cache[chat_id] = (now + 30, s)
    return s

async def set_setting(chat_id: int, **kv):
    kv["updated_at"] = datetime.now(timezone.utc)
    await settings_col.update_one({"chat_id": chat_id}, {"$set": kv}, upsert=True)
    _settings_cache.pop(chat_id, None)

_seen_groups: set[int] = set()
_title_cache: dict[int, str] = {}

async def get_group_title(chat_id: int) -> str:
    if chat_id in _title_cache:
        return _title_cache[chat_id]
    title = None
    try:
        title = getattr(await bot.get_entity(chat_id), "title", None)
    except Exception:
        pass
    if not title:
        res = await api("getChat", chat_id=chat_id)
        title = (res.get("result") or {}).get("title")
    title = title or str(chat_id)
    _title_cache[chat_id] = title
    return title

async def register_group(chat_id: int):
    try:
        title = await get_group_title(chat_id)
        await settings_col.update_one(
            {"chat_id": chat_id},
            {"$set": {"title": title, "active": True},
             "$setOnInsert": {"added_at": datetime.now(timezone.utc)}},
            upsert=True)
        _settings_cache.pop(chat_id, None)
    except Exception:
        pass

async def get_member_count(chat_id: int):
    res = await api("getChatMemberCount", chat_id=chat_id)
    return res.get("result") if res.get("ok") else None


# ============================================================
# 🛡️  ADMIN / USER HELPERS
# ============================================================
_admin_cache: dict[int, dict] = {}

def _full_name(u) -> str:
    return f"{getattr(u, 'first_name', '') or ''} {getattr(u, 'last_name', '') or ''}".strip()

def _usernames(u) -> list[str]:
    out = []
    un = getattr(u, "username", None)
    if un:
        out.append(un.lower())
    for x in (getattr(u, "usernames", None) or []):
        n = getattr(x, "username", None)
        if n and getattr(x, "active", True):
            out.append(n.lower())
    return out

async def _load_admins(chat_id: int) -> dict:
    now = _tm.time()
    c = _admin_cache.get(chat_id)
    if c and now < c["expiry"]:
        return c
    entry = {"ids": set(), "list": [], "expiry": now + 10}
    try:
        res = await bot(GetParticipantsRequest(chat_id, ChannelParticipantsAdmins(), 0, 200, 0))
        users = {u.id: u for u in res.users}
        for p in res.participants:
            u = users.get(getattr(p, "user_id", None))
            if not u:
                continue
            entry["ids"].add(u.id)
            entry["list"].append({"id": u.id, "name": _full_name(u) or "Admin",
                                  "bot": bool(getattr(u, "bot", False)),
                                  "creator": isinstance(p, ChannelParticipantCreator),
                                  "usernames": _usernames(u)})
        entry["expiry"] = now + ADMIN_CACHE_TTL
    except Exception:
        try:  # basic (non-super) groups
            async for u in bot.iter_participants(chat_id, filter=ChannelParticipantsAdmins):
                entry["ids"].add(u.id)
                entry["list"].append({"id": u.id, "name": _full_name(u) or "Admin",
                                      "bot": bool(getattr(u, "bot", False)),
                                      "creator": isinstance(getattr(u, "participant", None),
                                                            (ChannelParticipantCreator, ChatParticipantCreator)),
                                      "usernames": _usernames(u)})
            entry["expiry"] = now + ADMIN_CACHE_TTL
        except Exception:
            pass
    _admin_cache[chat_id] = entry
    return entry

async def get_admin_ids(chat_id: int) -> set[int]:
    return (await _load_admins(chat_id))["ids"]

async def is_admin(chat_id: int, user_id: int) -> bool:
    if user_id == OWNER_ID or user_id == chat_id:     # owner, or anonymous admin posting as the group
        return True
    return user_id in await get_admin_ids(chat_id)

async def get_admin_list(chat_id: int) -> list[dict]:
    lst = list((await _load_admins(chat_id))["list"])
    if chat_id == OFFICIAL_GROUP_ID and not any(a["id"] == OWNER_ID for a in lst):
        lst.append({"id": OWNER_ID, "name": "Owner", "bot": False, "creator": False})
    return lst

async def get_group_owner(chat_id: int):
    """The creator of the group as {"id", "name", "usernames", ...}, or None when unknown."""
    for a in (await _load_admins(chat_id))["list"]:
        if a.get("creator") and not a.get("bot"):
            return a
    return None

async def get_user_name(user_id: int) -> str:
    try:
        u = await bot.get_entity(user_id)
        return _full_name(u) or getattr(u, "title", None) or str(user_id)
    except Exception:
        return str(user_id)

_TGUSER_URL_RE = re.compile(r"^tg://user\?id=(\d+)")
_USER_ID_RE    = re.compile(r"^-?\d{5,20}$")

def _u16slice(s: str, a: int, b: int) -> str:
    """Slice a string by UTF-16 offsets (the unit Telegram entities use)."""
    return s.encode("utf-16-le")[a * 2:b * 2].decode("utf-16-le", "ignore")

def _args_offset16(raw: str) -> int:
    """UTF-16 offset where the arguments start (right after the command word and the spaces behind it)."""
    m = re.match(r"\s*\S+\s*", raw)
    return _u16len(raw[:m.end()]) if m else _u16len(raw)

def _mention_target(message):
    """First argument as a tappable mention. This is how a member WITHOUT a @username is mentioned
    in a group (Telegram's name mention = MessageEntityMentionName).
    Returns ("id", user_id, rest) | ("name", "@username", rest) | None."""
    raw = message.message or ""
    start, total = _args_offset16(raw), _u16len(raw)
    for ent in (getattr(message, "entities", None) or []):
        kind = type(ent).__name__
        if kind not in ("MessageEntityMentionName", "MessageEntityMention", "MessageEntityTextUrl"):
            continue
        off, ln = ent.offset, ent.length
        if off < start or off + ln > total or _u16slice(raw, start, off).strip() not in ("", "@"):
            continue                                         # not the first argument
        rest = _u16slice(raw, off + ln, total).strip()
        if kind == "MessageEntityMentionName":
            return "id", int(ent.user_id), rest
        if kind == "MessageEntityTextUrl":
            m = _TGUSER_URL_RE.match(getattr(ent, "url", "") or "")
            if m:
                return "id", int(m.group(1)), rest
            continue
        return "name", _u16slice(raw, off, off + ln), rest
    return None

async def target_and_rest(event) -> tuple[int | None, str]:
    """Target = replied member, else the first argument: a tappable name-mention (no @username needed),
    @username, or a numeric user ID. Returns (id, remaining args)."""
    msg = event.message
    _, args = _split_cmd(msg.message or event.raw_text or "")
    if event.is_reply and _is_real_reply(msg):
        r = await event.get_reply_message()
        if r and r.sender_id and r.sender_id != await _ensure_me():
            return r.sender_id, args                         # (a reply to my own notice never counts as the target)
    hit = _mention_target(msg)
    if hit:
        kind, val, rest = hit
        if kind == "id":
            return val, rest
        try:
            return (await bot.get_entity(val)).id, rest
        except Exception:
            pass                                             # fall through to the plain-text parsing below
    if not args:
        return None, ""
    parts = args.split(None, 1)
    tok, rest = parts[0].strip("`'\"<>(),.;:"), (parts[1].strip() if len(parts) > 1 else "")
    try:
        if tok.startswith("@"):
            return (await bot.get_entity(tok)).id, rest
        if _USER_ID_RE.match(tok):
            return int(tok), rest
    except Exception:
        pass
    return None, args

def _split_cmd(text: str) -> tuple[str, str]:
    parts = (text or "").strip().split(None, 1)
    if not parts:
        return "", ""
    cmd = parts[0].split("@", 1)[0]
    return cmd, (parts[1].strip() if len(parts) > 1 else "")

async def protect_check(event, tid, *, allow_bots: bool = True, allow_admins: bool = False):
    """Return an HTML error string if the target must not be actioned, else None."""
    if tid is None:
        return (f"{head('warn', 'Target Required')}\n\nReply to a member, mention them by name (works without a username), "
                f"or use <code>@username</code> / user ID.")
    if tid < 0:
        return f"{head('warn', 'Not Allowed')}\n\nChannels and anonymous senders cannot be targeted."
    if tid == event.sender_id:
        return f"{head('warn', 'Not Allowed')}\n\nYou cannot target yourself."
    if tid == OWNER_ID:
        return f"{head('shield', 'Owner is protected')}"
    if tid == await _ensure_me():
        return f"{head('shield', 'I will not do that to myself')}"
    if not allow_admins and await is_admin(event.chat_id, tid):
        return f"{head('shield', 'Protected Member')}\n\nAdmins cannot be targeted."
    if not allow_bots:
        try:
            if getattr(await bot.get_entity(tid), "bot", False):
                return f"{head('warn', 'Not Allowed')}\n\nBots cannot be muted."
        except Exception:
            pass
    return None

def perm_error(e) -> str:
    err = str(e)
    if any(k in err.lower() for k in ("admin", "right", "permission")):
        return (f"{head('cross', 'Insufficient Permissions')}\n\n"
                f"Make me an admin with <b>Ban Users</b> and <b>Delete Messages</b>.")
    return f"{head('warn', 'Failed')}\n\n{code(err)}"


# ============================================================
# 🔨  MODERATION CORE
# ============================================================
def rights_mute(until: int = 0) -> ChatBannedRights:
    return ChatBannedRights(until_date=until, view_messages=False, send_messages=True, send_media=True,
                            send_stickers=True, send_gifs=True, send_games=True, send_inline=True,
                            embed_links=True, send_polls=True)

def rights_ban() -> ChatBannedRights:
    return ChatBannedRights(until_date=0, view_messages=True, send_messages=True, send_media=True,
                            send_stickers=True, send_gifs=True, send_games=True, send_inline=True,
                            embed_links=True, send_polls=True)

def _entity_missing(e: Exception) -> bool:
    """Telethon cannot build a user from a bare ID it has never seen (no access hash)."""
    return isinstance(e, ValueError) and "input entity" in str(e).lower()

_SEND_KEYS  = ("can_send_messages", "can_send_audios", "can_send_documents", "can_send_photos", "can_send_videos",
               "can_send_video_notes", "can_send_voice_notes", "can_send_polls", "can_send_other_messages",
               "can_add_web_page_previews")
_OTHER_KEYS = ("can_change_info", "can_invite_users", "can_pin_messages", "can_manage_topics")
PERMS_MUTED = {**{k: False for k in _SEND_KEYS}, **{k: True for k in _OTHER_KEYS}}
PERMS_FREE  = {k: True for k in _SEND_KEYS + _OTHER_KEYS}

async def _api_ok(method: str, **kw) -> dict:
    res = await api(method, **kw)
    if not res.get("ok"):
        raise RuntimeError(res.get("description") or f"{method} failed")
    return res

# Each action tries Telethon first. Only when Telethon does not know the user (e.g. "/mute <id>" for someone it
# has not met since the last restart) does it fall back to the Bot API, which accepts a bare user ID.
async def do_mute(chat_id, uid, seconds: int = 0):
    # 0 / absurdly long = permanent. A huge until_date does not fit Telegram's 32-bit date field.
    until = int(_tm.time() + seconds) if 0 < seconds <= MAX_MUTE_SECONDS else 0
    try:
        await bot(EditBannedRequest(chat_id, uid, rights_mute(until)))
    except Exception as e:
        if not _entity_missing(e):
            raise
        await _api_ok("restrictChatMember", chat_id=chat_id, user_id=uid, permissions=PERMS_MUTED,
                      until_date=until or None, use_independent_chat_permissions=True)

async def do_unmute(chat_id, uid):
    try:
        await bot(EditBannedRequest(chat_id, uid, ChatBannedRights(until_date=0)))
    except Exception as e:
        if not _entity_missing(e):
            raise
        await _api_ok("unbanChatMember", chat_id=chat_id, user_id=uid, only_if_is_banned=True)
        res = await api("restrictChatMember", chat_id=chat_id, user_id=uid, permissions=PERMS_FREE,
                        use_independent_chat_permissions=True)
        d = (res.get("description") or "").lower()
        if not res.get("ok") and not ("participant" in d or "user not found" in d):   # not in the group any more = fine
            raise RuntimeError(res.get("description") or "restrictChatMember failed")

async def do_ban(chat_id, uid):
    try:
        await bot(EditBannedRequest(chat_id, uid, rights_ban()))
    except Exception as e:
        if not _entity_missing(e):
            raise
        await _api_ok("banChatMember", chat_id=chat_id, user_id=uid)

async def do_kick(chat_id, uid):
    try:
        await bot(EditBannedRequest(chat_id, uid, ChatBannedRights(until_date=int(_tm.time() + KICK_BAN_SECONDS), view_messages=True)))
    except Exception as e:
        if not _entity_missing(e):
            raise
        await _api_ok("banChatMember", chat_id=chat_id, user_id=uid, until_date=int(_tm.time() + max(KICK_BAN_SECONDS, 35)))

async def get_mute_count(admin_id: int, chat_id: int) -> int:
    doc = await mute_daily_col.find_one({"admin_id": admin_id, "chat_id": chat_id, "date": today_str()})
    return int(doc["count"]) if doc else 0

async def increment_mute_count(admin_id: int, chat_id: int):
    await mute_daily_col.update_one({"admin_id": admin_id, "chat_id": chat_id, "date": today_str()},
                                    {"$inc": {"count": 1}}, upsert=True)

async def mute_flow(chat_id: int, admin_id: int, tid: int, name: str, seconds: int = 0):
    """Quota check + mute. Returns (ok, html)."""
    if admin_id != OWNER_ID:
        used = await get_mute_count(admin_id, chat_id)
        if used >= MUTE_DAILY_LIMIT:
            return False, (f"{head('clock', 'Daily Mute Quota Reached')}\n\n"
                           f"Used: {code(used)} / {code(MUTE_DAILY_LIMIT)}")
    try:
        await do_mute(chat_id, tid, seconds)
    except Exception as e:
        return False, perm_error(e)
    line = f"<b>Target:</b> {make_mention(name, tid)}\n"
    line += f"<b>Duration:</b> {code(fmt_secs(seconds))}\n" if seconds else "<b>Duration:</b> Permanent\n"
    if admin_id != OWNER_ID:
        await increment_mute_count(admin_id, chat_id)
        used_after = await get_mute_count(admin_id, chat_id)
        line += (f"<b>Quota Used:</b> {code(used_after)} / {code(MUTE_DAILY_LIMIT)}\n"
                 f"<b>Remaining:</b> {code(max(0, MUTE_DAILY_LIMIT - used_after))}")
    return True, f"{head('mute', 'Member Muted')}\n\n{line}".rstrip()

async def warn_flow(chat_id: int, tid: int, reason: str):
    """Add a warning, apply the group's warn action at the limit. Returns (html, keyboard)."""
    s = await get_settings(chat_id)
    limit = int(s["warn_limit"])
    doc = await warns_col.find_one_and_update(
        {"chat_id": chat_id, "user_id": tid},
        {"$inc": {"count": 1}, "$push": {"reasons": {"$each": [reason], "$slice": -20}},
         "$set": {"updated_at": datetime.now(timezone.utc)}},
        upsert=True, return_document=ReturnDocument.AFTER)
    count = int(doc.get("count", 1)) if doc else 1
    name = await get_user_name(tid)
    text = (f"{head('warn', 'Warning Issued')}\n\n<b>Member:</b> {make_mention(name, tid)}\n"
            f"<b>Reason:</b> {code(reason)}\n<b>Count:</b> {code(count)} / {code(limit)}")
    kb = [[btn("Remove warning", f"mod:unwarn:{tid}", icon="check", style="success")]]
    if count >= limit:
        action = s.get("warn_action", "mute")
        try:
            if action == "ban":
                await do_ban(chat_id, tid)
                text += f"\n\n{head('ban', 'Auto-Ban Activated')}"
                kb = [[btn("Unban", f"mod:unban:{tid}", icon="unlock", style="success")]]
            elif action == "kick":
                await do_kick(chat_id, tid)
                text += f"\n\n{head('kick', 'Auto-Kick Activated')}"
                kb = []
            else:
                await do_mute(chat_id, tid, 3600)
                text += f"\n\n{head('mute', 'Auto-Mute Activated')} (1h)"
                kb = [[btn("Unmute", f"mod:unmute:{tid}", icon="unmute", style="success")]]
            await warns_col.delete_one({"chat_id": chat_id, "user_id": tid})
        except Exception as e:
            text += f"\n\n{head('warn', 'Auto-action failed')}\n{code(e)}"
    return text, kb


# ============================================================
# 🧭  COMMAND ROUTER  (slash commands + plain-text triggers + callbacks)
# ============================================================
def safe_handler(ctx: str):
    def deco(fn):
        async def wrapper(*a, **k):
            try:
                return await fn(*a, **k)
            except Exception as e:
                print(f"❌ [{ctx}] {type(e).__name__}: {e}")
                traceback.print_exc()
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco

CMDS: dict[str, dict] = {}
TRIGGERS: dict[str, dict] = {}
CALLBACKS: dict[str, object] = {}

def command(*names, scope: str = "group", perm: str = "any"):
    def deco(fn):
        w = safe_handler(fn.__name__)(fn)
        for n in names:
            CMDS[n.lower()] = {"fn": w, "scope": scope, "perm": perm}
        return fn
    return deco

def trigger(*texts, scope: str = "group", perm: str = "owner"):
    def deco(fn):
        w = safe_handler(fn.__name__)(fn)
        for t in texts:
            TRIGGERS[norm_text(t)] = {"fn": w, "scope": scope, "perm": perm}
        return fn
    return deco

def callback(kind: str):
    def deco(fn):
        CALLBACKS[kind] = safe_handler("cb_" + kind)(fn)
        return fn
    return deco

CMD_PREFIXES    = ("/", ".", "!")
ROUTER_PREFIXES = CMD_PREFIXES + (",",)          # / . , !  all work in front of a command word

# Burmese words that act as commands once a prefix is typed (".မြုလိုက်", ",ဘန်း", "/ကစ်" ...).
# Built from the trigger lists at the top, so both always stay in sync. Add more spellings in those lists.
CMD_ALIASES: dict[str, str] = {}
for _canon, _words in (("mute", MUTE_TRIGGERS), ("unmute", UNMUTE_TRIGGERS), ("ban", TRG_BAN), ("kick", TRG_KICK)):
    for _w in _words:
        CMD_ALIASES[norm_text(_w)] = _canon

def _is_cmd_text(raw: str) -> bool:
    return (raw or "").lstrip()[:1] in ROUTER_PREFIXES

_ARG_TRIGGER_FNS = {"mute_cmd", "unmute_cmd", "ban_cmd", "kick_cmd"}

def _trigger_with_args(event, text: str):
    """Plain-text trigger + explicit target/duration, e.g. "mute @user 1h", "ဘန်း 123456789",
    "မြုလိုက် <name mention>", "mute 30m" (as a reply). It only fires when the first argument really is a
    mention / @username / user ID / duration, so normal chat that happens to start with "mute ..." is ignored."""
    parts = text.split(None, 1)
    if len(parts) < 2:
        return None, ""
    entry = TRIGGERS.get(norm_text(parts[0]))
    if not entry or getattr(entry["fn"], "__name__", "") not in _ARG_TRIGGER_FNS:
        return None, ""
    args = parts[1].strip()
    first = args.split(None, 1)[0].strip("`'\"<>(),.;:")
    explicit = (_mention_target(event.message) is not None
                or (first.startswith("@") and len(first) > 1)
                or bool(_USER_ID_RE.match(first))
                or parse_duration(first) is not None)
    return (entry, args) if explicit else (None, "")

@bot.on(events.NewMessage(incoming=True))
@safe_handler("router")
async def router(event):
    raw = event.raw_text or ""
    sender = event.sender_id
    if not raw or sender is None:
        return
    if event.is_group and event.chat_id not in _seen_groups:
        _seen_groups.add(event.chat_id)
        spawn(register_group(event.chat_id))
    await _ensure_me()
    text = clean_invisible(raw).strip()
    if not text:
        return
    is_slash = False
    entry = None
    args = ""
    if text[0] in ROUTER_PREFIXES:
        word = text.split(None, 1)[0]
        name, _, target = word[1:].partition("@")
        cmd_key = norm_text(name)
        cmd_key = CMD_ALIASES.get(cmd_key, cmd_key)       # Burmese word -> command (".မြုလိုက်", ",ဘန်း", "/ကစ်")
        # "/" always means command; the other prefixes only count when the word really is one of our commands
        if text[0] == "/" or cmd_key in CMDS:
            is_slash = True
            if target and target.lower() != (_my_username or "").lower():
                return                                    # command addressed to a different bot
            entry = CMDS.get(cmd_key)
            args = _split_cmd(text)[1]
    if not is_slash:
        entry = TRIGGERS.get(norm_text(text))
        if not entry:
            entry, args = _trigger_with_args(event, text)
    if not entry:
        return

    scope, perm = entry["scope"], entry["perm"]
    if scope == "group" and not event.is_group:
        if is_slash:
            await reply(event, head("info", "Use this command inside a group"))
        return
    if scope == "private" and not event.is_private:
        return
    if perm == "owner" and sender != OWNER_ID:
        if is_slash:
            await notice(event, head("crown", "Owner Only"))
        return
    if perm == "admin" and not await is_admin(event.chat_id, sender):
        if is_slash:
            await notice(event, head("lock", "Admin Only"))
        return
    await entry["fn"](event, args)

@bot.on(events.CallbackQuery())
async def callback_router(event):
    try:
        data = (event.data or b"").decode("utf-8", "ignore")
        kind, _, rest = data.partition(":")
        h = CALLBACKS.get(kind)
        if not h:
            await event.answer()
            return
        await h(event, rest)
    except Exception as e:
        print(f"❌ [callback] {type(e).__name__}: {e}")
        traceback.print_exc()
        try:
            await event.answer("Something went wrong.")
        except Exception:
            pass

async def deny(event, text: str = "Admins only."):
    try:
        await event.answer(text, alert=True)
    except Exception:
        pass

async def edit_append(event, line: str, kb=None):
    """Append a status line to the pressed message and replace its buttons."""
    base = ""
    try:
        m = await event.get_message()
        if m:
            base = message_html(m)
    except Exception:
        pass
    await tg_edit(event.chat_id, event.query.msg_id, f"{base}\n\n{line}" if base else line, kb or [])


# ============================================================
# 📖  HELP & START
# ============================================================
def add_to_group_url() -> str:
    rights = "delete_messages+restrict_members+invite_users+pin_messages+manage_chat"
    return f"https://t.me/{_my_username}?startgroup&admin={rights}"

PLACEHOLDERS = "{mention} {name} {username} {title} {count} {id}"
EX_WELCOME   = "/setwelcome ကြိုဆိုပါတယ် {mention}!"

def start_dm_url(param: str = "welcome") -> str:
    return f"https://t.me/{_my_username}?start={param}"

def help_page(page: str):
    c = code
    pages = {
        "mod": (
            f"{head('ban', 'Moderation — Admin များအတွက်')}\n\n"
            f"{pe('warn')} <b>သတိပေးစနစ် (Warn)</b>\n"
            f"• Reply + {c('/warn')} — Member ကို သတိပေးပါတယ်\n"
            f"• {c('/unwarn')} · {c('/warns')} — သတိပေးချက်ပြန်ဖျက် / စစ်ကြည့်\n"
            f"• သတ်မှတ်ကြိမ်ရေပြည့်ရင် Mute / Kick / Ban ကို အလိုအလျောက်လုပ်ပေးပါတယ် ({c('/settings')} မှာပြင်နိုင်)\n\n"
            f"{pe('mute')} <b>Mute / Unmute</b>\n"
            f"• Reply + {c('/mute 30m')} — မိနစ် ၃၀ Mute (s · m · h · d · w သုံးနိုင်)\n"
            f"• Reply + {c('/mute')} သို့ {c(MUTE_TRIGGERS[0])} — ကန့်သတ်ချိန်မရှိ Mute\n"
            f"• Reply + {c('/unmute')} သို့ {c(UNMUTE_TRIGGERS[0])} — ပြန်ဖွင့်\n"
            f"• Admin တစ်ယောက်ကို တစ်ရက် {MUTE_DAILY_LIMIT} ကြိမ်သာ Mute ခွင့်ပေးထားပါတယ်\n\n"
            f"{pe('kick')} <b>Kick / Ban</b>\n"
            f"• {c('/kick')} — Group ကထုတ် (စက္ကန့် {KICK_BAN_SECONDS} အကြာ ပြန်ဝင်လို့ရ)\n"
            f"• {c('/ban')} · {c('/unban')} — အပြီးပိတ် / ပြန်ဖွင့်\n"
            f"• Reply · {c('@username')} · User ID · နာမည် Mention (Username မရှိသူလည်း ရ) — ဘယ်နည်းနဲ့မဆို သုံးနိုင်ပါတယ်\n"
            f"• မြန်မာစာ {c('.မြုလိုက်')} · {c(',ဘန်း')} · {c('/ကစ်')} တို့လည်း {c('/')} {c('.')} {c(',')} {c('!')} prefix နဲ့ ရပါတယ်\n\n"
            f"{pe('pin')} <b>Pin / Purge</b>\n"
            f"• {c('/pin')} · {c('/unpin')} — Reply လုပ်တဲ့စာကို Pin / Unpin\n"
            f"• Reply + {c('/purge')} — Reply လုပ်တဲ့စာကနေ အောက်ဆုံးထိ အစုလိုက်ဖျက် (အများဆုံး {PURGE_MAX})\n\n"
            f"{pe('lock')} <b>Lock / Slow Mode</b>\n"
            f"• {c('/lock')} · {c('/unlock')} — Admin သာ စာပို့လို့ရအောင် Group ပိတ် / ပြန်ဖွင့်\n"
            f"• {c('/slowmode 30s')} — စာတစ်စောင်ပို့ပြီး စောင့်ရမယ့်အချိန် (10s · 30s · 1m · 5m · 15m · 1h · off)\n\n"
            f"{pe('info')} <i>လုပ်ဆောင်ချက်တိုင်းမှာ Undo / Unmute / Unban ခလုတ်လေးတွေ ပါပါတယ်။</i>"),
        "auto": (
            f"{head('alert', 'Auto-Protection — အလိုအလျောက်ကာကွယ်ရေး')}\n\n"
            f"{c('/settings')} ထဲက ခလုတ်တွေနဲ့ တစ်ခုချင်း ဖွင့်/ပိတ်လို့ရပါတယ်။ Admin တွေကို မထိခိုက်ပါဘူး။\n\n"
            f"{pe('link')} <b>Anti-Link</b> — Admin မဟုတ်သူပို့တဲ့ Link ကို ချက်ချင်းဖျက်\n"
            f"{pe('eyes')} <b>Anti-Media</b> — Admin မဟုတ်သူပို့တဲ့ ဓာတ်ပုံ/ဗီဒီယို ဖျက် (Sticker · GIF ကို {c('/delsg')} နဲ့ သီးခြားထိန်း)\n"
            f"{pe('warn')} <b>Bad Words</b> — ဆဲဆိုစကားသုံးရင် သတိပေး၊ မိနစ် {BADWORD_WINDOW_SECONDS // 60} အတွင်း ထပ်သုံးရင် {fmt_secs(BADWORD_MUTE_DURATION)} Mute\n"
            f"   စကားလုံးထပ်ထည့်/ဖြုတ် — {c('/addword')} · {c('/delword')} · {c('/badwords')}\n"
            f"{pe('fire')} <b>Anti-Flood</b> — စက္ကန့် {FLOOD_WINDOW} အတွင်း စာ {FLOOD_MESSAGES} စောင်ပို့ရင် {fmt_mute(FLOOD_MUTE_SECONDS)} Mute\n"
            f"{pe('alert')} <b>Reminder</b> — ၃ နာရီတစ်ခါ {c('/report')} သုံးပုံကို သတိပေး\n"
            f"{pe('delete')} <b>Clean Service</b> — ဝင်လာ/ထွက်သွား အသိပေး Service Message တွေကို အလိုအလျောက်ဖျက်\n"
            f"{pe('delete')} <b>Sticker/GIF Guard</b> — Group Owner က {c('/delsg')} ရိုက်ရင် Sticker · GIF ကို Admin အပါအဝင် ဘယ်သူပို့ပို့ဖျက် (Inline bot via ပို့တာ ရ)\n"
            f"   ပို့ခွင့်ပေး — {c('/allow')} · {c('/unallow')} · {c('/allowed')} · ပိတ်ရန် {c('/delsg off')}\n"
            f"{pe('lock')} <b>Strict Media Guard</b> — Bot owner only: {c('/strictmedia on')} deletes photos / videos / stickers / GIFs / files in that group, admins included (voice, bots, via-bot media are allowed) · {c('/strictmedia off')}\n"
            f"{pe('check')} <b>Approved</b> — {c('/approve')} လုပ်ထားသူတွေကို ဒီကာကွယ်ရေးအားလုံးကနေ ကင်းလွတ်ခွင့်ပေး\n\n"
            f"{pe('check')} <i>Group တစ်ခုချင်းစီရဲ့ Setting က သီးခြားစီဖြစ်ပါတယ်။</i>"),
        "welcome": (
            f"{head('online', 'Welcome &amp; Rules')}\n\n"
            f"{pe('online')} <b>Welcome စနစ်</b>\n"
            f"Member သို့မဟုတ် Bot အသစ် Group ထဲဝင်လာတိုင်း သူတို့ရဲ့ <b>Profile ပုံ</b> ကို Download လုပ်ပြီး "
            f"Premium Emoji တွေနဲ့ လှလှပပ Caption ပါတဲ့ ကြိုဆိုစာ ပို့ပေးပါတယ်။ အောက်မှာ Bot DM ကို <b>Start</b> နှိပ်ဖို့ ခလုတ်ပါပါတယ်။\n"
            f"• {c('/welcome on|off')} — ဖွင့်/ပိတ်\n"
            f"• {c('/setwelcome')} — ကိုယ်ပိုင်စာသားသတ်မှတ် · {c('/resetwelcome')} — မူလပြန်ထား\n"
            f"• Placeholder: {c(PLACEHOLDERS)}\n\n"
            f"{pe('book')} <b>Rules (စည်းကမ်းချက်)</b>\n"
            f"• {c('/setrules')} — သတ်မှတ် · {c('/rules')} — ကြည့် · {c('/clearrules')} — ဖျက်\n\n"
            f"{pe('info')} <i>စာထဲမှာ Format နဲ့ ကိုယ်ပိုင် Premium Emoji တွေထည့်ရင်လည်း မပျက်ဘဲ သိမ်းပေးပါတယ်။ "
            f"Format လုပ်ထားတဲ့စာကို Reply လုပ်ပြီး /setrules သုံးလို့လည်းရပါတယ်။</i>"),
        "filters": (
            f"{head('target', 'Filters &amp; Approved')}\n\n"
            f"{pe('target')} <b>Filters — အလိုအလျောက်အဖြေ</b>\n"
            f"စာထဲမှာ သတ်မှတ်ထားတဲ့ စာလုံးတွေ့တာနဲ့ Bot က သတ်မှတ်ထားတဲ့ အဖြေကို Reply ပြန်ပေးပါတယ်။\n"
            f"• {c(EX_FILTER)} — Filter ထည့်\n"
            f"• စာတစ်စောင်ကို Reply + {c('/filter စာလုံး')} — အဲဒီစာကို အဖြေအဖြစ်သိမ်း (Format · Premium Emoji ပါ)\n"
            f"• {c('/filters')} — စာရင်းကြည့် (Member တိုင်းကြည့်လို့ရ) · {c('/stop စာလုံး')} — ဖျက်\n"
            f"• စာလုံးတစ်လုံးထက်ပိုရင် Quote ခံပါ — {c('/filter “good morning” ...')}\n"
            f"• Placeholder: {c('{mention} {name} {title} {id}')}\n"
            f"{pe('clock')} Spam မဖြစ်အောင် Filter တစ်ခုစီကို စက္ကန့် {FILTER_REPLY_COOLDOWN} တစ်ခါပဲ ပြန်ပါတယ် (အများဆုံး {FILTER_MAX_PER_CHAT} ခု)\n\n"
            f"{pe('check')} <b>Approved — ယုံကြည်ရသူများ</b>\n"
            f"• Reply + {c('/approve')} — Anti-Link · Anti-Media · Bad Words · Anti-Flood ကနေ ကင်းလွတ်ခွင့်ပေး\n"
            f"• {c('/unapprove')} — ပြန်ရုပ်သိမ်း · {c('/approved')} — စာရင်းကြည့်"),
        "afk": (
            f"{head('afk', 'AFK စနစ် — Owner အတွက်')}\n\n"
            f"Group ရဲ့ <b>Owner</b> (Group ကိုဖန်တီးသူ) ကို @username နဲ့ Mention လုပ်လည်းကောင်း၊ သူ့စာကို Reply လုပ်လည်းကောင်း၊ "
            f"Owner က AFK ဖွင့်ထားရင် Bot က အလိုအလျောက် စာပြန်ပေးပါတယ်။ Group တစ်ခုချင်းစီရဲ့ Owner အားလုံးအတွက် အလုပ်လုပ်ပါတယ်။\n\n"
            f"{pe('lock')} <b>ဖွင့်/ပိတ်နည်း (Group Owner ကိုယ်တိုင်)</b>\n"
            f"• {c('afk on')} — AFK ဖွင့်\n"
            f"• {c('afk off')} — AFK ပိတ် (Online ပြန်လာပြီ)\n"
            f"• {c('afk')} — လက်ရှိအခြေအနေကြည့်\n"
            f"• {c('/afk on စာလေ့လာနေတယ်')} — အကြောင်းပြချက်ပါထည့်ပြီး ဖွင့်\n\n"
            f"{pe('clock')} Spam မဖြစ်အောင် တစ်ယောက်ကို စက္ကန့် {AFK_REPLY_COOLDOWN} တစ်ခါပဲ ပြန်ပေးပါတယ်။\n"
            f"{pe('check')} AFK အခြေအနေကို သိမ်းထားလို့ Bot Restart လုပ်လည်း မပျောက်ပါဘူး။"),
        "tools": (
            f"{head('stats', 'Tools — အသုံးဝင်တဲ့ Command များ')}\n\n"
            f"• {c('/settings')} — {pe('gear')} ခလုတ်နဲ့ Setting အားလုံးထိန်းချုပ် (Admin)\n"
            f"• {c('/id')} · {c('/info')} — {pe('id')} ID နဲ့ User အချက်အလက်ကြည့်\n"
            f"• {c('/admins')} — {pe('admin')} Admin စာရင်း\n"
            f"• {c('/stats')} · {c('/mutecount')} — {pe('stats')} Group စာရင်းအင်း / ကိုယ့် Mute ကွတ်တာ\n"
            f"• {c('/reload')} — {pe('refresh')} Admin စာရင်း Refresh\n"
            f"• {c('/ping')} — {pe('bolt')} Bot အလုပ်လုပ်မလုပ် / မြန်နှုန်း / Uptime\n"
            f"• Reply + {c('/report')} — {pe('alert')} Admin အားလုံးကို အကြောင်းကြား (၃ နာရီ ၁ ကြိမ်)\n\n"
            f"{pe('info')} <i>Report ရောက်ရင် Admin တွေက Mute / Delete / Resolved ခလုတ်နဲ့ ချက်ချင်းဖြေရှင်းလို့ရပါတယ်။</i>\n"
            f"{pe('fire')} <i>Command တိုင်းကို {c('/')} · {c('.')} · {c(',')} · {c('!')} ဘယ် prefix နဲ့မဆို ရိုက်လို့ရပါတယ် (ဥပမာ {c('.mute')} · {c('!ban')})။</i>"),
        "owner": (
            f"{head('crown', 'Owner (Bot ပိုင်ရှင်)')}\n\n"
            f"• {c(TRG_LOCK[0])} / {c(TRG_UNLOCK[0])} — {pe('lock')} Group ပိတ် / ဖွင့်\n"
            f"• Reply + {c(TRG_BAN[0])} / {c(TRG_KICK[0])} / {c('adm')} / {c('?')} — Ban / Kick / Moderator ခန့် / User info\n"
            f"• {c('afk on')} · {c('afk off')} — {pe('afk')} AFK (Group တိုင်းမှာ Mention လုပ်ရင် စာပြန်)\n"
            f"• Reply + {c('/del')} သို့ {c(TRG_TRACK)} — {pe('delete')} Bot တစ်ခုရဲ့စာတွေကို အလိုအလျောက်ဖျက် · {c('/untrack id')}\n"
            f"• {c('/groups')} — {pe('globe')} Bot သုံးနေတဲ့ Group အားလုံး\n"
            f"• {c('/send စာသား')} — {pe('bell')} Group အားလုံးကို တပြိုင်နက်ပို့ (Premium emoji ပါ ရ) · Message ကို Reply + {c('/send')} ဆိုရင် ဓာတ်ပုံ/ဗီဒီယိုပါ အတိုင်းကူးပို့\n"
            f"• {c('/emojiid')} · {c('/setemoji')} · {c('/resetemoji')} · {c('/emojis')} — {pe('sparkle')} Premium Emoji"),
    }
    if page in pages:
        return pages[page], [[btn("နောက်သို့", "help:main", icon="back"), btn("ပိတ်မည်", "help:close", icon="close")]]
    text = (f"{head('fire', 'BOD Manager မှ ကြိုဆိုပါတယ်!')}\n\n"
            f"{pe('target')} <b>ဒီ Bot က ဘာတွေလုပ်ပေးလဲ?</b>\n"
            f"Telegram Group တစ်ခုလုံးကို ၂၄ နာရီ အလိုအလျောက် စောင့်ကြည့်ပြီး စီမံပေးတဲ့ <b>Group Guardian Bot</b> ဖြစ်ပါတယ်။\n\n"
            f"{pe('ban')} <b>Moderation</b> — Warn · Mute · Kick · Ban ကို Admin တွေ တစ်ချက်နှိပ်တည်း စီမံနိုင်\n"
            f"{pe('alert')} <b>Auto-Protection</b> — Link၊ Media၊ ဆဲစကား၊ Flood Spam တွေကို အလိုလိုဖျက်/ပိတ်\n"
            f"{pe('online')} <b>Welcome</b> — Member/Bot အသစ်ဝင်တိုင်း Profile ပုံနဲ့ လှလှပပ ကြိုဆို\n"
            f"{pe('afk')} <b>AFK</b> — Group Owner ကို Mention ရင် AFK စာ အလိုအလျောက်ပြန်\n"
            f"{pe('book')} <b>Rules &amp; Report</b> — စည်းကမ်းထုတ်ပြန်၊ ပြဿနာကို Admin အားလုံးဆီ တိုက်ရိုက်တိုင်ကြား\n"
            f"{pe('target')} <b>Filters</b> — စာလုံးတစ်လုံးတွေ့ရင် သတ်မှတ်ထားတဲ့အဖြေကို အလိုအလျောက်ပြန် · <b>Lock / Slow Mode / Approved</b> ပါ ပါပါတယ်\n\n"
            f"{pe('pin')} <b>စတင်အသုံးပြုနည်း</b>\n"
            f"<b>၁.</b> အောက်က <b>Group ထဲသို့ထည့်ရန်</b> ခလုတ်ကိုနှိပ်ပါ\n"
            f"<b>၂.</b> Bot ကို <b>Admin</b> ပေးပါ\n"
            f"<b>၃.</b> Group ထဲမှာ {code('/settings')} ရိုက်ပြီး ခလုတ်တွေနဲ့ ရွေးချယ်ပါ\n\n"
            f"{pe('eyes')} <i>အသေးစိတ်သိချင်တဲ့ အပိုင်းကို အောက်က ခလုတ်တွေနဲ့ နှိပ်ကြည့်ပါ။</i>")
    kb = [
        [btn("Group ထဲသို့ထည့်ရန်", url=add_to_group_url(), icon="plus", style="primary")],
        [btn("Moderation", "help:mod", icon="ban"), btn("Auto-Protection", "help:auto", icon="alert")],
        [btn("Welcome & Rules", "help:welcome", icon="online"), btn("Filters & Approved", "help:filters", icon="target")],
        [btn("AFK စနစ်", "help:afk", icon="afk"), btn("Tools", "help:tools", icon="stats")],
        [btn("Owner (Bot)", "help:owner", icon="crown"), btn("ဆက်သွယ်ရန်", url=f"https://t.me/{OWNER_USERNAME}", icon="chat")],
        [btn("ပိတ်မည်", "help:close", icon="close")],
    ]
    return text, kb

@command("help", scope="any")
async def help_cmd(event, args):
    text, kb = help_page("main")
    await reply(event, text, kb)

@callback("help")
async def cb_help(event, rest):
    page = rest or "main"
    if page == "close":
        await tg_delete(event.chat_id, event.query.msg_id)
        await event.answer()
        return
    text, kb = help_page(page)
    await tg_edit(event.chat_id, event.query.msg_id, text, kb)
    await event.answer()

async def send_rules(chat_id, group_id: int, reply_to: int | None = None):
    s = await get_settings(group_id)
    if not s.get("rules"):
        await tg_send(chat_id, f"{head('mailbox', 'No Rules Set Yet')}", reply_to=reply_to)
        return
    title = await get_group_title(group_id)
    await tg_send(chat_id, f"{head('book', 'Group Rules')} — {esc(title)}\n\n{s['rules']}", reply_to=reply_to)

@command("start", scope="any")
async def start_cmd(event, args):
    await _ensure_me()
    if event.is_private:
        if args.startswith("rules_"):
            try:
                await send_rules(event.chat_id, int(args[6:]), reply_to=event.id)
            except ValueError:
                pass
            return
        # plain /start, ?start=welcome and ?start=help all open the full Burmese intro
        await help_cmd(event, "")
        return
    text = (f"{head('online', 'BOD Manager')}\n\n"
            f"Bot က Online ဖြစ်နေပြီး ဒီ Group ကို ၂၄ နာရီ စောင့်ကြည့်ပေးနေပါတယ်။\n\n"
            f"{pe('info')} <i>လုပ်ဆောင်ချက်အားလုံးကို Bot DM မှာ Start နှိပ်ပြီး အသေးစိတ်ကြည့်နိုင်ပါတယ်။</i>")
    kb = [[btn("Bot ကို Start နှိပ်ပါ", url=start_dm_url("welcome"), icon="fire", style="primary")],
          [btn("အကူအညီ", "help:main", icon="book"), btn("စည်းကမ်းများ", url=start_dm_url(f"rules_{event.chat_id}"), icon="rules")],
          [btn("Settings", "set:open", icon="gear")]]
    await reply(event, text, kb)



# ============================================================
# ⚙️  SETTINGS PANEL  (inline buttons)
# ============================================================
TOGGLES = {
    "antilink":  ("Anti-Link",  "link"),
    "antimedia": ("Anti-Media", "eyes"),
    "badwords":  ("Bad Words",  "warn"),
    "antiflood": ("Anti-Flood", "bolt"),
    "welcome":   ("Welcome",    "party"),
    "reminder":  ("Reminder",   "alert"),
    "cleanservice": ("Clean Service", "delete"),
    "blockchinese": ("Block Chinese", "globe"),
}
WARN_ACTIONS = ["mute", "kick", "ban"]

def settings_text(title: str) -> str:
    return (f"{head('gear', 'Group Settings')}\n\n<b>Group:</b> {code(title)}\n\n"
            f"Tap a feature to switch it on/off.  Green = ON, red = OFF.\n"
            f"<i>Clean Service = \"X joined / left\" service messages get deleted.\n"
            f"Block Chinese = Chinese-character messages get deleted + the sender is muted.\n"
            f"Rules, welcome text, extra bad words: {code('/setrules')} · {code('/setwelcome')} · {code('/addword')}</i>")

def settings_kb(s: dict):
    def tog(key):
        label, icon = TOGGLES[key]
        on = bool(s.get(key))
        return btn(f"{label}: {'ON' if on else 'OFF'}", f"set:{key}", icon=icon, style="success" if on else "danger")
    return [
        [tog("antilink"), tog("antimedia")],
        [tog("badwords"), tog("antiflood")],
        [tog("welcome"), tog("reminder")],
        [tog("cleanservice"), tog("blockchinese")],
        [btn("−", "set:wl-"), btn(f"Warn limit: {s['warn_limit']}", "set:noop", icon="warn"), btn("+", "set:wl+")],
        [btn(f"At limit: {str(s['warn_action']).upper()}", "set:wa", icon="hammer")],
        [btn("Help", "help:main", icon="book"), btn("Close", "set:close", icon="close")],
    ]

async def render_settings(chat_id: int, message_id: int):
    s = await get_settings(chat_id)
    await tg_edit(chat_id, message_id, settings_text(await get_group_title(chat_id)), settings_kb(s))

@command("settings", perm="admin")
async def settings_cmd(event, args):
    s = await get_settings(event.chat_id)
    await reply(event, settings_text(await get_group_title(event.chat_id)), settings_kb(s))

@callback("set")
async def cb_set(event, rest):
    chat_id = event.chat_id
    if not await is_admin(chat_id, event.sender_id):
        await deny(event)
        return
    msg_id = event.query.msg_id
    s = await get_settings(chat_id)
    if rest == "close":
        await tg_delete(chat_id, msg_id)
        await event.answer()
        return
    if rest == "noop":
        await event.answer()
        return
    if rest == "open":
        await render_settings(chat_id, msg_id)
        await event.answer()
        return
    if rest == "new":                       # pressed on a photo message -> open the panel as a new message
        await tg_send(chat_id, settings_text(await get_group_title(chat_id)), settings_kb(s))
        await event.answer()
        return
    if rest in TOGGLES:
        new = not bool(s.get(rest))
        await set_setting(chat_id, **{rest: new})
        await event.answer(f"{TOGGLES[rest][0]} {'enabled' if new else 'disabled'}")
    elif rest in ("wl+", "wl-"):
        cur = int(s["warn_limit"])
        new = max(2, min(10, cur + (1 if rest == "wl+" else -1)))
        if new == cur:
            await event.answer("Limit must be between 2 and 10.")
            return
        await set_setting(chat_id, warn_limit=new)
        await event.answer(f"Warn limit: {new}")
    elif rest == "wa":
        cur = str(s.get("warn_action", "mute"))
        nxt = WARN_ACTIONS[(WARN_ACTIONS.index(cur) + 1) % len(WARN_ACTIONS)] if cur in WARN_ACTIONS else "mute"
        await set_setting(chat_id, warn_action=nxt)
        await event.answer(f"Action at limit: {nxt}")
    else:
        await event.answer()
        return
    await render_settings(chat_id, msg_id)


# ============================================================
# 🔇  MUTE / UNMUTE / WARN / KICK / BAN
# ============================================================
@command("mute", perm="admin")
@trigger(*MUTE_TRIGGERS, perm="admin")
async def mute_cmd(event, args):
    tid, rest = await target_and_rest(event)
    seconds = 0
    tok = rest.split()[0] if rest else ""
    if tok:
        seconds = parse_duration(tok) or 0
    err = await protect_check(event, tid, allow_bots=False)
    if err:
        await notice(event, err)
        return
    name = await get_user_name(tid)
    ok, text = await mute_flow(event.chat_id, event.sender_id, tid, name, seconds)
    kb = [[btn("Unmute", f"mod:unmute:{tid}", icon="unmute", style="success")]] if ok else None
    await reply(event, text, kb)

@command("unmute", perm="admin")
@trigger(*UNMUTE_TRIGGERS, perm="admin")
async def unmute_cmd(event, args):
    tid, _ = await target_and_rest(event)
    if tid is None or tid < 0:
        await notice(event, f"{head('warn', 'Target Required')}\n\nReply to a member, mention them by name, or use <code>@username</code> / user ID.")
        return
    try:
        await do_unmute(event.chat_id, tid)
    except Exception as e:
        await notice(event, perm_error(e))
        return
    name = await get_user_name(tid)
    await reply(event, f"{head('unmute', 'Member Unmuted')}\n\n<b>Target:</b> {make_mention(name, tid)}")

@command("warn", perm="admin")
async def warn_cmd(event, args):
    tid, rest = await target_and_rest(event)
    err = await protect_check(event, tid)
    if err:
        await notice(event, err)
        return
    reason = (rest or "no reason").strip()[:200]
    text, kb = await warn_flow(event.chat_id, tid, reason)
    await reply(event, text, kb)

@command("unwarn", perm="admin")
async def unwarn_cmd(event, args):
    tid, _ = await target_and_rest(event)
    if tid is None or tid < 0:
        await notice(event, f"{head('warn', 'Reply Required')}\n\nReply to a member or use <code>@user</code>.")
        return
    new = await _remove_warn(event.chat_id, tid)
    if new is None:
        await notice(event, head("info", "No Warnings Found"))
        return
    name = await get_user_name(tid)
    await reply(event, f"{head('check', 'Warning Removed')}\n\n<b>Member:</b> {make_mention(name, tid)}\n<b>Updated Count:</b> {code(new)}")

async def _remove_warn(chat_id: int, tid: int):
    doc = await warns_col.find_one({"chat_id": chat_id, "user_id": tid})
    if not doc or not doc.get("count"):
        return None
    new = int(doc["count"]) - 1
    if new <= 0:
        await warns_col.delete_one({"chat_id": chat_id, "user_id": tid})
        return 0
    await warns_col.update_one({"chat_id": chat_id, "user_id": tid}, {"$set": {"count": new}, "$pop": {"reasons": 1}})
    return new

@command("warns", perm="any")
async def warns_cmd(event, args):
    tid, _ = await target_and_rest(event)
    if tid is None or tid < 0:
        tid = event.sender_id
    doc = await warns_col.find_one({"chat_id": event.chat_id, "user_id": tid})
    name = await get_user_name(tid)
    if not doc or not doc.get("count"):
        await reply(event, f"{head('check', 'Clean Record')}\n\n{make_mention(name, tid)}", ttl=60)
        return
    s = await get_settings(event.chat_id)
    lines = [f"{head('warn', 'Warnings')} — {make_mention(name, tid)}\n",
             f"<b>Total:</b> {code(doc['count'])} / {code(s['warn_limit'])}\n"]
    for r in doc.get("reasons", [])[-5:]:
        lines.append(f"• {code(r)}")
    await reply(event, "\n".join(lines), ttl=60)

@command("kick", perm="admin")
@trigger(*TRG_KICK, perm="owner")
async def kick_cmd(event, args):
    tid, _ = await target_and_rest(event)
    err = await protect_check(event, tid)
    if err:
        await notice(event, err)
        return
    try:
        await do_kick(event.chat_id, tid)
    except Exception as e:
        await notice(event, perm_error(e))
        return
    name = await get_user_name(tid)
    await reply(event, f"{head('kick', 'Member Kicked')}\n\n<b>Target:</b> {make_mention(name, tid)}\n<b>Can rejoin after:</b> {code(fmt_secs(KICK_BAN_SECONDS))}")

@command("ban", perm="admin")
@trigger(*TRG_BAN, perm="owner")
async def ban_cmd(event, args):
    tid, _ = await target_and_rest(event)
    err = await protect_check(event, tid)
    if err:
        await notice(event, err)
        return
    try:
        await do_ban(event.chat_id, tid)
    except Exception as e:
        await notice(event, perm_error(e))
        return
    name = await get_user_name(tid)
    await reply(event, f"{head('ban', 'Member Banned')}\n\n<b>Target:</b> {make_mention(name, tid)}",
                [[btn("Unban", f"mod:unban:{tid}", icon="unlock", style="success")]])

@command("unban", perm="admin")
async def unban_cmd(event, args):
    tid, _ = await target_and_rest(event)
    if tid is None or tid < 0:
        await notice(event, f"{head('warn', 'Target Required')}\n\nReply, <code>@user</code> or user ID.")
        return
    try:
        await do_unmute(event.chat_id, tid)
    except Exception as e:
        await notice(event, perm_error(e))
        return
    name = await get_user_name(tid)
    await reply(event, f"{head('check', 'Member Unbanned')}\n\n<b>Target:</b> {make_mention(name, tid)}")

@callback("mod")
async def cb_mod(event, rest):
    chat_id = event.chat_id
    if not await is_admin(chat_id, event.sender_id):
        await deny(event)
        return
    action, _, uid_s = rest.partition(":")
    try:
        tid = int(uid_s)
    except ValueError:
        await event.answer()
        return
    admin_name = await get_user_name(event.sender_id)
    by = f"<i>by {make_mention(admin_name, event.sender_id)}</i>"
    try:
        if action == "unmute":
            await do_unmute(chat_id, tid)
            await edit_append(event, f"{head('unmute', 'Unmuted')} {by}")
        elif action == "unban":
            await do_unmute(chat_id, tid)
            await edit_append(event, f"{head('check', 'Unbanned')} {by}")
        elif action == "unwarn":
            new = await _remove_warn(chat_id, tid)
            await edit_append(event, f"{head('check', 'Warning removed')} → {code(new if new is not None else 0)} {by}")
        else:
            await event.answer()
            return
        await event.answer("Done ✔")
    except Exception as e:
        await event.answer(str(e)[:150], alert=True)


# ============================================================
# 📌  PIN / UNPIN / PURGE / ADMINS / RELOAD
# ============================================================
@command("pin", perm="admin")
async def pin_cmd(event, args):
    if not event.is_reply:
        await notice(event, f"{head('pin', 'Reply to a message to pin it')}")
        return
    r = await event.get_reply_message()
    try:
        await bot(UpdatePinnedMessageRequest(event.chat_id, r.id, silent=False))
        await reply(event, head("pin", "Message Pinned"))
    except Exception as e:
        await notice(event, perm_error(e))

@command("unpin", perm="admin")
async def unpin_cmd(event, args):
    if not event.is_reply:
        await notice(event, f"{head('pin', 'Reply to a message to unpin it')}")
        return
    r = await event.get_reply_message()
    try:
        await bot(UpdatePinnedMessageRequest(event.chat_id, r.id, unpin=True))
        await reply(event, head("pin", "Message Unpinned"))
    except Exception as e:
        await notice(event, perm_error(e))

@command("purge", perm="admin")
async def purge_cmd(event, args):
    if not event.is_reply:
        await notice(event, head("delete", "Reply to the first message in the range"))
        return
    r = await event.get_reply_message()
    ids = list(range(r.id, event.id + 1))
    if len(ids) > PURGE_MAX:
        await notice(event, f"{head('warn', 'Range too large')}\n\nMax {code(PURGE_MAX)} messages per purge.")
        return
    deleted = 0
    for i in range(0, len(ids), 100):
        try:
            await bot.delete_messages(event.chat_id, ids[i:i + 100])
            deleted += len(ids[i:i + 100])
        except Exception:
            pass
    await tg_send(event.chat_id, f"{head('delete', 'Purge Complete')}\n\n<b>Messages Deleted:</b> {code(deleted)}", ttl=NOTICE_TTL)

@command("admins")
async def admins_cmd(event, args):
    admins = [a for a in await get_admin_list(event.chat_id) if not a["bot"]]
    title = await get_group_title(event.chat_id)
    if not admins:
        await reply(event, head("mailbox", "No Admin Data"))
        return
    lines = [f"{head('admin', 'Group Administration')}\n", f"<b>Group:</b> {code(title)}\n<b>Admins:</b> {code(len(admins))}\n"]
    for i, a in enumerate(admins, 1):
        crown = f"{pe('crown')} " if a["creator"] else ""
        lines.append(f"{i}. {crown}{make_mention(a['name'], a['id'])} — {code(a['id'])}")
    await reply(event, "\n".join(lines))

@command("reload", perm="admin")
async def reload_cmd(event, args):
    _admin_cache.pop(event.chat_id, None)
    _settings_cache.pop(event.chat_id, None)
    n = len(await get_admin_ids(event.chat_id))
    await notice(event, f"{head('refresh', 'Refreshed')}\n\n<b>Admins found:</b> {code(n)}")


# ============================================================
# 📖  RULES / WELCOME / WORDS
# ============================================================
@command("rules")
async def rules_cmd(event, args):
    s = await get_settings(event.chat_id)
    if not s.get("rules"):
        await notice(event, head("mailbox", "No Rules Set Yet"))
        return
    await reply(event, f"{head('book', 'Group Rules')}\n\n{s['rules']}")

@command("setrules", perm="admin")
async def setrules_cmd(event, args):
    txt = await rich_arg(event)
    if not txt:
        await notice(event, f"{head('pencil', 'Usage')}\n\n{code('/setrules your rules...')} or reply to a message with {code('/setrules')}")
        return
    if len(txt) > 3500:
        await notice(event, f"{head('warn', 'Too long')}\n\nKeep rules under 3500 characters.")
        return
    await set_setting(event.chat_id, rules=txt)
    await reply(event, head("check", "Rules Saved"), [[btn("View rules", "rules:show", icon="book")]])

@command("clearrules", perm="admin")
async def clearrules_cmd(event, args):
    await set_setting(event.chat_id, rules="")
    await reply(event, head("delete", "Rules Cleared"))

@callback("rules")
async def cb_rules(event, rest):
    s = await get_settings(event.chat_id)
    if not s.get("rules"):
        await event.answer("No rules set yet.", alert=True)
        return
    await tg_send(event.chat_id, f"{head('book', 'Group Rules')}\n\n{s['rules']}", ttl=120)
    await event.answer()

@command("welcome", perm="admin")
async def welcome_toggle_cmd(event, args):
    s = await get_settings(event.chat_id)
    a = args.lower().strip()
    if a in ("on", "enable", "yes"):
        new = True
    elif a in ("off", "disable", "no"):
        new = False
    elif not a:
        new = not bool(s.get("welcome"))
    else:
        await notice(event, f"{head('warn', 'Usage')}\n\n{code('/welcome on|off')}")
        return
    await set_setting(event.chat_id, welcome=new)
    await reply(event, head("online", "Welcome Messages Enabled") if new else head("offline", "Welcome Messages Disabled"))

def default_welcome() -> str:
    """Default welcome caption for a new MEMBER (premium emoji from the registry)."""
    return (f"{pe('fire')} <b>ကြိုဆိုပါတယ်</b> {pe('fire')}\n\n"
            f"{pe('online')} <b>အမည်</b> : {{mention}}\n"
            f"{pe('id')} <b>ID</b> : <code>{{id}}</code>\n"
            f"{pe('stats')} <b>အဖွဲ့ဝင်စုစုပေါင်း</b> : <b>{{count}}</b> ဦး\n\n"
            f"{pe('pin')} <b>{{title}}</b> မှ နွေးထွေးစွာ ကြိုဆိုပါတယ်။\n"
            f"{pe('book')} စည်းကမ်းချက်တွေကို ဖတ်ပြီး ရင်းနှီးစွာ ပါဝင်ဆွေးနွေးပေးပါနော်။\n\n"
            f"{pe('info')} <i>Bot ရဲ့ လုပ်ဆောင်ချက်တွေကို သိရန် အောက်က ခလုတ်ကိုနှိပ်ပြီး Start လုပ်လိုက်ပါ။</i>")

def default_bot_welcome() -> str:
    """Default caption when a BOT is added to the group."""
    return (f"{pe('target')} <b>Bot အသစ် ဝင်ရောက်လာပါပြီ</b>\n\n"
            f"{pe('online')} <b>Bot</b> : {{mention}}\n"
            f"{pe('link')} <b>Username</b> : {{username}}\n"
            f"{pe('id')} <b>ID</b> : <code>{{id}}</code>\n\n"
            f"{pe('alert')} <b>သတိပြုရန်</b> — မသိတဲ့ Bot တွေကို Admin ရာထူးမပေးခင် ယုံကြည်ရတဲ့ Bot ဟုတ်မဟုတ် အရင်စစ်ပါ။\n"
            f"{pe('pin')} <b>{{title}}</b> ရဲ့ လုံခြုံရေးကို BOD Manager က စောင့်ကြည့်နေပါတယ်။")

async def render_welcome(chat_id: int, uid: int, name: str, tmpl: str | None = None,
                         ent=None, is_bot: bool = False) -> str:
    s = await get_settings(chat_id)
    count = await get_member_count(chat_id)
    if tmpl is None:
        tmpl = default_bot_welcome() if is_bot else (s.get("welcome_text") or default_welcome())
    uname = getattr(ent, "username", None)
    return render_template(tmpl, mention=make_mention(name, uid), name=esc(name),
                           username=esc(f"@{uname}") if uname else "—",
                           title=esc(await get_group_title(chat_id)),
                           count=count if count is not None else "—", id=uid)

@command("setwelcome", perm="admin")
async def setwelcome_cmd(event, args):
    txt = await rich_arg(event)
    if not txt:
        await notice(event, f"{head('pencil', 'Usage')}\n\n{code(EX_WELCOME)}\nPlaceholders: {code(PLACEHOLDERS)}")
        return
    if len(txt) > 3000:
        await notice(event, f"{head('warn', 'Too long')}\n\nKeep it under 3000 characters.")
        return
    await set_setting(event.chat_id, welcome_text=txt)
    sender = await event.get_sender()
    name = _full_name(sender) or "Member"
    preview = await render_welcome(event.chat_id, event.sender_id, name, txt, ent=sender)
    note = ""
    if _u16len(_to_plain(preview)) > WELCOME_CAPTION_MAX:
        note = (f"\n\n{pe('warn')} <i>စာသားက {WELCOME_CAPTION_MAX} လုံးထက်ကျော်နေလို့ Profile ပုံမပါဘဲ "
                f"စာတစ်ခုတည်း ပို့ပါလိမ့်မယ်။ ပုံနဲ့တွဲချင်ရင် စာတိုလိုက်ပါ။</i>")
    await reply(event, f"{head('check', 'Welcome Text Saved')}\n\n<i>Preview:</i>\n{preview}{note}")

@command("resetwelcome", perm="admin")
async def resetwelcome_cmd(event, args):
    await set_setting(event.chat_id, welcome_text="")
    await reply(event, head("check", "Welcome text reset to default"))

# ---------- profile photo -> welcome message ----------
_last_welcome: dict[int, list[int]] = {}      # chat_id -> welcome message ids (only the latest batch is kept)
_photo_sem = asyncio.Semaphore(3)             # at most 3 profile downloads at once (raid protection)
_bot_photo: bytes | None = None

def _u16len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2

async def fetch_profile_photo(entity) -> bytes | None:
    """Download an entity's current profile photo (None when it has none / hides it)."""
    if entity is None:
        return None
    try:
        async with _photo_sem:
            data = await bot.download_profile_photo(entity, file=bytes, download_big=True)
        return data or None
    except Exception as e:
        print(f"⚠️ profile photo: {type(e).__name__}: {e}")
        return None

def welcome_kb(chat_id: int):
    return [
        [btn("Bot ကို Start နှိပ်ပါ", url=start_dm_url("welcome"), icon="fire", style="primary")],
        [btn("စည်းကမ်းများ", url=start_dm_url(f"rules_{chat_id}"), icon="rules"),
         btn("အကူအညီ", url=start_dm_url("help"), icon="info")],
    ]

async def send_photo_or_text(chat_id: int, text: str, kb, ent=None, photo: bytes | None = None):
    """Photo + caption when a photo exists and the caption fits, otherwise a normal text message."""
    if photo is None and ent is not None:
        photo = await fetch_profile_photo(ent)
    if photo and _u16len(_to_plain(text)) <= WELCOME_CAPTION_MAX:
        msg = await tg_send_photo(chat_id, photo, text, kb)
        if msg:
            return msg
    return await tg_send(chat_id, text, kb)

async def send_welcome(chat_id: int, uid: int, name: str, ent=None, *, is_bot: bool = False):
    """Welcome one member/bot with their profile photo. Returns the sent message id (or None)."""
    s = await get_settings(chat_id)
    if not s.get("welcome"):
        return None
    text = await render_welcome(chat_id, uid, name, ent=ent, is_bot=is_bot)
    msg = await send_photo_or_text(chat_id, text, welcome_kb(chat_id), ent=ent)
    return msg["message_id"] if msg else None


@command("addword", perm="admin")
async def addword_cmd(event, args):
    words = [w.strip() for w in re.split(r"[,\n]", args) if w.strip()]
    if not words:
        await notice(event, f"{head('pencil', 'Usage')}\n\n{code('/addword word1, word2')}")
        return
    s = await get_settings(event.chat_id)
    cur = list(s.get("words", []))
    for w in words:
        if w not in cur:
            cur.append(w)
    await set_setting(event.chat_id, words=cur[:300])
    await notice(event, f"{head('check', 'Words Added')}\n\n<b>Custom words:</b> {code(len(cur))}")

@command("delword", perm="admin")
async def delword_cmd(event, args):
    words = {w.strip() for w in re.split(r"[,\n]", args) if w.strip()}
    s = await get_settings(event.chat_id)
    cur = [w for w in s.get("words", []) if w not in words]
    await set_setting(event.chat_id, words=cur)
    await notice(event, f"{head('check', 'Words Removed')}\n\n<b>Custom words:</b> {code(len(cur))}")

@command("badwords", perm="admin")
async def badwords_cmd(event, args):
    s = await get_settings(event.chat_id)
    words = s.get("words", [])
    shown = ", ".join(esc(w) for w in words) if words else "—"
    await reply(event, (f"{head('warn', 'Bad-Word Filter')}\n\n<b>Status:</b> {'ON' if s['badwords'] else 'OFF'}\n"
                        f"<b>Built-in words:</b> {code(len(BADWORDS))}\n<b>Custom words:</b> <tg-spoiler>{shown}</tg-spoiler>"),
                ttl=60)


# ============================================================
# 🔍  AUTO-MODERATION  (per-group: links, media, bad words, flood, tracked bots)
# ============================================================
LINK_REGEX = re.compile(r"(?:https?://|ftp://|www\.|t\.me/|telegram\.me/|tg://)", re.IGNORECASE)

def _has_link(message) -> bool:
    if not message:
        return False
    text = message.text or message.message or ""
    if LINK_REGEX.search(text):
        return True
    try:
        for ent in (getattr(message, "entities", None) or []):
            if isinstance(ent, (MessageEntityUrl, MessageEntityTextUrl)):
                return True
    except Exception:
        pass
    return False

def _contains_badword(text: str, extra=()) -> str | None:
    if not text:
        return None
    masked = clean_invisible(text)
    for safe in _BADWORD_SAFE_SORTED:
        if safe in masked:
            masked = masked.replace(safe, "▢" * len(safe))
    for bw in list(BADWORDS) + list(extra):
        if bw and bw in masked:
            return bw
    return None

badword_tracker: dict[tuple, list] = {}
_flood: dict[tuple, deque] = defaultdict(deque)
tracked_cache: set[tuple[int, int]] = set()          # (chat_id, bot_or_user_id)

# ============================================================
# 🚨  CHINESE / CJK AUTO-MUTE  (scam-spam protection)
# ============================================================
CHINESE_MUTE_SECONDS = 0     # 0 = permanent; e.g. 86400 = 24h

_CHINESE_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]{2,}")

def _has_chinese(text: str) -> bool:
    """True when the text contains 2+ CJK (Chinese) characters in a row."""
    return bool(text and _CHINESE_RE.search(clean_invisible(text)))

async def _auto_mute_chinese(event):
    chat_id, uid = event.chat_id, event.sender_id
    try:
        await event.delete()
    except Exception:
        pass
    try:
        await do_mute(chat_id, uid, CHINESE_MUTE_SECONDS)
    except Exception as e:
        await tg_send(chat_id, f"{head('cross', 'Action Failed')}\n\n{code(str(e))}", ttl=NOTICE_TTL)
        return
    name = await get_user_name(uid)
    await tg_send(chat_id,
        f"{head('mute', 'Auto-Muted (Chinese Spam)')}\n\n"
        f"{make_mention(name, uid)} — တရုတ်စာ / Spam ပို့လို့ အလိုအလျောက် Mute လုပ်လိုက်ပါတယ်။\n\n"
        f"<b>Duration:</b> {code(fmt_mute(CHINESE_MUTE_SECONDS))}",
        [[btn("Unmute", f"mod:unmute:{uid}", icon="unmute", style="success")]],
        ttl=LINK_NOTICE_TTL)

# Groups where Block Chinese is switched ON automatically (once). After that the /settings toggle decides,
# so an admin who turns it OFF is not overridden on the next restart.
CHINESE_BLOCK_GROUP_IDS = [-1003967256441]

async def _setup_chinese_block():
    for gid in CHINESE_BLOCK_GROUP_IDS:
        try:
            doc = await settings_col.find_one({"chat_id": gid})
            if doc and "blockchinese" in doc:
                continue                                    # already decided (on or off) -> leave it
            await settings_col.update_one({"chat_id": gid}, {"$set": {"blockchinese": True}}, upsert=True)
            _settings_cache.pop(gid, None)
            print(f"✅ blockchinese enabled for group {gid}")
        except Exception as e:
            print(f"⚠️ setup_chinese_block({gid}): {type(e).__name__}: {e}")

async def load_tracked():
    tracked_cache.clear()
    try:
        async for doc in tracked_bots_col.find({}):
            tracked_cache.add((doc["chat_id"], doc["bot_id"]))
    except Exception:
        pass

@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_group))
@safe_handler("moderation")
async def moderation_handler(event):
    await _moderate(event, edited=False)

@bot.on(events.MessageEdited(func=lambda e: e.is_group))
@safe_handler("moderation_edited")
async def moderation_edited_handler(event):
    await _moderate(event, edited=True)           # stops "post clean text, then edit in a link"

async def _moderate(event, edited: bool):
    chat_id, sender_id = event.chat_id, event.sender_id
    if sender_id is None:
        return
    my_id = await _ensure_me()
    if (chat_id, sender_id) in tracked_cache:
        try: await event.delete()
        except Exception: pass
        return
    if sender_id == my_id:
        return                                              # myself
    s = await get_settings(chat_id)
    # 🛡️ /strictmedia: runs BEFORE the admin / anonymous-admin exemptions, so admins are covered too.
    if s.get("strictmedia") and sender_id != OWNER_ID and await _strict_media_guard(event):
        return
    if sender_id < 0:
        return                                              # channel posts / anonymous admins (normal moderation skips them)
    if s.get("delsg") and await _check_sticker_gif(event):
        return                                              # 🎭 /delsg: sticker / GIF deleted
    if not (s["antilink"] or s["antimedia"] or s["badwords"] or s["antiflood"] or s.get("blockchinese")):
        return
    if await is_admin(chat_id, sender_id):
        return
    if sender_id in await get_approved(chat_id):
        return                                              # /approve'd members are trusted
    try:
        sender = await event.get_sender()
        if getattr(sender, "bot", False):
            return
    except Exception:
        pass
    # 🚨 Chinese spam -> delete + auto-mute (edited messages included; captions count too)
    if s.get("blockchinese") and event.raw_text and _has_chinese(event.raw_text):
        await _auto_mute_chinese(event)
        return
    if s["antiflood"] and not edited and await _check_flood(event):
        return
    if s["badwords"] and event.raw_text:
        await _check_badwords(event, s)
    if s["antilink"] or s["antimedia"]:
        await _check_media_link(event, s)

async def _check_flood(event) -> bool:
    chat_id, uid, now = event.chat_id, event.sender_id, _tm.time()
    dq = _flood[(chat_id, uid)]
    dq.append(now)
    while dq and now - dq[0] > FLOOD_WINDOW:
        dq.popleft()
    if len(dq) < FLOOD_MESSAGES:
        return False
    dq.clear()
    try:
        await do_mute(chat_id, uid, FLOOD_MUTE_SECONDS)
    except Exception:
        return False
    name = await get_user_name(uid)
    await tg_send(chat_id, (f"{head('bolt', 'Anti-Flood')}\n\n{make_mention(name, uid)} was muted "
                            f"({code(fmt_mute(FLOOD_MUTE_SECONDS))}) for sending messages too fast."),
                  [[btn("Unmute", f"mod:unmute:{uid}", icon="unmute", style="success")]])
    return True

async def _check_badwords(event, s):
    chat_id, sender_id = event.chat_id, event.sender_id
    if not _contains_badword(event.raw_text, s.get("words", [])):
        return
    name = await get_user_name(sender_id)
    mention = make_mention(name, sender_id)
    key, now = (chat_id, sender_id), _tm.time()
    history = [t for t in badword_tracker.get(key, []) if now - t < BADWORD_WINDOW_SECONDS]
    history.append(now)
    badword_tracker[key] = history
    if len(history) >= 2:
        try:
            await do_mute(chat_id, sender_id, BADWORD_MUTE_DURATION)
        except Exception as e:
            await tg_send(chat_id, f"{head('cross', 'Action Failed')}\n\n{code(str(e))}", reply_to=event.id, ttl=NOTICE_TTL)
            return
        expiry = datetime.fromtimestamp(now + BADWORD_MUTE_DURATION, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        await tg_send(chat_id,
            f"{head('mute', 'Language Restriction Activated')}\n\n"
            f"{mention} — your message contained prohibited language.\n\n"
            f"<b>Restriction:</b> Muted for 1 hour\n<b>Expires:</b> {code(expiry)}\n"
            f"<b>Reason:</b> Second violation within a 5-minute window\n\n"
            f"<i>Respect is the foundation of every healthy community.</i>",
            [[btn("Unmute", f"mod:unmute:{sender_id}", icon="unmute", style="success")]], reply_to=event.id)
        badword_tracker.pop(key, None)
        return
    await tg_send(chat_id,
        f"{head('warn', 'A Gentle Reminder')} {mention}\n\n"
        f"The message you just sent contains language that isn't welcome here.\n\n"
        f"Please be mindful — a second occurrence within the next <b>5 minutes</b> will result in a <b>1-hour mute</b>.\n\n"
        f"<i>Thank you for helping us keep this community welcoming.</i>",
        reply_to=event.id, ttl=60)

async def _check_media_link(event, s):
    msg, chat_id, sender_id = event.message, event.chat_id, event.sender_id
    if getattr(msg, "sticker", None) or getattr(msg, "gif", False):
        return
    try:
        if msg.document:
            for attr in (msg.document.attributes or []):
                if attr.__class__.__name__ == "DocumentAttributeAnimated":
                    return
    except Exception:
        pass
    via_bot = getattr(event, "via_bot_id", None) or getattr(msg, "via_bot_id", None)
    delete_media = bool(s["antimedia"] and (msg.photo or msg.video) and not via_bot)
    delete_link = bool(s["antilink"] and not via_bot and _has_link(msg))
    if not (delete_media or delete_link):
        return
    try:
        await event.delete()
    except Exception:
        pass
    if delete_link:
        name = await get_user_name(sender_id)
        await tg_send(chat_id,
            f"{head('cross', 'Link Sharing Restricted')}\n\n"
            f"{make_mention(name, sender_id)} — links are not permitted here for members. "
            f"Your message has been removed automatically.\n\n"
            f"{pe('admin')} <b>Admins:</b> {code(f'/mute {sender_id}')}\n"
            f"<i>နှိပ်လိုက်ရင် copy ကူးပြီးသား — Paste လုပ်ပြီး ပို့ပါ · Tap to copy</i>\n\n"
            f"<i>If this was an error, please contact an admin via /report.</i>", ttl=LINK_NOTICE_TTL)


# ============================================================
# 🎭  STICKER / GIF GUARD  (/delsg · /allow · /unallow · /allowed)
# ============================================================
# Why: raid scripts post NSFW stickers / GIFs so the group gets mass-reported.
# With /delsg ON every sticker and GIF is deleted (like Anti-Media does for photos/videos), EXCEPT:
#   • anything sent "via @inlinebot" (e.g. @gif)             • the bot owner and the group's creator
#   • members on this group's /allow list                      • other bots
# Only the group owner (creator) and the bot owner can use /delsg, /allow and /unallow.
sg_allowed_cache: dict[int, set[int]] = {}
_sg_notice_at: dict[tuple, float] = {}
_sg_nodel_warned: set[int] = set()

async def get_sg_allowed(chat_id: int) -> set[int]:
    if chat_id in sg_allowed_cache:
        return sg_allowed_cache[chat_id]
    ids: set[int] = set()
    try:
        async for d in sg_allowed_col.find({"chat_id": chat_id}):
            ids.add(d["user_id"])
    except Exception:
        return ids                                   # a failed read is never cached
    sg_allowed_cache[chat_id] = ids
    return ids

async def _sg_add(chat_id: int, uid: int, by: int):
    await sg_allowed_col.update_one({"chat_id": chat_id, "user_id": uid},
                                    {"$set": {"by": by, "at": datetime.now(timezone.utc)}}, upsert=True)
    (await get_sg_allowed(chat_id)).add(uid)

async def _sg_remove(chat_id: int, uid: int):
    await sg_allowed_col.delete_one({"chat_id": chat_id, "user_id": uid})
    (await get_sg_allowed(chat_id)).discard(uid)

async def _sg_can_manage(chat_id: int, user_id: int) -> bool:
    """Bot owner anywhere, or the creator of this group."""
    if user_id == OWNER_ID:
        return True
    go = await get_group_owner(chat_id)
    return bool(go and go["id"] == user_id)

def _is_sticker_or_gif(msg) -> bool:
    if not msg:
        return False
    if getattr(msg, "sticker", None) or getattr(msg, "gif", None):
        return True
    try:
        doc = getattr(msg, "document", None)
        if doc:
            for attr in (doc.attributes or []):
                if attr.__class__.__name__ in ("DocumentAttributeSticker", "DocumentAttributeAnimated"):
                    return True
    except Exception:
        pass
    return False

async def _check_sticker_gif(event) -> bool:
    """Called for every group message while /delsg is ON. True = it was a sticker/GIF and got deleted."""
    msg, chat_id, uid = event.message, event.chat_id, event.sender_id
    if not _is_sticker_or_gif(msg):                                   # cheap test first
        return False
    via_bot = getattr(event, "via_bot_id", None) or getattr(msg, "via_bot_id", None)
    if via_bot and not getattr(msg, "fwd_from", None):
        return False                                                  # "via @inlinebot" is accepted
    if uid in await get_sg_allowed(chat_id):
        return False                                                  # /allow'd member
    if await _sg_can_manage(chat_id, uid):
        return False                                                  # bot owner / group creator
    if DELSG_EXEMPT_ADMINS and await is_admin(chat_id, uid):
        return False
    try:
        if getattr(await event.get_sender(), "bot", False):
            return False                                              # bots are never touched
    except Exception:
        pass
    try:
        await event.delete()
    except Exception as e:
        if chat_id not in _sg_nodel_warned:                           # tell the group ONCE, not on every sticker
            _sg_nodel_warned.add(chat_id)
            print(f"⚠️ delsg: cannot delete in {chat_id}: {type(e).__name__}: {e}")
            await tg_send(chat_id, f"{head('warn', 'Bot ကို Admin ပေးပါ')}\n\n"
                                   f"Sticker / GIF ဖျက်ဖို့ <b>Delete messages</b> ခွင့်ပြုချက် လိုပါတယ်။ ပေးပြီးရင် အလိုအလျောက်အလုပ်လုပ်ပါလိမ့်မယ်။",
                          ttl=60)
        return False
    if DELSG_NOTICE:
        spawn(_sg_notify(chat_id, uid))
    return True

async def _sg_notify(chat_id: int, uid: int):
    """Short self-deleting notice (rate-limited so a raid does not turn into a wall of notices)."""
    now = _tm.time()
    if now - _sg_notice_at.get((chat_id, uid), 0) < DELSG_USER_COOLDOWN or \
       now - _sg_notice_at.get((chat_id, 0), 0) < DELSG_CHAT_COOLDOWN:
        return
    if len(_sg_notice_at) > 5000:
        _sg_notice_at.clear()
    _sg_notice_at[(chat_id, uid)] = _sg_notice_at[(chat_id, 0)] = now
    name = await get_user_name(uid)
    await tg_send(chat_id,
        f"{head('delete', 'Sticker / GIF ဖျက်လိုက်ပါတယ်')}\n\n"
        f"{make_mention(name, uid)} — ဒီ Group မှာ Sticker နဲ့ GIF ကို Owner ခွင့်ပြုထားသူတွေပဲ ပို့လို့ရပါတယ်။\n"
        f"<i>Inline bot (via @bot) ကနေ ပို့တာကတော့ ရပါတယ်။</i>",
        [[btn("Allow (Owner)", f"sg:allow:{uid}", icon="check", style="success")]],
        ttl=DELSG_NOTICE_TTL)

async def _sg_rights_warning(chat_id: int) -> str:
    """Extra line for /delsg when the bot is not allowed to delete messages here."""
    try:
        res = await api("getChatMember", chat_id=chat_id, user_id=await _ensure_me())
        if not res.get("ok"):
            return ""
        m = res.get("result") or {}
        if m.get("status") == "creator":
            return ""
        if m.get("status") != "administrator" or not m.get("can_delete_messages"):
            return (f"\n\n{head('warn', 'Bot ကို Admin ပေးပါ')}\n"
                    f"Bot မှာ <b>Delete messages</b> ခွင့်ပြုချက် မရှိသေးလို့ မဖျက်နိုင်သေးပါဘူး။")
    except Exception:
        pass
    return ""

async def _sg_owner_only(event):
    await notice(event, f"{head('crown', 'Group Owner Only')}\n\n"
                        f"ဒီ command ကို Group Owner (Group ဖန်တီးသူ) သာ သုံးလို့ရပါတယ်။")

_SG_ON  = ("", "on", "enable", "ဖွင့်")
_SG_OFF = ("off", "stop", "disable", "ပိတ်")

# ============================================================
# 🛡️  STRICT MEDIA GUARD  (/strictmedia on|off|status)  — bot owner only, per group
# ============================================================
# Deletes every photo / video / sticker / GIF / file in the groups where the bot owner switched it on -
# members AND admins. NOT touched: the bot owner, other bots, anything sent "via @inlinebot",
# voice messages, plain text and link previews.
_sm_nodel_warned: set[int] = set()

def _is_strict_media(msg) -> bool:
    """Photo / video / sticker / GIF / file / audio file = True. Voice messages, text and link previews = False."""
    if not msg:
        return False
    media = getattr(msg, "media", None)
    if media is None:
        return False
    kind = media.__class__.__name__
    if kind == "MessageMediaPhoto":
        return True
    if kind == "MessageMediaDocument":
        doc = getattr(media, "document", None)
        if not doc:
            return False
        for attr in (getattr(doc, "attributes", None) or []):
            if attr.__class__.__name__ == "DocumentAttributeAudio" and getattr(attr, "voice", False):
                return False                                          # 🎤 voice messages are allowed
        return True
    return False

async def _strict_media_guard(event) -> bool:
    """True = the message was media and got deleted."""
    msg = event.message
    if not _is_strict_media(msg):                                     # cheap test first
        return False
    via_bot = getattr(event, "via_bot_id", None) or getattr(msg, "via_bot_id", None)
    if via_bot and not getattr(msg, "fwd_from", None):
        return False                                                  # "via @inlinebot" is accepted
    try:
        if getattr(await event.get_sender(), "bot", False):
            return False                                              # bots are never touched
    except Exception:
        pass
    chat_id = event.chat_id
    try:
        await event.delete()
    except Exception as e:
        if chat_id not in _sm_nodel_warned:                           # warn the group once, not on every message
            _sm_nodel_warned.add(chat_id)
            print(f"⚠️ strictmedia: cannot delete in {chat_id}: {type(e).__name__}: {e}")
            await tg_send(chat_id, f"{head('warn', 'Admin Rights Needed')}\n\n"
                                   f"I need the <b>Delete messages</b> permission to remove media here.",
                          ttl=60)
        return False
    return True

async def _sm_rights_warning(chat_id: int) -> str:
    try:
        res = await api("getChatMember", chat_id=chat_id, user_id=await _ensure_me())
        if not res.get("ok"):
            return ""
        m = res.get("result") or {}
        if m.get("status") == "creator":
            return ""
        if m.get("status") != "administrator" or not m.get("can_delete_messages"):
            return (f"\n\n{head('warn', 'Admin Rights Needed')}\n"
                    f"I don't have the <b>Delete messages</b> permission yet, so I can't remove media.")
    except Exception:
        pass
    return ""

@command("strictmedia", perm="owner")
async def strictmedia_cmd(event, args):
    chat_id = event.chat_id
    s = await get_settings(chat_id)
    on = bool(s.get("strictmedia"))
    parts = (args or "").strip().lower().split()
    arg = parts[0] if parts else "status"
    if arg in ("on", "enable", "ဖွင့်"):
        if on:
            await notice(event, f"{head('info', 'Strict Media Guard')} — already ON")
            return
        await set_setting(chat_id, strictmedia=True)
        await reply(event,
            f"{head('lock', 'Strict Media Guard — ON')}\n\n"
            f"In this group every <b>photo, video, sticker, GIF and file</b> sent by members is now deleted — "
            f"<b>admins included</b>.\n\n"
            f"{pe('crown')} <b>Not deleted:</b> voice messages · bots · media sent via an inline bot · the bot owner\n"
            f"{pe('info')} Other groups are not affected.\n\n"
            f"Turn off: {code('/strictmedia off')}"
            + await _sm_rights_warning(chat_id))
        return
    if arg in ("off", "disable", "stop", "ပိတ်"):
        if not on:
            await notice(event, f"{head('info', 'Strict Media Guard')} — already OFF")
            return
        await set_setting(chat_id, strictmedia=False)
        await reply(event, f"{head('unlock', 'Strict Media Guard — OFF')}\n\nMedia is allowed again in this group.")
        return
    if arg in ("status", "စစ်"):
        await reply(event,
            f"{head('lock', 'Strict Media Guard')}\n\n"
            f"<b>Status:</b> {code('ON' if on else 'OFF')}\n"
            f"<b>Scope:</b> this group only\n"
            f"<b>Admins exempt:</b> {code('No')}\n"
            f"<b>Exempt:</b> bot owner · bots · via-bot media · voice messages\n\n"
            f"{code('/strictmedia on')} · {code('/strictmedia off')}")
        return
    await notice(event, f"{head('info', 'Usage')}\n\n"
                        f"{code('/strictmedia on')} · {code('/strictmedia off')} · {code('/strictmedia status')}")

@command("delsg")
async def delsg_cmd(event, args):
    chat_id = event.chat_id
    if not await _sg_can_manage(chat_id, event.sender_id):
        await _sg_owner_only(event)
        return
    s = await get_settings(chat_id)
    on = bool(s.get("delsg"))
    parts = (args or "").strip().lower().split()
    arg = parts[0] if parts else ""
    if arg in _SG_OFF:
        if not on:
            await notice(event, f"{head('info', 'Sticker / GIF Guard')} — ပိတ်ထားပြီးသားပါ")
            return
        await set_setting(chat_id, delsg=False)
        await reply(event, f"{head('unlock', 'Sticker / GIF Guard — ပိတ်လိုက်ပါပြီ')}\n\n"
                           f"Sticker နဲ့ GIF ကို ပြန်ပို့လို့ရပါပြီ။ ပြန်ဖွင့်ချင်ရင် {code('/delsg')}")
        return
    if arg in _SG_ON and not on:
        await set_setting(chat_id, delsg=True)
        await reply(event,
            f"{head('delete', 'Sticker / GIF Guard — ဖွင့်လိုက်ပါပြီ')}\n\n"
            f"ဒီ Group မှာ Sticker နဲ့ GIF ကို <b>ဘယ်သူပို့ပို့</b> ချက်ချင်းဖျက်ပါမယ် (Photo/Video ဖျက်သလိုပဲ)။\n\n"
            f"{pe('check')} <b>ခွင့်ပြုတာ</b>\n"
            f"• Inline bot (via @bot) ကနေပို့တာ\n"
            f"• Group Owner\n"
            f"• {code('/allow')} လုပ်ထားသူ — Reply / @username / User ID နဲ့ ထည့်ပါ\n\n"
            f"{code('/unallow')} · {code('/allowed')} · ပိတ်ချင်ရင် {code('/delsg off')}"
            + await _sg_rights_warning(chat_id))
        return
    if arg in _SG_ON or arg in ("status", "စစ်"):
        n = len(await get_sg_allowed(chat_id))
        await reply(event,
            f"{head('delete', 'Sticker / GIF Guard')}\n\n"
            f"<b>Status:</b> {code('ON' if on else 'OFF')}\n<b>/allow လုပ်ထားသူ:</b> {code(n)} ယောက်\n\n"
            f"{code('/delsg')} ဖွင့် · {code('/delsg off')} ပိတ် · {code('/allow')} ခွင့်ပြု · {code('/allowed')} စာရင်း")
        return
    await notice(event, f"{head('info', 'Usage')}\n\n{code('/delsg')} · {code('/delsg off')} · {code('/delsg status')}")

@command("allow")
async def allow_cmd(event, args):
    chat_id = event.chat_id
    if not await _sg_can_manage(chat_id, event.sender_id):
        await _sg_owner_only(event)
        return
    tid, _ = await target_and_rest(event)
    if tid is None:
        await notice(event, f"{head('warn', 'Target Required')}\n\nSticker/GIF ပို့ခွင့်ပေးမယ့်သူကို Reply လုပ်ပြီး {code('/allow')} ရိုက်ပါ၊ "
                            f"မဟုတ်ရင် {code('/allow @username')} / {code('/allow user_id')} သုံးပါ။")
        return
    if tid < 0:
        await notice(event, f"{head('warn', 'Not Allowed')}\n\nChannel / Anonymous sender ကို မထည့်နိုင်ပါဘူး။")
        return
    name = await get_user_name(tid)
    if await _sg_can_manage(chat_id, tid):
        await notice(event, f"{head('info', 'Owner')} — {make_mention(name, tid)} က ခွင့်ပြုပြီးသားပါ")
        return
    if tid in await get_sg_allowed(chat_id):
        await notice(event, f"{head('info', 'Already allowed')}\n\n{make_mention(name, tid)}")
        return
    await _sg_add(chat_id, tid, event.sender_id)
    hint = "" if (await get_settings(chat_id)).get("delsg") else f"\n<i>Guard က လောလောဆယ် ပိတ်ထားပါတယ် — {code('/delsg')} နဲ့ ဖွင့်ပါ။</i>"
    await reply(event, f"{head('check', 'Sticker / GIF ခွင့်ပြုပါပြီ')}\n\n<b>Member:</b> {make_mention(name, tid)}" + hint)

@command("unallow")
async def unallow_cmd(event, args):
    chat_id = event.chat_id
    if not await _sg_can_manage(chat_id, event.sender_id):
        await _sg_owner_only(event)
        return
    tid, _ = await target_and_rest(event)
    if tid is None or tid < 0:
        await notice(event, f"{head('warn', 'Target Required')}\n\nReply လုပ်ပြီး {code('/unallow')} ရိုက်ပါ၊ မဟုတ်ရင် {code('@username')} / user ID သုံးပါ။")
        return
    name = await get_user_name(tid)
    if tid not in await get_sg_allowed(chat_id):
        await notice(event, f"{head('info', 'Not in allow list')}\n\n{make_mention(name, tid)}")
        return
    await _sg_remove(chat_id, tid)
    await reply(event, f"{head('cross', 'Sticker / GIF ခွင့်ပြုချက် ရုပ်သိမ်းပါပြီ')}\n\n<b>Member:</b> {make_mention(name, tid)}")

@command("allowed", perm="admin")
async def allowed_cmd(event, args):
    chat_id = event.chat_id
    ids = sorted(await get_sg_allowed(chat_id))
    state = "ON" if (await get_settings(chat_id)).get("delsg") else "OFF"
    if not ids:
        await reply(event, f"{head('info', 'Sticker / GIF Allow List')}\n\n<b>Guard:</b> {code(state)}\nခွင့်ပြုထားသူ မရှိသေးပါဘူး။ {code('/allow')} နဲ့ ထည့်နိုင်ပါတယ်။")
        return
    lines = [f"• {make_mention(await get_user_name(u), u)}" for u in ids[:30]]
    more = f"\n<i>… နဲ့ နောက်ထပ် {len(ids) - 30} ယောက်</i>" if len(ids) > 30 else ""
    await reply(event, f"{head('check', 'Sticker / GIF Allow List')} ({len(ids)})\n<b>Guard:</b> {code(state)}\n\n" + "\n".join(lines) + more)

@callback("sg")
async def cb_sg(event, rest):
    """'Allow (Owner)' button under the deleted-sticker notice."""
    action, _, arg = rest.partition(":")
    chat_id = event.chat_id
    if not await _sg_can_manage(chat_id, event.sender_id):
        await deny(event, "Group Owner only.")
        return
    if action != "allow" or not arg.isdigit():
        await event.answer()
        return
    uid = int(arg)
    await _sg_add(chat_id, uid, event.sender_id)
    name = await get_user_name(uid)
    await event.answer("Allowed ✅")
    await tg_edit(chat_id, event.query.msg_id,
                  f"{head('check', 'Sticker / GIF ခွင့်ပြုပါပြီ')}\n\n<b>Member:</b> {make_mention(name, uid)}")


# ============================================================
# 👋  CHAT ACTIONS  (member / bot joins, this bot added or removed)
# ============================================================
async def release_legacy_captchas():
    """Captcha was removed. Anyone still muted by an old pending verification gets freed once, then the queue is cleared."""
    try:
        docs = [d async for d in captcha_col.find({})]
    except Exception:
        return
    for d in docs:
        try:
            await do_unmute(d["chat_id"], d["user_id"])
        except Exception:
            pass
        if d.get("msg_id"):
            await tg_delete(d["chat_id"], d["msg_id"])
    if docs:
        try:
            await captcha_col.delete_many({})
        except Exception:
            pass
        print(f"🔓 Released {len(docs)} member(s) left over from the old captcha.")

async def _bot_profile_photo() -> bytes | None:
    global _bot_photo
    if _bot_photo is None:
        try:
            me = await bot.get_me()
        except Exception:
            return None
        _bot_photo = await fetch_profile_photo(me) or b""
    return _bot_photo or None

async def on_bot_added(event):
    """This bot was added to a group: intro message with the bot's own profile photo."""
    chat_id = event.chat_id
    await register_group(chat_id)
    title = await get_group_title(chat_id)
    text = (f"{pe('online')} <b>BOD Manager အသင့်ဖြစ်ပါပြီ!</b>\n\n"
            f"<b>{esc(title)}</b> ကို ကာကွယ်စောင့်ရှောက်ပေးဖို့ ရောက်ရှိလာပါပြီ။\n\n"
            f"{pe('ban')} Warn · Mute · Kick · Ban\n"
            f"{pe('alert')} Anti-Link · Anti-Media · Bad Words · Anti-Flood\n"
            f"{pe('online')} Profile ပုံနဲ့ Welcome  ·  {pe('afk')} Owner AFK Auto-Reply\n\n"
            f"{pe('pin')} <b>စတင်ရန်</b>\n"
            f"<b>၁.</b> Bot ကို <b>Admin</b> ပေးပါ (Ban Users · Delete Messages · Pin Messages)\n"
            f"<b>၂.</b> Admin တွေက {code('/settings')} ရိုက်ပြီး ခလုတ်တွေနဲ့ ရွေးပါ")
    kb = [[btn("Settings", "set:new", icon="gear", style="primary"),
           btn("အကူအညီ", url=start_dm_url("help"), icon="book")],
          [btn("Bot ကို Start နှိပ်ပါ", url=start_dm_url("welcome"), icon="fire")]]
    await send_photo_or_text(chat_id, text, kb, photo=await _bot_profile_photo())

@bot.on(events.ChatAction())
@safe_handler("chat_action")
async def chat_action_handler(event):
    my_id = await _ensure_me()
    uids = list(getattr(event, "user_ids", None) or ([event.user_id] if event.user_id else []))
    if my_id in uids and (event.user_added or event.user_joined):
        await on_bot_added(event)
        return
    if my_id in uids and (event.user_left or event.user_kicked):
        await set_setting(event.chat_id, active=False)
        return
    joined = bool(event.user_joined or event.user_added)
    left = bool(event.user_left or event.user_kicked)
    if not event.is_group or not (joined or left):
        return
    s = await get_settings(event.chat_id)
    if s.get("cleanservice"):                               # remove the "X joined / left" service message
        try:
            await event.delete()
        except Exception:
            pass
    if not joined or not s["welcome"]:
        return
    targets = [u for u in uids if u != my_id][:WELCOME_MAX_PER_EVENT]
    if not targets:
        return
    users: dict[int, object] = {}
    try:
        for u in (await event.get_users() or []):
            users[u.id] = u
    except Exception:
        pass
    for mid in _last_welcome.pop(event.chat_id, []):        # keep the chat tidy: only the newest welcome stays
        await tg_delete(event.chat_id, mid)
    sent: list[int] = []
    for uid in targets:
        ent = users.get(uid)
        if ent is None:
            try:
                ent = await bot.get_entity(uid)
            except Exception:
                ent = None
        name = (_full_name(ent) if ent else "") or await get_user_name(uid)
        mid = await send_welcome(event.chat_id, uid, name, ent, is_bot=bool(getattr(ent, "bot", False)))
        if mid:
            sent.append(mid)
    if sent:
        _last_welcome[event.chat_id] = sent


# ============================================================
# 🚨  REPORT & REMINDER
# ============================================================
@command("report")
@trigger("report", perm="any")
async def report_cmd(event, args):
    is_slash = _is_cmd_text(event.raw_text)
    if not event.is_reply:
        if is_slash:
            await notice(event,
                f"{head('alert', 'Report a Message')}\n\nTo report inappropriate content:\n\n"
                f"• <b>Step 1:</b> Reply directly to the offending message\n• <b>Step 2:</b> Send {code('/report')}\n\n"
                f"All group admins will receive an alert immediately.\n\n"
                f"<i>Note: Each member may report once every 3 hours.</i>")
        return
    replied = await event.get_reply_message()
    if not replied:
        await notice(event, head("warn", "Unable to locate the message you replied to"))
        return
    user_id, chat_id, now = event.sender_id, event.chat_id, _tm.time()
    doc = await report_cooldown_col.find_one({"chat_id": chat_id, "user_id": user_id})
    if doc and now - float(doc.get("last_report", 0)) < REPORT_COOLDOWN_SECONDS and user_id != OWNER_ID:
        remaining = int(REPORT_COOLDOWN_SECONDS - (now - float(doc.get("last_report", 0))))
        await notice(event,
            f"{head('clock', 'Report Cooldown Active')}\n\nTo prevent spam, each member may report once every 3 hours.\n\n"
            f"<b>Time remaining:</b> {code(fmt_secs(remaining))}")
        return
    try:
        await report_cooldown_col.update_one({"chat_id": chat_id, "user_id": user_id}, {"$set": {"last_report": now}}, upsert=True)
    except Exception:
        pass

    admins = [a for a in await get_admin_list(chat_id) if not a["bot"]][:ADMIN_PING_LIMIT]
    admin_mentions = " ".join(make_mention(a["name"], a["id"]) for a in admins) or "—"
    reporter_name = _full_name(await event.get_sender()) or "User"
    target_id = replied.sender_id
    target_name = await get_user_name(target_id) if target_id else "Unknown"
    target_mention = make_mention(target_name, target_id) if target_id else "Unknown"

    if chat_id == OFFICIAL_GROUP_ID:
        try: await bot.forward_messages(OWNER_ID, replied.id, chat_id)
        except Exception: pass

    kb = []
    if target_id and target_id > 0 and not await is_admin(chat_id, target_id):
        kb.append([btn("Mute", f"rep:mute:{target_id}", icon="mute", style="danger"),
                   btn("Delete message", f"rep:del:{replied.id}", icon="delete")])
    else:
        kb.append([btn("Delete message", f"rep:del:{replied.id}", icon="delete")])
    kb.append([btn("Resolved", "rep:ok", icon="check", style="success")])

    await tg_send(chat_id,
        f"{head('alert', 'Report Received')}\n\n<b>Reporter:</b> {make_mention(reporter_name, user_id)}\n"
        f"<b>Reported User:</b> {target_mention}\n<b>Message ID:</b> {code(replied.id)}\n\n"
        f"<b>Alerting Admins:</b>\n{admin_mentions}\n\n<i>Admins: use the buttons below.</i>",
        kb, reply_to=replied.id)
    await reply(event, (f"{head('check', 'Report Submitted')}\n\nThank you for helping keep our community safe. "
                        f"Admins have been notified.\n\n<b>Next available report:</b> in 3 hours"), ttl=30)

@callback("rep")
async def cb_rep(event, rest):
    chat_id = event.chat_id
    if not await is_admin(chat_id, event.sender_id):
        await deny(event)
        return
    action, _, val = rest.partition(":")
    admin_name = await get_user_name(event.sender_id)
    by = f"<i>by {make_mention(admin_name, event.sender_id)}</i>"
    if action == "mute":
        tid = int(val)
        if await is_admin(chat_id, tid):
            await deny(event, "Admins cannot be muted.")
            return
        name = await get_user_name(tid)
        ok, text = await mute_flow(chat_id, event.sender_id, tid, name)
        if not ok:
            await event.answer(_to_plain(text)[:190], alert=True)
            return
        await edit_append(event, f"{head('mute', 'Muted')} {make_mention(name, tid)} {by}",
                          [[btn("Unmute", f"mod:unmute:{tid}", icon="unmute", style="success")]])
    elif action == "del":
        await tg_delete(chat_id, int(val))
        await edit_append(event, f"{head('delete', 'Message deleted')} {by}",
                          [[btn("Resolved", "rep:ok", icon="check", style="success")]])
    elif action == "ok":
        await edit_append(event, f"{head('check', 'Resolved')} {by}")
    await event.answer("Done ✔")

_last_reminder: dict[int, float] = {}

async def _reminder_targets() -> set[int]:
    targets, explicit = set(), set()
    try:
        async for d in settings_col.find({"reminder": {"$exists": True}}):
            explicit.add(d["chat_id"])
            if d["reminder"] and d.get("active", True):
                targets.add(d["chat_id"])
    except Exception:
        pass
    if OFFICIAL_GROUP_ID not in explicit:
        targets.add(OFFICIAL_GROUP_ID)
    return targets

async def background_loop():
    """Every minute: send due /report reminders and prune in-memory trackers."""
    await asyncio.sleep(60)
    while True:
        now = _tm.time()
        try:
            for chat_id in await _reminder_targets():
                last = _last_reminder.setdefault(chat_id, now)
                if now - last >= REPORT_REMINDER_SECONDS:
                    _last_reminder[chat_id] = now
                    await tg_send(chat_id,
                        f"{head('alert', 'Community Safety Reminder')}\n\n"
                        f"If you see content that violates our community guidelines — spam, inappropriate language, "
                        f"or anything that feels off — please report it:\n\n"
                        f"<b>1.</b> Reply to the offending message\n<b>2.</b> Send {code('/report')}\n\n"
                        f"All admins will be alerted immediately.\n\n<i>Each member may submit one report every 3 hours.</i>")
            for k in [k for k, dq in _flood.items() if not dq or now - dq[-1] > 60]:
                _flood.pop(k, None)
            for k in [k for k, v in badword_tracker.items() if not v or now - v[-1] > BADWORD_WINDOW_SECONDS]:
                badword_tracker.pop(k, None)
            for k in [k for k, v in afk_cooldown.items() if now - v > AFK_REPLY_COOLDOWN]:
                afk_cooldown.pop(k, None)
        except Exception as e:
            print(f"❌ [background_loop] {type(e).__name__}: {e}")
        await asyncio.sleep(60)


# ============================================================
# 🧰  MANAGER TOOLS  (ping · slowmode · approved users · filters)
# ============================================================
BOT_START_TIME = _tm.time()

# ---------- /ping ----------
@command("ping", scope="any")
async def ping_cmd(event, args):
    t0 = _tm.perf_counter()
    msg = await tg_send(event.chat_id, head("bolt", "Pinging…"), reply_to=event.id)
    if not msg:
        return
    ms = int((_tm.perf_counter() - t0) * 1000)
    up = fmt_secs(int(_tm.time() - BOT_START_TIME)) or "0s"
    await tg_edit(event.chat_id, msg["message_id"],
                  (f"{head('check', 'Pong!')}\n\n"
                   f"{pe('bolt')} <b>Latency:</b> {code(f'{ms} ms')}\n"
                   f"{pe('clock')} <b>Uptime:</b> {code(up)}"))

# ---------- /slowmode ----------
SLOW_ALLOWED = {0, 10, 30, 60, 300, 900, 3600}        # the only values Telegram accepts
_SLOW_RE = re.compile(r"^(\d+)\s*(s|m|h)$", re.I)

def _slow_seconds(tok: str) -> int | None:
    tok = (tok or "").strip().lower()
    if tok in ("off", "0", "disable", "ပိတ်"):
        return 0
    m = _SLOW_RE.match(tok)
    if not m:
        return None
    secs = int(m.group(1)) * {"s": 1, "m": 60, "h": 3600}[m.group(2).lower()]
    return secs if secs in SLOW_ALLOWED else None

@command("slowmode", perm="admin")
async def slowmode_cmd(event, args):
    tok = args.split()[0] if args.strip() else ""
    secs = _slow_seconds(tok) if tok else None
    if secs is None:
        await notice(event, (f"{head('clock', 'Slow Mode')}\n\n"
                             f"Member တစ်ယောက်စီ စာပို့ပြီး နောက်တစ်စောင်မပို့ခင် စောင့်ရမယ့်အချိန်ကို သတ်မှတ်ပါတယ်။\n\n"
                             f"{code('/slowmode 30s')}\n"
                             f"ရတဲ့တန်ဖိုးများ: {code('10s')} · {code('30s')} · {code('1m')} · {code('5m')} · "
                             f"{code('15m')} · {code('1h')} · {code('off')}"))
        return
    try:
        await bot(ToggleSlowModeRequest(event.chat_id, secs))
    except Exception as e:
        if "modified" in str(e).lower():
            await notice(event, f"{head('info', 'Already set')}\n\nSlow Mode က အဲဒီတန်ဖိုးအတိုင်း ရှိပြီးသားပါ။")
        else:
            await notice(event, perm_error(e))
        return
    if secs == 0:
        await reply(event, f"{head('online', 'Slow Mode ပိတ်လိုက်ပါပြီ')}")
    else:
        await reply(event, (f"{head('clock', 'Slow Mode ဖွင့်လိုက်ပါပြီ')}\n\n"
                            f"Member တစ်ယောက်စီ စာတစ်စောင်ပို့ပြီး <b>{code(fmt_secs(secs))}</b> စောင့်မှ နောက်တစ်စောင်ပို့လို့ရပါမယ်။\n"
                            f"<i>Admin တွေကို မထိခိုက်ပါဘူး။ ပိတ်ချင်ရင် {code('/slowmode off')}</i>"))

# ---------- approved (trusted) members ----------
approved_cache: dict[int, set[int]] = {}

async def get_approved(chat_id: int) -> set[int]:
    if chat_id in approved_cache:
        return approved_cache[chat_id]
    ids: set[int] = set()
    try:
        async for d in approved_col.find({"chat_id": chat_id}):
            ids.add(d["user_id"])
    except Exception:
        return ids                                   # a failed read is never cached
    approved_cache[chat_id] = ids
    return ids

@command("approve", perm="admin")
async def approve_cmd(event, args):
    tid, _ = await target_and_rest(event)
    err = await protect_check(event, tid)
    if err:
        await notice(event, err)
        return
    ids = await get_approved(event.chat_id)
    name = await get_user_name(tid)
    if tid in ids:
        await notice(event, f"{head('info', 'Already approved')}\n\n{make_mention(name, tid)}")
        return
    await approved_col.update_one({"chat_id": event.chat_id, "user_id": tid},
                                  {"$set": {"by": event.sender_id, "at": datetime.now(timezone.utc)}}, upsert=True)
    ids.add(tid)
    await reply(event, (f"{head('check', 'Approved')}\n\n<b>Member:</b> {make_mention(name, tid)}\n"
                        f"<i>Anti-Link · Anti-Media · Bad Words · Anti-Flood ကနေ ကင်းလွတ်ခွင့်ရပါပြီ။</i>"))

@command("unapprove", perm="admin")
async def unapprove_cmd(event, args):
    tid, _ = await target_and_rest(event)
    if tid is None or tid < 0:
        await notice(event, f"{head('warn', 'Target Required')}\n\nReply to a member, or use {code('@username')} / user ID.")
        return
    ids = await get_approved(event.chat_id)
    name = await get_user_name(tid)
    if tid not in ids:
        await notice(event, f"{head('info', 'Not approved')}\n\n{make_mention(name, tid)}")
        return
    await approved_col.delete_one({"chat_id": event.chat_id, "user_id": tid})
    ids.discard(tid)
    await reply(event, f"{head('cross', 'Approval removed')}\n\n<b>Member:</b> {make_mention(name, tid)}")

@command("approved", perm="admin")
async def approved_cmd(event, args):
    ids = sorted(await get_approved(event.chat_id))
    if not ids:
        await reply(event, f"{head('info', 'Approved Members')}\n\nယုံကြည်ရသူစာရင်း မရှိသေးပါဘူး။ {code('/approve')} နဲ့ ထည့်နိုင်ပါတယ်။")
        return
    lines = [f"• {make_mention(await get_user_name(u), u)}" for u in ids[:30]]
    more = f"\n<i>… နဲ့ နောက်ထပ် {len(ids) - 30} ယောက်</i>" if len(ids) > 30 else ""
    await reply(event, f"{head('check', 'Approved Members')} ({len(ids)})\n\n" + "\n".join(lines) + more)

# ---------- filters (keyword -> automatic reply) ----------
FILTER_MAX_PER_CHAT   = 100
FILTER_REPLY_COOLDOWN = 15
EX_FILTER = "/filter hello မင်္ဂလာပါ {mention}"
filters_cache: dict[int, dict[str, str]] = {}
filter_cooldown: dict[tuple, float] = {}
_FILTER_KEY_RE = re.compile(r'^(?:"([^"]{1,50})"|“([^”]{1,50})”|(\S{1,50}))\s*')

async def get_filters(chat_id: int) -> dict[str, str]:
    if chat_id in filters_cache:
        return filters_cache[chat_id]
    out: dict[str, str] = {}
    try:
        async for d in filters_col.find({"chat_id": chat_id}):
            out[d["key"]] = d["text"]
    except Exception:
        return out
    filters_cache[chat_id] = out
    return out

def _filter_matches(key: str, text: str) -> bool:
    if re.fullmatch(r"[a-z0-9_ ]+", key):            # latin keyword: whole word only ("hi" must not fire on "this")
        return re.search(r"(?<![a-z0-9_])" + re.escape(key) + r"(?![a-z0-9_])", text) is not None
    return key in text                                # Burmese etc. is written without spaces: substring

@command("filter", perm="admin")
async def filter_cmd(event, args):
    raw = event.message.message or ""
    m0 = re.match(r"\s*\S+\s*", raw)
    base = m0.end() if m0 else len(raw)
    m = _FILTER_KEY_RE.match(raw[base:])
    usage = (f"{head('pencil', 'Filter')}\n\nစာထဲမှာ စာလုံးတွေ့ရင် အလိုအလျောက် အဖြေပြန်ပါတယ်။\n\n"
             f"{code(EX_FILTER)}\n"
             f"စာတစ်စောင်ကို Reply လုပ်ပြီး {code('/filter စာလုံး')} လို့လည်း သုံးနိုင်ပါတယ်။\n"
             f"စာလုံးနှစ်လုံးထက်ပိုရင် Quote ခံပါ — {code('/filter “good morning” ...')}\n"
             f"Placeholders: {code('{mention} {name} {title} {id}')}")
    if not m:
        await notice(event, usage)
        return
    key = norm_text(m.group(1) or m.group(2) or m.group(3))
    content = html_from(event.message, base + m.end())
    if not content and event.is_reply:
        r = await event.get_reply_message()
        if r and (r.message or "").strip():
            content = message_html(r)
    if not key or not content:
        await notice(event, usage)
        return
    if len(content) > 3000:
        await notice(event, f"{head('warn', 'Too long')}\n\nKeep the reply under 3000 characters.")
        return
    flt = await get_filters(event.chat_id)
    if key not in flt and len(flt) >= FILTER_MAX_PER_CHAT:
        await notice(event, f"{head('warn', 'Filter limit reached')}\n\nအများဆုံး {FILTER_MAX_PER_CHAT} ခုပဲ ထားလို့ရပါတယ်။ {code('/stop စာလုံး')} နဲ့ တချို့ဖျက်ပါ။")
        return
    await filters_col.update_one({"chat_id": event.chat_id, "key": key},
                                 {"$set": {"text": content, "by": event.sender_id}}, upsert=True)
    flt[key] = content
    await reply(event, f"{head('check', 'Filter Saved')}\n\n<b>Keyword:</b> {code(key)}")

@command("filters")
async def filters_cmd(event, args):
    flt = await get_filters(event.chat_id)
    if not flt:
        await reply(event, f"{head('info', 'Filters')}\n\nFilter မရှိသေးပါဘူး။ Admin တွေက {code('/filter')} နဲ့ ထည့်နိုင်ပါတယ်။")
        return
    await reply(event, f"{head('target', 'Filters')} ({len(flt)})\n\n" + "\n".join(f"• {code(k)}" for k in sorted(flt)))

@command("stop", perm="admin")
async def stop_cmd(event, args):
    key = norm_text(args.strip().strip('"“”'))
    if not key:
        await notice(event, f"{head('pencil', 'Usage')}\n\n{code('/stop hello')}")
        return
    flt = await get_filters(event.chat_id)
    if key not in flt:
        await notice(event, f"{head('info', 'No such filter')}\n\n{code(key)}")
        return
    await filters_col.delete_one({"chat_id": event.chat_id, "key": key})
    flt.pop(key, None)
    await reply(event, f"{head('cross', 'Filter Removed')}\n\n<b>Keyword:</b> {code(key)}")

@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_group))
@safe_handler("filters")
async def filters_handler(event):
    text = event.raw_text or ""
    if not text or text[0] in CMD_PREFIXES:
        return
    flt = await get_filters(event.chat_id)
    if not flt:
        return
    low, now = norm_text(text), _tm.time()
    for key, content in flt.items():
        if not _filter_matches(key, low):
            continue
        ck = (event.chat_id, key)
        if now - filter_cooldown.get(ck, 0) < FILTER_REPLY_COOLDOWN:
            continue
        if len(filter_cooldown) > 5000:
            filter_cooldown.clear()
        filter_cooldown[ck] = now
        sender = await event.get_sender()
        name = _full_name(sender) or "Member"
        out = render_template(content, mention=make_mention(name, event.sender_id), name=esc(name),
                              title=esc(await get_group_title(event.chat_id)), id=event.sender_id)
        await tg_send(event.chat_id, out, reply_to=event.id)
        break                                          # at most one filter answer per message


# ============================================================
# 📴  AFK  (every group's owner  +  the bot owner)
# ============================================================
# A group's Owner = the creator of that group. When someone @mentions / replies to an owner who
# switched AFK on, the bot answers for them. The bot owner (Morgan) keeps working in every group.
afk_users: dict[int, dict] = {}             # user_id -> {"since": datetime, "reason": str}
afk_cooldown: dict[tuple, float] = {}       # (chat_id, sender_id, owner_id) -> last auto-reply time
_reply_author: dict[tuple, int | None] = {} # (chat_id, replied_msg_id) -> author id (saves API calls)

async def load_afk():
    afk_users.clear()
    try:
        async for d in afk_col.find({"enabled": True}):
            afk_users[d["user_id"]] = {"since": d.get("since") or datetime.now(timezone.utc),
                                       "reason": d.get("reason", "")}
    except Exception:
        pass

async def set_afk(uid: int, enabled: bool, reason: str = ""):
    if enabled:
        info = {"since": datetime.now(timezone.utc), "reason": reason}
        afk_users[uid] = info
        await afk_col.update_one({"user_id": uid}, {"$set": {"enabled": True, **info}}, upsert=True)
    else:
        afk_users.pop(uid, None)
        await afk_col.update_one({"user_id": uid}, {"$set": {"enabled": False}}, upsert=True)
    for k in [k for k in afk_cooldown if k[2] == uid]:
        afk_cooldown.pop(k, None)

def _mentions_in(message) -> tuple[set, set]:
    """(lower-case @usernames, user ids) mentioned in a message. Offsets are handled by Telethon (UTF-16 safe)."""
    names, ids = set(), set()
    try:
        for ent, txt in message.get_entities_text():
            kind = type(ent).__name__
            if kind == "MessageEntityMention":
                names.add(txt.lstrip("@").lower())
            elif kind == "MessageEntityMentionName":
                ids.add(ent.user_id)
    except Exception:
        pass
    raw = message.message or ""
    names.update(n.lower() for n in re.findall(r"@([A-Za-z0-9_]{4,32})", raw))
    return names, ids

async def _reply_author_id(event) -> int | None:
    rid = event.message.reply_to.reply_to_msg_id
    key = (event.chat_id, rid)
    if key in _reply_author:
        return _reply_author[key]
    uid = None
    try:
        r = await event.get_reply_message()
        uid = r.sender_id if r else None
    except Exception:
        pass
    if len(_reply_author) > 2000:
        _reply_author.clear()
    _reply_author[key] = uid
    return uid

def _is_real_reply(message) -> bool:
    rt = getattr(message, "reply_to", None)
    if not rt or not getattr(rt, "reply_to_msg_id", None):
        return False
    # in forum groups every topic message "replies" to the topic root - that is not a real reply
    if getattr(rt, "forum_topic", False) and not getattr(rt, "reply_to_top_id", None):
        return False
    return True

def afk_reply_text(label: str, info: dict) -> str:
    since = info.get("since") or datetime.now(timezone.utc)
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    elapsed = max(0, int((datetime.now(timezone.utc) - since).total_seconds()))
    text = (f"{head('afk', 'AFK Auto-Reply')}\n\n"
            f"{esc(AFK_EN_MSG.format(name=label))}\n\n{esc(AFK_MM_MSG.format(name=label))}\n\n")
    if info.get("reason"):
        text += f"{pe('info')} <b>အကြောင်းပြချက်:</b> {esc(info['reason'])}\n"
    text += f"{pe('clock')} <b>AFK ဖြစ်နေတာ:</b> {code(fmt_secs(elapsed))} ရှိပါပြီ"
    return text

@bot.on(events.NewMessage(incoming=True, func=lambda e: e.is_group))
@safe_handler("afk_mention")
async def afk_mention_handler(event):
    if not afk_users:
        return
    sender_id = event.sender_id
    my_id = await _ensure_me()
    if sender_id is None or sender_id == my_id:
        return
    msg, chat_id = event.message, event.chat_id
    names, ids = _mentions_in(msg)
    replied = _is_real_reply(msg)
    if not (names or ids or replied):
        return
    # who counts as "the owner" here: the bot owner (everywhere) + this group's creator
    cands: dict[int, dict] = {}
    if OWNER_ID in afk_users:
        cands[OWNER_ID] = {"name": OWNER_DISPLAY_NAME, "usernames": {OWNER_USERNAME.lower()}}
    if any(u != OWNER_ID for u in afk_users):
        go = await get_group_owner(chat_id)
        if go and go["id"] in afk_users:
            c = cands.setdefault(go["id"], {"name": go["name"], "usernames": set()})
            c["usernames"].update(go.get("usernames") or [])
    cands.pop(sender_id, None)                        # owners never get an AFK reply for talking about themselves
    if not cands:
        return
    reply_uid = await _reply_author_id(event) if replied else None
    hit = next((uid for uid, c in cands.items()
                if uid in ids or uid == reply_uid or (names & c["usernames"])), None)
    if hit is None:
        return
    now, key = _tm.time(), (chat_id, sender_id, hit)
    if now - afk_cooldown.get(key, 0) < AFK_REPLY_COOLDOWN:
        return
    afk_cooldown[key] = now
    await tg_send(chat_id, afk_reply_text(f"Owner {cands[hit]['name']}", afk_users[hit]), reply_to=event.id)

async def _afk_can_toggle(event) -> bool:
    """Bot owner anywhere; in groups only the group's creator; in DM anyone (it only matters where they own a group)."""
    if event.sender_id == OWNER_ID or event.is_private:
        return True
    go = await get_group_owner(event.chat_id)
    return bool(go and go["id"] == event.sender_id)

async def _afk_do(event, action: str, reason: str = ""):
    is_slash = _is_cmd_text(event.raw_text)
    if not await _afk_can_toggle(event):
        if is_slash:                                   # plain-text "afk" from a normal member stays silent
            await notice(event, f"{head('lock', 'Owner Only')}\n\nGroup Owner ကိုယ်တိုင်သာ AFK ကို ဖွင့်/ပိတ်လို့ရပါတယ်။")
        return
    uid = event.sender_id
    sender = await event.get_sender()
    label = OWNER_DISPLAY_NAME if uid == OWNER_ID else (_full_name(sender) or "Owner")
    if action == "on":
        reason = reason.strip()[:200]
        await set_afk(uid, True, reason)
        why = f"{pe('info')} <b>အကြောင်းပြချက်:</b> {esc(reason)}\n" if reason else ""
        await reply(event, (f"{head('afk', 'AFK Mode ဖွင့်လိုက်ပါပြီ')}\n\n"
                            f"{pe('check')} <b>{esc(label)}</b> ကို Mention / Reply လုပ်သူတွေကို AFK စာ အလိုအလျောက်ပြန်ပေးပါမယ်။\n"
                            f"{why}"
                            f"{pe('clock')} <b>Cooldown:</b> တစ်ယောက်ကို စက္ကန့် {AFK_REPLY_COOLDOWN} တစ်ခါ\n\n"
                            f"<i>ပြန်လာပြီဆိုရင် {code('afk off')} လို့ ရိုက်ပါ။</i>"))
    elif action == "off":
        await set_afk(uid, False)
        await reply(event, (f"{head('online', 'AFK Mode ပိတ်လိုက်ပါပြီ')}\n\n"
                            f"Online ပြန်ရောက်လာတာ ကြိုဆိုပါတယ်။ AFK Auto-Reply တွေ ရပ်သွားပါပြီ။"))
    else:
        info = afk_users.get(uid)
        status = f"{pe('afk')} Active" if info else f"{pe('online')} Inactive"
        since = ""
        if info:
            s0 = info["since"] if info["since"].tzinfo else info["since"].replace(tzinfo=timezone.utc)
            since = f"\n<b>စတင်ချိန်:</b> {code(s0.strftime('%Y-%m-%d %H:%M UTC'))}"
            if info.get("reason"):
                since += f"\n<b>အကြောင်းပြချက်:</b> {esc(info['reason'])}"
        await reply(event, f"{head('stats', 'AFK Status')}\n\n<b>လက်ရှိအခြေအနေ:</b> {status}{since}")

@command("afk", scope="any", perm="any")
async def afk_cmd(event, args):
    parts = args.strip().split(None, 1)
    word = parts[0].lower() if parts else ""
    if word == "on":
        await _afk_do(event, "on", parts[1] if len(parts) > 1 else "")
    elif word == "off":
        await _afk_do(event, "off")
    else:
        await _afk_do(event, "status")

@trigger("afk on", perm="any", scope="any")
async def afk_on(event, args):
    await _afk_do(event, "on")

@trigger("afk off", perm="any", scope="any")
async def afk_off(event, args):
    await _afk_do(event, "off")

@trigger("afk", perm="any", scope="any")
async def afk_status(event, args):
    await _afk_do(event, "status")


# ============================================================
# 👑  OWNER COMMANDS
# ============================================================
@command("lock", perm="admin")
@trigger(*TRG_LOCK, perm="owner")
async def lock_chat(event, args):
    try:
        await bot(EditChatDefaultBannedRightsRequest(event.chat_id, rights_mute()))
        await reply(event, f"{head('lock', 'Group Locked')}\n\nOnly admins can send messages now.",
                    [[btn("Unlock", "own:unlock", icon="unlock", style="success")]])
    except Exception as e:
        await notice(event, perm_error(e))

@command("unlock", perm="admin")
@trigger(*TRG_UNLOCK, perm="owner")
async def unlock_chat(event, args):
    try:
        await bot(EditChatDefaultBannedRightsRequest(event.chat_id, ChatBannedRights(until_date=0)))
        await reply(event, f"{head('unlock', 'Group Unlocked')}\n\nAll members can send again.")
    except Exception as e:
        await notice(event, perm_error(e))

@callback("own")
async def cb_owner(event, rest):
    if event.sender_id != OWNER_ID and not await is_admin(event.chat_id, event.sender_id):
        await deny(event, "Admins only.")
        return
    if rest == "unlock":
        try:
            await bot(EditChatDefaultBannedRightsRequest(event.chat_id, ChatBannedRights(until_date=0)))
            await edit_append(event, head("unlock", "Group Unlocked"))
        except Exception as e:
            await event.answer(str(e)[:150], alert=True)
            return
    await event.answer("Done ✔")

@trigger("adm", perm="owner")
async def adm_cmd(event, args):
    tid, _ = await target_and_rest(event)
    if tid is None or tid < 0:
        return
    try:
        await bot(EditAdminRequest(event.chat_id, tid, ChatAdminRights(
            change_info=False, post_messages=False, edit_messages=False, delete_messages=True, ban_users=False,
            invite_users=True, pin_messages=True, add_admins=False, anonymous=False, manage_call=False,
            other=False, manage_topics=False), rank="Moderator"))
        _admin_cache.pop(event.chat_id, None)
        name = await get_user_name(tid)
        await reply(event, (f"{head('shield', 'Moderator Granted')}\n\n<b>Member:</b> {make_mention(name, tid)}\n\n"
                            f"{pe('check')} Delete · Invite · Pin\n{pe('ban')} Ban · Change info · Add admins"))
    except Exception as e:
        await notice(event, perm_error(e))

async def _send_info(event, tid: int):
    try:
        u = await bot.get_entity(tid)
    except Exception:
        u = None
    name = (_full_name(u) if u else "") or str(tid)
    uname = f"@{u.username}" if u and getattr(u, "username", None) else "—"
    kind = "Bot" if u and getattr(u, "bot", False) else "User"
    prem = "Yes" if u and getattr(u, "premium", False) else "No"
    lines = [f"{head('info', 'User Info')}\n", f"<b>Name:</b> {make_mention(name, tid)}", f"<b>ID:</b> {code(tid)}",
             f"<b>Username:</b> {code(uname)}", f"<b>Type:</b> {kind}", f"<b>Premium:</b> {prem}"]
    if event.is_group:
        lines.append(f"<b>Admin here:</b> {'Yes' if await is_admin(event.chat_id, tid) else 'No'}")
        doc = await warns_col.find_one({"chat_id": event.chat_id, "user_id": tid})
        lines.append(f"<b>Warnings:</b> {code(doc['count'] if doc else 0)}")
    await reply(event, "\n".join(lines))

@trigger("?", perm="owner")
async def info_trigger(event, args):
    if event.is_reply:
        r = await event.get_reply_message()
        if r and r.sender_id:
            await _send_info(event, r.sender_id)

@command("info", scope="any", perm="any")
async def info_cmd(event, args):
    tid, _ = await target_and_rest(event)
    await _send_info(event, tid if tid and tid > 0 else event.sender_id)

@command("del", perm="owner")
@trigger(TRG_TRACK, perm="owner")
async def del_track_cmd(event, args):
    if not event.is_reply:
        await notice(event, (f"{head('delete', 'Bot Tracking System')}\n\nReply directly to a bot's message with "
                             f"{code('/del')} or {code(TRG_TRACK)}."))
        return
    r = await event.get_reply_message()
    if not r or not r.sender_id:
        await notice(event, head("warn", "Unable to identify the message sender"))
        return
    tid = r.sender_id
    try: sender = await bot.get_entity(tid)
    except Exception: sender = None
    is_bot = bool(sender and getattr(sender, "bot", False))
    username = getattr(sender, "username", None) if sender else None
    display = _full_name(sender) if sender else str(tid)
    try:
        await tracked_bots_col.update_one(
            {"bot_id": tid, "chat_id": event.chat_id},
            {"$set": {"bot_id": tid, "chat_id": event.chat_id, "username": username, "display_name": display,
                      "is_bot": is_bot, "added_by": event.sender_id, "added_at": datetime.now(timezone.utc)}}, upsert=True)
        tracked_cache.add((event.chat_id, tid))
    except Exception as e:
        await notice(event, f"{head('warn', 'Failed to save')}\n\n{code(e)}")
        return
    try: await r.delete()
    except Exception: pass
    uname = f" ({code('@' + username)})" if username else ""
    await reply(event, (f"{head('check', 'Auto-Delete Activated')}\n\n<b>Type:</b> {'Bot' if is_bot else 'User'}\n"
                        f"<b>Name:</b> {make_mention(display, tid)}{uname}\n<b>ID:</b> {code(tid)}"),
                [[btn("Stop tracking", f"trk:{tid}", icon="cross", style="danger")]])

@command("untrack", perm="owner")
async def untrack_cmd(event, args):
    if not args or not args.split()[0].isdigit():
        await notice(event, f"{head('warn', 'Usage')}\n\n{code('/untrack [id]')}")
        return
    tid = int(args.split()[0])
    res = await tracked_bots_col.delete_one({"bot_id": tid, "chat_id": event.chat_id})
    tracked_cache.discard((event.chat_id, tid))
    await reply(event, f"{head('check', 'Deactivated')}\n\nEntity {code(tid)} removed." if res.deleted_count else head("info", "Not Found"))

@callback("trk")
async def cb_track(event, rest):
    if event.sender_id != OWNER_ID:
        await deny(event, "Owner only.")
        return
    try:
        tid = int(rest)
    except ValueError:
        await event.answer()
        return
    await tracked_bots_col.delete_one({"bot_id": tid, "chat_id": event.chat_id})
    tracked_cache.discard((event.chat_id, tid))
    await edit_append(event, head("check", "Tracking stopped"))
    await event.answer("Done ✔")

@command("groups", scope="any", perm="owner")
async def groups_cmd(event, args):
    rows = []
    try:
        async for d in settings_col.find({"title": {"$exists": True}, "active": {"$ne": False}}):
            rows.append(d)
    except Exception:
        pass
    lines = [f"{head('globe', 'Groups using BOD Manager')}\n", f"<b>Total:</b> {code(len(rows))}\n"]
    for i, d in enumerate(rows[:40], 1):
        lines.append(f"{i}. {esc(str(d.get('title', '?')))} — {code(d['chat_id'])}")
    if len(rows) > 40:
        lines.append(f"… and {len(rows) - 40} more")
    await reply(event, "\n".join(lines))


# ============================================================
# 📣  /send  —  BROADCAST TO ALL GROUPS  (owner)
# ============================================================
# /send <text>      -> text goes to every group exactly as typed (bold / links / premium emoji kept)
# reply + /send     -> that message is copied as-is (photo / video / caption / premium emoji kept)
# You always get a preview + a Send / Cancel button first, so a typo never reaches every group.
BROADCAST_DELAY       = 0.07      # seconds between groups (Telegram allows ~30 messages / second overall)
BROADCAST_PENDING_TTL = 900       # the Send button stops working after 15 minutes
_pending_broadcasts: dict[str, dict] = {}
_broadcast_running = False

async def _broadcast_targets() -> list[tuple[int, str]]:
    """Every group the bot is still in (same list as /groups)."""
    seen, out = set(), []
    try:
        async for d in settings_col.find({"title": {"$exists": True}, "active": {"$ne": False}}):
            gid = d.get("chat_id")
            if gid and gid not in seen:
                seen.add(gid)
                out.append((gid, str(d.get("title") or gid)))
    except Exception as e:
        print(f"⚠️ broadcast targets: {type(e).__name__}: {e}")
    return out

async def _send_payload(chat_id, p: dict) -> tuple[bool, str, int | None]:
    """Send one broadcast to one chat -> (ok, error text, message_id)."""
    if p["mode"] == "copy":
        res = await api("copyMessage", chat_id=chat_id, from_chat_id=p["from_chat"], message_id=p["msg_id"])
    else:
        # _attempt = rich HTML first (premium emoji), then falls back to normal emoji / plain text
        res = await _attempt("sendMessage", {"chat_id": chat_id, "link_preview_options": {"is_disabled": True}},
                             p["html"], None)
    ok = bool(res.get("ok"))
    r = res.get("result") if ok else None
    mid = r.get("message_id") if isinstance(r, dict) else None
    return ok, (res.get("description") or ""), mid

@command("send", scope="any", perm="owner")
async def send_cmd(event, args):
    # drop expired drafts
    now = _tm.time()
    for k in [k for k, v in _pending_broadcasts.items() if now - v["ts"] > BROADCAST_PENDING_TTL]:
        _pending_broadcasts.pop(k, None)

    html = args_html(event.message)
    payload = None
    if html:
        raw = event.message.message or ""
        m = re.match(r"\s*\S+\s*", raw)
        if len(raw[m.end() if m else 0:]) > 4096:
            await reply(event, f"{head('cross', 'Too long')}\n\nTelegram message limit = 4096 characters.", ttl=NOTICE_TTL)
            return
        payload = {"mode": "html", "html": html}
    elif event.is_reply:
        r = await event.get_reply_message()
        if r:
            payload = {"mode": "copy", "from_chat": event.chat_id, "msg_id": r.id}
    if not payload:
        await reply(event,
            f"{head('bell', 'Broadcast — Group အားလုံးကို ပို့မယ်')}\n\n"
            f"• {code('/send စာသား')} — စာကို ရေးသလိုအတိုင်း (Bold · Link · Premium emoji ပါ) ပို့\n"
            f"• Message တစ်ခုကို Reply + {code('/send')} — ဓာတ်ပုံ/ဗီဒီယို/Caption ပါ အတိုင်းကူးပို့\n\n"
            f"<i>မပို့ခင် Preview ပြပြီး Send / Cancel ခလုတ်နဲ့ အတည်ပြုခိုင်းပါတယ်။</i>")
        return

    targets = await _broadcast_targets()
    if not targets:
        await reply(event, f"{head('info', 'No groups found')}", ttl=NOTICE_TTL)
        return
    ok, desc, preview_id = await _send_payload(event.chat_id, payload)       # exactly how it will look
    if not ok:
        await reply(event, f"{head('cross', 'Preview failed')}\n\n{code(desc or 'unknown error')}", ttl=30)
        return
    token = os.urandom(4).hex()
    _pending_broadcasts[token] = {**payload, "ts": now, "owner": event.sender_id}
    n = len(targets)
    await tg_send(event.chat_id,
        f"{head('bell', 'Broadcast ready')}\n\nအပေါ်က စာကို Group <b>{n}</b> ခုလုံးကို ပို့မလား?",
        [[btn(f"Send to {n} groups", f"bc:go:{token}", icon="check", style="success"),
          btn("Cancel", f"bc:no:{token}", icon="cross", style="danger")]],
        reply_to=preview_id)

@callback("bc")
async def cb_broadcast(event, rest):
    global _broadcast_running
    if event.sender_id != OWNER_ID:
        await deny(event, "Owner only.")
        return
    action, _, token = rest.partition(":")
    msg_id = event.query.msg_id
    p = _pending_broadcasts.pop(token, None)             # pop = a double tap can never send twice
    if not p or _tm.time() - p["ts"] > BROADCAST_PENDING_TTL:
        await event.answer("Expired or already used — run /send again.", alert=True)
        await tg_edit(event.chat_id, msg_id, head("clock", "Expired"), [])
        return
    if action != "go":
        await tg_edit(event.chat_id, msg_id, head("cross", "Broadcast cancelled"), [])
        await event.answer("Cancelled")
        return
    if _broadcast_running:
        _pending_broadcasts[token] = p                   # keep the draft, try again in a moment
        await event.answer("Another broadcast is still running.", alert=True)
        return
    await event.answer("Sending…")
    spawn(_run_broadcast(event.chat_id, msg_id, p))

async def _run_broadcast(chat_id, msg_id: int, p: dict):
    global _broadcast_running
    _broadcast_running = True
    sent, failed, total = 0, [], 0
    try:
        targets = await _broadcast_targets()
        total = len(targets)
        await tg_edit(chat_id, msg_id, f"{head('clock', 'Sending…')}\n\n<b>Groups:</b> {code(total)}", [])
        for i, (gid, title) in enumerate(targets, 1):
            ok, desc, _ = await _send_payload(gid, p)
            if ok:
                sent += 1
            else:
                failed.append((title, desc))
            if i % 25 == 0 and i < total:
                await tg_edit(chat_id, msg_id,
                              f"{head('clock', 'Sending…')}\n\n<b>Progress:</b> {code(f'{i}/{total}')}", [])
            await asyncio.sleep(BROADCAST_DELAY)
    except Exception as e:
        print(f"❌ broadcast: {type(e).__name__}: {e}")
        traceback.print_exc()
    finally:
        _broadcast_running = False
    lines = [f"{head('check', 'Broadcast finished')}\n",
             f"<b>Sent:</b> {code(f'{sent}/{total}')}"]
    if failed:
        lines.append(f"<b>Failed:</b> {code(len(failed))}")
        for title, desc in failed[:15]:
            lines.append(f"• {esc(title)} — <i>{esc(desc or 'error')}</i>")
        if len(failed) > 15:
            lines.append(f"… and {len(failed) - 15} more")
    await tg_edit(chat_id, msg_id, "\n".join(lines), [])


# ============================================================
# ✨  PREMIUM EMOJI TOOLS  (owner)
# ============================================================
def _custom_emojis(message) -> list[tuple[int, str]]:
    try:
        return [(ent.document_id, txt) for ent, txt in message.get_entities_text(MessageEntityCustomEmoji)]
    except Exception:
        return []

async def load_emoji_overrides():
    try:
        async for d in emoji_col.find({}):
            if d.get("key") in PREMIUM_EMOJI and d.get("id"):
                PREMIUM_EMOJI[d["key"]] = int(d["id"])
    except Exception:
        pass

@command("emojiid", scope="any", perm="owner")
async def emojiid_cmd(event, args):
    found = _custom_emojis(event.message)
    if event.is_reply:
        r = await event.get_reply_message()
        if r:
            found += _custom_emojis(r)
    if not found:
        await reply(event, (f"{head('sparkle', 'Premium Emoji IDs')}\n\nSend {code('/emojiid')} together with premium emoji "
                            f"(or reply to a message that has them) and I'll show their IDs."))
        return
    lines = [f"{head('sparkle', 'Premium Emoji IDs')}\n"]
    for pid, ch in found[:30]:
        lines.append(f'<tg-emoji emoji-id="{pid}">{esc(ch) or "▫️"}</tg-emoji>  {code(pid)}')
    await reply(event, "\n".join(lines))

@command("setemoji", scope="any", perm="owner")
async def setemoji_cmd(event, args):
    keys = re.findall(r"[A-Za-z_]+", args)
    emojis = _custom_emojis(event.message)
    if event.is_reply and not emojis:
        r = await event.get_reply_message()
        emojis = _custom_emojis(r) if r else []
    if not keys:
        await reply(event, (f"{head('sparkle', 'Set Premium Emoji')}\n\n"
                            f"{code('/setemoji crown 👑 shield 🛡')} — use <b>premium</b> emoji, keys and emoji in the same order.\n"
                            f"Or reply to a premium emoji with {code('/setemoji crown')}.\n\n"
                            f"See all keys with {code('/emojis')}."))
        return
    bad = [k for k in keys if k not in EMOJI_FALLBACK]
    if bad:
        await reply(event, f"{head('warn', 'Unknown key')}\n\n{code(', '.join(bad))}\nUse {code('/emojis')} to list valid keys.")
        return
    if len(keys) != len(emojis):
        await reply(event, (f"{head('warn', 'Mismatch')}\n\nYou gave {code(len(keys))} key(s) but {code(len(emojis))} premium emoji. "
                            f"They must match one-to-one."))
        return
    done = []
    for k, (pid, _ch) in zip(keys, emojis):
        PREMIUM_EMOJI[k] = pid
        await emoji_col.update_one({"key": k}, {"$set": {"key": k, "id": pid}}, upsert=True)
        done.append(f'{code(k)} → <tg-emoji emoji-id="{pid}">{EMOJI_FALLBACK[k]}</tg-emoji>')
    await reply(event, f"{head('check', 'Premium Emoji Saved')}\n\n" + "\n".join(done))

@command("resetemoji", scope="any", perm="owner")
async def resetemoji_cmd(event, args):
    keys = [k for k in re.findall(r"[A-Za-z_]+", args) if k in EMOJI_FALLBACK]
    if not keys:
        await reply(event, f"{head('warn', 'Usage')}\n\n{code('/resetemoji crown shield')}")
        return
    for k in keys:
        PREMIUM_EMOJI[k] = BUILTIN_EMOJI.get(k)
        await emoji_col.delete_one({"key": k})
    await reply(event, f"{head('check', 'Reset')}\n\n{code(', '.join(keys))}")

@command("emojis", scope="any", perm="owner")
async def emojis_cmd(event, args):
    have = [k for k in EMOJI_FALLBACK if PREMIUM_EMOJI.get(k)]
    miss = [k for k in EMOJI_FALLBACK if not PREMIUM_EMOJI.get(k)]
    coverage = f"{len(have)}/{len(EMOJI_FALLBACK)}"
    text = (f"{head('sparkle', 'Premium Emoji Coverage')}\n\n<b>Set:</b> {code(coverage)}\n\n"
            f"{pe('check')} <b>Have:</b>\n" + " ".join(f"{pe(k)}{code(k)}" for k in have) +
            f"\n\n{pe('cross')} <b>Missing</b> (showing the normal emoji until you set them):\n" +
            " ".join(f"{EMOJI_FALLBACK[k]}{code(k)}" for k in miss) +
            f"\n\n<i>Add one with {code('/setemoji key')} + a premium emoji.</i>")
    await reply(event, text)


# ============================================================
# 📊  STATS / ID / MUTE COUNT
# ============================================================
@command("stats", perm="admin")
async def stats_cmd(event, args):
    title = await get_group_title(event.chat_id)
    admins = [a for a in await get_admin_list(event.chat_id) if not a["bot"]]
    count = await get_member_count(event.chat_id)
    s = await get_settings(event.chat_id)
    def st(k): return pe("on") if s.get(k) else pe("off")
    go = await get_group_owner(event.chat_id)
    afk = f"{pe('afk')} Active" if (go and go["id"] in afk_users) else f"{pe('online')} Inactive"
    await reply(event, (f"{head('stats', 'Group Statistics')}\n\n<b>Group:</b> {code(title)}\n<b>ID:</b> {code(event.chat_id)}\n"
                        f"<b>Members:</b> {code(count if count is not None else '—')}\n<b>Admins:</b> {code(len(admins))}\n"
                        f"<b>Owner AFK:</b> {afk}\n\n"
                        f"{st('antilink')} Anti-Link   {st('antimedia')} Anti-Media   {st('badwords')} Bad Words\n"
                        f"{st('antiflood')} Anti-Flood   {st('welcome')} Welcome   {st('reminder')} Reminder"),
                [[btn("Settings", "set:open", icon="gear")]])

@command("id", scope="any")
async def id_cmd(event, args):
    if event.is_reply:
        r = await event.get_reply_message()
        if r and r.sender_id:
            name = await get_user_name(r.sender_id)
            await reply(event, (f"{head('id', 'User ID')}\n\n<b>Name:</b> {make_mention(name, r.sender_id)}\n"
                                f"<b>ID:</b> {code(r.sender_id)}\n<b>Msg ID:</b> {code(r.id)}"))
            return
    name = _full_name(await event.get_sender()) or "User"
    await reply(event, (f"{head('id', 'Chat Identification')}\n\n<b>You:</b> {make_mention(name, event.sender_id)}\n"
                        f"<b>Your ID:</b> {code(event.sender_id)}\n<b>Chat ID:</b> {code(event.chat_id)}"))

@command("mutecount", perm="admin")
async def mutecount_cmd(event, args):
    used = await get_mute_count(event.sender_id, event.chat_id)
    remaining = max(0, MUTE_DAILY_LIMIT - used)
    bar = "🟩" * min(used, MUTE_DAILY_LIMIT) + "⬜" * (MUTE_DAILY_LIMIT - min(used, MUTE_DAILY_LIMIT))
    await reply(event, (f"{head('stats', 'Your Mute Quota Today')}\n\n{bar}\n\n<b>Used:</b> {code(used)} / {code(MUTE_DAILY_LIMIT)}\n"
                        f"<b>Remaining:</b> {code(remaining)}\n<b>Resets:</b> UTC 00:00"), ttl=60)


# ============================================================
# 🌍  HEALTH CHECK & STARTUP
# ============================================================
async def _health(reader, writer):
    await reader.read(100)
    writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\n\r\nOK")
    await writer.drain()
    writer.close()

async def start_health_server():
    port = int(os.environ.get("PORT", 10000))
    try:
        srv = await asyncio.start_server(_health, "0.0.0.0", port)
        async with srv:
            await srv.serve_forever()
    except Exception:
        pass

async def startup():
    print("⏳ BOD Manager starting...")
    spawn(start_health_server())
    try:
        configure_fresh_session_dc(bot)
        await bot.start(bot_token=BOT_TOKEN)
        me = await _ensure_me()
        print(f"🤖 Bot connected: @{_my_username} (id={me})")
    except Exception as e:
        print(f"❌ Bot start failed: {e}")
        return

    await load_emoji_overrides()
    await _setup_chinese_block()
    await load_tracked()
    await release_legacy_captchas()
    await load_afk()
    spawn(background_loop())

    have = sum(1 for k in EMOJI_FALLBACK if PREMIUM_EMOJI.get(k))
    coverage = f"{have}/{len(EMOJI_FALLBACK)}"
    try:
        n_groups = await settings_col.count_documents({"title": {"$exists": True}, "active": {"$ne": False}})
    except Exception:
        n_groups = 0
    await tg_send(OWNER_ID,
        f"{head('online', 'BOD Manager Online')}\n\nAll systems operational.\n\n"
        f"<b>Groups:</b> {code(n_groups)}\n<b>Premium emoji set:</b> {code(coverage)}\n"
        f"<b>Tracked bots:</b> {code(len(tracked_cache))}")
    print("🚀 Ready.")
    await bot.run_until_disconnected()

if __name__ == "__main__":
    if _loop.is_closed():
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
    try:
        _loop.run_until_complete(startup())
    except KeyboardInterrupt:
        pass
    finally:
        try:
            _loop.close()
        except Exception:
            pass
