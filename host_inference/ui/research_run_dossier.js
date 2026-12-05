"use strict";

const dossierEl = id => document.getElementById(id);
const DOSSIER_SECTIONS = [
  ["methods", "Methods"],
  ["datasets", "Datasets and benchmarks"],
  ["evaluation_metrics", "Evaluation metrics"],
  ["claims", "Extracted claims"],
];
const MAX_HIGHLIGHT_AUTHORS = 18;
const MAX_HIGHLIGHT_VENUES = 12;

function dossierLink(label, href, className = "") {
  const a = document.createElement("a");
  a.textContent = label;
  a.href = href;
  if (className) a.className = className;
  if (typeof href === "string" && href.startsWith("https://")) {
    a.target = "_blank";
    a.rel = "noopener noreferrer";
  }
  return a;
}

function dossierText(value) {
  if (value === null || value === undefined || value === "") return "";
  if (typeof value === "number") {
    return Number.isInteger(value) ? String(value) : value.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
  }
  return String(value);
}

function dossierCard(title, id, wide = false) {
  const card = document.createElement("section");
  card.className = `run-extract-card${wide ? " run-wide" : ""}`;
  card.id = id;
  const h = document.createElement("h2");
  h.textContent = title;
  card.append(h);
  return card;
}

function addDossierStat(root, label, value, icon) {
  if (!root || value === null || value === undefined || value === "") return;
  const tile = document.createElement("div");
  tile.className = "paper-stat";
  const symbol = document.createElement("span");
  symbol.className = "paper-stat-icon";
  symbol.textContent = icon;
  const body = document.createElement("div");
  const name = document.createElement("small");
  name.textContent = label;
  const count = document.createElement("strong");
  count.textContent = dossierText(value);
  body.append(name, count);
  tile.append(symbol, body);
  root.append(tile);
}

function addDossierBar(root, label, count, maximum) {
  if (!root) return;
  const row = document.createElement("div");
  row.className = "topic-bar-row";
  const text = document.createElement("span");
  text.textContent = label;
  const track = document.createElement("div");
  track.className = "topic-bar-track";
  const fill = document.createElement("i");
  fill.style.width = `${Math.round((count / Math.max(maximum, 1)) * 100)}%`;
  track.append(fill);
  const number = document.createElement("strong");
  number.textContent = String(count);
  row.append(text, track, number);
  root.append(row);
}

function addExtractionCard(dashboard, field, label, facts) {
  if (!dashboard) return;
  const safeFacts = Array.isArray(facts) ? facts : [];
  const card = dossierCard(`${label} · ${safeFacts.length}`, `run-${field}`);
  if (!safeFacts.length) {
    const empty = document.createElement("p");
    empty.className = "run-empty";
    empty.textContent = `No named ${label.toLowerCase()} were verified in available source text.`;
    card.append(empty);
  } else {
    const list = document.createElement("ul");
    for (const fact of safeFacts) {
      const item = document.createElement("li");
      const name = document.createElement("strong");
      name.textContent = fact.name || "";
      item.append(name);
      if (fact.evidence) {
        const quote = document.createElement("blockquote");
        quote.textContent = `“${fact.evidence}”${fact.location ? ` (${fact.location})` : ""}`;
        item.append(quote);
      }
      list.append(item);
    }
    card.append(list);
  }
  dashboard.append(card);
}

function renderRunPaper(dossier, paper, context) {
  const UI = window.ArchipelagoMetricsUI;
  const query = `run=${encodeURIComponent(context.run)}`;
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
  if (venueEl) venueEl.textContent = [paper.venue, paper.publisher, paper.year].filter(Boolean).join(" · ");

  const subtitleEl = dossierEl("paper-subtitle");
  if (subtitleEl) {
    const retrieved = dossier.retrieved_at ? `Retrieved ${String(dossier.retrieved_at).slice(0, 10)} · ` : "";
    const sourceCount = Array.isArray(paper.sources) ? paper.sources.length : 0;
    subtitleEl.textContent = `${retrieved}${paper.abstract ? "abstract + metadata" : "metadata only"} · ${sourceCount} source records`;
  }

  const tags = dossierEl("paper-tags");
  if (tags) {
    tags.replaceChildren();
    for (const fact of (paper.extracted?.methods || []).slice(0, 4)) {
      const tag = document.createElement("span");
      tag.textContent = fact.name;
      tags.append(tag);
    }
  }

  const actions = dossierEl("paper-actions");
  if (actions) {
    actions.replaceChildren();
    if (paper.url) actions.append(dossierLink("Official paper record ↗", paper.url, "paper-action-secondary"));
    if (/^10\.\d{4,9}\/\S+$/i.test(paper.doi || "")) {
      actions.append(dossierLink("Open DOI ↗", `https://doi.org/${encodeURIComponent(paper.doi)}`, "paper-action-secondary"));
    }
    if (paper.oa_url) actions.append(dossierLink("Open-access PDF ↗", paper.oa_url, "paper-action-secondary"));
    actions.append(dossierLink("Back to topic dossier ↗", `/research/topic?${query}`, "paper-action-secondary"));
  }

  const stats = dossierEl("paper-stat-strip");
  if (stats) {
    stats.replaceChildren();
    const firstCit = (paper.citation_observations || [])[0];
    addDossierStat(stats, `Citations (${firstCit?.provider || "provider"})`, firstCit?.count ?? paper.provider_metrics?.["Citation count"] ?? "NOT_REPORTED", "❞");
    addDossierStat(stats, "References", paper.reference_count ?? "NOT_REPORTED", "▧");
    addDossierStat(stats, "Open access", paper.oa_status || (paper.is_open_access === true ? "Open Access" : paper.is_open_access === false ? "Closed" : "NOT_REPORTED"), "◎");
    addDossierStat(stats, "Sources", (paper.sources || []).length, "✦");
  }

  const tabs = dossierEl("paper-tabs");
  if (tabs) tabs.replaceChildren();
  const dashboard = dossierEl("paper-dashboard");
  if (dashboard) dashboard.replaceChildren();

  if (dashboard && tabs) {
    const abstract = dossierCard("Abstract", "run-abstract", true);
    const abstractText = document.createElement("p");
    abstractText.textContent = paper.abstract || "NOT_REPORTED — No abstract supplied by connected providers.";
    abstract.append(abstractText);
    dashboard.append(abstract);
    tabs.append(dossierLink("Abstract", "#run-abstract"));

    if (UI?.renderPaperDetailsPanel) {
      const fullCard = dossierCard("All Fetched Research Parameters & Provenance", "run-all-params", true);
      const panel = UI.renderPaperDetailsPanel(paper, dossier);
      panel.querySelectorAll("details").forEach(d => { d.open = true; });
      fullCard.append(panel);
      dashboard.append(fullCard);
      tabs.append(dossierLink("All parameters", "#run-all-params"));
    }

    for (const [field, label] of DOSSIER_SECTIONS) {
      addExtractionCard(dashboard, field, label, paper.extracted?.[field] || []);
      tabs.append(dossierLink(label, `#run-${field}`));
    }

    const sourcesList = Array.isArray(paper.sources) ? paper.sources : [];
    const sources = dossierCard(`Source Provenance · ${sourcesList.length}`, "run-sources", true);
    const sourceUl = document.createElement("ul");
    for (const source of sourcesList) {
      const item = document.createElement("li");
      item.append(dossierLink(`${source.name} (${String(source.fetched_at || dossier.retrieved_at || "").slice(0, 10)}) ↗`, source.url));
      sourceUl.append(item);
    }
    sources.append(sourceUl);
    dashboard.append(sources);
    tabs.append(dossierLink("Sources", "#run-sources"));
  }
  document.querySelector(".paper-audit")?.remove();
}

function renderTopicParameterHighlights(dossier) {
  const paperList = dossierEl("topic-paper-list");
  if (!paperList) return;
  const UI = window.ArchipelagoMetricsUI;
  const host = dossierEl("topic-parameter-highlights") || document.createElement("section");
  host.id = "topic-parameter-highlights";
  host.className = "topic-panel topic-highlights-panel";
  host.replaceChildren();

  const heading = document.createElement("h2");
  heading.textContent = "Highlighted Author, Venue & Institution Parameters";
  const note = document.createElement("p");
  note.textContent = "Deterministic bibliometrics with explicit provider, reporting date, and missing-data statuses (never ranked or estimated).";
  host.append(heading, note);

  if (UI?.renderEnrichmentRetryBar && dossier.run_id) {
    const retryWrap = document.createElement("div");
    UI.renderEnrichmentRetryBar(retryWrap, dossier.run_id, dossier, () => location.reload());
    host.append(retryWrap);
  }

  const authors = Array.isArray(dossier.authors) ? dossier.authors.slice(0, MAX_HIGHLIGHT_AUTHORS) : [];
  if (authors.length && UI?.renderMetricTile) {
    const aHdr = document.createElement("h3");
    aHdr.textContent = `Author Bibliometrics (${authors.length} of ${dossier.author_count || authors.length} shown)`;
    host.append(aHdr);
    const grid = document.createElement("div");
    grid.className = "topic-author-highlights";
    for (const author of authors) {
      const m = author.metrics || {};
      const dt = author.retrieved_at || dossier.retrieved_at;
      const prov = author.provider || "openalex";
      const st = author.enrichment_status === "AVAILABLE" ? (m.field_status || "VERIFIED") : (author.enrichment_status || "ENRICHMENT_PENDING");
      const box = document.createElement("div");
      box.className = "author-highlight-box";
      const top = document.createElement("div");
      top.className = "author-profile-head";
      const strong = document.createElement("strong");
      strong.textContent = author.full_name || "Unknown Author";
      top.append(strong, UI.renderStatusBadge(st));
      box.append(top);
      const dl = document.createElement("dl");
      dl.className = "metrics-detail-grid";
      for (const [lbl, val, key] of [
        ["h-index", m.h_index, "h_index"],
        ["i10-index", m.i10_index, "i10_index"],
        ["i20 / i100", (m.i20_index != null || m.i100_index != null) ? `${m.i20_index ?? "N/A"} / ${m.i100_index ?? "N/A"}` : null, "i20_index"],
        ["g / m / e", (m.g_index != null || m.m_quotient != null || m.e_index != null) ? `${m.g_index ?? "N/A"} / ${m.m_quotient ?? "N/A"} / ${m.e_index ?? "N/A"}` : null, "g_index"],
        ["Works / Citations", (m.total_publications ?? m.publication_count) != null ? `${m.total_publications ?? m.publication_count} / ${m.total_citations ?? m.citation_count ?? "N/A"}` : null, "mean_citations"],
        ["Mean / Median cit.", m.mean_citations != null ? `${m.mean_citations} / ${m.median_citations ?? "N/A"}` : null, "median_citations"],
      ]) {
        dl.append(UI.renderMetricTile(lbl, val, { metricKey: key, provider: prov, date: dt, status: val != null ? st : "NOT_REPORTED" }));
      }
      box.append(dl);
      grid.append(box);
    }
    host.append(grid);
  }

  const venues = Array.isArray(dossier.venues) ? dossier.venues.slice(0, MAX_HIGHLIGHT_VENUES) : [];
  if (venues.length && UI?.renderMetricTile) {
    const vHdr = document.createElement("h3");
    vHdr.textContent = `Venue & Licensed-Metric Status (${venues.length})`;
    host.append(vHdr);
    const vGrid = document.createElement("dl");
    vGrid.className = "metrics-detail-grid";
    for (const v of venues) {
      const val = v.h_index != null ? `h=${v.h_index}, i10=${v.i10_index ?? "N/A"}, 2yr=${v.openalex_2yr_mean_citedness ?? "N/A"}` : (v.publisher || null);
      vGrid.append(UI.renderMetricTile(v.name || "Venue", val, {
        metricKey: "openalex_2yr_mean_citedness",
        provider: v.provider || "openalex",
        date: v.retrieved_at || dossier.retrieved_at,
        note: v.licensed_metrics_status || "LICENSE_RESTRICTED",
      }));
    }
    host.append(vGrid);
  }
  paperList.parentElement?.insertBefore(host, paperList.parentElement.firstChild);
}

function renderRunTopic(dossier, context) {
  const query = `run=${encodeURIComponent(context.run)}`;
  const UI = window.ArchipelagoMetricsUI;
  const fullDossier = { ...dossier, run_id: context.run };

  if (dossierEl("topic-title")) dossierEl("topic-title").textContent = dossier.topic || "Research Topic";
  if (dossierEl("topic-breadcrumb")) dossierEl("topic-breadcrumb").textContent = dossier.topic || "Topic overview";

  const paperCount = Number(dossier.paper_count || (Array.isArray(dossier.papers) ? dossier.papers.length : 0));
  const retrievedText = dossier.retrieved_at ? ` · retrieved ${String(dossier.retrieved_at).slice(0, 10)}` : "";
  const abstractsCount = Array.isArray(dossier.papers) ? dossier.papers.filter(p => p.abstract).length : 0;
  const statusEl = dossierEl("topic-status");
  if (statusEl) statusEl.textContent = `${paperCount} source-linked papers${retrievedText} · ${abstractsCount} with provider abstracts`;

  const actions = dossierEl("topic-actions");
  const xlsx = `/api/research/intelligence/runs/${encodeURIComponent(context.run)}/xlsx?mode=rankable3`;
  const excelLink = dossierLink("Download Excel workbook (.xlsx) ↗", xlsx, "topic-action");
  const papersUrl = `/research/papers?run=${encodeURIComponent(context.run)}`;
  if (actions) {
    actions.replaceChildren(
      excelLink,
      dossierLink("Browse papers ↗", papersUrl, "topic-action secondary"),
      dossierLink("All saved topics ↗", "/research/topics", "topic-action secondary")
    );
  }
  if (dossierEl("topic-papers-link")) dossierEl("topic-papers-link").href = papersUrl;
  if (typeof prepareResearchExcelLink === "function") {
    void prepareResearchExcelLink(excelLink, xlsx, `archipelago-${context.run.slice(0, 8)}-relational.xlsx`, statusEl);
  }

  const stats = dossierEl("topic-stats");
  if (stats) {
    stats.replaceChildren();
    const providersCount = dossier.providers ? Object.keys(dossier.providers).length : 0;
    for (const [label, count, icon] of [
      ["Papers", paperCount, "▤"],
      ["Authors", dossier.author_count || 0, "♙"],
      ["Venues / Insts", `${dossier.venue_count || 0} / ${dossier.institution_count || 0}`, "⌂"],
      ["Source providers", providersCount, "✦"],
    ]) {
      const tile = document.createElement("div");
      tile.className = "topic-stat";
      const copy = document.createElement("div");
      copy.append(Object.assign(document.createElement("small"), { textContent: label }), Object.assign(document.createElement("strong"), { textContent: String(count) }));
      tile.append(Object.assign(document.createElement("span"), { textContent: icon }), copy);
      stats.append(tile);
    }
  }

  const papersList = Array.isArray(dossier.papers) ? dossier.papers : [];
  const yearsObj = dossier.years || {};
  const latestYear = Object.keys(yearsObj).map(Number).filter(Number.isFinite).sort((a, b) => b - a)[0];
  const reported = Object.fromEntries(DOSSIER_SECTIONS.map(([field]) => [field, papersList.filter(p => p.extracted?.[field]?.length).length]));
  if (dossierEl("topic-conclusion")) {
    dossierEl("topic-conclusion").textContent = `${paperCount} source-linked papers across ${Object.keys(yearsObj).length} publication years${latestYear ? ` (latest ${latestYear})` : ""}. ${abstractsCount} report abstracts; ${reported.methods || 0} report methods, ${reported.datasets || 0} name datasets/benchmarks, ${reported.evaluation_metrics || 0} report evaluation metrics, and ${reported.claims || 0} contain extracted claims. Metadata parameters are unranked.`;
  }
  if (dossierEl("topic-coverage")) {
    dossierEl("topic-coverage").replaceChildren();
    const counts = DOSSIER_SECTIONS.map(([field, label]) => [label, papersList.filter(p => p.extracted?.[field]?.length).length]);
    const maxCov = Math.max(1, ...counts.map(([, c]) => c));
    counts.forEach(([label, count]) => addDossierBar(dossierEl("topic-coverage"), label, count, maxCov));
  }
  if (dossierEl("topic-years")) {
    const yc = Object.entries(yearsObj);
    const ym = Math.max(1, ...yc.map(([, c]) => c));
    dossierEl("topic-years").replaceChildren();
    yc.forEach(([label, count]) => addDossierBar(dossierEl("topic-years"), label, count, ym));
  }
  if (dossierEl("topic-providers")) {
    const pc = Object.entries(dossier.providers || {});
    const pm = Math.max(1, ...pc.map(([, c]) => c));
    dossierEl("topic-providers").replaceChildren();
    pc.forEach(([label, count]) => addDossierBar(dossierEl("topic-providers"), label, count, pm));
  }

  renderTopicParameterHighlights(fullDossier);

  if (dossierEl("topic-paper-count")) dossierEl("topic-paper-count").textContent = `${paperCount} papers`;
  const paperList = dossierEl("topic-paper-list");
  if (!paperList) return;
  paperList.replaceChildren();
  if (!papersList.length) {
    paperList.append(Object.assign(document.createElement("p"), { className: "topic-empty", textContent: "No saved papers for this topic yet." }));
    return;
  }
  papersList.forEach((paper, index) => {
    const card = document.createElement("article");
    card.className = "topic-paper-card";
    const head = document.createElement("div");
    head.className = "topic-paper-head";
    const paperUrl = `/research/paper?${query}&paper=${index}`;
    head.append(
      Object.assign(document.createElement("span"), { className: "topic-paper-number", textContent: String(index + 1).padStart(2, "0") }),
      dossierLink(paper.title || "Untitled Paper", paperUrl, "topic-paper-title")
    );
    const authorsP = Object.assign(document.createElement("p"), {
      className: "topic-paper-authors",
      textContent: [Array.isArray(paper.authors) ? paper.authors.join(", ") : "", paper.venue, paper.year].filter(Boolean).join(" · "),
    });
    card.append(head, authorsP);
    if (UI?.renderPaperDetailsPanel) card.append(UI.renderPaperDetailsPanel(paper, fullDossier));
    const foot = document.createElement("div");
    foot.className = "topic-paper-foot";
    foot.append(dossierLink("Open full paper page →", paperUrl));
    if (paper.url) foot.append(dossierLink("Official link ↗", paper.url));
    if (paper.doi) foot.append(dossierLink("DOI ↗", `https://doi.org/${encodeURIComponent(paper.doi)}`));
    card.append(foot);
    paperList.append(card);
  });
}

window.addEventListener("load", async () => {
  const params = new URLSearchParams(location.search);
  const run = params.get("run");
  const paperPage = document.body.dataset.researchPage === "paper";
  const statusEl = dossierEl(paperPage ? "paper-subtitle" : "topic-status");
  const loadProgress = dossierEl(paperPage ? "paper-load-progress" : "topic-load-progress");
  if (!run) {
    if (params.has(paperPage ? "key" : "name") || params.has("record_key")) return;
    if (statusEl) statusEl.textContent = "Choose a topic run from /research/topics.";
    if (loadProgress) loadProgress.hidden = true;
    return;
  }
  try {
    if (!await window.archipelagoResearchReady) throw new Error("Sign in to view this research dossier.");
    if (!/^[a-f0-9-]{36}$/i.test(run)) throw new Error("Invalid research run.");
    const response = await fetch(`/api/research/intelligence/runs/${encodeURIComponent(run)}/dossier`, { cache: "no-store" });
    if (!response.ok) throw new Error(`Research dossier unavailable (${response.status}).`);
    const dossier = await response.json();
    if (paperPage) {
      const index = Number(params.get("paper") ?? NaN);
      if (!Number.isInteger(index) || index < 0 || index >= (dossier.papers || []).length) {
        throw new Error("Choose a paper from the topic dossier.");
      }
      renderRunPaper(dossier, dossier.papers[index], { run });
    } else {
      renderRunTopic(dossier, { run });
    }
  } catch (error) {
    if (statusEl) statusEl.textContent = error.message || "Detailed topic metrics could not load.";
  } finally {
    if (loadProgress) loadProgress.hidden = true;
  }
});
