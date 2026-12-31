#!/usr/bin/env python3
"""
AERI GEN VIP v2.5
- /gen: pick category → send amount → deduct credits → send .txt
- 1 line = 1 credit (walang max limit — depende sa credits)
- Lifetime = 200 credits (one-time)
- No duplicates: INSERT OR IGNORE sa SQLite
- Upload .txt / URL clean: auto-categorize by domain
- Old stock preserved: SQLite + auto-backup + safety check
- Auto-announce sa channel pag may bagong stock
- Buy Credits: ₱10=1, ₱50=20k, ₱100=50k, ₱150=100k
"""
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import sqlite3, threading, time, os, random, string, sys, traceback, requests, shutil, io
from datetime import datetime
from pathlib import Path

# ══════════════════════ CONFIG ══════════════════════
BOT_TOKEN     = os.environ.get("BOT_TOKEN", "9179770770:AAFf2VZFf9TMKRGaeTb1YrP9Grcntt_mBew")
ADMIN_IDS     = set(int(x) for x in os.environ.get("ADMIN_IDS", "7266947118").split(",") if x.strip())
CHANNEL_ID    = os.environ.get("CHANNEL_ID", "@chninya")
CHANNEL_URL   = os.environ.get("CHANNEL_URL", "https://t.me/chninya")
LEGIT_URL     = os.environ.get("LEGIT_URL", "https://t.me/ligettt")
FEEDBACK_URL  = os.environ.get("FEEDBACK_URL", "https://t.me/txtwithinfo")
DB_PATH       = "aeri.db"
STOCK_DB      = "stocks.db"
VERSION       = "2.5.0"

START_COOLDOWN    = 5
CALLBACK_COOLDOWN = 1
DAILY_REWARD      = 50
MAX_UPLOAD_MB     = 20
CONTACT_ADMIN     = "@chninya"
LIFETIME_COST     = 200

STOCK_FILES      = {"garena": "garena.txt", "yahoo": "yahoo.txt", "gmail": "gmail.txt"}
STOCK_BACKUP_DIR = "stock_backups"
STOCK_NAMES      = {"garena": "🎮 Garena", "yahoo": "📧 Yahoo", "gmail": "📧 Gmail"}

CREDIT_PACKAGES = [
    {"peso": 50,  "credits": 20000,  "label": "Starter"},
    {"peso": 100, "credits": 50000,  "label": "Standard"},
    {"peso": 150, "credits": 100000, "label": "Premium"},
]

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ══════════════════════ MAIN DB ══════════════════════
def _init_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
        credits INTEGER DEFAULT 0, banned INTEGER DEFAULT 0, ban_until INTEGER DEFAULT 0,
        join_date INTEGER, last_active INTEGER, last_daily INTEGER DEFAULT 0,
        referrer_id INTEGER DEFAULT 0, total_spins INTEGER DEFAULT 0,
        lifetime INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS codes(
        code TEXT PRIMARY KEY, type TEXT DEFAULT 'BASIC', uses_left INTEGER DEFAULT 1,
        max_uses INTEGER DEFAULT 1, created_by INTEGER, created_at INTEGER,
        expires_at INTEGER DEFAULT 0, redeemed_count INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS receipts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, action TEXT,
        amount INTEGER DEFAULT 0, note TEXT, ts INTEGER);
    CREATE TABLE IF NOT EXISTS feedback(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, rating INTEGER DEFAULT 5,
        text TEXT, replied INTEGER DEFAULT 0, reply_text TEXT, ts INTEGER);
    CREATE TABLE IF NOT EXISTS referrals(
        id INTEGER PRIMARY KEY AUTOINCREMENT, referrer_id INTEGER,
        referred_id INTEGER UNIQUE, ts INTEGER);
    CREATE TABLE IF NOT EXISTS vouchers(
        code TEXT PRIMARY KEY, value INTEGER DEFAULT 0, uses_left INTEGER DEFAULT 1, created_at INTEGER);
    CREATE TABLE IF NOT EXISTS purchase_requests(
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT,
        peso INTEGER, credits INTEGER, status TEXT DEFAULT 'pending', ts INTEGER);
    CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT);
    """)
    # Migration: add lifetime column kung wala pa
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "lifetime" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN lifetime INTEGER DEFAULT 0")
    except Exception:
        pass
    conn.commit()
    return conn

DB = _init_db()
DB_LOCK = threading.RLock()

def db_exec(q, params=(), fetch=None):
    with DB_LOCK:
        c = DB.cursor()
        c.execute(q, params)
        r = c.fetchone() if fetch == "one" else (c.fetchall() if fetch == "all" else None)
        DB.commit()
        return r

def gs(key, default=None):
    row = db_exec("SELECT value FROM state WHERE key=?", (key,), "one")
    return row[0] if row else default

def ss(key, val):
    db_exec("INSERT INTO state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(val)))

def get_user(uid):
    row = db_exec("SELECT * FROM users WHERE user_id=?", (uid,), "one")
    if not row: return None
    keys = ["user_id","username","first_name","credits","banned","ban_until","join_date",
            "last_active","last_daily","referrer_id","total_spins","lifetime"]
    return dict(zip(keys, row))

def ensure_user(u):
    now = int(time.time())
    if not db_exec("SELECT user_id FROM users WHERE user_id=?", (u.id,), "one"):
        db_exec("INSERT INTO users(user_id,username,first_name,join_date,last_active) VALUES(?,?,?,?,?)",
                (u.id, u.username or "", u.first_name or "", now, now))
    else:
        db_exec("UPDATE users SET username=?, first_name=?, last_active=? WHERE user_id=?",
                (u.username or "", u.first_name or "", now, u.id))
    return get_user(u.id)

def add_receipt(uid, action, amount, note=""):
    db_exec("INSERT INTO receipts(user_id,action,amount,note,ts) VALUES(?,?,?,?,?)",
            (uid, action, amount, note, int(time.time())))

# ══════════════════════ HELPERS ══════════════════════
def is_admin(uid): return uid in ADMIN_IDS
def ts_str(t): return datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M") if t else "—"
def ago(t):
    if not t: return "—"
    d = int(time.time()) - t
    if d < 60: return f"{d}s"
    if d < 3600: return f"{d//60}m"
    if d < 86400: return f"{d//3600}h"
    return f"{d//86400}d"
def divider(): return "━━━━━━━━━━━━━━━━━━━━━━"
def safe_name(s, n=20):
    s = str(s or "?")
    return s if len(s) <= n else s[:n-1] + "…"

_COOLDOWNS = {}; _COOL_LOCK = threading.Lock()
def cooldown(uid, sec):
    now = time.time()
    with _COOL_LOCK:
        last = _COOLDOWNS.get(uid, 0)
        if now - last < sec:
            return False, int(sec - (now - last))
        _COOLDOWNS[uid] = now
        return True, 0

def is_member(uid):
    if not CHANNEL_ID: return True
    try:
        m = bot.get_chat_member(CHANNEL_ID, uid)
        return m.status in ("member", "administrator", "creator")
    except Exception:
        return True

def force_join_markup():
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("📢 Join Channel", url=CHANNEL_URL))
    mk.add(InlineKeyboardButton("✅ I've Joined", callback_data="check_join"))
    return mk

def gen_key(prefix="AERI"):
    chars = string.ascii_uppercase + string.digits
    parts = [''.join(random.choices(chars, k=4)) for _ in range(4)]
    return f"{prefix}-" + "-".join(parts)

LAST_MENU = {}

def welcome(user):
    u = get_user(user.id)
    maint = "🟢 OFF" if gs("maintenance","0") == "0" else "🔴 ON"
    ref   = "🟢 ON"  if gs("referral","0") == "1"  else "🔴 OFF"
    role  = "👑 <b>ADMIN</b>" if is_admin(user.id) else "👤 <b>USER</b>"
    life  = "♾️ <b>LIFETIME</b>" if (u or {}).get("lifetime") else "—"
    return (
        "╭────────────────────────╮\n"
        "  🎯 <b>AERI GEN VIP</b>  <code>v" + VERSION + "</code>\n"
        "╰────────────────────────╯\n\n"
        f"👋 Kumusta, <b>{safe_name(user.first_name)}</b>!\n"
        f"🎭 Role: {role}\n\n"
        "📊 <b>System Status</b>\n"
        f"├ 🛠️ Maintenance: {maint}\n"
        f"├ 🤝 Referral: {ref}\n"
        f"├ ♾️ Lifetime: {life}\n"
        f"└ 💰 Credits: <b>{(u or {}).get('credits', 0):,}</b>\n\n"
        "<i>Piliin ang option sa menu sa ibaba.</i>"
    )

def main_menu(uid):
    mk = InlineKeyboardMarkup(row_width=2)
    ref_txt = f"🤝 Referral: {'ON ✅' if gs('referral','0')=='1' else 'OFF ❌'}"
    mk.add(
        InlineKeyboardButton("📊 Stats",           callback_data="m:stats"),
        InlineKeyboardButton("⚡ Quick Stats",     callback_data="m:quick"),
        InlineKeyboardButton("👥 Users",           callback_data="m:users:1"),
        InlineKeyboardButton("🏆 Top List",        callback_data="m:top"),
        InlineKeyboardButton("🎁 Create Code",     callback_data="m:create_code"),
        InlineKeyboardButton("🎟️ Codes List",      callback_data="m:codes:1"),
        InlineKeyboardButton("🔑 Gen Free Keys",   callback_data="m:gen_keys"),
        InlineKeyboardButton("🎁 Free Keys",       callback_data="m:free_keys"),
        InlineKeyboardButton("💳 Give Credit",     callback_data="m:give_credit"),
        InlineKeyboardButton("🧾 Receipts",        callback_data="m:receipts:1"),
        InlineKeyboardButton("🚫 Banned",          callback_data="m:banned:1"),
        InlineKeyboardButton("📝 Feedback Log",    callback_data="m:feedback:1"),
        InlineKeyboardButton("📢 Broadcast",       callback_data="m:broadcast"),
        InlineKeyboardButton("🛠️ Maintenance",     callback_data="m:maintenance"),
        InlineKeyboardButton(ref_txt,              callback_data="m:referral"),
        InlineKeyboardButton("❓ Help",            callback_data="m:help"),
    )
    mk.row(
        InlineKeyboardButton("🎲 Generate Stock",  callback_data="g:menu"),
        InlineKeyboardButton("💰 Buy Credits",     callback_data="u:buy_credits"),
    )
    mk.row(
        InlineKeyboardButton("♾️ Lifetime (200)",  callback_data="u:lifetime"),
        InlineKeyboardButton("📤 Upload Stock",    callback_data="m:upload_stock"),
    )
    mk.row(
        InlineKeyboardButton("📦 Stock",              callback_data="m:stock"),
        InlineKeyboardButton("🧹 Clean Stock (URL)",  callback_data="m:clean_stock"),
    )
    mk.row(
        InlineKeyboardButton("💾 Backup Stock",       callback_data="m:backup_stock"),
        InlineKeyboardButton("👤 Profile",            callback_data="u:profile"),
    )
    mk.row(
        InlineKeyboardButton("🎁 Daily",   callback_data="u:daily"),
        InlineKeyboardButton("🎰 Spin",    callback_data="u:spin"),
    )
    mk.row(
        InlineKeyboardButton("🎫 Voucher", callback_data="u:voucher"),
        InlineKeyboardButton("💝 Gift",    callback_data="u:gift"),
        InlineKeyboardButton("📡 Status",  callback_data="s:status"),
    )
    mk.row(
        InlineKeyboardButton("🛡️ Legitimacy ↗", url=LEGIT_URL),
        InlineKeyboardButton("📢 Channel ↗",     url=CHANNEL_URL),
    )
    mk.row(InlineKeyboardButton("📝 Feedback ↗", url=FEEDBACK_URL))
    return mk

def back_row(target="main"):
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("🔙 Back", callback_data=f"back:{target}"))
    return mk

def paginate(items, page, per=8):
    total = max(1, (len(items) + per - 1) // per)
    page = max(1, min(page, total))
    s = (page-1)*per
    return items[s:s+per], page, total

def page_nav(prefix, page, total):
    btns = []
    if page > 1: btns.append(InlineKeyboardButton("◀ Prev", callback_data=f"{prefix}:{page-1}"))
    btns.append(InlineKeyboardButton(f"📄 {page}/{total}", callback_data="noop"))
    if page < total: btns.append(InlineKeyboardButton("Next ▶", callback_data=f"{prefix}:{page+1}"))
    btns.append(InlineKeyboardButton("🔙 Menu", callback_data="back:main"))
    return btns

def show(call, text, markup=None, new=False):
    cid, mid = call.message.chat.id, call.message.message_id
    uid = call.from_user.id
    if not new:
        try:
            bot.edit_message_text(text, cid, mid, reply_markup=markup, parse_mode="HTML")
            LAST_MENU[uid] = mid
            return
        except Exception:
            pass
    try: bot.delete_message(cid, mid)
    except Exception: pass
    m = bot.send_message(cid, text, reply_markup=markup)
    LAST_MENU[uid] = m.message_id

def toast(call, text, alert=False):
    try: bot.answer_callback_query(call.id, text, show_alert=alert)
    except Exception: pass

# ══════════════════════ STOCK SYSTEM ══════════════════════
_STOCK_LOCK = threading.RLock()
_STOCK_CONN = None

def stock_conn():
    global _STOCK_CONN
    if _STOCK_CONN is None:
        _STOCK_CONN = sqlite3.connect(STOCK_DB, check_same_thread=False)
        _STOCK_CONN.execute("CREATE TABLE IF NOT EXISTS stock_lines(line TEXT PRIMARY KEY, cat TEXT)")
        _STOCK_CONN.commit()
    return _STOCK_CONN

def normalize_line(raw):
    """
    Format:
      - gmail/yahoo: user@gmail.com:pass  (email:pass)
      - garena: user:pass (username lang, walang email)
    """
    if raw is None: return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="ignore")
    line = raw.strip().lstrip("\ufeff\ufffe")
    if not line or ":" not in line: return None
    a, _, b = line.partition(":")
    a, b = a.strip(), b.strip()
    if not a or not b: return None
    return f"{a}:{b}"

def classify_line(line, default="garena"):
    """Auto-categorize by domain. Garena = walang email (user:pass lang)."""
    low = line.lower()
    if "@yahoo." in low: return "yahoo"
    if "@gmail." in low: return "gmail"
    return default

def backup_stock(tag="auto"):
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bdir = Path(STOCK_BACKUP_DIR) / f"{ts}_{tag}"
    bdir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for cat, fn in STOCK_FILES.items():
        p = Path(fn)
        if p.exists():
            try: shutil.copy2(p, bdir / fn); copied += 1
            except Exception: pass
    return {"dir": str(bdir), "copied": copied}

def stock_sync():
    with _STOCK_LOCK:
        conn = stock_conn(); cur = conn.cursor()
        existing = cur.execute("SELECT COUNT(*) FROM stock_lines").fetchone()[0]
        if existing > 0: return
        total = 0
        for cat, fn in STOCK_FILES.items():
            p = Path(fn)
            if not p.exists(): continue
            batch = []
            with open(p, "r", encoding="utf-8", errors="ignore") as f:
                for raw in f:
                    line = normalize_line(raw)
                    if not line: continue
                    batch.append((line, cat)); total += 1
                    if len(batch) >= 5000:
                        cur.executemany("INSERT OR IGNORE INTO stock_lines(line,cat) VALUES(?,?)", batch)
                        batch.clear()
            if batch:
                cur.executemany("INSERT OR IGNORE INTO stock_lines(line,cat) VALUES(?,?)", batch)
        conn.commit()
        print(f"[STOCK] Synced: {total:,} lines from txt")

def export_stock():
    with _STOCK_LOCK:
        conn = stock_conn(); cur = conn.cursor()
        backup_stock("before_export")
        for cat, fn in STOCK_FILES.items():
            db_count = cur.execute("SELECT COUNT(*) FROM stock_lines WHERE cat=?", (cat,)).fetchone()[0]
            p = Path(fn)
            old_count = 0
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8", errors="ignore") as f:
                        old_count = sum(1 for _ in f)
                except Exception: pass
            if db_count == 0 and old_count > 0:
                print(f"[STOCK] ⚠️ SKIP {fn}: DB=0, file={old_count}")
                continue
            tmp = fn + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                for (l,) in cur.execute("SELECT line FROM stock_lines WHERE cat=? ORDER BY rowid", (cat,)):
                    f.write(l + "\n")
            os.replace(tmp, fn)

def stock_stats():
    with _STOCK_LOCK:
        conn = stock_conn(); cur = conn.cursor()
        out = {}
        for cat, fn in STOCK_FILES.items():
            cnt = cur.execute("SELECT COUNT(*) FROM stock_lines WHERE cat=?", (cat,)).fetchone()[0]
            p = Path(fn)
            size = p.stat().st_size if p.exists() else 0
            file_lines = 0
            if p.exists():
                try:
                    with open(p, "r", encoding="utf-8", errors="ignore") as f:
                        file_lines = sum(1 for _ in f)
                except Exception: pass
            out[cat] = {"file": fn, "lines": cnt, "file_lines": file_lines, "size": size, "exists": p.exists()}
        return out

def import_lines(iterable, category=None, progress_cb=None):
    with _STOCK_LOCK:
        stock_sync()
        conn = stock_conn(); cur = conn.cursor()
        downloaded = valid = added = 0
        batch = []
        last = 0
        for raw in iterable:
            downloaded += 1
            line = normalize_line(raw)
            if line:
                valid += 1
                cat = category or classify_line(line)
                batch.append((line, cat))
                if len(batch) >= 5000:
                    before = conn.total_changes
                    cur.executemany("INSERT OR IGNORE INTO stock_lines(line,cat) VALUES(?,?)", batch)
                    conn.commit()
                    added += conn.total_changes - before
                    batch.clear()
            if progress_cb and time.time() - last >= 1.5:
                progress_cb(downloaded, valid, added)
                last = time.time()
        if batch:
            before = conn.total_changes
            cur.executemany("INSERT OR IGNORE INTO stock_lines(line,cat) VALUES(?,?)", batch)
            conn.commit()
            added += conn.total_changes - before
        export_stock()
        return {"downloaded": downloaded, "valid": valid, "added": added,
                "dupes": valid - added, "invalid": downloaded - valid,
                "stats": stock_stats()}

def announce_new_stock(added_by_cat):
    parts = []
    for cat, count in added_by_cat.items():
        if count > 0:
            parts.append(f"{STOCK_NAMES[cat]}: +{count:,} lines")
    if not parts: return
    msg = (
        "📢 <b>NEW STOCK ADDED!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        + "\n".join(parts) + "\n"
        "🛒 <b>Available now!</b> Tap /start to generate."
    )
    try:
        bot.send_message(CHANNEL_ID, msg)
    except Exception as e:
        print(f"[ANNOUNCE] Failed: {e}")

def _report_text(title, res):
    lines = [
        f"✅ <b>{title}</b>", divider(), "",
        f"⬇️ Lines read: <b>{res['downloaded']:,}</b>",
        f"✅ Valid: <b>{res['valid']:,}</b>",
        f"🆕 New added: <b>{res['added']:,}</b>",
        f"🔁 Duplicates: <b>{res['dupes']:,}</b>",
        f"❌ Invalid: <b>{res['invalid']:,}</b>", "",
        "📦 <b>Stock now:</b>",
    ]
    for cat, s in res["stats"].items():
        lines.append(f"📄 {s['file']} — <b>{s['lines']:,}</b>")
    return "\n".join(lines)

def run_clean_url(chat_id, url, category=None):
    status = bot.send_message(chat_id, "🧹 <b>Starting clean…</b>")
    def prog(d, v, a):
        try:
            bot.edit_message_text(
                f"🧹 <b>Cleaning URL…</b>\n{divider()}\n\n"
                f"⬇️ Read: <b>{d:,}</b>\n✅ Valid: <b>{v:,}</b>\n🆕 Added: <b>{a:,}</b>",
                chat_id, status.message_id)
        except Exception: pass
    try:
        r = requests.get(url, stream=True, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        if not r.encoding: r.encoding = "utf-8"
        before_stats = stock_stats()
        res = import_lines(r.iter_lines(decode_unicode=True), category, prog)
        after_stats = stock_stats()
        added_by_cat = {}
        for cat in STOCK_FILES:
            diff = after_stats[cat]["lines"] - before_stats[cat]["lines"]
            if diff > 0: added_by_cat[cat] = diff
        if added_by_cat:
            announce_new_stock(added_by_cat)
    except Exception as e:
        bot.edit_message_text(f"❌ <b>Failed:</b> {e}", chat_id, status.message_id)
        return
    bot.edit_message_text(_report_text("STOCK CLEANED (URL)", res), chat_id, status.message_id)

# ══════════════════════ /start ══════════════════════
@bot.message_handler(commands=["start"])
def cmd_start(msg):
    u, uid = msg.from_user, msg.from_user.id
    arg = msg.text.split(maxsplit=1)[1] if len(msg.text.split()) > 1 else None
    if arg and arg.startswith("ref_") and not db_exec("SELECT 1 FROM users WHERE user_id=?", (uid,), "one"):
        try:
            rid = int(arg[4:])
            if rid != uid and db_exec("SELECT 1 FROM users WHERE user_id=?", (rid,), "one"):
                ensure_user(u)
                db_exec("UPDATE users SET referrer_id=? WHERE user_id=?", (rid, uid))
                db_exec("INSERT OR IGNORE INTO referrals(referrer_id,referred_id,ts) VALUES(?,?,?)",
                        (rid, uid, int(time.time())))
                db_exec("UPDATE users SET credits=credits+10 WHERE user_id=?", (rid,))
                add_receipt(rid, "REFERRAL", 10, f"from {u.id}")
                try: bot.send_message(rid, f"🎉 <b>New Referral!</b>\n👤 <b>{safe_name(u.first_name)}</b>\n💰 +10 credits")
                except Exception: pass
        except Exception: pass
    ensure_user(u)

    ok, rem = cooldown(uid, START_COOLDOWN)
    if not ok and not is_admin(uid):
        bot.send_message(msg.chat.id, f"⏳ <b>Slow down!</b> Wait <b>{rem}s</b>.")
        return

    user = get_user(uid)
    if user["banned"]:
        if user["ban_until"] and user["ban_until"] < int(time.time()):
            db_exec("UPDATE users SET banned=0, ban_until=0 WHERE user_id=?", (uid,))
        else:
            until = ts_str(user["ban_until"]) if user["ban_until"] else "Permanent"
            bot.send_message(msg.chat.id, f"🚫 <b>Banned!</b>\n⏰ Until: <b>{until}</b>")
            return

    if gs("maintenance","0") == "1" and not is_admin(uid):
        mtxt = gs("maintenance_msg","🛠️ Under maintenance.")
        bot.send_message(msg.chat.id, f"🛠️ <b>Maintenance</b>\n\n<i>{mtxt}</i>")
        return

    if not is_member(uid):
        bot.send_message(
            msg.chat.id,
            "🔒 <b>Force-Join Required</b>\n\nSumali muna sa aming channel.\nPag sumali na, pindutin <b>✅ I've Joined</b>.",
            reply_markup=force_join_markup())
        return

    old = LAST_MENU.get(uid)
    if old:
        try: bot.delete_message(msg.chat.id, old)
        except Exception: pass
    m = bot.send_message(msg.chat.id, welcome(u), reply_markup=main_menu(uid))
    LAST_MENU[uid] = m.message_id

# ══════════════════════ /gen COMMAND ══════════════════════
def gen_menu():
    st = stock_stats()
    txt = (
        "🎲 <b>GENERATE STOCK</b>\n" + divider() + "\n\n"
        "Pumili ng category:\n\n"
        f"🎮 <b>Garena</b> — {st['garena']['lines']:,} lines\n"
        f"📧 <b>Yahoo</b> — {st['yahoo']['lines']:,} lines\n"
        f"📧 <b>Gmail</b> — {st['gmail']['lines']:,} lines\n\n"
        "💰 <b>1 line = 1 credit</b>\n"
        "💡 Piliin ang category tapos ilagay kung ilang lines.\n"
        "♾️ <b>Lifetime</b> = unlimited generates (200 credits one-time)."
    )
    mk = InlineKeyboardMarkup(row_width=1)
    mk.add(
        InlineKeyboardButton(f"🎮 Garena ({st['garena']['lines']:,})", callback_data="g:pick:garena"),
        InlineKeyboardButton(f"📧 Yahoo ({st['yahoo']['lines']:,})",  callback_data="g:pick:yahoo"),
        InlineKeyboardButton(f"📧 Gmail ({st['gmail']['lines']:,})",  callback_data="g:pick:gmail"),
    )
    mk.add(InlineKeyboardButton("🔙 Back", callback_data="back:main"))
    return txt, mk

@bot.message_handler(commands=["gen"])
def cmd_gen(msg):
    ensure_user(msg.from_user)
    uid = msg.from_user.id
    if not is_member(uid):
        return bot.reply_to(msg, "🔒 Join our channel first!")
    user = get_user(uid)
    if user["banned"]:
        return bot.reply_to(msg, "🚫 You are banned!")
    if gs("maintenance","0") == "1" and not is_admin(uid):
        return bot.reply_to(msg, "🛠️ Maintenance mode.")
    txt, mk = gen_menu()
    bot.send_message(msg.chat.id, txt, reply_markup=mk)

def cb_gen_menu(call):
    ensure_user(call.from_user)
    if not is_member(call.from_user.id):
        return toast(call, "🔒 Join channel first!", alert=True)
    txt, mk = gen_menu()
    show(call, txt, mk)
    toast(call, "🎲 Pick a category")

def cb_gen_pick(call, category):
    if category not in STOCK_FILES:
        return toast(call, "❌ Invalid category", alert=True)
    u = call.from_user
    st = stock_stats()
    avail = st[category]["lines"]
    if avail <= 0:
        return toast(call, f"⚠️ {STOCK_NAMES[category]} is empty!", alert=True)
    PENDING[u.id] = {"act": "gen_amount", "category": category}
    user = get_user(u.id)
    life = "♾️ <b>LIFETIME</b>" if user.get("lifetime") else "—"
    txt = (
        f"🎲 <b>GENERATE — {STOCK_NAMES[category]}</b>\n" + divider() + "\n\n"
        f"📦 Available: <b>{avail:,} lines</b>\n"
        f"💰 Your credits: <b>{user['credits']:,}</b>\n"
        f"♾️ Lifetime: {life}\n\n"
        "Ipadala kung <b>ilang lines</b> ang gusto mo:\n"
        "<i>Example:</i> <code>50</code>\n\n"
        "• 1 line = 1 credit\n"
        "• <b>Walang max limit</b> — depende sa credits mo\n"
        "• Lifetime = unlimited\n\n"
        "Send /cancel to cancel."
    )
    show(call, txt, back_row("gen"))
    toast(call, f"Selected: {category}")

def cb_gen_back(call):
    txt, mk = gen_menu()
    show(call, txt, mk)
    toast(call)

def do_generate(chat_id, uid, category, amount):
    """Generate X lines, deduct credits (o free kung lifetime), send .txt."""
    if category not in STOCK_FILES:
        return bot.send_message(chat_id, "❌ Invalid category.")
    if amount <= 0:
        return bot.send_message(chat_id, "❌ Amount must be positive.")

    user = get_user(uid)
    is_lifetime = bool(user.get("lifetime"))
    cost = 0 if is_lifetime else amount

    if not is_lifetime and user["credits"] < amount:
        return bot.send_message(chat_id,
            f"❌ <b>Not enough credits!</b>\n\n"
            f"Need: <b>{amount:,}</b>\n"
            f"You have: <b>{user['credits']:,}</b>\n\n"
            f"💡 Buy credits o ♾️ Lifetime (200 credits) para unlimited!")

    with _STOCK_LOCK:
        stock_sync()
        conn = stock_conn(); cur = conn.cursor()
        avail = cur.execute("SELECT COUNT(*) FROM stock_lines WHERE cat=?", (category,)).fetchone()[0]
        if avail < amount:
            return bot.send_message(chat_id,
                f"❌ <b>Not enough stock!</b>\n\n"
                f"Requested: <b>{amount:,}</b>\n"
                f"Available: <b>{avail:,}</b>")

        rows = cur.execute(
            "SELECT line FROM stock_lines WHERE cat=? ORDER BY RANDOM() LIMIT ?",
            (category, amount)).fetchall()
        if len(rows) < amount:
            return bot.send_message(chat_id, f"❌ Only {len(rows)} available.")

        lines = [r[0] for r in rows]

        if not is_lifetime:
            db_exec("UPDATE users SET credits=credits-? WHERE user_id=?", (cost, uid))
            add_receipt(uid, "GENERATE", -cost, f"{category} x{amount}")
        else:
            add_receipt(uid, "GENERATE_LIFE", 0, f"{category} x{amount}")

    fname = f"{category}_{uid}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    content = "\n".join(lines).encode("utf-8")
    bio = io.BytesIO(content)
    bio.name = fname

    new_balance = get_user(uid)["credits"]
    lifetime_tag = "♾️ <b>LIFETIME</b> (free)" if is_lifetime else f"<b>-{cost:,} credits</b>"
    caption = (
        f"✅ <b>GENERATED!</b>\n" + divider() + "\n\n"
        f"📦 Category: <b>{STOCK_NAMES[category]}</b>\n"
        f"📄 Lines: <b>{amount:,}</b>\n"
        f"💰 Cost: {lifetime_tag}\n"
        f"💳 Balance: <b>{new_balance:,}</b>\n\n"
        f"📎 File: <code>{fname}</code>"
    )
    try:
        bot.send_document(chat_id, bio, caption=caption)
    except Exception as e:
        return bot.send_message(chat_id, f"❌ Failed to send file: {e}")

# ══════════════════════ LIFETIME ══════════════════════
def cb_lifetime(call):
    u = get_user(call.from_user.id)
    if u.get("lifetime"):
        return show(call,
            "♾️ <b>LIFETIME ACTIVE</b>\n" + divider() + "\n\n"
            "May lifetime ka na — unlimited generates!\n\n"
            "💡 Pindutin /gen para mag-generate.",
            back_row())
    txt = (
        "♾️ <b>LIFETIME ACCESS</b>\n" + divider() + "\n\n"
        f"💰 Cost: <b>{LIFETIME_COST} credits</b> (one-time)\n\n"
        "✨ <b>Benefits:</b>\n"
        "• ♾️ Unlimited generates\n"
        "• 🚫 Walang credit deduction\n"
        "• ⚡ Priority access\n\n"
        f"💳 Your credits: <b>{u['credits']:,}</b>\n\n"
        "Pindutin ang button para bumili."
    )
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton(f"♾️ Buy Lifetime — {LIFETIME_COST} credits", callback_data="u:buy_lifetime"))
    mk.add(InlineKeyboardButton("🔙 Back", callback_data="back:main"))
    show(call, txt, mk)
    toast(call)

def cb_buy_lifetime(call):
    u = get_user(call.from_user.id)
    if u.get("lifetime"):
        return toast(call, "♾️ Lifetime active na!", alert=True)
    if u["credits"] < LIFETIME_COST:
        return toast(call, f"❌ Need {LIFETIME_COST} credits. You have {u['credits']:,}.", alert=True)
    db_exec("UPDATE users SET credits=credits-?, lifetime=1 WHERE user_id=?", (LIFETIME_COST, call.from_user.id))
    add_receipt(call.from_user.id, "LIFETIME", -LIFETIME_COST, "purchase")
    txt = (
        "🎉 <b>LIFETIME ACTIVATED!</b>\n" + divider() + "\n\n"
        "♾️ Unlimited generates na!\n"
        f"💰 Cost: <b>-{LIFETIME_COST} credits</b>\n"
        f"💳 Balance: <b>{u['credits'] - LIFETIME_COST:,}</b>\n\n"
        "💡 Pindutin /gen para mag-generate."
    )
    show(call, txt, back_row())
    toast(call, "♾️ Lifetime activated!")

# ══════════════════════ CALLBACK HANDLER ══════════════════════
PENDING = {}

@bot.callback_query_handler(func=lambda c: True)
def cb_handler(call):
    u, uid, data = call.from_user, call.from_user.id, call.data
    ensure_user(u)

    if data == "check_join":
        if is_member(uid):
            toast(call, "✅ Verified!"); show(call, welcome(u), main_menu(uid))
        else:
            toast(call, "❌ Hindi ka pa member!", alert=True)
        return

    if data == "noop": toast(call); return
    if data == "back:main":
        toast(call); show(call, welcome(u), main_menu(uid)); return

    if not is_member(uid):
        toast(call, "🔒 Join our channel first!", alert=True); return

    user = get_user(uid)
    if user["banned"] and not is_admin(uid):
        toast(call, "🚫 You are banned!", alert=True); return

    if any(data.startswith(p) for p in ADMIN_PREFIXES) and not is_admin(uid):
        toast(call, "👑 Admin only!", alert=True); return

    ok, rem = cooldown(uid, CALLBACK_COOLDOWN)
    if not ok and not is_admin(uid) and data.split(":")[1] not in ("users","codes","receipts","banned","feedback"):
        toast(call, f"⏳ Wait {rem}s"); return

    try:
        _dispatch(call, u, uid, data)
    except Exception as e:
        print(f"[ERR] {data}: {e}")
        traceback.print_exc()
        toast(call, f"❌ Error: {str(e)[:50]}", alert=True)

ADMIN_PREFIXES = ("m:stats","m:quick","m:users","m:top","m:create_code","m:codes",
                  "m:gen_keys","m:free_keys","m:give_credit","m:receipts","m:banned",
                  "m:feedback","m:broadcast","m:maintenance","m:referral",
                  "m:upload_stock","m:stock","m:clean_stock","m:backup_stock",
                  "act:ban","act:unban","act:delcode","act:replyfb","act:approve","act:reject")

def _dispatch(call, u, uid, data):
    parts = data.split(":")

    if data == "m:stats":        return cb_stats(call)
    if data == "m:quick":        return cb_quick(call)
    if data.startswith("m:users:"):    return cb_users(call, int(parts[2]))
    if data == "m:top":          return cb_top(call)
    if data == "m:create_code":  return cb_create_code(call)
    if data.startswith("m:codes:"):    return cb_codes(call, int(parts[2]))
    if data == "m:gen_keys":     return cb_gen_keys(call)
    if data == "m:free_keys":    return cb_free_keys(call)
    if data == "m:give_credit":  return cb_give_credit(call)
    if data.startswith("m:receipts:"): return cb_receipts(call, int(parts[2]))
    if data.startswith("m:banned:"):   return cb_banned(call, int(parts[2]))
    if data.startswith("m:feedback:"): return cb_feedback(call, int(parts[2]))
    if data == "m:broadcast":    return cb_broadcast(call)
    if data == "m:maintenance":  return cb_maintenance(call)
    if data == "m:referral":     return cb_referral_toggle(call)
    if data == "m:help":         return cb_help(call)

    if data == "m:upload_stock": return cb_upload_stock(call)
    if data == "m:stock":        return cb_stock(call)
    if data == "m:clean_stock":  return cb_clean_stock(call)
    if data == "m:backup_stock": return cb_backup_stock(call)

    if data == "g:menu":         return cb_gen_menu(call)
    if data.startswith("g:pick:"):   return cb_gen_pick(call, parts[2])
    if data == "g:back":         return cb_gen_back(call)

    if data == "u:lifetime":     return cb_lifetime(call)
    if data == "u:buy_lifetime": return cb_buy_lifetime(call)
    if data == "u:profile":      return cb_profile(call)
    if data == "u:daily":        return cb_daily(call)
    if data == "u:spin":         return cb_spin(call)
    if data == "u:voucher":      return cb_voucher(call)
    if data == "u:gift":         return cb_gift(call)
    if data == "u:buy_credits":  return cb_buy_credits(call)
    if data.startswith("u:buy:"): return cb_buy_package(call, int(parts[2]))

    if data == "s:status":       return cb_status(call)

    if data.startswith("act:ban:"):     return act_ban(call, int(parts[2]))
    if data.startswith("act:unban:"):   return act_unban(call, int(parts[2]))
    if data.startswith("act:delcode:"): return act_delcode(call, data.split(":",2)[2])
    if data.startswith("act:replyfb:"): return act_replyfb(call, int(parts[2]))
    if data.startswith("act:approve:"): return act_approve(call, int(parts[2]))
    if data.startswith("act:reject:"):  return act_reject(call, int(parts[2]))

    toast(call, "Unknown action")

# ══════════════════════ STOCK CALLBACKS ══════════════════════
def cb_upload_stock(call):
    bot.answer_callback_query(call.id, "📤 Send .txt file", show_alert=True)
    PENDING[call.from_user.id] = {"act": "upload"}
    bot.send_message(call.message.chat.id,
        "📤 <b>Upload Stock</b>\n" + divider() + "\n\n"
        "Ipadala ang <b>.txt</b> bilang <b>Document</b>.\n\n"
        "• Auto-categorize:\n"
        "   • <code>@yahoo.*</code> → yahoo.txt\n"
        "   • <code>@gmail.*</code> → gmail.txt\n"
        "   • Iba (user:pass lang) → garena.txt\n\n"
        "• Force category: caption <code>garena</code>/<code>yahoo</code>/<code>gmail</code>\n"
        f"• Max: <b>{MAX_UPLOAD_MB} MB</b>\n"
        "• Dedupe automatic (SQLite PRIMARY KEY)\n"
        "• Old stock preserved\n"
        "• Auto-announce sa channel\n\n"
        "Pwede rin URL dito.\n\nSend /cancel.")

def cb_stock(call):
    st = stock_stats()
    txt = "📦 <b>STOCK STATUS</b>\n" + divider() + "\n\n"
    for cat, s in st.items():
        icon = "✅" if s["exists"] else "⚠️"
        txt += (
            f"{icon} <b>{STOCK_NAMES[cat]}</b> — {s['file']}\n"
            f"   💾 DB: <b>{s['lines']:,}</b>\n"
            f"   📄 File: <b>{s['file_lines']:,}</b> · {s['size']/1048576:.2f}MB\n\n"
        )
    txt += "<i>Old stock: preserved via SQLite + auto-backup</i>"
    show(call, txt, back_row())
    toast(call)

def cb_clean_stock(call):
    bot.answer_callback_query(call.id, "🧹 Send URL", show_alert=True)
    PENDING[call.from_user.id] = {"act": "clean_stock"}
    bot.send_message(call.message.chat.id,
        "🧹 <b>Clean Stock (URL)</b>\n" + divider() + "\n\n"
        "Send: <code>URL</code>\n"
        "o: <code>URL CATEGORY</code>\n\n"
        "CATEGORY: garena / yahoo / gmail\n"
        "Dedupe + alisin invalid lines\n"
        "Old stock preserved\n"
        "Auto-announce sa channel\n\nSend /cancel.")

def cb_backup_stock(call):
    b = backup_stock("manual")
    toast(call, f"💾 {b['dir']} ({b['copied']} files)", alert=True)
    cb_stock(call)

# ══════════════════════ BUY CREDITS ══════════════════════
def cb_buy_credits(call):
    txt = "💰 <b>BUY CREDITS</b>\n" + divider() + "\n\n📦 <b>Packages:</b>\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    for i, p in enumerate(CREDIT_PACKAGES):
        txt += f"• ₱<b>{p['peso']}</b> → <b>{p['credits']:,} credits</b>  <i>({p['label']})</i>\n"
        mk.add(InlineKeyboardButton(
            f"🛒 ₱{p['peso']} → {p['credits']:,} credits",
            callback_data=f"u:buy:{i}"))
    txt += (
        f"\n💡 <b>Paano:</b>\n"
        f"1. Pindutin ang package\n"
        f"2. Admin ma-notify\n"
        f"3. Admin approve\n\n"
        f"📞 Contact: {CONTACT_ADMIN}"
    )
    mk.add(InlineKeyboardButton("🔙 Back", callback_data="back:main"))
    show(call, txt, mk)
    toast(call)

def cb_buy_package(call, idx):
    if idx < 0 or idx >= len(CREDIT_PACKAGES):
        return toast(call, "❌ Invalid package", alert=True)
    p = CREDIT_PACKAGES[idx]
    u = call.from_user
    db_exec(
        "INSERT INTO purchase_requests(user_id,username,peso,credits,status,ts) VALUES(?,?,?,?,?,?)",
        (u.id, u.username or u.first_name or "", p["peso"], p["credits"], "pending", int(time.time())))
    rid = db_exec("SELECT last_insert_rowid()", (), "one")[0]

    for aid in ADMIN_IDS:
        try:
            bot.send_message(aid,
                f"🛒 <b>NEW PURCHASE REQUEST</b>\n{divider()}\n\n"
                f"👤 <b>{safe_name(u.first_name)}</b> (<code>{u.id}</code>)\n"
                f"🆔 @{u.username or 'N/A'}\n"
                f"💵 <b>₱{p['peso']}</b>\n"
                f"💰 <b>{p['credits']:,} credits</b>\n"
                f"🏷️ {p['label']}\n\nRequest #{rid}",
                reply_markup=_admin_approval_markup(rid))
        except Exception: pass

    txt = (
        "✅ <b>Purchase Request Sent</b>\n" + divider() + "\n\n"
        f"🆔 Request #: <b>{rid}</b>\n"
        f"💵 Amount: <b>₱{p['peso']}</b>\n"
        f"💰 Credits: <b>{p['credits']:,}</b>\n\n"
        f"⏳ <b>Pending admin approval</b>\n\n"
        f"📞 Contact <b>{CONTACT_ADMIN}</b>."
    )
    show(call, txt, back_row())
    toast(call, "✅ Submitted")

def _admin_approval_markup(rid):
    mk = InlineKeyboardMarkup(row_width=2)
    mk.add(
        InlineKeyboardButton("✅ Approve", callback_data=f"act:approve:{rid}"),
        InlineKeyboardButton("❌ Reject",  callback_data=f"act:reject:{rid}"))
    return mk

def act_approve(call, rid):
    if not is_admin(call.from_user.id): return
    row = db_exec("SELECT user_id,peso,credits,status FROM purchase_requests WHERE id=?", (rid,), "one")
    if not row: return toast(call, "❌ Not found", alert=True)
    uid_, peso, credits, status = row
    if status != "pending": return toast(call, f"⚠️ Already {status}", alert=True)
    db_exec("UPDATE purchase_requests SET status='approved' WHERE id=?", (rid,))
    db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (credits, uid_))
    add_receipt(uid_, "PURCHASE", credits, f"₱{peso}")
    try:
        bot.send_message(uid_,
            f"✅ <b>Purchase Approved!</b>\n{divider()}\n\n"
            f"💵 ₱{peso} → 💰 <b>+{credits:,} credits</b>\n\nThank you! 🎉")
    except Exception: pass
    toast(call, f"✅ Approved: {credits:,}")
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass

def act_reject(call, rid):
    if not is_admin(call.from_user.id): return
    row = db_exec("SELECT user_id,status FROM purchase_requests WHERE id=?", (rid,), "one")
    if not row: return toast(call, "❌ Not found", alert=True)
    uid_, status = row
    if status != "pending": return toast(call, f"⚠️ Already {status}", alert=True)
    db_exec("UPDATE purchase_requests SET status='rejected' WHERE id=?", (rid,))
    try:
        bot.send_message(uid_,
            f"❌ <b>Purchase Rejected</b>\n{divider()}\n\nRequest #{rid}.\nContact {CONTACT_ADMIN}.")
    except Exception: pass
    toast(call, f"❌ Rejected #{rid}")
    try: bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception: pass

# ══════════════════════ DOCUMENT UPLOAD ══════════════════════
@bot.message_handler(content_types=["document"])
def handle_document(msg):
    if not is_admin(msg.from_user.id): return
    doc = msg.document
    name = (doc.file_name or "").lower()
    if not name.endswith(".txt"):
        return bot.reply_to(msg, "❌ <b>.txt</b> file lang.")
    if doc.file_size and doc.file_size > MAX_UPLOAD_MB * 1024 * 1024:
        return bot.reply_to(msg, f"❌ Sobrang laki (>{MAX_UPLOAD_MB}MB). Gamitin ang Clean URL.")

    caption = (msg.caption or "").lower()
    category = None
    for k in STOCK_FILES:
        if k in caption:
            category = k; break

    PENDING.pop(msg.from_user.id, None)
    status = bot.reply_to(msg, "📥 <b>Downloading…</b>")
    def prog(d, v, a):
        try:
            bot.edit_message_text(
                f"📥 <b>Processing…</b>\n{divider()}\n\n"
                f"⬇️ Read: <b>{d:,}</b>\n✅ Valid: <b>{v:,}</b>\n🆕 Added: <b>{a:,}</b>",
                msg.chat.id, status.message_id)
        except Exception: pass

    try:
        fi = bot.get_file(doc.file_id)
        content = bot.download_file(fi.file_path)
    except Exception as e:
        return bot.edit_message_text(f"❌ <b>Download failed:</b> {e}", msg.chat.id, status.message_id)

    try:
        before_stats = stock_stats()
        text = content.decode("utf-8", errors="ignore") if isinstance(content, bytes) else str(content)
        res = import_lines(text.splitlines(), category, prog)
        after_stats = stock_stats()
        added_by_cat = {}
        for cat in STOCK_FILES:
            diff = after_stats[cat]["lines"] - before_stats[cat]["lines"]
            if diff > 0: added_by_cat[cat] = diff
        if added_by_cat:
            announce_new_stock(added_by_cat)
        bot.edit_message_text(_report_text("STOCK UPLOADED", res), msg.chat.id, status.message_id)
    except Exception as e:
        traceback.print_exc()
        bot.edit_message_text(f"❌ <b>Failed:</b> {e}", msg.chat.id, status.message_id)

# ══════════════════════ PENDING TEXT ══════════════════════
@bot.message_handler(func=lambda m: m.content_type == "text" and m.from_user.id in PENDING and not m.text.startswith("/"))
def handle_pending(msg):
    uid = msg.from_user.id
    st = PENDING.pop(uid, None)
    if not st: return
    act = st["act"]
    txt = (msg.text or "").strip()

    if act == "gen_amount":
        cat = st["category"]
        try:
            amt = int(txt.replace(",", ""))
        except ValueError:
            return bot.send_message(msg.chat.id, "❌ Send a number. Example: <code>50</code>")
        do_generate(msg.chat.id, uid, cat, amt)
        return

    if act in ("upload", "clean_stock"):
        if not txt.lower().startswith("http"):
            if act == "upload":
                return bot.send_message(msg.chat.id, "📤 Send <b>.txt</b> as Document.\nOr URL.")
            return bot.send_message(msg.chat.id, "❌ Send valid URL.")
        parts = txt.split()
        url = parts[0]; cat = parts[1].lower() if len(parts) > 1 else None
        if cat and cat not in STOCK_FILES:
            return bot.send_message(msg.chat.id, "❌ Category: garena/yahoo/gmail")
        run_clean_url(msg.chat.id, url, cat); return

    if act == "create_code":
        try:
            parts = txt.split()
            tp = parts[0].upper(); uses = int(parts[1]); days = int(parts[2])
            code = gen_key(tp[:3] if tp[:3].isalpha() else "AERI")
            exp = int(time.time()) + days*86400 if days > 0 else 0
            db_exec("INSERT INTO codes(code,type,uses_left,max_uses,created_by,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
                    (code, tp, uses, uses, uid, int(time.time()), exp))
            bot.send_message(msg.chat.id,
                "✅ <b>Code Created!</b>\n" + divider() + "\n\n"
                f"<code>{code}</code>\n\n🏷️ {tp}\n🎫 {uses}\n⏰ {ts_str(exp) if exp else 'Never'}")
        except Exception as e:
            bot.send_message(msg.chat.id, f"❌ {e}\nTry: <code>VIP 50 30</code>")
        return

    if act == "give_credit":
        try:
            parts = txt.split(); target = int(parts[0]); amt = int(parts[1])
            if not db_exec("SELECT 1 FROM users WHERE user_id=?", (target,), "one"):
                return bot.send_message(msg.chat.id, "❌ User not found.")
            db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (amt, target))
            add_receipt(target, "CREDIT", amt, f"by {uid}")
            bot.send_message(msg.chat.id, f"✅ {amt:+,} to <code>{target}</code>")
            try: bot.send_message(target, f"💰 +{amt:+,} credits.")
            except Exception: pass
        except Exception as e:
            bot.send_message(msg.chat.id, f"❌ {e}")
        return

    if act == "voucher":
        code = txt.strip().upper()
        row = db_exec("SELECT value,uses_left FROM vouchers WHERE code=?", (code,), "one")
        if not row or row[1] <= 0:
            return bot.send_message(msg.chat.id, "❌ Invalid/expired.")
        val, _ = row
        db_exec("UPDATE vouchers SET uses_left=uses_left-1 WHERE code=?", (code,))
        db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (val, uid))
        add_receipt(uid, "VOUCHER", val, code)
        bot.send_message(msg.chat.id, f"🎫 <b>Redeemed!</b>\n💰 +{val}")
        return

    if act == "gift":
        try:
            parts = txt.split(); target = int(parts[0]); amt = int(parts[1])
            sender = get_user(uid)
            if amt <= 0: raise ValueError("Must be positive")
            if sender["credits"] < amt: return bot.send_message(msg.chat.id, "❌ Not enough credits.")
            if not db_exec("SELECT 1 FROM users WHERE user_id=?", (target,), "one"):
                return bot.send_message(msg.chat.id, "❌ Target not found.")
            db_exec("UPDATE users SET credits=credits-? WHERE user_id=?", (amt, uid))
            db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (amt, target))
            add_receipt(uid, "GIFT OUT", -amt, f"to {target}")
            add_receipt(target, "GIFT IN", amt, f"from {uid}")
            bot.send_message(msg.chat.id, f"💝 Gifted <b>{amt:,}</b> to <code>{target}</code>")
            try: bot.send_message(target, f"💝 Received <b>{amt:,} credits</b> from <code>{uid}</code>!")
            except Exception: pass
        except Exception as e:
            bot.send_message(msg.chat.id, f"❌ {e}")
        return

    if act == "broadcast":
        bot.send_message(msg.chat.id, "📢 Broadcasting…")
        sent = failed = 0
        for (target,) in db_exec("SELECT user_id FROM users WHERE banned=0", (), "all"):
            try:
                bot.send_message(target, txt); sent += 1; time.sleep(0.05)
            except Exception: failed += 1
        bot.send_message(msg.chat.id, f"📢 <b>Done!</b>\n✅ {sent}\n❌ {failed}")
        return

    if act == "reply_fb":
        fid = st["fid"]
        row = db_exec("SELECT user_id FROM feedback WHERE id=?", (fid,), "one")
        if not row: return bot.send_message(msg.chat.id, "❌ Not found.")
        target = row[0]
        db_exec("UPDATE feedback SET replied=1, reply_text=? WHERE id=?", (txt, fid))
        try:
            bot.send_message(target, f"📬 <b>Admin replied:</b>\n\n<i>{txt}</i>")
            bot.send_message(msg.chat.id, "✅ Reply sent.")
        except Exception:
            bot.send_message(msg.chat.id, "⚠️ Could not reach user, saved.")
        return

    if act == "feedback":
        try:
            if "|" in txt:
                r, t = txt.split("|", 1)
                rating = max(1, min(5, int(r.strip())))
                text = t.strip()
            else:
                rating, text = 5, txt
            db_exec("INSERT INTO feedback(user_id,rating,text,ts) VALUES(?,?,?,?)",
                    (uid, rating, text, int(time.time())))
            bot.send_message(msg.chat.id,
                f"✅ <b>Feedback received!</b>\n\n{'⭐'*rating}\n<i>Thanks!</i>")
        except Exception as e:
            bot.send_message(msg.chat.id, f"❌ {e}")
        return

@bot.message_handler(commands=["cancel"])
def cmd_cancel(msg):
    if msg.from_user.id in PENDING:
        PENDING.pop(msg.from_user.id, None)
        bot.send_message(msg.chat.id, "❎ Cancelled.")

# ══════════════════════ ADMIN CALLBACKS ══════════════════════
def cb_stats(call):
    total = db_exec("SELECT COUNT(*) FROM users", (), "one")[0]
    banned = db_exec("SELECT COUNT(*) FROM users WHERE banned=1", (), "one")[0]
    credits = db_exec("SELECT COALESCE(SUM(credits),0) FROM users", (), "one")[0]
    codes = db_exec("SELECT COUNT(*) FROM codes", (), "one")[0]
    active_codes = db_exec("SELECT COUNT(*) FROM codes WHERE uses_left>0", (), "one")[0]
    fbs = db_exec("SELECT COUNT(*) FROM feedback", (), "one")[0]
    refs = db_exec("SELECT COUNT(*) FROM referrals", (), "one")[0]
    lifetime_users = db_exec("SELECT COUNT(*) FROM users WHERE lifetime=1", (), "one")[0]
    txt = (
        "╭────────────────────────╮\n  📊 <b>GLOBAL STATS</b>\n╰────────────────────────╯\n\n"
        f"👥 Users: <b>{total:,}</b>\n🚫 Banned: <b>{banned:,}</b>\n"
        f"💰 Total Credits: <b>{credits:,}</b>\n"
        f"♾️ Lifetime Users: <b>{lifetime_users:,}</b>\n\n"
        f"🎟️ Codes: <b>{codes:,}</b> (Active: <b>{active_codes:,}</b>)\n"
        f"📝 Feedback: <b>{fbs:,}</b>\n🤝 Referrals: <b>{refs:,}</b>\n\n"
        f"🕒 <i>{datetime.now().strftime('%H:%M:%S')}</i>"
    )
    show(call, txt, back_row())
    toast(call, "✅ Loaded")

def cb_quick(call):
    total = db_exec("SELECT COUNT(*) FROM users", (), "one")[0]
    today_start = int(datetime.now().replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    active_today = db_exec("SELECT COUNT(*) FROM users WHERE last_active>=?", (today_start,), "one")[0]
    new_today = db_exec("SELECT COUNT(*) FROM users WHERE join_date>=?", (today_start,), "one")[0]
    lifetime_users = db_exec("SELECT COUNT(*) FROM users WHERE lifetime=1", (), "one")[0]
    txt = (
        "⚡ <b>QUICK STATS</b>\n" + divider() + "\n\n"
        f"👥 Total: <b>{total:,}</b>\n"
        f"🟢 Active today: <b>{active_today:,}</b>\n"
        f"🆕 New today: <b>{new_today:,}</b>\n"
        f"♾️ Lifetime: <b>{lifetime_users:,}</b>\n"
        f"🛠️ Maintenance: <b>{'ON' if gs('maintenance','0')=='1' else 'OFF'}</b>\n"
        f"🤝 Referral: <b>{'ON' if gs('referral','0')=='1' else 'OFF'}</b>"
    )
    show(call, txt, back_row())
    toast(call)

def cb_users(call, page):
    rows = db_exec("SELECT user_id,username,first_name,credits,banned,lifetime FROM users ORDER BY join_date DESC", (), "all")
    items, p, total = paginate(rows, page, 8)
    txt = f"👥 <b>USERS</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    for uid_, un, fn, cr, bn, life in items:
        tag = "🚫" if bn else "👤"
        life_tag = "♾️ " if life else ""
        name = safe_name(fn or un or str(uid_), 18)
        txt += f"{tag} {life_tag}<b>{name}</b> <code>{uid_}</code>\n   💰 {cr:,}\n\n"
        if bn: mk.add(InlineKeyboardButton(f"✅ Unban {name}", callback_data=f"act:unban:{uid_}"))
        else:  mk.add(InlineKeyboardButton(f"🚫 Ban {name}", callback_data=f"act:ban:{uid_}"))
    if not items: txt += "<i>None.</i>"
    mk.row(*page_nav("m:users", p, total))
    show(call, txt, mk)
    toast(call)

def cb_top(call):
    rows = db_exec("SELECT first_name,username,credits FROM users ORDER BY credits DESC LIMIT 10", (), "all")
    txt = f"🏆 <b>TOP 10</b>\n{divider()}\n\n"
    medals = ["🥇","🥈","🥉"] + ["🏅"]*7
    for i, (fn, un, cr) in enumerate(rows):
        txt += f"{medals[i]} <b>{safe_name(fn or un or '?', 16)}</b> — 💰 {cr:,}\n"
    if not rows: txt += "<i>None.</i>"
    show(call, txt, back_row())
    toast(call)

def cb_create_code(call):
    bot.answer_callback_query(call.id, "📝 Send: TYPE USES DAYS", show_alert=True)
    PENDING[call.from_user.id] = {"act": "create_code"}
    bot.send_message(call.message.chat.id,
        "🎁 <b>Create Code</b>\n" + divider() + "\n\n"
        "<code>TYPE USES DAYS</code>\n\nTRIAL/BASIC/VIP/LIFETIME\nUSES: int\nDAYS: 0=never\n\n"
        "<i>Example:</i> <code>VIP 50 30</code>\n\n/cancel")

def cb_codes(call, page):
    rows = db_exec("SELECT code,type,uses_left,max_uses,expires_at,redeemed_count FROM codes ORDER BY created_at DESC", (), "all")
    items, p, total = paginate(rows, page, 6)
    txt = f"🎟️ <b>CODES</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    now = int(time.time())
    for code, tp, left, mx, exp, rc in items:
        status = "✅" if left > 0 and (not exp or exp > now) else "❌"
        txt += f"{status} <code>{code}</code>\n   🏷️ {tp} · 🎫 {left}/{mx} · ♻️ {rc}\n   ⏰ {ts_str(exp) if exp else 'Never'}\n\n"
        mk.add(InlineKeyboardButton(f"🗑️ Del {code[:20]}", callback_data=f"act:delcode:{code}"))
    if not items: txt += "<i>None.</i>"
    mk.row(*page_nav("m:codes", p, total))
    show(call, txt, mk)
    toast(call)

def cb_gen_keys(call):
    key = gen_key()
    db_exec("INSERT INTO codes(code,type,uses_left,max_uses,created_by,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
            (key, "FREE", 1, 1, call.from_user.id, int(time.time()), int(time.time())+7*86400))
    txt = "🔑 <b>KEY</b>\n" + divider() + "\n\n" + f"<code>{key}</code>\n\nFREE · 1 use · 7 days"
    mk = InlineKeyboardMarkup(); mk.add(InlineKeyboardButton("🔙 Back", callback_data="back:main"))
    show(call, txt, mk)
    toast(call, "✅ Generated")

def cb_free_keys(call):
    now = int(time.time())
    rows = db_exec("SELECT code,expires_at FROM codes WHERE type='FREE' AND uses_left>0 AND (expires_at=0 OR expires_at>?) ORDER BY created_at DESC LIMIT 5", (now,), "all")
    txt = "🎁 <b>FREE KEYS</b>\n" + divider() + "\n\n"
    for code, exp in rows:
        txt += f"🔑 <code>{code}</code>\n   ⏰ {ts_str(exp) if exp else 'Never'}\n\n"
    if not rows: txt += "<i>None.</i>"
    show(call, txt, back_row())
    toast(call)

def cb_give_credit(call):
    bot.answer_callback_query(call.id, "💳 Send: USER_ID AMOUNT", show_alert=True)
    PENDING[call.from_user.id] = {"act": "give_credit"}
    bot.send_message(call.message.chat.id,
        "💳 <b>Give Credit</b>\n" + divider() + "\n\n"
        "<code>USER_ID AMOUNT</code>\n\nNegative = deduct\n\n<i>Example:</i> <code>123456789 100</code>\n\n/cancel")

def cb_receipts(call, page):
    rows = db_exec("SELECT user_id,action,amount,note,ts FROM receipts ORDER BY id DESC", (), "all")
    items, p, total = paginate(rows, page, 8)
    txt = f"🧾 <b>RECEIPTS</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    for uid_, act, amt, note, ts in items:
        sign = "+" if amt >= 0 else ""
        txt += f"<code>{uid_}</code> · <b>{act}</b> · {sign}{amt:,} · <i>{ago(ts)}</i>\n"
        if note: txt += f"   <i>{safe_name(note,40)}</i>\n"
        txt += "\n"
    if not items: txt += "<i>None.</i>"
    mk = InlineKeyboardMarkup(); mk.row(*page_nav("m:receipts", p, total))
    show(call, txt, mk)
    toast(call)

def cb_banned(call, page):
    rows = db_exec("SELECT user_id,username,first_name,ban_until FROM users WHERE banned=1", (), "all")
    items, p, total = paginate(rows, page, 8)
    txt = f"🚫 <b>BANNED</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    for uid_, un, fn, until in items:
        name = safe_name(fn or un or str(uid_), 18)
        ut = ts_str(until) if until else "Permanent"
        txt += f"🚫 <b>{name}</b> <code>{uid_}</code>\n   ⏰ {ut}\n\n"
        mk.add(InlineKeyboardButton(f"✅ Unban {name}", callback_data=f"act:unban:{uid_}"))
    if not items: txt += "<i>None.</i>"
    mk.row(*page_nav("m:banned", p, total))
    show(call, txt, mk)
    toast(call)

def cb_feedback(call, page):
    rows = db_exec("SELECT id,user_id,rating,text,replied,ts FROM feedback ORDER BY id DESC", (), "all")
    items, p, total = paginate(rows, page, 6)
    txt = f"📝 <b>FEEDBACK</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    for fid, uid_, rt, tx, rp, ts in items:
        txt += f"<b>#{fid}</b> <code>{uid_}</code> {'⭐'*rt}\n<i>{safe_name(tx,60)}</i>\n🕒 {ago(ts)} · {'✅' if rp else '⏳'}\n\n"
        if not rp:
            mk.add(InlineKeyboardButton(f"↩️ Reply #{fid}", callback_data=f"act:replyfb:{fid}"))
    if not items: txt += "<i>None.</i>"
    mk.row(*page_nav("m:feedback", p, total))
    show(call, txt, mk)
    toast(call)

def cb_broadcast(call):
    bot.answer_callback_query(call.id, "📢 Send message", show_alert=True)
    PENDING[call.from_user.id] = {"act": "broadcast"}
    bot.send_message(call.message.chat.id,
        "📢 <b>Broadcast</b>\n" + divider() + "\n\nSend message. HTML supported.\n\n/cancel")

def cb_maintenance(call):
    cur = gs("maintenance","0") == "1"
    new = "0" if cur else "1"
    ss("maintenance", new)
    toast(call, f"Maintenance: {'ON' if new=='1' else 'OFF'}")
    show(call, welcome(call.from_user), main_menu(call.from_user.id))

def cb_referral_toggle(call):
    cur = gs("referral","0") == "1"
    new = "0" if cur else "1"
    ss("referral", new)
    toast(call, f"Referral: {'ON' if new=='1' else 'OFF'}")
    show(call, welcome(call.from_user), main_menu(call.from_user.id))

def cb_help(call):
    txt = (
        "❓ <b>HELP</b>\n" + divider() + "\n\n"
        "<b>👤 USER</b>\n"
        "• /start — Menu\n• /gen — Generate stock\n"
        "• /profile — Profile\n• /daily — Daily reward\n"
        "• /spin — Spin wheel\n• /redeem CODE\n• /ref — Referral\n"
        "• /feedback\n\n"
        "<b>👑 ADMIN</b>\n"
        "• /ban ID [DAYS]\n• /unban ID\n• /credit ID AMT\n"
        "• /stock — Stock stats\n• /clean URL — Clean URL\n"
        "• /backup — DB backup\n• /health — Health\n\n"
        "<i>Tip: gamitin ang menu buttons.</i>"
    )
    show(call, txt, back_row())
    toast(call)

def cb_profile(call):
    u = get_user(call.from_user.id)
    refs = db_exec("SELECT COUNT(*) FROM referrals WHERE referrer_id=?", (u["user_id"],), "one")[0]
    life = "♾️ <b>LIFETIME</b>" if u.get("lifetime") else "—"
    txt = (
        "👤 <b>PROFILE</b>\n" + divider() + "\n\n"
        f"🆔 <code>{u['user_id']}</code>\n"
        f"🏷️ <b>{safe_name(u['first_name'] or u['username'] or '?', 20)}</b>\n"
        f"💰 Credits: <b>{u['credits']:,}</b>\n"
        f"♾️ Lifetime: {life}\n"
        f"🎰 Spins: <b>{u['total_spins']}</b>\n"
        f"🤝 Referrals: <b>{refs}</b>\n"
        f"📅 Joined: {ts_str(u['join_date'])}\n"
        f"🕒 Last: {ago(u['last_active'])}"
    )
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton("🎁 Daily", callback_data="u:daily"),
           InlineKeyboardButton("🎰 Spin", callback_data="u:spin"))
    mk.add(InlineKeyboardButton("🔙 Menu", callback_data="back:main"))
    show(call, txt, mk)
    toast(call)

def cb_daily(call):
    u = get_user(call.from_user.id)
    now = int(time.time())
    if now - u["last_daily"] < 86400:
        wait = 86400 - (now - u["last_daily"])
        h, m = wait // 3600, (wait % 3600) // 60
        return toast(call, f"⏳ Wait {h}h {m}m", alert=True)
    reward = DAILY_REWARD + random.randint(0, 25)
    db_exec("UPDATE users SET credits=credits+?, last_daily=? WHERE user_id=?", (reward, now, u["user_id"]))
    add_receipt(u["user_id"], "DAILY", reward)
    txt = f"🎁 <b>DAILY REWARD</b>\n{divider()}\n\n💰 <b>+{reward} credits</b>\n💳 Balance: <b>{u['credits']+reward:,}</b>"
    show(call, txt, back_row())
    toast(call, f"🎉 +{reward}")

def cb_spin(call):
    u = get_user(call.from_user.id)
    if u["credits"] < 10:
        return toast(call, "❌ Need 10 credits", alert=True)
    prizes = [0, 5, 10, 15, 20, 25, 50, 100]
    weights = [30, 25, 20, 10, 8, 4, 2, 1]
    prize = random.choices(prizes, weights=weights, k=1)[0]
    net = prize - 10
    db_exec("UPDATE users SET credits=credits+?, total_spins=total_spins+1 WHERE user_id=?", (net, u["user_id"]))
    add_receipt(u["user_id"], "SPIN", net, f"prize={prize}")
    txt = (
        f"🎰 <b>SPIN</b>\n{divider()}\n\n"
        f"🎯 Cost: <b>-10</b>\n🏆 Prize: <b>+{prize}</b>\n\n"
        f"{'✅' if net>=0 else '❌'} Net: <b>{net:+}</b>\n💳 Balance: <b>{u['credits']+net:,}</b>"
    )
    show(call, txt, back_row())
    toast(call, f"{'🎉' if net>0 else '😐'} {net:+}")

def cb_voucher(call):
    bot.answer_callback_query(call.id, "🎫 Send code", show_alert=True)
    PENDING[call.from_user.id] = {"act": "voucher"}
    bot.send_message(call.message.chat.id, "🎫 <b>Voucher</b>\n\nSend code.\n\n/cancel")

def cb_gift(call):
    bot.answer_callback_query(call.id, "💝 Send: USER_ID AMOUNT", show_alert=True)
    PENDING[call.from_user.id] = {"act": "gift"}
    bot.send_message(call.message.chat.id, "💝 <b>Gift</b>\n\n<code>USER_ID AMOUNT</code>\n\n/cancel")

def cb_status(call):
    uptime = int(time.time() - START_TIME)
    h, m, s = uptime // 3600, (uptime % 3600) // 60, uptime % 60
    txt = (
        "📡 <b>STATUS</b>\n" + divider() + "\n\n"
        f"✅ Online\n⏱️ {h}h {m}m {s}s\n"
        f"🛠️ Maintenance: {'ON' if gs('maintenance','0')=='1' else 'OFF'}\n"
        f"🤝 Referral: {'ON' if gs('referral','0')=='1' else 'OFF'}\n"
        f"🔖 v{VERSION}"
    )
    show(call, txt, back_row())
    toast(call)

def act_ban(call, uid_):
    db_exec("UPDATE users SET banned=1, ban_until=0 WHERE user_id=?", (uid_,))
    add_receipt(uid_, "BAN", 0, f"by {call.from_user.id}")
    toast(call, "🚫 Banned"); cb_users(call, 1)

def act_unban(call, uid_):
    db_exec("UPDATE users SET banned=0, ban_until=0 WHERE user_id=?", (uid_,))
    add_receipt(uid_, "UNBAN", 0, f"by {call.from_user.id}")
    toast(call, "✅ Unbanned"); cb_users(call, 1)

def act_delcode(call, code):
    db_exec("DELETE FROM codes WHERE code=?", (code,))
    toast(call, "🗑️ Deleted"); cb_codes(call, 1)

def act_replyfb(call, fid):
    bot.answer_callback_query(call.id, "📝 Send reply", show_alert=True)
    PENDING[call.from_user.id] = {"act": "reply_fb", "fid": fid}
    bot.send_message(call.message.chat.id, f"↩️ Reply #{fid}\n\nSend text. /cancel")

# ══════════════════════ EXTRA COMMANDS ══════════════════════
@bot.message_handler(commands=["redeem"])
def cmd_redeem(msg):
    if len(msg.text.split()) < 2:
        return bot.reply_to(msg, "Usage: <code>/redeem CODE</code>")
    code = msg.text.split(maxsplit=1)[1].strip().upper()
    row = db_exec("SELECT type,uses_left,expires_at FROM codes WHERE code=?", (code,), "one")
    if not row: return bot.reply_to(msg, "❌ Invalid.")
    tp, left, exp = row
    if left <= 0: return bot.reply_to(msg, "❌ Used na.")
    if exp and exp < int(time.time()): return bot.reply_to(msg, "❌ Expired.")
    db_exec("UPDATE codes SET uses_left=uses_left-1, redeemed_count=redeemed_count+1 WHERE code=?", (code,))
    reward = {"TRIAL": 20, "BASIC": 50, "VIP": 100, "LIFETIME": 500, "FREE": 10}.get(tp, 10)
    db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (reward, msg.from_user.id))
    add_receipt(msg.from_user.id, "CODE", reward, code)
    bot.reply_to(msg, f"✅ <code>{code}</code> ({tp})\n💰 +{reward}")

@bot.message_handler(commands=["profile"])
def cmd_profile(msg):
    ensure_user(msg.from_user)
    u = get_user(msg.from_user.id)
    bot.send_message(msg.chat.id,
        f"👤 <code>{u['user_id']}</code>\n💰 <b>{u['credits']:,}</b> credits\n🎰 {u['total_spins']} spins")

@bot.message_handler(commands=["daily"])
def cmd_daily(msg):
    ensure_user(msg.from_user); u = get_user(msg.from_user.id)
    now = int(time.time())
    if now - u["last_daily"] < 86400:
        return bot.reply_to(msg, "⏳ Already claimed.")
    reward = DAILY_REWARD + random.randint(0, 25)
    db_exec("UPDATE users SET credits=credits+?, last_daily=? WHERE user_id=?", (reward, now, msg.from_user.id))
    add_receipt(msg.from_user.id, "DAILY", reward)
    bot.reply_to(msg, f"🎁 +{reward}")

@bot.message_handler(commands=["spin"])
def cmd_spin(msg):
    ensure_user(msg.from_user); u = get_user(msg.from_user.id)
    if u["credits"] < 10: return bot.reply_to(msg, "❌ Need 10.")
    prize = random.choice([0,5,10,15,20,25,50,100]); net = prize - 10
    db_exec("UPDATE users SET credits=credits+?, total_spins=total_spins+1 WHERE user_id=?", (net, msg.from_user.id))
    bot.reply_to(msg, f"🎰 +{prize} · Net {net:+}")

@bot.message_handler(commands=["ref"])
def cmd_ref(msg):
    ensure_user(msg.from_user)
    uid = msg.from_user.id
    link = f"https://t.me/{bot.get_me().username}?start=ref_{uid}"
    count = db_exec("SELECT COUNT(*) FROM referrals WHERE referrer_id=?", (uid,), "one")[0]
    bot.reply_to(msg, f"🤝 <b>Referral</b>\n\n{link}\n\n👥 Invited: <b>{count}</b>")

@bot.message_handler(commands=["ban"])
def cmd_ban(msg):
    if not is_admin(msg.from_user.id): return bot.reply_to(msg, "👑 Admin only.")
    parts = msg.text.split()
    if len(parts) < 2: return bot.reply_to(msg, "Usage: /ban ID [DAYS]")
    try:
        target = int(parts[1]); days = int(parts[2]) if len(parts) > 2 else 0
        until = int(time.time()) + days*86400 if days else 0
        db_exec("UPDATE users SET banned=1, ban_until=? WHERE user_id=?", (until, target))
        bot.reply_to(msg, f"🚫 Banned <code>{target}</code>")
    except Exception as e: bot.reply_to(msg, f"❌ {e}")

@bot.message_handler(commands=["unban"])
def cmd_unban(msg):
    if not is_admin(msg.from_user.id): return bot.reply_to(msg, "👑 Admin only.")
    parts = msg.text.split()
    if len(parts) < 2: return bot.reply_to(msg, "Usage: /unban ID")
    try:
        target = int(parts[1])
        db_exec("UPDATE users SET banned=0, ban_until=0 WHERE user_id=?", (target,))
        bot.reply_to(msg, f"✅ Unbanned <code>{target}</code>")
    except Exception as e: bot.reply_to(msg, f"❌ {e}")

@bot.message_handler(commands=["credit"])
def cmd_credit(msg):
    if not is_admin(msg.from_user.id): return bot.reply_to(msg, "👑 Admin only.")
    parts = msg.text.split()
    if len(parts) < 3: return bot.reply_to(msg, "Usage: /credit ID AMT")
    try:
        target, amt = int(parts[1]), int(parts[2])
        db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (amt, target))
        add_receipt(target, "CREDIT", amt, f"by {msg.from_user.id}")
        bot.reply_to(msg, f"✅ <code>{target}</code>: {amt:+}")
    except Exception as e: bot.reply_to(msg, f"❌ {e}")

@bot.message_handler(commands=["backup"])
def cmd_backup(msg):
    if not is_admin(msg.from_user.id): return
    try:
        with open(DB_PATH, "rb") as f:
            bot.send_document(msg.chat.id, f, caption="📦 DB backup")
    except Exception as e:
        bot.reply_to(msg, f"❌ {e}")

@bot.message_handler(commands=["health"])
def cmd_health(msg):
    if not is_admin(msg.from_user.id): return
    uptime = int(time.time() - START_TIME)
    h, m, s = uptime // 3600, (uptime % 3600) // 60, uptime % 60
    bot.reply_to(msg,
        f"❤️ <b>Health</b>\n⏱️ {h}h {m}m {s}s\n"
        f"💾 {DB_PATH}\n👥 {db_exec('SELECT COUNT(*) FROM users', (), 'one')[0]:,} users\n"
        f"🧵 {threading.active_count()} threads")

@bot.message_handler(commands=["stock"])
def cmd_stock(msg):
    if not is_admin(msg.from_user.id): return
    st = stock_stats()
    txt = "📦 <b>STOCK</b>\n" + divider() + "\n\n"
    for cat, s in st.items():
        txt += f"📄 <b>{s['file']}</b>: DB={s['lines']:,} · File={s['file_lines']:,}\n"
    bot.send_message(msg.chat.id, txt)

@bot.message_handler(commands=["clean"])
def cmd_clean(msg):
    if not is_admin(msg.from_user.id): return bot.reply_to(msg, "👑 Admin only.")
    parts = msg.text.split()
    if len(parts) < 2: return bot.reply_to(msg, "Usage: <code>/clean URL [garena|yahoo|gmail]</code>")
    url = parts[1]; cat = parts[2].lower() if len(parts) > 2 else None
    if cat and cat not in STOCK_FILES: return bot.reply_to(msg, "❌ garena/yahoo/gmail")
    run_clean_url(msg.chat.id, url, cat)

@bot.message_handler(commands=["feedback"])
def cmd_feedback(msg):
    ensure_user(msg.from_user)
    PENDING[msg.from_user.id] = {"act": "feedback"}
    bot.send_message(msg.chat.id,
        "📝 <b>Feedback</b>\n\n<code>RATING|TEXT</code> (1-5)\n<i>Example:</i> <code>5|Great!</code>\n\n/cancel")

# ══════════════════════ WATCHDOG ══════════════════════
START_TIME = time.time()

def watchdog():
    while True:
        time.sleep(60)
        try: db_exec("SELECT 1", (), "one")
        except Exception as e: print(f"[WATCHDOG] {e}")

# ══════════════════════ MAIN ══════════════════════
def main():
    print(f"🚀 AERI GEN VIP v{VERSION} starting…")
    try:
        me = bot.get_me()
        print(f"✅ Bot: @{me.username} (ID: {me.id})")
    except Exception as e:
        print(f"❌ Invalid token: {e}"); sys.exit(1)

    try:
        stock_sync()
        st = stock_stats()
        print("📦 Stock on startup:")
        for cat, s in st.items():
            print(f"   {s['file']}: DB={s['lines']:,} | File={s['file_lines']:,} | {s['size']/1048576:.2f}MB")
        if any(s["file_lines"] > 0 for s in st.values()):
            b = backup_stock("startup")
            print(f"💾 Backup: {b['dir']} ({b['copied']} files)")
    except Exception as e:
        print(f"⚠️ Stock warning: {e}")

    threading.Thread(target=watchdog, daemon=True).start()
    print("🐕 Watchdog started")

    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=30,
                                 allowed_updates=["message", "callback_query"])
        except Exception as e:
            print(f"[MAIN] Polling crashed: {e}\nRestarting in 5s…")
            traceback.print_exc()
            time.sleep(5)

if __name__ == "__main__":
    main()