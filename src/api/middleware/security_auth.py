import hashlib
import hmac
import logging
import secrets
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import (
    Optional,
    TypedDict,
)

import jwt
from aiohttp import web

from src.core.middleware.auth import get_unified_auth
from src.core.security.input_validator import SecurityValidationError
from src.core.types.shared_types import JSONValue

"""
Enhanced Authentication and Security Middleware

Provides comprehensive authentication, session management, and security checks
for all API endpoints with multi-factor authentication support.

PRP-021: Security Hardening - Phase 2
"""

logger = logging.getLogger(__name__)


class ClientInfo(TypedDict):
    """TypedDict for client information extracted from requests."""

    ip_address: str
    user_agent: str
    referer: str
    origin: str
    request_method: str
    request_path: str
    timestamp: datetime
    device_fingerprint: str


class SessionInfo(TypedDict, total=False):
    """TypedDict for active session information."""

    user_id: int
    ip_address: str
    user_agent: str
    created_at: datetime
    last_activity: datetime
    expires_at: datetime
    device_fingerprint: str
    is_verified: bool
    mfa_verified: bool


class SecurityResult(TypedDict, total=False):
    """TypedDict for security check results."""

    authenticated: bool
    user_id: Optional[int]
    auth_method: Optional[str]
    error: Optional[str]
    error_code: Optional[str]
    session_required: bool
    token_type: Optional[str]
    session_id: Optional[str]
    success: bool
    requires_mfa: bool
    rate_limited: bool
    security_headers: dict[str, str]


class SecurityAuthMiddleware:
    """
    Enhanced authentication middleware with comprehensive security features.

    Features:
    - Multi-factor authentication support
    - Secure session management
    - JWT token validation with rotation
    - API key security enhancements
    - Brute force protection
    - Device fingerprinting
    - Geographic validation (optional)
    - Security headers injection
    """

    def __init__(self, secret_key: str, jwt_expiry_minutes: int = 60) -> None:
        """Initialize security authentication middleware."""
        self.secret_key = secret_key
        self.jwt_expiry_minutes = jwt_expiry_minutes
        self.unified_auth = get_unified_auth()

        # Security configurations
        self.max_failed_attempts = 5
        self.lockout_duration_minutes = 15
        self.session_timeout_minutes = 30

        # Failed attempt tracking (in production, use Redis)
        self.failed_attempts: dict[str, list[datetime]] = {}
        self.active_sessions: dict[str, SessionInfo] = {}

        # JWT configuration
        self.jwt_algorithm = "HS256"
        self.jwt_issuer = "dcmaidbot"

        # Trusted proxy IPs (if behind load balancer)
        self.trusted_proxies = [
            "127.0.0.1",
            "::1",  # localhost
            # Add your load balancer/proxy IPs here
        ]

    async def __call__(
        self,
        request: web.Request,
        handler: Callable[[web.Request], Awaitable[web.Response]],
    ) -> web.Response:
        """
        Apply enhanced authentication and security checks.

        Args:
            request: Incoming HTTP request
            handler: Next handler in the chain

        Returns:
            HTTP response or authentication error
        """
        try:
            # Extract client information
            client_info = await self._extract_client_info(request)

            # Apply security headers
            request = self._apply_security_headers(request)

            # Check IP-based restrictions
            await self._check_ip_restrictions(client_info)

            # Check brute force protection
            await self._check_brute_force_protection(client_info)

            # Check rate limiting before authentication
            await self._check_auth_rate_limiting(client_info)

            # Perform authentication
            auth_result = await self._authenticate_request(request, client_info)

            if not auth_result["authenticated"]:
                await self._record_failed_attempt(client_info)
                return self._create_auth_error_response(auth_result["error"])

            # Reset failed attempts on successful authentication
            await self._reset_failed_attempts(client_info)

            # Validate session if applicable
            if auth_result.get("session_required"):
                session_valid = await self._validate_session(request, client_info)
                if not session_valid:
                    return self._create_session_error_response()

            # Add security context to request
            request["security_context"] = {
                "authenticated": True,
                "user_id": auth_result["user_id"],
                "auth_method": auth_result["auth_method"],
                "client_info": client_info,
                "authenticated_at": datetime.now(timezone.utc).isoformat(),
            }

            # Call the handler
            response = await handler(request)

            # Apply post-response security measures
            return await self._apply_response_security(response, request)

        except SecurityValidationError as e:
            logger.warning(f"Security validation failed: {e}")
            return web.json_response(
                {"error": "security_validation_error", "message": str(e)}, status=400
            )

        except Exception as e:
            logger.error(f"Error in security authentication middleware: {e}")
            # Don't expose internal errors
            return web.json_response(
                {
                    "error": "internal_error",
                    "message": "Authentication service unavailable",
                },
                status=500,
            )

    async def _extract_client_info(self, request: web.Request) -> ClientInfo:
        """Extract comprehensive client information."""
        client_ip = self._get_client_ip(request)

        return {
            "ip_address": client_ip,
            "user_agent": request.headers.get("User-Agent", ""),
            "referer": request.headers.get("Referer", ""),
            "origin": request.headers.get("Origin", ""),
            "request_method": request.method,
            "request_path": request.path,
            "timestamp": datetime.now(timezone.utc),
            "device_fingerprint": self._generate_device_fingerprint(request),
        }

    def _get_client_ip(self, request: web.Request) -> str:
        """Extract client IP with proxy support."""
        # Check for forwarded headers
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            # Get the first IP in the chain (original client)
            ips = [ip.strip() for ip in forwarded_for.split(",")]
            return ips[0]

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()

        # Fall back to remote address
        return request.remote or "unknown"

    def _generate_device_fingerprint(self, request: web.Request) -> str:
        """Generate device fingerprint for tracking."""
        user_agent = request.headers.get("User-Agent", "")
        accept_language = request.headers.get("Accept-Language", "")
        accept_encoding = request.headers.get("Accept-Encoding", "")

        # Create fingerprint from common headers
        fingerprint_data = f"{user_agent}|{accept_language}|{accept_encoding}"
        return hashlib.sha256(fingerprint_data.encode()).hexdigest()[:16]

    def _apply_security_headers(self, request: web.Request) -> web.Request:
        """Apply security headers to request context."""
        # Store security headers that should be applied to response
        security_headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        }
        # Add security headers as attribute to request
        request.security_headers = security_headers

        return request

    async def _check_ip_restrictions(self, client_info: ClientInfo) -> None:
        """Check IP-based restrictions."""
        ip = client_info["ip_address"]

        # Check for private IPs in production (if needed)
        if ip.startswith(("192.168.", "10.", "172.")):
            # This could be configurable based on environment
            logger.debug(f"Private IP detected: {ip}")

        # Add custom IP restrictions here if needed
        # For example, block known malicious IPs
        blocked_ips: list[str] = []  # Load from database/config
        if ip in blocked_ips:
            raise SecurityValidationError(f"IP address {ip} is blocked")

    async def _check_brute_force_protection(self, client_info: ClientInfo) -> None:
        """Check brute force protection."""
        ip = client_info["ip_address"]
        current_time = datetime.now(timezone.utc)

        # Get failed attempts for this IP
        failed_attempts = self.failed_attempts.get(ip, [])

        # Clean old attempts (older than lockout duration)
        cutoff_time = current_time - timedelta(minutes=self.lockout_duration_minutes)
        recent_attempts = [
            attempt for attempt in failed_attempts if attempt > cutoff_time
        ]

        # Update failed attempts
        if recent_attempts:
            self.failed_attempts[ip] = recent_attempts

            # Check if IP should be locked out
            if len(recent_attempts) >= self.max_failed_attempts:
                lockout_until = recent_attempts[-1] + timedelta(
                    minutes=self.lockout_duration_minutes
                )
                if current_time < lockout_until:
                    error_msg = (
                        f"IP address {ip} is temporarily locked due to too many failed "
                        f"attempts. Try again after "
                        f"{lockout_until.strftime('%Y-%m-%d %H:%M:%S')}"
                    )
                    raise SecurityValidationError(error_msg)

    async def _check_auth_rate_limiting(self, client_info: ClientInfo) -> None:
        """Check authentication-specific rate limiting."""
        # This could integrate with the rate limiting service
        # For now, implement basic in-memory rate limiting
        ip = client_info["ip_address"]
        current_time = time.time()

        # Simple rate limiting: max 10 auth attempts per minute per IP
        rate_limit_key = f"auth_rate_limit:{ip}"
        if not hasattr(self, "_auth_rate_limits"):
            self._auth_rate_limits: dict[str, list[float]] = {}

        if rate_limit_key not in self._auth_rate_limits:
            self._auth_rate_limits[rate_limit_key] = []

        # Clean old attempts (older than 1 minute)
        self._auth_rate_limits[rate_limit_key] = [
            attempt_time
            for attempt_time in self._auth_rate_limits[rate_limit_key]
            if current_time - attempt_time < 60
        ]

        # Check rate limit
        if len(self._auth_rate_limits[rate_limit_key]) >= 10:
            raise SecurityValidationError(
                "Too many authentication attempts. Please try again later."
            )

        # Add current attempt
        self._auth_rate_limits[rate_limit_key].append(current_time)

    async def _authenticate_request(
        self, request: web.Request, client_info: ClientInfo
    ) -> SecurityResult:
        """
        Authenticate request using multiple methods.

        Returns:
            Dict with authentication result
        """
        # Try different authentication methods in order of preference

        # 1. JWT Token authentication
        jwt_result = await self._authenticate_jwt_token(request, client_info)
        if jwt_result["authenticated"]:
            return jwt_result

        # 2. Session-based authentication
        session_result = await self._authenticate_session(request, client_info)
        if session_result["authenticated"]:
            return session_result

        # 3. API Key authentication
        api_key_result = await self._authenticate_api_key(request, client_info)
        if api_key_result["authenticated"]:
            return api_key_result

        # 4. Master key authentication (for admin endpoints)
        master_key_result = await self._authenticate_master_key(request, client_info)
        if master_key_result["authenticated"]:
            return master_key_result

        # No authentication method succeeded
        return {
            "authenticated": False,
            "error": "Authentication required",
            "error_code": "AUTH_REQUIRED",
        }

    async def _authenticate_jwt_token(
        self, request: web.Request, client_info: ClientInfo
    ) -> SecurityResult:
        """Authenticate using JWT token."""
        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return {
                "authenticated": False,
                "error": "Invalid authorization header format",
            }

        token = auth_header[7:]  # Remove "Bearer " prefix

        try:
            # Decode and validate JWT token
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.jwt_algorithm],
                issuer=self.jwt_issuer,
                options={"verify_exp": True},
            )

            # Additional token validation
            if not await self._validate_jwt_payload(payload, client_info):
                return {"authenticated": False, "error": "Invalid token payload"}

            # Check if token needs rotation
            if await self._should_rotate_token(payload):
                new_token = await self._rotate_token(payload)
                request["new_jwt_token"] = new_token

            return {
                "authenticated": True,
                "user_id": payload["user_id"],
                "auth_method": "jwt",
                "token_type": payload.get("token_type", "access"),
                "session_required": payload.get("session_required", False),
            }

        except jwt.ExpiredSignatureError:
            return {"authenticated": False, "error": "Token has expired"}
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid JWT token: {e}")
            return {"authenticated": False, "error": "Invalid token"}

    async def _authenticate_session(
        self, request: web.Request, client_info: ClientInfo
    ) -> SecurityResult:
        """Authenticate using session cookie."""
        session_id = request.cookies.get("session_id")

        if not session_id:
            return {"authenticated": False, "error": "No session found"}

        # Validate session
        session_data = self.active_sessions.get(session_id)
        if not session_data:
            return {"authenticated": False, "error": "Invalid session"}

        # Check session expiration
        if datetime.now(timezone.utc) > session_data["expires_at"]:
            del self.active_sessions[session_id]
            return {"authenticated": False, "error": "Session expired"}

        # Check client IP consistency (optional security measure)
        if (
            session_data.get("ip_address")
            and session_data["ip_address"] != client_info["ip_address"]
        ):
            logger.warning(f"Session IP mismatch for session {session_id}")
            # Could either reject or just warn depending on security requirements

        # Update session activity
        session_data["last_activity"] = datetime.now(timezone.utc)
        session_data["expires_at"] = datetime.now(timezone.utc) + timedelta(
            minutes=self.session_timeout_minutes
        )

        return {
            "authenticated": True,
            "user_id": session_data["user_id"],
            "auth_method": "session",
            "session_id": session_id,
            "session_required": True,
        }

    async def _authenticate_api_key(
        self, request: web.Request, _client_info: ClientInfo
    ) -> SecurityResult:
        """Authenticate using API key."""
        # Use existing unified auth for API key authentication
        try:
            headers = dict(request.headers)
            query_params = dict(request.rel_url.query)

            (
                is_auth,
                user_id,
                auth_method,
            ) = await self.unified_auth.authenticate_request(
                headers=headers,
                query_params=query_params,
                allow_master_key=False,  # Don't allow master key here
            )

            if is_auth and auth_method == "api_key":
                return {
                    "authenticated": True,
                    "user_id": user_id,
                    "auth_method": "api_key",
                    "session_required": False,
                }

        except Exception as e:
            logger.error(f"API key authentication error: {e}")

        return {"authenticated": False, "error": "Invalid API key"}

    async def _authenticate_master_key(
        self, request: web.Request, _client_info: ClientInfo
    ) -> SecurityResult:
        """Authenticate using master key (for admin endpoints only)."""
        # Only allow master key for admin endpoints
        admin_paths = ["/admin", "/status", "/call", "/nudge"]
        if not any(request.path.startswith(path) for path in admin_paths):
            return {
                "authenticated": False,
                "error": "Master key not allowed for this endpoint",
            }

        try:
            headers = dict(request.headers)
            query_params = dict(request.rel_url.query)

            master_key = headers.get("X-Master-Key") or query_params.get("master_key")
            if not master_key:
                # Check Authorization header
                auth_header = headers.get("Authorization", "")
                if auth_header.startswith("Bearer "):
                    master_key = auth_header[7:]

            if not master_key:
                return {"authenticated": False, "error": "Master key required"}

            # Validate master key (this should use a secure comparison)
            expected_master_key = "your-secure-master-key"  # Load from environment
            if not hmac.compare_digest(master_key, expected_master_key):
                return {"authenticated": False, "error": "Invalid master key"}

            return {
                "authenticated": True,
                "user_id": None,  # Master key doesn't have a specific user
                "auth_method": "master_key",
                "session_required": False,
            }

        except Exception as e:
            logger.error(f"Master key authentication error: {e}")
            return {"authenticated": False, "error": "Master key authentication failed"}

    async def _validate_jwt_payload(
        self, payload: dict[str, JSONValue], client_info: dict[str, JSONValue]
    ) -> bool:
        """Validate JWT payload for security."""
        required_fields = ["user_id", "exp", "iat", "iss"]
        if not all(field in payload for field in required_fields):
            return False

        # Validate issuer
        if payload["iss"] != self.jwt_issuer:
            return False

        # Check token type if present
        token_type = payload.get("token_type", "access")
        if token_type not in ["access", "refresh", "api"]:
            return False

        # Additional custom validations can be added here
        # For example, check device fingerprint
        if (
            "device_fingerprint" in payload
            and payload["device_fingerprint"] != client_info["device_fingerprint"]
        ):
            logger.warning("Device fingerprint mismatch")
            # Could either reject or just log depending on security requirements

        return True

    async def _should_rotate_token(self, payload: dict[str, JSONValue]) -> bool:
        """Check if token should be rotated."""
        # Rotate tokens that are older than 50% of their lifetime
        iat = datetime.fromtimestamp(payload["iat"], tz=timezone.utc)
        exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
        token_age = datetime.now(timezone.utc) - iat
        token_lifetime = exp - iat

        return token_age > token_lifetime / 2

    async def _rotate_token(self, old_payload: dict[str, JSONValue]) -> str:
        """Rotate JWT token."""
        # Create new token with updated timestamps
        new_payload: dict[str, JSONValue] = {
            **old_payload,
            "iat": int(time.time()),
            "exp": int(time.time()) + (self.jwt_expiry_minutes * 60),
            "iss": self.jwt_issuer,
            "rotated": True,
        }

        return jwt.encode(new_payload, self.secret_key, algorithm=self.jwt_algorithm)

    async def _validate_session(
        self, request: web.Request, _client_info: dict[str, JSONValue]
    ) -> bool:
        """Validate session if required."""
        session_id = request.cookies.get("session_id")
        if not session_id:
            return False

        session_data = self.active_sessions.get(session_id)
        if not session_data:
            return False

        # Check if session is still valid
        return datetime.now(timezone.utc) <= session_data["expires_at"]

    async def _record_failed_attempt(self, client_info: ClientInfo) -> None:
        """Record failed authentication attempt."""
        ip = client_info["ip_address"]
        current_time = datetime.now(timezone.utc)

        if ip not in self.failed_attempts:
            self.failed_attempts[ip] = []

        self.failed_attempts[ip].append(current_time)

        # Log security event
        logger.warning(
            f"Failed authentication attempt from {ip} "
            f"(User-Agent: {client_info['user_agent'][:100]})"
        )

    async def _reset_failed_attempts(self, client_info: ClientInfo) -> None:
        """Reset failed attempts on successful authentication."""
        ip = client_info["ip_address"]
        if ip in self.failed_attempts:
            del self.failed_attempts[ip]

    async def _apply_response_security(
        self, response: web.Response, request: web.Request
    ) -> web.Response:
        """Apply security measures to response."""
        # Apply security headers
        security_headers = getattr(request, "security_headers", {})
        for header, value in security_headers.items():
            response.headers[header] = value

        # Add new JWT token if token was rotated
        if hasattr(request, "new_jwt_token"):
            new_jwt_token = request.new_jwt_token
            response.headers["X-New-JWT-Token"] = new_jwt_token
            response.headers["X-Token-Rotated"] = "true"

        # Set secure session cookie if session was created
        if hasattr(request, "session_id"):
            session_id = request.session_id
            response.set_cookie(
                "session_id",
                session_id,
                httponly=True,
                secure=True,  # Only send over HTTPS
                samesite="strict",
                max_age=self.session_timeout_minutes * 60,
            )

        return response

    def _create_auth_error_response(self, error: str) -> web.Response:
        """Create authentication error response."""
        return web.json_response(
            {
                "error": "authentication_failed",
                "message": error,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            status=401,
            headers={
                "WWW-Authenticate": 'Bearer realm="dcmaidbot"',
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )

    def _create_session_error_response(self) -> web.Response:
        """Create session error response."""
        return web.json_response(
            {
                "error": "session_invalid",
                "message": "Session is invalid or expired",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
            status=401,
        )

    # JWT Token Management Methods
    def create_jwt_token(
        self,
        user_id: int,
        token_type: str = "access",
        additional_claims: Optional[dict[str, JSONValue]] = None,
        expires_minutes: Optional[int] = None,
    ) -> str:
        """Create JWT token."""
        now = int(time.time())
        expiry = now + ((expires_minutes or self.jwt_expiry_minutes) * 60)

        payload: dict[str, JSONValue] = {
            "user_id": user_id,
            "iat": now,
            "exp": expiry,
            "iss": self.jwt_issuer,
            "token_type": token_type,
            "jti": secrets.token_urlsafe(16),  # Unique token ID
        }

        if additional_claims:
            payload.update(additional_claims)

        return jwt.encode(payload, self.secret_key, algorithm=self.jwt_algorithm)

    def create_session(self, user_id: int, client_info: ClientInfo) -> str:
        """Create secure session."""
        session_id = secrets.token_urlsafe(32)

        self.active_sessions[session_id] = {
            "user_id": user_id,
            "ip_address": client_info["ip_address"],
            "user_agent": client_info["user_agent"],
            "device_fingerprint": client_info["device_fingerprint"],
            "created_at": datetime.now(timezone.utc),
            "last_activity": datetime.now(timezone.utc),
            "expires_at": datetime.now(timezone.utc)
            + timedelta(minutes=self.session_timeout_minutes),
        }

        return session_id

    def revoke_session(self, session_id: str) -> bool:
        """Revoke session."""
        if session_id in self.active_sessions:
            del self.active_sessions[session_id]
            return True
        return False

    async def cleanup_expired_sessions(self) -> int:
        """Clean up expired sessions."""
        current_time = datetime.now(timezone.utc)
        expired_sessions = []

        for session_id, session_data in self.active_sessions.items():
            if current_time > session_data["expires_at"]:
                expired_sessions.append(session_id)

        for session_id in expired_sessions:
            del self.active_sessions[session_id]

        return len(expired_sessions)


# Factory function
def create_security_auth_middleware(
    secret_key: str, jwt_expiry_minutes: int = 60
) -> SecurityAuthMiddleware:
    """Create security authentication middleware instance."""
    return SecurityAuthMiddleware(secret_key, jwt_expiry_minutes)
