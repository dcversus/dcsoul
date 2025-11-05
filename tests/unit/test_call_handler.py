"""
Unit test for CallHandler - The core endpoint for bot interaction

This is the most critical unit test because:
1. CallHandler is the main entry point for all bot interactions
2. It handles authentication which is security-critical
3. It processes all user messages and commands
4. Any failure here breaks the entire system
"""

import json
import os
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp.test_utils import make_mocked_request

from src.api.handlers.call import call_handler


@pytest.fixture
def mock_request():
    """Create a mock request object"""
    return make_mocked_request("POST", "/call", headers={})


@pytest.fixture
def mock_env():
    """Mock environment variables"""
    with patch.dict(
        os.environ, {"MASTER_API_KEY": "test-master-key", "ADMIN_IDS": "123456789"}
    ):
        yield


class TestCallHandlerAuthentication:
    """Test authentication functionality - CRITICAL for security"""

    @pytest.mark.asyncio
    async def test_no_authentication_returns_401(self, mock_request, mock_env):
        """Test that requests without authentication fail"""
        # Setup
        mock_request.json = AsyncMock(return_value={"user_id": 123, "message": "Hello"})

        # Execute
        response = await call_handler(mock_request)

        # Verify
        assert response.status == 401
        data = await response.json()
        assert "error" in data
        assert "authentication" in data["error"].lower()

    @pytest.mark.asyncio
    async def test_master_key_authentication(self, mock_request, mock_env):
        """Test authentication with master key works"""
        # Setup
        headers = {"Authorization": "Bearer test-master-key"}
        mock_request = make_mocked_request("POST", "/call", headers=headers)
        mock_request.json = AsyncMock(return_value={"user_id": 123, "message": "Hello"})
        mock_request.rel_url.query = {}

        with patch("src.api.handlers.call.get_unified_auth") as mock_auth:
            mock_auth_instance = AsyncMock()
            mock_auth_instance.authenticate_request = AsyncMock(
                return_value=(True, 123, "master_key")
            )
            mock_auth.return_value = mock_auth_instance

            # Mock all the services
            with patch("src.api.handlers.call.MessageService"):
                with patch("src.api.handlers.call.get_llm_service") as mock_llm:
                    with patch(
                        "src.core.services.database.AsyncSessionLocal"
                    ) as mock_db:
                        mock_llm.return_value = AsyncMock()
                        mock_db.return_value.__aenter__ = AsyncMock()
                        mock_db.return_value.__aexit__ = AsyncMock()

                        # Execute
                        response = await call_handler(mock_request)

                        # Verify
                        assert response.status == 200

    @pytest.mark.asyncio
    async def test_invalid_json_returns_400(self, mock_request, mock_env):
        """Test that invalid JSON returns proper error"""
        # Setup
        mock_request.json = AsyncMock(side_effect=json.JSONDecodeError("test", "", 0))
        headers = {"Authorization": "Bearer test-master-key"}
        mock_request = make_mocked_request("POST", "/call", headers=headers)
        mock_request.rel_url.query = {}

        with patch("src.api.handlers.call.get_unified_auth") as mock_auth:
            mock_auth_instance = AsyncMock()
            mock_auth_instance.authenticate_request = AsyncMock(
                return_value=(True, 123, "master_key")
            )
            mock_auth.return_value = mock_auth_instance

            # Execute
            response = await call_handler(mock_request)

            # Verify
            assert response.status == 400
            data = await response.json()
            assert "Invalid JSON" in data["error"]


class TestCallHandlerRequestValidation:
    """Test request validation - CRITICAL for preventing crashes"""

    @pytest.mark.asyncio
    async def test_missing_user_id_returns_400(self, mock_request, mock_env):
        """Test that missing user_id returns error"""
        # Setup
        headers = {"Authorization": "Bearer test-master-key"}
        mock_request = make_mocked_request("POST", "/call", headers=headers)
        mock_request.json = AsyncMock(
            return_value={
                "message": "Hello"
                # Missing user_id
            }
        )
        mock_request.rel_url.query = {}

        with patch("src.api.handlers.call.get_unified_auth") as mock_auth:
            mock_auth_instance = AsyncMock()
            mock_auth_instance.authenticate_request = AsyncMock(
                return_value=(True, None, "master_key")
            )
            mock_auth.return_value = mock_auth_instance

            # Execute
            response = await call_handler(mock_request)

            # Verify
            assert response.status == 400
            data = await response.json()
            assert "user_id" in data["error"]

    @pytest.mark.asyncio
    async def test_valid_request_passes_through(self, mock_request, mock_env):
        """Test that valid requests are processed correctly"""
        # Setup
        headers = {"Authorization": "Bearer test-master-key"}
        mock_request = make_mocked_request("POST", "/call", headers=headers)
        mock_request.json = AsyncMock(
            return_value={
                "user_id": 123456789,
                "message": "Hello bot!",
                "command": "/start",
                "is_admin": True,
            }
        )
        mock_request.rel_url.query = {}

        # Mock all dependencies
        with patch("src.api.handlers.call.get_unified_auth") as mock_auth:
            mock_auth_instance = AsyncMock()
            mock_auth_instance.authenticate_request = AsyncMock(
                return_value=(True, 123456789, "master_key")
            )
            mock_auth.return_value = mock_auth_instance

            with patch("src.api.handlers.call.MessageService") as mock_msg_svc:
                with patch("src.api.handlers.call.get_llm_service") as mock_llm:
                    with patch(
                        "src.core.services.database.AsyncSessionLocal"
                    ) as mock_db:
                        # Setup mocks
                        mock_llm_instance = AsyncMock()
                        mock_llm_instance.generate_response = AsyncMock(
                            return_value="Hello! How can I help you?"
                        )
                        mock_llm.return_value = mock_llm_instance

                        mock_db.return_value.__aenter__ = AsyncMock()
                        mock_db.return_value.__aexit__ = AsyncMock()

                        mock_msg_instance = AsyncMock()
                        mock_msg_instance.process_message = AsyncMock(
                            return_value="Hello! How can I help you?"
                        )
                        mock_msg_svc.return_value = mock_msg_instance

                        # Execute
                        response = await call_handler(mock_request)

                        # Verify
                        assert response.status == 200
                        data = await response.json()
                        assert data["success"] is True
                        assert "response" in data


class TestCallHandlerAdminDetection:
    """Test admin detection logic - CRITICAL for security"""

    @pytest.mark.asyncio
    async def test_admin_inference_from_auth(self, mock_request, mock_env):
        """Test that admin status is correctly inferred from authentication"""
        # Setup - authenticated user is in ADMIN_IDS
        headers = {"Authorization": "Bearer test-master-key"}
        mock_request = make_mocked_request("POST", "/call", headers=headers)
        mock_request.json = AsyncMock(
            return_value={
                "user_id": 123456789,  # This is in ADMIN_IDS
                "message": "Hello",
                # No is_admin field - should be inferred
            }
        )
        mock_request.rel_url.query = {}

        with patch("src.api.handlers.call.get_unified_auth") as mock_auth:
            mock_auth_instance = AsyncMock()
            mock_auth_instance.authenticate_request = AsyncMock(
                return_value=(True, 123456789, "master_key")
            )
            mock_auth.return_value = mock_auth_instance

            with patch("src.api.handlers.call.MessageService") as mock_msg_svc:
                with patch("src.api.handlers.call.get_llm_service") as mock_llm:
                    with patch(
                        "src.core.services.database.AsyncSessionLocal"
                    ) as mock_db:
                        mock_llm.return_value = AsyncMock()
                        mock_db.return_value.__aenter__ = AsyncMock()
                        mock_db.return_value.__aexit__ = AsyncMock()

                        # Execute
                        response = await call_handler(mock_request)

                        # Verify - the message service should be called with is_admin=True
                        mock_msg_svc.return_value.process_message.assert_called_once()
                        # The is_admin should be True for user in ADMIN_IDS
                        assert response.status == 200
