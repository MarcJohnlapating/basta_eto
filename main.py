#!/usr/bin/env python3
"""
AERI GEN VIP v2.0 — Enhanced Telegram Bot
SQLite persistence · Force-Join · Cooldowns · Key Expiry · Maintenance
Feedback+Rating · Referral · Pagination · Daily · Spin · Voucher · Gift · Watchdog
"""
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import sqlite3, threading, time, os, random, string, sys, traceback
from datetime import datetime

# ══════════════════════ CONFIG ══════════════════════
BOT_TOKEN     = os.environ.get("BOT_TOKEN", "9179770770:AAFf2VZFf9TMKRGaeTb1YrP9Grcntt_mBew")
ADMIN_IDS     = set(int(x) for x in os.environ.get("ADMIN_IDS", "7266947118").split(",") if x.strip())
CHANNEL_ID    = os.environ.get("CHANNEL_ID", "@chninya")        # e.g. -1001234567890 or @mychannel
CHANNEL_URL   = os.environ.get("CHANNEL_URL", "https://t.me/chninya")
LEGIT_URL     = os.environ.get("LEGIT_URL", "https://t.me/ligettt")
FEEDBACK_URL  = os.environ.get("FEEDBACK_URL", "https://t.me/txtwithinfo")
DB_PATH       = "aeri.db"
VERSION       = "2.0.0"

START_COOLDOWN    = 5
CALLBACK_COOLDOWN = 1
DAILY_REWARD      = 50

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ══════════════════════ DATABASE ══════════════════════
def _init_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
        credits INTEGER DEFAULT 0, banned INTEGER DEFAULT 0, ban_until INTEGER DEFAULT 0,
        join_date INTEGER, last_active INTEGER, last_daily INTEGER DEFAULT 0,
        referrer_id INTEGER DEFAULT 0, total_spins INTEGER DEFAULT 0);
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
    CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT);
    """)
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
            "last_active","last_daily","referrer_id","total_spins"]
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
    return (
        "╭────────────────────────╮\n"
        "  🎯 <b>AERI GEN VIP</b>  <code>v" + VERSION + "</code>\n"
        "╰────────────────────────╯\n\n"
        f"👋 Kumusta, <b>{safe_name(user.first_name)}</b>!\n"
        f"🎭 Role: {role}\n\n"
        "📊 <b>System Status</b>\n"
        f"├ 🛠️ Maintenance: {maint}\n"
        f"├ 🤝 Referral: {ref}\n"
        f"└ 💰 Credits: <b>{(u or {}).get('credits', 0):,}</b>\n\n"
        "<i>Piliin ang option sa menu sa ibaba.</i>"
    )

# ══════════════════════ MENU ══════════════════════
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
        InlineKeyboardButton("👤 Profile", callback_data="u:profile"),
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

# ══════════════════════ VIEW/EDIT ══════════════════════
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
                try: bot.send_message(rid, f"🎉 <b>New Referral!</b>\n\n👤 <b>{safe_name(u.first_name)}</b> joined via your link.\n💰 <b>+10 credits</b>")
                except Exception: pass
        except Exception: pass
    ensure_user(u)

    ok, rem = cooldown(uid, START_COOLDOWN)
    if not ok and not is_admin(uid):
        bot.send_message(msg.chat.id, f"⏳ <b>Slow down!</b>\n\nWait <b>{rem}s</b> before /start again.")
        return

    user = get_user(uid)
    if user["banned"]:
        if user["ban_until"] and user["ban_until"] < int(time.time()):
            db_exec("UPDATE users SET banned=0, ban_until=0 WHERE user_id=?", (uid,))
        else:
            until = ts_str(user["ban_until"]) if user["ban_until"] else "Permanent"
            bot.send_message(msg.chat.id, f"🚫 <b>You are banned!</b>\n\n⏰ Until: <b>{until}</b>")
            return

    if gs("maintenance","0") == "1" and not is_admin(uid):
        mtxt = gs("maintenance_msg","🛠️ Bot is under maintenance. Please try again later.")
        bot.send_message(msg.chat.id, f"🛠️ <b>Maintenance Mode</b>\n\n<i>{mtxt}</i>")
        return

    if not is_member(uid):
        bot.send_message(
            msg.chat.id,
            "🔒 <b>Force-Join Required</b>\n\n"
            "Para magamit ang <b>AERI GEN VIP</b>, sumali muna sa aming channel.\n\n"
            "Pag sumali na, pindutin ang <b>✅ I've Joined</b>.",
            reply_markup=force_join_markup()
        )
        return

    old = LAST_MENU.get(uid)
    if old:
        try: bot.delete_message(msg.chat.id, old)
        except Exception: pass
    m = bot.send_message(msg.chat.id, welcome(u), reply_markup=main_menu(uid))
    LAST_MENU[uid] = m.message_id

# ══════════════════════ CALLBACK DISPATCH ══════════════════════
ADMIN_PREFIXES = ("m:stats","m:quick","m:users","m:top","m:create_code","m:codes",
                  "m:gen_keys","m:free_keys","m:give_credit","m:receipts","m:banned",
                  "m:feedback","m:broadcast","m:maintenance","m:referral",
                  "act:ban","act:unban","act:delcode","act:delvoucher","act:replyfb")

@bot.callback_query_handler(func=lambda c: True)
def cb_handler(call):
    u, uid, data = call.from_user, call.from_user.id, call.data
    ensure_user(u)

    if data == "check_join":
        if is_member(uid):
            toast(call, "✅ Verified!", alert=False)
            show(call, welcome(u), main_menu(uid))
        else:
            toast(call, "❌ Hindi ka pa member sa channel!", alert=True)
        return

    if data == "noop": toast(call); return

    if data == "back:main":
        toast(call)
        show(call, welcome(u), main_menu(uid))
        return

    if not is_member(uid):
        toast(call, "🔒 Join our channel first!", alert=True)
        return

    user = get_user(uid)
    if user["banned"] and not is_admin(uid):
        toast(call, "🚫 You are banned!", alert=True)
        return

    if any(data.startswith(p) for p in ADMIN_PREFIXES) and not is_admin(uid):
        toast(call, "👑 Admin only!", alert=True)
        return

    ok, rem = cooldown(uid, CALLBACK_COOLDOWN)
    if not ok and not is_admin(uid) and not data.split(":")[1] in ("users","codes","receipts","banned","feedback"):
        toast(call, f"⏳ Wait {rem}s")
        return

    try:
        _dispatch(call, u, uid, data)
    except Exception as e:
        print(f"[ERR] {data}: {e}")
        traceback.print_exc()
        toast(call, f"❌ Error: {str(e)[:50]}", alert=True)

def _dispatch(call, u, uid, data):
    parts = data.split(":")
    pre = parts[0]

    # ───── ADMIN FEATURES ─────
    if data == "m:stats":       return cb_stats(call)
    if data == "m:quick":       return cb_quick(call)
    if data.startswith("m:users:"):   return cb_users(call, int(parts[2]))
    if data == "m:top":         return cb_top(call)
    if data == "m:create_code": return cb_create_code(call)
    if data.startswith("m:codes:"):   return cb_codes(call, int(parts[2]))
    if data == "m:gen_keys":    return cb_gen_keys(call)
    if data == "m:free_keys":   return cb_free_keys(call)
    if data == "m:give_credit": return cb_give_credit(call)
    if data.startswith("m:receipts:"): return cb_receipts(call, int(parts[2]))
    if data.startswith("m:banned:"):   return cb_banned(call, int(parts[2]))
    if data.startswith("m:feedback:"): return cb_feedback(call, int(parts[2]))
    if data == "m:broadcast":   return cb_broadcast(call)
    if data == "m:maintenance": return cb_maintenance(call)
    if data == "m:referral":    return cb_referral_toggle(call)
    if data == "m:help":        return cb_help(call)

    # ───── USER FEATURES ─────
    if data == "u:profile":     return cb_profile(call)
    if data == "u:daily":       return cb_daily(call)
    if data == "u:spin":        return cb_spin(call)
    if data == "u:voucher":     return cb_voucher(call)
    if data == "u:gift":        return cb_gift(call)

    # ───── SYSTEM ─────
    if data == "s:status":      return cb_status(call)
    if data == "s:version":     return cb_version(call)

    # ───── ACTIONS ─────
    if data.startswith("act:ban:"):     return act_ban(call, int(parts[2]))
    if data.startswith("act:unban:"):   return act_unban(call, int(parts[2]))
    if data.startswith("act:delcode:"): return act_delcode(call, parts[2])
    if data.startswith("act:replyfb:"): return act_replyfb(call, int(parts[2]))

    toast(call, "Unknown action")

# ══════════════════════ ADMIN CALLBACKS ══════════════════════
def cb_stats(call):
    total = db_exec("SELECT COUNT(*) FROM users", (), "one")[0]
    banned = db_exec("SELECT COUNT(*) FROM users WHERE banned=1", (), "one")[0]
    credits = db_exec("SELECT COALESCE(SUM(credits),0) FROM users", (), "one")[0]
    codes = db_exec("SELECT COUNT(*) FROM codes", (), "one")[0]
    active_codes = db_exec("SELECT COUNT(*) FROM codes WHERE uses_left>0", (), "one")[0]
    fbs = db_exec("SELECT COUNT(*) FROM feedback", (), "one")[0]
    refs = db_exec("SELECT COUNT(*) FROM referrals", (), "one")[0]
    txt = (
        "╭────────────────────────╮\n"
        "  📊 <b>GLOBAL STATS</b>\n"
        "╰────────────────────────╯\n\n"
        f"👥 Total Users: <b>{total:,}</b>\n"
        f"🚫 Banned: <b>{banned:,}</b>\n"
        f"💰 Total Credits: <b>{credits:,}</b>\n\n"
        f"🎟️ Total Codes: <b>{codes:,}</b>\n"
        f"✅ Active Codes: <b>{active_codes:,}</b>\n\n"
        f"📝 Feedback: <b>{fbs:,}</b>\n"
        f"🤝 Referrals: <b>{refs:,}</b>\n\n"
        f"🕒 <i>Updated: {datetime.now().strftime('%H:%M:%S')}</i>"
    )
    show(call, txt, back_row())
    toast(call, "✅ Stats loaded")

def cb_quick(call):
    total = db_exec("SELECT COUNT(*) FROM users", (), "one")[0]
    today_start = int(datetime.now().replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    active_today = db_exec("SELECT COUNT(*) FROM users WHERE last_active>=?", (today_start,), "one")[0]
    new_today = db_exec("SELECT COUNT(*) FROM users WHERE join_date>=?", (today_start,), "one")[0]
    txt = (
        "⚡ <b>QUICK STATS</b>\n" + divider() + "\n\n"
        f"👥 Total: <b>{total:,}</b>\n"
        f"🟢 Active today: <b>{active_today:,}</b>\n"
        f"🆕 New today: <b>{new_today:,}</b>\n"
        f"🛠️ Maintenance: <b>{'ON' if gs('maintenance','0')=='1' else 'OFF'}</b>\n"
        f"🤝 Referral: <b>{'ON' if gs('referral','0')=='1' else 'OFF'}</b>"
    )
    show(call, txt, back_row())
    toast(call)

def cb_users(call, page):
    rows = db_exec("SELECT user_id,username,first_name,credits,banned FROM users ORDER BY join_date DESC", (), "all")
    items, p, total = paginate(rows, page, 8)
    txt = f"👥 <b>USERS</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    for uid_, un, fn, cr, bn in items:
        tag = "🚫" if bn else "👤"
        name = safe_name(fn or un or str(uid_), 18)
        txt += f"{tag} <b>{name}</b>  <code>{uid_}</code>\n"
        txt += f"   💰 {cr:,} credits\n\n"
        if bn:
            mk.add(InlineKeyboardButton(f"✅ Unban {name}", callback_data=f"act:unban:{uid_}"))
        else:
            mk.add(InlineKeyboardButton(f"🚫 Ban {name}", callback_data=f"act:ban:{uid_}"))
    if not items: txt += "<i>No users yet.</i>\n"
    mk.row(*page_nav(f"m:users", p, total))
    show(call, txt, mk)
    toast(call)

def cb_top(call):
    rows = db_exec("SELECT first_name,username,credits FROM users ORDER BY credits DESC LIMIT 10", (), "all")
    txt = f"🏆 <b>TOP 10 — CREDITS</b>\n{divider()}\n\n"
    medals = ["🥇","🥈","🥉"] + ["🏅"]*7
    for i, (fn, un, cr) in enumerate(rows):
        name = safe_name(fn or un or "?", 16)
        txt += f"{medals[i]} <b>{name}</b> — 💰 {cr:,}\n"
    if not rows: txt += "<i>No data.</i>"
    show(call, txt, back_row())
    toast(call)

def cb_create_code(call):
    bot.answer_callback_query(call.id, "📝 Send code details:\nFORMAT: TYPE USES DAYS\nExample: VIP 50 30", show_alert=True)
    PENDING[call.from_user.id] = {"act": "create_code"}
    bot.send_message(call.message.chat.id,
        "🎁 <b>Create Code</b>\n" + divider() + "\n\n"
        "Send in format:\n<code>TYPE USES DAYS</code>\n\n"
        "• <b>TYPE</b>: TRIAL / BASIC / VIP / LIFETIME\n"
        "• <b>USES</b>: integer (e.g. 50)\n"
        "• <b>DAYS</b>: expiry days (0 = no expiry)\n\n"
        "<i>Example:</i> <code>VIP 50 30</code>\n\nSend /cancel to cancel."
    )

def cb_codes(call, page):
    rows = db_exec("SELECT code,type,uses_left,max_uses,expires_at,redeemed_count FROM codes ORDER BY created_at DESC", (), "all")
    items, p, total = paginate(rows, page, 6)
    txt = f"🎟️ <b>CODES LIST</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    now = int(time.time())
    for code, tp, left, mx, exp, rc in items:
        status = "✅" if left > 0 and (not exp or exp > now) else "❌"
        exp_s = ts_str(exp) if exp else "Never"
        txt += (
            f"{status} <code>{code}</code>\n"
            f"   🏷️ {tp} · 🎫 {left}/{mx} · ♻️ {rc}\n"
            f"   ⏰ {exp_s}\n\n"
        )
        mk.add(InlineKeyboardButton(f"🗑️ Delete {code[:20]}", callback_data=f"act:delcode:{code}"))
    if not items: txt += "<i>No codes.</i>"
    mk.row(*page_nav(f"m:codes", p, total))
    show(call, txt, mk)
    toast(call)

def cb_gen_keys(call):
    key = gen_key()
    db_exec("INSERT INTO codes(code,type,uses_left,max_uses,created_by,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
            (key, "FREE", 1, 1, call.from_user.id, int(time.time()), int(time.time())+7*86400))
    txt = (
        "🔑 <b>KEY GENERATED</b>\n" + divider() + "\n\n"
        f"<code>{key}</code>\n\n"
        f"🏷️ Type: FREE\n🎫 Uses: 1\n⏰ Expires: {ts_str(int(time.time())+7*86400)}"
    )
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("🔙 Back", callback_data="back:main"))
    show(call, txt, mk)
    toast(call, "✅ Key generated")

def cb_free_keys(call):
    now = int(time.time())
    rows = db_exec("SELECT code,expires_at FROM codes WHERE type='FREE' AND uses_left>0 AND (expires_at=0 OR expires_at>?) ORDER BY created_at DESC LIMIT 5", (now,), "all")
    txt = "🎁 <b>ACTIVE FREE KEYS</b>\n" + divider() + "\n\n"
    for code, exp in rows:
        txt += f"🔑 <code>{code}</code>\n   ⏰ {ts_str(exp) if exp else 'Never'}\n\n"
    if not rows: txt += "<i>No free keys active.</i>"
    show(call, txt, back_row())
    toast(call)

def cb_give_credit(call):
    bot.answer_callback_query(call.id, "💳 Send: USER_ID AMOUNT", show_alert=True)
    PENDING[call.from_user.id] = {"act": "give_credit"}
    bot.send_message(call.message.chat.id,
        "💳 <b>Give Credit</b>\n" + divider() + "\n\n"
        "Send in format:\n<code>USER_ID AMOUNT</code>\n\n"
        "• Use negative AMOUNT to deduct.\n\n"
        "<i>Example:</i> <code>123456789 100</code>\n\nSend /cancel to cancel."
    )

def cb_receipts(call, page):
    rows = db_exec("SELECT user_id,action,amount,note,ts FROM receipts ORDER BY id DESC", (), "all")
    items, p, total = paginate(rows, page, 8)
    txt = f"🧾 <b>RECEIPTS</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    for uid_, act, amt, note, ts in items:
        sign = "+" if amt >= 0 else ""
        txt += f"<code>{uid_}</code> · <b>{act}</b> · {sign}{amt:,} · <i>{ago(ts)} ago</i>\n"
        if note: txt += f"   <i>{safe_name(note,40)}</i>\n"
        txt += "\n"
    if not items: txt += "<i>No receipts.</i>"
    mk = InlineKeyboardMarkup()
    mk.row(*page_nav(f"m:receipts", p, total))
    show(call, txt, mk)
    toast(call)

def cb_banned(call, page):
    rows = db_exec("SELECT user_id,username,first_name,ban_until FROM users WHERE banned=1", (), "all")
    items, p, total = paginate(rows, page, 8)
    txt = f"🚫 <b>BANNED USERS</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    for uid_, un, fn, until in items:
        name = safe_name(fn or un or str(uid_), 18)
        ut = ts_str(until) if until else "Permanent"
        txt += f"🚫 <b>{name}</b>  <code>{uid_}</code>\n   ⏰ {ut}\n\n"
        mk.add(InlineKeyboardButton(f"✅ Unban {name}", callback_data=f"act:unban:{uid_}"))
    if not items: txt += "<i>No banned users.</i>"
    mk.row(*page_nav(f"m:banned", p, total))
    show(call, txt, mk)
    toast(call)

def cb_feedback(call, page):
    rows = db_exec("SELECT id,user_id,rating,text,replied,reply_text,ts FROM feedback ORDER BY id DESC", (), "all")
    items, p, total = paginate(rows, page, 6)
    txt = f"📝 <b>FEEDBACK LOG</b>  <i>(page {p}/{total})</i>\n{divider()}\n\n"
    mk = InlineKeyboardMarkup(row_width=1)
    for fid, uid_, rt, tx, rp, rpt, ts in items:
        stars = "⭐" * rt
        txt += f"<b>#{fid}</b> · <code>{uid_}</code> · {stars}\n"
        txt += f"<i>{safe_name(tx,60)}</i>\n"
        txt += f"🕒 {ago(ts)} ago · {'✅ Replied' if rp else '⏳ Pending'}\n\n"
        if not rp:
            mk.add(InlineKeyboardButton(f"↩️ Reply #{fid}", callback_data=f"act:replyfb:{fid}"))
    if not items: txt += "<i>No feedback.</i>"
    mk.row(*page_nav(f"m:feedback", p, total))
    show(call, txt, mk)
    toast(call)

def cb_broadcast(call):
    bot.answer_callback_query(call.id, "📢 Send broadcast message", show_alert=True)
    PENDING[call.from_user.id] = {"act": "broadcast"}
    bot.send_message(call.message.chat.id,
        "📢 <b>Broadcast</b>\n" + divider() + "\n\n"
        "Send the message to broadcast to all users.\n"
        "Supports <b>HTML</b> formatting.\n\nSend /cancel to cancel."
    )

def cb_maintenance(call):
    cur = gs("maintenance","0") == "1"
    new = "0" if cur else "1"
    ss("maintenance", new)
    status = "🛠️ ON" if new == "1" else "🟢 OFF"
    toast(call, f"Maintenance: {status}")
    show(call, welcome(call.from_user), main_menu(call.from_user.id))

def cb_referral_toggle(call):
    cur = gs("referral","0") == "1"
    new = "0" if cur else "1"
    ss("referral", new)
    toast(call, f"Referral: {'ON ✅' if new=='1' else 'OFF ❌'}")
    show(call, welcome(call.from_user), main_menu(call.from_user.id))

def cb_help(call):
    txt = (
        "❓ <b>HELP — AERI GEN VIP</b>\n" + divider() + "\n\n"
        "<b>👤 USER COMMANDS</b>\n"
        "• /start — Main menu\n"
        "• /redeem CODE — Redeem key\n"
        "• /profile — Your profile\n"
        "• /daily — Claim daily reward\n"
        "• /spin — Spin the wheel\n"
        "• /ref — Get referral link\n\n"
        "<b>👑 ADMIN COMMANDS</b>\n"
        "• /ban ID DAYS — Ban user\n"
        "• /unban ID — Unban user\n"
        "• /credit ID AMOUNT — Change credits\n"
        "• /broadcast — Broadcast\n"
        "• /backup — Send DB backup\n"
        "• /health — Bot health\n\n"
        "<i>Tip: gamitin ang menu buttons para sa mas mabilis na access.</i>"
    )
    show(call, txt, back_row())
    toast(call)

# ══════════════════════ USER CALLBACKS ══════════════════════
def cb_profile(call):
    u = get_user(call.from_user.id)
    refs = db_exec("SELECT COUNT(*) FROM referrals WHERE referrer_id=?", (u["user_id"],), "one")[0]
    txt = (
        "👤 <b>YOUR PROFILE</b>\n" + divider() + "\n\n"
        f"🆔 ID: <code>{u['user_id']}</code>\n"
        f"🏷️ Name: <b>{safe_name(u['first_name'] or u['username'] or '?', 20)}</b>\n"
        f"💰 Credits: <b>{u['credits']:,}</b>\n"
        f"🎰 Total Spins: <b>{u['total_spins']}</b>\n"
        f"🤝 Referrals: <b>{refs}</b>\n"
        f"📅 Joined: {ts_str(u['join_date'])}\n"
        f"🕒 Last seen: {ago(u['last_active'])} ago"
    )
    mk = InlineKeyboardMarkup()
    mk.row(
        InlineKeyboardButton("🎁 Daily", callback_data="u:daily"),
        InlineKeyboardButton("🎰 Spin", callback_data="u:spin"),
    )
    mk.add(InlineKeyboardButton("🔙 Menu", callback_data="back:main"))
    show(call, txt, mk)
    toast(call)

def cb_daily(call):
    u = get_user(call.from_user.id)
    now = int(time.time())
    if now - u["last_daily"] < 86400:
        wait = 86400 - (now - u["last_daily"])
        h, m = wait // 3600, (wait % 3600) // 60
        toast(call, f"⏳ Wait {h}h {m}m", alert=True)
        return
    reward = DAILY_REWARD + random.randint(0, 25)
    db_exec("UPDATE users SET credits=credits+?, last_daily=? WHERE user_id=?", (reward, now, u["user_id"]))
    add_receipt(u["user_id"], "DAILY", reward, "daily bonus")
    txt = (
        "🎁 <b>DAILY REWARD</b>\n" + divider() + "\n\n"
        f"💰 You received: <b>+{reward} credits</b>\n\n"
        f"📅 Come back tomorrow for more!\n"
        f"💳 New balance: <b>{u['credits'] + reward:,}</b>"
    )
    show(call, txt, back_row())
    toast(call, f"🎉 +{reward} credits")

def cb_spin(call):
    u = get_user(call.from_user.id)
    if u["credits"] < 10:
        toast(call, "❌ Need 10 credits to spin!", alert=True)
        return
    prizes = [0, 5, 10, 15, 20, 25, 50, 100]
    weights = [30, 25, 20, 10, 8, 4, 2, 1]
    prize = random.choices(prizes, weights=weights, k=1)[0]
    net = prize - 10
    db_exec("UPDATE users SET credits=credits+?, total_spins=total_spins+1 WHERE user_id=?", (net, u["user_id"]))
    add_receipt(u["user_id"], "SPIN", net, f"prize={prize}")
    txt = (
        "🎰 <b>SPIN RESULT</b>\n" + divider() + "\n\n"
        f"🎯 Cost: <b>-10 credits</b>\n"
        f"🏆 Prize: <b>+{prize} credits</b>\n\n"
        f"{'✅ Net: +' if net>=0 else '❌ Net: '}<b>{net} credits</b>\n"
        f"💳 Balance: <b>{u['credits'] + net:,}</b>"
    )
    show(call, txt, back_row())
    toast(call, f"{'🎉' if net>0 else '😐'} {'+' if net>=0 else ''}{net}")

def cb_voucher(call):
    bot.answer_callback_query(call.id, "🎫 Send voucher code", show_alert=True)
    PENDING[call.from_user.id] = {"act": "voucher"}
    bot.send_message(call.message.chat.id,
        "🎫 <b>Redeem Voucher</b>\n" + divider() + "\n\n"
        "Send your voucher code.\n\nSend /cancel to cancel."
    )

def cb_gift(call):
    bot.answer_callback_query(call.id, "💝 Send: USER_ID AMOUNT", show_alert=True)
    PENDING[call.from_user.id] = {"act": "gift"}
    bot.send_message(call.message.chat.id,
        "💝 <b>Gift Credits</b>\n" + divider() + "\n\n"
        "Send in format:\n<code>USER_ID AMOUNT</code>\n\n"
        "<i>Example:</i> <code>123456789 50</code>\n\nSend /cancel to cancel."
    )

def cb_status(call):
    uptime = int(time.time() - START_TIME)
    h, m, s = uptime // 3600, (uptime % 3600) // 60, uptime % 60
    txt = (
        "📡 <b>BOT STATUS</b>\n" + divider() + "\n\n"
        f"✅ Bot: <b>Online</b>\n"
        f"⏱️ Uptime: <b>{h}h {m}m {s}s</b>\n"
        f"🛠️ Maintenance: <b>{'ON' if gs('maintenance','0')=='1' else 'OFF'}</b>\n"
        f"🤝 Referral: <b>{'ON' if gs('referral','0')=='1' else 'OFF'}</b>\n"
        f"👥 Users online: <b>?</b>\n"
        f"🔖 Version: <code>v{VERSION}</code>"
    )
    show(call, txt, back_row())
    toast(call)

def cb_version(call):
    txt = (
        "🔖 <b>VERSION</b>\n" + divider() + "\n\n"
        f"🎯 <b>AERI GEN VIP</b>\n"
        f"📦 Version: <code>v{VERSION}</code>\n\n"
        "🆕 <b>What's new</b>\n"
        "• SQLite persistence\n"
        "• Force-Join protection\n"
        "• Cooldowns & anti-spam\n"
        "• Key expiry & tracking\n"
        "• Daily bonus & Spin\n"
        "• Voucher & Gift system\n"
        "• Pagination & inline edit\n"
        "• Watchdog auto-restart"
    )
    show(call, txt, back_row())
    toast(call)

# ══════════════════════ ACTIONS ══════════════════════
def act_ban(call, uid_):
    db_exec("UPDATE users SET banned=1, ban_until=0 WHERE user_id=?", (uid_,))
    add_receipt(uid_, "BAN", 0, f"by {call.from_user.id}")
    toast(call, "🚫 User banned")
    cb_users(call, 1)

def act_unban(call, uid_):
    db_exec("UPDATE users SET banned=0, ban_until=0 WHERE user_id=?", (uid_,))
    add_receipt(uid_, "UNBAN", 0, f"by {call.from_user.id}")
    toast(call, "✅ User unbanned")
    cb_users(call, 1)

def act_delcode(call, code):
    db_exec("DELETE FROM codes WHERE code=?", (code,))
    toast(call, "🗑️ Code deleted")
    cb_codes(call, 1)

def act_replyfb(call, fid):
    bot.answer_callback_query(call.id, "📝 Send reply", show_alert=True)
    PENDING[call.from_user.id] = {"act": "reply_fb", "fid": fid}
    bot.send_message(call.message.chat.id,
        f"↩️ <b>Reply to feedback #{fid}</b>\n\nSend your reply text. /cancel to cancel."
    )

# ══════════════════════ PENDING (NEXT STEP) ══════════════════════
PENDING = {}

@bot.message_handler(func=lambda m: m.from_user.id in PENDING and not m.text.startswith("/"))
def handle_pending(msg):
    uid = msg.from_user.id
    st = PENDING.pop(uid, None)
    if not st: return
    act = st["act"]
    txt = (msg.text or "").strip()

    if act == "create_code":
        try:
            parts = txt.split()
            tp = parts[0].upper()
            uses = int(parts[1])
            days = int(parts[2])
            code = gen_key(tp[:3] if tp[:3].isalpha() else "AERI")
            exp = int(time.time()) + days*86400 if days > 0 else 0
            db_exec("INSERT INTO codes(code,type,uses_left,max_uses,created_by,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
                    (code, tp, uses, uses, uid, int(time.time()), exp))
            bot.send_message(msg.chat.id,
                "✅ <b>Code Created!</b>\n" + divider() + "\n\n"
                f"<code>{code}</code>\n\n"
                f"🏷️ Type: <b>{tp}</b>\n"
                f"🎫 Uses: <b>{uses}</b>\n"
                f"⏰ Expires: <b>{ts_str(exp) if exp else 'Never'}</b>"
            )
        except Exception as e:
            bot.send_message(msg.chat.id, f"❌ <b>Invalid format:</b> {e}\n\nTry: <code>VIP 50 30</code>")
        return

    if act == "give_credit":
        try:
            parts = txt.split()
            target = int(parts[0]); amt = int(parts[1])
            if not db_exec("SELECT 1 FROM users WHERE user_id=?", (target,), "one"):
                bot.send_message(msg.chat.id, "❌ User not found.")
                return
            db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (amt, target))
            add_receipt(target, "CREDIT", amt, f"by {uid}")
            bot.send_message(msg.chat.id, f"✅ Gave <b>{amt:+,}</b> credits to <code>{target}</code>")
            try: bot.send_message(target, f"💰 You received <b>{amt:+,} credits</b> from admin.")
            except Exception: pass
        except Exception as e:
            bot.send_message(msg.chat.id, f"❌ Invalid: {e}")
        return

    if act == "voucher":
        code = txt.strip().upper()
        row = db_exec("SELECT value,uses_left FROM vouchers WHERE code=?", (code,), "one")
        if not row or row[1] <= 0:
            bot.send_message(msg.chat.id, "❌ Invalid or expired voucher.")
            return
        val, left = row
        db_exec("UPDATE vouchers SET uses_left=uses_left-1 WHERE code=?", (code,))
        db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (val, uid))
        add_receipt(uid, "VOUCHER", val, code)
        bot.send_message(msg.chat.id, f"🎫 <b>Voucher redeemed!</b>\n\n💰 +{val} credits")
        return

    if act == "gift":
        try:
            parts = txt.split()
            target = int(parts[0]); amt = int(parts[1])
            sender = get_user(uid)
            if amt <= 0: raise ValueError("Amount must be positive")
            if sender["credits"] < amt:
                bot.send_message(msg.chat.id, "❌ Not enough credits.")
                return
            if not db_exec("SELECT 1 FROM users WHERE user_id=?", (target,), "one"):
                bot.send_message(msg.chat.id, "❌ Target user not found.")
                return
            db_exec("UPDATE users SET credits=credits-? WHERE user_id=?", (amt, uid))
            db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (amt, target))
            add_receipt(uid, "GIFT OUT", -amt, f"to {target}")
            add_receipt(target, "GIFT IN", amt, f"from {uid}")
            bot.send_message(msg.chat.id, f"💝 Gifted <b>{amt:,}</b> credits to <code>{target}</code>")
            try: bot.send_message(target, f"💝 You received <b>{amt:,} credits</b> from <code>{uid}</code>!")
            except Exception: pass
        except Exception as e:
            bot.send_message(msg.chat.id, f"❌ Invalid: {e}")
        return

    if act == "broadcast":
        bot.send_message(msg.chat.id, "📢 Broadcasting…")
        sent, failed = 0, 0
        for (target,) in db_exec("SELECT user_id FROM users WHERE banned=0", (), "all"):
            try:
                bot.send_message(target, txt)
                sent += 1
                time.sleep(0.05)
            except Exception:
                failed += 1
        bot.send_message(msg.chat.id, f"📢 <b>Done!</b>\n\n✅ Sent: <b>{sent}</b>\n❌ Failed: <b>{failed}</b>")
        return

    if act == "reply_fb":
        fid = st["fid"]
        row = db_exec("SELECT user_id FROM feedback WHERE id=?", (fid,), "one")
        if not row:
            bot.send_message(msg.chat.id, "❌ Feedback not found.")
            return
        target = row[0]
        db_exec("UPDATE feedback SET replied=1, reply_text=? WHERE id=?", (txt, fid))
        try:
            bot.send_message(target, f"📬 <b>Admin replied to your feedback</b>\n\n<i>{txt}</i>")
            bot.send_message(msg.chat.id, "✅ Reply sent.")
        except Exception:
            bot.send_message(msg.chat.id, "⚠️ Could not reach user, but saved.")
        return

@bot.message_handler(commands=["cancel"])
def cmd_cancel(msg):
    if msg.from_user.id in PENDING:
        PENDING.pop(msg.from_user.id)
        bot.send_message(msg.chat.id, "❎ Cancelled.")

# ══════════════════════ EXTRA COMMANDS ══════════════════════
@bot.message_handler(commands=["redeem"])
def cmd_redeem(msg):
    if len(msg.text.split()) < 2:
        bot.reply_to(msg, "Usage: <code>/redeem CODE</code>")
        return
    code = msg.text.split(maxsplit=1)[1].strip().upper()
    row = db_exec("SELECT type,uses_left,expires_at FROM codes WHERE code=?", (code,), "one")
    if not row:
        bot.reply_to(msg, "❌ Invalid code.")
        return
    tp, left, exp = row
    if left <= 0:
        bot.reply_to(msg, "❌ Code already used.")
        return
    if exp and exp < int(time.time()):
        bot.reply_to(msg, "❌ Code expired.")
        return
    db_exec("UPDATE codes SET uses_left=uses_left-1, redeemed_count=redeemed_count+1 WHERE code=?", (code,))
    reward = {"TRIAL": 20, "BASIC": 50, "VIP": 100, "LIFETIME": 500, "FREE": 10}.get(tp, 10)
    db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (reward, msg.from_user.id))
    add_receipt(msg.from_user.id, "CODE", reward, code)
    bot.reply_to(msg, f"✅ Redeemed <code>{code}</code> ({tp})\n💰 +{reward} credits")

@bot.message_handler(commands=["profile"])
def cmd_profile(msg): ensure_user(msg.from_user); cb_profile_fake(msg)

def cb_profile_fake(msg):
    u = get_user(msg.from_user.id)
    txt = (
        "👤 <b>YOUR PROFILE</b>\n" + divider() + "\n\n"
        f"🆔 <code>{u['user_id']}</code>\n"
        f"💰 Credits: <b>{u['credits']:,}</b>\n"
        f"🎰 Spins: <b>{u['total_spins']}</b>"
    )
    bot.send_message(msg.chat.id, txt, reply_markup=back_row())

@bot.message_handler(commands=["daily"])
def cmd_daily(msg):
    ensure_user(msg.from_user)
    u = get_user(msg.from_user.id)
    now = int(time.time())
    if now - u["last_daily"] < 86400:
        bot.reply_to(msg, "⏳ Already claimed. Come back later.")
        return
    reward = DAILY_REWARD + random.randint(0, 25)
    db_exec("UPDATE users SET credits=credits+?, last_daily=? WHERE user_id=?", (reward, now, msg.from_user.id))
    add_receipt(msg.from_user.id, "DAILY", reward)
    bot.reply_to(msg, f"🎁 Daily: <b>+{reward} credits</b>")

@bot.message_handler(commands=["spin"])
def cmd_spin(msg):
    ensure_user(msg.from_user)
    u = get_user(msg.from_user.id)
    if u["credits"] < 10:
        bot.reply_to(msg, "❌ Need 10 credits.")
        return
    prize = random.choice([0,5,10,15,20,25,50,100])
    net = prize - 10
    db_exec("UPDATE users SET credits=credits+?, total_spins=total_spins+1 WHERE user_id=?", (net, msg.from_user.id))
    bot.reply_to(msg, f"🎰 Prize: <b>+{prize}</b>\nNet: <b>{net:+}</b>")

@bot.message_handler(commands=["ref"])
def cmd_ref(msg):
    ensure_user(msg.from_user)
    uid = msg.from_user.id
    link = f"https://t.me/{bot.get_me().username}?start=ref_{uid}"
    count = db_exec("SELECT COUNT(*) FROM referrals WHERE referrer_id=?", (uid,), "one")[0]
    bot.reply_to(msg, f"🤝 <b>Your referral link:</b>\n\n{link}\n\n👥 Invited: <b>{count}</b>")

@bot.message_handler(commands=["ban"])
def cmd_ban(msg):
    if not is_admin(msg.from_user.id): return bot.reply_to(msg, "👑 Admin only.")
    parts = msg.text.split()
    if len(parts) < 2: return bot.reply_to(msg, "Usage: /ban USER_ID [DAYS]")
    try:
        target = int(parts[1])
        days = int(parts[2]) if len(parts) > 2 else 0
        until = int(time.time()) + days*86400 if days else 0
        db_exec("UPDATE users SET banned=1, ban_until=? WHERE user_id=?", (until, target))
        bot.reply_to(msg, f"🚫 Banned <code>{target}</code> ({'until '+ts_str(until) if until else 'permanent'})")
    except Exception as e:
        bot.reply_to(msg, f"❌ {e}")

@bot.message_handler(commands=["unban"])
def cmd_unban(msg):
    if not is_admin(msg.from_user.id): return bot.reply_to(msg, "👑 Admin only.")
    parts = msg.text.split()
    if len(parts) < 2: return bot.reply_to(msg, "Usage: /unban USER_ID")
    try:
        target = int(parts[1])
        db_exec("UPDATE users SET banned=0, ban_until=0 WHERE user_id=?", (target,))
        bot.reply_to(msg, f"✅ Unbanned <code>{target}</code>")
    except Exception as e:
        bot.reply_to(msg, f"❌ {e}")

@bot.message_handler(commands=["credit"])
def cmd_credit(msg):
    if not is_admin(msg.from_user.id): return bot.reply_to(msg, "👑 Admin only.")
    parts = msg.text.split()
    if len(parts) < 3: return bot.reply_to(msg, "Usage: /credit USER_ID AMOUNT")
    try:
        target, amt = int(parts[1]), int(parts[2])
        db_exec("UPDATE users SET credits=credits+? WHERE user_id=?", (amt, target))
        add_receipt(target, "CREDIT", amt, f"by {msg.from_user.id}")
        bot.reply_to(msg, f"✅ <code>{target}</code>: {amt:+} credits")
    except Exception as e:
        bot.reply_to(msg, f"❌ {e}")

@bot.message_handler(commands=["backup"])
def cmd_backup(msg):
    if not is_admin(msg.from_user.id): return
    try:
        with open(DB_PATH, "rb") as f:
            bot.send_document(msg.chat.id, f, caption=f"📦 DB backup · {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    except Exception as e:
        bot.reply_to(msg, f"❌ Backup failed: {e}")

@bot.message_handler(commands=["health"])
def cmd_health(msg):
    if not is_admin(msg.from_user.id): return
    uptime = int(time.time() - START_TIME)
    h, m, s = uptime // 3600, (uptime % 3600) // 60, uptime % 60
    bot.reply_to(msg,
        f"❤️ <b>Health Check</b>\n"
        f"⏱️ Uptime: {h}h {m}m {s}s\n"
        f"💾 DB: <code>{DB_PATH}</code>\n"
        f"👥 Users: {db_exec('SELECT COUNT(*) FROM users', (), 'one')[0]:,}\n"
        f"🧵 Active threads: {threading.active_count()}"
    )

# ══════════════════════ FEEDBACK COLLECTOR ══════════════════════
@bot.message_handler(commands=["feedback"])
def cmd_feedback(msg):
    ensure_user(msg.from_user)
    PENDING[msg.from_user.id] = {"act": "feedback"}
    bot.send_message(msg.chat.id,
        "📝 <b>Send Feedback</b>\n" + divider() + "\n\n"
        "Format: <code>RATING|TEXT</code>\n"
        "RATING = 1-5 stars\n\n"
        "<i>Example:</i> <code>5|Great bot!</code>\n\nSend /cancel to cancel."
    )

# Override pending for feedback
_old_handle = handle_pending
@bot.message_handler(func=lambda m: m.from_user.id in PENDING and PENDING[m.from_user.id].get("act") == "feedback" and not m.text.startswith("/"))
def handle_feedback(msg):
    uid = msg.from_user.id
    PENDING.pop(uid)
    txt = msg.text or ""
    try:
        if "|" in txt:
            r, t = txt.split("|", 1)
            rating = max(1, min(5, int(r.strip())))
            text = t.strip()
        else:
            rating, text = 5, txt.strip()
        db_exec("INSERT INTO feedback(user_id,rating,text,ts) VALUES(?,?,?,?)",
                (uid, rating, text, int(time.time())))
        bot.send_message(msg.chat.id,
            f"✅ <b>Feedback received!</b>\n\n{'⭐'*rating}\n<i>Thanks for your input.</i>"
        )
    except Exception as e:
        bot.send_message(msg.chat.id, f"❌ Invalid: {e}")

# ══════════════════════ WATCHDOG ══════════════════════
START_TIME = time.time()

def watchdog():
    while True:
        time.sleep(60)
        try:
            # Check DB lock by doing a light query
            db_exec("SELECT 1", (), "one")
        except Exception as e:
            print(f"[WATCHDOG] DB error: {e}")

# ══════════════════════ MAIN ══════════════════════
def main():
    print(f"🚀 AERI GEN VIP v{VERSION} starting…")
    try:
        me = bot.get_me()
        print(f"✅ Bot: @{me.username} (ID: {me.id})")
    except Exception as e:
        print(f"❌ Invalid token: {e}")
        sys.exit(1)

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