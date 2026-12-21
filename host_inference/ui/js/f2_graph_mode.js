(() => {
  "use strict";

  const SESSION_KEY = "archipelago_f2_chat_sid_v1";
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

  function safeUrl(raw) {
    if (!raw) return "";
    try {
      const u = new URL(String(raw));
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : "";
    } catch {
      return "";
    }
  }

  let f2Cy = null;
  let showQuarantined = true;
  let currentFocus = "Transformer";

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
      const href = safeUrl(d.canonical_locator);
      if (href) {
        const a = el("a", "inline-block underline text-violet-200 hover:text-white break-all", "Open canonical source ↗");
        a.href = href;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        sources.appendChild(a);
      }
    }
  }

  function inspectEdge(d) {
    const edgeBox = document.getElementById("edge-details");
    if (!edgeBox) return;
    edgeBox.hidden = false;
    edgeBox.replaceChildren();
    edgeBox.appendChild(el("div", "font-bold text-white", `${d.relation_type} · ${d.qualification_state}`));
    if (d.entailment_score !== undefined) {
      edgeBox.appendChild(el("div", "mt-1 text-[11px] font-mono text-violet-200", `Entailment ${d.entailment_score} · Contra ${d.contradiction_score} · Sources ${d.supporting_source_count}`));
    }
    if (d.quarantine_reason) {
      edgeBox.appendChild(el("div", "mt-1 text-[11px] text-rose-200", `Trigger: ${d.quarantine_reason}`));
    }
    if (d.evidence_quote) {
      edgeBox.appendChild(el("blockquote", "mt-1.5 border-l-2 border-violet-300 pl-2 italic text-slate-200", `"${d.evidence_quote}"`));
    }
    const href = safeUrl(d.canonical_locator);
    if (href) {
      const a = el("a", "mt-1.5 inline-block underline text-cyan-200 break-all", d.source_title || "Open source ↗");
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      edgeBox.appendChild(a);
    }
    if (d.qualification_state !== "RESOURCE_LINK" && d.id) {
      const isQ = d.qualification_state === "REVERSIBLY_QUARANTINED";
      const btn = el("button", `mt-2 w-full py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${isQ ? "bg-amber-600 text-white" : "bg-rose-700 text-white"}`, isQ ? "Reinstate Edge (Epoch → +1)" : "Quarantine Edge (Epoch → +1)");
      btn.type = "button";
      btn.addEventListener("click", async () => {
        const r = await fetch("/api/v1/quarantine", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            relationship_id: d.id,
            action: isQ ? "REINSTATED" : "QUARANTINED",
            actor: "sigir_graph_explorer",
            reason: "Interactive OKF graph toggle",
            session_id: SID,
          }),
        });
        if (r.ok) await loadF2Graph(currentFocus);
      });
      edgeBox.appendChild(btn);
    }
    edgeBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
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
    const r = await fetch(`/api/v1/graph/okf?${params}`, { cache: "no-store" });
    if (!r.ok) {
      if (status) status.textContent = `OKF graph unavailable (HTTP ${r.status}).`;
      return;
    }
    const d = await r.json();
    const allNodes = d.elements.nodes || [];
    const allEdges = d.elements.edges || [];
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
    if (status) status.textContent = `F2 OKF · ${nodeEls.length} radial nodes · ${edgeEls.length} shown links (slice: ${d.counts.active_relationships} active · ${d.counts.quarantined_relationships} quarantined)`;
    if (ver) ver.textContent = `Archipelago F2 Canonical · Corpus Epoch #${d.corpus_epoch_id} · Prataykarali/Archipelago_docs`;
  }

  function injectToggleControl() {
    const panel = document.querySelector(".graph-panel");
    if (!panel || document.getElementById("f2-q-toggle-wrap")) return;
    const wrap = el("label", "mb-3 flex items-center gap-2 text-xs text-slate-200 cursor-pointer");
    wrap.id = "f2-q-toggle-wrap";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = showQuarantined;
    cb.className = "accent-rose-500";
    cb.addEventListener("change", () => {
      showQuarantined = cb.checked;
      loadF2Graph(currentFocus);
    });
    wrap.append(cb, el("span", "", "Show quarantined F2 edges (red dotted)"));
    panel.prepend(wrap);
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
