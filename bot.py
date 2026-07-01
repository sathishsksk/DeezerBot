#!/usr/bin/env python3
"""
Telegram Music Downloader Bot – Deployable on Koyeb
Health check endpoint on /health (port $PORT)
"""

import os
import logging
import tempfile
from pathlib import Path
from typing import Dict, Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# Deezer core
from deezer_downloader.configuration import config
from deezer_downloader.deezer import (
    init_deezer_session,
    deezer_search,
    get_song_infos_from_deezer_website,
    TYPE_TRACK,
)
from deezer_downloader.web.music_backend import download_song_and_get_absolute_filename

# For health check server
from aiohttp import web

# ==================== CONFIG ====================

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN environment variable not set")

DEEZER_ARL = os.environ.get("DEEZER_ARL")
if not DEEZER_ARL:
    raise ValueError("DEEZER_ARL environment variable not set")

PORT = int(os.environ.get("PORT", 8000))
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "deezer_bot_downloads"
DOWNLOAD_DIR.mkdir(exist_ok=True)

# Configure deezer-downloader
config.read_dict({
    "deezer": {"cookie_arl": DEEZER_ARL},
    "download_dirs": {
        "songs": str(DOWNLOAD_DIR / "songs"),
        "albums": str(DOWNLOAD_DIR / "albums"),
        "playlists": str(DOWNLOAD_DIR / "playlists"),
        "zips": str(DOWNLOAD_DIR / "zips"),
        "youtubedl": str(DOWNLOAD_DIR / "youtubedl"),
    },
    "proxy": {"server": ""},
    "mpd": {"use_mpd": "False"},
})

init_deezer_session(proxy_server="", quality="mp3")

# ==================== LOGGING ====================

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ==================== USER STATE ====================

user_prefs: Dict[int, Dict] = {}

def get_user_pref(user_id: int, key: str, default=None):
    return user_prefs.get(user_id, {}).get(key, default)

def set_user_pref(user_id: int, key: str, value):
    user_prefs.setdefault(user_id, {})[key] = value

def get_thumbnail_url(track: dict) -> Optional[str]:
    album = track.get("ALB_PICTURE")
    if album:
        return f"https://e-cdns-images.dzcdn.net/images/cover/{album}/500x500-000000-80-0-0.jpg"
    return None

# ==================== BOT HANDLERS ====================

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await update.message.reply_text(
        f"🎵 Hello {user.first_name}!\n\n"
        "I'm a **Music Downloader Bot** powered by Deezer.\n\n"
        "🔍 **Search:** Type a song name\n"
        "⚙️ **/setquality 128|320** to change quality\n"
        "📋 **/help** for commands"
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 **Commands:**\n"
        "/setquality 128 – 128 kbps (free)\n"
        "/setquality 320 – 320 kbps (Premium required)\n"
        "/status – show current settings\n"
        "/help – this message\n\n"
        "Just type any song name to search."
    )

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    quality = get_user_pref(user_id, "quality", "128")
    await update.message.reply_text(f"📊 Current quality: **{quality} kbps**")

async def set_quality_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not context.args:
        await update.message.reply_text("Usage: /setquality 128 or /setquality 320")
        return
    q = context.args[0].strip()
    if q not in ["128", "320"]:
        await update.message.reply_text("Invalid. Use 128 or 320.")
        return
    set_user_pref(user_id, "quality", q)
    await update.message.reply_text(f"✅ Quality set to {q} kbps.")

async def search_and_download(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    query = update.message.text.strip()
    if not query:
        return

    await update.message.chat.send_action(action="typing")
    quality = get_user_pref(user_id, "quality", "128")

    try:
        results = deezer_search(query, TYPE_TRACK)
        if not results:
            await update.message.reply_text(f"😕 No results for: {query}")
            return

        keyboard = []
        for i, track in enumerate(results[:5]):
            artist = track.get("ART_NAME", "Unknown")
            title = track.get("SNG_TITLE", "Unknown")
            track_id = track.get("SNG_ID")
            keyboard.append([InlineKeyboardButton(
                f"{i+1}. {artist} - {title}",
                callback_data=f"dl_{track_id}_{quality}"
            )])
        keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="cancel")])

        await update.message.reply_text(
            f"🔍 **Results for:** {query}\nSelect a song ({quality} kbps):",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Search error: {e}")
        await update.message.reply_text("❌ Search failed. Try again later.")

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "cancel":
        await query.edit_message_text("❌ Cancelled.")
        return

    if data.startswith("dl_"):
        _, track_id, quality = data.split("_")
        await query.edit_message_text(f"⏳ Downloading... ({quality} kbps)")

        try:
            track_info = get_song_infos_from_deezer_website(TYPE_TRACK, track_id)
            if not track_info:
                await query.edit_message_text("❌ Could not fetch track info.")
                return

            # Set quality for this download
            config["deezer"]["quality"] = "mp3_320" if quality == "320" else "mp3_128"
            init_deezer_session(proxy_server="", quality="mp3")

            filename = download_song_and_get_absolute_filename(TYPE_TRACK, track_info)
            if not filename or not os.path.exists(filename):
                await query.edit_message_text("❌ Download failed.")
                return

            artist = track_info.get("ART_NAME", "Unknown")
            title = track_info.get("SNG_TITLE", "Unknown")
            album = track_info.get("ALB_TITLE", "Unknown")

            caption = f"🎵 **{artist}** - **{title}**\n📀 {album}\n📊 {quality} kbps"

            with open(filename, "rb") as f:
                await query.message.reply_audio(
                    audio=f,
                    title=title,
                    performer=artist,
                    caption=caption,
                    parse_mode="Markdown"
                )

            os.remove(filename)
            await query.message.reply_text("✅ Download complete! Type another song.")

        except Exception as e:
            logger.error(f"Download error: {e}")
            await query.edit_message_text(f"❌ Error: {str(e)[:100]}")

# ==================== HEALTH CHECK SERVER ====================

async def health_handler(request):
    return web.Response(text="OK", status=200)

async def start_health_server():
    app = web.Application()
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info(f"Health check server running on port {PORT}")
    # Keep the server alive indefinitely
    await asyncio.Event().wait()

# ==================== MAIN ====================

import asyncio

async def main():
    # Build the bot application
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("setquality", set_quality_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search_and_download))
    app.add_handler(CallbackQueryHandler(handle_callback))

    # Run bot polling and health server concurrently
    await asyncio.gather(
        app.run_polling(),
        start_health_server()
    )

if __name__ == "__main__":
    asyncio.run(main())
