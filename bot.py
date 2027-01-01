# bot.py
import os, re, json, random, asyncio, logging, uuid, requests
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)
import config

os.makedirs(config.DATA_DIR, exist_ok=True)
logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)

# ================= GUARANTEED WEBHOOK CLEANUP =================
def force_delete_webhook():
    """Direct HTTP deleteWebhook bago pa mag-start ang bot para walang 409 Conflict."""
    try:
        url = f"https://api.telegram.org/bot{config.TOKEN}/deleteWebhook"
        r = requests.post(url, json={"drop_pending_updates": True}, timeout=10)
        logging.info(f"Webhook cleanup: {r.status_code} {r.text}")
        return r.ok
    except Exception as e:
        logging.error(f"Webhook cleanup failed: {e}")
        return False

def get_webhook_info():
    try:
        url = f"https://api.telegram.org/bot{config.TOKEN}/getWebhookInfo"
        r = requests.get(url, timeout=10)
        logging.info(f"Webhook info: {r.text}")
        return r.json()
    except Exception as e:
        logging.error(f"getWebhookInfo failed: {e}")
        return None

# ================= STORAGE =================
def load_json(name, default):
    p = os.path.join(config.DATA_DIR, f"{name}.json")
    if not os.path.exists(p): return default
    try:
        with open(p, "r", encoding="utf-8") as f: return json.load(f)
    except: return default

def save_json(name, data):
    p = os.path.join(config.DATA_DIR, f"{name}.json")
    with open(p, "w", encoding="utf-8") as f: json.dump(data, f, indent=2)

def get_cfg():
    return load_json("config", {
        "maintenance": False, "referral": False,
        "qr_file_id": config.DEFAULT_QR_FILE_ID,
        "pending_receipts": {}, "transactions": [],
        "feedback_logs": [], "codes": {}, "free_keys": [], "banned": {}
    })
def save_cfg(d): save_json("config", d)
def get_users(): return load_json("users", {})
def save_users(d): save_json("users", d)

def get_user(uid):
    users = get_users()
    k = str(uid)
    today = str(datetime.now().date())
    if k not in users:
        users[k] = {
            "credits": 0, "premium_until": None, "banned_until": None,
            "daily_used": 0, "daily_date": today, "last_active": today,
            "name": "", "username": "", "total_generated": 0,
            "total_topup": 0, "purchase_history": [], "lang": "en",
            "clean_session": 0
        }
        save_users(users)
    elif users[k].get("daily_date") != today:
        users[k]["daily_used"] = 0
        users[k]["daily_date"] = today
        save_users(users)
    return users[k]

def update_user(uid, **kwargs):
    users = get_users()
    k = str(uid)
    if k not in users: get_user(uid); users = get_users()
    users[k].update(kwargs)
    users[k]["last_active"] = str(datetime.now().date())
    save_users(users)

def is_admin(uid): return uid in config.ADMIN_IDS

def is_premium(uid):
    u = get_user(uid)
    if not u.get("premium_until"): return False
    try: return datetime.fromisoformat(u["premium_until"]) > datetime.now()
    except: return False

def get_active_ban(uid):
    u = get_user(uid)
    if not u.get("banned_until"): return None
    try:
        until = datetime.fromisoformat(u["banned_until"])
        if until > datetime.now(): return until
        update_user(uid, banned_until=None)
    except: pass
    return None

# ================= STOCK & SPLITTER =================
LINE_RE = re.compile(r'^\s*([^:\s]+)\s*:\s*(\S+)\s*$')
URL_RE = re.compile(r'(https?://|www\.)', re.IGNORECASE)

def read_saved(typ):
    p = os.path.join(config.DATA_DIR, f"{typ}.txt")
    if not os.path.exists(p): return []
    with open(p, "r", encoding="utf-8", errors="ignore") as f:
        return [l.strip() for l in f if l.strip() and not URL_RE.search(l)]

def get_stock_counts():
    return {k: len(read_saved(k)) for k in ("garena", "gmail", "yahoo")}

def is_valid_format(line: str) -> bool:
    if not line or URL_RE.search(line): return False
    m = LINE_RE.match(line.strip())
    if not m: return False
    user, pwd = m.group(1).strip(), m.group(2).strip()
    return bool(user and pwd)

def parse_text(text):
    buckets = {"garena": [], "gmail": [], "yahoo": [], "urls": 0, "invalid": 0, "dupes": 0}
    existing = {k: set(l.lower() for l in read_saved(k)) for k in ("garena", "gmail", "yahoo")}
    for line in text.splitlines():
        s = line.strip()
        if not s: continue
        if URL_RE.search(s): buckets["urls"] += 1; continue
        if not is_valid_format(s): buckets["invalid"] += 1; continue
        user, pwd = LINE_RE.match(s).groups()
        ul = user.lower()
        cat = "gmail" if ul.endswith("@gmail.com") else ("yahoo" if "@yahoo." in ul else "garena")
        full = f"{user}:{pwd}"
        if full.lower() in existing[cat]: buckets["dupes"] += 1
        else: existing[cat].add(full.lower()); buckets[cat].append(full)
    return buckets

def save_stock(buckets):
    added = {}
    for k in ("garena", "gmail", "yahoo"):
        if buckets[k]:
            p = os.path.join(config.DATA_DIR, f"{k}.txt")
            with open(p, "a", encoding="utf-8") as f: f.write("\n".join(buckets[k]) + "\n")
        added[k] = len(buckets[k])
    return added

def consume_from_stock(typ: str, count: int) -> list:
    p = os.path.join(config.DATA_DIR, f"{typ}.txt")
    if not os.path.exists(p): return []
    lines = read_saved(typ)
    if len(lines) < count: return []
    picked = random.sample(lines, count)
    picked_set = set(picked)
    remaining = [l for l in lines if l not in picked_set]
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(remaining) + ("\n" if remaining else ""))
    return picked

def clean_text(text):
    seen, out, urls, dupes = set(), [], 0, 0
    for line in text.splitlines():
        s = line.strip()
        if not s: continue
        if URL_RE.search(s): urls += 1; continue
        if not is_valid_format(s): continue
        if s.lower() in seen: dupes += 1; continue
        seen.add(s.lower()); out.append(s)
    return out, urls, dupes

# ================= AUTO-DELETE =================
async def auto_delete(context, chat_id, msg_ids, delay):
    await asyncio.sleep(delay)
    for mid in msg_ids:
        try: await context.bot.delete_message(chat_id=chat_id, message_id=mid)
        except: pass

async def send_gen_file(context, chat_id, uid, typ, lines):
    filename = f"{typ}_{config.FILENAME_SUFFIX}.txt"
    content = f"📢 Main Channel: {config.MAIN_CHANNEL_URL}\n" + "━"*22 + "\n" + "\n".join(lines) + "\n"
    path = os.path.join(config.DATA_DIR, filename)
    with open(path, "w", encoding="utf-8") as f: f.write(content)
    msg = await context.bot.send_document(
        chat_id=chat_id, document=InputFile(path, filename=filename),
        caption=f"✅ Generated {len(lines)} **{typ.upper()}** lines.\n⏳ Auto-deletes in 2 minutes.",
        parse_mode="Markdown"
    )
    asyncio.create_task(auto_delete(context, chat_id, [msg.message_id], config.AUTO_DELETE_SECONDS))

# ================= KEYBOARDS =================
def main_menu_kb(uid):
    kb = [
        [InlineKeyboardButton("🎲 Generate", callback_data="menu_gen"),
         InlineKeyboardButton("💳 Top Up Here", callback_data="menu_buy")],
        [InlineKeyboardButton("🧹 Duplicate Remover & URL Remover", callback_data="menu_clean")],
        [InlineKeyboardButton("⭐ Premium", callback_data="menu_prem"),
         InlineKeyboardButton("📊 My Stats", callback_data="menu_mystats")],
        [InlineKeyboardButton("🏆 Top List", callback_data="menu_toplist"),
         InlineKeyboardButton("📱 CODM Account", callback_data="menu_codm")],
        [InlineKeyboardButton("📝 Send Feedback", callback_data="menu_feedback"),
         InlineKeyboardButton("🌐 Language", callback_data="menu_lang")],
        [InlineKeyboardButton("🛡️ Legitimacy", url=config.LEGITIMACY_URL),
         InlineKeyboardButton("📢 Channel", url=config.MAIN_CHANNEL_URL)],
        [InlineKeyboardButton("📝 Feedback Channel", url=config.FEEDBACK_URL)]
    ]
    if is_admin(uid):
        kb.append([InlineKeyboardButton("⚙️ Admin Panel", callback_data="admin_panel")])
    return InlineKeyboardMarkup(kb)

def admin_kb():
    c = get_cfg()
    maint = "ON ✅" if c.get("maintenance") else "OFF ❌"
    ref = "ON ✅" if c.get("referral") else "OFF ❌"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Stats", callback_data="adm_stats"),
         InlineKeyboardButton("🧹 Clean Stock (URL)", callback_data="adm_cleanstock")],
        [InlineKeyboardButton("⚡ Quick Stats", callback_data="adm_qstats"),
         InlineKeyboardButton("🎮 Format Validator", callback_data="adm_validator")],
        [InlineKeyboardButton("👥 Users", callback_data="adm_users"),
         InlineKeyboardButton("💳 Give Credit", callback_data="adm_givecredit")],
        [InlineKeyboardButton("🧾 Receipts", callback_data="adm_receipts"),
         InlineKeyboardButton("🏆 Top List", callback_data="adm_toplist")],
        [InlineKeyboardButton("🚫 Banned", callback_data="adm_banned"),
         InlineKeyboardButton("🎁 Create Code", callback_data="adm_createcode")],
        [InlineKeyboardButton("🎫 Codes List", callback_data="adm_codeslist"),
         InlineKeyboardButton("🔑 Gen Free Keys", callback_data="adm_genfreekeys")],
        [InlineKeyboardButton("🎁 Free Keys", callback_data="adm_freekeys"),
         InlineKeyboardButton("📢 Broadcast", callback_data="adm_broadcast")],
        [InlineKeyboardButton(f"🛠️ Maintenance: {maint}", callback_data="adm_toggle_maint"),
         InlineKeyboardButton(f"🤝 Referral: {ref}", callback_data="adm_toggle_ref")],
        [InlineKeyboardButton("📝 Feedback Log", callback_data="adm_feedbacklog"),
         InlineKeyboardButton("❓ Help", callback_data="adm_help")],
        [InlineKeyboardButton("🛡️ Legitimacy ↗", url=config.LEGITIMACY_URL),
         InlineKeyboardButton("📢 Channel ↗", url=config.MAIN_CHANNEL_URL)],
        [InlineKeyboardButton("📝 Feedback ↗", url=config.FEEDBACK_URL)],
        [InlineKeyboardButton("🔙 Close", callback_data="back_main")]
    ])

# ================= HANDLERS =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    get_user(uid)
    update_user(uid, name=update.effective_user.first_name or "",
                username=update.effective_user.username or "")
    if get_active_ban(uid):
        await update.message.reply_text("🚫 You are banned."); return
    if get_cfg().get("maintenance") and not is_admin(uid):
        await update.message.reply_text("🔧 Maintenance mode."); return
    await update.message.reply_text(
        "👋 Welcome to **AERI GEN VIP**!\n\nSelect an option below:",
        reply_markup=main_menu_kb(uid), parse_mode="Markdown"
    )

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    data = q.data
    u = get_user(uid)
    c = get_cfg()

    if data == "back_main":
        await q.edit_message_text("👋 Welcome to **AERI GEN VIP**!", reply_markup=main_menu_kb(uid), parse_mode="Markdown"); return

    if data == "menu_gen":
        if c.get("maintenance") and not is_admin(uid):
            await q.edit_message_text("🔧 Maintenance mode."); return
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📧 Gmail", callback_data="gentype_gmail")],
            [InlineKeyboardButton("🟡 Yahoo", callback_data="gentype_yahoo")],
            [InlineKeyboardButton("🎮 Garena", callback_data="gentype_garena")],
            [InlineKeyboardButton("🔙 Back", callback_data="back_main")]
        ])
        await q.edit_message_text("🎲 Select type to generate:", reply_markup=kb); return

    if data.startswith("gentype_"):
        typ = data.split("_", 1)[1]
        total = len(read_saved(typ))
        if total == 0:
            await q.edit_message_text(f"⚠️ Out of stock for {typ.upper()}.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="back_main")]])); return
        context.user_data["gen_type"] = typ
        await q.edit_message_text(f"🔢 How many **{typ.upper()}** lines? (1 - {total})", parse_mode="Markdown"); return

    if data == "menu_buy":
        qr_id = c.get("qr_file_id")
        text = (
            "💳 **TOP UP HERE**\n━━━━━━━━━━━━━━━━━━━━\n"
            "₱20 → 5,000 credits\n₱50 → 50,000 credits\n₱100 → 100,000 credits\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Scan QR below, send receipt screenshot after payment."
        )
        if qr_id:
            await q.message.reply_photo(qr_id, caption=text, parse_mode="Markdown")
        else:
            await q.edit_message_text(text + "\n⚠️ QR not set by admin yet.", parse_mode="Markdown")
        return

    if data == "menu_clean":
        rem = config.CLEANER_MAX_FILES - u.get("clean_session", 0)
        if rem <= 0:
            if u["credits"] < config.CLEANER_COST:
                await q.edit_message_text("❌ Not enough credits (100 required)."); return
            update_user(uid, credits=u["credits"] - config.CLEANER_COST, clean_session=0)
            rem = config.CLEANER_MAX_FILES
        context.user_data["mode"] = "clean"
        await q.edit_message_text(
            f"🧹 **Duplicate Remover & URL Remover**\nCost: {config.CLEANER_COST} credits / {config.CLEANER_MAX_FILES} files\nRemaining: {rem}\nSend `.txt` now.",
            parse_mode="Markdown"
        ); return

    if data == "menu_mystats":
        prem = "✅" if is_premium(uid) else "❌"
        hist = u.get("purchase_history", [])
        total_p = sum(h["amount"] for h in hist)
        await q.edit_message_text(
            f"📊 **MY STATS**\n━━━━━━━━━━━━━━━━━━━━\n"
            f"💰 Credits: {u['credits']:,}\n⭐ Premium: {prem}\n"
            f"🛒 Purchases: ₱{total_p} [{len(hist)}x]\n"
            f"🎲 Generated: {u['total_generated']:,}",
            parse_mode="Markdown"
        ); return

    if data == "menu_toplist":
        users = get_users()
        top = sorted(users.items(), key=lambda x: x[1].get("total_topup", 0), reverse=True)[:10]
        txt = "🏆 **TOP LIST**\n━━━━━━━━━━━━━━━━━━━━\n"
        for i, (k, v) in enumerate(top, 1):
            txt += f"{i}. {v.get('name','User')} (@{v.get('username','')}) — ₱{v.get('total_topup',0)} [{len(v.get('purchase_history',[]))}x]\n"
        await q.edit_message_text(txt, parse_mode="Markdown"); return

    if data == "menu_codm":
        await q.message.reply_text(f"📱 **CODM ACCOUNT (LOOTED)**\n━━━━━━━━━━━━━━━━━━━━\n{config.CODM_ACCOUNT_TEXT}", parse_mode="Markdown"); return

    if data == "menu_feedback":
        context.user_data["mode"] = "feedback"
        await q.edit_message_text(
            "📝 **SEND FEEDBACK TO OWNER**\n━━━━━━━━━━━━━━━━━━━━\nType your message below.",
            parse_mode="Markdown"
        ); return

    if data == "menu_prem":
        txt = "⭐ **PREMIUM PLANS**\n━━━━━━━━━━━━━━━━━━━━\n"
        for k, v in config.PREMIUM_PLANS.items():
            txt += f"• {v['name']} — {v['price']}\n"
        txt += "\nSend receipt screenshot after payment to claim."
        await q.edit_message_text(txt, parse_mode="Markdown"); return

    if data == "menu_lang":
        await q.edit_message_text("🌐 Choose language:", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🇬🇧 English", callback_data="setlang_en")],
            [InlineKeyboardButton("🇵🇭 Filipino", callback_data="setlang_fil")],
            [InlineKeyboardButton("🔙 Back", callback_data="back_main")]
        ])); return

    if data.startswith("setlang_"):
        update_user(uid, lang=data.split("_")[1])
        await q.edit_message_text("👋 Welcome!", reply_markup=main_menu_kb(uid)); return

    if data == "admin_panel":
        if not is_admin(uid):
            await q.answer("❌ Admin only.", show_alert=True); return
        await q.edit_message_text("⚙️ **ADMIN PANEL**", reply_markup=admin_kb(), parse_mode="Markdown"); return

    if data == "adm_receipts" and is_admin(uid):
        context.user_data["adm_mode"] = "set_qr"
        await q.edit_message_text("🧾 **RECEIPTS / QR SETUP**\nSend your QR code photo now. It will auto-send to members."); return

    if data == "adm_stats" and is_admin(uid):
        sc = get_stock_counts()
        await q.edit_message_text(
            f"📊 **STOCK STATS**\n━━━━━━━━━━━━━━━━━━━━\n"
            f"📧 gmail.txt: {sc['gmail']:,}\n🟡 yahoo.txt: {sc['yahoo']:,}\n🎮 garena.txt: {sc['garena']:,}",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]), parse_mode="Markdown"
        ); return

    if data == "adm_validator" and is_admin(uid):
        sc = get_stock_counts()
        await q.edit_message_text(
            f"🎮 **FORMAT VALIDATOR**\n━━━━━━━━━━━━━━━━━━━━\n"
            f"Checks: `user:pass`, no URLs, valid structure.\n"
            f"📧 Gmail: {sc['gmail']:,}\n🟡 Yahoo: {sc['yahoo']:,}\n🎮 Garena: {sc['garena']:,}",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]), parse_mode="Markdown"
        ); return

    if data == "adm_qstats" and is_admin(uid):
        users = get_users()
        today = str(datetime.now().date())
        yest = str((datetime.now() - timedelta(days=1)).date())
        today_users = [(v.get("name","User"), v.get("username",""), v.get("credits",0)) for v in users.values() if v.get("last_active") == today]
        yest_users = [(v.get("name","User"), v.get("username",""), v.get("credits",0)) for v in users.values() if v.get("last_active") == yest]
        t = "⚡ **ACTIVE TODAY**\n" + ("\n".join([f"• {n} (@{us}) — {cr:,}c" for n,us,cr in today_users]) if today_users else "No active today.")
        t += f"\n\n👥 Yesterday: {len(yest_users)} users"
        await q.edit_message_text(t, parse_mode="Markdown"); return

    if data == "adm_givecredit" and is_admin(uid):
        context.user_data["adm_mode"] = "givecredit"
        await q.edit_message_text("💳 Send `<user_id> <amount>` (e.g., `123456789 5000`)", parse_mode="Markdown"); return

    if data == "adm_toggle_maint" and is_admin(uid):
        c["maintenance"] = not c.get("maintenance", False); save_cfg(c)
        await q.edit_message_text("⚙️ **ADMIN PANEL**", reply_markup=admin_kb(), parse_mode="Markdown"); return

    if data == "adm_toggle_ref" and is_admin(uid):
        c["referral"] = not c.get("referral", False); save_cfg(c)
        await q.edit_message_text("⚙️ **ADMIN PANEL**", reply_markup=admin_kb(), parse_mode="Markdown"); return

    if data.startswith("appr_") or data.startswith("rej_"):
        if not is_admin(uid): return
        parts = data.split("_")
        action, target_uid, pkg = parts[0], int(parts[1]), parts[2]
        if action == "appr":
            credits = config.CREDIT_PACKAGES[pkg]["credits"]
            price_amt = int(config.CREDIT_PACKAGES[pkg]["price"].replace("₱", ""))
            tu = get_user(target_uid)
            update_user(target_uid, credits=tu["credits"] + credits,
                        total_topup=tu.get("total_topup", 0) + price_amt)
            users = get_users(); k = str(target_uid)
            users[k].setdefault("purchase_history", []).append({
                "amount": price_amt, "credits": credits, "date": str(datetime.now())
            })
            save_users(users)
            await context.bot.send_message(target_uid, f"✅ Payment approved! +{credits:,} credits.")
            await q.edit_message_text("✅ Approved.")
        else:
            users = get_users(); k = str(target_uid)
            users[k]["banned_until"] = (datetime.now() + timedelta(days=9999)).isoformat()
            save_users(users)
            await context.bot.send_message(target_uid, "🚫 Banned: Fake receipt detected.")
            await q.edit_message_text("🚫 Banned (fake receipt).")
        return

async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text.strip()
    if get_active_ban(uid): return

    if context.user_data.get("mode") == "feedback":
        await context.bot.send_message(config.ADMIN_IDS[0],
            f"📝 **FEEDBACK**\n━━━━━━━━━━━━━━━━━━━━\nFrom: {uid}\n{text}",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Reply", url=f"tg://user?id={uid}")]]), parse_mode="Markdown")
        await update.message.reply_text("✅ Feedback sent to owner.")
        context.user_data.pop("mode", None); return

    if context.user_data.get("adm_mode") == "givecredit" and is_admin(uid):
        parts = text.split()
        if len(parts)==2 and parts[0].isdigit() and parts[1].lstrip("-").isdigit():
            t_uid, amt = int(parts[0]), int(parts[1])
            tu = get_user(t_uid)
            update_user(t_uid, credits=max(0, tu["credits"]+amt))
            await update.message.reply_text(f"✅ User {t_uid} updated: {tu['credits']+amt:,} credits")
        context.user_data.pop("adm_mode", None); return

    if context.user_data.get("gen_type"):
        typ = context.user_data["gen_type"]
        try: n = int(text)
        except: await update.message.reply_text("⚠️ Number only."); return
        total = len(read_saved(typ))
        if total == 0:
            await update.message.reply_text(f"⚠️ Out of stock for {typ.upper()}.")
            context.user_data.pop("gen_type", None); return
        if not (1 <= n <= total):
            await update.message.reply_text(f"⚠️ 1 - {total} only."); return
        cost = (n + config.LINES_PER_CREDIT - 1) // config.LINES_PER_CREDIT
        u = get_user(uid)
        if u["credits"] < cost:
            await update.message.reply_text("❌ Not enough credits."); return
        if not is_premium(uid) and u["daily_used"] + n > config.FREE_DAILY_LIMIT:
            await update.message.reply_text(f"Daily limit {config.FREE_DAILY_LIMIT} reached."); return

        picked = consume_from_stock(typ, n)
        if not picked:
            await update.message.reply_text("⚠️ Failed to consume stock."); return

        update_user(uid, credits=u["credits"]-cost, daily_used=u["daily_used"]+n,
                    total_generated=u["total_generated"]+n)
        await send_gen_file(context, uid, uid, typ, picked)
        context.user_data.pop("gen_type", None); return

async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    photo = update.message.photo[-1].file_id

    if context.user_data.get("adm_mode") == "set_qr" and is_admin(uid):
        c = get_cfg(); c["qr_file_id"] = photo; save_cfg(c)
        context.user_data.pop("adm_mode", None)
        await update.message.reply_text("✅ QR saved! Members will see this in Top Up."); return

    c = get_cfg()
    rid = str(uuid.uuid4())[:8]
    c["pending_receipts"][rid] = {"uid": uid, "file_id": photo, "date": str(datetime.now())}
    save_cfg(c)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Approve 20", callback_data=f"appr_{uid}_20"),
         InlineKeyboardButton("❌ Fake/Ban", callback_data=f"rej_{uid}_none")],
        [InlineKeyboardButton("✅ Approve 50", callback_data=f"appr_{uid}_50"),
         InlineKeyboardButton("✅ Approve 100", callback_data=f"appr_{uid}_100")]
    ])
    await context.bot.send_photo(config.ADMIN_IDS[0], photo,
        caption=f"🧾 Receipt from {uid} ({update.effective_user.first_name})",
        reply_markup=kb)
    await update.message.reply_text("✅ Receipt sent to admin for approval.")

async def on_doc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    doc = update.message.document
    if not doc.file_name.lower().endswith(".txt"):
        await update.message.reply_text("⚠️ Only `.txt` files allowed."); return
    if doc.file_size and doc.file_size > config.MAX_TXT_SIZE_MB * 1024 * 1024:
        await update.message.reply_text(f"⚠️ Max {config.MAX_TXT_SIZE_MB}MB."); return

    raw = await (await doc.get_file()).download_as_bytearray()
    text = raw.decode("utf-8", errors="ignore")

    if context.user_data.get("mode") == "clean":
        u = get_user(uid)
        rem = config.CLEANER_MAX_FILES - u.get("clean_session", 0)
        if rem <= 0:
            await update.message.reply_text("Session limit reached."); return
        out, urls, dupes = clean_text(text)
        update_user(uid, clean_session=u.get("clean_session",0)+1)
        path = os.path.join(config.DATA_DIR, f"cleaned_{uuid.uuid4().hex[:6]}.txt")
        with open(path, "w", encoding="utf-8") as f: f.write("\n".join(out)+"\n")
        await update.message.reply_document(
            document=InputFile(path, filename=f"cleaned_{doc.file_name}"),
            caption=f"✅ Cleaned!\nURLs removed: {urls}\nDupes removed: {dupes}\nLines left: {len(out)}\nRemaining files: {rem-1}"
        )
        os.remove(path); return

    if not is_admin(uid):
        await update.message.reply_text("❌ Admin only."); return

    lines = [l for l in text.splitlines() if l.strip()]
    total = len(lines)
    processed = 0
    added_total = {"garena": 0, "gmail": 0, "yahoo": 0, "urls": 0, "dupes": 0, "invalid": 0}
    batch_no = 0

    prog = await update.message.reply_text(
        f"⚙️ PROCESSING FILE\n━━━━━━━━━━━━━━━━━━━━\n"
        f"📄 {doc.file_name} • {doc.file_size/(1024*1024):.2f} MB\n"
        f"📦 Total lines: {total:,}\n⏳ Starting batch 1..."
    )

    for i in range(0, total, config.CHUNK_SIZE):
        batch = lines[i:i + config.CHUNK_SIZE]
        batch_no += 1
        buckets = parse_text("\n".join(batch))
        added = save_stock(buckets)

        added_total["garena"] += added["garena"]
        added_total["gmail"] += added["gmail"]
        added_total["yahoo"] += added["yahoo"]
        added_total["urls"] += buckets["urls"]
        added_total["dupes"] += buckets["dupes"]
        added_total["invalid"] += buckets["invalid"]
        processed += len(batch)

        await prog.edit_text(
            f"⚙️ PROCESSING FILE\n━━━━━━━━━━━━━━━━━━━━\n"
            f"📄 {doc.file_name} • {doc.file_size/(1024*1024):.2f} MB\n"
            f"📦 Batch #{batch_no}: {processed:,}/{total:,}\n"
            f"🎮 Garena: +{added_total['garena']:,}\n"
            f"📧 Gmail: +{added_total['gmail']:,}\n"
            f"🟡 Yahoo: +{added_total['yahoo']:,}\n"
            f"🧹 URLs: {added_total['urls']:,}\n"
            f"♻️ Dupes: {added_total['dupes']:,}\n"
            f"⏳ Please wait..."
        )
        await asyncio.sleep(0.2)

    await prog.edit_text(
        f"✅ DONE\n━━━━━━━━━━━━━━\n"
        f"📄 {doc.file_name} • {doc.file_size/(1024*1024):.2f} MB\n"
        f"━━━━━━━━━━━━━━\n"
        f"🎮 Garena: +{added_total['garena']:,}\n"
        f"📧 Gmail: +{added_total['gmail']:,}\n"
        f"🟡 Yahoo: +{added_total['yahoo']:,}\n"
        f"🧹 URLs: {added_total['urls']:,} skip\n"
        f"━━━━━━━━━━━━━━\n"
        f"♻️ Duplicates: {added_total['dupes']:,} removed\n"
        f"❌ Invalid: {added_total['invalid']:,}"
    )

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    broadcast_text = (
        f"📢 NEW STOCK ADDED!\n━━━━━━━━━━━━━━━━━━━━\n🕒 {now}\n"
        f"📧 Gmail:   +{added_total['gmail']:,}\n🎮 Garena:  +{added_total['garena']:,}\n🟡 Yahoo:   +{added_total['yahoo']:,}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n💰 From 1 credit / {config.LINES_PER_CREDIT} lines\n🛒 /start to generate"
    )
    for u_id in get_users():
        try: await context.bot.send_message(chat_id=int(u_id), text=broadcast_text)
        except: pass

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "❓ **HELP**\n━━━━━━━━━━━━━━━━━━━━\n"
        "Use /start to open the main menu.\n"
        "1 credit = 10 lines.\n"
        "Top up via 💳 Top Up Here.\n"
        "Cleaner: 100 credits / 5 files.\n"
        "Contact admin for issues.",
        parse_mode="Markdown"
    )

# ================= MAIN =================
def main():
    # ✅ STEP 1: Force clear webhook bago pa mag-start
    force_delete_webhook()
    get_webhook_info()

    app = Application.builder().token(config.TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, on_doc))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
   