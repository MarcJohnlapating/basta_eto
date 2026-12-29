import os
import re
import json
import random
import string
import time
import requests
from pathlib import Path

# ============ CONFIG ============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9179770770:AAGz4Y3SwTte1nWh_CT7wqtIVngAtIe6SJQ")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7266947118"))
BOT_USERNAME = "removeingdupAndUrl_bot"
BOT_NAME = "AERI GEN VIP"

CHANNEL_URL = "https://t.me/chninya"
CHANNEL_ID = os.environ.get("CHANNEL_ID", "@chninya")
FEEDBACK_URL = "https://t.me/txtwithinfo"
FEEDBACK_CHANNEL_ID = os.environ.get("FEEDBACK_CHANNEL_ID", "@txtwithinfo")
LEGIT_URL = "https://t.me/ligettt"
LEGIT_CHANNEL_ID = os.environ.get("LEGIT_CHANNEL_ID", "@ligettt")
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
REF_FILE = Path("referrals.json")
REF_MILESTONE_FILE = Path("referral_milestones.json")
MAINT_FILE = Path("maintenance.json")
REF_STATE_FILE = Path("referral_state.json")
RECEIPT_LOG_FILE = Path("receipts_log.json")
PENDING_FILE = Path("pending_receipts.json")
COOLDOWN_FILE = Path(".cooldown.json")
CODES_FILE = Path("redeem_codes.json")
FREE_KEYS_FILE = Path("free_keys.json")
SPENT_FILE = Path("spent.json")
STOCK_LOG_FILE = Path("stock_log.json")
LAST_UPDATE_FILE = Path("last_update.json")
REMOVER_CREDITS_FILE = Path("remover_credits.json")
PURCHASE_HISTORY_FILE = Path("purchase_history.json")
PROMO_FILE = Path("promo_codes.json")
GEN_COUNTS_FILE = Path("gen_counts.json")
FEEDBACK_LOG_FILE = Path("feedback_log.json")
OFFSET_FILE = Path(".offset")
PROCESSED_FILES = Path(".processed_files.json")
LOCK_FILE = Path(".processing_lock.json")
CANCEL_FILE = Path(".cancel_state.json")
RATE_FILE = Path(".rate_limit.json")

DEFAULT_CHUNK_LINES = 50000
MAX_DOC_SIZE = 19 * 1024 * 1024
MAX_REMOVER_SIZE = 200 * 1024 * 1024
LINES_PER_CREDIT = 20
REF_BONUS = 50
REF_MILESTONES = [(5, 2000), (10, 5000), (50, 20000)]
URL_REMOVER_COST = 50
LOW_BALANCE_THRESHOLD = 50
LOW_STOCK_THRESHOLD = 1000
COOLDOWN_SEC = 5
GEN_EXPIRY_SEC = 600
RATE_LIMIT_MAX = 2
RATE_LIMIT_WINDOW = 60
# ================================

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
for d in (OUTDIR, USERDIR, PARTS_DIR):
    d.mkdir(exist_ok=True)

BUCKETS = ["gmail", "yahoo", "garena"]
BUCKET_ICONS = {"gmail": "📧", "yahoo": "💌", "garena": "🎮"}

REMOVER_PACKS = {
    "1": {"files": 1, "credits": 50},
    "5": {"files": 5, "credits": 200},
    "15": {"files": 15, "credits": 500},
}

# ---------- Telegram Helpers ----------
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

def forward_msg(chat_id, from_chat_id, message_id):
    try: requests.post(f"{API}/forwardMessage", data={"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": message_id}, timeout=15)
    except Exception: pass

def send_doc(chat_id, filepath, caption=""):
    try:
        with open(filepath, "rb") as f:
            requests.post(f"{API}/sendDocument", data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}, files={"document": f}, timeout=120)
        return True
    except Exception as e: print("send_doc:", e, flush=True); return False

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
            print(f"download_file retry {attempt+1}:", e, flush=True); time.sleep(1)
    return False

def get_user_profile_photo(user_id):
    try:
        r = requests.get(f"{API}/getUserProfilePhotos", params={"user_id": user_id, "limit": 1}, timeout=10).json()
        if r.get("ok") and r["result"]["total_count"] > 0:
            file_id = r["result"]["photos"][0][-1]["file_id"]
            f = requests.get(f"{API}/getFile", params={"file_id": file_id}, timeout=10).json()
            if f.get("ok"): return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{f['result']['file_path']}"
    except Exception: pass
    return None

# ---------- JSON Helpers ----------
def _load(path: Path, default):
    if not path.exists(): return default
    try: return json.loads(path.read_text())
    except Exception: return default

def _save(path: Path, data): path.write_text(json.dumps(data, indent=2))

def load_offset():
    try: return int(OFFSET_FILE.read_text().strip())
    except Exception: return 0

def save_offset(o): OFFSET_FILE.write_text(str(o))

def load_processed(): return _load(PROCESSED_FILES, [])
def is_processed(fid): return fid in load_processed()
def mark_processed(fid):
    p = load_processed()
    if fid not in p:
        p.append(fid); p = p[-500:]; _save(PROCESSED_FILES, p)

def load_lock(): return _load(LOCK_FILE, {})
def is_locked(uid): return load_lock().get(str(uid), False)
def set_lock(uid, val=True):
    l = load_lock(); l[str(uid)] = val; _save(LOCK_FILE, l)

def load_cancel(): return _load(CANCEL_FILE, {})
def is_cancelled(uid): return load_cancel().get(str(uid), False)
def set_cancel(uid, val=True):
    c = load_cancel(); c[str(uid)] = val; _save(CANCEL_FILE, c)

def load_rate(): return _load(RATE_FILE, {})
def save_rate(r): _save(RATE_FILE, r)

def check_rate_limit(uid):
    r = load_rate(); now = int(time.time()); uid = str(uid)
    times = [t for t in r.get(uid, []) if now - t < RATE_LIMIT_WINDOW]
    if len(times) >= RATE_LIMIT_MAX:
        r[uid] = times; save_rate(r)
        return False, RATE_LIMIT_WINDOW - (now - times[0])
    times.append(now); r[uid] = times; save_rate(r)
    return True, 0

def load_credits(): return _load(CREDITS_FILE, {})
def save_credits(c): _save(CREDITS_FILE, c); _save(CREDITS_BACKUP, c)

def get_credit(uid): return load_credits().get(str(uid), 0)

def add_credit(uid, amount):
    c = load_credits(); c[str(uid)] = c.get(str(uid), 0) + amount; save_credits(c); return c[str(uid)]

def deduct_credit(uid, amount):
    c = load_credits(); bal = c.get(str(uid), 0)
    if bal < amount: return False, bal
    c[str(uid)] = bal - amount; save_credits(c); return True, c[str(uid)]

def remove_credit(uid):
    c = load_credits()
    if str(uid) in c:
        c.pop(str(uid), None); save_credits(c); return True
    return False

def load_tutorial_done(): return _load(TUTORIAL_FILE, [])
def mark_tutorial_done(uid):
    done = load_tutorial_done()
    if str(uid) not in done: done.append(str(uid)); _save(TUTORIAL_FILE, done)

def load_feedback_state(): return _load(FEEDBACK_STATE, {})
def save_feedback_state(s): _save(FEEDBACK_STATE, s)
def set_await_feedback(uid, value=True):
    s = load_feedback_state(); s[str(uid)] = value; save_feedback_state(s)
def is_await_feedback(uid): return load_feedback_state().get(str(uid), False)

def load_feedback_log(): return _load(FEEDBACK_LOG_FILE, [])
def save_feedback_log(lst): _save(FEEDBACK_LOG_FILE, lst)
def log_feedback(uid, text, is_photo=False):
    fl = load_feedback_log()
    fl.append({"time": int(time.time()), "uid": str(uid), "text": text, "photo": is_photo})
    fl = fl[-50:]; save_feedback_log(fl)

def load_profiles(): return _load(PROFILES_FILE, {})
def save_profiles(p): _save(PROFILES_FILE, p)

def update_profile(user):
    uid = str(user.get("id")); profiles = load_profiles()
    profiles[uid] = {
        "id": uid,
        "username": user.get("username", ""),
        "first_name": user.get("first_name", ""),
        "last_name": user.get("last_name", ""),
        "full_name": f"{user.get('first_name', '')} {user.get('last_name', '')}".strip(),
        "last_active": int(time.time()),
    }
    save_profiles(profiles)

def get_profile(uid): return load_profiles().get(str(uid), {})

def load_banned(): return _load(BANNED_FILE, [])
def save_banned(lst): _save(BANNED_FILE, lst)
def is_banned(uid): return str(uid) in load_banned()

def ban_user(uid):
    banned = load_banned()
    if str(uid) not in banned: banned.append(str(uid)); save_banned(banned)
    remove_credit(uid)

def unban_user(uid):
    banned = load_banned()
    if str(uid) in banned: banned.remove(str(uid)); save_banned(banned); return True
    return False

def load_admin_state(): return _load(ADMIN_STATE, {})
def save_admin_state(s): _save(ADMIN_STATE, s)

def load_history(): return _load(HISTORY_FILE, {})
def save_history(h): _save(HISTORY_FILE, h)

def log_history(uid, action):
    h = load_history(); uid = str(uid); h.setdefault(uid, [])
    h[uid].append({"time": int(time.time()), "action": action}); h[uid] = h[uid][-20:]
    save_history(h)

def load_refs(): return _load(REF_FILE, {})
def save_refs(r): _save(REF_FILE, r)

def load_ref_milestones(): return _load(REF_MILESTONE_FILE, {})
def save_ref_milestones(m): _save(REF_MILESTONE_FILE, m)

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

def load_pending(): return _load(PENDING_FILE, {})
def save_pending(p): _save(PENDING_FILE, p)

def load_cooldown(): return _load(COOLDOWN_FILE, {})
def save_cooldown(c): _save(COOLDOWN_FILE, c)

def check_cooldown(uid):
    cd = load_cooldown(); last = cd.get(str(uid), 0); now = int(time.time())
    if now - last < COOLDOWN_SEC: return False, COOLDOWN_SEC - (now - last)
    cd[str(uid)] = now; save_cooldown(cd); return True, 0

def load_codes(): return _load(CODES_FILE, {})
def save_codes(c): _save(CODES_FILE, c)

def load_free_keys(): return _load(FREE_KEYS_FILE, {})
def save_free_keys(k): _save(FREE_KEYS_FILE, k)

def load_spent(): return _load(SPENT_FILE, {})
def save_spent(s): _save(SPENT_FILE, s)
def add_spent(uid, amt):
    s = load_spent(); s[str(uid)] = s.get(str(uid), 0) + amt; save_spent(s)
def get_spent(uid): return load_spent().get(str(uid), 0)

def load_gen_counts(): return _load(GEN_COUNTS_FILE, {})
def save_gen_counts(g): _save(GEN_COUNTS_FILE, g)
def add_gen_count(uid, lines):
    if str(uid) == str(ADMIN_ID): return
    g = load_gen_counts(); g[str(uid)] = g.get(str(uid), 0) + lines; save_gen_counts(g)
def get_gen_count(uid): return load_gen_counts().get(str(uid), 0)

def load_stock_log(): return _load(STOCK_LOG_FILE, {})
def save_stock_log(s): _save(STOCK_LOG_FILE, s)

def log_stock_trend(bucket, count, added=0):
    sl = load_stock_log(); today = time.strftime("%Y-%m-%d"); sl.setdefault(bucket, {})
    sl[bucket][today] = sl[bucket].get(today, 0) + added; sl[bucket]["_last_count"] = count
    save_stock_log(sl)

def stock_added_today(bucket):
    sl = load_stock_log(); today = time.strftime("%Y-%m-%d")
    return sl.get(bucket, {}).get(today, 0)

def set_last_update(bucket):
    lu = _load(LAST_UPDATE_FILE, {}); lu[bucket] = int(time.time()); _save(LAST_UPDATE_FILE, lu)

def get_last_update(bucket): return _load(LAST_UPDATE_FILE, {}).get(bucket, 0)

def fmt_ago(ts):
    if not ts: return "N/A"
    diff = int(time.time()) - ts
    if diff < 60: return "just now"
    if diff < 3600: return f"{diff//60}m ago"
    if diff < 86400: return f"{diff//3600}h ago"
    return f"{diff//86400}d ago"

def get_rate(bucket): return LINES_PER_CREDIT

def gen_key():
    return "FREE-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=4)) + "-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=4))

def load_remover_credits(): return _load(REMOVER_CREDITS_FILE, {})
def save_remover_credits(r): _save(REMOVER_CREDITS_FILE, r)
def get_remover_files(uid): return load_remover_credits().get(str(uid), 0)
def add_remover_files(uid, cnt):
    r = load_remover_credits(); r[str(uid)] = r.get(str(uid), 0) + cnt; save_remover_credits(r); return r[str(uid)]
def use_remover_file(uid):
    r = load_remover_credits(); cur = r.get(str(uid), 0)
    if cur <= 0: return False
    r[str(uid)] = cur - 1; save_remover_credits(r); return True

def load_purchases(): return _load(PURCHASE_HISTORY_FILE, {})
def save_purchases(p): _save(PURCHASE_HISTORY_FILE, p)
def log_purchase(uid, item, credits):
    p = load_purchases(); uid = str(uid); p.setdefault(uid, [])
    p[uid].append({"time": int(time.time()), "item": item, "credits": credits})
    p[uid] = p[uid][-30:]; save_purchases(p)

def load_promos(): return _load(PROMO_FILE, {})
def save_promos(p): _save(PROMO_FILE, p)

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