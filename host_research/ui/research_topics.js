"use strict";

const atlas = id => document.getElementById(id);
let atlasGraph = null;
let atlasData = null;
const MAX_PAPERS_PER_TOPIC = 30;
const INITIAL_PREFETCH_LIMIT = 4;

function topicEl(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function summarizeDossierHighlights(dossier) {
  const authors = Array.isArray(dossier?.authors) ? dossier.authors : [];
  const papers = Array.isArray(dossier?.papers) ? dossier.papers : [];
  const hValues = authors.map(a => a?.metrics?.h_index).filter(v => Number.isFinite(v));
  const i10Values = authors.map(a => a?.metrics?.i10_index).filter(v => Number.isFinite(v));
  const i20Values = authors.map(a => a?.metrics?.i20_index).filter(v => Number.isFinite(v));
  const i100Values = authors.map(a => a?.metrics?.i100_index).filter(v => Number.isFinite(v));
  const gValues = authors.map(a => a?.metrics?.g_index).filter(v => Number.isFinite(v));
  const mValues = authors.map(a => a?.metrics?.m_quotient).filter(v => Number.isFinite(v));
  const eValues = authors.map(a => a?.metrics?.e_index).filter(v => Number.isFinite(v));
  const oaCount = papers.filter(p => p?.is_open_access === true).length;
  const provList = Object.keys(dossier?.providers || {});
  return {
    paperCount: papers.length,
    authorCount: authors.length,
    venueCount: Number(dossier?.venue_count || (dossier?.venues || []).length || 0),
    institutionCount: Number(dossier?.institution_count || (dossier?.institutions || []).length || 0),
    pendingCount: Number(dossier?.enrichment_pending_count || 0),
    maxH: hValues.length ? Math.max(...hValues) : null,
    maxI10: i10Values.length ? Math.max(...i10Values) : null,
    i20Count: i20Values.length,
    i100Count: i100Values.length,
    gCount: gValues.length,
    mCount: mValues.length,
    eCount: eValues.length,
    oaCount,
    providers: provList,
  };
}

function populateRunCardHighlights(card, summary, run) {
  const UI = window.ArchipelagoMetricsUI;
  const metricsSlot = card.querySelector(".topic-run-highlights");
  if (!metricsSlot) return;
  const grid = topicEl("dl", "metrics-detail-grid");
  const dateStr = String(summary ? (run.retrieved_at || run.created_at || "") : (run.created_at || "")).slice(0, 10);
  const addTile = (label, val, status, key) => {
    if (UI?.renderMetricTile) {
      grid.append(UI.renderMetricTile(label, val, { status, provider: summary?.providers?.[0] || "run_snapshot", date: dateStr, metricKey: key }));
    } else {
      const box = topicEl("div", "metric-tile");
      box.append(topicEl("dt", "", label), topicEl("dd", "", val == null ? status : String(val)));
      grid.append(box);
    }
  };
  if (summary) {
    addTile("Papers", summary.paperCount, "VERIFIED");
    addTile("Authors", summary.authorCount, "VERIFIED");
    addTile("Author h-index (max)", summary.maxH, summary.maxH != null ? "VERIFIED" : "NOT_REPORTED", "h_index");
    addTile("Author i10-index (max)", summary.maxI10, summary.maxI10 != null ? "VERIFIED" : "NOT_REPORTED", "i10_index");
    addTile("Derived i20/i100/g/m/e", `${summary.i20Count}/${summary.i100Count}/${summary.gCount}/${summary.mCount}/${summary.eCount} authors`, summary.mCount ? "DERIVED" : "PARTIAL_COVERAGE", "g_index");
    addTile("Venues / Institutions", `${summary.venueCount} / ${summary.institutionCount}`, "VERIFIED");
    addTile("Open-access papers", `${summary.oaCount} / ${summary.paperCount}`, "VERIFIED");
    addTile("Pending enrichment", summary.pendingCount, summary.pendingCount > 0 ? "ENRICHMENT_PENDING" : "VERIFIED");
  } else {
    addTile("Papers", run.paper_count ?? null, run.paper_count != null ? "VERIFIED" : "ENRICHMENT_PENDING");
    addTile("Authors", run.author_count ?? null, run.author_count != null ? "VERIFIED" : "ENRICHMENT_PENDING");
    addTile("Pending queue", run.pending_count ?? 0, (run.pending_count || 0) > 0 ? "ENRICHMENT_PENDING" : "VERIFIED");
  }
  metricsSlot.replaceChildren(grid);
}

function buildRunCard(run) {
  const runId = run.run_id;
  const card = topicEl("article", "topic-run-card");
  const head = topicEl("div", "topic-run-head");
  const titleLink = topicEl("a", "topic-run-title", run.topic || "Saved Topic");
  titleLink.href = `/research/topic?run=${encodeURIComponent(runId)}`;
  const dateText = String(run.retrieved_at || run.created_at || "").slice(0, 10) || "Recent";
  head.append(titleLink, topicEl("small", "topic-run-date", `Saved ${dateText}`));
  card.append(head);

  const highlights = topicEl("div", "topic-run-highlights");
  card.append(highlights);
  populateRunCardHighlights(card, null, run);

  const actions = topicEl("div", "topic-run-actions");
  const openDossier = topicEl("a", "topic-action", "Open Topic Dossier →");
  openDossier.href = `/research/topic?run=${encodeURIComponent(runId)}`;
  const browsePapers = topicEl("a", "topic-action secondary", "Browse Papers →");
  browsePapers.href = `/research/papers?run=${encodeURIComponent(runId)}`;
  const excelLink = topicEl("a", "topic-action secondary", "Download Excel (.xlsx)");
  const xlsxUrl = `/api/research/intelligence/runs/${encodeURIComponent(runId)}/xlsx?mode=rankable3`;
  excelLink.href = xlsxUrl;
  actions.append(openDossier, browsePapers, excelLink);
  card.append(actions);

  const statusNote = topicEl("p", "topic-run-note", "");
  card.append(statusNote);
  if (typeof prepareResearchExcelLink === "function") {
    void prepareResearchExcelLink(excelLink, xlsxUrl, `archipelago-${runId.slice(0, 8)}-relational.xlsx`, statusNote);
  }
  return card;
}

async function loadSavedTopicRuns() {
  const statusEl = atlas("topics-saved-status");
  const gridEl = atlas("topics-runs-grid");
  if (!gridEl) return;
  try {
    const resp = await fetch("/api/research/intelligence/runs", { cache: "no-store" });
    if (!resp.ok) throw new Error(`Saved topics unavailable (${resp.status}).`);
    const data = await resp.json();
    const runs = Array.isArray(data.runs) ? data.runs : [];
    gridEl.replaceChildren();
    if (!runs.length) {
      if (statusEl) statusEl.textContent = "No saved research runs yet. Start a search to populate topics and Excel workbooks.";
      const empty = topicEl("p", "topic-empty", "Run a topic search from /research to inspect h-index, i-index, g-index, m-quotient, e-index, venues, and 14-sheet Excel exports.");
      gridEl.append(empty);
      return;
    }
    if (statusEl) statusEl.textContent = `${runs.length} saved research run(s). Open any topic dossier to inspect full metadata or download its real-time .xlsx workbook.`;
    const cards = runs.map(run => ({ run, card: buildRunCard(run) }));
    cards.forEach(({ card }) => gridEl.append(card));

    for (const { run, card } of cards.slice(0, INITIAL_PREFETCH_LIMIT)) {
      try {
        const dResp = await fetch(`/api/research/intelligence/runs/${encodeURIComponent(run.run_id)}/dossier`, { cache: "no-store" });
        if (dResp.ok) {
          const dossier = await dResp.json();
          populateRunCardHighlights(card, summarizeDossierHighlights(dossier), run);
        }
      } catch (_) { /* Keep run summary visible if dossier enrichment fails */ }
    }
  } catch (err) {
    if (statusEl) statusEl.textContent = err.message || "Could not load saved research topics.";
  }
}

function drawOptionalAtlas(topic = null) {
  if (!window.cytoscape || !atlasData || !Array.isArray(atlasData.nodes) || !atlasData.nodes.length) return;
  const stage = atlas("atlas-stage");
  if (stage) stage.hidden = false;
  const topics = atlasData.nodes.filter(item => item.data.kind === "topic");
  const paperEdges = topic ? atlasData.edges.filter(edge => edge.data.source === topic && edge.data.rel_label === "IN_TOPIC").slice(0, MAX_PAPERS_PER_TOPIC) : [];
  const paperIds = new Set(paperEdges.map(item => item.data.target));
  const nodes = topic ? atlasData.nodes.filter(item => item.data.id === topic || paperIds.has(item.data.id)) : [{ data: { id: "research:center", name: "Research", kind: "center" } }, ...topics];
  const edges = topic ? paperEdges : topics.map(item => ({ data: { id: `root:${item.data.id}`, source: "research:center", target: item.data.id, rel_label: "TOPIC" } }));
  atlasGraph?.destroy();
  atlasGraph = window.cytoscape({ container: atlas("atlas-canvas"), elements: [...nodes, ...edges], layout: { name: "circle", fit: true, padding: 60 } });
  const statusEl = atlas("atlas-status");
  if (statusEl) statusEl.textContent = `${topics.length} indexed atlas topics`;
}

window.addEventListener("load", async () => {
  if (!await window.archipelagoResearchReady) return;
  await loadSavedTopicRuns();
  if (window.cytoscape) {
    try {
      const response = await fetch("/api/research/graph/papers", { cache: "no-store" });
      if (response.ok) {
        atlasData = await response.json();
        drawOptionalAtlas();
      }
    } catch (_) { /* Optional graph stays hidden if unavailable */ }
  }
});
