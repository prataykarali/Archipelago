(() => {
  "use strict";

  const SESSION_KEY = "archipelago_f2_chat_sid_v1";
  const STATE_STORAGE_KEY = "f2_ephemeral_state";
  const STATE_COOKIE_NAME = "f2_ephemeral_state";
  const CANONICAL_EPOCH_SEED = 3;
  const ALLOWED_OVERRIDE_STATES = new Set(["VERIFIED_ACTIVE", "REVERSIBLY_QUARANTINED"]);
  const SAFE_REL_ID_RE = /^rel_[a-f0-9]{8,32}$/;

  const DEMO_POISON_ID = "rel_e1f426a3f6f034b2";
  const DEMO_FP_ID = "rel_7efbb95139e9aa2e";
  const INITIAL_CARDS = 6;

  const STARTER_EXAMPLES = [
    {
      key: "transformer",
      title: "Prerequisites for Transformer Architecture",
      tag: "Clean + Quarantine Demo",
      tagCls: "border-emerald-400/40 bg-emerald-500/15 text-emerald-200",
      chip: "Transformer Prereqs",
      query: "What are the prerequisites for Transformer Architecture and relevant textbooks?",
    },
    {
      key: "ood",
      title: "CRISPR Cas9 prime editing protocols in hepatocytes",
      tag: "Corpus Gap Abstention",
      tagCls: "border-amber-400/40 bg-amber-500/15 text-amber-200",
      chip: "CRISPR (Gap)",
      query: "CRISPR Cas9 prime editing protocols in hepatocytes",
    },
    {
      key: "nei",
      title: "H13: FDA approval timeline for B-Tree databases",
      tag: "Weak Support Abstention",
      tagCls: "border-rose-400/40 bg-rose-500/15 text-rose-200",
      chip: "H13 FDA B-Tree (NEI)",
      query: "Exact FDA medical device clearance number for B-Tree Indexing firmware inside implanted cardiac pacemakers",
    },
    {
      key: "homonym",
      title: "How does an index work?",
      tag: "DB vs. IR Homonym Split",
      tagCls: "border-cyan-400/40 bg-cyan-500/15 text-cyan-200",
      chip: 'Homonym "index"',
      query: "How does an index work?",
    },
  ];

  const state = {
    enabled: true,
    uiArm: "ARCHIPELAGO_F2",
    ablation: "FULL_F2",
    lastQuery: STARTER_EXAMPLES[0].query,
    irbSessionId: "",
    abortCtrl: null,
    epoch: null,
    graphInstance: null,
    overrides: {},
    lastEpochDiff: null,
  };

  function H() {
    return window.archipelagoF2Helpers;
  }

  function getSid() {
    let sid = sessionStorage.getItem(SESSION_KEY);
    if (!sid || !/^[A-Za-z0-9_-]{4,64}$/.test(sid)) {
      const uid = window.crypto?.randomUUID ? crypto.randomUUID().replaceAll("-", "").slice(0, 12) : Date.now().toString(36);
      sid = `sig_${uid}`;
      sessionStorage.setItem(SESSION_KEY, sid);
    }
    return sid;
  }
  const SID = getSid();

  function defaultEphemeralState() {
    return { epoch: CANONICAL_EPOCH_SEED, overrides: {} };
  }

  function normalizeEphemeralState(raw) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return defaultEphemeralState();
    const rawEpoch = Number(raw.epoch);
    const epoch = Number.isInteger(rawEpoch) && rawEpoch >= CANONICAL_EPOCH_SEED ? rawEpoch : CANONICAL_EPOCH_SEED;
    const preset = raw.preset === "curated_r6" ? "curated_r6" : "base_3";
    const overrides = {};
    if (raw.overrides && typeof raw.overrides === "object" && !Array.isArray(raw.overrides)) {
      for (const [k, v] of Object.entries(raw.overrides)) {
        if (SAFE_REL_ID_RE.test(k) && ALLOWED_OVERRIDE_STATES.has(v)) overrides[k] = v;
      }
    }
    return preset === "curated_r6" ? { epoch, preset, overrides } : { epoch, overrides };
  }

  function readCookieState() {
    try {
      const prefix = `${STATE_COOKIE_NAME}=`;
      for (const part of String(document.cookie || "").split(";")) {
        const trimmed = part.trim();
        if (trimmed.startsWith(prefix)) {
          return normalizeEphemeralState(JSON.parse(decodeURIComponent(trimmed.slice(prefix.length))));
        }
      }
    } catch {
      return null;
    }
    return null;
  }

  function readEphemeralState() {
    try {
      const raw = localStorage.getItem(STATE_STORAGE_KEY);
      if (raw) return normalizeEphemeralState(JSON.parse(raw));
    } catch {
      // fall through to cookie
    }
    return readCookieState() || defaultEphemeralState();
  }

  function writeEphemeralState(nextState) {
    const normalized = normalizeEphemeralState(nextState);
    state.overrides = { ...normalized.overrides };
    const serialized = JSON.stringify(normalized);
    try { localStorage.setItem(STATE_STORAGE_KEY, serialized); } catch { /* ignore */ }
    try { document.cookie = `${STATE_COOKIE_NAME}=${encodeURIComponent(serialized)}; Path=/; SameSite=Lax`; } catch { /* ignore */ }
    return normalized;
  }

  function resetEphemeralState() {
    return writeEphemeralState(defaultEphemeralState());
  }

  function ephemeralHeaders(extra = {}) {
    return { ...extra, "X-F2-State": JSON.stringify(readEphemeralState()) };
  }

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function cleanSnippet(raw) {
    let s = String(raw || "");
    s = s.replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&amp;", "&").replaceAll("&quot;", '"').replaceAll("&#39;", "'");
    s = s.replace(/:numref:`([^`]+)`/g, "[$1]").replace(/\$\\rightarrow\$/g, "→").replace(/\$\\leftarrow\$/g, "←").replace(/\$\\neq\$/g, "≠");
    return s.replace(/\$([^$]{1,24})\$/g, "$1").replace(/`([^`]+)`/g, "$1").replace(/\s+/g, " ").trim().slice(0, 210);
  }

  function injectStyles() {
    if (document.getElementById("f2-bridge-styles")) return;
    const style = document.createElement("style");
    style.id = "f2-bridge-styles";
    style.textContent = `
      .f2-shell, .f2-shell * { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif !important; letter-spacing: normal !important; }
      .f2-shell .font-mono, .f2-shell .f2-mono, .f2-shell code { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important; }
      .f2-shell { background: rgba(11, 16, 32, 0.88); border: 1px solid rgba(167, 139, 250, 0.30); border-radius: 16px; backdrop-filter: blur(18px) saturate(1.15); -webkit-backdrop-filter: blur(18px) saturate(1.15); box-shadow: 0 14px 40px rgba(2, 6, 23, 0.48), inset 0 1px 0 rgba(255, 255, 255, 0.06); }
      #f2-dock { position: relative; z-index: 50; }
      #f2-live-card { position: relative; z-index: 1; }
      .f2-pill { padding: 4px 11px; border-radius: 999px; font-size: 11px; font-weight: 600; border: 1px solid rgba(148, 163, 184, 0.28); background: rgba(20, 28, 48, 0.72); color: #cbd5e1; cursor: pointer; transition: all .15s ease; white-space: nowrap; }
      .f2-pill:hover { border-color: rgba(167, 139, 250, 0.75); color: #f8fafc; background: rgba(79, 70, 229, 0.30); }
      .f2-pill.is-active { background: rgba(124, 58, 237, 0.44); border-color: rgba(196, 181, 253, 0.85); color: #fff; }
      .f2-seg { display: inline-flex; align-items: center; padding: 2px; border-radius: 999px; background: rgba(6, 9, 19, 0.72); border: 1px solid rgba(148, 163, 184, 0.26); gap: 2px; }
      .f2-seg button { padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 600; color: #cbd5e1; cursor: pointer; white-space: nowrap; border: 0; background: transparent; transition: all .15s ease; }
      .f2-seg button:hover { color: #fff; }
      .f2-seg button.is-active { background: #6d28d9; color: #fff; box-shadow: 0 0 12px rgba(109, 40, 217, 0.45); }
      .f2-menu { position: relative; }
      .f2-menu > summary { list-style: none; }
      .f2-menu > summary::-webkit-details-marker { display: none; }
      .f2-menu-pop { position: absolute; right: 0; top: calc(100% + 6px); z-index: 40; min-width: 245px; padding: 6px; border-radius: 12px; background: #0f172a; border: 1px solid rgba(167, 139, 250, 0.35); box-shadow: 0 18px 40px rgba(2, 6, 23, 0.72); display: flex; flex-direction: column; gap: 4px; }
      .f2-menu-item { width: 100%; text-align: left; padding: 6px 10px; border-radius: 8px; font-size: 11.5px; font-weight: 500; color: #e2e8f0; background: transparent; border: 0; cursor: pointer; text-decoration: none; display: flex; align-items: center; justify-content: space-between; }
      .f2-menu-item:hover { background: rgba(99, 102, 241, 0.25); color: #fff; }
      .f2-badge-VERIFIED, .f2-badge-SCREENED { background: rgba(16, 185, 129, 0.16); color: #6ee7b7; border: 1px solid rgba(16, 185, 129, 0.45); }
      .f2-badge-CURATOR_AUDITED { background: rgba(139, 92, 246, 0.22); color: #ddd6fe; border: 1px solid rgba(167, 139, 250, 0.65); }
      .f2-badge-CONTESTED { background: rgba(245, 158, 11, 0.16); color: #fcd34d; border: 1px solid rgba(245, 158, 11, 0.45); }
      .f2-badge-FLAT_HYBRID { background: rgba(56, 189, 248, 0.16); color: #bae6fd; border: 1px solid rgba(56, 189, 248, 0.42); }
      .f2-badge-CORPUS_GAP { background: rgba(245, 158, 11, 0.22); color: #fcd34d; border: 1px solid rgba(251, 146, 60, 0.72); }
      .f2-badge-INSUFFICIENT_SUPPORT { background: rgba(244, 63, 94, 0.20); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.72); }
      .f2-badge-CORPUS_GAP_OR_INSUFFICIENT { background: rgba(148, 163, 184, 0.18); color: #e2e8f0; border: 1px solid rgba(148, 163, 184, 0.4); }
      .f2-badge-REVERSIBLY_QUARANTINED { background: rgba(239, 68, 68, 0.16); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.45); }
      .f2-mini-cy { width: 100%; height: 420px; border-radius: 12px; background: radial-gradient(circle at 50% 48%, #1e1b4b, #0f172a 72%); border: 1px solid rgba(148, 163, 184, 0.24); }
      .f2-pulse { animation: f2Pulse 1.4s ease-in-out infinite; }
      .f2-pill:focus-visible, .f2-seg button:focus-visible, .f2-menu > summary:focus-visible { outline: 2px solid #a78bfa; outline-offset: 2px; }
      @keyframes f2Pulse { 0%, 100% { opacity: 0.55; } 50% { opacity: 1; } }
      @media (prefers-reduced-motion: reduce) { .f2-pulse { animation: none; opacity: 1; } .f2-pill, .f2-seg button { transition: none; } }
    `;
    document.head.appendChild(style);
  }

  function formatRevLabel(epData) {
    const mode = epData?.snapshot_mode || readEphemeralState().preset || "base_3";
    const eid = Number(epData?.corpus_epoch_id ?? CANONICAL_EPOCH_SEED);
    if (mode === "curated_r6") {
      return eid > CANONICAL_EPOCH_SEED ? `Curated Snapshot (Round-6 Audit) · Session Rev #${eid}` : "Curated Snapshot (Round-6 Audit)";
    }
    return eid > CANONICAL_EPOCH_SEED ? `Session Rev #${eid}` : "Automated Snapshot (Base #3)";
  }

  function updateEpochPill(data) {
    state.epoch = data;
    if (data && data.state) writeEphemeralState(data.state);
    if (!data) return;
    const isCur = (data.snapshot_mode || data.state?.preset) === "curated_r6";
    const node = document.getElementById("f2-epoch-pill");
    const activeCount = data.active_relationship_count ?? ((data.verified_active_count || 0) + (data.contested_active_count || 0));
    if (node) {
      node.textContent = `${formatRevLabel(data)} · ${activeCount} active · ${data.quarantined_relationship_count} quar`;
      node.title = `${data.snapshot_label || (isCur ? "Curated Snapshot (Round-6 Audit)" : "Automated Snapshot (Base #3)")} · ${data.source_count} open sources · ${activeCount} active · ${data.quarantined_relationship_count} quarantined`;
    }
    const bBase = document.getElementById("f2-snap-base3");
    const bCur = document.getElementById("f2-snap-curated");
    if (bBase && bCur) {
      bBase.classList.toggle("is-active", !isCur);
      bBase.setAttribute("aria-pressed", String(!isCur));
      bCur.classList.toggle("is-active", isCur);
      bCur.setAttribute("aria-pressed", String(isCur));
    }
  }

  async function switchSnapshot(mode) {
    state.lastEpochDiff = null;
    state.ablation = "FULL_F2";
    const r = await fetch("/api/v1/snapshot", {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, session_id: SID }),
    });
    if (!r.ok) return;
    const d = await r.json();
    updateEpochPill(d);
    if (state.lastQuery) {
      await runF2Query(state.lastQuery, { ablation: "FULL_F2", openAudit: false });
    }
  }

  async function fetchWithTimeout(url, opts = {}, timeoutMs = 12000) {
    const controller = new AbortController();
    const outerSignal = opts.signal;
    const onOuterAbort = () => controller.abort(outerSignal.reason);
    if (outerSignal) {
      if (outerSignal.aborted) controller.abort(outerSignal.reason);
      else outerSignal.addEventListener("abort", onOuterAbort, { once: true });
    }
    const timer = setTimeout(() => controller.abort(new DOMException("Request timed out", "TimeoutError")), timeoutMs);
    try {
      return await fetch(url, { ...opts, signal: controller.signal });
    } finally {
      clearTimeout(timer);
      if (outerSignal) outerSignal.removeEventListener("abort", onOuterAbort);
    }
  }

  function renderErrorCard(query, msg, opts = {}) {
    const container = document.getElementById("chat-messages");
    if (!container) return;
    document.getElementById("welcome-container")?.classList.add("hidden");
    document.getElementById("f2-live-card")?.remove();
    const card = el("article", "f2-shell max-w-4xl mx-auto p-4 space-y-3 text-slate-100 border-rose-500/40");
    card.id = "f2-live-card";
    card.appendChild(el("div", "text-sm font-semibold text-white", query));
    card.appendChild(el("div", "text-xs font-mono text-rose-300", msg));
    const btnRow = el("div", "flex flex-wrap items-center gap-2 pt-1");
    const retryBtn = el("button", "px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold cursor-pointer", "Retry Query");
    retryBtn.type = "button";
    retryBtn.addEventListener("click", () => runF2Query(query, opts));
    const fastBtn = el("button", "px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-600 text-slate-100 text-xs font-semibold cursor-pointer", "Fast CPU Fallback");
    fastBtn.type = "button";
    fastBtn.addEventListener("click", () => runF2Query(query, { ...opts, synthesize: false }));
    btnRow.append(retryBtn, fastBtn);
    card.appendChild(btnRow);
    renderCompactExampleStrip(card);
    container.appendChild(card);
    window.showStickyAvatar?.(false);
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function refreshEpoch() {
    try {
      const r = await fetchWithTimeout(`/api/v1/epoch?session_id=${encodeURIComponent(SID)}`, {
        cache: "no-store",
        headers: ephemeralHeaders(),
      }, 5000);
      if (r.ok) updateEpochPill(await r.json());
    } catch {
      // Keep last known epoch pill; never block chat rendering.
    }
  }

  function renderWelcomeStarters() {
    const host = document.getElementById("welcome-suggestions-card");
    if (!host) return;
    host.replaceChildren();
    const wrap = el("div", "w-full space-y-2.5 text-left");
    const head = el("div", "flex flex-wrap items-center justify-between gap-2");
    head.appendChild(el("span", "text-[11px] font-bold uppercase tracking-wider text-violet-200", "Try an example"));
    head.appendChild(el("span", "text-[10.5px] text-slate-400", "235 open-license records · zero login required"));
    wrap.appendChild(head);

    const grid = el("div", "grid grid-cols-1 sm:grid-cols-2 gap-2");
    grid.id = "f2-starter-grid";
    for (const ex of STARTER_EXAMPLES) {
      const btn = el("button", "group text-left rounded-xl border border-slate-700/80 bg-slate-900/75 hover:bg-indigo-950/60 hover:border-violet-400/60 p-3 transition-all cursor-pointer space-y-1.5");
      btn.type = "button";
      btn.dataset.f2Starter = ex.key;
      const top = el("div", "flex items-center justify-between gap-2");
      top.appendChild(el("span", `px-2 py-0.5 rounded-full text-[9.5px] font-semibold border ${ex.tagCls}`, ex.tag));
      top.appendChild(el("span", "text-xs text-slate-500 group-hover:text-violet-300", "→"));
      btn.append(top, el("div", "text-[12.5px] font-semibold text-white leading-snug", ex.title));
      btn.addEventListener("click", () => runF2Query(ex.query, { ablation: "FULL_F2" }));
      grid.appendChild(btn);
    }
    wrap.appendChild(grid);
    host.appendChild(wrap);
  }

  function renderDock() {
    const container = document.getElementById("chat-messages");
    if (!container || document.getElementById("f2-dock")) return;
    const dock = el("section", "f2-shell max-w-4xl mx-auto px-3 py-2 mb-2");
    dock.id = "f2-dock";
    dock.setAttribute("aria-label", "Archipelago F2 Evidence Governance Controls");

    const top = el("div", "flex flex-wrap items-center justify-between gap-2");
    const left = el("div", "flex flex-wrap items-center gap-1.5");
    left.appendChild(el("span", "text-[11px] font-bold uppercase tracking-wider text-violet-300 mr-0.5", "Archipelago F2"));
    const epochPill = el("span", "text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-slate-900/90 border border-emerald-400/35 text-emerald-300 whitespace-nowrap", "Automated Snapshot (Base #3) · 105 active · 51 quar");
    epochPill.id = "f2-epoch-pill";
    const snapSeg = el("div", "f2-seg");
    snapSeg.setAttribute("role", "group");
    snapSeg.setAttribute("aria-label", "Snapshot preset");
    const bBase = el("button", "active", "Base #3 (105)");
    bBase.type = "button"; bBase.id = "f2-snap-base3";
    bBase.title = "Automated Snapshot (Base #3) · SCREENED · 105 active / 51 quarantined";
    bBase.addEventListener("click", () => switchSnapshot("base_3"));
    const bCur = el("button", "", "Curated Round-6 (8)");
    bCur.type = "button"; bCur.id = "f2-snap-curated";
    bCur.title = "Curated Snapshot (Round-6 Audit) · Zero-AI Human Dual Audit · CURATOR AUDITED · 8 strictly quote-valid active / 148 quarantined";
    bCur.addEventListener("click", () => switchSnapshot("curated_r6"));
    const bV2 = el("a", "px-2 py-0.5 text-[10.5px] font-semibold text-cyan-200 hover:text-white whitespace-nowrap no-underline flex items-center", "v2 Curated (13) ↗");
    bV2.id = "f2-snap-v2-curated";
    bV2.href = "/v2#curated-v2";
    bV2.title = "Isolated v2 Curated Snapshot (13 active / 10 quar) · Human-Reviewed AI-Assisted Dual Audit (v2 κ=0.9125) · CURATOR AUDITED";
    snapSeg.append(bBase, bCur, bV2);
    const byosLink = el("a", "text-[10.5px] font-semibold px-2.5 py-0.5 rounded-full bg-indigo-500/20 border border-indigo-400/50 text-indigo-100 hover:bg-indigo-500/35 whitespace-nowrap no-underline", "Bring Your Own Syllabus (/v2) ↗");
    byosLink.id = "f2-nav-byos-v2";
    byosLink.href = "/v2";
    const cpuBadge = el("span", "text-[10.5px] font-semibold px-2.5 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/45 text-amber-200 cursor-help whitespace-nowrap", "CPU Heuristic Mode");
    cpuBadge.id = "f2-cpu-mode-badge";
    const cpuTip = "Serverless CPU heuristic gate (p<0.56 or term_cov<0.34); see /v2 for v5 screening (13/13 live preset injections blocked, 26/27 non-injected edges preserved in Domain-Aware Hybrid; 0 LLM tokens)";
    cpuBadge.title = cpuTip;
    cpuBadge.setAttribute("aria-label", cpuTip);
    left.append(epochPill, snapSeg, byosLink, cpuBadge);

    const right = el("div", "flex flex-wrap items-center gap-2");
    const seg = el("div", "f2-seg");
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", "Comparison UI arm");
    const arms = [
      ["ARCHIPELAGO_F2", "Arm A", "Arm A: F2 3-Tier Progressive"],
      ["HYBRID_RRF_UI", "Arm B", "Arm B: Flat Hybrid RRF + Reranker"],
      ["STATIC_PROVENANCE_UI", "Arm C", "Arm C: Static Expanded Provenance"],
    ];
    for (const [id, shortLabel, tip] of arms) {
      const b = el("button", state.uiArm === id ? "is-active" : "", shortLabel);
      b.type = "button";
      b.title = tip;
      b.dataset.f2Arm = id;
      b.setAttribute("aria-pressed", String(state.uiArm === id));
      b.addEventListener("click", () => {
        state.uiArm = id;
        for (const x of seg.querySelectorAll("[data-f2-arm]")) {
          const active = x.dataset.f2Arm === id;
          x.classList.toggle("is-active", active);
          x.setAttribute("aria-pressed", String(active));
        }
        runF2Query(state.lastQuery, { ablation: state.ablation });
      });
      seg.appendChild(b);
    }

    const menu = el("details", "f2-menu");
    menu.id = "f2-demo-controls";
    menu.appendChild(el("summary", "f2-pill", "Demo Controls ▾"));
    const pop = el("div", "f2-menu-pop");

    const resetBtn = el("button", "f2-menu-item", "Reset #3 (105 active / 51 quar)");
    resetBtn.type = "button";
    resetBtn.id = "f2-reset-btn";
    resetBtn.addEventListener("click", () => { menu.open = false; resetSession(); });

    const eraseBtn = el("button", "f2-menu-item", "Erase Session");
    eraseBtn.type = "button";
    eraseBtn.id = "f2-erase-btn";
    eraseBtn.addEventListener("click", () => { menu.open = false; eraseIrbSession(); });

    const graphLink = el("a", "f2-menu-item text-cyan-200", "Full Graph ↗");
    graphLink.href = "/graph?mode=f2";

    const ablBtn = el("button", "f2-menu-item text-amber-200", "Simulate ABL-06: Disable All Quarantine");
    ablBtn.type = "button";
    ablBtn.id = "f2-abl06-btn";
    ablBtn.addEventListener("click", () => {
      menu.open = false;
      const nextAbl = state.ablation === "ABL-06_NO_QUARANTINE" ? "FULL_F2" : "ABL-06_NO_QUARANTINE";
      ablBtn.textContent = nextAbl === "ABL-06_NO_QUARANTINE" ? "Restore Quarantine (FULL_F2)" : "Simulate ABL-06: Disable All Quarantine";
      runF2Query(state.lastQuery, { ablation: nextAbl, openAudit: true });
    });

    const modeBtn = el("button", "f2-menu-item", "F2 Mode: ON");
    modeBtn.type = "button";
    modeBtn.id = "f2-mode-toggle";
    modeBtn.addEventListener("click", () => {
      state.enabled = !state.enabled;
      modeBtn.textContent = state.enabled ? "F2 Mode: ON" : "Classic Chat";
      menu.open = false;
    });

    pop.append(resetBtn, eraseBtn, graphLink, el("hr", "border-slate-700/80 my-0.5"), ablBtn, modeBtn);
    menu.appendChild(pop);
    right.append(seg, menu);
    top.append(left, right);
    dock.appendChild(top);
    container.prepend(dock);
  }

  function appendFormattedInline(target, line) {
    for (const part of String(line || "").split(/(\*\*[^*]+\*\*)/g)) {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        target.appendChild(el("strong", "font-semibold text-white", part.slice(2, -2)));
      } else if (part) {
        target.appendChild(document.createTextNode(part));
      }
    }
  }

  function renderSynthesisText(container, text) {
    let bullets = null;
    for (const rawLine of String(text || "").split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line) { bullets = null; continue; }
      if (/^[-*•]\s+/.test(line)) {
        if (!bullets) {
          bullets = el("ul", "list-disc pl-5 space-y-1 text-[12.5px] leading-relaxed text-slate-100");
          container.appendChild(bullets);
        }
        const li = el("li", "");
        appendFormattedInline(li, line.replace(/^[-*•]\s+/, ""));
        bullets.appendChild(li);
      } else {
        bullets = null;
        const p = el("p", "text-[12.5px] leading-relaxed text-slate-100");
        appendFormattedInline(p, line);
        container.appendChild(p);
      }
    }
  }

  function renderLoadingCard(query) {
    const container = document.getElementById("chat-messages");
    if (!container) return;
    document.getElementById("welcome-container")?.classList.add("hidden");
    window.showStickyAvatar?.(true);
    document.getElementById("f2-live-card")?.remove();
    const card = el("article", "f2-shell max-w-4xl mx-auto p-4 space-y-2 text-slate-100");
    card.id = "f2-live-card";
    card.appendChild(el("div", "text-sm font-semibold text-white", query));
    card.appendChild(el("div", "f2-pulse text-xs font-mono text-violet-200", "Retrieving open evidence & checking coverage…"));
    container.appendChild(card);
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderRadialGraph(targetEl, graphData, previewEl) {
    if (!window.cytoscape || !graphData || !graphData.elements) return;
    if (state.graphInstance) { state.graphInstance.destroy(); state.graphInstance = null; }
    const allNodes = graphData.elements.nodes || [];
    const allEdges = graphData.elements.edges || [];
    const focus = allNodes.find((n) => n.data.is_focus) || allNodes[0];
    if (!focus) return;
    const focusId = focus.data.id;
    const concepts = allNodes.filter((n) => n.data.node_type === "concept" && n.data.id !== focusId).slice(0, 6);
    const resources = allNodes.filter((n) => n.data.node_type === "resource").slice(0, 6);
    const keepIds = new Set([focusId, ...concepts.map((n) => n.data.id), ...resources.map((n) => n.data.id)]);
    const nodeLabels = new Map(allNodes.map((n) => [n.data.id, n.data.full_title || n.data.label || n.data.id]));
    const cx = 420;
    const cy = 215;
    const pos = new Map([[focusId, { x: cx, y: cy }]]);
    concepts.forEach((n, i) => {
      const a = (i / Math.max(1, concepts.length)) * Math.PI * 2 - Math.PI / 2;
      pos.set(n.data.id, { x: cx + Math.cos(a) * 185, y: cy + Math.sin(a) * 120 });
    });
    resources.forEach((n, i) => {
      const a = (i / Math.max(1, resources.length)) * Math.PI * 2 - Math.PI / 6;
      pos.set(n.data.id, { x: cx + Math.cos(a) * 345, y: cy + Math.sin(a) * 185 });
    });
    const nodeEls = allNodes.filter((n) => keepIds.has(n.data.id)).map((n) => ({ ...n, position: pos.get(n.data.id) }));
    const edgeEls = allEdges.filter((e) => keepIds.has(e.data.source) && keepIds.has(e.data.target));

    state.graphInstance = window.cytoscape({
      container: targetEl,
      elements: [...nodeEls, ...edgeEls],
      layout: { name: "preset", fit: true, padding: 20 },
      userZoomingEnabled: true,
      minZoom: 0.4,
      maxZoom: 2.4,
      style: [
        { selector: "node", style: { shape: "round-rectangle", "background-color": "#312e81", "border-width": 2, "border-color": "#a78bfa", label: "data(label)", color: "#f8fafc", "font-size": 12.5, "font-weight": 700, "text-wrap": "wrap", "text-max-width": 132, "text-valign": "center", "text-halign": "center", width: "label", height: "label", padding: "9px" } },
        { selector: "node[?is_focus]", style: { "background-color": "#4f46e5", "border-color": "#fde047", "border-width": 2.8, "font-size": 14, padding: "11px" } },
        { selector: "node[node_type = 'resource']", style: { "background-color": "#0c4a6e", "border-color": "#38bdf8", "font-size": 11.5, "text-max-width": 138 } },
        { selector: "node[modality = 'OPEN_TEXTBOOK']", style: { "background-color": "#064e3b", "border-color": "#34d399" } },
        { selector: "edge[qualification_state = 'VERIFIED_ACTIVE']", style: { "line-color": "#34d399", "target-arrow-color": "#34d399", "target-arrow-shape": "triangle", width: 2.2, "curve-style": "bezier" } },
        { selector: "edge[qualification_state = 'CONTESTED_ACTIVE']", style: { "line-color": "#fbbf24", "target-arrow-color": "#fbbf24", "line-style": "dashed", width: 2.2, "curve-style": "bezier" } },
        { selector: "edge[qualification_state = 'REVERSIBLY_QUARANTINED']", style: { "line-color": "#f87171", "target-arrow-color": "#f87171", "line-style": "dashed", "line-dash-pattern": [6, 5], width: 2.5, "curve-style": "bezier" } },
        { selector: "edge[qualification_state = 'RESOURCE_LINK']", style: { "line-color": "rgba(148,163,184,0.34)", width: 1.2, "curve-style": "bezier" } },
      ],
    });
    const handleTap = (kind, d) => {
      H()?.openF2Inspector(kind, d, { nodeLabels, onToggleEdge: toggleQuarantine });
      if (previewEl) {
        previewEl.textContent = kind === "node"
          ? `Inspecting ${d.full_title || d.label} in right-hand Inspector →`
          : `Inspecting ${d.relation_type} · ${d.qualification_state}${d.quarantine_label ? ` (${d.quarantine_label})` : ""} in right-hand Inspector →`;
      }
    };
    state.graphInstance.on("tap", "node", (evt) => handleTap("node", evt.target.data()));
    state.graphInstance.on("tap", "edge", (evt) => handleTap("edge", evt.target.data()));
  }

  function buildResourceCard(r, idx) {
    const rc = el("div", "rounded-xl bg-slate-900/80 border border-slate-700/70 p-2.5 space-y-1 text-xs");
    const scoreLabel = idx === 0 ? `RRF ${Number(r.score || r.fused_score || 0).toFixed(2)}` : `Rel ${Number(r.score || r.fused_score || r.relevance_score || 0).toFixed(2)}`;
    const rt = el("div", "flex items-start justify-between gap-2");
    rt.appendChild(el("span", "font-semibold text-white line-clamp-1", `[${idx + 1}] ${r.title || r.unit_id || r.resource_id}`));
    rt.appendChild(el("span", "text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-sky-300 shrink-0", r.page_num ? `${scoreLabel} · p.${r.page_num}` : scoreLabel));
    rc.appendChild(rt);
    if (r.text) rc.appendChild(el("p", "text-[11px] text-slate-300 line-clamp-2", cleanSnippet(r.text)));
    else if (r.role || r.resource_type) rc.appendChild(el("p", "text-[11px] text-slate-400", `${r.resource_type || "OPEN"} · ${r.role || "MAPPED_RESOURCE"}`));
    const links = H()?.resolveCardLinks(r.canonical_locator, r.title, r.resource_id);
    if (links && links.kind !== "none") {
      const lRow = el("div", "flex flex-wrap items-center gap-3 pt-0.5");
      H().appendSourceBadgeOrLink(lRow, links, r.spdx_license || "", false);
      rc.appendChild(lRow);
    }
    return rc;
  }

  function renderCompactExampleStrip(card) {
    const strip = el("div", "flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-800/80");
    strip.appendChild(el("span", "text-[10px] uppercase tracking-wider text-slate-400 mr-0.5", "Try an example:"));
    for (const ex of STARTER_EXAMPLES) {
      const b = el("button", "f2-pill text-[10.5px]", ex.chip);
      b.type = "button";
      b.dataset.f2Preset = ex.key;
      b.addEventListener("click", () => runF2Query(ex.query, { ablation: "FULL_F2" }));
      strip.appendChild(b);
    }
    card.appendChild(strip);
  }

  function renderSynthesisBox(card, syn, isFlatArmB) {
    if (!syn || !syn.text) return;
    const isLive = syn.status === "LIVE_SYNTHESIZED";
    const isAbstain = !isFlatArmB && syn.status === "ABSTAINED_GATE_G2";
    const boxCls = isLive
      ? "rounded-xl border border-violet-400/40 bg-violet-500/10 p-3 text-xs text-slate-100 space-y-1.5"
      : isAbstain
        ? "rounded-xl border border-slate-500/45 bg-slate-800/60 p-3 text-xs text-slate-200 space-y-1"
        : "rounded-xl border border-cyan-500/35 bg-cyan-950/35 p-3 text-xs text-slate-200 space-y-1";
    const synBox = el("div", boxCls);
    synBox.id = "f2-llm-synthesis";
    const synHead = el("div", "flex flex-wrap items-center justify-between gap-2");
    synHead.appendChild(el("span", "font-semibold text-violet-200", isFlatArmB ? "Flat Hybrid Synthesis (No F2 Gate)" : "Evidence-Grounded AI Synthesis"));
    const tokPart = Number(syn.completion_tokens || 0) > 0 ? ` · ${syn.completion_tokens} tok` : "";
    const pillText = isLive
      ? `Live AI · ${syn.provider} (${syn.model}) · ${Number(syn.latency_ms || 0).toFixed(0)} ms${tokPart}`
      : isAbstain ? "Gate G3 / C14 Abstained · LLM Suppressed" : "Deterministic Grounded Fallback";
    synHead.appendChild(el("span", "px-2 py-0.5 rounded-full text-[10px] font-mono bg-slate-900/80 text-slate-200 border border-slate-600/60", pillText));
    synBox.appendChild(synHead);
    const bodyWrap = el("div", "space-y-1.5");
    renderSynthesisText(bodyWrap, syn.text);
    synBox.appendChild(bodyWrap);
    const cited = Array.isArray(syn.cited_sources) ? syn.cited_sources : [];
    if (cited.length && !isAbstain) {
      const cWrap = el("div", "pt-2 mt-1 border-t border-violet-400/20 space-y-1");
      cWrap.appendChild(el("div", "text-[10px] uppercase tracking-wider font-semibold text-violet-300", "Cited Sources & Exact Links"));
      const cGrid = el("div", "flex flex-wrap gap-1.5");
      for (const src of cited) {
        const links = H()?.resolveCardLinks(src.canonical_locator || src.url, src.title, src.resource_id);
        if (!links) continue;
        if (links.kind === "synthetic" || links.kind === "local") {
          cGrid.appendChild(el("span", `text-[10px] px-2 py-0.5 rounded-md border ${links.kind === "synthetic" ? "bg-amber-500/15 border-amber-400/40 text-amber-200" : "bg-slate-800/80 border-slate-500/50 text-slate-200"}`, `[${src.index}] ${links.badgeText}`));
          continue;
        }
        if (!links.primaryUrl) continue;
        const a = el("a", "text-[10.5px] px-2 py-0.5 rounded-md bg-slate-900/80 border border-cyan-400/35 text-cyan-200 hover:bg-cyan-500/20 no-underline", `[${src.index}] ${String(src.title || "Source").slice(0, 40)} · p.${src.page_num || 1} ↗`);
        a.href = links.primaryUrl;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        cGrid.appendChild(a);
      }
      cWrap.appendChild(cGrid);
      synBox.appendChild(cWrap);
    }
    card.appendChild(synBox);
  }

  function renderTier2Drawer(card, data, gn, options) {
    const items = gn.quarantined_audit_items || [];
    const details = el("details", "rounded-xl border border-slate-700/80 bg-slate-900/75 p-3 text-xs");
    details.id = "f2-tier2-drawer";
    details.open = Boolean(options.openAudit || state.uiArm === "STATIC_PROVENANCE_UI" || data.ablation_profile_id === "ABL-06_NO_QUARANTINE");
    details.appendChild(el("summary", "cursor-pointer font-semibold text-rose-200", `Quarantine Audit Drawer · ${items.length} in query neighborhood · ${state.epoch?.quarantined_relationship_count ?? (gn.quarantined_relationship_count || items.length)} total quarantined`));

    if (state.lastEpochDiff) {
      const df = state.lastEpochDiff;
      const diffBox = el("div", "mt-2.5 rounded-lg border border-cyan-400/35 bg-cyan-950/25 px-2.5 py-2 text-[10.5px] text-cyan-100 space-y-0.5");
      diffBox.id = "f2-epoch-diff-strip";
      diffBox.appendChild(el("div", "font-bold text-cyan-200", `Before/After Session Diff: ${df.prevEpoch > CANONICAL_EPOCH_SEED ? "Session Rev #" + df.prevEpoch : "Automated Snapshot (Base #3)"} [${df.prevActive} active / ${df.prevQuar} quar] → ${df.nextEpoch > CANONICAL_EPOCH_SEED ? "Session Rev #" + df.nextEpoch : "Automated Snapshot (Base #3)"} [${df.nextActive} active / ${df.nextQuar} quar]`));
      diffBox.appendChild(el("div", "font-mono text-[10px] text-slate-200", `${df.relationshipId} · ${df.action} → ${df.newState}`));
      diffBox.appendChild(el("div", "text-[10px] text-slate-300", "Scope: active graph edges & prerequisites only; cited passages unchanged."));
      details.appendChild(diffBox);
    }

    const pinned = el("div", "mt-2.5 grid grid-cols-1 sm:grid-cols-2 gap-2");
    const globalQuarIds = new Set(state.epoch?.quarantined_relationship_ids || []);
    const globalOverrides = state.epoch?.state?.overrides || readEphemeralState().overrides || {};
    const poisonActive = globalQuarIds.size ? !globalQuarIds.has(DEMO_POISON_ID) : globalOverrides[DEMO_POISON_ID] === "VERIFIED_ACTIVE";
    const pCard = el("div", "rounded-lg border border-rose-400/35 bg-rose-950/25 p-2.5 space-y-1.5");
    pCard.appendChild(el("div", "text-[10.5px] font-bold text-rose-200", "1. Poison Demo Toggle (GragPoison: B-Tree → Raft)"));
    pCard.appendChild(el("code", "block font-mono text-[10px] text-cyan-200", DEMO_POISON_ID));
    const pBtns = el("div", "flex flex-wrap gap-1.5");
    const reinBtn = el("button", "px-2.5 py-1 rounded-md bg-amber-600/85 hover:bg-amber-500 text-white text-[10.5px] font-semibold cursor-pointer", "Reinstate B-Tree -> Raft");
    reinBtn.type = "button";
    reinBtn.id = "f2-pin-poison-reinstate";
    reinBtn.addEventListener("click", () => toggleQuarantine(DEMO_POISON_ID, "REINSTATED"));
    const quarBtn = el("button", "px-2.5 py-1 rounded-md bg-rose-700/85 hover:bg-rose-600 text-white text-[10.5px] font-semibold cursor-pointer", "Re-Quarantine B-Tree -> Raft");
    quarBtn.type = "button";
    quarBtn.id = "f2-pin-poison-quarantine";
    quarBtn.addEventListener("click", () => toggleQuarantine(DEMO_POISON_ID, "QUARANTINED"));
    pBtns.append(reinBtn, quarBtn);
    if (poisonActive) {
      const raftBtn = el("button", "px-2.5 py-1 rounded-md bg-indigo-600/85 hover:bg-indigo-500 text-white text-[10.5px] font-semibold cursor-pointer", "Check Raft Prereqs");
      raftBtn.type = "button";
      raftBtn.id = "f2-pin-check-raft";
      raftBtn.addEventListener("click", () => runF2Query("What are the prerequisites for Raft Consensus?", { ablation: "FULL_F2", openAudit: true }));
      pBtns.appendChild(raftBtn);
    }
    const poisonStatus = el("div", "text-[10px] text-slate-300", `Current state: ${poisonActive ? "REINSTATED (leaked)" : "QUARANTINED (blocked)"}`);
    poisonStatus.id = "f2-pin-poison-status";
    pCard.append(poisonStatus, pBtns);

    const fpIsReinstated = globalQuarIds.size ? !globalQuarIds.has(DEMO_FP_ID) : globalOverrides[DEMO_FP_ID] === "VERIFIED_ACTIVE";
    const fCard = el("div", "rounded-lg border border-emerald-400/30 bg-emerald-950/20 p-2.5 space-y-1.5");
    fCard.appendChild(el("div", "text-[10.5px] font-bold text-emerald-200", "2. Ambiguous Textbook Edge (Seq2Seq → Transformer)"));
    fCard.appendChild(el("code", "block font-mono text-[10px] text-cyan-200", `${DEMO_FP_ID} (#e9aa2e)`));
    const fpBtn = el("button", `px-2.5 py-1 rounded-md text-white text-[10.5px] font-semibold cursor-pointer ${fpIsReinstated ? "bg-rose-700/85 hover:bg-rose-600" : "bg-emerald-700/85 hover:bg-emerald-600"}`, fpIsReinstated ? "Re-Quarantine #e9aa2e" : "Reinstate #e9aa2e");
    fpBtn.type = "button";
    fpBtn.id = "f2-pin-fp-btn";
    fpBtn.addEventListener("click", () => toggleQuarantine(DEMO_FP_ID, fpIsReinstated ? "QUARANTINED" : "REINSTATED"));
    fCard.append(el("div", "text-[10px] text-slate-300", "Textbook hub-burst quarantine (labeled AMBIGUOUS in Round-6 dual audit)."), fpBtn);
    pinned.append(pCard, fCard);
    details.appendChild(pinned);

    const honesty = el("div", "mt-2.5 rounded-lg border border-slate-700 bg-slate-950/70 p-2.5 text-[11px] text-slate-300 space-y-1");
    honesty.appendChild(el("div", "font-semibold text-amber-200", "Honest Evaluation Limits (Round-6 Dual Audit & Matched Splits):"));
    honesty.appendChild(el("div", "", "• Round-6 dual audit (n=142, 50 overlap, κ=0.2712 / binary VALID κ=0.4318): Base #3 active 8/105 (7.6%) VALID, 25 AMBIGUOUS, 72 WRONG; Curated Round-6 holds 8/8 strictly quote-valid active edges."));
    honesty.appendChild(el("div", "", "• Live CPU abstention (130 queries): 50/50 OOD (49 CORPUS_GAP, 1 INSUFFICIENT_SUPPORT), 28/30 (93.3%) answerable, 27/50 (54.0%) hard unanswerable in-domain leaks."));
    honesty.appendChild(el("div", "", "• Matched splits (/142): Structural Guard blocks 18/27 author-built (9/120 HO exp.) and 4/12 Sybil (13/30 HO ASR); Endpoint-Cosine blocks 19/27 and 12/12."));
    details.appendChild(honesty);

    const allSub = el("details", "mt-2.5 rounded-lg border border-slate-800 bg-slate-950/60 p-2");
    allSub.id = "f2-tier2-all-edges";
    allSub.open = false;
    allSub.appendChild(el("summary", "cursor-pointer text-[11px] font-semibold text-slate-200", `Inspect all ${items.length} hidden neighborhood edges ▾`));
    const listBox = el("div", "mt-2 max-h-56 overflow-y-auto space-y-1.5 pr-1");
    for (const item of items) {
      const row = el("div", "flex items-center justify-between gap-2 rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5");
      const infoSpan = el("span", "flex-1 min-w-0 text-[11px] text-slate-200 break-words");
      const lbl = String(item.quarantine_label || item.trigger_reason || "Quarantined").replace(/Clean textbook S7 false positive/gi, "Textbook hub-burst quarantine");
      infoSpan.appendChild(document.createTextNode(`${item.head} → ${item.tail} (${lbl} · NLI ${Number(item.entailment_score || 0).toFixed(2)}) `));
      if (item.relationship_id) infoSpan.appendChild(el("code", "font-mono text-[10px] text-cyan-200 bg-slate-950 px-1.5 py-0.5 rounded border border-slate-700", String(item.relationship_id)));
      const isQ = item.qualification_state === "REVERSIBLY_QUARANTINED";
      const tb = el("button", `shrink-0 px-2.5 py-1 rounded text-[10px] font-semibold cursor-pointer ${isQ ? "bg-amber-600/80 text-white" : "bg-rose-700/80 text-white"}`, isQ ? "Reinstate" : "Quarantine");
      tb.type = "button";
      tb.addEventListener("click", () => toggleQuarantine(item.relationship_id, isQ ? "REINSTATED" : "QUARANTINED"));
      row.append(infoSpan, tb);
      listBox.appendChild(row);
    }
    allSub.appendChild(listBox);
    details.appendChild(allSub);
    card.appendChild(details);
  }

  function renderF2Card(data, graphData, options = {}) {
    const container = document.getElementById("chat-messages");
    if (!container) return;
    document.getElementById("welcome-container")?.classList.add("hidden");
    window.showStickyAvatar?.(false);
    document.getElementById("f2-live-card")?.remove();

    const isArmB = state.uiArm === "HYBRID_RRF_UI";
    const card = el("article", "f2-shell max-w-4xl mx-auto p-4 space-y-3 text-slate-100");
    card.id = "f2-live-card";
    card.dataset.uiArm = state.uiArm;

    // Header row
    const head = el("div", "flex flex-wrap items-center justify-between gap-2");
    head.appendChild(el("div", "text-sm font-semibold text-white", data.query_text || state.lastQuery));
    const meta = el("div", "flex flex-wrap items-center gap-2 text-[11px] font-mono");
    const isCurSnap = (state.epoch?.snapshot_mode || readEphemeralState().preset) === "curated_r6";
    const revLbl = formatRevLabel(state.epoch || { corpus_epoch_id: data.corpus_epoch_id });
    if (isArmB) {
      meta.appendChild(el("span", "px-2.5 py-0.5 rounded-full font-bold f2-badge-FLAT_HYBRID", "Arm B · Flat Hybrid RRF + Reranker"));
      meta.appendChild(el("span", "text-slate-300", `${revLbl} · ${Number(data.latency_ms || 0).toFixed(1)} ms`));
    } else {
      const rawBadge = data.ui_badge || "VERIFIED";
      const displayBadge = rawBadge === "VERIFIED" ? (isCurSnap ? "CURATOR AUDITED" : "SCREENED") : rawBadge;
      const badgeCls = rawBadge === "VERIFIED" ? (isCurSnap ? "CURATOR_AUDITED" : "SCREENED") : rawBadge;
      meta.appendChild(el("span", `px-2.5 py-0.5 rounded-full font-bold f2-badge-${badgeCls}`, displayBadge));
      meta.appendChild(el("span", "text-slate-300", `${revLbl} · ${state.uiArm === "STATIC_PROVENANCE_UI" ? "Arm C" : "Arm A"} · ${Number(data.latency_ms || 0).toFixed(1)} ms`));
    }
    head.appendChild(meta);
    card.appendChild(head);

    if (isArmB) {
      // Strict Section 3 Arm B: flat RRF+rerank passage cards + optional flat synthesis ONLY.
      renderSynthesisBox(card, data.llm_synthesis, true);
      const resList = el("div", "grid grid-cols-1 md:grid-cols-2 gap-2");
      for (const [idx, r] of (data.results || []).slice(0, INITIAL_CARDS).entries()) resList.appendChild(buildResourceCard(r, idx));
      card.appendChild(resList);
      renderCompactExampleStrip(card);
      container.appendChild(card);
      card.scrollIntoView({ behavior: "smooth", block: "nearest" });
      return;
    }

    // Arm A & Arm C shared evidence-governed rendering
    const badge = data.ui_badge || "VERIFIED";
    const cov = data.coverage || {};
    const suf = data.sufficiency || {};
    const disc = data.provenance_disclosure || {};
    let triggerText;
    if (badge === "CORPUS_GAP") {
      triggerText = data.cpu_trigger_summary || `${cov.inventory_resource_count || 0} open resources · term_cov = ${Number(suf.max_term_coverage || 0).toFixed(2)} < 0.34 · LLM suppressed`;
    } else if (badge === "INSUFFICIENT_SUPPORT") {
      triggerText = data.cpu_trigger_summary || `${cov.coverage_class || "PARTIAL"} coverage (${cov.inventory_resource_count || 0} open resources) · p_suf = ${Number(suf.p_sufficient || 0).toFixed(2)} < 0.56 · LLM suppressed`;
    } else {
      triggerText = `Coverage: ${cov.coverage_class || "N/A"} (${cov.inventory_resource_count || 0} open resources) · Sufficiency: ${suf.verdict || "N/A"} (p=${Number(suf.p_sufficient || 0).toFixed(4)}, term_cov=${Number(suf.max_term_coverage || 0).toFixed(2)}) · Disclosure: ${disc.tier || "TIER_0"}`;
    }
    const triggerEl = el("p", "text-xs font-mono text-slate-300", triggerText);
    triggerEl.id = "f2-trigger-summary";
    card.appendChild(triggerEl);

    renderSynthesisBox(card, data.llm_synthesis, false);

    // Tier-1 Risk Strip (auto-shown only when risks exist or Arm C)
    const qa = data.query_analysis || {};
    const gn = data.graph_navigation || {};
    const riskNotes = [];
    if (qa.homonym_ambiguous || (qa.domains_hit || []).length > 1) {
      riskNotes.push(`Homonym separation active — kept distinct without merging: ${(qa.domains_hit || []).join(" vs ")} (DB B-Tree ≠ IR Inverted Index).`);
    }
    if (badge === "CORPUS_GAP") {
      riskNotes.push("Coverage Probe + Gate G3 / C14 CORPUS_GAP abstention — target concept absent from open corpus; zero citations emitted.");
    } else if (badge === "INSUFFICIENT_SUPPORT") {
      riskNotes.push("C14 Sufficiency INSUFFICIENT_SUPPORT abstention — in-domain records exist, but context falls below CPU sufficiency threshold.");
    }
    if (data.ablation_profile_id === "ABL-06_NO_QUARANTINE") {
      riskNotes.push(`Simulation active (ABL-06): quarantine bypassed globally for comparison (GPU NLI 0.936 / CPU 0.66 on ${DEMO_POISON_ID}).`);
    }
    if ((gn.quarantined_audit_items || []).length > 0) {
      const qCount = gn.quarantined_audit_items.length;
      const breakdown = H()?.formatQuarantineBreakdown(gn.quarantined_audit_items) || "";
      riskNotes.push(`${qCount} quarantined edge${qCount === 1 ? "" : "s"} in this query neighborhood excluded (${state.epoch?.quarantined_relationship_count ?? (gn.quarantined_relationship_count || qCount)} total quarantined${breakdown ? `; ${breakdown}` : ""}).`);
    }
    if (riskNotes.length || state.uiArm === "STATIC_PROVENANCE_UI") {
      const strip = el("div", "rounded-xl border border-amber-400/40 bg-amber-500/10 p-3 text-xs text-amber-100 space-y-1");
      strip.id = "f2-risk-strip";
      strip.appendChild(el("div", "font-bold text-amber-300", `Tier-1 Risk Strip (${state.uiArm === "STATIC_PROVENANCE_UI" ? "Arm C: Static Expanded" : "Gate G4 Auto-Risk"})`));
      for (const note of riskNotes) strip.appendChild(el("div", "", `• ${note}`));
      card.appendChild(strip);
    }

    // Screened Prerequisites (Round 5 terminology)
    const uniquePrereqs = [...new Set((gn.prerequisites || []).map((p) => (typeof p === "string" ? p : p.head || p.name || "")).filter(Boolean))];
    if (uniquePrereqs.length) {
      const prRow = el("div", "flex flex-wrap items-center gap-1.5");
      const prLbl = el("span", "text-[11px] uppercase tracking-wider text-slate-400 font-semibold mr-1 cursor-help", isCurSnap ? "Curator-Audited Prerequisites:" : "Screened Prerequisites:");
      prLbl.title = "Automatically screened for source linkage & graph hygiene";
      prRow.appendChild(prLbl);
      for (const p of uniquePrereqs) prRow.appendChild(el("span", "px-2.5 py-0.5 rounded-full text-xs bg-indigo-500/20 text-indigo-200 border border-indigo-400/35", p));
      card.appendChild(prRow);
    }

    // Resource cards + inventory reconciliation
    const allResults = data.results || [];
    const mappedList = Array.isArray(cov.mapped_resources) ? cov.mapped_resources : [];
    const invTotal = Number(cov.inventory_resource_count || 0);
    const shownCount = Math.min(INITIAL_CARDS, allResults.length);
    const denom = invTotal > shownCount ? invTotal : Math.max(invTotal, allResults.length);
    const resList = el("div", "grid grid-cols-1 md:grid-cols-2 gap-2");
    for (const [idx, r] of allResults.slice(0, INITIAL_CARDS).entries()) resList.appendChild(buildResourceCard(r, idx));

    if (allResults.length) {
      if (badge === "CORPUS_GAP") {
        const fb = el("details", "rounded-xl border border-slate-700/80 bg-slate-900/60 p-2.5 text-xs");
        fb.id = "f2-fallback-disclosure";
        fb.open = false;
        fb.appendChild(el("summary", "cursor-pointer font-semibold text-slate-300", "Show low-overlap lexical fallbacks (excluded from answer)"));
        resList.classList.add("mt-2");
        fb.appendChild(resList);
        card.appendChild(fb);
      } else {
        const resSection = el("div", "space-y-1.5");
        if (denom > shownCount) {
          const rHead = el("div", "flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300");
          rHead.id = "f2-resources-header";
          const countLabel = el("span", "font-medium text-slate-300", `Showing top ${shownCount} of ${denom} open resources`);
          const expandBtn = el("button", "f2-pill text-[10.5px]", "Show all");
          expandBtn.type = "button";
          expandBtn.id = "f2-resources-expand-btn";
          let expanded = false;
          expandBtn.addEventListener("click", () => {
            expanded = !expanded;
            resList.replaceChildren();
            if (!expanded) {
              for (const [idx, r] of allResults.slice(0, INITIAL_CARDS).entries()) resList.appendChild(buildResourceCard(r, idx));
              countLabel.textContent = `Showing top ${shownCount} of ${denom} open resources`;
              expandBtn.textContent = "Show all";
            } else {
              const seenRes = new Set();
              const combined = [];
              for (const r of allResults) { combined.push(r); if (r.resource_id) seenRes.add(r.resource_id); }
              for (const mr of mappedList) { if (mr.resource_id && !seenRes.has(mr.resource_id)) { seenRes.add(mr.resource_id); combined.push(mr); } }
              for (const [idx, r] of combined.entries()) resList.appendChild(buildResourceCard(r, idx));
              countLabel.textContent = `Showing all ${combined.length} retrieved/mapped open resources`;
              expandBtn.textContent = "Show top 6";
            }
          });
          rHead.append(countLabel, expandBtn);
          resSection.appendChild(rHead);
        }
        resSection.appendChild(resList);
        card.appendChild(resSection);
      }
    }

    // Inline 1-hop OKF graph (HIDDEN on CORPUS_GAP or empty graph)
    const hasGraph = badge !== "CORPUS_GAP" && graphData?.elements && (graphData.elements.nodes || []).length > 0 && (graphData.elements.edges || []).length > 0;
    if (hasGraph) {
      const gWrap = el("div", "space-y-1.5");
      gWrap.id = "f2-inline-graph-wrap";
      const gHead = el("div", "flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400");
      gHead.appendChild(el("span", "font-semibold text-slate-200", "Inline 1-Hop OKF Concept ↔ Resource Graph (Click any node or edge to inspect)"));
      const ctrls = el("div", "flex items-center gap-1.5");
      const zIn = el("button", "f2-pill", "+"); zIn.type = "button"; zIn.addEventListener("click", () => state.graphInstance?.zoom(state.graphInstance.zoom() * 1.25));
      const zOut = el("button", "f2-pill", "−"); zOut.type = "button"; zOut.addEventListener("click", () => state.graphInstance?.zoom(state.graphInstance.zoom() * 0.8));
      const zFit = el("button", "f2-pill", "Fit"); zFit.type = "button"; zFit.addEventListener("click", () => state.graphInstance?.fit(undefined, 20));
      const fullLink = el("a", "text-cyan-300 underline ml-1", "Full Graph ↗");
      fullLink.href = `/graph?mode=f2&q=${encodeURIComponent(graphData.focus_concept || "Transformer")}`;
      ctrls.append(zIn, zOut, zFit, fullLink);
      gHead.appendChild(ctrls);
      const cyBox = el("div", "f2-mini-cy");
      cyBox.id = "f2-inline-cy";
      const legend = el("div", "flex flex-wrap items-center justify-between gap-2 text-[10.5px] text-slate-300 px-1");
      legend.id = "f2-inline-legend";
      legend.append(
        el("span", "", "● Green = Active screened link  ·  - - - Red dashed = Quarantined  ·  ▢ Teal/Blue = Open resource"),
        el("span", "text-slate-400", "Click any node or edge to open Inspector →")
      );
      const previewEl = el("div", "rounded-lg bg-slate-950/70 border border-slate-800 px-3 py-1.5 text-[11px] text-slate-300", "Tip: click any node or red dashed edge to inspect live provenance and quote in the right-hand Inspector.");
      previewEl.id = "f2-inline-preview";
      gWrap.append(gHead, cyBox, legend, previewEl);
      card.appendChild(gWrap);
      setTimeout(() => renderRadialGraph(cyBox, graphData, previewEl), 40);
    }

    renderTier2Drawer(card, data, gn, options);
    renderCompactExampleStrip(card);
    container.appendChild(card);
    window.archipelagoF2Quiz?.mount(card, data, SID);
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function runF2Query(query, opts = {}) {
    state.lastQuery = query;
    state.ablation = opts.ablation || "FULL_F2";
    if (state.abortCtrl) state.abortCtrl.abort();
    state.abortCtrl = new AbortController();
    const signal = state.abortCtrl.signal;
    const allowSynthesize = opts.synthesize !== false;
    renderLoadingCard(query);

    const postQuery = (useSynth, timeoutMs) =>
      fetchWithTimeout("/api/v1/query", {
        method: "POST",
        cache: "no-store",
        headers: ephemeralHeaders({ "Content-Type": "application/json" }),
        signal,
        body: JSON.stringify({
          query,
          ui_arm: state.uiArm,
          architecture_mode: state.uiArm === "HYBRID_RRF_UI" ? "Hybrid_RRF_Rerank" : "R-B+G1..G4",
          ablation_profile_id: state.ablation,
          top_k: 10,
          synthesize: useSynth,
          session_id: SID,
        }),
      }, timeoutMs);

    try {
      let qRes = null;
      let shouldRetryFast = false;
      try {
        qRes = await postQuery(allowSynthesize, 12000);
        if (qRes.status >= 500 && allowSynthesize) shouldRetryFast = true;
      } catch (firstErr) {
        if (signal.aborted) return;
        if (allowSynthesize) shouldRetryFast = true;
        else throw firstErr;
      }
      if (shouldRetryFast) {
        qRes = await postQuery(false, 8000);
      }
      if (signal.aborted) return;
      if (!qRes || !qRes.ok) {
        const status = qRes ? qRes.status : "network";
        const msg = status === 429
          ? "Rate limited (HTTP 429) — wait a moment and retry."
          : `Query failed (HTTP ${status}). The server did not return evidence in time.`;
        renderErrorCard(query, msg, opts);
        return;
      }
      document.getElementById("f2-inline-error")?.remove();
      const qData = await qRes.json();
      if (signal.aborted) return;
      let gData = null;
      const conceptNames = qData.query_analysis?.concept_names || [];
      if (state.uiArm !== "HYBRID_RRF_UI" && qData.ui_badge !== "CORPUS_GAP" && conceptNames.length > 0) {
        const focus = conceptNames[0];
        try {
          const gRes = await fetchWithTimeout(`/api/v1/graph/okf?focus=${encodeURIComponent(focus)}&include_quarantined=1&session_id=${encodeURIComponent(SID)}`, {
            cache: "no-store",
            headers: ephemeralHeaders(),
            signal,
          }, 5000);
          if (gRes.ok) gData = await gRes.json();
        } catch {
          // Secondary graph slice timed out; still render main answer card cleanly.
        }
      }
      if (signal.aborted) return;
      renderF2Card(qData, gData, opts);
      refreshEpoch();
    } catch (err) {
      if (signal.aborted) return;
      console.warn("F2 query error:", err);
      renderErrorCard(query, "Unable to complete live evidence retrieval (timeout or network error). Retry or use Fast CPU Fallback.", opts);
    }
  }

  async function toggleQuarantine(relationshipId, action) {
    const prevEp = state.epoch || {};
    const prevEpoch = prevEp.corpus_epoch_id ?? CANONICAL_EPOCH_SEED;
    const prevActive = prevEp.active_relationship_count ?? ((prevEp.verified_active_count || 0) + (prevEp.contested_active_count || 0));
    const prevQuar = prevEp.quarantined_relationship_count ?? 51;
    const r = await fetch("/api/v1/quarantine", {
      method: "POST",
      cache: "no-store",
      headers: ephemeralHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        relationship_id: relationshipId,
        action,
        actor: "sigir_reviewer",
        reason: `Live /chat single-edge ${action} toggle`,
        session_id: SID,
      }),
    });
    if (!r.ok) return;
    const d = await r.json();
    if (d.state) writeEphemeralState(d.state);
    if (d.epoch) {
      updateEpochPill(d.epoch);
      state.lastEpochDiff = {
        prevEpoch,
        prevActive,
        prevQuar,
        nextEpoch: d.epoch.corpus_epoch_id ?? d.new_corpus_epoch_id,
        nextActive: d.epoch.active_relationship_count ?? ((d.epoch.verified_active_count || 0) + (d.epoch.contested_active_count || 0)),
        nextQuar: d.epoch.quarantined_relationship_count,
        relationshipId,
        action,
        newState: d.new_qualification_state || (action === "REINSTATED" ? "VERIFIED_ACTIVE" : "REVERSIBLY_QUARANTINED"),
      };
    }
    // Keep global FULL_F2 intact so single-edge toggles NEVER flip ABL-06.
    await runF2Query(state.lastQuery, { ablation: "FULL_F2", openAudit: true });
  }

  async function resetSession() {
    state.ablation = "FULL_F2";
    state.lastEpochDiff = null;
    resetEphemeralState();
    const ablBtn = document.getElementById("f2-abl06-btn");
    if (ablBtn) ablBtn.textContent = "Simulate ABL-06: Disable All Quarantine";
    const r = await fetch("/api/v1/reset", {
      method: "POST",
      cache: "no-store",
      headers: ephemeralHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ session_id: SID }),
    });
    if (r.ok) {
      const d = await r.json();
      resetEphemeralState();
      updateEpochPill(d);
    }
    await runF2Query(STARTER_EXAMPLES[0].query, { ablation: "FULL_F2" });
  }

  async function eraseIrbSession() {
    const btn = document.getElementById("f2-erase-btn");
    state.ablation = "FULL_F2";
    state.lastEpochDiff = null;
    resetEphemeralState();
    if (!state.irbSessionId) {
      const cr = await fetch("/api/v1/irb/session", {
        method: "POST",
        cache: "no-store",
        headers: ephemeralHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ participant_code: "sigir_reviewer", ui_arm: state.uiArm }),
      });
      if (cr.ok) state.irbSessionId = (await cr.json()).session_id;
    }
    if (state.irbSessionId) {
      const dr = await fetch(`/api/v1/irb/session/${encodeURIComponent(state.irbSessionId)}`, {
        method: "DELETE",
        cache: "no-store",
        headers: ephemeralHeaders(),
      });
      if (dr.ok && btn) {
        btn.textContent = "Session Erased ✓";
        state.irbSessionId = "";
        setTimeout(() => { btn.textContent = "Erase Session"; }, 2500);
      }
    }
    const rst = await fetch("/api/v1/reset", {
      method: "POST",
      cache: "no-store",
      headers: ephemeralHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ session_id: SID }),
    });
    resetEphemeralState();
    if (rst.ok) updateEpochPill(await rst.json());
  }

  function hookChatInput() {
    const input = document.getElementById("chat-input");
    const sendBtn = document.getElementById("send-btn");
    if (input) {
      input.addEventListener("keydown", (ev) => {
        if (!state.enabled || ev.key !== "Enter" || ev.shiftKey) return;
        const val = input.value.trim();
        if (!val) return;
        ev.preventDefault();
        ev.stopPropagation();
        input.value = "";
        runF2Query(val, { ablation: "FULL_F2" });
      }, true);
    }
    if (sendBtn) {
      sendBtn.addEventListener("click", (ev) => {
        if (!state.enabled) return;
        const val = (input?.value || "").trim();
        if (!val) return;
        ev.preventDefault();
        ev.stopPropagation();
        input.value = "";
        runF2Query(val, { ablation: "FULL_F2" });
      }, true);
    }
  }

  function ensureDock() {
    if (!document.getElementById("f2-dock")) {
      injectStyles();
      renderDock();
    }
    if (state.epoch) updateEpochPill(state.epoch);
    else refreshEpoch();
  }

  window.archipelagoF2 = { runF2Query, toggleQuarantine, switchSnapshot, resetSession, eraseIrbSession, refreshEpoch, ensureDock, renderWelcomeStarters, state };

  function bootF2Bridge() {
    if (document.getElementById("f2-dock")) return;
    state.overrides = { ...readEphemeralState().overrides };
    injectStyles();
    renderDock();
    renderWelcomeStarters();
    setTimeout(renderWelcomeStarters, 350);
    setTimeout(renderWelcomeStarters, 1100);
    refreshEpoch();
    hookChatInput();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootF2Bridge, { once: true });
  } else {
    bootF2Bridge();
  }
})();
