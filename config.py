import os
import re
import json
import random
import requests
from pathlib import Path

# ============ CONFIG ============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9179770770:AAEQmIt4y2iByo4Fbu8S18YO-6vUkASMHfg")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7266947118"))

CHANNEL_URL = "https://t.me/chninya"
FEEDBACK_URL = "https://t.me/txtwithinfo"
LEGIT_URL = "https://t.me/ligettt"
CONTACT_URL = f"tg://user?id={ADMIN_ID}"

OUTDIR = Path("split_logs")
USERDIR = Path("user_logs")
PARTS_DIR = Path("parts_logs")
SEEN_ADMIN = Path(".seen_admin.txt")
CREDITS_FILE = Path("credits.json")
CREDITS_BACKUP = Path("credits_backup.json")
TUTORIAL_FILE = Path(".tutorial_done.json")
QR_FILE = Path("qr.jpg")
FEEDBACK_STATE = Path(".feedback_state.json")
PROFILES_FILE = Path("profiles.json")
BANNED_FILE = Path("banned.json")
ADMIN_STATE = Path(".admin_state.json")
HISTORY_FILE = Path("history.json")
DAILY_FILE = Path("daily.json")
REF_FILE = Path("referrals.json")
MAINT_FILE = Path("maintenance.json")
REF_STATE_FILE = Path("referral_state.json")

DEFAULT_CHUNK_LINES = 50000
MAX_DOC_SIZE = 19 * 1024 * 1024
LINES_PER_CREDIT = 3
DAILY_BONUS = 100
REF_BONUS = 200
URL_REMOVER_COST = 50  # 50 credits per file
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

# ---------- JSON Helpers ----------
def _load(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text())
    except Exception:
        return default

def _save(path: Path, data):
    path.write_text(json.dumps(data, indent=2))

def load_credits(): return _load(CREDITS_FILE, {})
def save_credits(c):
    _save(CREDITS_FILE, c)
    _save(CREDITS_BACKUP, c)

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

def load_tutorial_done(): return _load(TUTORIAL_FILE, [])
def mark_tutorial_done(user_id):
    done = load_tutorial_done()
    if str(user_id) not in done:
        done.append(str(user_id))
        _save(TUTORIAL_FILE, done)

def load_feedback_state(): return _load(FEEDBACK_STATE, {})
def save_feedback_state(s): _save(FEEDBACK_STATE, s)
def set_await_feedback(uid, value=True):
    s = load_feedback_state(); s[str(uid)] = value; save_feedback_state(s)
def is_await_feedback(uid): return load_feedback_state().get(str(uid), False)

def load_profiles(): return _load(PROFILES_FILE, {})
def save_profiles(p): _save(PROFILES_FILE, p)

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

def get_profile(uid): return load_profiles().get(str(uid), {})

def load_banned(): return _load(BANNED_FILE, [])
def save_banned(lst): _save(BANNED_FILE, lst)
def is_banned(uid): return str(uid) in load_banned()

def ban_user(uid):
    banned = load_banned()
    if str(uid) not in banned:
        banned.append(str(uid)); save_banned(banned)
    c = load_credits(); c.pop(str(uid), None); save_credits(c)

def unban_user(uid):
    banned = load_banned()
    if str(uid) in banned:
        banned.remove(str(uid)); save_banned(banned); return True
    return False

def load_admin_state(): return _load(ADMIN_STATE, {})
def save_admin_state(s): _save(ADMIN_STATE, s)

def load_history(): return _load(HISTORY_FILE, {})
def save_history(h): _save(HISTORY_FILE, h)

def log_history(uid, action):
    h = load_history()
    uid = str(uid)
    h.setdefault(uid, [])
    h[uid].append({"time": int(__import__("time").time()), "action": action})
    h[uid] = h[uid][-20:]
    save_history(h)

def load_daily(): return _load(DAILY_FILE, {})
def save_daily(d): _save(DAILY_FILE, d)

def load_refs(): return _load(REF_FILE, {})
def save_refs(r): _save(REF_FILE, r)

def load_maint(): return _load(MAINT_FILE, {"on": False})
def save_maint(m): _save(MAINT_FILE, m)

def load_ref_state(): return _load(REF_STATE_FILE, {"on": True})
def save_ref_state(s): _save(REF_STATE_FILE, s)

# ---------- Auto-Clean URL & Format ----------
URL_ANY_RE = re.compile(r"(?:https?://|www\.|t\.me/|telegram\.me/)\S+", re.IGNORECASE)
DOMAIN_PREFIX_RE = re.compile(
    r"^(?:https?://)?(?:[a-z0-9-]+\.)+(?:com|net|org|ph|io|co|me|tv|xyz|cc|ru|info|site|online)(?:/[^\s:]*)?[\s:/|]+",
    re.IGNORECASE
)

def strip_urls(text: str) -> str:
    text = URL_ANY_RE.sub("", text)
    text = re.sub(r"^\s*[a-z0-9.-]+\.(?:com|net|org|ph|io|co|me|tv|xyz)(?:/\S*?)?[:\s|]+", "", text, flags=re.IGNORECASE)
    return text.strip()

def clean_userpass(line: str) -> str:
    line = line.strip()
    m = re.search(r"USERNAME[:=]\s*([^|\s]+).*?PASSWORD[:=]\s*([^|\s]+)", line, re.IGNORECASE)
    if m:
        return f"{m.group(1)}:{m.group(2)}"
    line = DOMAIN_PREFIX_RE.sub("", line)
    line = URL_ANY_RE.sub("", line)
    parts = line.split(":")
    if len(parts) >= 3:
        return f"{parts[-2].strip()}:{parts[-1].strip()}"
    return line.strip(" |")

def clean_for_remover(line: str) -> str:
    line = line.strip()
    if re.match(r"^(?:https?://|www\.|t\.me/|telegram\.me/)", line, re.IGNORECASE):
        return ""
    m = re.search(r"USERNAME[:=]\s*([^|\s]+).*?PASSWORD[:=]\s*([^|\s]+)", line, re.IGNORECASE)
    if m:
        return f"{m.group(1)}:{m.group(2)}"
    line = re.sub(r"https?://\S+", "", line, flags=re.IGNORECASE)
    line = re.sub(r"(?:www\.|t\.me/|telegram\.me/)\S+", "", line, flags=re.IGNORECASE)
    line = re.sub(r"^[a-z0-9.-]+\.(?:com|net|org|ph|io|co|me|tv|xyz)(?:/\S*?)?[:\s|]+", "", line, flags=re.IGNORECASE)
    parts = line.split(":")
    if len(parts) >= 3:
        return f"{parts[-2].strip()}:{parts[-1].strip()}"
    return line.strip(" |")