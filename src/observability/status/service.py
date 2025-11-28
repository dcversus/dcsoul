"""Status service utilities for observability module.

Utility functions for extracting version information and gathering
system metrics for the enhanced status service.
"""

import logging
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

try:
    import toml

    TOML_AVAILABLE = True
except ImportError:
    TOML_AVAILABLE = False


logger = logging.getLogger(__name__)


def extract_version_from_pyproject(pyproject_path: Optional[str] = None) -> str:
    """Extract version from pyproject.toml file.

    Args:
        pyproject_path: Path to pyproject.toml file. If None, uses default location.

    Returns:
        Version string or 'unknown' if not found.
    """
    if not TOML_AVAILABLE:
        logger.warning(
            "toml module not available, cannot extract version from pyproject.toml"
        )
        return "unknown"

    try:
        if pyproject_path is None:
            # Default to project root
            base_path = Path(__file__).parent.parent.parent.parent
            pyproject_file = base_path / "pyproject.toml"
        else:
            pyproject_file = Path(pyproject_path)

        with pyproject_file.open() as f:
            pyproject_data = toml.load(f)

        return pyproject_data.get("project", {}).get("version", "unknown")

    except Exception as e:
        logger.warning(f"Failed to extract version from pyproject.toml: {e}")
        return "unknown"


def get_system_metrics() -> dict[str, Any]:
    """Get basic system metrics for status monitoring.

    Returns:
        Dictionary containing system information and metrics.
    """
    return {
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "architecture": platform.architecture()[0],
        "processor": platform.processor(),
        "hostname": platform.node(),
        "timestamp": datetime.now().isoformat(),
        "uptime_seconds": time.time(),
    }


def calculate_uptime(start_time: float) -> str:
    """Calculate human-readable uptime from start timestamp.

    Args:
        start_time: Unix timestamp when service started.

    Returns:
        Human-readable uptime string.
    """
    try:
        uptime_seconds = time.time() - start_time
        days = int(uptime_seconds // 86400)
        hours = int((uptime_seconds % 86400) // 3600)
        minutes = int((uptime_seconds % 3600) // 60)

        if days > 0:
            return f"{days}d {hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h {minutes}m"
        else:
            return f"{minutes}m"

    except Exception:
        return "unknown"


__all__ = [
    "extract_version_from_pyproject",
    "get_system_metrics",
]
