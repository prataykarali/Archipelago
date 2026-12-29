// D11-B-UX: Dynamic Welcome Card, Shuffled Suggestions & Corpus Profile Awareness.
// Clean, restrained dark-purple welcome card backed by GET /api/chat/suggestions
// with graceful client-side fallback when the endpoint is unavailable.

const VISIBLE_SUGGESTION_COUNT = 5;
const MIN_SUGGESTION_COUNT = 4;

const FALLBACK_SUGGESTED_QUESTIONS = [
    'Explain virtual memory paging vs segmentation in OSTEP.',
    'Compare B-Trees and LSM-Trees in database storage engines.',
    'Explain the main components of retrieval augmented generation (RAG).',
    'Compare TCP Reno and BBR congestion control in high-throughput networks.',
    'How does the Linux Completely Fair Scheduler choose processes to run?',
    'How do write-ahead logging protocols preserve durability during database recovery?',
    'Explain singular value decomposition and its relation to eigenvalues.',
    'What are the risks of branch prediction and speculative execution?',
    'How does base-and-bounds address translation protect process memory?',
    'How do multi-level page tables reduce page table memory overhead?',
];

const _welcomeState = {
    areas: [],
    transparency: null,
    pool: FALLBACK_SUGGESTED_QUESTIONS.slice(),
    shown: [],
    shuffleCount: 0,
    loadedFromServer: false,
};

function _escapeText(value) {
    return String(value ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function isOpenAccessProfile(payload) {
    if (!payload || typeof payload !== 'object') return false;
    if (payload.open_access_only === true || payload.openAccessOnly === true) return true;
    if (payload.pearson_enabled === false || payload.pearsonEnabled === false) return true;
    const rawProfile = String(
        payload.access_profile
        || payload.corpus_profile
        || payload.corpusProfile
        || payload.profile
        || payload.deployment_profile
        || ''
    ).toLowerCase().trim();
    if (rawProfile && (rawProfile.includes('open_access') || rawProfile.includes('open-access') || rawProfile === 'sigir')) {
        return true;
    }
    return false;
}

function applyCorpusProfileUi(payload) {
    if (typeof document === 'undefined' || !payload || typeof payload !== 'object') return false;
    const hasExplicitFlag = (
        'access_profile' in payload
        || 'open_access_only' in payload
        || 'openAccessOnly' in payload
        || 'pearson_enabled' in payload
        || 'pearsonEnabled' in payload
        || 'corpus_profile' in payload
        || 'corpusProfile' in payload
        || 'profile' in payload
        || 'deployment_profile' in payload
    );
    if (!hasExplicitFlag) return Boolean(typeof window !== 'undefined' && window.ARCHIPELAGO_OPEN_ACCESS_ONLY);

    const openAccess = isOpenAccessProfile(payload);
    if (typeof window !== 'undefined') {
        window.ARCHIPELAGO_OPEN_ACCESS_ONLY = openAccess;
    }
    document.documentElement.dataset.corpusProfile = openAccess ? 'open_access' : 'institutional';

    const pearsonFilterBtns = document.querySelectorAll('[data-type-filter="library_pearson"], .pearson-only-ui');
    pearsonFilterBtns.forEach((el) => {
        el.classList.toggle('hidden', openAccess);
        if (openAccess) {
            el.setAttribute('aria-hidden', 'true');
        } else {
            el.removeAttribute('aria-hidden');
        }
    });

    if (openAccess && typeof window !== 'undefined') {
        const allTypeBtn = document.querySelector('#type-filter [data-type-filter="all"]');
        const pearsonBtn = document.querySelector('#type-filter [data-type-filter="library_pearson"]');
        if (pearsonBtn && pearsonBtn.classList.contains('bg-accentCyan/30') && allTypeBtn) {
            allTypeBtn.click();
        }
        if (typeof window.displayBooks === 'function') {
            try { window.displayBooks(); } catch (_) {}
        }
    }
    return openAccess;
}

function normalizeSuggestionsPayload(payload) {
    const rawAreas = Array.isArray(payload?.knowledge_areas)
        ? payload.knowledge_areas
        : Array.isArray(payload?.areas)
            ? payload.areas
            : Array.isArray(payload?.domains)
                ? payload.domains
                : [];

    const areas = [];
    const seenArea = new Set();
    for (const item of rawAreas) {
        const label = typeof item === 'string'
            ? item.trim()
            : String(item?.label || item?.name || item?.title || '').trim();
        if (!label) continue;
        const key = label.toLowerCase();
        if (seenArea.has(key)) continue;
        seenArea.add(key);
        const count = typeof item === 'object' && item !== null
            ? (item.concept_count ?? item.count ?? item.documents ?? null)
            : null;
        areas.push(count != null && Number.isFinite(Number(count)) && Number(count) > 0
            ? `${label} (${Number(count)})`
            : label);
    }

    const rawQuestions = Array.isArray(payload?.suggested_questions)
        ? payload.suggested_questions
        : Array.isArray(payload?.questions)
            ? payload.questions
            : Array.isArray(payload?.suggestions)
                ? payload.suggestions
                : [];

    const questions = [];
    const seenQ = new Set();
    const openAccess = isOpenAccessProfile(payload);
    for (const item of rawQuestions) {
        const text = typeof item === 'string'
            ? item.trim()
            : String(item?.query || item?.question || item?.text || item?.prompt || item?.label || '').trim();
        if (!text) continue;
        if (openAccess && /\bpearson\b/i.test(text)) continue;
        const key = text.toLowerCase();
        if (seenQ.has(key)) continue;
        seenQ.add(key);
        questions.push(text);
    }

    return {
        areas,
        transparency: payload?.corpus_transparency && typeof payload.corpus_transparency === 'object'
            ? payload.corpus_transparency
            : null,
        questions: questions.length ? questions : FALLBACK_SUGGESTED_QUESTIONS.slice(),
        openAccess,
    };
}

function pickShuffledQuestions(pool, count = VISIBLE_SUGGESTION_COUNT, previous = [], seed = null) {
    const cleanPool = Array.isArray(pool) ? pool.filter((q) => typeof q === 'string' && q.trim()) : [];
    if (!cleanPool.length) return [];
    if (cleanPool.length === 1) return [cleanPool[0]];
    const targetCount = Math.min(cleanPool.length, Math.max(MIN_SUGGESTION_COUNT, Number(count) || VISIBLE_SUGGESTION_COUNT));

    const prevSet = new Set((previous || []).map((q) => String(q).toLowerCase()));
    const fresh = cleanPool.filter((q) => !prevSet.has(q.toLowerCase()));
    const rest = cleanPool.filter((q) => prevSet.has(q.toLowerCase()));

    let stateSeed = Number.isFinite(Number(seed)) && seed !== null ? (Number(seed) >>> 0) || 1 : null;
    const nextRand = () => {
        if (stateSeed === null) return Math.random();
        stateSeed = (stateSeed * 1664525 + 1013904223) >>> 0;
        return stateSeed / 4294967296;
    };

    const shuffleArr = (arr) => {
        const copy = arr.slice();
        for (let i = copy.length - 1; i > 0; i -= 1) {
            const j = Math.floor(nextRand() * (i + 1));
            [copy[i], copy[j]] = [copy[j], copy[i]];
        }
        return copy;
    };

    const ordered = fresh.length ? [...shuffleArr(fresh), ...shuffleArr(rest)] : shuffleArr(cleanPool);
    return ordered.slice(0, targetCount);
}

function _renderCorpusTransparencyHtml(transparency) {
    if (!transparency || typeof transparency !== 'object') return '';
    const leg = transparency.legacy_candidate_corpus || {};
    const v5 = transparency.v5_candidate_corpus || {};
    const eq = Number(transparency.evidence_qualified_passages ?? 0);
    const se = Number(transparency.serving_eligible_passages ?? 0);
    const ge = Number(transparency.accepted_semantic_edges ?? 0);
    return `
        <div class="welcome-corpus-scope mt-3 rounded-xl border border-white/10 bg-black/30 p-3 text-left text-[11px] text-slate-300 leading-relaxed" data-testid="welcome-corpus-transparency">
            <div class="font-mono text-[10px] uppercase tracking-wider text-purple-300 mb-1.5">Research Corpus &amp; Eligibility Scope</div>
            <div class="flex flex-wrap gap-1.5 font-mono text-[10px] mb-1.5">
                <span class="px-2 py-0.5 rounded bg-slate-800 border border-slate-600/60 text-slate-200">Legacy Active: ${_escapeText(leg.passages ?? 364)}p / ${_escapeText(leg.documents ?? 7)} docs</span>
                <span class="px-2 py-0.5 rounded bg-violet-950/70 border border-violet-500/40 text-violet-200">V5 Candidate: ${_escapeText(v5.candidate_passages ?? 23352)}p / ${_escapeText(v5.declared_pdfs ?? 105)} PDFs</span>
                <span class="px-2 py-0.5 rounded bg-amber-950/70 border border-amber-500/40 text-amber-200">Evidence-Qualified: ${_escapeText(eq)}</span>
                <span class="px-2 py-0.5 rounded bg-rose-950/70 border border-rose-500/40 text-rose-200">Serving-Eligible: ${_escapeText(se)}</span>
                <span class="px-2 py-0.5 rounded bg-rose-950/70 border border-rose-500/40 text-rose-200">Accepted Graph Edges: ${_escapeText(ge)}</span>
            </div>
            <p class="text-[10px] text-slate-400">${_escapeText(transparency.notice || '')}</p>
        </div>
    `;
}

function renderWelcomeSuggestionsCard(areas, questions, transparency = _welcomeState.transparency) {
    if (typeof document === 'undefined') return null;
    const host = document.getElementById('welcome-suggestions-card');
    if (!host) return null;

    const visibleAreas = (areas || []).slice(0, 12);
    const visibleQuestions = (questions && questions.length ? questions : FALLBACK_SUGGESTED_QUESTIONS)
        .slice(0, VISIBLE_SUGGESTION_COUNT);

    _welcomeState.shown = visibleQuestions.slice();

    const areasHtml = visibleAreas
        .map((area, idx) => {
            const cleanName = String(area)
                .replace(/\s*\(\d+\)\s*$/, '')
                .replace(/\s*[—-]\s*\d+\s+.*$/i, '')
                .trim();
            return `
            <li class="welcome-area-item">
                <span class="welcome-area-index">${idx + 1})</span>
                <span class="welcome-area-label">${_escapeText(cleanName)}</span>
            </li>
        `;
        })
        .join('');

    const pillsHtml = visibleQuestions
        .map((q) => `
            <button type="button" class="welcome-question-pill" data-suggested-question="${_escapeText(q)}">
                <span class="welcome-question-text">${_escapeText(q)}</span>
                <i class="fa-solid fa-arrow-right welcome-question-arrow" aria-hidden="true"></i>
            </button>
        `)
        .join('');

    const areasSectionHtml = visibleAreas.length
        ? `
        <div class="welcome-card-section">
            <div class="welcome-card-eyebrow">Available knowledge areas</div>
            <ol class="welcome-areas-list" aria-label="Available knowledge areas">
                ${areasHtml}
            </ol>
        </div>
        <hr class="welcome-card-divider" aria-hidden="true">`
        : '';

    host.innerHTML = `
        ${areasSectionHtml}
        <div class="welcome-card-section">
            <div class="welcome-suggestions-header">
                <span class="welcome-suggestions-title">Suggested questions</span>
                <button type="button" id="shuffle-suggestions-btn" class="welcome-shuffle-btn"
                        aria-label="Shuffle suggested questions" title="Shuffle suggested questions">
                    <i class="fa-solid fa-shuffle" aria-hidden="true"></i>
                    <span>Shuffle</span>
                </button>
            </div>
            <div class="welcome-questions-stack" id="suggest-grid" role="list">
                ${pillsHtml}
            </div>
        </div>
    `;

    host.querySelectorAll('.welcome-question-pill').forEach((btn) => {
        btn.addEventListener('click', () => {
            const q = btn.getAttribute('data-suggested-question') || '';
            if (q && typeof window !== 'undefined' && typeof window.autoPrompt === 'function') {
                window.autoPrompt(q);
            }
        });
    });

    const shuffleBtn = host.querySelector('#shuffle-suggestions-btn');
    if (shuffleBtn) {
        shuffleBtn.addEventListener('click', () => {
            shuffleWelcomeSuggestions();
        });
    }
    return host;
}

async function shuffleWelcomeSuggestions() {
    _welcomeState.shuffleCount += 1;
    const shuffleBtn = typeof document !== 'undefined' ? document.getElementById('shuffle-suggestions-btn') : null;
    if (shuffleBtn) shuffleBtn.disabled = true;

    try {
        if (_welcomeState.loadedFromServer && typeof fetch === 'function') {
            const seed = Date.now() + _welcomeState.shuffleCount;
            const res = await fetch(`/api/chat/suggestions?seed=${seed}&count=${VISIBLE_SUGGESTION_COUNT}`, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
            });
            if (res.ok) {
                const payload = await res.json();
                applyCorpusProfileUi(payload);
                const norm = normalizeSuggestionsPayload(payload);
                _welcomeState.areas = norm.areas;
                _welcomeState.transparency = norm.transparency;
                _welcomeState.pool = norm.questions;
                const picked = pickShuffledQuestions(norm.questions, VISIBLE_SUGGESTION_COUNT, _welcomeState.shown);
                renderWelcomeSuggestionsCard(_welcomeState.areas, picked, _welcomeState.transparency);
                return;
            }
        }
    } catch (_) {
        // Fall through to client-side shuffle
    } finally {
        if (shuffleBtn) shuffleBtn.disabled = false;
    }

    const picked = pickShuffledQuestions(_welcomeState.pool, VISIBLE_SUGGESTION_COUNT, _welcomeState.shown);
    renderWelcomeSuggestionsCard(_welcomeState.areas, picked);
}

async function loadWelcomeSuggestions() {
    if (typeof document === 'undefined') return;
    // Render immediate fallback so welcome screen is never blank while loading
    const initial = pickShuffledQuestions(_welcomeState.pool, VISIBLE_SUGGESTION_COUNT, []);
    renderWelcomeSuggestionsCard(_welcomeState.areas, initial);

    if (typeof fetch !== 'function') return;
    try {
        const res = await fetch('/api/chat/suggestions', {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
        });
        if (res.ok) {
            const payload = await res.json();
            _welcomeState.loadedFromServer = true;
            applyCorpusProfileUi(payload);
            const norm = normalizeSuggestionsPayload(payload);
            _welcomeState.areas = norm.areas;
            _welcomeState.transparency = norm.transparency;
            _welcomeState.pool = norm.questions;
        }
    } catch (_) {
        // Graceful client fallback already rendered
    }
    if (!_welcomeState.areas.length) {
        try {
            const libRes = await fetch('/api/library/data', { cache: 'no-store' });
            if (libRes.ok) {
                const lib = await libRes.json();
                const doms = Array.isArray(lib?.open_access_domains) ? lib.open_access_domains : [];
                _welcomeState.areas = doms
                    .map((d) => String(d?.label || d?.name || '').trim())
                    .filter(Boolean);
            }
        } catch (_) {}
    }
    renderWelcomeSuggestionsCard(_welcomeState.areas, _welcomeState.pool.slice(0, VISIBLE_SUGGESTION_COUNT), _welcomeState.transparency);
}

export {
    FALLBACK_SUGGESTED_QUESTIONS,
    VISIBLE_SUGGESTION_COUNT,
    applyCorpusProfileUi,
    isOpenAccessProfile,
    loadWelcomeSuggestions,
    normalizeSuggestionsPayload,
    pickShuffledQuestions,
    renderWelcomeSuggestionsCard,
    shuffleWelcomeSuggestions,
};
