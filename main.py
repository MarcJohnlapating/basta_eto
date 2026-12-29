import time
import zipfile
import tempfile
import random
import re
import string
from pathlib import Path
from config import *

# ============ LOAD SEEN ============
def load_seen(seen_file: Path):
    if not seen_file.exists(): return set()
    with open(seen_file, "r", errors="replace") as f:
        return set(l.rstrip("\n") for l in f)

def save_seen(seen_file: Path, line):
    with open(seen_file, "a", errors="replace") as f: f.write(line + "\n")

# ============ CLEANERS ============
def is_clean_text(line):
    if not line or len(line) < 3: return False
    if ":" not in line: return False
    low = line.lower()
    if "http" in low or "www." in low or ".com/" in low or "t.me/" in low: return False
    if "@hotmail." in low: return False
    bad = sum(1 for c in line if ord(c) < 32 or (ord(c) > 126 and c not in "ñÑáéíóúÁÉÍÓÚ"))
    return bad / len(line) <= 0.3

def classify(line):
    low = line.lower()
    if line.endswith(":*none*"): return None
    if "@hotmail." in low: return None
    if "@gmail.com" in low: return "gmail"
    if "@yahoo." in low: return "yahoo"
    if re.match(r"^\+?[0-9]{7,15}:", line): return "garena"
    username = line.split(":", 1)[0].lower()
    if "@" not in username: return "garena"
    return None

def process_stream(lines_iter, outdir: Path, seen_file: Path, cancel_uid=None):
    seen = load_seen(seen_file); new_c = dup_c = 0
    for b in BUCKETS: (outdir / f"{b}.txt").touch()
    bucket_files = {b: open(outdir / f"{b}.txt", "a", errors="replace") for b in BUCKETS}
    try:
        for idx, raw in enumerate(lines_iter):
            if cancel_uid and idx % 5000 == 0 and is_cancelled(cancel_uid):
                break
            raw = raw.rstrip("\r\n") if isinstance(raw, str) else raw.decode("utf-8", errors="replace").rstrip("\r\n")
            line = clean_userpass(strip_urls(raw))
            if not is_clean_text(line): continue
            if line in seen: dup_c += 1; continue
            seen.add(line); save_seen(seen_file, line)
            b = classify(line)
            if b is None: continue
            new_c += 1; bucket_files[b].write(line + "\n")
    finally:
        for f in bucket_files.values(): f.close()
    return new_c, dup_c

def process_file(path: Path, outdir: Path, seen_file: Path, cancel_uid=None):
    if zipfile.is_zipfile(path):
        with tempfile.TemporaryDirectory() as tmpd:
            with zipfile.ZipFile(path) as z: z.extractall(tmpd)
            tn = td = 0
            for root, _, files in os.walk(tmpd):
                for fn in files:
                    if cancel_uid and is_cancelled(cancel_uid): break
                    p = Path(root) / fn
                    try:
                        with open(p, "r", errors="replace") as f:
                            n, d = process_stream(f, outdir, seen_file, cancel_uid)
                            tn += n; td += d
                    except Exception: pass
            return tn, td
    else:
        with open(path, "r", errors="replace") as f:
            return process_stream(f, outdir, seen_file, cancel_uid)

# ============ STOCK ============
def bucket_stock(b):
    p = OUTDIR / f"{b}.txt"
    return sum(1 for _ in open(p, errors="replace")) if p.exists() else 0

def clean_stock_files():
    total_removed = 0; summary = []
    for b in BUCKETS:
        p = OUTDIR / f"{b}.txt"
        if not p.exists(): continue
        before = []
        with open(p, "r", errors="replace") as f:
            for raw in f:
                l = raw.strip()
                if not l: continue
                c = clean_userpass(strip_urls(l))
                if is_clean_text(c): before.append(c)
        after = list(dict.fromkeys(before))
        removed = len(before) - len(after); total_removed += removed
        with open(p, "w", errors="replace") as pf:
            pf.write("\n".join(after) + ("\n" if after else ""))
        summary.append(f"{BUCKET_ICONS.get(b,'📄')} <code>{b}.txt</code>: <b>{len(after):,}</b> clean ({removed} dups removed)")
    return total_removed, summary

def run_garena_validator():
    p = OUTDIR / "garena.txt"
    if not p.exists(): return 0, 0
    lines = [l.strip() for l in open(p, errors="replace") if l.strip()]
    valid, invalid = [], 0
    for l in lines:
        c = clean_userpass(strip_urls(l))
        if is_clean_text(c) and classify(c) == "garena": valid.append(c)
        else: invalid += 1
    valid = list(dict.fromkeys(valid))
    with open(p, "w", errors="replace") as pf:
        pf.write("\n".join(valid) + ("\n" if valid else ""))
    return len(valid), invalid

# ============ KEYBOARDS ============
def admin_keyboard():
    ref_on = load_ref_state().get("on", True)
    ref_label = "🤝 Referral: ON ✅" if ref_on else "🤝 Referral: OFF ❌"
    return json.dumps({"inline_keyboard": [
        [{"text": "📊 Stats", "callback_data": "stats"}, {"text": "🧹 Clean Stock (URL)", "callback_data": "cleanstock"}],
        [{"text": "⚡ Quick Stats", "callback_data": "quickstats"}, {"text": "🎮 Garena Validator", "callback_data": "garenavalidator"}],
        [{"text": "👥 Users", "callback_data": "users"}, {"text": "💳 Give Credit", "callback_data": "givecredit"}],
        [{"text": "🧾 Receipts", "callback_data": "receipts"}, {"text": "🏆 Top List", "callback_data": "toplist"}],
        [{"text": "🚫 Banned", "callback_data": "banned"}, {"text": "🎁 Create Code", "callback_data": "createcode"}],
        [{"text": "🎟️ Codes List", "callback_data": "codeslist"}, {"text": "🔑 Gen Free Keys", "callback_data": "genkeys"}],
        [{"text": "🎁 Free Keys", "callback_data": "freekeys"}, {"text": "📢 Broadcast", "callback_data": "broadcast"}],
        [{"text": "🛠️ Maintenance", "callback_data": "maint"}, {"text": ref_label, "callback_data": "ref_toggle"}],
        [{"text": "📝 Feedback Log", "callback_data": "feedbacklog"}, {"text": "❓ Help", "callback_data": "help"}],
        [{"text": "🛡️ Legitimacy", "url": LEGIT_URL}, {"text": "📢 Channel", "url": CHANNEL_URL}],
        [{"text": "📝 Feedback", "url": FEEDBACK_URL}]
    ]})

def user_keyboard(user_id):
    ref_on = load_ref_state().get("on", True)
    rows = []
    for b in BUCKETS:
        if bucket_stock(b) == 0: continue
        rows.append([{"text": f"{BUCKET_ICONS[b]} {b.capitalize()}", "callback_data": f"user:{b}"}])
    rows.append([{"text": "💳 Top-Up / Prices", "callback_data": "user:topup"}])
    rows.append([{"text": "📊 Available Stock", "callback_data": "user:stats"}, {"text": "🛒 URL Remover Shop", "callback_data": "user:removershop"}])
    rows.append([{"text": "🏆 Leaderboard", "callback_data": "user:leaderboard"}, {"text": "🧾 Purchases", "callback_data": "user:purchases"}])
    rows.append([{"text": "📜 History", "callback_data": "user:history"}])
    if ref_on:
        rows.append([{"text": "🤝 Refer & Earn", "callback_data": "user:ref"}, {"text": "🎁 Redeem Code", "callback_data": "user:redeem"}])
    else:
        rows.append([{"text": "🎁 Redeem Code", "callback_data": "user:redeem"}])
    rows.append([{"text": "📝 FEEDBACK HERE", "callback_data": "user:feedback"}])
    rows.append([{"text": "📩 Contact Owner / Top-Up", "url": CONTACT_URL}])
    rows.append([{"text": "🛡️ Legitimacy Proof", "url": LEGIT_URL}, {"text": "📢 Channel", "url": CHANNEL_URL}])
    rows.append([{"text": "📝 Feedback Channel", "url": FEEDBACK_URL}])
    return json.dumps({"inline_keyboard": rows})

def amount_keyboard(bucket):
    rate = get_rate(bucket)
    def cost(lines): return (lines + rate - 1) // rate
    return json.dumps({"inline_keyboard": [
        [{"text": f"1,000 lines ({cost(1000):,} Credits)", "callback_data": f"gen|{bucket}|1000"},
         {"text": f"5,000 lines ({cost(5000):,} Credits)", "callback_data": f"gen|{bucket}|5000"}],
        [{"text": f"10,000 lines ({cost(10000):,} Credits)", "callback_data": f"gen|{bucket}|10000"},
         {"text": f"50,000 lines ({cost(50000):,} Credits)", "callback_data": f"gen|{bucket}|50000"}],
        [{"text": f"100,000 lines ({cost(100000):,} Credits)", "callback_data": f"gen|{bucket}|100000"}],
        [{"text": "✏️ Custom Amount", "callback_data": f"custom|{bucket}"}],
        [{"text": "⬅️ Back", "callback_data": "user:stats"}]
    ]})

def remover_shop_keyboard():
    return json.dumps({"inline_keyboard": [
        [{"text": "50 Credits = 1 Clean File", "callback_data": "buypack|1"}],
        [{"text": "200 Credits = 5 Clean Files", "callback_data": "buypack|5"}],
        [{"text": "500 Credits = 15 Clean Files", "callback_data": "buypack|15"}],
        [{"text": "🧹 Use Clean File", "callback_data": "user:urlremover"}],
        [{"text": "⬅️ Back", "callback_data": "user:stats"}]
    ]})

def users_keyboard(page=0):
    c = load_credits(); profiles = load_profiles()
    items = sorted(c.items(), key=lambda x: x[1], reverse=True)
    per_page = 8; start = page * per_page
    page_items = items[start:start + per_page]; rows = []
    for u, bal in page_items:
        prof = profiles.get(str(u), {})
        label = f"@{prof.get('username')}" if prof.get("username") else (prof.get("full_name") or f"User {u[-4:]}")
        rows.append([{"text": f"👤 {label} — {bal:,} Credits", "callback_data": f"uinfo|{u}"}])
    nav = []
    if page > 0: nav.append({"text": "⬅️ Prev", "callback_data": f"upage|{page-1}"})
    if start + per_page < len(items): nav.append({"text": "Next ➡️", "callback_data": f"upage|{page+1}"})
    if nav: rows.append(nav)
    rows.append([{"text": "⬅️ Admin", "callback_data": "back"}])
    return json.dumps({"inline_keyboard": rows})

def banned_keyboard(page=0):
    b = load_banned(); profiles = load_profiles()
    per_page = 8; start = page * per_page
    page_items = b[start:start + per_page]; rows = []
    for u in page_items:
        prof = profiles.get(str(u), {})
        label = f"@{prof.get('username')}" if prof.get("username") else (prof.get("full_name") or f"User {u[-4:]}")
        rows.append([
            {"text": f"🚫 {label} ({u})", "callback_data": f"binfo|{u}"},
            {"text": "🔓 Unban", "callback_data": f"bunban|{u}"}
        ])
    nav = []
    if page > 0: nav.append({"text": "⬅️ Prev", "callback_data": f"bpage|{page-1}"})
    if start + per_page < len(b): nav.append({"text": "Next ➡️", "callback_data": f"bpage|{page+1}"})
    if nav: rows.append(nav)
    rows.append([{"text": "⬅️ Admin", "callback_data": "back"}])
    return json.dumps({"inline_keyboard": rows})

def confirm_ban_keyboard(uid):
    return json.dumps({"inline_keyboard": [[
        {"text": "✅ Confirm Ban", "callback_data": f"receipt|confirmban|{uid}|0"},
        {"text": "❌ Cancel", "callback_data": f"receipt|no|{uid}|0"}
    ]]} )

def cancel_processing_keyboard(uid):
    return json.dumps({"inline_keyboard": [[
        {"text": "❌ Cancel Processing", "callback_data": f"cancelproc|{uid}"}
    ]]} )

# ============ BUILDERS ============
def build_users_header():
    c = load_credits(); total_credits = sum(c.values())
    return (f"👥 <b>USERS &amp; CREDITS</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📊 <b>Total Users:</b> <code>{len(c):,}</code>\n"
            f"💳 <b>Total Credits:</b> <code>{total_credits:,}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"Select a user:")

def build_leaderboard():
    gc = load_gen_counts(); profiles = load_profiles()
    gc.pop(str(ADMIN_ID), None)
    top = sorted(gc.items(), key=lambda x: x[1], reverse=True)[:10]
    lines = ["🏆 <b>LEADERBOARD — TOP GENERATORS</b>", "━━━━━━━━━━━━━━━━━━━━"]
    if not top:
        lines.append("📭 No generators yet.")
    else:
        medals = ["🥇", "🥈", "🥉"]
        for i, (u, cnt) in enumerate(top, 1):
            prof = profiles.get(str(u), {})
            uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", f"User {u[-4:]}")
            prefix = medals[i-1] if i <= 3 else f"#{i}"
            lines.append(f"{prefix} {uname} — <b>{cnt:,}</b> lines")
    total_all = sum(gc.values())
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"📊 <b>Total Generated (All Users):</b> <code>{total_all:,}</code> lines")
    return "\n".join(lines)

def build_stats(outdir: Path, title, user_id=None, show_stock=False):
    lines = [f"📊 <b>{title}</b>", "━━━━━━━━━━━━━━━━━━━━"]
    if user_id is not None:
        bal = get_credit(user_id)
        lines.append(f"💳 <b>Credits:</b> <code>{bal:,}</code>")
        lines.append(f"📄 <b>Lines Available:</b> <code>{bal * LINES_PER_CREDIT:,}</code>")
        lines.append("━━━━━━━━━━━━━━━━━━━━")
    total = 0; any_data = False
    for b in BUCKETS:
        p = outdir / f"{b}.txt"
        c = sum(1 for _ in open(p, errors="replace")) if p.exists() else 0
        if show_stock and c == 0:
            g = OUTDIR / f"{b}.txt"
            if g.exists(): c = sum(1 for _ in open(g, errors="replace"))
        if c > 0:
            any_data = True
            lines.append(f"{BUCKET_ICONS.get(b, '📄')} <code>{b}.txt</code> — <b>{c:,}</b> lines")
            if user_id is not None:
                lines.append(f"   <i>🕒 Updated: {fmt_ago(get_last_update(b))}</i>")
            total += c
    if not any_data: lines.append("📭 <i>No stock available yet.</i>")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🗂 <b>Total Unique:</b> <code>{total:,}</code>")
    return "\n".join(lines)

def build_quick_stats():
    total_stock = sum(bucket_stock(b) for b in BUCKETS)
    credits = load_credits(); total_credits = sum(credits.values())
    today_total = sum(stock_added_today(b) for b in BUCKETS)
    lines = [
        "⚡ <b>QUICK STATS</b>", "━━━━━━━━━━━━━━━━━━━━",
        f"🗂 <b>Total Stock:</b> <code>{total_stock:,}</code> lines",
        f"👥 <b>Total Users:</b> <code>{len(credits):,}</code>",
        f"💳 <b>Total Credits:</b> <code>{total_credits:,}</code>",
        f"📈 <b>Added Today:</b> <code>+{today_total:,}</code> lines",
        "━━━━━━━━━━━━━━━━━━━━"
    ]
    for b in BUCKETS:
        lines.append(f"{BUCKET_ICONS[b]} {b}: <b>{bucket_stock(b):,}</b> (+{stock_added_today(b):,} today)")
    return "\n".join(lines)

def build_top_list():
    c = load_credits(); profiles = load_profiles(); spent = load_spent(); refs = load_refs()
    lines = ["🏆 <b>TOP LIST — ADMIN ONLY</b>", "━━━━━━━━━━━━━━━━━━━━"]
    def uname(u):
        prof = profiles.get(str(u), {})
        return f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
    lines.append("💎 <b>Top Credit Holders</b>")
    for i, (u, bal) in enumerate(sorted(c.items(), key=lambda x: x[1], reverse=True)[:5], 1):
        lines.append(f"  {i}. {uname(u)} — <b>{bal:,}</b> Credits")
    lines.append("\n💸 <b>Top Spenders</b>")
    top_spent = sorted(spent.items(), key=lambda x: x[1], reverse=True)[:5]
    if top_spent:
        for i, (u, amt) in enumerate(top_spent, 1):
            lines.append(f"  {i}. {uname(u)} — <b>{amt:,}</b> Credits")
    else: lines.append("  No data.")
    ref_counts = {}
    for uid, ref_uid in refs.items():
        ref_counts[ref_uid] = ref_counts.get(ref_uid, 0) + 1
    lines.append("\n🤝 <b>Top Referrers</b>")
    top_refs = sorted(ref_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    if top_refs:
        for i, (u, cnt) in enumerate(top_refs, 1):
            lines.append(f"  {i}. {uname(u)} — <b>{cnt}</b> refs")
    else: lines.append("  No data.")
    lines.append("\n📂 <b>Bucket Demand</b>")
    for b in BUCKETS:
        lines.append(f"  {BUCKET_ICONS[b]} {b}: <b>{bucket_stock(b):,}</b> lines")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    return "\n".join(lines)

def send_price_list(chat_id):
    send_msg(chat_id,
        "💰 <b>PRICE LIST — CREDIT TOP-UP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 30,000 Credits\n"
        "   • ₱100 = 75,000 Credits\n"
        "   • ₱150 = 150,000 Credits\n\n"
        "💎 <b>RATE</b>\n"
        "✅ <b>20 Lines = 1 Credit</b>\n"
        "🧹 <b>URL & Dup Remover</b>: Shop available\n\n"
        "📩 Tap <b>Contact Owner / Top-Up</b>.",
        reply_markup=user_keyboard(chat_id))

def send_topup(chat_id, user_id):
    caption = (
        "💳 <b>TOP-UP PAYMENT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 30,000 Credits\n"
        "   • ₱100 = 75,000 Credits\n"
        "   • ₱150 = 150,000 Credits\n\n"
        "2️⃣ Scan QR & pay.\n3️⃣ Send receipt photo here.\n4️⃣ Wait for approval.\n\n"
        "📩 <b>Direct Contact:</b> Tap the button below."
    )
    reply = json.dumps({"inline_keyboard": [[{"text": "📩 Message Owner", "url": CONTACT_URL}]]})
    if QR_FILE.exists():
        try:
            with open(QR_FILE, "rb") as f:
                requests.post(f"{API}/sendPhoto", data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML", "reply_markup": reply}, files={"photo": f}, timeout=60)
            return
        except Exception: pass
    send_msg(chat_id, caption + "\n\n⚠️ <i>Admin hasn't uploaded QR yet.</i>", reply_markup=reply)

def send_redeem_tutorial(chat_id):
    send_msg(chat_id,
        "🎁 <b>HOW TO REDEEM A CODE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ Copy your code (tap the spoiler to reveal)\n"
        "2️⃣ Send the command with your code:\n"
        "     <code>/redeem YOUR-CODE-HERE</code>\n"
        "3️⃣ Credits are added automatically!\n\n"
        "📌 <b>Example:</b>\n"
        "     <code>/redeem AERI-7F3K9P2X</code>\n\n"
        "⚠️ <b>First come, first served</b> — only ONE member can claim each code.\n"
        "❌ Sending the code without <code>/redeem</code> will NOT work.\n\n"
        "Type /cancel to cancel."
    )

def send_tutorial(chat_id, user_id=None):
    bal = get_credit(user_id) if user_id else 0
    send_msg(chat_id,
        f"📖 <b>HOW TO USE — {BOT_NAME}</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n   • ₱50 = 30k Credits\n   • ₱100 = 75k Credits\n   • ₱150 = 150k Credits\n\n"
        "2️⃣ <b>Generate Lines (GEN ONLY)</b>\n   • Tap a bucket → choose lines or Custom\n   • <b>20 Lines = 1 Credit</b>\n   • 📄 Single file only (auto-zip if >19MB)\n   • ⏳ Generated files auto-delete after <b>10 minutes</b>!\n\n"
        "3️⃣ <b>URL & Dup Remover Shop</b>\n   • Buy clean files: 50=1, 200=5, 500=15\n   • Up to 200MB .txt/.zip supported\n\n"
        "4️⃣ <b>Redeem Code</b>\n   • Use <code>/redeem CODE</code> (required!)\n   • One-time use (first come, first served)\n\n"
        "5️⃣ <b>Referral Rewards</b>\n"
        "   • +50 Credits per referral\n"
        "   • 5 referrals = <b>+2,000 Credits</b>\n"
        "   • 10 referrals = <b>+5,000 Credits</b>\n"
        "   • 50 referrals = <b>+20,000 Credits</b>\n\n"
        "6️⃣ <b>Feedback</b>\n"
        "   • Tap <b>📝 FEEDBACK HERE</b> to send text or screenshot (e.g. account/loot issue)\n"
        "   • Text/screenshot only — <b>do not send top-up receipts here</b>\n\n"
        f"💳 <b>Your Credits:</b> <code>{bal:,}</code>",
        reply_markup=user_keyboard(user_id) if user_id else None)

def send_admin_start(chat_id):
    send_msg(chat_id,
        f"🚀 <b>{BOT_NAME} — ADMIN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "👋 <b>Welcome, Admin!</b>\n\n"
        "Commands:\n/givecredit &lt;uid&gt; &lt;amt&gt;\n/setcredit &lt;uid&gt; &lt;amt&gt;\n/removecredit &lt;uid&gt;\n"
        "/ban &lt;uid&gt;\n/unban &lt;uid&gt;\n/banned\n/users\n/stats\n/top\n"
        "/broadcast &lt;msg&gt;\n/maintenance on|off\n/referral on|off\n"
        "/createcode &lt;code&gt; &lt;amt&gt;\n/codes\n/freekeys\n/genmultikeys\n/freekeyhistory\n"
        "/receipts\n/feedbacklog\n/testget &lt;bucket&gt; &lt;lines&gt;\n/reply &lt;uid&gt; &lt;msg&gt;\n"
        "/createpromo &lt;code&gt; &lt;percent&gt;\n\n"
        "📸 Send photo = set QR code\n"
        "📄 Send .txt/.zip = add stock (auto-broadcast + URL-clean)",
        reply_markup=admin_keyboard())

def send_user_start(chat_id, user_id):
    bal = get_credit(user_id)
    if str(user_id) not in load_tutorial_done():
        mark_tutorial_done(user_id)
        send_tutorial(chat_id, user_id)
        return
    send_msg(chat_id,
        f"🎮 <b>{BOT_NAME} — USER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "👋 <b>Welcome!</b>\n\n"
        f"💳 <b>Credits:</b> <code>{bal:,}</code>\n"
        f"📄 <b>Lines Available:</b> <code>{bal * LINES_PER_CREDIT:,}</code>\n\n"
        "⚠️ <b>GEN ONLY</b> — Select a bucket or use 🛒 URL Remover Shop below.\n"
        "⏳ Files auto-delete in <b>10 minutes</b> — download immediately!",
        reply_markup=user_keyboard(user_id))

def send_help(chat_id, is_admin=False):
    if is_admin:
        text = (
            "❓ <b>ADMIN COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/givecredit &lt;uid&gt; &lt;amt&gt;\n/setcredit &lt;uid&gt; &lt;amt&gt;\n/removecredit &lt;uid&gt;\n"
            "/ban &lt;uid&gt;\n/unban &lt;uid&gt;\n/banned\n/users\n/stats\n/top\n/receipts\n/feedbacklog\n"
            "/createcode &lt;code&gt; &lt;amt&gt;\n/codes\n/freekeys\n/genmultikeys\n/freekeyhistory\n"
            "/broadcast &lt;msg&gt;\n/maintenance on|off\n/referral on|off\n"
            "/testget &lt;bucket&gt; &lt;lines&gt;\n/reply &lt;uid&gt; &lt;msg&gt;\n/createpromo &lt;code&gt; &lt;percent&gt;\n"
        )
    else:
        text = (
            "❓ <b>USER COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/start — open menu\n/credits — check credits\n/topup — prices & QR\n/tutorial — guide\n"
            "/ref — referral link\n/history — recent activity\n/purchases — remover purchases\n"
            "/leaderboard — top generators\n"
            "/redeem &lt;code&gt; — redeem code (required!)\n"
            "/urlremover — use clean file (200MB)\n"
            "/get &lt;bucket&gt; &lt;lines&gt; [rand] [unique] [filter:word]\n\n"
            "⚠️ <b>GEN ONLY</b> — No uploads allowed.\n"
            "⏳ Generated files auto-delete after 10 minutes.\n"
        )
    send_msg(chat_id, text, reply_markup=admin_keyboard() if is_admin else user_keyboard(chat_id))

def chunk_and_send(chat_id, p: Path, name: str, chunk_lines: int, cost_credits=False, user_id=None, rand=False, unique=False, keyword=None):
    raw_lines = [l.rstrip("\n") for l in open(p, errors="replace")]
    if keyword: raw_lines = [l for l in raw_lines if keyword.lower() in l.lower()]
    if unique:
        seen_u, uniq = set(), []
        for l in raw_lines:
            u = l.split(":", 1)[0].lower()
            if u not in seen_u: seen_u.add(u); uniq.append(l)
        raw_lines = uniq
    if rand: random.shuffle(raw_lines)
    total_lines = len(raw_lines)
    icon = BUCKET_ICONS.get(name, "📄")
    if total_lines == 0:
        send_msg(chat_id, f"❌ No matching lines found in <code>{name}.txt</code>."); return
    send_lines = min(chunk_lines, total_lines)
    taken = raw_lines[:send_lines]; remaining = raw_lines[send_lines:]
    if cost_credits and user_id is not None:
        rate = get_rate(name); cost = (send_lines + rate - 1) // rate
        bal = get_credit(user_id)
        if bal < cost:
            send_msg(chat_id,
                "❌ <b>INSUFFICIENT CREDITS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
                f"📄 Requested: <code>{send_lines:,}</code> lines\n"
                f"💳 Required: <code>{cost:,}</code> Credits\n"
                f"💰 Balance: <code>{bal:,}</code> Credits\n\n"
                f"💡 Rate: <b>{rate} Lines = 1 Credit</b>\n"
                "📩 Use <b>💳 Top-Up / Prices</b>.",
                reply_markup=json.dumps({"inline_keyboard": [[{"text": "💳 Top-Up Now", "callback_data": "user:topup"}]]}))
            return
        ok, new_bal = deduct_credit(user_id, cost)
        if not ok: return
        add_spent(user_id, cost)
        add_gen_count(user_id, send_lines)
        low_warn = "\n⚠️ <i>Low balance! Top up soon.</i>" if new_bal < LOW_BALANCE_THRESHOLD else ""
        send_msg(chat_id, f"💳 <b>Deducted:</b> <code>{cost:,}</code> Credits\n💰 <b>Balance:</b> <code>{new_bal:,}</code> Credits{low_warn}")
        log_history(user_id, f"Generated {send_lines:,} lines from {name} (-{cost:,} Credits)")
    elif user_id is not None:
        add_gen_count(user_id, send_lines)
    send_msg(chat_id, f"📦 <b>Preparing {icon} {name}.txt</b>\n📄 Lines: <b>{send_lines:,}</b>\n⏳ Auto-delete in <b>10 minutes</b>!")
    out_file = PARTS_DIR / f"{name}_{chat_id}.txt"
    with open(out_file, "w", errors="replace") as pf:
        pf.write("\n".join(taken) + "\n")
    sz = out_file.stat().st_size
    if sz > MAX_DOC_SIZE:
        zp = PARTS_DIR / f"{name}_{chat_id}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(out_file, arcname=f"{name}.txt")
        send_doc(chat_id, zp, f"🗜️ <b>{name}.zip</b>\n📄 {send_lines:,} lines (auto-zipped)\n⏳ Auto-delete in 10 min")
        zp.unlink()
    else:
        send_doc(chat_id, out_file, f"{icon} <b>{name}.txt</b>\n📄 {send_lines:,} lines\n⏳ Auto-delete in 10 min")
    out_file.unlink(missing_ok=True)
    if remaining:
        with open(p, "w", errors="replace") as pf: pf.write("\n".join(remaining) + "\n")
    else:
        p.unlink(); send_msg(ADMIN_ID, f"⚠️ <b>STOCK ALERT:</b> <code>{name}.txt</code> is now empty!")
    if remaining and len(remaining) < LOW_STOCK_THRESHOLD:
        send_msg(ADMIN_ID, f"⚠️ <b>LOW STOCK ALERT:</b> <code>{name}.txt</code> — <b>{len(remaining):,}</b> lines left!")
        if CHANNEL_ID: send_msg(CHANNEL_ID, f"⚠️ <b>Low Stock:</b> <code>{name}.txt</code> — {len(remaining):,} lines left.")
    send_msg(chat_id, f"✅ <b>Done!</b>\n📝 Total sent: <b>{send_lines:,}</b>\n📊 Remaining stock: <b>{len(remaining):,}</b> lines")

def do_url_remover(chat_id, src_path: Path, is_admin: bool, user_id=None):
    if not is_admin and user_id is not None:
        if not use_remover_file(user_id):
            bal = get_credit(user_id)
            if bal < URL_REMOVER_COST:
                send_msg(chat_id, "❌ <b>No clean files left & not enough credits.</b>\nBuy a package in 🛒 URL Remover Shop (50 Credits = 1 file).",
                         reply_markup=json.dumps({"inline_keyboard": [[{"text": "🛒 Open Shop", "callback_data": "user:removershop"}]]}))
                return
            ok, nb = deduct_credit(user_id, URL_REMOVER_COST)
            if not ok: return
            send_msg(chat_id, f"💳 Deducted <b>{URL_REMOVER_COST}</b> Credits.\n💰 Remaining: <code>{nb:,}</code>")
            log_history(user_id, f"Used URL & Dup Remover (-{URL_REMOVER_COST} Credits)")
        else:
            rem = get_remover_files(user_id)
            send_msg(chat_id, f"🧹 <b>Clean File Used</b>\n📦 Remaining clean files: <b>{rem}</b>")
    cleaned = []
    def process_lines(lines_iter):
        for raw in lines_iter:
            l = raw.strip()
            if not l: continue
            c = clean_userpass(strip_urls(l))
            if not is_clean_text(c): continue
            low = c.lower()
            if "@hotmail." in low: continue
            u, p = c.split(":", 1)
            if not u or not p: continue
            if "@gmail.com" in low or "@yahoo." in low or re.match(r"^\+?[0-9]{7,15}:", c) or ("@" not in u):
                cleaned.append(c)
    if zipfile.is_zipfile(src_path):
        with tempfile.TemporaryDirectory() as tmpd:
            with zipfile.ZipFile(src_path) as z: z.extractall(tmpd)
            for root, _, files in os.walk(tmpd):
                for fn in files:
                    p = Path(root) / fn
                    try:
                        with open(p, "r", errors="replace") as f: process_lines(f)
                    except Exception: pass
    else:
        with open(src_path, "r", errors="replace") as f: process_lines(f)
    cleaned = list(dict.fromkeys(cleaned))
    if not cleaned:
        send_msg(chat_id, "❌ No valid <code>user:pass</code> or <code>email:pass</code> found."); return
    out_path = PARTS_DIR / f"cleaned_{chat_id}_{int(time.time())}.txt"
    with open(out_path, "w", errors="replace") as pf: pf.write("\n".join(cleaned) + "\n")
    send_doc(chat_id, out_path, f"🧹 <b>URL & Dup Removed</b>\n📄 <b>{len(cleaned):,}</b> clean lines")
    out_path.unlink(missing_ok=True)

def receipt_keyboard(user_id):
    return json.dumps({"inline_keyboard": [
        [{"text": "✅ Approve ₱50 (30k)", "callback_data": f"receipt|ok|{user_id}|30000"},
         {"text": "✅ Approve ₱100 (75k)", "callback_data": f"receipt|ok|{user_id}|75000"}],
        [{"text": "✅ Approve ₱150 (150k)", "callback_data": f"receipt|ok|{user_id}|150000"},
         {"text": "✏️ Custom Credit", "callback_data": f"receipt|custom|{user_id}|0"}],
        [{"text": "❌ Reject", "callback_data": f"receipt|no|{user_id}|0"},
         {"text": "🚫 Fake (Ban)", "callback_data": f"receipt|fakeban|{user_id}|0"}]
    ]})

def notify_admin_redeem(user_id, code, amount, is_free_key=False):
    prof = get_profile(user_id)
    uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
    fullname = prof.get("full_name", "Unknown")
    label = "FREE KEY" if is_free_key else "CODE"
    caption = (
        f"🔔 <b>{label} REDEEMED!</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {fullname}\n"
        f"🔗 <b>Username:</b> {uname}\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"👤 <b>Profile:</b> <a href='tg://user?id={user_id}'>Click Here</a>\n"
        f"🎟️ <b>{label}:</b> <tg-spoiler>{code}</tg-spoiler>\n"
        f"💳 <b>Amount:</b> <b>+{amount:,} Credits</b>"
    )
    pic = get_user_profile_photo(user_id)
    if pic:
        try:
            requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": caption, "parse_mode": "HTML"}, files={"photo": pic}, timeout=30)
            return
        except Exception: pass
    send_msg(ADMIN_ID, caption)

def extract_mobile(text):
    if not text: return None
    m = re.search(r"(?:\+63|0)9\d{9}", text)
    return m.group(0) if m else None

def extract_ref(text):
    if not text: return None
    m = re.search(r"\b\d{4}\s?\d{3}\s?\d{6}\b", text)
    return m.group(0) if m else None

def check_referral_milestone(ref_uid):
    refs = load_refs()
    count = sum(1 for u, r in refs.items() if str(r) == str(ref_uid))
    ms = load_ref_milestones()
    claimed = ms.get(str(ref_uid), [])
    for threshold, reward in REF_MILESTONES:
        if count >= threshold and threshold not in claimed:
            claimed.append(threshold); ms[str(ref_uid)] = claimed; save_ref_milestones(ms)
            nb = add_credit(ref_uid, reward)
            send_msg(ref_uid, f"🎉 <b>REFERRAL MILESTONE!</b>\n\n👥 You reached <b>{threshold} referrals</b>!\n💳 Reward: <b>+{reward:,} Credits</b>\n💰 Balance: <code>{nb:,}</code>")

def handle_feedback_submission(chat_id, msg, text, is_photo=False):
    s = load_feedback_state(); s.pop(str(chat_id), None); save_feedback_state(s)
    send_msg(chat_id, "✅ Feedback sent to admin. Thank you!")
    prof = get_profile(chat_id)
    uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
    fullname = prof.get("full_name", "Unknown")
    log_feedback(chat_id, text or "[Photo]", is_photo=is_photo)
    admin_cap = (f"📝 <b>NEW FEEDBACK{' (PHOTO)' if is_photo else ''}</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                 f"👤 <b>Name:</b> {fullname}\n🔗 <b>Username:</b> {uname}\n"
                 f"🆔 <b>ID:</b> <code>{chat_id}</code>\n"
                 f"👤 <b>Profile:</b> <a href='tg://user?id={chat_id}'>Click Here</a>\n"
                 f"━━━━━━━━━━━━━━━━━━━━\n💬 {text or '[No caption]'}")
    send_msg(ADMIN_ID, admin_cap)
    if FEEDBACK_CHANNEL_ID and msg:
        forward_msg(FEEDBACK_CHANNEL_ID, chat_id, msg.get("message_id"))

# ============ MAIN ============
def main():
    print(f"🤖 {BOT_NAME} started. Admin:", ADMIN_ID, flush=True)
    offset = load_offset()
    while True:
        try:
            r = requests.get(f"{API}/getUpdates", params={"offset": offset, "timeout": 30}, timeout=40).json()
            for upd in r.get("result", []):
                offset = upd["update_id"] + 1
                save_offset(offset)

                # === CALLBACKS ===
                if "callback_query" in upd:
                    cb = upd["callback_query"]; cb_id = cb["id"]
                    chat_id = cb["message"]["chat"]["id"]; msg_id = cb["message"]["message_id"]
                    data = cb.get("data", ""); is_admin = (chat_id == ADMIN_ID)

                    if data.startswith("cancelproc|"):
                        target = data.split("|")[1]
                        if chat_id != target and not is_admin:
                            answer_cb(cb_id, "Not yours"); continue
                        set_cancel(target, True); set_lock(target, False)
                        answer_cb(cb_id, "Cancelled")
                        send_msg(target, "❌ <b>Processing cancelled.</b>")
                        continue

                    if data.startswith("receipt|") and is_admin:
                        parts = data.split("|"); action, target_uid, credits = parts[1], int(parts[2]), int(parts[3])
                        if action == "ok":
                            new_bal = add_credit(target_uid, credits)
                            answer_cb(cb_id, f"Approved +{credits:,}")
                            send_msg(chat_id, f"✅ Approved <b>{credits:,}</b> Credits for <code>{target_uid}</code>.")
                            send_msg(target_uid, f"✅ <b>TOP-UP APPROVED!</b>\n💳 +{credits:,} Credits\n💰 Balance: <code>{new_bal:,}</code>")
                            log_receipt(target_uid, "approved", f"+{credits}")
                            prof = get_profile(target_uid)
                            uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
                            legit_txt = (f"✅ <b>VERIFIED TOP-UP — LEGIT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                         f"👤 User: {prof.get('full_name','Unknown')} ({uname})\n"
                                         f"💳 Amount: <b>+{credits:,} Credits</b>\n"
                                         f"🕒 {time.strftime('%b %d, %Y %I:%M %p', time.localtime())}\n"
                                         f"━━━━━━━━━━━━━━━━━━━━")
                            send_msg(LEGIT_CHANNEL_ID, legit_txt)
                            p = load_pending(); p.pop(str(target_uid), None); save_pending(p)
                        elif action == "custom":
                            s = load_admin_state(); s["await_custom_uid"] = target_uid; save_admin_state(s)
                            answer_cb(cb_id, "Send custom amount")
                            send_msg(chat_id, f"✏️ Send the credit amount for <code>{target_uid}</code>.")
                        elif action == "fakeban":
                            answer_cb(cb_id, "Confirm ban?")
                            send_msg(chat_id, f"⚠️ Confirm permanent ban for <code>{target_uid}</code>?", reply_markup=confirm_ban_keyboard(target_uid))
                        elif action == "confirmban":
                            ban_user(target_uid); answer_cb(cb_id, "Banned!")
                            send_msg(chat_id, f"🚫 <b>User <code>{target_uid}</code> permanently banned.</b>")
                            send_msg(target_uid, "🚫 <b>ACCOUNT BANNED</b>\nPermanently banned for fake receipt.")
                            log_receipt(target_uid, "banned", "fake receipt")
                            p = load_pending(); p.pop(str(target_uid), None); save_pending(p)
                        else:
                            answer_cb(cb_id, "Rejected")
                            send_msg(chat_id, f"❌ Rejected receipt of <code>{target_uid}</code>.")
                            send_msg(target_uid, "❌ <b>Top-Up Rejected.</b>")
                            log_receipt(target_uid, "rejected", "")
                            p = load_pending(); p.pop(str(target_uid), None); save_pending(p)
                        continue

                    if is_admin:
                        if data == "stats": answer_cb(cb_id); edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                        elif data == "quickstats": answer_cb(cb_id); send_msg(chat_id, build_quick_stats(), reply_markup=admin_keyboard())
                        elif data == "cleanstock":
                            answer_cb(cb_id, "Cleaning...")
                            removed, summary = clean_stock_files()
                            send_msg(chat_id, "✅ <b>STOCK CLEAN COMPLETE!</b>\n━━━━━━━━━━━━━━━━━━━━\n" + "\n".join(summary) + f"\n\n♻️ Duplicates removed: <b>{removed:,}</b>", reply_markup=admin_keyboard())
                        elif data == "garenavalidator":
                            answer_cb(cb_id, "Validating...")
                            v, inv = run_garena_validator()
                            send_msg(chat_id, f"🎮 <b>GARENA VALIDATOR</b>\n━━━━━━━━━━━━━━━━━━━━\n✅ Valid: <b>{v:,}</b>\n❌ Removed/Invalid: <b>{inv:,}</b>", reply_markup=admin_keyboard())
                        elif data == "toplist": answer_cb(cb_id); send_msg(chat_id, build_top_list(), reply_markup=admin_keyboard())
                        elif data == "codeslist":
                            answer_cb(cb_id); codes = load_codes()
                            active = {k: v for k, v in codes.items() if not v.get("used")}
                            if not active: send_msg(chat_id, "🎟️ <b>ACTIVE REDEEM CODES</b>\n━━━━━━━━━━━━━━━━━━━━\nNo active codes.")
                            else:
                                txt = "🎟️ <b>ACTIVE REDEEM CODES</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for code, info in active.items():
                                    txt += f"• <tg-spoiler>{code}</tg-spoiler> — <b>{info['amount']:,}</b> Credits — 🟢 ACTIVE\n"
                                send_msg(chat_id, txt)
                        elif data == "freekeys":
                            answer_cb(cb_id); fks = load_free_keys()
                            active = [k for k, v in fks.items() if not v.get("used")]
                            if not active: send_msg(chat_id, "🎁 No active free keys.")
                            else:
                                txt = "🎁 <b>ACTIVE FREE KEYS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for k in active[:20]: txt += f"• <tg-spoiler>{k}</tg-spoiler> — {fks[k]['amount']:,} Credits\n"
                                send_msg(chat_id, txt)
                        elif data == "genkeys":
                            answer_cb(cb_id)
                            amounts = [500, 1000, 2000, 3000, 5000]
                            keys = load_free_keys(); new_keys = []
                            for amt in amounts:
                                k = gen_key(); keys[k] = {"amount": amt, "used": False}; new_keys.append((k, amt))
                            save_free_keys(keys)
                            txt = "🎁 <b>5 FREE KEYS GENERATED (MIXED)</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                            for k, amt in new_keys: txt += f"🔑 <tg-spoiler>{k}</tg-spoiler> — <b>{amt:,}</b> Credits\n"
                            txt += "\n⚠️ Members must use <code>/redeem KEY</code>."
                            send_msg(chat_id, txt)
                        elif data == "ref_toggle":
                            answer_cb(cb_id); rs = load_ref_state(); rs["on"] = not rs.get("on", True); save_ref_state(rs)
                            status = "ON ✅" if rs["on"] else "OFF ❌"
                            edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                            send_msg(chat_id, f"🤝 Referral system is now <b>{status}</b>.")
                        elif data == "broadcast":
                            answer_cb(cb_id); s = load_admin_state(); s["await_broadcast"] = True; save_admin_state(s)
                            send_msg(chat_id, "📢 <b>BROADCAST</b>\nSend the message. Type /cancel to cancel.")
                        elif data == "maint":
                            answer_cb(cb_id); m = load_maint(); new_st = not m.get("on", False); m["on"] = new_st; save_maint(m)
                            send_msg(chat_id, f"🛠️ Maintenance mode: <b>{'ON 🔧' if new_st else 'OFF ✅'}</b>.")
                        elif data == "givecredit":
                            answer_cb(cb_id); s = load_admin_state(); s["await_give"] = True; save_admin_state(s)
                            send_msg(chat_id, "💳 <b>GIVE CREDITS</b>\nFormat: <code>user_id amount</code>")
                        elif data == "createcode":
                            answer_cb(cb_id); s = load_admin_state(); s["await_code"] = True; save_admin_state(s)
                            send_msg(chat_id, "🎁 <b>CREATE CODE</b>\nFormat: <code>CODE AMOUNT</code>\nExample: <code>AERI-7F3K9P2X 500</code>")
                        elif data == "receipts":
                            answer_cb(cb_id); rl = load_receipt_log()
                            if not rl: send_msg(chat_id, "🧾 No receipts yet.")
                            else:
                                txt = "🧾 <b>RECEIPT LOG</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for item in reversed(rl[-15:]):
                                    ts = time.strftime("%m/%d %H:%M", time.localtime(item["time"]))
                                    txt += f"• <code>{ts}</code> — <code>{item['uid']}</code> — <b>{item['action']}</b> {item.get('meta','')}\n"
                                send_msg(chat_id, txt)
                        elif data == "feedbacklog":
                            answer_cb(cb_id); fl = load_feedback_log(); profiles = load_profiles()
                            if not fl: send_msg(chat_id, "📝 No feedback yet.")
                            else:
                                txt = "📝 <b>FEEDBACK LOG</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for item in reversed(fl[-15:]):
                                    ts = time.strftime("%m/%d %H:%M", time.localtime(item["time"]))
                                    u = item["uid"]; prof = profiles.get(str(u), {})
                                    uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                                    txt += f"• <code>{ts}</code> — {uname} — {'🖼️' if item.get('photo') else '💬'} {item.get('text','')[:60]}\n"
                                send_msg(chat_id, txt)
                        elif data == "banned":
                            answer_cb(cb_id); b = load_banned()
                            if not b: send_msg(chat_id, "🚫 <b>BANNED USERS</b>\n\nNo banned users.")
                            else: edit_msg(chat_id, msg_id, "🚫 <b>BANNED USERS</b>\nSelect to unban:", reply_markup=banned_keyboard(0))
                        elif data.startswith("bpage|"):
                            pg = int(data.split("|")[1]); answer_cb(cb_id)
                            edit_msg(chat_id, msg_id, "🚫 <b>BANNED USERS</b>", reply_markup=banned_keyboard(pg))
                        elif data.startswith("bunban|"):
                            uid = data.split("|")[1]; answer_cb(cb_id, "Unbanned")
                            unban_user(uid)
                            send_msg(chat_id, f"✅ Unbanned <code>{uid}</code>.")
                            edit_msg(chat_id, msg_id, "🚫 <b>BANNED USERS</b>", reply_markup=banned_keyboard(0))
                        elif data.startswith("binfo|"):
                            uid = data.split("|")[1]; answer_cb(cb_id)
                            prof = get_profile(uid)
                            uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
                            send_msg(chat_id, f"🚫 <b>BANNED USER</b>\n🆔 <code>{uid}</code>\n🔗 {uname}\n📛 {prof.get('full_name','Unknown')}")
                        elif data == "users":
                            answer_cb(cb_id); edit_msg(chat_id, msg_id, build_users_header(), reply_markup=users_keyboard(0))
                        elif data.startswith("upage|"):
                            pg = int(data.split("|")[1]); answer_cb(cb_id)
                            edit_msg(chat_id, msg_id, build_users_header(), reply_markup=users_keyboard(pg))
                        elif data.startswith("uinfo|"):
                            uid = data.split("|")[1]; answer_cb(cb_id)
                            prof = get_profile(uid); bal = get_credit(uid); sp = get_spent(uid)
                            gc = get_gen_count(uid)
                            uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
                            last_act = fmt_ago(prof.get("last_active", 0))
                            txt = (f"👤 <b>USER INFO</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                   f"🆔 <b>ID:</b> <code>{uid}</code>\n"
                                   f"🔗 <b>Username:</b> {uname}\n"
                                   f"📛 <b>Name:</b> {prof.get('full_name', 'Unknown')}\n"
                                   f"💳 <b>Credits:</b> <code>{bal:,}</code>\n"
                                   f"📄 <b>Lines Available:</b> <code>{bal * LINES_PER_CREDIT:,}</code>\n"
                                   f"💸 <b>Total Spent:</b> <code>{sp:,}</code> Credits\n"
                                   f"📝 <b>Total Generated:</b> <code>{gc:,}</code> lines\n"
                                   f"🕒 <b>Last Active:</b> {last_act}\n"
                                   f"👤 <a href='tg://user?id={uid}'>Open Profile</a>")
                            kb = json.dumps({"inline_keyboard": [[
                                {"text": "➖ Remove Credits", "callback_data": f"uremove|{uid}"},
                                {"text": "⬅️ Back", "callback_data": "users"}
                            ]]})
                            send_msg(chat_id, txt, reply_markup=kb)
                        elif data.startswith("uremove|"):
                            uid = data.split("|")[1]; answer_cb(cb_id, "Credits removed")
                            remove_credit(uid)
                            send_msg(chat_id, f"➖ Removed credits from <code>{uid}</code>.")
                            send_msg(uid, "⚠️ <b>Your credits were removed by Admin.</b>")
                            edit_msg(chat_id, msg_id, build_users_header(), reply_markup=users_keyboard(0))
                        elif data == "back":
                            answer_cb(cb_id); edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                    else:
                        if load_maint().get("on") and data.startswith("user:") and data.split(":")[1] in BUCKETS:
                            answer_cb(cb_id, "Maintenance ON")
                            send_msg(chat_id, "🛠️ Bot is under maintenance. Please try again later.")
                        elif data == "user:stats":
                            answer_cb(cb_id); edit_msg(chat_id, msg_id, build_stats(OUTDIR, "AVAILABLE STOCK", chat_id, show_stock=False), reply_markup=user_keyboard(chat_id))
                        elif data == "user:tutorial":
                            answer_cb(cb_id); send_tutorial(chat_id, chat_id)
                        elif data == "user:topup":
                            answer_cb(cb_id); send_topup(chat_id, chat_id)
                        elif data == "user:leaderboard":
                            answer_cb(cb_id); send_msg(chat_id, build_leaderboard(), reply_markup=user_keyboard(chat_id))
                        elif data == "user:removershop":
                            answer_cb(cb_id)
                            rem = get_remover_files(chat_id)
                            send_msg(chat_id, f"🛒 <b>URL REMOVER SHOP</b>\n━━━━━━━━━━━━━━━━━━━━\n📦 Your clean files: <b>{rem}</b>\n\nSelect a package:", reply_markup=remover_shop_keyboard())
                        elif data.startswith("buypack|"):
                            pack = data.split("|")[1]
                            info = REMOVER_PACKS.get(pack)
                            if not info: answer_cb(cb_id, "Invalid pack"); continue
                            ok, nb = deduct_credit(chat_id, info["credits"])
                            if not ok:
                                answer_cb(cb_id, "Not enough credits")
                                send_msg(chat_id, f"❌ <b>Not enough credits.</b>\nRequired: <b>{info['credits']} Credits</b>\nBalance: <code>{nb:,}</code>")
                                continue
                            add_remover_files(chat_id, info["files"])
                            log_purchase(chat_id, f"{info['files']} Clean Files", info["credits"])
                            log_history(chat_id, f"Bought {info['files']} Clean Files (-{info['credits']} Credits)")
                            answer_cb(cb_id, "Purchased!")
                            send_msg(chat_id, f"✅ <b>PURCHASED!</b>\n📦 +{info['files']} Clean Files\n💰 Remaining Credits: <code>{nb:,}</code>\n🧹 Total Clean Files: <b>{get_remover_files(chat_id)}</b>")
                        elif data == "user:urlremover":
                            answer_cb(cb_id)
                            rem = get_remover_files(chat_id)
                            fs = load_feedback_state(); fs[str(chat_id)] = "urlremover"; save_feedback_state(fs)
                            send_msg(chat_id, f"🧹 <b>URL & DUP REMOVER</b>\n\n📦 Clean files: <b>{rem}</b>\nSend your <code>.txt</code> or <code>.zip</code> file (up to 200MB).\nType /cancel to cancel.")
                        elif data == "user:purchases":
                            answer_cb(cb_id)
                            p = load_purchases().get(str(chat_id), [])
                            if not p: send_msg(chat_id, "🧾 No purchases yet.")
                            else:
                                txt = "🧾 <b>YOUR PURCHASES</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for it in reversed(p[-10:]):
                                    ts = time.strftime("%m/%d %H:%M", time.localtime(it["time"]))
                                    txt += f"• <code>{ts}</code> — {it['item']} (-{it['credits']} Credits)\n"
                                send_msg(chat_id, txt)
                        elif data == "user:history":
                            answer_cb(cb_id); h = load_history().get(str(chat_id), [])
                            if not h: send_msg(chat_id, "📜 No history yet.")
                            else:
                                txt = "📜 <b>YOUR RECENT HISTORY</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for item in reversed(h[-10:]):
                                    ts = time.strftime("%m/%d %H:%M", time.localtime(item["time"]))
                                    txt += f"• <code>{ts}</code> — {item['action']}\n"
                                send_msg(chat_id, txt)
                        elif data == "user:ref":
                            answer_cb(cb_id)
                            if not load_ref_state().get("on", True): send_msg(chat_id, "⚠️ Referral program is currently disabled.")
                            else:
                                refs = load_refs()
                                ref_count = sum(1 for u, r in refs.items() if str(r) == str(chat_id))
                                ref_link = f"https://t.me/{BOT_USERNAME}?start=ref{chat_id}"
                                txt = ("🤝 <b>REFER &amp; EARN</b>\n"
                                       "━━━━━━━━━━━━━━━━━━━━\n"
                                       f"👥 Your Referrals: <b>{ref_count}</b>\n"
                                       f"🎁 Bonus per referral: <b>+{REF_BONUS} Credits</b>\n\n"
                                       "<b>Milestone Rewards:</b>\n"
                                       "• 5 referrals = +2,000 Credits\n"
                                       "• 10 referrals = +5,000 Credits\n"
                                       "• 50 referrals = +20,000 Credits\n\n"
                                       f"🔗 <code>{ref_link}</code>")
                                send_msg(chat_id, txt)
                        elif data == "user:redeem":
                            answer_cb(cb_id); send_redeem_tutorial(chat_id)
                        elif data == "user:feedback":
                            answer_cb(cb_id); set_await_feedback(chat_id, True)
                            kb = json.dumps({"inline_keyboard": [[{"text": "❌ Cancel Feedback", "callback_data": "user:cancelfeedback"}]]})
                            send_msg(chat_id, "📝 <b>SEND FEEDBACK</b>\n━━━━━━━━━━━━━━━━━━━━\n\nType your feedback or send a screenshot (e.g. account/loot issue).\n⚠️ <b>Do not send top-up receipts here.</b>", reply_markup=kb)
                        elif data == "user:cancelfeedback":
                            answer_cb(cb_id, "Cancelled")
                            s = load_feedback_state(); s.pop(str(chat_id), None); save_feedback_state(s)
                            edit_msg(chat_id, msg_id, "❌ Feedback cancelled.", reply_markup=user_keyboard(chat_id))
                        elif data.startswith("user:"):
                            b = data.split(":", 1)[1]
                            if bucket_stock(b) == 0:
                                answer_cb(cb_id, f"{b} out of stock")
                                send_msg(chat_id, f"📭 <code>{b}.txt</code> is out of stock.")
                                continue
                            answer_cb(cb_id, f"Choose amount for {b}...")
                            edit_msg(chat_id, msg_id,
                                f"📦 <b>GENERATE {BUCKET_ICONS.get(b,'📄')} {b.upper()}</b>\n━━━━━━━━━━━━━━━━━━━━\n\nSelect lines:\n💎 Rate: <b>{get_rate(b)} Lines = 1 Credit</b>",
                                reply_markup=amount_keyboard(b))
                        elif data.startswith("gen|"):
                            parts = data.split("|"); bucket = parts[1]; lines = int(parts[2])
                            rate = get_rate(bucket); cost = (lines + rate - 1) // rate; bal = get_credit(chat_id)
                            answer_cb(cb_id, f"{lines:,} lines = {cost:,} Credits")
                            confirm_kb = json.dumps({"inline_keyboard": [[
                                {"text": f"✅ Confirm ({cost:,} Credits)", "callback_data": f"confirm|{bucket}|{lines}"},
                                {"text": "❌ Cancel", "callback_data": "user:stats"}]]})
                            edit_msg(chat_id, msg_id,
                                "📦 <b>CONFIRM GENERATE</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
                                f"📂 Bucket: {BUCKET_ICONS.get(bucket,'📄')} {bucket}.txt\n"
                                f"📄 Lines: <code>{lines:,}</code>\n"
                                f"💳 Cost: <code>{cost:,}</code> Credits\n"
                                f"💰 Balance: <code>{bal:,}</code> Credits\n\nTap Confirm to proceed.",
                                reply_markup=confirm_kb)
                        elif data.startswith("confirm|"):
                            parts = data.split("|"); bucket = parts[1]; lines = int(parts[2])
                            ok_cd, wait = check_cooldown(chat_id)
                            if not ok_cd:
                                answer_cb(cb_id, f"Cooldown {wait}s")
                                edit_msg(chat_id, msg_id, f"⏳ <b>Cooldown!</b> Please wait <b>{wait}s</b> before generating again.", reply_markup=user_keyboard(chat_id))
                                continue
                            answer_cb(cb_id, f"Generating {bucket}...")
                            p = OUTDIR / f"{bucket}.txt"
                            if p.exists() and p.stat().st_size > 0:
                                chunk_and_send(chat_id, p, bucket, lines, cost_credits=True, user_id=chat_id)
                            else: send_msg(chat_id, f"❌ <b>Out of stock.</b> <code>{bucket}.txt</code> is empty.")
                        elif data.startswith("custom|"):
                            bucket = data.split("|")[1]
                            answer_cb(cb_id, "Type /get <bucket> <lines>")
                            send_msg(chat_id, f"✏️ Custom amount:\n<code>/get {bucket} 2500</code>\nYou can enter ANY amount if you have credits & stock.")
                    continue

                # === MESSAGES ===
                msg = upd.get("message") or upd.get("edited_message")
                if not msg: continue
                chat_id = msg["chat"]["id"]; user_info = msg.get("from", {})
                if user_info: update_profile(user_info)
                message_id = msg.get("message_id"); is_admin = (chat_id == ADMIN_ID)
                text = msg.get("text", "").strip()

                if text.startswith("/start ref") and not is_admin:
                    ref_uid = text.replace("/start ref", "").strip()
                    if ref_uid.isdigit() and ref_uid != str(chat_id):
                        if not load_ref_state().get("on", True): send_msg(chat_id, "⚠️ Referral program disabled.")
                        else:
                            refs = load_refs()
                            if str(chat_id) not in refs:
                                refs[str(chat_id)] = ref_uid; save_refs(refs)
                                add_credit(chat_id, REF_BONUS); add_credit(int(ref_uid), REF_BONUS)
                                send_msg(chat_id, f"🎉 Referral bonus! +{REF_BONUS} Credits added.")
                                send_msg(int(ref_uid), f"🤝 Your referral joined! +{REF_BONUS} Credits added.")
                                check_referral_milestone(ref_uid)

                if not is_admin and is_banned(chat_id):
                    send_msg(chat_id, "🚫 <b>You are permanently banned.</b>"); continue

                fb_state = load_feedback_state().get(str(chat_id))
                await_url_remover = (not is_admin and fb_state == "urlremover")
                await_feedback = (not is_admin and fb_state is True)

                if text == "/cancel":
                    s = load_feedback_state()
                    if str(chat_id) in s:
                        s.pop(str(chat_id), None); save_feedback_state(s); send_msg(chat_id, "❌ Cancelled.")
                    set_cancel(chat_id, True); set_lock(chat_id, False)
                    if is_admin:
                        as_ = load_admin_state()
                        for k in ("await_custom_uid", "await_broadcast", "await_code", "await_give"):
                            as_.pop(k, None)
                        save_admin_state(as_)
                    continue

                if is_admin:
                    s = load_admin_state()
                    if s.get("await_custom_uid") and text and not text.startswith("/"):
                        try:
                            amt = int(text.replace(",", ""))
                            uid = s.pop("await_custom_uid"); save_admin_state(s)
                            nb = add_credit(uid, amt)
                            send_msg(chat_id, f"✅ Added custom <b>{amt:,}</b> Credits to <code>{uid}</code>.")
                            send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
                        except Exception: send_msg(chat_id, "❌ Invalid amount.")
                        continue
                    if s.get("await_broadcast") and text:
                        s.pop("await_broadcast", None); save_admin_state(s)
                        c = load_credits(); sent = 0
                        for uid in c.keys(): send_msg(uid, f"📢 <b>ANNOUNCEMENT</b>\n\n{text}"); sent += 1
                        send_msg(chat_id, f"✅ Broadcast sent to <b>{sent}</b> users.")
                        continue
                    if s.get("await_give"):
                        parts = text.split()
                        if len(parts) == 2:
                            try:
                                uid, amt = int(parts[0]), int(parts[1].replace(",", ""))
                                nb = add_credit(uid, amt)
                                s.pop("await_give", None); save_admin_state(s)
                                send_msg(chat_id, f"✅ Added <b>{amt:,}</b> Credits to <code>{uid}</code>.\nBalance: <b>{nb:,}</b>")
                                send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
                            except Exception: send_msg(chat_id, "❌ Invalid format.")
                        else: send_msg(chat_id, "❌ Use: <code>user_id amount</code>")
                        continue
                    if s.get("await_code") and text:
                        parts = text.split()
                        if len(parts) == 2:
                            code = parts[0].upper(); amt = int(parts[1].replace(",", ""))
                            codes = load_codes(); codes[code] = {"amount": amt, "used": False}; save_codes(codes)
                            s.pop("await_code", None); save_admin_state(s)
                            send_msg(chat_id,
                                "✅ <b>CODE CREATED!</b>\n"
                                "━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎟️ Code: <tg-spoiler>{code}</tg-spoiler>\n"
                                f"💳 Credits: <b>{amt:,}</b>\n"
                                "🔒 One-time / Race Redeem\n\n"
                                "⚠️ Members must use <code>/redeem CODE</code>.")
                        else: send_msg(chat_id, "❌ Format: <code>CODE AMOUNT</code>")
                        continue

                if await_feedback:
                    if text:
                        handle_feedback_submission(chat_id, msg, text, is_photo=False); continue
                    if "photo" in msg:
                        handle_feedback_submission(chat_id, msg, msg.get("caption", ""), is_photo=True); continue
                    if "document" in msg:
                        handle_feedback_submission(chat_id, msg, msg.get("caption", "[Document]"), is_photo=True); continue

                if "photo" in msg:
                    file_id = msg["photo"][-1]["file_id"]
                    if is_admin:
                        if download_file(file_id, QR_FILE): send_msg(chat_id, "✅ <b>QR uploaded!</b>")
                        else: send_msg(chat_id, "❌ Failed to save QR.")
                    else:
                        send_msg(chat_id, "⏳ <b>Sending receipt to admin...</b>")
                        tmp = Path(f"receipt_{chat_id}_{int(time.time())}.jpg")
                        if download_file(file_id, tmp):
                            prof = get_profile(chat_id)
                            uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
                            fullname = prof.get("full_name", "Unknown")
                            cap_text = msg.get("caption", "")
                            mobile = extract_mobile(cap_text) or "N/A"
                            refno = extract_ref(cap_text) or "N/A"
                            caption = (
                                "🧾 <b>NEW TOP-UP RECEIPT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                f"👤 <b>Name:</b> {fullname}\n"
                                f"🔗 <b>Username:</b> {uname}\n"
                                f"🆔 <b>ID:</b> <code>{chat_id}</code>\n"
                                f"👤 <b>Profile:</b> <a href='tg://user?id={chat_id}'>Click Here</a>\n"
                                f"📱 <b>Mobile:</b> <code>{mobile}</code>\n"
                                f"🧾 <b>Ref No.:</b> <code>{refno}</code>\n"
                                "━━━━━━━━━━━━━━━━━━━━\nApprove or reject:"
                            )
                            try:
                                with open(tmp, "rb") as f:
                                    requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": caption, "parse_mode": "HTML", "reply_markup": receipt_keyboard(chat_id)}, files={"photo": f}, timeout=60)
                            except Exception: pass
                            tmp.unlink(missing_ok=True)
                            p = load_pending(); p[str(chat_id)] = int(time.time()); save_pending(p)
                            send_msg(chat_id, "✅ Receipt sent to admin. Wait for approval.")
                        else: send_msg(chat_id, "❌ Failed to process receipt.")
                    continue

                if "document" in msg:
                    doc = msg["document"]; fname = doc.get("file_name", "upload.txt"); fsize = doc.get("file_size", 0)
                    fid = doc.get("file_id", "")
                    if fid and is_processed(fid): continue
                    if is_locked(chat_id): send_msg(chat_id, "⏳ Still processing previous file. Please wait..."); continue
                    if await_url_remover:
                        if fsize > MAX_REMOVER_SIZE: send_msg(chat_id, "❌ File too large. Max 200MB."); continue
                        set_lock(chat_id, True); set_cancel(chat_id, False)
                        send_msg(chat_id, f"⏳ <b>Downloading</b> <code>{fname}</code> ({fsize/(1024*1024):.2f} MB)...", reply_markup=cancel_processing_keyboard(chat_id))
                        tmp = Path(f"urlrem_{chat_id}_{int(time.time())}_{fname}")
                        if not download_file(fid, tmp):
                            send_msg(chat_id, "❌ Download failed."); set_lock(chat_id, False); continue
                        mark_processed(fid)
                        s = load_feedback_state(); s.pop(str(chat_id), None); save_feedback_state(s)
                        do_url_remover(chat_id, tmp, is_admin=False, user_id=chat_id)
                        tmp.unlink(missing_ok=True); set_lock(chat_id, False)
                        if message_id: delete_msg(chat_id, message_id)
                        continue
                    if not is_admin:
                        send_msg(chat_id, "⚠️ <b>GEN ONLY</b>\nUploads disabled for members."); continue
                    if fsize > 20 * 1024 * 1024: send_msg(chat_id, "❌ Max 20MB via Telegram Bot API."); continue
                    ok_rl, wait_rl = check_rate_limit(chat_id)
                    if not ok_rl:
                        send_msg(chat_id, f"⏳ <b>Rate limit reached.</b>\nMax {RATE_LIMIT_MAX} files per minute.\nPlease wait <b>{wait_rl}s</b>."); continue
                    set_lock(chat_id, True); set_cancel(chat_id, False)
                    before_stock = {b: bucket_stock(b) for b in BUCKETS}
                    proc_msg = (
                        "⚙️ <b>PROCESSING FILE</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        f"📄 <b>File:</b> <code>{fname}</code>\n"
                        f"📦 <b>Size:</b> {fsize/(1024*1024):.2f} MB\n"
                        "━━━━━━━━━━━━━━━━━━━━\n"
                        "🧹 URL Remover\n♻️ Deduplication\n📂 Classification\n⏳ Please wait..."
                    )
                    send_msg(chat_id, proc_msg, reply_markup=cancel_processing_keyboard(chat_id))
                    tmp = Path(f"upload_{int(time.time())}_{fname}")
                    if not download_file(fid, tmp):
                        send_msg(chat_id, "❌ Download failed."); set_lock(chat_id, False); continue
                    mark_processed(fid)
                    n, d = process_file(tmp, OUTDIR, SEEN_ADMIN, cancel_uid=chat_id)
                    set_lock(chat_id, False)
                    if is_cancelled(chat_id):
                        set_cancel(chat_id, False)
                        send_msg(chat_id, "❌ Processing cancelled. File discarded.")
                        try: tmp.unlink()
                        except Exception: pass
                        continue
                    after_stock = {b: bucket_stock(b) for b in BUCKETS}
                    added_map = {}
                    summary = f"✅ <b>PROCESSING COMPLETE!</b>\n━━━━━━━━━━━━━━━━━━━━\n🆕 New unique: {n:,}\n♻️ Duplicates: {d:,}\n━━━━━━━━━━━━━━━━━━━━\n"
                    for b in BUCKETS:
                        c = after_stock[b]; diff = c - before_stock[b]
                        if diff > 0:
                            added_map[b] = diff; log_stock_trend(b, c, added=diff); set_last_update(b)
                        if c > 0: summary += f"{BUCKET_ICONS.get(b,'📄')} <code>{b}.txt</code>: <b>{c:,}</b>\n"
                    send_msg(chat_id, summary, reply_markup=admin_keyboard())
                    if added_map:
                        c = load_credits()
                        bc = "📢 <b>NEW STOCK ADDED!</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for b, diff in added_map.items(): bc += f"{BUCKET_ICONS[b]} {b.capitalize()}: <b>+{diff:,}</b> lines\n"
                        bc += "🛒 Available now! Tap /start to generate."
                        for uid in c.keys(): send_msg(uid, bc)
                        if CHANNEL_ID: send_msg(CHANNEL_ID, bc)
                    try: tmp.unlink()
                    except Exception: pass
                    if message_id: delete_msg(chat_id, message_id)
                    continue

                if not text: continue

                # Admin commands
                if is_admin and text.startswith("/givecredit"):
                    parts = text.split()
                    if len(parts) >= 3:
                        try:
                            uid, amt = int(parts[1]), int(parts[2].replace(",", ""))
                            nb = add_credit(uid, amt)
                            send_msg(chat_id, f"✅ Added <b>{amt:,}</b> Credits to <code>{uid}</code>.")
                            send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
                        except Exception: send_msg(chat_id, "❌ Invalid.")
                    continue
                if is_admin and text.startswith("/setcredit"):
                    parts = text.split()
                    if len(parts) >= 3:
                        try:
                            uid, amt = int(parts[1]), int(parts[2].replace(",", ""))
                            c = load_credits(); c[str(uid)] = amt; save_credits(c)
                            send_msg(chat_id, f"✅ Set credits of <code>{uid}</code> to <b>{amt:,}</b>.")
                        except Exception: send_msg(chat_id, "❌ Invalid.")
                    continue
                if is_admin and text.startswith("/removecredit"):
                    parts = text.split()
                    if len(parts) >= 2:
                        try:
                            uid = int(parts[1]); remove_credit(uid)
                            send_msg(chat_id, f"➖ Removed credits from <code>{uid}</code>.")
                            send_msg(uid, "⚠️ <b>Your credits were removed by Admin.</b>")
                        except Exception: send_msg(chat_id, "❌ Invalid ID.")
                    continue
                if is_admin and text.startswith("/ban"):
                    parts = text.split()
                    if len(parts) >= 2:
                        try: ban_user(int(parts[1])); send_msg(chat_id, f"🚫 Banned <code>{parts[1]}</code>.")
                        except Exception: send_msg(chat_id, "❌ Invalid ID.")
                    continue
                if is_admin and text.startswith("/unban"):
                    parts = text.split()
                    if len(parts) >= 2:
                        try: send_msg(chat_id, f"✅ Unbanned <code>{parts[1]}</code>." if unban_user(int(parts[1])) else "Not banned.")
                        except Exception: send_msg(chat_id, "❌ Invalid ID.")
                    continue
                if is_admin and text == "/banned":
                    b = load_banned()
                    if not b: send_msg(chat_id, "🚫 <b>BANNED USERS</b>\n\nNo banned users.")
                    else: send_msg(chat_id, "🚫 <b>BANNED USERS</b>\nSelect to unban:", reply_markup=banned_keyboard(0))
                    continue
                if is_admin and text == "/top":
                    send_msg(chat_id, build_top_list(), reply_markup=admin_keyboard())
                    continue
                if is_admin and text.startswith("/broadcast "):
                    bmsg = text.split(" ", 1)[1]; c = load_credits(); sent = 0
                    for uid in c.keys(): send_msg(uid, f"📢 <b>ANNOUNCEMENT</b>\n\n{bmsg}"); sent += 1
                    send_msg(chat_id, f"✅ Broadcast sent to {sent} users.")
                    continue
                if is_admin and text.startswith("/maintenance"):
                    parts = text.split()
                    if len(parts) >= 2:
                        m = load_maint(); m["on"] = (parts[1].lower() == "on"); save_maint(m)
                        send_msg(chat_id, f"🛠️ Maintenance: <b>{'ON' if m['on'] else 'OFF'}</b>")
                    continue
                if is_admin and text.startswith("/referral"):
                    parts = text.split()
                    if len(parts) >= 2:
                        rs = load_ref_state(); rs["on"] = (parts[1].lower() == "on"); save_ref_state(rs)
                        send_msg(chat_id, f"🤝 Referral: <b>{'ON ✅' if rs['on'] else 'OFF ❌'}</b>", reply_markup=admin_keyboard())
                    else: send_msg(chat_id, "Usage: <code>/referral on|off</code>")
                    continue
                if is_admin and text.startswith("/createcode "):
                    parts = text.split()
                    if len(parts) >= 3:
                        code = parts[1].upper(); amt = int(parts[2].replace(",", ""))
                        codes = load_codes(); codes[code] = {"amount": amt, "used": False}; save_codes(codes)
                        send_msg(chat_id, "✅ <b>CODE CREATED!</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                           f"🎟️ Code: <tg-spoiler>{code}</tg-spoiler>\n"
                                           f"💳 Credits: <b>{amt:,}</b>\n🔒 One-time / Race Redeem\n\n"
                                           "⚠️ Members must use <code>/redeem CODE</code>.")
                    continue
                if is_admin and text == "/codes":
                    codes = load_codes()
                    active = {k: v for k, v in codes.items() if not v.get("used")}
                    if not active: send_msg(chat_id, "🎟️ <b>ACTIVE REDEEM CODES</b>\n━━━━━━━━━━━━━━━━━━━━\nNo active codes.")
                    else:
                        txt = "🎟️ <b>ACTIVE REDEEM CODES</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for code, info in active.items():
                            txt += f"• <tg-spoiler>{code}</tg-spoiler> — <b>{info['amount']:,}</b> Credits — 🟢 ACTIVE\n"
                        send_msg(chat_id, txt)
                    continue
                if is_admin and text == "/genmultikeys":
                    amounts = [500, 1000, 2000, 3000, 5000]
                    keys = load_free_keys(); new_keys = []
                    for amt in amounts:
                        k = gen_key(); keys[k] = {"amount": amt, "used": False}; new_keys.append((k, amt))
                    save_free_keys(keys)
                    txt = "🎁 <b>5 FREE KEYS GENERATED (MIXED)</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                    for k, amt in new_keys: txt += f"🔑 <tg-spoiler>{k}</tg-spoiler> — <b>{amt:,}</b> Credits\n"
                    txt += "\n⚠️ Members must use <code>/redeem KEY</code>."
                    send_msg(chat_id, txt)
                    continue
                if is_admin and text == "/freekeys":
                    fks = load_free_keys(); active = [k for k, v in fks.items() if not v.get("used")]
                    if not active: send_msg(chat_id, "🎁 No active free keys.")
                    else:
                        txt = "🎁 <b>ACTIVE FREE KEYS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for k in active[:20]: txt += f"• <tg-spoiler>{k}</tg-spoiler> — {fks[k]['amount']:,} Credits\n"
                        send_msg(chat_id, txt)
                    continue
                if is_admin and text == "/freekeyhistory":
                    fks = load_free_keys(); profiles = load_profiles()
                    used = [(k, v) for k, v in fks.items() if v.get("used")]
                    if not used: send_msg(chat_id, "🎁 No free keys redeemed yet.")
                    else:
                        txt = "🎁 <b>FREE KEY HISTORY</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for k, v in used[-20:]:
                            u = v.get("used_by", "?")
                            prof = profiles.get(str(u), {})
                            uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                            txt += f"• <tg-spoiler>{k}</tg-spoiler> — {uname} (<code>{u}</code>) — {v['amount']:,} Credits\n"
                        send_msg(chat_id, txt)
                    continue
                if is_admin and text == "/feedbacklog":
                    fl = load_feedback_log(); profiles = load_profiles()
                    if not fl: send_msg(chat_id, "📝 No feedback yet.")
                    else:
                        txt = "📝 <b>FEEDBACK LOG</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for item in reversed(fl[-15:]):
                            ts = time.strftime("%m/%d %H:%M", time.localtime(item["time"]))
                            u = item["uid"]; prof = profiles.get(str(u), {})
                            uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                            txt += f"• <code>{ts}</code> — {uname} — {'🖼️' if item.get('photo') else '💬'} {item.get('text','')[:60]}\n"
                        send_msg(chat_id, txt)
                    continue
                if is_admin and text.startswith("/testget"):
                    parts = text.split()
                    if len(parts) >= 3:
                        bucket, lines = parts[1].lower(), int(parts[2])
                        p = OUTDIR / f"{bucket}.txt"
                        if p.exists(): chunk_and_send(chat_id, p, bucket, lines, cost_credits=False)
                        else: send_msg(chat_id, "❌ Not found.")
                    continue
                if is_admin and text.startswith("/reply "):
                    parts = text.split(" ", 2)
                    if len(parts) >= 3:
                        try:
                            uid = int(parts[1]); msg_r = parts[2]
                            send_msg(uid, f"📩 <b>ADMIN REPLY</b>\n\n{msg_r}")
                            send_msg(chat_id, f"✅ Reply sent to <code>{uid}</code>.")
                        except Exception: send_msg(chat_id, "❌ Invalid format.")
                    continue
                if is_admin and text.startswith("/createpromo"):
                    parts = text.split()
                    if len(parts) >= 3:
                        code = parts[1].upper(); pct = int(parts[2].replace("%", ""))
                        promos = load_promos(); promos[code] = {"percent": pct}; save_promos(promos)
                        send_msg(chat_id, f"🎟️ Promo <code>{code}</code> created ({pct}% off URL Remover).")
                    continue

                # General commands
                if text in ("/start", "/menu"):
                    send_admin_start(chat_id) if is_admin else send_user_start(chat_id, chat_id)
                elif text == "/help": send_help(chat_id, is_admin)
                elif text == "/credits":
                    if is_admin: send_msg(chat_id, "👑 Admin — unlimited.")
                    else: send_msg(chat_id, f"💳 Credits: <code>{get_credit(chat_id):,}</code>\n📄 Lines: <code>{get_credit(chat_id) * LINES_PER_CREDIT:,}</code>")
                elif text == "/topup":
                    if is_admin: send_msg(chat_id, "👑 Admin needs no top-up.")
                    else: send_price_list(chat_id); send_topup(chat_id, chat_id)
                elif text == "/tutorial": send_tutorial(chat_id, chat_id if not is_admin else None)
                elif text == "/leaderboard":
                    send_msg(chat_id, build_leaderboard(), reply_markup=user_keyboard(chat_id) if not is_admin else admin_keyboard())
                elif text == "/urlremover" and not is_admin:
                    rem = get_remover_files(chat_id)
                    fs = load_feedback_state(); fs[str(chat_id)] = "urlremover"; save_feedback_state(fs)
                    send_msg(chat_id, f"🧹 <b>URL & DUP REMOVER</b>\n📦 Clean files: <b>{rem}</b>\nSend your <code>.txt</code> or <code>.zip</code> (up to 200MB).")
                elif text == "/purchases" and not is_admin:
                    p = load_purchases().get(str(chat_id), [])
                    if not p: send_msg(chat_id, "🧾 No purchases yet.")
                    else:
                        txt = "🧾 <b>YOUR PURCHASES</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for it in reversed(p[-10:]):
                            ts = time.strftime("%m/%d %H:%M", time.localtime(it["time"]))
                            txt += f"• <code>{ts}</code> — {it['item']} (-{it['credits']} Credits)\n"
                        send_msg(chat_id, txt)
                elif text == "/ref" and not is_admin:
                    if not load_ref_state().get("on", True): send_msg(chat_id, "⚠️ Referral program disabled.")
                    else:
                        refs = load_refs()
                        ref_count = sum(1 for u, r in refs.items() if str(r) == str(chat_id))
                        ref_link = f"https://t.me/{BOT_USERNAME}?start=ref{chat_id}"
                        send_msg(chat_id, f"🤝 <b>REFER &amp; EARN</b>\n━━━━━━━━━━━━━━━━━━━━\n👥 Your Referrals: <b>{ref_count}</b>\n🎁 Bonus: <b>+{REF_BONUS} Credits</b> per friend\n\nMilestones:\n• 5 referrals = +2,000 Credits\n• 10 referrals = +5,000 Credits\n• 50 referrals = +20,000 Credits\n\n🔗 <code>{ref_link}</code>")
                elif text == "/history" and not is_admin:
                    h = load_history().get(str(chat_id), [])
                    if not h: send_msg(chat_id, "📜 No history yet.")
                    else:
                        txt = "📜 <b>YOUR HISTORY</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for item in reversed(h[-10:]):
                            ts = time.strftime("%m/%d %H:%M", time.localtime(item["time"]))
                            txt += f"• <code>{ts}</code> — {item['action']}\n"
                        send_msg(chat_id, txt)
                elif text.startswith("/redeem") and not is_admin:
                    parts = text.split()
                    if len(parts) < 2: send_redeem_tutorial(chat_id); continue
                    code = parts[1].strip().upper()
                    if code in load_codes():
                        codes = load_codes()
                        if codes[code].get("used"): send_msg(chat_id, "⚠️ <b>Code already redeemed.</b>\nFirst come, first served.")
                        else:
                            amt = codes[code]["amount"]; codes[code]["used"] = True; codes[code]["used_by"] = str(chat_id); save_codes(codes)
                            nb = add_credit(chat_id, amt)
                            send_msg(chat_id, f"🎉 <b>CODE REDEEMED!</b>\n🎟️ Code: <tg-spoiler>{code}</tg-spoiler>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
                            notify_admin_redeem(chat_id, code, amt, is_free_key=False)
                    elif code in load_free_keys():
                        fks = load_free_keys()
                        if fks[code].get("used"): send_msg(chat_id, "⚠️ <b>Free key already redeemed.</b>")
                        else:
                            amt = fks[code]["amount"]; fks[code]["used"] = True; fks[code]["used_by"] = str(chat_id); save_free_keys(fks)
                            nb = add_credit(chat_id, amt)
                            send_msg(chat_id, f"🎁 <b>FREE KEY REDEEMED!</b>\n🔑 Key: <tg-spoiler>{code}</tg-spoiler>\n💳 +{amt:,} Credits\n💰 Balance: <code>{nb:,}</code>")
                            notify_admin_redeem(chat_id, code, amt, is_free_key=True)
                    else:
                        send_msg(chat_id, "❌ Invalid code or key.\nUse <code>/redeem CODE</code>.")
                elif text == "/feedback":
                    if is_admin: send_msg(chat_id, "You are admin.")
                    else:
                        set_await_feedback(chat_id, True)
                        kb = json.dumps({"inline_keyboard": [[{"text": "❌ Cancel Feedback", "callback_data": "user:cancelfeedback"}]]})
                        send_msg(chat_id, "📝 <b>SEND FEEDBACK</b>\n━━━━━━━━━━━━━━━━━━━━\n\nType your feedback or send a screenshot (e.g. account/loot issue).\n⚠️ <b>Do not send top-up receipts here.</b>", reply_markup=kb)
                elif text in ("/stats", "/list"):
                    send_msg(chat_id, build_stats(OUTDIR, "ADMIN STATS" if is_admin else "AVAILABLE STOCK", None if is_admin else chat_id), reply_markup=admin_keyboard() if is_admin else user_keyboard(chat_id))
                elif text == "/mystats":
                    send_msg(chat_id, build_stats(OUTDIR, "AVAILABLE STOCK", chat_id, show_stock=False), reply_markup=user_keyboard(chat_id))
                elif text.startswith("/get"):
                    if not is_admin and load_maint().get("on"): send_msg(chat_id, "🛠️ Under maintenance."); continue
                    parts = text.split()
                    if len(parts) < 2: send_msg(chat_id, "📌 Usage: <code>/get gmail 50000 [rand] [unique] [filter:word]</code>"); continue
                    bucket = parts[1].lower()
                    lines = DEFAULT_CHUNK_LINES; rand = False; unique = False; kw = None
                    for p in parts[2:]:
                        if p.isdigit(): lines = max(1, int(p.replace(",", "")))
                        elif p.lower() == "rand": rand = True
                        elif p.lower() == "unique": unique = True
                        elif p.lower().startswith("filter:"): kw = p.split(":", 1)[1]
                    p = OUTDIR / f"{bucket}.txt"
                    if p.exists() and p.stat().st_size > 0:
                        chunk_and_send(chat_id, p, bucket, lines, cost_credits=not is_admin, user_id=None if is_admin else chat_id, rand=rand, unique=unique, keyword=kw)
                    else: send_msg(chat_id, f"❌ <code>{bucket}.txt</code> not found.")
                else:
                    if not is_admin and (text.upper() in load_codes() or text.upper() in load_free_keys()):
                        send_msg(chat_id, "❌ <b>Invalid command.</b>\nUse <code>/redeem CODE</code> to claim.\nExample: <code>/redeem AERI-7F3K9P2X</code>")
                    else:
                        send_msg(chat_id, "❓ Unknown command. Try /start or /help.")
        except Exception as e:
            print("Error:", e, flush=True); time.sleep(3)
        time.sleep(1)

if __name__ == "__main__":
    main()