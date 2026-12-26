(() => {
  "use strict";

  const SESSION_KEY = "archipelago_f2_chat_sid_v1";
  const STATE_STORAGE_KEY = "f2_ephemeral_state";
  const STATE_COOKIE_NAME = "f2_ephemeral_state";
  const CANONICAL_EPOCH_SEED = 3;
  const ALLOWED_OVERRIDE_STATES = new Set(["VERIFIED_ACTIVE", "REVERSIBLY_QUARANTINED"]);
  const SAFE_REL_ID_RE = /^rel_[a-f0-9]{8,32}$/;
  const JEWEL_PALETTE = [
    { bg: "#065F46", border: "#34D399" },
    { bg: "#1E3A8A", border: "#60A5FA" },
    { bg: "#4C1D95", border: "#A78BFA" },
    { bg: "#831843", border: "#F472B6" },
    { bg: "#78350F", border: "#FBBF24" },
    { bg: "#134E4A", border: "#2DD4BF" },
  ];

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
        if (SAFE_REL_ID_RE.test(k) && ALLOWED_OVERRIDE_STATES.has(v)) {
          overrides[k] = v;
        }
      }
    }
    return preset === "curated_r6" ? { epoch, preset, overrides } : { epoch, overrides };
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

  function ephemeralHeaders(extra = {}) {
    return { ...extra, "X-F2-State": JSON.stringify(readEphemeralState()) };
  }

  function colorFor(domain) {
    const s = String(domain || "IR_ML");
    let h = 0;
    for (let i = 0; i < s.length; i += 1) h = ((h << 5) - h + s.charCodeAt(i)) | 0;
    return JEWEL_PALETTE[Math.abs(h) % JEWEL_PALETTE.length];
  }

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  const D2L_RAW_MD_RE = /^https?:\/\/raw\.githubusercontent\.com\/d2l-ai\/d2l-en\/(?:master|main)\/(.+)\.md$/i;

  function mapCanonicalUrl(raw) {
    const trimmed = String(raw || "").trim();
    const match = trimmed.match(D2L_RAW_MD_RE);
    return match ? `https://d2l.ai/${match[1]}.html` : trimmed;
  }

  function safeUrl(raw) {
    const mapped = mapCanonicalUrl(raw);
    if (!mapped) return "";
    try {
      const u = new URL(mapped);
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : "";
    } catch {
      return "";
    }
  }

  const SYNTHETIC_FIXTURE_IDS = new Set([
    "res_dc00b90b3c516f1e",
    "res_f83d39ef6dfc380c",
    "res_679fd9a7cd21b34a",
    "res_0ced4525811e0a5c",
  ]);
  const SYNTHETIC_URL_RE = /(\/adv-[a-z0-9-]+-fixture|arxiv\.org\/abs\/2601\.99999)/i;

  function classifySource(rawLocator, resourceId) {
    const raw = String(rawLocator || "").trim();
    const rid = String(resourceId || "").trim();
    if (SYNTHETIC_FIXTURE_IDS.has(rid) || (raw && SYNTHETIC_URL_RE.test(raw))) {
      return { kind: "synthetic", href: "", badge: "Synthetic Evaluation Fixture (Offline Benchmark Record)" };
    }
    if (raw.toLowerCase().startsWith("workspace://")) {
      return { kind: "local", href: "", badge: "Open-Access Corpus Record (Indexed Locally)" };
    }
    const href = safeUrl(raw);
    if (href) return { kind: "canonical", href, badge: "" };
    return { kind: "none", href: "", badge: "" };
  }

  let f2Cy = null;
  let showQuarantined = true;
  let currentFocus = "Transformer";
  let lastGraphEdges = [];
  let nodeLabelsById = new Map();

  function appendSourceEl(parent, rawLocator, resourceId, labelText, extraCls = "") {
    const info = classifySource(rawLocator, resourceId);
    if (info.kind === "synthetic") {
      parent.appendChild(el("span", `inline-block rounded-md border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 text-[10.5px] font-medium text-amber-200 ${extraCls}`, info.badge));
    } else if (info.kind === "local") {
      parent.appendChild(el("span", `inline-block rounded-md border border-slate-500/50 bg-slate-800/80 px-2 py-0.5 text-[10.5px] font-medium text-slate-200 ${extraCls}`, info.badge));
    } else if (info.kind === "canonical") {
      const a = el("a", `inline-block underline text-cyan-200 hover:text-white break-all ${extraCls}`, labelText || "Open canonical source ↗");
      a.href = info.href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      parent.appendChild(a);
    }
  }

  function inspectNode(d) {
    const title = document.getElementById("node-title");
    const summary = document.getElementById("node-summary");
    const facts = document.getElementById("node-facts");
    const sources = document.getElementById("node-sources");
    const edgeBox = document.getElementById("edge-details");
    if (edgeBox) edgeBox.hidden = true;
    if (title) title.textContent = d.full_title || d.label;
    if (summary) summary.textContent = d.definition || `${d.node_type} in ${d.domain || "open corpus"} (${d.license_spdx || "OPEN"}).`;
    if (facts) {
      facts.replaceChildren();
      for (const [k, v] of [["Type", d.node_type], ["Domain", d.domain], ["Modality", d.modality], ["SPDX", d.license_spdx]]) {
        if (!v) continue;
        const wrap = el("div", "rounded-lg border border-violet-300/20 bg-violet-500/10 p-2");
        wrap.append(el("dt", "text-white/50", k), el("dd", "mt-1 font-semibold text-violet-100", v));
        facts.appendChild(wrap);
      }
      facts.hidden = false;
    }
    if (sources) {
      sources.replaceChildren();
      appendSourceEl(sources, d.canonical_locator, d.id, "Open canonical source ↗");
    }
  }

  function inspectEdge(d) {
    const edgeBox = document.getElementById("edge-details");
    if (!edgeBox) return;
    edgeBox.hidden = false;
    edgeBox.replaceChildren();
    const srcName = nodeLabelsById.get(d.source) || d.source || "";
    const tgtName = nodeLabelsById.get(d.target) || d.target || "";
    edgeBox.appendChild(el("div", "font-bold text-white", `${d.relation_type} · ${d.qualification_state}`));
    if (srcName && tgtName) {
      edgeBox.appendChild(el("div", "mt-1 text-xs text-slate-200", `${srcName} → ${tgtName}`));
    }
    if (d.id) {
      edgeBox.appendChild(el("div", "mt-0.5 text-[10.5px] font-mono text-cyan-200 break-all", d.id));
    }
    if (d.entailment_score !== undefined) {
      edgeBox.appendChild(el("div", "mt-1 text-[11px] font-mono text-violet-200", `Entailment ${d.entailment_score} · Contra ${d.contradiction_score} · Sources ${d.supporting_source_count}`));
    }
    if (d.quarantine_label || d.quarantine_reason) {
      const qLabel = d.quarantine_label ? `${d.quarantine_label}` : "";
      edgeBox.appendChild(el("div", "mt-1 text-[11px] text-rose-200", `Trigger: ${qLabel}${qLabel && d.quarantine_reason ? " — " : ""}${d.quarantine_reason || ""}`));
    }
    if (d.evidence_quote) {
      edgeBox.appendChild(el("blockquote", "mt-1.5 border-l-2 border-violet-300 pl-2 italic text-slate-200", `"${d.evidence_quote}"`));
    }
    appendSourceEl(edgeBox, d.canonical_locator, d.resource_id, d.source_title || "Open source ↗", "mt-1.5");
    if (d.qualification_state !== "RESOURCE_LINK" && d.id) {
      const isQ = d.qualification_state === "REVERSIBLY_QUARANTINED";
      const btn = el("button", `mt-2 w-full py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${isQ ? "bg-amber-600 text-white" : "bg-rose-700 text-white"}`, isQ ? "Reinstate Edge (Session Rev +1)" : "Quarantine Edge (Session Rev +1)");
      btn.type = "button";
      btn.addEventListener("click", async () => {
        const r = await fetch("/api/v1/quarantine", {
          method: "POST",
          cache: "no-store",
          headers: ephemeralHeaders({ "Content-Type": "application/json" }),
          body: JSON.stringify({
            relationship_id: d.id,
            action: isQ ? "REINSTATED" : "QUARANTINED",
            actor: "sigir_graph_explorer",
            reason: "Interactive OKF graph toggle",
            session_id: SID,
          }),
        });
        if (r.ok) {
          const res = await r.json();
          if (res.state) writeEphemeralState(res.state);
          await loadF2Graph(currentFocus);
        }
      });
      edgeBox.appendChild(btn);
    }
    edgeBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function populateQuarantinedEdgeSelect(allEdges) {
    const sel = document.getElementById("f2-quarantined-edge-select");
    if (!sel) return;
    const prev = sel.value;
    sel.replaceChildren();
    sel.appendChild(el("option", "", "Select a quarantined edge to inspect…"));
    const qEdges = allEdges.filter((e) => e.data && e.data.qualification_state === "REVERSIBLY_QUARANTINED");
    for (const e of qEdges) {
      const d = e.data;
      const sLbl = nodeLabelsById.get(d.source) || d.source;
      const tLbl = nodeLabelsById.get(d.target) || d.target;
      const opt = el("option", "", `${sLbl} → ${tLbl} (${d.id})`);
      opt.value = d.id;
      sel.appendChild(opt);
    }
    if (prev && qEdges.some((e) => e.data.id === prev)) {
      sel.value = prev;
    }
  }

  async function loadF2Graph(focus = "Transformer") {
    currentFocus = focus;
    const status = document.getElementById("graph-status");
    const ver = document.getElementById("graph-version");
    if (status) status.textContent = "Loading Archipelago F2 canonical OKF graph…";
    const params = new URLSearchParams({
      session_id: SID,
      include_quarantined: showQuarantined ? "1" : "0",
      max_nodes: "64",
    });
    if (focus) params.set("focus", focus);
    const [epRes, r] = await Promise.all([
      fetch(`/api/v1/epoch?session_id=${encodeURIComponent(SID)}`, {
        cache: "no-store",
        headers: ephemeralHeaders(),
      }),
      fetch(`/api/v1/graph/okf?${params}`, {
        cache: "no-store",
        headers: ephemeralHeaders(),
      }),
    ]);
    if (!r.ok) {
      if (status) status.textContent = `OKF graph unavailable (HTTP ${r.status}).`;
      return;
    }
    const epochData = epRes.ok ? await epRes.json() : null;
    if (epochData && epochData.state) writeEphemeralState(epochData.state);
    const d = await r.json();
    const allNodes = d.elements.nodes || [];
    const allEdges = d.elements.edges || [];
    lastGraphEdges = allEdges;
    nodeLabelsById = new Map(allNodes.map((n) => [n.data.id, n.data.full_title || n.data.label || n.data.id]));
    populateQuarantinedEdgeSelect(allEdges);

    const anchor = allNodes.find((n) => n.data.is_focus) || allNodes[0];
    if (!anchor) return;
    const anchorId = anchor.data.id;
    const ring1 = allNodes.filter((n) => n.data.node_type === "concept" && n.data.id !== anchorId).slice(0, 10);
    const ring2 = allNodes.filter((n) => n.data.node_type === "resource").slice(0, 12);
    const keepIds = new Set([anchorId, ...ring1.map((n) => n.data.id), ...ring2.map((n) => n.data.id)]);

    const cx = 560;
    const cyPos = 440;
    const positions = new Map([[anchorId, { x: cx, y: cyPos }]]);
    ring1.forEach((n, i) => {
      const a = (i / Math.max(1, ring1.length)) * Math.PI * 2 - Math.PI / 2;
      positions.set(n.data.id, { x: cx + Math.cos(a) * 280, y: cyPos + Math.sin(a) * 230 });
    });
    ring2.forEach((n, i) => {
      const a = (i / Math.max(1, ring2.length)) * Math.PI * 2 - Math.PI / 3;
      positions.set(n.data.id, { x: cx + Math.cos(a) * 490, y: cyPos + Math.sin(a) * 390 });
    });

    const nodeEls = allNodes
      .filter((n) => keepIds.has(n.data.id))
      .map((n) => {
        const pal = colorFor(n.data.domain);
        const bg = n.data.modality === "OPEN_TEXTBOOK" ? "#064E3B" : (n.data.node_type === "resource" ? "#0C4A6E" : pal.bg);
        const border = n.data.modality === "OPEN_TEXTBOOK" ? "#34D399" : (n.data.node_type === "resource" ? "#38BDF8" : pal.border);
        return {
          ...n,
          data: { ...n.data, node_bg: bg, node_border: border },
          position: positions.get(n.data.id),
          classes: n.data.id === anchorId ? "target-node" : "",
        };
      });
    const edgeEls = allEdges.filter((e) => keepIds.has(e.data.source) && keepIds.has(e.data.target));

    if (f2Cy) f2Cy.destroy();
    const container = document.getElementById("graph");
    if (!container || !window.cytoscape) return;
    f2Cy = window.cytoscape({
      container,
      elements: [...nodeEls, ...edgeEls],
      layout: { name: "preset", fit: true, padding: window.innerWidth > 760 ? 44 : 20 },
      minZoom: 0.25,
      maxZoom: 2.5,
      style: [
        { selector: "node", style: { shape: "round-rectangle", "background-color": "data(node_bg)", "border-width": 2.2, "border-color": "data(node_border)", label: "data(label)", color: "#F8FAFC", "font-size": 13, "font-weight": 700, "text-wrap": "wrap", "text-max-width": 152, "text-valign": "center", "text-halign": "center", width: "label", height: "label", padding: "13px", "underlay-color": "data(node_border)", "underlay-opacity": 0.2, "underlay-padding": 6, "underlay-shape": "roundrectangle" } },
        { selector: "node.target-node", style: { "background-color": "#4F46E5", "border-color": "#C4B5FD", "border-width": 3, "font-size": 15, padding: "18px", "underlay-color": "#818CF8", "underlay-padding": 12, "underlay-opacity": 0.48 } },
        { selector: "edge", style: { width: 2, "line-color": "#34D399", "target-arrow-color": "#34D399", "target-arrow-shape": "triangle", "curve-style": "bezier", label: "" } },
        { selector: "edge[qualification_state = 'CONTESTED_ACTIVE']", style: { "line-color": "#FBBF24", "target-arrow-color": "#FBBF24", "line-style": "dashed" } },
        { selector: "edge[qualification_state = 'REVERSIBLY_QUARANTINED']", style: { "line-color": "#F87171", "target-arrow-color": "#F87171", "line-style": "dashed", "line-dash-pattern": [6, 5], width: 2.2 } },
        { selector: "edge[qualification_state = 'RESOURCE_LINK']", style: { "line-color": "rgba(148,163,184,0.34)", width: 1.2, "target-arrow-shape": "none" } },
      ],
    });
    if (window.innerWidth > 760) {
      const panelW = document.querySelector(".graph-panel")?.getBoundingClientRect().width || 360;
      f2Cy.fit(undefined, 54);
      const availW = Math.max(320, container.clientWidth - panelW - 24);
      const scale = Math.min(1, availW / Math.max(1, container.clientWidth));
      f2Cy.zoom(f2Cy.zoom() * scale * 0.96);
      f2Cy.center();
      f2Cy.panBy({ x: -Math.round((panelW + 12) / 2), y: 0 });
    } else {
      f2Cy.fit(undefined, 24);
      f2Cy.panBy({ x: 0, y: -Math.round(window.innerHeight * 0.14) });
    }
    f2Cy.on("tap", "node", (evt) => inspectNode(evt.target.data()));
    f2Cy.on("tap", "edge", (evt) => inspectEdge(evt.target.data()));
    inspectNode(anchor.data);

    const epId = epochData?.corpus_epoch_id ?? d.corpus_epoch_id;
    const isCur = (epochData?.snapshot_mode || epochData?.state?.preset) === "curated_r6";
    const corpusActive = epochData
      ? (epochData.active_relationship_count ?? ((epochData.verified_active_count || 0) + (epochData.contested_active_count || 0)))
      : 105;
    const corpusQuar = epochData?.quarantined_relationship_count ?? 51;
    const sliceTotal = (d.counts.active_relationships || 0) + (d.counts.quarantined_relationships || 0);
    const snapLbl = isCur
      ? (epId > 3 ? `Curated Snapshot (Round-6 Audit) · Session Rev #${epId}` : "Curated Snapshot (Round-6 Audit)")
      : (epId > 3 ? `Session Rev #${epId}` : "Automated Snapshot (Base #3)");
    if (status) {
      status.textContent = `Showing ${edgeEls.length} of ${sliceTotal} links (${d.counts.active_relationships} active, ${d.counts.quarantined_relationships} quarantined) · Corpus: ${corpusActive} active, ${corpusQuar} quarantined`;
    }
    if (ver) ver.textContent = `${snapLbl} · ${isCur ? "CURATOR AUDITED" : "SCREENED"}`;
    const bBase = document.getElementById("f2-graph-snap-base3");
    const bCur = document.getElementById("f2-graph-snap-curated");
    if (bBase && bCur) {
      bBase.className = `flex-1 rounded-lg px-2 py-1.5 text-[11px] font-semibold cursor-pointer border ${!isCur ? "bg-emerald-600/30 border-emerald-400/70 text-emerald-100" : "bg-slate-900/80 border-slate-700 text-slate-300"}`;
      bCur.className = `flex-1 rounded-lg px-2 py-1.5 text-[11px] font-semibold cursor-pointer border ${isCur ? "bg-violet-600/35 border-violet-400/70 text-violet-100" : "bg-slate-900/80 border-slate-700 text-slate-300"}`;
    }
    const legend = document.querySelector('[aria-label="Relationship colors"]');
    if (legend) {
      const contested = epochData?.contested_active_count ?? 1;
      legend.replaceChildren();
      const items = [
        ["#34D399", `${isCur ? "Curator audited" : "Active screened"} (${corpusActive})`],
        ["#FBBF24", `Contested (${contested})`],
        ["#F87171", `Quarantined, all reasons (${corpusQuar})`],
        ["#94A3B8", "Open resource link"],
      ];
      for (const [color, text] of items) {
        const s = el("span", "text-xs text-[#CBD5E1]");
        const dot = el("span", "", "◆ ");
        dot.style.color = color;
        s.append(dot, document.createTextNode(text));
        legend.appendChild(s);
      }
    }
  }

  function injectToggleControl() {
    const panel = document.querySelector(".graph-panel");
    if (!panel || document.getElementById("f2-q-toggle-wrap")) return;
    const topWrap = el("div", "mb-3 space-y-2");
    topWrap.id = "f2-q-toggle-wrap";

    const snapRow = el("div", "flex items-center gap-1.5");
    const snapBase = el("button", "flex-1 rounded-lg px-2 py-1.5 text-[11px] font-semibold cursor-pointer border bg-emerald-600/30 border-emerald-400/70 text-emerald-100", "Base #3 (105)");
    snapBase.type = "button"; snapBase.id = "f2-graph-snap-base3";
    snapBase.title = "Automated Snapshot (Base #3) · SCREENED · 105 active / 51 quarantined";
    snapBase.addEventListener("click", async () => {
      const r = await fetch("/api/v1/snapshot", { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: "base_3", session_id: SID }) });
      if (r.ok) { const res = await r.json(); if (res.state) writeEphemeralState(res.state); await loadF2Graph(currentFocus); }
    });
    const snapCur = el("button", "flex-1 rounded-lg px-2 py-1.5 text-[11px] font-semibold cursor-pointer border bg-slate-900/80 border-slate-700 text-slate-300", "Curated R6 (8)");
    snapCur.type = "button"; snapCur.id = "f2-graph-snap-curated";
    snapCur.title = "Curated Snapshot (Round-6 Audit) · CURATOR AUDITED · 8 active / 148 quarantined";
    snapCur.addEventListener("click", async () => {
      const r = await fetch("/api/v1/snapshot", { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: "curated_r6", session_id: SID }) });
      if (r.ok) { const res = await r.json(); if (res.state) writeEphemeralState(res.state); await loadF2Graph(currentFocus); }
    });
    const snapV2 = el("a", "rounded-lg px-2 py-1.5 text-[11px] font-semibold border bg-indigo-600/25 border-indigo-400/60 text-indigo-100 no-underline text-center whitespace-nowrap", "v2 (13) / BYOS ↗");
    snapV2.id = "f2-graph-snap-v2";
    snapV2.href = "/v2";
    snapV2.title = "Open Bring Your Own Syllabus (/v2) & Curated Snapshot v2 (13 active / 10 quar, Human-Reviewed AI-Assisted Dual Audit)";
    snapRow.append(snapBase, snapCur, snapV2);
    topWrap.appendChild(snapRow);

    const row = el("div", "flex items-center justify-between gap-2");
    const lbl = el("label", "flex items-center gap-2 text-xs text-slate-200 cursor-pointer");
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = showQuarantined;
    cb.className = "accent-rose-500";
    cb.addEventListener("change", () => {
      showQuarantined = cb.checked;
      loadF2Graph(currentFocus);
    });
    lbl.append(cb, el("span", "", "Show quarantined edges — all reasons (red dashed)"));

    const refreshBtn = el("button", "shrink-0 rounded-md border border-violet-300/35 bg-violet-500/15 px-2 py-1 text-[11px] font-semibold text-violet-100 hover:bg-violet-500/30 cursor-pointer", "Refresh");
    refreshBtn.type = "button";
    refreshBtn.id = "f2-graph-refresh-btn";
    refreshBtn.addEventListener("click", () => loadF2Graph(currentFocus));
    row.append(lbl, refreshBtn);

    const selWrap = el("div", "space-y-1");
    const selLabel = el("label", "block text-[11px] font-semibold text-rose-200", "Inspect Quarantined Edge");
    selLabel.setAttribute("for", "f2-quarantined-edge-select");
    const sel = document.createElement("select");
    sel.id = "f2-quarantined-edge-select";
    sel.className = "w-full rounded-lg border border-rose-400/35 bg-slate-900/90 px-2 py-1.5 text-[11px] text-slate-100";
    sel.addEventListener("change", () => {
      const id = sel.value;
      if (!id) return;
      const found = lastGraphEdges.find((e) => e.data && e.data.id === id);
      if (found) {
        inspectEdge(found.data);
        const cyEdge = f2Cy?.getElementById(id);
        if (cyEdge && cyEdge.length) {
          f2Cy.elements().unselect();
          cyEdge.select();
        }
      }
    });
    selWrap.append(selLabel, sel);

    topWrap.append(row, selWrap);
    panel.prepend(topWrap);
  }

  window.addEventListener("load", () => {
    const params = new URLSearchParams(location.search);
    if (params.get("mode") === "f2" || !params.get("target_id")) {
      injectToggleControl();
      const searchForm = document.getElementById("search-form");
      const queryInput = document.getElementById("query");
      if (searchForm && queryInput) {
        searchForm.addEventListener("submit", (ev) => {
          ev.preventDefault();
          ev.stopPropagation();
          loadF2Graph(queryInput.value.trim() || "Transformer");
        }, true);
      }
      setTimeout(() => loadF2Graph(params.get("q") || "Transformer"), 200);
    }
  });
})();
