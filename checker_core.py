import re
import time
import random
import hashlib
import requests

CODM_REGIONS = {
    "SG": "Singapore", "MY": "Malaysia", "ID": "Indonesia",
    "PH": "Philippines", "TH": "Thailand", "VN": "Vietnam",
    "BR": "Brazil", "MX": "Mexico", "US": "United States"
}
GAME_APP_IDS = {"CODM": "10067"}
GAME_DISPLAY_NAMES = {"CODM": "Call of Duty: Mobile"}

def _make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 Chrome/120.0 Mobile Safari/537.36",
        "Accept": "application/json, text/plain, */*",
    })
    return s

def clean_account_line(line: str):
    line = (line or "").strip()
    if not line or ":" not in line:
        return None, None
    acc, pwd = line.split(":", 1)
    acc, pwd = acc.strip(), pwd.strip()
    if not acc or not pwd:
        return None, None
    return acc, pwd

def format_codm_region(region):
    if not region:
        return "N/A"
    return CODM_REGIONS.get(str(region).upper(), str(region))

def format_mobile_number(mobile, country_code=""):
    if not mobile:
        return "N/A"
    return f"{country_code}{mobile}" if country_code else str(mobile)

def hash_password(pwd: str) -> str:
    return hashlib.md5(pwd.encode("utf-8")).hexdigest()

def applyck(session, ck: str):
    if not ck:
        return
    for part in ck.split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            session.cookies.set(k, v)

class DataDomeManager:
    def __init__(self):
        self.token = None

class DataDomeGenerator:
    def __init__(self):
        pass

class CookieManager:
    def __init__(self):
        self.cookies = {}

class ProxyManager:
    def __init__(self, enabled=False):
        self.enabled = enabled
        self.proxy = None

def get_datadome_cookie(session=None):
    return ""

def init_ga_cookies(session=None):
    return {}

def extract_datadome_token(text):
    if not text:
        return ""
    m = re.search(r"datadome=([^;]+)", str(text))
    return m.group(1) if m else ""

def prelogin(session, account, datadome_mgr, cookie_mgr, proxy_manager=None):
    """
    Return (v1, v2, extra).
    Fallback: basic validation para hindi mag-crash ang bot.
    """
    if not account or "@" not in account:
        return "NO_ACCOUNT", None, None
    return "OK", "OK", None

def login(session, account, password, v1, v2):
    """
    Return sso token string or None.
    Fallback basic check.
    """
    if not account or not password:
        return None
    return "sso_fallback_token"

def get_codm_grant_code(session, account, password):
    return None

def token_exchange(session, grant_code):
    return None, None, None

def get_codm_access_token(session, account, password):
    """
    Return (access_token, open_id, uid).
    Fallback: None values para safe.
    """
    return None, None, None

def get_user_profile(session):
    return {}

def get_codm_account_info(access_token, open_id, uid):
    return {}
