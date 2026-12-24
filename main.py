import os
import re
import time
import json
import zipfile
import tempfile
import requests
from pathlib import Path

# ============ CONFIG ============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9179770770:AAEQmIt4y2iByo4Fbu8S18YO-6vUkASMHfg")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7266947118"))
CHANNEL_URL = "https://t.me/txtwithinfo"
TOPUP_CONTACT = "removeingdupAndUrl_bot"

OUTDIR = Path("split_logs")
USERDIR = Path("user_logs")
PARTS_DIR = Path("parts_logs")
SEEN_ADMIN = Path(".seen_admin.txt")
CREDITS_FILE = Path("credits.json")
TUTORIAL_FILE = Path(".tutorial_done.json")
QR_FILE = Path("qr.jpg")
FEEDBACK_STATE = Path(".feedback_state.json")

DEFAULT_CHUNK_LINES = 50000
CREDITS_PER_LINE = 5  # 5 lines = 1 credit
# ================================

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
for d in (OUTDIR, USERDIR, PARTS_DIR):
    d.mkdir(exist_ok=True)

BUCKETS = ["gmail", "yahoo", "hotmail", "garena", "numberpass"]
BUCKET_ICONS = {
    "gmail": "📧",
    "yahoo": "💌",
    "hotmail": "📨",
    "garena": "🎮",
    "numberpass": "📱",
}

# ---------- Telegram Helpers ----------
def send_msg(chat_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if reply_markup:
        data["reply_markup"] = reply_markup
    try:
        requests.post(f"{API}/sendMessage", data=data, timeout=15)
    except Exception as e:
        print("send_msg:", e, flush=True)

def edit_msg(chat_id, message_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if reply_markup:
        data["reply_markup"] = reply_markup
    try:
        requests.post(f"{API}/editMessageText", data=data, timeout=15)
    except Exception as e:
        print("edit_msg:", e, flush=True)

def delete_msg(chat_id, message_id):
    try:
        requests.post(f"{API}/deleteMessage", data={"chat_id": chat_id, "message_id": message_id}, timeout=10)
    except Exception as e:
        print("delete_msg:", e, flush=True)

def answer_cb(cb_id, text=""):
    try:
        requests.post(f"{API}/answerCallbackQuery", data={"callback_query_id": cb_id, "text": text}, timeout=10)
    except Exception:
        pass

def send_doc(chat_id, filepath, caption=""):
    try:
        with open(filepath, "rb") as f:
            requests.post(
                f"{API}/sendDocument",
                data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"},
                files={"document": f},
                timeout=120
            )
    except Exception as e:
        print("send_doc:", e, flush=True)

def download_file(file_id, dest):
    try:
        r = requests.get(f"{API}/getFile", params={"file_id": file_id}, timeout=30).json()
        if not r.get("ok"):
            return False
        url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{r['result']['file_path']}"
        with requests.get(url, stream=True, timeout=300) as res:
            res.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in res.iter_content(8192):
                    f.write(chunk)
        return True
    except Exception as e:
        print("download_file:", e, flush=True)
        return False

# ---------- Credits ----------
def load_credits():
    if not CREDITS_FILE.exists():
        return {}
    try:
        return json.loads(CREDITS_FILE.read_text())
    except Exception:
        return {}

def save_credits(c):
    CREDITS_FILE.write_text(json.dumps(c, indent=2))

def get_credit(user_id):
    return load_credits().get(str(user_id), 0)

def add_credit(user_id, amount):
    c = load_credits()
    c[str(user_id)] = c.get(str(user_id), 0) + amount
    save_credits(c)
    return c[str(user_id)]

def deduct_credit(user_id, amount):
    c = load_credits()
    bal = c.get(str(user_id), 0)
    if bal < amount:
        return False, bal
    c[str(user_id)] = bal - amount
    save_credits(c)
    return True, c[str(user_id)]

def load_tutorial_done():
    if not TUTORIAL_FILE.exists():
        return []
    try:
        return json.loads(TUTORIAL_FILE.read_text())
    except Exception:
        return []

def mark_tutorial_done(user_id):
    done = load_tutorial_done()
    if str(user_id) not in done:
        done.append(str(user_id))
        TUTORIAL_FILE.write_text(json.dumps(done))

# ---------- Feedback State ----------
def load_feedback_state():
    if not FEEDBACK_STATE.exists():
        return {}
    try:
        return json.loads(FEEDBACK_STATE.read_text())
    except Exception:
        return {}

def save_feedback_state(s):
    FEEDBACK_STATE.write_text(json.dumps(s, indent=2))

def set_await_feedback(user_id, value=True):
    s = load_feedback_state()
    s[str(user_id)] = value
    save_feedback_state(s)

def is_await_feedback(user_id):
    return load_feedback_state().get(str(user_id), False)

# ---------- Auto-remove URL ----------
URL_RE = re.compile(r"(?:https?://|www\.|t\.me/|telegram\.me/)\S+", re.IGNORECASE)

def strip_urls(text: str) -> str:
    return URL_RE.sub("", text).strip()

# ---------- Core Logic ----------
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

# ---------- UI Builders ----------
def admin_keyboard():
    return json.dumps({"inline_keyboard": [
        [{"text": "📊 Stats", "callback_data": "stats"}, {"text": "📁 Buckets", "callback_data": "list"}],
        [{"text": "👥 Users & Credits", "callback_data": "users"}, {"text": "🧹 Clear All", "callback_data": "clear"}],
        [{"text": "📢 Feedback Channel", "url": CHANNEL_URL}, {"text": "❓ Help", "callback_data": "help"}]
    ]})

def user_keyboard(user_id):
    return json.dumps({"inline_keyboard": [
        [{"text": "📧 Gmail", "callback_data": "user:gmail"}, {"text": "💌 Yahoo", "callback_data": "user:yahoo"}],
        [{"text": "📨 Hotmail", "callback_data": "user:hotmail"}, {"text": "🎮 Garena", "callback_data": "user:garena"}],
        [{"text": "📱 NumberPass", "callback_data": "user:numberpass"}],
        [{"text": "💳 Top-Up / Prices", "callback_data": "user:topup"}],
        [{"text": "📊 My Stats", "callback_data": "user:stats"}, {"text": "📖 Tutorial", "callback_data": "user:tutorial"}],
        [{"text": "🗑️ Clear Mine", "callback_data": "user:clear"}],
        [{"text": "📝 Send Feedback", "callback_data": "user:feedback"}],
        [{"text": "📢 Feedback — Click Here", "url": CHANNEL_URL}]
    ]})

# ---------- Price / Tutorial ----------
def send_price_list(chat_id):
    text = (
        "💰 <b>PRICE LIST — CREDIT TOP-UP</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "💳 <b>CREDIT TOP-UP</b>\n"
        "✅ <b>₱50</b> = 50,000 Lines (10,000 Credits)\n"
        "✅ <b>₱100</b> = 100,000 Lines (20,000 Credits)\n\n"
        "💎 <b>RATE</b>\n"
        "✅ <b>5 Lines = 1 Credit</b>\n\n"
        "📌 <b>SAMPLE COMPUTATION</b>\n"
        "• 5 Lines = 1 Credit\n"
        "• 500 Lines = 100 Credits\n"
        "• 50,000 Lines = 10,000 Credits\n"
        "• 100,000 Lines = 20,000 Credits\n\n"
        f"✉️ <b>TOP UP DIRECTLY:</b> @{TOPUP_CONTACT}\n"
        "➡️ Pindutin ang <b>💳 Top-Up</b> para sa QR at instructions."
    )
    send_msg(chat_id, text, reply_markup=user_keyboard(chat_id))

def send_topup(chat_id, user_id):
    if QR_FILE.exists():
        try:
            with open(QR_FILE, "rb") as f:
                requests.post(
                    f"{API}/sendPhoto",
                    data={
                        "chat_id": chat_id,
                        "caption": (
                            "💳 <b>TOP-UP PAYMENT</b>\n"
                            "━━━━━━━━━━━━━━━━━━━━\n\n"
                            "✅ <b>₱50</b> = 50,000 Lines (10,000 Credits)\n"
                            "✅ <b>₱100</b> = 100,000 Lines (20,000 Credits)\n\n"
                            "1. Scan the QR code and pay.\n"
                            "2. Send the receipt photo here.\n"
                            "3. Wait for admin approval.\n\n"
                            f"✉️ Direct contact: @{TOPUP_CONTACT}"
                        ),
                        "parse_mode": "HTML"
                    },
                    files={"photo": f},
                    timeout=60
                )
            return
        except Exception as e:
            print("send_topup qr:", e, flush=True)
    send_msg(chat_id,
        "💳 <b>TOP-UP PAYMENT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "✅ <b>₱50</b> = 50,000 Lines (10,000 Credits)\n"
        "✅ <b>₱100</b> = 100,000 Lines (20,000 Credits)\n\n"
        "⚠️ Admin hasn't uploaded a QR code yet.\n"
        f"Please contact @{TOPUP_CONTACT} to top up.\n\n"
        "After paying, send your receipt photo here."
    )

def send_tutorial(chat_id, user_id=None):
    bal = get_credit(user_id) if user_id else 0
    text = (
        "📖 <b>HOW TO USE — TUTORIAL</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "1️⃣ <b>Top-Up Credits</b>\n"
        "   • ₱50 = 50,000 lines (10,000 credits)\n"
        "   • ₱100 = 100,000 lines (20,000 credits)\n"
        "   • Tap <b>💳 Top-Up / Prices</b> to see QR.\n\n"
        "2️⃣ <b>Send a .txt or .zip file</b>\n"
        "   • Max 20MB per file.\n"
        "   • Auto-sorted into: gmail, yahoo, hotmail, garena, numberpass.\n\n"
        "3️⃣ <b>Generate Lines</b>\n"
        "   • Tap a bucket button or send:\n"
        "     <code>/get gmail 50000</code>\n"
        "     <code>/get garena 100000</code>\n"
        "   • <b>5 Lines = 1 Credit</b> deducted automatically.\n\n"
        "4️⃣ <b>Auto-Delete & URL Clean</b>\n"
        "   • URLs removed from every line.\n"
        "   • Sent files auto-deleted from bot.\n\n"
        "5️⃣ <b>Need Help?</b>\n"
        f"   • Top-Up: @{TOPUP_CONTACT}\n"
        f"   • Feedback: {CHANNEL_URL}\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"💳 <b>Your Credits:</b> <code>{bal:,}</code>"
    )
    send_msg(chat_id, text, reply_markup=user_keyboard(user_id) if user_id else None)

def build_stats(outdir: Path, title, user_id=None):
    lines = [f"📊 <b>{title}</b>", "━━━━━━━━━━━━━━━━━━━━"]
    if user_id is not None:
        lines.append(f"💳 <b>Credits:</b> <code>{get_credit(user_id):,}</code>")
        lines.append("━━━━━━━━━━━━━━━━━━━━")
    total = 0
    any_data = False
    for b in BUCKETS:
        p = outdir / f"{b}.txt"
        if p.exists():
            c = sum(1 for _ in open(p, errors="replace"))
            if c > 0:
                any_data = True
                lines.append(f"{BUCKET_ICONS.get(b, '📄')} <code>{b}.txt</code> — <b>{c:,}</b> lines")
                total += c
    if not any_data:
        lines.append("📭 <i>No data yet. Send a .txt or .zip file to begin.</i>")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🗂 <b>Total Unique:</b> <code>{total:,}</code>")
    return "\n".join(lines)

def send_admin_start(chat_id):
    send_msg(chat_id,
        "╔══════════════════════╗\n║   🚀 <b>LOG SPLITTER — ADMIN</b>   ║\n╚══════════════════════╝\n\n"
        "👋 <b>Welcome, Admin!</b>\n\n"
        "Commands:\n"
        "/setqr — upload QR image\n"
        "/addcredit &lt;user_id&gt; &lt;amount&gt;\n"
        "/setcredit &lt;user_id&gt; &lt;amount&gt;\n"
        "/users — list users & credits\n"
        "/stats — global stats\n"
        "/clear — wipe all\n\n"
        "Send a .txt/.zip file to classify.\n"
        "Uploaded files are auto-deleted after processing.",
        reply_markup=admin_keyboard()
    )

def send_user_start(chat_id, user_id):
    bal = get_credit(user_id)
    done = str(user_id) in load_tutorial_done()
    if not done:
        mark_tutorial_done(user_id)
        send_tutorial(chat_id, user_id)
        return
    send_msg(chat_id,
        "╔══════════════════════╗\n║   🎮 <b>LOG GENERATOR — USER</b>   ║\n╚══════════════════════╝\n\n"
        "👋 <b>Welcome!</b>\n\n"
        f"💳 <b>Credits:</b> <code>{bal:,}</code>\n"
        f"📄 <b>Lines you can generate:</b> <code>{bal * CREDITS_PER_LINE:,}</code>\n\n"
        "📥 Send a <code>.txt</code> or <code>.zip</code> file to classify.\n"
        "📦 Then tap a bucket button or use /get <bucket> <lines>.\n\n"
        "Need help? Tap <b>📖 Tutorial</b>.\n"
        "Use the buttons below 👇",
        reply_markup=user_keyboard(user_id)
    )

def send_help(chat_id, is_admin=False):
    if is_admin:
        text = (
            "❓ <b>ADMIN COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/setqr — upload payment QR (photo)\n"
            "/addcredit &lt;user_id&gt; &lt;amount&gt;\n"
            "/setcredit &lt;user_id&gt; &lt;amount&gt;\n"
            "/users — list users & credits\n"
            "/stats — global stats\n"
            "/get &lt;bucket&gt; [lines] — chunked get (no credit cost)\n"
            "/split &lt;bucket&gt; [lines] — split without deleting\n"
            "/clear — wipe all\n"
        )
    else:
        text = (
            "❓ <b>USER COMMANDS</b>\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "/start — open panel\n"
            "/credits — check credits\n"
            "/topup — show QR & price list\n"
            "/tutorial — usage guide\n"
            "/mystats — your stats\n"
            "/get &lt;bucket&gt; &lt;lines&gt; — generate lines (5 lines = 1 credit)\n"
            "/feedback — send feedback to admin\n"
            "/clearmine — clear your buckets\n\n"
            "💡 <b>Example:</b> <code>/get gmail 50000</code> (10,000 credits)"
        )
    send_msg(chat_id, text, reply_markup=admin_keyboard() if is_admin else user_keyboard(chat_id))

# ---------- Handlers ----------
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

def chunk_and_send(chat_id, p: Path, name: str, chunk_lines: int,
                   delete_original: bool, cost_credits=False, user_id=None):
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
            send_msg(chat_id,
                f"❌ <b>Not enough credits.</b>\n\n"
                f"Requested: <code>{send_lines:,}</code> lines\n"
                f"Cost: <b>{cost:,}</b> credits (5 lines = 1 credit)\n"
                f"Your balance: <b>{bal:,}</b> credits\n\n"
                "Use /topup to buy credits."
            )
            return
        ok, new_bal = deduct_credit(user_id, cost)
        if not ok:
            send_msg(chat_id, "❌ Failed to deduct credits.")
            return
        send_msg(chat_id,
            f"💳 <b>Credits deducted:</b> <b>{cost:,}</b>\n"
            f"💰 <b>Remaining:</b> <code>{new_bal:,}</code> credits"
        )

    send_msg(chat_id, f"📦 <b>Preparing {icon} {name}.txt</b>\n📄 Lines: <b>{send_lines:,}</b>")

    for old in PARTS_DIR.glob(f"*{name}_{chat_id}_part*.txt"):
        old.unlink()

    part_num = 1
    part_lines = []
    parts_sent = 0
    total_sent = 0
    lines_read = 0

    def flush(lines, pnum):
        nonlocal parts_sent, total_sent
        part_path = PARTS_DIR / f"{name}_{chat_id}_part{pnum:02d}.txt"
        with open(part_path, "w", errors="replace") as pf:
            pf.writelines(lines)
        c = len(lines)
        send_doc(chat_id, part_path, f"{icon} <b>{name}_part{pnum:02d}.txt</b>\n📄 {c:,} lines")
        part_path.unlink()  # auto-delete server file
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
        send_msg(chat_id,
            f"✅ <b>Sent & Auto-Deleted!</b>\n"
            f"📦 Parts: <b>{parts_sent}</b>\n"
            f"📝 Total sent: <b>{total_sent:,}</b> lines"
        )
    else:
        send_msg(chat_id,
            f"✅ <b>Generated!</b>\n"
            f"📦 Parts: <b>{parts_sent}</b>\n"
            f"📝 Total sent: <b>{total_sent:,}</b> lines"
        )

def parse_bucket_args(text):
    parts = text.split()
    if len(parts) < 2:
        return None, None
    bucket = parts[1].strip().lower()
    lines = DEFAULT_CHUNK_LINES
    if len(parts) >= 3:
        try:
            lines = int(parts[
