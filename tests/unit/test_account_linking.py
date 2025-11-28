"""
Unit tests for Account Linking Handler

Tests the PIN-based account linking system with Redis storage,
including request generation, verification, and account management.
"""

import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp.test_utils import make_mocked_request

from src.api.handlers.account_linking import (
    AccountLinkingHandler,
    link_handler,
    linked_accounts_handler,
    unlink_handler,
    verify_handler,
)


class TestAccountLinkingHandler:
    """Test cases for AccountLinkingHandler class."""

    @pytest.fixture
    def mock_redis_client(self):
        """Create a mock Redis client."""
        mock_redis = AsyncMock()
        mock_redis.set_json.return_value = True
        mock_redis.get_json.return_value = None
        mock_redis.delete.return_value = True
        mock_redis.exists.return_value = False
        return mock_redis

    @pytest.fixture
    def handler(self, mock_redis_client):
        """Create AccountLinkingHandler instance with mocked dependencies."""
        with patch(
            "src.api.handlers.account_linking.get_redis_client",
            return_value=mock_redis_client,
        ):
            return AccountLinkingHandler()

    @pytest.fixture
    def mock_request(self):
        """Create a mock aiohttp request."""
        return make_mocked_request("POST", "/test")

    @pytest.fixture
    def sample_user_data(self):
        """Sample user authentication data."""
        return {"authenticated": True, "user_id": 12345, "is_admin": False}

    def test_generate_secure_pin(self, handler):
        """Test PIN generation creates valid 6-digit codes."""
        pin = handler._generate_secure_pin()

        assert isinstance(pin, str)
        assert len(pin) == 6
        assert pin.isdigit()

        # Test multiple generations produce different pins
        pins = {handler._generate_secure_pin() for _ in range(100)}
        assert len(pins) > 90  # Should be highly unique

    def test_get_pin_key(self, handler):
        """Test Redis key generation for PIN storage."""
        key = handler._get_pin_key(12345, "discord")
        expected = "account_linking_pin:12345:discord"
        assert key == expected

    def test_get_linked_accounts_key(self, handler):
        """Test Redis key generation for linked accounts storage."""
        key = handler._get_linked_accounts_key(12345)
        expected = "linked_accounts:12345"
        assert key == expected

    @pytest.mark.asyncio
    async def test_store_pin_success(self, handler, mock_redis_client):
        """Test successful PIN storage in Redis."""
        user_id = 12345
        platform = "discord"
        pin = "123456"
        platform_user_id = "67890"

        result = await handler._store_pin(user_id, platform, pin, platform_user_id)

        assert result is True
        mock_redis_client.set_json.assert_called_once()

        # Verify the stored data structure
        call_args = mock_redis_client.set_json.call_args
        stored_key = call_args[0][0]
        stored_data = call_args[0][1]
        expire_time = call_args[1]["expire"]

        assert stored_key == "account_linking_pin:12345:discord"
        assert stored_data["pin"] == pin
        assert stored_data["platform_user_id"] == platform_user_id
        assert stored_data["platform"] == platform
        assert stored_data["user_id"] == user_id
        assert "created_at" in stored_data
        assert expire_time == 5 * 60  # 5 minutes in seconds

    @pytest.mark.asyncio
    async def test_store_pin_failure(self, handler, mock_redis_client):
        """Test PIN storage failure handling."""
        mock_redis_client.set_json.return_value = False

        result = await handler._store_pin(12345, "discord", "123456", "67890")

        assert result is False

    @pytest.mark.asyncio
    async def test_verify_pin_success(self, handler, mock_redis_client):
        """Test successful PIN verification."""
        user_id = 12345
        platform = "discord"
        pin = "123456"
        platform_user_id = "67890"

        pin_data = {
            "pin": pin,
            "platform_user_id": platform_user_id,
            "platform": platform,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        mock_redis_client.get_json.return_value = pin_data

        result = await handler._verify_pin(user_id, platform, pin)

        assert result is not None
        assert result["pin"] == pin
        assert result["platform_user_id"] == platform_user_id
        assert result["platform"] == platform

    @pytest.mark.asyncio
    async def test_verify_pin_not_found(self, handler, mock_redis_client):
        """Test PIN verification when PIN doesn't exist."""
        mock_redis_client.get_json.return_value = None

        result = await handler._verify_pin(12345, "discord", "123456")

        assert result is None

    @pytest.mark.asyncio
    async def test_verify_pin_invalid(self, handler, mock_redis_client):
        """Test PIN verification with incorrect PIN."""
        pin_data = {
            "pin": "654321",  # Different PIN
            "platform_user_id": "67890",
            "platform": "discord",
            "user_id": 12345,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        mock_redis_client.get_json.return_value = pin_data

        result = await handler._verify_pin(12345, "discord", "123456")

        assert result is None

    @pytest.mark.asyncio
    async def test_get_linked_accounts_empty(self, handler, mock_redis_client):
        """Test getting linked accounts when none exist."""
        mock_redis_client.get_json.return_value = None

        result = await handler._get_linked_accounts(12345)

        assert result == []

    @pytest.mark.asyncio
    async def test_get_linked_accounts_with_data(self, handler, mock_redis_client):
        """Test getting linked accounts with existing data."""
        accounts = [
            {
                "platform": "discord",
                "platform_user_id": "67890",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            },
            {
                "platform": "github",
                "platform_user_id": "username",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            },
        ]

        mock_redis_client.get_json.return_value = accounts

        result = await handler._get_linked_accounts(12345)

        assert result == accounts
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_add_linked_account_new(self, handler, mock_redis_client):
        """Test adding a new linked account."""
        mock_redis_client.get_json.return_value = []  # No existing accounts
        mock_redis_client.set_json.return_value = True

        account_data = {"platform": "discord", "platform_user_id": "67890"}

        result = await handler._add_linked_account(12345, account_data)

        assert result is True

        # Verify the call arguments
        call_args = mock_redis_client.set_json.call_args
        stored_accounts = call_args[0][1]

        assert len(stored_accounts) == 1
        assert stored_accounts[0]["platform"] == "discord"
        assert stored_accounts[0]["platform_user_id"] == "67890"
        assert "linked_at" in stored_accounts[0]
        assert stored_accounts[0]["status"] == "active"

    @pytest.mark.asyncio
    async def test_add_linked_account_duplicate(self, handler, mock_redis_client):
        """Test adding a duplicate linked account."""
        existing_accounts = [
            {
                "platform": "discord",
                "platform_user_id": "67890",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            }
        ]

        mock_redis_client.get_json.return_value = existing_accounts

        account_data = {"platform": "discord", "platform_user_id": "67890"}

        result = await handler._add_linked_account(12345, account_data)

        assert result is False

    @pytest.mark.asyncio
    async def test_remove_linked_account_success(self, handler, mock_redis_client):
        """Test successful removal of linked account."""
        existing_accounts = [
            {
                "platform": "discord",
                "platform_user_id": "67890",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            },
            {
                "platform": "github",
                "platform_user_id": "username",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            },
        ]

        mock_redis_client.get_json.return_value = existing_accounts
        mock_redis_client.set_json.return_value = True

        result = await handler._remove_linked_account(12345, "discord", "67890")

        assert result is True

        # Verify the remaining accounts
        call_args = mock_redis_client.set_json.call_args
        stored_accounts = call_args[0][1]

        assert len(stored_accounts) == 1
        assert stored_accounts[0]["platform"] == "github"

    @pytest.mark.asyncio
    async def test_remove_linked_account_not_found(self, handler, mock_redis_client):
        """Test removal of non-existent linked account."""
        existing_accounts = [
            {
                "platform": "github",
                "platform_user_id": "username",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            }
        ]

        mock_redis_client.get_json.return_value = existing_accounts

        result = await handler._remove_linked_account(12345, "discord", "67890")

        assert result is False

    @pytest.mark.asyncio
    async def test_request_link_success(self, handler, mock_request, sample_user_data):
        """Test successful account linking request."""
        # Setup request body
        request_data = {"platform": "discord", "platform_user_id": "67890"}
        mock_request.json = AsyncMock(return_value=request_data)

        # Mock authentication
        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value=sample_user_data,
        ):
            response = await handler.request_link(mock_request)

        assert response.status == 200

        response_data = await response.json()
        assert response_data["success"] is True
        assert "pin" in response_data
        assert response_data["platform"] == "discord"
        assert response_data["platform_user_id"] == "67890"
        assert response_data["expires_in_minutes"] == 5
        assert len(response_data["pin"]) == 6
        assert response_data["pin"].isdigit()

    @pytest.mark.asyncio
    async def test_request_link_unauthorized(self, handler, mock_request):
        """Test account linking request without authentication."""
        mock_request.json = AsyncMock(
            return_value={"platform": "discord", "platform_user_id": "67890"}
        )

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value={"authenticated": False},
        ):
            response = await handler.request_link(mock_request)

        assert response.status == 401

        response_data = await response.json()
        assert response_data["success"] is False
        assert "Authentication required" in response_data["error"]

    @pytest.mark.asyncio
    async def test_request_link_invalid_platform(
        self, handler, mock_request, sample_user_data
    ):
        """Test account linking request with invalid platform."""
        request_data = {"platform": "invalid_platform", "platform_user_id": "67890"}
        mock_request.json = AsyncMock(return_value=request_data)

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value=sample_user_data,
        ):
            response = await handler.request_link(mock_request)

        assert response.status == 400

        response_data = await response.json()
        assert response_data["success"] is False
        assert "Platform must be one of" in response_data["error"]

    @pytest.mark.asyncio
    async def test_request_link_missing_fields(
        self, handler, mock_request, sample_user_data
    ):
        """Test account linking request with missing required fields."""
        request_data = {"platform": "discord"}  # Missing platform_user_id
        mock_request.json = AsyncMock(return_value=request_data)

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value=sample_user_data,
        ):
            response = await handler.request_link(mock_request)

        assert response.status == 400

        response_data = await response.json()
        assert response_data["success"] is False
        assert "Missing required fields" in response_data["error"]

    @pytest.mark.asyncio
    async def test_verify_link_success(
        self, handler, mock_request, sample_user_data, mock_redis_client
    ):
        """Test successful PIN verification."""
        # Setup PIN data
        pin_data = {
            "pin": "123456",
            "platform_user_id": "67890",
            "platform": "discord",
            "user_id": 12345,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        mock_redis_client.get_json.return_value = pin_data
        mock_redis_client.set_json.return_value = True

        request_data = {"platform": "discord", "pin": "123456"}
        mock_request.json = AsyncMock(return_value=request_data)

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value=sample_user_data,
        ):
            response = await handler.verify_link(mock_request)

        assert response.status == 200

        response_data = await response.json()
        assert response_data["success"] is True
        assert response_data["platform"] == "discord"
        assert response_data["platform_user_id"] == "67890"
        assert "linked_at" in response_data

    @pytest.mark.asyncio
    async def test_verify_link_invalid_pin(
        self, handler, mock_request, sample_user_data, mock_redis_client
    ):
        """Test PIN verification with invalid PIN."""
        mock_redis_client.get_json.return_value = None

        request_data = {"platform": "discord", "pin": "123456"}
        mock_request.json = AsyncMock(return_value=request_data)

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value=sample_user_data,
        ):
            response = await handler.verify_link(mock_request)

        assert response.status == 400

        response_data = await response.json()
        assert response_data["success"] is False
        assert "Invalid or expired PIN" in response_data["error"]

    @pytest.mark.asyncio
    async def test_unlink_account_success(
        self, handler, mock_request, sample_user_data, mock_redis_client
    ):
        """Test successful account unlinking."""
        # Setup existing accounts
        existing_accounts = [
            {
                "platform": "discord",
                "platform_user_id": "67890",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            }
        ]

        mock_redis_client.get_json.return_value = existing_accounts
        mock_redis_client.set_json.return_value = True

        request_data = {"platform": "discord", "platform_user_id": "67890"}
        mock_request.json = AsyncMock(return_value=request_data)

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value=sample_user_data,
        ):
            response = await handler.unlink_account(mock_request)

        assert response.status == 200

        response_data = await response.json()
        assert response_data["success"] is True
        assert response_data["platform"] == "discord"
        assert response_data["platform_user_id"] == "67890"
        assert "unlinked_at" in response_data

    @pytest.mark.asyncio
    async def test_get_linked_accounts_success(
        self, handler, mock_request, sample_user_data, mock_redis_client
    ):
        """Test successful retrieval of linked accounts."""
        # Setup existing accounts
        existing_accounts = [
            {
                "platform": "discord",
                "platform_user_id": "67890",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            },
            {
                "platform": "github",
                "platform_user_id": "username",
                "linked_at": datetime.now(timezone.utc).isoformat(),
                "status": "active",
            },
        ]

        mock_redis_client.get_json.return_value = existing_accounts

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value=sample_user_data,
        ):
            response = await handler.get_linked_accounts(mock_request)

        assert response.status == 200

        response_data = await response.json()
        assert response_data["success"] is True
        assert response_data["total_count"] == 2
        assert len(response_data["accounts"]) == 2


class TestAccountLinkingHandlers:
    """Test cases for account linking handler functions."""

    @pytest.fixture
    def mock_request(self):
        """Create a mock aiohttp request."""
        return make_mocked_request("POST", "/test")

    @pytest.mark.asyncio
    async def test_link_handler_integration(self, mock_request):
        """Test link_handler function integration."""
        mock_request.json = AsyncMock(
            return_value={"platform": "discord", "platform_user_id": "67890"}
        )

        with (
            patch(
                "src.api.handlers.account_linking.get_unified_auth",
                return_value={"authenticated": True, "user_id": 12345},
            ),
            patch(
                "src.api.handlers.account_linking.get_redis_client"
            ) as mock_get_redis,
        ):
            mock_redis = AsyncMock()
            mock_redis.set_json.return_value = True
            mock_get_redis.return_value = mock_redis

            response = await link_handler(mock_request)

        assert response.status == 200

    @pytest.mark.asyncio
    async def test_verify_handler_integration(self, mock_request):
        """Test verify_handler function integration."""
        mock_request.json = AsyncMock(
            return_value={"platform": "discord", "pin": "123456"}
        )

        with (
            patch(
                "src.api.handlers.account_linking.get_unified_auth",
                return_value={"authenticated": True, "user_id": 12345},
            ),
            patch(
                "src.api.handlers.account_linking.get_redis_client"
            ) as mock_get_redis,
        ):
            mock_redis = AsyncMock()
            mock_redis.get_json.return_value = None  # PIN not found
            mock_get_redis.return_value = mock_redis

            response = await verify_handler(mock_request)

        assert response.status == 400  # PIN not found

    @pytest.mark.asyncio
    async def test_unlink_handler_integration(self, mock_request):
        """Test unlink_handler function integration."""
        mock_request.json = AsyncMock(
            return_value={"platform": "discord", "platform_user_id": "67890"}
        )

        with (
            patch(
                "src.api.handlers.account_linking.get_unified_auth",
                return_value={"authenticated": True, "user_id": 12345},
            ),
            patch(
                "src.api.handlers.account_linking.get_redis_client"
            ) as mock_get_redis,
        ):
            mock_redis = AsyncMock()
            mock_redis.get_json.return_value = []  # No linked accounts
            mock_get_redis.return_value = mock_redis

            response = await unlink_handler(mock_request)

        assert response.status == 404  # Account not found

    @pytest.mark.asyncio
    async def test_linked_accounts_handler_integration(self, mock_request):
        """Test linked_accounts_handler function integration."""
        with (
            patch(
                "src.api.handlers.account_linking.get_unified_auth",
                return_value={"authenticated": True, "user_id": 12345},
            ),
            patch(
                "src.api.handlers.account_linking.get_redis_client"
            ) as mock_get_redis,
        ):
            mock_redis = AsyncMock()
            mock_redis.get_json.return_value = []  # No linked accounts
            mock_get_redis.return_value = mock_redis

            response = await linked_accounts_handler(mock_request)

        assert response.status == 200

        response_data = await response.json()
        assert response_data["success"] is True
        assert response_data["total_count"] == 0
        assert response_data["accounts"] == []


class TestAccountLinkingEdgeCases:
    """Test edge cases and error conditions."""

    @pytest.fixture
    def handler(self):
        """Create AccountLinkingHandler instance."""
        with patch(
            "src.api.handlers.account_linking.get_redis_client"
        ) as mock_get_redis:
            mock_redis = AsyncMock()
            mock_get_redis.return_value = mock_redis
            return AccountLinkingHandler()

    @pytest.mark.asyncio
    async def test_json_decode_error(self, handler):
        """Test handling of invalid JSON in request body."""
        mock_request = make_mocked_request("POST", "/test")
        mock_request.json = AsyncMock(
            side_effect=json.JSONDecodeError("Invalid JSON", "", 0)
        )

        with patch(
            "src.api.handlers.account_linking.get_unified_auth",
            return_value={"authenticated": True, "user_id": 12345},
        ):
            response = await handler.request_link(mock_request)

        assert response.status == 400

        response_data = await response.json()
        assert response_data["success"] is False
        assert "Invalid JSON" in response_data["error"]

    @pytest.mark.asyncio
    async def test_redis_exception_handling(self, handler):
        """Test handling of Redis exceptions."""
        mock_request = make_mocked_request("POST", "/test")
        mock_request.json = AsyncMock(
            return_value={"platform": "discord", "platform_user_id": "67890"}
        )

        with (
            patch(
                "src.api.handlers.account_linking.get_unified_auth",
                return_value={"authenticated": True, "user_id": 12345},
            ),
            patch(
                "src.api.handlers.account_linking.get_redis_client"
            ) as mock_get_redis,
        ):
            mock_redis = AsyncMock()
            mock_redis.set_json.side_effect = Exception("Redis connection failed")
            mock_get_redis.return_value = mock_redis

            response = await handler.request_link(mock_request)

        assert response.status == 500

        response_data = await response.json()
        assert response_data["success"] is False
        assert "Internal server error" in response_data["error"]

    @pytest.mark.asyncio
    async def test_concurrent_pin_generation(self, handler):
        """Test that concurrent PIN generation produces unique values."""
        import asyncio

        pins = await asyncio.gather(
            *[handler._generate_secure_pin() for _ in range(100)]
        )

        # All pins should be 6 digits
        assert all(len(pin) == 6 and pin.isdigit() for pin in pins)

        # Should have high uniqueness (allowing for some collisions)
        unique_pins = set(pins)
        assert len(unique_pins) > 95
