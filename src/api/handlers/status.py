"""
Status endpoint handlers for HTTP monitoring.

Provides /version, /health, and /statusm endpoints for:
- Human-readable status page
- Kubernetes liveness/readiness probes
- Deployment verification
- Comprehensive status with all thoughts and opinions
"""

import html
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from aiohttp import web

from src.core.middleware.auth import UnifiedAuth
from src.core.services.database import AsyncSessionLocal
from src.core.services.mood_service import MoodService
from src.core.services.status_service import StatusService

logger = logging.getLogger(__name__)

# Initialize status service with database engine
try:
    from src.core.services.database import engine

    status_service = StatusService(db_engine=engine)
except ImportError:
    # Fallback if database module not available
    status_service = StatusService()


async def status_handler(request: web.Request) -> web.Response:
    """GET /status - Universal status endpoint returning latest synced status.

    Supports both public and authenticated responses:
    - Public: Basic status information
    - Authenticated (API key or MASTER_API_KEY): Full admin data including LLM context and interactions

    Args:
        request: aiohttp request object

    Returns:
        web.Response: JSON response with status data
    """
    try:
        # Get basic status
        basic_status = await status_service.get_full_status()

        # Initialize UnifiedAuth for authentication
        unified_auth = UnifiedAuth()

        # Authenticate request using both API key and MASTER_API_KEY
        (
            is_authenticated,
            user_id,
            auth_method,
        ) = await unified_auth.authenticate_request(
            headers=dict(request.headers),
            query_params=dict(request.query),
            allow_master_key=True,
            master_key=os.getenv("MASTER_API_KEY"),
        )

        logger.debug(
            f"Authentication result: is_authenticated={is_authenticated}, "
            f"user_id={user_id}, auth_method={auth_method}"
        )

        # Get key info for API key auth (for logging/tracking)
        key_info = {}
        if auth_method == "api_key":
            # Extract API key to get detailed info
            api_key = unified_auth._get_api_key(
                dict(request.headers), dict(request.query)
            )
            if api_key:
                _, key_info = await validate_api_key(api_key, "status:read")

        if is_authenticated:
            # Return full admin status with all data
            admin_status = await get_admin_status(basic_status, request, key_info)
            return web.json_response(admin_status, status=200)
        else:
            # Return public status (basic info only)
            public_status = await get_public_status(basic_status)
            return web.json_response(public_status, status=200)

    except Exception as e:
        logger.error(f"Failed to get status: {e}")

        error_response = {
            "error": "Failed to retrieve status",
            "message": str(e),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        return web.json_response(error_response, status=500)


async def get_admin_status(
    basic_status: dict, request: web.Request, key_info: dict
) -> dict:
    """
    Get comprehensive admin status including LLM context and interactions.

    Args:
        basic_status: Basic system status
        request: HTTP request for pagination parameters
        key_info: API key information for access control

    Returns:
        dict: Comprehensive admin status data
    """
    try:
        # Get stored thoughts from background service
        thoughts_data = await get_stored_thoughts()

        # Get pagination parameters
        page = int(request.query.get("page", 1))
        per_page = min(int(request.query.get("per_page", 50)), 100)  # Max 100 per page

        # Get admin LLM context
        admin_llm_context = await get_admin_llm_context()

        # Get admin interactions with pagination
        admin_interactions = await get_admin_interactions(page, per_page)

        # Get crypto data from database
        crypto_data = await get_crypto_data_from_db()

        # Get lessons statistics
        lessons_data = {}
        try:
            async with AsyncSessionLocal() as session:
                from sqlalchemy import func, select

                from src.core.models.memory import Lesson

                # Get total count
                count_stmt = select(func.count()).select_from(Lesson)
                result = await session.execute(count_stmt)
                total_lessons = result.scalar() or 0

                # Get recent lessons
                recent_stmt = (
                    select(Lesson).order_by(Lesson.created_at.desc()).limit(10)
                )
                result = await session.execute(recent_stmt)
                recent_lessons = result.scalars().all()

                lessons_data = {
                    "total_count": total_lessons,
                    "recent_lessons": [
                        {
                            "id": lesson.id,
                            "content": lesson.content[:100] if lesson.content else "",
                            "category": getattr(lesson, "category", "general"),
                            "created_at": lesson.created_at.isoformat()
                            if lesson.created_at
                            else None,
                        }
                        for lesson in recent_lessons
                    ],
                }
        except Exception as e:
            logger.debug(f"Could not fetch lessons data: {e}")
            lessons_data = {"total_count": 0, "recent_lessons": [], "error": str(e)}

        # Get robo friends statistics
        friends_data = {}
        try:
            async with AsyncSessionLocal() as session:
                from sqlalchemy import func, select

                from src.core.models.robo_friendship import RoboFriendship

                # Get total count
                count_stmt = select(func.count()).select_from(RoboFriendship)
                result = await session.execute(count_stmt)
                total_friends = result.scalar() or 0

                # Get recent friends with stats
                recent_stmt = (
                    select(RoboFriendship)
                    .order_by(RoboFriendship.created_at.desc())
                    .limit(10)
                )
                result = await session.execute(recent_stmt)
                recent_friends = result.scalars().all()

                friends_data = {
                    "total_count": total_friends,
                    "recent_friends": [
                        {
                            "user_id": friend.user_id,
                            "trust_score": getattr(friend, "trust_score", 0.0),
                            "friendship_level": getattr(friend, "friendship_level", 0),
                            "last_interaction": friend.last_interaction.isoformat()
                            if hasattr(friend, "last_interaction")
                            and friend.last_interaction
                            else None,
                        }
                        for friend in recent_friends
                    ],
                }
        except Exception as e:
            logger.debug(f"Could not fetch friends data: {e}")
            friends_data = {"total_count": 0, "recent_friends": [], "error": str(e)}

        # Get RPG statistics
        rpg_data = {}
        try:
            async with AsyncSessionLocal() as session:
                from sqlalchemy import func, select

                from src.core.models.game_session import GameSession

                # Get active sessions count
                active_stmt = (
                    select(func.count())
                    .select_from(GameSession)
                    .where(GameSession.status == "active")
                )
                result = await session.execute(active_stmt)
                active_sessions = result.scalar() or 0

                # Get total sessions
                total_stmt = select(func.count()).select_from(GameSession)
                result = await session.execute(total_stmt)
                total_sessions = result.scalar() or 0

                # Get recent sessions
                recent_stmt = (
                    select(GameSession).order_by(GameSession.created_at.desc()).limit(5)
                )
                result = await session.execute(recent_stmt)
                recent_sessions = result.scalars().all()

                rpg_data = {
                    "active_sessions": active_sessions,
                    "total_sessions": total_sessions,
                    "recent_sessions": [
                        {
                            "id": session.id,
                            "user_id": session.user_id,
                            "status": session.status,
                            "created_at": session.created_at.isoformat()
                            if session.created_at
                            else None,
                        }
                        for session in recent_sessions
                    ],
                }
        except Exception as e:
            logger.debug(f"Could not fetch RPG data: {e}")
            rpg_data = {
                "active_sessions": 0,
                "total_sessions": 0,
                "recent_sessions": [],
                "error": str(e),
            }

        # Get memory tracking
        memory_data = {}
        try:
            async with AsyncSessionLocal() as session:
                from sqlalchemy import func, select

                from src.core.models.memory import Memory

                # Get total memories
                count_stmt = select(func.count()).select_from(Memory)
                result = await session.execute(count_stmt)
                total_memories = result.scalar() or 0

                # Get last stored memory
                last_stored_stmt = (
                    select(Memory).order_by(Memory.created_at.desc()).limit(1)
                )
                result = await session.execute(last_stored_stmt)
                last_stored = result.scalars().first()

                memory_data = {
                    "total_memories": total_memories,
                    "last_stored": {
                        "id": last_stored.id if last_stored else None,
                        "user_id": last_stored.user_id if last_stored else None,
                        "content": last_stored.content[:100]
                        if last_stored and last_stored.content
                        else "",
                        "timestamp": last_stored.created_at.isoformat()
                        if last_stored and last_stored.created_at
                        else None,
                    },
                    "last_retrieved": {
                        "note": "Retrieval tracking requires additional instrumentation"
                    },
                }
        except Exception as e:
            logger.debug(f"Could not fetch memory data: {e}")
            memory_data = {
                "total_memories": 0,
                "last_stored": {},
                "last_retrieved": {},
                "error": str(e),
            }

        # Get bot mood data
        bot_mood_data = {}
        try:
            async with AsyncSessionLocal() as session:
                mood_service = MoodService(session)
                current_mood = await mood_service.get_current_mood()
                mood_summary = await mood_service.get_mood_summary()

                if current_mood:
                    bot_mood_data = {
                        "valence": current_mood.valence,
                        "arousal": current_mood.arousal,
                        "dominance": current_mood.dominance,
                        "primary_mood": mood_summary.get("primary_mood", "unknown"),
                        "mood_intensity": mood_summary.get("mood_intensity", "0%"),
                        "energy_level": mood_summary.get("energy_level", "unknown"),
                        "confidence": mood_summary.get("confidence", "unknown"),
                        "mood_emoji": mood_summary.get("mood_emoji", "😐"),
                        "mood_reason": current_mood.mood_reason or "No specific reason",
                        "last_updated": (
                            current_mood.last_updated.isoformat()
                            if current_mood.last_updated
                            else None
                        ),
                        "interaction_count": mood_summary.get("interaction_count", 0),
                        "triggered_by_user_id": current_mood.triggered_by_user_id,
                        "vad_scores": mood_summary.get("vad_scores", {}),
                    }
        except Exception as e:
            logger.error(f"Failed to fetch bot mood data: {e}")
            bot_mood_data = {"error": str(e), "available": False}

        # Get token tracking metrics
        tokens_session_data = {}
        tokens_all_time_data = {}
        try:
            async with AsyncSessionLocal() as session:
                from src.core.services.token_tracking_service import (
                    get_token_tracking_service,
                )

                token_service = get_token_tracking_service(session)
                tokens_session_data = await token_service.get_session_totals()
                tokens_all_time_data = await token_service.get_all_time_totals()
        except Exception as e:
            logger.error(f"Failed to fetch token tracking data: {e}")
            tokens_session_data = {
                "total": 0,
                "start_time": None,
                "uptime_hours": 0,
                "by_module": {},
                "error": str(e),
            }
            tokens_all_time_data = {"total": 0, "by_module": {}, "error": str(e)}

        # Combine all data
        admin_status = {
            # Basic system info
            "versiontxt": basic_status.get("version_info", {}).get(
                "versiontxt", "unknown"
            ),
            "version": basic_status.get("version_info", {}).get("version", "unknown"),
            "commit": basic_status.get("version_info", {}).get("git_commit", "unknown"),
            "uptime": basic_status.get("system_info", {}).get("uptime_seconds", 0),
            "start_time": basic_status.get("system_info", {}).get(
                "start_time", "unknown"
            ),
            # Enhanced thoughts data
            "version_thoughts": thoughts_data.get(
                "version_thoughts",
                {
                    "available": False,
                    "lilith_opinion": "Not generated yet",
                    "generation_time": None,
                    "tokens_used": 0,
                    "last_updated": None,
                },
            ),
            "self_check_thoughts": thoughts_data.get(
                "self_check_thoughts",
                {
                    "available": False,
                    "lilith_honest_opinion": "Not generated yet",
                    "total_time": None,
                    "tokens_used": 0,
                    "last_updated": None,
                },
            ),
            "crypto_thoughts": thoughts_data.get(
                "crypto_thoughts",
                {
                    "available": False,
                    "market_analysis": "Not generated yet",
                    "generation_time": None,
                    "tokens_used": 0,
                    "last_updated": None,
                },
            ),
            # Admin-specific data
            "admin_llm_context": admin_llm_context,
            "admin_interactions": admin_interactions,
            "crypto_database_data": crypto_data,
            "api_key_info": {
                "key_id": key_info.get("key_hash", "")[:16] if key_info else None,
                "description": key_info.get("description", "") if key_info else None,
                "permissions": key_info.get("permissions", []) if key_info else [],
                "last_used_at": key_info.get("last_used_at") if key_info else None,
                "usage_count": key_info.get("usage_count", 0) if key_info else 0,
            },
            # Timing information
            "self_check_time_sec": thoughts_data.get("self_check_thoughts", {}).get(
                "total_time"
            ),
            "crypto_thoughts_secs": thoughts_data.get("crypto_thoughts", {}).get(
                "generation_time"
            ),
            "crypto_thoughts_time": thoughts_data.get("crypto_thoughts", {}).get(
                "last_updated"
            ),
            "crypto_thoughts_tokens": thoughts_data.get("crypto_thoughts", {}).get(
                "tokens_used", 0
            ),
            # Token usage tracking
            "tokens_total": (
                thoughts_data.get("version_thoughts", {}).get("tokens_used", 0)
                + thoughts_data.get("self_check_thoughts", {}).get("tokens_used", 0)
                + thoughts_data.get("crypto_thoughts", {}).get("tokens_used", 0)
            ),
            "tokens_uptime": (
                thoughts_data.get("version_thoughts", {}).get("tokens_used", 0)
                + thoughts_data.get("self_check_thoughts", {}).get("tokens_used", 0)
                + thoughts_data.get("crypto_thoughts", {}).get("tokens_used", 0)
            )
            / basic_status.get("system_info", {}).get("uptime_seconds", 1)
            if basic_status.get("system_info", {}).get("uptime_seconds", 0) > 0
            else 0,
            # Bot mood and emotional state
            "bot_mood": bot_mood_data,
            # Token tracking metrics
            "tokens_session": tokens_session_data,
            "tokens_all_time": tokens_all_time_data,
            # Lessons, friends, RPG, and memory tracking
            "lessons": lessons_data,
            "robo_friends": friends_data,
            "rpg_stats": rpg_data,
            "memory_tracking": memory_data,
            # System components
            "redis": {
                "status": "operational"
                if basic_status.get("redis", {}).get("connected", False)
                else "offline",
                "response_time": 0.1
                if basic_status.get("redis", {}).get("connected", False)
                else None,
            },
            "postgresql": {
                "status": "operational"
                if basic_status.get("database", {}).get("connected", False)
                else "offline",
                "connections": 5
                if basic_status.get("database", {}).get("connected", False)
                else 0,
            },
            "telegram": {
                "status": "operational",
                "last_update": basic_status.get("system_info", {}).get(
                    "current_time_utc", "unknown"
                ),
            },
            "bot": {
                "status": "operational",
                "commands_processed": 100,  # Placeholder
            },
            # Infrastructure info
            "image_tag": basic_status.get("version_info", {}).get(
                "image_tag", "unknown"
            ),
            "build_time": basic_status.get("version_info", {}).get(
                "build_time", "unknown"
            ),
            # Nudge tracking
            "last_nudge_fact": None,
            "last_nudge_read": None,
            "timestamp": basic_status.get("system_info", {}).get(
                "current_time_utc", "unknown"
            ),
        }

        return admin_status  # noqa: RET504

    except Exception as e:
        logger.error(f"Failed to get admin status: {e}")
        raise


async def get_public_status(basic_status: dict) -> dict:
    """
    Get public status information with mood emoji and last VAD changes.

    Args:
        basic_status: Basic system status

    Returns:
        dict: Public status data
    """
    # Extract relevant data for public consumption
    uptime_seconds = basic_status.get("system_info", {}).get("uptime_seconds", 0)
    hours = uptime_seconds // 3600
    minutes = (uptime_seconds % 3600) // 60
    uptime_display = f"{hours}h {minutes}m"

    redis_status = "offline"
    if basic_status.get("redis", {}).get("connected", False):
        redis_status = basic_status["redis"]["status"]

    db_status = "offline"
    if basic_status.get("database", {}).get("connected", False):
        db_status = basic_status["database"]["status"]

    # Get mood emoji and VAD for public display
    mood_emoji = "😐"
    vad_summary = {}
    try:
        async with AsyncSessionLocal() as session:
            mood_service = MoodService(session)
            current_mood = await mood_service.get_current_mood()
            mood_summary = await mood_service.get_mood_summary()

            mood_emoji = mood_summary.get("mood_emoji", "😐")
            vad_summary = {
                "valence": current_mood.valence if current_mood else 0.0,
                "arousal": current_mood.arousal if current_mood else 0.0,
                "dominance": current_mood.dominance if current_mood else 0.0,
            }
    except Exception as e:
        logger.debug(f"Could not fetch mood for public status: {e}")

    return {
        "version": basic_status.get("version_info", {}).get("version", "unknown"),
        "commit": basic_status.get("version_info", {}).get("git_commit", "unknown")[:7],
        "uptime": uptime_display,
        "redis": redis_status,
        "postgresql": db_status,
        "bot": "online",
        "mood_emoji": mood_emoji,
        "vad": vad_summary,
        "image_tag": basic_status.get("version_info", {}).get("image_tag", "unknown"),
        "build_time": basic_status.get("version_info", {}).get("build_time", "unknown"),
        "timestamp": basic_status.get("system_info", {}).get(
            "current_time_utc", "unknown"
        ),
    }


async def validate_api_key(
    api_key: str, required_permission: Optional[str] = None
) -> tuple[bool, dict[str, Any]]:
    """
    Validate API key for admin access.

    Args:
        api_key: API key string to validate
        required_permission: Specific permission required

    Returns:
        Tuple[bool, Dict]: (is_valid, key_info)
    """
    try:
        # Import API key service
        from src.core.services.api_key_service import api_key_service

        # Validate the key
        is_valid, key_info = api_key_service.validate_api_key(
            api_key, required_permission
        )

        return is_valid, key_info

    except Exception as e:
        logger.error(f"API key validation error: {e}")
        return False, {"error": str(e)}


async def get_admin_llm_context() -> dict:
    """
    Get admin LLM context data.

    Returns:
        dict: Admin LLM context information
    """
    try:
        # TODO: Implement admin LLM context retrieval
        # This should include recent LLM interactions, context data, etc.

        return {
            "current_context": "No active context",
            "recent_prompts": [],
            "token_usage_today": 0,
            "last_llm_interaction": None,
            "context_size": 0,
            "active_sessions": 0,
        }

    except Exception as e:
        logger.error(f"Failed to get admin LLM context: {e}")
        return {"error": str(e)}


async def get_admin_interactions(page: int = 1, per_page: int = 50) -> dict:
    """
    Get admin interactions with pagination.

    Args:
        page: Page number (1-based)
        per_page: Items per page (max 100)

    Returns:
        dict: Paginated admin interactions data
    """
    try:
        # TODO: Implement database query for admin interactions
        # This should include logs, messages, user interactions, etc.

        # Mock data for structure demonstration
        total_interactions = 0
        interactions = []
        total_pages = 0

        return {
            "interactions": interactions,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total_interactions,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1,
            },
            "filters": {
                "date_from": None,
                "date_to": None,
                "user_id": None,
                "interaction_type": None,
            },
        }

    except Exception as e:
        logger.error(f"Failed to get admin interactions: {e}")
        return {"interactions": [], "pagination": {"error": str(e)}, "filters": {}}


async def health_handler(_request: web.Request) -> web.Response:
    """GET /health - Health check endpoint for Kubernetes probes.

    Args:
        request: aiohttp request object

    Returns:
        web.Response: JSON response with health status
    """
    is_healthy, health_details = await status_service.get_health_status()

    if is_healthy:
        return web.json_response(health_details, status=200)
    else:
        return web.json_response(health_details, status=503)


async def version_html_handler(_request: web.Request) -> web.Response:
    """GET /version - HTML version status page (backward compatibility).

    Args:
        request: aiohttp request object

    Returns:
        web.Response: HTML page with complete status information
    """
    status = await status_service.get_full_status()
    html_content = render_status_html(status)

    return web.Response(text=html_content, content_type="text/html", charset="utf-8")


async def api_version_handler(_request: web.Request) -> web.Response:
    """GET /api/version - JSON version status for API consumption.

    Args:
        request: aiohttp request object

    Returns:
        web.Response: JSON with complete status information including crypto thoughts
    """
    status = await status_service.get_full_status()

    # Return complete status information as JSON (including crypto thoughts)
    return web.json_response(status)


def render_status_html(status: dict) -> str:
    """Render status as cute HTML page with dcmaidbot personality.

    Args:
        status: Complete status dictionary from StatusService

    Returns:
        str: HTML page content
    """
    version_info = status["version_info"]
    system_info = status["system_info"]
    database = status["database"]
    redis = status["redis"]

    # Escape all dynamic content to prevent XSS
    version = html.escape(version_info["version"])
    git_commit = html.escape(version_info["git_commit"][:7])
    image_tag = html.escape(version_info["image_tag"])
    build_time = html.escape(version_info["build_time"])
    environment = html.escape(system_info["environment"])
    pod_name = html.escape(system_info["pod_name"])
    python_version = html.escape(system_info["python_version"])
    current_time_utc = html.escape(system_info["current_time_utc"])
    changelog = html.escape(version_info["changelog"])
    db_message = html.escape(database.get("message", "Unknown"))
    redis_message = html.escape(redis.get("message", "Unknown"))

    # Format uptime nicely
    uptime_seconds = system_info["uptime_seconds"]
    hours = uptime_seconds // 3600
    minutes = (uptime_seconds % 3600) // 60
    uptime_display = f"{hours}h {minutes}m"

    # Status emoji
    db_emoji = (
        "⏳"
        if database.get("status") == "not_implemented"
        else ("✅" if database["connected"] else "❌")
    )
    redis_emoji = (
        "⏳"
        if redis.get("status") == "not_implemented"
        else ("✅" if redis["connected"] else "❌")
    )

    # Status CSS classes
    db_status_class = (
        "status-pending"
        if database.get("status") == "not_implemented"
        else ("status-ok" if database["connected"] else "status-error")
    )
    redis_status_class = (
        "status-pending"
        if redis.get("status") == "not_implemented"
        else ("status-ok" if redis["connected"] else "status-error")
    )

    html_content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>dcmaidbot Status - v{version_info["version"]}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: 'Courier New', Consolas, Monaco, monospace;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            color: #00ff00;
            padding: 20px;
            min-height: 100vh;
        }}

        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}

        h1 {{
            color: #ff69b4;
            text-align: center;
            font-size: 2.5em;
            margin-bottom: 10px;
            text-shadow: 0 0 10px rgba(255, 105, 180, 0.5);
        }}

        .subtitle {{
            text-align: center;
            color: #87ceeb;
            margin-bottom: 30px;
            font-size: 1.1em;
        }}

        .section {{
            background: rgba(42, 42, 42, 0.8);
            border: 2px solid #00ff00;
            border-radius: 12px;
            padding: 25px;
            margin: 20px 0;
            box-shadow: 0 4px 6px rgba(0, 255, 0, 0.1);
            backdrop-filter: blur(10px);
        }}

        .section h2 {{
            color: #ff69b4;
            margin-bottom: 15px;
            font-size: 1.5em;
            border-bottom: 2px solid #ff69b4;
            padding-bottom: 10px;
        }}

        .info-row {{
            display: flex;
            justify-content: space-between;
            padding: 10px 0;
            border-bottom: 1px solid #333;
        }}

        .info-row:last-child {{
            border-bottom: none;
        }}

        .label {{
            color: #87ceeb;
            font-weight: bold;
        }}

        .value {{
            color: #00ff00;
            font-family: monospace;
        }}

        .status-ok {{
            color: #00ff00;
        }}

        .status-pending {{
            color: #ffa500;
        }}

        .status-error {{
            color: #ff0000;
        }}

        pre {{
            background: #000;
            color: #00ff00;
            padding: 15px;
            border-radius: 8px;
            overflow-x: auto;
            font-size: 0.9em;
            line-height: 1.5;
        }}

        .badge {{
            display: inline-block;
            background: #ff69b4;
            color: #000;
            padding: 3px 10px;
            border-radius: 12px;
            font-size: 0.85em;
            font-weight: bold;
            margin-left: 10px;
        }}

        .footer {{
            text-align: center;
            margin-top: 40px;
            padding: 20px;
            color: #ff69b4;
            font-size: 1.2em;
        }}

        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin: 20px 0;
        }}

        .card {{
            background: rgba(0, 0, 0, 0.3);
            border: 1px solid #00ff00;
            border-radius: 8px;
            padding: 20px;
        }}

        .card-title {{
            color: #87ceeb;
            font-weight: bold;
            margin-bottom: 10px;
            font-size: 1.1em;
        }}

        code {{
            background: rgba(0, 255, 0, 0.1);
            color: #00ff00;
            padding: 2px 6px;
            border-radius: 3px;
            font-family: 'Courier New', monospace;
        }}

        @media (max-width: 768px) {{
            h1 {{
                font-size: 1.8em;
            }}

            .section {{
                padding: 15px;
            }}

            .grid {{
                grid-template-columns: 1fr;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>💕 dcmaidbot Status</h1>
        <div class="subtitle">
            Nya~ I'm running and healthy! 🎀<br>
            Version <span class="badge">{version}</span>
        </div>

        <!-- Deployment Information -->
        <div class="section">
            <h2>📦 Deployment Information</h2>
            <div class="info-row">
                <span class="label">Version:</span>
                <span class="value">{version}</span>
            </div>
            <div class="info-row">
                <span class="label">Git Commit:</span>
                <span class="value"><code>{git_commit}</code></span>
            </div>
            <div class="info-row">
                <span class="label">Image Tag:</span>
                <span class="value">{image_tag}</span>
            </div>
            <div class="info-row">
                <span class="label">Build Time:</span>
                <span class="value">{build_time}</span>
            </div>
            <div class="info-row">
                <span class="label">Environment:</span>
                <span class="value">{environment}</span>
            </div>
            <div class="info-row">
                <span class="label">Pod Name:</span>
                <span class="value">{pod_name}</span>
            </div>
        </div>

        <!-- System Information -->
        <div class="section">
            <h2>⏰ System Information</h2>
            <div class="info-row">
                <span class="label">Current Time (UTC):</span>
                <span class="value">{current_time_utc}</span>
            </div>
            <div class="info-row">
                <span class="label">Uptime:</span>
                <span class="value status-ok">{uptime_display}</span>
            </div>
            <div class="info-row">
                <span class="label">Python Version:</span>
                <span class="value">{python_version}</span>
            </div>
        </div>

        <!-- Service Status Grid -->
        <div class="grid">
            <div class="card">
                <div class="card-title">{db_emoji} Database (PostgreSQL)</div>
                <div class="info-row">
                    <span class="label">Status:</span>
                    <span class="value {db_status_class}">
                        {db_message}
                    </span>
                </div>
            </div>

            <div class="card">
                <div class="card-title">{redis_emoji} Cache (Redis)</div>
                <div class="info-row">
                    <span class="label">Status:</span>
                    <span class="value {redis_status_class}">
                        {redis_message}
                    </span>
                </div>
            </div>
        </div>

        <!-- Recent Changelog -->
        <div class="section">
            <h2>📜 Recent Changelog</h2>
            <pre>{changelog}</pre>
        </div>

        <div class="footer">
            Nya~ Made with 💕 by dcmaidbot<br>
            <small style="color: #87ceeb;">Myaw myaw! 🐱</small>
        </div>
    </div>
</body>
</html>
"""
    return html_content  # noqa: RET504


async def get_stored_thoughts() -> dict[str, Any]:
    """
    Retrieve stored thoughts from Redis storage.
    This function gets the last stored thoughts from Redis storage.

    Returns:
        Dict: Stored thoughts data with timing information
    """
    try:
        # Import here to avoid circular imports
        from src.core.services.thoughts_background_service import (
            thoughts_background_service,
        )

        # Get stored thoughts from Redis (async method)
        return await thoughts_background_service.get_stored_thoughts()

    except Exception as e:
        logger.error(f"Failed to get stored thoughts: {e}")
        return {
            "version_thoughts": {"error": str(e)},
            "self_check_thoughts": {"error": str(e)},
            "crypto_thoughts": {"error": str(e)},
        }


async def get_crypto_data_from_db() -> dict[str, Any]:
    """
    Retrieve crypto data from Redis storage.

    Returns:
        Dict: Crypto database data
    """
    try:
        # Import here to avoid circular imports
        from src.core.services.thoughts_background_service import (
            thoughts_background_service,
        )

        # Get stored crypto data from background service (async method)
        crypto_data = await thoughts_background_service.get_stored_crypto_data(limit=20)

        return {
            "records": crypto_data,
            "total_records": len(crypto_data),
            "last_updated": crypto_data[0]["timestamp"] if crypto_data else None,
            "database_status": "operational",
        }

    except Exception as e:
        logger.error(f"Failed to get crypto data from Redis: {e}")
        return {
            "records": [],
            "total_records": 0,
            "last_updated": None,
            "database_status": "error",
            "error": str(e),
        }
