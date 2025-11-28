"""Prometheus Metrics Endpoint Handler

Exposes comprehensive metrics at /metrics endpoint for Prometheus scraping.
"""

from aiohttp import web

from src.core.services.prometheus_metrics_service import get_metrics_service


async def metrics_handler(_request: web.Request) -> web.Response:
    """Handle Prometheus metrics scraping requests"""

    metrics_service = get_metrics_service()
    if not metrics_service:
        return web.Response(text="Metrics service not initialized", status=503)

    try:
        # Generate Prometheus metrics
        metrics_data = metrics_service.generate_prometheus_metrics()

        return web.Response(
            body=metrics_data, content_type="text/plain; version=0.0.4; charset=utf-8"
        )
    except Exception as e:
        return web.Response(text=f"Error generating metrics: {e!s}", status=500)


async def metrics_json_handler(_request: web.Request) -> web.Response:
    """Handle JSON metrics API requests"""

    metrics_service = get_metrics_service()
    if not metrics_service:
        return web.json_response(
            {"error": "Metrics service not initialized"}, status=503
        )

    try:
        # Get metrics summary as JSON
        metrics_summary = await metrics_service.get_metrics_summary()

        return web.json_response(metrics_summary)
    except Exception as e:
        return web.json_response(
            {"error": f"Error generating metrics: {e!s}"}, status=500
        )


async def health_metrics_handler(_request: web.Request) -> web.Response:
    """Health check for metrics system"""

    metrics_service = get_metrics_service()

    if metrics_service:
        return web.json_response(
            {
                "status": "healthy",
                "metrics_enabled": True,
                "timestamp": metrics_service._start_time.isoformat(),
            }
        )
    else:
        return web.json_response(
            {
                "status": "unhealthy",
                "metrics_enabled": False,
                "error": "Metrics service not initialized",
            },
            status=503,
        )


def setup_prometheus_routes(app: web.Application):
    """Setup Prometheus metrics routes"""

    # Main Prometheus metrics endpoint
    app.router.add_get("/metrics", metrics_handler)

    # JSON metrics API
    app.router.add_get("/api/v1/metrics", metrics_json_handler)

    # Health check for metrics
    app.router.add_get("/health/metrics", health_metrics_handler)
