import asyncio
import logging
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import yt_dlp
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)

TOKEN = os.environ["BOT_TOKEN"]
LINK = re.compile(r"https?://(?:www\.)?instagram\.com/\S+")


class Health(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        self.do_HEAD()
        self.wfile.write(b"OK")


def web_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), Health).serve_forever()


def download(url, folder):
    options = {
        "outtmpl": f"{folder}/%(id)s.%(ext)s",
        "format": "best[ext=mp4]/best",
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.download([url])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Instagram ভিডিওর লিংক পাঠান।")


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    match = LINK.search(update.message.text)
    if not match:
        await update.message.reply_text("সঠিক Instagram লিংক পাঠান।")
        return

    await update.message.reply_text("ডাউনলোড হচ্ছে...")
    try:
        with tempfile.TemporaryDirectory() as folder:
            await asyncio.to_thread(download, match.group(), folder)
            files = list(Path(folder).iterdir())
            if not files:
                await update.message.reply_text("কোনো ভিডিও পাওয়া যায়নি।")
            for file in files:
                if file.stat().st_size > 50 * 1024 * 1024:
                    await update.message.reply_text("ভিডিওটি ৫০ MB-এর বড়।")
                    continue
                await update.message.reply_video(file, write_timeout=120)
    except Exception:
        logging.exception("Download failed")
        await update.message.reply_text("ডাউনলোড করা গেল না।")


def main():
    threading.Thread(target=web_server, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()


if __name__ == "__main__":
    main()
