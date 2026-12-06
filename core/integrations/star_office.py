"""
core/integrations/star_office.py
Non-blocking state sync with external Star Office UI listener.
"""
import asyncio
import logging
import aiohttp

logger = logging.getLogger("StarOffice")
STAR_OFFICE_URL = "http://127.0.0.1:19000"


async def sync_star_office(state: str, detail: str = "") -> bool:
    """Sync state with Star Office UI."""
    try:
        async with aiohttp.ClientSession() as sess:
            payload = {"state": state, "detail": detail}
            async with sess.post(f"{STAR_OFFICE_URL}/set_state", json=payload, timeout=2) as r:
                return r.status == 200
    except aiohttp.ClientError as e:
        logger.debug(f"Star Office sync failed (network): {e}")
    except asyncio.TimeoutError:
        logger.debug("Star Office sync failed (timeout)")
    except OSError as e:
        logger.debug(f"Star Office sync failed (OS): {e}")
    return False
