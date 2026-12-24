import time
import zipfile
import tempfile
from pathlib import Path
from config import *

def load_seen(seen_file: Path):
    if not seen_file.exists():
        return set()
    with open(seen_file, "r", errors="replace") as f:
        return set(l.rstrip("\n") for l in f)

def save_seen(seen_file: Path, line):
    with open(seen_file, "a", errors="replace") as f:
        f.write(line + "\n")

def is_clean_text(line):
    if not line or len(line) < 3:
        return False
    if ":" not in line:
        return False
    bad = sum(1 for c in line if ord(c) < 32 or (ord(c) > 126 and c not in "ñÑáéíóúÁÉÍÓÚ"))
    if bad / len(line) > 0.3:
        return False
    return True

def classify(line):
    low = line.lower()
    if line.endswith(":*none*"):
        return None
    if "@gmail.com" in low:
        return "gmail"
    if "@yahoo." in low:
        return "yahoo"
    if "@hotmail." in low:
        return "hotmail"
    if re.match(r"^\+?[0-9]{7,15}:", line):
        return "numberpass"
    username = line.split(":", 1)[0].lower()
    if "@" not in username and ("garena" in low):
        return "garena"
    return None

def process_stream(lines_iter, outdir: Path, seen_file: Path):
    seen = load_seen(seen_file)
    new_c = dup_c = 0
    for b in BUCKETS:
        (outdir / f"{b}.txt").touch()
    bucket_files = {b: open(outdir / f"{b}.txt", "a", errors="replace") for b in BUCKETS}
    try:
        for raw in lines_iter:
            line = raw.rstrip("\r\n") if isinstance(raw, str) else raw.decode("utf-8", errors="replace").rstrip("\r\n")
            line = strip_urls(line)
            if not is_clean_text(line):
                continue
            if line in seen:
                dup_c += 1
                continue
            seen.add(line)
            save_seen(seen_file, line)
            b = classify(line)
            if b is None:
                continue
            new_c += 1
            bucket_files[b].write(line + "\n")
    finally:
        for f in bucket_files.values():
            f.close()
    return new_c, dup_c

def process_file(path: Path, outdir: Path, seen_file: Path):
    if zipfile.is_zipfile(path):
        with tempfile.TemporaryDirectory() as tmpd:
            with zipfile.ZipFile(path) as z:
                z.extractall(tmpd)
            tn = td = 0
            for root, _, files in os.walk(tmpd):
                for fn in files:
                    p = Path(root) / fn
                    try:
                        with open(p, "r", errors="replace") as f:
                            n, d = process_stream(f, outdir, seen_file)
                            tn += n
                            td += d
                    except Exception as e:
                        print("skip", p, e, flush=True)
            return tn, td
    else:
        with open(path, "r", errors="replace") as f:
            return process_stream(f, outdir, seen_file)

def admin_keyboard():
    return json.dumps({"inline_keyboard": [
        [{"text": "📊 Stats", "callback_data": "stats"}, {"text": "📁 Buckets", "callback_data": "list"}],
        [{"text": "👥 Users & Credits", "callback_data": "users"}, {"text": "🧹 Clear All", "callback_data": "clear"}],
        [{"text": "🚫 Banned List", "callback_data": "banned"}, {"text": "❓ Help", "callback_data": "help"}],
        [{"text": "📢 Feedback Channel", "url": CHANNEL_URL}]
    ]})

def user_keyboard(user_id):
    return json.dumps({"inline_keyboard": [
        [{"text": "📧 Gmail", "callback_data": "user:gmail"}, {"text": "💌 Yahoo", "callback_data": "user:yahoo"}],
        [{"text": "📨 Hotmail", "callback_data": "user:hotmail"}, {"text": "🎮 Garena", "callback_data": "user:garena"}],
        [{"text": "📱 NumberPass", "callback_data": "user:numberpass"}],
        [{"text": "💳 Top-Up / Prices", "callback_data": "user:topup"}],
        [{"text": "📊 Available Stock", "callback_data": "user:stats"}, {"text": "📖 Tutorial", "callback_data": "user:tutorial"}],
        [{"text": "🗑️ Clear Mine", "callback_data": "user:clear"}],
        [{"text": "📝 Send Feedback", "callback_data": "user:feedback"}],
        [{"text": "📩 Contact Owner / Top-Up", "url": CONTACT_URL}],
        [{"text": "📢 Feedback — Click Here", "url": CHANNEL_URL}]
    ]})

def send_price_list(chat_id):
    text = (
        "💰 <b>PRICE LIST — CREDIT TOP-UP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ Top-Up Credits\n"
        "   • ₱50 = (50,000 credits)\n"
        "   • ₱100 = (100,000 credits)\n"
        "   • Tap 💳 Top-Up / Prices to see QR.\n\n"
        "💎 <b>RATE</b>\n"
        "✅ <b>20 Lines = 1 Credit</b>\n\n"
        "📩 Pindutin ang <b>Contact Owner / Top-Up</b> button sa menu para mag-message."
    )
    send_msg(chat_id, text, reply_markup=user_keyboard(chat_id))

def send_topup(chat_id, user_id):
    caption = (
        "💳 <b>TOP-UP PAYMENT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ Top-Up Credits\n"
        "   • ₱50 = (50,000 credits)\n"
        "   • ₱100 = (100,000 credits)\n"
        "   • Tap 💳 Top-Up / Prices to see QR.\n\n"
        "2️⃣ Scan the QR code and pay.\n"
        "3️⃣ Send the receipt photo here after paying.\n"
        "4️⃣ Wait for admin approval.\n\n"
        "📩 <b>Direct Contact:</b> Pindutin ang button sa baba."
    )
    reply = json.dumps({"inline_keyboard": [[
        {"text": "📩 Message Owner", "url": CONTACT_URL}
    ]]})
    if QR_FILE.exists():
        try:
            with open(QR_FILE, "rb") as f:
                requests.post(f"{API}/sendPhoto", data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML", "reply_markup": reply}, files={"photo": f}, timeout=60)
            return
        except Exception as e:
            print("send_topup qr:", e, flush=True)
    send_msg(chat_id, caption + "\n\n⚠️ <i>Admin hasn't uploaded QR yet. Please contact owner.</i>", reply_markup=reply)

def send_tutorial(chat_id, user_id=None):
    bal = get_credit(user_id) if user_id else 0
    text = (
        "📖 <b>HOW TO USE — TUTORIAL</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ Top-Up Credits\n"
        "   • ₱50 = (50,000 credits)\n"
        "   • ₱100 = (100,000 credits)\n"
        "   • Tap 💳 Top-Up / Prices to see QR.\n\n"
        "2️⃣ <b>Generate Lines</b>\n"
        "   • Tap a bucket button or send:\n"
        "     <code>/get gmail 50000</code>\n"
        "     <code>/get garena 100000</code>\n"
        "   • <b>20 Lines = 1 Credit</b> deducted automatically.\n\n"
        "3️⃣ <b>Need Help?</b>\n"
        "   • Tap 📩 Contact Owner / Top-Up\n"
        f"   • Feedback: {CHANNEL_URL}\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>Your Credits:</b> <code>{bal:,}</code>"
    )
    send_msg(chat_id, text, reply_markup=user_keyboard(user_id) if user_id else None)

def build_stats(outdir: Path, title, user_id=None, show_stock=False):
    lines = [f"📊 <b>{title}</b>", "━━━━━━━━━━━━━━━━━━━━"]
    if user_id is not None:
        lines.append(f"💳 <b>Credits:</b> <code>{get_credit(user_id):,}</code>")
        lines.append("━━━━━━━━━━━━━━━━━━━━")
    total = 0
    any_data = False
    for b in BUCKETS:
        p = outdir / f"{b}.txt"
        c = 0
        if p.exists():
            c = sum(1 for _ in open(p, errors="replace"))
        if show_stock and c == 0:
            g = OUTDIR / f"{b}.txt"
            if g.exists():
                c = sum(1 for _ in open(g, errors="replace"))
        if c > 0:
            any_data = True
            lines.append(f"{BUCKET_ICONS.get(b, '📄')} <code>{b}.txt</code> — <b>{c:,}</b> lines")
            total += c
    if not any_data:
        lines.append("📭 <i>No stock available yet.</i>")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🗂 <b>Total Unique:</b> <code>{total:,}</code>")
    return "\n".join(lines)

def send_admin_start(chat_id):
    send_msg(chat_id,
        "╔══════════════════════╗\n║   🚀 <b>LOG SPLITTER — ADMIN</b>   ║\n╚══════════════════════╝\n\n"
        "👋 <b>Welcome, Admin!</b>\n\n"
        "Commands:\n/setqr — upload QR image\n/addcredit &lt;user_id&gt; &lt;amount&gt;\n/setcredit &lt;user_id&gt; &lt;amount&gt;\n/ban &lt;user_id&gt;\n/unban &lt;user_id&gt;\n/banned — list banned\n/users — list users & credits\n/stats — global stats\n/clear — wipe all\n\n"
        "Send a photo to set QR code, or send a .txt/.zip file to classify.",
        reply_markup=admin_keyboard()
    )

def send_user_start(chat_id, user_id):
    bal = get_credit(user_id)
    if str(user_id) not in load_tutorial_done():
        mark_tutorial_done(user_id)
        send_tutorial(chat_id, user_id)
        return
    send_msg(chat_id,
        "╔══════════════════════╗\n║   🎮 <b>LOG GENERATOR — USER</b>   ║\n╚══════════════════════╝\n\n"
        "👋 <b>Welcome!</b>\n\n"
        f"💳 <b>Credits:</b> <code>{bal:,}</code>\n\n"
        "📦 Tap a bucket button or use <code>/get gmail 50000</code>.\n"
        "Need help? Tap <b>📖 Tutorial</b>.",
        reply_markup=user_keyboard(user_id)
    )

def send_help(chat_id, is_admin=False):
    if is_admin:
        text = (
            "❓ <b>ADMIN COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/setqr — upload payment QR\n/addcredit &lt;user_id&gt; &lt;amount&gt;\n/setcredit &lt;user_id&gt; &lt;amount&gt;\n"
            "/ban &lt;user_id&gt; — permanent ban\n/unban &lt;user_id&gt;\n/banned — list banned users\n"
            "/users — list users & credits\n/stats — global stats\n/get &lt;bucket&gt; [lines]\n/split &lt;bucket&gt; [lines]\n/clear — wipe all\n"
        )
    else:
        text = (
            "❓ <b>USER COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/start — open panel\n/credits — check credits\n/topup — show QR & prices\n"
            "/tutorial — guide\n/mystats — available stock\n"
            "/get &lt;bucket&gt; &lt;lines&gt; — generate lines (20 lines = 1 credit)\n"
            "/feedback — send feedback\n/clearmine — clear personal buckets\n"
        )
    send_msg(chat_id, text, reply_markup=admin_keyboard() if is_admin else user_keyboard(chat_id))

def handle_admin_clear(chat_id):
    for b in BUCKETS:
        p = OUTDIR / f"{b}.txt"
        if p.exists():
            p.unlink()
    if SEEN_ADMIN.exists():
        SEEN_ADMIN.unlink()
    for p in PARTS_DIR.glob("*.txt"):
        p.unlink()
    send_msg(chat_id, "🧹 <b>Admin outputs cleared!</b>")

def handle_user_clear(chat_id):
    udir = USERDIR / str(chat_id)
    if udir.exists():
        for p in udir.glob("*.txt"):
            p.unlink()
    seen = USERDIR / f".seen_{chat_id}.txt"
    if seen.exists():
        seen.unlink()
    send_msg(chat_id, "🧹 <b>Your personal buckets cleared!</b>")

def chunk_and_send(chat_id, p: Path, name: str, chunk_lines: int, delete_original: bool, cost_credits=False, user_id=None):
    total_lines = sum(1 for _ in open(p, errors="replace"))
    icon = BUCKET_ICONS.get(name, "📄")
    if total_lines == 0:
        send_msg(chat_id, f"❌ <code>{name}.txt</code> is empty.")
        return
    send_lines = min(chunk_lines, total_lines)
    if cost_credits and user_id is not None:
        cost = (send_lines + CREDITS_PER_LINE - 1) // CREDITS_PER_LINE
        bal = get_credit(user_id)
        if bal < cost:
            send_msg(chat_id, f"❌ <b>Not enough credits.</b>\nRequested: <code>{send_lines:,}</code> lines\nCost: <b>{cost:,}</b> credits (20 lines = 1 credit)\nBalance: <b>{bal:,}</b>\nUse /topup.")
            return
        ok, new_bal = deduct_credit(user_id, cost)
        if not ok:
            return
        send_msg(chat_id, f"💳 <b>Deducted:</b> <b>{cost:,}</b> credits\n💰 <b>Remaining:</b> <code>{new_bal:,}</code>")
    send_msg(chat_id, f"📦 <b>Preparing {icon} {name}.txt</b>\n📄 Lines: <b>{send_lines:,}</b>")
    for old in PARTS_DIR.glob(f"*{name}_{chat_id}_part*.txt"):
        old.unlink()
    part_num = 1
    part_lines = []
    parts_sent = total_sent = lines_read = 0
    def flush(lines, pnum):
        nonlocal parts_sent, total_sent
        part_path = PARTS_DIR / f"{name}_{chat_id}_part{pnum:02d}.txt"
        with open(part_path, "w", errors="replace") as pf:
            pf.writelines(lines)
        c = len(lines)
        send_doc(chat_id, part_path, f"{icon} <b>{name}_part{pnum:02d}.txt</b>\n📄 {c:,} lines")
        part_path.unlink()
        parts_sent += 1
        total_sent += c
    with open(p, "r", errors="replace") as f:
        for line in f:
            if lines_read >= send_lines:
                break
            part_lines.append(line)
            lines_read += 1
            if len(part_lines) >= DEFAULT_CHUNK_LINES:
                flush(part_lines, part_num)
                part_num += 1
                part_lines = []
        if part_lines:
            flush(part_lines, part_num)
    if delete_original:
        p.unlink()
    send_msg(chat_id, f"✅ <b>Done!</b>\n📦 Parts: <b>{parts_sent}</b>\n📝 Total sent: <b>{total_sent:,}</b>")

def parse_bucket_args(text):
    parts = text.split()
    if len(parts) < 2:
        return None, None
    bucket = parts[1].strip().lower()
    lines = DEFAULT_CHUNK_LINES
    if len(parts) >= 3:
        try:
            lines = int(parts[2].replace(",", ""))
            if lines <= 0:
                lines = DEFAULT_CHUNK_LINES
        except ValueError:
            lines = DEFAULT_CHUNK_LINES
    return bucket, lines

def receipt_keyboard(user_id):
    return json.dumps({"inline_keyboard": [
        [{"text": "✅ Approve 50k", "callback_data": f"receipt|ok|{user_id}|50000"},
         {"text": "✅ Approve 100k", "callback_data": f"receipt|ok|{user_id}|100000"}],
        [{"text": "❌ Reject", "callback_data": f"receipt|no|{user_id}|0"},
         {"text": "🚫 Fake Receipt (Ban)", "callback_data": f"receipt|ban|{user_id}|0"}]
    ]})

def main():
    print("🤖 Bot started. Admin:", ADMIN_ID, flush=True)
    offset = 0
    while True:
        try:
            r = requests.get(f"{API}/getUpdates", params={"offset": offset, "timeout": 30}, timeout=40).json()
            for upd in r.get("result", []):
                offset = upd["update_id"] + 1
                if "callback_query" in upd:
                    cb = upd["callback_query"]
                    cb_id = cb["id"]
                    chat_id = cb["message"]["chat"]["id"]
                    msg_id = cb["message"]["message_id"]
                    data = cb.get("data", "")
                    is_admin = (chat_id == ADMIN_ID)
                    if data.startswith("receipt|") and is_admin:
                        parts = data.split("|")
                        action, target_uid, lines = parts[1], int(parts[2]), int(parts[3])
                        if action == "ok":
                            credits = lines
                            new_bal = add_credit(target_uid, credits)
                            answer_cb(cb_id, f"Approved +{credits:,}")
                            send_msg(chat_id, f"✅ Approved <b>{lines:,}</b> credits for <code>{target_uid}</code>.")
                            send_msg(target_uid, f"✅ <b>TOP-UP APPROVED!</b>\n\n💳 Credits added: <b>{credits:,}</b>\n💰 Balance: <code>{new_bal:,}</code>")
                        elif action == "ban":
                            ban_user(target_uid)
                            answer_cb(cb_id, "User permanently banned!")
                            send_msg(chat_id, f"🚫 <b>User <code>{target_uid}</code> has been permanently banned.</b>\nAll credits and personal files cleared.")
                            send_msg(target_uid, "🚫 <b>ACCOUNT BANNED</b>\n\nYou have been permanently banned for submitting a fake receipt.")
                        else:
                            answer_cb(cb_id, "Rejected")
                            send_msg(chat_id, f"❌ Rejected receipt of <code>{target_uid}</code>.")
                            send_msg(target_uid, "❌ <b>Top-Up Rejected.</b>")
                        continue
                    if is_admin:
                        if data == "stats":
                            answer_cb(cb_id)
                            edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                        elif data == "list":
                            answer_cb(cb_id)
                            edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN BUCKETS"), reply_markup=admin_keyboard())
                        elif data == "clear":
                            answer_cb(cb_id, "Cleared!")
                            handle_admin_clear(chat_id)
                        elif data == "help":
                            answer_cb(cb_id)
                            send_help(chat_id, True)
                        elif data == "banned":
                            answer_cb(cb_id)
                            b = load_banned()
                            txt = "🚫 <b>BANNED USERS</b>\n\n" + ("\n".join(f"🆔 <code>{u}</code>" for u in b) if b else "Walang banned users.")
                            send_msg(chat_id, txt)
                        elif data == "users":
                            answer_cb(cb_id)
                            c = load_credits()
                            txt = "👥 <b>USERS & CREDITS</b>\n\n" + ("\n".join(f"🆔 <code>{u}</code> — <b>{b:,}</b> credits" for u, b in c.items()) if c else "Wala pang users.")
                            send_msg(chat_id, txt)
                    else:
                        udir = USERDIR / str(chat_id)
                        udir.mkdir(exist_ok=True)
                        if data == "user:stats":
                            answer_cb(cb_id)
                            edit_msg(chat_id, msg_id, build_stats(OUTDIR, "AVAILABLE STOCK", chat_id, show_stock=False), reply_markup=user_keyboard(chat_id))
                        elif data == "user:clear":
                            answer_cb(cb_id, "Cleared!")
                            handle_user_clear(chat_id)
                        elif data == "user:tutorial":
                            answer_cb(cb_id)
                            send_tutorial(chat_id, chat_id)
                        elif data == "user:topup":
                            answer_cb(cb_id)
                            send_topup(chat_id, chat_id)
                        elif data == "user:feedback":
                            answer_cb(cb_id)
                            set_await_feedback(chat_id, True)
                            send_msg(chat_id, "📝 <b>SEND FEEDBACK</b>\n\nType your feedback now. Type /cancel to cancel.")
                        elif data.startswith("user:"):
                            b = data.split(":", 1)[1]
                            answer_cb(cb_id, f"Generating {b}...")
                            p = udir / f"{b}.txt"
                            if not p.exists() or p.stat().st_size == 0:
                                p = OUTDIR / f"{b}.txt"
                            if p.exists() and p.stat().st_size > 0:
                                chunk_and_send(chat_id, p, b, DEFAULT_CHUNK_LINES, delete_original=False, cost_credits=True, user_id=chat_id)
                            else:
                                send_msg(chat_id, f"❌ <b>Out of stock.</b> Wala pang laman ang <code>{b}.txt</code>.")
                    continue
                msg = upd.get("message") or upd.get("edited_message")
                if not msg:
                    continue
                chat_id = msg["chat"]["id"]
                user_info = msg.get("from", {})
                if user_info:
                    update_profile(user_info)
                message_id = msg.get("message_id")
                is_admin = (chat_id == ADMIN_ID)

                # BAN CHECK
                if not is_admin and is_banned(chat_id):
                    send_msg(chat_id, "🚫 <b>You are permanently banned.</b>")
                    continue

                if not is_admin and is_await_feedback(chat_id):
                    fb_text = msg.get("text", "").strip()
                    if fb_text == "/cancel":
                        set_await_feedback(chat_id, False)
                        send_msg(chat_id, "❌ Feedback cancelled.")
                        continue
                    if fb_text:
                        set_await_feedback(chat_id, False)
                        send_msg(chat_id, "✅ Feedback sent to admin.")
                        send_msg(ADMIN_ID, f"📝 <b>NEW FEEDBACK</b>\n👤 <code>{chat_id}</code>\n💬 {fb_text}")
                        continue
                if "photo" in msg:
                    file_id = msg["photo"][-1]["file_id"]
                    if is_admin:
                        if download_file(file_id, QR_FILE):
                            send_msg(chat_id, "✅ <b>QR uploaded!</b>\nMembers will now see this in /topup.")
                        else:
                            send_msg(chat_id, "❌ Failed to save QR.")
                    else:
                        send_msg(chat_id, "⏳ <b>Sending receipt to admin...</b>")
                        tmp = Path(f"receipt_{chat_id}_{int(time.time())}.jpg")
                        if download_file(file_id, tmp):
                            prof = get_profile(chat_id)
                            uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
                            fullname = prof.get("full_name", "Unknown")
                            caption = (
                                f"🧾 <b>NEW TOP-UP RECEIPT</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"👤 <b>Name:</b> {fullname}\n"
                                f"🔗 <b>Username:</b> {uname}\n"
                                f"🆔 <b>User ID:</b> <code>{chat_id}</code>\n"
                                f"👤 <b>Profile:</b> <a href='tg://user?id={chat_id}'>Click to view</a>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"Approve or reject:"
                            )
                            try:
                                with open(tmp, "rb") as f:
                                    requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": caption, "parse_mode": "HTML", "reply_markup": receipt_keyboard(chat_id)}, files={"photo": f}, timeout=60)
                            except Exception as e:
                                print("receipt:", e)
                            tmp.unlink(missing_ok=True)
                            send_msg(chat_id, "✅ Receipt sent to admin. Wait for approval.")
                        else:
                            send_msg(chat_id, "❌ Failed to process receipt.")
                    continue
                if "document" in msg:
                    doc = msg["document"]
                    fname = doc.get("file_name", "upload.txt")
                    fsize = doc.get("file_size", 0)
                    if fsize > 20 * 1024 * 1024:
                        send_msg(chat_id, "❌ <b>File too large!</b> Max 20MB.")
                        continue
                    send_msg(chat_id, f"⏳ <b>Downloading</b>\n<code>{fname}</code>\n📦 {fsize/(1024*1024):.2f} MB...")
                    tmp = Path(f"upload_{int(time.time())}_{fname}")
                    if not download_file(doc["file_id"], tmp):
                        send_msg(chat_id, "❌ Download failed.")
                        continue
                    if is_admin:
                        outdir, seen = OUTDIR, SEEN_ADMIN
                    else:
                        outdir = USERDIR / str(chat_id)
                        outdir.mkdir(exist_ok=True)
                        seen = USERDIR / f".seen_{chat_id}.txt"
                    send_msg(chat_id, "⚙️ <b>Processing...</b>\n🔍 Dedup + Classification + URL Clean")
                    n, d = process_file(tmp, outdir, seen)
                    summary = f"✅ <b>PROCESSING COMPLETE!</b>\n━━━━━━━━━━━━━━━━━━━━\n🆕 <b>New unique:</b> {n:,}\n♻️ <b>Duplicates:</b> {d:,}\n━━━━━━━━━━━━━━━━━━━━\n"
                    for b in BUCKETS:
                        p = outdir / f"{b}.txt"
                        if p.exists():
                            c = sum(1 for _ in open(p, errors="replace"))
                            if c > 0:
                                summary += f"{BUCKET_ICONS.get(b,'📄')} <code>{b}.txt</code>: <b>{c:,}</b>\n"
                    if not is_admin:
                        summary += f"\n💳 <b>Credits:</b> <code>{get_credit(chat_id):,}</code>"
                    send_msg(chat_id, summary, reply_markup=admin_keyboard() if is_admin else user_keyboard(chat_id))
                    try:
                        tmp.unlink()
                    except Exception:
                        pass
                    if message_id:
                        delete_msg(chat_id, message_id)
                    continue
                text = msg.get("text", "").strip()
                if not text:
                    continue
                if is_admin and text.startswith("/addcredit"):
                    parts = text.split()
                    if len(parts) >= 3:
                        try:
                            uid, amt = int(parts[1]), int(parts[2].replace(",", ""))
                            new_bal = add_credit(uid, amt)
                            send_msg(chat_id, f"✅ Added <b>{amt:,}</b> credits to <code>{uid}</code>\nBalance: <b>{new_bal:,}</b>")
                        except Exception:
                            send_msg(chat_id, "❌ Invalid format.")
                    continue
                if is_admin and text.startswith("/setcredit"):
                    parts = text.split()
                    if len(parts) >= 3:
                        try:
                            uid, amt = int(parts[1]), int(parts[2].replace(",", ""))
                            c = load_credits()
                            c[str(uid)] = amt
                            save_credits(c)
                            send_msg(chat_id, f"✅ Set credits of <code>{uid}</code> to <b>{amt:,}</b>")
                        except Exception:
                            send_msg(chat_id, "❌ Invalid format.")
                    continue
                if is_admin and text.startswith("/ban"):
                    parts = text.split()
                    if len(parts) >= 2:
                        try:
                            uid = int(parts[1])
                            ban_user(uid)
                            send_msg(chat_id, f"🚫 User <code>{uid}</code> permanently banned.")
                        except Exception:
                            send_msg(chat_id, "❌ Invalid user ID.")
                    continue
                if is_admin and text.startswith("/unban"):
                    parts = text.split()
                    if len(parts) >= 2:
                        try:
                            uid = int(parts[1])
                            if unban_user(uid):
                                send_msg(chat_id, f"✅ User <code>{uid}</code> unbanned.")
                            else:
                                send_msg(chat_id, f"User <code>{uid}</code> not in ban list.")
                        except Exception:
                            send_msg(chat_id, "❌ Invalid user ID.")
                    continue
                if is_admin and text == "/banned":
                    b = load_banned()
                    txt = "🚫 <b>BANNED USERS</b>\n\n" + ("\n".join(f"🆔 <code>{u}</code>" for u in b) if b else "Walang banned users.")
                    send_msg(chat_id, txt)
                    continue
                if is_admin and text == "/users":
                    c = load_credits()
                    profiles = load_profiles()
                    if not c:
                        send_msg(chat_id, "👥 <b>No users yet.</b>")
                    else:
                        txt = "👥 <b>USERS & CREDITS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for u, b in c.items():
                            prof = profiles.get(str(u), {})
                            uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                            txt += f"🆔 <code>{u}</code> — {uname} — <b>{b:,}</b> credits\n"
                        send_msg(chat_id, txt)
                    continue
                if text in ("/start", "/menu"):
                    if is_admin:
                        send_admin_start(chat_id)
                    else:
                        send_user_start(chat_id, chat_id)
                elif text == "/help":
                    send_help(chat_id, is_admin)
                elif text == "/credits":
                    if is_admin:
                        send_msg(chat_id, "👑 <b>Admin — unlimited credits.</b>")
                    else:
                        send_msg(chat_id, f"💳 <b>Your Credits:</b> <code>{get_credit(chat_id):,}</code>\n📄 <b>Lines:</b> <code>{get_credit(chat_id) * CREDITS_PER_LINE:,}</code>")
                elif text == "/topup":
                    if is_admin:
                        send_msg(chat_id, "👑 Admin doesn't need top-up.")
                    else:
                        send_price_list(chat_id)
                        send_topup(chat_id, chat_id)
                elif text == "/tutorial":
                    send_tutorial(chat_id, chat_id if not is_admin else None)
                elif text == "/feedback":
                    if is_admin:
                        send_msg(chat_id, "You are the admin.")
                    else:
                        set_await_feedback(chat_id, True)
                        send_msg(chat_id, "📝 Please type your feedback now. Type /cancel to cancel.")
                elif text == "/clear" and is_admin:
                    handle_admin_clear(chat_id)
                elif text == "/clearmine":
                    handle_user_clear(chat_id)
                elif text in ("/stats", "/list"):
                    if is_admin:
                        send_msg(chat_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                    else:
                        udir = USERDIR / str(chat_id)
                        udir.mkdir(exist_ok=True)
                        send_msg(chat_id, build_stats(udir, "YOUR STATS", chat_id, show_stock=True), reply_markup=user_keyboard(chat_id))
                elif text == "/mystats":
                    udir = USERDIR / str(chat_id)
                    udir.mkdir(exist_ok=True)
                    send_msg(chat_id, build_stats(udir, "YOUR STATS", chat_id, show_stock=True), reply_markup=user_keyboard(chat_id))
                elif text.startswith("/get"):
                    bucket, lines = parse_bucket_args(text)
                    if not bucket:
                        send_msg(chat_id, "📌 <b>Usage:</b> <code>/get gmail 50000</code>")
                        continue
                    base = OUTDIR if is_admin else USERDIR / str(chat_id)
                    p = base / f"{bucket}.txt"
                    if not p.exists() or p.stat().st_size == 0:
                        p = OUTDIR / f"{bucket}.txt"
                    if p.exists() and p.stat().st_size > 0:
                        chunk_and_send(chat_id, p, bucket, lines or DEFAULT_CHUNK_LINES, delete_original=is_admin, cost_credits=not is_admin, user_id=None if is_admin else chat_id)
                    else:
                        send_msg(chat_id, f"❌ <code>{bucket}.txt</code> not found.")
                elif text.startswith("/split"):
                    bucket, lines = parse_bucket_args(text)
                    if not bucket:
                        send_msg(chat_id, "📌 <b>Usage:</b> <code>/split garena 50000</code>")
                        continue
                    base = OUTDIR if is_admin else USERDIR / str(chat_id)
                    p = base / f"{bucket}.txt"
                    if not p.exists() or p.stat().st_size == 0:
                        p = OUTDIR / f"{bucket}.txt"
                    if p.exists() and p.stat().st_size > 0:
                        chunk_and_send(chat_id, p, bucket, lines or DEFAULT_CHUNK_LINES, delete_original=False, cost_credits=False)
                    else:
                        send_msg(chat_id, f"❌ <code>{bucket}.txt</code> not found.")
                else:
                    send_msg(chat_id, "❓ Unknown command. Try /start or /help.")
        except Exception as e:
            print("Error:", e, flush=True)
            time.sleep(3)
        time.sleep(1)

if __name__ == "__main__":
    main()