// 3D Interactive Opening Book Showcase Engine — Archipelago Central Repository
// VengeanceUI-inspired procedural book craft adapted for Three.js r128 with lazy mesh instantiation.
(function() {
  'use strict';

  let container = null;
  let scene = null;
  let camera = null;
  let renderer = null;
  let controls = null;
  let bookRoot = null;
  let booksData = [];
  let bookInstances = [];
  let activeIndex = 0;
  let onSelectCallback = null;
  let animFrameId = null;
  let resizeObserver = null;
  let isDetailMode = false;
  let selectedIndex = -1;
  let hoverIndex = -1;
  let pointerX = 0;
  let pointerY = 0;
  let isPointerDragging = false;
  let pointerDownPos = { x: 0, y: 0 };
  let fallbackYaw = 0;
  let fallbackPitch = 0;

  let sharedAssets = null;
  const hitMeshes = [];

  class Spring {
    constructor(v, k = 120, d = 14) {
      this.v = v;
      this.t = v;
      this.vel = 0;
      this.k = k;
      this.d = d;
    }
    set(v) {
      this.v = v;
      this.t = v;
      this.vel = 0;
      return this;
    }
    update(dt) {
      const a = this.k * (this.t - this.v) - this.d * this.vel;
      this.vel += a * dt;
      this.v += this.vel * dt;
      return this.v;
    }
  }

  function mkCanvas(w, h) {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    return c;
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawSpacedText(ctx, text, cx, y, maxWidth) {
    const clean = String(text || '');
    ctx.textAlign = 'center';
    ctx.fillText(clean, cx, y, maxWidth);
  }

  function hexToRgbTuple(hex) {
    const clean = String(hex || '').replace('#', '').trim();
    if (!/^[0-9a-fA-F]{6}$/.test(clean)) return '226,232,240';
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `${r},${g},${b}`;
  }

  function domainPalette(book) {
    const key = String(book.dom || book.domain || '').toLowerCase();
    if (book.primaryColor && book.accentColor) {
      return { bg: book.primaryColor, accent: book.accentColor, spineInk: '#f8fafc' };
    }
    if (key.includes('ai')) return { bg: '#2e1065', accent: '#c084fc', spineInk: '#faf5ff' };
    if (key.includes('os')) return { bg: '#064e3b', accent: '#34d399', spineInk: '#ecfdf5' };
    if (key.includes('dbms') || key.includes('database')) return { bg: '#78350f', accent: '#fbbf24', spineInk: '#fffbeb' };
    if (key.includes('net')) return { bg: '#0c4a6e', accent: '#38bdf8', spineInk: '#f0f9ff' };
    if (key.includes('sec')) return { bg: '#881337', accent: '#fb7185', spineInk: '#fff1f2' };
    if (key.includes('math') || key.includes('prob')) return { bg: '#3b0764', accent: '#e879f9', spineInk: '#fdf4ff' };
    if (key.includes('dsa') || key.includes('alg')) return { bg: '#7c2d12', accent: '#fb923c', spineInk: '#fff7ed' };
    return { bg: '#1e1b4b', accent: '#818cf8', spineInk: '#eef2ff' };
  }

  function createSharedAssets(aniso) {
    function makeTex(canvas, isColor) {
      const t = new THREE.CanvasTexture(canvas);
      if (isColor && typeof THREE.sRGBEncoding !== 'undefined') {
        t.encoding = THREE.sRGBEncoding;
      }
      t.anisotropy = aniso || 1;
      return t;
    }

    // Laminate bump texture with subtle paper/foil micro-scratches
    const lamCanvas = mkCanvas(256, 256);
    const lamCtx = lamCanvas.getContext('2d');
    const lamImg = lamCtx.createImageData(256, 256);
    for (let i = 0; i < lamImg.data.length; i += 4) {
      const v = 128 + (Math.random() - 0.5) * 20;
      lamImg.data[i] = lamImg.data[i + 1] = lamImg.data[i + 2] = v;
      lamImg.data[i + 3] = 255;
    }
    lamCtx.putImageData(lamImg, 0, 0);
    lamCtx.strokeStyle = 'rgba(200,200,200,0.22)';
    lamCtx.lineWidth = 1;
    for (let i = 0; i < 6; i++) {
      lamCtx.beginPath();
      const y = Math.random() * 256;
      lamCtx.moveTo(0, y);
      lamCtx.lineTo(256, y + (Math.random() - 0.5) * 24);
      lamCtx.stroke();
    }
    const laminateBump = makeTex(lamCanvas, false);

    // Woven bookcloth bump texture for the spine
    const clothCanvas = mkCanvas(128, 128);
    const clothCtx = clothCanvas.getContext('2d');
    clothCtx.fillStyle = '#808080';
    clothCtx.fillRect(0, 0, 128, 128);
    for (let i = 0; i < 128; i += 2) {
      clothCtx.fillStyle = i % 4 === 0 ? 'rgba(255,255,255,0.22)' : 'rgba(0,0,0,0.22)';
      clothCtx.fillRect(i, 0, 1, 128);
      clothCtx.fillRect(0, i, 128, 1);
    }
    const clothBump = makeTex(clothCanvas, false);

    // Striated cream page-edge textures (vertical & horizontal)
    function makeStriation(vertical) {
      const s = 512;
      const c = mkCanvas(s, s);
      const x = c.getContext('2d');
      x.fillStyle = '#ece4d2';
      x.fillRect(0, 0, s, s);
      let p = 0;
      while (p < s) {
        const w = 1 + Math.random() * 2.4;
        const tone = Math.random();
        x.fillStyle = tone < 0.12
          ? 'rgba(140,125,95,0.5)'
          : tone < 0.5
            ? 'rgba(255,255,252,0.55)'
            : 'rgba(190,178,150,0.45)';
        if (vertical) x.fillRect(p, 0, w, s);
        else x.fillRect(0, p, s, w);
        p += w + 0.6 + Math.random() * 1.6;
      }
      for (let i = 0; i < 2200; i++) {
        x.fillStyle = 'rgba(120,108,84,' + (Math.random() * 0.1).toFixed(3) + ')';
        x.fillRect(Math.random() * s, Math.random() * s, 1.2, 1.2);
      }
      return makeTex(c, true);
    }
    const striV = makeStriation(true);
    const striH = makeStriation(false);

    // Cream speckled endpaper with gutter shading
    const epCanvas = mkCanvas(512, 512);
    const epCtx = epCanvas.getContext('2d');
    epCtx.fillStyle = '#f3edde';
    epCtx.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 1400; i++) {
      epCtx.fillStyle = 'rgba(120,105,70,' + (0.04 + Math.random() * 0.08).toFixed(3) + ')';
      epCtx.fillRect(Math.random() * 512, Math.random() * 512, 1.4, 1.4);
    }
    const epGrad = epCtx.createLinearGradient(0, 0, 512, 0);
    epGrad.addColorStop(0, 'rgba(0,0,0,0.08)');
    epGrad.addColorStop(0.14, 'rgba(0,0,0,0)');
    epGrad.addColorStop(0.86, 'rgba(0,0,0,0)');
    epGrad.addColorStop(1, 'rgba(0,0,0,0.08)');
    epCtx.fillStyle = epGrad;
    epCtx.fillRect(0, 0, 512, 512);
    const endpaperTex = makeTex(epCanvas, true);

    // Radial drop shadow blob underneath each book
    const blobCanvas = mkCanvas(256, 256);
    const blobCtx = blobCanvas.getContext('2d');
    const blobGrad = blobCtx.createRadialGradient(128, 128, 0, 128, 128, 128);
    blobGrad.addColorStop(0, 'rgba(0,0,0,0.82)');
    blobGrad.addColorStop(1, 'rgba(0,0,0,0)');
    blobCtx.fillStyle = blobGrad;
    blobCtx.fillRect(0, 0, 256, 256);
    const blobTex = makeTex(blobCanvas, false);

    // Shared inner leaf textures (3 warm paper shades)
    const leafMats = ['#fbf8ef', '#f6f1e4', '#f2ecdc'].map((hex) => new THREE.MeshStandardMaterial({
      color: hex,
      roughness: 0.92,
      envMapIntensity: 0.18,
      side: THREE.DoubleSide,
    }));

    const endpaperMat = new THREE.MeshStandardMaterial({
      map: endpaperTex,
      roughness: 0.92,
      envMapIntensity: 0.2,
    });
    const striMatV = new THREE.MeshStandardMaterial({
      map: striV,
      roughness: 0.9,
      envMapIntensity: 0.22,
    });
    const striMatH = new THREE.MeshStandardMaterial({
      map: striH,
      roughness: 0.9,
      envMapIntensity: 0.22,
    });
    const paperFlat = new THREE.MeshStandardMaterial({
      color: '#ede5d2',
      roughness: 0.9,
      envMapIntensity: 0.2,
    });

    const W = 2.36;
    const H = 3.38;
    const T = 0.44;
    const CT = 0.04;
    const OV = 0.05;
    const PW = W - 0.08;
    const PH = H - 0.1;

    return {
      W,
      H,
      T,
      CT,
      OV,
      PW,
      PH,
      PIVOT_Z: T / 2 + CT / 2,
      BPIVOT_Z: -(T / 2 + CT / 2),
      laminateBump,
      clothBump,
      striV,
      striH,
      endpaperTex,
      blobTex,
      leafMats,
      endpaperMat,
      striMatV,
      striMatH,
      paperFlat,
      coverGeo: new THREE.BoxGeometry(W + OV, H, CT),
      spineGeo: new THREE.BoxGeometry(0.055, H, T + CT * 1.4),
      blockGeo: new THREE.BoxGeometry(W - 0.06, H - 0.1, T - 0.04),
      pageGeo: new THREE.PlaneGeometry(PW, PH),
      blobGeo: new THREE.PlaneGeometry(3.3, 1.35),
      hitGeo: new THREE.BoxGeometry(2.55, 3.55, 1.1),
      hitMat: new THREE.MeshBasicMaterial({ visible: false }),
      makeTex,
    };
  }

  function paintFrontCover(book, pal) {
    const w = 768;
    const h = 1152;
    const c = mkCanvas(w, h);
    const ctx = c.getContext('2d');

    const grad = ctx.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, pal.bg);
    grad.addColorStop(0.7, '#0f172a');
    grad.addColorStop(1, '#050814');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    // Subtle matte grain flecks
    ctx.fillStyle = 'rgba(255,255,255,0.045)';
    for (let i = 0; i < 160; i++) {
      ctx.fillRect(Math.random() * w, Math.random() * h, 2, 2);
    }

    // Outer gilt frame + fine hairlines
    ctx.strokeStyle = pal.accent;
    ctx.lineWidth = 10;
    ctx.strokeRect(32, 32, w - 64, h - 64);

    ctx.strokeStyle = 'rgba(255,255,255,0.22)';
    ctx.lineWidth = 3;
    ctx.strokeRect(50, 50, w - 100, h - 100);

    // Domain pill at top
    const domainText = String(book.dom_label || book.domain || 'ARCHIPELAGO OPEN ACCESS').toUpperCase();
    ctx.fillStyle = 'rgba(255,255,255,0.12)';
    roundRect(ctx, 76, 86, Math.min(w - 152, Math.max(220, domainText.length * 14 + 44)), 46, 23);
    ctx.fill();
    ctx.fillStyle = pal.accent;
    ctx.font = '700 21px Inter, sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText(domainText.slice(0, 34), 98, 117);

    // Wrapped serif title
    const title = String(book.title || 'Knowledge Volume');
    ctx.fillStyle = '#ffffff';
    ctx.font = '700 54px Georgia, serif';
    const words = title.split(/\s+/);
    const lines = [];
    let line = '';
    for (let i = 0; i < words.length; i++) {
      const candidate = line ? `${line} ${words[i]}` : words[i];
      if (ctx.measureText(candidate).width > w - 168 && line) {
        lines.push(line);
        line = words[i];
      } else {
        line = candidate;
      }
    }
    if (line) lines.push(line);
    const maxLines = lines.slice(0, 6);
    if (lines.length > 6) {
      maxLines[5] = `${maxLines[5].slice(0, 18)}...`;
    }
    let y = 260;
    maxLines.forEach((l) => {
      ctx.fillText(l, 80, y);
      y += 66;
    });

    // Divider line
    ctx.fillStyle = pal.accent;
    ctx.fillRect(80, y + 18, 120, 5);

    // Author & year
    ctx.fillStyle = 'rgba(241,245,249,0.88)';
    ctx.font = 'italic 30px Georgia, serif';
    const authorText = String(book.author || book.authors || 'Open-Access Edition').slice(0, 44);
    ctx.fillText(authorText, 80, y + 72, w - 160);

    // Lower Archipelago emblem & source ID
    ctx.save();
    ctx.translate(w / 2, h - 220);
    ctx.strokeStyle = pal.accent;
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(0, 0, 58, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = 'rgba(255,255,255,0.28)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(0, 0, 42, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = pal.accent;
    ctx.beginPath();
    ctx.arc(0, 0, 8, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    const metaLabel = String(book.source_id || book.isbn || (book.isPearson ? 'PEARSON E-LIBRARY' : 'HF LIBRARY_BOOKS')).slice(0, 32);
    ctx.fillStyle = 'rgba(255,255,255,0.55)';
    ctx.font = '600 18px monospace';
    ctx.textAlign = 'center';
    ctx.fillText(metaLabel, w / 2, h - 102);
    ctx.textAlign = 'left';

    return c;
  }

  function paintBackCover(book, pal) {
    const w = 768;
    const h = 1152;
    const c = mkCanvas(w, h);
    const x = c.getContext('2d');
    x.fillStyle = pal.bg;
    x.fillRect(0, 0, w, h);

    const ink = hexToRgbTuple(pal.accent);
    x.fillStyle = `rgba(${ink},0.55)`;
    roundRect(x, 110, 140, w - 320, 22, 11);
    x.fill();

    for (let i = 0; i < 8; i++) {
      const lw = i === 7 ? w - 400 : w - 220 - Math.random() * 140;
      x.fillStyle = 'rgba(255,255,255,0.20)';
      roundRect(x, 110, 220 + i * 44, lw, 12, 6);
      x.fill();
    }

    x.fillStyle = `rgba(${ink},0.48)`;
    x.beginPath();
    x.arc(134, h - 140, 22, 0, Math.PI * 2);
    x.fill();

    // Barcode card at lower right
    x.fillStyle = '#ffffff';
    roundRect(x, w - 280, h - 205, 190, 118, 6);
    x.fill();
    x.fillStyle = '#111827';
    let bx = w - 262;
    while (bx < w - 110) {
      const bw = 2 + Math.random() * 5;
      if (Math.random() > 0.4) x.fillRect(bx, h - 188, bw, 74);
      bx += bw + 2 + Math.random() * 3;
    }
    x.font = '600 16px monospace';
    x.textAlign = 'center';
    x.fillText(String(book.isbn || 'ARCHIPELAGO V5').slice(0, 16), w - 185, h - 98);
    x.textAlign = 'left';

    return c;
  }

  function paintSpineCanvas(book, pal) {
    const w = 192;
    const h = 1152;
    const x = mkCanvas(w, h);
    const ctx = x.getContext('2d');

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);

    // Subtle cloth spine bands top & bottom
    ctx.fillStyle = pal.accent;
    ctx.globalAlpha = 0.7;
    ctx.fillRect(w / 2 - 34, 72, 68, 4);
    ctx.fillRect(w / 2 - 34, h - 76, 68, 4);
    ctx.globalAlpha = 1;

    ctx.save();
    ctx.translate(w / 2, h / 2);
    ctx.rotate(Math.PI / 2);
    ctx.fillStyle = pal.spineInk || '#ffffff';
    ctx.font = '700 32px Georgia, serif';
    drawSpacedText(ctx, String(book.title || 'ARCHIPELAGO').toUpperCase().slice(0, 32), -90, 6, h * 0.56);
    ctx.globalAlpha = 0.8;
    ctx.font = '600 20px Inter, sans-serif';
    drawSpacedText(ctx, String(book.author || book.authors || '').toUpperCase().slice(0, 22), h * 0.30, 6, h * 0.28);
    ctx.restore();

    return x;
  }

  function paintIndexPageCanvas(book) {
    const w = 768;
    const h = 1152;
    const c = mkCanvas(w, h);
    const x = c.getContext('2d');

    x.fillStyle = '#f4efdf';
    x.fillRect(0, 0, w, h);
    x.fillStyle = 'rgba(130,110,80,0.07)';
    for (let i = 0; i < 1200; i++) {
      x.fillRect(Math.random() * w, Math.random() * h, 1.1, 1.1);
    }

    x.fillStyle = '#2f2a23';
    x.textAlign = 'center';
    x.font = '700 54px Georgia, serif';
    x.fillText('INDEX', w / 2, 130);

    x.fillStyle = 'rgba(47,42,35,0.28)';
    x.fillRect(160, 158, w - 320, 2);

    const chapters = Array.isArray(book.toc) && book.toc.length > 0
      ? book.toc.slice(0, 10)
      : [
          { title: `${book.dom_label || book.domain || 'Open-Access Resource'}`, page: 1 },
          { title: `Source ID: ${book.source_id || book.id || 'N/A'}`, page: 1 },
          { title: `Status: ${book.ingestion_status || book.quarantine_bucket || 'Cataloged'}`, page: 1 },
          { title: 'Provenance & Citation Metadata', page: 2 },
        ];

    x.textAlign = 'left';
    let y = 230;
    chapters.forEach((item, idx) => {
      const label = typeof item === 'string' ? item : String(item.title || `Section ${idx + 1}`);
      const page = typeof item === 'string' ? (idx + 1) * 12 : (item.page || idx + 1);
      x.fillStyle = '#2f2a23';
      x.font = '500 26px Georgia, serif';
      x.fillText(`${idx + 1}. ${label.slice(0, 32)}`, 88, y, w - 240);

      x.textAlign = 'right';
      x.fillStyle = '#6b5c4d';
      x.font = '600 22px monospace';
      x.fillText(`p.${page}`, w - 88, y);
      x.textAlign = 'left';

      x.fillStyle = 'rgba(47,42,35,0.12)';
      x.fillRect(88, y + 18, w - 176, 1);
      y += 74;
    });

    return c;
  }

  function loadOrPaint(material, imageUrl, paintFallback) {
    material.map = sharedAssets.makeTex(paintFallback(), true);
    material.needsUpdate = true;
    if (!imageUrl || !/^https?:\/\//i.test(imageUrl)) return;
    const loader = new THREE.TextureLoader();
    if (typeof loader.setCrossOrigin === 'function') loader.setCrossOrigin('anonymous');
    loader.load(
      imageUrl,
      (t) => {
        if (typeof THREE.sRGBEncoding !== 'undefined') t.encoding = THREE.sRGBEncoding;
        t.anisotropy = sharedAssets.makeTex ? (renderer ? renderer.capabilities.getMaxAnisotropy() : 1) : 1;
        material.map = t;
        material.needsUpdate = true;
      },
      undefined,
      () => {}
    );
  }

  function buildBookInstance(book, index) {
    const A = sharedAssets;
    const pal = domainPalette(book);
    const root = new THREE.Group();
    const floatGroup = new THREE.Group();
    root.add(floatGroup);

    const indexTex = A.makeTex(paintIndexPageCanvas(book), true);
    const indexMat = new THREE.MeshStandardMaterial({
      map: indexTex,
      roughness: 0.92,
      envMapIntensity: 0.2,
      side: THREE.DoubleSide,
    });

    const mEdge = new THREE.MeshStandardMaterial({
      color: '#eee4cf',
      bumpMap: A.laminateBump,
      bumpScale: 0.0035,
      roughness: 0.68,
      envMapIntensity: 0.3,
    });
    const mFront = new THREE.MeshStandardMaterial({
      bumpMap: A.laminateBump,
      bumpScale: 0.0035,
      roughness: 0.54,
      envMapIntensity: 0.28,
    });
    const mBack = new THREE.MeshStandardMaterial({
      bumpMap: A.laminateBump,
      bumpScale: 0.0035,
      roughness: 0.58,
      envMapIntensity: 0.26,
    });
    const mSpine = new THREE.MeshStandardMaterial({
      bumpMap: A.clothBump,
      bumpScale: 0.006,
      roughness: 0.78,
      envMapIntensity: 0.22,
    });

    const frontImg = (book.images && book.images.front) || book.coverURL || null;
    const backImg = (book.images && book.images.back) || null;
    const spineImg = (book.images && book.images.spine) || null;
    loadOrPaint(mFront, frontImg, () => paintFrontCover(book, pal));
    loadOrPaint(mBack, backImg, () => paintBackCover(book, pal));
    loadOrPaint(mSpine, spineImg, () => paintSpineCanvas(book, pal));

    // Back hinged board
    const backPivot = new THREE.Group();
    backPivot.position.set(-A.W / 2 - A.OV, 0, A.BPIVOT_Z);
    const backMesh = new THREE.Mesh(A.coverGeo, [mEdge, mEdge, mEdge, mEdge, A.endpaperMat, mBack]);
    backMesh.position.x = (A.W + A.OV) / 2;
    backMesh.castShadow = backMesh.receiveShadow = true;
    backPivot.add(backMesh);
    floatGroup.add(backPivot);

    // Front hinged board
    const pivot = new THREE.Group();
    pivot.position.set(-A.W / 2 - A.OV, 0, A.PIVOT_Z);
    const frontMesh = new THREE.Mesh(A.coverGeo, [mEdge, mEdge, mEdge, mEdge, mFront, A.endpaperMat]);
    frontMesh.position.x = (A.W + A.OV) / 2;
    frontMesh.castShadow = frontMesh.receiveShadow = true;
    pivot.add(frontMesh);
    floatGroup.add(pivot);

    // Woven cloth spine
    const spineMesh = new THREE.Mesh(A.spineGeo, mSpine);
    spineMesh.position.set(-A.W / 2 - 0.015, 0, 0);
    spineMesh.castShadow = true;
    floatGroup.add(spineMesh);

    // Striated page block
    const blockMesh = new THREE.Mesh(A.blockGeo, [A.striMatV, A.paperFlat, A.striMatH, A.striMatH, A.paperFlat, A.paperFlat]);
    blockMesh.position.set(-0.008, 0, 0);
    blockMesh.castShadow = blockMesh.receiveShadow = true;
    floatGroup.add(blockMesh);

    // Fanned inner pages (front + back) following VengeanceUI pow(2.6) fan curve
    const PAGE_N = 10;
    const pages = [];
    const pageF = [];
    for (let i = 0; i < PAGE_N; i++) {
      const pp = new THREE.Group();
      pp.position.set(-A.W / 2 + 0.015, (Math.random() - 0.5) * 0.005, 0.165 - i * 0.012);
      const pm = new THREE.Mesh(A.pageGeo, i === 0 ? indexMat : A.leafMats[i % A.leafMats.length]);
      pm.position.x = A.PW / 2;
      pm.rotation.z = (Math.random() - 0.5) * 0.005;
      pp.add(pm);
      floatGroup.add(pp);
      pages.push(pp);
      pageF.push(0.32 * Math.pow(1 - i / PAGE_N, 2.6));
    }

    const BACK_PAGE_N = 4;
    const pagesB = [];
    const pageFB = [];
    for (let i = 0; i < BACK_PAGE_N; i++) {
      const pp = new THREE.Group();
      pp.position.set(-A.W / 2 + 0.015, (Math.random() - 0.5) * 0.005, -0.165 + i * 0.012);
      const pm = new THREE.Mesh(A.pageGeo, A.leafMats[(i + 1) % A.leafMats.length]);
      pm.position.x = A.PW / 2;
      pp.add(pm);
      floatGroup.add(pp);
      pagesB.push(pp);
      pageFB.push(0.28 * Math.pow(1 - i / BACK_PAGE_N, 2.6));
    }

    // Soft floating shadow blob underneath the book
    const blobMesh = new THREE.Mesh(
      A.blobGeo,
      new THREE.MeshBasicMaterial({ map: A.blobTex, transparent: true, opacity: 0.42, depthWrite: false })
    );
    blobMesh.rotation.x = -Math.PI / 2;
    blobMesh.position.set(0, -A.H / 2 - 0.35, -0.15);
    floatGroup.add(blobMesh);

    const hit = new THREE.Mesh(A.hitGeo, A.hitMat);
    floatGroup.add(hit);
    hitMeshes.push(hit);

    root.userData = { index, book };
    hit.userData = { index };

    return {
      book,
      index,
      root,
      floatGroup,
      pivot,
      backPivot,
      pages,
      pageF,
      pagesB,
      pageFB,
      blobMesh,
      hit,
      disposables: [indexTex, indexMat, mEdge, mFront, mBack, mSpine, blobMesh.material],
      springs: {
        px: new Spring(0, 120, 14),
        py: new Spring(0, 120, 14),
        pz: new Spring(0, 120, 14),
        rx: new Spring(0, 120, 14),
        ry: new Spring(0, 120, 14),
        rz: new Spring(0, 120, 14),
        sc: new Spring(1, 120, 14),
        cover: new Spring(0, 90, 12),
      },
      phase: Math.random() * 6.28,
    };
  }

  function ensureBookInstance(index) {
    if (index < 0 || index >= booksData.length || !bookRoot) return null;
    if (!bookInstances[index]) {
      const bInst = buildBookInstance(booksData[index], index);
      bookInstances[index] = bInst;
      bookRoot.add(bInst.root);
    }
    return bookInstances[index];
  }

  function disposeBookInstance(bInst) {
    if (!bInst) return;
    if (bInst.root && bInst.root.parent) bInst.root.parent.remove(bInst.root);
    const hitIdx = hitMeshes.indexOf(bInst.hit);
    if (hitIdx >= 0) hitMeshes.splice(hitIdx, 1);
    (bInst.disposables || []).forEach((item) => {
      if (item && item.map && typeof item.map.dispose === 'function') item.map.dispose();
      if (item && typeof item.dispose === 'function') item.dispose();
    });
  }

  function calculateSlotTransform(slotIndex, activeIdx, totalCount) {
    if (totalCount === 0) return { x: 0, y: 0, z: -15, rotY: 0, scale: 0.001, visible: false };
    let diff = slotIndex - activeIdx;
    if (totalCount > 4) {
      if (diff > totalCount / 2) diff -= totalCount;
      if (diff < -totalCount / 2) diff += totalCount;
    }
    if (Math.abs(diff) > 2) {
      return { x: diff * 8, y: 0, z: -15, rotY: 0, scale: 0.001, visible: false };
    }
    if (diff === 0) return { x: 0, y: 0, z: 0.65, rotY: 0, scale: 1.0, visible: true };
    if (diff === -1) return { x: -2.25, y: 0, z: -0.75, rotY: 0.36, scale: 0.82, visible: true };
    if (diff === 1) return { x: 2.25, y: 0, z: -0.75, rotY: -0.36, scale: 0.82, visible: true };
    if (diff === -2) return { x: -4.1, y: 0, z: -2.15, rotY: 0.58, scale: 0.65, visible: true };
    return { x: 4.1, y: 0, z: -2.15, rotY: -0.58, scale: 0.65, visible: true };
  }

  function materializeVisibleWindow() {
    const total = booksData.length;
    if (!total) return;
    const needed = new Set();
    if (isDetailMode && selectedIndex >= 0 && selectedIndex < total) {
      needed.add(selectedIndex);
    } else {
      for (let d = -2; d <= 2; d++) {
        const idx = ((activeIndex + d) % total + total) % total;
        needed.add(idx);
      }
    }
    needed.forEach((idx) => ensureBookInstance(idx));
  }

  function updateCarouselTransforms(dt, t) {
    materializeVisibleWindow();
    const total = booksData.length;
    bookInstances.forEach((bInst, idx) => {
      if (!bInst) return;
      const s = bInst.springs;
      const isSelected = isDetailMode && selectedIndex === idx;
      const isHovered = hoverIndex === idx;

      if (isDetailMode) {
        if (isSelected) {
          bInst.root.visible = true;
          s.px.t = 0;
          s.py.t = 0.04;
          s.pz.t = 1.25;
          s.rx.t = 0.04 + pointerY * 0.05;
          s.ry.t = -0.30 + pointerX * 0.08;
          s.rz.t = 0.01;
          s.sc.t = 1.1;
          s.cover.t = 0.96;
        } else {
          bInst.root.visible = false;
          s.sc.t = 0.0001;
          s.pz.t = -30;
          s.cover.t = 0;
        }
      } else {
        const transform = calculateSlotTransform(idx, activeIndex, total);
        bInst.root.visible = transform.visible;
        if (transform.visible) {
          const hoverLift = isHovered ? 0.14 : 0;
          const hoverScale = isHovered ? 0.04 : 0;
          s.px.t = transform.x;
          s.py.t = transform.y + hoverLift;
          s.pz.t = transform.z + (isHovered ? 0.22 : 0);
          s.rx.t = isHovered ? pointerY * 0.08 : 0;
          s.ry.t = transform.rotY + (isHovered ? pointerX * 0.1 : 0);
          s.rz.t = 0;
          s.sc.t = transform.scale + hoverScale;
          s.cover.t = 0;
        }
      }

      if (!bInst.root.visible) return;

      s.px.update(dt);
      s.py.update(dt);
      s.pz.update(dt);
      s.rx.update(dt);
      s.ry.update(dt);
      s.rz.update(dt);
      s.sc.update(dt);
      s.cover.update(dt);

      bInst.root.position.set(s.px.v, s.py.v, s.pz.v);
      bInst.root.rotation.set(s.rx.v, s.ry.v, s.rz.v);
      bInst.root.scale.setScalar(Math.max(s.sc.v, 0.0001));

      const ang = s.cover.v;
      bInst.pivot.rotation.y = -ang;
      bInst.backPivot.rotation.y = ang * 0.06;

      bInst.pages.forEach((pGroup, pi) => {
        pGroup.rotation.y = -(ang * bInst.pageF[pi]);
      });
      bInst.pagesB.forEach((pGroup, pi) => {
        pGroup.rotation.y = ang * bInst.pageFB[pi] * 0.25;
      });

      bInst.floatGroup.position.y = Math.sin(t * 0.85 + bInst.phase) * 0.032;
      bInst.floatGroup.rotation.z = Math.cos(t * 0.65 + bInst.phase) * 0.006;
    });
  }

  function clearAllBookInstances() {
    bookInstances.forEach((bInst) => disposeBookInstance(bInst));
    bookInstances = new Array(booksData.length).fill(null);
    hitMeshes.length = 0;
  }

  function setBooks(newBooks) {
    booksData = Array.isArray(newBooks) ? newBooks : [];
    clearAllBookInstances();
    activeIndex = 0;
    selectedIndex = -1;
    hoverIndex = -1;
    isDetailMode = false;
    materializeVisibleWindow();
    if (booksData.length > 0 && onSelectCallback) {
      onSelectCallback(booksData[0], 0, booksData.length, false);
    }
  }

  function openBook(index) {
    if (index >= 0 && index < booksData.length) {
      activeIndex = index;
      selectedIndex = index;
      isDetailMode = true;
      ensureBookInstance(index);
      if (onSelectCallback) {
        onSelectCallback(booksData[index], activeIndex, booksData.length, true);
      }
    }
  }

  function closeBook() {
    isDetailMode = false;
    selectedIndex = -1;
    materializeVisibleWindow();
    if (booksData.length > 0 && onSelectCallback) {
      onSelectCallback(booksData[activeIndex], activeIndex, booksData.length, false);
    }
  }

  function selectBookIndex(index) {
    if (index < 0 || index >= booksData.length) return;
    if (isDetailMode) {
      if (activeIndex === index) closeBook();
      else openBook(index);
    } else {
      activeIndex = index;
      materializeVisibleWindow();
      if (onSelectCallback) {
        onSelectCallback(booksData[activeIndex], activeIndex, booksData.length, false);
      }
    }
  }

  function buildStudioEnvironment() {
    if (!renderer || typeof THREE.PMREMGenerator !== 'function') return;
    try {
      const c = mkCanvas(512, 256);
      const x = c.getContext('2d');
      const g = x.createLinearGradient(0, 0, 0, 256);
      g.addColorStop(0, '#5a6ba6');
      g.addColorStop(0.55, '#262e52');
      g.addColorStop(1, '#0a0d1d');
      x.fillStyle = g;
      x.fillRect(0, 0, 512, 256);

      function envBlob(cx, cy, r, rgb, a) {
        const rg = x.createRadialGradient(cx, cy, 0, cx, cy, r);
        rg.addColorStop(0, `rgba(${rgb},${a})`);
        rg.addColorStop(1, `rgba(${rgb},0)`);
        x.fillStyle = rg;
        x.beginPath();
        x.arc(cx, cy, r, 0, Math.PI * 2);
        x.fill();
      }
      envBlob(140, 66, 95, '255,255,255', 0.9);
      envBlob(405, 84, 55, '255,214,168', 0.55);
      envBlob(256, 150, 120, '255,155,185', 0.28);

      const tx = new THREE.CanvasTexture(c);
      tx.mapping = THREE.EquirectangularReflectionMapping;
      const pmrem = new THREE.PMREMGenerator(renderer);
      const envRT = pmrem.fromEquirectangular(tx);
      scene.environment = envRT.texture;
      tx.dispose();
      pmrem.dispose();
    } catch (_) {
      // Safe no-op under restricted WebGL drivers
    }
  }

  function init(containerId, books, callback) {
    container = document.getElementById(containerId);
    if (!container || !window.THREE) return;

    if (animFrameId) cancelAnimationFrame(animFrameId);
    if (resizeObserver) {
      resizeObserver.disconnect();
      resizeObserver = null;
    }

    booksData = Array.isArray(books) ? books : [];
    onSelectCallback = callback;
    container.innerHTML = '';

    const width = container.clientWidth || 640;
    const height = container.clientHeight || 420;
    const lowPower = (window.navigator.hardwareConcurrency || 8) <= 4;

    try {
      renderer = new THREE.WebGLRenderer({ antialias: !lowPower, alpha: true });
    } catch (err) {
      container.innerHTML = '<div class="w-full h-full flex items-center justify-center p-6 text-center text-xs font-mono text-white/60">3D Shelf preview requires WebGL, which is disabled in this browser. Use Prev/Next controls or the catalog below.</div>';
      return;
    }

    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, lowPower ? 1 : 1.75));
    if (typeof THREE.sRGBEncoding !== 'undefined') renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 0.96;
    renderer.shadowMap.enabled = !lowPower;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(renderer.domElement);

    const aniso = renderer.capabilities && typeof renderer.capabilities.getMaxAnisotropy === 'function'
      ? Math.min(8, renderer.capabilities.getMaxAnisotropy())
      : 1;
    sharedAssets = createSharedAssets(aniso);

    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0, 0.15, 6.15);

    buildStudioEnvironment();

    const hemiLight = new THREE.HemisphereLight(0x8fa0d8, 0x0d1024, 0.65);
    scene.add(hemiLight);

    const keyLight = new THREE.DirectionalLight(0xffffff, 0.95);
    keyLight.position.set(3.5, 5.5, 6);
    keyLight.castShadow = !lowPower;
    keyLight.shadow.mapSize.set(1024, 1024);
    keyLight.shadow.bias = -0.0005;
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight(0xa9b6ff, 0.45);
    fillLight.position.set(-4, 1.5, 4);
    scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight(0xff9db8, 0.35);
    rimLight.position.set(-2, 3, -5);
    scene.add(rimLight);

    bookRoot = new THREE.Group();
    scene.add(bookRoot);

    clearAllBookInstances();
    activeIndex = 0;
    selectedIndex = -1;
    hoverIndex = -1;
    isDetailMode = false;
    materializeVisibleWindow();

    if (booksData.length > 0 && onSelectCallback) {
      onSelectCallback(booksData[0], 0, booksData.length, false);
    }

    if (window.THREE.OrbitControls) {
      controls = new THREE.OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.06;
      controls.enableZoom = false;
      controls.maxPolarAngle = Math.PI / 2 + 0.14;
      controls.minPolarAngle = Math.PI / 2 - 0.32;
    } else {
      controls = null;
    }

    const raycaster = new THREE.Raycaster();
    const mouse = new THREE.Vector2();

    function hitTest(clientX, clientY) {
      const rect = renderer.domElement.getBoundingClientRect();
      if (!rect.width || !rect.height) return -1;
      mouse.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((clientY - rect.top) / rect.height) * 2 + 1;
      pointerX = mouse.x;
      pointerY = mouse.y;
      raycaster.setFromCamera(mouse, camera);
      const visibleHits = hitMeshes.filter((h) => h.parent && h.parent.parent && h.parent.parent.visible);
      const hits = raycaster.intersectObjects(visibleHits, false);
      if (hits.length > 0 && typeof hits[0].object.userData.index === 'number') {
        return hits[0].object.userData.index;
      }
      return -1;
    }

    renderer.domElement.addEventListener('pointerdown', (e) => {
      isPointerDragging = false;
      pointerDownPos = { x: e.clientX, y: e.clientY };
    });

    renderer.domElement.addEventListener('pointermove', (e) => {
      if (Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y) > 6 && e.buttons) {
        isPointerDragging = true;
        if (!controls && bookRoot) {
          fallbackYaw = Math.max(-0.45, Math.min(0.45, fallbackYaw + (e.movementX || 0) * 0.005));
          fallbackPitch = Math.max(-0.2, Math.min(0.2, fallbackPitch + (e.movementY || 0) * 0.004));
        }
      }
      const idx = hitTest(e.clientX, e.clientY);
      hoverIndex = idx;
      renderer.domElement.style.cursor = idx >= 0 ? 'pointer' : 'grab';
    });

    renderer.domElement.addEventListener('pointerleave', () => {
      hoverIndex = -1;
      pointerX = 0;
      pointerY = 0;
    });

    renderer.domElement.addEventListener('click', (e) => {
      if (isPointerDragging) return;
      const clickedIdx = hitTest(e.clientX, e.clientY);
      if (clickedIdx >= 0) {
        if (isDetailMode) {
          if (selectedIndex === clickedIdx) closeBook();
          else openBook(clickedIdx);
        } else {
          openBook(clickedIdx);
        }
      } else if (isDetailMode) {
        closeBook();
      }
    });

    const clock = new THREE.Clock();
    function animate() {
      animFrameId = requestAnimationFrame(animate);
      const dt = Math.min(clock.getDelta(), 0.05);
      const t = clock.getElapsedTime();
      if (!controls && bookRoot) {
        bookRoot.rotation.y += (fallbackYaw - bookRoot.rotation.y) * 0.1;
        bookRoot.rotation.x += (fallbackPitch - bookRoot.rotation.x) * 0.1;
      }
      updateCarouselTransforms(dt, t);
      if (controls) controls.update();
      renderer.render(scene, camera);
    }
    animate();

    resizeObserver = new ResizeObserver(() => {
      if (!container || !renderer || !camera) return;
      const w = container.clientWidth;
      const h = container.clientHeight;
      if (w > 0 && h > 0) {
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      }
    });
    resizeObserver.observe(container);
  }

  window.LibraryShowcase3D = {
    init,
    setBooks,
    selectBookIndex,
    openBook,
    closeBook,
  };
})();
