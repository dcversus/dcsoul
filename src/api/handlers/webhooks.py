"""
Webhook handlers for Telegram and Discord platforms.

Processes incoming webhook requests from external platforms
and forwards them to the bot's message handling system.
"""

import logging
from typing import Any

from aiohttp import web

logger = logging.getLogger(__name__)


async def telegram_webhook_handler(request: web.Request) -> web.Response:
    """
    Handle Telegram webhook requests.

    Args:
        request: aiohttp request object

    Returns:
        web.Response: JSON response
    """
    try:
        # Get webhook update data
        update_data = await request.json()

        logger.info(
            f"Received Telegram webhook: {update_data.get('update_id', 'unknown')}"
        )

        # Convert to unified format and forward to call handler
        if "message" in update_data:
            message = update_data["message"]
            unifiedrequest = {
                "message": message.get("text", ""),
                "user_id": message["from"]["id"],
                "chat_id": message["chat"]["id"],
                "platform": "telegram",
                "is_admin": str(message["from"]["id"])
                in request.app.get("admin_ids", []),
                "raw_update": update_data,
            }

            # Forward to call handler
            from .call import call_handler

            return await call_handler(_create_mockrequest(unifiedrequest, request))

        return web.json_response({"status": "ok", "processed": False})

    except Exception as e:
        logger.error(f"Error processing Telegram webhook: {e}")
        return web.json_response({"error": "Internal server error"}, status=500)


async def discord_webhook_handler(request: web.Request) -> web.Response:
    """
    Handle Discord webhook requests.

    Args:
        request: aiohttp request object

    Returns:
        web.Response: JSON response
    """
    try:
        # Get webhook data
        interaction_data = await request.json()

        logger.info(
            f"Received Discord webhook: {interaction_data.get('id', 'unknown')}"
        )

        # Handle Discord interaction
        if interaction_data.get("type") == 0:  # Message
            message = interaction_data
            unifiedrequest = {
                "message": message.get("content", ""),
                "user_id": int(message["author"]["id"]),
                "chat_id": int(message["channel_id"]),
                "platform": "discord",
                "is_admin": message["author"]["id"] in request.app.get("admin_ids", []),
                "raw_interaction": interaction_data,
            }

            # Forward to call handler
            from .call import call_handler

            return await call_handler(_create_mockrequest(unifiedrequest, request))

        return web.json_response({"status": "ok", "processed": False})

    except Exception as e:
        logger.error(f"Error processing Discord webhook: {e}")
        return web.json_response({"error": "Internal server error"}, status=500)


def _create_mockrequest(
    data: dict[str, Any], originalrequest: web.Request
) -> web.Request:
    """Create a mock request object for the call handler."""

    # This is a simplified mock - in production you might want to use
    # a more sophisticated request wrapping mechanism
    class MockRequest:
        def __init__(self, data: dict[str, Any], headers: dict[str, str]):
            self._json = data
            self._headers = headers
            self.app = originalrequest.app

        async def json(self) -> dict[str, Any]:
            return self._json

        @property
        def headers(self) -> dict[str, str]:
            return self._headers

    return MockRequest(data, originalrequest.headers)
