"use strict";

(() => {
  const METRIC_GLOSSARY = {
    h_index: "Largest h where at least h publications each have at least h citations (single provider).",
    i10_index: "Count of publications with >= 10 citations (single provider).",
    i20_index: "Count of publications with >= 20 citations (deterministic inventory calculation).",
    i100_index: "Count of publications with >= 100 citations (deterministic inventory calculation).",
    g_index: "Largest g where the top g publications together accumulate >= g^2 citations.",
    m_quotient: "h-index divided by inclusive research career duration in years.",
    e_index: "Square root of excess citations inside the h-core above h^2.",
    mean_citations: "Total citations divided by publication count from the same provider.",
    median_citations: "Median citation count across the author's retrieved publication inventory.",
    max_citations: "Highest single-paper citation count in the author's retrieved inventory.",
    citations_per_year: "Total citations divided by inclusive years since publication.",
    citation_velocity: "Mean annual citations over the documented recent 3-year window.",
    citation_acceleration: "Change in annual citation rate between recent 2-year and prior 2-year windows.",
    fwci: "OpenAlex Field-Weighted Citation Impact relative to field and publication year.",
    field_normalized_percentile: "OpenAlex field-normalized citation percentile within domain/year.",
    influential_citations: "Semantic Scholar count of citations with high methodological influence.",
    openalex_2yr_mean_citedness: "OpenAlex 2-year mean citedness; strictly NOT Clarivate Journal Impact Factor.",
    official_jif: "Clarivate Journal Citation Reports Impact Factor (requires authorized license).",
    five_year_jif: "Clarivate 5-year Journal Impact Factor (requires authorized license).",
    citescore: "Scopus CiteScore metric (requires authorized Scopus license).",
    sjr: "SCImago Journal Rank indicator (kept separate from JCR metrics).",
    snip: "Scopus Source Normalized Impact per Paper (requires authorized license).",
    core_rank: "CORE Computing Research conference ranking classification.",
  };

  const STATUS_CLASSES = {
    VERIFIED: "status-verified",
    DERIVED: "status-derived",
    PARTIAL_COVERAGE: "status-partial",
    ENRICHMENT_PENDING: "status-pending",
    NOT_REPORTED: "status-missing",
    NOT_APPLICABLE: "status-missing",
    SOURCE_UNAVAILABLE: "status-warn",
    PROVIDER_UNSUPPORTED: "status-missing",
    LICENSE_RESTRICTED: "status-restricted",
    RATE_LIMITED: "status-warn",
    FETCH_FAILED: "status-error",
    IDENTITY_AMBIGUOUS: "status-warn",
    CONFLICTING_SOURCES: "status-warn",
    AVAILABLE: "status-verified",
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function safeHttps(url) {
    if (typeof url !== "string" || !url.trim()) return null;
    try {
      const parsed = new URL(url.trim());
      return parsed.protocol === "https:" ? parsed.href : null;
    } catch (_) {
      return null;
    }
  }

  function formatValue(value) {
    if (value === null || value === undefined || value === "") return null;
    if (typeof value === "boolean") return value ? "Yes" : "No";
    if (typeof value === "number") {
      if (!Number.isFinite(value)) return null;
      return Number.isInteger(value) ? String(value) : value.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
    }
    if (Array.isArray(value)) return value.length ? value.join(", ") : null;
    return String(value);
  }

  function renderStatusBadge(status) {
    const code = String(status || "NOT_REPORTED").toUpperCase();
    const badge = el("span", `status-badge ${STATUS_CLASSES[code] || "status-missing"}`, code.replaceAll("_", " "));
    badge.dataset.fieldStatus = code;
    return badge;
  }

  function renderMetricTile(label, value, opts = {}) {
    const tile = el("div", "metric-tile");
    const dt = el("dt", "");
    dt.append(document.createTextNode(label));
    if (opts.metricKey && METRIC_GLOSSARY[opts.metricKey]) {
      const tip = el("abbr", "metric-help", "?");
      tip.title = METRIC_GLOSSARY[opts.metricKey];
      tip.setAttribute("aria-label", METRIC_GLOSSARY[opts.metricKey]);
      dt.append(" ", tip);
    }
    const dd = el("dd", "");
    const formatted = formatValue(value);
    const status = opts.status || (formatted !== null ? "VERIFIED" : "NOT_REPORTED");
    if (formatted !== null) {
      const href = safeHttps(value);
      if (href) {
        const a = el("a", "", formatted.length > 54 ? `${formatted.slice(0, 51)}… ↗` : `${formatted} ↗`);
        a.href = href;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        dd.append(a);
      } else {
        dd.append(el("strong", "metric-value", formatted));
      }
      if (opts.status && opts.status !== "VERIFIED") dd.append(" ", renderStatusBadge(opts.status));
    } else {
      dd.append(renderStatusBadge(status));
    }
    const metaParts = [opts.provider, opts.date ? String(opts.date).slice(0, 10) : null, opts.note].filter(Boolean);
    if (metaParts.length) dd.append(el("small", "metric-prov", metaParts.join(" · ")));
    tile.append(dt, dd);
    return tile;
  }

  function buildGrid(items) {
    const dl = el("dl", "metrics-detail-grid");
    for (const [label, value, opts] of items) dl.append(renderMetricTile(label, value, opts || {}));
    return dl;
  }

  function makeExpandable(summaryText, bodyBuilder, openByDefault = false) {
    const details = el("details", "paper-expand-panel");
    if (openByDefault) details.open = true;
    const summary = el("summary", "", summaryText);
    details.append(summary, bodyBuilder());
    return details;
  }

  function _citationSection(paper, retDate) {
    const wrap = el("div", "panel-section-body");
    const obsList = Array.isArray(paper.citation_observations) ? paper.citation_observations : [];
    const cm = paper.citation_metrics || {};
    const fs = paper.field_statuses || {};
    const prov = cm.provider || paper.citation_provider || paper.source || "provider";
    const items = [];
    if (obsList.length) {
      for (const obs of obsList) {
        items.push([
          `Citations (${obs.provider || "provider"})`,
          obs.count,
          { provider: obs.provider, date: obs.fetched_at || retDate, status: obs.count != null ? "VERIFIED" : "NOT_REPORTED" },
        ]);
      }
    } else {
      items.push(["Citations", paper.citation_count, { provider: prov, date: retDate }]);
    }
    const metricSpecs = [
      ["Reference count", paper.reference_count, "reference_count", prov],
      ["Citations (last 1y)", cm.last_1y, "citations_last_1y", prov],
      ["Citations (last 3y)", cm.last_3y, "citations_last_3y", prov],
      ["Citations (last 5y)", cm.last_5y, "citations_last_5y", prov],
      ["Citations / year", cm.citations_per_year ?? paper.citations_per_year, "citations_per_year", prov],
      ["Citation velocity", cm.citation_velocity, "citation_velocity", prov],
      ["Citation acceleration", cm.citation_acceleration, "citation_acceleration", prov],
      ["OpenAlex FWCI", cm.fwci ?? paper.fwci, "fwci", "openalex"],
      ["Field percentile", cm.field_normalized_percentile, "field_normalized_percentile", "openalex"],
      ["S2 influential citations", cm.influential_citations ?? paper.influential_citations, "influential_citations", "semantic_scholar"],
      ["Self-citations", cm.self_citations, "self_citations", prov],
      ["Non-self citations", cm.non_self_citations, "non_self_citations", prov],
    ];
    for (const [lbl, val, key, p] of metricSpecs) {
      const fstat = fs[key]?.status || (val != null ? "DERIVED" : "NOT_REPORTED");
      items.push([lbl, val, { metricKey: key, provider: fs[key]?.provider || p, date: fs[key]?.retrieval_timestamp || retDate, status: fstat }]);
    }
    wrap.append(buildGrid(items));
    if (Array.isArray(cm.counts_by_year) && cm.counts_by_year.length) {
      const hist = cm.counts_by_year.slice(0, 8).map(r => `${r.year}: ${r.cited_by_count}`).join(" · ");
      wrap.append(el("p", "panel-meta-note", `Yearly citations (${prov}): ${hist}`));
    }
    return wrap;
  }

  function _authorsSection(paper, dossier) {
    const wrap = el("div", "panel-section-body");
    const profiles = Array.isArray(paper.author_profiles) && paper.author_profiles.length
      ? paper.author_profiles
      : (Array.isArray(paper.author_keys) && Array.isArray(dossier?.authors)
        ? paper.author_keys.map(k => dossier.authors.find(a => a.key === k || a.author_id === k)).filter(Boolean)
        : []);
    if (!profiles.length) {
      const fallbackNames = Array.isArray(paper.authors) ? paper.authors.map(a => typeof a === "string" ? a : a?.name).filter(Boolean) : [];
      wrap.append(el("p", "panel-meta-note", fallbackNames.length ? `Authors listed without enriched IDs: ${fallbackNames.join(", ")}` : "No resolvable authors reported."));
      if (!fallbackNames.length) wrap.append(renderStatusBadge("NOT_REPORTED"));
      return wrap;
    }
    for (const author of profiles) {
      const m = author.metrics || {};
      const prov = author.provider || "openalex";
      const dt = author.retrieved_at || dossier?.retrieved_at;
      const st = author.enrichment_status === "AVAILABLE" ? (m.field_status || "VERIFIED") : (author.enrichment_status || "ENRICHMENT_PENDING");
      const card = el("div", "author-profile-card");
      const hdr = el("div", "author-profile-head");
      hdr.append(el("strong", "", author.full_name || "Unknown Author"), renderStatusBadge(st));
      if (author.orcid) {
        const orcHref = author.orcid.startsWith("http") ? author.orcid : `https://orcid.org/${author.orcid}`;
        const a = el("a", "pill-link", "ORCID ↗");
        a.href = orcHref; a.target = "_blank"; a.rel = "noopener noreferrer";
        hdr.append(a);
      }
      if (safeHttps(author.google_scholar_url)) {
        const gs = el("a", "pill-link", "Google Scholar verify ↗");
        gs.href = author.google_scholar_url; gs.target = "_blank"; gs.rel = "noopener noreferrer";
        hdr.append(gs);
      }
      card.append(hdr);
      const affs = (author.current_affiliations || []).map(a => typeof a === "string" ? a : a.institution || a.name).filter(Boolean);
      const rows = [
        ["h-index", m.h_index, { metricKey: "h_index", provider: prov, date: dt, status: m.h_index != null ? st : "NOT_REPORTED" }],
        ["i10-index", m.i10_index, { metricKey: "i10_index", provider: prov, date: dt, status: m.i10_index != null ? st : "NOT_REPORTED" }],
        ["i20-index", m.i20_index, { metricKey: "i20_index", provider: prov, date: dt, status: m.i20_index != null ? "DERIVED" : "NOT_REPORTED" }],
        ["i100-index", m.i100_index, { metricKey: "i100_index", provider: prov, date: dt, status: m.i100_index != null ? "DERIVED" : "NOT_REPORTED" }],
        ["g-index", m.g_index, { metricKey: "g_index", provider: prov, date: dt, status: m.g_index != null ? "DERIVED" : "NOT_REPORTED" }],
        ["m-quotient", m.m_quotient, { metricKey: "m_quotient", provider: prov, date: dt, status: m.m_quotient != null ? "DERIVED" : "NOT_REPORTED" }],
        ["e-index", m.e_index, { metricKey: "e_index", provider: prov, date: dt, status: m.e_index != null ? "DERIVED" : "NOT_REPORTED" }],
        ["Total works", m.total_publications ?? m.publication_count, { provider: prov, date: dt }],
        ["Total citations", m.total_citations ?? m.citation_count, { provider: prov, date: dt }],
        ["Mean citations", m.mean_citations, { metricKey: "mean_citations", provider: prov, date: dt, status: m.mean_citations != null ? "DERIVED" : "NOT_REPORTED" }],
        ["Median citations", m.median_citations, { metricKey: "median_citations", provider: prov, date: dt, status: m.median_citations != null ? "DERIVED" : "NOT_REPORTED" }],
        ["Max citations", m.max_citations, { metricKey: "max_citations", provider: prov, date: dt, status: m.max_citations != null ? "DERIVED" : "NOT_REPORTED" }],
        ["First pub year", m.first_publication_year ?? m.earliest_year, { provider: prov, date: dt }],
        ["Career years", m.career_duration_years, { provider: prov, date: dt, note: m.completeness_status }],
        ["1st / Last / Corr", `${author.first_author_count ?? 0} / ${author.last_author_count ?? 0} / ${author.corresponding_author_count ?? 0}`, { provider: "run_inventory", status: "DERIVED" }],
        ["Affiliations", affs.join("; ") || null, { provider: prov, date: dt }],
        ["Coverage / Formula", m.coverage_pct != null ? `${m.coverage_pct}% (v${m.formula_version || "1.0.0"})` : (m.completeness_status || "provider_summary"), { provider: prov, status: m.field_status || st }],
      ];
      card.append(buildGrid(rows));
      wrap.append(card);
    }
    return wrap;
  }

  function _venueAndInstSection(paper, dossier, retDate) {
    const wrap = el("div", "panel-section-body");
    const v = paper.venue_details || {};
    const vProv = v.provider || "paper_metadata";
    const vDate = v.retrieved_at || retDate;
    const licStatus = v.licensed_metrics_status || "LICENSE_RESTRICTED";
    const rows = [
      ["Venue name", v.name || paper.venue, { provider: vProv, date: vDate }],
      ["Category / Type", [v.venue_category, v.type].filter(Boolean).join(" / ") || null, { provider: vProv, date: vDate }],
      ["Publisher", v.publisher || paper.publisher, { provider: vProv, date: vDate }],
      ["ISSN / ISSN-L", [v.issn?.join?.(", ") || v.issn, v.issn_l].filter(Boolean).join(" | ") || null, { provider: vProv, date: vDate }],
      ["Venue h-index / i10", (v.h_index != null || v.i10_index != null) ? `${v.h_index ?? "N/A"} / ${v.i10_index ?? "N/A"}` : null, { provider: vProv, date: vDate }],
      ["OpenAlex 2-yr mean citedness", v.openalex_2yr_mean_citedness, { metricKey: "openalex_2yr_mean_citedness", provider: "openalex", date: vDate, note: "NOT JIF" }],
      ["Official JIF / 5-yr JIF", v.impact_factor ?? v.official_jif, { metricKey: "official_jif", provider: "clarivate", date: vDate, status: v.jif_status || licStatus }],
      ["CiteScore / SNIP", v.citescore, { metricKey: "citescore", provider: "scopus", date: vDate, status: v.citescore_status || licStatus }],
      ["SJR / Quartile", v.sjr != null ? `${v.sjr} (${v.sjr_quartile || "Q?"}${v.sjr_year ? ` · ${v.sjr_year}` : ""})` : null, { metricKey: "sjr", provider: v.sjr_provider || "scimago", date: vDate, status: v.sjr_status || licStatus }],
      ["CORE rank", v.core_rank ? `${v.core_rank}${v.core_year ? ` (${v.core_year})` : ""}` : null, { metricKey: "core_rank", provider: "core", date: vDate, status: v.core_rank_status || "NOT_REPORTED" }],
      ["DOAJ / OA model", v.is_in_doaj != null ? `DOAJ=${v.is_in_doaj}${v.oa_model ? ` · ${v.oa_model}` : ""}` : null, { provider: vProv, date: vDate }],
      ["Peer-review policy", v.peer_review_policy, { provider: "doaj", date: vDate }],
    ];
    wrap.append(buildGrid(rows));
    const insts = Array.isArray(dossier?.institutions) ? dossier.institutions : [];
    if (insts.length) {
      wrap.append(el("h4", "panel-subheading", `Resolved Institutions (${insts.length})`));
      const instItems = insts.slice(0, 8).map(inst => [
        inst.name || inst.institution_name || "Institution",
        [inst.country_code, inst.institution_type, inst.institution_h_index != null ? `h=${inst.institution_h_index}` : null, inst.ror_id].filter(Boolean).join(" · "),
        { provider: inst.provider || "openalex", date: inst.retrieved_at || retDate, status: inst.field_status || "VERIFIED" },
      ]);
      wrap.append(buildGrid(instItems));
    }
    return wrap;
  }

  function _scientificAndReproSection(paper, retDate) {
    const wrap = el("div", "panel-section-body");
    const sci = paper.scientific_metadata || {};
    const extracted = paper.extracted || {};
    const entries = [];
    for (const [k, label] of [["methods", "Methods"], ["datasets", "Datasets"], ["evaluation_metrics", "Evaluation metrics"], ["claims", "Extracted claims"]]) {
      for (const fact of (extracted[k] || [])) {
        entries.push({ label: `${label}: ${fact.name}`, status: fact.epistemic_status || "reported_claim", quote: fact.evidence, loc: fact.location });
      }
    }
    for (const [k, vals] of Object.entries(sci)) {
      if (!vals || (Array.isArray(vals) && !vals.length)) continue;
      const list = Array.isArray(vals) ? vals : [vals];
      for (const item of list.slice(0, 4)) {
        const txt = typeof item === "object" ? (item.value || item.name || item.normalized_value) : item;
        if (!txt) continue;
        entries.push({ label: `${k.replaceAll("_", " ")}: ${txt}`, status: item.epistemic_status || "reported_claim", quote: item.evidence_text || item.evidence, loc: item.location || item.section });
      }
    }
    if (entries.length) {
      const ul = el("ul", "evidence-claim-list");
      for (const e of entries.slice(0, 16)) {
        const li = el("li", "");
        const top = el("div", "claim-head");
        top.append(el("strong", "", e.label), renderStatusBadge(e.status === "independently_verified" ? "VERIFIED" : "DERIVED"));
        li.append(top);
        if (e.quote) li.append(el("blockquote", "", `“${e.quote}”${e.loc ? ` (${e.loc})` : ""}`));
        ul.append(li);
      }
      wrap.append(ul);
    } else {
      wrap.append(el("p", "panel-meta-note", "No source-anchored scientific/experimental claims extracted from available text."));
    }
    const repro = paper.reproducibility_integrity || {};
    const grants = Array.isArray(paper.grants) ? paper.grants : [];
    const okf = paper.okf_relevance || {};
    const relSummary = Object.entries(okf).filter(([, v]) => Array.isArray(v) ? v.length : Boolean(v)).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.length : 1}`).join(" · ");
    wrap.append(buildGrid([
      ["Code repositories", repro.code_repo_urls, { provider: paper.source, date: retDate }],
      ["Dataset repositories", repro.dataset_repo_urls, { provider: paper.source, date: retDate }],
      ["Dataset DOI", repro.dataset_doi, { provider: paper.source, date: retDate }],
      ["Checkpoints / Configs", repro.checkpoints || repro.experimental_details_url, { provider: paper.source, date: retDate }],
      ["Funding / Grants", grants.map(g => `${g.funder_name || "Funder"}${g.award_id ? ` (${g.award_id})` : ""}`), { provider: "crossref/openalex", date: retDate }],
      ["Retraction status", repro.retraction_status, { provider: paper.source, date: retDate, status: (paper.field_statuses?.retraction_status?.status) }],
      ["Correction / EoC", repro.correction_status || repro.eoc_status, { provider: paper.source, date: retDate, status: (paper.field_statuses?.correction_status?.status) }],
      ["Peer-review status", repro.peer_review_status, { provider: paper.source, date: retDate, status: (paper.field_statuses?.peer_review_status?.status) }],
      ["OKF 6 relations", relSummary || null, { provider: "okf_engine", date: retDate, status: relSummary ? "VERIFIED" : "NOT_REPORTED" }],
    ]));
    return wrap;
  }

  function renderPaperDetailsPanel(paper, dossier) {
    const container = el("div", "paper-details-accordion");
    const retDate = paper.retrieved_at || dossier?.retrieved_at;
    const ids = paper.identifiers || {};
    container.append(
      makeExpandable("Identity, Identifiers & Open Access", () => buildGrid([
        ["Canonical ID", paper.paper_id, { provider: paper.source, date: retDate }],
        ["DOI", paper.doi || ids.doi, { provider: paper.source, date: retDate, status: paper.field_statuses?.doi?.status }],
        ["OpenAlex ID", ids.openalex_id, { provider: "openalex", date: retDate }],
        ["Semantic Scholar ID", ids.semantic_scholar_id, { provider: "semantic_scholar", date: retDate }],
        ["arXiv ID", ids.arxiv_id, { provider: "arxiv", date: retDate }],
        ["DBLP ID", ids.dblp_key, { provider: "dblp", date: retDate }],
        ["OA Status / PDF", paper.oa_status || (paper.is_open_access === true ? "open_access" : paper.is_open_access === false ? "closed" : null), { provider: paper.source, date: retDate }],
        ["OA PDF URL", paper.oa_url, { provider: paper.source, date: retDate }],
        ["License", paper.license, { provider: paper.source, date: retDate }],
        ["Volume / Issue / Pages", [paper.volume, paper.issue, paper.pages].filter(Boolean).join(" / ") || null, { provider: paper.source, date: retDate }],
        ["Full-text status", paper.full_text_availability, { provider: paper.source, date: retDate, status: paper.field_statuses?.full_text_availability?.status }],
        ["Google Scholar verify", paper.google_scholar_url, { provider: "google_scholar_link", date: retDate }],
      ])),
      makeExpandable("Citation Metrics & History (Per-Provider)", () => _citationSection(paper, retDate)),
      makeExpandable(`Author Profiles & Bibliometrics (${(paper.author_profiles || paper.authors || []).length})`, () => _authorsSection(paper, dossier)),
      makeExpandable("Venue & Institution Parameters", () => _venueAndInstSection(paper, dossier, retDate)),
      makeExpandable("Scientific Methodology, Reproducibility, Funding & OKF", () => _scientificAndReproSection(paper, retDate)),
    );
    return container;
  }

  function renderEnrichmentRetryBar(container, runId, dossier, onUpdated) {
    if (!container || !runId) return;
    const pending = Number(dossier?.enrichment_pending_count || (dossier?.enrichment_queue || []).length || 0);
    const failedHealth = (dossier?.provider_health || []).filter(h => h.retry_eligible);
    const bar = el("div", "enrichment-retry-bar");
    const text = el("span", "", pending > 0
      ? `Background enrichment queue: ${pending} author/provider records pending.`
      : (failedHealth.length ? `${failedHealth.length} provider warnings recorded; retry available.` : "All discovered providers & author batches processed."));
    const btn = el("button", "retry-enrichment-btn", pending > 0 ? `Retry ${pending} Pending Records` : "Refresh / Retry Enrichment");
    btn.type = "button";
    btn.addEventListener("click", async () => {
      btn.disabled = true;
      btn.textContent = "Retrying enrichment…";
      try {
        const res = await fetch(`/api/research/intelligence/runs/${encodeURIComponent(runId)}/retry-enrichment`, {
          method: "POST",
          credentials: "same-origin",
        });
        if (!res.ok) throw new Error(`Retry failed (${res.status})`);
        const payload = await res.json();
        text.textContent = `Processed ${payload.processed}, resolved ${payload.resolved}, remaining pending: ${payload.remaining_pending}.`;
        if (typeof onUpdated === "function") onUpdated(payload);
      } catch (err) {
        text.textContent = err.message || "Retry request failed.";
      } finally {
        btn.disabled = false;
        btn.textContent = "Refresh / Retry Enrichment";
      }
    });
    bar.append(text, btn);
    container.replaceChildren(bar);
  }

  window.ArchipelagoMetricsUI = {
    METRIC_GLOSSARY,
    renderStatusBadge,
    renderMetricTile,
    renderPaperDetailsPanel,
    renderEnrichmentRetryBar,
  };
})();
