# Music Downloader Telegram Bot

Deployable on Koyeb, Railway, Heroku, etc.

## Environment Variables

- `TELEGRAM_BOT_TOKEN` – your bot token from @BotFather
- `DEEZER_ARL` – your Deezer ARL cookie (after login)
- `PORT` – (optional) port for health check, default 8000

## Deploy on Koyeb

1. Fork this repo on GitHub.
2. On Koyeb, create a new App and connect your repo.
3. Set the environment variables above.
4. Use the default build settings (Dockerfile).
5. Koyeb will automatically run health checks on `/health` – the bot responds with `200 OK`.

## Commands

- `/start` – welcome
- `/help` – list commands
- `/status` – show current quality
- `/setquality 128|320` – change quality
- Type any song name – search and download

## Local Run

```bash
pip install -r requirements.txt
export TELEGRAM_BOT_TOKEN=...
export DEEZER_ARL=...
python bot.py