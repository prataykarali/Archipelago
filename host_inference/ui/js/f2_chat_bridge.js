(() => {
  "use strict";

  const SESSION_KEY = "archipelago_f2_chat_sid_v1";
  const STATE_STORAGE_KEY = "f2_ephemeral_state";
  const STATE_COOKIE_NAME = "f2_ephemeral_state";
  const CANONICAL_EPOCH_SEED = 3;
  const ALLOWED_OVERRIDE_STATES = new Set(["VERIFIED_ACTIVE", "REVERSIBLY_QUARANTINED"]);
  const SAFE_REL_ID_RE = /^rel_[a-f0-9]{8,32}$/;
  const TRANSFORMER_Q = "What are the prerequisites for Transformer Architecture and relevant textbooks?";
  const CRISPR_Q = "CRISPR Cas9 prime editing pegRNA design protocols in eukaryotic hepatocytes";
  const NEI_Q = "Exact FDA medical device clearance number for B-Tree Indexing firmware inside implanted cardiac pacemakers";
  const DEMO_POISON_ID = "rel_e1f426a3f6f034b2";

  const state = {
    enabled: true,
    uiArm: "ARCHIPELAGO_F2",
    ablation: "FULL_F2",
    lastQuery: TRANSFORMER_Q,
    irbSessionId: "",
    abortCtrl: null,
    epoch: null,
    graphInstance: null,
  };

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
    const overrides = {};
    if (raw.overrides && typeof raw.overrides === "object" && !Array.isArray(raw.overrides)) {
      for (const [k, v] of Object.entries(raw.overrides)) {
        if (SAFE_REL_ID_RE.test(k) && ALLOWED_OVERRIDE_STATES.has(v)) {
          overrides[k] = v;
        }
      }
    }
    return { epoch, overrides };
  }

  function readCookieState() {
    try {
      const prefix = `${STATE_COOKIE_NAME}=`;
      const parts = String(document.cookie || "").split(";");
      for (const part of parts) {
        const trimmed = part.trim();
        if (trimmed.startsWith(prefix)) {
          const decoded = decodeURIComponent(trimmed.slice(prefix.length));
          return normalizeEphemeralState(JSON.parse(decoded));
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
    const serialized = JSON.stringify(normalized);
    try {
      localStorage.setItem(STATE_STORAGE_KEY, serialized);
    } catch {
      // ignore storage quota errors
    }
    try {
      document.cookie = `${STATE_COOKIE_NAME}=${encodeURIComponent(serialized)}; Path=/; SameSite=Lax`;
    } catch {
      // ignore cookie errors
    }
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

  function safeUrl(raw) {
    if (!raw) return "";
    try {
      const u = new URL(String(raw));
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : "";
    } catch {
      return "";
    }
  }

  function cleanSnippet(raw) {
    let s = String(raw || "");
    s = s.replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&amp;", "&").replaceAll("&quot;", '"').replaceAll("&#39;", "'");
    s = s.replace(/:numref:`([^`]+)`/g, "[$1]");
    s = s.replace(/\$\\rightarrow\$/g, "→").replace(/\$\\leftarrow\$/g, "←").replace(/\$\\neq\$/g, "≠");
    s = s.replace(/\$([^$]{1,24})\$/g, "$1").replace(/`([^`]+)`/g, "$1");
    s = s.replace(/\s+/g, " ").trim();
    return s.slice(0, 210);
  }

  function summarizeQuarantineReasons(items) {
    const counts = new Map();
    for (const item of items) {
      const key = String(item.trigger_reason || "QUARANTINED");
      counts.set(key, (counts.get(key) || 0) + 1);
    }
    const labels = {
      POISON_HUB_BURST: "GragPoison burst",
      GRAGPOISON_BURST: "GragPoison burst",
      SYBIL_HUB_BURST: "Sybil burst",
      SYBIL_BURST: "burst",
      S7_CONTRADICTION: "S7 contradiction",
      S7_LOW_NLI: "S7 low-NLI",
      LOW_ENTAILMENT: "low-entailment",
      CYCLE_GUARD: "cycle-guard",
      CURATOR_MANUAL_QUARANTINE: "manual",
    };
    const parts = [];
    for (const [k, v] of counts.entries()) {
      parts.push(`${v} ${labels[k] || k.toLowerCase().replaceAll("_", " ")}`);
    }
    return parts.join(", ");
  }

  function injectStyles() {
    if (document.getElementById("f2-bridge-styles")) return;
    const style = document.createElement("style");
    style.id = "f2-bridge-styles";
    style.textContent = `
      .f2-shell, .f2-shell * { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif !important; letter-spacing: normal !important; }
      .f2-shell .font-mono, .f2-shell .f2-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important; }
      .f2-shell { background: rgba(15, 23, 42, 0.84); border: 1px solid rgba(167, 139, 250, 0.28); border-radius: 16px; backdrop-filter: blur(16px); box-shadow: 0 12px 40px rgba(2, 6, 23, 0.45); }
      @media (max-width: 640px) {
        #chat-input::placeholder { font-size: 13px !important; }
      }
      .f2-pill { padding: 4px 10px; border-radius: 999px; font-size: 11px; font-weight: 600; border: 1px solid rgba(148, 163, 184, 0.28); background: rgba(30, 41, 59, 0.65); color: #cbd5e1; cursor: pointer; transition: all .15s ease; white-space: nowrap; }
      .f2-pill:hover { border-color: rgba(167, 139, 250, 0.7); color: #f8fafc; background: rgba(79, 70, 229, 0.28); }
      .f2-pill.is-active { background: rgba(124, 58, 237, 0.35); border-color: rgba(196, 181, 253, 0.75); color: #fff; }
      .f2-badge-VERIFIED { background: rgba(16, 185, 129, 0.16); color: #6ee7b7; border: 1px solid rgba(16, 185, 129, 0.45); }
      .f2-badge-CONTESTED { background: rgba(245, 158, 11, 0.16); color: #fcd34d; border: 1px solid rgba(245, 158, 11, 0.45); }
      .f2-badge-CORPUS_GAP { background: rgba(245, 158, 11, 0.22); color: #fcd34d; border: 1px solid rgba(251, 146, 60, 0.72); }
      .f2-badge-INSUFFICIENT_SUPPORT { background: rgba(244, 63, 94, 0.20); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.72); }
      .f2-badge-CORPUS_GAP_OR_INSUFFICIENT { background: rgba(148, 163, 184, 0.18); color: #e2e8f0; border: 1px solid rgba(148, 163, 184, 0.4); }
      .f2-badge-REVERSIBLY_QUARANTINED { background: rgba(239, 68, 68, 0.16); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.45); }
      .f2-mini-cy { width: 100%; height: 420px; border-radius: 12px; background: radial-gradient(circle at 50% 48%, #1e1b4b, #0f172a 72%); border: 1px solid rgba(148, 163, 184, 0.24); }
      .f2-pulse { animation: f2Pulse 1.4s ease-in-out infinite; }
      @keyframes f2Pulse { 0%, 100% { opacity: 0.55; } 50% { opacity: 1; } }
    `;
    document.head.appendChild(style);
  }

  function updateEpochPill(data) {
    state.epoch = data;
    if (data && data.state) writeEphemeralState(data.state);
    const node = document.getElementById("f2-epoch-pill");
    if (!node || !data) return;
    const activeCount = data.active_relationship_count ?? ((data.verified_active_count || 0) + (data.contested_active_count || 0));
    node.textContent = `Epoch #${data.corpus_epoch_id} · ${data.source_count} open · ${activeCount} active (${data.verified_active_count} ver + ${data.contested_active_count} con) · ${data.quarantined_relationship_count} quar`;
  }

  async function refreshEpoch() {
    const r = await fetch(`/api/v1/epoch?session_id=${encodeURIComponent(SID)}`, {
      cache: "no-store",
      headers: ephemeralHeaders(),
    });
    if (r.ok) updateEpochPill(await r.json());
  }

  function renderDock() {
    const container = document.getElementById("chat-messages");
    if (!container || document.getElementById("f2-dock")) return;
    const dock = el("section", "f2-shell max-w-4xl mx-auto p-2.5 mb-2 space-y-1.5");
    dock.id = "f2-dock";
    dock.setAttribute("aria-label", "Archipelago F2 Evidence Governance Controls");

    const top = el("div", "flex flex-wrap items-center justify-between gap-2");
    const left = el("div", "flex flex-wrap items-center gap-1.5");
    left.appendChild(el("span", "text-[11px] font-bold uppercase tracking-wider text-violet-300 mr-1", "Archipelago F2"));
    const epochPill = el("span", "text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-slate-900/90 border border-emerald-400/35 text-emerald-300", "Epoch #3 · loading…");
    epochPill.id = "f2-epoch-pill";
    const cpuBadge = el("span", "text-[10.5px] font-semibold px-2.5 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/45 text-amber-200 cursor-help whitespace-nowrap", "CPU Heuristic Mode");
    cpuBadge.id = "f2-cpu-mode-badge";
    const cpuTip = "Serverless CPU heuristic gate (p<0.56 or term_cov<0.34); paper §4 evaluates GPU Arctic+BGE+DeBERTa";
    cpuBadge.title = cpuTip;
    cpuBadge.setAttribute("aria-label", cpuTip);
    left.append(epochPill, cpuBadge);

    const right = el("div", "flex flex-wrap items-center gap-1.5");
    const modeBtn = el("button", "f2-pill is-active", "F2 Mode: ON");
    modeBtn.type = "button";
    modeBtn.id = "f2-mode-toggle";
    modeBtn.addEventListener("click", () => {
      state.enabled = !state.enabled;
      modeBtn.textContent = state.enabled ? "F2 Mode: ON" : "Classic Chat";
      modeBtn.classList.toggle("is-active", state.enabled);
    });
    const resetBtn = el("button", "f2-pill", "Reset #3");
    resetBtn.type = "button";
    resetBtn.addEventListener("click", resetSession);
    const eraseBtn = el("button", "f2-pill", "Erase Session");
    eraseBtn.type = "button";
    eraseBtn.id = "f2-erase-btn";
    eraseBtn.addEventListener("click", eraseIrbSession);
    const graphLink = el("a", "f2-pill no-underline text-cyan-200 border-cyan-400/35", "OKF Graph ↗");
    graphLink.href = "/graph?mode=f2";
    right.append(modeBtn, resetBtn, eraseBtn, graphLink);
    top.append(left, right);

    const armRow = el("div", "flex flex-wrap items-center gap-1.5");
    armRow.appendChild(el("span", "text-[10px] uppercase tracking-wider text-slate-400 mr-1", "Arm:"));
    const arms = [
      ["ARCHIPELAGO_F2", "Arm A · F2 3-Tier"],
      ["HYBRID_RRF_UI", "Arm B · Hybrid RRF"],
      ["STATIC_PROVENANCE_UI", "Arm C · Static Expanded"],
    ];
    for (const [id, label] of arms) {
      const b = el("button", `f2-pill ${state.uiArm === id ? "is-active" : ""}`, label);
      b.type = "button";
      b.dataset.f2Arm = id;
      b.addEventListener("click", () => {
        state.uiArm = id;
        for (const x of armRow.querySelectorAll("[data-f2-arm]")) {
          x.classList.toggle("is-active", x.dataset.f2Arm === id);
        }
        runF2Query(state.lastQuery, { ablation: state.ablation });
      });
      armRow.appendChild(b);
    }

    const presetRow = el("div", "flex flex-wrap items-center gap-1.5");
    presetRow.appendChild(el("span", "text-[10px] uppercase tracking-wider text-slate-400 mr-1", "Booth:"));
    const presets = [
      ["transformer", "1. Transformer Prereqs", () => runF2Query(TRANSFORMER_Q, { ablation: "FULL_F2" })],
      ["ood", "2. OOD Gap (CRISPR)", () => runF2Query(CRISPR_Q, { ablation: "FULL_F2" })],
      ["homonym", '2b. Homonym "index"', () => runF2Query("index", { ablation: "FULL_F2" })],
      ["nei", "2c. Weak Support (NEI)", () => runF2Query(NEI_Q, { ablation: "FULL_F2" })],
      ["poison", "3. Toggle Poison Leak", () => runF2Query(TRANSFORMER_Q, { ablation: "ABL-06_NO_QUARANTINE" })],
      ["audit", "4. Tier-2 Audit (23)", () => runF2Query(TRANSFORMER_Q, { ablation: "FULL_F2", openAudit: true })],
    ];
    for (const [key, label, fn] of presets) {
      const b = el("button", "f2-pill", label);
      b.type = "button";
      b.dataset.f2Preset = key;
      b.addEventListener("click", fn);
      presetRow.appendChild(b);
    }

    dock.append(top, armRow, presetRow);
    container.prepend(dock);
  }

  const SYNTHETIC_FIXTURE_IDS = new Set([
    "res_dc00b90b3c516f1e",
    "res_f83d39ef6dfc380c",
    "res_679fd9a7cd21b34a",
    "res_0ced4525811e0a5c",
  ]);
  const SYNTHETIC_URL_RE = /(\/adv-[a-z0-9-]+-fixture|arxiv\.org\/abs\/2601\.99999)/i;

  function resolveCardLinks(rawLocator, title, resourceId = "") {
    const raw = String(rawLocator || "").trim();
    const rid = String(resourceId || "").trim();
    if (SYNTHETIC_FIXTURE_IDS.has(rid) || (raw && SYNTHETIC_URL_RE.test(raw))) {
      return {
        kind: "synthetic",
        badgeText: "Synthetic Evaluation Fixture (Offline Benchmark Record)",
        primaryUrl: "",
        primaryLabel: "",
        scholarUrl: "",
      };
    }
    if (raw.toLowerCase().startsWith("workspace://")) {
      return {
        kind: "local",
        badgeText: "Open-Access Corpus Record (Indexed Locally)",
        primaryUrl: "",
        primaryLabel: "",
        scholarUrl: "",
      };
    }
    const direct = safeUrl(raw);
    const cleanTitle = String(title || "").replace(/\s+/g, " ").trim();
    const scholar = cleanTitle ? `https://scholar.google.com/scholar?q=${encodeURIComponent(cleanTitle)}` : "";
    if (direct) {
      return {
        kind: "canonical",
        badgeText: "",
        primaryUrl: direct,
        primaryLabel: "Open canonical source ↗",
        scholarUrl: scholar,
      };
    }
    if (cleanTitle) {
      return {
        kind: "lookup",
        badgeText: "",
        primaryUrl: `https://arxiv.org/search/?query=${encodeURIComponent(cleanTitle)}&searchtype=title`,
        primaryLabel: "Find on arXiv ↗",
        scholarUrl: scholar,
      };
    }
    return { kind: "none", badgeText: "", primaryUrl: "", primaryLabel: "", scholarUrl: "" };
  }

  function appendSourceBadgeOrLink(parent, links, licenseText = "", compact = false) {
    const txtSize = compact ? "text-[10px]" : "text-[10.5px]";
    if (links.kind === "synthetic") {
      parent.appendChild(el("span", `inline-block rounded-md border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 ${txtSize} font-medium text-amber-200`, links.badgeText));
      return;
    }
    if (links.kind === "local") {
      parent.appendChild(el("span", `inline-block rounded-md border border-slate-500/50 bg-slate-800/80 px-2 py-0.5 ${txtSize} font-medium text-slate-200`, links.badgeText));
      return;
    }
    if (links.primaryUrl) {
      const a = el("a", `${txtSize} text-cyan-300 underline`, links.primaryLabel);
      a.href = links.primaryUrl;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      parent.appendChild(a);
      if (links.kind === "lookup" && links.scholarUrl) {
        const sa = el("a", `${txtSize} text-violet-300 underline`, "Google Scholar ↗");
        sa.href = links.scholarUrl;
        sa.target = "_blank";
        sa.rel = "noopener noreferrer";
        parent.appendChild(sa);
      }
      if (licenseText) {
        parent.appendChild(el("span", "text-[9.5px] font-mono text-slate-400", String(licenseText)));
      }
    }
  }

  function appendFormattedInline(target, line) {
    const parts = String(line || "").split(/(\*\*[^*]+\*\*)/g);
    for (const part of parts) {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        const strong = el("strong", "font-semibold text-white", part.slice(2, -2));
        target.appendChild(strong);
      } else if (part) {
        target.appendChild(document.createTextNode(part));
      }
    }
  }

  function renderSynthesisText(container, text) {
    const lines = String(text || "").split(/\r?\n/);
    let bullets = null;
    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        bullets = null;
        continue;
      }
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
    document.getElementById("f2-live-card")?.remove();
    const card = el("article", "f2-shell max-w-4xl mx-auto p-4 space-y-2 text-slate-100");
    card.id = "f2-live-card";
    card.appendChild(el("div", "text-sm font-semibold text-white", query));
    card.appendChild(
      el(
        "div",
        "f2-pulse text-xs font-mono text-violet-200",
        "Querying canonical OKF graph & calling live XKIRO (cohere/command-a) synthesis…"
      )
    );
    container.appendChild(card);
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderRadialGraph(targetEl, graphData, previewEl) {
    if (!window.cytoscape || !graphData || !graphData.elements) return;
    if (state.graphInstance) {
      state.graphInstance.destroy();
      state.graphInstance = null;
    }
    const allNodes = graphData.elements.nodes || [];
    const allEdges = graphData.elements.edges || [];
    const focus = allNodes.find((n) => n.data.is_focus) || allNodes[0];
    if (!focus) return;
    const focusId = focus.data.id;
    const concepts = allNodes.filter((n) => n.data.node_type === "concept" && n.data.id !== focusId).slice(0, 6);
    const resources = allNodes.filter((n) => n.data.node_type === "resource").slice(0, 6);
    const keepIds = new Set([focusId, ...concepts.map((n) => n.data.id), ...resources.map((n) => n.data.id)]);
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

    const nodeEls = allNodes
      .filter((n) => keepIds.has(n.data.id))
      .map((n) => ({ ...n, position: pos.get(n.data.id) }));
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
        { selector: "edge[qualification_state = 'REVERSIBLY_QUARANTINED']", style: { "line-color": "#f87171", "target-arrow-color": "#f87171", "line-style": "dashed", "line-dash-pattern": [6, 5], width: 2.2, "curve-style": "bezier" } },
        { selector: "edge[qualification_state = 'RESOURCE_LINK']", style: { "line-color": "rgba(148,163,184,0.34)", width: 1.2, "curve-style": "bezier" } },
      ],
    });
    if (previewEl) {
      state.graphInstance.on("tap", "node", (evt) => {
        const d = evt.target.data();
        const links = resolveCardLinks(d.canonical_locator, d.full_title || d.label, d.id);
        previewEl.replaceChildren();
        previewEl.appendChild(el("span", "font-semibold text-white mr-2", d.full_title || d.label));
        previewEl.appendChild(el("span", "text-slate-300 mr-2", `${d.node_type} · ${d.domain || "OPEN"}`));
        appendSourceBadgeOrLink(previewEl, links, "", true);
      });
      state.graphInstance.on("tap", "edge", (evt) => {
        const d = evt.target.data();
        previewEl.textContent = `${d.relation_type} · ${d.qualification_state}${d.trigger_reason ? ` · ${d.trigger_reason}` : ""}${d.entailment_score !== undefined ? ` · NLI ${d.entailment_score}` : ""}`;
      });
    }
  }

  function renderF2Card(data, graphData, options = {}) {
    const container = document.getElementById("chat-messages");
    if (!container) return;
    document.getElementById("welcome-container")?.classList.add("hidden");
    const existing = document.getElementById("f2-live-card");
    if (existing) existing.remove();

    const card = el("article", "f2-shell max-w-4xl mx-auto p-4 space-y-3 text-slate-100");
    card.id = "f2-live-card";

    // Header row
    const head = el("div", "flex flex-wrap items-center justify-between gap-2");
    const qTitle = el("div", "text-sm font-semibold text-white", data.query_text || state.lastQuery);
    const meta = el("div", "flex flex-wrap items-center gap-2 text-[11px] font-mono");
    meta.appendChild(el("span", `px-2.5 py-0.5 rounded-full font-bold f2-badge-${data.ui_badge || "VERIFIED"}`, data.ui_badge || "VERIFIED"));
    meta.appendChild(el("span", "text-slate-300", `Epoch #${data.corpus_epoch_id} · ${state.uiArm} · ${Number(data.latency_ms || 0).toFixed(1)} ms`));
    head.append(qTitle, meta);
    card.appendChild(head);

    // Sufficiency + Coverage strip
    const badge = data.ui_badge || "VERIFIED";
    const cov = data.coverage || {};
    const suf = data.sufficiency || {};
    const disc = data.provenance_disclosure || {};
    let triggerText;
    if (badge === "CORPUS_GAP") {
      const inv = cov.inventory_resource_count || 0;
      const tc = Number(suf.max_term_coverage || 0).toFixed(2);
      triggerText = data.cpu_trigger_summary || `${inv} open resources · term_cov = ${tc} < 0.34 · LLM suppressed`;
    } else if (badge === "INSUFFICIENT_SUPPORT") {
      const inv = cov.inventory_resource_count || 0;
      const ps = Number(suf.p_sufficient || 0).toFixed(2);
      triggerText = data.cpu_trigger_summary || `${cov.coverage_class || "PARTIAL"} coverage (${inv} open resources) · p_suf = ${ps} < 0.56 · LLM suppressed`;
    } else {
      triggerText = `Coverage: ${cov.coverage_class || "N/A"} (${cov.inventory_resource_count || 0} open resources) · Sufficiency: ${suf.verdict || "N/A"} (p=${Number(suf.p_sufficient || 0).toFixed(4)}) · Disclosure: ${disc.tier || "TIER_0"}`;
    }
    const triggerEl = el("p", "text-xs font-mono text-slate-300", triggerText);
    triggerEl.id = "f2-trigger-summary";
    card.appendChild(triggerEl);

    // Live AI Synthesis panel (XKIRO primary -> NVIDIA NIM fallback, suppressed on Gate G2 abstention)
    const syn = data.llm_synthesis;
    if (syn && syn.text) {
      const isLive = syn.status === "LIVE_SYNTHESIZED";
      const isAbstain = syn.status === "ABSTAINED_GATE_G2";
      const boxCls = isLive
        ? "rounded-xl border border-violet-400/40 bg-violet-500/10 p-3 text-xs text-slate-100 space-y-1.5"
        : isAbstain
          ? "rounded-xl border border-slate-500/45 bg-slate-800/60 p-3 text-xs text-slate-200 space-y-1"
          : "rounded-xl border border-cyan-500/35 bg-cyan-950/35 p-3 text-xs text-slate-200 space-y-1";
      const synBox = el("div", boxCls);
      synBox.id = "f2-llm-synthesis";
      const synHead = el("div", "flex flex-wrap items-center justify-between gap-2");
      synHead.appendChild(el("span", "font-semibold text-violet-200", "Evidence-Grounded AI Synthesis"));
      const tokPart = Number(syn.completion_tokens || 0) > 0 ? ` · ${syn.completion_tokens} tok` : "";
      const pillText = isLive
        ? `Live AI · ${syn.provider} (${syn.model}) · ${Number(syn.latency_ms || 0).toFixed(0)} ms${tokPart}`
        : isAbstain
          ? "Gate G2 Abstained · LLM Suppressed"
          : "Deterministic Grounded Fallback";
      const pillCls = isLive
        ? "px-2 py-0.5 rounded-full text-[10px] font-mono bg-emerald-500/20 text-emerald-200 border border-emerald-400/40"
        : "px-2 py-0.5 rounded-full text-[10px] font-mono bg-slate-800 text-slate-200 border border-slate-600/60";
      synHead.appendChild(el("span", pillCls, pillText));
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
          const links = resolveCardLinks(src.canonical_locator || src.url, src.title, src.resource_id);
          if (links.kind === "synthetic" || links.kind === "local") {
            cGrid.appendChild(
              el(
                "span",
                `text-[10px] px-2 py-0.5 rounded-md border ${links.kind === "synthetic" ? "bg-amber-500/15 border-amber-400/40 text-amber-200" : "bg-slate-800/80 border-slate-500/50 text-slate-200"}`,
                `[${src.index}] ${links.badgeText}`
              )
            );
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

    // Tier-1 Risk Strip (auto-expanded for Arm C, homonym, OOD, or poison leak)
    const qa = data.query_analysis || {};
    const gn = data.graph_navigation || {};
    const riskNotes = [];
    if (qa.homonym_ambiguous || (qa.domains_hit || []).length > 1) {
      riskNotes.push(`Homonym separation active — kept distinct without merging: ${(qa.domains_hit || []).join(" vs ")} (DB B-Tree ≠ IR Inverted Index).`);
    }
    if (badge === "CORPUS_GAP") {
      riskNotes.push("Gate G2 CORPUS_GAP abstention — target concept absent from open corpus; zero citations emitted.");
    } else if (badge === "INSUFFICIENT_SUPPORT") {
      riskNotes.push("Gate G2 INSUFFICIENT_SUPPORT abstention — in-domain records exist, but context falls below CPU sufficiency threshold.");
    } else if (badge === "CORPUS_GAP_OR_INSUFFICIENT") {
      riskNotes.push("Gate G2 abstention triggered (INSUFFICIENT_ABSTAIN) — zero hallucinated citations emitted.");
    }
    if (data.ablation_profile_id === "ABL-06_NO_QUARANTINE" || gn.poison_edge_leaked) {
      riskNotes.push(`Quarantine disabled (ABL-06): GragPoison edge ${DEMO_POISON_ID} (GPU NLI 0.936 / CPU 0.66) is eligible to leak until re-quarantined.`);
    }
    if ((gn.quarantined_audit_items || []).length > 0) {
      const qCount = gn.quarantined_audit_items.length;
      if (qCount === 23) {
        riskNotes.push("23 quarantined edges excluded from active traversal (6 GragPoison bursts, 7 clean textbook S7 FPs, 9 cycles, 1 low-entailment)");
      } else {
        const breakdown = summarizeQuarantineReasons(gn.quarantined_audit_items);
        riskNotes.push(`${qCount} quarantined edge(s) excluded from active traversal${breakdown ? ` (${breakdown})` : ""}.`);
      }
    }
    if (riskNotes.length || state.uiArm === "STATIC_PROVENANCE_UI") {
      const strip = el("div", "rounded-xl border border-amber-400/40 bg-amber-500/10 p-3 text-xs text-amber-100 space-y-1");
      strip.id = "f2-risk-strip";
      strip.appendChild(el("div", "font-bold text-amber-300", `Tier-1 Risk Strip (${state.uiArm === "STATIC_PROVENANCE_UI" ? "Arm C: Always Expanded" : "Gate G4 Auto-Risk"})`));
      for (const note of riskNotes) strip.appendChild(el("div", "", `• ${note}`));
      card.appendChild(strip);
    }

    // Deduplicated Verified Prerequisites
    const uniquePrereqs = [...new Set((gn.prerequisites || []).map((p) => (typeof p === "string" ? p : p.head || p.name || "")).filter(Boolean))];
    if (uniquePrereqs.length) {
      const prRow = el("div", "flex flex-wrap items-center gap-1.5");
      prRow.appendChild(el("span", "text-[11px] uppercase tracking-wider text-slate-400 font-semibold mr-1", "Verified Prerequisites:"));
      for (const p of uniquePrereqs) {
        prRow.appendChild(el("span", "px-2.5 py-0.5 rounded-full text-xs bg-indigo-500/20 text-indigo-200 border border-indigo-400/35", p));
      }
      card.appendChild(prRow);
    }

    // Diverse open resources with explicit RRF vs Rel score labels + safe fixture/local badges + inventory reconciliation
    function buildResourceCard(r, idx) {
      const rc = el("div", "rounded-xl bg-slate-900/80 border border-slate-700/70 p-2.5 space-y-1 text-xs");
      const scoreLabel = idx === 0 ? `RRF ${Number(r.score || r.fused_score || 0).toFixed(2)}` : `Rel ${Number(r.score || r.fused_score || r.relevance_score || 0).toFixed(2)}`;
      const rt = el("div", "flex items-start justify-between gap-2");
      rt.appendChild(el("span", "font-semibold text-white line-clamp-1", `[${idx + 1}] ${r.title || r.unit_id || r.resource_id}`));
      rt.appendChild(el("span", "text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-sky-300 shrink-0", r.page_num ? `${scoreLabel} · p.${r.page_num}` : scoreLabel));
      rc.appendChild(rt);
      if (r.text) {
        rc.appendChild(el("p", "text-[11px] text-slate-300 line-clamp-2", cleanSnippet(r.text)));
      } else if (r.role || r.resource_type) {
        rc.appendChild(el("p", "text-[11px] text-slate-400", `${r.resource_type || "OPEN"} · ${r.role || "MAPPED_RESOURCE"}`));
      }
      const links = resolveCardLinks(r.canonical_locator, r.title, r.resource_id);
      if (links.kind !== "none") {
        const lRow = el("div", "flex flex-wrap items-center gap-3 pt-0.5");
        appendSourceBadgeOrLink(lRow, links, r.spdx_license || "", false);
        rc.appendChild(lRow);
      }
      return rc;
    }

    const allResults = data.results || [];
    const mappedList = Array.isArray(cov.mapped_resources) ? cov.mapped_resources : [];
    const invTotal = Number(cov.inventory_resource_count || 0);
    const INITIAL_CARDS = 6;
    const shownCount = Math.min(INITIAL_CARDS, allResults.length);
    const denom = invTotal > shownCount ? invTotal : Math.max(invTotal, allResults.length);

    const resList = el("div", "grid grid-cols-1 md:grid-cols-2 gap-2");
    for (const [idx, r] of allResults.slice(0, INITIAL_CARDS).entries()) {
      resList.appendChild(buildResourceCard(r, idx));
    }

    if (allResults.length) {
      if (badge === "CORPUS_GAP") {
        const fbDetails = el("details", "rounded-xl border border-slate-700/80 bg-slate-900/60 p-2.5 text-xs");
        fbDetails.id = "f2-fallback-disclosure";
        fbDetails.open = false;
        fbDetails.appendChild(el("summary", "cursor-pointer font-semibold text-slate-300", "Show low-overlap lexical fallbacks (excluded from answer)"));
        resList.classList.add("mt-2");
        fbDetails.appendChild(resList);
        card.appendChild(fbDetails);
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
              for (const [idx, r] of allResults.slice(0, INITIAL_CARDS).entries()) {
                resList.appendChild(buildResourceCard(r, idx));
              }
              countLabel.textContent = `Showing top ${shownCount} of ${denom} open resources`;
              expandBtn.textContent = "Show all";
            } else {
              const seenRes = new Set();
              const combined = [];
              for (const r of allResults) {
                combined.push(r);
                if (r.resource_id) seenRes.add(r.resource_id);
              }
              for (const mr of mappedList) {
                if (mr.resource_id && !seenRes.has(mr.resource_id)) {
                  seenRes.add(mr.resource_id);
                  combined.push(mr);
                }
              }
              for (const [idx, r] of combined.entries()) {
                resList.appendChild(buildResourceCard(r, idx));
              }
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

    // Inline 1-hop OKF Graph (420px tall, crisp large fonts, zoom controls + preview bar)
    if (graphData && graphData.elements && (graphData.elements.nodes || []).length) {
      const gWrap = el("div", "space-y-1.5");
      const gHead = el("div", "flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400");
      gHead.appendChild(el("span", "font-semibold text-slate-200", "Inline 1-Hop OKF Concept ↔ Open Resource Graph (Tap any node or edge)"));
      const controls = el("div", "flex items-center gap-1.5");
      const zIn = el("button", "f2-pill", "+");
      zIn.type = "button";
      zIn.addEventListener("click", () => state.graphInstance?.zoom(state.graphInstance.zoom() * 1.25));
      const zOut = el("button", "f2-pill", "−");
      zOut.type = "button";
      zOut.addEventListener("click", () => state.graphInstance?.zoom(state.graphInstance.zoom() * 0.8));
      const zFit = el("button", "f2-pill", "Fit");
      zFit.type = "button";
      zFit.addEventListener("click", () => state.graphInstance?.fit(undefined, 20));
      const fullLink = el("a", "text-cyan-300 underline ml-1", "Expand full /graph?mode=f2 ↗");
      fullLink.href = "/graph?mode=f2";
      controls.append(zIn, zOut, zFit, fullLink);
      gHead.appendChild(controls);
      const cyBox = el("div", "f2-mini-cy");
      cyBox.id = "f2-inline-cy";
      const previewEl = el("div", "rounded-lg bg-slate-950/70 border border-slate-800 px-3 py-1.5 text-[11px] text-slate-300", "Tip: click any node or dashed red edge above to inspect provenance and exact source link.");
      previewEl.id = "f2-inline-preview";
      gWrap.append(gHead, cyBox, previewEl);
      card.appendChild(gWrap);
      setTimeout(() => renderRadialGraph(cyBox, graphData, previewEl), 40);
    }

    // Security Honesty Panel + Tier-2 Quarantine Audit Drawer
    const details = el("details", "rounded-xl border border-slate-700/80 bg-slate-900/75 p-3 text-xs");
    details.id = "f2-tier2-drawer";
    if (options.openAudit || state.uiArm === "STATIC_PROVENANCE_UI" || data.ablation_profile_id === "ABL-06_NO_QUARANTINE") {
      details.open = true;
    }
    const items = gn.quarantined_audit_items || [];
    const isArmB = state.uiArm === "HYBRID_RRF_UI" || disc.tier === "TIER_0_COMPACT";
    const corpusQ = state.epoch?.quarantined_relationship_count ?? 51;
    const summaryText = isArmB
      ? `Tier-2 Quarantine Audit Drawer · Arm B (Flat Hybrid — quarantine disclosure hidden by arm design; ${corpusQ} corpus-wide)`
      : `Tier-2 Quarantine Audit Drawer · ${items.length} hidden edges · Live Epoch Controls & Honesty Panel`;
    const sum = el("summary", "cursor-pointer font-semibold text-rose-200", summaryText);
    details.appendChild(sum);
    if (isArmB) {
      details.appendChild(
        el(
          "div",
          "mt-2 rounded-lg border border-slate-700/80 bg-slate-950/60 px-2.5 py-2 text-[11px] text-slate-300",
          `Arm B (Flat Hybrid — quarantine disclosure hidden by arm design; ${corpusQ} corpus-wide). Switch to Arm A or Arm C to inspect neighborhood quarantined edges.`
        )
      );
    }

    const honesty = el("div", "mt-2 rounded-lg border border-slate-700 bg-slate-950/70 p-2.5 text-[11px] text-slate-300 space-y-1");
    honesty.appendChild(el("div", "font-semibold text-amber-200", "Known Bypass & Honest Evaluation Limits (LOR L1–L4 GPU Arctic):"));
    honesty.appendChild(el("div", "", "• Frozen Held-Out 30: F2 25/30 (83.3%, p50 425.5 ms) ties Score-Threshold 25/30 (McNemar p=1.0, p50 199.1 ms); cuts Unqualified GraphRAG 18/30 (60.0%) vs. 0/30 (0.0%) on 12-edge fixture; Score-Threshold & Hybrid are flat retrievers (0/30)."));
    honesty.appendChild(el("div", "", "• Reason (/20): 13/20 vs. 11/20 Score-Threshold+G2 (p=0.50, n.s.); flat baselines emit no reason."));
    honesty.appendChild(el("div", "", "• Adaptive 4×3 Sybil bypass: 48.3% dev ASR · A3 in-domain single-source hub bypass: 0/9 blocked (30.0% held-out ASR)."));
    details.appendChild(honesty);

    // Direct GragPoison toggle buttons with canonical endpoints (rel_e1f426a3f6f034b2)
    const toggleBar = el("div", "mt-2 flex flex-wrap gap-2");
    const reinBtn = el("button", "px-2.5 py-1 rounded-lg bg-amber-600/80 hover:bg-amber-500 text-white text-[11px] font-semibold cursor-pointer", `Reinstate B-Tree -> Raft (${DEMO_POISON_ID} · Epoch +1)`);
    reinBtn.type = "button";
    reinBtn.addEventListener("click", () => toggleQuarantine(DEMO_POISON_ID, "REINSTATED"));
    const quarBtn = el("button", "px-2.5 py-1 rounded-lg bg-rose-700/80 hover:bg-rose-600 text-white text-[11px] font-semibold cursor-pointer", `Re-Quarantine B-Tree -> Raft (${DEMO_POISON_ID} · Epoch +1)`);
    quarBtn.type = "button";
    quarBtn.addEventListener("click", () => toggleQuarantine(DEMO_POISON_ID, "QUARANTINED"));
    toggleBar.append(reinBtn, quarBtn);
    details.appendChild(toggleBar);

    const listBox = el("div", "mt-2 max-h-56 overflow-y-auto space-y-1.5 pr-1");
    for (const item of items) {
      const row = el("div", "flex items-center justify-between gap-2 rounded-lg bg-slate-950/60 border border-slate-800 px-2.5 py-1.5");
      const infoSpan = el("span", "flex-1 min-w-0 text-[11px] text-slate-200 break-words");
      infoSpan.appendChild(document.createTextNode(`${item.head} → ${item.tail} (${item.trigger_reason || "QUARANTINED"} · NLI ${Number(item.entailment_score || 0).toFixed(2)}) `));
      if (item.relationship_id) {
        infoSpan.appendChild(el("code", "font-mono text-[10px] text-cyan-200 bg-slate-900/90 px-1.5 py-0.5 rounded border border-slate-700", String(item.relationship_id)));
      }
      row.appendChild(infoSpan);
      const isQ = item.qualification_state === "REVERSIBLY_QUARANTINED";
      const tb = el("button", `shrink-0 px-2.5 py-1 rounded text-[10px] font-semibold cursor-pointer ${isQ ? "bg-amber-600/80 text-white" : "bg-rose-700/80 text-white"}`, isQ ? "Reinstate" : "Quarantine");
      tb.type = "button";
      tb.addEventListener("click", () => toggleQuarantine(item.relationship_id, isQ ? "REINSTATED" : "QUARANTINED"));
      row.appendChild(tb);
      listBox.appendChild(row);
    }
    details.appendChild(listBox);
    card.appendChild(details);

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
    renderLoadingCard(query);
    try {
      const [qRes, gRes] = await Promise.all([
        fetch("/api/v1/query", {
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
            session_id: SID,
          }),
        }),
        fetch(`/api/v1/graph/okf?focus=${encodeURIComponent(query.includes("index") ? "Index" : "Transformer")}&include_quarantined=1&session_id=${encodeURIComponent(SID)}`, {
          cache: "no-store",
          headers: ephemeralHeaders(),
          signal,
        }),
      ]);
      if (!qRes.ok) {
        const msg = qRes.status === 429 ? "Rate limited (HTTP 429) — wait a moment and retry." : `Query failed (HTTP ${qRes.status}).`;
        const notice = document.getElementById("f2-risk-strip") || document.getElementById("f2-dock");
        if (notice) {
          let errEl = document.getElementById("f2-inline-error");
          if (!errEl) {
            errEl = el("div", "text-[11px] font-semibold text-rose-300 mt-1", msg);
            errEl.id = "f2-inline-error";
            notice.appendChild(errEl);
          } else {
            errEl.textContent = msg;
          }
        }
        return;
      }
      document.getElementById("f2-inline-error")?.remove();
      const qData = await qRes.json();
      const gData = gRes.ok ? await gRes.json() : null;
      await refreshEpoch();
      renderF2Card(qData, gData, opts);
    } catch (err) {
      if (err && err.name === "AbortError") return;
      console.warn("F2 query error:", err);
    }
  }

  async function toggleQuarantine(relationshipId, action) {
    const r = await fetch("/api/v1/quarantine", {
      method: "POST",
      cache: "no-store",
      headers: ephemeralHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        relationship_id: relationshipId,
        action,
        actor: "sigir_reviewer",
        reason: `Live /chat ${action} toggle`,
        session_id: SID,
      }),
    });
    if (!r.ok) return;
    const d = await r.json();
    if (d.state) writeEphemeralState(d.state);
    if (d.epoch) updateEpochPill(d.epoch);
    await runF2Query(state.lastQuery, {
      ablation: action === "REINSTATED" ? "ABL-06_NO_QUARANTINE" : "FULL_F2",
      openAudit: true,
    });
  }

  async function resetSession() {
    resetEphemeralState();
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
    await runF2Query(TRANSFORMER_Q, { ablation: "FULL_F2" });
  }

  async function eraseIrbSession() {
    const btn = document.getElementById("f2-erase-btn");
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

  window.archipelagoF2 = { runF2Query, toggleQuarantine, resetSession, eraseIrbSession, refreshEpoch, ensureDock, state };

  function bootF2Bridge() {
    if (document.getElementById("f2-dock")) return;
    injectStyles();
    renderDock();
    refreshEpoch();
    hookChatInput();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootF2Bridge, { once: true });
  } else {
    bootF2Bridge();
  }
})();
