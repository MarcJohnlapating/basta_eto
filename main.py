from telegram import Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from config import BOT_TOKEN, ADMIN_ID
import gen_handlers as G
import checker_handlers as C

async def handle_text(update: Update, ctx):
    txt = (update.message.text or "").strip()
    if txt.startswith("/"): await G.cmd_admin_cmds(update, ctx)

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", G.cmd_start))
    app.add_handler(CommandHandler("menu", G.cmd_start))
    app.add_handler(CommandHandler("get", G.cmd_get))
    app.add_handler(CommandHandler("redeem", G.cmd_redeem))
    app.add_handler(CommandHandler("genkey", C.cmd_genkey))
    app.add_handler(CommandHandler("mykey", C.cmd_mykey))
    app.add_handler(CommandHandler("revoke", C.cmd_revoke))
    app.add_handler(CommandHandler("keys", C.cmd_keys))
    app.add_handler(CommandHandler("givecredit", G.cmd_admin_cmds))
    app.add_handler(CommandHandler("createcode", G.cmd_admin_cmds))
    app.add_handler(CommandHandler("genmultikeys", G.cmd_admin_cmds))
    app.add_handler(CommandHandler("stats", G.cmd_admin_cmds))
    app.add_handler(CommandHandler("users", G.cmd_admin_cmds))
    app.add_handler(CallbackQueryHandler(G.handle_callback))
    app.add_handler(MessageHandler(filters.PHOTO, G.handle_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, G.handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()