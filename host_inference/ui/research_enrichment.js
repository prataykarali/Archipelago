"use strict";

const PAPERS_ENRICHMENT_WORKER_URL = "/research_enrichment_worker.js?v=20261225v3";
const PAPERS_ENRICHMENT_MAX_STEPS = 40;
const PAPERS_ENRICHMENT_STEPS_PER_BATCH = 4;
const PAPERS_ENRICHMENT_REFRESH_EVERY = 4;
const PAPERS_TERMINAL_STATUSES = new Set([
  "complete",
  "PROVIDER_UNAVAILABLE",
  "provider_unavailable",
  "unavailable",
  "rate_limited",
  "BUDGET_EXHAUSTED",
  "budget_exhausted",
]);

let papersEnrichmentWorker = null;
let papersEnrichmentRunId = null;

function stopPapersEnrichmentWorker() {
  if (!papersEnrichmentWorker) {
    papersEnrichmentRunId = null;
    return;
  }
  const worker = papersEnrichmentWorker;
  papersEnrichmentWorker = null;
  papersEnrichmentRunId = null;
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

window.addEventListener("beforeunload", stopPapersEnrichmentWorker);
window.addEventListener("pagehide", event => {
  if (!event?.persisted) stopPapersEnrichmentWorker();
});

async function refreshPapersDossier(run, runId) {
  const refreshed = await s5Json(`/api/research/intelligence/runs/${encodeURIComponent(runId)}/dossier`);
  if (activeRunId !== runId || isUnloading) return;
  renderRun(run, refreshed);
}

function setPapersEnrichmentStatus(message) {
  const statusEl = s5("intelligence-status");
  if (statusEl) statusEl.textContent = message;
}

function _readCsrfCookie() {
  const m = document.cookie.match(/(?:^|;\s*)archipelago_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

async function enrichPapersFallback(run, runId) {
  const endpoint = `/api/research/intelligence/runs/${encodeURIComponent(runId)}/inventory-step?steps=${PAPERS_ENRICHMENT_STEPS_PER_BATCH}`;
  for (let step = 0; step < PAPERS_ENRICHMENT_MAX_STEPS && activeRunId === runId && !isUnloading; step += 1) {
    try {
      const headers = { "X-Requested-With": "fetch" };
      const csrf = _readCsrfCookie();
      if (csrf) headers["X-CSRF-Token"] = csrf;
      const response = await fetch(endpoint, {
        method: "POST",
        cache: "no-store",
        credentials: "same-origin",
        headers,
      });
      if (!response.ok) throw new Error(`Enrichment service returned ${response.status}`);
      const progress = await response.json();
      if (activeRunId !== runId || isUnloading) return;
      const stopped = PAPERS_TERMINAL_STATUSES.has(progress.status);
      if ((step + 1) % PAPERS_ENRICHMENT_REFRESH_EVERY === 0 || stopped) {
        await refreshPapersDossier(run, runId);
      }
      if (stopped) {
        setPapersEnrichmentStatus(
          progress.status === "complete"
            ? "Bibliometric enrichment finished. Paper pages and Excel are updated."
            : "Enrichment paused; saved metrics remain available and will resume when this topic is opened again."
        );
        return;
      }
      setPapersEnrichmentStatus(`Enriching saved paper metrics (${step + 1} batches); click Download Excel when ready.`);
    } catch (error) {
      if (activeRunId === runId && !isUnloading) {
        setPapersEnrichmentStatus(`Enrichment paused: ${error.message}. Saved metrics remain available.`);
      }
      return;
    }
  }
}

// Continue bounded, saved enrichment in a dedicated worker so tab switching never freezes it.
function enrichPapersRun(run, runId) {
  if (!runId || activeRunId !== runId || isUnloading) return;
  if (papersEnrichmentWorker && papersEnrichmentRunId === runId) return;
  stopPapersEnrichmentWorker();

  if (typeof Worker === "undefined") {
    void enrichPapersFallback(run, runId);
    return;
  }

  let worker;
  try {
    worker = new Worker(PAPERS_ENRICHMENT_WORKER_URL);
  } catch (_) {
    void enrichPapersFallback(run, runId);
    return;
  }

  papersEnrichmentWorker = worker;
  papersEnrichmentRunId = runId;

  worker.onmessage = async event => {
    const data = event?.data;
    if (!data || data.runId !== runId || activeRunId !== runId || isUnloading) return;

    if (data.type === "progress") {
      const done = data.progress?.completed ?? 0;
      const total = data.progress?.total ?? 0;
      setPapersEnrichmentStatus(
        total > 0
          ? `Enriching bibliometrics (authors ${done}/${total})… Click Download Excel anytime.`
          : `Enriching saved paper metrics (${(data.step ?? 0) + 1} batches); click Download Excel when ready.`
      );
      return;
    }
    if (data.type === "refresh") {
      try {
        await refreshPapersDossier(run, runId);
      } catch (_) {
        // Keep enrichment running; next refresh or manual reload will update the view.
      }
      return;
    }
    if (data.type === "done") {
      stopPapersEnrichmentWorker();
      try {
        await refreshPapersDossier(run, runId);
      } catch (_) {
        // Saved metrics remain available on the server.
      }
      setPapersEnrichmentStatus("Bibliometric enrichment finished. Paper pages and Excel are updated.");
      return;
    }
    if (data.type === "paused") {
      stopPapersEnrichmentWorker();
      setPapersEnrichmentStatus(
        data.reason === "cancelled"
          ? "Enrichment paused. Saved metrics remain available."
          : "Enrichment paused; saved metrics remain available and will resume when this topic is opened again."
      );
      return;
    }
    if (data.type === "error") {
      stopPapersEnrichmentWorker();
      setPapersEnrichmentStatus(`Enrichment paused: ${data.message}. Saved metrics remain available.`);
    }
  };

  worker.onerror = () => {
    if (papersEnrichmentWorker !== worker) return;
    stopPapersEnrichmentWorker();
    if (activeRunId === runId && !isUnloading) {
      void enrichPapersFallback(run, runId);
    }
  };

  worker.postMessage({
    type: "start",
    runId,
    csrfToken: _readCsrfCookie(),
    maxSteps: PAPERS_ENRICHMENT_MAX_STEPS,
    stepsPerBatch: PAPERS_ENRICHMENT_STEPS_PER_BATCH,
    refreshEvery: PAPERS_ENRICHMENT_REFRESH_EVERY,
  });
}
