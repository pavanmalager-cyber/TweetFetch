import asyncio
import logging
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from downloader import download_x_video

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
)
logger = logging.getLogger("tweetfetch")
# Telegram API request URLs contain the bot token. Never log HTTP request URLs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "https://tweetfetch.onrender.com").rstrip("/")
MAX_UPLOAD_BYTES = 49 * 1024 * 1024
telegram_app = Application.builder().token(BOT_TOKEN).build() if BOT_TOKEN else None


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "Welcome to TweetFetch!\n\n"
        "Send a link to a public X/Twitter video post and I’ll try to fetch it.\n"
        "Only send links to content you have permission to download and share. "
        "Private posts and login-protected content are not supported.\n\n"
        "Use /help for details."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(
        "How to use TweetFetch:\n"
        "1. Copy the link to a public X/Twitter post containing a video.\n"
        "2. Send the link here.\n"
        "3. Wait while I fetch the video.\n\n"
        "I only support public post URLs. I cannot access private posts, "
        "accounts requiring sign-in, or restricted content. Respect creators’ "
        "rights and platform rules."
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
                caption=title[:900] if title else "Fetched from a public X post",
                supports_streaming=True,
                read_timeout=120,
                write_timeout=120,
                connect_timeout=30,
            )
        await status.delete()
    except ValueError as exc:
        await status.edit_text(str(exc))
    except Exception:
        logger.exception("Video processing failed.")
        await status.edit_text(
            "I couldn’t fetch that video. Check that the post is public, contains "
            "a supported video, and is available without signing in. Please try "
            "another public post."
        )
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if telegram_app is not None:
        await telegram_app.initialize()
        await telegram_app.start()
        if WEBHOOK_SECRET:
            await telegram_app.bot.set_webhook(
                url=f"{PUBLIC_BASE_URL}/telegram/webhook",
                secret_token=WEBHOOK_SECRET,
                allowed_updates=telegram_app.resolve_used_update_types(),
                drop_pending_updates=False,
            )
            logger.info("Telegram webhook registered.")
        else:
            logger.warning(
                "WEBHOOK_SECRET is not set. Telegram bot is idle until configured."
            )
    else:
        logger.warning("BOT_TOKEN is not set. Telegram bot is idle.")
    try:
        yield
    finally:
        if telegram_app is not None:
            if telegram_app.running:
                await telegram_app.stop()
            await telegram_app.shutdown()


app = FastAPI(title="TweetFetch", version="1.1.0", lifespan=lifespan)


@app.get("/")
async def root():
    return {"service": "TweetFetch", "status": "running", "mode": "webhook"}


@app.get("/healthz")
async def healthz():
    return {
        "status": "ok",
        "bot_configured": telegram_app is not None,
        "webhook_configured": bool(WEBHOOK_SECRET),
    }


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    secret_header: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
):
    if telegram_app is None or not WEBHOOK_SECRET:
        raise HTTPException(status_code=503, detail="Bot is not configured")
    if secret_header != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    try:
        payload = await request.json()
        update = Update.de_json(payload, telegram_app.bot)
        await telegram_app.process_update(update)
    except Exception:
        logger.exception("Failed to process Telegram webhook update.")
        raise HTTPException(status_code=500, detail="Update processing failed")
    return {"ok": True}


if telegram_app is not None:
    telegram_app.add_handler(CommandHandler("start", start))
    telegram_app.add_handler(CommandHandler("help", help_command))
    telegram_app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link)
    )
