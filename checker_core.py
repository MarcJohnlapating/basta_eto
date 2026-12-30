import re, hashlib, requests

CODM_REGIONS = {"SG": "Singapore", "MY": "Malaysia", "ID": "Indonesia", "PH": "Philippines", "TH": "Thailand", "VN": "Vietnam", "BR": "Brazil"}
GAME_APP_IDS = {"CODM": "10067"}
GAME_DISPLAY_NAMES = {"CODM": "Call of Duty: Mobile"}

def _make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": "GarenaMSDK/4.0.19 (Linux; Android 12; Mobile) OkHttp/4.9.0",
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded"
    })
    return s

def clean_account_line(line):
    line = (line or "").strip()
    if ":" not in line: return None, None
    a, p = line.split(":", 1)
    return (a.strip(), p.strip()) if a.strip() and p.strip() else (None, None)

def format_codm_region(r): return CODM_REGIONS.get(str(r).upper(), str(r or "N/A"))
def format_mobile_number(m, c=""): return f"{c}{m}" if m else "N/A"
def hash_password(pwd): return hashlib.md5(pwd.encode()).hexdigest()
def applyck(session, ck):
    for part in (ck or "").split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1); session.cookies.set(k, v)

class DataDomeManager: pass
class DataDomeGenerator: pass
class CookieManager: pass
class ProxyManager:
    def __init__(self, enabled=False): self.enabled = enabled
def get_datadome_cookie(s=None): return ""
def init_ga_cookies(s=None): return {}
def extract_datadome_token(t):
    m = re.search(r"datadome=([^;]+)", str(t or ""))
    return m.group(1) if m else ""

def prelogin(session, account, datadome_mgr, cookie_mgr, proxy_manager=None):
    try:
        r = session.post("https://sso.garena.com/api/prelogin", data={"id": account, "app_id": "10067", "format": "json"}, timeout=12)
        j = r.json()
        if j.get("error"): return "NO_ACCOUNT", None, None
        return j.get("v1", "OK"), j.get("v2", "OK"), None
    except Exception:
        return "NETWORK_ERROR", None, None

def login(session, account, password, v1, v2):
    try:
        r = session.post("https://sso.garena.com/api/login", data={
            "id": account, "password": password, "v1": v1, "v2": v2, "app_id": "10067", "format": "json"
        }, timeout=12)
        j = r.json()
        if j.get("error"): return None
        return j.get("token") or "sso_ok"
    except Exception:
        return None

def get_codm_grant_code(session, account, password):
    return None

def token_exchange(session, code):
    return None, None, None

def get_codm_access_token(session, account, password):
    try:
        r = session.post("https://100067.connect.garena.com/oauth/token", data={"grant_type": "password", "username": account, "password": password}, timeout=12)
        j = r.json()
        if j.get("access_token"):
            return j["access_token"], str(j.get("open_id", "N/A")), str(j.get("uid", "N/A"))
    except Exception: pass
    return None, None, None

def get_user_profile(session):
    try:
        r = session.get("https://account.garena.com/api/account/profile", timeout=12)
        j = r.json()
        if isinstance(j, dict): return j
    except Exception: pass
    return {}

def get_codm_account_info(access_token, open_id, uid):
    try:
        r = requests.get("https://api.codm.garena.com/api/v1/player/info", headers={"Authorization": f"Bearer {access_token}"}, timeout=12)
        j = r.json()
        if isinstance(j, dict): return j
    except Exception: pass
    return {}