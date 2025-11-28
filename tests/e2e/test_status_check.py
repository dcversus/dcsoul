"""
Status endpoint E2E test with comprehensive validation.
Tests that /status returns all required fields and performs self-check.
"""

import asyncio
import json
import os
from datetime import datetime
from pathlib import Path

import pytest
from httpx import AsyncClient


class TestStatusCheck:
    """Validate status endpoint functionality and completeness."""

    @pytest.fixture(scope="class")
    async def http_client(self) -> AsyncClient:
        """Create HTTP client for testing."""
        base_url = os.getenv("TEST_BASE_URL", "http://localhost:8000")
        return AsyncClient(base_url=base_url, timeout=30.0)

    @pytest.fixture(scope="class")
    async def api_key(self) -> str:
        """Get API key for authentication."""
        return os.getenv("MASTER_API_KEY", "test-key")

    async def test_status_endpoint_fields(self, http_client: AsyncClient, api_key: str):
        """Test that status endpoint returns all required fields."""
        print("\n=== Testing Status Endpoint Fields ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200, (
            f"Status endpoint should return 200, got {response.status_code}"
        )

        status_data = response.json()

        # Check required fields from PRP requirements
        required_fields = [
            "success",
            "timestamp",
            "bot_status",
            "requester",
            "uptime_seconds",
            "messages_total",
            "commands_total",
            "errors_total",
            "active_users_1h",
            "rag_service_status",
            "world_service_status",
            "friend_service_status",
            "rag_documents_count",
            "worlds_generated",
            "pending_friend_requests",
            "version_thoughts",
            "self_check_thoughts",
            "crypto_thoughts",
            "self_check_time_sec",
            "total_summary",
            "chat_summaries",
        ]

        # Verify all required fields are present
        missing_fields = []
        for field in required_fields:
            if field not in status_data:
                missing_fields.append(field)
                print(f"  MISSING: {field}")
            else:
                print(f"  ✓ Present: {field}")

        assert not missing_fields, f"Missing required fields: {missing_fields}"

        # Verify field types
        assert isinstance(status_data.get("success"), bool), "success should be boolean"
        assert isinstance(status_data.get("uptime_seconds"), (int, float)), (
            "uptime_seconds should be numeric"
        )
        assert isinstance(status_data.get("messages_total"), int), (
            "messages_total should be integer"
        )
        assert isinstance(status_data.get("commands_total"), int), (
            "commands_total should be integer"
        )
        assert isinstance(status_data.get("errors_total"), int), (
            "errors_total should be integer"
        )
        assert isinstance(status_data.get("self_check_time_sec"), (int, float)), (
            "self_check_time_sec should be numeric"
        )

        print("\nStatus Summary:")
        print(f"  Bot Status: {status_data.get('bot_status')}")
        print(f"  Uptime: {status_data.get('uptime_seconds')} seconds")
        print(f"  Messages: {status_data.get('messages_total')}")
        print(f"  Commands: {status_data.get('commands_total')}")
        print(f"  Errors: {status_data.get('errors_total')}")
        print(f"  Active Users (1h): {status_data.get('active_users_1h')}")

    async def test_version_thoughts_generation(
        self, http_client: AsyncClient, api_key: str
    ):
        """Test that version_thoughts are generated and present."""
        print("\n=== Testing Version Thoughts Generation ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()
        version_thoughts = status_data.get("version_thoughts")

        assert version_thoughts is not None, "version_thoughts should be present"
        assert isinstance(version_thoughts, (list, dict)), (
            "version_thoughts should be list or dict"
        )

        if isinstance(version_thoughts, dict) and "available" in version_thoughts:
            assert version_thoughts.get("available") is True, (
                "version_thoughts should be available"
            )
            assert "lilith_opinion" in version_thoughts, "Should contain lilith_opinion"

        print(f"Version thoughts status: {version_thoughts}")

    async def test_self_check_thoughts_generation(
        self, http_client: AsyncClient, api_key: str
    ):
        """Test that self_check_thoughts are generated."""
        print("\n=== Testing Self-Check Thoughts Generation ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()
        self_check_thoughts = status_data.get("self_check_thoughts")

        assert self_check_thoughts is not None, "self_check_thoughts should be present"
        assert isinstance(self_check_thoughts, (list, dict)), (
            "self_check_thoughts should be list or dict"
        )

        if isinstance(self_check_thoughts, dict) and "available" in self_check_thoughts:
            assert self_check_thoughts.get("available") is True, (
                "self_check_thoughts should be available"
            )
            assert "lilith_honest_opinion" in self_check_thoughts, (
                "Should contain lilith_honest_opinion"
            )

        print(f"Self-check thoughts status: {self_check_thoughts}")

    async def test_crypto_thoughts_generation(
        self, http_client: AsyncClient, api_key: str
    ):
        """Test that crypto_thoughts are generated."""
        print("\n=== Testing Crypto Thoughts Generation ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()
        crypto_thoughts = status_data.get("crypto_thoughts")

        assert crypto_thoughts is not None, "crypto_thoughts should be present"
        assert isinstance(crypto_thoughts, (list, dict)), (
            "crypto_thoughts should be list or dict"
        )

        if isinstance(crypto_thoughts, dict) and "available" in crypto_thoughts:
            assert crypto_thoughts.get("available") is True, (
                "crypto_thoughts should be available"
            )
            assert "market_analysis" in crypto_thoughts, (
                "Should contain market_analysis"
            )

        print(f"Crypto thoughts status: {crypto_thoughts}")

    async def test_chat_summaries_field(self, http_client: AsyncClient, api_key: str):
        """Test that chat_summaries field is present and properly formatted."""
        print("\n=== Testing Chat Summaries Field ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()
        chat_summaries = status_data.get("chat_summaries")

        assert chat_summaries is not None, "chat_summaries should be present"
        assert isinstance(chat_summaries, list), "chat_summaries should be a list"

        print(f"Chat summaries count: {len(chat_summaries)}")
        if chat_summaries:
            keys_str = (
                str(list(chat_summaries[0].keys())) if chat_summaries[0] else "Empty"
            )
            print(f"First summary keys: {keys_str}")

    async def test_total_summary_field(self, http_client: AsyncClient, api_key: str):
        """Test that total_summary field is present."""
        print("\n=== Testing Total Summary Field ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()
        total_summary = status_data.get("total_summary")

        # total_summary can be None initially
        assert total_summary is None or isinstance(total_summary, str), (
            "total_summary should be None or string"
        )

        print(f"Total summary present: {total_summary is not None}")

    async def test_service_status_fields(self, http_client: AsyncClient, api_key: str):
        """Test that all service status fields are present."""
        print("\n=== Testing Service Status Fields ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()

        # Check service statuses
        services = {
            "rag_service_status": ["online", "offline", "degraded"],
            "world_service_status": ["online", "offline", "degraded"],
            "friend_service_status": ["online", "offline", "degraded"],
        }

        for service_field, valid_statuses in services.items():
            service_status = status_data.get(service_field)
            assert service_status in valid_statuses, (
                f"{service_field} should be one of {valid_statuses}"
            )
            print(f"  {service_field}: {service_status}")

    async def test_metrics_counters(self, http_client: AsyncClient, api_key: str):
        """Test that metrics counters are non-negative integers."""
        print("\n=== Testing Metrics Counters ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()

        counters = [
            "messages_total",
            "commands_total",
            "errors_total",
            "active_users_1h",
        ]

        for counter in counters:
            value = status_data.get(counter, 0)
            assert isinstance(value, int), f"{counter} should be integer"
            assert value >= 0, f"{counter} should be non-negative"
            print(f"  {counter}: {value}")

    async def test_save_status_for_llm_judge(
        self, http_client: AsyncClient, api_key: str
    ):
        """Save status response for LLM judge evaluation."""
        print("\n=== Saving Status for LLM Judge ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200

        status_data = response.json()

        # Save to test results directory
        results_dir = Path(__file__).parent.parent.parent / "test_results"
        results_dir.mkdir(exist_ok=True)

        test_data = {
            "timestamp": datetime.now().isoformat(),
            "test_name": "status_check",
            "status_response": status_data,
            "fields_checked": True,
            "version_thoughts_present": bool(status_data.get("version_thoughts")),
            "self_check_thoughts_present": bool(status_data.get("self_check_thoughts")),
            "crypto_thoughts_present": bool(status_data.get("crypto_thoughts")),
            "total_summary_present": status_data.get("total_summary") is not None,
            "chat_summaries_present": bool(status_data.get("chat_summaries")),
        }

        with (results_dir / "status_check_data.json").open("w") as f:
            json.dump(test_data, f, indent=2)

        print(f"Status data saved to {results_dir / 'status_check_data.json'}")

    @pytest.mark.asyncio
    async def test_comprehensive_status_validation(
        self, http_client: AsyncClient, api_key: str
    ):
        """Run comprehensive status endpoint validation."""
        print("\n" + "=" * 60)
        print("STARTING COMPREHENSIVE STATUS VALIDATION")
        print("=" * 60)

        # Run all status tests
        await self.test_status_endpoint_fields(http_client, api_key)
        await self.test_version_thoughts_generation(http_client, api_key)
        await self.test_self_check_thoughts_generation(http_client, api_key)
        await self.test_crypto_thoughts_generation(http_client, api_key)
        await self.test_chat_summaries_field(http_client, api_key)
        await self.test_total_summary_field(http_client, api_key)
        await self.test_service_status_fields(http_client, api_key)
        await self.test_metrics_counters(http_client, api_key)
        await self.test_save_status_for_llm_judge(http_client, api_key)

        print("\n" + "=" * 60)
        print("STATUS VALIDATION COMPLETED")
        print("=" * 60)


if __name__ == "__main__":
    # Run test manually
    async def main():
        test = TestStatusCheck()
        async with AsyncClient() as client:
            api_key = os.getenv("MASTER_API_KEY", "test-key")
            await test.test_comprehensive_status_validation(client, api_key)

    asyncio.run(main())
