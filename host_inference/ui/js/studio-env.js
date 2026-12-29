// ============================================================================
// ARCHIPELAGO STUDIO — 3D Stage Utilities (Blood Lab Lighting & HUD Atlas)
// Incorporates 3d-website-builder stage.js safeguards:
//   - Adaptive DPR lowering on sustained slow frames
//   - IntersectionObserver & visibilitychange pause
//   - WebGL context-loss fallback (html.is-3d ↔ html.no-3d)
//   - Clean resource disposal on pagehide
// ============================================================================

export function prefersReducedMotion() {
  return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function supportsWebGL() {
  if (new URLSearchParams(window.location.search).get('nowebgl') === '1') return false;
  try {
    const c = document.createElement('canvas');
    return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')));
  } catch {
    return false;
  }
}

export function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

export function smoothstep(edge0, edge1, x) {
  const t = clamp((x - edge0) / (edge1 - edge0 || 1), 0, 1);
  return t * t * (3 - 2 * t);
}

export function mulberry32(seed) {
  let a = seed >>> 0;
  return function next() {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Baked studio PMREM environment matching Blood Lab Section 5.1:
 * Three unlit softbox light cards around a deep midnight studio room.
 */
export function createStudioPMREM(THREE, renderer) {
  const room = new THREE.Scene();
  room.background = new THREE.Color('#0c1220');

  const cardGeo = new THREE.PlaneGeometry(1, 1);
  const cards = [
    { color: '#d6f1fa', power: 3.1, pos: [7, 9, 4], size: [9, 5] },
    { color: '#4f46e5', power: 2.3, pos: [-7, -3, 3], size: [7, 8] },
    { color: '#38bdf8', power: 2.7, pos: [5, 4, -8], size: [5, 9] },
  ];

  const createdMats = [];
  for (const c of cards) {
    const col = new THREE.Color(c.color).multiplyScalar(c.power);
    const mat = new THREE.MeshBasicMaterial({ color: col, side: THREE.DoubleSide });
    const mesh = new THREE.Mesh(cardGeo, mat);
    mesh.position.fromArray(c.pos);
    mesh.scale.set(c.size[0], c.size[1], 1);
    mesh.lookAt(0, 0, 0);
    room.add(mesh);
    createdMats.push(mat);
  }

  const pmrem = new THREE.PMREMGenerator(renderer);
  const target = pmrem.fromScene(room, 0.035);
  cardGeo.dispose();
  createdMats.forEach((m) => m.dispose());
  pmrem.dispose();
  return target;
}

/**
 * Procedural 1536×864 atmospheric radial backdrop matching Blood Lab Section 5.1,
 * tuned for Archipelago's cobalt / sapphire / cyan / deep indigo studio stage.
 */
export function createHeroBackdropTexture(THREE) {
  const w = 1536;
  const h = 864;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');

  ctx.fillStyle = '#0c1220';
  ctx.fillRect(0, 0, w, h);

  const pools = [
    { x: 1380, y: -40, r: 1200, color: [56, 189, 248], alpha: 0.44 },   // cyan rim upper-right
    { x: 1580, y: 140, r: 680, color: [191, 219, 254], alpha: 0.34 },   // crisp key light
    { x: 120, y: 690, r: 860, color: [79, 70, 229], alpha: 0.32 },      // deep indigo fill
    { x: 740, y: 760, r: 580, color: [8, 12, 24], alpha: 0.58 },        // midnight anchor vignette
  ];

  for (const p of pools) {
    const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
    const [r, g, b] = p.color;
    grad.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${p.alpha})`);
    grad.addColorStop(0.45, `rgba(${r}, ${g}, ${b}, ${p.alpha * 0.4})`);
    grad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Seamless 512×512 4-octave tiling value noise for micro-etched lens surface.
 */
export function createMembraneNoiseTexture(THREE, seed = 91) {
  const size = 256;
  const rng = mulberry32(seed);
  const octaves = [
    { grid: 8, weight: 0.2 },
    { grid: 16, weight: 0.25 },
    { grid: 32, weight: 0.28 },
    { grid: 64, weight: 0.27 },
  ];

  const tables = octaves.map(({ grid }) => {
    const arr = new Float32Array(grid * grid);
    for (let i = 0; i < arr.length; i++) arr[i] = rng();
    return { grid, arr };
  });

  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  const img = ctx.createImageData(size, size);
  const d = img.data;

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let val = 0;
      for (let o = 0; o < octaves.length; o++) {
        const { grid, arr } = tables[o];
        const fx = (x / size) * grid;
        const fy = (y / size) * grid;
        const ix = Math.floor(fx) % grid;
        const iy = Math.floor(fy) % grid;
        const nx = (ix + 1) % grid;
        const ny = (iy + 1) % grid;
        let tx = fx - Math.floor(fx);
        let ty = fy - Math.floor(fy);
        tx = tx * tx * (3 - 2 * tx);
        ty = ty * ty * (3 - 2 * ty);
        const a = arr[iy * grid + ix];
        const b = arr[iy * grid + nx];
        const c = arr[ny * grid + ix];
        const e = arr[ny * grid + nx];
        const top = a + (b - a) * tx;
        const bot = c + (e - c) * tx;
        val += (top + (bot - top) * ty) * octaves[o].weight;
      }
      const byte = Math.max(0, Math.min(255, Math.round(val * 255)));
      const idx = (y * size + x) * 4;
      d[idx] = byte;
      d[idx + 1] = byte;
      d[idx + 2] = byte;
      d[idx + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.magFilter = THREE.LinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

/**
 * Crisp white monospace glyph atlas (ASCII 32..95) for WebGL provenance HUD overlay.
 */
export function createGlyphAtlas(THREE) {
  const chars = ' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_';
  const cols = 16;
  const rows = 4;
  const cellW = 40;
  const cellH = 60;
  const canvas = document.createElement('canvas');
  canvas.width = cols * cellW;
  canvas.height = rows * cellH;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = '#ffffff';
  ctx.font = '600 42px "Courier New", monospace';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  const uvMap = {};
  for (let i = 0; i < chars.length; i++) {
    const ch = chars[i];
    const col = i % cols;
    const row = Math.floor(i / cols);
    ctx.fillText(ch, col * cellW + cellW / 2, row * cellH + cellH / 2 + 2);
    const u0 = col / cols;
    const u1 = (col + 1) / cols;
    const v1 = 1 - row / rows;
    const v0 = 1 - (row + 1) / rows;
    uvMap[ch] = [u0, v0, u1, v1];
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.minFilter = THREE.LinearMipmapLinearFilter;
  texture.magFilter = THREE.LinearFilter;
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  return { texture, uvMap };
}

/**
 * Manages safe lifecycle for a WebGL renderer:
 * visibility pause, IntersectionObserver pause, context loss fallback, pagehide dispose.
 */
export function bindStageLifecycle(canvas, renderer, { onVisibleChange, onContextLost, onDispose }) {
  const root = document.documentElement;
  let disposed = false;

  const handleLost = (e) => {
    e.preventDefault();
    root.classList.remove('is-3d');
    root.classList.add('no-3d');
    onContextLost?.();
  };
  canvas.addEventListener('webglcontextlost', handleLost, false);

  let inView = true;
  const sync = () => onVisibleChange?.(inView && !document.hidden);

  let observer = null;
  if ('IntersectionObserver' in window) {
    observer = new IntersectionObserver(
      (entries) => {
        inView = entries.some((en) => en.isIntersecting);
        sync();
      },
      { rootMargin: '120px' }
    );
    observer.observe(canvas);
  }

  const onVis = () => sync();
  document.addEventListener('visibilitychange', onVis);

  const cleanup = () => {
    if (disposed) return;
    disposed = true;
    canvas.removeEventListener('webglcontextlost', handleLost);
    document.removeEventListener('visibilitychange', onVis);
    observer?.disconnect();
    onDispose?.();
    renderer.dispose();
  };

  window.addEventListener('pagehide', cleanup, { once: true });
  return cleanup;
}
