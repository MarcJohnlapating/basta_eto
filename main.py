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
        [{"text": "👥 Users", "callback_data": "users"}, {"text": "💳 Give Credit", "callback_data": "givecredit"}],
        [{"text": "🚫 Banned", "callback_data": "banned"}, {"text": "🧹 Clear All", "callback_data": "clear"}],
        [{"text": "📢 Channel", "url": CHANNEL_URL}, {"text": "❓ Help", "callback_data": "help"}]
    ]})

def user_keyboard(user_id):
    return json.dumps({"inline_keyboard": [
        [{"text": "📧 Gmail", "callback_data": "user:gmail"}, {"text": "💌 Yahoo", "callback_data": "user:yahoo"}],
        [{"text": "📨 Hotmail", "callback_data": "user:hotmail"}, {"text": "🎮 Garena", "callback_data": "user:garena"}],
        [{"text": "📱 NumberPass", "callback_data": "user:numberpass"}],
        [{"text": "💳 Top-Up / Prices", "callback_data": "user:topup"}],
        [{"text": "📊 Available Stock", "callback_data": "user:stats"}, {"text": "📖 Tutorial", "callback_data": "user:tutorial"}],
        [{"text": "📝 Send Feedback", "callback_data": "user:feedback"}],
        [{"text": "📩 Contact Owner / Top-Up", "url": CONTACT_URL}],
        [{"text": "📢 Feedback — Click Here", "url": CHANNEL_URL}]
    ]})

def amount_keyboard(bucket):
    return json.dumps({"inline_keyboard": [
        [{"text": "1,000 lines (334 cr)", "callback_data": f"gen|{bucket}|1000"},
         {"text": "5,000 lines (1,667 cr)", "callback_data": f"gen|{bucket}|5000"}],
        [{"text": "10,000 lines (3,334 cr)", "callback_data": f"gen|{bucket}|10000"},
         {"text": "50,000 lines (16,667 cr)", "callback_data": f"gen|{bucket}|50000"}],
        [{"text": "100,000 lines (33,334 cr)", "callback_data": f"gen|{bucket}|100000"}],
        [{"text": "✏️ Custom Amount", "callback_data": f"custom|{bucket}"}],
        [{"text": "⬅️ Back", "callback_data": "user:stats"}]
    ]})

def send_price_list(chat_id):
    text = (
        "💰 <b>PRICE LIST — CREDIT TOP-UP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 20,000 Credits\n"
        "   • ₱100 = 50,000 Credits\n"
        "   • ₱150 = 100,000 Credits\n"
        "   • Tap 💳 Top-Up / Prices to see QR.\n\n"
        "💎 <b>RATE</b>\n"
        "✅ <b>3 Lines = 1 Credit</b>\n\n"
        "📩 Tap <b>Contact Owner / Top-Up</b> for support."
    )
    send_msg(chat_id, text, reply_markup=user_keyboard(chat_id))

def send_topup(chat_id, user_id):
    caption = (
        "💳 <b>TOP-UP PAYMENT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 20,000 Credits\n"
        "   • ₱100 = 50,000 Credits\n"
        "   • ₱150 = 100,000 Credits\n\n"
        "2️⃣ Scan the QR code and pay.\n"
        "3️⃣ Send the receipt photo here after paying.\n"
        "4️⃣ Wait for admin approval.\n\n"
        "📩 <b>Direct Contact:</b> Tap the button below."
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
    send_msg(chat_id, caption + "\n\n⚠️ <i>Admin hasn't uploaded a QR code yet.</i>", reply_markup=reply)

def send_tutorial(chat_id, user_id=None):
    bal = get_credit(user_id) if user_id else 0
    text = (
        "📖 <b>HOW TO USE — TUTORIAL</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 20,000 Credits\n"
        "   • ₱100 = 50,000 Credits\n"
        "   • ₱150 = 100,000 Credits\n\n"
        "2️⃣ <b>Generate Lines (GEN ONLY)</b>\n"
        "   • Tap a bucket button (e.g. 📧 Gmail)\n"
        "   • Choose amount (1k, 5k, 10k, 50k, 100k) or Custom\n"
        "   • <b>3 Lines = 1 Credit</b> deducted automatically.\n"
        "   • Member uploads are disabled.\n\n"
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
        lines.append(f"📄 <b>Lines Available:</b> <code>{get_credit(user_id) * LINES_PER_CREDIT:,}</code>")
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
        "Commands:\n/givecredit &lt;user_id&gt; &lt;amount&gt;\n/setcredit &lt;user_id&gt; &lt;amount&gt;\n/ban &lt;user_id&gt;\n/unban &lt;user_id&gt;\n/banned\n/users\n/stats\n/clear\n\n"
        "Send a photo = set QR code\nSend .txt/.zip = add stock",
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
        f"💳 <b>Credits:</b> <code>{bal:,}</code>\n"
        f"📄 <b>Lines Available:</b> <code>{bal * LINES_PER_CREDIT:,}</code>\n\n"
        "⚠️ <b>GEN ONLY</b> — Select a bucket button below to generate.",
        reply_markup=user_keyboard(user_id)
    )

def send_help(chat_id, is_admin=False):
    if is_admin:
        text = (
            "❓ <b>ADMIN COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/givecredit &lt;user_id&gt; &lt;amount&gt;\n/setcredit &lt;user_id&gt; &lt;amount&gt;\n"
            "/ban &lt;user_id&gt;\n/unban &lt;user_id&gt;\n/banned\n/users\n"
            "/stats\n/get &lt;bucket&gt; [lines]\n/split &lt;bucket&gt; [lines]\n/clear\n"
        )
    else:
        text = (
            "❓ <b>USER COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/start — open panel\n/credits — check credits\n/topup — show QR & prices\n"
            "/tutorial — guide\n/mystats — available stock\n"
            "/get &lt;bucket&gt; &lt;lines&gt; — generate (3 lines = 1 credit)\n"
            "/feedback — send feedback\n\n"
            "⚠️ <b>GEN ONLY</b> — No uploads allowed.\n"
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

def chunk_and_send(chat_id, p: Path, name: str, chunk_lines: int, delete_original: bool, cost_credits=False, user_id=None):
    total_lines = sum(1 for _ in open(p, errors="replace"))
    icon = BUCKET_ICONS.get(name, "📄")
    if total_lines == 0:
        send_msg(chat_id, f"❌ <code>{name}.txt</code> is empty.")
        return
    send_lines = min(chunk_lines, total_lines)
    if cost_credits and user_id is not None:
        cost = (send_lines + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
        bal = get_credit(user_id)
        if bal < cost:
            send_msg(chat_id,
                "❌ <b>INSUFFICIENT CREDITS</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n\n"
                f"📄 <b>Requested:</b> <code>{send_lines:,}</code> lines\n"
                f"💳 <b>Required:</b> <code>{cost:,}</code> credits\n"
                f"💰 <b>Your Balance:</b> <code>{bal:,}</code> credits\n\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                "💡 Rate: <b>3 Lines = 1 Credit</b>\n"
                "📩 Use <b>💳 Top-Up / Prices</b> to buy credits.",
                reply_markup=json.dumps({"inline_keyboard": [[
                    {"text": "💳 Top-Up Now", "callback_data": "user:topup"}
                ]]})
            )
            return
        ok, new_bal = deduct_credit(user_id, cost)
        if not ok:
            return
        send_msg(chat_id,
            "💳 <b>CREDIT DEDUCTED</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"➖ <b>Used:</b> <code>{cost:,}</code> credits\n"
            f"💰 <b>Balance:</b> <code>{new_bal:,}</code> credits"
        )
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
        [{"text": "✅ Approve ₱50 (20k cr)", "callback_data": f"receipt|ok|{user_id}|20000"},
         {"text": "✅ Approve ₱100 (50k cr)", "callback_data": f"receipt|ok|{user_id}|50000"}],
        [{"text": "✅ Approve ₱150 (100k cr)", "callback_data": f"receipt|ok|{user_id}|100000"}],
        [{"text": "❌ Reject", "callback_data": f"receipt|no|{user_id}|0"},
         {"text": "🚫 Fake (Ban)", "callback_data": f"receipt|ban|{user_id}|0"}]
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
                        action, target_uid, credits = parts[1], int(parts[2]), int(parts[3])
                        if action == "ok":
                            new_bal = add_credit(target_uid, credits)
                            answer_cb(cb_id, f"Approved +{credits:,}")
                            send_msg(chat_id, f"✅ Approved <b>{credits:,}</b> credits for <code>{target_uid}</code>.")
                            send_msg(target_uid, f"✅ <b>TOP-UP APPROVED!</b>\n\n💳 Credits added: <b>{credits:,}</b>\n💰 Balance: <code>{new_bal:,}</code>")
                        elif action == "ban":
                            ban_user(target_uid)
                            answer_cb(cb_id, "User permanently banned!")
                            send_msg(chat_id, f"🚫 <b>User <code>{target_uid}</code> permanently banned.</b>")
                            send_msg(target_uid, "🚫 <b>ACCOUNT BANNED</b>\n\nPermanently banned for submitting a fake receipt.")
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
                        elif data == "givecredit":
                            answer_cb(cb_id)
                            s = load_admin_state()
                            s["await_give"] = True
                            save_admin_state(s)
                            send_msg(chat_id,
                                "💳 <b>GIVE CREDITS</b>\n"
                                "━━━━━━━━━━━━━━━━━━━━\n\n"
                                "Format: <code>&lt;user_id&gt; &lt;amount&gt;</code>\n"
                                "Example: <code>123456789 50000</code>\n\n"
                                "Type /cancel to cancel."
                            )
                        elif data == "banned":
                            answer_cb(cb_id)
                            b = load_banned()
                            txt = "🚫 <b>BANNED USERS</b>\n\n" + ("\n".join(f"🆔 <code>{u}</code>" for u in b) if b else "No banned users.")
                            send_msg(chat_id, txt)
                        elif data == "users":
                            answer_cb(cb_id)
                            c = load_credits()
                            profiles = load_profiles()
                            if not c:
                                send_msg(chat_id, "👥 <b>No users yet.</b>")
                            else:
                                txt = "👥 <b>USERS & CREDITS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for u, b in c.items():
                                    prof = profiles.get(str(u), {})
                                    uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                                    txt += f"🆔 <code>{u}</code> — {uname} — <b>{b:,}</b> cr\n"
                                send_msg(chat_id, txt)
                    else:
                        if data == "user:stats":
                            answer_cb(cb_id)
                            edit_msg(chat_id, msg_id, build_stats(OUTDIR, "AVAILABLE STOCK", chat_id, show_stock=False), reply_markup=user_keyboard(chat_id))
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
                            answer_cb(cb_id, f"Choose amount for {b}...")
                            edit_msg(chat_id, msg_id,
                                f"📦 <b>GENERATE {BUCKET_ICONS.get(b,'📄')} {b.upper()}</b>\n"
                                "━━━━━━━━━━━━━━━━━━━━\n\n"
                                "Select how many lines to generate:\n"
                                "💎 Rate: <b>3 Lines = 1 Credit</b>",
                                reply_markup=amount_keyboard(b)
                            )
                        elif data.startswith("gen|"):
                            parts = data.split("|")
                            bucket = parts[1]
                            lines = int(parts[2])
                            cost = (lines + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
                            bal = get_credit(chat_id)
                            answer_cb(cb_id, f"{lines:,} lines = {cost:,} cr")
                            confirm_kb = json.dumps({"inline_keyboard": [[
                                {"text": f"✅ Confirm ({cost:,} cr)", "callback_data": f"confirm|{bucket}|{lines}"},
                                {"text": "❌ Cancel", "callback_data": "user:stats"}
                            ]]})
                            edit_msg(chat_id, msg_id,
                                "📦 <b>CONFIRM GENERATE</b>\n"
                                "━━━━━━━━━━━━━━━━━━━━\n\n"
                                f"📂 <b>Bucket:</b> {BUCKET_ICONS.get(bucket,'📄')} {bucket}.txt\n"
                                f"📄 <b>Lines:</b> <code>{lines:,}</code>\n"
                                f"💳 <b>Cost:</b> <code>{cost:,}</code> credits\n"
                                f"💰 <b>Your Balance:</b> <code>{bal:,}</code> credits\n\n"
                                "━━━━━━━━━━━━━━━━━━━━\n"
                                "Tap Confirm to generate.",
                                reply_markup=confirm_kb
                            )
                        elif data.startswith("confirm|"):
                            parts = data.split("|")
                            bucket = parts[1]
                            lines = int(parts[2])
                            answer_cb(cb_id, f"Generating {bucket}...")
                            p = OUTDIR / f"{bucket}.txt"
                            if p.exists() and p.stat().st_size > 0:
                                chunk_and_send(chat_id, p, bucket, lines, delete_original=False, cost_credits=True, user_id=chat_id)
                            else:
                                send_msg(chat_id, f"❌ <b>Out of stock.</b> <code>{bucket}.txt</code> is empty.")
                        elif data.startswith("custom|"):
                            bucket = data.split("|")[1]
                            answer_cb(cb_id, "Type /get <bucket> <lines>")
                            send_msg(chat_id, f"✏️ For custom lines, send:\n<code>/get {bucket} 2500</code>")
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

                if not is_admin and is_banned(chat_id):
                    send_msg(chat_id, "🚫 <b>You are permanently banned.</b>")
                    continue

                if is_admin:
                    s = load_admin_state()
                    if s.get("await_give"):
                        text = msg.get("text", "").strip()
                        if text == "/cancel":
                            s["await_give"] = False
                            save_admin_state(s)
                            send_msg(chat_id, "❌ Cancelled.")
                            continue
                        parts = text.split()
                        if len(parts) == 2:
                            try:
                                uid, amt = int(parts[0]), int(parts[1].replace(",", ""))
                                new_bal = add_credit(uid, amt)
                                s["await_give"] = False
                                save_admin_state(s)
                                prof = get_profile(uid)
                                uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                                send_msg(chat_id, f"✅ Added <b>{amt:,}</b> credits to {uname} (<code>{uid}</code>).\n💰 New balance: <b>{new_bal:,}</b>")
                                send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n\n💳 Added: <b>{amt:,}</b>\n💰 Balance: <code>{new_bal:,}</code>")
                            except Exception:
                                send_msg(chat_id, "❌ Invalid format. Use: <code>user_id amount</code>")
                        else:
                            send_msg(chat_id, "❌ Invalid format. Use: <code>user_id amount</code>")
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
                                "🧾 <b>NEW TOP-UP RECEIPT</b>\n"
                                "━━━━━━━━━━━━━━━━━━━━\n"
                                f"👤 <b>Name:</b> {fullname}\n"
                                f"🔗 <b>Username:</b> {uname}\n"
                                f"🆔 <b>User ID:</b> <code>{chat_id}</code>\n"
                                f"👤 <b>Profile:</b> <a href='tg://user?id={chat_id}'>Click to view</a>\n"
                                "━━━━━━━━━━━━━━━━━━━━\n"
                                "Approve or reject:"
                            )
                            try:
                                with open(tmp, "rb") as f:
                                    requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": caption, "parse_mode": "HTML", "reply_markup": receipt_keyboard(chat_id)}, files={"photo": f}, timeout=60)
                            except Exception as e:
                                print("receipt:", e)
                            tmp.unlink(missing_ok=True)
                            send_msg(chat_id, "✅ Receipt sent to admin. Please wait for approval.")
                        else:
                            send_msg(chat_id, "❌ Failed to process receipt.")
                    continue
                if "document" in msg:
                    if not is_admin:
                        send_msg(chat_id, "⚠️ <b>GEN ONLY</b>\n\nUploading logs is not allowed for members.\nUse your credits via buttons or <code>/get gmail 50000</code>.")
                        continue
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
                    send_msg(chat_id, "⚙️ <b>Processing...</b>\n🔍 Dedup + Classification + URL Clean")
                    n, d = process_file(tmp, OUTDIR, SEEN_ADMIN)
                    summary = f"✅ <b>PROCESSING COMPLETE!</b>\n━━━━━━━━━━━━━━━━━━━━\n🆕 <b>New unique:</b> {n:,}\n♻️ <b>Duplicates:</b> {d:,}\n━━━━━━━━━━━━━━━━━━━━\n"
                    for b in BUCKETS:
                        p = OUTDIR / f"{b}.txt"
                        if p.exists():
                            c = sum(1 for _ in open(p, errors="replace"))
                            if c > 0:
                                summary += f"{BUCKET_ICONS.get(b,'📄')} <code>{b}.txt</code>: <b>{c:,}</b>\n"
                    send_msg(chat_id, summary, reply_markup=admin_keyboard())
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
                if is_admin and text.startswith("/givecredit"):
                    parts = text.split()
                    if len(parts) >= 3:
                        try:
                            uid, amt = int(parts[1]), int(parts[2].replace(",", ""))
                            new_bal = add_credit(uid, amt)
                            send_msg(chat_id, f"✅ Added <b>{amt:,}</b> credits to <code>{uid}</code>\nBalance: <b>{new_bal:,}</b>")
                            send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,}\n💰 Balance: {new_bal:,}")
                        except Exception:
                            send_msg(chat_id, "❌ Invalid format.")
                    else:
                        send_msg(chat_id, "Usage: /givecredit &lt;user_id&gt; &lt;amount&gt;")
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
                                send_msg(chat_id, f"User <code>{uid}</code> not banned.")
                        except Exception:
                            send_msg(chat_id, "❌ Invalid user ID.")
                    continue
                if is_admin and text == "/banned":
                    b = load_banned()
                    txt = "🚫 <b>BANNED USERS</b>\n\n" + ("\n".join(f"🆔 <code>{u}</code>" for u in b) if b else "No banned users.")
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
                            txt += f"🆔 <code>{u}</code> — {uname} — <b>{b:,}</b> cr\n"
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
                        send_msg(chat_id, f"💳 <b>Your Credits:</b> <code>{get_credit(chat_id):,}</code>\n📄 <b>Lines:</b> <code>{get_credit(chat_id) * LINES_PER_CREDIT:,}</code>")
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
                elif text in ("/stats", "/list"):
                    if is_admin:
                        send_msg(chat_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                    else:
                        send_msg(chat_id, build_stats(OUTDIR, "AVAILABLE STOCK", chat_id, show_stock=False), reply_markup=user_keyboard(chat_id))
                elif text == "/mystats":
                    send_msg(chat_id, build_stats(OUTDIR, "AVAILABLE STOCK", chat_id, show_stock=False), reply_markup=user_keyboard(chat_id))
                elif text.startswith("/get"):
                    bucket, lines = parse_bucket_args(text)
                    if not bucket:
                        send_msg(chat_id, "📌 <b>Usage:</b> <code>/get gmail 50000</code>")
                        continue
                    p = OUTDIR / f"{bucket}.txt"
                    if p.exists() and p.stat().st_size > 0:
                        chunk_and_send(chat_id, p, bucket, lines or DEFAULT_CHUNK_LINES, delete_original=is_admin, cost_credits=not is_admin, user_id=None if is_admin else chat_id)
                    else:
                        send_msg(chat_id, f"❌ <code>{bucket}.txt</code> not found.")
                elif text.startswith("/split"):
                    if not is_admin:
                        send_msg(chat_id, "⛔ Admin only.")
                        continue
                    bucket, lines = parse_bucket_args(text)
                    if not bucket:
                        send_msg(chat_id, "📌 <b>Usage:</b> <code>/split garena 50000</code>")
                        continue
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