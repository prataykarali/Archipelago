const topicEl = id => document.getElementById(id);
const TOPIC_PREVIEW_CHARS = 260;
const TOPIC_SHOW_SECTIONS = 5;
const METRIC_SHEETS = ['AUTHORS', 'PUBLICATIONS', 'PAPERS'];

function topicLink(label, href, className = '') {
  const link = document.createElement('a');
  link.textContent = label;
  link.href = href;
  link.className = className;
  return link;
}

function topicStat(label, value, icon) {
  const card = document.createElement('div'); card.className = 'topic-stat';
  const symbol = document.createElement('span'); symbol.textContent = icon;
  const copy = document.createElement('div');
  const name = document.createElement('small'); name.textContent = label;
  const count = document.createElement('strong'); count.textContent = String(value);
  copy.append(name, count); card.append(symbol, copy); return card;
}

function topicBars(target, entries) {
  const max = Math.max(1, ...entries.map(([, count]) => count));
  for (const [label, count] of entries) {
    const row = document.createElement('div'); row.className = 'topic-bar-row';
    const name = document.createElement('span'); name.textContent = label.replaceAll('_', ' ');
    const track = document.createElement('div'); track.className = 'topic-bar-track';
    const fill = document.createElement('i'); fill.style.width = `${Math.round(100 * count / max)}%`;
    track.append(fill);
    const number = document.createElement('strong'); number.textContent = String(count);
    row.append(name, track, number); target.append(row);
  }
  if (!entries.length) target.textContent = 'No source data reported yet.';
}

function paperCard(paper, index) {
  const card = document.createElement('article'); card.className = 'topic-paper-card';
  const head = document.createElement('div'); head.className = 'topic-paper-head';
  const number = document.createElement('span'); number.className = 'topic-paper-number'; number.textContent = String(index + 1).padStart(2, '0');
  const title = topicLink(paper.title, `/research/paper?key=${encodeURIComponent(paper.key)}`, 'topic-paper-title');
  head.append(number, title); card.append(head);
  const authors = document.createElement('p'); authors.className = 'topic-paper-authors';
  authors.textContent = [paper.authors.join(', '), paper.venue, paper.year].filter(Boolean).join(' · ') || paper.provider;
  card.append(authors);
  const badges = document.createElement('div'); badges.className = 'topic-paper-badges';
  const status = paper.extraction_state === 'QUOTE_VERIFIED' ? '✓ PDF quote verified'
    : paper.extraction_state === 'ABSTRACT_EXTRACTED' ? 'Abstract extraction'
    : paper.access_state === 'FULLTEXT_EXTRACTED' ? '✓ Indra OCR · quote checked'
    : 'Metadata only';
  for (const label of [status, `${paper.observed_fields} reported fields`, `${paper.quoted_facts} quoted facts`, paper.citation_count === null ? '' : `${paper.citation_count} citations`]) {
    if (!label) continue;
    const badge = document.createElement('span'); badge.textContent = label; badges.append(badge);
  }
  card.append(badges);
  if (paper.abstract) { const abstract = document.createElement('p'); abstract.className = 'topic-paper-abstract'; abstract.textContent = paper.abstract.slice(0, TOPIC_PREVIEW_CHARS) + (paper.abstract.length > TOPIC_PREVIEW_CHARS ? '…' : ''); card.append(abstract); }
  const foot = document.createElement('div'); foot.className = 'topic-paper-foot';
  for (const section of paper.sections.slice(0, TOPIC_SHOW_SECTIONS)) { const tag = document.createElement('span'); tag.textContent = section.replaceAll('_', ' '); foot.append(tag); }
  foot.append(topicLink('Open complete paper OKF →', `/research/paper?key=${encodeURIComponent(paper.key)}`));
  card.append(foot); return card;
}

function renderTopic(data) {
  topicEl('topic-title').textContent = data.topic;
  topicEl('topic-breadcrumb').textContent = data.topic;
  const extraction = data.extraction_states || {};
  topicEl('topic-status').textContent = `${data.paper_count} active papers saved from hosted provider intake. ${extraction.ABSTRACT_EXTRACTED || 0} carry abstract-backed methods, datasets and results. Select a paper for its full evidence-aware OKF.`;
  // The graph resolves topic IDs from its own index; link to the full atlas.
  topicEl('topic-actions').append(topicLink('Explore full graph ↗', '/research/topics', 'topic-action'), topicLink('Search another topic', '/research', 'topic-action secondary'));
  const states = data.access_states;
  topicEl('topic-stats').append(
    topicStat('Saved papers', data.paper_count, '▤'),
    topicStat('PDF quote verified', (extraction.QUOTE_VERIFIED || 0) + (states.FULLTEXT_EXTRACTED || 0), '✦'),
    topicStat('Abstract extraction', extraction.ABSTRACT_EXTRACTED || 0, '◌'),
    topicStat('Metadata only', extraction.METADATA_ONLY || 0, '▣')
  );
  topicBars(topicEl('topic-coverage'), Object.entries(data.section_coverage).sort((a, b) => b[1] - a[1]));
  topicBars(topicEl('topic-years'), Object.entries(data.publication_years));
  topicBars(topicEl('topic-providers'), Object.entries(data.providers).sort((a, b) => b[1] - a[1]));
  topicEl('topic-paper-count').textContent = `${data.paper_count} papers`;
  const list = topicEl('topic-paper-list');
  if (!data.paper_count) { const empty = document.createElement('p'); empty.className = 'topic-empty'; empty.textContent = 'No papers are saved for this topic yet. Search the topic on the Research page to fetch source-linked records.'; list.append(empty); }
  data.papers.forEach((paper, index) => list.append(paperCard(paper, index)));
}

function renderMetricTable(name, data) {
  const columns = data.headers;
  const section = document.createElement('section');
  const title = document.createElement('h3');
  title.textContent = `${name} (${data.rows.length} rows, first 5 shown)`;
  section.append(title);
  const scroll = document.createElement('div');
  scroll.className = 'topic-metric-scroll';
  const table = document.createElement('table');
  const head = document.createElement('thead');
  const heading = document.createElement('tr');
  columns.forEach(column => { const cell = document.createElement('th'); cell.textContent = column; heading.append(cell); });
  head.append(heading);
  const body = document.createElement('tbody');
  data.rows.slice(0, 5).forEach(row => {
    const tr = document.createElement('tr');
    columns.forEach((_, index) => {
      const cell = document.createElement('td');
      const value = row.values[index];
      cell.textContent = value === null || value === undefined ? '—' : String(value);
      tr.append(cell);
    });
    body.append(tr);
  });
  table.append(head, body); scroll.append(table); section.append(scroll);
  return section;
}

async function loadTopicBibliometrics(topic) {
  const status = topicEl('topic-bibliometrics-status');
  const actions = topicEl('topic-bibliometrics-actions');
  const preview = topicEl('topic-bibliometrics-preview');
  const searchUrl = `/research/papers?topic=${encodeURIComponent(topic)}`;
  try {
    const response = await fetch('/api/research/intelligence/runs', { cache: 'no-store' });
    if (!response.ok) throw new Error('Saved research runs are unavailable.');
    const runs = (await response.json()).runs || [];
    const match = runs.find(run => String(run.topic || '').trim().toLowerCase() === topic.toLowerCase());
    if (!match) {
      status.textContent = 'No saved bibliometric workbook for this topic yet.';
      actions.append(topicLink('Fetch scholarly metrics', searchUrl, 'topic-action'));
      return;
    }
    const runId = encodeURIComponent(match.run_id);
    const result = await fetch(`/api/research/intelligence/runs/${runId}/preview`, { cache: 'no-store' });
    if (!result.ok) throw new Error('The saved workbook preview is unavailable.');
    const data = await result.json();
    status.textContent = `Saved research run from ${data.retrieved_at}. Blank metrics were not reported by connected providers.`;
    actions.append(
      topicLink('Download 83-metric workbook', `/api/research/intelligence/runs/${runId}/xlsx`, 'topic-action'),
      topicLink('Open research run', `/research/papers?run=${runId}`, 'topic-action secondary')
    );
    for (const name of METRIC_SHEETS) preview.append(renderMetricTable(name, data.sheets[name]));
  } catch (error) {
    status.textContent = error.message;
    actions.append(topicLink('Search this topic', searchUrl, 'topic-action'));
  }
}

window.addEventListener('load', async () => {
  const params = new URLSearchParams(location.search);
  if (params.has('run') || params.has('example')) return;
  if (!await window.archipelagoResearchReady) return;
  const topic = params.get('name')?.trim() || '';
  topicEl('topic-title').textContent = topic;
  topicEl('topic-breadcrumb').textContent = topic;
  if (topic.length < 3) {
    const status = topicEl('topic-status');
    if (status) status.textContent = 'Choose a topic from the research graph.';
    return;
  }
  try {
    const response = await fetch(`/api/research/intake/topic-overview?topic=${encodeURIComponent(topic)}`, { cache: 'no-store' });
    if (!response.ok) throw new Error('The saved topic could not be loaded.');
    renderTopic(await response.json());
  } catch (error) {
    const status = topicEl('topic-status');
    if (status) status.textContent = `Saved papers for this topic could not be loaded (${error.message}). Retry after refreshing the page.`;
  }
  await loadTopicBibliometrics(topic);
});
