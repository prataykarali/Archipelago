/* ============================================================================
   ARCHIPELAGO SCROLL CHOREOGRAPHY — Reusable Dual-Path Camera & Reveal Engine
   Smooth 60fps damped requestAnimationFrame left/right pan + zoom, opening door
   vignettes, directional contrast scrims, dust-mote & orbital ring canvas,
   IntersectionObserver slide reveals, live compass pills & top progress rail.
   Honors prefers-reduced-motion and pauses canvas work when tab is hidden.
   ============================================================================ */

(function (global) {
  'use strict';

  function initScrollStage(opts) {
    const cfg = Object.assign({
      imgId: 'ag-cine-img',
      canvasId: 'ag-cine-canvas',
      scrimLeftId: 'ag-scrim-left',
      scrimRightId: 'ag-scrim-right',
      doorLeftId: 'ag-door-left',
      doorRightId: 'ag-door-right',
      progressId: 'ag-scroll-progress',
      actSelector: '[data-scroll-act]',
      compassSelector: '[data-compass-wing]',
      revealSelector: '[data-reveal]',
      lerp: 0.14,
      panClampMobile: 0.45,
      orbitTint: 'cyan',
    }, opts || {});

    const reduced = global.matchMedia && global.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const bgImg = document.getElementById(cfg.imgId);
    const scrimL = document.getElementById(cfg.scrimLeftId);
    const scrimR = document.getElementById(cfg.scrimRightId);
    const doorL = document.getElementById(cfg.doorLeftId);
    const doorR = document.getElementById(cfg.doorRightId);
    const progressBar = document.getElementById(cfg.progressId);
    const acts = Array.from(document.querySelectorAll(cfg.actSelector));
    const compassBtns = Array.from(document.querySelectorAll(cfg.compassSelector));
    const reveals = Array.from(document.querySelectorAll(cfg.revealSelector));

    // 1. Alternating left / right / up card slide reveals
    if (reduced || !('IntersectionObserver' in global)) {
      reveals.forEach((el) => el.classList.add('is-visible'));
    } else {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
          }
        });
      }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
      reveals.forEach((el) => {
        // Ensure above-the-fold reveals appear immediately without waiting for scroll
        const rect = el.getBoundingClientRect();
        if (rect.top < global.innerHeight * 0.92) {
          el.classList.add('is-visible');
        }
        io.observe(el);
      });
    }

    // 2. Camera stop measurement & damped interpolation
    const stops = acts.map((el) => ({
      el,
      panX: parseFloat(el.dataset.panX || '0'),
      panY: parseFloat(el.dataset.panY || '0'),
      scale: parseFloat(el.dataset.scale || '1.08'),
      wing: el.dataset.wing || 'center',
      centerY: 0,
    }));

    function measure() {
      const sy = global.scrollY || 0;
      const vh = global.innerHeight || 900;
      for (const s of stops) {
        const r = s.el.getBoundingClientRect();
        s.centerY = r.top + sy + r.height * 0.5 - vh * 0.5;
      }
    }

    const cur = { panX: 0, panY: 0, scale: stops.length ? stops[0].scale : 1.06 };
    const tgt = { panX: 0, panY: 0, scale: cur.scale };
    let activeWing = stops.length ? stops[0].wing : 'center';

    function updateTarget() {
      const sy = global.scrollY || 0;
      const maxScroll = Math.max(1, document.documentElement.scrollHeight - (global.innerHeight || 900));
      const pct = Math.max(0, Math.min(1, sy / maxScroll));
      if (progressBar) progressBar.style.width = `${(pct * 100).toFixed(2)}%`;

      // Door vignettes smoothly part during opening scroll
      if (doorL && doorR && !reduced) {
        const doorT = Math.max(0, Math.min(1, pct / 0.14));
        doorL.style.transform = `translate3d(${(-doorT * 106).toFixed(2)}%, 0, 0)`;
        doorR.style.transform = `translate3d(${(doorT * 106).toFixed(2)}%, 0, 0)`;
        const op = String((1 - doorT * 0.94).toFixed(3));
        doorL.style.opacity = op;
        doorR.style.opacity = op;
      }

      if (!stops.length) return;
      let i = 0;
      while (i < stops.length - 1 && stops[i + 1].centerY <= sy) i++;
      const a = stops[i];
      const b = stops[Math.min(stops.length - 1, i + 1)];
      const span = Math.max(1, b.centerY - a.centerY);
      const rawT = a === b ? 0 : Math.max(0, Math.min(1, (sy - a.centerY) / span));
      const t = rawT * rawT * (3 - 2 * rawT);

      const factor = global.innerWidth < 760 ? cfg.panClampMobile : 1;
      tgt.panX = (a.panX + (b.panX - a.panX) * t) * factor;
      tgt.panY = (a.panY + (b.panY - a.panY) * t) * factor;
      const minSafeScale = 1.04 + Math.abs(tgt.panX) * 0.024;
      tgt.scale = Math.max(minSafeScale, a.scale + (b.scale - a.scale) * t);

      const nextWing = rawT < 0.5 ? a.wing : b.wing;
      if (nextWing !== activeWing) {
        activeWing = nextWing;
        compassBtns.forEach((btn) => {
          btn.classList.toggle('is-active', btn.dataset.compassWing === activeWing);
        });
      }
    }

    let rafId = 0;
    function frame() {
      updateTarget();
      const k = reduced ? 1 : cfg.lerp;
      cur.panX += (tgt.panX - cur.panX) * k;
      cur.panY += (tgt.panY - cur.panY) * k;
      cur.scale += (tgt.scale - cur.scale) * k;

      if (bgImg && !reduced) {
        bgImg.style.transform = `translate3d(${cur.panX.toFixed(3)}%, ${cur.panY.toFixed(3)}%, 0) scale(${cur.scale.toFixed(4)})`;
      }
      if (scrimL && scrimR) {
        scrimL.style.opacity = Math.max(0, Math.min(1, cur.panX / 4.8)).toFixed(3);
        scrimR.style.opacity = Math.max(0, Math.min(1, -cur.panX / 4.8)).toFixed(3);
      }
      rafId = requestAnimationFrame(frame);
    }

    measure();
    global.addEventListener('resize', measure, { passive: true });
    global.addEventListener('load', measure, { once: true });
    if (reduced) {
      updateTarget();
    } else {
      rafId = requestAnimationFrame(frame);
    }
    global.addEventListener('pagehide', () => cancelAnimationFrame(rafId), { once: true });

    // 3. Ambient dust motes + orbital meridian ring canvas
    const canvas = document.getElementById(cfg.canvasId);
    if (canvas && !reduced) {
      const ctx = canvas.getContext('2d');
      if (ctx) {
        let w = 0;
        let h = 0;
        const dpr = Math.min(global.devicePixelRatio || 1, 1.5);
        const resize = () => {
          w = canvas.width = Math.floor(global.innerWidth * dpr);
          h = canvas.height = Math.floor(global.innerHeight * dpr);
        };
        resize();
        global.addEventListener('resize', resize, { passive: true });

        const motes = Array.from({ length: 38 }, (_, idx) => ({
          x: ((idx * 73) % 100) / 100,
          y: ((idx * 41) % 100) / 100,
          r: (1.0 + (idx % 4) * 0.6) * dpr,
          vx: (idx % 2 === 0 ? 1 : -1) * (0.000035 + (idx % 5) * 0.000009),
          vy: -(0.000045 + (idx % 7) * 0.00001),
          gold: idx % 2 === 0,
        }));

        let fxId = 0;
        const draw = () => {
          if (!document.hidden) {
            ctx.clearRect(0, 0, w, h);
            const sx = (cur.panX / 100) * w * 0.45;
            const isLeft = cur.panX > 0.8;
            const isRight = cur.panX < -0.8;

            ctx.save();
            ctx.translate(w * 0.5 + sx, h * 0.44);
            ctx.strokeStyle = isLeft
              ? 'rgba(251, 191, 36, 0.22)'
              : isRight
                ? 'rgba(167, 139, 250, 0.26)'
                : cfg.orbitTint === 'gold'
                  ? 'rgba(212, 175, 99, 0.22)'
                  : 'rgba(103, 232, 249, 0.22)';
            ctx.lineWidth = 1.2 * dpr;
            ctx.beginPath();
            ctx.ellipse(0, 0, w * 0.17, h * 0.068, -0.16, 0, Math.PI * 2);
            ctx.stroke();
            ctx.restore();

            for (const m of motes) {
              m.x = (m.x + m.vx + 1) % 1;
              m.y = (m.y + m.vy + 1) % 1;
              ctx.beginPath();
              ctx.arc(m.x * w + sx * 0.3, m.y * h, m.r, 0, Math.PI * 2);
              ctx.fillStyle = m.gold ? 'rgba(254, 243, 199, 0.46)' : 'rgba(165, 243, 252, 0.42)';
              ctx.fill();
            }
          }
          fxId = requestAnimationFrame(draw);
        };
        fxId = requestAnimationFrame(draw);
        global.addEventListener('pagehide', () => cancelAnimationFrame(fxId), { once: true });
      }
    }

    return { measure, updateTarget };
  }

  global.ArchipelagoScrollStage = { init: initScrollStage };
})(window);
