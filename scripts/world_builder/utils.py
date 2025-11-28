"""
World Builder Utilities
=======================

Utility functions for world generation and viewer building.
This is part of the simplified static implementation (Option B).

Functions for image processing, cache management, and validation.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Optional, Union


def hash_bytes(data: bytes) -> str:
    """Generate SHA-256 hash of bytes.

    Args:
        data: Bytes to hash

    Returns:
        Hexadecimal hash string
    """
    return hashlib.sha256(data).hexdigest()


def hash_string(text: str) -> str:
    """Generate SHA-256 hash of string.

    Args:
        text: String to hash

    Returns:
        Hexadecimal hash string
    """
    return hash_bytes(text.encode("utf-8"))


def load_json_file(file_path: Union[str, Path]) -> dict[str, Any]:
    """Load JSON file with error handling.

    Args:
        file_path: Path to JSON file

    Returns:
        Parsed JSON dictionary

    Raises:
        FileNotFoundError: If file doesn't exist
        json.JSONDecodeError: If file contains invalid JSON
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"JSON file not found: {file_path}")

    with path.open(encoding="utf-8") as f:
        return json.load(f)


def save_json_file(data: dict[str, Any], file_path: Union[str, Path]) -> None:
    """Save dictionary to JSON file with proper formatting.

    Args:
        data: Dictionary to save
        file_path: Output file path
    """
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def ensure_directories(directories: list[Union[str, Path]]) -> None:
    """Ensure all directories exist.

    Args:
        directories: List of directory paths to create
    """
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)


def get_cache_key(
    model_id: str, prompt: str, seed: int, mask_hash: str, base_hash: str, **kwargs: Any
) -> str:
    """Generate content-addressable cache key.

    Args:
        model_id: Model identifier
        prompt: Generation prompt
        seed: Random seed
        mask_hash: Hash of mask image
        base_hash: Hash of base image
        **kwargs: Additional parameters

    Returns:
        Cache key string
    """
    key_data = {
        "model_id": model_id,
        "prompt": prompt,
        "seed": seed,
        "mask_hash": mask_hash,
        "base_hash": base_hash,
        **kwargs,
    }

    # Sort keys for consistent hashing
    key_string = json.dumps(key_data, sort_keys=True)
    return hash_string(key_string)


def validate_location_structure(location: dict[str, Any]) -> bool:
    """Validate location data structure.

    Args:
        location: Location data dictionary

    Returns:
        True if valid, False otherwise
    """
    required_keys = ["id", "name", "floor", "static_image", "widgets"]

    for key in required_keys:
        if key not in location:
            return False

    # Validate widgets structure
    widgets = location.get("widgets", [])
    if not isinstance(widgets, list):
        return False

    for widget in widgets:
        if not isinstance(widget, dict):
            return False
        if "id" not in widget:
            return False

    return True


def validate_floor_structure(floor: dict[str, Any]) -> bool:
    """Validate floor data structure.

    Args:
        floor: Floor data dictionary

    Returns:
        True if valid, False otherwise
    """
    required_keys = ["id", "order", "locations"]

    for key in required_keys:
        if key not in floor:
            return False

    # Validate locations list
    locations = floor.get("locations", [])
    return isinstance(locations, list)


def compute_grid_position(
    grid_rect: dict[str, int], tile_size: int = 64, staggering: float = 0.5
) -> tuple[int, int, int, int]:
    """Convert grid rectangle to CSS positioning.

    Args:
        grid_rect: Grid rectangle with x, y, w, h
        tile_size: Size of each tile in pixels
        staggering: Y staggering factor for isometric view

    Returns:
        Tuple of (left, top, width, height) in pixels
    """
    x = grid_rect.get("x", 0)
    y = grid_rect.get("y", 0)
    w = grid_rect.get("w", 1)
    h = grid_rect.get("h", 1)

    left = x * tile_size
    top = int(y * tile_size * staggering)
    width = w * tile_size
    height = int(h * tile_size * staggering)

    return left, top, width, height


def sanitize_filename(filename: str) -> str:
    """Sanitize filename for safe file system usage.

    Args:
        filename: Original filename

    Returns:
        Sanitized filename
    """
    # Remove invalid characters
    invalid_chars = '<>:"/\\|?*'
    for char in invalid_chars:
        filename = filename.replace(char, "_")

    # Remove leading/trailing spaces and dots
    filename = filename.strip(" .")

    # Ensure filename is not empty
    if not filename:
        filename = "unnamed"

    return filename


def get_image_dimensions(image_path: Union[str, Path]) -> Union[tuple[int, int], None]:
    """Get image dimensions without loading full image.

    Args:
        image_path: Path to image file

    Returns:
        Tuple of (width, height) or None if file doesn't exist
    """
    try:
        from PIL import Image

        path = Path(image_path)
        if not path.exists():
            return None

        with Image.open(path) as img:
            return img.size
    except ImportError:
        # PIL not available, cannot get dimensions
        return None
    except Exception:
        # Error reading image
        return None


def validate_png_file(image_path: Union[str, Path]) -> bool:
    """Validate that file is a valid PNG image.

    Args:
        image_path: Path to image file

    Returns:
        True if valid PNG, False otherwise
    """
    try:
        from PIL import Image

        path = Path(image_path)
        if not path.exists() or path.suffix.lower() != ".png":
            return False

        with Image.open(path) as img:
            # Try to load image data
            img.load()
            return True
    except ImportError:
        # PIL not available, can't validate
        return path.exists() and path.suffix.lower() == ".png"
    except Exception:
        return False


def copy_static_assets(
    source_dir: Union[str, Path],
    target_dir: Union[str, Path],
    asset_patterns: Optional[list[str]] = None,
) -> int:
    """Copy static assets to target directory.

    Args:
        source_dir: Source directory containing assets
        target_dir: Target directory for assets
        asset_patterns: List of file patterns to copy

    Returns:
        Number of files copied
    """
    import shutil

    if asset_patterns is None:
        asset_patterns = ["*.png", "*.jpg", "*.jpeg", "*.gif"]
    source_path = Path(source_dir)
    target_path = Path(target_dir)

    if not source_path.exists():
        return 0

    target_path.mkdir(parents=True, exist_ok=True)
    files_copied = 0

    for pattern in asset_patterns:
        for file_path in source_path.glob(pattern):
            if file_path.is_file():
                target_file = target_path / file_path.name
                shutil.copy2(file_path, target_file)
                files_copied += 1

    return files_copied


def generate_seo_description(location: dict[str, Any]) -> str:
    """Generate SEO-friendly description for location.

    Args:
        location: Location data dictionary

    Returns:
        SEO description string
    """
    name = location.get("name", "Unknown Location")
    widgets = location.get("widgets", [])

    # Base description
    description = f"Explore {name.lower()}"

    # Add widget information
    if widgets:
        widget_types = [w.get("type", "feature") for w in widgets]
        unique_widgets = list(set(widget_types))
        if unique_widgets:
            description += f" with {', '.join(unique_widgets)}"

    return description


def build_prompt(
    camera: dict[str, Any],
    style_tokens: list[str],
    base_prompt: str,
    global_tokens: Union[list[str], None] = None,
) -> str:
    """Build complete generation prompt from components.

    Args:
        camera: Camera configuration
        style_tokens: List of style tokens
        base_prompt: Base location prompt
        global_tokens: Optional global style tokens

    Returns:
        Complete prompt string
    """
    angle = camera.get("angle_deg", 45)
    zoom = camera.get("zoom", 1.0)
    palette = camera.get("palette", "16-bit")

    # Build base prompt
    prompt_parts = [
        f"orthographic {'isometric' if angle > 0 else 'top-down'} view",
        f"{angle}° angle" if angle > 0 else "top-down",
        f"{palette} pixel art",
        f"zoom {zoom}",
    ]

    # Add style tokens
    if style_tokens:
        prompt_parts.extend(style_tokens)

    # Add global tokens
    if global_tokens:
        prompt_parts.extend(global_tokens)

    # Add base prompt
    prompt_parts.append(base_prompt)

    # Add negative tokens
    negative_tokens = [
        "no perspective",
        "no cast shadows",
        "no photorealism",
        "no gradient banding",
        "no glow",
        "no DOF",
        "flat lighting",
        "crisp outlines",
    ]

    # Combine with negative tokens
    return ", ".join(prompt_parts) + ". " + ", ".join(negative_tokens) + "."


def format_file_size(size_bytes: int) -> str:
    """Format file size in human readable format.

    Args:
        size_bytes: Size in bytes

    Returns:
        Formatted size string
    """
    if size_bytes == 0:
        return "0 B"

    size_names = ["B", "KB", "MB", "GB"]
    i = 0
    size = float(size_bytes)

    while size >= 1024.0 and i < len(size_names) - 1:
        size /= 1024.0
        i += 1

    return f"{size:.1f} {size_names[i]}"


def get_directory_size(directory: Union[str, Path]) -> int:
    """Get total size of directory in bytes.

    Args:
        directory: Directory path

    Returns:
        Total size in bytes
    """
    total_size = 0
    dir_path = Path(directory)

    if dir_path.exists():
        for file_path in dir_path.rglob("*"):
            if file_path.is_file():
                total_size += file_path.stat().st_size

    return total_size


def cleanup_temp_files(temp_dir: Union[str, Path]) -> int:
    """Clean up temporary files in directory.

    Args:
        temp_dir: Temporary directory path

    Returns:
        Number of files deleted
    """

    temp_path = Path(temp_dir)
    files_deleted = 0

    if temp_path.exists():
        for file_path in temp_path.rglob("*"):
            if file_path.is_file():
                file_path.unlink()
                files_deleted += 1

        # Remove empty directories
        for dir_path in sorted(temp_path.rglob("*"), reverse=True):
            if dir_path.is_dir() and not any(dir_path.iterdir()):
                dir_path.rmdir()

    return files_deleted
