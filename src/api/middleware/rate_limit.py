import contextlib
import logging
import time
from typing import Optional, Union

from aiohttp import web

from src.core.services.rate_limiter import RateLimiter, RateLimitExceeded
from src.core.types.shared_types import JSONValue
from src.infrastructure.cache.redis_service import get_redis_client

"""
Rate Limiting Middleware

Provides comprehensive rate limiting and DDoS protection for API endpoints.

PRP-021: Security Hardening - Phase 3
"""

logger = logging.getLogger(__name__)


class RateLimitMiddleware:
    """

    Middleware for automatic rate limiting and DDoS protection.

    Features:
    - IP-based rate limiting
    - User-based rate limiting
    - Endpoint-specific rate limiting
    - Automatic DDoS detection
    - Penalty and ban systems
    - Rate limiting headers
    """

    def __init__(self, redis_service=None) -> None:
        """Initialize rate limiting middleware."""
        self.redis_service = redis_service or get_redis_client()
        self.rate_limiter = RateLimiter(self.redis_service)

        # Rate limit configurations for different endpoints
        self.endpoint_limits = {
            # Authentication endpoints (strict limits)
            "/call": {"requests": 60, "window": 60},  # 60 req/min
            "/nudge": {"requests": 30, "window": 60},  # 30 req/min
            # API endpoints (moderate limits)
            "/api/": {"requests": 100, "window": 60},  # 100 req/min
            # Static content (lenient limits)
            "/static/": {"requests": 1000, "window": 60},  # 1000 req/min
            # Health checks (very lenient)
            "/health": {"requests": 10000, "window": 60},  # 10k req/min
            "/status": {"requests": 10000, "window": 60},  # 10k req/min
        }

        # Global limits
        self.global_limits = {
            "ip": {"requests": 200, "window": 60},  # 200 req/min per IP
            "user": {"requests": 120, "window": 60},  # 120 req/min per user
        }

        # DDoS detection thresholds
        self.ddos_thresholds = {
            "requests_per_second": 50,  # Alert at 50 req/s
            "unique_ips_per_minute": 100,  # Alert at 100 unique IPs/min
            "error_rate_threshold": 0.1,  # Alert at 10% error rate
        }

        # In-memory tracking for DDoS detection
        self.request_tracker: dict[str, list[float]] = {}
        self.ip_tracker: dict[int, set[str]] = {}

    async def __call__(
        self, request: web.Request, handler: web.RequestHandler
    ) -> web.Response:
        """
        Apply rate limiting to the request.

        Args:
            request: Incoming HTTP request
            handler: Next handler in the chain

        Returns:
            HTTP response or rate limit error
        """
        try:
            # Extract client information
            client_ip = self._get_client_ip(request)
            user_id = self._extract_user_id(request)

            # Check global IP rate limit first
            ip_result = await self.rate_limiter.is_allowed(
                key=client_ip,
                limit_type="global",
                custom_limit=self.global_limits["ip"],
            )

            if not ip_result["allowed"]:
                logger.warning(f"IP rate limit exceeded for {client_ip}")
                return self._create_rate_limit_response(
                    ip_result, "IP rate limit exceeded"
                )

            # Check user-based rate limit if user is identified
            if user_id:
                user_result = await self.rate_limiter.is_allowed(
                    key=str(user_id),
                    limit_type="user",
                    custom_limit=self.global_limits["user"],
                )

                if not user_result["allowed"]:
                    logger.warning(f"User rate limit exceeded for user {user_id}")
                    return self._create_rate_limit_response(
                        user_result, "User rate limit exceeded"
                    )

            # Check endpoint-specific rate limit
            endpoint_limit = self._get_endpoint_limit(request.path)
            if endpoint_limit:
                endpoint_key = f"{client_ip}:{request.path}"
                endpoint_result = await self.rate_limiter.is_allowed(
                    key=endpoint_key, limit_type="api", custom_limit=endpoint_limit
                )

                if not endpoint_result["allowed"]:
                    logger.warning(f"Endpoint rate limit exceeded for {request.path}")
                    return self._create_rate_limit_response(
                        endpoint_result, "Endpoint rate limit exceeded"
                    )

            # DDoS detection
            if await self._detect_ddos_attack(client_ip, request):
                logger.warning(f"DDoS attack detected from {client_ip}")
                return self._create_ddos_response()

            # Track request for monitoring
            self._track_request(client_ip, user_id, request.path)

            # Call the handler
            response = await handler(request)

            # Add rate limiting headers
            self._add_rate_limit_headers(response, ip_result)

            return response

        except RateLimitExceeded as e:
            logger.warning(f"Rate limit exceeded: {e}")
            return web.json_response(
                {
                    "error": "rate_limit_exceeded",
                    "message": "Too many requests. Please try again later.",
                    "details": str(e),
                },
                status=429,
            )

        except Exception as e:
            logger.error(f"Error in rate limiting middleware: {e}")
            # Don't block requests on middleware errors
            return await handler(request)

    def _get_client_ip(self, request: web.Request) -> str:
        """Extract client IP address from request."""
        # Check for forwarded headers first
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            # Get the first IP in the list
            return forwarded_for.split(",")[0].strip()

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()

        # Fall back to remote address
        return request.remote or "unknown"

    def _extract_user_id(self, request: web.Request) -> Optional[int]:
        """Extract user ID from request."""
        # Check authentication headers
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            # This would need to be adapted based on your token format
            # For now, return None as we can't extract user_id without proper token
            # parsing
            pass

        # Check API key header
        api_key = request.headers.get("X-API-Key")
        if api_key:
            # This would need to validate the API key and extract user_id
            # For now, return None
            pass

        # Check query parameters
        if hasattr(request, "rel_url"):
            user_id = request.rel_url.query.get("user_id")
            if user_id:
                with contextlib.suppress(ValueError):
                    return int(user_id)

        return None

    def _get_endpoint_limit(self, path: str) -> Optional[dict[str, int]]:
        """Get rate limit configuration for an endpoint."""
        for pattern, limit in self.endpoint_limits.items():
            if path.startswith(pattern):
                return limit
        return None

    async def _detect_ddos_attack(self, client_ip: str, request: web.Request) -> bool:
        """Detect DDoS attack patterns."""
        current_time = time.time()

        # Track requests per second
        if client_ip not in self.request_tracker:
            self.request_tracker[client_ip] = []

        self.request_tracker[client_ip].append(current_time)

        # Clean old requests (older than 1 second)
        self.request_tracker[client_ip] = [
            req_time
            for req_time in self.request_tracker[client_ip]
            if current_time - req_time < 1.0
        ]

        # Check requests per second threshold
        if (
            len(self.request_tracker[client_ip])
            > self.ddos_thresholds["requests_per_second"]
        ):
            return True

        # Track unique IPs per minute
        minute_key = int(current_time // 60)
        if minute_key not in self.ip_tracker:
            self.ip_tracker[minute_key] = set()

        self.ip_tracker[minute_key].add(client_ip)

        # Clean old minute tracking
        old_minutes = [
            key
            for key in self.ip_tracker
            if current_time // 60 - key > 5  # Keep last 5 minutes
        ]
        for old_minute in old_minutes:
            del self.ip_tracker[old_minute]

        # Check unique IPs threshold
        total_unique_ips = sum(len(ips) for ips in self.ip_tracker.values())
        if total_unique_ips > self.ddos_thresholds["unique_ips_per_minute"]:
            logger.warning(f"High number of unique IPs detected: {total_unique_ips}")
            return True

        # Check for suspicious patterns
        if self._has_suspicious_patterns(request):
            logger.warning(f"Suspicious request pattern detected from {client_ip}")
            return True

        return False

    def _has_suspicious_patterns(self, request: web.Request) -> bool:
        """Check for suspicious request patterns."""
        suspicious_patterns = [
            "admin",
            "login",
            "password",
            "token",
            "key",
            "root",
            "sql",
            "select",
            "union",
            "drop",
            "insert",
            "update",
        ]

        # Check query parameters
        for param_name, param_value in request.rel_url.query.items():
            param_lower = param_name.lower()
            value_lower = str(param_value).lower()

            if any(
                pattern in param_lower or pattern in value_lower
                for pattern in suspicious_patterns
            ):
                return True

        # Check user agent
        user_agent = request.headers.get("User-Agent", "").lower()
        return bool(
            any(
                pattern in user_agent
                for pattern in ["bot", "crawler", "scanner", "hack"]
            )
        )

    def _track_request(
        self, client_ip: str, _user_id: Optional[int], path: str
    ) -> None:
        """Track request for monitoring."""
        # This could be extended to store in Redis or a database
        # For now, just log high-frequency requests
        if (
            client_ip in self.request_tracker
            and len(self.request_tracker[client_ip]) > 10
        ):
            logger.info(f"High frequency requests from {client_ip} to {path}")

    def _add_rate_limit_headers(
        self,
        response: web.Response,
        rate_limit_result: dict[str, Union[str, int, float]],
    ) -> None:
        """Add rate limiting headers to response."""
        if "remaining" in rate_limit_result:
            response.headers["X-RateLimit-Remaining"] = str(
                rate_limit_result["remaining"]
            )

        if "reset_time" in rate_limit_result:
            response.headers["X-RateLimit-Reset"] = str(rate_limit_result["reset_time"])

        if "limit" in rate_limit_result:
            response.headers["X-RateLimit-Limit"] = str(rate_limit_result["limit"])

        response.headers["X-RateLimit-Policy"] = "dcmaidbot-rate-limit-v1"

    def _create_rate_limit_response(
        self, rate_limit_result: dict[str, Union[str, int, float]], message: str
    ) -> web.Response:
        """Create rate limit exceeded response."""
        return web.json_response(
            {
                "error": "rate_limit_exceeded",
                "message": message,
                "retry_after": max(
                    1, rate_limit_result.get("reset_time", 0) - int(time.time())
                ),
                "limit": rate_limit_result.get("limit", 0),
                "current_usage": rate_limit_result.get("current_usage", 0),
            },
            status=429,
            headers={
                "Retry-After": str(
                    max(1, rate_limit_result.get("reset_time", 0) - int(time.time()))
                ),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(rate_limit_result.get("reset_time", 0)),
                "X-RateLimit-Limit": str(rate_limit_result.get("limit", 0)),
            },
        )

    def _create_ddos_response(self) -> web.Response:
        """Create DDoS protection response."""
        return web.json_response(
            {
                "error": "ddos_protection",
                "message": "Request blocked due to suspicious activity",
                "retry_after": 300,  # 5 minutes
            },
            status=429,
            headers={"Retry-After": "300"},
        )

    async def get_rate_limit_stats(self) -> dict[str, JSONValue]:
        """Get rate limiting statistics."""
        try:
            stats = {
                "active_ips": len(self.request_tracker),
                "request_counts": {},
                "ddos_thresholds": self.ddos_thresholds,
                "endpoint_limits": self.endpoint_limits,
                "global_limits": self.global_limits,
            }

            # Add request counts for top IPs
            sorted_ips = sorted(
                self.request_tracker.items(), key=lambda x: len(x[1]), reverse=True
            )[:10]

            stats["request_counts"] = {ip: len(requests) for ip, requests in sorted_ips}

            # Add rate limiter metrics
            rate_limiter_metrics = await self.rate_limiter.get_rate_limit_metrics()
            stats.update(rate_limiter_metrics)

            return stats

        except Exception as e:
            logger.error(f"Error getting rate limit stats: {e}")
            return {"error": str(e)}

    async def cleanup_expired_data(self) -> None:
        """Clean up expired tracking data."""
        current_time = time.time()

        # Clean request tracker
        expired_ips = [
            ip
            for ip, requests in self.request_tracker.items()
            if not requests or current_time - requests[-1] > 300  # 5 minutes
        ]

        for ip in expired_ips:
            del self.request_tracker[ip]

        # Clean IP tracker
        current_minute = int(current_time // 60)
        old_minutes = [
            minute
            for minute in self.ip_tracker
            if current_minute - minute > 10  # Keep last 10 minutes
        ]

        for old_minute in old_minutes:
            del self.ip_tracker[old_minute]

        # Clean rate limiter data
        await self.rate_limiter.cleanup_expired_entries()

        logger.debug(f"Cleaned up {len(expired_ips)} expired IP tracking entries")


# Decorator for endpoint-specific rate limiting
def rate_limit_endpoint(
    requests_per_minute: int = 60,
    per_user: bool = True,
    per_ip: bool = True,
):
    """
    Decorator for applying rate limiting to specific endpoints.

    Args:
        requests_per_minute: Number of requests allowed per minute
        per_user: Whether to apply per-user rate limiting
        per_ip: Whether to apply per-IP rate limiting
    """

    def decorator(func):
        async def wrapper(request: web.Request, *args, **kwargs):
            # Get rate limiter
            redis_service = get_redis_client()
            rate_limiter = RateLimiter(redis_service)

            client_ip = request.remote or "unknown"

            # Check IP-based rate limit
            if per_ip:
                ip_result = await rate_limiter.is_allowed(
                    key=client_ip,
                    custom_limit={"requests": requests_per_minute, "window": 60},
                )

                if not ip_result["allowed"]:
                    return web.json_response(
                        {
                            "error": "rate_limit_exceeded",
                            "message": "Too many requests from your IP",
                        },
                        status=429,
                    )

            # Check user-based rate limit if user is identified
            if per_user:
                user_id = None  # Extract user_id from request if available
                if user_id:
                    user_result = await rate_limiter.is_allowed(
                        key=str(user_id),
                        custom_limit={"requests": requests_per_minute, "window": 60},
                    )

                    if not user_result["allowed"]:
                        return web.json_response(
                            {
                                "error": "rate_limit_exceeded",
                                "message": "Too many requests from your account",
                            },
                            status=429,
                        )

            return await func(request, *args, **kwargs)

        return wrapper

    return decorator


# Middleware factory function
def create_rate_limit_middleware(redis_service=None) -> RateLimitMiddleware:
    """Create rate limiting middleware instance."""
    return RateLimitMiddleware(redis_service)
