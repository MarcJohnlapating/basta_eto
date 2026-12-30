import os, time, random, zipfile, tempfile, re
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import ContextTypes
from telegram.constants import ParseMode
from config import *
from checker_handlers import keystore, handle_checker_document

def _kb(rows): return InlineKeyboardMarkup(rows)

def user_keyboard(uid):
    rows = []
    for b in BUCKETS:
        if bucket_stock(b) > 0:
            rows.append([InlineKeyboardButton(f"{BUCKET_ICONS[b]} {b.capitalize()}", callback_data=f"user:{b}")])
    rows.append([InlineKeyboardButton("💳 Top-Up / Prices", callback_data="user:topup")])
    rows.append([InlineKeyboardButton("📊 Available Stock", callback_data="user:stats"), InlineKeyboardButton("🏆 Leaderboard", callback_data="user:leaderboard")])
    rows.append([InlineKeyboardButton("🤝 Refer & Earn", callback_data="user:ref"), InlineKeyboardButton("🎁 Redeem Code", callback_data="user:redeem")])
    rows.append([InlineKeyboardButton("📝 FEEDBACK HERE", callback_data="user:feedback"), InlineKeyboardButton("🎮 Checker Help", callback_data="user:checker_help")])
    rows.append([InlineKeyboardButton("📢 Channel", url=CHANNEL_URL), InlineKeyboardButton("📝 Feedback", url=FEEDBACK_URL), InlineKeyboardButton("🛡️ Legit", url=LEGIT_URL)])
    return _kb(rows)

def admin_keyboard():
    return _kb([
        [InlineKeyboardButton("📊 Stats", callback_data="stats"), InlineKeyboardButton("👥 Users", callback_data="users")],
        [InlineKeyboardButton("🏆 Top List", callback_data="toplist"), InlineKeyboardButton("🧾 Receipts", callback_data="receipts")],
        [InlineKeyboardButton("🚫 Banned", callback_data="banned"), InlineKeyboardButton("🎁 Free Keys", callback_data="genkeys")],
        [InlineKeyboardButton("📢 Broadcast", callback_data="help"), InlineKeyboardButton("❓ Help", callback_data="help")]
    ])

def amount_keyboard(b):
    c = lambda n: (n + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
    return _kb([
        [InlineKeyboardButton(f"1,000 lines ({c(1000)}cr)", callback_data=f"gen|{b}|1000"), InlineKeyboardButton(f"10,000 lines ({c(10000)}cr)", callback_data=f"gen|{b}|10000")],
        [InlineKeyboardButton(f"50,000 lines ({c(50000)}cr)", callback_data=f"gen|{b}|50000"), InlineKeyboardButton("✏️ Custom", callback_data=f"custom|{b}")]
    ])

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id; update_profile(update.effective_user.to_dict())
    if uid == ADMIN_ID:
        send_msg(uid, f"🚀 <b>{BOT_NAME} — ADMIN</b>\n\n/givecredit /users /stats /top /createcode /genmultikeys /genkey", reply_markup=admin_keyboard())
    else:
        send_msg(uid, f"🎮 <b>{BOT_NAME}</b>\n💳 Credits: <code>{get_credit(uid):,}</code>\n📄 Lines: <code>{get_credit(uid)*LINES_PER_CREDIT:,}</code>", reply_markup=user_keyboard(uid))

async def cmd_get(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id; parts = (update.message.text or "").split()
    if len(parts) < 2: send_msg(uid, "Usage: /get garena 50000"); return
    b = parts[1].lower(); lines = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 1000
    p = OUTDIR / f"{b}.txt"
    if not p.exists(): send_msg(uid, "❌ Not found."); return
    cost = (lines + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
    if uid != ADMIN_ID:
        ok, nb = deduct_credit(uid, cost)
        if not ok: send_msg(uid, f"❌ Not enough credits. Need {cost}."); return
        send_msg(uid, f"💳 Deducted {cost} Credits. Balance: {nb:,}")
    raw = [l.rstrip("\n") for l in open(p, errors="replace")]
    taken = raw[:lines]; rem = raw[lines:]
    if rem: p.write_text("\n".join(rem) + "\n")
    else: p.unlink()
    out = PARTS_DIR / f"{b}_{uid}.txt"
    out.write_text("\n".join(taken) + "\n")
    with open(out, "rb") as f:
        await update.message.reply_document(document=InputFile(f, filename=f"{b}.txt"), caption=f"📄 {len(taken)} lines")
    out.unlink(missing_ok=True)

async def cmd_redeem(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not ctx.args: send_msg(uid, "Use: /redeem CODE"); return
    code = ctx.args[0].strip().upper()
    if code.startswith("XCH-"):
        ok, m = keystore.redeem(code, uid); send_msg(uid, m); return
    codes = load_codes()
    if code in codes and not codes[code].get("used"):
        amt = codes[code]["amount"]; codes[code]["used"] = True; save_codes(codes)
        nb = add_credit(uid, amt); send_msg(uid, f"🎉 Redeemed! +{amt:,} Credits. Balance: {nb:,}"); return
    fks = load_free_keys()
    if code in fks and not fks[code].get("used"):
        amt = fks[code]["amount"]; fks[code]["used"] = True; save_free_keys(fks)
        nb = add_credit(uid, amt); send_msg(uid, f"🎁 Free Key Redeemed! +{amt:,} Credits. Balance: {nb:,}"); return
    send_msg(uid, "❌ Invalid or used code.")

async def cmd_admin_cmds(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    txt = (update.message.text or "").strip()
    parts = txt.split()
    cmd = parts[0]
    if cmd == "/givecredit" and len(parts) >= 3:
        uid, amt = int(parts[1]), int(parts[2])
        nb = add_credit(uid, amt); send_msg(uid, f"✅ +{amt:,} Credits. Balance: {nb:,}"); send_msg(ADMIN_ID, "✅ Done.")
    elif cmd == "/createcode" and len(parts) >= 3:
        c = load_codes(); c[parts[1].upper()] = {"amount": int(parts[2]), "used": False}; save_codes(c)
        send_msg(ADMIN_ID, f"✅ Code <tg-spoiler>{parts[1].upper()}</tg-spoiler> created.")
    elif cmd == "/genmultikeys":
        fks = load_free_keys(); out = []
        for a in [500, 1000, 2000, 3000, 5000]:
            k = gen_key(); fks[k] = {"amount": a, "used": False}; out.append(f"🔑 <tg-spoiler>{k}</tg-spoiler> — {a:,}")
        save_free_keys(fks); send_msg(ADMIN_ID, "\n".join(out))
    elif cmd == "/stats":
        send_msg(ADMIN_ID, "\n".join(f"{BUCKET_ICONS[b]} {b}: {bucket_stock(b):,}" for b in BUCKETS))
    elif cmd == "/users":
        c = load_credits(); send_msg(ADMIN_ID, f"👥 Users: {len(c)}\n💳 Total Credits: {sum(c.values()):,}")

async def handle_photo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid == ADMIN_ID:
        download_file(update.message.photo[-1].file_id, QR_FILE); send_msg(uid, "✅ QR saved."); return
    send_msg(uid, "⏳ Sending receipt...")
    tmp = PARTS_DIR / f"rec_{uid}_{int(time.time())}.jpg"
    if download_file(update.message.photo[-1].file_id, tmp):
        prof = get_profile(uid); cap = f"🧾 <b>NEW RECEIPT</b>\n👤 {prof.get('full_name','Unknown')}\n🆔 <code>{uid}</code>\nApprove:"
        kb = _kb([[InlineKeyboardButton("✅ ₱50 (30k)", callback_data=f"rec|ok|{uid}|30000"), InlineKeyboardButton("✅ ₱100 (75k)", callback_data=f"rec|ok|{uid}|75000")],
                  [InlineKeyboardButton("✅ ₱150 (150k)", callback_data=f"rec|ok|{uid}|150000"), InlineKeyboardButton("❌ Reject", callback_data=f"rec|no|{uid}|0")]])
        import requests
        with open(tmp, "rb") as f:
            requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": cap, "parse_mode": "HTML", "reply_markup": kb.to_json()}, files={"photo": f}, timeout=60)
        tmp.unlink(missing_ok=True); send_msg(uid, "✅ Sent to admin.")
    else: send_msg(uid, "❌ Failed.")

async def handle_document(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document; uid = update.effective_user.id
    if uid != ADMIN_ID:
        await handle_checker_document(update, ctx, doc); return
    fname = doc.file_name or "up.txt"
    send_msg(uid, f"⚙️ <b>PROCESSING</b>\n📄 {fname}\n📦 {(doc.file_size or 0)/1048576:.2f} MB\n⏳ Cleaning...")
    tmp = PARTS_DIR / f"up_{int(time.time())}_{fname}"
    if not download_file(doc.file_id, tmp): send_msg(uid, "❌ DL failed."); return
    def _do():
        def _proc(fh):
            for raw in fh:
                cl = clean_userpass(strip_urls(raw))
                if not is_clean_text(cl): continue
                low = cl.lower()
                if "@gmail.com" in low: b = "gmail"
                elif "@yahoo." in low: b = "yahoo"
                else: b = "garena"
                with open(OUTDIR / f"{b}.txt", "a", errors="replace") as bf: bf.write(cl + "\n")
        if zipfile.is_zipfile(tmp):
            with tempfile.TemporaryDirectory() as td:
                with zipfile.ZipFile(tmp) as z: z.extractall(td)
                for r, _, fs in os.walk(td):
                    for fn in fs:
                        try:
                            with open(Path(r)/fn, "r", errors="replace") as f: _proc(f)
                        except Exception: pass
        else:
            with open(tmp, "r", errors="replace") as f: _proc(f)
    import asyncio; asyncio.get_event_loop().run_in_executor(None, _do)
    tmp.unlink(missing_ok=True)
    send_msg(uid, "✅ <b>DONE!</b>\n" + "\n".join(f"{BUCKET_ICONS[b]} {b}: {bucket_stock(b):,}" for b in BUCKETS))

async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer()
    uid = q.from_user.id; data = q.data
    if data.startswith("rec|"):
        _, act, tgt, amt = data.split("|")
        if uid == ADMIN_ID and act == "ok":
            nb = add_credit(int(tgt), int(amt)); send_msg(int(tgt), f"✅ Top-up Approved! +{int(amt):,} Credits.")
            send_msg(ADMIN_ID, f"✅ Approved {amt} for {tgt}.")
        elif uid == ADMIN_ID: send_msg(ADMIN_ID, "❌ Rejected.")
        return
    if data.startswith("user:"):
        b = data.split(":")[1]
        if b == "topup": send_msg(uid, "💳 ₱50=30k | ₱100=75k | ₱150=150k")
        elif b == "stats": send_msg(uid, "\n".join(f"{BUCKET_ICONS[x]} {x}: {bucket_stock(x):,}" for x in BUCKETS))
        elif b in BUCKETS: await q.message.edit_text(f"Select lines for {b}:", reply_markup=amount_keyboard(b))
        elif b == "redeem": send_msg(uid, "Use: /redeem CODE")
    elif data.startswith("gen|"):
        _, b, l = data.split("|")
        await q.message.edit_text(f"Confirm {l} lines from {b}?", reply_markup=_kb([[InlineKeyboardButton("✅ Confirm", callback_data=f"conf|{b}|{l}"), InlineKeyboardButton("❌ Cancel", callback_data="user:stats")]]))
    elif data.startswith("conf|"):
        _, b, l = data.split("|"); uid = q.from_user.id; l = int(l)
        cost = (l + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
        ok, nb = deduct_credit(uid, cost)
        if not ok: send_msg(uid, f"❌ Need {cost} Credits."); return
        p = OUTDIR / f"{b}.txt"; raw = [x.rstrip("\n") for x in open(p, errors="replace")]
        taken = raw[:l]; rem = raw[l:]
        if rem: p.write_text("\n".join(rem) + "\n")
        else: p.unlink()
        out = PARTS_DIR / f"{b}_{uid}.txt"; out.write_text("\n".join(taken) + "\n")
        with open(out, "rb") as f:
            await q.message.reply_document(document=InputFile(f, filename=f"{b}.txt"), caption=f"📄 {len(taken):,} lines (-{cost} Credits)")
        out.unlink(missing_ok=True)