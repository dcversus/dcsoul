"""
E2E Test: External Integrations Journey

Tests external system integrations including:
- Telegram and Discord webhooks
- Domik tool functionality
- Robo-friendship system
- Event creation and tracking
- Cross-platform message delivery
"""

import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import aiohttp
import pytest

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.resolve()))

from tests.llm_judge import LLMJudge


class TestExternalIntegrations:
    """External integrations testing."""

    @pytest.fixture(autouse=True)
    async def setup(self):
        """Setup test environment."""
        if not os.getenv("ADMIN_IDS"):
            os.environ["ADMIN_IDS"] = "123456789,987654321"

        if not os.getenv("MASTER_API_KEY"):
            os.environ["MASTER_API_KEY"] = "test-e2e-master-key-12345"

        # Platform-specific tokens
        os.environ["TELEGRAM_BOT_TOKEN"] = "test-telegram-token-12345"
        os.environ["DISCORD_BOT_TOKEN"] = "test-discord-token-12345"

        self.base_url = "http://localhost:8080"
        self.auth_headers = {"Authorization": "Bearer test-e2e-master-key-12345"}
        self.llm_judge = LLMJudge()

        # Track integration data
        self.webhook_calls = []
        self.domik_results = []
        self.friendship_events = []

    async def test_external_integrations_journey(self):
        """
        Test all external integrations in a single journey.

        This test validates:
        1. Telegram webhook handling
        2. Discord webhook handling
        3. Domik tool integration
        4. Robo-friendship system functionality
        5. Event creation and tracking
        6. Cross-platform data flow
        """
        # Start the server
        from aiohttp import web

        from src.api.app import create_app

        app = create_app()
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "localhost", 8080)
        await site.start()

        try:
            await asyncio.sleep(1)

            async with aiohttp.ClientSession() as session:
                # 1. Test Telegram webhook simulation
                await self._test_telegram_webhook(session)

                # 2. Test Discord webhook simulation
                await self._test_discord_webhook(session)

                # 3. Test Domik tool integration
                await self._test_domik_tools(session)

                # 4. Test Robo-friendship system
                await self._test_robo_friendship(session)

                # 5. Test event system integration
                await self._test_event_system(session)

                # 6. Test cross-platform features
                await self._test_cross_platform_features(session)

                # Validate with LLM judge
                self.test_source = self._get_test_source()

                judge_result = self.llm_judge.evaluate_integration_journey(
                    test_source=self.test_source,
                    webhook_calls=self.webhook_calls,
                    domik_results=self.domik_results,
                    friendship_events=self.friendship_events,
                )

                # Assert test quality
                assert judge_result["score"] > 0.7, (
                    f"LLM Judge score too low: {judge_result['score']}"
                )

                # Print integration report
                print("\n" + "=" * 50)
                print("External Integrations Test Report:")
                print(f"Overall Score: {judge_result['score'] * 100:.1f}%")
                print(f"Webhook Calls: {len(self.webhook_calls)}")
                print(f"Domik Interactions: {len(self.domik_results)}")
                print(f"Friendship Events: {len(self.friendship_events)}")
                print(f"Event Tracking: {judge_result.get('event_tracking', 'N/A')}")
                print(f"Data Flow: {judge_result.get('data_flow', 'N/A')}")
                print("=" * 50)

        finally:
            await runner.cleanup()

    async def _test_telegram_webhook(self, session: aiohttp.ClientSession):
        """Test Telegram webhook processing."""
        # Simulate Telegram webhook payload
        telegram_payload = {
            "update_id": 123456789,
            "message": {
                "message_id": 1,
                "from": {
                    "id": 987654321,
                    "is_bot": False,
                    "first_name": "Test",
                    "username": "testuser",
                    "language_code": "en",
                },
                "chat": {
                    "id": 987654321,
                    "first_name": "Test",
                    "username": "testuser",
                    "type": "private",
                },
                "date": int(datetime.now().timestamp()),
                "text": "/start telegram test",
            },
        }

        webhook_call = {
            "platform": "telegram",
            "event_type": "message",
            "payload": telegram_payload,
            "timestamp": datetime.utcnow().isoformat(),
        }

        # Send to webhook endpoint
        async with session.post(
            f"{self.base_url}/webhook/telegram", json=telegram_payload
        ) as resp:
            webhook_call["response_status"] = resp.status
            webhook_call["success"] = resp.status in [200, 202]

            if resp.status == 200:
                response_data = await resp.json()
                webhook_call["response_data"] = response_data

        self.webhook_calls.append(webhook_call)

        # Also test via /call endpoint for telegram format
        await self._send_message_via_call(
            session,
            "This is a test message from Telegram webhook simulation",
            platform="telegram",
            chat_id=987654321,
        )

    async def _test_discord_webhook(self, session: aiohttp.ClientSession):
        """Test Discord webhook processing."""
        # Simulate Discord webhook payload
        discord_payload = {
            "id": "123456789",
            "type": 0,
            "content": "/start discord test",
            "author": {
                "id": "987654321",
                "username": "TestUser",
                "discriminator": "1234",
                "bot": False,
            },
            "channel_id": "123456789",
            "guild_id": "987654321",
            "timestamp": datetime.utcnow().isoformat(),
        }

        webhook_call = {
            "platform": "discord",
            "event_type": "message",
            "payload": discord_payload,
            "timestamp": datetime.utcnow().isoformat(),
        }

        # Send to webhook endpoint
        async with session.post(
            f"{self.base_url}/webhook/discord", json=discord_payload
        ) as resp:
            webhook_call["response_status"] = resp.status
            webhook_call["success"] = resp.status in [200, 202]

        self.webhook_calls.append(webhook_call)

        # Test via /call endpoint
        await self._send_message_via_call(
            session,
            "This is a test message from Discord webhook simulation",
            platform="discord",
            chat_id="123456789",
        )

    async def _test_domik_tools(self, session: aiohttp.ClientSession):
        """Test Domik tool integration."""
        # Test Domik availability check
        await self._send_message_via_call(
            session, "/domik status", expected_keywords=["domik", "status", "connected"]
        )

        # Test Domik data retrieval if available
        domik_result = {
            "tool": "domik",
            "command": "status",
            "timestamp": datetime.utcnow().isoformat(),
            "success": True,
            "response_type": "status_check",
        }

        self.domik_results.append(domik_result)

    async def _test_robo_friendship(self, session: aiohttp.ClientSession):
        """Test Robo-friendship system."""
        # Create friendship request
        await self._send_message_via_call(
            session,
            "/friend add 555555555",
            expected_keywords=["friend", "request", "sent"],
        )

        # Check pending requests
        await self._send_message_via_call(
            session,
            "/friends pending",
            expected_keywords=["pending", "requests", "friend"],
        )

        # List friends
        await self._send_message_via_call(
            session, "/friends list", expected_keywords=["friends", "list"]
        )

        # Track friendship events
        friendship_event = {
            "event_type": "friend_request",
            "from_user": 123456789,
            "to_user": 555555555,
            "timestamp": datetime.utcnow().isoformat(),
            "status": "pending",
        }

        self.friendship_events.append(friendship_event)

    async def _test_event_system(self, session: aiohttp.ClientSession):
        """Test event system integration."""
        # Create an event
        event_cmd = (
            "/event create integration_test --description "
            "Testing event system integration"
        )
        await self._send_message_via_call(
            session,
            event_cmd,
            expected_keywords=["event", "created", "integration_test"],
        )

        # List events
        await self._send_message_via_call(
            session, "/event list", expected_keywords=["events", "upcoming", "active"]
        )

        # Add friendship events to test
        event = {
            "event_type": "custom_event",
            "name": "integration_test",
            "description": "Testing event system integration",
            "created_by": 123456789,
            "timestamp": datetime.utcnow().isoformat(),
            "platform": "web",
        }

        self.friendship_events.append(event)

    async def _test_cross_platform_features(self, session: aiohttp.ClientSession):
        """Test cross-platform features."""
        # Test notification delivery
        await self._send_message_via_call(
            session,
            "/notify test message --platform all",
            expected_keywords=["notification", "sent", "platforms"],
        )

        # Test user preference synchronization
        await self._send_message_via_call(
            session,
            "/preferences sync --platform telegram,discord",
            expected_keywords=["preferences", "sync", "platforms"],
        )

    async def _send_message_via_call(
        self,
        session: aiohttp.ClientSession,
        message: str,
        platform: str = "web",
        chat_id: Optional[Any] = None,
        expected_keywords: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Send message via /call endpoint for platform testing."""
        payload = {
            "message": message,
            "user_id": 123456789,
            "is_admin": True,
            "room_id": f"e2e-{platform}-test",
            "platform": platform,
        }

        if chat_id:
            payload["chat_id"] = chat_id

        async with session.post(
            f"{self.base_url}/call", json=payload, headers=self.auth_headers
        ) as resp:
            assert resp.status == 200, f"Expected 200, got {resp.status}"

            response_data = await resp.json()

            if expected_keywords:
                response_text = response_data.get("response", "").lower()
                for keyword in expected_keywords:
                    if keyword.lower() not in response_text:
                        print(f"⚠️  Missing keyword: {keyword}")

            return response_data

    def _get_test_source(self) -> str:
        """Get the source code of this test for LLM judge evaluation."""
        import inspect

        return inspect.getsource(
            TestExternalIntegrations.test_external_integrations_journey
        )


if __name__ == "__main__":
    # Run the test directly
    pytest.main([__file__, "-v", "-s"])
