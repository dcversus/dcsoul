"""Webapp API handlers for Telegram Webapp Mini-Game system."""

import logging
import os
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Union

from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.services.webapp_service import WebappService
from src.core.types.shared_types import JSONValue

if TYPE_CHECKING:
    from src.core.types.webapp_types import (
        WebappEventSubmissionRequest,
        WebappEventSubmissionResponse,
        WebappStatusResponse,
    )

logger = logging.getLogger(__name__)

# Store active webapp service instances (in production, use dependency injection)
_webapp_services: dict[str, WebappService] = {}

# Get admin IDs from environment with legacy support
# Support for new TG_ADMIN_IDS with fallback to legacy ADMIN_IDS
admin_ids_env = os.getenv("TG_ADMIN_IDS") or os.getenv("ADMIN_IDS", "")
ADMIN_IDS = [int(id.strip()) for id in admin_ids_env.split(",") if id.strip()]


def get_db_session_from_request(request: web.Request) -> AsyncSession:
    """Extract database session from request with proper typing."""

    # Try to get session from request config dict

    if hasattr(request, "config_dict") and request.config_dict:
        db_session = request.config_dict.get("db_session")
        if isinstance(db_session, AsyncSession):
            return db_session

    # Try to get from app (less ideal, but fallback)
    if hasattr(request.app, "db_session"):
        db_session = request.app.db_session
        if isinstance(db_session, AsyncSession):
            return db_session

    raise web.HTTPInternalServerError(reason="Database session not available")


def get_webapp_service(request: web.Request) -> WebappService:
    """Get or create webapp service for this request."""
    session_key = str(id(request))  # Use request ID as service key
    if session_key not in _webapp_services:
        # Get database session from request
        db_session = get_db_session_from_request(request)
        _webapp_services[session_key] = WebappService(db_session)

    return _webapp_services[session_key]


def set_request_context(request: web.Request, key: str, value: JSONValue) -> None:
    """Set a value in the request context with proper typing."""
    if not hasattr(request, "config_dict"):
        request.config_dict = {}
    request.config_dict[key] = value


def get_request_context(request: web.Request, key: str) -> Union[JSONValue, None]:
    """Get a value from the request context with proper typing."""
    if hasattr(request, "config_dict") and request.config_dict:
        return request.config_dict.get(key)
    return None


def require_admin_token(
    handler: Callable[[web.Request], Awaitable[web.Response]],
) -> Callable[[web.Request], Awaitable[web.Response]]:
    """Decorator to require admin token validation."""

    async def wrapper(request: web.Request) -> web.Response:
        try:
            # Get token from header or query parameter
            token = request.headers.get("X-Webapp-Token") or request.query.get("token")
            if not token:
                return web.json_response(
                    {"success": False, "error": "Token required"}, status=401
                )

            # Validate token
            webapp_service = get_webapp_service(request)
            validation = await webapp_service.validate_token(token, "admin")

            if not validation["is_valid"]:
                return web.json_response(
                    {"success": False, "error": validation["error"]}, status=403
                )

            # Check if user is admin
            user_data = validation["user_data"]
            if user_data is None or (
                not user_data.get("is_admin") and user_data["user_id"] not in ADMIN_IDS
            ):
                return web.json_response(
                    {"success": False, "error": "Admin access required"}, status=403
                )

            # Store validation result in request for handler to use
            set_request_context(request, "webapp_user", user_data)
            set_request_context(request, "webapp_token_data", validation["token_data"])

            return await handler(request)

        except Exception as e:
            logger.error(f"Admin token validation error: {e}", exc_info=True)
            return web.json_response(
                {"success": False, "error": "Authentication failed"}, status=500
            )

    return wrapper


async def webapp_auth_handler(request: web.Request) -> web.Response:
    """Handle webapp authentication requests."""
    try:
        data = await request.json()

        # Get token and validate
        token = data.get("token")
        if not token:
            return web.json_response(
                {"success": False, "error": "Token required"}, status=400
            )

        webapp_service = get_webapp_service(request)
        validation = await webapp_service.validate_token(token)

        if not validation["is_valid"]:
            return web.json_response(
                {"success": False, "error": validation["error"]}, status=403
            )

        # Check admin access for workshop
        user_data = validation["user_data"]
        if user_data is None:
            return web.json_response(
                {"success": False, "error": "User data not found"}, status=403
            )
        is_admin = user_data.get("is_admin") or user_data["user_id"] in ADMIN_IDS

        return web.json_response(
            {
                "success": True,
                "user_data": user_data,
                "token_data": validation["token_data"],
                "is_admin": is_admin,
                "features": {
                    "workshop": is_admin,
                    "games": True,
                    "domik_tool": is_admin,
                },
            }
        )

    except Exception as e:
        logger.error(f"Webapp auth error: {e}", exc_info=True)
        return web.json_response(
            {"success": False, "error": "Authentication failed"}, status=500
        )


async def webapp_token_handler(request: web.Request) -> web.Response:
    """Generate new webapp token for admin users."""
    try:
        data = await request.json()
        user_id = data.get("user_id")

        if not user_id:
            return web.json_response(
                {"success": False, "error": "User ID required"}, status=400
            )

        # Check if user is admin
        if user_id not in ADMIN_IDS:
            return web.json_response(
                {"success": False, "error": "Admin access required"}, status=403
            )

        webapp_service = get_webapp_service(request)
        token = await webapp_service.generate_token(
            user_id=user_id,
            token_type="admin",
            permissions=["read", "write", "admin"],
            expires_in_hours=24,
        )

        # Format token for frontend
        raw_token = f"webapp_{token.token_id}_{token.token_id[:16]}"

        return web.json_response(
            {
                "success": True,
                "token": raw_token,
                "token_id": token.token_id,
                "expires_at": token.expires_at.isoformat(),
                "permissions": token.permissions,
            }
        )

    except Exception as e:
        logger.error(f"Token generation error: {e}", exc_info=True)
        return web.json_response(
            {"success": False, "error": "Token generation failed"}, status=500
        )


async def webapp_events_handler(request: web.Request) -> web.Response:
    """Handle webapp event submissions."""
    try:
        data = await request.json()

        # Validate request format
        if not isinstance(data, dict) or "events" not in data or "token" not in data:
            return web.json_response(
                {
                    "success": False,
                    "accepted_events": 0,
                    "rejected_events": 0,
                    "errors": ["Invalid request format"],
                    "batch_id": None,
                    "next_allowed_at": None,
                },
                status=400,
            )

        # Convert to proper format
        eventrequest: WebappEventSubmissionRequest = {
            "token": data["token"],
            "events": data["events"],
            "session_id": data.get("session_id", "default"),
            "client_timestamp": data.get("client_timestamp", 0),
            "checksum": data.get("checksum"),
        }

        webapp_service = get_webapp_service(request)
        response: WebappEventSubmissionResponse = await webapp_service.submit_events(
            eventrequest
        )

        return web.json_response(response)

    except Exception as e:
        logger.error(f"Webapp events error: {e}", exc_info=True)
        return web.json_response(
            {
                "success": False,
                "accepted_events": 0,
                "rejected_events": 1,
                "errors": [str(e)],
                "batch_id": None,
                "next_allowed_at": None,
            },
            status=500,
        )


@require_admin_token
async def webapp_domik_handler(request: web.Request) -> web.Response:
    """Handle Domik file operations."""
    try:
        data = await request.json()
        action = data.get("action")

        if action == "list_files":
            # List files in a directory
            path = data.get("path", "/static/tgapp/")
            from pathlib import Path

            try:
                # Security: ensure path is within allowed directories
                base_path = Path(
                    "/Users/dcversus/Documents/GitHub/dcmaidbot/static/tgapp"
                )
                target_path = base_path / path.lstrip("/")

                if not str(target_path).startswith(str(base_path)):
                    return web.json_response(
                        {"success": False, "error": "Access denied"}, status=403
                    )

                if target_path.is_file():
                    files = [target_path.name]
                elif target_path.is_dir():
                    files = [f.name for f in target_path.iterdir() if f.is_file()]
                else:
                    files = []

                return web.json_response(
                    {
                        "success": True,
                        "files": files,
                        "path": str(target_path.relative_to(base_path)),
                    }
                )

            except Exception as e:
                return web.json_response(
                    {"success": False, "error": f"File listing failed: {e!s}"},
                    status=500,
                )

        elif action == "read_file":
            # Read file content
            path = data.get("path")
            if not path:
                return web.json_response(
                    {"success": False, "error": "Path required"}, status=400
                )

            try:
                # Security: ensure path is within allowed directories
                base_path = Path(
                    "/Users/dcversus/Documents/GitHub/dcmaidbot/static/tgapp"
                )
                target_path = base_path / path.lstrip("/")

                if not str(target_path).startswith(str(base_path)):
                    return web.json_response(
                        {"success": False, "error": "Access denied"}, status=403
                    )

                if not target_path.is_file():
                    return web.json_response(
                        {"success": False, "error": "File not found"}, status=404
                    )

                # Only allow certain file types
                allowed_extensions = {".json", ".txt", ".md", ".html", ".css", ".js"}
                if target_path.suffix.lower() not in allowed_extensions:
                    return web.json_response(
                        {"success": False, "error": "File type not allowed"}, status=403
                    )

                content = target_path.read_text(encoding="utf-8")
                return web.json_response(
                    {
                        "success": True,
                        "content": content,
                        "path": str(target_path.relative_to(base_path)),
                    }
                )

            except Exception as e:
                return web.json_response(
                    {"success": False, "error": f"File read failed: {e!s}"},
                    status=500,
                )

        elif action == "write_file":
            # Write file content
            path = data.get("path")
            content = data.get("content")

            if not path or content is None:
                return web.json_response(
                    {"success": False, "error": "Path and content required"}, status=400
                )

            try:
                # Security: ensure path is within allowed directories
                base_path = Path(
                    "/Users/dcversus/Documents/GitHub/dcmaidbot/static/tgapp"
                )
                target_path = base_path / path.lstrip("/")

                if not str(target_path).startswith(str(base_path)):
                    return web.json_response(
                        {"success": False, "error": "Access denied"}, status=403
                    )

                # Only allow certain file types
                allowed_extensions = {".json", ".txt", ".md", ".html", ".css", ".js"}
                if target_path.suffix.lower() not in allowed_extensions:
                    return web.json_response(
                        {"success": False, "error": "File type not allowed"}, status=403
                    )

                # Create parent directories if needed
                target_path.parent.mkdir(parents=True, exist_ok=True)

                target_path.write_text(content, encoding="utf-8")
                return web.json_response(
                    {
                        "success": True,
                        "path": str(target_path.relative_to(base_path)),
                    }
                )

            except Exception as e:
                return web.json_response(
                    {"success": False, "error": f"File write failed: {e!s}"},
                    status=500,
                )

        else:
            return web.json_response(
                {"success": False, "error": f"Unknown action: {action}"}, status=400
            )

    except Exception as e:
        logger.error(f"Domik operation error: {e}", exc_info=True)
        return web.json_response(
            {"success": False, "error": "Operation failed"}, status=500
        )


@require_admin_token
async def webapp_status_handler(request: web.Request) -> web.Response:
    """Get webapp system status."""
    try:
        webapp_service = get_webapp_service(request)
        status: WebappStatusResponse = await webapp_service.get_status()

        return web.json_response(status)

    except Exception as e:
        logger.error(f"Webapp status error: {e}", exc_info=True)
        return web.json_response(
            {
                "status": "unhealthy",
                "version": "1.0.0",
                "uptime_seconds": 0,
                "active_sessions": 0,
                "events_processed_today": 0,
                "system_load": None,
                "last_error": str(e),
            },
            status=500,
        )


async def webapp_workshop_handler(_request: web.Request) -> web.Response:
    """Handle webapp workshop operations."""
    try:
        # This would contain workshop-specific logic
        # For now, return basic workshop info
        return web.json_response(
            {
                "success": True,
                "workshop": {
                    "name": "DC Maidbot Game Creator",
                    "version": "1.0.0",
                    "features": [
                        "Quiz Game Creator",
                        "Story Game Maker",
                        "Puzzle Builder",
                        "Adventure Designer",
                        "Domik File Tool",
                    ],
                    "templates": [
                        {
                            "id": "quiz_basic",
                            "name": "Basic Quiz",
                            "description": "Simple question-answer game",
                        },
                        {
                            "id": "story_branching",
                            "name": "Branching Story",
                            "description": "Choose-your-own-adventure",
                        },
                        {
                            "id": "puzzle_match",
                            "name": "Matching Puzzle",
                            "description": "Match pairs game",
                        },
                    ],
                },
            }
        )

    except Exception as e:
        logger.error(f"Workshop error: {e}", exc_info=True)
        return web.json_response(
            {"success": False, "error": "Workshop unavailable"}, status=500
        )
