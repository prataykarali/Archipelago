window.archipelagoResearchReady = new Promise(resolve => {
  const runAuthCheck = async () => {
    await window.archipelagoAuthReady;
    resolve(await window.archipelagoAuthorizePage(['student', 'faculty', 'librarian', 'administrator']));
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', runAuthCheck, { once: true });
  } else {
    void runAuthCheck();
  }
});

window.archipelagoResearchCounts = async ({ background = false, signal } = {}) => {
  const headers = background ? { 'X-Background-Poll': '1' } : undefined;
  const [graphResponse, intakeResponse] = await Promise.all([
    fetch('/api/research/graph/papers', { cache: 'no-store', headers, signal }),
    fetch('/api/research/intake/metrics', { cache: 'no-store', headers, signal })
  ]);
  if (!graphResponse.ok || !intakeResponse.ok) throw new Error('Research counts are unavailable.');
  const graph = await graphResponse.json();
  const intake = await intakeResponse.json();
  return { graph, intake };
};
