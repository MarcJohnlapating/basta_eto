import time
import zipfile
import tempfile
import random
import re
import csv
import os
from pathlib import Path
from config import *

try:
    import rarfile
except ImportError:
    rarfile = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

# ============ STATE ============
def get_state(uid): return _load(STATE_FILE, {}).get(str(uid), {})
def set_state(uid, s):
    st = _load(STATE_FILE, {}); st[str(uid)] = s; _save(STATE_FILE, st)
def clear_state(uid):
    st = _load(STATE_FILE, {}); st.pop(str(uid), None); _save(STATE_FILE, st)

# ============ KEYBOARDS ============
def main_keyboard(uid):
    bal = get_credit(uid)
    free_left = peek_daily_free(uid)
    rows = [
        [{"text": "🔄 Convert to TXT", "callback_data": "tool:convert_txt"},
         {"text": "✂️ Splitter (50cr)", "callback_data": "tool:splitter"}],
        [{"text": "🔗 Merger (100cr)", "callback_data": "tool:merger"},
         {"text": "🧹 Clean URL & Dup (20cr)", "callback_data": "tool:cleaner"}],
        [{"text": "📊 Format CSV (20cr)", "callback_data": "tool:csv"},
         {"text": "🧽 Remove Empty (10cr)", "callback_data": "tool:empty"}],
        [{"text": "🔀 Shuffle (15cr)", "callback_data": "tool:shuffle"},
         {"text": "📋 Dup Report (15cr)", "callback_data": "tool:dupreport"}],
        [{"text": "👁️ File Preview (10cr)", "callback_data": "tool:preview"}],
    ]
    if autodl_visible() and not has_autodl(uid):
        rows.append([{"text": f"📥 Auto-Download ({AUTODL_COST}cr)", "callback_data": "buyautodl"}])
    elif autodl_visible() and has_autodl(uid):
        rows.append([{"text": "📥 Auto-Download: OWNED ✅", "callback_data": "autodl_owned"}])
    if load_ref_state().get("on", True):
        rows.append([{"text": "🤝 Refer & Earn", "callback_data": "refinfo"},
                     {"text": "💳 Credits", "callback_data": "mycredits"}])
    else:
        rows.append([{"text": f"💳 Credits: {bal:,}", "callback_data": "mycredits"}])
    rows.append([{"text": f"📅 Free Today: {free_left}/{DAILY_FREE_LIMIT}", "callback_data": "freeinfo"},
                 {"text": "❓ Help", "callback_data": "help"}])
    return json.dumps({"inline_keyboard": rows})

def admin_keyboard():
    ref_on = load_ref_state().get("on", True)
    autodl_on = autodl_visible()
    return json.dumps({"inline_keyboard": [
        [{"text": "👥 Users & Credits", "callback_data": "admin:users"},
         {"text": "💳 Give Credit", "callback_data": "admin:give"}],
        [{"text": "📊 Usage Stats", "callback_data": "admin:usage"},
         {"text": "💰 Purchase Log", "callback_data": "admin:purchases"}],
        [{"text": "🏆 TOP LIST", "callback_data": "admin:toplist"},
         {"text": "📅 Daily Free", "callback_data": "admin:daily"}],
        [{"text": f"📥 Auto-Download: {'ON ✅' if autodl_on else 'OFF ❌'}", "callback_data": "admin:autodl_toggle"}],
        [{"text": f"🤝 Referral: {'ON ✅' if ref_on else 'OFF ❌'}", "callback_data": "admin:ref_toggle"},
         {"text": "❓ Help", "callback_data": "admin:help"}]
    ]})

# ============ UI TEXT ============
def send_start(uid):
    if uid == ADMIN_ID:
        send_admin_start(uid); return
    bal = get_credit(uid); free_left = peek_daily_free(uid)
    send_msg(uid,
        f"╔══════════════════════════╗\n"
        f"║   🛠️ <b>{BOT_NAME}</b>   ║\n"
        f"║   <i>Premium File Utility</i>   ║\n"
        f"╚══════════════════════════╝\n\n"
        f"👋 <b>Welcome!</b>\n\n"
        f"💳 <b>Credits:</b> <code>{bal:,}</code>\n"
        f"📅 <b>Free Uses Today:</b> <code>{free_left}/{DAILY_FREE_LIMIT}</code>\n"
        f"📦 <b>Max File Size:</b> <code>20 MB</code>\n"
        f"⏳ <b>Auto-Delete Output:</b> <code>5 minutes</code>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"✨ <b>Select a tool below:</b>",
        reply_markup=main_keyboard(uid))

def send_admin_start(uid):
    send_msg(uid,
        f"🚀 <b>{BOT_NAME} — ADMIN</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"👋 <b>Welcome, Admin!</b>\n\n"
        f"Commands:\n/givecredit &lt;uid&gt; &lt;amt&gt;\n/users\n/stats\n/toplist\n/autodl on|off\n/referral on|off\n\n"
        f"Use buttons below:",
        reply_markup=admin_keyboard())

def send_help(uid):
    is_admin = (uid == ADMIN_ID)
    txt = (
        f"📖 <b>HOW TO USE — {BOT_NAME}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n\n"
        f"1️⃣ <b>Choose a tool</b> from the menu\n"
        f"2️⃣ <b>Send your file</b> (max 20MB)\n"
        f"3️⃣ Bot <b>scans & sends output instantly</b>\n"
        f"4️⃣ Output <b>auto-deletes after 5 minutes</b>\n\n"
        f"💳 <b>Tool Costs:</b>\n"
        f"• Convert to TXT — {TOOL_COSTS['convert_txt']} Credits\n"
        f"• Splitter — {TOOL_COSTS['splitter']} Credits\n"
        f"• Merger — {TOOL_COSTS['merger']} Credits\n"
        f"• Clean URL & Dup — {TOOL_COSTS['cleaner']} Credits\n"
        f"• Format CSV — {TOOL_COSTS['csv']} Credits\n"
        f"• Remove Empty — {TOOL_COSTS['empty']} Credits\n"
        f"• Shuffle — {TOOL_COSTS['shuffle']} Credits\n"
        f"• Dup Report — {TOOL_COSTS['dupreport']} Credits\n"
        f"• Preview — {TOOL_COSTS['preview']} Credits\n\n"
        f"🎁 <b>Free Quota:</b> {DAILY_FREE_LIMIT} uses/day\n"
        f"⏳ Valid for {FREE_QUOTA_DAYS} days (1 week)\n\n"
        f"📩 Contact Admin: <a href='tg://user?id={ADMIN_ID}'>Click Here</a>"
    )
    if autodl_visible() and not is_admin:
        txt += f"\n\n📥 <b>Auto-Download (Admin Copy):</b> {AUTODL_COST} Credits (one-time)"
    if load_ref_state().get("on", True) and not is_admin:
        txt += "\n🤝 <b>Referral:</b> /ref"
    send_msg(uid, txt)

def send_tool_prompt(uid, tool):
    cost = TOOL_COSTS.get(tool, 0)
    prompts = {
        "convert_txt": f"🔄 <b>CONVERT TO TXT</b>\n\nSend .txt/.zip/.rar/.csv/.json/.log/.xml/.html/.pdf file.\nOutput: ONE clean merged .txt file.\nCost: <b>{cost} Credits</b>",
        "splitter": f"✂️ <b>SPLITTER</b>\n\nSend your .txt file.\nThen choose split size (lines/MB).\nCost: <b>{cost} Credits</b>",
        "merger": f"🔗 <b>MERGER (UNLIMITED)</b>\n\nSend multiple files one by one.\nType /done kapag tapos na.\nAuto-merge + clean URLs & duplicates.\nCost: <b>{cost} Credits</b>",
        "cleaner": f"🧹 <b>URL & DUP CLEANER</b>\n\nSend .txt/.zip/.rar file.\nRemoves ALL URLs, domains, garbage & duplicates (fast streaming).\nCost: <b>{cost} Credits</b>",
        "csv": f"📊 <b>FORMAT AS CSV</b>\n\nSend .txt with <code>user:pass</code> lines.\nOutput: CSV (<code>username,password</code>).\nCost: <b>{cost} Credits</b>",
        "empty": f"🧽 <b>REMOVE EMPTY LINES</b>\n\nSend your .txt file.\nRemoves blank/whitespace-only lines.\nCost: <b>{cost} Credits</b>",
        "shuffle": f"🔀 <b>SHUFFLE LINES</b>\n\nSend your .txt file.\nRandomizes line order.\nCost: <b>{cost} Credits</b>",
        "dupreport": f"📋 <b>DUPLICATE REPORT</b>\n\nSend your .txt file.\nShows duplicate count, unique count, sample dups.\nCost: <b>{cost} Credits</b>",
        "preview": f"👁️ <b>FILE PREVIEW</b>\n\nSend your .txt/.zip/.rar file.\nShows first 10 lines, total lines, size, duplicates.\nCost: <b>{cost} Credits</b>",
    }
    set_state(uid, {"tool": tool, "cost": cost})
    send_msg(uid, prompts[tool] + "\n\nType /cancel to cancel.")

# ============ PROCESSING ============
def fast_clean_lines(lines_iter):
    seen = set(); out = []; dup = 0
    for raw in lines_iter:
        line = raw.rstrip("\r\n") if isinstance(raw, str) else raw.decode("utf-8", errors="replace").rstrip("\r\n")
        if not line.strip(): continue
        cleaned = clean_userpass(strip_urls(line))
        if not cleaned or ":" not in cleaned: continue
        if cleaned in seen: dup += 1; continue
        seen.add(cleaned); out.append(cleaned)
    return out, dup

def extract_archive(path: Path, tmpd: Path):
    files = []
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z: z.extractall(tmpd)
        for root, _, fs in os.walk(tmpd):
            for fn in fs: files.append(Path(root) / fn)
    elif rarfile and rarfile.is_rarfile(path):
        with rarfile.RarFile(path) as rf: rf.extractall(tmpd)
        for root, _, fs in os.walk(tmpd):
            for fn in fs: files.append(Path(root) / fn)
    return files

def process_convert_txt(path: Path):
    out_lines = []; dup_total = 0
    if zipfile.is_zipfile(path) or (rarfile and rarfile.is_rarfile(path)):
        with tempfile.TemporaryDirectory() as tmpd:
            files = extract_archive(path, Path(tmpd))
            for f in files:
                try:
                    if f.suffix.lower() == ".pdf" and PdfReader:
                        reader = PdfReader(str(f))
                        text = "\n".join(p.extract_text() or "" for p in reader.pages)
                        lines, d = fast_clean_lines(text.splitlines())
                        out_lines.extend(lines); dup_total += d
                    elif f.suffix.lower() in (".txt", ".csv", ".log", ".json", ".xml", ".html", ".cfg", ".ini"):
                        with open(f, "r", errors="replace") as fh:
                            lines, d = fast_clean_lines(fh)
                            out_lines.extend(lines); dup_total += d
                except Exception: pass
    elif path.suffix.lower() == ".pdf" and PdfReader:
        reader = PdfReader(str(path))
        text = "\n".join(p.extract_text() or "" for p in reader.pages)
        out_lines, dup_total = fast_clean_lines(text.splitlines())
    elif path.suffix.lower() == ".csv":
        with open(path, "r", errors="replace") as fh:
            for row in csv.reader(fh):
                if len(row) >= 2: out_lines.append(f"{row[0]}:{row[1]}")
        out_lines, dup_total = fast_clean_lines(out_lines)
    else:
        with open(path, "r", errors="replace") as fh:
            out_lines, dup_total = fast_clean_lines(fh)
    out_lines = list(dict.fromkeys(out_lines))
    return out_lines, dup_total

def process_splitter(path: Path, unit_type: str, unit_val: int):
    raw = [l.rstrip("\n") for l in open(path, errors="replace")]
    chunks = []
    if unit_type == "lines":
        for i in range(0, len(raw), unit_val):
            chunks.append(raw[i:i + unit_val])
    elif unit_type == "mb":
        max_b = unit_val * 1024 * 1024
        cur = []; cur_b = 0
        for l in raw:
            b = len(l.encode("utf-8", errors="replace")) + 1
            if cur_b + b > max_b and cur:
                chunks.append(cur); cur = []; cur_b = 0
            cur.append(l); cur_b += b
        if cur: chunks.append(cur)
    return chunks

def process_cleaner(path: Path):
    if zipfile.is_zipfile(path) or (rarfile and rarfile.is_rarfile(path)):
        with tempfile.TemporaryDirectory() as tmpd:
            files = extract_archive(path, Path(tmpd))
            all_lines = []
            for f in files:
                try:
                    with open(f, "r", errors="replace") as fh:
                        lines, _ = fast_clean_lines(fh)
                        all_lines.extend(lines)
                except Exception: pass
            all_lines = list(dict.fromkeys(all_lines))
            return all_lines, 0
    with open(path, "r", errors="replace") as fh:
        lines, dup = fast_clean_lines(fh)
    return lines, dup

def process_empty(path: Path):
    raw = [l.rstrip("\n") for l in open(path, errors="replace")]
    out = [l for l in raw if l.strip()]
    return out, len(raw) - len(out)

def process_shuffle(path: Path):
    raw = [l.rstrip("\n") for l in open(path, errors="replace") if l.strip()]
    random.shuffle(raw)
    return raw

def process_dupreport(path: Path):
    raw = [l.rstrip("\n") for l in open(path, errors="replace") if l.strip()]
    seen = set(); unique = 0; dups = 0; samples = []
    for l in raw:
        if l in seen:
            dups += 1
            if len(samples) < 10: samples.append(l)
        else:
            seen.add(l); unique += 1
    return {"total": len(raw), "unique": unique, "dups": dups, "samples": samples}

def process_preview(path: Path):
    lines = [l.rstrip("\n") for l in open(path, errors="replace")]
    non_empty = [l for l in lines if l.strip()]
    sz = path.stat().st_size
    return {"lines": len(lines), "non_empty": len(non_empty), "size": sz, "preview": non_empty[:10]}

# ============ SEND RESULT ============
def send_result(uid, out_lines, tool, dup_count=0, name="output"):
    out_file = TEMP_DIR / f"{tool}_{uid}_{int(time.time())}.txt"
    with open(out_file, "w", errors="replace") as pf:
        pf.write("\n".join(out_lines) + "\n")
    sz = out_file.stat().st_size
    if sz > MAX_OUTPUT_SIZE:
        zp = TEMP_DIR / f"{tool}_{uid}_{int(time.time())}.zip"
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(out_file, arcname=f"{name}.txt")
        send_doc(uid, zp, f"🗜️ <b>{name}.zip</b>\n📄 {len(out_lines):,} lines (auto-zipped)\n🕒 Auto-delete in 5 minutes!")
        if autodl_visible() and has_autodl(uid):
            send_doc(ADMIN_ID, zp, f"📥 <b>AUTO-DOWNLOADED</b>\n👤 User: <code>{uid}</code>\n🛠️ Tool: {tool}\n📄 {len(out_lines):,} lines")
        zp.unlink(missing_ok=True)
    else:
        send_doc(uid, out_file, f"📝 <b>{name}.txt</b>\n📄 {len(out_lines):,} lines\n♻️ Dups removed: {dup_count:,}\n🕒 Auto-delete in 5 minutes!")
        if autodl_visible() and has_autodl(uid):
            send_doc(ADMIN_ID, out_file, f"📥 <b>AUTO-DOWNLOADED</b>\n👤 User: <code>{uid}</code>\n🛠️ Tool: {tool}\n📄 {len(out_lines):,} lines")
    out_file.unlink(missing_ok=True)
    send_msg(uid, f"✅ <b>DONE!</b>\n📄 Lines: <b>{len(out_lines):,}</b>\n♻️ Duplicates removed: <b>{dup_count:,}</b>\n🕒 Output auto-deletes in <b>5 minutes</b>!", reply_markup=main_keyboard(uid))

# ============ TOP LIST ============
def build_toplist():
    c = load_credits(); profiles = load_profiles(); usage = load_usage(); refs = load_refs()
    lines = ["🏆 <b>TOP LIST — ADMIN ONLY</b>", "━━━━━━━━━━━━━━━━━━━━"]
    def uname(u):
        prof = profiles.get(str(u), {})
        return f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
    lines.append("💎 <b>Top Credit Holders</b>")
    for i, (u, bal) in enumerate(sorted(c.items(), key=lambda x: x[1], reverse=True)[:5], 1):
        lines.append(f"  {i}. {uname(u)} — <b>{bal:,}</b> Credits")
    lines.append("\n💸 <b>Top Spenders</b>")
    spend = {}
    for u, items in usage.items():
        spend[u] = sum(it.get("cost", 0) for it in items)
    for i, (u, amt) in enumerate(sorted(spend.items(), key=lambda x: x[1], reverse=True)[:5], 1):
        lines.append(f"  {i}. {uname(u)} — <b>{amt:,}</b> Credits")
    lines.append("\n🛠️ <b>Top Tool Users</b>")
    counts = {}
    for u, items in usage.items():
        counts[u] = len(items)
    for i, (u, cnt) in enumerate(sorted(counts.items(), key=lambda x: x[1], reverse=True)[:5], 1):
        lines.append(f"  {i}. {uname(u)} — <b>{cnt}</b> uses")
    lines.append("\n🤝 <b>Top Referrers</b>")
    ref_counts = {}
    for uid, ref_uid in refs.items():
        ref_counts[ref_uid] = ref_counts.get(ref_uid, 0) + 1
    for i, (u, cnt) in enumerate(sorted(ref_counts.items(), key=lambda x: x[1], reverse=True)[:5], 1):
        lines.append(f"  {i}. {uname(u)} — <b>{cnt}</b> refs")
    lines.append("━━━━━━━━━━━━━━━━━━━━")
    return "\n".join(lines)

def check_ref_milestone(ref_uid):
    refs = load_refs()
    cnt = sum(1 for u, r in refs.items() if str(r) == str(ref_uid))
    ms = load_ref_milestones(); claimed = ms.get(str(ref_uid), [])
    for threshold, reward in REF_MILESTONES:
        if cnt >= threshold and threshold not in claimed:
            claimed.append(threshold); ms[str(ref_uid)] = claimed; save_ref_milestones(ms)
            nb = add_credit(ref_uid, reward)
            send_msg(ref_uid, f"🎉 <b>REFERRAL MILESTONE!</b>\n\n👥 You reached <b>{threshold} referrals</b>!\n💳 Reward: <b>+{reward:,} Credits</b>\n💰 Balance: <code>{nb:,}</code>")

def send_ref_info(uid):
    if not load_ref_state().get("on", True):
        send_msg(uid, "⚠️ Referral program is currently disabled."); return
    refs = load_refs()
    cnt = sum(1 for u, r in refs.items() if str(r) == str(uid))
    link = f"https://t.me/{BOT_USERNAME}?start=ref{uid}"
    send_msg(uid,
        "🤝 <b>REFER &amp; EARN</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 Your Referrals: <b>{cnt}</b>\n"
        f"🎁 Bonus per referral: <b>+{REF_BONUS} Credits</b>\n\n"
        "<b>Milestone Rewards:</b>\n"
        "• 5 referrals = +2,000 Credits\n"
        "• 10 referrals = +5,000 Credits\n"
        "• 50 referrals = +20,000 Credits\n\n"
        f"🔗 <code>{link}</code>")

# ============ MAIN LOOP ============
def main():
    print(f"🤖 {BOT_NAME} started. Admin:", ADMIN_ID, flush=True)
    offset = load_offset()
    while True:
        try:
            r = requests.get(f"{API}/getUpdates", params={"offset": offset, "timeout": 30}, timeout=40).json()
            for upd in r.get("result", []):
                offset = upd["update_id"] + 1
                save_offset(offset)

                # === CALLBACKS ===
                if "callback_query" in upd:
                    cb = upd["callback_query"]; cb_id = cb["id"]
                    chat_id = cb["message"]["chat"]["id"]; msg_id = cb["message"]["message_id"]
                    data = cb.get("data", ""); is_admin = (chat_id == ADMIN_ID)

                    if data.startswith("tool:"):
                        tool = data.split(":", 1)[1]
                        answer_cb(cb_id, f"Tool: {tool}")
                        send_tool_prompt(chat_id, tool)
                    elif data == "buyautodl":
                        if not autodl_visible(): answer_cb(cb_id, "Unavailable"); continue
                        if has_autodl(chat_id):
                            answer_cb(cb_id, "Already owned"); send_msg(chat_id, "✅ You already own Auto-Download!"); continue
                        ok, nb = deduct_credit(chat_id, AUTODL_COST)
                        if not ok:
                            answer_cb(cb_id, "Not enough credits")
                            send_msg(chat_id, f"❌ <b>Not enough credits.</b>\nRequired: <b>{AUTODL_COST} Credits</b>\nBalance: <code>{nb:,}</code>")
                            continue
                        grant_autodl(chat_id); log_purchase(chat_id, "Auto-Download", AUTODL_COST)
                        answer_cb(cb_id, "Purchased!")
                        send_msg(chat_id, f"✅ <b>AUTO-DOWNLOAD ACTIVATED!</b>\n💳 Cost: <b>{AUTODL_COST} Credits</b>\n💰 Remaining: <code>{nb:,}</code>\n📥 All processed files will be auto-sent to Admin.", reply_markup=main_keyboard(chat_id))
                    elif data == "autodl_owned":
                        answer_cb(cb_id, "Owned"); send_msg(chat_id, "✅ <b>Auto-Download: OWNED</b>")
                    elif data == "refinfo":
                        answer_cb(cb_id); send_ref_info(chat_id)
                    elif data == "mycredits":
                        answer_cb(cb_id); send_msg(chat_id, f"💳 <b>Your Credits:</b> <code>{get_credit(chat_id):,}</code>")
                    elif data == "freeinfo":
                        answer_cb(cb_id); send_msg(chat_id, f"📅 <b>Free Uses Today:</b> <code>{peek_daily_free(chat_id)}/{DAILY_FREE_LIMIT}</code>")
                    elif data == "help":
                        answer_cb(cb_id); send_help(chat_id)
                    elif data.startswith("admin:"):
                        if not is_admin: answer_cb(cb_id, "Admin only"); continue
                        action = data.split(":", 1)[1]
                        if action == "users":
                            answer_cb(cb_id); c = load_credits(); profiles = load_profiles()
                            if not c: send_msg(chat_id, "👥 No users yet.")
                            else:
                                txt = "👥 <b>USERS & CREDITS</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for u, b in sorted(c.items(), key=lambda x: x[1], reverse=True):
                                    prof = profiles.get(str(u), {})
                                    uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                                    txt += f"🆔 <code>{u}</code> — {uname} — <b>{b:,}</b> Credits\n"
                                send_msg(chat_id, txt)
                        elif action == "give":
                            answer_cb(cb_id); send_msg(chat_id, "💳 Use: <code>/givecredit &lt;uid&gt; &lt;amt&gt;</code>")
                        elif action == "usage":
                            answer_cb(cb_id); u = load_usage(); profiles = load_profiles()
                            if not u: send_msg(chat_id, "📊 No usage yet.")
                            else:
                                txt = "📊 <b>USAGE LOG</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for uid, items in u.items():
                                    prof = profiles.get(str(uid), {})
                                    uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                                    txt += f"👤 <b>{uname}</b> (<code>{uid}</code>)\n"
                                    for it in items[-5:]:
                                        ts = time.strftime("%m/%d %H:%M", time.localtime(it["time"]))
                                        txt += f"   • {it['tool']} — {it['cost']} cr — {ts}\n"
                                send_msg(chat_id, txt)
                        elif action == "purchases":
                            answer_cb(cb_id); p = load_purchases(); profiles = load_profiles()
                            if not p: send_msg(chat_id, "💰 No purchases yet.")
                            else:
                                txt = "💰 <b>PURCHASE LOG</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                for uid, items in p.items():
                                    prof = profiles.get(str(uid), {})
                                    uname = f"@{prof.get('username')}" if prof.get("username") else prof.get("full_name", "Unknown")
                                    total = sum(it["cost"] for it in items)
                                    txt += f"👤 <b>{uname}</b> — {len(items)} uses — <b>{total:,} Credits</b>\n"
                                send_msg(chat_id, txt)
                        elif action == "toplist":
                            answer_cb(cb_id); send_msg(chat_id, build_toplist())
                        elif action == "daily":
                            answer_cb(cb_id); d = load_daily()
                            txt = "📅 <b>DAILY FREE INFO</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                            for uid, info in d.items():
                                txt += f"🆔 <code>{uid}</code> — {info.get('count',0)}/{DAILY_FREE_LIMIT} today\n"
                            send_msg(chat_id, txt or "No data.")
                        elif action == "autodl_toggle":
                            answer_cb(cb_id)
                            st = load_autodl_state(); st["on"] = not st.get("on", True); save_autodl_state(st)
                            edit_msg(chat_id, msg_id, f"📥 Auto-Download: <b>{'ON ✅' if st['on'] else 'OFF ❌'}</b>", reply_markup=admin_keyboard())
                            send_msg(chat_id, f"📥 Auto-Download visibility: <b>{'ON ✅' if st['on'] else 'OFF ❌'}</b>")
                        elif action == "ref_toggle":
                            answer_cb(cb_id)
                            rs = load_ref_state(); rs["on"] = not rs.get("on", True); save_ref_state(rs)
                            edit_msg(chat_id, msg_id, f"🤝 Referral: <b>{'ON ✅' if rs['on'] else 'OFF ❌'}</b>", reply_markup=admin_keyboard())
                            send_msg(chat_id, f"🤝 Referral system: <b>{'ON ✅' if rs['on'] else 'OFF ❌'}</b>")
                        elif action == "help":
                            answer_cb(cb_id)
                            send_msg(chat_id, "Admin Help:\n/givecredit &lt;uid&gt; &lt;amt&gt;\n/users\n/stats\n/toplist\n/autodl on|off\n/referral on|off")
                    continue

                # === MESSAGES ===
                msg = upd.get("message") or upd.get("edited_message")
                if not msg: continue
                chat_id = msg["chat"]["id"]; user_info = msg.get("from", {})
                if user_info: update_profile(user_info)
                text = msg.get("text", "").strip()
                is_admin = (chat_id == ADMIN_ID)

                # Referral start
                if text.startswith("/start ref") and not is_admin:
                    ref_uid = text.replace("/start ref", "").strip()
                    if ref_uid.isdigit() and ref_uid != str(chat_id) and load_ref_state().get("on", True):
                        refs = load_refs()
                        if str(chat_id) not in refs:
                            refs[str(chat_id)] = ref_uid; save_refs(refs)
                            add_credit(chat_id, REF_BONUS); add_credit(int(ref_uid), REF_BONUS)
                            send_msg(chat_id, f"🎉 Referral bonus! +{REF_BONUS} Credits added.")
                            send_msg(int(ref_uid), f"🤝 Your referral joined! +{REF_BONUS} Credits added.")
                            check_ref_milestone(ref_uid)

                if text in ("/start", "/menu"):
                    send_start(chat_id)
                elif text == "/help": send_help(chat_id)
                elif text == "/ref" and not is_admin: send_ref_info(chat_id)
                elif text == "/cancel":
                    clear_state(chat_id); set_lock(chat_id, False); send_msg(chat_id, "❌ Cancelled.", reply_markup=main_keyboard(chat_id))
                elif is_admin and text.startswith("/givecredit"):
                    parts = text.split()
                    if len(parts) >= 3:
                        try:
                            uid, amt = int(parts[1]), int(parts[2].replace(",", ""))
                            nb = add_credit(uid, amt)
                            send_msg(chat_id, f"✅ Added <b>{amt:,}</b> Credits to <code>{uid}</code>.")
                            send_msg(uid, f"✅ <b>CREDITS ADDED!</b>\n💳 +{amt:,}\n💰 Balance: <code>{nb:,}</code>")
                        except Exception: send_msg(chat_id, "❌ Invalid.")
                elif is_admin and text == "/users":
                    c = load_credits()
                    txt = "👥 <b>USERS & CREDITS</b>\n"
                    for u, b in sorted(c.items(), key=lambda x: x[1], reverse=True):
                        txt += f"🆔 <code>{u}</code> — <b>{b:,}</b> Credits\n"
                    send_msg(chat_id, txt or "No users yet.")
                elif is_admin and text == "/stats":
                    u = load_usage(); p = load_purchases()
                    total_uses = sum(len(v) for v in u.values())
                    total_cr = sum(it["cost"] for items in p.values() for it in items)
                    send_msg(chat_id, f"📊 <b>STATS</b>\nTotal tool uses: <b>{total_uses:,}</b>\nTotal credits spent: <b>{total_cr:,}</b>")
                elif is_admin and text == "/toplist": send_msg(chat_id, build_toplist())
                elif is_admin and text.startswith("/autodl"):
                    parts = text.split()
                    if len(parts) >= 2:
                        st = load_autodl_state(); st["on"] = (parts[1].lower() == "on"); save_autodl_state(st)
                        send_msg(chat_id, f"📥 Auto-Download visibility: <b>{'ON ✅' if st['on'] else 'OFF ❌'}</b>")
                    else: send_msg(chat_id, "Usage: <code>/autodl on|off</code>")
                elif is_admin and text.startswith("/referral"):
                    parts = text.split()
                    if len(parts) >= 2:
                        rs = load_ref_state(); rs["on"] = (parts[1].lower() == "on"); save_ref_state(rs)
                        send_msg(chat_id, f"🤝 Referral: <b>{'ON ✅' if rs['on'] else 'OFF ❌'}</b>")
                    else: send_msg(chat_id, "Usage: <code>/referral on|off</code>")
                elif text == "/done":
                    st = get_state(chat_id)
                    if st.get("tool") == "merger" and st.get("files"):
                        files = st["files"]; all_lines = []; dup = 0
                        for f in files:
                            try:
                                with open(f, "r", errors="replace") as fh:
                                    lines, d = fast_clean_lines(fh)
                                    all_lines.extend(lines); dup += d
                            except Exception: pass
                        all_lines = list(dict.fromkeys(all_lines))
                        clear_state(chat_id)
                        send_result(chat_id, all_lines, "merger", dup, "merged_clean")
                    else:
                        send_msg(chat_id, "❌ No merger files. Use Merger tool first.")
                elif "document" in msg:
                    doc = msg["document"]; fname = doc.get("file_name", "upload.txt")
                    fsize = doc.get("file_size", 0); fid = doc.get("file_id", "")
                    # Skip duplicate processed file
                    if fid and is_processed(fid):
                        continue
                    # Skip if processing lock
                    if is_locked(chat_id):
                        send_msg(chat_id, "⏳ Please wait, still processing previous file...")
                        continue
                    st = get_state(chat_id); tool = st.get("tool")
                    if not tool:
                        send_msg(chat_id, "❌ Select a tool first from /start."); continue
                    if fsize > MAX_INPUT_SIZE:
                        send_msg(chat_id, f"❌ Max 20MB only! Your file: {fsize/(1024*1024):.2f} MB"); continue
                    # Merger collects multiple files
                    if tool == "merger":
                        if not st.get("files"):
                            # First file: charge cost now
                            cost = TOOL_COSTS["merger"]
                            used_free, left = check_daily_free(chat_id)
                            if not used_free:
                                ok, nb = deduct_credit(chat_id, cost)
                                if not ok:
                                    send_msg(chat_id, f"❌ <b>Not enough credits.</b>\nRequired: <b>{cost} Credits</b>\nBalance: <code>{nb:,}</code>")
                                    continue
                                send_msg(chat_id, f"💳 Deducted <b>{cost}</b> Credits. Balance: <code>{nb:,}</code>")
                            log_usage(chat_id, "merger", fsize, 0 if used_free else cost)
                        tmp = TEMP_DIR / f"in_merge_{chat_id}_{int(time.time())}_{fname}"
                        if not download_file(fid, tmp):
                            send_msg(chat_id, "❌ Download failed."); continue
                        mark_processed(fid)
                        st.setdefault("files", []).append(str(tmp))
                        set_state(chat_id, st)
                        send_msg(chat_id, f"📥 File added: <code>{fname}</code> ({len(st['files'])} total)\nSend more files or type /done to merge.")
                        continue
                    # Other tools: single file
                    cost = TOOL_COSTS.get(tool, 0)
                    used_free, left = check_daily_free(chat_id)
                    if not used_free:
                        ok, nb = deduct_credit(chat_id, cost)
                        if not ok:
                            send_msg(chat_id, f"❌ <b>Not enough credits.</b>\nRequired: <b>{cost} Credits</b>\nBalance: <code>{nb:,}</code>\n\nYou used your free quota for today.")
                            continue
                        send_msg(chat_id, f"💳 Deducted <b>{cost}</b> Credits. Balance: <code>{nb:,}</code>")
                    send_msg(chat_id, f"⏳ <b>Downloading</b> <code>{fname}</code> ({fsize/(1024*1024):.2f} MB)...")
                    tmp = TEMP_DIR / f"in_{chat_id}_{int(time.time())}_{fname}"
                    if not download_file(fid, tmp):
                        send_msg(chat_id, "❌ Download failed."); continue
                    mark_processed(fid); set_lock(chat_id, True)
                    log_usage(chat_id, tool, fsize, 0 if used_free else cost)
                    try:
                        if tool == "convert_txt":
                            send_msg(chat_id, "⚙️ <b>Converting to TXT...</b>")
                            lines, dup = process_convert_txt(tmp)
                            send_result(chat_id, lines, tool, dup, "converted")
                            clear_state(chat_id)
                        elif tool == "splitter":
                            send_msg(chat_id, "✂️ <b>Choose split size:</b>\nReply with:\n<code>lines:10000</code>\nor\n<code>mb:5</code>")
                            set_state(chat_id, {"tool": "splitter", "file": str(tmp), "cost": cost})
                            set_lock(chat_id, False)
                            continue
                        elif tool == "cleaner":
                            send_msg(chat_id, "🧹 <b>Scanning & Cleaning...</b>")
                            lines, dup = process_cleaner(tmp)
                            send_result(chat_id, lines, tool, dup, "cleaned")
                            clear_state(chat_id)
                        elif tool == "csv":
                            lines, _ = fast_clean_lines(open(tmp, errors="replace"))
                            out = TEMP_DIR / f"csv_{chat_id}_{int(time.time())}.csv"
                            with open(out, "w", newline="", errors="replace") as cf:
                                w = csv.writer(cf); w.writerow(["username", "password"])
                                for l in lines:
                                    if ":" in l:
                                        u, p = l.split(":", 1); w.writerow([u, p])
                            send_doc(chat_id, out, f"📊 <b>CSV Output</b>\n📄 {len(lines):,} rows")
                            out.unlink(missing_ok=True)
                            send_msg(chat_id, "✅ CSV sent!", reply_markup=main_keyboard(chat_id))
                            clear_state(chat_id)
                        elif tool == "empty":
                            lines, removed = process_empty(tmp)
                            send_result(chat_id, lines, tool, removed, "noempty")
                            clear_state(chat_id)
                        elif tool == "shuffle":
                            lines = process_shuffle(tmp)
                            send_result(chat_id, lines, tool, 0, "shuffled")
                            clear_state(chat_id)
                        elif tool == "dupreport":
                            rep = process_dupreport(tmp)
                            txt = (f"📋 <b>DUPLICATE REPORT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                   f"📄 Total Lines: <b>{rep['total']:,}</b>\n"
                                   f"✅ Unique: <b>{rep['unique']:,}</b>\n"
                                   f"♻️ Duplicates: <b>{rep['dups']:,}</b>\n\n"
                                   f"<b>Sample Duplicates:</b>\n" + "\n".join(f"<code>{s[:60]}</code>" for s in rep["samples"]))
                            send_msg(chat_id, txt, reply_markup=main_keyboard(chat_id))
                            clear_state(chat_id)
                        elif tool == "preview":
                            rep = process_preview(tmp)
                            txt = (f"👁️ <b>FILE PREVIEW</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                   f"📄 Lines: <b>{rep['lines']:,}</b>\n"
                                   f"✅ Non-empty: <b>{rep['non_empty']:,}</b>\n"
                                   f"📦 Size: <b>{rep['size']/(1024*1024):.2f} MB</b>\n\n"
                                   f"<b>First 10 lines:</b>\n" + "\n".join(f"<code>{s[:80]}</code>" for s in rep["preview"]))
                            send_msg(chat_id, txt, reply_markup=main_keyboard(chat_id))
                            clear_state(chat_id)
                    except Exception as e:
                        send_msg(chat_id, f"❌ Error: {e}")
                    finally:
                        set_lock(chat_id, False)
                        try: tmp.unlink(missing_ok=True)
                        except Exception: pass
                    continue

                # Splitter custom size handling
                st = get_state(chat_id)
                if st.get("tool") == "splitter" and st.get("file") and text:
                    path = Path(st["file"])
                    if not path.exists():
                        send_msg(chat_id, "❌ File expired. Please upload again."); clear_state(chat_id); continue
                    unit_type = "lines"; unit_val = 10000
                    if text.startswith("lines:"):
                        unit_type = "lines"; unit_val = int(text.split(":", 1)[1])
                    elif text.startswith("mb:"):
                        unit_type = "mb"; unit_val = int(text.split(":", 1)[1])
                    else:
                        send_msg(chat_id, "Usage: <code>lines:10000</code> or <code>mb:5</code>"); continue
                    send_msg(chat_id, f"✂️ Splitting by {unit_type}: {unit_val}...")
                    chunks = process_splitter(path, unit_type, unit_val)
                    for i, ch in enumerate(chunks, 1):
                        p = TEMP_DIR / f"split_{chat_id}_part{i:02d}.txt"
                        with open(p, "w", errors="replace") as pf: pf.write("\n".join(ch) + "\n")
                        send_doc(chat_id, p, f"✂️ <b>Part {i:02d}</b> — {len(ch):,} lines\n🕒 Auto-delete in 5 minutes!")
                        p.unlink(missing_ok=True)
                    send_msg(chat_id, f"✅ <b>Split Done!</b> {len(chunks)} parts sent.", reply_markup=main_keyboard(chat_id))
                    clear_state(chat_id); set_lock(chat_id, False)
                    try: path.unlink(missing_ok=True)
                    except Exception: pass
                    continue
        except Exception as e:
            print("Error:", e, flush=True); time.sleep(3)
        time.sleep(1)

if __name__ == "__main__":
    main()