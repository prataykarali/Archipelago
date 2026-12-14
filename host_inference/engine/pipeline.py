"""Per-request thread-safe Inference v2 pipeline orchestrator (I1-I9)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import Any
import uuid

from .envelope import AuditMetadata, EvidenceEnvelope
from .runtime_manifest import RuntimeManifest, load_runtime_manifest
from .stages.interpret_plan import interpret_and_plan
from .stages.qualify_gate import assess_sufficiency, qualify_candidates
from .stages.retrieve import retrieve_candidates
from .stages.synthesize import select_policy_decision, synthesize_grounded_response
from .stages.verify_audit import verify_response, write_audit_trace


@dataclass
class PipelineContext:
    """Request-scoped execution context isolating concurrent requests."""

    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    query: str = ""
    fresh_run: bool = False
    open_access_only: bool | None = None
    allow_dev_staged: bool = True
    stage_timings_ms: dict[str, float] = field(default_factory=dict)


class InferencePipeline:
    """Stateless orchestrator wiring stages I1 through I9 cleanly."""

    @staticmethod
    def run(
        query: str,
        *,
        catalog: Any,
        graph: Any = None,
        generator_fn: Callable[..., str] | None = None,
        stage_callback: Callable[[str, dict[str, Any]], None] | None = None,
        audit_log_path: Path | str | None = None,
        manifest: RuntimeManifest | None = None,
        open_access_only: bool | None = None,
        allow_dev_staged: bool = True,
        fresh_run: bool = False,
        ambiguous_query: bool = False,
        candidate_graph_hops: int = 0,
    ) -> tuple[str, EvidenceEnvelope]:
        ctx = PipelineContext(
            query=query,
            fresh_run=fresh_run,
            open_access_only=open_access_only,
            allow_dev_staged=allow_dev_staged,
        )
        mf = manifest or load_runtime_manifest()

        def _emit(stage: str, payload: dict[str, Any]) -> None:
            if stage_callback is not None:
                stage_callback(stage, payload)

        # Stage I1: Interpret & Plan
        t0 = time.perf_counter()
        _emit("I1_interpret_plan", {"status": "started"})
        plan = interpret_and_plan(query)
        ctx.stage_timings_ms["I1"] = round((time.perf_counter() - t0) * 1000, 3)
        _emit("I1_interpret_plan", {"status": "done", "intent": plan.intent_hint})

        # Stage I2/I3: Retrieve & Normalize Provenance
        t1 = time.perf_counter()
        _emit("I2_retrieve", {"status": "started"})
        retrieval_outcome = retrieve_candidates(
            catalog,
            plan,
            open_access_only=open_access_only,
            manifest=mf,
        )
        ctx.stage_timings_ms["I2_I3"] = round((time.perf_counter() - t1) * 1000, 3)
        _emit(
            "I2_retrieve",
            {
                "status": "done" if retrieval_outcome.ok else "error",
                "candidate_count": len(retrieval_outcome.candidates),
            },
        )

        # Stage I6: 8-Gate Qualification
        t2 = time.perf_counter()
        _emit("I6_qualify", {"status": "started"})
        qualified = qualify_candidates(
            plan,
            retrieval_outcome,
            manifest=mf,
            allow_dev_staged=allow_dev_staged,
        )
        ctx.stage_timings_ms["I6"] = round((time.perf_counter() - t2) * 1000, 3)
        _emit("I6_qualify", {"status": "done", "qualified_count": len(qualified)})

        # Stage I7: Sufficiency & Scoped Conflict
        t3 = time.perf_counter()
        _emit("I7_sufficiency", {"status": "started"})
        assessment = assess_sufficiency(
            plan,
            retrieval_outcome,
            qualified,
            manifest=mf,
            candidate_graph_hops=candidate_graph_hops,
            ambiguous_query=ambiguous_query,
        )
        ctx.stage_timings_ms["I7"] = round((time.perf_counter() - t3) * 1000, 3)
        _emit("I7_sufficiency", {"status": "done", "state": assessment.state})

        # Stage I8: Policy & Controlled Synthesis
        t4 = time.perf_counter()
        _emit("I8_synthesize", {"status": "started"})
        decision = select_policy_decision(plan, assessment, qualified)
        draft_text = synthesize_grounded_response(
            plan,
            assessment,
            decision,
            qualified,
            generator_fn=generator_fn,
        )
        ctx.stage_timings_ms["I8"] = round((time.perf_counter() - t4) * 1000, 3)
        _emit("I8_synthesize", {"status": "done", "template": decision.template_id})

        # Stage I9: Post-Gen 8-Layer Verifier & Monotonic Downgrade
        t5 = time.perf_counter()
        _emit("I9_verify", {"status": "started"})
        final_text, verification = verify_response(
            draft_text,
            plan,
            assessment,
            decision,
            qualified,
            manifest=mf,
        )
        ctx.stage_timings_ms["I9"] = round((time.perf_counter() - t5) * 1000, 3)
        _emit("I9_verify", {"status": "done", "final_state": verification.final_state})

        audit_meta = AuditMetadata(
            trace_id=ctx.trace_id,
            corpus_release_id=mf.corpus_release_id,
            policy_version=mf.policy_version,
            response_policy_version=mf.response_policy_version,
            manifest_sha256=mf.manifest_sha256,
            v5_serving_eligible_passages=mf.v5_serving_eligible_passages,
            v5_accepted_semantic_edges=mf.v5_accepted_semantic_edges,
            stage_timings_ms=dict(ctx.stage_timings_ms),
            cache_hit=False,
        )
        envelope = EvidenceEnvelope(
            query_plan=plan,
            retrieval_outcome=retrieval_outcome,
            qualified_evidence=qualified,
            sufficiency_assessment=assessment,
            policy_decision=decision,
            verification_report=verification,
            audit_metadata=audit_meta,
        )
        if audit_log_path:
            write_audit_trace(envelope, audit_log_path)
        return final_text, envelope


__all__ = ["InferencePipeline", "PipelineContext"]
