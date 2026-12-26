# TweetFetch

A small Telegram bot that fetches videos from **public X/Twitter posts** and sends them back in Telegram.

## Features

- Telegram bot using long polling
- Public X/Twitter post URLs only
- FastAPI health endpoint for Render
- Temporary download files are removed after each request
- No cookies, account credentials, or private-post access

## Requirements

- Python 3.11+
- A Telegram bot token from BotFather
- Permission to download and share the video

## Run locally

1. Create a virtual environment and install dependencies:

   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS/Linux:
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Set the `BOT_TOKEN` environment variable. Do not commit it or share it publicly.

   PowerShell:
   ```powershell
   $env:BOT_TOKEN="YOUR_TOKEN"
   uvicorn bot:app --host 0.0.0.0 --port 10000
   ```

3. Open the bot in Telegram and send `/start`.

## Deploy on Render

Create a **Python Web Service** from this repository:

- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn bot:app --host 0.0.0.0 --port $PORT`
- Health check path: `/healthz`
- Add an environment variable named `BOT_TOKEN` in Render. Paste your token there privately, never in GitHub or a chat.
- Choose a region close to your users. The free instance may spin down when idle, so the bot may take time to wake up.

The HTTP service can start without `BOT_TOKEN`, but the Telegram bot will remain idle until the variable is added and the service is redeployed.

## Notes

This project is intended for personal use with public posts only. It does not attempt to access private posts, sign-in-only content, or bypass access controls. Respect copyright, creators' permissions, and X's terms. Availability and video formats depend on the source post and yt-dlp support.
