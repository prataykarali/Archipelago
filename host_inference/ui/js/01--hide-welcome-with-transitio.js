// Auto-split from ui/chat/index.html — 01--hide-welcome-with-transitio.js
// Feature module 2 of 22.
import { pauseAvatarRoot } from './00-current-origin.js';
import { citationPageUrl, citationTitle, getResponseCitations } from './02--kw-highlights.js';

        // ── 5. SwitchboardCard lightgrid (lives under hero — always on) ─
        (function initSwitchboard() {
            const grid = document.getElementById('sw-grid');
            if (!grid || grid.dataset.wired === '1') return;
            grid.dataset.wired = '1';
            const COLS = 28, ROWS = 3;
            const total = COLS * ROWS;
            grid.style.gridTemplateColumns = `repeat(${COLS}, minmax(0, 1fr))`;
            grid.style.gridTemplateRows = `repeat(${ROWS}, minmax(0, 1fr))`;
            const bulbs = [];
            for (let i = 0; i < total; i++) {
                const b = document.createElement('div');
                b.className = 'sw-bulb';
                grid.appendChild(b);
                bulbs.push(b);
            }
            const states = new Array(total).fill(0);
            function tick() {
                const n = Math.floor(total * 0.18);
                const indices = Array.from({length: total}, (_, i) => i).sort(() => Math.random() - 0.5).slice(0, n);
                indices.forEach(i => {
                    if (states[i] === 0) states[i] = 1;
                    else if (states[i] === 1) states[i] = 2;
                    else states[i] = 0;
                    bulbs[i].className = 'sw-bulb' + (states[i] === 1 ? ' medium' : states[i] === 2 ? ' high' : '');
                });
            }
            const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            tick();
            if (!reduced) {
                setInterval(tick, 220);
            }
        })();

        // ── 3. TypewriterText — welcome subtitle (loops: type → pause → erase → repeat)
        window.WELCOME_SUBTITLE_TEXT = 'A high-fidelity local RAG research tool. Ask questions to query the concept database, traverse topology, and receive streamed synthesis answers.';

        window._welcomeTypewriterTimer = null;
        window._welcomeTitleTimer = null;

        function startTitleTypewriter(titleEl) {
            if (!titleEl) return;
            const fullTitle = titleEl.dataset.fullTitle || titleEl.textContent.trim() || 'Welcome to Archipelago';
            titleEl.dataset.fullTitle = fullTitle;
            if (window._welcomeTitleTimer) {
                clearTimeout(window._welcomeTitleTimer);
                window._welcomeTitleTimer = null;
            }
            const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            if (reduced) {
                titleEl.textContent = fullTitle;
                titleEl.classList.remove('typewriter-cursor');
                return;
            }
            titleEl.classList.add('typewriter-cursor');
            titleEl.textContent = '';
            let i = 0;
            function stepTitle() {
                if (!titleEl.isConnected) {
                    window._welcomeTitleTimer = null;
                    return;
                }
                i += 1;
                titleEl.textContent = fullTitle.slice(0, i);
                if (i < fullTitle.length) {
                    window._welcomeTitleTimer = setTimeout(stepTitle, 42);
                } else {
                    titleEl.classList.remove('typewriter-cursor');
                    window._welcomeTitleTimer = null;
                }
            }
            stepTitle();
        }

        window.startWelcomeTypewriter = function startWelcomeTypewriter(el) {
            if (!el) return;
            const titleEl = document.querySelector('#welcome-container .welcome-title');
            startTitleTypewriter(titleEl);
            const text = window.WELCOME_SUBTITLE_TEXT;
            if (window._welcomeTypewriterTimer) {
                clearTimeout(window._welcomeTypewriterTimer);
                window._welcomeTypewriterTimer = null;
            }
            const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            if (reduced) {
                el.textContent = text;
                el.classList.add('done', 'is-static');
                return;
            }
            el.classList.remove('done', 'is-static');
            el.textContent = '';
            const TYPE_MS = 22;
            const ERASE_MS = 12;
            const HOLD_FULL_MS = 2600;
            const HOLD_EMPTY_MS = 480;
            // `shown` = number of characters currently visible
            let shown = 0;
            let erasing = false;
            function tick() {
                // Abort if the node was removed (e.g. chat started)
                if (!el.isConnected) {
                    window._welcomeTypewriterTimer = null;
                    return;
                }
                if (!erasing) {
                    shown += 1;
                    el.textContent = text.slice(0, shown);
                    if (shown < text.length) {
                        window._welcomeTypewriterTimer = setTimeout(tick, TYPE_MS);
                    } else {
                        // Fully typed — hold, then erase
                        window._welcomeTypewriterTimer = setTimeout(() => {
                            erasing = true;
                            tick();
                        }, HOLD_FULL_MS);
                    }
                } else {
                    shown -= 1;
                    el.textContent = text.slice(0, Math.max(shown, 0));
                    if (shown > 0) {
                        window._welcomeTypewriterTimer = setTimeout(tick, ERASE_MS);
                    } else {
                        erasing = false;
                        shown = 0;
                        el.textContent = '';
                        window._welcomeTypewriterTimer = setTimeout(tick, HOLD_EMPTY_MS);
                    }
                }
            }
            window._welcomeTypewriterTimer = setTimeout(tick, 320);
        };

        (function initTypewriter() {
            window.startWelcomeTypewriter(document.getElementById('welcome-subtitle'));
        })();

        // ── 4. DepthParallaxWords — suggestion prompt cards ────────────
        (function initDepthWords() {
            const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            const targets = document.querySelectorAll('.depth-word-target');
            targets.forEach((span, cardIdx) => {
                const text = span.textContent.trim();
                const words = text.split(' ');
                span.innerHTML = '';
                words.forEach((word, wi) => {
                    const w = document.createElement('span');
                    w.className = 'depth-word';
                    w.textContent = word;
                    if (reduced) w.classList.add('visible');
                    else w.style.transitionDelay = `${cardIdx * 45 + wi * 55}ms`;
                    span.appendChild(w);
                    if (wi < words.length - 1) span.appendChild(document.createTextNode(' '));
                });
            });
            if (reduced) return;
            // Reveal on a small delay after page load
            setTimeout(() => {
                document.querySelectorAll('.depth-word').forEach(w => w.classList.add('visible'));
            }, 150);
        })();

        // ── 7. Hover-3d tilt on suggestion cards only ─────────────────
        (function initHover3d() {
            const PERSPECTIVE = 800;
            document.querySelectorAll('.hover-3d-card').forEach(card => {
                card.addEventListener('mousemove', e => {
                    const rect = card.getBoundingClientRect();
                    const cx = rect.left + rect.width / 2;
                    const cy = rect.top + rect.height / 2;
                    const dx = (e.clientX - cx) / (rect.width / 2);
                    const dy = (e.clientY - cy) / (rect.height / 2);
                    card.style.setProperty('--mx', `${e.clientX - rect.left}px`);
                    card.style.setProperty('--my', `${e.clientY - rect.top}px`);
                    card.style.transform = `perspective(${PERSPECTIVE}px) rotateY(${dx * 8}deg) rotateX(${-dy * 6}deg) scale(1.03)`;
                    card.style.transition = 'transform 0.08s ease-out';
                });
                card.addEventListener('mouseleave', () => {
                    card.style.transform = '';
                    card.style.transition = 'transform 0.35s cubic-bezier(0.22,1,0.36,1)';
                });
            });
        })();

        // ── 9. VisionOS Spatial Glass cursor spotlight & 3D micro-parallax ────────
        (function initSpatialGlassEffects() {
            if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
            document.addEventListener('mousemove', (e) => {
                const target = e.target.closest('.glass-card, .citation-card, .book-card, .concept-card');
                if (!target) return;
                const rect = target.getBoundingClientRect();
                const x = e.clientX - rect.left;
                const y = e.clientY - rect.top;
                target.style.setProperty('--mouse-x', `${x}px`);
                target.style.setProperty('--mouse-y', `${y}px`);
                const centerX = rect.width / 2;
                const centerY = rect.height / 2;
                const tiltX = ((y - centerY) / centerY) * -5;
                const tiltY = ((x - centerX) / centerX) * 5;
                target.style.transform = `perspective(800px) rotateX(${tiltX}deg) rotateY(${tiltY}deg) translateY(-2px)`;
                target.style.transition = 'transform 0.08s ease-out';
            }, { passive: true });
            document.addEventListener('mouseout', (e) => {
                const target = e.target.closest('.glass-card, .citation-card, .book-card, .concept-card');
                if (target) {
                    target.style.transform = '';
                    target.style.transition = 'transform 0.35s cubic-bezier(0.22, 1, 0.36, 1)';
                }
            }, { passive: true });
        })();

        // ── 1. Chromatic Waves — full chat-stage background (persistent) ─
        (function initChromaticWavesChatBg() {
            function tryMount() {
                const mount = window.mountChromaticWavesOnChat || window.mountChromaticWaves;
                if (typeof mount !== 'function') {
                    window.addEventListener('chromatic-waves-ready', function onReady() {
                        window.removeEventListener('chromatic-waves-ready', onReady);
                        tryMount();
                    }, { once: true });
                    return;
                }
                if (typeof window.mountChromaticWavesOnChat === 'function') {
                    window.mountChromaticWavesOnChat();
                } else {
                    const host = document.getElementById('chat-stage')
                        || document.querySelector('main.flex-1');
                    if (host) window.mountChromaticWaves(host);
                }
            }
            tryMount();
            window._remountChromaticWaves = tryMount;
        })();

        // ── 8. Reveal-push transition — welcome only (hero stays) ──────
        function _hideWelcomeWithTransition() {
            const wc = document.getElementById('welcome-container');
            if (!wc || wc.dataset.exiting === '1' || wc.dataset.gone === '1') return;
            wc.dataset.exiting = '1';
            wc.classList.add('reveal-exit');
            wc.style.pointerEvents = 'none';
            // Chromatic waves stay mounted on #chat-stage for the whole session
            setTimeout(() => {
                // Force remove — Tailwind `hidden` can lose to `flex` utility order
                wc.dataset.gone = '1';
                wc.dataset.exiting = '0';
                wc.classList.remove('reveal-exit');
                wc.setAttribute('aria-hidden', 'true');
                wc.style.display = 'none';
                wc.remove();
                // Pause welcome avatar only — sticky librarian takes over
                pauseAvatarRoot(document.getElementById('welcome-avatar'));
            }, 390);
        }

        window._hideWelcomeWithTransition = _hideWelcomeWithTransition;

        // ── 6. Glow border — pause during streaming ────────────────────
        const _glowWrap = document.querySelector('.glow-border-wrap');

        function _updateGlowState(streaming) {
            if (!_glowWrap) return;
            if (streaming) _glowWrap.classList.add('glow-paused');
            else _glowWrap.classList.remove('glow-paused');
        }

        // Bridge local isGenerating ↔ glow (declareProperty on window alone
        // does not track the script-scope `let isGenerating` used by sendMessage)
        const _isGenDesc = Object.getOwnPropertyDescriptor(window, 'isGenerating');

        if (!_isGenDesc || _isGenDesc.configurable) {
            let _glowGenFlag = false;
            Object.defineProperty(window, 'isGenerating', {
                get() { return _glowGenFlag; },
                set(v) {
                    _glowGenFlag = !!v;
                    _updateGlowState(_glowGenFlag);
                },
                configurable: true
            });
        }

        // Patch: keep glow in sync when local isGenerating is assigned
        // (sendMessage uses script-scope let — we also call _updateGlowState there)

        const escapeHTML = (value) => String(value ?? '').replace(/[&<>'"]/g, char => ({
            '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;'
        })[char]);

        const ALLOWED_MARKDOWN_TAGS = new Set([
            'p', 'br', 'b', 'strong', 'i', 'em', 'u', 's', 'del', 'code', 'pre',
            'ul', 'ol', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'blockquote',
            'a', 'span', 'div', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'hr',
        ]);
        const ALLOWED_MARKDOWN_ATTRS = new Set(['href', 'target', 'rel', 'class', 'title', 'colspan', 'rowspan']);

        function sanitizeMarkdown(html) {
            const template = document.createElement('template');
            template.innerHTML = html;
            // Strict tag allowlist: remove every non-allowlisted element before KaTeX runs
            const nodes = [...template.content.querySelectorAll('*')];
            nodes.forEach(node => {
                const tag = (node.tagName || '').toLowerCase();
                if (!ALLOWED_MARKDOWN_TAGS.has(tag)) {
                    node.remove();
                    return;
                }
                [...node.attributes].forEach(attribute => {
                    const name = attribute.name.toLowerCase();
                    const value = attribute.value.trim().toLowerCase();
                    if (name.startsWith('on') || !ALLOWED_MARKDOWN_ATTRS.has(name)) {
                        node.removeAttribute(attribute.name);
                        return;
                    }
                    if (name === 'href' && /^(?:javascript|data|vbscript):/i.test(value)) {
                        node.removeAttribute(attribute.name);
                    }
                });
            });
            // Harden PDF / external links for Session 2 multi-hop curriculum bubbles
            template.content.querySelectorAll('a[href]').forEach(a => {
                const href = (a.getAttribute('href') || '').trim();
                const ok = /^(https?:\/\/|mailto:|\/|\.\/|\.\.\/|#|\?)/i.test(href);
                if (!ok) {
                    a.removeAttribute('href');
                    return;
                }
                a.setAttribute('target', '_blank');
                a.setAttribute('rel', 'noopener noreferrer');
                if (href.includes('#page=') || href.includes('/pdfs/') || href.includes('view-page') || href.includes('/api/page-view')) {
                    a.classList.add('curriculum-pdf-link');
                }
            });
            return template.innerHTML;
        }

        function normalizeTechnicalMarkdown(text) {
            return String(text || '')
                .replace(/\r\n/g, '\n')
                .replace(/\u00ad/g, '')
                .replace(/&#43;|&#x2b;/gi, '+')
                .replace(/(\w)[\u2010\u2011\u2012\u2013\u2014\u2212](\w)/g, '$1-$2')
                .replace(/[^\S\n]+([.,;!?])/g, '$1')
                .replace(/[^\S\n]{2,}/g, ' ')
                .replace(/\n{3,}/g, '\n\n');
        }

        function renderMarkdownSafely(target, text, citations = null) {
            let processedText = String(text || '');
            if (Array.isArray(window._lastChatMetadata?.research_sources) && window._lastChatMetadata.research_sources.length) {
                // The structured source cards below the reply carry these links.
                // Keep API stream text intact for non-browser clients.
                processedText = processedText
                    .replace(/^Saved source evidence \(verify the linked paper or college page\):\s*$/gmi, '')
                    .replace(/^\[\d+\].*\bSource:\s*https:\/\/\S+.*$/gmi, '');
            }
            const citationMap = {};
            const cites = citations || (window._lastChatMetadata ? getResponseCitations(window._lastChatMetadata) : []);
            cites.forEach(c => {
                if (c.evidence_id) {
                    citationMap[c.evidence_id] = c;
                }
            });

            // Resolve only IDs present in the server's evidence metadata.
            const linkForCitation = (id) => {
                const cit = citationMap[id];
                if (!cit) return null;
                const rawPage = Number(cit.page_number ?? cit.page);
                const page = Number.isInteger(rawPage) && rawPage > 0 ? rawPage : null;
                const targetUrl = citationPageUrl(cit);
                const title = typeof citationTitle === 'function' ? citationTitle(cit, id) : id;
                const label = page ? `${title} · p. ${page}` : title;
                return targetUrl ? `[${label}](${targetUrl})` : '';
            };
            // Consume any already-present markdown link target "(...)" after [S1] so raw (/read?doc=...) never leaks.
            processedText = processedText.replace(/\[((?:S|P)\d+)(?:\s*:[^\]]*)?\](?:\s*\([^)]*\))?/g, (match, id) => {
                const res = linkForCitation(id);
                return res !== null ? res : '';
            });
            // Bare IDs the model sometimes emits without brackets.
            processedText = processedText.replace(/(?<!\[)\b((?:S|P)\d+)\b(?!\])/g, (match, id) => {
                const res = linkForCitation(id);
                return res !== null ? res : '';
            });
            // When structured citations exist, strip redundant trailing markdown "Sources:" blocks
            // and raw appended PDF link lines; appendEvidenceRail renders one clean, deduplicated Sources bar.
            if (cites.length > 0) {
                processedText = processedText
                    .replace(/\n+(?:#{1,4}\s*|\*{1,2})?Sources:?\*{0,2}\s*\n(?:[ \t]*(?:[-*•]|\d+\.)[ \t]+.*(?:\n|$))+/gi, '\n')
                    .replace(/\n+\[[^\]]+\]\(\/(?:papers|read|open)\/[^)]*\)(?:\s*\n+\[[^\]]+\]\(\/(?:papers|read|open)\/[^)]*\))*\s*$/gi, '');
            }
            // Strip trailing incomplete bracket citation markers during live streaming (e.g. "[S", "[S1", "[S1:")
            processedText = processedText.replace(/\[(?:S|P)\d*:?[^\]]*$/i, '');
            // Convert numeric citations [1], [2] to clickable evidence links (delegated click avoids inline onclick XSS surface)
            processedText = processedText.replace(/\[(\d+)\]/g, (match, num) => {
                const idx = parseInt(num, 10) - 1;
                return `<button type="button" class="inline-cite-btn px-1.5 py-0.5 mx-0.5 rounded bg-accentPurple/20 hover:bg-accentPurple/40 text-accentPurple border border-accentPurple/30 text-[10px] font-bold cursor-pointer transition-all" data-cite-idx="${idx}" title="View citation ${num} in Inspector">[${num}]</button>`;
            });
            // Clean up spaces / soft hyphens / weird mid-word en-dashes from model output.
            // CRITICAL: never collapse newlines — that destroys markdown structure.
            processedText = normalizeTechnicalMarkdown(processedText)
                // Drop trailing model notes that look like metadata noise
                .replace(/\n*---+\s*Note:[\s\S]*$/i, '')
                .replace(/\n*Note:\s*The provided text confirms[\s\S]*$/i, '');

            // Strip residual style control tokens / bare S# crumbs if any slipped through
            processedText = processedText
                .replace(/\/{2,}\s*CITE\s+FIRST\s*\/{2,}/gi, '')
                .replace(/<<<[^>\n]*>>>/g, '')
                .replace(/\bTHE\s+END\.?\b/gi, '')
                .replace(/\[END\]/gi, '')
                .replace(/\[DONE\]/gi, '')
                .replace(/\[STREAM_DONE\]/gi, '')
                .replace(/\[MODEL_REWRITE\]/gi, '')
                .replace(/\[\s*S#\s*\]\s*to\b/gi, '')
                .replace(/\[\s*S#\s*\]/gi, '')
                .replace(/\[\s*S\d+(?:\s*:[^\]]*)?\s*\]\s*to\b/gi, '')
                // Multiline via the m flag (Python-style inline flags crash JS parse).
                .replace(/^\s*to\s+(?=\(p\.)/gim, '');

            // Protect LaTeX math spans before Markdown parsing so underscores/brackets aren't mangled
            const mathSpans = [];
            const protectedText = processedText.replace(
                /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?:\\.|[^$\n])+?\$)/g,
                (m) => {
                    const idx = mathSpans.length;
                    mathSpans.push(m);
                    return `@@ARCHIPELAGO_MATH_${idx}@@`;
                }
            );

            // Prefer GFM with soft line breaks for chat answers
            let html = '';
            try {
                if (typeof marked !== 'undefined' && typeof marked.parse === 'function') {
                    if (typeof marked.setOptions === 'function') {
                        marked.setOptions({ gfm: true, breaks: true });
                    }
                    html = marked.parse(protectedText);
                } else {
                    html = protectedText
                        .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
                        .replace(/\n/g, '<br>');
                }
            } catch (err) {
                console.warn('Markdown parse failed:', err);
                html = protectedText
                    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
                    .replace(/\n/g, '<br>');
            }
            html = html.replace(/@@ARCHIPELAGO_MATH_(\d+)@@/g, (_m, i) => {
                const raw = mathSpans[Number(i)] || '';
                return raw.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
            });
            target.innerHTML = sanitizeMarkdown(html);
            if (typeof window.renderMathInElement === 'function') {
                try {
                    window.renderMathInElement(target, {
                        delimiters: [
                            { left: '$$', right: '$$', display: true },
                            { left: '\\[', right: '\\]', display: true },
                            { left: '$', right: '$', display: false },
                            { left: '\\(', right: '\\)', display: false },
                        ],
                        output: 'html',
                        trust: false,
                        maxExpand: 200,
                        maxSize: 10,
                        throwOnError: false,
                    });
                } catch (err) {
                    console.warn('KaTeX render failed:', err);
                }
            }
            if (typeof document !== 'undefined' && !window.__archipelagoCiteDelegated) {
                window.__archipelagoCiteDelegated = true;
                document.addEventListener('click', (ev) => {
                    const btn = ev.target && ev.target.closest ? ev.target.closest('.inline-cite-btn[data-cite-idx]') : null;
                    if (btn && typeof window.scrollToEvidence === 'function') {
                        window.scrollToEvidence(Number(btn.dataset.citeIdx));
                    }
                });
            }
        }

export { _glowWrap, _hideWelcomeWithTransition, _isGenDesc, _updateGlowState, escapeHTML, normalizeTechnicalMarkdown, renderMarkdownSafely, sanitizeMarkdown };
