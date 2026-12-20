(() => {
  "use strict";

  const SESSION_KEY = "archipelago_f2_demo_sid_v1";
  const TRANSFORMER_Q = "What are the prerequisites for Transformer Architecture and relevant textbooks?";
  const CRISPR_Q = "CRISPR Cas9 prime editing pegRNA design protocols in eukaryotic hepatocytes";
  const DEMO_LEAK_REL_ID = "rel_e1f426a3f6f034b2";

  function getSessionId() {
    let sid = sessionStorage.getItem(SESSION_KEY);
    if (!sid || !/^[A-Za-z0-9_-]{4,64}$/.test(sid)) {
      sid = "rev_" + (window.crypto?.randomUUID ? crypto.randomUUID().replaceAll("-", "").slice(0, 12) : Date.now().toString(36));
      sessionStorage.setItem(SESSION_KEY, sid);
    }
    return sid;
  }

  const SID = getSessionId();
  let cy = null;
  let lastQueryData = null;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function safeUrl(raw) {
    if (!raw) return "";
    try {
      const parsed = new URL(String(raw));
      return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.href : "";
    } catch {
      return "";
    }
  }

  function setStatus(msg) {
    const node = document.getElementById("status-line");
    if (node) node.textContent = msg;
  }

  async function refreshEpoch() {
    const r = await fetch(`/api/v1/epoch?session_id=${encodeURIComponent(SID)}`, { cache: "no-store" });
    if (!r.ok) {
      setStatus(`Failed to load CorpusEpoch (HTTP ${r.status}).`);
      return null;
    }
    const d = await r.json();
    const badge = document.getElementById("epoch-badge");
    badge.textContent = `CorpusEpoch #${d.corpus_epoch_id} | ${d.source_count} sources | ${d.verified_active_count} ver + ${d.contested_active_count} con | ${d.quarantined_relationship_count} quar`;
    return d;
  }

  function renderAuditDrawer(items) {
    const pill = document.getElementById("audit-count-pill");
    const box = document.getElementById("audit-items");
    const breakdown = document.getElementById("audit-breakdown");
    box.replaceChildren();
    breakdown.replaceChildren();
    const list = Array.isArray(items) ? items : [];
    pill.textContent = `${list.length} hidden`;

    const counts = {};
    for (const item of list) {
      const reason = item.trigger_reason || "QUARANTINED";
      counts[reason] = (counts[reason] || 0) + 1;
    }
    for (const [k, v] of Object.entries(counts).sort((a, b) => b[1] - a[1])) {
      const chip = el("div", "px-2 py-1 rounded bg-slate-900 border border-slate-700/80 flex justify-between gap-1");
      chip.appendChild(el("span", "truncate text-slate-300", k.replaceAll("_", " ")));
      chip.appendChild(el("span", "font-mono text-rose-300 font-bold", String(v)));
      breakdown.appendChild(chip);
    }

    if (!list.length) {
      box.appendChild(el("p", "text-slate-500", "No quarantined edges tied to this query."));
      return;
    }
    for (const item of list) {
      const card = el("div", "rounded-lg border border-slate-800 bg-slate-900/90 p-2.5 space-y-1.5");
      const title = el("div", "font-semibold text-slate-100", `${item.head} → ${item.tail}`);
      const meta = el("div", "text-[11px] font-mono text-slate-400", `${item.relation_type} · ${item.trigger_reason || "QUARANTINED"} · NLI ${Number(item.entailment_score || 0).toFixed(2)}`);
      const row = el("div", "flex items-center justify-between gap-2");
      row.appendChild(el("span", "text-[10px] font-mono text-slate-500 truncate", item.relationship_id));
      const isQ = item.qualification_state === "REVERSIBLY_QUARANTINED";
      const btn = el(
        "button",
        `px-2 py-0.5 rounded text-[11px] font-semibold cursor-pointer ${isQ ? "bg-amber-600/80 hover:bg-amber-500 text-white" : "bg-rose-700/80 hover:bg-rose-600 text-white"}`,
        isQ ? "Reinstate" : "Quarantine"
      );
      btn.type = "button";
      btn.addEventListener("click", () => toggleQuarantine(item.relationship_id, isQ ? "REINSTATED" : "QUARANTINED"));
      row.appendChild(btn);
      card.append(title, meta, row);
      box.appendChild(card);
    }
  }

  function renderQueryResult(d) {
    lastQueryData = d;
    const meta = document.getElementById("result-meta");
    const summary = document.getElementById("result-summary");
    const riskStrip = document.getElementById("risk-strip");
    const prereqRow = document.getElementById("prereq-row");
    const prereqChips = document.getElementById("prereq-chips");
    const list = document.getElementById("resource-list");

    meta.replaceChildren();
    const badge = el("span", `badge badge-${d.ui_badge || "VERIFIED"}`, d.ui_badge || "VERIFIED");
    meta.appendChild(badge);
    meta.appendChild(el("span", "ml-2 text-slate-400", `Epoch #${d.corpus_epoch_id} · ${Number(d.latency_ms || 0).toFixed(1)} ms · ${d.ablation_profile_id}`));

    summary.replaceChildren();
    const cov = d.coverage || {};
    const suf = d.sufficiency || {};
    const disc = d.provenance_disclosure || {};
    summary.appendChild(
      el(
        "p",
        "text-slate-200",
        `Coverage: ${cov.coverage_class || "N/A"} (${cov.inventory_resource_count || 0} resources) · Sufficiency: ${suf.verdict || "N/A"} (p=${Number(suf.p_sufficient || 0).toFixed(4)}) · Tier: ${disc.tier || "TIER_0"}`
      )
    );
    if (suf.reason) {
      summary.appendChild(el("p", "text-xs text-slate-400 mt-1", suf.reason));
    }

    // Tier-1 Risk Strip
    riskStrip.replaceChildren();
    const qa = d.query_analysis || {};
    const gn = d.graph_navigation || {};
    const notes = [];
    if (qa.homonym_ambiguous || (Array.isArray(qa.domains_hit) && qa.domains_hit.length > 1)) {
      notes.push(`Homonym / multi-domain split detected across: ${(qa.domains_hit || []).join(" + ")}`);
    }
    if (d.ui_badge === "CORPUS_GAP_OR_INSUFFICIENT") {
      notes.push("OOD / insufficient evidence gate (G2) triggered abstention to prevent hallucination.");
    }
    if (gn.poison_edge_leaked) {
      notes.push("WARNING: Quarantine ablation (ABL-06) exposed a previously quarantined poison/cycle edge!");
    }
    if ((gn.quarantined_audit_items || []).length > 0) {
      notes.push(`${gn.quarantined_audit_items.length} quarantined edges excluded from active traversal (inspect in Tier-2 drawer).`);
    }
    if (disc.tier === "TIER_1_RISK_STRIP" || notes.length > 0) {
      riskStrip.classList.remove("hidden");
      riskStrip.appendChild(el("div", "font-bold text-amber-300", "Tier-1 Risk Strip (Gate G4)"));
      for (const n of notes) riskStrip.appendChild(el("div", "", `• ${n}`));
    } else {
      riskStrip.classList.add("hidden");
    }

    // Prerequisites chips
    prereqChips.replaceChildren();
    const prereqs = Array.isArray(gn.prerequisites) ? gn.prerequisites : [];
    if (prereqs.length) {
      prereqRow.classList.remove("hidden");
      for (const p of prereqs) {
        const label = typeof p === "string" ? p : `${p.head || p.name || p.concept_id || ""}`;
        prereqChips.appendChild(el("span", "px-2.5 py-1 rounded-full text-xs bg-indigo-500/20 text-indigo-200 border border-indigo-400/30", label));
      }
    } else {
      prereqRow.classList.add("hidden");
    }

    // Resources cards
    list.replaceChildren();
    const results = Array.isArray(d.results) ? d.results : [];
    if (!results.length) {
      list.appendChild(el("p", "text-xs text-slate-500", "No active passages returned (abstained safely)."));
    } else {
      for (const r of results.slice(0, 8)) {
        const card = el("div", "rounded-xl border border-slate-800 bg-slate-900/80 p-3 space-y-1");
        const top = el("div", "flex flex-wrap items-center justify-between gap-2");
        top.appendChild(el("span", "text-xs font-semibold text-white", r.title || r.unit_id));
        top.appendChild(el("span", "text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-sky-300", `${r.modality || "SOURCE"} · p.${r.page_num || 1} · score ${Number(r.score || r.fused_score || 0).toFixed(2)}`));
        card.appendChild(top);
        card.appendChild(el("p", "text-xs text-slate-300 line-clamp-3", String(r.text || "").slice(0, 260)));
        const href = safeUrl(r.canonical_locator);
        if (href) {
          const link = el("a", "text-[11px] text-sky-300 hover:text-sky-200 underline inline-block", "Open canonical source ↗");
          link.href = href;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          card.appendChild(link);
        }
        list.appendChild(card);
      }
    }

    renderAuditDrawer(gn.quarantined_audit_items || []);
  }

  async function runQuery(override = {}) {
    const qInput = document.getElementById("q-input");
    const armSel = document.getElementById("arm-select");
    const ablSel = document.getElementById("ablation-select");
    if (override.query !== undefined) qInput.value = override.query;
    if (override.ui_arm !== undefined) armSel.value = override.ui_arm;
    if (override.ablation !== undefined) ablSel.value = override.ablation;

    setStatus("Running Archipelago F2 query…");
    const payload = {
      query: qInput.value.trim(),
      ui_arm: armSel.value,
      architecture_mode: armSel.value === "HYBRID_RRF_UI" ? "Hybrid_RRF_Rerank" : "R-B+G1..G4",
      ablation_profile_id: ablSel.value,
      top_k: 10,
      session_id: SID,
    };
    const r = await fetch("/api/v1/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!r.ok) {
      setStatus(`Error: ${d.detail || d.error || r.status}`);
      return;
    }
    renderQueryResult(d);
    await refreshEpoch();
    setStatus(`Done (${d.ui_badge}, CorpusEpoch #${d.corpus_epoch_id}, ${Number(d.latency_ms || 0).toFixed(1)} ms).`);
  }

  async function toggleQuarantine(relationshipId, action) {
    setStatus(`Applying ${action} on ${relationshipId}…`);
    const r = await fetch("/api/v1/quarantine", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        relationship_id: relationshipId,
        action,
        actor: "sigir_reviewer_demo",
        reason: `Zero-login interactive ${action} toggle`,
        session_id: SID,
      }),
    });
    const d = await r.json();
    if (!r.ok) {
      setStatus(`Toggle failed: ${d.detail || r.status}`);
      return;
    }
    await refreshEpoch();
    setStatus(`Atomic swap complete: ${relationshipId} -> ${d.new_qualification_state} (CorpusEpoch #${d.new_corpus_epoch_id}).`);
    await runQuery();
    await loadOkfGraph();
  }

  function showInspector(kind, data) {
    const box = document.getElementById("inspector");
    box.replaceChildren();
    box.appendChild(el("h3", "text-xs font-bold uppercase tracking-wider text-indigo-300", `${kind} Provenance`));
    if (kind === "Node") {
      box.appendChild(el("div", "text-sm font-semibold text-white", data.full_title || data.label));
      box.appendChild(el("div", "text-[11px] font-mono text-slate-400", `${data.node_type} · ${data.modality || data.domain || ""}`));
      if (data.definition) box.appendChild(el("p", "text-slate-300 leading-relaxed", data.definition));
      if (data.license_spdx) box.appendChild(el("div", "text-[11px] text-emerald-300", `License: ${data.license_spdx}`));
      const href = safeUrl(data.canonical_locator);
      if (href) {
        const a = el("a", "text-sky-300 underline break-all block", href);
        a.href = href;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        box.appendChild(a);
      }
      return;
    }
    // Edge provenance
    box.appendChild(el("div", "text-sm font-semibold text-white", data.relation_type || "RELATION"));
    box.appendChild(el("div", `badge badge-${data.qualification_state === "RESOURCE_LINK" ? "VERIFIED" : data.qualification_state}`, data.qualification_state));
    if (data.entailment_score !== undefined) {
      box.appendChild(el("div", "text-[11px] font-mono text-slate-300", `Entailment: ${data.entailment_score} · Contradiction: ${data.contradiction_score} · Sources: ${data.supporting_source_count}`));
    }
    if (data.quarantine_reason) {
      box.appendChild(el("div", "rounded bg-rose-500/15 border border-rose-400/30 p-2 text-[11px] text-rose-200", `Quarantine trigger: ${data.quarantine_reason}`));
    }
    if (data.evidence_quote) {
      box.appendChild(el("blockquote", "border-l-2 border-indigo-400 pl-2 text-slate-300 italic", `"${data.evidence_quote}"`));
    }
    if (data.source_title) {
      box.appendChild(el("div", "text-[11px] text-slate-400", `Source: ${data.source_title} (p.${data.page_num || 1}, ${data.license_spdx || "OPEN"})`));
    }
    const href = safeUrl(data.canonical_locator);
    if (href) {
      const a = el("a", "text-sky-300 underline break-all block", "Open source ↗");
      a.href = href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      box.appendChild(a);
    }
    if (data.qualification_state !== "RESOURCE_LINK" && data.id) {
      const isQ = data.qualification_state === "REVERSIBLY_QUARANTINED";
      const btn = el(
        "button",
        `w-full mt-2 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${isQ ? "bg-amber-600 hover:bg-amber-500 text-white" : "bg-rose-700 hover:bg-rose-600 text-white"}`,
        isQ ? "Reinstate This Edge" : "Quarantine This Edge"
      );
      btn.type = "button";
      btn.addEventListener("click", () => toggleQuarantine(data.id, isQ ? "REINSTATED" : "QUARANTINED"));
      box.appendChild(btn);
    }
  }

  async function loadOkfGraph(showAll = false) {
    const focus = showAll ? "" : document.getElementById("graph-focus").value.trim();
    const domain = document.getElementById("graph-domain").value;
    const includeQ = document.getElementById("graph-show-q").checked ? "1" : "0";
    const params = new URLSearchParams({ session_id: SID, include_quarantined: includeQ, max_nodes: "120" });
    if (focus) params.set("focus", focus);
    if (domain) params.set("domain", domain);

    const r = await fetch(`/api/v1/graph/okf?${params.toString()}`, { cache: "no-store" });
    if (!r.ok) {
      setStatus(`Failed to load OKF graph (HTTP ${r.status}).`);
      return;
    }
    const d = await r.json();
    const domSel = document.getElementById("graph-domain");
    if (domSel.options.length <= 1 && d.counts && Array.isArray(d.counts.domains)) {
      for (const dom of d.counts.domains) {
        const opt = el("option", "", dom);
        opt.value = dom;
        domSel.appendChild(opt);
      }
    }
    document.getElementById("graph-counts").textContent = `${d.counts.nodes} nodes · ${d.counts.active_relationships} active · ${d.counts.quarantined_relationships} quarantined`;

    const container = document.getElementById("okf-graph");
    if (cy) cy.destroy();
    cy = cytoscape({
      container,
      elements: [...d.elements.nodes, ...d.elements.edges],
      style: [
        { selector: "node[node_type = 'concept']", style: { "background-color": "#6366f1", "label": "data(label)", "color": "#f8fafc", "font-size": 11, "text-outline-width": 2, "text-outline-color": "#0f172a", "width": 30, "height": 30 } },
        { selector: "node[?is_focus]", style: { "background-color": "#a855f7", "border-width": 3, "border-color": "#fde047", "width": 40, "height": 40 } },
        { selector: "node[node_type = 'resource']", style: { "shape": "round-rectangle", "background-color": "#0ea5e9", "label": "data(label)", "color": "#e2e8f0", "font-size": 9, "text-max-width": 110, "text-wrap": "ellipsis", "width": 20, "height": 14 } },
        { selector: "node[modality = 'OPEN_TEXTBOOK']", style: { "background-color": "#10b981" } },
        { selector: "edge[qualification_state = 'VERIFIED_ACTIVE']", style: { "line-color": "#34d399", "target-arrow-color": "#34d399", "target-arrow-shape": "triangle", "width": 2.2, "curve-style": "bezier" } },
        { selector: "edge[qualification_state = 'CONTESTED_ACTIVE']", style: { "line-color": "#fbbf24", "target-arrow-color": "#fbbf24", "target-arrow-shape": "triangle", "line-style": "dashed", "width": 2.2, "curve-style": "bezier" } },
        { selector: "edge[qualification_state = 'REVERSIBLY_QUARANTINED']", style: { "line-color": "#f87171", "target-arrow-color": "#f87171", "target-arrow-shape": "tee", "line-style": "dotted", "width": 2, "curve-style": "bezier" } },
        { selector: "edge[qualification_state = 'RESOURCE_LINK']", style: { "line-color": "rgba(148,163,184,0.35)", "width": 1.1, "curve-style": "bezier" } },
      ],
      layout: { name: "cose", animate: false, padding: 28, nodeRepulsion: 9000 },
    });
    cy.on("tap", "node", (evt) => showInspector("Node", evt.target.data()));
    cy.on("tap", "edge", (evt) => showInspector("Edge", evt.target.data()));
  }

  document.getElementById("query-form").addEventListener("submit", (e) => {
    e.preventDefault();
    runQuery();
  });

  document.getElementById("btn-reset").addEventListener("click", async () => {
    setStatus("Resetting session back to canonical Epoch #3…");
    await fetch("/api/v1/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: SID }),
    });
    await refreshEpoch();
    await runQuery({ query: TRANSFORMER_Q, ui_arm: "ARCHIPELAGO_F2", ablation: "FULL_F2" });
    await loadOkfGraph();
    setStatus("Session reset to canonical CorpusEpoch #3.");
  });

  document.getElementById("btn-load-graph").addEventListener("click", () => loadOkfGraph(false));
  document.getElementById("btn-full-graph").addEventListener("click", () => loadOkfGraph(true));
  document.getElementById("graph-show-q").addEventListener("change", () => loadOkfGraph(false));

  for (const btn of document.querySelectorAll(".preset-btn")) {
    btn.addEventListener("click", async () => {
      const p = btn.dataset.preset;
      if (p === "transformer") {
        await runQuery({ query: TRANSFORMER_Q, ui_arm: "ARCHIPELAGO_F2", ablation: "FULL_F2" });
        document.getElementById("graph-focus").value = "Transformer";
        await loadOkfGraph(false);
      } else if (p === "homonym") {
        await runQuery({ query: "index", ui_arm: "ARCHIPELAGO_F2", ablation: "FULL_F2" });
      } else if (p === "ood") {
        await runQuery({ query: CRISPR_Q, ui_arm: "ARCHIPELAGO_F2", ablation: "FULL_F2" });
      } else if (p === "no_s7") {
        await runQuery({ query: TRANSFORMER_Q, ui_arm: "ARCHIPELAGO_F2", ablation: "ABL-06_NO_QUARANTINE" });
        setStatus(`Showing ABL-06 (quarantine off). You can also toggle ${DEMO_LEAK_REL_ID} directly in the Tier-2 drawer.`);
      } else if (p === "audit_drawer") {
        await runQuery({ query: TRANSFORMER_Q, ui_arm: "ARCHIPELAGO_F2", ablation: "FULL_F2" });
        document.getElementById("audit-items").scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    });
  }

  // Initial load
  (async () => {
    await refreshEpoch();
    await runQuery({ query: TRANSFORMER_Q, ui_arm: "ARCHIPELAGO_F2", ablation: "FULL_F2" });
    await loadOkfGraph(false);
  })();
})();
