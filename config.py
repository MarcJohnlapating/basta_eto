import os, re, json, time, random, string, requests
from pathlib import Path

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9179770770:AAGz4Y3SwTte1nWh_CT7wqtIVngAtIe6SJQ")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7266947118"))
ADMIN_IDS = [int(x) for x in os.environ.get("ADMIN_IDS", str(ADMIN_ID)).split(",") if x.strip()]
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
RESULTS_DIR = Path("Results")
for d in (OUTDIR, USERDIR, PARTS_DIR, RESULTS_DIR):
    d.mkdir(exist_ok=True)

CREDITS_FILE = Path("credits.json")
CREDITS_BACKUP = Path("credits_backup.json")
TUTORIAL_FILE = Path(".tutorial_done.json")
QR_FILE = Path("qr.jpg")
STATE_FILE = Path(".gen_state.json")
PROFILES_FILE = Path("profiles.json")
BANNED_FILE = Path("banned.json")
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
PROCESSED_FILES = Path(".processed_files.json")
LOCK_FILE = Path(".processing_lock.json")
RATELIMIT_FILE = Path(".ratelimit.json")
AUTODL_STATE_FILE = Path("file_autodl_state.json")
AUTODL_OWNED_FILE = Path("file_autodl_owned.json")

ACCESS_KEY_FILE = Path("access_keys.json")
USED_KEY_FILE = Path("used_keys.json")

MAX_DOC_SIZE = 19 * 1024 * 1024
MAX_REMOVER_SIZE = 200 * 1024 * 1024
LINES_PER_CREDIT = 20
REF_BONUS = 50
REF_MILESTONES = [(5, 2000), (10, 5000), (50, 20000)]
URL_REMOVER_COST = 50
AUTODL_COST = 200
LOW_BALANCE_THRESHOLD = 50
LOW_STOCK_THRESHOLD = 1000
COOLDOWN_SEC = 5
RATE_LIMIT_FILES = 2
RATE_LIMIT_WINDOW = 60

KEY_TTL_SECONDS = int(os.getenv("KEY_TTL_SECONDS", "86400"))
MAX_ACCOUNTS_PER_KEY = int(os.getenv("MAX_ACCOUNTS_PER_KEY", "1000"))
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "5"))
MAX_THREADS = int(os.getenv("MAX_THREADS", "5"))

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
BUCKETS = ["gmail", "yahoo", "garena"]
BUCKET_ICONS = {"gmail": "📧", "yahoo": "💌", "garena": "🎮"}
REMOVER_PACKS = {"1": {"files": 1, "credits": 50}, "5": {"files": 5, "credits": 200}, "15": {"files": 15, "credits": 500}}

def _load(p: Path, default):
    if not p.exists(): return default
    try: return json.loads(p.read_text())
    except Exception: return default
def _save(p: Path, data): p.write_text(json.dumps(data, indent=2))

def send_msg(chat_id, text, reply_markup=None):
    d = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if reply_markup: d["reply_markup"] = reply_markup
    try: requests.post(f"{API}/sendMessage", data=d, timeout=15)
    except Exception as e: print("send_msg:", e)

def edit_msg(chat_id, message_id, text, reply_markup=None):
    d = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if reply_markup: d["reply_markup"] = reply_markup
    try: requests.post(f"{API}/editMessageText", data=d, timeout=15)
    except Exception: pass

def delete_msg(chat_id, message_id):
    try: requests.post(f"{API}/deleteMessage", data={"chat_id": chat_id, "message_id": message_id}, timeout=10)
    except Exception: pass

def forward_msg(chat_id, from_chat_id, message_id):
    try: requests.post(f"{API}/forwardMessage", data={"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": message_id}, timeout=15)
    except Exception: pass

def send_doc(chat_id, filepath, caption=""):
    try:
        with open(filepath, "rb") as f:
            requests.post(f"{API}/sendDocument", data={"chat_id": chat_id, "caption": caption, "parse_mode": "HTML"}, files={"document": f}, timeout=120)
        return True
    except Exception as e: print("send_doc:", e); return False

def download_file(file_id, dest, retries=3):
    for i in range(retries):
        try:
            r = requests.get(f"{API}/getFile", params={"file_id": file_id}, timeout=30).json()
            if not r.get("ok"): return False
            url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{r['result']['file_path']}"
            with requests.get(url, stream=True, timeout=300) as res:
                res.raise_for_status()
                with open(dest, "wb") as f:
                    for ch in res.iter_content(8192): f.write(ch)
            return True
        except Exception: time.sleep(1)
    return False

def get_user_profile_photo(user_id):
    try:
        r = requests.get(f"{API}/getUserProfilePhotos", params={"user_id": user_id, "limit": 1}, timeout=10).json()
        if r.get("ok") and r["result"]["total_count"] > 0:
            fid = r["result"]["photos"][0][-1]["file_id"]
            f = requests.get(f"{API}/getFile", params={"file_id": fid}, timeout=10).json()
            if f.get("ok"): return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{f['result']['file_path']}"
    except Exception: pass
    return None

def load_processed(): return _load(PROCESSED_FILES, [])
def is_processed(fid): return fid in load_processed()
def mark_processed(fid):
    p = load_processed()
    if fid not in p: p.append(fid); _save(PROCESSED_FILES, p[-500:])

def load_lock(): return _load(LOCK_FILE, {})
def is_locked(uid): return load_lock().get(str(uid), False)
def set_lock(uid, val=True):
    l = load_lock(); l[str(uid)] = val; _save(LOCK_FILE, l)

def rate_limit_check(uid):
    rl = _load(RATELIMIT_FILE, {}); u = str(uid); now = int(time.time())
    times = [t for t in rl.get(u, []) if now - t < RATE_LIMIT_WINDOW]
    if len(times) >= RATE_LIMIT_FILES: return False, RATE_LIMIT_WINDOW - (now - times[0])
    times.append(now); rl[u] = times; _save(RATELIMIT_FILE, rl); return True, 0

def load_credits(): return _load(CREDITS_FILE, {})
def save_credits(c): _save(CREDITS_FILE, c); _save(CREDITS_BACKUP, c)
def get_credit(uid): return load_credits().get(str(uid), 0)
def add_credit(uid, amt):
    c = load_credits(); c[str(uid)] = c.get(str(uid), 0) + amt; save_credits(c); return c[str(uid)]
def deduct_credit(uid, amt):
    c = load_credits(); bal = c.get(str(uid), 0)
    if bal < amt: return False, bal
    c[str(uid)] = bal - amt; save_credits(c); return True, c[str(uid)]
def remove_credit(uid):
    c = load_credits()
    if str(uid) in c: c.pop(str(uid), None); save_credits(c); return True
    return False

def load_profiles(): return _load(PROFILES_FILE, {})
def save_profiles(p): _save(PROFILES_FILE, p)
def update_profile(user):
    uid = str(user.get("id")); p = load_profiles()
    p[uid] = {"id": uid, "username": user.get("username",""), "first_name": user.get("first_name",""),
              "last_name": user.get("last_name",""), "full_name": f"{user.get('first_name','')} {user.get('last_name','')}".strip(),
              "last_active": int(time.time())}
    save_profiles(p)
def get_profile(uid): return load_profiles().get(str(uid), {})

def load_banned(): return _load(BANNED_FILE, [])
def save_banned(l): _save(BANNED_FILE, l)
def is_banned(uid): return str(uid) in load_banned()
def ban_user(uid):
    b = load_banned()
    if str(uid) not in b: b.append(str(uid)); save_banned(b)
    remove_credit(uid)
def unban_user(uid):
    b = load_banned()
    if str(uid) in b: b.remove(str(uid)); save_banned(b); return True
    return False

def load_tutorial_done(): return _load(TUTORIAL_FILE, [])
def mark_tutorial_done(uid):
    d = load_tutorial_done()
    if str(uid) not in d: d.append(str(uid)); _save(TUTORIAL_FILE, d)

def get_state(uid): return _load(STATE_FILE, {}).get(str(uid), {})
def set_state(uid, s): st = _load(STATE_FILE, {}); st[str(uid)] = s; _save(STATE_FILE, st)
def clear_state(uid): st = _load(STATE_FILE, {}); st.pop(str(uid), None); _save(STATE_FILE, st)

def load_codes(): return _load(CODES_FILE, {})
def save_codes(c): _save(CODES_FILE, c)
def load_free_keys(): return _load(FREE_KEYS_FILE, {})
def save_free_keys(k): _save(FREE_KEYS_FILE, k)
def gen_key(): return "FREE-" + "".join(random.choices(string.ascii_uppercase+string.digits, k=4)) + "-" + "".join(random.choices(string.ascii_uppercase+string.digits, k=4))

def load_refs(): return _load(REF_FILE, {})
def save_refs(r): _save(REF_FILE, r)
def load_ref_state(): return _load(REF_STATE_FILE, {"on": True})
def save_ref_state(s): _save(REF_STATE_FILE, s)
def load_ref_milestones(): return _load(REF_MILESTONE_FILE, {})
def save_ref_milestones(m): _save(REF_MILESTONE_FILE, m)
def load_maint(): return _load(MAINT_FILE, {"on": False})
def save_maint(m): _save(MAINT_FILE, m)

def load_spent(): return _load(SPENT_FILE, {})
def add_spent(uid, amt): s = load_spent(); s[str(uid)] = s.get(str(uid), 0) + amt; _save(SPENT_FILE, s)
def get_spent(uid): return load_spent().get(str(uid), 0)
def load_gen_counts(): return _load(GEN_COUNTS_FILE, {})
def add_gen_count(uid, lines):
    if str(uid) == str(ADMIN_ID): return
    g = load_gen_counts(); g[str(uid)] = g.get(str(uid), 0) + lines; _save(GEN_COUNTS_FILE, g)
def get_gen_count(uid): return load_gen_counts().get(str(uid), 0)

def load_history(): return _load(HISTORY_FILE, {})
def log_history(uid, act):
    h = load_history(); u = str(uid); h.setdefault(u, [])
    h[u].append({"time": int(time.time()), "action": act}); h[u] = h[u][-20:]; _save(HISTORY_FILE, h)

def load_receipt_log(): return _load(RECEIPT_LOG_FILE, [])
def log_receipt(uid, act, meta=""):
    rl = load_receipt_log(); rl.append({"time": int(time.time()), "uid": str(uid), "action": act, "meta": meta}); _save(RECEIPT_LOG_FILE, rl[-50:])

def load_feedback_log(): return _load(FEEDBACK_LOG_FILE, [])
def log_feedback(uid, text, is_photo=False):
    fl = load_feedback_log(); fl.append({"time": int(time.time()), "uid": str(uid), "text": text, "photo": is_photo}); _save(FEEDBACK_LOG_FILE, fl[-50:])

def load_remover_credits(): return _load(REMOVER_CREDITS_FILE, {})
def get_remover_files(uid): return load_remover_credits().get(str(uid), 0)
def add_remover_files(uid, cnt):
    r = load_remover_credits(); r[str(uid)] = r.get(str(uid), 0) + cnt; _save(REMOVER_CREDITS_FILE, r); return r[str(uid)]
def use_remover_file(uid):
    r = load_remover_credits(); cur = r.get(str(uid), 0)
    if cur <= 0: return False
    r[str(uid)] = cur - 1; _save(REMOVER_CREDITS_FILE, r); return True

def load_purchases(): return _load(PURCHASE_HISTORY_FILE, {})
def log_purchase(uid, item, credits):
    p = load_purchases(); u = str(uid); p.setdefault(u, [])
    p[u].append({"time": int(time.time()), "item": item, "credits": credits}); _save(PURCHASE_HISTORY_FILE, p[u][-30:] and p)

def load_autodl_state(): return _load(AUTODL_STATE_FILE, {"on": True})
def save_autodl_state(s): _save(AUTODL_STATE_FILE, s)
def load_autodl_owned(): return _load(AUTODL_OWNED_FILE, {})
def has_autodl(uid): return str(uid) in load_autodl_owned()
def grant_autodl(uid):
    o = load_autodl_owned(); o[str(uid)] = int(time.time()); _save(AUTODL_OWNED_FILE, o)
def autodl_visible(): return load_autodl_state().get("on", True)

def check_cooldown(uid):
    cd = _load(COOLDOWN_FILE, {}); last = cd.get(str(uid), 0); now = int(time.time())
    if now - last < COOLDOWN_SEC: return False, COOLDOWN_SEC - (now - last)
    cd[str(uid)] = now; _save(COOLDOWN_FILE, cd); return True, 0

def bucket_stock(b):
    p = OUTDIR / f"{b}.txt"
    return sum(1 for _ in open(p, errors="replace")) if p.exists() else 0

URL_ANY_RE = re.compile(r"(?:https?://|www\.|t\.me/|telegram\.me/)\S+", re.IGNORECASE)
DOMAIN_RE = re.compile(r"^(?:https?://)?(?:[a-z0-9-]+\.)+(?:com|net|org|ph|io|co|me|tv|xyz|cc|ru|info|site|online)(?:/[^\s:]*)?[\s:/|]+", re.IGNORECASE)

def strip_urls(t): return re.sub(r"^\s*[a-z0-9.-]+\.(?:com|net|org|ph|io|co|me|tv|xyz)(?:/\S*?)?[:\s|]+", "", URL_ANY_RE.sub("", t), flags=re.IGNORECASE).strip()

def clean_userpass(line):
    line = line.strip()
    m = re.search(r"USERNAME[:=]\s*([^|\s]+).*?PASSWORD[:=]\s*([^|\s]+)", line, re.IGNORECASE)
    if m: return f"{m.group(1)}:{m.group(2)}"
    line = DOMAIN_RE.sub("", URL_ANY_RE.sub("", line))
    parts = line.split(":")
    return f"{parts[-2].strip()}:{parts[-1].strip()}" if len(parts) >= 3 else line.strip(" |")

def is_clean_text(line):
    if not line or len(line) < 3 or ":" not in line: return False
    low = line.lower()
    if any(x in low for x in ("http","www.",".com/","t.me/","@hotmail.")): return False
    bad = sum(1 for c in line if ord(c) < 32 or (ord(c) > 126 and c not in "ñÑáéíóúÁÉÍÓÚ"))
    return bad / len(line) <= 0.3

def fmt_ago(ts):
    if not ts: return "N/A"
    d = int(time.time()) - ts
    if d < 60: return "just now"
    if d < 3600: return f"{d//60}m ago"
    if d < 86400: return f"{d//3600}h ago"
    return f"{d//86400}d ago"