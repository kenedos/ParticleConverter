"""
PSB (Tree of Savior Fork Particle) file parser.
Parses binary .psb/.plb particle effect files.
"""

import struct
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
from pathlib import Path


@dataclass
class TextureInfo:
    """Information about a texture in a PSB chunk."""
    name: str
    h_frames: int = 1
    v_frames: int = 1
    total_frames: int = 1
    file_offset: int = 0


@dataclass
class GridCandidate:
    """A potential animation grid found via UV scanning."""
    h: int
    v: int
    offset: int
    u1: float
    v1: float


@dataclass
class PsbChunk:
    """A chunk in a PSB file containing emitter data."""
    name: str
    size: int
    textures: List[TextureInfo] = field(default_factory=list)


@dataclass
class PsbFile:
    """Parsed PSB file structure."""
    signature: str
    version: int
    file_size: int
    data_offset: int
    count: int
    chunks: List[PsbChunk] = field(default_factory=list)

    @property
    def all_textures(self) -> List[TextureInfo]:
        """Get all textures from all chunks."""
        result = []
        for chunk in self.chunks:
            result.extend(chunk.textures)
        return result


def read_fixed_string(data: bytes, offset: int, length: int) -> str:
    """Read a null-terminated fixed-length string."""
    string_bytes = data[offset:offset + length]
    null_idx = string_bytes.find(b'\x00')
    if null_idx >= 0:
        string_bytes = string_bytes[:null_idx]
    return string_bytes.decode('ascii', errors='ignore')


def analyze_texture_animation(data: bytes, texture_name: str, texture_offset: int) -> TextureInfo:
    """
    Analyze UV data near a texture definition to detect sprite sheet animation grid.
    Uses heuristic scanning to find valid UV blocks.
    """
    info = TextureInfo(
        name=texture_name,
        h_frames=1,
        v_frames=1,
        total_frames=1,
        file_offset=texture_offset
    )

    try:
        # Search window around texture location
        search_start = max(0, texture_offset - 1000)
        search_end = min(len(data) - 16, texture_offset + 2000)

        candidates: List[GridCandidate] = []

        for i in range(search_start, search_end, 4):
            if i + 16 > len(data):
                break

            u1, v1, u2, v2 = struct.unpack_from('<ffff', data, i)

            # Valid UV frame: all values in [0,1], represents a sub-region
            if (0 <= u1 <= 1 and 0 <= v1 <= 1 and
                0 < u2 <= 1 and 0 < v2 <= 1 and
                u2 > u1 and v2 > v1):

                width = u2 - u1
                height = v2 - v1

                # Filter out extremely thin/small frames
                if width > 0.05 and height > 0.05:
                    inv_width = 1.0 / width
                    inv_height = 1.0 / height

                    h_frames = round(inv_width)
                    v_frames = round(inv_height)

                    # Check size consistency
                    if (abs(inv_width - h_frames) < 0.1 and
                        abs(inv_height - v_frames) < 0.1):

                        # Strict grid alignment check
                        snap_u = u1 * h_frames
                        snap_v = v1 * v_frames

                        if (abs(snap_u - round(snap_u)) < 0.1 and
                            abs(snap_v - round(snap_v)) < 0.1):

                            candidates.append(GridCandidate(
                                h=h_frames,
                                v=v_frames,
                                offset=i,
                                u1=u1,
                                v1=v1
                            ))

        if candidates:
            # Group by grid dimensions
            groups: dict[Tuple[int, int], List[GridCandidate]] = {}
            for c in candidates:
                key = (c.h, c.v)
                if key not in groups:
                    groups[key] = []
                groups[key].append(c)

            # Check for full frame (1x1)
            has_full_frame = (1, 1) in groups

            # Get best sprite sheet candidate (excluding 1x1)
            best_sprite_sheet = None
            best_count = 0
            for key, group in groups.items():
                if key != (1, 1) and len(group) > best_count:
                    best_count = len(group)
                    best_sprite_sheet = (key, group)

            if has_full_frame and best_sprite_sheet:
                key, group = best_sprite_sheet
                # Count unique frames
                unique_positions = set((c.u1, c.v1) for c in group)
                unique_frames = len(unique_positions)

                # Relaxed thresholds: need at least 3 blocks OR 2 unique positions
                if len(group) >= 3 and unique_frames >= 2:
                    info.h_frames = key[0]
                    info.v_frames = key[1]
            elif best_sprite_sheet:
                # No 1x1 found, use best grid guess
                key, _ = best_sprite_sheet
                info.h_frames = key[0]
                info.v_frames = key[1]

            # Sanity cap
            info.h_frames = max(1, min(8, info.h_frames))
            info.v_frames = max(1, min(8, info.v_frames))
            info.total_frames = info.h_frames * info.v_frames

    except Exception as e:
        print(f"Warning: Error analyzing texture '{texture_name}': {e}")

    return info


def parse_psb(data: bytes) -> Optional[PsbFile]:
    """
    Parse a PSB binary file.

    Args:
        data: Raw bytes of the PSB file

    Returns:
        PsbFile object if successful, None otherwise
    """
    if len(data) < 20:
        print("Error: File too small to be a valid PSB")
        return None

    # Read header
    signature = data[0:4].decode('ascii', errors='ignore').rstrip('\x00')
    if signature not in ('PSB', 'PSB '):
        print(f"Error: Invalid PSB signature: {signature!r}")
        return None

    version, file_size, data_offset, count = struct.unpack_from('<iiii', data, 4)

    psb = PsbFile(
        signature=signature,
        version=version,
        file_size=file_size,
        data_offset=data_offset,
        count=count
    )

    # Jump to data section
    pos = data_offset

    # Read chunks
    while pos < len(data) - 260:
        chunk_start = pos

        # Read chunk header
        chunk_name = read_fixed_string(data, pos, 256)
        pos += 256

        if pos + 4 > len(data):
            break

        chunk_size = struct.unpack_from('<i', data, pos)[0]
        pos += 4

        expected_end = chunk_start + chunk_size

        chunk = PsbChunk(name=chunk_name, size=chunk_size)

        # Skip standard properties (940 bytes)
        pos += 940

        # Calculate remaining size
        bytes_remaining = expected_end - pos

        tail_size = 32
        tex_size = 288
        max_tex_count = 16
        extra_data_size = 320

        # Check for extra data (large chunk)
        if bytes_remaining > (max_tex_count * tex_size + tail_size):
            pos += extra_data_size
            bytes_remaining -= extra_data_size

        # Calculate texture count
        tex_count = int(bytes_remaining / tex_size)
        tex_count = max(0, min(16, tex_count))

        # Read textures
        for _ in range(tex_count):
            if pos + tex_size > len(data):
                break

            tex_start_pos = pos

            flag = struct.unpack_from('<i', data, pos)[0]
            pos += 4

            raw_name = read_fixed_string(data, pos, 256)
            texture_name = Path(raw_name).name if raw_name else ""
            pos = tex_start_pos + tex_size

            # Only add if flag is 1 and name is valid
            if flag == 1 and texture_name:
                tex_info = analyze_texture_animation(data, texture_name, tex_start_pos)
                chunk.textures.append(tex_info)

        # Skip tail
        if pos + tail_size <= expected_end:
            pos += tail_size

        # Final alignment
        if pos != expected_end:
            pos = expected_end

        psb.chunks.append(chunk)

    return psb


def parse_psb_file(filepath: str) -> Optional[PsbFile]:
    """
    Parse a PSB file from disk.

    Args:
        filepath: Path to the PSB file

    Returns:
        PsbFile object if successful, None otherwise
    """
    try:
        with open(filepath, 'rb') as f:
            data = f.read()
        return parse_psb(data)
    except Exception as e:
        print(f"Error reading file {filepath}: {e}")
        return None


if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("Usage: python psb_parser.py <file.psb>")
        sys.exit(1)

    psb = parse_psb_file(sys.argv[1])
    if psb:
        print(f"PSB File: {sys.argv[1]}")
        print(f"  Signature: {psb.signature}")
        print(f"  Version: {psb.version}")
        print(f"  Chunks: {len(psb.chunks)}")
        for i, chunk in enumerate(psb.chunks):
            print(f"  Chunk {i}: {chunk.name} ({len(chunk.textures)} textures)")
            for tex in chunk.textures:
                print(f"    - {tex.name} ({tex.h_frames}x{tex.v_frames} = {tex.total_frames} frames)")
