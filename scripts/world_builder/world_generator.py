#!/usr/bin/env python3
"""
World Generator for Static System
=================================

Static world generation pipeline for PRP-016.
This is part of the simplified static implementation (Option B) that
uses existing PNG assets instead of AI generation.

The generator validates and organizes static assets for the world viewer.
"""

import json
import shutil
from pathlib import Path
from typing import Any

from .utils import (
    ensure_directories,
    generate_seo_description,
    get_cache_key,
    get_image_dimensions,
    hash_string,
    load_json_file,
    save_json_file,
    validate_floor_structure,
    validate_location_structure,
    validate_png_file,
)


def validate_world_config(config: dict[str, Any]) -> list[str]:
    """Validate world configuration and return list of issues.

    Args:
        config: World configuration dictionary

    Returns:
        List of validation issues (empty if valid)
    """
    issues = []

    # Check required top-level keys
    required_keys = ["meta", "camera", "navigation", "floors", "locations"]
    issues.extend(
        [
            f"Missing required top-level key: {key}"
            for key in required_keys
            if key not in config
        ]
    )

    # Validate meta section
    if "meta" in config:
        meta = config["meta"]
        meta_required = ["version", "site_title"]
        issues.extend(
            [
                f"Missing required meta key: {key}"
                for key in meta_required
                if key not in meta
            ]
        )

    # Validate floors
    if "floors" in config:
        floors = config["floors"]
        if not isinstance(floors, list):
            issues.append("Floors must be a list")
        else:
            for i, floor in enumerate(floors):
                if not validate_floor_structure(floor):
                    issues.append(f"Invalid floor structure at index {i}")

    # Validate locations
    if "locations" in config:
        locations = config["locations"]
        if not isinstance(locations, list):
            issues.append("Locations must be a list")
        else:
            for i, location in enumerate(locations):
                if not validate_location_structure(location):
                    issues.append(
                        f"Invalid location structure at index {i}: "
                        f"{location.get('id', 'unknown')}"
                    )

                # Check static_image exists
                if "static_image" in location:
                    image_path = Path("static") / location["static_image"]
                    if not image_path.exists():
                        issues.append(f"Static image not found: {image_path}")

    return issues


def organize_static_assets(
    config: dict[str, Any], output_dir: str, cache_dir: str
) -> dict[str, Any]:
    """Organize and validate static assets for world generation.

    Args:
        config: World configuration dictionary
        output_dir: Output directory for generated files
        cache_dir: Cache directory for temporary files

    Returns:
        Dictionary with asset organization results
    """
    output_path = Path(output_dir)
    cache_path = Path(cache_dir)

    # Ensure directories exist
    ensure_directories(
        [
            output_path / "img",
            cache_path / "locations",
            cache_path / "masks",
            cache_path / "metadata",
        ]
    )

    results = {
        "locations_processed": 0,
        "assets_copied": 0,
        "assets_validated": 0,
        "assets_missing": [],
        "dimensions_cache": {},
        "validation_errors": [],
    }

    # Process each location
    for location in config["locations"]:
        location_id = location["id"]
        static_image = location["static_image"]

        # Create location directory
        location_dir = output_path / "img" / location_id
        location_dir.mkdir(parents=True, exist_ok=True)

        # Process static image
        source_path = Path("static") / static_image
        if source_path.exists():
            target_path = location_dir / "base.png"

            try:
                # Copy static image
                shutil.copy2(source_path, target_path)
                results["assets_copied"] += 1

                # Validate PNG
                if validate_png_file(target_path):
                    results["assets_validated"] += 1

                    # Get dimensions
                    dimensions = get_image_dimensions(target_path)
                    if dimensions:
                        results["dimensions_cache"][location_id] = dimensions

                else:
                    results["validation_errors"].append(f"Invalid PNG: {static_image}")

            except Exception as e:
                results["validation_errors"].append(
                    f"Error copying {static_image}: {e}"
                )

        else:
            results["assets_missing"].append(static_image)

        # Generate metadata for location
        metadata = {
            "location_id": location_id,
            "name": location["name"],
            "floor": location["floor"],
            "static_image": static_image,
            "prompt_base": location.get("prompt_base", ""),
            "widgets": location.get("widgets", []),
            "seo_description": generate_seo_description(location),
            "dimensions": results["dimensions_cache"].get(location_id),
            "cache_key": get_cache_key(
                model_id="static_asset",
                prompt=location.get("prompt_base", ""),
                seed=0,
                mask_hash="",
                base_hash=hash_string(static_image),
                location_id=location_id,
            ),
        }

        # Save metadata
        metadata_path = cache_path / "metadata" / f"{location_id}.json"
        save_json_file(metadata, metadata_path)

        results["locations_processed"] += 1

    return results


def generate_world_metadata(
    config: dict[str, Any], asset_results: dict[str, Any], output_dir: str
) -> None:
    """Generate comprehensive world metadata.

    Args:
        config: World configuration dictionary
        asset_results: Results from asset organization
        output_dir: Output directory
    """
    output_path = Path(output_dir)

    # Generate world summary
    world_summary = {
        "meta": config["meta"],
        "generation_summary": {
            "total_locations": len(config["locations"]),
            "total_floors": len(config["floors"]),
            "locations_processed": asset_results["locations_processed"],
            "assets_copied": asset_results["assets_copied"],
            "assets_validated": asset_results["assets_validated"],
            "assets_missing": asset_results["assets_missing"],
            "validation_errors": asset_results["validation_errors"],
        },
        "camera": config["camera"],
        "navigation": config["navigation"],
        "floors": config["floors"],
        "assets_info": {
            "dimensions_cache": asset_results["dimensions_cache"],
            "cache_directory": "cache",
            "output_directory": "img",
        },
        "generation_method": "static_assets_option_b",
        "generation_timestamp": json.dumps(asset_results, default=str),
    }

    # Save world summary
    summary_path = output_path / "world_summary.json"
    save_json_file(world_summary, summary_path)


def create_asset_manifest(config: dict[str, Any], output_dir: str) -> None:
    """Create asset manifest for easy asset lookup.

    Args:
        config: World configuration dictionary
        output_dir: Output directory
    """
    output_path = Path(output_dir)

    manifest = {
        "version": "1.0",
        "generated_for": config["meta"]["site_title"],
        "locations": {},
    }

    for location in config["locations"]:
        location_id = location["id"]
        manifest["locations"][location_id] = {
            "id": location_id,
            "name": location["name"],
            "floor": location["floor"],
            "static_image": location["static_image"],
            "widgets": location["widgets"],
            "prompt_base": location.get("prompt_base", ""),
            "viewer_path": f"img/{location_id}/base.png",
            "cache_path": f"cache/metadata/{location_id}.json",
        }

    # Save manifest
    manifest_path = output_path / "asset_manifest.json"
    save_json_file(manifest, manifest_path)


def main() -> None:
    """Main entry point for static world generator."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate static world from existing assets"
    )
    parser.add_argument(
        "--json", required=True, help="Path to world.json configuration"
    )
    parser.add_argument(
        "--out", required=True, help="Output directory for generated files"
    )
    parser.add_argument("--cache", default="static/cache", help="Cache directory")
    parser.add_argument(
        "--provider", default="static", help="Generation provider (static for Option B)"
    )
    parser.add_argument(
        "--seed", type=int, default=424242, help="Random seed (not used in static mode)"
    )

    args = parser.parse_args()

    try:
        # Load and validate configuration
        print(f"📖 Loading world configuration from {args.json}")
        config = load_json_file(args.json)

        print("✅ Validating world configuration...")
        validation_issues = validate_world_config(config)

        if validation_issues:
            print("⚠️ Validation issues found:")
            for issue in validation_issues:
                print(f"   - {issue}")

            if any("not found" in issue for issue in validation_issues):
                print("❌ Critical validation errors - missing assets")
                exit(1)
        else:
            print("✅ Configuration validation passed")

        # Ensure provider is static (Option B)
        if args.provider != "static":
            print(
                "⚠️ Only static provider (Option B) is supported in this implementation"
            )
            args.provider = "static"

        print(f"🗂️ Organizing static assets to {args.out}...")
        asset_results = organize_static_assets(config, args.out, args.cache)

        print("📊 Asset organization results:")
        print(f"   Locations processed: {asset_results['locations_processed']}")
        print(f"   Assets copied: {asset_results['assets_copied']}")
        print(f"   Assets validated: {asset_results['assets_validated']}")

        if asset_results["assets_missing"]:
            print(f"   Missing assets: {len(asset_results['assets_missing'])}")
            for missing in asset_results["assets_missing"]:
                print(f"     - {missing}")

        if asset_results["validation_errors"]:
            print(f"   Validation errors: {len(asset_results['validation_errors'])}")
            for error in asset_results["validation_errors"]:
                print(f"     - {error}")

        print("📋 Generating world metadata...")
        generate_world_metadata(config, asset_results, args.out)

        print("📄 Creating asset manifest...")
        create_asset_manifest(config, args.out)

        print("✅ Static world generation completed successfully!")
        print(f"📁 Output directory: {args.out}")
        print(f"💾 Cache directory: {args.cache}")
        print("🔗 Ready for viewer_builder.py processing")

        # Summary statistics
        total_size = sum(
            f.stat().st_size for f in Path(args.out).rglob("*") if f.is_file()
        )
        print(f"📊 Total output size: {total_size / 1024:.1f} KB")

    except FileNotFoundError as e:
        print(f"❌ File not found: {e}")
        exit(1)
    except json.JSONDecodeError as e:
        print(f"❌ Invalid JSON: {e}")
        exit(1)
    except Exception as e:
        print(f"❌ Error during world generation: {e}")
        exit(1)


if __name__ == "__main__":
    main()
