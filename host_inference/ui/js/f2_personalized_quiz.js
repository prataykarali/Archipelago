(() => {
  "use strict";

  const OPTION_KEYS = ["A", "B", "C", "D"];
  let persCy = null;

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function safeUrl(raw) {
    const mapped = window.archipelagoF2Helpers?.mapCanonicalUrl
      ? window.archipelagoF2Helpers.mapCanonicalUrl(raw)
      : String(raw || "");
    if (!mapped) return "";
    try {
      const u = new URL(mapped);
      return u.protocol === "https:" || u.protocol === "http:" ? u.href : "";
    } catch {
      return "";
    }
  }

  function renderSourceLink(parent, q) {
    const href = safeUrl(q.source_url);
    if (!href) return;
    const label = q.url_kind === "arxiv_lookup"
      ? `Find on arXiv (${q.source_title}, p.${q.source_page || 1}) ↗`
      : `${q.source_title} · p.${q.source_page || 1} ↗`;
    const a = el("a", "text-[10.5px] font-medium text-blue-700 hover:text-blue-900 underline", label);
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    parent.appendChild(a);
  }

  function renderPersonalizedGraph(container, pgData) {
    if (!window.cytoscape || !pgData || !(pgData.nodes || []).length) return;
    if (persCy) {
      persCy.destroy();
      persCy = null;
    }
    const nodes = pgData.nodes || [];
    const edges = pgData.edges || [];
    const prereqs = nodes.filter((n) => n.data.mastery_status === "MASTERED" || n.data.mastery_status === "GAP");
    const resources = nodes.filter((n) => n.data.mastery_status === "RESOURCE");
    const pos = new Map([["target_goal", { x: 430, y: 205 }]]);
    prereqs.forEach((n, i) => {
      const a = (i / Math.max(1, prereqs.length)) * Math.PI - Math.PI / 2;
      pos.set(n.data.id, { x: 240, y: 95 + i * Math.max(95, 220 / Math.max(1, prereqs.length)) });
    });
    resources.forEach((n, i) => {
      pos.set(n.data.id, { x: 75, y: 95 + i * Math.max(95, 220 / Math.max(1, resources.length)) });
    });
    if (prereqs.length === 1) pos.set(prereqs[0].data.id, { x: 240, y: 205 });
    if (resources.length === 1) pos.set(resources[0].data.id, { x: 75, y: 205 });

    const positioned = nodes.map((n) => ({ ...n, position: pos.get(n.data.id) || { x: 260, y: 205 } }));
    persCy = window.cytoscape({
      container,
      elements: [...positioned, ...edges],
      layout: { name: "preset", fit: true, padding: 24 },
      minZoom: 0.45,
      maxZoom: 2.2,
      style: [
        { selector: "node", style: { shape: "round-rectangle", label: "data(label)", color: "#0F172A", "font-size": 12.5, "font-weight": 700, "text-wrap": "wrap", "text-max-width": 136, "text-valign": "center", "text-halign": "center", width: "label", height: "label", padding: "10px", "border-width": 2.2 } },
        { selector: "node[mastery_status = 'MASTERED']", style: { "background-color": "#ECFDF5", "border-color": "#059669" } },
        { selector: "node[mastery_status = 'GAP']", style: { "background-color": "#FEF2F2", "border-color": "#DC2626" } },
        { selector: "node[mastery_status = 'TARGET']", style: { "background-color": "#DBEAFE", "border-color": "#2563EB", "border-width": 2.8, "font-size": 13.5, padding: "13px" } },
        { selector: "node[mastery_status = 'RESOURCE']", style: { "background-color": "#F0FDFA", "border-color": "#0D9488", "font-size": 11, "text-max-width": 128 } },
        { selector: "edge[mastery_status = 'MASTERED']", style: { "line-color": "#059669", "target-arrow-color": "#059669", "target-arrow-shape": "triangle", width: 2.4, "curve-style": "bezier" } },
        { selector: "edge[mastery_status = 'GAP']", style: { "line-color": "#DC2626", "target-arrow-color": "#DC2626", "target-arrow-shape": "triangle", "line-style": "dashed", width: 2.4, "curve-style": "bezier" } },
        { selector: "edge[mastery_status = 'RESOURCE']", style: { "line-color": "rgba(13,148,136,0.45)", width: 1.4, "curve-style": "bezier" } },
      ],
    });
  }

  function renderResults(body, evalData, quizData, onRetake) {
    body.replaceChildren();
    const tierColors = {
      FULLY_UNLOCKED: "bg-emerald-50 text-emerald-800 border-emerald-300",
      TARGETED_REMEDIATION: "bg-amber-50 text-amber-800 border-amber-300",
      FOUNDATIONAL_BRIDGE: "bg-rose-50 text-rose-800 border-rose-300",
    };
    const scoreBar = el("div", "flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2");
    scoreBar.appendChild(
      el("span", `px-2.5 py-0.5 rounded-full border text-[11px] font-mono font-bold ${tierColors[evalData.mastery_tier] || tierColors.TARGETED_REMEDIATION}`, `Score: ${evalData.score} (${evalData.score_pct}%) · ${evalData.mastery_tier}`)
    );
    const retake = el("button", "f2-pill", "Retake Quiz");
    retake.type = "button";
    retake.addEventListener("click", onRetake);
    scoreBar.appendChild(retake);
    body.appendChild(scoreBar);

    // Graded review cards
    const gList = el("div", "space-y-1.5");
    for (const [i, rec] of (evalData.graded_questions || []).entries()) {
      const ok = Boolean(rec.is_correct);
      const rc = el("div", `rounded-lg border p-2.5 text-[11.5px] space-y-1 ${ok ? "border-emerald-200 bg-emerald-50/70" : "border-rose-200 bg-rose-50/70"}`);
      rc.appendChild(el("div", `font-bold ${ok ? "text-emerald-800" : "text-rose-800"}`, `${ok ? "✓" : "✗"} Q${i + 1} · ${rec.concept} (You: ${rec.user_choice || "-"} · Correct: ${rec.correct_option})`));
      if (rec.explanation) rc.appendChild(el("div", "text-slate-700", rec.explanation));
      renderSourceLink(rc, rec);
      gList.appendChild(rc);
    }
    body.appendChild(gList);

    // Staged Personalized Roadmap
    const rmBox = el("div", "rounded-xl border border-blue-200 bg-blue-50/70 p-3 space-y-2");
    rmBox.id = "f2-personalized-roadmap";
    rmBox.appendChild(el("div", "text-xs font-bold text-blue-900", "Personalized Learning Roadmap (Gaps First → Mastered → Target Goal)"));
    for (const step of evalData.roadmap || []) {
      const badgeCls = step.status === "REMEDIATE"
        ? "bg-rose-50 text-rose-800 border-rose-200"
        : step.status === "MASTERED"
          ? "bg-emerald-50 text-emerald-800 border-emerald-200"
          : "bg-amber-50 text-amber-800 border-amber-200";
      const row = el("div", "flex flex-wrap items-start justify-between gap-2 rounded-lg bg-white border border-slate-200 px-2.5 py-2 text-[11.5px]");
      const left = el("div", "flex-1 min-w-0 space-y-0.5");
      left.appendChild(el("div", "font-semibold text-slate-900", `Step ${step.step}: ${step.concept}`));
      left.appendChild(el("div", "text-slate-600", step.action));
      if (step.source_title) renderSourceLink(left, step);
      row.append(left, el("span", `shrink-0 px-2 py-0.5 rounded-full border text-[10px] font-mono ${badgeCls}`, step.status));
      rmBox.appendChild(row);
    }
    body.appendChild(rmBox);

    // Interactive Personalized Mastery Graph
    const gWrap = el("div", "space-y-1.5");
    const gHead = el("div", "flex flex-wrap items-center justify-between gap-2 text-[11px]");
    gHead.appendChild(el("span", "font-bold text-slate-900", "Personalized Mastery Graph (Green = Mastered · Red Dashed = Gap · Blue = Target)"));
    const ctrls = el("div", "flex items-center gap-1.5");
    const zIn = el("button", "f2-pill", "+");
    zIn.type = "button";
    zIn.addEventListener("click", () => persCy?.zoom(persCy.zoom() * 1.25));
    const zOut = el("button", "f2-pill", "−");
    zOut.type = "button";
    zOut.addEventListener("click", () => persCy?.zoom(persCy.zoom() * 0.8));
    const zFit = el("button", "f2-pill", "Fit");
    zFit.type = "button";
    zFit.addEventListener("click", () => persCy?.fit(undefined, 24));
    ctrls.append(zIn, zOut, zFit);
    gHead.appendChild(ctrls);

    const cyBox = el("div", "w-full rounded-xl border border-slate-200");
    cyBox.id = "f2-personalized-cy";
    cyBox.style.cssText = "height:360px;background:radial-gradient(circle at 50% 48%,#FFFFFF,#F1F5FD 78%);";
    gWrap.append(gHead, cyBox);
    body.appendChild(gWrap);
    setTimeout(() => {
      renderPersonalizedGraph(cyBox, evalData.personalized_graph);
      cyBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 40);
  }

  function renderQuestions(body, quizData, topic, targetConcept) {
    body.replaceChildren();
    const meta = el("div", "flex flex-wrap items-center justify-between gap-2 text-[11px]");
    const isLive = quizData.status === "LIVE_GENERATED";
    meta.appendChild(el("span", "font-bold text-blue-800", `${quizData.questions.length} Diagnostic MCQs Ready`));
    meta.appendChild(
      el(
        "span",
        `px-2 py-0.5 rounded-full font-mono text-[10px] font-semibold border ${isLive ? "bg-emerald-50 text-emerald-800 border-emerald-300" : "bg-slate-100 text-slate-700 border-slate-300"}`,
        isLive ? `Live AI · ${quizData.provider} (${quizData.model}) · ${Number(quizData.latency_ms || 0).toFixed(0)} ms` : "Grounded Fallback MCQs"
      )
    );
    body.appendChild(meta);

    const answers = {};
    for (const [idx, q] of quizData.questions.entries()) {
      const card = el("div", "rounded-xl border border-slate-200 bg-white p-3 space-y-2 text-xs");
      const top = el("div", "flex flex-wrap items-center justify-between gap-2");
      top.appendChild(el("span", "font-bold text-blue-700", `Q${idx + 1} · ${q.concept}`));
      top.appendChild(el("span", "px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-mono text-[10px] font-semibold uppercase", q.difficulty || "intermediate"));
      card.append(top, el("p", "text-[12.5px] text-slate-900 font-semibold leading-snug", q.question));

      const optsWrap = el("div", "space-y-1.5");
      for (const k of OPTION_KEYS) {
        const lbl = el("label", "flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 hover:border-blue-400 hover:bg-blue-50 px-2.5 py-1.5 cursor-pointer text-[12px] text-slate-800");
        const inp = document.createElement("input");
        inp.type = "radio";
        inp.name = `f2_quiz_${q.id}`;
        inp.value = k;
        inp.className = "mt-0.5 accent-blue-600";
        inp.addEventListener("change", () => { answers[q.id] = k; });
        lbl.append(inp, el("span", "", `${k}) ${q.options[k] || ""}`));
        optsWrap.appendChild(lbl);
      }
      card.appendChild(optsWrap);
      renderSourceLink(card, q);
      body.appendChild(card);
    }

    const submitBtn = el("button", "px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold cursor-pointer border-0", "Evaluate & Build Personalized Roadmap + Graph");
    submitBtn.type = "button";
    submitBtn.id = "f2-submit-quiz-btn";
    submitBtn.addEventListener("click", async () => {
      submitBtn.disabled = true;
      submitBtn.textContent = "Grading & building roadmap…";
      try {
        const r = await fetch("/api/v1/quiz/evaluate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ topic, target_concept: targetConcept, questions: quizData.questions, answers }),
        });
        if (!r.ok) {
          submitBtn.disabled = false;
          submitBtn.textContent = `Evaluation failed (HTTP ${r.status}) — retry`;
          return;
        }
        const evalData = await r.json();
        renderResults(body, evalData, quizData, () => renderQuestions(body, quizData, topic, targetConcept));
      } catch (err) {
        submitBtn.disabled = false;
        submitBtn.textContent = `Network error — retry`;
        console.warn("F2 quiz evaluate error:", err);
      }
    });
    body.appendChild(submitBtn);
  }

  function mount(card, data, sid) {
    if (!card || !data || ["CORPUS_GAP_OR_INSUFFICIENT", "CORPUS_GAP", "INSUFFICIENT_SUPPORT", "FLAT_HYBRID"].includes(data.ui_badge)) return;
    if (card.querySelector("#f2-quiz-section")) return;
    const topic = data.query_text || "Transformer Architecture";
    const targetConcept = (data.query_analysis?.concept_names && data.query_analysis.concept_names[0]) || "Transformer Architecture";

    const section = el("details", "rounded-xl border border-blue-200 bg-blue-50/50 p-2.5 text-xs");
    section.id = "f2-quiz-section";
    section.open = false;
    section.appendChild(el("summary", "cursor-pointer font-bold text-blue-800", "Optional: 3-MCQ Diagnostic Quiz & Mastery Roadmap ▾"));

    const inner = el("div", "mt-2.5 space-y-2.5");
    const header = el("div", "flex flex-wrap items-center justify-between gap-2");
    header.appendChild(el("div", "text-[11px] text-slate-600", `3 grounded MCQs on ${targetConcept} to unlock a gap-first roadmap and mastery graph.`));
    const startBtn = el("button", "px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-semibold cursor-pointer shrink-0 border-0", "Start Diagnostic Quiz (3 MCQs)");
    startBtn.type = "button";
    startBtn.id = "f2-start-quiz-btn";
    header.appendChild(startBtn);

    const body = el("div", "space-y-2.5");
    body.id = "f2-quiz-body";
    inner.append(header, body);
    section.appendChild(inner);

    startBtn.addEventListener("click", async () => {
      startBtn.disabled = true;
      startBtn.textContent = "Generating MCQs…";
      body.replaceChildren(el("div", "f2-pulse text-[11.5px] font-mono text-blue-700 font-medium", "Generating 3 grounded diagnostic MCQs from open evidence…"));
      try {
        const slimResult = {
          query_text: topic,
          ui_badge: data.ui_badge,
          coverage: data.coverage,
          sufficiency: data.sufficiency,
          graph_navigation: {
            prerequisites: (data.graph_navigation?.prerequisites || []).slice(0, 8),
          },
          results: (data.results || []).slice(0, 6).map((x) => ({
            unit_id: x.unit_id,
            title: x.title,
            page_num: x.page_num,
            spdx_license: x.spdx_license,
            modality: x.modality,
            canonical_locator: x.canonical_locator,
            text: String(x.text || "").slice(0, 560),
          })),
        };
        const r = await fetch("/api/v1/quiz/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ topic, num_questions: 3, session_id: sid, query_result: slimResult }),
        });
        if (!r.ok) {
          body.replaceChildren(el("div", "text-rose-700 font-medium", `Quiz generation failed (HTTP ${r.status}).`));
          startBtn.disabled = false;
          startBtn.textContent = "Retry Diagnostic Quiz";
          return;
        }
        const quizData = await r.json();
        if (!(quizData.questions || []).length) {
          body.replaceChildren(el("div", "text-slate-700", quizData.message || "No quiz questions available for this query."));
          startBtn.disabled = false;
          startBtn.textContent = "Start Diagnostic Quiz (3 MCQs)";
          return;
        }
        renderQuestions(body, quizData, topic, targetConcept);
        startBtn.textContent = "Regenerate Quiz";
        startBtn.disabled = false;
      } catch (err) {
        body.replaceChildren(el("div", "text-rose-700 font-medium", "Network error while generating quiz."));
        startBtn.disabled = false;
        startBtn.textContent = "Retry Diagnostic Quiz";
        console.warn("F2 quiz generate error:", err);
      }
    });

    const drawer = card.querySelector("#f2-tier2-drawer");
    if (drawer) card.insertBefore(section, drawer);
    else card.appendChild(section);
  }

  window.archipelagoF2Quiz = { mount };
})();
