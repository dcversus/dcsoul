"""
Account Linking Handler

Provides endpoints for account linking/unlinking with PIN verification.
Supports multiple platform account linking with secure PIN-based verification.
"""

import json
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional

from aiohttp import web

from src.core.middleware.auth import get_unified_auth
from src.core.types.shared_types import JSONValue
from src.infrastructure.cache.redis_service import get_redis_client

logger = logging.getLogger(__name__)


# For Python 3.9 compatibility

PIN_LENGTH = 6
PIN_EXPIRY_MINUTES = 5
PIN_REDIS_PREFIX = "account_linking_pin:"
LINKED_ACCOUNTS_PREFIX = "linked_accounts:"


class AccountLinkingHandler:
    """Handler for account linking operations."""

    def __init__(self):
        """Initialize account linking handler."""
        self.redis_client = get_redis_client()

    def _generate_secure_pin(self) -> str:
        """Generate a cryptographically secure 6-digit PIN."""
        return "".join(secrets.choice("0123456789") for _ in range(PIN_LENGTH))

    def _get_pin_key(self, user_id: int, platform: str) -> str:
        """Get Redis key for PIN storage."""
        return f"{PIN_REDIS_PREFIX}{user_id}:{platform}"

    def _get_linked_accounts_key(self, user_id: int) -> str:
        """Get Redis key for linked accounts storage."""
        return f"{LINKED_ACCOUNTS_PREFIX}{user_id}"

    async def _store_pin(
        self, user_id: int, platform: str, pin: str, platform_user_id: str
    ) -> bool:
        """Store PIN in Redis with TTL."""
        try:
            pin_data = {
                "pin": pin,
                "platform_user_id": platform_user_id,
                "platform": platform,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "user_id": user_id,
            }

            pin_key = self._get_pin_key(user_id, platform)
            success = await self.redis_client.set_json(
                pin_key, pin_data, expire=PIN_EXPIRY_MINUTES * 60
            )

            if success:
                logger.info(f"PIN stored for user {user_id}, platform {platform}")
            else:
                logger.error(
                    f"Failed to store PIN for user {user_id}, platform {platform}"
                )

            return success
        except Exception as e:
            logger.error(f"Error storing PIN: {e}")
            return False

    async def _verify_pin(
        self, user_id: int, platform: str, provided_pin: str
    ) -> Optional[dict]:
        """Verify PIN against Redis storage."""
        try:
            pin_key = self._get_pin_key(user_id, platform)
            pin_data = await self.redis_client.get_json(pin_key)

            if not pin_data:
                logger.warning(f"No PIN found for user {user_id}, platform {platform}")
                return None

            stored_pin = pin_data.get("pin")
            if stored_pin != provided_pin:
                logger.warning(
                    f"Invalid PIN provided for user {user_id}, platform {platform}"
                )
                return None

            # PIN is valid, return the data
            logger.info(
                f"PIN verified successfully for user {user_id}, platform {platform}"
            )
            return pin_data

        except Exception as e:
            logger.error(f"Error verifying PIN: {e}")
            return None

    async def _get_linked_accounts(self, user_id: int) -> list[dict[str, JSONValue]]:
        """Get all linked accounts for a user."""
        try:
            accounts_key = self._get_linked_accounts_key(user_id)
            accounts = await self.redis_client.get_json(accounts_key)
            return accounts if isinstance(accounts, list) else []
        except Exception as e:
            logger.error(f"Error getting linked accounts: {e}")
            return []

    async def _add_linked_account(
        self, user_id: int, account_data: dict[str, JSONValue]
    ) -> bool:
        """Add a linked account to user's accounts."""
        try:
            accounts = await self._get_linked_accounts(user_id)

            # Check if already linked
            for existing in accounts:
                if existing.get("platform") == account_data.get(
                    "platform"
                ) and existing.get("platform_user_id") == account_data.get(
                    "platform_user_id"
                ):
                    logger.info(f"Account already linked for user {user_id}")
                    return False

            # Add new linked account
            account_data["linked_at"] = datetime.now(timezone.utc).isoformat()
            account_data["status"] = "active"
            accounts.append(account_data)

            accounts_key = self._get_linked_accounts_key(user_id)
            success = await self.redis_client.set_json(accounts_key, accounts)

            if success:
                logger.info(f"Account linked successfully for user {user_id}")
            else:
                logger.error(f"Failed to link account for user {user_id}")

            return success
        except Exception as e:
            logger.error(f"Error adding linked account: {e}")
            return False

    async def _remove_linked_account(
        self, user_id: int, platform: str, platform_user_id: str
    ) -> bool:
        """Remove a linked account."""
        try:
            accounts = await self._get_linked_accounts(user_id)

            # Find and remove the account
            updated_accounts = []
            removed = False
            for account in accounts:
                if (
                    account.get("platform") == platform
                    and account.get("platform_user_id") == platform_user_id
                ):
                    removed = True
                    logger.info(
                        f"Removing linked account for user {user_id}, "
                        f"platform {platform}"
                    )
                else:
                    updated_accounts.append(account)

            if not removed:
                logger.warning(
                    f"No linked account found for user {user_id}, platform {platform}"
                )
                return False

            # Update stored accounts
            accounts_key = self._get_linked_accounts_key(user_id)
            success = await self.redis_client.set_json(accounts_key, updated_accounts)

            if success:
                logger.info(f"Account unlinked successfully for user {user_id}")
            else:
                logger.error(f"Failed to unlink account for user {user_id}")

            return success
        except Exception as e:
            logger.error(f"Error removing linked account: {e}")
            return False

    async def request_link(self, request: web.Request) -> web.Response:
        """POST /link - Request account linking with platform."""
        try:
            # Authenticate user
            unified_auth = get_unified_auth()
            auth_result = await unified_auth.authenticate_request(
                headers=dict(request.headers),
                query_params=dict(request.rel_url.query),
                allow_master_key=False,
                master_key=None,
            )

            is_auth, user_id, _ = auth_result
            if not is_auth:
                return web.json_response(
                    {"success": False, "error": "Authentication required"}, status=401
                )

            # Parse request body
            data = await request.json()
            platform = data.get("platform")
            platform_user_id = data.get("platform_user_id")

            if not platform or not platform_user_id:
                return web.json_response(
                    {
                        "success": False,
                        "error": "Missing required fields: platform, platform_user_id",
                    },
                    status=400,
                )

            # Validate platform
            allowed_platforms = ["discord", "github", "twitter", "telegram"]
            if platform not in allowed_platforms:
                return web.json_response(
                    {
                        "success": False,
                        "error": (
                            f"Platform must be one of: {', '.join(allowed_platforms)}"
                        ),
                    },
                    status=400,
                )

            # Generate and store PIN
            pin = self._generate_secure_pin()
            success = await self._store_pin(user_id, platform, pin, platform_user_id)

            if not success:
                return web.json_response(
                    {"success": False, "error": "Failed to generate verification PIN"},
                    status=500,
                )

            logger.info(
                f"Account linking requested for user {user_id}, platform {platform}"
            )

            return web.json_response(
                {
                    "success": True,
                    "message": f"Verification PIN generated for {platform}",
                    "pin": pin,
                    "platform": platform,
                    "platform_user_id": platform_user_id,
                    "expires_in_minutes": PIN_EXPIRY_MINUTES,
                    "instructions": (
                        f"Use the PIN {pin} to verify your {platform} account "
                        f"within {PIN_EXPIRY_MINUTES} minutes."
                    ),
                }
            )

        except json.JSONDecodeError:
            return web.json_response(
                {"success": False, "error": "Invalid JSON in request body"}, status=400
            )
        except Exception as e:
            logger.error(f"Error in request_link: {e}")
            return web.json_response(
                {"success": False, "error": "Internal server error"}, status=500
            )

    async def verify_link(self, request: web.Request) -> web.Response:
        """POST /verify - Verify PIN code for linking."""
        try:
            # Authenticate user
            unified_auth = get_unified_auth()
            auth_result = await unified_auth.authenticate_request(
                headers=dict(request.headers),
                query_params=dict(request.rel_url.query),
                allow_master_key=False,
                master_key=None,
            )

            is_auth, user_id, _ = auth_result
            if not is_auth:
                return web.json_response(
                    {"success": False, "error": "Authentication required"}, status=401
                )

            # Parse request body
            data = await request.json()
            platform = data.get("platform")
            pin = data.get("pin")

            if not platform or not pin:
                return web.json_response(
                    {
                        "success": False,
                        "error": "Missing required fields: platform, pin",
                    },
                    status=400,
                )

            # Verify PIN
            pin_data = await self._verify_pin(user_id, platform, pin)
            if not pin_data:
                return web.json_response(
                    {
                        "success": False,
                        "error": "Invalid or expired PIN. Please request a new PIN.",
                    },
                    status=400,
                )

            # Create account data
            account_data = {
                "platform": platform,
                "platform_user_id": pin_data["platform_user_id"],
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            }

            # Add to linked accounts
            success = await self._add_linked_account(user_id, account_data)
            if not success:
                return web.json_response(
                    {"success": False, "error": "Failed to link account"}, status=500
                )

            # Clean up PIN after successful verification
            pin_key = self._get_pin_key(user_id, platform)
            await self.redis_client.delete(pin_key)

            logger.info(
                f"Account linked successfully for user {user_id}, platform {platform}"
            )

            return web.json_response(
                {
                    "success": True,
                    "message": f"{platform.capitalize()} account linked successfully!",
                    "platform": platform,
                    "platform_user_id": pin_data["platform_user_id"],
                    "linked_at": account_data["linked_at"],
                }
            )

        except json.JSONDecodeError:
            return web.json_response(
                {"success": False, "error": "Invalid JSON in request body"}, status=400
            )
        except Exception as e:
            logger.error(f"Error in verify_link: {e}")
            return web.json_response(
                {"success": False, "error": "Internal server error"}, status=500
            )

    async def unlink_account(self, request: web.Request) -> web.Response:
        """POST /unlink - Unlink current account."""
        try:
            # Authenticate user
            unified_auth = get_unified_auth()
            auth_result = await unified_auth.authenticate_request(
                headers=dict(request.headers),
                query_params=dict(request.rel_url.query),
                allow_master_key=False,
                master_key=None,
            )

            is_auth, user_id, _ = auth_result
            if not is_auth:
                return web.json_response(
                    {"success": False, "error": "Authentication required"}, status=401
                )

            # Parse request body
            data = await request.json()
            platform = data.get("platform")
            platform_user_id = data.get("platform_user_id")

            if not platform or not platform_user_id:
                return web.json_response(
                    {
                        "success": False,
                        "error": "Missing required fields: platform, platform_user_id",
                    },
                    status=400,
                )

            # Remove linked account
            success = await self._remove_linked_account(
                user_id, platform, platform_user_id
            )
            if not success:
                return web.json_response(
                    {
                        "success": False,
                        "error": "Account not found or already unlinked",
                    },
                    status=404,
                )

            logger.info(
                f"Account unlinked successfully for user {user_id}, platform {platform}"
            )

            return web.json_response(
                {
                    "success": True,
                    "message": (
                        f"{platform.capitalize()} account unlinked successfully!"
                    ),
                    "platform": platform,
                    "platform_user_id": platform_user_id,
                    "unlinked_at": datetime.now(timezone.utc).isoformat(),
                }
            )

        except json.JSONDecodeError:
            return web.json_response(
                {"success": False, "error": "Invalid JSON in request body"}, status=400
            )
        except Exception as e:
            logger.error(f"Error in unlink_account: {e}")
            return web.json_response(
                {"success": False, "error": "Internal server error"}, status=500
            )

    async def get_linked_accounts(self, request: web.Request) -> web.Response:
        """GET /linked_accounts - Get all linked accounts."""
        try:
            # Authenticate user
            unified_auth = get_unified_auth()
            auth_result = await unified_auth.authenticate_request(
                headers=dict(request.headers),
                query_params=dict(request.rel_url.query),
                allow_master_key=False,
                master_key=None,
            )

            is_auth, user_id, _ = auth_result
            if not is_auth:
                return web.json_response(
                    {"success": False, "error": "Authentication required"}, status=401
                )

            # Get linked accounts
            accounts = await self._get_linked_accounts(user_id)

            logger.info(f"Retrieved {len(accounts)} linked accounts for user {user_id}")

            return web.json_response(
                {"success": True, "accounts": accounts, "total_count": len(accounts)}
            )

        except Exception as e:
            logger.error(f"Error in get_linked_accounts: {e}")
            return web.json_response(
                {"success": False, "error": "Internal server error"}, status=500
            )


# Global handler instance
account_linking_handler = AccountLinkingHandler()


# Handler functions for aiohttp routing
async def link_handler(_request: web.Request) -> web.Response:
    """POST /link - Request account linking."""
    return await account_linking_handler.request_link(_request)


async def verify_handler(_request: web.Request) -> web.Response:
    """POST /verify - Verify PIN code."""
    return await account_linking_handler.verify_link(_request)


async def unlink_handler(_request: web.Request) -> web.Response:
    """POST /unlink - Unlink account."""
    return await account_linking_handler.unlink_account(_request)


async def linked_accounts_handler(_request: web.Request) -> web.Response:
    """GET /linked_accounts - Get all linked accounts."""
    return await account_linking_handler.get_linked_accounts(_request)
