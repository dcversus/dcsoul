"""
Unit Tests for Admin Service
===========================

Comprehensive TDD-style unit tests for the admin service with proper
type safety, edge case handling, and business logic validation.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.services.admin_service import AdminService
from src.core.types.admin_types import (
    AddLessonCommand,
    EditLessonCommand,
    ReorderLessonCommand,
    SecurityContext,
)


class TestAdminService:
    """Test suite for AdminService class."""

    @pytest.fixture
    def admin_service(self):
        """Create admin service instance for testing."""
        # Set up test environment variables
        with patch.dict(
            os.environ,
            {
                "ADMIN_IDS": "123456789,987654321",
                "SUPER_ADMIN_IDS": "123456789",
            },
        ):
            return AdminService()

    @pytest.fixture
    def mock_security_context(self):
        """Create mock security context."""
        return SecurityContext(
            user_id=123456789,
            username="test_admin",
            permissions=["read", "write", "admin"],
            is_admin=True,
            is_super_admin=True,
        )

    @pytest.fixture
    def mock_regular_security_context(self):
        """Create mock regular user security context."""
        return SecurityContext(
            user_id=987654321,
            username="test_regular",
            permissions=["read", "write", "admin"],
            is_admin=True,
            is_super_admin=False,
        )

    # === Configuration Tests ===

    def test_admin_service_initialization(self, admin_service):
        """Test admin service initializes with correct configuration."""
        config = admin_service.config

        assert config["admin_ids"] == [123456789, 987654321]
        assert config["super_admin_ids"] == [123456789]
        assert config["default_permissions"] == ["read", "write", "admin"]
        assert config["session_timeout_minutes"] == 60
        assert config["max_tokens_per_admin"] == 5
        assert config["audit_logging_enabled"] is True
        assert config["rate_limiting_enabled"] is True

    def test_admin_service_without_admin_ids(self):
        """Test admin service initialization with no admin IDs."""
        with patch.dict(os.environ, {"ADMIN_IDS": ""}):
            service = AdminService()
            config = service.config

            assert config["admin_ids"] == []
            assert config["super_admin_ids"] == []  # Empty because no admins

    # === Security Context Tests ===

    @pytest.mark.asyncio
    async def test_create_super_admin_security_context(self, admin_service):
        """Test creating security context for super admin."""
        security_context = await admin_service.create_security_context(
            user_id=123456789, username="super_admin"
        )

        assert security_context["user_id"] == 123456789
        assert security_context["username"] == "super_admin"
        assert security_context["is_admin"] is True
        assert security_context["is_super_admin"] is True
        assert "super" in security_context["permissions"]

    @pytest.mark.asyncio
    async def test_create_regular_admin_security_context(self, admin_service):
        """Test creating security context for regular admin."""
        security_context = await admin_service.create_security_context(
            user_id=987654321, username="regular_admin"
        )

        assert security_context["user_id"] == 987654321
        assert security_context["username"] == "regular_admin"
        assert security_context["is_admin"] is True
        assert security_context["is_super_admin"] is False
        assert "super" not in security_context["permissions"]
        assert (
            security_context["permissions"]
            == admin_service.config["default_permissions"]
        )

    @pytest.mark.asyncio
    async def test_create_non_admin_security_context(self, admin_service):
        """Test creating security context for non-admin user."""
        security_context = await admin_service.create_security_context(
            user_id=555555555, username="regular_user"
        )

        assert security_context["user_id"] == 555555555
        assert security_context["username"] == "regular_user"
        assert security_context["is_admin"] is False
        assert security_context["is_super_admin"] is False
        assert security_context["permissions"] == []

    # === Command Validation Tests ===

    @pytest.mark.asyncio
    async def test_validate_admin_command_non_admin(self, admin_service):
        """Test command validation for non-admin user."""
        non_admin_context = SecurityContext(
            user_id=555555555,
            username="regular_user",
            permissions=[],
            is_admin=False,
            is_super_admin=False,
        )

        command = AddLessonCommand(command="/add_lesson", content="Test lesson")
        result = await admin_service.validate_admin_command(command, non_admin_context)

        assert result["is_valid"] is False
        assert "Access denied: User is not an administrator" in result["errors"]

    @pytest.mark.asyncio
    async def test_validate_admin_command_missing_write_permission(self, admin_service):
        """Test command validation for admin without write permission."""
        read_only_context = SecurityContext(
            user_id=987654321,
            username="read_only_admin",
            permissions=["read"],
            is_admin=True,
            is_super_admin=False,
        )

        command = AddLessonCommand(command="/add_lesson", content="Test lesson")
        result = await admin_service.validate_admin_command(command, read_only_context)

        assert result["is_valid"] is False
        assert "write permission required" in result["errors"][0]

    @pytest.mark.asyncio
    async def test_validate_add_lesson_command_success(
        self, admin_service, mock_security_context
    ):
        """Test successful validation of add lesson command."""
        command = AddLessonCommand(
            command="/add_lesson", content="Valid lesson content"
        )
        result = await admin_service.validate_admin_command(
            command, mock_security_context
        )

        assert result["is_valid"] is True
        assert len(result["errors"]) == 0

    @pytest.mark.asyncio
    async def test_validate_add_lesson_command_empty_content(
        self, admin_service, mock_security_context
    ):
        """Test validation of add lesson command with empty content."""
        command = AddLessonCommand(command="/add_lesson", content="")
        result = await admin_service.validate_admin_command(
            command, mock_security_context
        )

        assert result["is_valid"] is False
        assert "Lesson content cannot be empty" in result["errors"]

    @pytest.mark.asyncio
    async def test_validate_add_lesson_command_long_content(
        self, admin_service, mock_security_context
    ):
        """Test validation of add lesson command with very long content."""
        long_content = "x" * 2001
        command = AddLessonCommand(command="/add_lesson", content=long_content)
        result = await admin_service.validate_admin_command(
            command, mock_security_context
        )

        assert result["is_valid"] is True  # Should still be valid, just with warning
        assert len(result["warnings"]) > 0
        assert "very long" in result["warnings"][0]

    @pytest.mark.asyncio
    async def test_validate_edit_lesson_command_invalid_id(
        self, admin_service, mock_security_context
    ):
        """Test validation of edit lesson command with invalid lesson ID."""
        command = EditLessonCommand(
            command="/edit_lesson", lesson_id=-1, content="Valid content"
        )
        result = await admin_service.validate_admin_command(
            command, mock_security_context
        )

        assert result["is_valid"] is False
        assert "Invalid lesson ID" in result["errors"][0]

    @pytest.mark.asyncio
    async def test_validate_reorder_lesson_command_invalid_order(
        self, admin_service, mock_security_context
    ):
        """Test validation of reorder lesson command with invalid order."""
        command = ReorderLessonCommand(
            command="/reorder_lesson", lesson_id=1, new_order=-1
        )
        result = await admin_service.validate_admin_command(
            command, mock_security_context
        )

        assert result["is_valid"] is False
        assert "Invalid order" in result["errors"][0]

    # === System Status Tests ===

    @pytest.mark.asyncio
    async def test_get_system_status_non_admin(self, admin_service):
        """Test getting system status as non-admin raises error."""
        non_admin_context = SecurityContext(
            user_id=555555555,
            username="regular_user",
            permissions=[],
            is_admin=False,
            is_super_admin=False,
        )

        with pytest.raises(PermissionError, match="Admin access required"):
            await admin_service.get_system_status(non_admin_context)

    @pytest.mark.asyncio
    async def test_get_system_status_success(
        self, admin_service, mock_security_context
    ):
        """Test successful system status retrieval."""
        # Mock the service dependencies
        mock_metrics_service = AsyncMock()
        mock_metrics_service.get_metrics_summary.return_value = {
            "uptime_seconds": 3600.0,
            "messages_total": 1000,
            "commands_total": 500,
            "errors_total": 10,
            "active_users_1h": 25,
        }

        mock_rag_service = AsyncMock()
        mock_rag_service.health_check.return_value = {
            "status": "healthy",
            "collection_exists": True,
            "document_count": 100,
        }

        mock_world_service = AsyncMock()
        mock_world_service.health_check.return_value = {
            "status": "healthy",
            "worlds_count": 5,
        }

        mock_friend_service = AsyncMock()
        mock_friend_service.health_check.return_value = {
            "status": "healthy",
            "pending_requests": 2,
        }

        with patch(
            "src.core.services.admin_service.get_metrics_service"
        ) as mock_get_metrics:
            mock_get_metrics.return_value = mock_metrics_service

            with patch(
                "src.core.services.admin_service.get_rag_service"
            ) as mock_get_rag:
                mock_get_rag.return_value = mock_rag_service

                with patch(
                    "src.core.services.admin_service.get_world_service"
                ) as mock_get_world:
                    mock_get_world.return_value = mock_world_service

                    with patch(
                        "src.core.services.admin_service.get_friend_service"
                    ) as mock_get_friend:
                        mock_get_friend.return_value = mock_friend_service

                        result = await admin_service.get_system_status(
                            mock_security_context
                        )

                        assert result["success"] is True
                        assert result["bot_status"] == "Online"
                        assert result["requester"] == "test_admin"
                        assert result["uptime_seconds"] == 3600.0
                        assert result["messages_total"] == 1000
                        assert result["rag_service_status"] == "healthy"
                        assert result["rag_documents_count"] == 100
                        assert result["worlds_generated"] == 5
                        assert result["pending_friend_requests"] == 2

    @pytest.mark.asyncio
    async def test_get_system_status_service_error(
        self, admin_service, mock_security_context
    ):
        """Test system status retrieval with service error."""
        with patch(
            "src.core.services.admin_service.get_metrics_service"
        ) as mock_get_metrics:
            mock_get_metrics.side_effect = Exception("Service unavailable")

            result = await admin_service.get_system_status(mock_security_context)

            assert result["success"] is False
            assert result["bot_status"] == "Error"

    # === System Info Tests ===

    @pytest.mark.asyncio
    async def test_get_system_info_success(self, admin_service, mock_security_context):
        """Test successful system info retrieval."""
        with patch("src.core.services.admin_service.psutil") as mock_psutil:
            # Mock psutil functions
            mock_psutil.cpu_percent.return_value = 75.5
            mock_psutil.virtual_memory.return_value = MagicMock(
                percent=60.2,
                used=8 * 1024 * 1024 * 1024,  # 8GB
                total=16 * 1024 * 1024 * 1024,  # 16GB
            )
            mock_psutil.disk_usage.return_value = MagicMock(
                percent=45.3,
                used=450 * 1024 * 1024 * 1024,  # 450GB
                total=1000 * 1024 * 1024 * 1024,  # 1TB
            )

            result = await admin_service.get_system_info(mock_security_context)

            assert result["success"] is True
            assert result["cpu_usage_percent"] == 75.5
            assert result["memory_usage_percent"] == 60.2
            assert result["memory_used_mb"] == 8192  # 8GB in MB
            assert result["memory_total_mb"] == 16384  # 16GB in MB
            assert result["disk_usage_percent"] == 45.3
            assert result["disk_used_gb"] == 450
            assert result["admins_configured"] == 2  # From our test config

    @pytest.mark.asyncio
    async def test_get_system_info_non_admin(self, admin_service):
        """Test getting system info as non-admin raises error."""
        non_admin_context = SecurityContext(
            user_id=555555555,
            username="regular_user",
            permissions=[],
            is_admin=False,
            is_super_admin=False,
        )

        with pytest.raises(PermissionError, match="Admin access required"):
            await admin_service.get_system_info(non_admin_context)

    # === Audit Logging Tests ===

    @pytest.mark.asyncio
    async def test_log_admin_action_enabled(self, admin_service, mock_security_context):
        """Test admin action logging when enabled."""
        with patch("src.core.services.admin_service.logger") as mock_logger:
            await admin_service.log_admin_action(
                security_context=mock_security_context,
                action="test_action",
                resource_type="test_resource",
                resource_id="123",
                details={"key": "value"},
            )

            # Should call logger.info since audit logging is enabled
            mock_logger.info.assert_called_once()
            log_message = mock_logger.info.call_args[0][0]
            assert "Admin action:" in log_message

    @pytest.mark.asyncio
    async def test_log_admin_action_disabled(
        self, admin_service, mock_security_context
    ):
        """Test admin action logging when disabled."""
        # Temporarily disable audit logging
        admin_service._config["audit_logging_enabled"] = False

        with patch("src.core.services.admin_service.logger") as mock_logger:
            await admin_service.log_admin_action(
                security_context=mock_security_context,
                action="test_action",
                resource_type="test_resource",
            )

            # Should not call logger when audit logging is disabled
            mock_logger.info.assert_not_called()

        # Restore audit logging
        admin_service._config["audit_logging_enabled"] = True

    @pytest.mark.asyncio
    async def test_log_admin_action_error_handling(
        self, admin_service, mock_security_context
    ):
        """Test admin action logging error handling."""
        with patch("src.core.services.admin_service.logger") as mock_logger:
            # Make logger.info raise an exception
            mock_logger.info.side_effect = Exception("Logging failed")

            # Should not raise exception even if logging fails
            await admin_service.log_admin_action(
                security_context=mock_security_context,
                action="test_action",
                resource_type="test_resource",
            )

            # Should log the error instead
            mock_logger.error.assert_called_once()
            error_message = mock_logger.error.call_args[0][0]
            assert "Error logging admin action" in error_message

    # === Edge Case Tests ===

    @pytest.mark.asyncio
    async def test_create_security_context_with_optional_fields(self, admin_service):
        """Test security context creation with optional fields."""
        security_context = await admin_service.create_security_context(
            user_id=123456789,
            username="admin",
            ip_address="192.168.1.1",
            user_agent="TestBot/1.0",
        )

        assert security_context["ip_address"] == "192.168.1.1"
        assert security_context["user_agent"] == "TestBot/1.0"

    @pytest.mark.asyncio
    async def test_get_admin_service_global_instance(self):
        """Test global admin service instance management."""
        # Reset global instance for test
        import src.core.services.admin_service
        from src.core.services.admin_service import get_admin_service

        src.core.services.admin_service._admin_service = None

        # First call should create new instance
        service1 = await get_admin_service()
        assert service1 is not None

        # Second call should return same instance
        service2 = await get_admin_service()
        assert service1 is service2

    def test_admin_service_runtime_error_not_initialized(self):
        """Test runtime error when admin service not properly initialized."""
        service = AdminService()
        service._config = None

        with pytest.raises(
            RuntimeError, match="Admin service not properly initialized"
        ):
            _ = service.config
