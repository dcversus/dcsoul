#!/usr/bin/env python3
"""
Unit tests for API Key Service - PRP-004 Unified Auth System

Tests the API key generation, validation, and management functionality
following TDD methodology: Red-Green-Refactor.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from src.core.models.api_key import ApiKey
from src.core.services.api_key_service import APIKeyService, get_api_key_service


class TestAPIKeyService:
    """Test suite for API Key Service functionality."""

    @pytest_asyncio.fixture
    async def api_key_service(self):
        """Create API key service instance for testing."""
        return APIKeyService()

    @pytest.fixture
    def sample_api_key(self):
        """Generate a sample API key for testing."""
        return ApiKey.generate_key()

    @pytest_asyncio.fixture
    async def mock_session(self):
        """Mock database session for testing."""
        session = AsyncMock()
        session.add = MagicMock()
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        session.execute = AsyncMock()
        session.scalar_one_or_none = AsyncMock()
        session.get = AsyncMock()
        return session

    async def test_generate_api_key_creates_valid_key(
        self, api_key_service, mock_session
    ):
        """Test that generate_api_key creates a valid API key."""
        # Arrange
        user_id = 12345
        name = "Test Key"
        description = "Test key for unit testing"

        # Mock the database operations
        mock_session.execute.return_value.scalar_one_or_none.return_value = None
        mock_session.refresh.return_value = MagicMock()
        mock_session.refresh.return_value.to_dict.return_value = {
            "id": 1,
            "name": name,
            "key_prefix": "dcmaid_12",
            "created_by": user_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            result = await api_key_service.generate_api_key(
                user_id=user_id, name=name, description=description
            )

        # Assert
        assert "api_key" in result
        assert "key_info" in result
        assert result["api_key"].startswith("dcmaid_")
        assert len(result["api_key"]) > 40  # Should be cryptographically secure
        assert result["key_info"]["name"] == name
        assert result["key_info"]["created_by"] == user_id

    async def test_generate_api_key_with_expiration(
        self, api_key_service, mock_session
    ):
        """Test that generate_api_key creates API key with custom expiration."""
        # Arrange
        user_id = 12345
        name = "Expiring Key"
        description = "Key with custom expiration"
        expires_in_days = 30

        # Mock the database operations
        mock_session.execute.return_value.scalar_one_or_none.return_value = None
        mock_session.refresh.return_value = MagicMock()
        mock_session.refresh.return_value.to_dict.return_value = {
            "id": 1,
            "name": name,
            "key_prefix": "dcmaid_12",
            "created_by": user_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            result = await api_key_service.generate_api_key(
                user_id=user_id,
                name=name,
                description=description,
                expires_in_days=expires_in_days,
            )

        # Assert
        assert "api_key" in result
        assert result["key_info"]["name"] == name
        assert result["key_info"]["created_by"] == user_id

    async def test_validate_api_key_with_event_type(
        self, api_key_service, mock_session, sample_api_key
    ):
        """Test that validate_api_key checks event type permissions."""
        # Arrange
        _ = ApiKey.hash_key(sample_api_key)
        mock_key_obj = MagicMock()
        mock_key_obj.key_prefix = sample_api_key[:8]
        mock_key_obj.is_active = True
        mock_key_obj.is_expired.return_value = False
        mock_key_obj.can_submit_event_type.return_value = True
        mock_key_obj.usage_count = 5
        mock_key_obj.last_used_at = datetime.now(timezone.utc)

        mock_session.execute.return_value.scalar_one_or_none.return_value = mock_key_obj
        mock_session.commit = AsyncMock()

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            is_valid, key_obj = await api_key_service.validate_api_key(
                sample_api_key, "test_event"
            )

        # Assert
        assert is_valid is True
        assert key_obj is not None

    async def test_validate_api_key_valid_key(
        self, api_key_service, mock_session, sample_api_key
    ):
        """Test that validate_api_key correctly validates a valid API key."""
        # Arrange
        _ = ApiKey.hash_key(sample_api_key)  # Key hash computed for completeness
        mock_key_obj = MagicMock()
        mock_key_obj.key_prefix = sample_api_key[:8]
        mock_key_obj.is_active = True
        mock_key_obj.is_expired.return_value = False
        mock_key_obj.usage_count = 5
        mock_key_obj.last_used_at = datetime.now(timezone.utc)

        mock_session.execute.return_value.scalar_one_or_none.return_value = mock_key_obj
        mock_session.commit = AsyncMock()

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            is_valid, key_obj = await api_key_service.validate_api_key(sample_api_key)

        # Assert
        assert is_valid is True
        assert key_obj is not None
        assert key_obj.key_prefix == sample_api_key[:8]
        mock_session.commit.assert_called_once()  # Usage tracking should be updated

    async def test_validate_api_key_invalid_key(self, api_key_service, mock_session):
        """Test that validate_api_key rejects invalid API keys."""
        # Arrange
        invalid_key = "invalid_key_123"
        mock_session.execute.return_value.scalar_one_or_none.return_value = None

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            is_valid, key_obj = await api_key_service.validate_api_key(invalid_key)

        # Assert
        assert is_valid is False
        assert key_obj is None

    async def test_validate_api_key_inactive_key(
        self, api_key_service, mock_session, sample_api_key
    ):
        """Test that validate_api_key rejects inactive API keys."""
        # Arrange
        _ = ApiKey.hash_key(sample_api_key)  # Key hash computed for completeness
        mock_key_obj = MagicMock()
        mock_key_obj.is_active = False  # Inactive key

        mock_session.execute.return_value.scalar_one_or_none.return_value = mock_key_obj

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            is_valid, key_obj = await api_key_service.validate_api_key(sample_api_key)

        # Assert
        assert is_valid is False
        assert key_obj is None

    async def test_validate_api_key_expired_key(
        self, api_key_service, mock_session, sample_api_key
    ):
        """Test that validate_api_key rejects expired API keys."""
        # Arrange
        _ = ApiKey.hash_key(sample_api_key)  # Key hash computed for completeness
        mock_key_obj = MagicMock()
        mock_key_obj.is_active = True
        mock_key_obj.is_expired.return_value = True  # Expired key

        mock_session.execute.return_value.scalar_one_or_none.return_value = mock_key_obj

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            is_valid, key_obj = await api_key_service.validate_api_key(sample_api_key)

        # Assert
        assert is_valid is False
        assert key_obj is None

    async def test_revoke_api_key_success(self, api_key_service, mock_session):
        """Test that revoke_api_key successfully revokes a key."""
        # Arrange
        key_id = 1
        user_id = 12345
        mock_key_obj = MagicMock()
        mock_key_obj.is_active = True

        mock_session.get.return_value = mock_key_obj
        mock_session.commit = AsyncMock()

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            result = await api_key_service.revoke_api_key(key_id, user_id)

        # Assert
        assert result is True
        assert mock_key_obj.is_active is False
        mock_session.commit.assert_called_once()

    async def test_revoke_api_key_not_found(self, api_key_service, mock_session):
        """Test that revoke_api_key returns False for non-existent key."""
        # Arrange
        key_id = 999
        user_id = 12345
        mock_session.get.return_value = None

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            result = await api_key_service.revoke_api_key(key_id, user_id)

        # Assert
        assert result is False
        mock_session.commit.assert_not_called()

    async def test_list_api_keys(self, api_key_service, mock_session):
        """Test that list_api_keys returns user's API keys."""
        # Arrange
        user_id = 12345
        mock_key1 = MagicMock()
        mock_key1.to_dict.return_value = {"id": 1, "name": "Key 1"}
        mock_key2 = MagicMock()
        mock_key2.to_dict.return_value = {"id": 2, "name": "Key 2"}

        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_key1, mock_key2]
        mock_session.execute.return_value = mock_result

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            result = await api_key_service.list_api_keys(user_id)

        # Assert
        assert len(result) == 2
        assert result[0]["id"] == 1
        assert result[1]["id"] == 2

    async def test_get_api_key_usage(self, api_key_service, mock_session):
        """Test that get_api_key_usage returns usage information."""
        # Arrange
        key_id = 1
        user_id = 12345
        mock_key_obj = MagicMock()
        mock_key_obj.id = key_id
        mock_key_obj.name = "Test Key"
        mock_key_obj.key_prefix = "dcmaid_12"
        mock_key_obj.usage_count = 42
        mock_key_obj.last_used_at = datetime.now(timezone.utc)
        mock_key_obj.created_by = user_id
        mock_key_obj.is_active = True
        mock_key_obj.expires_at = None

        mock_session.get.return_value = mock_key_obj

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            result = await api_key_service.get_api_key_usage(key_id, user_id)

        # Assert
        assert result is not None
        assert result["id"] == key_id
        assert result["name"] == "Test Key"
        assert result["usage_count"] == 42

    async def test_get_api_key_usage_unauthorized(self, api_key_service, mock_session):
        """Test that get_api_key_usage returns None for unauthorized user."""
        # Arrange
        key_id = 1
        user_id = 12345
        wrong_user_id = 67890
        mock_key_obj = MagicMock()
        mock_key_obj.created_by = wrong_user_id  # Different user created the key

        mock_session.get.return_value = mock_key_obj

        # Act
        with patch(
            "src.core.services.api_key_service.AsyncSessionLocal"
        ) as mock_session_local:
            mock_session_local.return_value.__aenter__.return_value = mock_session

            result = await api_key_service.get_api_key_usage(key_id, user_id)

        # Assert
        assert result is None

    def test_get_api_key_service_singleton(self):
        """Test that get_api_key_service returns the same instance."""
        # Act
        service1 = get_api_key_service()
        service2 = get_api_key_service()

        # Assert
        assert service1 is service2
        assert isinstance(service1, APIKeyService)

    def test_api_key_service_initialization(self, api_key_service):
        """Test that API key service initializes with correct defaults."""
        # Assert
        assert api_key_service.key_length == 32
        assert api_key_service.default_expiration_days == 365
        assert api_key_service.rate_limit_per_hour == 1000
        assert api_key_service.key_prefix == "dcmaid_"


class TestAPIKeyModel:
    """Test suite for API Key Model functionality."""

    def test_generate_key_creates_valid_key(self):
        """Test that generate_key creates a properly formatted key."""
        # Act
        api_key = ApiKey.generate_key()

        # Assert
        assert api_key.startswith("dcmaid_")
        assert len(api_key) > 40  # Should be cryptographically secure
        # Check that it has the right format with prefix and random part
        # token_urlsafe can contain underscores, so we just check it starts with prefix
        assert "_" in api_key  # Should have at least one underscore separating prefix

    def test_hash_key_consistent_hashing(self):
        """Test that hash_key produces consistent hashes."""
        # Arrange
        api_key = "dcmaid_test123456789"

        # Act
        hash1 = ApiKey.hash_key(api_key)
        hash2 = ApiKey.hash_key(api_key)

        # Assert
        assert hash1 == hash2
        assert len(hash1) == 64  # SHA-256 hex length
        assert hash1.isalnum()  # Should be alphanumeric

    def test_verify_key_correct_key(self):
        """Test that verify_key correctly validates the right key."""
        # Arrange
        api_key = "dcmaid_test123456789"
        key_hash = ApiKey.hash_key(api_key)

        api_key_obj = ApiKey()
        api_key_obj.key_hash = key_hash

        # Act
        result = api_key_obj.verify_key(api_key)

        # Assert
        assert result is True

    def test_verify_key_wrong_key(self):
        """Test that verify_key rejects wrong keys."""
        # Arrange
        api_key = "dcmaid_test123456789"
        wrong_key = "dcmaid_wrong987654321"
        key_hash = ApiKey.hash_key(api_key)

        api_key_obj = ApiKey()
        api_key_obj.key_hash = key_hash

        # Act
        result = api_key_obj.verify_key(wrong_key)

        # Assert
        assert result is False

    def test_is_expired_not_expired(self):
        """Test that is_expired returns False for non-expired keys."""
        # Arrange
        api_key_obj = ApiKey()
        api_key_obj.expires_at = None  # No expiration

        # Act
        result = api_key_obj.is_expired()

        # Assert
        assert result is False

    def test_is_expired_future_expiration(self):
        """Test that is_expired returns False for keys with future expiration."""
        # Arrange
        future_time = datetime.now(timezone.utc) + timedelta(days=30)
        api_key_obj = ApiKey()
        api_key_obj.expires_at = future_time

        # Act
        result = api_key_obj.is_expired()

        # Assert
        assert result is False

    def test_is_expired_past_expiration(self):
        """Test that is_expired returns True for expired keys."""
        # Arrange
        past_time = datetime.now(timezone.utc) - timedelta(days=1)
        api_key_obj = ApiKey()
        api_key_obj.expires_at = past_time

        # Act
        result = api_key_obj.is_expired()

        # Assert
        assert result is True

    def test_can_submit_event_type_no_restrictions(self):
        """Test that can_submit_event_type allows all types when no restrictions."""
        # Arrange
        api_key_obj = ApiKey()
        api_key_obj.allowed_event_types = None

        # Act & Assert
        assert api_key_obj.can_submit_event_type("any_event") is True
        assert api_key_obj.can_submit_event_type("test_event") is True

    def test_can_submit_event_type_with_restrictions(self):
        """Test that can_submit_event_type respects allowed types."""
        # Arrange
        api_key_obj = ApiKey()
        api_key_obj.allowed_event_types = "event1,event2,event3"

        # Act & Assert
        assert api_key_obj.can_submit_event_type("event1") is True
        assert api_key_obj.can_submit_event_type("event2") is True
        assert api_key_obj.can_submit_event_type("event4") is False

    def test_to_dict_includes_all_fields(self):
        """Test that to_dict includes all expected fields."""
        # Arrange
        api_key_obj = ApiKey()
        api_key_obj.id = 1
        api_key_obj.name = "Test Key"
        api_key_obj.key_prefix = "dcmaid_12"
        api_key_obj.key_hash = "hashed_key"
        api_key_obj.usage_count = 5
        api_key_obj.last_used_at = datetime.now(timezone.utc)
        api_key_obj.created_by = 12345
        api_key_obj.created_at = datetime.now(timezone.utc)
        api_key_obj.updated_at = datetime.now(timezone.utc)
        api_key_obj.is_active = True
        api_key_obj.expires_at = None
        api_key_obj.description = "Test description"
        api_key_obj.rate_limit_per_minute = 60
        api_key_obj.rate_limit_per_hour = 1000
        api_key_obj.allowed_event_types = "event1,event2"

        # Act
        result = api_key_obj.to_dict()

        # Assert
        assert result["id"] == 1
        assert result["name"] == "Test Key"
        assert result["key_prefix"] == "dcmaid_12"
        assert "key_hash" not in result  # Should not include hash by default
        assert result["usage_count"] == 5
        assert result["created_by"] == 12345
        assert result["is_active"] is True

    def test_to_dict_include_hash_true(self):
        """Test that to_dict includes hash when include_hash is True."""
        # Arrange
        api_key_obj = ApiKey()
        api_key_obj.key_hash = "hashed_key"

        # Act
        result = api_key_obj.to_dict(include_hash=True)

        # Assert
        assert result["key_hash"] == "hashed_key"

    def test_api_key_model_default_values(self):
        """Test that ApiKey model has correct default values."""
        # Arrange
        api_key_obj = ApiKey()

        # Act & Assert
        assert api_key_obj.usage_count == 0
        assert api_key_obj.rate_limit_per_minute == 60
        assert api_key_obj.rate_limit_per_hour == 1000
        assert api_key_obj.is_active is True
