#!/usr/bin/env python3
"""
PSB/PLB Particle Converter

Converts Tree of Savior Fork Particle files (.psb/.plb) to an editable format.
Just run: python convert.py

Input:  ./input/
Output: ./output/ (auto-cleared on each run)
"""

import shutil
import sys
from pathlib import Path
from typing import List, Tuple

from psb_parser import parse_psb_file, PsbFile
from particle_exporter import export_particle_effect
from texture_loader import get_texture_search_paths


# Default paths relative to script location
SCRIPT_DIR = Path(__file__).parent
INPUT_DIR = SCRIPT_DIR / "input"
OUTPUT_DIR = SCRIPT_DIR / "output"


def print_info(psb: PsbFile, filepath: str) -> None:
    """Print detailed information about a PSB file."""
    print(f"\n{'='*60}")
    print(f"PSB File: {filepath}")
    print(f"{'='*60}")
    print(f"  Signature:   {psb.signature!r}")
    print(f"  Version:     {psb.version}")
    print(f"  Chunks:      {len(psb.chunks)}")

    total_textures = 0
    texture_names = set()

    for chunk in psb.chunks:
        for tex in chunk.textures:
            total_textures += 1
            texture_names.add(tex.name)

    print(f"  Emitters:    {total_textures}")
    print(f"  Textures:    {len(texture_names)}")


def convert_single(input_path: Path, output_dir: Path, input_root: Path) -> bool:
    """Convert a single PSB file to editable particle format."""
    if not input_path.exists():
        print(f"Error: File not found: {input_path}")
        return False

    print(f"Converting: {input_path.name}")

    psb = parse_psb_file(str(input_path))
    if psb is None:
        print(f"Error: Failed to parse PSB file")
        return False

    texture_paths = get_texture_search_paths(str(input_path), str(input_root))

    return export_particle_effect(
        psb,
        str(output_dir),
        input_path.name,
        texture_paths
    )


def find_psb_files(directory: Path) -> List[Path]:
    """Recursively find all PSB/PLB files in a directory."""
    files = []
    for ext in ('*.psb', '*.plb', '*.PSB', '*.PLB'):
        files.extend(directory.rglob(ext))
    return sorted(files)


def convert_all() -> Tuple[int, int]:
    """Convert all PSB/PLB files from input/ to output/."""

    # Check input exists
    if not INPUT_DIR.exists():
        INPUT_DIR.mkdir(parents=True)
        print(f"Created input folder: {INPUT_DIR}")
        print("Place your .psb files there and run again.")
        return 0, 0

    # Find all PSB files
    files = find_psb_files(INPUT_DIR)

    if not files:
        print(f"No PSB/PLB files found in {INPUT_DIR}")
        print("Place your .psb files there and run again.")
        return 0, 0

    # Clear output folder
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
        print(f"Cleared output folder")
    OUTPUT_DIR.mkdir(parents=True)

    print(f"Found {len(files)} PSB/PLB files")
    print(f"Input:  {INPUT_DIR}")
    print(f"Output: {OUTPUT_DIR}\n")

    success_count = 0
    fail_count = 0

    for filepath in files:
        # Each PSB gets its own folder, preserving relative path
        rel_path = filepath.relative_to(INPUT_DIR)
        effect_output_dir = OUTPUT_DIR / rel_path.parent / filepath.stem

        print(f"\n[{success_count + fail_count + 1}/{len(files)}] {rel_path}")

        if convert_single(filepath, effect_output_dir, INPUT_DIR):
            success_count += 1
        else:
            fail_count += 1

    print(f"\n{'='*60}")
    print(f"Done! {success_count} converted, {fail_count} failed")

    if success_count > 0:
        print(f"\nOpen any viewer.html in the output folder to preview!")

    return success_count, fail_count


def main():
    print("PSB Particle Converter")
    print("="*60)

    # Check for --info flag
    if len(sys.argv) > 1 and sys.argv[1] == '--info':
        if len(sys.argv) > 2:
            psb = parse_psb_file(sys.argv[2])
            if psb:
                print_info(psb, sys.argv[2])
                return 0
        else:
            print("Usage: python convert.py --info <file.psb>")
        return 1

    success, failed = convert_all()
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
