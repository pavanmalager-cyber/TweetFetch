import asyncio
import logging
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from downloader import download_x_video

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
)
logger = logging.getLogger("tweetfetch")
# Telegram API URLs contain the bot token, so suppress HTTP client request-URL logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
MAX_UPLOAD_BYTES = 49 * 1024 * 1024
telegram_app = Application.builder().token(BOT_TOKEN).build() if BOT_TOKEN else None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Welcome to TweetFetch!\n\n"
        "Send me a link to a public X/Twitter video post and I’ll try to fetch the video.\n"
        "Only send links to content you have permission to download and share. "
        "Private posts and login-protected content are not supported.\n\n"
        "Use /help for details."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "How to use TweetFetch:\n"
        "1. Copy the link to a public X/Twitter post containing a video.\n"
        "2. Send the link here.\n"
        "3. Wait while I fetch the video.\n\n"
        "I only support public post URLs. I cannot access private posts, "
        "accounts requiring sign-in, or restricted content. Please respect "
        "the creator’s rights and platform rules."
    )


async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if not message or not message.text:
        return

    status = await message.reply_text("Checking that public post link…")
    temp_dir = None
    try:
        temp_dir = tempfile.TemporaryDirectory(prefix="tweetfetch_")
        video_path, title = await asyncio.to_thread(
            download_x_video, message.text.strip(), temp_dir.name
        )

        file_path = Path(video_path)
        if not file_path.is_file():
            raise RuntimeError("The video file was not created.")
        if file_path.stat().st_size > MAX_UPLOAD_BYTES:
            await status.edit_text(
                "That video is too large for this bot to send. Try a shorter or "
                "lower-resolution public video."
            )
            return

        await status.edit_text("Video found. Uploading it to Telegram…")
        with file_path.open("rb") as video_file:
            await message.reply_video(
                video=video_file,
                caption=(title[:900] if title else "Fetched from a public X post"),
                supports_streaming=True,
                read_timeout=120,
                write_timeout=120,
                connect_timeout=30,
            )
        await status.delete()
    except ValueError as exc:
        await status.edit_text(str(exc))
    except Exception as exc:
        logger.warning("Download failed: %s", exc)
        await status.edit_text(
            "I couldn’t fetch that video. Check that the post is public, contains "
            "a supported video, and is available without signing in. Please try "
            "again later."
        )
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if telegram_app is not None:
        await telegram_app.initialize()
        await telegram_app.start()
        await telegram_app.updater.start_polling(drop_pending_updates=True)
        logger.info("Telegram polling started.")
    else:
        logger.warning("BOT_TOKEN is not set. Health endpoint is active; bot is idle.")
    try:
        yield
    finally:
        if telegram_app is not None:
            if telegram_app.updater and telegram_app.updater.running:
                await telegram_app.updater.stop()
            if telegram_app.running:
                await telegram_app.stop()
            await telegram_app.shutdown()


app = FastAPI(title="TweetFetch", version="1.0.0", lifespan=lifespan)


@app.get("/")
async def root():
    return {"service": "TweetFetch", "status": "running"}


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "bot_configured": telegram_app is not None}


if telegram_app is not None:
    telegram_app.add_handler(CommandHandler("start", start))
    telegram_app.add_handler(CommandHandler("help", help_command))
    telegram_app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link)
    )
