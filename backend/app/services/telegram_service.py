import asyncio
import logging
import httpx
from app.core.config import settings

logger = logging.getLogger(__name__)


async def send_notification(text: str) -> bool:
    if not settings.telegram_bot_token:
        return False
    chat_ids = [item.strip() for item in settings.telegram_owner_chat_ids.split(",") if item.strip()]
    success = True
    async with httpx.AsyncClient(timeout=8) as client:
        for chat_id in chat_ids:
            for attempt in range(3):
                try:
                    response = await client.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage", json={"chat_id": chat_id, "text": text})
                    response.raise_for_status()
                    break
                except Exception as exc:
                    logger.warning("Telegram send failed (attempt %s): %s", attempt + 1, exc)
                    if attempt == 2:
                        success = False
                    else:
                        await asyncio.sleep(0.25 * (2 ** attempt))
    return success
