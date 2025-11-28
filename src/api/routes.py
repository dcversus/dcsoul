"""API routes setup."""

from aiohttp import web

try:
    from .handlers import (
        call_handler,
        event_handler,
        health_handler,
        landing_handler,
        nudge_handler,
        status_handler,
    )
except ImportError:
    # Fallback for when handlers are not available
    def call_handler(_request):
        return web.json_response({"error": "Service not available"}, status=503)

    def health_handler(_request):
        return web.json_response({"status": "ok"})

    def status_handler(_request):
        return web.json_response({"status": "ok"})

    def landing_handler(_request):
        return web.Response(text="DCMAIDBot Service", content_type="text/plain")

    def event_handler(_request):
        return web.json_response({"error": "Service not available"}, status=503)

    def nudge_handler(_request):
        return web.json_response({"error": "Service not available"}, status=503)


def setup_routes(app: web.Application) -> None:
    """Setup all API routes."""
    # API routes
    app.router.add_post("/call", call_handler)
    app.router.add_get("/health", health_handler)
    app.router.add_get("/status", status_handler)
    app.router.add_post("/nudge", nudge_handler)
    app.router.add_post("/event", event_handler)

    # Landing page
    app.router.add_get("/", landing_handler)
    app.router.add_static("/static", "static", name="static")

    # CORS
    app.router.add_options("/{path:.*}", lambda _r: web.Response(status=200))
