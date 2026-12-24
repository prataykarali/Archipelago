// Auto-split from ui/chat/index.html — 04-start-new-chat.js
// Feature module 5 of 22.
import { state } from './00-state.js';
import { API_HOST, buildAvatarClipsHtml, hideStickyAvatar, wireAvatarVideos } from './00-current-origin.js';
import { _updateGlowState } from './01--hide-welcome-with-transitio.js';
import { setPanelOpen, syncPanelToggleUI } from './03-wrap-library-inventory-secti.js';
import { populateTopology } from './11-populate-topology.js';
import { renderChatHistory } from './20--compact-history.js';
import { displayBooks } from './05-display-books.js';
import { loadWelcomeSuggestions } from './22-welcome-suggestions.js';

// New Chat — reset conversation and welcome screen (hero video stays mounted)
function startNewChat() {
    if (state.conversationSessionId) {
        fetch(API_HOST + '/api/context-status', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: state.conversationSessionId, action: 'reset' })
        }).catch(err => console.warn('Failed to reset server session context:', err));
    }
    state.chatHistory = [];
    state.conversationSessionId = null;
    state.isGenerating = false;
    try { window.isGenerating = false; } catch (_) {}
    if (typeof _updateGlowState === 'function') _updateGlowState(false);

    // Hide sticky librarian; welcome screen owns the only avatar again
    if (typeof hideStickyAvatar === 'function') hideStickyAvatar();

    // Ensure hero keeps playing after reset
    const heroVid = document.getElementById('hero-video');
    if (heroVid) {
        try {
            heroVid.muted = true;
            heroVid.loop = true;
            if (heroVid.paused) {
                const p = heroVid.play();
                if (p && p.catch) p.catch(() => {});
            }
        } catch (_) {}
    }

    const chatMsgs = document.getElementById('chat-messages');
    const f2Dock = document.getElementById('f2-dock');
    chatMsgs.innerHTML = '';
    if (f2Dock) {
        chatMsgs.appendChild(f2Dock);
    }

    // Chromatic waves are stage-level — keep them; only drop legacy ripples
    const oldRipple = document.getElementById('line-ripple-bg');
    if (oldRipple) oldRipple.remove();

    const welcome = document.createElement('div');
    welcome.id = 'welcome-container';
    welcome.className = 'w-full max-w-4xl mx-auto flex flex-col items-center justify-center text-center py-1 md:py-1.5 gap-2.5';
    welcome.removeAttribute('aria-hidden');
    welcome.dataset.exiting = '0';
    welcome.innerHTML = `
        <!-- Avatar (5-clip story loop: hi → think → type → goit → success) -->
        <div class="welcome-avatar-stack">
            <span class="avatar-label welcome-avatar-label">AI Librarian</span>
            <div class="avatar-shell welcome-avatar" id="welcome-avatar" data-avatar>
                ${buildAvatarClipsHtml('hi')}
            </div>
        </div>
        <!-- Static, non-clipped hero copy -->
        <div>
            <h2 class="welcome-title shine-text font-extrabold tracking-tight">Welcome to Archipelago</h2>
            <p id="welcome-subtitle" class="mt-1.5 mx-auto leading-snug done is-static">Provenance-first, quarantine-governed research RAG over 235 open-license AI/ML records.</p>
        </div>
        <!-- D11-B-UX: Clean dark-purple welcome card with numbered knowledge areas & shuffled suggestions -->
        <section id="welcome-suggestions-card" class="welcome-suggestions-card" aria-label="Knowledge areas and suggested questions"></section>
    `;
    chatMsgs.appendChild(welcome);
    if (!f2Dock && window.archipelagoF2 && typeof window.archipelagoF2.ensureDock === 'function') {
        window.archipelagoF2.ensureDock();
    }
    loadWelcomeSuggestions();
    if (window.archipelagoF2 && typeof window.archipelagoF2.renderWelcomeStarters === 'function') {
        window.archipelagoF2.renderWelcomeStarters();
    }

    // Re-init welcome-only premium components (hero/switchboard stay mounted)
    (function reinitPremiumWelcome() {
        // Welcome character — loop constantly
        const wa = document.getElementById('welcome-avatar');
        if (wa) wireAvatarVideos(wa, false);

        // Typewriter (looping)
        if (typeof window.startWelcomeTypewriter === 'function') {
            window.startWelcomeTypewriter(document.getElementById('welcome-subtitle'));
        }
        // Depth words
        const red = window.matchMedia('(prefers-reduced-motion:reduce)').matches;
        document.querySelectorAll('#welcome-container .depth-word-target').forEach((span, ci) => {
            const words = span.textContent.trim().split(' ');
            span.innerHTML = '';
            words.forEach((w, wi) => {
                const s = document.createElement('span');
                s.className = 'depth-word';
                s.textContent = w;
                if (red) s.classList.add('visible');
                else s.style.transitionDelay = `${ci * 45 + wi * 55}ms`;
                span.appendChild(s);
                if (wi < words.length - 1) span.appendChild(document.createTextNode(' '));
            });
        });
        if (!red) setTimeout(() => {
            document.querySelectorAll('#welcome-container .depth-word').forEach(w => w.classList.add('visible'));
        }, 150);
        // Hover 3d (suggestion cards only — never on chat message text, disabled under reduced motion)
        if (!red) {
            document.querySelectorAll('#welcome-container .hover-3d-card').forEach(card => {
                card.addEventListener('mousemove', e => {
                    const r = card.getBoundingClientRect();
                    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
                    const dx = (e.clientX - cx) / (r.width / 2), dy = (e.clientY - cy) / (r.height / 2);
                    card.style.transform = `perspective(800px) rotateY(${dx * 8}deg) rotateX(${-dy * 6}deg) scale(1.03)`;
                    card.style.transition = 'transform 0.08s ease-out';
                });
                card.addEventListener('mouseleave', () => {
                    card.style.transform = '';
                    card.style.transition = 'transform 0.35s cubic-bezier(0.22,1,0.36,1)';
                });
            });
        }
        // Ensure full-stage Chromatic Waves still running after reset
        if (typeof window._remountChromaticWaves === 'function') {
            window._remountChromaticWaves();
        } else if (typeof window.mountChromaticWavesOnChat === 'function') {
            window.mountChromaticWavesOnChat();
        }
    })();

    const sendBtn = document.getElementById('send-btn');
    if (sendBtn) { sendBtn.disabled = false; sendBtn.classList.remove('opacity-50'); }
    const input = document.getElementById('chat-input');
    if (input) { input.disabled = false; input.classList.remove('opacity-40'); input.placeholder = 'Ask a research question or pick an example above...'; input.value = ''; input.style.height = 'auto'; input.style.overflowY = 'hidden'; }
    window._lastChatMetadata = null;
    const citationsPlac = document.getElementById('citations-placeholder');
    const citationsList = document.getElementById('citations-list');
    const logsPlac = document.getElementById('logs-placeholder');
    const logsList = document.getElementById('logs-list');
    if (citationsPlac) { citationsPlac.classList.remove('hidden'); citationsPlac.textContent = 'No citations retrieved yet.'; }
    if (citationsList) { citationsList.classList.add('hidden'); citationsList.innerHTML = ''; }
    if (logsPlac) { logsPlac.classList.remove('hidden'); logsPlac.textContent = 'No logs captured yet.'; }
    if (logsList) { logsList.classList.add('hidden'); logsList.innerHTML = ''; }
    
    const f2Live = document.getElementById('f2-inspector-live');
    if (f2Live) { f2Live.classList.add('hidden'); f2Live.replaceChildren(); }
    const topologyView = document.getElementById('topology-view');
    const topologyPlaceholder = document.getElementById('topology-placeholder');
    if (topologyView) topologyView.classList.add('hidden');
    if (topologyPlaceholder) topologyPlaceholder.classList.remove('hidden');

    // Keep left panel open; close right so chat isn't squeezed
    if (typeof setPanelOpen === 'function') {
        setPanelOpen(document.getElementById('left-sidebar'), !window.matchMedia('(max-width: 768px)').matches);
        setPanelOpen(document.getElementById('pipeline-panel'), false);
        if (typeof syncPanelToggleUI === 'function') syncPanelToggleUI();
    } else {
        const left = document.getElementById('left-sidebar');
        const right = document.getElementById('pipeline-panel');
        if (left) left.classList.toggle('panel-closed', window.matchMedia('(max-width: 768px)').matches);
        if (right) {
            right.style.transform = '';
            right.classList.add('panel-closed');
        }
    }
    const welcomeAvatar = document.getElementById('welcome-avatar');
    if (welcomeAvatar && typeof wireAvatarVideos === 'function') {
        // Fresh DOM node after New Chat — wire alternating hi ↔ think loop
        delete welcomeAvatar.dataset.avatarWired;
        wireAvatarVideos(welcomeAvatar, false);
    }
    if (typeof hideStickyAvatar === 'function') hideStickyAvatar();
    const bottomMap = document.getElementById('bottom-svg-map-container');
    if (bottomMap) {
        bottomMap.classList.add('hidden');
        bottomMap.classList.remove('is-visible', 'flex');
    }
    if (typeof populateTopology === 'function') populateTopology(null, null, null, null, true);
    if (typeof window.populateInspector === 'function') {
        try { window.populateInspector(null); } catch (_) {}
    }
    if (typeof renderChatHistory === 'function' && window.archipelagoUserId) renderChatHistory();
}

window._graphNeighborhood = state._graphNeighborhood;

const DOM_SECTIONS = [
    { key: 'os', label: 'Operating Systems', btn: '/ui/assets/note_btn.png', color: 'text-emerald-400 border-emerald-400/30 bg-emerald-400/10' },
    { key: 'dbms', label: 'Database Systems', btn: '/ui/assets/book_btn.png', color: 'text-amber-400 border-amber-400/30 bg-amber-400/10' },
    { key: 'dsa', label: 'Data Structures & Algorithms', btn: '/ui/assets/settings_btn.png', color: 'text-orange-300 border-orange-400/30 bg-orange-400/10' },
    { key: 'net', label: 'Computer Networks', btn: '/ui/assets/network_btn.png', color: 'text-sky-300 border-sky-400/30 bg-sky-400/10' },
    { key: 'cmp', label: 'Compilers & Languages', btn: '/ui/assets/flash_card_btn.png', color: 'text-fuchsia-300 border-fuchsia-400/30 bg-fuchsia-400/10' },
    { key: 'math', label: 'Mathematics for Computing', btn: '/ui/assets/settings_btn.png', color: 'text-purple-300 border-purple-400/30 bg-purple-400/10' },
    { key: 'prob', label: 'Probability & Statistics', btn: '/ui/assets/flash_card_btn.png', color: 'text-pink-400 border-pink-400/30 bg-pink-400/10' },
    { key: 'sec', label: 'Information Security', btn: '/ui/assets/search_btn.png', color: 'text-rose-400 border-rose-400/30 bg-rose-400/10' },
    { key: 'ai', label: 'AI & Machine Learning', btn: '/ui/assets/brain_btn2.png', color: 'text-cyan-300 border-cyan-400/30 bg-cyan-400/10' },
    { key: 'se', label: 'Software Engineering', btn: '/ui/assets/library_btn.png', color: 'text-teal-300 border-teal-400/30 bg-teal-400/10' }
];

function getDocCollection(doc) {
    if (!doc) return 'open_source';
    if (doc.collection === 'library_pearson' || doc.tier === 'pearson' || doc.source_tier === 'pearson') return 'library_pearson';
    if (doc.collection === 'open_source' || doc.tier === 'open_source') return 'open_source';

    const id = (doc.id || '').toLowerCase();
    const pdf = (doc.pdf || '').toLowerCase();
    const title = (doc.title || '').toLowerCase();
    const authors = (doc.authors || '').toLowerCase();

    if (id.startsWith('textbooks/') || pdf.startsWith('textbooks/') || pdf.includes('archipelago-books-cs/')) {
        return 'library_pearson';
    }
    const libraryKeywords = [
        'pearson', 'silberschatz', 'ramakrishnan', 'cormen', 'clrs', 'weiss',
        'bishop', 'pattern_recognition', 'predictive_analytics', 'data_science',
        'knowledge_representation', 'artificial_intelligence_a_new_synthesis',
        'database_system_concepts', 'database_management_systems', 'operating_system_concepts'
    ];
    for (let i = 0; i < libraryKeywords.length; i++) {
        const kw = libraryKeywords[i];
        if (id.includes(kw) || pdf.includes(kw) || title.includes(kw) || authors.includes(kw)) {
            return 'library_pearson';
        }
    }
    return 'open_source';
}

function getCategory(docId, titleOrDomain) {
    const validKeys = new Set(DOM_SECTIONS.map(s => s.key));
    if (titleOrDomain && validKeys.has(String(titleOrDomain))) {
        return String(titleOrDomain);
    }
    const lower = `${docId || ''} ${titleOrDomain || ''}`.toLowerCase();
    if (lower.includes('ostep') || lower.includes('operating system')) return 'os';
    if (lower.includes('dbms') || lower.includes('database') || lower.includes('web technology') || lower.includes('web development') || lower.includes('html5')) return 'dbms';
    if (lower.includes('algorithm') || lower.includes('data structure') || lower.includes('programming in c') || lower.includes('clrs') || lower.includes('weiss')) return 'dsa';
    if (lower.includes('cryptography') || lower.includes('network security') || lower.includes('constitutionalai')) return 'sec';
    if (lower.includes('computer networks') || lower.includes('computer communications') || lower.includes('wireless') || lower.includes('iot fundamentals')) return 'net';
    if (lower.includes('compiler') || lower.includes('outlines') || lower.includes('willard2023')) return 'cmp';
    if (lower.includes('automata') || lower.includes('formal language') || lower.includes('turing')) return 'aut';
    if (lower.includes('probability') || lower.includes('statistics') || lower.includes('kingma2013') || lower.includes('ho2020')) return 'prob';
    if (lower.includes('deisenroth') || lower.includes('math') || lower.includes('signal processing') || lower.includes('image processing') || lower.includes('quantitative')) return 'math';
    if (lower.includes('software engineering') || lower.includes('computer fundamentals') || lower.includes('objective english') || lower.includes('general knowledge')) return 'se';
    if (lower.includes('computer system architecture') || lower.includes('computer organization') || lower.includes('digital logic') || lower.includes('digital design') || lower.includes('microcontroller') || lower.includes('electronic devices') || lower.includes('electrical engineering') || lower.includes('op-amps')) return 'coa';
    if (lower.includes('artificial intelligence') || lower.includes('machine learning') || lower.includes('deep learning') || lower.includes('neural') || lower.includes('transformer') || lower.includes('retrieval')) return 'ai';
    return 'unknown';
}

function setActiveDomainFilter(filterKey) {
    const f = filterKey || 'all';
    state.currentFilter = f;
    const booksFilter = document.getElementById('books-filter');
    if (booksFilter) {
        booksFilter.querySelectorAll('button[data-filter]').forEach(b => {
            const active = b.getAttribute('data-filter') === f;
            b.className = active
                ? 'px-2.5 py-1 rounded bg-accentPurple/30 text-accentPurple border border-accentPurple/35 transition-all'
                : 'px-2.5 py-1 rounded bg-white/5 text-gray-400 hover:text-gray-200 transition-all';
        });
    }
    const toggleBtn = document.getElementById('all-domains-toggle-btn');
    if (toggleBtn) {
        const match = DOM_SECTIONS.find(s => s.key === f);
        const labelSpan = toggleBtn.querySelector('span');
        if (labelSpan) {
            labelSpan.textContent = match ? match.label : `All Domains (${DOM_SECTIONS.length})`;
        }
    }
    displayBooks();
}

function setupFilterButtons() {
    const booksFilter = document.getElementById('books-filter');
    if (booksFilter) {
        const newFilter = booksFilter.cloneNode(true);
        booksFilter.parentNode.replaceChild(newFilter, booksFilter);
        newFilter.addEventListener('click', (e) => {
            const btn = e.target.closest('button');
            if (!btn) return;
            setActiveDomainFilter(btn.getAttribute('data-filter') || 'all');
        });
    }

    const toggleBtn = document.getElementById('all-domains-toggle-btn');
    const drawer = document.getElementById('all-domains-drawer');
    const chevron = document.getElementById('all-domains-chevron');
    if (toggleBtn && drawer) {
        const newToggle = toggleBtn.cloneNode(true);
        toggleBtn.parentNode.replaceChild(newToggle, toggleBtn);
        newToggle.addEventListener('click', () => {
            const isHidden = drawer.classList.toggle('hidden');
            newToggle.setAttribute('aria-expanded', String(!isHidden));
            const chev = document.getElementById('all-domains-chevron');
            if (chev) chev.style.transform = isHidden ? '' : 'rotate(180deg)';
        });
        if (chevron) chevron.style.transform = '';
    }

    const resetBtn = document.getElementById('all-domains-reset-btn');
    if (resetBtn) {
        const newReset = resetBtn.cloneNode(true);
        resetBtn.parentNode.replaceChild(newReset, resetBtn);
        newReset.addEventListener('click', () => {
            setActiveDomainFilter('all');
            if (drawer) drawer.classList.add('hidden');
            const tb = document.getElementById('all-domains-toggle-btn');
            if (tb) tb.setAttribute('aria-expanded', 'false');
        });
    }

    const typeFilter = document.getElementById('type-filter');
    if (typeFilter) {
        const newTypeFilter = typeFilter.cloneNode(true);
        typeFilter.parentNode.replaceChild(newTypeFilter, typeFilter);
        newTypeFilter.addEventListener('click', (e) => {
            const btn = e.target.closest('button');
            if (!btn) return;
            const f = btn.getAttribute('data-type-filter') || 'all';
            state.currentTypeFilter = f;
            newTypeFilter.querySelectorAll('button').forEach(b => {
                const active = b.getAttribute('data-type-filter') === f;
                b.className = active
                    ? 'flex-1 px-2.5 py-1 rounded bg-accentCyan/30 text-accentCyan border border-accentCyan/35 transition-all text-center'
                    : 'flex-1 px-2.5 py-1 rounded bg-white/5 text-gray-400 hover:text-gray-200 transition-all text-center';
            });
            displayBooks();
        });
    }
}

export { DOM_SECTIONS, getCategory, getDocCollection, setActiveDomainFilter, setupFilterButtons, startNewChat };
