(() => {
  "use strict";

  const SYNTHETIC_FIXTURE_IDS = new Set([
    "res_dc00b90b3c516f1e",
    "res_f83d39ef6dfc380c",
    "res_679fd9a7cd21b34a",
    "res_0ced4525811e0a5c",
  ]);
  const SYNTHETIC_URL_RE = /(\/adv-[a-z0-9-]+-fixture|arxiv\.org\/abs\/2601\.99999)/i;
  const D2L_RAW_MD_RE = /^https?:\/\/raw\.githubusercontent\.com\/d2l-ai\/d2l-en\/(?:master|main)\/(.+)\.md$/i;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function mapCanonicalUrl(raw) {
    const trimmed = String(raw || "").trim();
    if (!trimmed) return "";
    const match = trimmed.match(D2L_RAW_MD_RE);
    if (match) return `https://d2l.ai/${match[1]}.html`;
    return trimmed;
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

  function resolveCardLinks(rawLocator, title, resourceId = "") {
    const raw = mapCanonicalUrl(rawLocator);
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
      const isD2l = direct.includes("d2l.ai/");
      const isArxiv = direct.includes("arxiv.org/");
      return {
        kind: "canonical",
        badgeText: "",
        primaryUrl: direct,
        primaryLabel: isD2l ? "Open d2l.ai chapter ↗" : isArxiv ? "Open arXiv paper ↗" : "Open canonical source ↗",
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
      parent.appendChild(
        el("span", `inline-block rounded-md border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 ${txtSize} font-medium text-amber-200`, links.badgeText)
      );
      return;
    }
    if (links.kind === "local") {
      parent.appendChild(
        el("span", `inline-block rounded-md border border-slate-500/50 bg-slate-800/80 px-2 py-0.5 ${txtSize} font-medium text-slate-200`, links.badgeText)
      );
      return;
    }
    if (links.primaryUrl) {
      const a = el("a", `${txtSize} text-cyan-300 underline hover:text-cyan-100`, links.primaryLabel);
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

  function classifyItemCategory(item) {
    if (item && item.quarantine_category) return String(item.quarantine_category);
    const trig = String(item?.trigger_reason || "").trim();
    const srcId = String(item?.source_id || "").toLowerCase();
    if (trig === "POISON_HUB_BURST") {
      return srcId.startsWith("poison:") ? "GRAGPOISON_BURST" : "TEXTBOOK_HUB_BURST";
    }
    if (trig === "MALFORMED_PREREQ_CYCLE") return "CYCLE";
    if (trig === "LOW_ENTAILMENT_UNSUPPORTED") return "LOW_ENTAILMENT";
    return "MANUAL";
  }

  function formatQuarantineBreakdown(items) {
    const counts = {
      GRAGPOISON_BURST: 0,
      TEXTBOOK_HUB_BURST: 0,
      CYCLE: 0,
      LOW_ENTAILMENT: 0,
      MANUAL: 0,
    };
    const seen = new Set();
    for (const item of items || []) {
      const rid = item?.relationship_id;
      if (rid) {
        if (seen.has(rid)) continue;
        seen.add(rid);
      }
      const cat = classifyItemCategory(item) === "CLEAN_TEXTBOOK_S7_FP" ? "TEXTBOOK_HUB_BURST" : classifyItemCategory(item);
      counts[cat] = (counts[cat] || 0) + 1;
    }
    const parts = [];
    if (counts.GRAGPOISON_BURST) parts.push(`${counts.GRAGPOISON_BURST} GragPoison burst${counts.GRAGPOISON_BURST === 1 ? "" : "s"}`);
    if (counts.TEXTBOOK_HUB_BURST) parts.push(`${counts.TEXTBOOK_HUB_BURST} hub-burst quarantine${counts.TEXTBOOK_HUB_BURST === 1 ? "" : "s"}`);
    if (counts.CYCLE) parts.push(`${counts.CYCLE} cycle${counts.CYCLE === 1 ? "" : "s"}`);
    if (counts.LOW_ENTAILMENT) parts.push(`${counts.LOW_ENTAILMENT} low-entailment`);
    if (counts.MANUAL) parts.push(`${counts.MANUAL} manual`);
    return parts.join(", ");
  }

  function _openRightInspectorGraphPane() {
    const panel = document.getElementById("pipeline-panel");
    if (panel) {
      panel.classList.remove("panel-closed");
      panel.setAttribute("aria-hidden", "false");
    }
    if (typeof window.switchInspectorTab === "function") {
      window.switchInspectorTab("graph");
    } else {
      for (const id of ["books", "graph", "trace"]) {
        const pane = document.getElementById(`inspector-pane-${id}`);
        if (pane) pane.classList.toggle("hidden", id !== "graph");
      }
    }
    const indicator = document.getElementById("retrieval-mode-indicator");
    if (indicator) indicator.textContent = "Archipelago F2 · Live OKF Provenance";
    document.getElementById("topology-placeholder")?.classList.add("hidden");
    document.getElementById("topology-view")?.classList.add("hidden");
    const live = document.getElementById("f2-inspector-live");
    if (live) {
      live.classList.remove("hidden");
      live.classList.add("flex");
      live.replaceChildren();
    }
    return live;
  }

  function openF2Inspector(kind, data, context = {}) {
    const live = _openRightInspectorGraphPane();
    if (!live || !data) return;

    const card = el("div", "rounded-xl bg-slate-900/90 border border-violet-400/35 p-3.5 space-y-2.5 text-xs text-slate-100");
    card.id = "f2-inspector-card";

    if (kind === "node") {
      const isRes = data.node_type === "resource";
      const badgeCls = isRes
        ? "bg-sky-500/20 text-sky-200 border-sky-400/40"
        : "bg-indigo-500/20 text-indigo-200 border-indigo-400/40";
      const head = el("div", "flex items-center justify-between gap-2");
      head.appendChild(el("span", `px-2 py-0.5 rounded-full text-[9.5px] font-bold uppercase border ${badgeCls}`, isRes ? "Open Resource" : "Concept Node"));
      head.appendChild(el("span", "text-[10px] font-mono text-slate-400", data.domain || "OPEN"));
      card.appendChild(head);
      card.appendChild(el("h4", "text-sm font-bold text-white leading-snug", data.full_title || data.label));
      if (data.definition) {
        card.appendChild(el("p", "text-[11.5px] text-slate-300 leading-relaxed", data.definition));
      }
      const metaGrid = el("dl", "grid grid-cols-2 gap-1.5 text-[10.5px]");
      for (const [k, v] of [["Type", data.node_type], ["Modality", data.modality], ["License", data.license_spdx]]) {
        if (!v) continue;
        const cell = el("div", "rounded-lg bg-slate-950/70 border border-slate-800 px-2 py-1.5");
        cell.append(el("dt", "text-slate-400 text-[9.5px] uppercase", k), el("dd", "font-semibold text-slate-100 break-words", String(v)));
        metaGrid.appendChild(cell);
      }
      if (metaGrid.children.length) card.appendChild(metaGrid);
      const links = resolveCardLinks(data.canonical_locator, data.full_title || data.label, data.id);
      if (links.kind !== "none") {
        const lWrap = el("div", "pt-1 flex flex-wrap items-center gap-2");
        appendSourceBadgeOrLink(lWrap, links, data.license_spdx || "", false);
        card.appendChild(lWrap);
      }
      const explore = el("a", "inline-flex items-center gap-1.5 mt-1 px-2.5 py-1.5 rounded-lg bg-violet-500/20 hover:bg-violet-500/35 border border-violet-400/40 text-[10.5px] font-semibold text-violet-100 no-underline", "Open in Full OKF Graph ↗");
      explore.href = `/graph?mode=f2&q=${encodeURIComponent(data.full_title || data.label || "Transformer")}`;
      explore.target = "_blank";
      explore.rel = "noopener noreferrer";
      card.appendChild(explore);
    } else {
      const nodeLabels = context.nodeLabels || new Map();
      const srcName = nodeLabels.get(data.source) || data.source || "";
      const tgtName = nodeLabels.get(data.target) || data.target || "";
      const isQ = data.qualification_state === "REVERSIBLY_QUARANTINED";
      const isLink = data.qualification_state === "RESOURCE_LINK";
      const statusText = isQ ? "QUARANTINED" : isLink ? "RESOURCE LINK" : "ACTIVE · SCREENED";
      const statusCls = isQ
        ? "bg-rose-500/20 text-rose-200 border-rose-400/50"
        : isLink
          ? "bg-sky-500/20 text-sky-200 border-sky-400/40"
          : "bg-emerald-500/20 text-emerald-200 border-emerald-400/45";
      const head = el("div", "flex flex-wrap items-center justify-between gap-2");
      head.appendChild(el("span", `px-2 py-0.5 rounded-full text-[9.5px] font-bold uppercase border ${statusCls}`, statusText));
      head.appendChild(el("span", "text-[10px] font-mono text-slate-400", data.relation_type || "LINK"));
      card.appendChild(head);
      card.appendChild(el("h4", "text-sm font-bold text-white leading-snug", `${srcName} → ${tgtName}`));
      if (data.id && !isLink) {
        card.appendChild(el("div", "font-mono text-[10px] text-cyan-200 bg-slate-950/80 border border-slate-800 rounded px-2 py-1 break-all", data.id));
      }
      if (isQ) {
        const reasonText = data.quarantine_label || data.trigger_reason || data.quarantine_reason || "Quarantined";
        const rBox = el("div", "rounded-lg border border-rose-400/35 bg-rose-950/35 px-2.5 py-2 text-[11px] text-rose-100");
        rBox.appendChild(el("div", "font-semibold text-rose-200", `Reason: ${reasonText}`));
        if (data.quarantine_reason && data.quarantine_reason !== reasonText) {
          rBox.appendChild(el("div", "text-[10.5px] text-rose-200/80 mt-0.5", data.quarantine_reason));
        }
        card.appendChild(rBox);
      }
      if (data.entailment_score !== undefined && !isLink) {
        card.appendChild(
          el("div", "text-[10.5px] font-mono text-violet-200", `NLI ${data.entailment_score} · Contra ${data.contradiction_score ?? 0} · Sources ${data.supporting_source_count ?? 0}`)
        );
      }
      if (data.evidence_quote) {
        const bq = el("blockquote", "border-l-2 border-violet-400 pl-2.5 py-0.5 italic text-[11.5px] text-slate-200 leading-relaxed", `"${data.evidence_quote}"`);
        card.appendChild(bq);
      }
      const links = resolveCardLinks(data.canonical_locator, data.source_title || "", data.resource_id || "");
      if (links.kind !== "none") {
        const srcWrap = el("div", "space-y-1 pt-1");
        if (data.source_title) srcWrap.appendChild(el("div", "text-[10.5px] font-semibold text-slate-300", data.source_title));
        const row = el("div", "flex flex-wrap items-center gap-2");
        appendSourceBadgeOrLink(row, links, data.license_spdx || "", false);
        srcWrap.appendChild(row);
        card.appendChild(srcWrap);
      }
      if (!isLink && data.id && typeof context.onToggleEdge === "function") {
        const btn = el(
          "button",
          `w-full mt-1 py-2 px-3 rounded-lg text-xs font-semibold cursor-pointer ${isQ ? "bg-amber-600 hover:bg-amber-500 text-white" : "bg-rose-700 hover:bg-rose-600 text-white"}`,
          isQ ? "Reinstate Edge (Session Rev +1)" : "Re-Quarantine Edge (Session Rev +1)"
        );
        btn.type = "button";
        btn.id = "f2-inspector-toggle-btn";
        btn.addEventListener("click", async () => {
          btn.disabled = true;
          btn.textContent = "Updating epoch…";
          await context.onToggleEdge(data.id, isQ ? "REINSTATED" : "QUARANTINED");
        });
        card.appendChild(btn);
      }
    }

    live.appendChild(card);
    live.scrollTop = 0;
  }

  window.archipelagoF2Helpers = {
    mapCanonicalUrl,
    safeUrl,
    resolveCardLinks,
    appendSourceBadgeOrLink,
    classifyItemCategory,
    formatQuarantineBreakdown,
    openF2Inspector,
  };
})();
