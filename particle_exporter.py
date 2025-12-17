"""
Particle exporter - exports PSB files to an editable format:
- Textures as PNG files
- Particle definitions as JSON
- Self-contained HTML viewer (no server required)
"""

import base64
import json
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Set

from psb_parser import PsbFile, parse_psb_file
from texture_loader import find_texture, load_texture, image_to_png_bytes, get_texture_search_paths


VIEWER_HTML_TEMPLATE = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{TITLE}}</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: 'Segoe UI', Arial, sans-serif;
            background: #1a1a2e;
            color: #eee;
            display: flex;
            height: 100vh;
            overflow: hidden;
        }
        #sidebar {
            width: 320px;
            background: #16213e;
            padding: 15px;
            overflow-y: auto;
            border-right: 1px solid #0f3460;
        }
        #canvas-container {
            flex: 1;
            display: flex;
            align-items: center;
            justify-content: center;
            background: #0a0a15;
            position: relative;
        }
        canvas { border: 1px solid #333; }
        h1 { font-size: 18px; margin-bottom: 15px; color: #e94560; }
        h2 { font-size: 14px; margin: 15px 0 10px; color: #0f4c75; border-bottom: 1px solid #0f3460; padding-bottom: 5px; }
        h3 { font-size: 12px; margin: 10px 0 5px; color: #3282b8; }
        .control-group { margin-bottom: 10px; }
        label { display: block; font-size: 11px; color: #888; margin-bottom: 3px; }
        input[type="range"] { width: 100%; }
        input[type="number"] { width: 60px; background: #1a1a2e; border: 1px solid #333; color: #eee; padding: 3px; }
        select { background: #1a1a2e; border: 1px solid #333; color: #eee; padding: 5px; width: 100%; }
        button {
            background: #e94560; color: white; border: none;
            padding: 8px 15px; cursor: pointer; margin: 5px 5px 5px 0; border-radius: 3px;
        }
        button:hover { background: #ff6b6b; }
        button.secondary { background: #0f4c75; }
        button.secondary:hover { background: #3282b8; }
        .emitter-item {
            background: #1a1a2e; padding: 10px; margin: 5px 0;
            border-radius: 5px; border-left: 3px solid #e94560;
        }
        .emitter-item.disabled { opacity: 0.5; border-left-color: #333; }
        .emitter-header { display: flex; align-items: center; justify-content: space-between; cursor: pointer; }
        .emitter-details { display: none; margin-top: 10px; }
        .emitter-item.expanded .emitter-details { display: block; }
        #stats {
            position: absolute; top: 10px; left: 10px;
            background: rgba(0,0,0,0.7); padding: 10px; font-size: 12px; border-radius: 5px;
        }
        #bg-color { position: absolute; bottom: 10px; right: 10px; }
        .slider-row { display: flex; align-items: center; gap: 10px; }
        .slider-row input[type="range"] { flex: 1; }
        .slider-row span { min-width: 40px; text-align: right; font-size: 11px; }
    </style>
</head>
<body>
    <div id="sidebar">
        <h1>{{TITLE}}</h1>
        <h2>Texture</h2>
        <input type="file" id="texture-input" accept="image/*" style="display:none">
        <button id="btn-load-texture" class="secondary">Load New Texture...</button>
        <div id="texture-name" style="font-size:11px;color:#888;margin-top:5px;"></div>
        <h2>Playback</h2>
        <button id="btn-play">Pause</button>
        <button id="btn-restart" class="secondary">Restart</button>
        <h2>Global Settings</h2>
        <div class="control-group">
            <label>Time Scale</label>
            <div class="slider-row">
                <input type="range" id="time-scale" min="0.1" max="3" step="0.1" value="1">
                <span id="time-scale-val">1.0x</span>
            </div>
        </div>
        <div class="control-group">
            <label>Global Scale</label>
            <div class="slider-row">
                <input type="range" id="global-scale" min="0.1" max="5" step="0.1" value="1">
                <span id="global-scale-val">1.0x</span>
            </div>
        </div>
        <h2>Emitters</h2>
        <div class="control-group">
            <button id="btn-enable-all" class="secondary">Enable All</button>
            <button id="btn-disable-all" class="secondary">Disable All</button>
        </div>
        <div id="emitter-list"></div>
        <h2>Export</h2>
        <button id="btn-export" class="secondary">Export JSON</button>
    </div>
    <div id="canvas-container">
        <canvas id="canvas" width="800" height="600"></canvas>
        <div id="stats">
            <div>Particles: <span id="stat-particles">0</span></div>
            <div>FPS: <span id="stat-fps">0</span></div>
        </div>
        <div id="bg-color">
            <label>BG: <input type="color" id="bg-picker" value="#0a0a15"></label>
        </div>
    </div>
<script>
const PARTICLE_DATA = {{PARTICLE_JSON}};
const TEXTURE_DATA = {{TEXTURE_JSON}};

class Particle {
    constructor(emitter, x, y) {
        this.emitter = emitter;
        this.x = x; this.y = y; this.age = 0;
        this.lifetime = emitter.config.particle.lifetime;
        const spread = emitter.config.emission.spread * Math.PI / 180;
        const angle = -Math.PI/2 + (Math.random() - 0.5) * spread;
        const speed = emitter.config.particle.speed_min + Math.random() * (emitter.config.particle.speed_max - emitter.config.particle.speed_min);
        this.vx = Math.cos(angle) * speed;
        this.vy = Math.sin(angle) * speed;
        this.frame = 0; this.frameTime = 0;
        this.rotation = Math.random() * Math.PI * 2;
        this.rotationSpeed = emitter.config.particle.rotation_speed * (Math.random() - 0.5) * 2;
    }
    update(dt, globalScale) {
        this.age += dt;
        if (this.age >= this.lifetime) return false;
        const gravity = this.emitter.config.particle.gravity;
        this.vx += gravity[0] * dt; this.vy += gravity[1] * dt;
        this.x += this.vx * dt * globalScale; this.y += this.vy * dt * globalScale;
        this.rotation += this.rotationSpeed * dt;
        const anim = this.emitter.config.animation;
        this.frameTime += dt;
        const frameDuration = 1 / anim.fps;
        if (this.frameTime >= frameDuration) {
            this.frameTime -= frameDuration;
            this.frame = (this.frame + 1) % anim.total_frames;
        }
        return true;
    }
    draw(ctx, globalScale) {
        const t = this.age / this.lifetime;
        const config = this.emitter.config.particle;
        const scale = config.scale_start + (config.scale_end - config.scale_start) * t;
        const alpha = config.alpha_start + (config.alpha_end - config.alpha_start) * t;
        if (alpha <= 0 || !this.emitter.texture) return;
        const anim = this.emitter.config.animation;
        const tex = this.emitter.texture;
        const frameX = this.frame % anim.h_frames;
        const frameY = Math.floor(this.frame / anim.h_frames);
        const frameW = tex.width / anim.h_frames;
        const frameH = tex.height / anim.v_frames;
        ctx.save();
        ctx.globalAlpha = alpha;
        if (this.emitter.config.blend_mode === 'additive') ctx.globalCompositeOperation = 'lighter';
        ctx.translate(this.x, this.y);
        ctx.rotate(this.rotation);
        ctx.scale(scale * globalScale, scale * globalScale);
        const drawSize = Math.max(frameW, frameH);
        ctx.drawImage(tex, frameX * frameW, frameY * frameH, frameW, frameH, -drawSize/2, -drawSize/2, drawSize, drawSize);
        ctx.restore();
    }
}

class Emitter {
    constructor(config, texture) {
        this.config = config; this.texture = texture;
        this.particles = []; this.emitAccum = 0;
    }
    update(dt, globalScale, centerX, centerY) {
        if (!this.config.enabled) { this.particles = []; return; }
        this.emitAccum += this.config.emission.rate * dt;
        while (this.emitAccum >= 1) {
            this.emitAccum--;
            const radius = this.config.emission.radius * Math.random() * globalScale;
            const angle = Math.random() * Math.PI * 2;
            this.particles.push(new Particle(this, centerX + Math.cos(angle) * radius, centerY + Math.sin(angle) * radius));
        }
        this.particles = this.particles.filter(p => p.update(dt, globalScale));
    }
    draw(ctx, globalScale) { for (const p of this.particles) p.draw(ctx, globalScale); }
}

class ParticleViewer {
    constructor() {
        this.canvas = document.getElementById('canvas');
        this.ctx = this.canvas.getContext('2d');
        this.particleData = PARTICLE_DATA;
        this.emitters = []; this.textures = {};
        this.playing = true; this.timeScale = 1; this.globalScale = 1;
        this.lastTime = 0; this.frameCount = 0; this.fpsTime = 0; this.fps = 0;
        this.setupUI();
        this.loadTextures().then(() => { this.createEmitters(); this.renderEmitterList(); this.start(); });
    }
    setupUI() {
        document.getElementById('btn-play').onclick = () => this.togglePlay();
        document.getElementById('btn-restart').onclick = () => this.restart();
        document.getElementById('btn-enable-all').onclick = () => this.setAllEmitters(true);
        document.getElementById('btn-disable-all').onclick = () => this.setAllEmitters(false);
        document.getElementById('btn-export').onclick = () => this.exportJSON();
        document.getElementById('btn-load-texture').onclick = () => document.getElementById('texture-input').click();
        document.getElementById('texture-input').onchange = (e) => this.loadNewTexture(e);
        document.getElementById('time-scale').oninput = (e) => {
            this.timeScale = parseFloat(e.target.value);
            document.getElementById('time-scale-val').textContent = this.timeScale.toFixed(1) + 'x';
        };
        document.getElementById('global-scale').oninput = (e) => {
            this.globalScale = parseFloat(e.target.value);
            document.getElementById('global-scale-val').textContent = this.globalScale.toFixed(1) + 'x';
        };
        document.getElementById('bg-picker').oninput = (e) => {
            document.getElementById('canvas-container').style.background = e.target.value;
        };
    }
    async loadTextures() {
        const promises = [];
        for (const [name, dataUrl] of Object.entries(TEXTURE_DATA)) {
            promises.push(new Promise((resolve) => {
                const img = new Image();
                img.onload = () => { this.textures[name] = img; resolve(); };
                img.onerror = () => resolve();
                img.src = dataUrl;
            }));
        }
        await Promise.all(promises);
    }
    createEmitters() {
        this.emitters = [];
        for (const config of this.particleData.emitters) {
            this.emitters.push(new Emitter(config, this.textures[config.texture]));
        }
    }
    renderEmitterList() {
        const list = document.getElementById('emitter-list');
        list.innerHTML = '';
        for (let i = 0; i < this.emitters.length; i++) {
            const emitter = this.emitters[i];
            const config = emitter.config;
            const div = document.createElement('div');
            div.className = 'emitter-item' + (config.enabled ? '' : ' disabled');
            div.innerHTML = `
                <div class="emitter-header">
                    <label><input type="checkbox" ${config.enabled ? 'checked' : ''} data-idx="${i}"> ${config.name}</label>
                    <span>${config.animation.h_frames}x${config.animation.v_frames}</span>
                </div>
                <div class="emitter-details">
                    <h3>Emission</h3>
                    <div class="control-group"><label>Rate</label><input type="number" value="${config.emission.rate}" data-idx="${i}" data-prop="emission.rate" min="0" max="100"></div>
                    <div class="control-group"><label>Radius</label><input type="number" value="${config.emission.radius}" data-idx="${i}" data-prop="emission.radius" min="0" max="200"></div>
                    <div class="control-group"><label>Spread</label><input type="number" value="${config.emission.spread}" data-idx="${i}" data-prop="emission.spread" min="0" max="360"></div>
                    <h3>Particle</h3>
                    <div class="control-group"><label>Lifetime</label><input type="number" value="${config.particle.lifetime}" data-idx="${i}" data-prop="particle.lifetime" min="0.1" max="10" step="0.1"></div>
                    <div class="control-group"><label>Speed Min/Max</label>
                        <input type="number" value="${config.particle.speed_min}" data-idx="${i}" data-prop="particle.speed_min" min="0" max="500" style="width:50px">
                        <input type="number" value="${config.particle.speed_max}" data-idx="${i}" data-prop="particle.speed_max" min="0" max="500" style="width:50px">
                    </div>
                    <div class="control-group"><label>Scale Start/End</label>
                        <input type="number" value="${config.particle.scale_start}" data-idx="${i}" data-prop="particle.scale_start" min="0" max="5" step="0.1" style="width:50px">
                        <input type="number" value="${config.particle.scale_end}" data-idx="${i}" data-prop="particle.scale_end" min="0" max="5" step="0.1" style="width:50px">
                    </div>
                    <div class="control-group"><label>Alpha Start/End</label>
                        <input type="number" value="${config.particle.alpha_start}" data-idx="${i}" data-prop="particle.alpha_start" min="0" max="1" step="0.1" style="width:50px">
                        <input type="number" value="${config.particle.alpha_end}" data-idx="${i}" data-prop="particle.alpha_end" min="0" max="1" step="0.1" style="width:50px">
                    </div>
                    <div class="control-group"><label>Gravity Y</label><input type="number" value="${config.particle.gravity[1]}" data-idx="${i}" data-prop="particle.gravity.1" min="-500" max="500"></div>
                    <h3>Animation</h3>
                    <div class="control-group"><label>FPS</label><input type="number" value="${config.animation.fps}" data-idx="${i}" data-prop="animation.fps" min="1" max="60"></div>
                    <h3>Blend</h3>
                    <select data-idx="${i}" data-prop="blend_mode">
                        <option value="normal" ${config.blend_mode === 'normal' ? 'selected' : ''}>Normal</option>
                        <option value="additive" ${config.blend_mode === 'additive' ? 'selected' : ''}>Additive</option>
                    </select>
                </div>`;
            div.querySelector('.emitter-header').onclick = (e) => { if (e.target.type !== 'checkbox') div.classList.toggle('expanded'); };
            div.querySelector('input[type="checkbox"]').onchange = (e) => {
                const idx = parseInt(e.target.dataset.idx);
                this.emitters[idx].config.enabled = e.target.checked;
                div.classList.toggle('disabled', !e.target.checked);
            };
            div.querySelectorAll('input[data-prop], select[data-prop]').forEach(input => {
                input.onchange = (e) => {
                    const idx = parseInt(e.target.dataset.idx);
                    const prop = e.target.dataset.prop;
                    let value = e.target.type === 'number' ? parseFloat(e.target.value) : e.target.value;
                    const parts = prop.split('.');
                    let obj = this.emitters[idx].config;
                    for (let i = 0; i < parts.length - 1; i++) obj = obj[parts[i]];
                    obj[parts[parts.length - 1]] = value;
                };
            });
            list.appendChild(div);
        }
    }
    setAllEmitters(enabled) { for (const e of this.emitters) e.config.enabled = enabled; this.renderEmitterList(); }
    togglePlay() { this.playing = !this.playing; document.getElementById('btn-play').textContent = this.playing ? 'Pause' : 'Play'; }
    restart() { for (const e of this.emitters) { e.particles = []; e.emitAccum = 0; } }
    loadNewTexture(e) {
        const file = e.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = (ev) => {
            const img = new Image();
            img.onload = () => {
                // Update all textures to use this new image
                for (const name of Object.keys(this.textures)) {
                    this.textures[name] = img;
                }
                // Update all emitters
                for (const emitter of this.emitters) {
                    emitter.texture = img;
                }
                document.getElementById('texture-name').textContent = file.name + ' (' + img.width + 'x' + img.height + ')';
                this.restart();
            };
            img.src = ev.target.result;
        };
        reader.readAsDataURL(file);
    }
    exportJSON() {
        for (let i = 0; i < this.emitters.length; i++) this.particleData.emitters[i] = this.emitters[i].config;
        const blob = new Blob([JSON.stringify(this.particleData, null, 2)], { type: 'application/json' });
        const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
        a.download = 'particle.json'; a.click(); URL.revokeObjectURL(a.href);
    }
    start() { this.lastTime = performance.now(); this.animate(); }
    animate() {
        const now = performance.now();
        const dt = Math.min((now - this.lastTime) / 1000, 0.1) * this.timeScale;
        this.lastTime = now;
        this.frameCount++;
        if (now - this.fpsTime > 1000) { this.fps = this.frameCount; this.frameCount = 0; this.fpsTime = now; document.getElementById('stat-fps').textContent = this.fps; }
        if (this.playing) {
            const cx = this.canvas.width / 2, cy = this.canvas.height / 2;
            for (const e of this.emitters) e.update(dt, this.globalScale, cx, cy);
        }
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        let total = 0;
        for (const e of this.emitters) { e.draw(this.ctx, this.globalScale); total += e.particles.length; }
        document.getElementById('stat-particles').textContent = total;
        requestAnimationFrame(() => this.animate());
    }
}
new ParticleViewer();
</script>
</body>
</html>'''


def export_particle_effect(
    psb: PsbFile,
    output_dir: str,
    source_filename: str,
    texture_search_paths: List[str]
) -> bool:
    """
    Export a PSB particle effect to an editable format.

    Creates:
    - textures/<name>.png - Editable texture files
    - particle.json - Particle system definition
    - viewer.html - Self-contained viewer (no server needed)
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    textures_dir = output_dir / "textures"
    textures_dir.mkdir(exist_ok=True)

    # Track exported textures and their base64 data
    exported_textures: Dict[str, dict] = {}
    texture_base64: Dict[str, str] = {}

    # Build particle definition
    particle_data = {
        "name": Path(source_filename).stem,
        "source_file": source_filename,
        "psb_version": psb.version,
        "emitters": []
    }

    emitter_id = 0
    for chunk_idx, chunk in enumerate(psb.chunks):
        for tex_idx, tex in enumerate(chunk.textures):
            # Export texture if not already done
            if tex.name and tex.name not in exported_textures:
                tex_path = find_texture(tex.name, texture_search_paths)
                if tex_path:
                    image = load_texture(tex_path)
                    if image:
                        # Save as PNG file
                        png_name = Path(tex.name).stem + ".png"
                        png_path = textures_dir / png_name

                        if image.mode != 'RGBA':
                            image = image.convert('RGBA')
                        image.save(str(png_path), 'PNG')

                        # Also create base64 for embedded viewer
                        png_bytes = image_to_png_bytes(image)
                        b64 = base64.b64encode(png_bytes).decode('ascii')
                        texture_base64[tex.name] = f"data:image/png;base64,{b64}"

                        exported_textures[tex.name] = {
                            "file": f"textures/{png_name}",
                            "width": image.width,
                            "height": image.height
                        }
                        print(f"  Exported texture: {png_name} ({image.width}x{image.height})")

            # Create emitter definition
            emitter = {
                "id": emitter_id,
                "name": f"{chunk.name}_{tex_idx}" if chunk.name else f"emitter_{emitter_id}",
                "chunk": chunk.name or f"chunk_{chunk_idx}",
                "texture": tex.name,
                "animation": {
                    "h_frames": tex.h_frames,
                    "v_frames": tex.v_frames,
                    "total_frames": tex.total_frames,
                    "fps": 15
                },
                "emission": {
                    "shape": "sphere",
                    "radius": 20,
                    "rate": 5,
                    "spread": 180,
                    "direction": [0, 1, 0]
                },
                "particle": {
                    "lifetime": 2.0,
                    "speed_min": 20,
                    "speed_max": 50,
                    "scale_start": 1.0,
                    "scale_end": 0.5,
                    "alpha_start": 1.0,
                    "alpha_end": 0.0,
                    "gravity": [0, 0, 0],
                    "rotation_speed": 0
                },
                "blend_mode": "additive",
                "enabled": emitter_id < 5
            }
            particle_data["emitters"].append(emitter)
            emitter_id += 1

    particle_data["textures"] = exported_textures

    # Write JSON
    json_path = output_dir / "particle.json"
    with open(json_path, 'w') as f:
        json.dump(particle_data, f, indent=2)

    # Create self-contained HTML viewer
    title = Path(source_filename).stem
    html_content = VIEWER_HTML_TEMPLATE.replace('{{TITLE}}', title)
    html_content = html_content.replace('{{PARTICLE_JSON}}', json.dumps(particle_data))
    html_content = html_content.replace('{{TEXTURE_JSON}}', json.dumps(texture_base64))

    html_path = output_dir / "viewer.html"
    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html_content)

    print(f"  Exported {len(particle_data['emitters'])} emitters")
    print(f"  Created: {json_path.name}, viewer.html, textures/")
    return True


def convert_psb_to_particle(
    input_path: str,
    output_dir: str,
    input_root: str
) -> bool:
    """Convert a PSB file to editable particle format."""
    input_path = Path(input_path)

    if not input_path.exists():
        print(f"Error: File not found: {input_path}")
        return False

    psb = parse_psb_file(str(input_path))
    if psb is None:
        print(f"Error: Failed to parse PSB file")
        return False

    texture_paths = get_texture_search_paths(str(input_path), input_root)

    return export_particle_effect(
        psb,
        output_dir,
        input_path.name,
        texture_paths
    )
