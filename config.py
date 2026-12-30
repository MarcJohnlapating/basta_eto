import os, re, json, time, random, string, requests
from pathlib import Path

BOT_TOKEN = os.environ.get("BOT_TOKEN", "9179770770:AAEsOntesklfjJtaqs7Q_8eDdBAIrjEMa9o")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "7266947118"))
ADMIN_IDS = [ADMIN_ID]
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
PARTS_DIR = Path("parts_logs")
RESULTS_DIR = Path("Results")
for d in (OUTDIR, PARTS_DIR, RESULTS_DIR):
    d.mkdir(exist_ok=True)

CREDITS_FILE = Path("credits.json")
PROFILES_FILE = Path("profiles.json")
BANNED_FILE = Path("banned.json")
TUTORIAL_FILE = Path(".tutorial_done.json")
QR_FILE = Path("qr.jpg")
STATE_FILE = Path(".gen_state.json")
REF_FILE = Path("referrals.json")
REF_MILESTONE_FILE = Path("referral_milestones.json")
REF_STATE_FILE = Path("referral_state.json")
MAINT_FILE = Path("maintenance.json")
CODES_FILE = Path("redeem_codes.json")
FREE_KEYS_FILE = Path("free_keys.json")
RECEIPT_LOG_FILE = Path("receipts_log.json")
FEEDBACK_LOG_FILE = Path("feedback_log.json")
SPENT_FILE = Path("spent.json")
GEN_COUNTS_FILE = Path("gen_counts.json")
STOCK_LOG_FILE = Path("stock_log.json")
ACCESS_KEY_FILE = Path("access_keys.json")
USED_KEY_FILE = Path("used_keys.json")

LINES_PER_CREDIT = 20
REF_BONUS = 50
REF_MILESTONES = [(5, 2000), (10, 5000), (50, 20000)]
URL_REMOVER_COST = 50
MAX_DOC_SIZE = 19 * 1024 * 1024
MAX_REMOVER_SIZE = 200 * 1024 * 1024
COOLDOWN_SEC = 5
KEY_TTL_SECONDS = 86400
MAX_ACCOUNTS_PER_KEY = 1000
MAX_FILE_SIZE_MB = 5
MAX_THREADS = 5

API = f"https://api.telegram.org/bot{BOT_TOKEN}"
BUCKETS = ["gmail", "yahoo", "garena"]
BUCKET_ICONS = {"gmail": "📧", "yahoo": "💌", "garena": "🎮"}

def _load(p: Path, default):
    if not p.exists(): return default
    try: return json.loads(p.read_text())
    except Exception: return default

def _save(p: Path, data):
    p.write_text(json.dumps(data, indent=2))

def send_msg(chat_id, text, reply_markup=None):
    d = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    if reply_markup: d["reply_markup"] = reply_markup
    try: requests.post(f"{API}/sendMessage", data=d, timeout=15)
    except Exception: pass

def forward_msg(chat_id, from_chat_id, message_id):
    try: requests.post(f"{API}/forwardMessage", data={"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": message_id}, timeout=15)
    except Exception: pass

def download_file(fid, dest):
    try:
        r = requests.get(f"{API}/getFile", params={"file_id": fid}, timeout=30).json()
        if not r.get("ok"): return False
        url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{r['result']['file_path']}"
        with requests.get(url, stream=True, timeout=120) as res:
            res.raise_for_status()
            with open(dest, "wb") as f:
                for ch in res.iter_content(8192): f.write(ch)
        return True
    except Exception: return False

def load_credits(): return _load(CREDITS_FILE, {})
def save_credits(c): _save(CREDITS_FILE, c)
def get_credit(uid): return load_credits().get(str(uid), 0)
def add_credit(uid, amt):
    c = load_credits(); c[str(uid)] = c.get(str(uid), 0) + amt; save_credits(c); return c[str(uid)]
def deduct_credit(uid, amt):
    c = load_credits(); bal = c.get(str(uid), 0)
    if bal < amt: return False, bal
    c[str(uid)] = bal - amt; save_credits(c); return True, c[str(uid)]
def remove_credit(uid):
    c = load_credits(); c.pop(str(uid), None); save_credits(c)

def load_profiles(): return _load(PROFILES_FILE, {})
def update_profile(user):
    uid = str(user.get("id")); p = load_profiles()
    p[uid] = {"id": uid, "username": user.get("username", ""), "full_name": f"{user.get('first_name','')} {user.get('last_name','')}".strip()}
    _save(PROFILES_FILE, p)
def get_profile(uid): return load_profiles().get(str(uid), {})

def load_banned(): return _load(BANNED_FILE, [])
def is_banned(uid): return str(uid) in load_banned()
def ban_user(uid):
    b = load_banned()
    if str(uid) not in b: b.append(str(uid)); _save(BANNED_FILE, b)
    remove_credit(uid)
def unban_user(uid):
    b = load_banned()
    if str(uid) in b: b.remove(str(uid)); _save(BANNED_FILE, b); return True
    return False

def get_state(uid): return _load(STATE_FILE, {}).get(str(uid), {})
def set_state(uid, s): st = _load(STATE_FILE, {}); st[str(uid)] = s; _save(STATE_FILE, st)
def clear_state(uid): st = _load(STATE_FILE, {}); st.pop(str(uid), None); _save(STATE_FILE, st)

def load_codes(): return _load(CODES_FILE, {})
def save_codes(c): _save(CODES_FILE, c)
def load_free_keys(): return _load(FREE_KEYS_FILE, {})
def save_free_keys(k): _save(FREE_KEYS_FILE, k)
def gen_key():
    a = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    b = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"FREE-{a}-{b}"

def load_refs(): return _load(REF_FILE, {})
def save_refs(r): _save(REF_FILE, r)
def load_ref_state(): return _load(REF_STATE_FILE, {"on": True})
def save_ref_state(s): _save(REF_STATE_FILE, s)
def load_maint(): return _load(MAINT_FILE, {"on": False})
def save_maint(m): _save(MAINT_FILE, m)

def bucket_stock(b):
    p = OUTDIR / f"{b}.txt"
    return sum(1 for _ in open(p, errors="replace")) if p.exists() else 0

URL_RE = re.compile(r"(?:https?://|www\.|t\.me/|telegram\.me/)\S+", re.IGNORECASE)
DOM_RE = re.compile(r"^(?:https?://)?(?:[a-z0-9-]+\.)+(?:com|net|org|ph|io|co|me|tv|xyz|cc|ru|info|site|online)(?:/[^\s:]*)?[\s:/|]+", re.IGNORECASE)

def strip_urls(t): return re.sub(r"^\s*[a-z0-9.-]+\.(?:com|net|org|ph|io|co|me|tv|xyz)(?:/\S*?)?[:\s|]+", "", URL_RE.sub("", t), flags=re.IGNORECASE).strip()

def clean_userpass(line):
    line = line.strip()
    m = re.search(r"USERNAME[:=]\s*([^|\s]+).*?PASSWORD[:=]\s*([^|\s]+)", line, re.IGNORECASE)
    if m: return f"{m.group(1)}:{m.group(2)}"
    line = DOM_RE.sub("", URL_RE.sub("", line))
    parts = line.split(":")
    return f"{parts[-2].strip()}:{parts[-1].strip()}" if len(parts) >= 3 else line.strip(" |")

def is_clean_text(line):
    if not line or len(line) < 3 or ":" not in line: return False
    low = line.lower()
    if any(x in low for x in ("http", "www.", ".com/", "t.me/", "@hotmail.")): return False
    bad = sum(1 for c in line if ord(c) < 32 or (ord(c) > 126 and c not in "ñÑáéíóúÁÉÍÓÚ"))
    return bad / len(line) <= 0.3
