#!/usr/bin/env python3
"""
Unit tests for Status LLM Tools - PRP-004 Unified Status

Tests the status tools that provide LLM access to system status information,
following TDD methodology. These tools should provide the same data as the
HTTP status endpoint but accessible via LLM tool calls.
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


class TestStatusTools:
    """Test suite for status LLM tools."""

    @pytest.fixture
    def mock_tool_executor(self):
        """Create mock tool executor."""
        executor = MagicMock()
        executor.auth_service = MagicMock()
        executor.auth_service.is_admin.return_value = True
        return executor

    @pytest_asyncio.fixture
    async def mock_basic_status(self):
        """Mock basic status data."""
        return {
            "version_info": {
                "version": "1.0.0",
                "versiontxt": "v1.0.0",
                "git_commit": "abc123def456",
                "image_tag": "latest",
                "build_time": "2024-01-01T00:00:00Z",
                "changelog": "Latest changes...",
            },
            "system_info": {
                "uptime_seconds": 3600,
                "start_time": "2024-01-01T00:00:00Z",
                "current_time_utc": "2024-01-01T01:00:00Z",
                "environment": "test",
                "pod_name": "test-pod-123",
                "python_version": "3.9.6",
            },
            "database": {
                "connected": True,
                "status": "connected",
                "message": "Database connected successfully",
            },
            "redis": {
                "connected": True,
                "status": "connected",
                "message": "Redis connected successfully",
            },
        }

    @pytest_asyncio.fixture
    async def mock_admin_status_data(self):
        """Mock admin status data."""
        return {
            "admin_llm_context": {
                "current_context": "Test context",
                "recent_prompts": ["prompt1", "prompt2"],
                "token_usage_today": 100,
                "last_llm_interaction": "2024-01-01T00:30:00Z",
                "context_size": 50,
                "active_sessions": 2,
            },
            "admin_interactions": {
                "interactions": [
                    {"id": 1, "type": "message", "content": "test"},
                    {"id": 2, "type": "command", "content": "test"},
                ],
                "pagination": {
                    "page": 1,
                    "per_page": 50,
                    "total": 2,
                    "total_pages": 1,
                    "has_next": False,
                    "has_prev": False,
                },
                "filters": {
                    "date_from": None,
                    "date_to": None,
                    "user_id": None,
                    "interaction_type": None,
                },
            },
            "crypto_database_data": {
                "records": [
                    {"id": 1, "symbol": "BTC", "price": 50000},
                    {"id": 2, "symbol": "ETH", "price": 3000},
                ],
                "total_records": 2,
                "last_updated": "2024-01-01T00:45:00Z",
                "database_status": "operational",
            },
        }

    @pytest_asyncio.fixture
    async def mock_thoughts_data(self):
        """Mock thoughts data."""
        return {
            "version_thoughts": {
                "available": True,
                "lilith_opinion": "System is running well!",
                "generation_time": 2.5,
                "tokens_used": 150,
                "last_updated": "2024-01-01T00:15:00Z",
            },
            "self_check_thoughts": {
                "available": True,
                "lilith_honest_opinion": "All systems operational!",
                "total_time": 5.2,
                "tokens_used": 200,
                "last_updated": "2024-01-01T00:30:00Z",
            },
            "crypto_thoughts": {
                "available": True,
                "market_analysis": "Markets are volatile!",
                "generation_time": 3.1,
                "tokens_used": 180,
                "last_updated": "2024-01-01T00:45:00Z",
            },
        }

    def test_get_system_status_tool_exists(self):
        """Test that get_system_status tool is available for LLM access."""
        # This test verifies the tool exists in the tool executor
        # The tool should be accessible to LLMs for status queries
        from src.core.tools.tool_executor import ToolExecutor

        executor = ToolExecutor(MagicMock())

        # Verify the tool method exists
        assert hasattr(executor, "_execute_get_system_status"), (
            "get_system_status tool method should exist in ToolExecutor"
        )

    def test_get_admin_status_tool_exists(self):
        """Test that get_admin_status tool is available for LLM access."""
        # This test verifies the tool exists in the tool executor
        # The tool should be accessible to admin LLMs for detailed status queries
        from src.core.tools.tool_executor import ToolExecutor

        executor = ToolExecutor(MagicMock())

        # Verify the tool method exists
        assert hasattr(executor, "_execute_get_admin_status"), (
            "get_admin_status tool method should exist in ToolExecutor"
        )

    @pytest.mark.asyncio
    async def test_get_system_status_public_access(
        self, mock_tool_executor, mock_basic_status
    ):
        """Test get_system_status tool returns public status information."""
        # Arrange
        arguments = {}
        user_id = 12345  # Non-admin user

        with patch("src.api.handlers.status.get_public_status") as mock_public_status:
            mock_public_status.return_value = {
                "version": "1.0.0",
                "commit": "abc123d",
                "uptime": "1h 0m",
                "redis": "connected",
                "postgresql": "connected",
                "bot": "online",
                "image_tag": "latest",
                "build_time": "2024-01-01T00:00:00Z",
                "timestamp": "2024-01-01T01:00:00Z",
            }

            with patch("src.core.tools.status_tools.status_service") as mock_service:
                mock_service.get_full_status = AsyncMock(return_value=mock_basic_status)

                # Act - import and execute the tool
                from src.observability.tools.status_tools import get_system_status

                result = await get_system_status(arguments, user_id)

                # Assert
                assert result["success"] is True
                assert "status" in result
                assert result["status"]["version"] == "1.0.0"
                assert result["status"]["uptime"] == "1h 0m"
                assert result["status"]["redis"] == "connected"
                assert result["status"]["postgresql"] == "connected"
                assert result["status"]["bot"] == "online"
                assert "access_level" in result
                assert result["access_level"] == "public"

    @pytest.mark.asyncio
    async def test_get_admin_status_admin_access(
        self,
        mock_tool_executor,
        mock_basic_status,
        mock_admin_status_data,
        mock_thoughts_data,
    ):
        """Test get_admin_status tool returns detailed admin status information."""
        # Arrange
        arguments = {"include_thoughts": True, "page": 1, "per_page": 25}
        user_id = 123456  # Admin user

        with patch(
            "src.api.handlers.status.get_admin_status"
        ) as mock_admin_status_func:
            mock_admin_status_func.return_value = {
                "version": "1.0.0",
                "versiontxt": "v1.0.0",
                "uptime": 3600,
                "version_thoughts": mock_thoughts_data["version_thoughts"],
                "self_check_thoughts": mock_thoughts_data["self_check_thoughts"],
                "crypto_thoughts": mock_thoughts_data["crypto_thoughts"],
                "admin_llm_context": mock_admin_status_data["admin_llm_context"],
                "admin_interactions": mock_admin_status_data["admin_interactions"],
                "crypto_database_data": mock_admin_status_data["crypto_database_data"],
                "api_key_info": {"description": "Test key"},
                "timestamp": "2024-01-01T01:00:00Z",
            }

            with patch("src.core.tools.status_tools.status_service") as mock_service:
                mock_service.get_full_status = AsyncMock(return_value=mock_basic_status)

                # Act - import and execute the tool
                from src.observability.tools.status_tools import get_admin_status

                result = await get_admin_status(arguments, user_id)

                # Assert
                assert result["success"] is True
                assert "status" in result
                assert result["status"]["version"] == "1.0.0"
                assert "version_thoughts" in result["status"]
                assert "self_check_thoughts" in result["status"]
                assert "crypto_thoughts" in result["status"]
                assert "admin_llm_context" in result["status"]
                assert "admin_interactions" in result["status"]
                assert "crypto_database_data" in result["status"]
                assert "access_level" in result
                assert result["access_level"] == "admin"

    @pytest.mark.asyncio
    async def test_get_system_status_non_admin_denied_detailed_access(
        self, mock_tool_executor
    ):
        """Test get_system_status denies detailed access to non-admin users."""
        # Arrange
        arguments = {"include_admin_data": True}
        user_id = 12345  # Non-admin user

        mock_tool_executor.auth_service.is_admin.return_value = False

        # Act - import and execute the tool
        from src.observability.tools.status_tools import get_system_status

        result = await get_system_status(arguments, user_id)

        # Assert
        assert result["success"] is True
        assert "status" in result
        assert result["access_level"] == "public"
        # Should not include admin-specific data
        assert "version_thoughts" not in result["status"]
        assert "admin_llm_context" not in result["status"]

    @pytest.mark.asyncio
    async def test_get_admin_status_non_admin_access_denied(self, mock_tool_executor):
        """Test get_admin_status denies access to non-admin users."""
        # Arrange
        arguments = {}
        user_id = 12345  # Non-admin user

        # Mock the AuthService properly
        with patch("src.core.tools.status_tools.AuthService") as mock_auth_class:
            mock_auth_instance = MagicMock()
            mock_auth_instance.is_admin.return_value = False
            mock_auth_class.return_value = mock_auth_instance

            # Act - import and execute the tool
            from src.observability.tools.status_tools import get_admin_status

            result = await get_admin_status(arguments, user_id)

        # Assert
        assert result["success"] is False
        assert "error" in result
        assert (
            "admin" in result["error"].lower()
            or "access denied" in result["error"].lower()
        )

    @pytest.mark.asyncio
    async def test_get_system_status_with_service_error(self, mock_tool_executor):
        """Test get_system_status handles service errors gracefully."""
        # Arrange
        arguments = {}
        user_id = 12345

        with patch("src.core.tools.status_tools.status_service") as mock_service:
            mock_service.get_full_status = AsyncMock(
                side_effect=Exception("Service unavailable")
            )

            # Act - import and execute the tool
            from src.observability.tools.status_tools import get_system_status

            result = await get_system_status(arguments, user_id)

            # Assert
            assert result["success"] is False
            assert "error" in result
            assert "service unavailable" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_get_admin_status_with_pagination(
        self, mock_tool_executor, mock_basic_status, mock_admin_status_data
    ):
        """Test get_admin_status supports pagination for interactions."""
        # Arrange
        arguments = {"page": 2, "per_page": 10}
        user_id = 123456  # Admin user

        mock_request = MagicMock()
        mock_request.query = {"page": "2", "per_page": "10"}

        with patch(
            "src.api.handlers.status.get_admin_status"
        ) as mock_admin_status_func:
            # Mock admin status with paginated interactions
            mock_admin_status_data["admin_interactions"]["pagination"]["page"] = 2
            mock_admin_status_data["admin_interactions"]["pagination"]["per_page"] = 10

            mock_admin_status_func.return_value = {
                "version": "1.0.0",
                "admin_interactions": mock_admin_status_data["admin_interactions"],
                "timestamp": "2024-01-01T01:00:00Z",
            }

            with patch("src.core.tools.status_tools.status_service") as mock_service:
                mock_service.get_full_status = AsyncMock(return_value=mock_basic_status)

                # Act - import and execute the tool
                from src.observability.tools.status_tools import get_admin_status

                result = await get_admin_status(arguments, user_id)

                # Assert
                assert result["success"] is True
                assert "status" in result
                assert result["status"]["admin_interactions"]["pagination"]["page"] == 2
                assert (
                    result["status"]["admin_interactions"]["pagination"]["per_page"]
                    == 10
                )

    @pytest.mark.asyncio
    async def test_status_tools_use_same_data_as_http_endpoint(
        self, mock_basic_status, mock_admin_status_data, mock_thoughts_data
    ):
        """Test that status tools use the same data source as HTTP endpoint."""
        # This test verifies consistency between HTTP endpoint and LLM tools

        # Test public status consistency
        from src.observability.tools.status_tools import get_system_status

        arguments = {}
        user_id = 12345

        with patch("src.core.tools.status_tools.status_service") as mock_service:
            mock_service.get_full_status = AsyncMock(return_value=mock_basic_status)

            # Mock get_public_status to return expected data structure
            with patch(
                "src.api.handlers.status.get_public_status", new_callable=AsyncMock
            ) as mock_public:
                mock_public.return_value = {
                    "version": "1.0.0",
                    "commit": "abc123d",
                    "uptime": "1h 0m",
                    "redis": "connected",
                    "postgresql": "connected",
                    "bot": "online",
                    "image_tag": "latest",
                    "build_time": "2024-01-01T00:00:00Z",
                    "timestamp": "2024-01-01T01:00:00Z",
                }

                # Get status via tool
                tool_result = await get_system_status(arguments, user_id)

                # Both should return the same data structure
                assert tool_result["success"] is True
                assert tool_result["status"]["version"] == "1.0.0"
                assert tool_result["status"]["uptime"] == "1h 0m"
                assert tool_result["status"]["redis"] == "connected"
                assert tool_result["status"]["postgresql"] == "connected"
                assert tool_result["access_level"] == "public"


class TestStatusToolsIntegration:
    """Integration tests for status tools with tool executor."""

    @pytest.mark.asyncio
    async def test_tool_executor_includes_status_tools(self):
        """Test that ToolExecutor includes status tools in its execution methods."""
        from src.core.tools.tool_executor import ToolExecutor

        executor = ToolExecutor(MagicMock())

        # Check that executor can handle status tool names
        status_tools = ["get_system_status", "get_admin_status", "get_health_status"]

        for tool_name in status_tools:
            # Verify the tool would be handled in execute method
            assert hasattr(executor, f"_execute_{tool_name}"), (
                f"{tool_name} tool method should exist in ToolExecutor"
            )

    @pytest.mark.asyncio
    async def test_status_tools_access_control(self):
        """Test that status tools respect access control."""
        from unittest.mock import patch

        from src.observability.tools.status_tools import (
            get_admin_status,
            get_system_status,
        )

        # Mock admin check
        with patch("src.core.services.auth_service.AuthService") as mock_auth:
            mock_service = MagicMock()
            mock_service.is_admin.return_value = False
            mock_auth.return_value = mock_service

            # Test non-admin access
            arguments = {}
            user_id = 12345  # Non-admin

            # System status should work for non-admin (public access)
            with patch("src.core.tools.status_tools.status_service") as mock_svc:
                mock_svc.get_full_status = AsyncMock(
                    return_value={
                        "version_info": {"version": "1.0.0", "git_commit": "abc123"},
                        "system_info": {"uptime_seconds": 3600},
                        "database": {"connected": True, "status": "connected"},
                        "redis": {"connected": True, "status": "connected"},
                    }
                )

                with patch(
                    "src.api.handlers.status.get_public_status", new_callable=AsyncMock
                ) as mock_public:
                    mock_public.return_value = {"version": "1.0.0", "uptime": "1h 0m"}

                    result = await get_system_status(arguments, user_id)
                    assert result["success"] is True
                    assert result["access_level"] == "public"

            # Admin status should be denied for non-admin
            with patch("src.core.tools.status_tools.AuthService") as mock_auth_class:
                mock_auth_instance = MagicMock()
                mock_auth_instance.is_admin.return_value = False
                mock_auth_class.return_value = mock_auth_instance

                result = await get_admin_status(arguments, user_id)
                assert result["success"] is False
                assert (
                    "admin" in result["error"].lower()
                    or "access denied" in result["error"].lower()
                )
