"use strict";

const dossierEl = id => document.getElementById(id);
const DOSSIER_SECTIONS = [
  ["methods", "Methods"], ["datasets", "Datasets and benchmarks"],
  ["evaluation_metrics", "Evaluation metrics"], ["claims", "Extracted claims"]
];
const RANKING_IDENTITY_HEADERS = new Set([
  "Paper ID", "Paper", "Paper Title", "Title", "Author IDs", "Venue ID", "Authors",
  "Publication Year", "Year", "Venue Name", "Venue", "Venue Category",
  "First Public Date", "Citation Snapshot Date", "Affiliation Metadata",
  "Paper Link", "DOI", "Provider URL", "Repository / OA URL", "Date Precision",
  "Verified Sources"
]);

function reportedRankingValue(value) {
  return value !== null && value !== undefined && value !== "" &&
    !(typeof value === "string" && value.startsWith("=HYPERLINK("));
}

function rankingRows(dossier, paper) {
  if (!Array.isArray(dossier?.paper_headers) || !Array.isArray(paper?.rankable_values)) return [];
  return dossier.paper_headers.map((header, index) => [header, paper.rankable_values[index]])
    .filter(([header]) => !RANKING_IDENTITY_HEADERS.has(header));
}

function rankingGrid(rows) {
  const grid = document.createElement("dl"); grid.className = "run-metric-grid";
  rows.forEach(([header, raw]) => {
    const item = document.createElement("div");
    if (!Number.isFinite(raw)) item.className = "run-metric-missing";
    const term = document.createElement("dt"); term.textContent = header;
    const description = document.createElement("dd");
    description.textContent = reportedRankingValue(raw) ? dossierText(raw) : "Not reported";
    item.append(term, description); grid.append(item);
  });
  return grid;
}

function dossierLink(label, href, className = "") {
  const a = document.createElement("a");
  a.textContent = label;
  a.href = href;
  if (className) a.className = className;
  if (typeof href === "string" && href.startsWith("https://")) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
  return a;
}

function dossierText(value) {
  if (value === null || value === undefined || value === "") return "";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
  return String(value);
}

function dossierCard(title, id, wide = false) {
  const card = document.createElement("section");
  card.className = `run-extract-card${wide ? " run-wide" : ""}`;
  card.id = id;
  const h = document.createElement("h2"); h.textContent = title;
  card.append(h);
  return card;
}

function addDossierStat(root, label, value, icon) {
  if (!root || value === null || value === undefined || value === "") return;
  const tile = document.createElement("div"); tile.className = "paper-stat";
  const symbol = document.createElement("span"); symbol.className = "paper-stat-icon"; symbol.textContent = icon;
  const body = document.createElement("div");
  const name = document.createElement("small"); name.textContent = label;
  const count = document.createElement("strong"); count.textContent = dossierText(value);
  body.append(name, count); tile.append(symbol, body); root.append(tile);
}

function addDossierBar(root, label, count, maximum) {
  if (!root) return;
  const row = document.createElement("div"); row.className = "topic-bar-row";
  const text = document.createElement("span"); text.textContent = label;
  const track = document.createElement("div"); track.className = "topic-bar-track";
  const fill = document.createElement("i"); fill.style.width = `${Math.round(count / Math.max(maximum, 1) * 100)}%`;
  track.append(fill);
  const number = document.createElement("strong"); number.textContent = String(count);
  row.append(text, track, number); root.append(row);
}

function addExtractionCard(dashboard, field, label, facts) {
  if (!dashboard) return;
  const safeFacts = Array.isArray(facts) ? facts : [];
  const card = dossierCard(`${label} · ${safeFacts.length}`, `run-${field}`);
  if (!safeFacts.length) {
    const empty = document.createElement("p"); empty.className = "run-empty";
    empty.textContent = `No named ${label.toLowerCase()} were verified in the source title or abstract.`;
    card.append(empty);
  } else {
    const list = document.createElement("ul");
    for (const fact of safeFacts) {
      const item = document.createElement("li");
      const name = document.createElement("strong"); name.textContent = fact.name || "";
      item.append(name);
      if (fact.evidence) {
        const quote = document.createElement("blockquote");
        quote.textContent = `“${fact.evidence}”`;
        item.append(quote);
      }
      list.append(item);
    }
    card.append(list);
  }
  dashboard.append(card);
}

function renderRunPaper(dossier, paper, context) {
  const query = context.run ? `run=${encodeURIComponent(context.run)}` : "example=state-space-models";
  const coverSpan = document.querySelector(".paper-cover span");
  if (coverSpan) coverSpan.textContent = "PAPER";
  
  const topicLink = dossierEl("paper-topic-link");
  if (topicLink) {
    topicLink.textContent = dossier.topic || "Topic overview";
    topicLink.href = `/research/topic?${query}`;
  }
  
  const titleEl = dossierEl("paper-title");
  if (titleEl) titleEl.textContent = paper.title || "Untitled Paper";
  
  const authorsEl = dossierEl("paper-authors");
  if (authorsEl) authorsEl.textContent = Array.isArray(paper.authors) ? paper.authors.join(" · ") : "";
  
  const venueEl = dossierEl("paper-venue");
  if (venueEl) venueEl.textContent = [paper.venue, paper.year].filter(Boolean).join(" · ");
  
  const subtitleEl = dossierEl("paper-subtitle");
  if (subtitleEl) {
    const retrieved = dossier.retrieved_at ? `Retrieved ${String(dossier.retrieved_at).slice(0, 10)} · ` : "";
    const sourceCount = Array.isArray(paper.sources) ? paper.sources.length : 0;
    subtitleEl.textContent = `${retrieved}${paper.abstract ? "source title and abstract" : "source title only"} · ${sourceCount} source records`;
  }
  
  const tags = dossierEl("paper-tags");
  if (tags) {
    tags.replaceChildren();
    const methods = Array.isArray(paper.extracted?.methods) ? paper.extracted.methods : [];
    for (const fact of methods.slice(0, 4)) {
      const tag = document.createElement("span"); tag.textContent = fact.name; tags.append(tag);
    }
  }
  
  const actions = dossierEl("paper-actions");
  if (actions) {
    actions.replaceChildren();
    if (paper.url) actions.append(dossierLink("Open provider record ↗", paper.url, "paper-action-secondary"));
    if (/^10\.\d{4,9}\/\S+$/i.test(paper.doi || "")) actions.append(dossierLink("Open DOI ↗", `https://doi.org/${encodeURIComponent(paper.doi)}`, "paper-action-secondary"));
    actions.append(dossierLink("Topic extraction ↗", `/research/topic?${query}`, "paper-action-secondary"));
  }
  
  const value = header => {
    if (!Array.isArray(dossier.paper_headers) || !Array.isArray(paper.rankable_values)) return null;
    const idx = dossier.paper_headers.indexOf(header);
    return idx >= 0 ? paper.rankable_values[idx] : null;
  };
  
  const stats = dossierEl("paper-stat-strip");
  if (stats) {
    stats.replaceChildren();
    addDossierStat(stats, "Citations", value("Total citation count"), "❞");
    addDossierStat(stats, "Authors", value("Author count"), "♙");
    addDossierStat(stats, "References", value("Reference count"), "▤");
    addDossierStat(stats, "FWCI", value("FWCI"), "◎");
  }
  
  const tabs = dossierEl("paper-tabs");
  if (tabs) tabs.replaceChildren();
  
  const dashboard = dossierEl("paper-dashboard");
  if (dashboard) dashboard.replaceChildren();
  
  if (dashboard && tabs) {
    const abstract = dossierCard("Abstract", "run-abstract", true);
    const abstractText = document.createElement("p");
    abstractText.textContent = paper.abstract || "No abstract was supplied by the selected providers.";
    abstract.append(abstractText);
    dashboard.append(abstract);
    tabs.append(dossierLink("Abstract", "#run-abstract"));
    
    for (const [field, label] of DOSSIER_SECTIONS) {
      addExtractionCard(dashboard, field, label, paper.extracted?.[field] || []);
      tabs.append(dossierLink(label, `#run-${field}`));
    }
    
    const metrics = dossierCard("Paper bibliometrics · 25 metrics", "run-rankings", true);
    const rows = rankingRows(dossier, paper);
    const coverage = document.createElement("p");
    coverage.className = "run-ranking-coverage";
    coverage.textContent = `${rows.filter(([, value]) => Number.isFinite(value)).length} of ${rows.length} numeric values reported or derived from connected sources. Pending and unavailable values are labelled; observed zero remains numeric.`;
    metrics.append(coverage);
    metrics.append(rankingGrid(rows));
    dashboard.append(metrics);
    tabs.append(dossierLink("Bibliometrics", "#run-rankings"));
    
    if (Array.isArray(dossier.authors) && Array.isArray(paper.author_keys) && paper.author_keys.length) {
      const authors = dossierCard("Author bibliometrics · 28 metrics each", "run-author-rankings", true);
      const note = document.createElement("p");
      note.textContent = "Provider profile values cover indexed career works. Distribution indices are shown only when a complete inventory is verified.";
      authors.append(note);
      const authorStart = dossier.identity_counts?.AUTHORS ?? 14;
      paper.author_keys.forEach((key, index) => {
        const author = dossier.authors.find(item => item.key === key);
        if (!author) return;
        const heading = document.createElement("h3");
        heading.textContent = (Array.isArray(paper.authors) ? paper.authors[index] : null) || author.values[1];
        authors.append(heading, rankingGrid((dossier.author_headers || []).slice(authorStart).map((lbl, off) => [lbl, author.values[off + authorStart]])));
      });
      dashboard.append(authors);
      tabs.append(dossierLink("Authors", "#run-author-rankings"));
    }

    const venue = dossier.publications?.find(item => item.key === paper.venue_key);
    if (venue) {
      const pubStart = dossier.identity_counts?.PUBLICATIONS ?? 13;
      const card = dossierCard("Publication venue · 30 metrics", "run-venue-metrics", true);
      const note = document.createElement("p");
      note.textContent = "Licensed journal indicators remain unavailable unless a verified ISSN-linked provider supplies them. OpenAlex two-year mean citedness is a separate measure, not JIF.";
      card.append(note, rankingGrid((dossier.publication_headers || []).slice(pubStart).map((label, offset) => [label, venue.values[offset + pubStart]])));
      dashboard.append(card);
      tabs.append(dossierLink("Venue", "#run-venue-metrics"));
    }
    
    const reported = Object.entries(paper.provider_metrics || {});
    if (reported.length) {
      const provider = dossierCard("Additional provider facts", "run-provider-facts", true);
      const note = document.createElement("p");
      note.textContent = "These values are reported by connected sources. Coverage differs by provider and citation counts may use different corpora.";
      provider.append(note, rankingGrid(reported));
      dashboard.append(provider);
      tabs.append(dossierLink("Provider facts", "#run-provider-facts"));
    }
    
    const sourcesList = Array.isArray(paper.sources) ? paper.sources : [];
    const sources = dossierCard(`Source records · ${sourcesList.length}`, "run-sources", true);
    const sourceUl = document.createElement("ul");
    for (const source of sourcesList) {
      const item = document.createElement("li"); item.append(dossierLink(`${source.name} ↗`, source.url)); sourceUl.append(item);
    }
    sources.append(sourceUl);
    dashboard.append(sources);
    tabs.append(dossierLink("Sources", "#run-sources"));
  }
  
  const audit = document.querySelector(".paper-audit");
  if (audit) audit.remove();
}

let enrichmentCancelled = false;
const DOSSIER_ENRICHMENT_WORKER_URL = "/research_enrichment_worker.js?v=20261225v3";
const DOSSIER_ENRICHMENT_MAX_STEPS = 40;
const DOSSIER_ENRICHMENT_STEPS_PER_BATCH = 4;
const DOSSIER_ENRICHMENT_REFRESH_EVERY = 2;
let dossierEnrichmentWorker = null;

function stopDossierEnrichmentWorker() {
  enrichmentCancelled = true;
  if (!dossierEnrichmentWorker) return;
  const worker = dossierEnrichmentWorker;
  dossierEnrichmentWorker = null;
  try {
    worker.postMessage({ type: "stop" });
  } catch (_) {
    // Worker may already be closing.
  }
  try {
    worker.terminate();
  } catch (_) {
    // Ignore terminate errors.
  }
}

window.addEventListener("beforeunload", stopDossierEnrichmentWorker);
window.addEventListener("pagehide", event => {
  if (!event?.persisted) stopDossierEnrichmentWorker();
});

function buildNumericSorter(dossier, name, group) {
  const wrap = document.createElement("div");
  wrap.className = "run-metric-sorter";
  const headers = name === "PAPERS" ? (dossier.paper_headers || [])
    : name === "AUTHORS" ? (dossier.author_headers || [])
    : (dossier.publication_headers || []);
  const rows = name === "PAPERS"
    ? (dossier.papers || []).map(p => ({ label: p.title || "Untitled", values: p.rankable_values || [] }))
    : name === "AUTHORS"
    ? (dossier.authors || []).map(a => ({ label: (a.values || [])[1] || a.key, values: a.values || [] }))
    : (dossier.publications || []).map(v => ({ label: (v.values || [])[1] || v.key, values: v.values || [] }));
  const metricNames = (group.metrics || []).map(m => m.name);
  if (!metricNames.length || !rows.length) return wrap;

  const controls = document.createElement("div");
  controls.style.cssText = "display:flex;gap:8px;align-items:center;margin:8px 0;flex-wrap:wrap;";
  const select = document.createElement("select");
  select.setAttribute("aria-label", `Sort ${name} by metric`);
  metricNames.forEach(m => {
    const opt = document.createElement("option");
    opt.value = m;
    opt.textContent = m;
    select.append(opt);
  });
  const dirBtn = document.createElement("button");
  dirBtn.type = "button";
  dirBtn.className = "topic-action secondary";
  let desc = true;
  dirBtn.textContent = "High → Low";
  const out = document.createElement("ol");
  out.style.cssText = "margin:6px 0 0 18px;font-size:0.9rem;line-height:1.5;";

  const renderSorted = () => {
    out.replaceChildren();
    const metric = select.value;
    const idx = headers.indexOf(metric);
    if (idx < 0) return;
    const numeric = [];
    const unavailable = [];
    for (const r of rows) {
      const val = r.values[idx];
      if (typeof val === "number" && Number.isFinite(val)) {
        numeric.push({ label: r.label, val });
      } else {
        unavailable.push({ label: r.label, status: reportedRankingValue(val) ? String(val) : "Unavailable" });
      }
    }
    numeric.sort((a, b) => desc ? b.val - a.val : a.val - b.val);
    if (!numeric.length) {
      const li = document.createElement("li");
      li.textContent = `No numeric observations yet (${unavailable.length} unavailable/pending excluded from numerical sort).`;
      out.append(li);
      return;
    }
    numeric.slice(0, 10).forEach(item => {
      const li = document.createElement("li");
      li.textContent = `${item.label} — ${dossierText(item.val)}`;
      out.append(li);
    });
    if (unavailable.length) {
      const note = document.createElement("li");
      note.style.opacity = "0.7";
      note.textContent = `${unavailable.length} record(s) without numeric observation excluded from numerical ranking.`;
      out.append(note);
    }
  };
  select.addEventListener("change", renderSorted);
  dirBtn.addEventListener("click", () => {
    desc = !desc;
    dirBtn.textContent = desc ? "High → Low" : "Low → High";
    renderSorted();
  });
  controls.append(select, dirBtn);
  wrap.append(controls, out);
  renderSorted();
  return wrap;
}

function renderRunTopic(dossier, context) {
  const query = context.run ? `run=${encodeURIComponent(context.run)}` : "example=state-space-models";
  
  const titleEl = dossierEl("topic-title");
  if (titleEl) titleEl.textContent = dossier.topic || "Research Topic";
  
  const breadcrumbEl = dossierEl("topic-breadcrumb");
  if (breadcrumbEl) breadcrumbEl.textContent = dossier.topic || "Topic overview";
  
  const paperCount = Number(dossier.paper_count || (Array.isArray(dossier.papers) ? dossier.papers.length : 0));
  const retrievedText = dossier.retrieved_at ? ` · retrieved ${String(dossier.retrieved_at).slice(0, 10)}` : "";
  const abstractsCount = Array.isArray(dossier.papers) ? dossier.papers.filter(p => p.abstract).length : 0;
  
  const statusEl = dossierEl("topic-status");
  if (statusEl) {
    statusEl.textContent = `${paperCount} source-linked papers${retrievedText} · ${abstractsCount} with provider abstracts`;
  }
  
  const actions = dossierEl("topic-actions");
  const xlsx = context.run ? `/api/research/intelligence/runs/${encodeURIComponent(context.run)}/xlsx?mode=standard` : "/research/example/Archipelago_State_Space_Models_Rankable.xlsx";
  const xlsxCompact = context.run ? `/api/research/intelligence/runs/${encodeURIComponent(context.run)}/xlsx?mode=compact` : "";
  const excelLink = dossierLink("Download Full Excel (83 metrics) ↗", xlsx, "topic-action");
  const excelCompactLink = xlsxCompact ? dossierLink("Download Compact Excel (30 metrics) ↗", xlsxCompact, "topic-action secondary") : null;
  const papersUrl = context.run ? `/research/papers?run=${encodeURIComponent(context.run)}` : "/research";
  
  if (actions) {
    actions.replaceChildren();
    actions.append(excelLink);
    if (excelCompactLink) actions.append(excelCompactLink);
    actions.append(dossierLink("Browse papers ↗", papersUrl, "topic-action secondary"));
    if (context.run) {
      actions.append(dossierLink("Ask chat about this topic ↗", `/chat?research_run_id=${encodeURIComponent(context.run)}`, "topic-action secondary"));
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.id = "topic-cancel-enrichment";
      cancelBtn.className = "topic-action secondary";
      cancelBtn.textContent = enrichmentCancelled ? "Enrichment paused" : "Pause enrichment";
      cancelBtn.disabled = enrichmentCancelled;
      cancelBtn.addEventListener("click", async () => {
        stopDossierEnrichmentWorker();
        cancelBtn.disabled = true;
        cancelBtn.textContent = "Enrichment paused";
        const bibStatus = dossierEl("topic-bibliometrics-status");
        if (bibStatus) bibStatus.textContent = "Enrichment paused by user. Saved progress is preserved in the database.";
        try {
          await fetch(`/api/research/intelligence/runs/${encodeURIComponent(context.run)}/cancel-enrichment`, {
            method: "POST",
            credentials: "same-origin",
            headers: { "X-Requested-With": "fetch" },
          });
        } catch (_) { /* Local pause remains active. */ }
      });
      actions.append(cancelBtn);
    }
  }
  
  const papersLink = dossierEl("topic-papers-link");
  if (papersLink) papersLink.href = papersUrl;

  if (context.run && typeof bindResearchExcelButton === "function") {
    bindResearchExcelButton(excelLink, xlsx, `archipelago-research-${context.run.slice(0, 8)}-full-83.xlsx`, statusEl, "bibliometric83.v2");
    if (excelCompactLink) {
      bindResearchExcelButton(excelCompactLink, xlsxCompact, `archipelago-research-${context.run.slice(0, 8)}-compact-30.xlsx`, statusEl, "bibliometric30.v1");
    }
  }
  
  const stats = dossierEl("topic-stats");
  if (stats) {
    stats.replaceChildren();
    const providersCount = dossier.providers ? Object.keys(dossier.providers).length : 0;
    const authorCount = dossier.author_count || 0;
    for (const [label, count, icon] of [["Papers", paperCount, "▤"], ["Authors", authorCount, "♙"], ["Venues", dossier.publication_count || 0, "⌂"], ["Source providers", providersCount, "✦"]]) {
      const tile = document.createElement("div"); tile.className = "topic-stat";
      const symbol = document.createElement("span"); symbol.textContent = icon;
      const copy = document.createElement("div");
      const name = document.createElement("small"); name.textContent = label;
      const value = document.createElement("strong"); value.textContent = String(count);
      copy.append(name, value); tile.append(symbol, copy); stats.append(tile);
    }
  }
  
  const papersList = Array.isArray(dossier.papers) ? dossier.papers : [];
  const yearsObj = dossier.years || {};
  const latestYear = Object.keys(yearsObj).map(Number).filter(Number.isFinite).sort((a, b) => b - a)[0];
  const reported = Object.fromEntries(DOSSIER_SECTIONS.map(([field]) => [field, papersList.filter(paper => paper.extracted?.[field]?.length).length]));
  
  const conclusion = dossierEl("topic-conclusion");
  if (conclusion) {
    conclusion.textContent = `${paperCount} source-linked papers span ${Object.keys(yearsObj).length} publication years${latestYear ? `, most recently ${latestYear}` : ""}. ${abstractsCount} have provider abstracts; ${reported.methods || 0} report methods, ${reported.datasets || 0} name datasets or benchmarks, ${reported.evaluation_metrics || 0} report evaluation metrics, and ${reported.claims || 0} contain extracted claims. These counts describe source coverage, not scientific quality.`;
  }

  const metricPreview = dossierEl("topic-bibliometrics-preview");
  const metricStatus = dossierEl("topic-bibliometrics-status");
  if (metricPreview && dossier.metric_coverage) {
    metricPreview.replaceChildren();
    const groups = ["AUTHORS", "PUBLICATIONS", "PAPERS"];
    const totalMetrics = groups.reduce((sum, name) => sum + (dossier.metric_coverage[name]?.metrics.length || 0), 0);
    const populated = groups.reduce((sum, name) => sum + (dossier.metric_coverage[name]?.metrics.filter(m => m.populated > 0).length || 0), 0);
    if (metricStatus) metricStatus.textContent = `${totalMetrics} metric fields in the export; ${populated} have at least one numeric value in this topic. The workbook labels unavailable and pending values; zero remains numeric.`;
    for (const name of groups) {
      const group = dossier.metric_coverage[name];
      if (!group) continue;
      const details = document.createElement("details");
      if (name === "PAPERS") details.open = true;
      const summary = document.createElement("summary");
      summary.textContent = `${name} · ${group.row_count} records · ${group.metrics.filter(m => m.populated > 0).length}/${group.metrics.length} fields populated`;
      details.append(summary);
      const list = document.createElement("dl");
      list.className = "run-metric-grid";
      for (const metric of group.metrics) {
        const item = document.createElement("div");
        if (!metric.populated) item.className = "run-metric-missing";
        const term = document.createElement("dt"); term.textContent = metric.name;
        const value = document.createElement("dd"); value.textContent = `${metric.populated} of ${group.row_count} records`;
        item.append(term, value); list.append(item);
      }
      details.append(list, buildNumericSorter(dossier, name, group)); metricPreview.append(details);
    }
  }
  
  const coverage = dossierEl("topic-coverage");
  if (coverage) {
    coverage.replaceChildren();
    const counts = DOSSIER_SECTIONS.map(([field, label]) => [label, papersList.filter(p => p.extracted?.[field]?.length).length]);
    const maxCoverage = Math.max(1, ...counts.map(([, count]) => count));
    counts.forEach(([label, count]) => addDossierBar(coverage, label, count, maxCoverage));
  }
  
  const yearsEl = dossierEl("topic-years");
  if (yearsEl) {
    const yearCounts = Object.entries(yearsObj);
    const yearMax = Math.max(1, ...yearCounts.map(([, count]) => count));
    yearsEl.replaceChildren();
    yearCounts.forEach(([label, count]) => addDossierBar(yearsEl, label, count, yearMax));
  }
  
  const providersEl = dossierEl("topic-providers");
  if (providersEl) {
    const providerCounts = Object.entries(dossier.providers || {});
    const providerMax = Math.max(1, ...providerCounts.map(([, count]) => count));
    providersEl.replaceChildren();
    providerCounts.forEach(([label, count]) => addDossierBar(providersEl, label, count, providerMax));
  }
  
  const paperCountBadge = dossierEl("topic-paper-count");
  if (paperCountBadge) paperCountBadge.textContent = `${paperCount} papers`;
  
  const paperList = dossierEl("topic-paper-list");
  if (paperList) {
    paperList.replaceChildren();
    if (!papersList.length) {
      const empty = document.createElement("p");
      empty.className = "topic-empty";
      empty.textContent = "No saved papers for this topic yet.";
      paperList.append(empty);
    } else {
      papersList.forEach((paper, index) => {
        const card = document.createElement("article");
        card.className = "topic-paper-card";
        
        const head = document.createElement("div");
        head.className = "topic-paper-head";
        const number = document.createElement("span");
        number.className = "topic-paper-number";
        number.textContent = String(index + 1).padStart(2, "0");
        
        const paperUrl = `/research/paper?${query}&paper=${index}`;
        const titleLink = document.createElement("a");
        titleLink.className = "topic-paper-title";
        titleLink.href = paperUrl;
        titleLink.textContent = paper.title || "Untitled Paper";
        head.append(number, titleLink);
        card.append(head);
        
        const authors = document.createElement("p");
        authors.className = "topic-paper-authors";
        authors.textContent = [
          Array.isArray(paper.authors) ? paper.authors.join(", ") : "",
          paper.venue,
          paper.year
        ].filter(Boolean).join(" · ") || "";
        card.append(authors);
        
        const badges = document.createElement("div");
        badges.className = "topic-paper-badges";
        const methodsCount = paper.extracted?.methods?.length || 0;
        const datasetsCount = paper.extracted?.datasets?.length || 0;
        const metricsCount = paper.extracted?.evaluation_metrics?.length || 0;
        const claimsCount = paper.extracted?.claims?.length || 0;
        const sourceCount = paper.sources?.length || 0;
        
        const paperHeaderVal = hdr => {
          const idx = (dossier.paper_headers || []).indexOf(hdr);
          return idx >= 0 && Array.isArray(paper.rankable_values) ? paper.rankable_values[idx] : null;
        };
        for (const [hdr, lbl] of [["Total citation count", "cites"], ["FWCI", "FWCI"], ["Reference count", "refs"], ["Institution count", "inst"], ["Collaborating country count", "countries"]]) {
          const mv = paperHeaderVal(hdr);
          if (typeof mv === "number" && Number.isFinite(mv)) {
            const b = document.createElement("span");
            b.textContent = `${dossierText(mv)} ${lbl}`;
            badges.append(b);
          }
        }
        if (methodsCount) {
          const b = document.createElement("span"); b.textContent = `${methodsCount} methods`; badges.append(b);
        }
        if (datasetsCount) {
          const b = document.createElement("span"); b.textContent = `${datasetsCount} datasets`; badges.append(b);
        }
        if (metricsCount) {
          const b = document.createElement("span"); b.textContent = `${metricsCount} metrics`; badges.append(b);
        }
        if (claimsCount) {
          const b = document.createElement("span"); b.textContent = `${claimsCount} claims`; badges.append(b);
        }
        if (sourceCount) {
          const b = document.createElement("span"); b.textContent = `${sourceCount} sources`; badges.append(b);
        }
        card.append(badges);
        
    if (paper.abstract) {
          const abstract = document.createElement("p");
          abstract.className = "topic-paper-abstract";
          abstract.textContent = paper.abstract.length > 240 ? `${paper.abstract.slice(0, 240)}…` : paper.abstract;
          card.append(abstract);
        }
        
        const foot = document.createElement("div");
        foot.className = "topic-paper-foot";
        const viewLink = document.createElement("a");
        viewLink.href = paperUrl;
        viewLink.textContent = "Open complete paper OKF →";
        foot.append(viewLink);
        
        if (paper.url) foot.append(dossierLink("Source record ↗", paper.url));
        if (paper.doi) foot.append(dossierLink("DOI ↗", `https://doi.org/${encodeURIComponent(paper.doi)}`));
        card.append(foot);
        
        paperList.append(card);
      });
    }
  }
}

function renderSavedTopicPreview(savedRun, runId) {
  const papers = Array.isArray(savedRun?.papers) ? savedRun.papers : [];
  const topic = savedRun?.options?.topic || "Saved topic";
  
  const title = dossierEl("topic-title"); if (title) title.textContent = topic;
  const breadcrumb = dossierEl("topic-breadcrumb"); if (breadcrumb) breadcrumb.textContent = topic;
  const status = dossierEl("topic-status"); if (status) status.textContent = `${papers.length} saved papers. Loading detailed topic metrics…`;
  const conclusion = dossierEl("topic-conclusion"); if (conclusion) conclusion.textContent = `${papers.length} source-linked papers saved for this topic. Detailed coverage and publication-year totals are loading.`;
  
  const papersUrl = `/research/papers?run=${encodeURIComponent(runId)}`;
  const actions = dossierEl("topic-actions");
  if (actions) {
    actions.append(
      dossierLink(`Browse ${papers.length} papers ↗`, papersUrl, "topic-action"),
      dossierLink("Ask chat about this topic ↗", `/chat?research_run_id=${encodeURIComponent(runId)}`, "topic-action secondary")
    );
  }
  const papersLink = dossierEl("topic-papers-link");
  if (papersLink) papersLink.href = papersUrl;
  const count = dossierEl("topic-paper-count");
  if (count) count.textContent = `${papers.length} papers`;
  const list = dossierEl("topic-paper-list");
  if (list) {
    list.replaceChildren();
    papers.forEach((paper, index) => {
      const card = document.createElement("article");
      card.className = "topic-paper-card";
      const title = document.createElement("h3");
      title.textContent = `${String(index + 1).padStart(2, "0")} · ${paper.title || "Untitled paper"}`;
      const byline = document.createElement("p");
      byline.textContent = [(paper.authors || []).map(author => author.name).join(", "), paper.venue, paper.year].filter(Boolean).join(" · ");
      card.append(title, byline);
      if (paper.url?.startsWith("https://")) card.append(dossierLink("Open provider record ↗", paper.url));
      list.append(card);
    });
  }
}

function _onDossierDomReady(fn) {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", fn, { once: true });
  } else {
    void fn();
  }
}

_onDossierDomReady(async () => {
  const params = new URLSearchParams(location.search);
  const run = params.get("run");
  const example = params.get("example");
  const paperPage = document.body.dataset.researchPage === "paper";
  const status = dossierEl(paperPage ? "paper-subtitle" : "topic-status");
  const loadProgress = dossierEl(paperPage ? "paper-load-progress" : "topic-load-progress");
  
  if (!run && !example) {
    if (params.has(paperPage ? "key" : "name")) return;
    if (status) status.textContent = "Choose a research run from the search page.";
    if (loadProgress) loadProgress.hidden = true;
    return;
  }
  try {
    if (!await window.archipelagoResearchReady) throw new Error("Sign in to view this research dossier.");
    if (example && example !== "state-space-models") throw new Error("Unknown example.");
    if (run && !/^[a-f0-9-]{36}$/i.test(run)) throw new Error("Invalid research run.");
    
    const url = run ? `/api/research/intelligence/runs/${encodeURIComponent(run)}/dossier` : "/research/example/dossiers.json";
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(`Research dossier unavailable (${response.status}).`);
    const dossier = await response.json();
    if (paperPage) {
      const paperParam = params.get("paper");
      const index = paperParam === null ? NaN : Number(paperParam);
      if (!Number.isInteger(index) || index < 0 || index >= (dossier.papers || []).length) {
        throw new Error("Choose a paper from the topic paper list.");
      }
      renderRunPaper(dossier, dossier.papers[index], { run, example });
    } else {
      renderRunTopic(dossier, { run, example });
      if (run) enrichInventories(run);
    }
  } catch (error) {
    if (run && !paperPage) {
      try {
        const savedResponse = await fetch(`/api/research/intelligence/runs/${encodeURIComponent(run)}`, { cache: "no-store" });
        if (savedResponse.ok) renderSavedTopicPreview(await savedResponse.json(), run);
      } catch (_) { /* The explicit error below remains visible. */ }
    }
    if (status) {
      status.textContent = `Detailed topic metrics could not load (${error.message}). Browse saved papers from the Papers link.`;
    }
  } finally {
    if (loadProgress) loadProgress.hidden = true;
  }
});

async function refreshTopicDossier(run) {
  try {
    const refreshed = await fetch(`/api/research/intelligence/runs/${encodeURIComponent(run)}/dossier`, { cache: "no-store" });
    if (refreshed.ok) renderRunTopic(await refreshed.json(), { run });
  } catch (_) {
    // Keep existing dossier rendered if background refresh transiently fails.
  }
}

function updateDossierEnrichmentProgress(status, progress) {
  if (!status || !progress) return;
  const completed = progress.completed ?? 0;
  const total = progress.total ?? 0;
  const bulkNote = progress.bulk_required ? ` (${progress.bulk_required} bulk skipped)` : "";
  status.textContent = `Enriching ${progress.kind || "bibliometrics"}: ${completed}/${total} author inventories complete${bulkNote}. Download Excel anytime.`;
}

function updateDossierEnrichmentDone(status, progress) {
  if (!status) return;
  status.textContent = `Bibliometric enrichment finished: ${progress?.completed ?? 0}/${progress?.total ?? 0} complete${progress?.bulk_required ? `; ${progress.bulk_required} requires bulk data` : ""}${progress?.partial ? `; ${progress.partial} partial` : ""}. Refreshing metrics…`;
}

function updateDossierEnrichmentPaused(status, reason) {
  if (!status) return;
  if (reason === "budget_exhausted" || reason === "BUDGET_EXHAUSTED") {
    status.textContent = "Daily provider budget reached. Enrichment paused safely without extra cost; saved progress will resume tomorrow.";
  } else if (reason === "cancelled") {
    status.textContent = "Enrichment paused by user. Saved progress is preserved in the database.";
  } else if (reason === "PROVIDER_UNAVAILABLE") {
    status.textContent = "Provider temporarily unavailable. Saved progress will resume on your next visit.";
  } else {
    status.textContent = "Inventory enrichment paused after this batch. Progress is saved and will resume when the topic is opened again.";
  }
}

async function enrichInventoriesFallback(run, status) {
  const endpoint = `/api/research/intelligence/runs/${encodeURIComponent(run)}/inventory-step?steps=${DOSSIER_ENRICHMENT_STEPS_PER_BATCH}`;
  for (let step = 0; step < DOSSIER_ENRICHMENT_MAX_STEPS; step++) {
    if (enrichmentCancelled) {
      updateDossierEnrichmentPaused(status, "cancelled");
      return;
    }
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        cache: "no-store",
        credentials: "same-origin",
        headers: { "X-Requested-With": "fetch" },
      });
      if (!response.ok) throw new Error(`Inventory service returned ${response.status}`);
      const progress = await response.json();
      if (progress.status === "budget_exhausted" || progress.status === "BUDGET_EXHAUSTED") {
        updateDossierEnrichmentPaused(status, progress.status);
        return;
      }
      if (progress.status === "complete") {
        updateDossierEnrichmentDone(status, progress);
        await refreshTopicDossier(run);
        return;
      }
      updateDossierEnrichmentProgress(status, progress);
      if ((step + 1) % DOSSIER_ENRICHMENT_REFRESH_EVERY === 0) {
        await refreshTopicDossier(run);
      }
      if (
        progress.status === "PROVIDER_UNAVAILABLE"
        || progress.status === "provider_unavailable"
        || progress.status === "unavailable"
        || progress.status === "rate_limited"
      ) {
        updateDossierEnrichmentPaused(status, progress.status);
        return;
      }
      if (progress.status === "BULK_REQUIRED" || progress.status === "PARTIAL") continue;
    } catch (error) {
      if (status) status.textContent = `Inventory enrichment paused: ${error.message}. Saved progress will resume on your next visit.`;
      return;
    }
  }
  updateDossierEnrichmentPaused(status, "batch_limit");
}

function enrichInventories(run) {
  stopDossierEnrichmentWorker();
  enrichmentCancelled = false;
  const status = dossierEl("topic-bibliometrics-status");
  if (!run) return;

  if (typeof Worker === "undefined") {
    void enrichInventoriesFallback(run, status);
    return;
  }

  let worker;
  try {
    worker = new Worker(DOSSIER_ENRICHMENT_WORKER_URL);
  } catch (_) {
    void enrichInventoriesFallback(run, status);
    return;
  }

  dossierEnrichmentWorker = worker;

  worker.onmessage = async event => {
    const data = event?.data;
    if (!data || data.runId !== run) return;
    const currentStatus = dossierEl("topic-bibliometrics-status");

    if (data.type === "progress") {
      if (!enrichmentCancelled) updateDossierEnrichmentProgress(currentStatus, data.progress);
      return;
    }
    if (data.type === "refresh") {
      if (!enrichmentCancelled) await refreshTopicDossier(run);
      return;
    }
    if (data.type === "done") {
      stopDossierEnrichmentWorker();
      enrichmentCancelled = false;
      updateDossierEnrichmentDone(currentStatus, data.progress);
      await refreshTopicDossier(run);
      return;
    }
    if (data.type === "paused") {
      stopDossierEnrichmentWorker();
      updateDossierEnrichmentPaused(currentStatus, data.reason);
      return;
    }
    if (data.type === "error") {
      stopDossierEnrichmentWorker();
      if (currentStatus) currentStatus.textContent = `Inventory enrichment paused: ${data.message}. Saved progress will resume on your next visit.`;
    }
  };

  worker.onerror = () => {
    if (dossierEnrichmentWorker !== worker) return;
    stopDossierEnrichmentWorker();
    const currentStatus = dossierEl("topic-bibliometrics-status");
    void enrichInventoriesFallback(run, currentStatus);
  };

  const csrfMatch = document.cookie.match(/(?:^|;\s*)archipelago_csrf=([^;]+)/);
  worker.postMessage({
    type: "start",
    runId: run,
    csrfToken: csrfMatch ? decodeURIComponent(csrfMatch[1]) : "",
    maxSteps: DOSSIER_ENRICHMENT_MAX_STEPS,
    stepsPerBatch: DOSSIER_ENRICHMENT_STEPS_PER_BATCH,
    refreshEvery: DOSSIER_ENRICHMENT_REFRESH_EVERY,
  });
}
