import time
import zipfile
import tempfile
import random
import re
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
    if not line or len(line) < 3: return False
    if ":" not in line: return False
    low = line.lower()
    if "http" in low or "www." in low or ".com/" in low or "t.me/" in low: return False
    bad = sum(1 for c in line if ord(c) < 32 or (ord(c) > 126 and c not in "ñÑáéíóúÁÉÍÓÚ"))
    return bad / len(line) <= 0.3

def classify(line):
    low = line.lower()
    if line.endswith(":*none*"): return None
    if "@gmail.com" in low: return "gmail"
    if "@yahoo." in low: return "yahoo"
    if "@hotmail." in low: return "hotmail"
    if re.match(r"^\+?[0-9]{7,15}:", line): return "numberpass"
    username = line.split(":", 1)[0].lower()
    if "@" not in username and ("garena" in low): return "garena"
    return None

def process_stream(lines_iter, outdir: Path, seen_file: Path):
    seen = load_seen(seen_file)
    new_c = dup_c = 0
    for b in BUCKETS: (outdir / f"{b}.txt").touch()
    bucket_files = {b: open(outdir / f"{b}.txt", "a", errors="replace") for b in BUCKETS}
    try:
        for raw in lines_iter:
            raw = raw.rstrip("\r\n") if isinstance(raw, str) else raw.decode("utf-8", errors="replace").rstrip("\r\n")
            line = clean_userpass(strip_urls(raw))
            if not is_clean_text(line): continue
            if line in seen:
                dup_c += 1; continue
            seen.add(line)
            save_seen(seen_file, line)
            b = classify(line)
            if b is None: continue
            new_c += 1
            bucket_files[b].write(line + "\n")
    finally:
        for f in bucket_files.values(): f.close()
    return new_c, dup_c

def process_file(path: Path, outdir: Path, seen_file: Path):
    if zipfile.is_zipfile(path):
        with tempfile.TemporaryDirectory() as tmpd:
            with zipfile.ZipFile(path) as z: z.extractall(tmpd)
            tn = td = 0
            for root, _, files in os.walk(tmpd):
                for fn in files:
                    p = Path(root) / fn
                    try:
                        with open(p, "r", errors="replace") as f:
                            n, d = process_stream(f, outdir, seen_file)
                            tn += n; td += d
                    except Exception: pass
            return tn, td
    else:
        with open(path, "r", errors="replace") as f:
            return process_stream(f, outdir, seen_file)

def admin_keyboard():
    ref_on = load_ref_state().get("on", True)
    ref_label = "🤝 Referral: ON ✅" if ref_on else "🤝 Referral: OFF ❌"
    return json.dumps({"inline_keyboard": [
        [{"text": "📊 Stats", "callback_data": "stats"}, {"text": "📁 Buckets", "callback_data": "list"}],
        [{"text": "👥 Users", "callback_data": "users"}, {"text": "💳 Give Credit", "callback_data": "givecredit"}],
        [{"text": "🚫 Banned", "callback_data": "banned"}, {"text": "🧹 Clear All", "callback_data": "clear"}],
        [{"text": "📢 Broadcast", "callback_data": "broadcast"}, {"text": "🛠️ Maintenance", "callback_data": "maint"}],
        [{"text": ref_label, "callback_data": "ref_toggle"}],
        [{"text": "🛡️ Legitimacy", "url": LEGIT_URL}, {"text": "📢 Channel", "url": CHANNEL_URL}],
        [{"text": "📝 Feedback", "url": FEEDBACK_URL}, {"text": "❓ Help", "callback_data": "help"}]
    ]})

def user_keyboard(user_id):
    ref_on = load_ref_state().get("on", True)
    rows = [
        [{"text": "📧 Gmail", "callback_data": "user:gmail"}, {"text": "💌 Yahoo", "callback_data": "user:yahoo"}],
        [{"text": "📨 Hotmail", "callback_data": "user:hotmail"}, {"text": "🎮 Garena", "callback_data": "user:garena"}],
        [{"text": "📱 NumberPass", "callback_data": "user:numberpass"}],
        [{"text": "💳 Top-Up / Prices", "callback_data": "user:topup"}],
        [{"text": "🧹 URL Remover (50 cr)", "callback_data": "user:urlremover"}],
        [{"text": "📊 Available Stock", "callback_data": "user:stats"}, {"text": "📖 Tutorial", "callback_data": "user:tutorial"}],
        [{"text": "🎁 Daily Bonus", "callback_data": "user:daily"}, {"text": "📜 History", "callback_data": "user:history"}],
    ]
    if ref_on:
        rows.append([{"text": "🤝 Refer & Earn", "callback_data": "user:ref"}, {"text": "📝 Send Feedback", "callback_data": "user:feedback"}])
    else:
        rows.append([{"text": "📝 Send Feedback", "callback_data": "user:feedback"}])
    rows.extend([
        [{"text": "📩 Contact Owner / Top-Up", "url": CONTACT_URL}],
        [{"text": "🛡️ Legitimacy Proof", "url": LEGIT_URL}, {"text": "📢 Channel", "url": CHANNEL_URL}],
        [{"text": "📝 Feedback Channel", "url": FEEDBACK_URL}]
    ])
    return json.dumps({"inline_keyboard": rows})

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
    send_msg(chat_id,
        "💰 <b>PRICE LIST — CREDIT TOP-UP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 20,000 Credits\n"
        "   • ₱100 = 50,000 Credits\n"
        "   • ₱150 = 100,000 Credits\n\n"
        "💎 <b>RATE</b>\n"
        "✅ <b>3 Lines = 1 Credit</b>\n"
        "🧹 <b>URL Remover</b>: 50 Credits per file\n\n"
        "📩 Tap <b>Contact Owner / Top-Up</b>.",
        reply_markup=user_keyboard(chat_id))

def send_topup(chat_id, user_id):
    caption = (
        "💳 <b>TOP-UP PAYMENT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 20,000 Credits\n"
        "   • ₱100 = 50,000 Credits\n"
        "   • ₱150 = 100,000 Credits\n\n"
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

def send_tutorial(chat_id, user_id=None):
    bal = get_credit(user_id) if user_id else 0
    ref_on = load_ref_state().get("on", True)
    ref_line = f"   • 🤝 Refer & Earn: /ref (+{REF_BONUS} cr)\n" if ref_on else ""
    send_msg(chat_id,
        "📖 <b>HOW TO USE — TUTORIAL</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n   • ₱50 = 20k cr\n   • ₱100 = 50k cr\n   • ₱150 = 100k cr\n\n"
        "2️⃣ <b>Generate Lines (GEN ONLY)</b>\n   • Tap bucket → choose lines/custom\n   • <b>3 Lines = 1 Credit</b>\n   • Bawas lang kung ilan ang ni-generate.\n\n"
        "3️⃣ <b>URL Remover Tool</b>\n   • Tap 🧹 <b>URL Remover</b> or send /urlremover\n   • Send .txt or .zip file (max 20MB)\n   • <b>50 Credits per file</b> — ibabalik ang malinis na user:pass / email:pass lang\n\n"
        "4️⃣ <b>Extra Features</b>\n   • 🎁 Daily Bonus: /daily\n" + ref_line +
        "   • 🔍 Filter: /get gmail 1000 filter:garena\n   • 🎲 Random: /get gmail 1000 rand\n   • ✨ Unique: /get gmail 5000 unique\n\n"
        f"💳 <b>Your Credits:</b> <code>{bal:,}</code>",
        reply_markup=user_keyboard(user_id) if user_id else None)

def build_stats(outdir: Path, title, user_id=None, show_stock=False):
    lines = [f"📊 <b>{title}</b>", "━━━━━━━━━━━━━━━━━━━━"]
    if user_id is not None:
        lines.append(f"💳 <b>Credits:</b> <code>{get_credit(user_id):,}</code>")
        lines.append(f"📄 <b>Lines Available:</b> <code>{get_credit(user_id) * LINES_PER_CREDIT:,}</code>")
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
            total += c
    if not any_data: lines.append("📭 <i>No stock available yet.</i>")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🗂 <b>Total Unique:</b> <code>{total:,}</code>")
    return "\n".join(lines)

def send_admin_start(chat_id):
    send_msg(chat_id,
        "🚀 <b>LOG SPLITTER — ADMIN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "👋 <b>Welcome, Admin!</b>\n\n"
        "Commands:\n"
        "/givecredit &lt;user_id&gt; &lt;amount&gt;\n"
        "/setcredit &lt;user_id&gt; &lt;amount&gt;\n"
        "/ban &lt;user_id&gt;\n"
        "/unban &lt;user_id&gt;\n"
        "/banned\n"
        "/users\n"
        "/stats\n"
        "/clear\n"
        "/broadcast &lt;msg&gt;\n"
        "/maintenance on|off\n"
        "/referral on|off\n\n"
        "📸 Send photo = set QR code\n"
        "📄 Send .txt/.zip = add stock (auto URL-clean)\n"
        "🧹 /urlremover = clean URL file",
        reply_markup=admin_keyboard())

def send_user_start(chat_id, user_id):
    bal = get_credit(user_id)
    if str(user_id) not in load_tutorial_done():
        mark_tutorial_done(user_id)
        send_tutorial(chat_id, user_id)
        return
    send_msg(chat_id,
        "🎮 <b>LOG GENERATOR — USER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "👋 <b>Welcome!</b>\n\n"
        f"💳 <b>Credits:</b> <code>{bal:,}</code>\n"
        f"📄 <b>Lines Available:</b> <code>{bal * LINES_PER_CREDIT:,}</code>\n\n"
        "⚠️ <b>GEN ONLY</b> — Select a bucket or use 🧹 URL Remover below.",
        reply_markup=user_keyboard(user_id))

def send_help(chat_id, is_admin=False):
    if is_admin:
        text = (
            "❓ <b>ADMIN COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/givecredit &lt;uid&gt; &lt;amt&gt;\n/setcredit &lt;uid&gt; &lt;amt&gt;\n/ban &lt;uid&gt;\n/unban &lt;uid&gt;\n"
            "/banned\n/users\n/stats\n/get &lt;bucket&gt; [lines]\n/split &lt;bucket&gt; [lines]\n"
            "/clear\n/broadcast &lt;msg&gt;\n/maintenance on|off\n/referral on|off\n/urlremover\n"
        )
    else:
        text = (
            "❓ <b>USER COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/start, /credits, /topup, /tutorial, /mystats\n"
            "/daily — free credits\n/ref — referral link\n/history — recent activity\n"
            "/feedback — message admin\n"
            "/urlremover — remove URLs from .txt/.zip (50 credits/file)\n"
            "/get &lt;bucket&gt; &lt;lines&gt; [rand] [unique] [filter:word]\n\n"
            "⚠️ <b>GEN ONLY</b> — No uploads allowed.\n"
        )
    send_msg(chat_id, text, reply_markup=admin_keyboard() if is_admin else user_keyboard(chat_id))

def handle_admin_clear(chat_id):
    for b in BUCKETS:
        p = OUTDIR / f"{b}.txt"
        if p.exists(): p.unlink()
    if SEEN_ADMIN.exists(): SEEN_ADMIN.unlink()
    for p in PARTS_DIR.glob("*.txt"): p.unlink()
    send_msg(chat_id, "🧹 <b>Admin outputs cleared!</b>")

def chunk_and_send(chat_id, p: Path, name: str, chunk_lines: int, delete_original: bool, cost_credits=False, user_id=None, rand=False, unique=False, keyword=None):
    raw_lines = [l.rstrip("\n") for l in open(p, errors="replace")]
    if keyword:
        raw_lines = [l for l in raw_lines if keyword.lower() in l.lower()]
    if unique:
        seen_u, uniq = set(), []
        for l in raw_lines:
            u = l.split(":", 1)[0].lower()
            if u not in seen_u:
                seen_u.add(u); uniq.append(l)
        raw_lines = uniq
    if rand:
        random.shuffle(raw_lines)

    total_lines = len(raw_lines)
    icon = BUCKET_ICONS.get(name, "📄")
    if total_lines == 0:
        send_msg(chat_id, f"❌ No matching lines found in <code>{name}.txt</code>.")
        return

    send_lines = min(chunk_lines, total_lines)
    taken = raw_lines[:send_lines]
    remaining = raw_lines[send_lines:]

    if cost_credits and user_id is not None:
        cost = (send_lines + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT
        bal = get_credit(user_id)
        if bal < cost:
            send_msg(chat_id,
                "❌ <b>INSUFFICIENT CREDITS</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n\n"
                f"📄 Requested: <code>{send_lines:,}</code> lines\n"
                f"💳 Required: <code>{cost:,}</code> credits\n"
                f"💰 Balance: <code>{bal:,}</code> credits\n\n"
                "💡 Rate: <b>3 Lines = 1 Credit</b>\n"
                "📩 Use <b>💳 Top-Up / Prices</b>.",
                reply_markup=json.dumps({"inline_keyboard": [[{"text": "💳 Top-Up Now", "callback_data": "user:topup"}]]}))
            return
        ok, new_bal = deduct_credit(user_id, cost)
        if not ok: return
        send_msg(chat_id, f"💳 <b>Deducted:</b> <code>{cost:,}</code> cr\n💰 <b>Balance:</b> <code>{new_bal:,}</code> cr")
        log_history(user_id, f"Generated {send_lines:,} lines from {name} (-{cost:,} cr)")

    send_msg(chat_id, f"📦 <b>Preparing {icon} {name}.txt</b>\n📄 Lines: <b>{send_lines:,}</b>")

    for old in PARTS_DIR.glob(f"*{name}_{chat_id}_part*.txt"): old.unlink()
    part_num = 1; parts_sent = total_sent = 0
    buffer = []

    def flush(lines, pnum):
        nonlocal parts_sent, total_sent
        part_path = PARTS_DIR / f"{name}_{chat_id}_part{pnum:02d}.txt"
        with open(part_path, "w", errors="replace") as pf:
            pf.write("\n".join(lines) + "\n")
        sz = part_path.stat().st_size
        if sz > MAX_DOC_SIZE:
            zp = PARTS_DIR / f"{name}_{chat_id}_part{pnum:02d}.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.write(part_path, arcname=f"{name}_part{pnum:02d}.txt")
            send_doc(chat_id, zp, f"🗜️ <b>{name}_part{pnum:02d}.zip</b>\n📄 {len(lines):,} lines (zipped)")
            zp.unlink()
        else:
            send_doc(chat_id, part_path, f"{icon} <b>{name}_part{pnum:02d}.txt</b>\n📄 {len(lines):,} lines")
        part_path.unlink()
        parts_sent += 1; total_sent += len(lines)

    for line in taken:
        buffer.append(line)
        if len(buffer) >= DEFAULT_CHUNK_LINES:
            flush(buffer, part_num); part_num += 1; buffer = []
    if buffer: flush(buffer, part_num)

    if remaining:
        with open(p, "w", errors="replace") as pf:
            pf.write("\n".join(remaining) + "\n")
    else:
        p.unlink()
        send_msg(ADMIN_ID, f"⚠️ <b>STOCK ALERT:</b> <code>{name}.txt</code> is now empty!")

    if not delete_original and user_id is not None:
        udir = USERDIR / str(user_id)
        udir.mkdir(exist_ok=True)
        with open(udir / f"claimed_{name}.txt", "a", errors="replace") as cf:
            cf.write("\n".join(taken) + "\n")

    send_msg(chat_id, f"✅ <b>Done!</b>\n📦 Parts: <b>{parts_sent}</b>\n📝 Total sent: <b>{total_sent:,}</b>\n📊 Remaining stock: <b>{len(remaining):,}</b> lines")

def parse_bucket_args(text):
    parts = text.split()
    if len(parts) < 2: return None, DEFAULT_CHUNK_LINES, False, False, None
    bucket = parts[1].strip().lower()
    lines = DEFAULT_CHUNK_LINES
    rand = False; unique = False; keyword = None
    for p in parts[2:]:
        if p.isdigit(): lines = max(1, int(p.replace(",", "")))
        elif p.lower() == "rand": rand = True
        elif p.lower() == "unique": unique = True
        elif p.lower().startswith("filter:"): keyword = p.split(":", 1)[1]
    return bucket, lines, rand, unique, keyword

def receipt_keyboard(user_id):
    return json.dumps({"inline_keyboard": [
        [{"text": "✅ Approve ₱50 (20k)", "callback_data": f"receipt|ok|{user_id}|20000"},
         {"text": "✅ Approve ₱100 (50k)", "callback_data": f"receipt|ok|{user_id}|50000"}],
        [{"text": "✅ Approve ₱150 (100k)", "callback_data": f"receipt|ok|{user_id}|100000"},
         {"text": "✏️ Custom Credit", "callback_data": f"receipt|custom|{user_id}|0"}],
        [{"text": "❌ Reject", "callback_data": f"receipt|no|{user_id}|0"},
         {"text": "🚫 Fake (Ban)", "callback_data": f"receipt|ban|{user_id}|0"}]
    ]})

def do_url_remover(chat_id, src_path: Path, is_admin: bool, user_id=None):
    if not is_admin and user_id is not None:
        bal = get_credit(user_id)
        if bal < URL_REMOVER_COST:
            send_msg(chat_id,
                f"❌ <b>Not enough credits.</b>\nURL Remover costs <b>{URL_REMOVER_COST} credits</b> per file.\nBalance: <code>{bal:,}</code>",
                reply_markup=json.dumps({"inline_keyboard": [[{"text": "💳 Top-Up Now", "callback_data": "user:topup"}]]}))
            return
        ok, nb = deduct_credit(user_id, URL_REMOVER_COST)
        if not ok: return
        send_msg(chat_id, f"💳 Deducted <b>{URL_REMOVER_COST}</b> credits for URL Remover.\n💰 Remaining: <code>{nb:,}</code>")
        log_history(user_id, f"Used URL Remover (-{URL_REMOVER_COST} cr)")

    cleaned = []
    def process_lines(lines_iter):
        for raw in lines_iter:
            l = raw.strip()
            if not l: continue
            c = clean_for_remover(l)
            if not c: continue
            low = c.lower()
            if ":" not in c: continue
            if "http" in low or "www." in low or ".com/" in low: continue
            u, p = c.split(":", 1)
            if not u or not p: continue
            if ("@" in u and any(d in low for d in ("@gmail.com", "@yahoo.", "@hotmail."))) \
               or re.match(r"^\+?[0-9]{7,15}:", c) \
               or ("@" not in u and "garena" in low):
                cleaned.append(c)

    if zipfile.is_zipfile(src_path):
        with tempfile.TemporaryDirectory() as tmpd:
            with zipfile.ZipFile(src_path) as z: z.extractall(tmpd)
            for root, _, files in os.walk(tmpd):
                for fn in files:
                    p = Path(root) / fn
                    try:
                        with open(p, "r", errors="replace") as f:
                            process_lines(f)
                    except Exception: pass
    else:
        with open(src_path, "r", errors="replace") as f:
            process_lines(f)

    cleaned = list(dict.fromkeys(cleaned))
    if not cleaned:
        send_msg(chat_id, "❌ No valid <code>user:pass</code> or <code>email:pass</code> found after removing URLs.")
        return

    out_path = PARTS_DIR / f"cleaned_{chat_id}_{int(time.time())}.txt"
    with open(out_path, "w", errors="replace") as pf:
        pf.write("\n".join(cleaned) + "\n")

    send_doc(chat_id, out_path, f"🧹 <b>URL Removed</b>\n📄 <b>{len(cleaned):,}</b> clean lines\n✅ gmail/yahoo/hotmail/number/garena only")
    out_path.unlink(missing_ok=True)

def main():
    print("🤖 Bot started. Admin:", ADMIN_ID, flush=True)
    offset = 0
    while True:
        try:
            r = requests.get(f"{API}/getUpdates", params={"offset": offset, "timeout": 30}, timeout=40).json()
            for upd in r.get("result", []):
                offset = upd["update_id"] + 1

                # === CALLBACKS ===
                if "callback_query" in upd:
                    cb = upd["callback_query"]; cb_id = cb["id"]
                    chat_id = cb["message"]["chat"]["id"]; msg_id = cb["message"]["message_id"]
                    data = cb.get("data", ""); is_admin = (chat_id == ADMIN_ID)

                    if data.startswith("receipt|") and is_admin:
                        parts = data.split("|"); action, target_uid, credits = parts[1], int(parts[2]), int(parts[3])
                        if action == "ok":
                            new_bal = add_credit(target_uid, credits)
                            answer_cb(cb_id, f"Approved +{credits:,}")
                            send_msg(chat_id, f"✅ Approved <b>{credits:,}</b> credits for <code>{target_uid}</code>.")
                            send_msg(target_uid, f"✅ <b>TOP-UP APPROVED!</b>\n💳 +{credits:,}\n💰 Balance: <code>{new_bal:,}</code>")
                        elif action == "custom":
                            s = load_admin_state(); s["await_custom_uid"] = target_uid; save_admin_state(s)
                            answer_cb(cb_id, "Send custom amount")
                            send_msg(chat_id, f"✏️ Send the credit amount for <code>{target_uid}</code> (e.g. <code>35000</code>).")
                        elif action == "ban":
                            ban_user(target_uid)
                            answer_cb(cb_id, "Banned!")
                            send_msg(chat_id, f"🚫 <b>User <code>{target_uid}</code> permanently banned.</b>")
                            send_msg(target_uid, "🚫 <b>ACCOUNT BANNED</b>\nPermanently banned for fake receipt.")
                        else:
                            answer_cb(cb_id, "Rejected")
                            send_msg(chat_id, f"❌ Rejected receipt of <code>{target_uid}</code>.")
                            send_msg(target_uid, "❌ <b>Top-Up Rejected.</b>")
                        continue

                    if is_admin:
                        if data == "stats":
                            answer_cb(cb_id); edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                        elif data == "list":
                            answer_cb(cb_id); edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN BUCKETS"), reply_markup=admin_keyboard())
                        elif data == "clear":
                            answer_cb(cb_id, "Cleared!"); handle_admin_clear(chat_id)
                        elif data == "help":
                            answer_cb(cb_id); send_help(chat_id, True)
                        elif data == "ref_toggle":
                            answer_cb(cb_id)
                            rs = load_ref_state(); rs["on"] = not rs.get("on", True); save_ref_state(rs)
                            status = "ON ✅" if rs["on"] else "OFF ❌"
                            edit_msg(chat_id, msg_id, build_stats(OUTDIR, "ADMIN STATS"), reply_markup=admin_keyboard())
                            send_msg(chat_id, f"🤝 Referral system is now <b>{status}</b>.")
                        elif data == "broadcast":
                            answer_cb(cb_id); s = load_admin_state(); s["await_broadcast"] = True; save_admin_state(s)
                            send_msg(chat_id, "📢 <b>BROADCAST</b>\nSend the message to broadcast. Type /cancel to cancel.")
                        elif data == "maint":
                            answer_cb(cb_id); m = load_maint(); new_st = not m.get("on", False); m["on"] = new_st; save_maint(m)
                            send_msg(chat_id, f"🛠️ Maintenance mode: <b>{'ON 🔧' if new_st else 'OFF ✅'}</b>.")
                        elif data == "givecredit":
                            answer_cb(cb_id); s = load_admin_state(); s["await_give"] = True; save_admin_state(s)
                            send_msg(chat_id, "💳 <b>GIVE CREDITS</b>\nFormat: <code>user_id amount</code>")
                        elif data == "banned":
                            answer_cb(cb_id); b = load_banned()
                            send_msg(chat_id, "🚫 <b>BANNED USERS</b>\n\n" + ("\n".join(f"🆔 <code>{u}</code>" for u in b) if b else "No banned users."))
                        elif data == "users":
                            answer_cb(cb_id); c = load_credits(); profiles = load_profiles()
                            if not c: send_msg(chat_id, "👥 <b>No users yet.</b>")
                            else:
                                txt = "👥 <b>USERS & CREDITS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for u, b in c.items():
                                    prof = profiles.get(str(u), {})
                                    uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                                    txt += f"🆔 <code>{u}</code> — {uname} — <b>{b:,}</b> cr\n"
                                send_msg(chat_id, txt)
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
                        elif data == "user:urlremover":
                            answer_cb(cb_id)
                            fs = load_feedback_state(); fs[str(chat_id)] = "urlremover"; save_feedback_state(fs)
                            send_msg(chat_id, f"🧹 <b>URL REMOVER</b>\n\nSend your <code>.txt</code> or <code>.zip</code> file (max 20MB).\nCost: <b>{URL_REMOVER_COST} credits</b> per file.\nType /cancel to cancel.")
                        elif data == "user:daily":
                            answer_cb(cb_id); d = load_daily(); last = d.get(str(chat_id), 0); now = int(time.time())
                            if now - last < 86400:
                                rem = 86400 - (now - last)
                                send_msg(chat_id, f"⏳ Daily bonus already claimed.\nCome back in <b>{rem//3600}h {(rem%3600)//60}m</b>.")
                            else:
                                d[str(chat_id)] = now; save_daily(d); nb = add_credit(chat_id, DAILY_BONUS)
                                send_msg(chat_id, f"🎁 <b>DAILY BONUS CLAIMED!</b>\n💳 +{DAILY_BONUS} credits\n💰 Balance: <code>{nb:,}</code>")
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
                            if not load_ref_state().get("on", True):
                                send_msg(chat_id, "⚠️ Referral program is currently disabled.")
                            else:
                                ref_link = f"https://t.me/share/url?url=https://t.me/logssplit?start={chat_id}"
                                send_msg(chat_id, f"🤝 <b>REFER & EARN</b>\n\nShare your link. Both get <b>{REF_BONUS} credits</b>!\n\n🔗 <code>{ref_link}</code>")
                        elif data == "user:feedback":
                            answer_cb(cb_id); set_await_feedback(chat_id, True)
                            send_msg(chat_id, "📝 <b>SEND FEEDBACK</b>\n\nType your feedback now. Type /cancel to cancel.")
                        elif data.startswith("user:"):
                            b = data.split(":", 1)[1]
                            answer_cb(cb_id, f"Choose amount for {b}...")
                            edit_msg(chat_id, msg_id,
                                f"📦 <b>GENERATE {BUCKET_ICONS.get(b,'📄')} {b.upper()}</b>\n━━━━━━━━━━━━━━━━━━━━\n\nSelect lines:\n💎 Rate: <b>3 Lines = 1 Credit</b>",
                                reply_markup=amount_keyboard(b))
                        elif data.startswith("gen|"):
                            parts = data.split("|"); bucket = parts[1]; lines = int(parts[2])
                            cost = (lines + LINES_PER_CREDIT - 1) // LINES_PER_CREDIT; bal = get_credit(chat_id)
                            answer_cb(cb_id, f"{lines:,} lines = {cost:,} cr")
                            confirm_kb = json.dumps({"inline_keyboard": [[
                                {"text": f"✅ Confirm ({cost:,} cr)", "callback_data": f"confirm|{bucket}|{lines}"},
                                {"text": "❌ Cancel", "callback_data": "user:stats"}]]})
                            edit_msg(chat_id, msg_id,
                                "📦 <b>CONFIRM GENERATE</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
                                f"📂 Bucket: {BUCKET_ICONS.get(bucket,'📄')} {bucket}.txt\n"
                                f"📄 Lines: <code>{lines:,}</code>\n"
                                f"💳 Cost: <code>{cost:,}</code> credits\n"
                                f"💰 Balance: <code>{bal:,}</code> credits\n\nTap Confirm to proceed.",
                                reply_markup=confirm_kb)
                        elif data.startswith("confirm|"):
                            parts = data.split("|"); bucket = parts[1]; lines = int(parts[2])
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

                # === MESSAGES ===
                msg = upd.get("message") or upd.get("edited_message")
                if not msg: continue
                chat_id = msg["chat"]["id"]; user_info = msg.get("from", {})
                if user_info: update_profile(user_info)
                message_id = msg.get("message_id"); is_admin = (chat_id == ADMIN_ID)

                text = msg.get("text", "").strip()

                if text.startswith("/start ") and not is_admin:
                    ref_uid = text.split(" ", 1)[1].strip()
                    if ref_uid.isdigit() and ref_uid != str(chat_id):
                        if not load_ref_state().get("on", True):
                            send_msg(chat_id, "⚠️ Referral program is currently disabled.")
                        else:
                            refs = load_refs()
                            if str(chat_id) not in refs:
                                refs[str(chat_id)] = ref_uid; save_refs(refs)
                                add_credit(chat_id, REF_BONUS)
                                add_credit(int(ref_uid), REF_BONUS)
                                send_msg(chat_id, f"🎉 Referral bonus! +{REF_BONUS} credits added.")
                                send_msg(int(ref_uid), f"🤝 Your referral joined! +{REF_BONUS} credits added.")

                if not is_admin and is_banned(chat_id):
                    send_msg(chat_id, "🚫 <b>You are permanently banned.</b>"); continue

                fb_state = load_feedback_state().get(str(chat_id))
                await_url_remover = (not is_admin and fb_state == "urlremover")

                if text == "/cancel":
                    if fb_state in (True, "urlremover"):
                        s = load_feedback_state(); s.pop(str(chat_id), None); save_feedback_state(s)
                        send_msg(chat_id, "❌ Cancelled.")
                    continue

                if is_admin:
                    s = load_admin_state()
                    if s.get("await_custom_uid") and text and not text.startswith("/"):
                        try:
                            amt = int(text.replace(",", ""))
                            uid = s.pop("await_custom_uid"); save_admin_state(s)
                            nb = add_credit(uid, amt)
                            send_msg(chat_id, f"✅ Added custom <b>{amt:,}</b> credits to <code>{uid}</code>.")
                            send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,}\n💰 Balance: <code>{nb:,}</code>")
                        except Exception:
                            send_msg(chat_id, "❌ Invalid amount. Send a number or /cancel.")
                        continue
                    if s.get("await_broadcast") and text:
                        s["await_broadcast"] = False; save_admin_state(s)
                        c = load_credits(); sent = 0
                        for uid in c.keys():
                            send_msg(uid, f"📢 <b>ANNOUNCEMENT</b>\n\n{text}"); sent += 1
                        send_msg(chat_id, f"✅ Broadcast sent to <b>{sent}</b> users.")
                        continue
                    if s.get("await_give"):
                        parts = text.split()
                        if len(parts) == 2:
                            try:
                                uid, amt = int(parts[0]), int(parts[1].replace(",", ""))
                                nb = add_credit(uid, amt)
                                s["await_give"] = False; save_admin_state(s)
                                send_msg(chat_id, f"✅ Added <b>{amt:,}</b> credits to <code>{uid}</code>.\nBalance: <b>{nb:,}</b>")
                                send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,}\n💰 Balance: <code>{nb:,}</code>")
                            except Exception: send_msg(chat_id, "❌ Invalid format.")
                        else: send_msg(chat_id, "❌ Use: <code>user_id amount</code>")
                        continue

                if not is_admin and is_await_feedback(chat_id):
                    fb_text = text
                    if fb_text:
                        s = load_feedback_state(); s.pop(str(chat_id), None); save_feedback_state(s)
                        send_msg(chat_id, "✅ Feedback sent to admin.")
                        send_msg(ADMIN_ID, f"📝 <b>NEW FEEDBACK</b>\n👤 <code>{chat_id}</code>\n💬 {fb_text}")
                        continue

                if "photo" in msg:
                    file_id = msg["photo"][-1]["file_id"]
                    if is_admin:
                        if download_file(file_id, QR_FILE): send_msg(chat_id, "✅ <b>QR uploaded!</b>")
                        else: send_msg(chat_id, "❌ Failed to save QR.")
                    else:
                        send_msg(chat_id, "⏳ <b>Sending receipt to admin...</b>")
                        tmp = Path(f"receipt_{chat_id}_{int(time.time())}.jpg")
                        if download_file(file_id, tmp):
                            prof = get_profile(chat_id); uname = f"@{prof.get('username')}" if prof.get("username") else "No username"
                            fullname = prof.get("full_name", "Unknown")
                            caption = (f"🧾 <b>NEW TOP-UP RECEIPT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                       f"👤 Name: {fullname}\n🔗 Username: {uname}\n🆔 User ID: <code>{chat_id}</code>\n"
                                       f"👤 Profile: <a href='tg://user?id={chat_id}'>Click to view</a>\n━━━━━━━━━━━━━━━━━━━━\nApprove:")
                            try:
                                with open(tmp, "rb") as f:
                                    requests.post(f"{API}/sendPhoto", data={"chat_id": ADMIN_ID, "caption": caption, "parse_mode": "HTML", "reply_markup": receipt_keyboard(chat_id)}, files={"photo": f}, timeout=60)
                            except Exception: pass
                            tmp.unlink(missing_ok=True)
                            send_msg(chat_id, "✅ Receipt sent to admin. Wait for approval.")
                        else: send_msg(chat_id, "❌ Failed to process receipt.")
                    continue

                if "document" in msg:
                    doc = msg["document"]; fname = doc.get("file_name", "upload.txt"); fsize = doc.get("file_size", 0)
                    if fsize > 20 * 1024 * 1024: send_msg(chat_id, "❌ Max 20MB."); continue

                    if await_url_remover:
                        send_msg(chat_id, f"⏳ <b>Downloading</b> <code>{fname}</code> for URL Remover...")
                        tmp = Path(f"urlrem_{chat_id}_{int(time.time())}_{fname}")
                        if not download_file(doc["file_id"], tmp):
                            send_msg(chat_id, "❌ Download failed."); continue
                        s = load_feedback_state(); s.pop(str(chat_id), None); save_feedback_state(s)
                        do_url_remover(chat_id, tmp, is_admin=False, user_id=chat_id)
                        tmp.unlink(missing_ok=True)
                        if message_id: delete_msg(chat_id, message_id)
                        continue

                    if not is_admin:
                        send_msg(chat_id, "⚠️ <b>GEN ONLY</b>\nUploads disabled for members.\nUse 🧹 URL Remover if you want to clean a file.")
                        continue

                    send_msg(chat_id, f"⏳ <b>Downloading</b> <code>{fname}</code> ({fsize/(1024*1024):.2f} MB)...")
                    tmp = Path(f"upload_{int(time.time())}_{fname}")
                    if not download_file(doc["file_id"], tmp): send_msg(chat_id, "❌ Download failed."); continue
                    send_msg(chat_id, "⚙️ <b>Processing...</b> (URL Remover + Dedup + Classify)")
                    n, d = process_file(tmp, OUTDIR, SEEN_ADMIN)
                    summary = f"✅ <b>PROCESSING COMPLETE!</b>\n━━━━━━━━━━━━━━━━━━━━\n🆕 New unique: {n:,}\n♻️ Duplicates: {d:,}\n━━━━━━━━━━━━━━━━━━━━\n"
                    for b in BUCKETS:
                        p = OUTDIR / f"{b}.txt"
                        if p.exists():
                            c = sum(1 for _ in open(p, errors="replace"))
                            if c > 0: summary += f"{BUCKET_ICONS.get(b,'📄')} <code>{b}.txt</code>: <b>{c:,}</b>\n"
                    send_msg(chat_id, summary, reply_markup=admin_keyboard())
                    try: tmp.unlink()
                    except Exception: pass
                    if message_id: delete_msg(chat_id, message_id)
                    continue

                if not text: continue

                if is_admin and text.startswith("/givecredit"):
                    parts = text.split()
                    if len(parts) >= 3:
                        try:
                            uid, amt = int(parts[1]), int(parts[2].replace(",", ""))
                            nb = add_credit(uid, amt)
                            send_msg(chat_id, f"✅ Added <b>{amt:,}</b> credits to <code>{uid}</code>.")
                            send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,}\n💰 Balance: <code>{nb:,}</code>")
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
                    send_msg(chat_id, "🚫 <b>BANNED USERS</b>\n\n" + ("\n".join(f"🆔 <code>{u}</code>" for u in b) if b else "None."))
                    continue
                if is_admin and text.startswith("/broadcast "):
                    bmsg = text.split(" ", 1)[1]
                    c = load_credits(); sent = 0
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
                        send_msg(chat_id, f"🤝 Referral system: <b>{'ON ✅' if rs['on'] else 'OFF ❌'}</b>", reply_markup=admin_keyboard())
                    else:
                        send_msg(chat_id, "Usage: <code>/referral on</code> or <code>/referral off</code>")
                    continue
                if is_admin and text == "/users":
                    c = load_credits(); profiles = load_profiles()
                    if not c: send_msg(chat_id, "👥 No users yet.")
                    else:
                        txt = "👥 <b>USERS & CREDITS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for u, b in c.items():
                            prof = profiles.get(str(u), {})
                            uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                            txt += f"🆔 <code>{u}</code> — {uname} — <b>{b:,}</b> cr\n"
                        send_msg(chat_id, txt)
                    continue
                if is_admin and text == "/urlremover":
                    fs = load_feedback_state(); fs[str(chat_id)] = "urlremover"; save_feedback_state(fs)
                    send_msg(chat_id, "🧹 <b>URL REMOVER (ADMIN)</b>\nSend a .txt file to clean URLs (free for admin).")
                    continue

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
                elif text == "/urlremover" and not is_admin:
                    fs = load_feedback_state(); fs[str(chat_id)] = "urlremover"; save_feedback_state(fs)
                    send_msg(chat_id, f"🧹 <b>URL REMOVER</b>\nSend your <code>.txt</code> or <code>.zip</code> file (max 20MB).\nCost: <b>{URL_REMOVER_COST} credits</b> per file.")
                elif text == "/daily" and not is_admin:
                    d = load_daily(); last = d.get(str(chat_id), 0); now = int(time.time())
                    if now - last < 86400:
                        rem = 86400 - (now - last)
                        send_msg(chat_id, f"⏳ Already claimed. Try again in {rem//3600}h {(rem%3600)//60}m.")
                    else:
                        d[str(chat_id)] = now; save_daily(d); nb = add_credit(chat_id, DAILY_BONUS)
                        send_msg(chat_id, f"🎁 <b>DAILY BONUS!</b>\n💳 +{DAILY_BONUS} credits\n💰 Balance: <code>{nb:,}</code>")
                elif text == "/ref" and not is_admin:
                    if not load_ref_state().get("on", True):
                        send_msg(chat_id, "⚠️ Referral program is currently disabled.")
                    else:
                        ref_link = f"https://t.me/share/url?url=https://t.me/logssplit?start={chat_id}"
                        send_msg(chat_id, f"🤝 <b>REFER & EARN</b>\n\nShare link to earn <b>{REF_BONUS} credits</b> per friend:\n🔗 <code>{ref_link}</code>")
                elif text == "/history" and not is_admin:
                    h = load_history().get(str(chat_id), [])
                    if not h: send_msg(chat_id, "📜 No history yet.")
                    else:
                        txt = "📜 <b>YOUR HISTORY</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                        for item in reversed(h[-10:]):
                            ts = time.strftime("%m/%d %H:%M", time.localtime(item["time"]))
                            txt += f"• <code>{ts}</code> — {item['action']}\n"
                        send_msg(chat_id, txt)
                elif text == "/feedback":
                    if is_admin: send_msg(chat_id, "You are admin.")
                    else: set_await_feedback(chat_id, True); send_msg(chat_id, "📝 Type feedback now. /cancel to cancel.")
                elif text == "/clear" and is_admin: handle_admin_clear(chat_id)
                elif text in ("/stats", "/list"):
                    send_msg(chat_id, build_stats(OUTDIR, "ADMIN STATS" if is_admin else "AVAILABLE STOCK", None if is_admin else chat_id), reply_markup=admin_keyboard() if is_admin else user_keyboard(chat_id))
                elif text == "/mystats":
                    send_msg(chat_id, build_stats(OUTDIR, "AVAILABLE STOCK", chat_id, show_stock=False), reply_markup=user_keyboard(chat_id))
                elif text.startswith("/get"):
                    if not is_admin and load_maint().get("on"):
                        send_msg(chat_id, "🛠️ Under maintenance. Please wait."); continue
                    bucket, lines, rand, unique, kw = parse_bucket_args(text)
                    if not bucket: send_msg(chat_id, "📌 Usage: <code>/get gmail 50000 [rand] [unique] [filter:word]</code>"); continue
                    p = OUTDIR / f"{bucket}.txt"
                    if p.exists() and p.stat().st_size > 0:
                        chunk_and_send(chat_id, p, bucket, lines, delete_original=is_admin, cost_credits=not is_admin, user_id=None if is_admin else chat_id, rand=rand, unique=unique, keyword=kw)
                    else: send_msg(chat_id, f"❌ <code>{bucket}.txt</code> not found.")
                elif text.startswith("/split"):
                    if not is_admin: send_msg(chat_id, "⛔ Admin only."); continue
                    bucket, lines, rand, unique, kw = parse_bucket_args(text)
                    if not bucket: send_msg(chat_id, "📌 Usage: <code>/split garena 50000</code>"); continue
                    p = OUTDIR / f"{bucket}.txt"
                    if p.exists() and p.stat().st_size > 0:
                        chunk_and_send(chat_id, p, bucket, lines, delete_original=False, cost_credits=False, rand=rand, unique=unique, keyword=kw)
                    else: send_msg(chat_id, f"❌ <code>{bucket}.txt</code> not found.")
                else: send_msg(chat_id, "❓ Unknown command. Try /start or /help.")
        except Exception as e:
            print("Error:", e, flush=True); time.sleep(3)
        time.sleep(1)

if __name__ == "__main__":
    main()