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
OWNER_USERNAME = os.environ.get("OWNER_USERNAME", "").strip().lstrip("@")
OUTDIR = Path("split_logs")
PARTS_DIR = Path("parts_logs")
SEEN_FILE = Path(".seen_lines.txt")
MAX_DOC_SIZE = 19 * 1024 * 1024  # 19MB safe limit
# ================================

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
OUTDIR.mkdir(exist_ok=True)
PARTS_DIR.mkdir(exist_ok=True)

BUCKETS = ["gmail", "yahoo", "hotmail", "garena", "numberpass"]

BUCKET_ICONS = {
    "gmail": "📧",
    "yahoo": "💌",
    "hotmail": "📨",
    "garena": "🎮",
    "numberpass": "📱",
}

# ---------- Telegram UI Helpers ----------
def send_msg(chat_id, text, reply_markup=None):
    data = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        data["reply_markup"] = reply_markup
    try:
        requests.post(f"{API}/sendMessage", data=data, timeout=15)
    except Exception as e:
        print("send_msg:", e, flush=True)

def edit_msg(chat_id, message_id, text, reply_markup=None):
    data = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        data["reply_markup"] = reply_markup
    try:
        requests.post(f"{API}/editMessageText", data=data, timeout=15)
    except Exception as e:
        print("edit_msg:", e, flush=True)

def answer_cb(cb_id, text=""):
    try:
        requests.post(f"{API}/answerCallbackQuery", data={
            "callback_query_id": cb_id, "text": text
        }, timeout=10)
    except Exception:
        pass

def send_doc(chat_id, filepath, caption=""):
    try:
        with open(filepath, "rb") as f:
            requests.post(f"{API}/sendDocument", data={
                "chat_id": chat_id, "caption": caption, "parse_mode": "HTML"
            }, files={"document": f}, timeout=120)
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

# ---------- Core Logic ----------
def load_seen():
    if not SEEN_FILE.exists():
        return set()
    with open(SEEN_FILE, "r", errors="replace") as f:
        return set(l.rstrip("\n") for l in f)

def save_seen(line):
    with open(SEEN_FILE, "a", errors="replace") as f:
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
    if "@garena." in low or "garena" in low:
        return "garena"
    if "@gmail.com" in low:
        return "gmail"
    if "@yahoo." in low:
        return "yahoo"
    if "@hotmail." in low:
        return "hotmail"
    if re.match(r"^\+?[0-9]{7,15}:", line):
        return "numberpass"
    return None

def process_stream(lines_iter):
    seen = load_seen()
    new_c = dup_c = 0

    for b in BUCKETS:
        (OUTDIR / f"{b}.txt").touch()

    bucket_files = {b: open(OUTDIR / f"{b}.txt", "a", errors="replace") for b in BUCKETS}
    try:
        for raw in lines_iter:
            line = raw.rstrip("\r\n") if isinstance(raw, str) else raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if not is_clean_text(line):
                continue
            if line in seen:
                dup_c += 1
                continue
            seen.add(line)
            save_seen(line)
            b = classify(line)
            if b is None:
                continue
            new_c += 1
            bucket_files[b].write(line + "\n")
    finally:
        for f in bucket_files.values():
            f.close()
    return new_c, dup_c

def process_file(path: Path):
    if zipfile.is_zipfile(path):
        with tempfile.TemporaryDirectory() as tmpd:
            with zipfile.ZipFile(path) as z:
                z.extractall(tmpd)
            total_new = total_dup = 0
            for root, _, files in os.walk(tmpd):
                for fn in files:
                    p = Path(root) / fn
                    try:
                        with open(p, "r", errors="replace") as f:
                            n, d = process_stream(f)
                            total_new += n
                            total_dup += d
                    except Exception as e:
                        print("skip", p, e, flush=True)
            return total_new, total_dup
    else:
        with open(path, "r", errors="replace") as f:
            return process_stream(f)

# ---------- Owner Contact Link ----------
def get_contact_url():
    if OWNER_USERNAME:
        return f"https://t.me/{OWNER_USERNAME}"
    return f"tg://user?id={ADMIN_ID}"

# ---------- Pretty UI ----------
def build_stats():
    lines = [
        "📊 <b>LOG SPLITTER STATS</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    total = 0
    any_data = False
    for b in BUCKETS:
        p = OUTDIR / f"{b}.txt"
        if p.exists():
            c = sum(1 for _ in open(p, errors="replace"))
            if c > 0:
                any_data = True
                icon = BUCKET_ICONS.get(b, "📄")
                lines.append(f"{icon} <code>{b}.txt</code> — <b>{c:,}</b> lines")
                total += c
    if not any_data:
        lines.append("📭 <i>No data yet. Send a .txt or .zip file to begin.</i>")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    lines.append(f"🗂 <b>Total Unique:</b> <code>{total:,}</code>")
    return "\n".join(lines)

def main_keyboard():
    return json.dumps({
        "inline_keyboard": [
            [
                {"text": "📊 Stats", "callback_data": "stats"},
                {"text": "📁 List Buckets", "callback_data": "list"}
            ],
            [
                {"text": "🧹 Clear All", "callback_data": "clear"},
                {"text": "❓ Help", "callback_data": "help"}
            ],
            [
                {"text": "👤 Contact Owner", "url": get_contact_url()}
            ]
        ]
    })

def bucket_keyboard():
    rows = []
    for b in BUCKETS:
        icon = BUCKET_ICONS.get(b, "📄")
        rows.append([
            {"text": f"{icon} Get {b}", "callback_data": f"get:{b}"},
            {"text": f"✂️ Split {b}", "callback_data": f"split:{b}"},
        ])
    rows.append([
        {"text": "👤 Contact Owner", "url": get_contact_url()},
        {"text": "⬅️ Back", "callback_data": "back"}
    ])
    return json.dumps({"inline_keyboard": rows})

def send_start(chat_id):
    text = (
        "╔══════════════════════╗\n"
        "║   🚀 <b>LOG SPLITTER BOT</b>   ║\n"
        "╚══════════════════════╝\n\n"
        "👋 <b>Welcome, Admin!</b>\n\n"
        "This bot automatically classifies your logs. Send a "
        "<code>.txt</code> or <code>.zip</code> file and it will sort "
        "entries into the correct bucket:\n\n"
        "📧 <b>gmail.txt</b> — @gmail.com accounts\n"
        "💌 <b>yahoo.txt</b> — @yahoo.* accounts\n"
        "📨 <b>hotmail.txt</b> — @hotmail.* accounts\n"
        "🎮 <b>garena.txt</b> — contains 'garena'\n"
        "📱 <b>numberpass.txt</b> — number:password pairs\n\n"
        "♻️ <b>Global Deduplication</b> — no duplicates across files.\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Use the buttons below to get started 👇"
    )
    send_msg(chat_id, text, reply_markup=main_keyboard())

def send_help(chat_id):
    text = (
        "❓ <b>COMMANDS & GUIDE</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "📥 <b>Uploading Files</b>\n"
        "• Send a <code>.txt</code> or <code>.zip</code> file\n"
        "• Max size: <b>20MB</b> (Telegram Bot API limit)\n"
        "• Automatically classified & deduplicated\n\n"
        "⚙️ <b>Commands</b>\n"
        "/start — open the admin panel\n"
        "/stats — show line counts per bucket\n"
        "/list — list all buckets with buttons\n"
        "/get &lt;bucket&gt; — download and remove from stats\n"
        "/split &lt;bucket&gt; — split large file into &lt;19MB parts\n"
        "/clear — wipe all outputs and dedup table\n"
        "/owner — contact the bot owner\n\n"
        "📌 <b>Examples</b>\n"
        "<code>/get gmail</code>\n"
        "<code>/split garena</code>\n"
        "<code>/get numberpass</code>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💡 <i>Tip: If a bucket exceeds 19MB, use /split to automatically "
        "break it into smaller parts.</i>"
    )
    send_msg(chat_id, text, reply_markup=main_keyboard())

def send_contact_owner(chat_id):
    owner_display = f"@{OWNER_USERNAME}" if OWNER_USERNAME else f"<code>{ADMIN_ID}</code>"
    send_msg(chat_id,
        "👤 <b>CONTACT OWNER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "Need help, found a bug, or want to request a feature?\n\n"
        f"🆔 <b>Admin ID:</b> <code>{ADMIN_ID}</code>\n"
        f"💬 <b>Owner:</b> {owner_display}\n\n"
        "Tap the button below to open a direct chat with the owner.",
        reply_markup=json.dumps({
            "inline_keyboard": [[
                {"text": "💬 Message Owner", "url": get_contact_url()}
            ]]
        })
    )

# ---------- Handlers ----------
def handle_clear(chat_id):
    for b in BUCKETS:
        p = OUTDIR / f"{b}.txt"
        if p.exists():
            p.unlink()
    if SEEN_FILE.exists():
        SEEN_FILE.unlink()
    for p in PARTS_DIR.glob("*.txt"):
        p.unlink()
    send_msg(chat_id, "🧹 <b>Cleared!</b>\n\nAll outputs, parts, and the dedup table have been removed.")

def handle_get(chat_id, name):
    name = name.strip().lower()
    if name not in BUCKETS:
        send_msg(chat_id, f"❌ <code>{name}</code> is not a valid bucket.\nAvailable: {', '.join(BUCKETS)}")
        return
    p = OUTDIR / f"{name}.txt"
    if not p.exists():
        send_msg(chat_id, f"❌ <code>{name}.txt</code> not found.")
        return
    c = sum(1 for _ in open(p, errors="replace"))
    if c == 0:
        send_msg(chat_id, f"❌ <code>{name}.txt</code> is empty.")
        return
    icon = BUCKET_ICONS.get(name, "📄")
    send_doc(chat_id, p, f"{icon} <b>{name}.txt</b> ({c:,} lines)")
    p.unlink()
    send_msg(chat_id, f"🗑️ <code>{name}.txt</code> removed from stats.")

def handle_split(chat_id, name):
    name = name.strip().lower()
    if name not in BUCKETS:
        send_msg(chat_id, f"❌ <code>{name}</code> is not a valid bucket.\nAvailable: {', '.join(BUCKETS)}")
        return
    p = OUTDIR / f"{name}.txt"
    if not p.exists():
        send_msg(chat_id, f"❌ <code>{name}.txt</code> not found.")
        return

    size_mb = p.stat().st_size / (1024 * 1024)
    send_msg(chat_id, f"✂️ <b>Splitting</b> <code>{name}.txt</code>\n📦 Size: <b>{size_mb:.2f} MB</b>\n➡️ Splitting into &lt;19MB parts...")

    for old in PARTS_DIR.glob(f"{name}_part*.txt"):
        old.unlink()

    part_num = 1
    part_lines = []
    part_size = 0
    total_sent = 0
    parts_sent = 0

    def flush_part(lines, pnum):
        nonlocal total_sent, parts_sent
        part_path = PARTS_DIR / f"{name}_part{pnum:02d}.txt"
        with open(part_path, "w", errors="replace") as pf:
            pf.writelines(lines)
        c = len(lines)
        icon = BUCKET_ICONS.get(name, "📄")
        send_doc(chat_id, part_path, f"{icon} <b>{name}_part{pnum:02d}.txt</b> ({c:,} lines)")
        part_path.unlink()
        total_sent += c
        parts_sent += 1

    with open(p, "r", errors="replace") as f:
        for line in f:
            line_size = len(line.encode("utf-8", errors="replace"))
            if part_size + line_size > MAX_DOC_SIZE and part_lines:
                flush_part(part_lines, part_num)
                part_num += 1
                part_lines = []
                part_size = 0
            part_lines.append(line)
            part_size += line_size
        if part_lines:
            flush_part(part_lines, part_num)

    send_msg(chat_id, f"✅ <b>Split Complete!</b>\n\n📦 Parts sent: <b>{parts_sent}</b>\n📝 Total lines: <b>{total_sent:,}</b>")

# ---------- Main Loop ----------
def main():
    print("🤖 Bot started. Admin:", ADMIN_ID, flush=True)
    offset = 0
    while True:
        try:
            r = requests.get(f"{API}/getUpdates",
                params={"offset": offset, "timeout": 30}, timeout=40).json()
            for upd in r.get("result", []):
                offset = upd["update_id"] + 1

                # Inline button callback
                if "callback_query" in upd:
                    cb = upd["callback_query"]
                    cb_id = cb["id"]
                    chat_id = cb["message"]["chat"]["id"]
                    msg_id = cb["message"]["message_id"]
                    data = cb.get("data", "")

                    if chat_id != ADMIN_ID:
                        answer_cb(cb_id, "⛔ Unauthorized")
                        continue

                    if data == "stats":
                        answer_cb(cb_id)
                        edit_msg(chat_id, msg_id, build_stats(), reply_markup=main_keyboard())
                    elif data == "list":
                        answer_cb(cb_id)
                        edit_msg(chat_id, msg_id, build_stats(), reply_markup=bucket_keyboard())
                    elif data == "clear":
                        answer_cb(cb_id, "Cleared!")
                        handle_clear(chat_id)
                    elif data == "help":
                        answer_cb(cb_id)
                        send_help(chat_id)
                    elif data == "back":
                        answer_cb(cb_id)
                        edit_msg(chat_id, msg_id, build_stats(), reply_markup=main_keyboard())
                    elif data.startswith("get:"):
                        b = data.split(":", 1)[1]
                        answer_cb(cb_id, f"Downloading {b}...")
                        handle_get(chat_id, b)
                    elif data.startswith("split:"):
                        b = data.split(":", 1)[1]
                        answer_cb(cb_id, f"Splitting {b}...")
                        handle_split(chat_id, b)
                    continue

                msg = upd.get("message") or upd.get("edited_message")
                if not msg:
                    continue
                chat_id = msg["chat"]["id"]

                if chat_id != ADMIN_ID:
                    send_msg(chat_id,
                        "⛔ <b>Unauthorized Access</b>\n\n"
                        "This bot is private and restricted to the admin only.\n\n"
                        "If you believe this is a mistake, please contact the owner.",
                        reply_markup=json.dumps({
                            "inline_keyboard": [[
                                {"text": "👤 Contact Owner", "url": get_contact_url()}
                            ]]
                        })
                    )
                    continue

                # File upload
                if "document" in msg:
                    doc = msg["document"]
                    fname = doc.get("file_name", "upload.txt")
                    fsize = doc.get("file_size", 0)
                    if fsize > 20 * 1024 * 1024:
                        send_msg(chat_id, "❌ <b>File too large!</b>\n\nMax is 20MB via Telegram Bot API. Please split it on your device before sending.")
                        continue
                    send_msg(chat_id, f"⏳ <b>Downloading</b>\n<code>{fname}</code>\n📦 {fsize / (1024*1024):.2f} MB...")
                    tmp = Path(f"upload_{int(time.time())}_{fname}")
                    if not download_file(doc["file_id"], tmp):
                        send_msg(chat_id, "❌ <b>Download failed.</b>")
                        continue
                    send_msg(chat_id, "⚙️ <b>Processing...</b>\n🔍 Dedup + Classification")
                    n, d = process_file(tmp)
                    summary = (
                        "✅ <b>PROCESSING COMPLETE!</b>\n"
                        "━━━━━━━━━━━━━━━━━━━━\n"
                        f"🆕 <b>New unique lines:</b> <code>{n:,}</code>\n"
                        f"♻️ <b>Duplicates skipped:</b> <code>{d:,}</code>\n"
                        "━━━━━━━━━━━━━━━━━━━━\n"
                    )
                    for b in BUCKETS:
                        p = OUTDIR / f"{b}.txt"
                        if p.exists():
                            c = sum(1 for _ in open(p, errors="replace"))
                            if c > 0:
                                icon = BUCKET_ICONS.get(b, "📄")
                                summary += f"{icon} <code>{b}.txt</code>: <b>{c:,}</b>\n"
                    send_msg(chat_id, summary, reply_markup=main_keyboard())
                    try:
                        tmp.unlink()
                    except Exception:
                        pass
                    continue

                text = msg.get("text", "").strip()
                if not text:
                    continue

                if text in ("/start", "/menu"):
                    send_start(chat_id)
                elif text == "/help":
                    send_help(chat_id)
                elif text in ("/owner", "/contact"):
                    send_contact_owner(chat_id)
                elif text in ("/stats", "/list"):
                    send_msg(chat_id, build_stats(), reply_markup=main_keyboard())
                elif text == "/clear":
                    handle_clear(chat_id)
                elif text.startswith("/get"):
                    parts = text.split(maxsplit=1)
                    if len(parts) < 2:
                        send_msg(chat_id, "📌 <b>Usage:</b>\n<code>/get gmail</code>\n<code>/get yahoo</code>\n<code>/get hotmail</code>\n<code>/get garena</code>\n<code>/get numberpass</code>")
                    else:
                        handle_get(chat_id, parts[1].strip())
                elif text.startswith("/split"):
                    parts = text.split(maxsplit=1)
                    if len(parts) < 2:
                        send_msg(chat_id, "📌 <b>Usage:</b>\n<code>/split gmail</code>\n<code>/split yahoo</code>\n<code>/split hotmail</code>\n<code>/split garena</code>\n<code>/split numberpass</code>")
                    else:
                        handle_split(chat_id, parts[1].strip())
                else:
                    send_msg(chat_id, "❓ Unknown command.\nTry /start or /help.", reply_markup=main_keyboard())
        except Exception as e:
            print("Error:", e, flush=True)
            time.sleep(3)
        time.sleep(1)

if __name__ == "__main__":
    main()
