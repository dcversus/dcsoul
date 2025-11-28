"""Observability module for DCMAIDBot system monitoring and status tracking.

This module provides comprehensive observability capabilities including:
- Enhanced status monitoring with system health tracking
- Performance metrics collection
- Resource usage monitoring
- Error tracking and alerting
- Background task monitoring
"""

from .status.enhanced import EnhancedStatusService, StatusService
from .status.service import extract_version_from_pyproject, get_system_metrics

__all__ = [
    "EnhancedStatusService",
    "StatusService",
    "extract_version_from_pyproject",
    "get_system_metrics",
]
