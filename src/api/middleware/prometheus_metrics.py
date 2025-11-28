"""Prometheus Metrics Middleware
Automatically records metrics for all API requests including:
- Request counts and response times
- Error rates
- Token usage tracking
- Tool call monitoring
"""

import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Optional

from aiohttp import web

from src.core.services.prometheus_metrics_service import get_metrics_service

logger = logging.getLogger(__name__)


@web.middleware
async def prometheus_metrics_middleware(
    request: web.Request,
    handler: Callable[[web.Request], Awaitable[web.StreamResponse]],
) -> web.StreamResponse:
    """Middleware to record Prometheus metrics for all requests"""

    metrics_service = get_metrics_service()
    if not metrics_service:
        # If metrics service not available, just continue
        return await handler(request)

    # Record request start time
    start_time = time.time()

    # Extract user and session info if available
    user_id = None
    session_id = None

    # Try to get user_id from various sources
    if hasattr(request, "user") and request.user:
        user_id = getattr(request.user, "id", None)

    # Check headers for user/session info
    if "X-User-ID" in request.headers:
        with contextlib.suppress(ValueError, TypeError):
            user_id = int(request.headers["X-User-ID"])

    if "X-Session-ID" in request.headers:
        session_id = request.headers["X-Session-ID"]

    # Get request info
    method = request.method
    path = request.path
    status_code = 200

    try:
        # Execute the handler
        response = await handler(request)
        status_code = response.status

        # Record successful request
        await metrics_service.record_response_time(
            response_time=time.time() - start_time, response_type="general"
        )

        # Record metrics for specific endpoints
        await _record_endpoint_metrics(
            metrics_service, method, path, status_code, user_id, session_id, response
        )

        return response

    except web.HTTPException as e:
        # Record HTTP errors
        status_code = e.status
        await metrics_service.record_response_time(
            response_time=time.time() - start_time, response_type="general"
        )
        await metrics_service.record_error(
            error_type="http_error", component=f"{method} {path}", error_message=str(e)
        )
        raise

    except Exception as e:
        # Record unexpected errors
        await metrics_service.record_response_time(
            response_time=time.time() - start_time, response_type="general"
        )
        await metrics_service.record_error(
            error_type="unexpected_error",
            component=f"{method} {path}",
            error_message=str(e),
        )
        raise


async def _record_endpoint_metrics(
    metrics_service,
    method: str,
    path: str,
    status_code: int,
    user_id: Optional[int],
    session_id: Optional[str],
    response: web.StreamResponse,
):
    """Record metrics for specific endpoints"""

    # Record message metrics for chat endpoints
    if path.startswith("/call") and method == "POST":
        await metrics_service.record_message(
            direction="received",
            message_type="dm",  # Assume DM for /call endpoint
            user_id=user_id,
            session_id=session_id,
        )
        # The response will be recorded as 'sent' when it happens

    # Record token usage if response contains token info
    if hasattr(response, "headers") and response.headers:
        tokens_used = response.headers.get("X-Tokens-Used")
        if tokens_used:
            with contextlib.suppress(ValueError, TypeError):
                tokens = int(tokens_used)
                await metrics_service.record_token_usage(
                    tokens=tokens,
                    token_type="total",
                    model="unknown",
                    user_id=user_id,
                    session_id=session_id,
                )

    # Record tool calls for tool-related endpoints
    if path.startswith("/tools/"):
        tool_name = path.split("/")[-1] if "/" in path else path
        response_time = 0.1  # Default, should be measured more accurately

        await metrics_service.record_tool_call(
            tool_name=tool_name,
            duration=response_time,
            success=status_code < 400,
            user_id=user_id,
            session_id=session_id,
        )


def setup_prometheus_metrics_middleware(app: web.Application):
    """Setup the Prometheus metrics middleware"""
    app.middlewares.append(prometheus_metrics_middleware)
