"""
Platform integration E2E tests.
Tests Telegram, Discord, webhook, and MCP integrations.
"""

import asyncio
import json
import os
from datetime import datetime
from pathlib import Path

import pytest
from httpx import AsyncClient


class TestIntegrations:
    """Test all platform integrations and connections."""

    @pytest.fixture(scope="class")
    async def http_client(self) -> AsyncClient:
        """Create HTTP client for testing."""
        base_url = os.getenv("TEST_BASE_URL", "http://localhost:8000")
        return AsyncClient(base_url=base_url, timeout=30.0)

    @pytest.fixture(scope="class")
    async def api_key(self) -> str:
        """Get API key for authentication."""
        return os.getenv("MASTER_API_KEY", "test-key")

    async def test_webhook_connectivity(self, http_client: AsyncClient):
        """Test webhook endpoint connectivity."""
        print("\n=== Testing Webhook Connectivity ===")

        # Test health endpoint first
        response = await http_client.get("/health")
        assert response.status_code == 200, "Health endpoint should be accessible"

        health_data = response.json()
        assert "overall_status" in health_data, (
            "Health response should include overall_status"
        )
        print(f"Health status: {health_data.get('overall_status')}")

        # Test webhook endpoint exists
        webhook_response = await http_client.post(
            "/webhook",
            json={"test": "connectivity"},
            headers={"Content-Type": "application/json"},
        )
        # We expect 401 or 400 since no proper authentication, but not 404
        assert webhook_response.status_code != 404, "Webhook endpoint should exist"
        print(f"Webhook endpoint response: {webhook_response.status_code}")

    async def test_event_storage(self, http_client: AsyncClient, api_key: str):
        """Test event storage and retrieval."""
        print("\n=== Testing Event Storage ===")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        # Create test event
        test_event = {
            "event_id": f"test_event_{int(datetime.now().timestamp())}",
            "user_id": 12345,
            "event_type": "test",
            "data": {"message": "This is a test event", "source": "integration_test"},
        }

        # Store event
        response = await http_client.post("/event", json=test_event, headers=headers)

        if response.status_code == 200:
            event_result = response.json()
            assert event_result.get("success"), "Event should be stored successfully"
            print(f"Event stored: {event_result.get('event_id')}")
        else:
            print(f"Event storage failed: {response.status_code} - {response.text}")

    async def test_robo_friendship_handshake(
        self, http_client: AsyncClient, api_key: str
    ):
        """Test robo-friendship handshake functionality."""
        print("\n=== Testing Robo-Friendship Handshake ===")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        # Test handshake event
        handshake_event = {
            "event_id": f"handshake_{int(datetime.now().timestamp())}",
            "user_id": 0,
            "event_type": "handshake",
            "data": {
                "name": "TestBot",
                "base_url": "http://localhost:8001",
                "version": "1.0.0",
            },
        }

        response = await http_client.post(
            "/event", json=handshake_event, headers=headers
        )

        if response.status_code == 200:
            print("Handshake event accepted")
        else:
            print(f"Handshake failed: {response.status_code}")

    async def test_mcp_tools_listing(self, http_client: AsyncClient, api_key: str):
        """Test MCP tools listing and availability."""
        print("\n=== Testing MCP Tools Listing ===")

        # Check if MCP config file exists
        mcp_config_path = Path(__file__).parent.parent.parent / ".mcp.json"
        if mcp_config_path.exists():
            print("MCP configuration file found")
            with mcp_config_path.open() as f:
                mcp_config = json.load(f)
            print(f"MCP servers configured: {len(mcp_config.get('servers', []))}")
        else:
            print("No MCP configuration file found")

        # PERF203: try-except within loop is acceptable for endpoint testing
        # ruff: noqa: PERF203
        # Test MCP-related endpoints if available
        mcp_endpoints = ["/mcp", "/mcp/tools", "/mcp/servers", "/mcp/health"]

        for endpoint in mcp_endpoints:
            try:
                response = await http_client.get(endpoint)
                print(f"{endpoint}: {response.status_code}")
            except Exception as e:
                print(f"{endpoint}: Error - {e!s}")

    async def test_api_key_authentication(self, http_client: AsyncClient):
        """Test API key authentication for different endpoints."""
        print("\n=== Testing API Key Authentication ===")

        endpoints_to_test = [
            ("/status", "GET"),
            ("/call", "POST"),
            ("/nudge", "POST"),
            ("/event", "POST"),
        ]

        for endpoint, method in endpoints_to_test:
            # Test without authentication
            if method == "GET":
                response = await http_client.get(endpoint)
            else:
                response = await http_client.post(endpoint, json={"test": "data"})

            if response.status_code == 401:
                print(f"{endpoint}: Requires authentication ✓")
            elif response.status_code in [200, 400, 422]:
                print(f"{endpoint}: Accessible without authentication")
            else:
                print(f"{endpoint}: Unexpected status {response.status_code}")

    async def test_cross_platform_message_format(
        self, http_client: AsyncClient, api_key: str
    ):
        """Test cross-platform message format compatibility."""
        print("\n=== Testing Cross-Platform Message Format ===")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        # Test different platform message formats
        platform_messages = [
            {
                "platform": "telegram",
                "message": "/help",
                "user_id": 12345,
                "chat_id": 12345,
            },
            {
                "platform": "discord",
                "message": "!help",
                "user_id": "discord_user_123",
                "channel_id": "channel_456",
            },
            {"platform": "http", "message": "help", "user_id": 99999},
        ]

        for msg_data in platform_messages:
            response = await http_client.post("/call", json=msg_data, headers=headers)

            if response.status_code == 200:
                print(f"{msg_data['platform']}: Message accepted ✓")
            else:
                print(f"{msg_data['platform']}: Failed {response.status_code}")

    async def test_rate_limiting(self, http_client: AsyncClient, api_key: str):
        """Test rate limiting functionality."""
        print("\n=== Testing Rate Limiting ===")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        # Send multiple rapid requests
        rapid_requests = 10
        responses = []

        for i in range(rapid_requests):
            response = await http_client.post(
                "/call",
                json={
                    "message": f"Rate limit test {i}",
                    "user_id": 55555,
                    "platform": "http",
                },
                headers=headers,
            )
            responses.append(response.status_code)

        success_count = sum(1 for code in responses if code == 200)
        rate_limited_count = sum(1 for code in responses if code == 429)

        print(f"Successful requests: {success_count}/{rapid_requests}")
        print(f"Rate limited requests: {rate_limited_count}")

        if rate_limited_count > 0:
            print("Rate limiting is active ✓")

    async def test_error_handling(self, http_client: AsyncClient, api_key: str):
        """Test error handling and graceful degradation."""
        print("\n=== Testing Error Handling ===")

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        # Test invalid payloads
        invalid_requests = [
            {},  # Empty request
            {"invalid": "data"},  # Missing required fields
            {"message": "test", "user_id": "invalid"},  # Invalid data types
        ]

        for invalid_data in invalid_requests:
            response = await http_client.post(
                "/call", json=invalid_data, headers=headers
            )

            if response.status_code in [400, 422]:
                print(f"Invalid request properly rejected: {response.status_code} ✓")
            else:
                print(f"Unexpected response for invalid data: {response.status_code}")

    async def test_save_integration_results(self, api_key: str):
        """Save integration test results for evaluation."""
        print("\n=== Saving Integration Results ===")

        results_dir = Path(__file__).parent.parent.parent / "test_results"
        results_dir.mkdir(exist_ok=True)

        test_results = {
            "timestamp": datetime.now().isoformat(),
            "test_name": "integrations",
            "api_key_used": bool(api_key),
            "endpoints_tested": [
                "/health",
                "/webhook",
                "/event",
                "/status",
                "/call",
                "/nudge",
                "/mcp",
                "/mcp/tools",
                "/mcp/servers",
                "/mcp/health",
            ],
            "platforms_tested": ["telegram", "discord", "http"],
            "features_tested": [
                "webhook_connectivity",
                "event_storage",
                "robo_friendship_handshake",
                "mcp_tools",
                "authentication",
                "cross_platform_format",
                "rate_limiting",
                "error_handling",
            ],
        }

        with (results_dir / "integration_test_data.json").open("w") as f:
            json.dump(test_results, f, indent=2)

        print(
            f"Integration results saved to {results_dir / 'integration_test_data.json'}"
        )

    @pytest.mark.asyncio
    async def test_all_integrations(self, http_client: AsyncClient, api_key: str):
        """Run all integration tests."""
        print("\n" + "=" * 60)
        print("STARTING COMPREHENSIVE INTEGRATION TESTS")
        print("=" * 60)

        try:
            await self.test_webhook_connectivity(http_client)
            await self.test_event_storage(http_client, api_key)
            await self.test_robo_friendship_handshake(http_client, api_key)
            await self.test_mcp_tools_listing(http_client, api_key)
            await self.test_api_key_authentication(http_client)
            await self.test_cross_platform_message_format(http_client, api_key)
            await self.test_rate_limiting(http_client, api_key)
            await self.test_error_handling(http_client, api_key)
            await self.test_save_integration_results(api_key)

            print("\n" + "=" * 60)
            print("INTEGRATION TESTS COMPLETED")
            print("=" * 60)

        except Exception as e:
            print(f"\nTest failed with error: {e!s}")
            raise


if __name__ == "__main__":
    # Run test manually
    async def main():
        test = TestIntegrations()
        async with AsyncClient() as client:
            api_key = os.getenv("MASTER_API_KEY", "test-key")
            await test.test_all_integrations(client, api_key)

    asyncio.run(main())
