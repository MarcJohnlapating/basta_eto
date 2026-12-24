import os
import re
import json
import random
import time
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
RECEIPT_LOG_FILE = Path("receipts_log.json")
NOTICE_FILE = Path("notice.txt")
COOLDOWN_FILE = Path(".cooldown.json")
CODES_FILE = Path("redeem_codes.json")
ADMIN_LOG_FILE = Path("admin_log.json")

DEFAULT_CHUNK_LINES = 50000
MAX_DOC_SIZE = 19 * 1024 * 1024
LINES_PER_CREDIT = 3
DAILY_BONUS = 100
REF_BONUS = 200
URL_REMOVER_COST = 50
LOW_STOCK_THRESHOLD = 1000
COOLDOWN_SEC = 5
# ================================

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
for d in (OUTDIR, USERDIR, PARTS_DIR):
    d.mkdir(exist_ok=True)

BUCKETS = ["gmail", "yahoo", "garena"]
BUCKET_ICONS = {"gmail": "📧", "yahoo": "💌", "garena": "🎮"}

def send_msg(chat_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if reply_markup: data["reply_markup"] = reply_markup
    try: requests.post(f"{API}/sendMessage", data=data, timeout=15)
    except Exception as e: print("send_msg:", e, flush=True)

def edit_msg(chat_id, message_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if reply_markup: data["reply_markup"] = reply_markup
    try: requests.post(f"{API}/editMessageText", data=data, timeout=15)
    except Exception as e: print("edit_msg:", e, flush=True)

def delete_msg(chat_id, message_id):
    try: requests.post(f"{API}/deleteMessage", data={"chat_id": chat_id, "message_id": message_id}, timeout=10)
    except Exception: pass

def answer_cb(cb_id, text=""):
    try: requests.post(f"{API}/answerCallbackQuery", data={"callback_query_id": cb_id, "text": text}, timeout=10)
    except Exception: pass

def send_doc(chat_id, filepath, caption=""):
    try:
        with open(filepath, "rb") as f:
            requests.post(f"{API}/sendDocument", data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}, files={"document": f}, timeout=120)
    except Exception as e: print("send_doc:", e, flush=True)

def download_file(file_id, dest, retries=3):
    for attempt in range(retries):
        try:
            r = requests.get(f"{API}/getFile", params={"file_id": file_id}, timeout=30).json()
            if not r.get("ok"): return False
            url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{r['result']['file_path']}"
            with requests.get(url, stream=True, timeout=300) as res:
                res.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in res.iter_content(8192): f.write(chunk)
            return True
        except Exception as e:
            print(f"download_file retry {attempt+1}:", e, flush=True)
            time.sleep(1)
    return False

# ---------- JSON Helpers ----------
def _load(path: Path, default):
    if not path.exists(): return default
    try: return json.loads(path.read_text())
    except Exception: return default

def _save(path: Path, data): path.write_text(json.dumps(data, indent=2))

def load_credits(): return _load(CREDITS_FILE, {})
def save_credits(c):
    _save(CREDITS_FILE, c)
    _save(CREDITS_BACKUP, c)

def get_credit(uid): return load_credits().get(str(uid), 0)

def add_credit(uid, amount):
    c = load_credits()
    c[str(uid)] = c.get(str(uid), 0) + amount
    save_credits(c)
    return c[str(uid)]

def deduct_credit(uid, amount):
    c = load_credits()
    bal = c.get(str(uid), 0)
    if bal < amount: return False, bal
    c[str(uid)] = bal - amount
    save_credits(c)
    return True, c[str(uid)]

def remove_credit(uid):
    c = load_credits()
    if str(uid) in c:
        c.pop(str(uid), None); save_credits(c); return True
    return False

def load_tutorial_done(): return _load(TUTORIAL_FILE, [])
def mark_tutorial_done(uid):
    done = load_tutorial_done()
    if str(uid) not in done:
        done.append(str(uid)); _save(TUTORIAL_FILE, done)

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
    remove_credit(uid)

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
    h = load_history(); uid = str(uid)
    h.setdefault(uid, [])
    h[uid].append({"time": int(time.time()), "action": action})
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

def load_receipt_log(): return _load(RECEIPT_LOG_FILE, [])
def save_receipt_log(lst): _save(RECEIPT_LOG_FILE, lst)

def log_receipt(uid, action, meta=""):
    rl = load_receipt_log()
    rl.append({"time": int(time.time()), "uid": str(uid), "action": action, "meta": meta})
    rl = rl[-50:]; save_receipt_log(rl)

def load_cooldown(): return _load(COOLDOWN_FILE, {})
def save_cooldown(c): _save(COOLDOWN_FILE, c)

def check_cooldown(uid):
    cd = load_cooldown(); last = cd.get(str(uid), 0); now = int(time.time())
    if now - last < COOLDOWN_SEC: return False, COOLDOWN_SEC - (now - last)
    cd[str(uid)] = now; save_cooldown(cd); return True, 0

def load_codes(): return _load(CODES_FILE, {})
def save_codes(c): _save(CODES_FILE, c)

def load_admin_log(): return _load(ADMIN_LOG_FILE, [])
def log_admin(action):
    al = load_admin_log()
    al.append({"time": int(time.time()), "action": action})
    al = al[-50:]; _save(ADMIN_LOG_FILE, al)

def get_notice():
    return NOTICE_FILE.read_text().strip() if NOTICE_FILE.exists() else ""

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
    if m: return f"{m.group(1)}:{m.group(2)}"
    line = DOMAIN_PREFIX_RE.sub("", line)
    line = URL_ANY_RE.sub("", line)
    parts = line.split(":")
    if len(parts) >= 3: return f"{parts[-2].strip()}:{parts[-1].strip()}"
    return line.strip(" |")