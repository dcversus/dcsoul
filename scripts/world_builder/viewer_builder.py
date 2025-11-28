#!/usr/bin/env python3
"""
Viewer Builder for Static World System
======================================

Generates HTML/CSS from world.json configuration for PRP-016.
Creates proper SEO-friendly templates with accessibility features
and widget system integration.

This is part of the simplified static implementation (Option B)
that uses existing PNG assets instead of AI generation.
"""

import json
from pathlib import Path
from typing import Any


def load_world_config(json_path: str) -> dict[str, Any]:
    """Load world configuration from JSON file.

    Args:
        json_path: Path to world.json configuration file

    Returns:
        World configuration dictionary

    Raises:
        FileNotFoundError: If config file doesn't exist
        json.JSONDecodeError: If config file is invalid JSON
    """
    config_path = Path(json_path)
    if not config_path.exists():
        raise FileNotFoundError(f"World config not found: {json_path}")

    with config_path.open() as f:
        return json.load(f)


def validate_world_config(config: dict[str, Any]) -> None:
    """Validate world configuration structure.

    Args:
        config: World configuration dictionary

    Raises:
        ValueError: If configuration is invalid
    """
    required_keys = ["meta", "camera", "floors", "locations"]
    for key in required_keys:
        if key not in config:
            raise ValueError(f"Missing required key: {key}")

    # Validate locations have required fields
    for location in config["locations"]:
        required_location_keys = ["id", "name", "floor", "static_image", "widgets"]
        for key in required_location_keys:
            if key not in location:
                raise ValueError(
                    f"Location {location.get('id', 'unknown')} missing {key}"
                )


def generate_css_for_locations(config: dict[str, Any]) -> str:
    """Generate CSS for absolute positioning of locations.

    Args:
        config: World configuration dictionary

    Returns:
        CSS string for location positioning
    """
    css_lines = ["/* Location positioning generated from world.json */\n"]

    # Floor base styles
    css_lines.append(".floor {")
    css_lines.append("  position: relative;")
    css_lines.append("  width: 100%;")
    css_lines.append("  min-height: 400px;")
    css_lines.append("}\n")

    # Location positioning based on grid_rect (simplified for static display)
    for location in config["locations"]:
        location_id = location["id"]
        grid_rect = location.get("grid_rect", {"x": 0, "y": 0, "w": 20, "h": 12})

        # Convert grid coordinates to CSS positioning (simplified)
        x_offset = grid_rect.get("x", 0) * 2  # Scale for web display
        y_offset = grid_rect.get("y", 0) * 2
        width = grid_rect.get("w", 20) * 2
        height = grid_rect.get("h", 12) * 2

        css_lines.append(f"#loc-{location_id} {{")
        css_lines.append("  position: absolute;")
        css_lines.append(f"  left: {x_offset}px;")
        css_lines.append(f"  top: {y_offset}px;")
        css_lines.append(f"  width: {width}px;")
        css_lines.append(f"  height: {height}px;")
        css_lines.append("}\n")

    return "\n".join(css_lines)


def generate_html_template(config: dict[str, Any]) -> str:
    """Generate HTML template from world configuration.

    Args:
        config: World configuration dictionary

    Returns:
        Complete HTML string
    """
    meta = config["meta"]
    floors = config["floors"]
    locations = config["locations"]

    # Group locations by floor
    floor_locations = {}
    for floor in floors:
        floor_locations[floor["id"]] = [
            loc for loc in locations if loc["floor"] == floor["id"]
        ]

    html_parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        f"    <title>{meta.get('site_title', 'World Viewer')}</title>",
        '    <meta name="description" content="',
        '        Explore pixelated world with interactive locations">',
        '    <meta charset="UTF-8">',
        '    <meta name="viewport" content="width=device-width, initial-scale=1.0">',
        '    <link rel="preconnect" href="https://fonts.googleapis.com">',
        '    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
        '    <link href="https://fonts.googleapis.com/css2',
        '       ?family=Press+Start+2P&display=swap" rel="stylesheet">',
        '    <link rel="stylesheet" href="style.css">',
        '    <link rel="stylesheet" href="index.css">',
        "</head>",
        "<body>",
        "    <header>",
        f"        <h1>{meta.get('site_title', 'World Viewer')}</h1>",
        '        <p class="subtitle">Interactive pixel world • ',
        "            Click floor navigation below</p>",
        "    </header>",
        "",
        "    <main>",
    ]

    # Generate floor sections
    for floor in floors:
        floor_id = floor["id"]
        floor_number = floor["order"]
        floor_locations_list = floor_locations.get(floor_id, [])

        html_parts.append(f"        <!-- Floor {floor_number} -->")
        html_parts.append(f'        <section id="{floor_id}" class="floor">')
        html_parts.append(f"            <h2>Floor {floor_number}</h2>")
        html_parts.append('            <div class="locations-grid">')

        # Generate location cards
        for location in floor_locations_list:
            location_id = location["id"]
            location_name = location["name"]
            static_image = location["static_image"]
            widgets = location.get("widgets", [])

            html_parts.extend(
                [
                    f'                <article id="loc-{location_id}" '
                    f'                    class="location-card">',
                    f"                    <h3>{location_name}</h3>",
                    f'                    <img src="{static_image}" '
                    f'                        alt="{location_name}" '
                    f'                            class="location-image">',
                    '                    <div class="location-info">',
                    f"                        <p>Explore {location_name.lower()}</p>",
                    '                        <div class="widgets">',
                ]
            )

            # Generate widgets
            for widget in widgets:
                widget_id = widget["id"]
                widget_type = widget.get("type", "info")
                widget_alt = widget.get("alt", f"{widget_type} widget")

                if widget_type == "digital_clock":
                    html_parts.append(
                        f'                            <span class="widget clock" '
                        f'                                id="clock-{widget_id}">'
                        f"                                    00:00</span>"
                    )
                elif widget_type == "toggle":
                    html_parts.append(
                        f'                            <span class="widget toggle" '
                        f"                                data-widget="
                        f'                                    "{widget_id}">'
                        f"                                    {widget_alt}</span>"
                    )
                elif widget_type == "link":
                    html_parts.append(
                        f'                            <a href="#modal-{widget_id}" '
                        f'                                class="widget link">'
                        f"                                {widget_alt}</a>"
                    )
                else:
                    html_parts.append(
                        f'                            <span class="widget" '
                        f"                                data-widget="
                        f'                                    "{widget_id}">'
                        f"                                    {widget_alt}</span>"
                    )

            html_parts.extend(
                [
                    "                        </div>",
                    "                    </div>",
                    "                </article>",
                ]
            )

        html_parts.extend(["            </div>", "        </section>", ""])

    # Navigation and footer
    html_parts.extend(
        [
            "    </main>",
            "",
            "    <!-- Floor Navigation HUD -->",
            '    <div class="hud">',
            '        <nav aria-label="Floor Navigation">',
        ]
    )

    for floor in floors:
        floor_id = floor["id"]
        floor_number = floor["order"]
        is_first = floor_number == 1
        current_attr = ' aria-current="true"' if is_first else ""

        html_parts.append(
            f'            <a href="#{floor_id}" '
            f'                data-floor="{floor_number}"{current_attr}>'
            f"                Floor {floor_number}</a>"
        )

    html_parts.extend(
        [
            "        </nav>",
            "    </div>",
            "",
            "    <footer>",
            "        <p>Interactive World Viewer</p>",
            '        <p class="credits">Created with ❤️ • Pixel art adventure</p>',
            "    </footer>",
            "",
            '    <script src="index.js"></script>',
            "</body>",
            "</html>",
        ]
    )

    return "\n".join(html_parts)


def generate_javascript() -> str:
    """Generate JavaScript for viewer functionality.

    Returns:
        JavaScript string for interactivity
    """
    return """// World Viewer JavaScript
// Floor switching and widget functionality

function switchFloor(targetFloorId) {
    const currentFloor = document.querySelector('.floor.is-active');
    const targetFloor = document.getElementById(targetFloorId);

    if (currentFloor && targetFloor && currentFloor.id !== targetFloorId) {
        currentFloor.classList.add('floor-transition-out');
        currentFloor.classList.remove('is-active');

        setTimeout(() => {
            targetFloor.classList.add('is-active');
            targetFloor.classList.add('floor-transition-in');

            setTimeout(() => {
                targetFloor.classList.remove('floor-transition-in');
            }, 300);
        }, 300);
    }

    // Update navigation
    document.querySelectorAll('.hud a').forEach(link => {
        link.removeAttribute('aria-current');
    });
    const currentLink = document.querySelector(`.hud a[href="#${targetFloorId}"]`);
    if (currentLink) {
        currentLink.setAttribute('aria-current', 'true');
    }
}

// Navigation click handlers
document.querySelectorAll('.hud a').forEach(link => {
    link.addEventListener('click', (e) => {
        e.preventDefault();
        const floorId = link.getAttribute('href').substring(1);
        switchFloor(floorId);
        history.pushState(null, null, `#${floorId}`);
    });
});

// Handle hash changes
function handleHashChange() {
    const hash = window.location.hash.substring(1);
    if (hash && document.getElementById(hash)) {
        switchFloor(hash);
    }
}

window.addEventListener('hashchange', handleHashChange);
window.addEventListener('load', handleHashChange);

// Digital clocks
function updateClocks() {
    const now = new Date();
    const timeString = now.toLocaleTimeString('fi-FI', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false
    });

    document.querySelectorAll('.widget.clock').forEach(clock => {
        clock.textContent = timeString;
    });
}

// Update clocks every second
updateClocks();
setInterval(updateClocks, 1000);

// Toggle functionality
document.querySelectorAll('.widget.toggle').forEach(toggle => {
    toggle.addEventListener('click', function() {
        const isActive = this.style.background === 'rgb(192, 255, 238)';
        this.style.background = isActive ? '' : '#c0ffee';
        this.style.color = isActive ? '' : '#000';
    });
});
"""


def write_static_files(output_dir: str, config: dict[str, Any]) -> None:
    """Write generated static files to output directory.

    Args:
        output_dir: Output directory path
        config: World configuration dictionary
    """
    out_path = Path(output_dir)
    out_path.mkdir(exist_ok=True)

    # Generate and write index.css
    index_css = generate_css_for_locations(config)
    (out_path / "index.css").write_text(index_css)

    # Generate and write index.html (only if it doesn't exist)
    index_html_path = out_path / "index.html"
    if not index_html_path.exists():
        index_html = generate_html_template(config)
        index_html_path.write_text(index_html)

    # Generate and write style.css (if it doesn't exist)
    style_css_path = out_path / "style.css"
    if not style_css_path.exists():
        style_css = """/* Global styles for world viewer */
* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: 'Press Start 2P', monospace;
    background: #2a1810;
    color: #ffd7b5;
    image-rendering: pixelated;
    image-rendering: -moz-crisp-edges;
    image-rendering: crisp-edges;
    overflow-x: hidden;
}

header {
    background: rgba(0, 0, 0, 0.8);
    padding: 20px;
    text-align: center;
    backdrop-filter: blur(10px);
    border-bottom: 2px solid #444;
}

h1 {
    font-size: 24px;
    margin-bottom: 10px;
    color: #ffe4a6;
    text-shadow: 2px 2px 4px rgba(0, 0, 0, 0.5);
}

.subtitle {
    font-size: 10px;
    color: #c0ffee;
    margin-bottom: 20px;
}

.hud {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    background: rgba(0, 0, 0, 0.9);
    padding: 15px;
    backdrop-filter: blur(15px);
    border-top: 2px solid #444;
    z-index: 1000;
}

.hud nav {
    display: flex;
    justify-content: center;
    gap: 10px;
    flex-wrap: wrap;
}

.hud a {
    background: #444;
    color: #fff;
    padding: 10px 15px;
    text-decoration: none;
    font-size: 10px;
    border: 2px solid #666;
    transition: all 0.3s ease;
}

.hud a:hover {
    background: #666;
    border-color: #888;
    transform: translateY(-2px);
}

.hud a[aria-current="true"] {
    background: #c0ffee;
    color: #000;
    border-color: #9ad1ff;
}

main {
    padding: 20px;
    padding-bottom: 120px;
}

.floor {
    display: none;
    animation: fadeIn 0.5s ease-in-out;
}

.floor.is-active {
    display: block;
}

.floor h2 {
    font-size: 16px;
    margin-bottom: 20px;
    text-align: center;
    color: #ffe9c7;
}

.locations-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 20px;
    max-width: 1400px;
    margin: 0 auto;
}

.location-card {
    background: rgba(0, 0, 0, 0.8);
    border: 2px solid #444;
    border-radius: 8px;
    overflow: hidden;
    transition: all 0.3s ease;
    backdrop-filter: blur(5px);
}

.location-card:hover {
    border-color: #666;
    transform: translateY(-4px);
    box-shadow: 0 8px 16px rgba(0, 0, 0, 0.3);
}

.location-image {
    width: 100%;
    height: 192px;
    object-fit: cover;
    image-rendering: pixelated;
    image-rendering: -moz-crisp-edges;
    image-rendering: crisp-edges;
    border-bottom: 2px solid #444;
}

.location-info {
    padding: 15px;
}

.location-info h3 {
    font-size: 12px;
    margin-bottom: 8px;
    color: #ffe4a6;
}

.location-info p {
    font-size: 8px;
    line-height: 1.4;
    color: #c0ffee;
    margin-bottom: 10px;
}

.widgets {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 10px;
}

.widget {
    background: #444;
    color: #fff;
    padding: 4px 8px;
    border: 1px solid #666;
    border-radius: 4px;
    font-size: 7px;
    text-decoration: none;
    transition: all 0.2s ease;
    cursor: pointer;
}

.widget:hover {
    background: #666;
    border-color: #888;
    transform: scale(1.05);
}

.widget.clock {
    background: #9ad1ff;
    color: #000;
}

.widget.toggle {
    background: #ffd7b5;
    color: #000;
}

.widget.link {
    background: #c0ffee;
    color: #000;
}

@keyframes fadeIn {
    from { opacity: 0; transform: translateY(20px); }
    to { opacity: 1; transform: translateY(0); }
}

.floor-transition-out {
    animation: fadeOut 0.3s ease-in-out;
}

.floor-transition-in {
    animation: fadeIn 0.3s ease-in-out;
}

@keyframes fadeOut {
    from { opacity: 1; transform: translateY(0); }
    to { opacity: 0; transform: translateY(-20px); }
}

@media (max-width: 768px) {
    h1 { font-size: 18px; }
    .subtitle { font-size: 8px; }
    .hud a { font-size: 8px; padding: 8px 12px; }
    .locations-grid { grid-template-columns: 1fr; }
    .location-image { height: 150px; }
}

@media (prefers-reduced-motion: reduce) {
    * { animation: none !important; transition: none !important; }
}

a:focus, button:focus {
    outline: 3px solid #c0ffee;
    outline-offset: 2px;
}

footer {
    background: rgba(0, 0, 0, 0.9);
    padding: 20px;
    text-align: center;
    border-top: 2px solid #444;
    margin-top: 40px;
}

footer p {
    font-size: 8px;
    color: #c0ffee;
    line-height: 1.4;
}

footer .credits {
    margin-top: 10px;
    font-size: 7px;
    color: #888;
}
"""
        style_css_path.write_text(style_css)

    # Generate and write index.js
    index_js = generate_javascript()
    (out_path / "index.js").write_text(index_js)


def generate_sitemap(_config: dict[str, Any], output_dir: str) -> None:
    """Generate sitemap.xml for SEO.

    Args:
        config: World configuration dictionary
        output_dir: Output directory path
    """
    out_path = Path(output_dir)

    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n'
    sitemap += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    sitemap += "  <url>\n"
    sitemap += "    <loc>/static/index.html</loc>\n"
    sitemap += "    <changefreq>weekly</changefreq>\n"
    sitemap += "    <priority>1.0</priority>\n"
    sitemap += "  </url>\n"
    sitemap += "</urlset>\n"

    (out_path / "sitemap.xml").write_text(sitemap)

    # Generate robots.txt
    robots = "User-agent: *\n"
    robots += "Allow: /\n"
    robots += "Sitemap: /static/sitemap.xml\n"

    (out_path / "robots.txt").write_text(robots)


def main() -> None:
    """Main entry point for viewer builder."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate world viewer from JSON configuration"
    )
    parser.add_argument(
        "--json", required=True, help="Path to world.json configuration"
    )
    parser.add_argument("--out", required=True, help="Output directory")
    parser.add_argument(
        "--emit-sitemap", type=int, default=1, help="Generate sitemap files"
    )

    args = parser.parse_args()

    try:
        # Load and validate configuration
        config = load_world_config(args.json)
        validate_world_config(config)

        # Generate static files
        write_static_files(args.out, config)

        # Generate sitemap if requested
        if args.emit_sitemap:
            generate_sitemap(config, args.out)

        print(f"✅ World viewer generated successfully in {args.out}")
        print("📁 Generated files: index.html, style.css, index.css, index.js")
        if args.emit_sitemap:
            print("🗺️ Generated sitemap: sitemap.xml, robots.txt")

    except Exception as e:
        print(f"❌ Error generating world viewer: {e}")
        exit(1)


if __name__ == "__main__":
    main()
