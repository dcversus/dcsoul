"""
E2E Test: Real Conversation Testing with Memory and VAD

This test validates:
- Real message processing via /call endpoint
- Memory storage and retrieval across conversation
- VAD emotion detection and responses
- User isolation (different users have separate conversations)
- Bot maintains conversation context

MARKERS: Unique identifiers to verify memory persistence
"""

import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import aiohttp
import pytest

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.resolve()))


class TestRealConversation:
    """Test real conversation flows with actual bot logic."""

    @pytest.fixture(autouse=True)
    async def setup(self):
        """Setup for real conversation testing."""
        self.bot_url = os.getenv("BOT_URL", "http://localhost:8000")
        self.api_key = os.getenv("MASTER_API_KEY")

        # Unique test session markers
        self.test_session = f"REAL_TEST_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Different users for isolation testing
        self.users = {
            "alice": {
                "id": "111111111",
                "name": "Alice",
                "profession": "data scientist",
                "marker": f"ALICE_SECRET_{self.test_session}",
            },
            "bob": {
                "id": "222222222",
                "name": "Bob",
                "profession": "software engineer",
                "marker": f"BOB_SECRET_{self.test_session}",
            },
        }

        if not self.api_key:
            pytest.skip("MASTER_API_KEY required for real testing")

    async def _send_message(
        self,
        session: aiohttp.ClientSession,
        user_id: str,
        message: str,
        command: Optional[str] = None,
    ) -> dict:
        """Send message via /call endpoint (no fake context)."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {"user_id": user_id, "message": message}

        if command:
            payload["command"] = command

        async with session.post(
            f"{self.bot_url}/call", json=payload, headers=headers
        ) as resp:
            assert resp.status == 200, f"Message failed: {message[:50]}..."
            return await resp.json()

    async def _get_internal_state(self, session: aiohttp.ClientSession) -> dict:
        """Get internal state via /status (minimal usage)."""
        headers = {"Authorization": f"Bearer {self.api_key}"}

        async with session.get(f"{self.bot_url}/status", headers=headers) as resp:
            assert resp.status == 200
            return await resp.json()

    async def test_memory_persistence_across_conversation(self):
        """
        Test memory persistence through natural conversation.
        """
        print("\n=== Testing Memory Persistence ===")

        async with aiohttp.ClientSession() as session:
            # Alice introduces herself with a unique marker
            intro_msg = (
                f"Hi! I'm Alice, a {self.users['alice']['profession']} from Seattle. "
                f"My special project code is {self.users['alice']['marker']}. "
                "I have a cat named Luna who loves to sleep on my keyboard."
            )

            resp = await self._send_message(
                session, self.users["alice"]["id"], intro_msg
            )
            print(f"Alice: {intro_msg[:60]}...")
            print(f"Bot: {resp.get('response', '')[:100]}...")
            assert len(resp.get("response", "")) > 10, "Should respond meaningfully"

            # Continue conversation about her cat
            cat_msg = (
                "Luna is such a mischievous cat! "
                "She knocked over my coffee three times this morning."
            )
            resp = await self._send_message(session, self.users["alice"]["id"], cat_msg)
            print(f"\nAlice about cat: {cat_msg[:60]}...")
            print(f"Bot: {resp.get('response', '')[:100]}...")

            # Ask bot to recall information
            recall_msg = "What do you remember about me and my cat?"
            resp = await self._send_message(
                session, self.users["alice"]["id"], recall_msg
            )
            resp_text = resp.get("response", "").lower()

            # Should remember both Alice's profession and her cat
            assert any(
                word in resp_text
                for word in [
                    "alice",
                    "data scientist",
                    "seattle",
                    "luna",
                    "cat",
                    "coffee",
                ]
            ), f"Should remember Alice's details: {resp_text}"

            print(f"\n✅ Bot remembered: {resp_text[:100]}...")

    async def test_emotional_vad_responses(self):
        """
        Test VAD (Valence-Arousal-Dominance) emotion detection.
        """
        print("\n=== Testing VAD Emotion Detection ===")

        async with aiohttp.ClientSession() as session:
            # Send excited message with emotional words
            profession = self.users["bob"]["profession"]
            excited_msg = (
                f"I'M SO EXCITED! 🎉 I got promoted to Senior {profession}! "
                "This is AMAZING and I feel absolutely FANTASTIC! "
                "Salary increased by 40%! "
                f"I need to celebrate VAD_EMOTION_TEST_{self.test_session}!"
            )

            resp = await self._send_message(
                session, self.users["bob"]["id"], excited_msg
            )
            resp_text = resp.get("response", "").lower()

            # Should detect and respond to excitement
            assert any(
                word in resp_text
                for word in [
                    "congratulations",
                    "excited",
                    "happy",
                    "amazing",
                    "fantastic",
                    "wonderful",
                    "great",
                    "celebrate",
                ]
            ), f"Should detect excitement: {resp_text}"

            print(f"\nBob (excited): {excited_msg[:60]}...")
            print(f"Bot VAD response: {resp_text[:100]}...")

            # Send worried message
            worried_msg = (
                "I'm worried about the new responsibilities. "
                "What if I can't handle the pressure? This is stressful."
            )

            resp = await self._send_message(
                session, self.users["bob"]["id"], worried_msg
            )
            resp_text = resp.get("response", "").lower()

            # Should detect worry/concern
            assert any(
                word in resp_text
                for word in [
                    "worried",
                    "stressful",
                    "pressure",
                    "concern",
                    "handle",
                    "capable",
                    "support",
                    "anxious",
                ]
            ), f"Should detect worry: {resp_text}"

            print(f"\nBob (worried): {worried_msg[:60]}...")
            print(f"Bot empathetic response: {resp_text[:100]}...")

    async def test_user_isolation(self):
        """
        Test that different users have separate conversation contexts.
        """
        print("\n=== Testing User Isolation ===")

        async with aiohttp.ClientSession() as session:
            # Alice stores a secret
            alice_secret = (
                f"Alice knows about SECRET_PROJECT_{self.test_session} at work"
            )
            resp = await self._send_message(
                session, self.users["alice"]["id"], alice_secret
            )
            assert "response" in resp

            # Bob stores a different secret
            bob_secret = (
                f"Bob is learning SECRET_SKILL_{self.test_session} in his free time"
            )
            resp = await self._send_message(
                session, self.users["bob"]["id"], bob_secret
            )
            assert "response" in resp

            # Alice tries to access Bob's secret - should not find it
            search_msg = f"What do you know about SECRET_SKILL_{self.test_session}?"
            resp = await self._send_message(
                session, self.users["alice"]["id"], search_msg
            )
            resp_text = resp.get("response", "").lower()

            # Should not find Bob's secret
            assert f"secret_skill_{self.test_session.lower()}" not in resp_text, (
                f"Alice shouldn't see Bob's secret: {resp_text}"
            )

            # Bob searches for his own secret - should find it
            search_msg = f"Tell me about SECRET_SKILL_{self.test_session}"
            resp = await self._send_message(
                session, self.users["bob"]["id"], search_msg
            )
            resp_text = resp.get("response", "").lower()

            # Should mention the secret or indicate remembering
            assert (
                f"secret_skill_{self.test_session.lower()}" in resp_text
                or "remember" in resp_text
                or "learning" in resp_text
            ), f"Bob should find his own secret: {resp_text}"

            print("✅ User isolation working correctly")

    async def test_memory_search_functionality(self):
        """
        Test memory search and retrieval through conversation.
        """
        print("\n=== Testing Memory Search ===")

        async with aiohttp.ClientSession() as session:
            # Store multiple related memories
            memories = [
                "Planning Tokyo trip next summer. Want to visit Shibuya and Akihabara.",
                "Budget for Tokyo trip is about $5000 including flights and hotel.",
                "Should look into Japan Rail Pass for traveling between cities.",
                f"Book trip under REFERENCE_{self.test_session} for tracking.",
            ]

            # Store memories through conversation
            for memory in memories:
                resp = await self._send_message(
                    session, self.users["alice"]["id"], memory
                )
                assert "response" in resp
                print(f"Stored: {memory[:50]}...")

            # Search for specific memories
            searches = [
                ("Tokyo planning", "Should mention Tokyo, Shibuya, Akihabara"),
                (f"REFERENCE_{self.test_session}", "Should find tracking reference"),
                ("Japan Rail Pass", "Should remember rail pass suggestion"),
                ("trip budget", "Should mention $5000 budget"),
            ]

            for search_query, _expectation in searches:
                resp = await self._send_message(
                    session,
                    self.users["alice"]["id"],
                    f"/search {search_query}",
                    "/search",
                )
                resp_text = resp.get("response", "").lower()

                assert any(
                    word in resp_text
                    for word in [search_query.lower(), "found", "remember", "results"]
                ), f"Search for '{search_query}' failed: {resp_text}"

                print(f"✅ Search '{search_query}': Found memories")

    async def test_conversation_context_maintenance(self):
        """
        Test that bot maintains context across multiple messages.
        """
        print("\n=== Testing Conversation Context ===")

        async with aiohttp.ClientSession() as session:
            # Start a story/activity
            story_steps = [
                "I started learning Python programming last month.",
                "Currently working on a data analysis project using pandas.",
                "The project involves analyzing customer feedback from our app.",
                "I'm struggling with data visualization though - any suggestions?",
            ]

            # Build conversation context
            for i, step in enumerate(story_steps, 1):
                resp = await self._send_message(session, self.users["bob"]["id"], step)
                print(f"Step {i}: {step[:50]}...")
                print(f"Bot: {resp.get('response', '')[:80]}...")

            # Ask for summary/context retrieval
            summary_request = (
                "Based on our conversation, what am I working on "
                "and what's my challenge?"
            )
            resp = await self._send_message(
                session, self.users["bob"]["id"], summary_request
            )
            resp_text = resp.get("response", "").lower()

            # Should remember the conversation context
            assert any(
                word in resp_text
                for word in [
                    "python",
                    "programming",
                    "data",
                    "analysis",
                    "pandas",
                    "customer",
                    "feedback",
                    "visualization",
                    "challenge",
                ]
            ), f"Should maintain conversation context: {resp_text}"

            print(f"\n✅ Context maintained: {resp_text[:100]}...")

    async def test_joke_and_humor_interaction(self):
        """
        Test joke generation and humor detection.
        """
        print("\n=== Testing Joke/Humor Interaction ===")

        async with aiohttp.ClientSession() as session:
            # Request a programming joke
            joke_request = "/joke programming"
            resp = await self._send_message(
                session, self.users["alice"]["id"], joke_request, "/joke"
            )

            joke_text = resp.get("response", "")
            assert len(joke_text) > 20, "Should return a substantial joke"

            print(f"Generated joke: {joke_text[:100]}...")

            # React to the joke with laughter
            laugh_response = "Haha that's hilarious! 😄 Tell me another one!"
            resp = await self._send_message(
                session, self.users["alice"]["id"], laugh_response
            )
            resp_text = resp.get("response", "").lower()

            # Should acknowledge humor
            assert any(
                word in resp_text
                for word in [
                    "glad",
                    "happy",
                    "enjoyed",
                    "laugh",
                    "funny",
                    "another",
                    "here's",
                    "glad you liked",
                ]
            ), f"Should respond to humor: {resp_text}"

            print(f"✅ Humor interaction: {resp_text[:100]}...")

    async def test_internal_state_verification(self):
        """
        Use /status minimally to verify internal state changes.
        """
        print("\n=== Testing Internal State (Minimal /status usage) ===")

        async with aiohttp.ClientSession() as session:
            # Get initial state
            initial_state = await self._get_internal_state(session)
            initial_uptime = initial_state.get("uptime", 0)
            print(f"Initial uptime: {initial_uptime}s")

            # Send some messages
            test_messages = [
                "Testing internal state",
                f"STATE_TEST_{self.test_session} marker",
                "Another message for state tracking",
            ]

            for msg in test_messages:
                await self._send_message(session, self.users["bob"]["id"], msg)

            # Check if state changed (uptime should have increased)
            final_state = await self._get_internal_state(session)
            final_uptime = final_state.get("uptime", 0)

            # Uptime should have increased
            assert final_uptime >= initial_uptime, "Uptime should increase"
            uptime_diff = final_uptime - initial_uptime

            print(f"Final uptime: {final_uptime}s (+{uptime_diff}s)")
            print("✅ Internal state tracking working")

            # Check if bot is still healthy
            bot_status = final_state.get("bot_status", {})
            assert bot_status != "error", "Bot should not be in error state"


if __name__ == "__main__":
    # Run with: python -m pytest tests/e2e/test_real_conversation.py -v -s
    pytest.main([__file__, "-v", "-s"])
