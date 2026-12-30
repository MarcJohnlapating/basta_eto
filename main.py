import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from config import BOT_TOKEN, ADMIN_ID, update_profile
import gen_handlers as G
import checker_handlers as C

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

def main():
    if BOT_TOKEN == "ILAGAY_MO_TOKEN_DITO":
        print("❌ Set BOT_TOKEN env var."); return
    app = Application.builder().token(BOT_TOKEN).build()

    # AERI GEN VIP commands
    app.add_handler(CommandHandler("start", G.cmd_start))
    app.add_handler(CommandHandler("menu", G.cmd_start))
    app.add_handler(CommandHandler("help", G.cmd_help))
    app.add_handler(CommandHandler("credits", G.cmd_credits))
    app.add_handler(CommandHandler("topup", G.cmd_topup))
    app.add_handler(CommandHandler("tutorial", G.cmd_tutorial))
    app.add_handler(CommandHandler("leaderboard", G.cmd_leaderboard))
    app.add_handler(CommandHandler("ref", G.cmd_ref))
    app.add_handler(CommandHandler("history", G.cmd_history))
    app.add_handler(CommandHandler("purchases", G.cmd_purchases))
    app.add_handler(CommandHandler("feedback", G.cmd_feedback))
    app.add_handler(CommandHandler("urlremover", G.cmd_urlremover))
    app.add_handler(CommandHandler("redeem", G.cmd_redeem))
    app.add_handler(CommandHandler("cancel", G.cmd_cancel))
    app.add_handler(CommandHandler("get", G.cmd_get))
    app.add_handler(CommandHandler("stats", G.cmd_stats))
    app.add_handler(CommandHandler("mystats", G.cmd_stats))
    app.add_handler(CommandHandler("list", G.cmd_stats))

    # Admin AERI GEN VIP commands
    app.add_handler(CommandHandler("givecredit", G.cmd_givecredit))
    app.add_handler(CommandHandler("setcredit", G.cmd_setcredit))
    app.add_handler(CommandHandler("removecredit", G.cmd_removecredit))
    app.add_handler(CommandHandler("ban", G.cmd_ban))
    app.add_handler(CommandHandler("unban", G.cmd_unban))
    app.add_handler(CommandHandler("banned", G.cmd_banned))
    app.add_handler(CommandHandler("users", G.cmd_users))
    app.add_handler(CommandHandler("top", G.cmd_top))
    app.add_handler(CommandHandler("broadcast", G.cmd_broadcast))
    app.add_handler(CommandHandler("maintenance", G.cmd_maintenance))
    app.add_handler(CommandHandler("referral", G.cmd_referral))
    app.add_handler(CommandHandler("createcode", G.cmd_createcode))
    app.add_handler(CommandHandler("codes", G.cmd_codes))
    app.add_handler(CommandHandler("genmultikeys", G.cmd_genmultikeys))
    app.add_handler(CommandHandler("freekeys", G.cmd_freekeys))
    app.add_handler(CommandHandler("freekeyhistory", G.cmd_freekeyhistory))
    app.add_handler(CommandHandler("feedbacklog", G.cmd_feedbacklog))
    app.add_handler(CommandHandler("receipts", G.cmd_receipts))
    app.add_handler(CommandHandler("testget", G.cmd_testget))
    app.add_handler(CommandHandler("reply", G.cmd_reply))
    app.add_handler(CommandHandler("quickstats", G.cmd_quickstats))
    app.add_handler(CommandHandler("cleanstock", G.cmd_cleanstock))
    app.add_handler(CommandHandler("garenavalidator", G.cmd_garenavalidator))
    app.add_handler(CommandHandler("autoclean", G.cmd_cleanstock))

    # Account Checker commands
    app.add_handler(CommandHandler("mykey", C.cmd_mykey))
    app.add_handler(CommandHandler("checker_stats", C.cmd_checker_stats))
    app.add_handler(CommandHandler("cancel_checker", C.cmd_cancel_checker))
    app.add_handler(CommandHandler("genkey", C.cmd_genkey))
    app.add_handler(CommandHandler("revoke", C.cmd_revoke))
    app.add_handler(CommandHandler("keys", C.cmd_keys))
    app.add_handler(CommandHandler("done", G.cmd_done))

    # Callbacks, Photos, Documents, Text
    app.add_handler(CallbackQueryHandler(G.handle_callback))
    app.add_handler(MessageHandler(filters.PHOTO, G.handle_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, G.handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, G.handle_text))

    logger.info("🤖 Unified AERI GEN VIP + Account Checker started")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()