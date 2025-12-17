"""
Texture loading utilities for PSB to GLB conversion.
Supports TGA, DDS, and PNG formats.
"""

import io
import struct
from pathlib import Path
from typing import Optional, Tuple, List

from PIL import Image


def load_tga(data: bytes) -> Optional[Image.Image]:
    """Load a TGA image from bytes."""
    try:
        return Image.open(io.BytesIO(data))
    except Exception as e:
        print(f"Warning: Failed to load TGA: {e}")
        return None


def load_png(data: bytes) -> Optional[Image.Image]:
    """Load a PNG image from bytes."""
    try:
        return Image.open(io.BytesIO(data))
    except Exception as e:
        print(f"Warning: Failed to load PNG: {e}")
        return None


def load_dds(data: bytes) -> Optional[Image.Image]:
    """
    Load a DDS image from bytes.
    Basic DDS support for uncompressed and DXT1/DXT5 formats.
    """
    try:
        # Try PIL first (has limited DDS support)
        return Image.open(io.BytesIO(data))
    except Exception:
        pass

    # Manual DDS parsing for common formats
    try:
        if len(data) < 128:
            return None

        magic = data[0:4]
        if magic != b'DDS ':
            return None

        # Parse DDS header
        header_size = struct.unpack_from('<I', data, 4)[0]
        flags = struct.unpack_from('<I', data, 8)[0]
        height = struct.unpack_from('<I', data, 12)[0]
        width = struct.unpack_from('<I', data, 16)[0]
        pitch_or_linear_size = struct.unpack_from('<I', data, 20)[0]
        depth = struct.unpack_from('<I', data, 24)[0]
        mip_map_count = struct.unpack_from('<I', data, 28)[0]

        # Pixel format at offset 76
        pf_size = struct.unpack_from('<I', data, 76)[0]
        pf_flags = struct.unpack_from('<I', data, 80)[0]
        four_cc = data[84:88]
        rgb_bit_count = struct.unpack_from('<I', data, 88)[0]
        r_mask = struct.unpack_from('<I', data, 92)[0]
        g_mask = struct.unpack_from('<I', data, 96)[0]
        b_mask = struct.unpack_from('<I', data, 100)[0]
        a_mask = struct.unpack_from('<I', data, 104)[0]

        data_offset = 4 + header_size  # Magic + header

        # Check for uncompressed RGBA
        if pf_flags & 0x40:  # DDPF_RGB
            if rgb_bit_count == 32:
                # 32-bit RGBA
                img = Image.new('RGBA', (width, height))
                pixels = []
                pixel_data = data[data_offset:]

                for y in range(height):
                    for x in range(width):
                        idx = (y * width + x) * 4
                        if idx + 4 <= len(pixel_data):
                            b, g, r, a = pixel_data[idx:idx+4]
                            pixels.append((r, g, b, a))
                        else:
                            pixels.append((0, 0, 0, 0))

                img.putdata(pixels)
                return img

            elif rgb_bit_count == 24:
                # 24-bit RGB
                img = Image.new('RGB', (width, height))
                pixels = []
                pixel_data = data[data_offset:]

                for y in range(height):
                    for x in range(width):
                        idx = (y * width + x) * 3
                        if idx + 3 <= len(pixel_data):
                            b, g, r = pixel_data[idx:idx+3]
                            pixels.append((r, g, b))
                        else:
                            pixels.append((0, 0, 0))

                img.putdata(pixels)
                return img

        print(f"Warning: Unsupported DDS format (fourcc={four_cc}, flags={pf_flags:#x})")
        return None

    except Exception as e:
        print(f"Warning: Failed to parse DDS: {e}")
        return None


def load_texture(filepath: str) -> Optional[Image.Image]:
    """
    Load a texture file and return as PIL Image.

    Args:
        filepath: Path to the texture file

    Returns:
        PIL Image or None if loading failed
    """
    path = Path(filepath)
    if not path.exists():
        return None

    data = path.read_bytes()
    ext = path.suffix.lower()

    if ext == '.tga':
        return load_tga(data)
    elif ext == '.png':
        return load_png(data)
    elif ext == '.dds':
        return load_dds(data)
    else:
        # Try PIL's generic loader
        try:
            return Image.open(io.BytesIO(data))
        except Exception:
            return None


def image_to_png_bytes(image: Image.Image) -> bytes:
    """Convert PIL Image to PNG bytes."""
    buffer = io.BytesIO()
    # Ensure RGBA mode for transparency
    if image.mode != 'RGBA':
        image = image.convert('RGBA')
    image.save(buffer, format='PNG')
    return buffer.getvalue()


def find_texture(texture_name: str, search_paths: List[str]) -> Optional[str]:
    """
    Search for a texture file in multiple paths.

    Args:
        texture_name: Name of the texture (e.g., "butterfly_red.tga")
        search_paths: List of directories to search

    Returns:
        Full path to texture if found, None otherwise
    """
    # Common texture extensions to try
    extensions = ['', '.tga', '.dds', '.png', '.TGA', '.DDS', '.PNG']

    # Remove extension from name if present
    base_name = Path(texture_name).stem
    original_ext = Path(texture_name).suffix

    for search_path in search_paths:
        search_dir = Path(search_path)
        if not search_dir.exists():
            continue

        # Try original name first
        for ext in extensions:
            if ext and original_ext.lower() == ext.lower():
                # Skip if same as original extension
                test_name = texture_name
            elif ext:
                test_name = base_name + ext
            else:
                test_name = texture_name

            test_path = search_dir / test_name
            if test_path.exists():
                return str(test_path)

    return None


def get_texture_search_paths(psb_path: str, input_root: str) -> List[str]:
    """
    Get list of paths to search for textures relative to a PSB file.

    Args:
        psb_path: Path to the PSB file
        input_root: Root input directory

    Returns:
        List of directories to search for textures
    """
    psb_path = Path(psb_path)
    input_root = Path(input_root)

    paths = []

    # 1. Same directory as PSB
    paths.append(str(psb_path.parent))

    # 2. Sibling 'texture' directory (for psb/ -> texture/)
    parent = psb_path.parent
    if parent.name == 'psb':
        texture_dir = parent.parent / 'texture'
        paths.append(str(texture_dir))

    # 3. effect.ipf/forkparticle/texture relative to input root
    effect_texture = input_root / 'effect.ipf' / 'forkparticle' / 'texture'
    paths.append(str(effect_texture))

    # 4. effect.ipf/texture
    effect_texture2 = input_root / 'effect.ipf' / 'texture'
    paths.append(str(effect_texture2))

    return paths
