# PSB Particle Viewer

A tool to convert and preview Tree of Savior particle effect files (.psb/.plb).

Converts binary particle files into an editable format with:
- Extracted PNG textures (sprite sheets)
- JSON particle definitions
- Self-contained HTML viewer (just double-click to open)

## Installation

```bash
pip install -r requirements.txt
```

Requirements: Python 3.8+, numpy, Pillow

## Usage

1. Place your `.psb` files in the `input/` folder (preserving directory structure)
2. Place corresponding textures (`.tga`, `.dds`, `.png`) alongside or in a `texture/` sibling folder
3. Run:

```bash
python convert.py
```

4. Open any `viewer.html` in the `output/` folder

## Input Structure

The converter searches for textures in these locations relative to each PSB file:
- Same directory as the PSB
- `../texture/` (sibling texture folder)
- `input/effect.ipf/forkparticle/texture/`

Example input structure:
```
input/
└── effect.ipf/
    └── forkparticle/
        ├── psb/
        │   └── F_effect_name.psb
        └── texture/
            └── sprite_sheet.tga
```

## Output Structure

Each PSB file gets its own folder:
```
output/
└── effect.ipf/
    └── forkparticle/
        └── psb/
            └── F_effect_name/
                ├── viewer.html      # Self-contained viewer (double-click to open)
                ├── particle.json    # Editable particle settings
                └── textures/
                    └── sprite_sheet.png   # Editable sprite sheet
```

## Viewer Features

- **Play/Pause** - Control animation playback
- **Time Scale** - Slow motion or speed up
- **Global Scale** - Resize all particles
- **Load New Texture** - Pick an edited PNG to preview changes instantly
- **Per-emitter controls**:
  - Enable/disable individual emitters
  - Emission rate, radius, spread
  - Particle lifetime, speed, scale fade, alpha fade
  - Gravity, animation FPS, blend mode
- **Export JSON** - Save your edited settings

## Editing Workflow

1. Run `python convert.py`
2. Open `output/.../viewer.html` in your browser
3. Edit `output/.../textures/*.png` in Photoshop/GIMP
4. Click **"Load New Texture..."** in viewer to preview changes
5. Tweak particle settings in the sidebar
6. Click **"Export JSON"** to save settings

## File Formats

### PSB Binary Format

The PSB format contains:
- Header: signature, version, data offset
- Chunks: named emitter groups with texture references
- Texture blocks: sprite sheet names and UV animation data

### particle.json

```json
{
  "name": "effect_name",
  "emitters": [
    {
      "name": "emitter_0",
      "texture": "sprite.tga",
      "animation": {
        "h_frames": 4,
        "v_frames": 4,
        "total_frames": 16,
        "fps": 15
      },
      "emission": {
        "rate": 5,
        "radius": 20,
        "spread": 180
      },
      "particle": {
        "lifetime": 2.0,
        "speed_min": 20,
        "speed_max": 50,
        "scale_start": 1.0,
        "scale_end": 0.5,
        "alpha_start": 1.0,
        "alpha_end": 0.0
      },
      "blend_mode": "additive",
      "enabled": true
    }
  ]
}
```

## Commands

```bash
# Convert all files in input/ to output/
python convert.py

# Show info about a specific PSB file
python convert.py --info path/to/file.psb
```

## Credits

All credits go to [SalmanTKhan](https://github.com/SalmanTKhan)
