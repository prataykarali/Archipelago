"use strict";

const DEFAULT_MAX_STEPS = 40;
const DEFAULT_STEPS_PER_BATCH = 4;
const DEFAULT_REFRESH_EVERY = 4;
const TERMINAL_STATUSES = new Set([
  "complete",
  "PROVIDER_UNAVAILABLE",
  "provider_unavailable",
  "unavailable",
  "rate_limited",
  "BUDGET_EXHAUSTED",
  "budget_exhausted",
]);

let activeController = null;
let stopRequested = false;
let activeToken = 0;

function abortActiveRequest() {
  if (!activeController) return;
  try { activeController.abort(); } catch (_) {}
  activeController = null;
}

function normalizePositiveInt(value, fallback) {
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : fallback;
}

async function runEnrichmentLoop(config, token) {
  const runId = typeof config.runId === "string" ? config.runId.trim() : "";
  if (!runId) {
    self.postMessage({ type: "error", runId: "", message: "Missing runId." });
    return;
  }

  const maxSteps = normalizePositiveInt(config.maxSteps, DEFAULT_MAX_STEPS);
  const stepsPerBatch = normalizePositiveInt(config.stepsPerBatch, DEFAULT_STEPS_PER_BATCH);
  const refreshEvery = normalizePositiveInt(config.refreshEvery, DEFAULT_REFRESH_EVERY);
  const endpoint = `/api/research/intelligence/runs/${encodeURIComponent(runId)}/inventory-step?steps=${stepsPerBatch}`;
  let lastProgress = null;

  for (let step = 0; step < maxSteps; step += 1) {
    if (stopRequested || token !== activeToken) {
      if (token === activeToken) self.postMessage({ type: "paused", runId, progress: lastProgress, reason: "cancelled" });
      return;
    }

    const controller = new AbortController();
    activeController = controller;
    try {
      const reqHeaders = { "X-Requested-With": "fetch" };
      if (config.csrfToken) reqHeaders["X-CSRF-Token"] = String(config.csrfToken);
      const response = await fetch(endpoint, {
        method: "POST",
        cache: "no-store",
        credentials: "same-origin",
        headers: reqHeaders,
        signal: controller.signal,
      });
      if (activeController === controller) activeController = null;
      if (response.status === 401) {
        self.postMessage({
          type: "error",
          runId,
          authRequired: true,
          message: "Session expired. Please sign in again to continue enrichment.",
        });
        return;
      }
      if (!response.ok) throw new Error(`Enrichment service returned ${response.status}`);
      const progress = await response.json();
      lastProgress = progress;

      if (stopRequested || token !== activeToken) {
        if (token === activeToken) self.postMessage({ type: "paused", runId, progress, reason: "cancelled" });
        return;
      }

      const status = String(progress?.status || "");
      const isTerminal = TERMINAL_STATUSES.has(status);
      self.postMessage({ type: "progress", runId, step, progress });
      if (!isTerminal && (step + 1) % refreshEvery === 0) {
        self.postMessage({ type: "refresh", runId, step, progress });
      }
      if (status === "complete") {
        self.postMessage({ type: "done", runId, progress });
        return;
      }
      if (isTerminal) {
        self.postMessage({ type: "paused", runId, progress, reason: status });
        return;
      }
    } catch (error) {
      if (activeController === controller) activeController = null;
      if (token !== activeToken) return;
      if (stopRequested || error?.name === "AbortError") {
        self.postMessage({ type: "paused", runId, progress: lastProgress, reason: "cancelled" });
        return;
      }
      const message = error instanceof Error ? error.message : String(error || "Unknown error");
      self.postMessage({ type: "error", runId, message });
      return;
    }
  }

  if (token === activeToken) {
    self.postMessage({ type: "paused", runId, progress: lastProgress, reason: "batch_limit" });
  }
}

self.onmessage = (event) => {
  const data = event?.data;
  if (!data || typeof data !== "object") return;
  if (data.type === "stop") {
    stopRequested = true;
    abortActiveRequest();
    return;
  }
  if (data.type === "start") {
    stopRequested = false;
    activeToken += 1;
    abortActiveRequest();
    void runEnrichmentLoop(data, activeToken);
  }
};
