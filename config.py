import os
import re
import json
import requests
from pathlib import Path

# ============ CONFIG ============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9179770770:AAEQmIt4y2iByo4Fbu8S18YO-6vUkASMHfg")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7266947118"))
CHANNEL_URL = "https://t.me/txtwithinfo"
CONTACT_URL = f"tg://user?id={ADMIN_ID}"

OUTDIR = Path("split_logs")
USERDIR = Path("user_logs")
PARTS_DIR = Path("parts_logs")
SEEN_ADMIN = Path(".seen_admin.txt")
CREDITS_FILE = Path("credits.json")
TUTORIAL_FILE = Path(".tutorial_done.json")
QR_FILE = Path("qr.jpg")
FEEDBACK_STATE = Path(".feedback_state.json")
PROFILES_FILE = Path("profiles.json")
BANNED_FILE = Path("banned.json")
ADMIN_STATE = Path(".admin_state.json")

DEFAULT_CHUNK_LINES = 50000
LINES_PER_CREDIT = 3  # 3 Lines = 1 Credit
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
    except Exception:
        pass

def answer_cb(cb_id, text=""):
    try:
        requests.post(f"{API}/answerCallbackQuery", data={"callback_query_id": cb_id, "text": text}, timeout=10)
    except Exception:
        pass

def send_doc(chat_id, filepath, caption=""):
    try:
        with open(filepath, "rb") as f:
            requests.post(f"{API}/sendDocument", data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}, files={"document": f}, timeout=120)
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

def load_profiles():
    if not PROFILES_FILE.exists():
        return {}
    try:
        return json.loads(PROFILES_FILE.read_text())
    except Exception:
        return {}

def save_profiles(p):
    PROFILES_FILE.write_text(json.dumps(p, indent=2))

def update_profile(user):
    uid = str(user.get("id"))
    profiles = load_profiles()
    profiles[uid] = {
        "id": uid,
        "username": user.get("username", ""),
        "first_name": user.get("first_name", ""),
        "last_name": user.get("last_name", ""),
        "full_name": f"{user.get('first_name', '')} {user.get('last_name', '')}".strip(),
    }
    save_profiles(profiles)

def get_profile(uid):
    return load_profiles().get(str(uid), {})

def load_banned():
    if not BANNED_FILE.exists():
        return []
    try:
        return json.loads(BANNED_FILE.read_text())
    except Exception:
        return []

def save_banned(lst):
    BANNED_FILE.write_text(json.dumps(lst, indent=2))

def is_banned(user_id):
    return str(user_id) in load_banned()

def ban_user(user_id):
    banned = load_banned()
    if str(user_id) not in banned:
        banned.append(str(user_id))
        save_banned(banned)
    c = load_credits()
    c.pop(str(user_id), None)
    save_credits(c)

def unban_user(user_id):
    banned = load_banned()
    if str(user_id) in banned:
        banned.remove(str(user_id))
        save_banned(banned)
        return True
    return False

def load_admin_state():
    if not ADMIN_STATE.exists():
        return {}
    try:
        return json.loads(ADMIN_STATE.read_text())
    except Exception:
        return {}

def save_admin_state(s):
    ADMIN_STATE.write_text(json.dumps(s, indent=2))

URL_RE = re.compile(r"(?:https?://|www\.|t\.me/|telegram\.me/)\S+", re.IGNORECASE)

def strip_urls(text: str) -> str:
    return URL_RE.sub("", text).strip()
