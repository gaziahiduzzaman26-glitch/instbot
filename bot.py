import asyncio
import logging
import os
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
import yt_dlp
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)

TOKEN = os.environ["BOT_TOKEN"]
APIFY_TOKEN = os.environ["APIFY_TOKEN"]
APIFY_URL = "https://api.apify.com/v2/acts/apify~instagram-reel-scraper/run-sync-get-dataset-items"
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


def from_apify(url, folder):
    response = httpx.post(
        APIFY_URL,
        headers={"Authorization": f"Bearer {APIFY_TOKEN}"},
        json={"username": [url], "resultsLimit": 1},
        timeout=300,
    )
    response.raise_for_status()
    items = response.json()
    video = items[0].get("videoUrl") if items else None
    if not video:
        raise RuntimeError(f"Apify returned no video: {items}")
    with httpx.stream("GET", video, timeout=120, follow_redirects=True) as stream:
        stream.raise_for_status()
        with open(f"{folder}/video.mp4", "wb") as file:
            for chunk in stream.iter_bytes():
                file.write(chunk)


def download(url, folder):
    options = {
        "outtmpl": f"{folder}/%(id)s.%(ext)s",
        "format": "best[ext=mp4]/best",
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
    except yt_dlp.utils.DownloadError:
        for leftover in Path(folder).iterdir():
            leftover.unlink()
        from_apify(url, folder)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Instagram ভিডিওর লিংক পাঠান।")


async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    match = LINK.search(update.message.text)
    if not match:
        await update.message.reply_text("সঠিক Instagram লিংক পাঠান।")
        return

    url = match.group().split("?")[0]
    await update.message.reply_text("ডাউনলোড হচ্ছে... ১-২ মিনিট লাগতে পারে।")
    try:
        with tempfile.TemporaryDirectory() as folder:
            await asyncio.to_thread(download, url, folder)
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
