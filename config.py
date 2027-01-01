# config.py

TOKEN = "9179770770:AAFf2VZFf9TMKRGaeTb1YrP9Grcntt_mBew"
ADMIN_IDS = [7266947118]

# Links
MAIN_CHANNEL_URL = "https://t.me/chninya"
LEGITIMACY_URL = "https://t.me/ligettt"
FEEDBACK_URL = "https://t.me/txtwithinfo"

# Credit Packages
CREDIT_PACKAGES = {
    "20": {"price": "₱20", "credits": 5000},
    "50": {"price": "₱50", "credits": 50000},
    "100": {"price": "₱100", "credits": 100000},
}

# Premium Plans
PREMIUM_PLANS = {
    "1m": {"price": "₱99", "days": 30, "name": "1 Month"},
    "3m": {"price": "₱249", "days": 90, "name": "3 Months"},
    "6m": {"price": "₱499", "days": 180, "name": "6 Months"},
    "1y": {"price": "₱899", "days": 365, "name": "1 Year"},
}

# System Rules
LINES_PER_CREDIT = 10
FREE_DAILY_LIMIT = 50
PREMIUM_CREDIT_BONUS = 1.20
DEFAULT_BAN_DAYS = 7
MAX_TXT_SIZE_MB = 20
AUTO_DELETE_SECONDS = 120
FILENAME_SUFFIX = "aeripremium"

# Cleaner (Duplicate Remover & URL Remover)
CLEANER_COST = 100
CLEANER_MAX_FILES = 5

# Default QR (pwedeng palitan via Admin -> Receipts)
DEFAULT_QR_FILE_ID = None

# CODM Account / Loot
CODM_ACCOUNT_TEXT = "🔑 CODM Account Looted\nStatus: Ready"

DATA_DIR = "data"