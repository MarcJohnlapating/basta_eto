import os, io, re, csv, time, json, random, zipfile, tempfile, asyncio
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import ContextTypes
from telegram.constants import ParseMode
from config import *
from checker_handlers import keystore, get_checker_state, handle_checker_document

def _kb(rows): return InlineKeyboardMarkup(rows)

def user_keyboard(uid):
    bal = get_credit(uid); rows = []
    for b in BUCKETS:
        if bucket_stock(b) > 0:
            rows.append([InlineKeyboardButton(f"{BUCKET_ICONS[b]} {b.capitalize()}", callback_data=f"user:{b}")])
    rows.append([InlineKeyboardButton("💳 Top-Up / Prices", callback_data="user:topup")])
    rows.append([InlineKeyboardButton("📊 Available Stock", callback_data="user:stats"),
                 InlineKeyboardButton("🛒 URL Remover Shop", callback_data="user:removershop")])
    rows.append([InlineKeyboardButton("🏆 Leaderboard", callback_data="user:leaderboard"),
                 InlineKeyboardButton("🧾 Purchases", callback_data="user:purchases")])
    if load_ref_state().get("on", True):
        rows.append([InlineKeyboardButton("🤝 Refer & Earn", callback_data="user:ref"),
                     InlineKeyboardButton("🎁 Redeem Code", callback_data="user:redeem")])
    else:
        rows.append([InlineKeyboardButton("🎁 Redeem Code", callback_data="user:redeem")])
    if autodl_visible() and not has_autodl(uid):
        rows.append([InlineKeyboardButton(f"📥 Auto-Download ({AUTODL_COST}cr)", callback_data="buyautodl")])
    elif autodl_visible() and has_autodl(uid):
        rows.append([InlineKeyboardButton("📥 Auto-Download: OWNED ✅", callback_data="autodl_owned")])
    rows.append([InlineKeyboardButton("🎮 Account Checker Guide", callback_data="user:checker_help")])
    rows.append([InlineKeyboardButton("📝 FEEDBACK HERE", callback_data="user:feedback")])
    rows.append([InlineKeyboardButton("📩 Contact Owner / Top-Up", url=CONTACT_URL)])
    rows.append([InlineKeyboardButton("🛡️ Legitimacy", url=LEGIT_URL),
                 InlineKeyboardButton("📢 Channel", url=CHANNEL_URL),
                 InlineKeyboardButton("📝 Feedback Channel", url=FEEDBACK_URL)])
    return _kb(rows)

def admin_keyboard():
    ref_on = load_ref_state().get("on", True); adl = autodl_visible()
    return _kb([
        [InlineKeyboardButton("📊 Stats", callback_data="stats"), InlineKeyboardButton("🧹 Clean Stock (URL)", callback_data="cleanstock")],
        [InlineKeyboardButton("⚡ Quick Stats", callback_data="quickstats"), InlineKeyboardButton("🎮 Garena Validator", callback_data="garenavalidator")],
        [InlineKeyboardButton("👥 Users", callback_data="users"), InlineKeyboardButton("💳 Give Credit", callback_data="givecredit")],
        [InlineKeyboardButton("🧾 Receipts", callback_data="receipts"), InlineKeyboardButton("🏆 Top List", callback_data="toplist")],
        [InlineKeyboardButton("🚫 Banned", callback_data="banned"), InlineKeyboardButton("🎁 Create Code", callback_data="createcode")],
        [InlineKeyboardButton("🎟️ Codes List", callback_data="codeslist"), InlineKeyboardButton("🔑 Gen Free Keys", callback_data="genkeys")],
        [InlineKeyboardButton("🎁 Free Keys", callback_data="freekeys"), InlineKeyboardButton("📢 Broadcast", callback_data="broadcast")],
        [InlineKeyboardButton("🛠️ Maintenance", callback_data="maint"), InlineKeyboardButton(f"🤝 Referral: {'ON ✅' if ref_on else 'OFF ❌'}", callback_data="ref_toggle")],
        [InlineKeyboardButton("📝 Feedback Log", callback_data="feedbacklog"), InlineKeyboardButton(f"📥 AutoDL: {'ON ✅' if adl else 'OFF ❌'}", callback_data="autodl_toggle")],
        [InlineKeyboardButton("❓ Help", callback_data="help"), InlineKeyboardButton("🛡️ Legitimacy", url=LEGIT_URL)],
        [InlineKeyboardButton("📢 Channel", url=CHANNEL_URL), InlineKeyboardButton("📝 Feedback", url=FEEDBACK_URL)]
    ])

def amount_keyboard(bucket):
    c = lambda n: (n + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
    return _kb([
        [InlineKeyboardButton(f"1,000 lines ({c(1000):,} Credits)", callback_data=f"gen|{bucket}|1000"),
         InlineKeyboardButton(f"5,000 lines ({c(5000):,} Credits)", callback_data=f"gen|{bucket}|5000")],
        [InlineKeyboardButton(f"10,000 lines ({c(10000):,} Credits)", callback_data=f"gen|{bucket}|10000"),
         InlineKeyboardButton(f"50,000 lines ({c(50000):,} Credits)", callback_data=f"gen|{bucket}|50000")],
        [InlineKeyboardButton(f"100,000 lines ({c(100000):,} Credits)", callback_data=f"gen|{bucket}|100000")],
        [InlineKeyboardButton("✏️ Custom Amount", callback_data=f"custom|{bucket}")],
        [InlineKeyboardButton("⬅️ Back", callback_data="user:stats")]
    ])

def build_stats_text(user_id=None):
    lines = ["📊 <b>AVAILABLE STOCK</b>", "━━━━━━━━━━━━━━━━━━━━"]; total = 0
    for b in BUCKETS:
        c = bucket_stock(b)
        if c > 0: lines.append(f"{BUCKET_ICONS[b]} <code>{b}.txt</code> — <b>{c:,}</b> lines"); total += c
    if total == 0: lines.append("📭 <i>No stock available yet.</i>")
    lines += ["━━━━━━━━━━━━━━━━━━━━", f"🗂 <b>Total Unique:</b> <code>{total:,}</code>"]
    return "\n".join(lines)

def build_users_header():
    c = load_credits()
    return f"👥 <b>USERS &amp; CREDITS</b>\n━━━━━━━━━━━━━━━━━━━━\n📊 <b>Total Users:</b> <code>{len(c):,}</code>\n💳 <b>Total Credits:</b> <code>{sum(c.values()):,}</code>\n━━━━━━━━━━━━━━━━━━━━\nSelect a user:"

def users_keyboard(page=0):
    c = load_credits(); profiles = load_profiles()
    items = sorted(c.items(), key=lambda x: x[1], reverse=True)
    per = 8; start = page * per; rows = []
    for u, bal in items[start:start+per]:
        prof = profiles.get(str(u), {})
        label = f"@{prof.get('username')}" if prof.get("username") else (prof.get("full_name") or f"User {u[-4:]}")
        rows.append([InlineKeyboardButton(f"👤 {label} — {bal:,} Credits", callback_data=f"uinfo|{u}")])
    nav = []
    if page > 0: nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"upage|{page-1}"))
    if start + per < len(items): nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"upage|{page+1}"))
    if nav: rows.append(nav)
    rows.append([InlineKeyboardButton("⬅️ Admin", callback_data="back")])
    return _kb(rows)

def banned_keyboard(page=0):
    b = load_banned(); profiles = load_profiles(); per = 8; start = page * per; rows = []
    for u in b[start:start+per]:
        prof = profiles.get(str(u), {})
        label = f"@{prof.get('username')}" if prof.get("username") else (prof.get("full_name") or f"User {u[-4:]}")
        rows.append([InlineKeyboardButton(f"🚫 {label} ({u})", callback_data=f"binfo|{u}"),
                     InlineKeyboardButton("🔓 Unban", callback_data=f"bunban|{u}")])
    nav = []
    if page > 0: nav.append(InlineKeyboardButton("⬅️ Prev", callback_data=f"bpage|{page-1}"))
    if start + per < len(b): nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"bpage|{page+1}"))
    if nav: rows.append(nav)
    rows.append([InlineKeyboardButton("⬅️ Admin", callback_data="back")])
    return _kb(rows)

def remover_shop_keyboard():
    return _kb([
        [InlineKeyboardButton("50 Credits = 1 Clean File", callback_data="buypack|1")],
        [InlineKeyboardButton("200 Credits = 5 Clean Files", callback_data="buypack|5")],
        [InlineKeyboardButton("500 Credits = 15 Clean Files", callback_data="buypack|15")],
        [InlineKeyboardButton("🧹 Use Clean File", callback_data="user:urlremover")],
        [InlineKeyboardButton("⬅️ Back", callback_data="user:stats")]
    ])

def receipt_keyboard(uid):
    return _kb([
        [InlineKeyboardButton("✅ Approve ₱50 (30k)", callback_data=f"receipt|ok|{uid}|30000"),
         InlineKeyboardButton("✅ Approve ₱100 (75k)", callback_data=f"receipt|ok|{uid}|75000")],
        [InlineKeyboardButton("✅ Approve ₱150 (150k)", callback_data=f"receipt|ok|{uid}|150000"),
         InlineKeyboardButton("✏️ Custom Credit", callback_data=f"receipt|custom|{uid}|0")],
        [InlineKeyboardButton("❌ Reject", callback_data=f"receipt|no|{uid}|0"),
         InlineKeyboardButton("🚫 Fake (Ban)", callback_data=f"receipt|fakeban|{uid}|0")]
    ])

def confirm_ban_kb(uid):
    return _kb([[InlineKeyboardButton("✅ Confirm Ban", callback_data=f"receipt|confirmban|{uid}|0"),
                 InlineKeyboardButton("❌ Cancel", callback_data=f"receipt|no|{uid}|0"]])

def extract_mobile(t):
    m = re.search(r"(?:\+63|0)9\d{9}", t or ""); return m.group(0) if m else "N/A"

def extract_ref(t):
    m = re.search(r"\b\d{4}\s?\d{3}\s?\d{6}\b", t or ""); return m.group(0) if m else "N/A"

def build_leaderboard():
    gc = load_gen_counts(); gc.pop(str(ADMIN_ID), None); profiles = load_profiles()
    lines = ["🏆 <b>LEADERBOARD — TOP GENERATORS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    top = sorted(gc.items(), key=lambda x: x[1], reverse=True)[:10]
    if not top: lines.append("📭 No generators yet.")
    else:
        medals = ["🥇","🥈","🥉"]
        for i, (u, cnt) in enumerate(top, 1):
            prof = profiles.get(str(u), {})
            un = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", f"User {u[-4:]}")
            lines.append(f"{medals[i-1] if i<=3 else '#'+str(i)} {un} — <b>{cnt:,}</b> lines")
    lines += ["━━━━━━━━━━━━━━━━━━━━", f"📊 <b>Total Generated:</b> <code>{sum(gc.values()):,}</code> lines"]
    return "\n".join(lines)

def build_toplist():
    c = load_credits(); profiles = load_profiles(); spent = load_spent(); refs = load_refs()
    uname = lambda u: f"@{profiles.get(str(u),{}).get('username')}" if profiles.get(str(u),{}).get("username") else profiles.get(str(u),{}).get("full_name","Unknown")
    lines = ["🏆 <b>TOP LIST — ADMIN ONLY</b>", "━━━━━━━━━━━━━━━━━━━━", "💎 <b>Top Credit Holders</b>"]
    for i, (u, b) in enumerate(sorted(c.items(), key=lambda x: x[1], reverse=True)[:5], 1): lines.append(f"  {i}. {uname(u)} — <b>{b:,}</b> Credits")
    lines.append("\n💸 <b>Top Spenders</b>")
    for i, (u, a) in enumerate(sorted(spent.items(), key=lambda x: x[1], reverse=True)[:5], 1): lines.append(f"  {i}. {uname(u)} — <b>{a:,}</b> Credits")
    rc = {}
    for _, r in refs.items(): rc[r] = rc.get(r, 0) + 1
    lines.append("\n🤝 <b>Top Referrers</b>")
    for i, (u, cnt) in enumerate(sorted(rc.items(), key=lambda x: x[1], reverse=True)[:5], 1): lines.append(f"  {i}. {uname(u)} — <b>{cnt}</b> refs")
    lines.append("\n📂 <b>Bucket Demand</b>")
    for b in BUCKETS: lines.append(f"  {BUCKET_ICONS[b]} {b}: <b>{bucket_stock(b):,}</b> lines")
    return "\n".join(lines)

def build_quick_stats():
    cr = load_credits(); today = sum(stock_added_today(b) for b in BUCKETS)
    lines = ["⚡ <b>QUICK STATS</b>", "━━━━━━━━━━━━━━━━━━━━",
             f"🗂 <b>Total Stock:</b> <code>{sum(bucket_stock(b) for b in BUCKETS):,}</code> lines",
             f"👥 <b>Total Users:</b> <code>{len(cr):,}</code>",
             f"💳 <b>Total Credits:</b> <code>{sum(cr.values()):,}</code>",
             f"📈 <b>Added Today:</b> <code>+{today:,}</code> lines", "━━━━━━━━━━━━━━━━━━━━"]
    for b in BUCKETS: lines.append(f"{BUCKET_ICONS[b]} {b}: <b>{bucket_stock(b):,}</b> (+{stock_added_today(b):,} today)")
    return "\n".join(lines)

def send_redeem_tutorial(chat_id):
    send_msg(chat_id, "🎁 <b>HOW TO REDEEM A CODE</b>\n━━━━━━━━━━━━━━━━━━━━\n\n1️⃣ Copy your code (tap the spoiler)\n2️⃣ Send:\n     <code>/redeem YOUR-CODE-HERE</code>\n3️⃣ Credits/Key added automatically!\n\n📌 <b>Examples:</b>\n• Checker Key: <code>/redeem XCH-XXXX</code>\n• Credits Code: <code>/redeem AERI-XXXX</code>\n• Free Key: <code>/redeem FREE-XXXX-XXXX</code>\n\n⚠️ <b>One-time / First come, first served</b>\n❌ Sending code without <code>/redeem</code> will NOT work.\n\nType /cancel to cancel.")

def send_tutorial(chat_id, uid=None):
    bal = get_credit(uid) if uid else 0
    send_msg(chat_id, f"📖 <b>HOW TO USE — {BOT_NAME}</b>\n━━━━━━━━━━━━━━━━━━━━\n\n1️⃣ <b>Top-Up Credits</b>\n • ₱50 = 30k Credits\n • ₱100 = 75k Credits\n • ₱150 = 150k Credits\n\n2️⃣ <b>Generate Lines (GEN ONLY)</b>\n • Tap a bucket → choose lines or Custom\n • <b>20 Lines = 1 Credit</b>\n • 📄 Single file only (auto-zip if >19MB)\n • ⏳ Output auto-deletes in <b>10 minutes</b>!\n\n3️⃣ <b>URL & Dup Remover Shop</b>\n • Buy: 50=1, 200=5, 500=15 clean files\n • Up to 200MB .txt/.zip\n\n4️⃣ <b>Redeem Code / Checker Key</b>\n • Use <code>/redeem CODE</code> (required!)\n • XCH-... = Account Checker\n • AERI-... / FREE-... = Credits\n\n5️⃣ <b>Referral Rewards</b>\n • +50 Credits per referral\n • 5 refs = +2,000 | 10 = +5,000 | 50 = +20,000\n\n6️⃣ <b>Account Checker</b>\n • Redeem XCH- key\n • Send .txt/.csv (<code>email:password</code>)\n • Bot sends results + clean file\n\n💳 <b>Your Credits:</b> <code>{bal:,}</code>", reply_markup=user_keyboard(uid) if uid else None)

def send_admin_start(chat_id):
    send_msg(chat_id, f"🚀 <b>{BOT_NAME} — ADMIN</b>\n━━━━━━━━━━━━━━━━━━━━\n\n👋 <b>Welcome, Admin!</b>\n\nCommands:\n/givecredit &lt;uid&gt; &lt;amt&gt;\n/setcredit &lt;uid&gt; &lt;amt&gt;\n/removecredit &lt;uid&gt;\n/ban &lt;uid&gt; | /unban &lt;uid&gt; | /banned\n/users | /stats | /top | /receipts | /feedbacklog\n/createcode &lt;code&gt; &lt;amt&gt; | /codes\n/genmultikeys | /freekeys | /freekeyhistory\n/broadcast &lt;msg&gt; | /maintenance on|off | /referral on|off\n/testget &lt;bucket&gt; &lt;lines&gt; | /reply &lt;uid&gt; &lt;msg&gt;\n/genkey (Checker) | /revoke | /keys\n\n📸 Send photo = set QR\n📄 Send .txt/.zip = add stock (auto-broadcast + URL-clean)\n🎮 Send .csv or /check = Checker", reply_markup=admin_keyboard())

def send_user_start(chat_id, uid):
    bal = get_credit(uid)
    if str(uid) not in load_tutorial_done(): mark_tutorial_done(uid); send_tutorial(chat_id, uid); return
    send_msg(chat_id, f"🎮 <b>{BOT_NAME} — USER</b>\n━━━━━━━━━━━━━━━━━━━━\n\n👋 <b>Welcome!</b>\n\n💳 <b>Credits:</b> <code>{bal:,}</code>\n📄 <b>Lines Available:</b> <code>{bal * LINES_PER_CREDIT:,}</code>\n\n⚠️ <b>GEN ONLY</b> — Select a bucket or use 🛒 URL Remover Shop.", reply_markup=user_keyboard(uid))

def send_help(chat_id, is_admin=False):
    if is_admin:
        send_msg(chat_id, "❓ <b>ADMIN COMMANDS</b>\n/givecredit /setcredit /removecredit /ban /unban /banned /users /stats /top /receipts /feedbacklog /createcode /codes /genmultikeys /freekeys /freekeyhistory /broadcast /maintenance /referral /testget /reply /genkey /revoke /keys", reply_markup=admin_keyboard())
    else:
        send_msg(chat_id, "❓ <b>USER COMMANDS</b>\n/start /help /credits /topup /tutorial /ref /leaderboard /history /purchases /redeem &lt;code&gt; /urlremover /feedback /get &lt;bucket&gt; &lt;lines&gt; [rand] [unique] [filter:word]", reply_markup=user_keyboard(chat_id))

def send_price_list(chat_id):
    send_msg(chat_id, "💰 <b>PRICE LIST — CREDIT TOP-UP</b>\n━━━━━━━━━━━━━━━━━━━━\n\n1️⃣ <b>Top-Up Credits</b>\n • ₱50 = 30,000 Credits\n • ₱100 = 75,000 Credits\n • ₱150 = 150,000 Credits\n\n💎 <b>RATE</b>\n✅ <b>20 Lines = 1 Credit</b>\n🧹 <b>URL & Dup Remover</b>: Shop available\n\n📩 Tap <b>Contact Owner / Top-Up</b>.", reply_markup=user_keyboard(chat_id))

def send_topup(chat_id):
    cap = "💳 <b>TOP-UP PAYMENT</b>\n━━━━━━━━━━━━━━━━━━━━\n\n1️⃣ <b>Top-Up Credits</b>\n • ₱50 = 30,000 Credits\n • ₱100 = 75,000 Credits\n • ₱150 = 150,000 Credits\n\n2️⃣ Scan QR & pay.\n3️⃣ Send receipt photo here.\n4️⃣ Wait for approval.\n\n📩 <b>Direct Contact:</b> Tap below."
    rep = _kb([[InlineKeyboardButton("📩 Message Owner", url=CONTACT_URL)]])
    if QR_FILE.exists():
        try:
            with open(QR_FILE, "rb") as f:
                import requests
                requests.post(f"{API}/sendPhoto", data={"chat_id": chat_id, "caption": cap, "parse_mode": "HTML", "reply_markup": rep.to_json()}, files={"photo": f}, timeout=60)
            return
        except Exception: pass
    send_msg(chat_id, cap, reply_markup=rep)

def notify_admin_redeem(uid, code, amt, is_free=False):
    prof = get_profile(uid); un = f"@{prof.get('username')}" if prof.get("username") else "No username"
    label = "FREE KEY" if is_free else "CODE"
    cap = f"🔔 <b>{label} REDEEMED!</b>\n━━━━━━━━━━━━━━━━━━━━\n👤 <b>Name:</b> {prof.get('full_name','Unknown')}\n🔗 <b>Username:</b> {un}\n🆔 <b>ID:</b> <code>{uid}</code>\n👤 <b>Profile:</b> <a href='tg://user?id={uid}'>Click Here</a>\n🎟️ <b>{label}:</b> <tg-spoiler>{code}</tg-spoiler>\n💳 <b>Amount:</b> <b>+{amt:,} Credits</b>"
    pic = get_user_profile_photo(uid)
    if pic:
        try:
            import requests
            requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": cap, "parse_mode": "HTML"}, files={"photo": pic}, timeout=30); return
        except Exception: pass
    send_msg(ADMIN_ID, cap)

def check_ref_milestone(ref_uid):
    refs = load_refs(); cnt = sum(1 for r in refs.values() if str(r) == str(ref_uid))
    ms = load_ref_milestones(); claimed = ms.get(str(ref_uid), [])
    for th, rw in REF_MILESTONES:
        if cnt >= th and th not in claimed:
            claimed.append(th); ms[str(ref_uid)] = claimed; save_ref_milestones(ms)
            nb = add_credit(ref_uid, rw)
            send_msg(ref_uid, f"🎉 <b>REFERRAL MILESTONE!</b>\n👥 {th} referrals!\n💳 +{rw:,} Credits\n💰 Balance: <code>{nb:,}</code>")

def send_ref_info(uid):
    if not load_ref_state().get("on", True): send_msg(uid, "⚠️ Referral program disabled."); return
    refs = load_refs(); cnt = sum(1 for r in refs.values() if str(r) == str(uid))
    link = f"https://t.me/{BOT_USERNAME}?start=ref{uid}"
    send_msg(uid, f"🤝 <b>REFER &amp; EARN</b>\n━━━━━━━━━━━━━━━━━━━━\n👥 Your Referrals: <b>{cnt}</b>\n🎁 Bonus: <b>+{REF_BONUS} Credits</b> per friend\n\n<b>Milestones:</b>\n• 5 = +2,000 Credits\n• 10 = +5,000 Credits\n• 50 = +20,000 Credits\n\n🔗 <code>{link}</code>")

def fast_clean_lines(lines_iter):
    seen = set(); out = []; dup = 0
    for raw in lines_iter:
        line = raw.rstrip("\r\n") if isinstance(raw,str) else raw.decode("utf-8","replace").rstrip("\r\n")
        if not line.strip(): continue
        cl = clean_userpass(strip_urls(line))
        if not is_clean_text(cl): continue
        if cl in seen: dup += 1; continue
        seen.add(cl); out.append(cl)
    return out, dup

def process_upload_file(path: Path):
    before = {b: bucket_stock(b) for b in BUCKETS}
    def _do_fh(fh):
        seen = set()
        for raw in fh:
            cl = clean_userpass(strip_urls(raw))
            if not is_clean_text(cl): continue
            if cl in seen: continue
            seen.add(cl); low = cl.lower()
            if "@gmail.com" in low: b = "gmail"
            elif "@yahoo." in low: b = "yahoo"
            elif re.match(r"^\+?[0-9]{7,15}:", cl) or "@" not in cl.split(":",1)[0]: b = "garena"
            else: continue
            with open(OUTDIR / f"{b}.txt", "a", errors="replace") as bf: bf.write(cl + "\n")
    if zipfile.is_zipfile(path):
        with tempfile.TemporaryDirectory() as td:
            with zipfile.ZipFile(path) as z: z.extractall(td)
            for root, _, fs in os.walk(td):
                for fn in fs:
                    try:
                        with open(Path(root)/fn, "r", errors="replace") as f: _do_fh(f)
                    except Exception: pass
    else:
        with open(path, "r", errors="replace") as f: _do_fh(f)
    after = {b: bucket_stock(b) for b in BUCKETS}
    return before, after

def chunk_and_send(chat_id, bucket, lines, cost_credits=True, uid=None, rand=False, unique=False, kw=None):
    p = OUTDIR / f"{bucket}.txt"
    if not p.exists(): send_msg(chat_id, f"❌ <code>{bucket}.txt</code> not found."); return
    raw = [l.rstrip("\n") for l in open(p, errors="replace")]
    if kw: raw = [l for l in raw if kw.lower() in l.lower()]
    if unique:
        su, uq = set(), []
        for l in raw:
            u = l.split(":",1)[0].lower()
            if u not in su: su.add(u); uq.append(l)
        raw = uq
    if rand: random.shuffle(raw)
    if not raw: send_msg(chat_id, f"❌ No matching lines in <code>{bucket}.txt</code>."); return
    send_lines = min(lines, len(raw)); taken = raw[:send_lines]; remaining = raw[send_lines:]
    if cost_credits and uid:
        cost = (send_lines + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
        bal = get_credit(uid)
        if bal < cost:
            send_msg(chat_id, f"❌ <b>INSUFFICIENT CREDITS</b>\nRequested: {send_lines:,} lines\nRequired: <b>{cost:,} Credits</b>\nBalance: <code>{bal:,}</code>", reply_markup=_kb([[InlineKeyboardButton("💳 Top-Up Now", callback_data="user:topup")]]))
            return
        ok, nb = deduct_credit(uid, cost)
        if not ok: return
        add_spent(uid, cost); add_gen_count(uid, send_lines); log_history(uid, f"Generated {send_lines:,} lines from {bucket} (-{cost:,} Credits)")
        send_msg(chat_id, f"💳 <b>Deducted:</b> <code>{cost:,}</code> Credits\n💰 <b>Balance:</b> <code>{nb:,}</code> Credits")
    out_file = PARTS_DIR / f"{bucket}_{chat_id}.txt"
    with open(out_file, "w", errors="replace") as pf: pf.write("\n".join(taken) + "\n")
    sz = out_file.stat().st_size
    icon = BUCKET_ICONS.get(bucket, "📄")
    if sz > MAX_DOC_SIZE:
        zp = PARTS_DIR / f"{bucket}_{chat_id}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf: zf.write(out_file, arcname=f"{bucket}.txt")
        send_doc(chat_id, zp, f"🗜️ <b>{bucket}.zip</b>\n📄 {send_lines:,} lines (auto-zipped)\n⏳ Auto-delete in 10 minutes!")
        if autodl_visible() and uid and has_autodl(uid): send_doc(ADMIN_ID, zp, f"📥 <b>AUTO-DOWNLOADED</b>\n👤 <code>{uid}</code>\n🛠️ {bucket}\n📄 {send_lines:,} lines")
        zp.unlink(missing_ok=True)
    else:
        send_doc(chat_id, out_file, f"{icon} <b>{bucket}.txt</b>\n📄 {send_lines:,} lines\n⏳ Auto-delete in 10 minutes!")
        if autodl_visible() and uid and has_autodl(uid): send_doc(ADMIN_ID, out_file, f"📥 <b>AUTO-DOWNLOADED</b>\n👤 <code>{uid}</code>\n🛠️ {bucket}\n📄 {send_lines:,} lines")
    out_file.unlink(missing_ok=True)
    if remaining:
        with open(p, "w", errors="replace") as pf: pf.write("\n".join(remaining) + "\n")
    else:
        p.unlink(); send_msg(ADMIN_ID, f"⚠️ <b>STOCK ALERT:</b> <code>{bucket}.txt</code> is now empty!")
    if remaining and len(remaining) < LOW_STOCK_THRESHOLD:
        send_msg(ADMIN_ID, f"⚠️ <b>LOW STOCK ALERT:</b> <code>{bucket}.txt</code> — <b>{len(remaining):,}</b> lines left!")

# ==================== HANDLERS ====================
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id; update_profile(update.effective_user.to_dict())
    if uid == ADMIN_ID: send_admin_start(uid)
    else: send_user_start(uid, uid)

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    send_help(update.effective_chat.id, update.effective_user.id == ADMIN_ID)

async def cmd_credits(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    send_msg(uid, "👑 Admin — unlimited." if uid == ADMIN_ID else f"💳 Credits: <code>{get_credit(uid):,}</code>\n📄 Lines: <code>{get_credit(uid) * LINES_PER_CREDIT:,}</code>")

async def cmd_topup(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid == ADMIN_ID: send_msg(uid, "👑 Admin needs no top-up."); return
    send_price_list(uid); send_topup(uid)

async def cmd_tutorial(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    send_tutorial(update.effective_chat.id, update.effective_user.id)

async def cmd_leaderboard(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    send_msg(update.effective_chat.id, build_leaderboard())

async def cmd_ref(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    send_ref_info(update.effective_user.id)

async def cmd_history(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    h = load_history().get(str(update.effective_user.id), [])
    if not h: send_msg(update.effective_chat.id, "📜 No history yet."); return
    txt = "📜 <b>YOUR HISTORY</b>\n"
    for it in reversed(h[-10:]):
        txt += f"• <code>{time.strftime('%m/%d %H:%M', time.localtime(it['time']))}</code> — {it['action']}\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_purchases(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = load_purchases().get(str(update.effective_user.id), [])
    if not p: send_msg(update.effective_chat.id, "🧾 No purchases yet."); return
    txt = "🧾 <b>YOUR PURCHASES</b>\n"
    for it in reversed(p[-10:]):
        txt += f"• <code>{time.strftime('%m/%d %H:%M', time.localtime(it['time']))}</code> — {it['item']} (-{it['credits']} Credits)\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_feedback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid == ADMIN_ID: send_msg(uid, "You are admin."); return
    set_state(uid, {"mode": "feedback"})
    kb = _kb([[InlineKeyboardButton("❌ Cancel Feedback", callback_data="user:cancelfeedback")]])
    send_msg(uid, "📝 <b>SEND FEEDBACK</b>\n━━━━━━━━━━━━━━━━━━━━\n\nSend text or screenshot (e.g. account/loot issue).\n⚠️ <b>Do not send top-up receipts here.</b>", reply_markup=kb)

async def cmd_urlremover(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid == ADMIN_ID: send_msg(uid, "Use /stats or send .txt as admin."); return
    set_state(uid, {"mode": "urlremover"})
    send_msg(uid, f"🧹 <b>URL & DUP REMOVER</b>\n📦 Clean files left: <b>{get_remover_files(uid)}</b>\nSend your <code>.txt</code>/<code>.zip</code> (up to 200MB).\nType /cancel to cancel.")

async def cmd_redeem(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not ctx.args: send_redeem_tutorial(uid); return
    code = ctx.args[0].strip().upper()
    # 1) Checker XCH key
    if code.startswith("XCH-"):
        ok, msg = keystore.redeem(code, uid); send_msg(uid, msg); return
    # 2) Redeem code
    if code in load_codes():
        codes = load_codes()
        if codes[code].get("used"): send_msg(uid, "⚠️ Code already redeemed."); return
        amt = codes[code]["amount"]; codes[code]["used"] = True; codes[code]["used_by"] = str(uid); save_codes(codes)
        nb = add_credit(uid, amt); log_history(uid, f"Redeemed code {code} (+{amt})")
        send_msg(uid, f"🎉 <b>CODE REDEEMED!</b>\n🎟️ <tg-spoiler>{code}</tg-spoiler>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
        notify_admin_redeem(uid, code, amt, False); return
    # 3) Free key
    if code in load_free_keys():
        fks = load_free_keys()
        if fks[code].get("used"): send_msg(uid, "⚠️ Free key already redeemed."); return
        amt = fks[code]["amount"]; fks[code]["used"] = True; fks[code]["used_by"] = str(uid); save_free_keys(fks)
        nb = add_credit(uid, amt); log_history(uid, f"Redeemed free key {code} (+{amt})")
        send_msg(uid, f"🎁 <b>FREE KEY REDEEMED!</b>\n🔑 <tg-spoiler>{code}</tg-spoiler>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
        notify_admin_redeem(uid, code, amt, True); return
    send_msg(uid, "❌ Invalid code or key.\nUse <code>/redeem CODE</code>.")

async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id; clear_state(uid); set_lock(uid, False)
    send_msg(uid, "❌ Cancelled.", reply_markup=main_keyboard_for(uid))

def main_keyboard_for(uid): return admin_keyboard() if uid == ADMIN_ID else user_keyboard(uid)

async def cmd_get(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id; is_admin = (uid == ADMIN_ID)
    if not is_admin and load_maint().get("on"): send_msg(uid, "🛠️ Under maintenance."); return
    parts = (update.message.text or "").split()
    if len(parts) < 2: send_msg(uid, "📌 Usage: <code>/get gmail 50000 [rand] [unique] [filter:word]</code>"); return
    bucket = parts[1].lower(); lines = 50000; rand = unique = False; kw = None
    for p in parts[2:]:
        if p.isdigit(): lines = max(1, int(p))
        elif p.lower() == "rand": rand = True
        elif p.lower() == "unique": unique = True
        elif p.lower().startswith("filter:"): kw = p.split(":",1)[1]
    chunk_and_send(uid, bucket, lines, cost_credits=not is_admin, uid=None if is_admin else uid, rand=rand, unique=unique, kw=kw)

async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    send_msg(uid, build_stats_text(None if uid == ADMIN_ID else uid), reply_markup=main_keyboard_for(uid))

# --- Admin commands ---
async def cmd_givecredit(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 3:
        try:
            uid, amt = int(parts[1]), int(parts[2].replace(",",""))
            nb = add_credit(uid, amt)
            send_msg(update.effective_chat.id, f"✅ Added <b>{amt:,}</b> Credits to <code>{uid}</code>.")
            send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
        except Exception: send_msg(update.effective_chat.id, "❌ Invalid.")

async def cmd_setcredit(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 3:
        try:
            uid, amt = int(parts[1]), int(parts[2].replace(",",""))
            c = load_credits(); c[str(uid)] = amt; save_credits(c)
            send_msg(update.effective_chat.id, f"✅ Set credits of <code>{uid}</code> to <b>{amt:,}</b>.")
        except Exception: pass

async def cmd_removecredit(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 2:
        try:
            uid = int(parts[1]); remove_credit(uid)
            send_msg(update.effective_chat.id, f"➖ Removed credits from <code>{uid}</code>.")
            send_msg(uid, "⚠️ <b>Your credits were removed by Admin.</b>")
        except Exception: pass

async def cmd_ban(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 2:
        try: uid = int(parts[1]); ban_user(uid); send_msg(update.effective_chat.id, f"🚫 Banned <code>{uid}</code>.")
        except Exception: pass

async def cmd_unban(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 2:
        try: uid = int(parts[1]); send_msg(update.effective_chat.id, f"✅ Unbanned <code>{uid}</code>." if unban_user(uid) else "Not banned.")
        except Exception: pass

async def cmd_banned(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    b = load_banned()
    if not b: send_msg(update.effective_chat.id, "🚫 <b>BANNED USERS</b>\n\nNo banned users.")
    else: send_msg(update.effective_chat.id, "🚫 <b>BANNED USERS</b>\nSelect to unban:", reply_markup=banned_keyboard(0))

async def cmd_users(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    send_msg(update.effective_chat.id, build_users_header(), reply_markup=users_keyboard(0))

async def cmd_top(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    send_msg(update.effective_chat.id, build_toplist(), reply_markup=admin_keyboard())

async def cmd_broadcast(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    txt = (update.message.text or "").split(" ",1)
    if len(txt) < 2: return
    c = load_credits(); sent = 0
    for u in c.keys(): send_msg(u, f"📢 <b>ANNOUNCEMENT</b>\n\n{txt[1]}"); sent += 1
    send_msg(update.effective_chat.id, f"✅ Broadcast sent to <b>{sent}</b> users.")

async def cmd_maintenance(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 2:
        m = load_maint(); m["on"] = (parts[1].lower() == "on"); save_maint(m)
        send_msg(update.effective_chat.id, f"🛠️ Maintenance: <b>{'ON' if m['on'] else 'OFF'}</b>")

async def cmd_referral(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 2:
        rs = load_ref_state(); rs["on"] = (parts[1].lower() == "on"); save_ref_state(rs)
        send_msg(update.effective_chat.id, f"🤝 Referral: <b>{'ON ✅' if rs['on'] else 'OFF ❌'}</b>", reply_markup=admin_keyboard())

async def cmd_createcode(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 3:
        code = parts[1].upper(); amt = int(parts[2].replace(",",""))
        codes = load_codes(); codes[code] = {"amount": amt, "used": False}; save_codes(codes)
        send_msg(update.effective_chat.id, f"✅ <b>CODE CREATED!</b>\n🎟️ Code: <tg-spoiler>{code}</tg-spoiler>\n💳 Credits: <b>{amt:,}</b>\n🔒 One-time / Race Redeem\n⚠️ Use <code>/redeem CODE</code>")

async def cmd_codes(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    active = {k:v for k,v in load_codes().items() if not v.get("used")}
    if not active: send_msg(update.effective_chat.id, "🎟️ No active codes."); return
    txt = "🎟️ <b>ACTIVE REDEEM CODES</b>\n"
    for c, i in active.items(): txt += f"• <tg-spoiler>{c}</tg-spoiler> — <b>{i['amount']:,}</b> Credits\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_genmultikeys(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    keys = load_free_keys(); new = []
    for amt in [500, 1000, 2000, 3000, 5000]:
        k = gen_key(); keys[k] = {"amount": amt, "used": False}; new.append((k, amt))
    save_free_keys(keys)
    txt = "🎁 <b>5 FREE KEYS GENERATED (MIXED)</b>\n"
    for k, a in new: txt += f"🔑 <tg-spoiler>{k}</tg-spoiler> — <b>{a:,}</b> Credits\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_freekeys(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    fks = load_free_keys(); act = [k for k,v in fks.items() if not v.get("used")]
    if not act: send_msg(update.effective_chat.id, "🎁 No active free keys."); return
    txt = "🎁 <b>ACTIVE FREE KEYS</b>\n"
    for k in act[:20]: txt += f"• <tg-spoiler>{k}</tg-spoiler> — {fks[k]['amount']:,} Credits\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_freekeyhistory(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    fks = load_free_keys(); prof = load_profiles()
    used = [(k,v) for k,v in fks.items() if v.get("used")]
    if not used: send_msg(update.effective_chat.id, "🎁 No free keys redeemed yet."); return
    txt = "🎁 <b>FREE KEY HISTORY</b>\n"
    for k,v in used[-20:]:
        u = v.get("used_by","?"); p = prof.get(str(u),{})
        un = f"@{p.get('username')}" if p.get("username") else p.get("full_name","Unknown")
        txt += f"• <tg-spoiler>{k}</tg-spoiler> — {un} (<code>{u}</code>) — {v['amount']:,} Credits\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_feedbacklog(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    fl = load_feedback_log(); prof = load_profiles()
    if not fl: send_msg(update.effective_chat.id, "📝 No feedback yet."); return
    txt = "📝 <b>FEEDBACK LOG</b>\n"
    for it in reversed(fl[-15:]):
        p = prof.get(str(it["uid"]), {}); un = f"@{p.get('username')}" if p.get("username") else p.get("full_name","Unknown")
        txt += f"• <code>{time.strftime('%m/%d %H:%M', time.localtime(it['time']))}</code> — {un} — {'🖼️' if it.get('photo') else '💬'} {it.get('text','')[:60]}\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_receipts(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    rl = load_receipt_log()
    if not rl: send_msg(update.effective_chat.id, "🧾 No receipts yet."); return
    txt = "🧾 <b>RECEIPT LOG</b>\n"
    for it in reversed(rl[-15:]):
        txt += f"• <code>{time.strftime('%m/%d %H:%M', time.localtime(it['time']))}</code> — <code>{it['uid']}</code> — <b>{it['action']}</b> {it.get('meta','')}\n"
    send_msg(update.effective_chat.id, txt)

async def cmd_testget(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split()
    if len(parts) >= 3:
        chunk_and_send(update.effective_chat.id, parts[1].lower(), int(parts[2]), cost_credits=False)

async def cmd_reply(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    parts = (update.message.text or "").split(" ", 2)
    if len(parts) >= 3:
        try:
            uid = int(parts[1]); send_msg(uid, f"📩 <b>ADMIN REPLY</b>\n\n{parts[2]}")
            send_msg(update.effective_chat.id, f"✅ Reply sent to <code>{uid}</code>.")
        except Exception: pass

async def cmd_quickstats(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    send_msg(update.effective_chat.id, build_quick_stats(), reply_markup=admin_keyboard())

async def cmd_cleanstock(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    total = 0; summary = []
    for b in BUCKETS:
        p = OUTDIR / f"{b}.txt"
        if not p.exists(): continue
        before = [clean_userpass(strip_urls(l)) for l in open(p, errors="replace") if l.strip()]
        before = [c for c in before if is_clean_text(c)]
        after = list(dict.fromkeys(before)); removed = len(before) - len(after); total += removed
        p.write_text("\n".join(after) + ("\n" if after else ""))
        summary.append(f"{BUCKET_ICONS[b]} <code>{b}.txt</code>: <b>{len(after):,}</b> clean ({removed} dups)")
    send_msg(update.effective_chat.id, "✅ <b>STOCK CLEAN COMPLETE</b>\n" + "\n".join(summary) + f"\n♻️ Removed: {total:,}")

async def cmd_garenavalidator(update, ctx):
    if update.effective_user.id != ADMIN_ID: return
    p = OUTDIR / "garena.txt"
    if not p.exists(): send_msg(update.effective_chat.id, "❌ No garena.txt"); return
    lines = [l.strip() for l in open(p, errors="replace") if l.strip()]
    valid, inv = [], 0
    for l in lines:
        c = clean_userpass(strip_urls(l))
        if is_clean_text(c) and (re.match(r"^\+?[0-9]{7,15}:", c) or "@" not in c.split(":",1)[0].lower()): valid.append(c)
        else: inv += 1
    valid = list(dict.fromkeys(valid))
    p.write_text("\n".join(valid) + ("\n" if valid else ""))
    send_msg(update.effective_chat.id, f"🎮 <b>GARENA VALIDATOR</b>\n✅ Valid: <b>{len(valid):,}</b>\n❌ Removed: <b>{inv:,}</b>")

async def cmd_done(update, ctx):
    uid = update.effective_user.id; st = get_checker_state(uid)
    if not st.accounts: send_msg(uid, "⚠️ No accounts queued."); return
    if st.running: send_msg(uid, "⚠️ Already running."); return
    from checker_handlers import _start_batch
    await _start_batch(update, ctx, st, len(st.accounts))

# ==================== CALLBACKS ====================
async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; data = q.data; chat_id = q.message.chat.id; uid = q.from_user.id
    is_admin = (uid == ADMIN_ID)

    if data.startswith("receipt|") and is_admin:
        parts = data.split("|"); act, target, credits = parts[1], int(parts[2]), int(parts[3])
        await q.answer()
        if act == "ok":
            nb = add_credit(target, credits); log_receipt(target, "approved", f"+{credits}")
            send_msg(chat_id, f"✅ Approved <b>{credits:,}</b> Credits for <code>{target}</code>.")
            send_msg(target, f"✅ <b>TOP-UP APPROVED!</b>\n💳 +{credits:,} Credits\n💰 Balance: <code>{nb:,}</code>")
            prof = get_profile(target); un = f"@{prof.get('username')}" if prof.get("username") else "No username"
            send_msg(LEGIT_CHANNEL_ID, f"✅ <b>VERIFIED TOP-UP — LEGIT</b>\n━━━━━━━━━━━━━━━━━━━━\n👤 User: {prof.get('full_name','Unknown')} ({un})\n💳 Amount: <b>+{credits:,} Credits</b>\n🕒 {time.strftime('%b %d, %Y %I:%M %p')}\n━━━━━━━━━━━━━━━━━━━━")
        elif act == "custom":
            set_state(chat_id, {"await_custom_uid": target})
            send_msg(chat_id, f"✏️ Send the credit amount for <code>{target}</code>.")
        elif act == "fakeban":
            send_msg(chat_id, f"⚠️ Confirm permanent ban for <code>{target}</code>?", reply_markup=confirm_ban_kb(target))
        elif act == "confirmban":
            ban_user(target); log_receipt(target, "banned", "fake receipt")
            send_msg(chat_id, f"🚫 <b>User <code>{target}</code> permanently banned.</b>")
            send_msg(target, "🚫 <b>ACCOUNT BANNED</b>\nPermanently banned for fake receipt.")
        else:
            log_receipt(target, "rejected", "")
            send_msg(chat_id, f"❌ Rejected receipt of <code>{target}</code>.")
            send_msg(target, "❌ <b>Top-Up Rejected.</b>")
        return

    await q.answer()
    if is_admin:
        if data == "stats": await q.edit_message_text(build_stats_text(), parse_mode=ParseMode.HTML, reply_markup=admin_keyboard())
        elif data == "quickstats": send_msg(chat_id, build_quick_stats(), reply_markup=admin_keyboard())
        elif data == "cleanstock": await cmd_cleanstock(update, ctx)
        elif data == "garenavalidator": await cmd_garenavalidator(update, ctx)
        elif data == "toplist": send_msg(chat_id, build_toplist(), reply_markup=admin_keyboard())
        elif data == "codeslist": await cmd_codes(update, ctx)
        elif data == "freekeys": await cmd_freekeys(update, ctx)
        elif data == "genkeys": await cmd_genmultikeys(update, ctx)
        elif data == "receipts": await cmd_receipts(update, ctx)
        elif data == "feedbacklog": await cmd_feedbacklog(update, ctx)
        elif data == "banned": await cmd_banned(update, ctx)
        elif data == "users": await q.edit_message_text(build_users_header(), parse_mode=ParseMode.HTML, reply_markup=users_keyboard(0))
        elif data == "ref_toggle":
            rs = load_ref_state(); rs["on"] = not rs.get("on", True); save_ref_state(rs)
            await q.edit_message_text(f"🤝 Referral: <b>{'ON ✅' if rs['on'] else 'OFF ❌'}</b>", parse_mode=ParseMode.HTML, reply_markup=admin_keyboard())
        elif data == "autodl_toggle":
            st = load_autodl_state(); st["on"] = not st.get("on", True); save_autodl_state(st)
            await q.edit_message_text(f"📥 AutoDL: <b>{'ON ✅' if st['on'] else 'OFF ❌'}</b>", parse_mode=ParseMode.HTML, reply_markup=admin_keyboard())
        elif data == "maint":
            m = load_maint(); m["on"] = not m.get("on", False); save_maint(m)
            send_msg(chat_id, f"🛠️ Maintenance: <b>{'ON 🔧' if m['on'] else 'OFF ✅'}</b>")
        elif data == "givecredit": send_msg(chat_id, "💳 Use: <code>/givecredit &lt;uid&gt; &lt;amt&gt;</code>")
        elif data == "createcode": send_msg(chat_id, "🎁 Use: <code>/createcode CODE AMOUNT</code>")
        elif data == "broadcast": send_msg(chat_id, "📢 Use: <code>/broadcast message</code>")
        elif data == "help": send_help(chat_id, True)
        elif data.startswith("bpage|"):
            pg = int(data.split("|")[1]); await q.edit_message_text("🚫 <b>BANNED USERS</b>", parse_mode=ParseMode.HTML, reply_markup=banned_keyboard(pg))
        elif data.startswith("bunban|"):
            u = data.split("|")[1]; unban_user(u); await q.edit_message_text("🚫 <b>BANNED USERS</b>", parse_mode=ParseMode.HTML, reply_markup=banned_keyboard(0))
        elif data.startswith("upage|"):
            pg = int(data.split("|")[1]); await q.edit_message_text(build_users_header(), parse_mode=ParseMode.HTML, reply_markup=users_keyboard(pg))
        elif data.startswith("uinfo|"):
            u = data.split("|")[1]; prof = get_profile(u); bal = get_credit(u)
            un = f"@{prof.get('username')}" if prof.get("username") else "No username"
            txt = f"👤 <b>USER INFO</b>\n🆔 <b>ID:</b> <code>{u}</code>\n🔗 <b>Username:</b> {un}\n📛 <b>Name:</b> {prof.get('full_name','Unknown')}\n💳 <b>Credits:</b> <code>{bal:,}</code>\n📄 <b>Lines:</b> <code>{bal*LINES_PER_CREDIT:,}</code>\n💸 <b>Total Spent:</b> <code>{get_spent(u):,}</code> Credits\n📝 <b>Generated:</b> <code>{get_gen_count(u):,}</code> lines\n🕒 <b>Last Active:</b> {fmt_ago(prof.get('last_active',0))}\n👤 <a href='tg://user?id={u}'>Open Profile</a>"
            kb = _kb([[InlineKeyboardButton("➖ Remove Credits", callback_data=f"uremove|{u}"), InlineKeyboardButton("⬅️ Back", callback_data="users")]])
            send_msg(chat_id, txt, reply_markup=kb)
        elif data.startswith("uremove|"):
            u = data.split("|")[1]; remove_credit(u)
            send_msg(chat_id, f"➖ Removed credits from <code>{u}</code>.")
            await q.edit_message_text(build_users_header(), parse_mode=ParseMode.HTML, reply_markup=users_keyboard(0))
        elif data == "back":
            await q.edit_message_text(build_stats_text(), parse_mode=ParseMode.HTML, reply_markup=admin_keyboard())
        return

    # === MEMBER CALLBACKS ===
    if is_banned(uid): send_msg(uid, "🚫 You are permanently banned."); return
    if data.startswith("user:"):
        sub = data.split(":",1)[1]
        if sub == "stats": await q.edit_message_text(build_stats_text(uid), parse_mode=ParseMode.HTML, reply_markup=user_keyboard(uid))
        elif sub == "topup": send_price_list(uid); send_topup(uid)
        elif sub == "leaderboard": send_msg(uid, build_leaderboard(), reply_markup=user_keyboard(uid))
        elif sub == "removershop": send_msg(uid, f"🛒 <b>URL REMOVER SHOP</b>\n📦 Your clean files: <b>{get_remover_files(uid)}</b>", reply_markup=remover_shop_keyboard())
        elif sub == "urlremover":
            set_state(uid, {"mode": "urlremover"})
            send_msg(uid, f"🧹 <b>URL & DUP REMOVER</b>\nSend .txt/.zip (up to 200MB).\nClean files: <b>{get_remover_files(uid)}</b>")
        elif sub == "purchases": await cmd_purchases(update, ctx)
        elif sub == "history": await cmd_history(update, ctx)
        elif sub == "ref": send_ref_info(uid)
        elif sub == "redeem": send_redeem_tutorial(uid)
        elif sub == "feedback": await cmd_feedback(update, ctx)
        elif sub == "checker_help": send_msg(uid, "🎮 <b>ACCOUNT CHECKER</b>\n1️⃣ <code>/redeem XCH-KEY</code>\n2️⃣ Send <code>.txt/.csv</code> (<code>email:password</code>)\n3️⃣ Wait for results + clean file.\n\nCommands: /mykey /checker_stats /cancel_checker")
        elif sub == "cancelfeedback": clear_state(uid); await q.edit_message_text("❌ Feedback cancelled.", reply_markup=user_keyboard(uid))
        elif sub in BUCKETS:
            if bucket_stock(sub) == 0: send_msg(uid, f"📭 {sub}.txt out of stock."); return
            await q.edit_message_text(f"📦 <b>GENERATE {BUCKET_ICONS[sub]} {sub.upper()}</b>\n💎 Rate: <b>{LINES_PER_CREDIT} Lines = 1 Credit</b>", parse_mode=ParseMode.HTML, reply_markup=amount_keyboard(sub))
    elif data.startswith("gen|"):
        _, b, l = data.split("|"); l = int(l); cost = (l + LINES_PER_CREDIT - 1)//LINES_PER_CREDIT; bal = get_credit(uid)
        kb = _kb([[InlineKeyboardButton(f"✅ Confirm ({cost:,} Credits)", callback_data=f"confirm|{b}|{l}"), InlineKeyboardButton("❌ Cancel", callback_data="user:stats")]])
        await q.edit_message_text(f"📦 <b>CONFIRM GENERATE</b>\n📂 {b}.txt\n📄 Lines: {l:,}\n💳 Cost: {cost:,}\n💰 Balance: {bal:,}", parse_mode=ParseMode.HTML, reply_markup=kb)
    elif data.startswith("confirm|"):
        _, b, l = data.split("|"); l = int(l)
        ok_cd, wait = check_cooldown(uid)
        if not ok_cd: send_msg(uid, f"⏳ Cooldown! Wait <b>{wait}s</b>."); return
        chunk_and_send(uid, b, l, cost_credits=True, uid=uid)
    elif data.startswith("buypack|"):
        pk = data.split("|")[1]; inf = REMOVER_PACKS.get(pk)
        ok, nb = deduct_credit(uid, inf["credits"])
        if not ok: send_msg(uid, f"❌ Not enough credits. Need {inf['credits']}."); return
        add_remover_files(uid, inf["files"]); log_purchase(uid, f"{inf['files']} Clean Files", inf["credits"])
        send_msg(uid, f"✅ <b>PURCHASED!</b>\n📦 +{inf['files']} Clean Files\n💰 Balance: <code>{nb:,}</code>")
    elif data == "buyautodl":
        if not autodl_visible(): return
        if has_autodl(uid): send_msg(uid, "✅ Already owned."); return
        ok, nb = deduct_credit(uid, AUTODL_COST)
        if not ok: send_msg(uid, f"❌ Not enough credits. Need {AUTODL_COST}."); return
        grant_autodl(uid); send_msg(uid, f"✅ <b>AUTO-DOWNLOAD OWNED!</b>\n💰 Balance: <code>{nb:,}</code>")
    elif data == "cancel_proc":
        set_lock(uid, False); send_msg(uid, "🛑 Processing cancelled.")

# ==================== MESSAGE / PHOTO / DOCUMENT ====================
async def handle_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id; chat_id = update.effective_chat.id
    update_profile(update.effective_user.to_dict())
    txt = (update.message.text or "").strip()
    if not txt: return

    # Admin pending states
    if uid == ADMIN_ID:
        st = get_state(uid)
        if st.get("await_custom_uid"):
            try:
                amt = int(txt.replace(",","")); target = st.pop("await_custom_uid"); clear_state(uid)
                nb = add_credit(target, amt)
                send_msg(chat_id, f"✅ Added custom <b>{amt:,}</b> Credits to <code>{target}</code>.")
                send_msg(target, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
                return
            except Exception: pass

    # User modes
    st = get_state(uid)
    if st.get("mode") == "feedback":
        clear_state(uid)
        prof = get_profile(uid); un = f"@{prof.get('username')}" if prof.get("username") else "No username"
        log_feedback(uid, txt, False)
        send_msg(uid, "✅ Feedback sent to admin. Thank you!")
        send_msg(ADMIN_ID, f"📝 <b>NEW FEEDBACK</b>\n━━━━━━━━━━━━━━━━━━━━\n👤 <b>Name:</b> {prof.get('full_name','Unknown')}\n🔗 <b>Username:</b> {un}\n🆔 <b>ID:</b> <code>{uid}</code>\n👤 <b>Profile:</b> <a href='tg://user?id={uid}'>Click Here</a>\n━━━━━━━━━━━━━━━━━━━━\n💬 {txt}")
        if FEEDBACK_CHANNEL_ID: forward_msg(FEEDBACK_CHANNEL_ID, chat_id, update.message.message_id)
        return

    # Block sending raw code without /redeem
    up = txt.upper()
    if not uid == ADMIN_ID and (up in load_codes() or up in load_free_keys() or up.startswith("XCH-")):
        send_msg(uid, "❌ <b>Invalid command.</b>\nUse <code>/redeem CODE</code> to claim.\nExample: <code>/redeem AERI-7F3K9P2X</code>")
        return

    # Checker manual paste
    ok, info, msg = keystore.validate(uid)
    if ok and ":" in txt and not txt.startswith("/"):
        cst = get_checker_state(uid); added = 0
        for line in txt.splitlines():
            acc, pwd = clean_account_line(line)
            if acc and pwd: cst.accounts.append((acc, pwd)); added += 1
        if added:
            send_msg(uid, f"📥 Added <b>{added}</b> accounts (total: <b>{len(cst.accounts)}</b>). Send /done to start.")
            return

    send_msg(uid, "❓ Unknown command. Try /start or /help.")

async def handle_photo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id; chat_id = update.effective_chat.id
    update_profile(update.effective_user.to_dict())
    photo = update.message.photo[-1]; fid = photo.file_id
    cap_text = update.message.caption or ""
    st = get_state(uid)

    # 1) Admin QR
    if uid == ADMIN_ID:
        if download_file(fid, QR_FILE): send_msg(chat_id, "✅ <b>QR uploaded!</b>")
        else: send_msg(chat_id, "❌ Failed to save QR.")
        return

    # 2) User in Feedback mode (Photo + Caption allowed)
    if st.get("mode") == "feedback":
        clear_state(uid)
        prof = get_profile(uid); un = f"@{prof.get('username')}" if prof.get("username") else "No username"
        log_feedback(uid, cap_text or "[Photo]", True)
        send_msg(uid, "✅ Feedback sent to admin. Thank you!")
        send_msg(ADMIN_ID, f"📝 <b>NEW FEEDBACK (PHOTO)</b>\n━━━━━━━━━━━━━━━━━━━━\n👤 <b>Name:</b> {prof.get('full_name','Unknown')}\n🔗 <b>Username:</b> {un}\n🆔 <b>ID:</b> <code>{uid}</code>\n👤 <b>Profile:</b> <a href='tg://user?id={uid}'>Click Here</a>\n━━━━━━━━━━━━━━━━━━━━\n💬 {cap_text or '[No caption]'}")
        if FEEDBACK_CHANNEL_ID: forward_msg(FEEDBACK_CHANNEL_ID, chat_id, update.message.message_id)
        return

    # 3) Top-Up Receipt
    send_msg(uid, "⏳ <b>Sending receipt to admin...</b>")
    tmp = PARTS_DIR / f"receipt_{uid}_{int(time.time())}.jpg"
    if not download_file(fid, tmp): send_msg(uid, "❌ Failed to process receipt."); return
    prof = get_profile(uid); un = f"@{prof.get('username')}" if prof.get("username") else "No username"
    mob = extract_mobile(cap_text); ref = extract_ref(cap_text)
    cap = (f"🧾 <b>NEW TOP-UP RECEIPT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
           f"👤 <b>Name:</b> {prof.get('full_name','Unknown')}\n🔗 <b>Username:</b> {un}\n"
           f"🆔 <b>ID:</b> <code>{uid}</code>\n👤 <b>Profile:</b> <a href='tg://user?id={uid}'>Click Here</a>\n"
           f"📱 <b>Mobile:</b> <code>{mob}</code>\n🧾 <b>Ref No.:</b> <code>{ref}</code>\n"
           "━━━━━━━━━━━━━━━━━━━━\nApprove or reject:")
    try:
        import requests
        with open(tmp,"rb") as f:
            requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": cap, "parse_mode": "HTML", "reply_markup": receipt_keyboard(uid).to_json()}, files={"photo": f}, timeout=60)
    except Exception: pass
    tmp.unlink(missing_ok=True)
    send_msg(uid, "✅ Receipt sent to admin. Wait for approval.")

async def handle_document(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    doc = update.message.document
    if not doc: return
    uid = update.effective_user.id; chat_id = update.effective_chat.id
    update_profile(update.effective_user.to_dict())
    fid = doc.file_id; fname = doc.file_name or "upload.txt"; fsize = doc.file_size or 0
    st = get_state(uid)

    # 1) URL & Dup Remover (Member or Admin)
    if st.get("mode") == "urlremover":
        if fsize > MAX_REMOVER_SIZE: send_msg(uid, "❌ Max 200MB."); return
        if uid != ADMIN_ID:
            if not use_remover_file(uid):
                bal = get_credit(uid)
                if bal < URL_REMOVER_COST:
                    send_msg(uid, f"❌ No clean files left & not enough credits (50 Credits).", reply_markup=_kb([[InlineKeyboardButton("🛒 Open Shop", callback_data="user:removershop")]]))
                    return
                ok, nb = deduct_credit(uid, URL_REMOVER_COST)
                if not ok: return
                send_msg(uid, f"💳 Deducted <b>{URL_REMOVER_COST}</b> Credits. Balance: <code>{nb:,}</code>")
            else:
                send_msg(uid, f"🧹 Clean File Used. Remaining: <b>{get_remover_files(uid)}</b>")
        clear_state(uid)
        send_msg(uid, f"⏳ Downloading <code>{fname}</code> for URL Remover...")
        tmp = PARTS_DIR / f"urlrem_{uid}_{int(time.time())}_{fname}"
        if not download_file(fid, tmp): send_msg(uid, "❌ Download failed."); return
        cleaned = []
        def _proc(fh):
            for raw in fh:
                c = clean_userpass(strip_urls(raw))
                if is_clean_text(c): cleaned.append(c)
        if zipfile.is_zipfile(tmp):
            with tempfile.TemporaryDirectory() as td:
                with zipfile.ZipFile(tmp) as z: z.extractall(td)
                for root,_,fs in os.walk(td):
                    for fn in fs:
                        try:
                            with open(Path(root)/fn,"r",errors="replace") as f: _proc(f)
                        except Exception: pass
        else:
            with open(tmp,"r",errors="replace") as f: _proc(f)
        cleaned = list(dict.fromkeys(cleaned)); tmp.unlink(missing_ok=True)
        if not cleaned: send_msg(uid, "❌ No valid user:pass/email:pass found."); return
        out = PARTS_DIR / f"cleaned_{uid}_{int(time.time())}.txt"
        out.write_text("\n".join(cleaned) + "\n")
        send_doc(uid, out, f"🧹 <b>URL & Dup Removed</b>\n📄 <b>{len(cleaned):,}</b> clean lines")
        out.unlink(missing_ok=True)
        return

    # 2) Member Checker upload (.txt/.csv)
    if uid != ADMIN_ID:
        await handle_checker_document(update, ctx, doc)
        return

    # 3) Admin Stock Upload (AERI GEN VIP)
    if is_processed(fid): return
    if is_locked(uid): send_msg(uid, "⏳ Still processing previous file..."); return
    ok_rl, wait = rate_limit_check(uid)
    if not ok_rl: send_msg(uid, f"⏳ Rate limit: Max {RATE_LIMIT_FILES} files/min. Wait {wait}s."); return
    if fsize > 20*1024*1024: send_msg(uid, "❌ Max 20MB via Telegram Bot API."); return

    set_lock(uid, True)
    msg = await update.message.reply_text(
        "⚙️ <b>PROCESSING FILE</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        f"📄 <b>File:</b> <code>{fname}</code>\n📦 <b>Size:</b> {fsize/(1024*1024):.2f} MB\n"
        "━━━━━━━━━━━━━━━━━━━━\n🧹 URL Remover\n♻️ Deduplication\n📂 Classification\n⏳ Please wait...",
        parse_mode=ParseMode.HTML,
        reply_markup=_kb([[InlineKeyboardButton("❌ Cancel Processing", callback_data="cancel_proc")]]))
    tmp = PARTS_DIR / f"up_{int(time.time())}_{fname}"
    if not download_file(fid, tmp):
        set_lock(uid, False); await msg.edit_text("❌ Download failed."); return
    mark_processed(fid)

    loop = asyncio.get_event_loop()
    before, after = await loop.run_in_executor(None, process_upload_file, tmp)
    tmp.unlink(missing_ok=True)
    added_map = {b: after[b]-before[b] for b in BUCKETS if after[b] > before[b]}
    for b, d in added_map.items():
        log_stock_trend(b, after[b], added=d); set_last_update(b)

    summary = "✅ <b>PROCESSING COMPLETE!</b>\n━━━━━━━━━━━━━━━━━━━━\n"
    for b in BUCKETS:
        if after[b] > 0: summary += f"{BUCKET_ICONS[b]} {b}.txt: <b>{after[b]:,}</b>\n"
    await msg.edit_text(summary, parse_mode=ParseMode.HTML, reply_markup=admin_keyboard())

    if added_map:
        c = load_credits()
        bc = "📢 <b>NEW STOCK ADDED!</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        for b, d in added_map.items(): bc += f"{BUCKET_ICONS[b]} {b.capitalize()}: <b>+{d:,}</b> lines\n"
        bc += "🛒 Available now! Tap /start to generate."
        for u in c.keys(): send_msg(u, bc)
        if CHANNEL_ID: send_msg(CHANNEL_ID, bc)
    set_lock(uid, False)