"""Entry point: python -m bot  (from the backend/ folder, with the API running)."""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from bot.app import OneSafeBot
from bot.clients import OneSafeApi, Telegram, TelegramError


async def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its log lines contain the bot token
    log = logging.getLogger("onesafe.bot")
    if not settings.TELEGRAM_BOT_TOKEN:
        print("TELEGRAM_BOT_TOKEN is empty. Create a bot with @BotFather (/newbot) and put the token in backend/.env")
        return 2
    tg = Telegram(settings.TELEGRAM_BOT_TOKEN)
    api = OneSafeApi(settings.BOT_BACKEND_URL, settings.BOT_API_KEY)
    bot = OneSafeBot(tg, api, salt=settings.HASH_SALT, state_path=settings.BOT_STATE_PATH)
    try:
        try:
            health = await api.health()
            log.info("API %s ok (llm_enabled=%s)", settings.BOT_BACKEND_URL, health.get("llm_enabled"))
        except Exception:
            log.warning(
                "API %s is not reachable yet — start uvicorn; the bot will answer 'try later' meanwhile",
                settings.BOT_BACKEND_URL,
            )
        try:
            me = await bot.setup()
        except TelegramError as exc:
            print(f"Telegram rejected the token ({exc}). Check TELEGRAM_BOT_TOKEN in backend/.env")
            return 2
        log.info(
            "Bot @%s is running. Open https://t.me/%s and press Start. Ctrl+C to stop.",
            me.get("username"),
            me.get("username"),
        )
        await bot.run()
    finally:
        await tg.close()
        await api.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        pass
