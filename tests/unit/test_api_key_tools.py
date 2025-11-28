"""Unit tests for API Key Tool.

Tests the APIKeyTool class functionality including:
- API key creation with validation
- Role-based access control for listing keys
- Key deactivation with authorization
- Usage monitoring and statistics
- Error handling and edge cases
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.api_key import ApiKey
from src.core.services.api_key_service import APIKeyService
from src.core.tools.api_key_tools import APIKeyTool
from src.core.types.shared_types import UserID


class TestAPIKeyTool:
    """Test suite for APIKeyTool class."""

    @pytest.fixture
    def mock_session(self) -> AsyncMock:
        """Create a mock async session."""
        session = AsyncMock(spec=AsyncSession)
        session.execute = AsyncMock()
        session.get = AsyncMock()
        session.commit = AsyncMock()
        return session

    @pytest.fixture
    def mock_api_key_service(self) -> AsyncMock:
        """Create a mock API key service."""
        return AsyncMock(spec=APIKeyService)

    @pytest.fixture
    def api_key_tool_admin(self, mock_session: AsyncSession) -> APIKeyTool:
        """Create APIKeyTool instance with admin privileges."""
        with patch(
            "src.core.tools.api_key_tools.get_api_key_service"
        ) as mock_get_service:
            mock_service = AsyncMock()
            mock_get_service.return_value = mock_service
            return APIKeyTool(session=mock_session, user_id=UserID(1), is_admin=True)

    @pytest.fixture
    def api_key_tool_user(self, mock_session: AsyncSession) -> APIKeyTool:
        """Create APIKeyTool instance for regular user."""
        with patch(
            "src.core.tools.api_key_tools.get_api_key_service"
        ) as mock_get_service:
            mock_service = AsyncMock()
            mock_get_service.return_value = mock_service
            return APIKeyTool(session=mock_session, user_id=UserID(2), is_admin=False)

    @pytest.fixture
    def sample_api_key(self) -> ApiKey:
        """Create a sample API key for testing."""
        key = ApiKey(
            name="Test Key",
            key_hash="test_hash_123456789012345678901234567890123456789012345678901234567890",
            key_prefix="dcmaid_a1",
            created_by=UserID(1),
            description="Test key for unit tests",
        )
        key.id = 1
        key.usage_count = 5
        key.is_active = True
        key.created_at = datetime.now(timezone.utc) - timedelta(days=10)
        key.last_used_at = datetime.now(timezone.utc) - timedelta(hours=1)
        return key

    @pytest.mark.asyncio
    async def test_create_api_key_success(
        self, api_key_tool_admin: APIKeyTool, mock_api_key_service: AsyncMock
    ) -> None:
        """Test successful API key creation."""
        # Arrange
        name = "Production API Key"
        expected_result = {
            "api_key": "dcmaid_test12345678901234567890123456789012345678901234567890",
            "key_info": {
                "id": 1,
                "name": name,
                "key_prefix": "dcmaid_a1",
                "is_active": True,
            },
        }
        mock_api_key_service.generate_api_key.return_value = expected_result

        with patch(
            "src.core.tools.api_key_tools.get_api_key_service",
            return_value=mock_api_key_service,
        ):
            # Act
            result = await api_key_tool_admin.create_api_key(name)

            # Assert
            assert result["success"] is True
            assert "api_key" in result["data"]
            assert result["data"]["key_info"]["name"] == name
            assert "Successfully created API key" in result["message"]
            mock_api_key_service.generate_api_key.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_api_key_empty_name(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test API key creation with empty name."""
        # Act
        result = await api_key_tool_admin.create_api_key("")

        # Assert
        assert result["success"] is False
        assert "cannot be empty" in result["error"]
        assert "Failed to create API key" in result["message"]

    @pytest.mark.asyncio
    async def test_create_api_key_long_name(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test API key creation with name exceeding limit."""
        # Act
        long_name = "x" * 101
        result = await api_key_tool_admin.create_api_key(long_name)

        # Assert
        assert result["success"] is False
        assert "cannot exceed 100 characters" in result["error"]

    @pytest.mark.asyncio
    async def test_create_api_key_whitespace_name(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test API key creation with whitespace-only name."""
        # Act
        result = await api_key_tool_admin.create_api_key("   ")

        # Assert
        assert result["success"] is False
        assert "cannot be empty" in result["error"]

    @pytest.mark.asyncio
    async def test_list_api_keys_admin_view(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test listing API keys as admin (can see all keys)."""
        # Arrange
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [sample_api_key]
        api_key_tool_admin.session.execute.return_value = mock_result

        # Act
        result = await api_key_tool_admin.list_api_keys()

        # Assert
        assert result["success"] is True
        assert result["data"]["count"] == 1
        assert result["data"]["is_admin_view"] is True
        assert "admin view" in result["message"]
        assert len(result["data"]["api_keys"]) == 1

    @pytest.mark.asyncio
    async def test_list_api_keys_user_view(
        self, api_key_tool_user: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test listing API keys as regular user (only own keys)."""
        # Arrange
        sample_api_key.created_by = UserID(2)  # Same as user ID
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = [sample_api_key]
        api_key_tool_user.session.execute.return_value = mock_result

        # Act
        result = await api_key_tool_user.list_api_keys()

        # Assert
        assert result["success"] is True
        assert result["data"]["count"] == 1
        assert result["data"]["is_admin_view"] is False
        assert f"user {api_key_tool_user.user_id}" in result["message"]

    @pytest.mark.asyncio
    async def test_list_api_keys_empty_result(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test listing API keys when no keys exist."""
        # Arrange
        mock_result = AsyncMock()
        mock_result.scalars.return_value.all.return_value = []
        api_key_tool_admin.session.execute.return_value = mock_result

        # Act
        result = await api_key_tool_admin.list_api_keys()

        # Assert
        assert result["success"] is True
        assert result["data"]["count"] == 0
        assert len(result["data"]["api_keys"]) == 0

    @pytest.mark.asyncio
    async def test_deactivate_api_key_success_admin(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test successful API key deactivation by admin."""
        # Arrange
        sample_api_key.is_active = True
        api_key_tool_admin.session.get.return_value = sample_api_key

        # Act
        result = await api_key_tool_admin.deactivate_api_key(1)

        # Assert
        assert result["success"] is True
        assert result["data"]["key_id"] == 1
        assert result["data"]["key_name"] == "Test Key"
        assert "Successfully deactivated" in result["message"]
        assert sample_api_key.is_active is False

    @pytest.mark.asyncio
    async def test_deactivate_api_key_success_owner(
        self, api_key_tool_user: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test successful API key deactivation by key owner."""
        # Arrange
        sample_api_key.created_by = UserID(2)  # Same as user ID
        sample_api_key.is_active = True
        api_key_tool_user.session.get.return_value = sample_api_key

        # Act
        result = await api_key_tool_user.deactivate_api_key(1)

        # Assert
        assert result["success"] is True
        assert sample_api_key.is_active is False

    @pytest.mark.asyncio
    async def test_deactivate_api_key_not_found(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test deactivating non-existent API key."""
        # Arrange
        api_key_tool_admin.session.get.return_value = None

        # Act
        result = await api_key_tool_admin.deactivate_api_key(999)

        # Assert
        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_deactivate_api_key_unauthorized(
        self, api_key_tool_user: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test unauthorized API key deactivation attempt."""
        # Arrange
        sample_api_key.created_by = UserID(1)  # Different from user ID (2)
        api_key_tool_user.session.get.return_value = sample_api_key

        # Act
        result = await api_key_tool_user.deactivate_api_key(1)

        # Assert
        assert result["success"] is False
        assert "don't have permission" in result["error"]

    @pytest.mark.asyncio
    async def test_deactivate_api_key_already_inactive(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test deactivating already inactive API key."""
        # Arrange
        sample_api_key.is_active = False
        api_key_tool_admin.session.get.return_value = sample_api_key

        # Act
        result = await api_key_tool_admin.deactivate_api_key(1)

        # Assert
        assert result["success"] is False
        assert "already inactive" in result["error"]

    @pytest.mark.asyncio
    async def test_deactivate_api_key_invalid_id(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test deactivating API key with invalid ID."""
        # Act
        result = await api_key_tool_admin.deactivate_api_key(0)

        # Assert
        assert result["success"] is False
        assert "Invalid API key ID" in result["error"]

    @pytest.mark.asyncio
    async def test_check_api_key_usage_success_admin(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test checking API key usage as admin."""
        # Arrange
        api_key_tool_admin.session.get.return_value = sample_api_key

        # Act
        result = await api_key_tool_admin.check_api_key_usage(1)

        # Assert
        assert result["success"] is True
        assert result["data"]["id"] == 1
        assert result["data"]["name"] == "Test Key"
        assert result["data"]["usage_count"] == 5
        assert "days_since_creation" in result["data"]
        assert "average_daily_usage" in result["data"]
        assert "usage_status" in result["data"]

    @pytest.mark.asyncio
    async def test_check_api_key_usage_success_owner(
        self, api_key_tool_user: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test checking API key usage as key owner."""
        # Arrange
        sample_api_key.created_by = UserID(2)  # Same as user ID
        api_key_tool_user.session.get.return_value = sample_api_key

        # Act
        result = await api_key_tool_user.check_api_key_usage(1)

        # Assert
        assert result["success"] is True
        assert result["data"]["id"] == 1

    @pytest.mark.asyncio
    async def test_check_api_key_usage_unauthorized(
        self, api_key_tool_user: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test unauthorized API key usage check."""
        # Arrange
        sample_api_key.created_by = UserID(1)  # Different from user ID (2)
        api_key_tool_user.session.get.return_value = sample_api_key

        # Act
        result = await api_key_tool_user.check_api_key_usage(1)

        # Assert
        assert result["success"] is False
        assert "don't have permission" in result["error"]

    @pytest.mark.asyncio
    async def test_check_api_key_usage_not_found(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test checking usage for non-existent API key."""
        # Arrange
        api_key_tool_admin.session.get.return_value = None

        # Act
        result = await api_key_tool_admin.check_api_key_usage(999)

        # Assert
        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_get_key_statistics_success(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test getting key statistics successfully."""
        # Arrange
        expected_stats = {
            "total_keys": 5,
            "active_keys": 3,
            "inactive_keys": 2,
            "total_usage": 150,
        }
        with patch(
            "src.core.tools.api_key_tools.get_api_key_service"
        ) as mock_get_service:
            mock_service = AsyncMock()
            mock_service.get_key_stats.return_value = expected_stats
            mock_get_service.return_value = mock_service

            # Act
            result = await api_key_tool_admin.get_key_statistics()

            # Assert
            assert result["success"] is True
            assert result["data"]["total_keys"] == 5
            assert result["data"]["is_admin"] is True
            assert "generated_at" in result["data"]

    def test_get_usage_status_inactive(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test usage status for inactive key."""
        # Arrange
        sample_api_key.is_active = False

        # Act
        status = api_key_tool_admin._get_usage_status(sample_api_key)

        # Assert
        assert status == "inactive"

    def test_get_usage_status_expired(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test usage status for expired key."""
        # Arrange
        sample_api_key.expires_at = datetime.now(timezone.utc) - timedelta(days=1)

        # Act
        status = api_key_tool_admin._get_usage_status(sample_api_key)

        # Assert
        assert status == "expired"

    def test_get_usage_status_new(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test usage status for newly created key."""
        # Arrange
        sample_api_key.created_at = datetime.now(timezone.utc)
        sample_api_key.usage_count = 0

        # Act
        status = api_key_tool_admin._get_usage_status(sample_api_key)

        # Assert
        assert status == "new"

    def test_get_usage_status_heavy(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test usage status for heavily used key."""
        # Arrange
        sample_api_key.created_at = datetime.now(timezone.utc) - timedelta(days=1)
        sample_api_key.usage_count = 50  # 50/day average

        # Act
        status = api_key_tool_admin._get_usage_status(sample_api_key)

        # Assert
        assert status == "heavy"

    def test_get_usage_status_moderate(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test usage status for moderately used key."""
        # Arrange
        sample_api_key.created_at = datetime.now(timezone.utc) - timedelta(days=10)
        sample_api_key.usage_count = 20  # 2/day average

        # Act
        status = api_key_tool_admin._get_usage_status(sample_api_key)

        # Assert
        assert status == "moderate"

    def test_get_usage_status_light(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test usage status for lightly used key."""
        # Arrange
        sample_api_key.created_at = datetime.now(timezone.utc) - timedelta(days=10)
        sample_api_key.usage_count = 5  # 0.5/day average

        # Act
        status = api_key_tool_admin._get_usage_status(sample_api_key)

        # Assert
        assert status == "light"

    def test_get_usage_status_unused(
        self, api_key_tool_admin: APIKeyTool, sample_api_key: ApiKey
    ) -> None:
        """Test usage status for unused key."""
        # Arrange
        sample_api_key.created_at = datetime.now(timezone.utc) - timedelta(days=10)
        sample_api_key.usage_count = 0

        # Act
        status = api_key_tool_admin._get_usage_status(sample_api_key)

        # Assert
        assert status == "unused"

    @pytest.mark.asyncio
    async def test_error_handling_database_failure(
        self, api_key_tool_admin: APIKeyTool
    ) -> None:
        """Test error handling when database operations fail."""
        # Arrange
        api_key_tool_admin.session.execute.side_effect = Exception(
            "Database connection failed"
        )

        # Act
        result = await api_key_tool_admin.list_api_keys()

        # Assert
        assert result["success"] is False
        assert "Internal server error" in result["error"]
        assert "Failed to retrieve API keys" in result["message"]

    @pytest.mark.asyncio
    async def test_initialization(self, mock_session: AsyncSession) -> None:
        """Test APIKeyTool initialization."""
        # Act
        with patch(
            "src.core.tools.api_key_tools.get_api_key_service"
        ) as mock_get_service:
            tool = APIKeyTool(session=mock_session, user_id=UserID(123), is_admin=True)

            # Assert
            assert tool.session is mock_session
            assert tool.user_id == UserID(123)
            assert tool.is_admin is True
            mock_get_service.assert_called_once()

    def test_llm_tool_definitions(self) -> None:
        """Test that LLM tool definitions are properly structured."""
        # Import the tool definitions
        from src.core.tools.api_key_tools import API_KEY_TOOLS

        # Assert structure
        assert len(API_KEY_TOOLS) == 4
        tool_names = [tool["function"]["name"] for tool in API_KEY_TOOLS]
        expected_names = [
            "create_api_key",
            "list_api_keys",
            "deactivate_api_key",
            "check_api_key_usage",
        ]
        assert tool_names == expected_names

        # Check create_api_key definition
        create_tool = next(
            tool
            for tool in API_KEY_TOOLS
            if tool["function"]["name"] == "create_api_key"
        )
        assert "name" in create_tool["function"]["parameters"]["properties"]
        assert "name" in create_tool["function"]["parameters"]["required"]

        # Check deactivate_api_key definition
        deactivate_tool = next(
            tool
            for tool in API_KEY_TOOLS
            if tool["function"]["name"] == "deactivate_api_key"
        )
        assert "key_id" in deactivate_tool["function"]["parameters"]["properties"]
        assert "key_id" in deactivate_tool["function"]["parameters"]["required"]

        # Check check_api_key_usage definition
        check_tool = next(
            tool
            for tool in API_KEY_TOOLS
            if tool["function"]["name"] == "check_api_key_usage"
        )
        assert "key_id" in check_tool["function"]["parameters"]["properties"]
        assert "key_id" in check_tool["function"]["parameters"]["required"]
