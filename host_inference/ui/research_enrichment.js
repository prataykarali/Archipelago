"use strict";

// Continue bounded, saved enrichment as soon as the papers result page opens.
async function enrichPapersRun(run, runId) {
  const endpoint = `/api/research/intelligence/runs/${encodeURIComponent(runId)}/inventory-step?steps=4`;
  for (let step = 0; step < 40 && activeRunId === runId && !isUnloading; step++) {
    try {
      const response = await fetch(endpoint, { method: 'POST', cache: 'no-store' });
      if (!response.ok) throw new Error(`Enrichment service returned ${response.status}`);
      const progress = await response.json();
      if (activeRunId !== runId || isUnloading) return;
      const stopped = ['complete', 'PROVIDER_UNAVAILABLE', 'BUDGET_EXHAUSTED', 'budget_exhausted'].includes(progress.status);
      if (step % 4 === 3 || stopped) {
        const refreshed = await s5Json(`/api/research/intelligence/runs/${encodeURIComponent(runId)}/dossier`);
        if (activeRunId !== runId || isUnloading) return;
        renderRun(run, refreshed);
        void prepareResearchExcelLink(
          s5('excel-link'),
          `/api/research/intelligence/runs/${encodeURIComponent(runId)}/xlsx?mode=standard`,
          `archipelago-research-${runId.slice(0, 8)}-bibliometrics.xlsx`,
          s5('provider-status')
        );
      }
      if (stopped) {
        s5('intelligence-status').textContent = progress.status === 'complete'
          ? 'Bibliometric enrichment finished. Paper pages and Excel are updated.'
          : 'Enrichment paused; saved metrics remain available and will resume when this topic is opened again.';
        return;
      }
      s5('intelligence-status').textContent = `Enriching saved paper metrics (${step + 1} batches); the Excel download updates as values arrive.`;
    } catch (error) {
      if (activeRunId === runId && !isUnloading) s5('intelligence-status').textContent = `Enrichment paused: ${error.message}. Saved metrics remain available.`;
      return;
    }
  }
}
