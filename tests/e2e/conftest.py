"""
E2E Test Configuration

Common fixtures and configuration for E2E tests.
"""

import asyncio
import os
import socket
import subprocess
import sys
import time
from collections.abc import Generator
from pathlib import Path

import aiohttp
import pytest

# Load environment variables from .env file
try:
    from dotenv import load_dotenv

    # Try to load .env from project root
    env_path = Path(__file__).parent.parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
        print(f"✅ Loaded .env from {env_path}")
    else:
        print(f"⚠️  .env file not found at {env_path}")
except ImportError:
    print("⚠️  python-dotenv not installed, environment variables may not be loaded")

# Ensure OpenAI API key is required for E2E tests
if not os.getenv("OPENAI_API_KEY"):
    raise RuntimeError(
        "\n"
        "🚫 OPENAI_API_KEY environment variable is required for E2E tests!\n"
        "LLM-Judge cannot work without OpenAI API - NO FALLBACKS ALLOWED!\n"
        "\n"
        "Please set the environment variable:\n"
        "  export OPENAI_API_KEY='your-openai-api-key'\n"
        "\n"
        "Or create a .env file with the key.\n"
    )


def find_free_port() -> int:
    """Find a free port for the test server."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        s.listen(1)
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def bot_server() -> Generator[str, None, None]:
    """Start the bot server on a free port for E2E tests."""
    # Find a free port
    port = find_free_port()
    base_url = f"http://localhost:{port}"

    # Set environment variables for the server
    env = os.environ.copy()
    env["BOT_URL"] = base_url
    env["WEBHOOK_MODE"] = "false"  # Use polling mode for tests

    print(f"🚀 Starting bot server on port {port}...")

    # Start the server process
    server_process = subprocess.Popen(
        [sys.executable, "main.py"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=Path(__file__).parent.parent.parent,
    )

    # Wait for server to start
    max_wait_time = 30  # seconds
    wait_interval = 0.5
    for i in range(int(max_wait_time / wait_interval)):
        try:
            # Try to connect to the server
            with socket.create_connection(("localhost", port), timeout=1):
                print(f"✅ Bot server started successfully on port {port}")
                break
        except (ConnectionRefusedError, socket.timeout):
            time.sleep(wait_interval)
            if i % 4 == 0:  # Print every 2 seconds
                print(f"⏳ Waiting for server to start... ({i * wait_interval:.1f}s)")
    else:
        # Server didn't start in time
        server_process.terminate()
        stdout, stderr = server_process.communicate()
        raise RuntimeError(
            f"❌ Failed to start bot server within {max_wait_time} seconds.\n"
            f"STDOUT: {stdout.decode()}\n"
            f"STDERR: {stderr.decode()}"
        )

    yield base_url

    # Cleanup: terminate the server process
    print("🛑 Stopping bot server...")
    server_process.terminate()
    try:
        server_process.wait(timeout=5)
        print("✅ Bot server stopped gracefully")
    except subprocess.TimeoutExpired:
        server_process.kill()
        print("🔥 Bot server force-killed")


@pytest.fixture(autouse=True)
def setup_test_env(bot_server):
    """Setup required environment variables for tests."""
    # Set the bot URL from the server fixture
    os.environ["BOT_URL"] = bot_server

    # Required for all tests
    if not os.getenv("ADMIN_IDS"):
        os.environ["ADMIN_IDS"] = "123456789,987654321"

    # Master key for authentication
    if not os.getenv("MASTER_API_KEY"):
        os.environ["MASTER_API_KEY"] = "test-e2e-master-key-12345"

    # Database URL (use in-memory SQLite for tests)
    if not os.getenv("DATABASE_URL"):
        os.environ["DATABASE_URL"] = "sqlite:///test_e2e.db"

    # OpenAI API key (required for LLM Judge)
    assert os.getenv("OPENAI_API_KEY"), "OPENAI_API_KEY is required for E2E tests"


@pytest.fixture
async def http_client(bot_server) -> aiohttp.ClientSession:
    """Create an HTTP client for testing the bot server."""
    async with aiohttp.ClientSession() as session:
        yield session
