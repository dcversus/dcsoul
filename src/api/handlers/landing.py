from __future__ import annotations

"""
Landing page handler for Lilith's Room.

Serves the interactive chibi anime landing page at /.
"""

from pathlib import Path

from aiohttp import web


async def landing_handler(_request: web.Request) -> web.Response:
    """GET / - Return the main landing page.

    Args:
        request: aiohttp request object

    Returns:
        web.Response: HTML landing page
    """
    # Get the path to static/index.html
    html_path = Path(__file__).parent.parent / "static" / "index.html"

    try:
        with html_path.open(encoding="utf-8") as f:
            html_content = f.read()

        return web.Response(
            text=html_content, content_type="text/html", charset="utf-8"
        )

    except FileNotFoundError:
        return web.Response(
            text="Landing page not found", status=404, content_type="text/plain"
        )
