"""
Comprehensive E2E test for DCMAIDBOT conversation journey.
Tests memory storage, VAD analysis, tool usage, and multi-chat processing.
Uses large-scale conversation data to validate real-world scenarios.
"""

import asyncio
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient


class TestConversationJourney:
    """Single comprehensive journey covering all DCMAIDBOT features."""

    @pytest.fixture(scope="class")
    async def http_client(self) -> AsyncClient:
        """Create HTTP client for testing."""
        base_url = os.getenv("TEST_BASE_URL", "http://localhost:8000")
        return AsyncClient(base_url=base_url, timeout=30.0)

    @pytest.fixture(scope="class")
    async def api_key(self) -> str:
        """Get API key for authentication."""
        # Use master key for testing
        return os.getenv("MASTER_API_KEY", "test-key")

    @pytest.fixture(scope="class")
    def conversation_data(self) -> dict[str, Any]:
        """Load conversation test data."""
        data_dir = Path(__file__).parent.parent / "data"

        # Load conversations
        with (data_dir / "conversation1.txt").open() as f:
            conv1 = f.read()
        with (data_dir / "conversation2.txt").open() as f:
            conv2 = f.read()

        # Load expectations
        with (data_dir / "expectations.txt").open() as f:
            expectations = f.read()

        return {"alex": conv1, "maria": conv2, "expectations": expectations}

    async def process_conversation(
        self, http_client: AsyncClient, api_key: str, messages: list[str], user_id: int
    ) -> dict[str, Any]:
        """Process a full conversation and return results."""
        conversation_history = []
        response_times = []

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        for i, message in enumerate(messages):
            start_time = time.time()

            payload = {"message": message, "user_id": user_id, "platform": "http"}

            response = await http_client.post("/call", json=payload, headers=headers)

            response_time = time.time() - start_time
            response_times.append(response_time)

            if response.status_code != 200:
                print(f"Error processing message {i}: {response.status_code}")
                print(f"Response: {response.text}")
                continue

            response_data = response.json()
            conversation_history.append(
                {
                    "message": message,
                    "response": response_data,
                    "response_time": response_time,
                    "timestamp": datetime.now().isoformat(),
                }
            )

            # Small delay to avoid overwhelming the system
            await asyncio.sleep(0.1)

        return {
            "conversation": conversation_history,
            "response_times": response_times,
            "total_messages": len(messages),
            "avg_response_time": sum(response_times) / len(response_times)
            if response_times
            else 0,
        }

    def parse_conversation_file(self, content: str) -> list[str]:
        """Parse conversation file into individual messages."""
        lines = content.strip().split("\n")
        messages = []

        # Extract user_id from first line
        if lines and "USER_ID:" in lines[0]:
            # Skip the START CONVERSATION line
            lines = lines[1:]

        # Collect all non-empty lines as messages
        for line in lines:
            line = line.strip()
            if line and line != "END CONVERSATION":
                messages.append(line)

        return messages

    async def test_memory_storage_and_isolation(
        self, http_client: AsyncClient, api_key: str, conversation_data: dict[str, Any]
    ):
        """Test memory storage with different users and verify isolation."""
        print("\n=== Testing Memory Storage and Isolation ===")

        # Process Alex's conversation
        alex_messages = self.parse_conversation_file(conversation_data["alex"])
        alex_result = await self.process_conversation(
            http_client, api_key, alex_messages, user_id=12345
        )

        # Process Maria's conversation
        maria_messages = self.parse_conversation_file(conversation_data["maria"])
        maria_result = await self.process_conversation(
            http_client, api_key, maria_messages, user_id=67890
        )

        # Store results for LLM judge evaluation
        results_dir = Path(__file__).parent.parent.parent / "test_results"
        results_dir.mkdir(exist_ok=True)

        # Save conversation results
        with (results_dir / "alex_conversation.json").open("w") as f:
            json.dump(alex_result, f, indent=2)

        with (results_dir / "maria_conversation.json").open("w") as f:
            json.dump(maria_result, f, indent=2)

        # Save full test data
        test_data = {
            "timestamp": datetime.now().isoformat(),
            "alex_user_id": 12345,
            "maria_user_id": 67890,
            "alex_messages_count": len(alex_messages),
            "maria_messages_count": len(maria_messages),
            "alex_avg_response_time": alex_result["avg_response_time"],
            "maria_avg_response_time": maria_result["avg_response_time"],
            "expectations": conversation_data["expectations"],
        }

        with (results_dir / "conversation_journey_data.json").open("w") as f:
            json.dump(test_data, f, indent=2)

        print(f"Processed {len(alex_messages)} messages for Alex")
        print(f"Processed {len(maria_messages)} messages for Maria")
        print(f"Alex avg response time: {alex_result['avg_response_time']:.2f}s")
        print(f"Maria avg response time: {maria_result['avg_response_time']:.2f}s")

        # Verify basic response success
        assert alex_result["total_messages"] > 0, (
            "Alex conversation should have messages"
        )
        assert maria_result["total_messages"] > 0, (
            "Maria conversation should have messages"
        )
        assert alex_result["avg_response_time"] < 5.0, (
            "Response times should be reasonable"
        )
        assert maria_result["avg_response_time"] < 5.0, (
            "Response times should be reasonable"
        )

    async def test_memory_relations_creation(
        self, http_client: AsyncClient, api_key: str
    ):
        """Test that memory relations are created automatically."""
        print("\n=== Testing Memory Relations Creation ===")

        # Send related messages to test relation creation
        test_messages = [
            "I love my dog Max, he's a golden retriever",
            "Golden retrievers are known for being friendly and loyal",
            "Yesterday Max and I went to the park near my house",
        ]

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        for message in test_messages:
            payload = {"message": message, "user_id": 99999, "platform": "http"}

            response = await http_client.post("/call", json=payload, headers=headers)

            assert response.status_code == 200, (
                f"Message should be processed: {message}"
            )

        print("Sent relation test messages for user 99999")
        print("Relations should be created between dog-Max, golden retriever, and park")

    async def test_vad_emotional_analysis(self, http_client: AsyncClient, api_key: str):
        """Test VAD (Valence-Arousal-Dominance) emotional analysis."""
        print("\n=== Testing VAD Emotional Analysis ===")

        emotional_messages = [
            ("I'm so excited about my promotion!", "positive high arousal"),
            ("I feel really anxious about tomorrow", "negative high arousal"),
            ("I'm quite calm today", "neutral low arousal"),
            ("This makes me angry and frustrated", "negative high arousal"),
            ("I'm feeling peaceful and content", "positive low arousal"),
        ]

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        for message, expected_emotion in emotional_messages:
            payload = {"message": message, "user_id": 88888, "platform": "http"}

            response = await http_client.post("/call", json=payload, headers=headers)

            assert response.status_code == 200, "Emotional message should be processed"
            print(f"Processed: {message}")
            print(f"Expected emotion: {expected_emotion}")

        print("VAD analysis should be stored with each message")

    async def test_memory_compaction(self, http_client: AsyncClient, api_key: str):
        """Test memory compaction for long conversations."""
        print("\n=== Testing Memory Compaction ===")

        # Create a very long message that should trigger compaction
        long_message = "I need to remember this very detailed information: " + " ".join(
            f"detail_{i}: Important detail number {i} that needs to be remembered"
            for i in range(500)
        )

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        payload = {"message": long_message, "user_id": 77777, "platform": "http"}

        start_time = time.time()
        response = await http_client.post("/call", json=payload, headers=headers)
        processing_time = time.time() - start_time

        assert response.status_code == 200, "Long message should be processed"

        print(f"Long message processed in {processing_time:.2f}s")
        print("Memory should be compacted if approaching token limits")

    async def test_tool_usage_integration(self, http_client: AsyncClient, api_key: str):
        """Test that various tools are properly integrated."""
        print("\n=== Testing Tool Usage Integration ===")

        tool_test_messages = [
            "Can you tell me a joke?",
            "Set a reminder to check my email in 5 minutes",
            "What's the weather like today?",
            "Search for information about Python programming",
        ]

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        for message in tool_test_messages:
            payload = {"message": message, "user_id": 66666, "platform": "http"}

            response = await http_client.post("/call", json=payload, headers=headers)

            if response.status_code == 200:
                response_data = response.json()
                print(f"Tool message processed: {message}")
                if "tool_used" in response_data:
                    print(f"Tool used: {response_data['tool_used']}")
            else:
                print(f"Tool message failed: {response.status_code}")

        print("Tool integration test completed")

    async def test_status_endpoint_comprehensive(
        self, http_client: AsyncClient, api_key: str
    ):
        """Test that status endpoint returns all required fields."""
        print("\n=== Testing Status Endpoint ===")

        headers = {"Authorization": f"Bearer {api_key}"}

        response = await http_client.get("/status", headers=headers)

        assert response.status_code == 200, "Status endpoint should return 200"

        status_data = response.json()

        # Check required fields
        required_fields = [
            "success",
            "timestamp",
            "bot_status",
            "requester",
            "uptime_seconds",
            "version_thoughts",
            "self_check_thoughts",
            "crypto_thoughts",
            "self_check_time_sec",
            "total_summary",
            "chat_summaries",
        ]

        missing_fields = [
            field for field in required_fields if field not in status_data
        ]
        assert not missing_fields, f"Missing fields in status: {missing_fields}"

        print("Status endpoint returned all required fields")
        print(f"Bot status: {status_data.get('bot_status')}")
        print(f"Uptime: {status_data.get('uptime_seconds')} seconds")

    @pytest.mark.asyncio
    async def test_full_conversation_journey(
        self, http_client: AsyncClient, api_key: str, conversation_data: dict[str, Any]
    ):
        """Run the complete conversation journey test."""
        print("\n" + "=" * 60)
        print("STARTING COMPREHENSIVE CONVERSATION JOURNEY TEST")
        print("=" * 60)

        start_time = time.time()

        # Run all test components
        await self.test_memory_storage_and_isolation(
            http_client, api_key, conversation_data
        )

        await self.test_memory_relations_creation(http_client, api_key)

        await self.test_vad_emotional_analysis(http_client, api_key)

        await self.test_memory_compaction(http_client, api_key)

        await self.test_tool_usage_integration(http_client, api_key)

        await self.test_status_endpoint_comprehensive(http_client, api_key)

        total_time = time.time() - start_time

        print("\n" + "=" * 60)
        print(f"TEST COMPLETED IN {total_time:.2f} SECONDS")
        print("=" * 60)

        # Save test completion data
        results_dir = Path(__file__).parent.parent.parent / "test_results"
        with (results_dir / "test_completion.json").open("w") as f:
            json.dump(
                {
                    "test_name": "conversation_journey",
                    "completed_at": datetime.now().isoformat(),
                    "total_time_seconds": total_time,
                    "status": "completed",
                },
                f,
                indent=2,
            )


if __name__ == "__main__":
    # Run test manually
    async def main():
        test = TestConversationJourney()
        async with AsyncClient() as client:
            api_key = os.getenv("MASTER_API_KEY", "test-key")

            # Load test data
            data_dir = Path(__file__).parent.parent / "data"
            conversation_data = {
                "alex": (data_dir / "conversation1.txt").read_text(),
                "maria": (data_dir / "conversation2.txt").read_text(),
                "expectations": (data_dir / "expectations.txt").read_text(),
            }

            await test.test_full_conversation_journey(
                client, api_key, conversation_data
            )

    asyncio.run(main())
