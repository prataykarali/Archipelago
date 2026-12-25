"use strict";

const boundResearchExcelLinks = new WeakSet();
const boundResearchExcelConfigs = new WeakMap();
const trackedExportControllers = new Set();
const linkExportControllers = new WeakMap();
const trackedExportUrls = new Set();
const RESEARCH_EXPORT_SCHEMA = "bibliometric83.v2";
const RESEARCH_EXPORT_SCHEMAS = new Set(["bibliometric83.v2", "bibliometric30.v1"]);
const EXPORT_REVOKE_DELAY_MS = 10000;

function abortLinkResearchExport(link) {
  const controller = link ? linkExportControllers.get(link) : null;
  if (!controller) return;
  linkExportControllers.delete(link);
  trackedExportControllers.delete(controller);
  try {
    controller.abort();
  } catch (_) {}
}

function revokeResearchExportUrl(url) {
  if (!url) return;
  trackedExportUrls.delete(url);
  try {
    URL.revokeObjectURL(url);
  } catch (_) {}
}

function abortActiveResearchExport() {
  for (const controller of Array.from(trackedExportControllers)) {
    trackedExportControllers.delete(controller);
    try {
      controller.abort();
    } catch (_) {}
  }
}

function cleanupResearchExports() {
  abortActiveResearchExport();
  for (const controller of Array.from(trackedExportControllers)) {
    try {
      controller.abort();
    } catch (_) {}
  }
  trackedExportControllers.clear();
  for (const url of Array.from(trackedExportUrls)) {
    revokeResearchExportUrl(url);
  }
}

window.addEventListener("pagehide", cleanupResearchExports);
window.addEventListener("beforeunload", cleanupResearchExports);

function triggerBlobDownload(url, filename) {
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename || "archipelago-research-bibliometrics.xlsx";
  anchor.style.display = "none";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
}

async function downloadResearchExcel(link) {
  const config = boundResearchExcelConfigs.get(link);
  if (!link || !config?.endpoint) return;

  abortLinkResearchExport(link);
  const controller = new AbortController();
  linkExportControllers.set(link, controller);
  trackedExportControllers.add(controller);

  const generation = String(Number(link.dataset.exportGeneration || 0) + 1);
  link.dataset.exportGeneration = generation;
  const defaultLabel = link.dataset.defaultLabel || link.textContent || "Download paper data (Excel)";
  link.dataset.defaultLabel = defaultLabel;
  link.setAttribute("aria-disabled", "true");
  link.setAttribute("aria-busy", "true");
  link.textContent = "Preparing Excel…";

  try {
    const response = await fetch(config.endpoint, {
      cache: "no-store",
      credentials: "same-origin",
      signal: controller.signal,
    });
    if (response.status === 401 || response.status === 403) {
      throw new Error("Your session has expired or lacks permission for this workbook. Please sign in again.");
    }
    if (!response.ok) throw new Error(`Excel export failed (${response.status})`);
    const schema = response.headers.get("X-Archipelago-Export-Schema");
    const expectedSchema = config.expectedSchema;
    if (expectedSchema ? schema !== expectedSchema : !RESEARCH_EXPORT_SCHEMAS.has(schema)) {
      throw new Error("This export is outdated. Refresh the Research page and retry.");
    }
    const workbook = await response.blob();
    const signature = new Uint8Array(await workbook.slice(0, 2).arrayBuffer());
    if (signature[0] !== 0x50 || signature[1] !== 0x4b) {
      throw new Error("The export response was not an Excel workbook.");
    }
    if (link.dataset.exportGeneration !== generation) return;

    const url = URL.createObjectURL(workbook);
    trackedExportUrls.add(url);
    triggerBlobDownload(url, config.filename);
    setTimeout(() => revokeResearchExportUrl(url), EXPORT_REVOKE_DELAY_MS);
    link.textContent = defaultLabel;
  } catch (error) {
    if (error?.name === "AbortError" || link.dataset.exportGeneration !== generation) {
      if (link.dataset.exportGeneration === generation) link.textContent = defaultLabel;
      return;
    }
    link.textContent = "Retry Excel download";
    if (config.statusEl) {
      config.statusEl.textContent = error.message || "Could not prepare the Excel workbook.";
    }
  } finally {
    trackedExportControllers.delete(controller);
    if (linkExportControllers.get(link) === controller) {
      linkExportControllers.delete(link);
    }
    if (link.dataset.exportGeneration === generation) {
      link.removeAttribute("aria-disabled");
      link.removeAttribute("aria-busy");
    }
  }
}

function bindResearchExcelButton(link, url, filename, statusEl, expectedSchema) {
  if (!link || !url) return;
  if (!link.dataset.defaultLabel) {
    link.dataset.defaultLabel = link.textContent || "Download paper data (Excel)";
  }
  link.href = url;
  boundResearchExcelConfigs.set(link, { endpoint: url, filename, statusEl, expectedSchema });
  if (boundResearchExcelLinks.has(link)) return;
  boundResearchExcelLinks.add(link);
  link.addEventListener("click", event => {
    event.preventDefault();
    void downloadResearchExcel(link);
  });
}

function prepareResearchExcelLink(link, endpoint, filename, status) {
  bindResearchExcelButton(link, endpoint, filename, status);
}
