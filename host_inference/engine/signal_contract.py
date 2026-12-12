"""Typed contract for evidence signals shared by retrieval, policy and payload.

Why a contract instead of booleans: the modes above the numeric rows must distinguish
"we looked and found nothing" from "we could not tell". A single ``False`` collapses

  * ``ABSENT``       — the detector ran over the available material and found no instance
  * ``FALSE``        — the detector ran and the material explicitly contradicts the signal
  * ``INSUFFICIENT`` — the detector ran and the material does not decide it
  * ``UNKNOWN``      — the detector never ran (no input, or not applicable to this turn)

into one value, and the policy then treats all four identically. That collapse is precisely
how seven modes became unreachable while every offline test stayed green. Each signal
therefore carries a status, the module that produced it, a validation verdict and a
rationale, so a mode choice can be traced back to a detector and reviewed by someone who
was not in this thread.

Two axes are kept apart on purpose, because conflating them is the second way this goes
wrong: ``basis`` says whether the signal is a property of the *question* (intent) or of the
*retrieved material* (evidence sufficiency). A question can be genuinely ambiguous even
when the corpus is rich, and a corpus can be thin on a perfectly clear question.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import enum
from typing import Any


class SignalStatus(enum.StrEnum):
    """How much the detector was able to establish. Never a substitute for a boolean."""

    PRESENT = "present"
    ABSENT = "absent"
    FALSE = "false"
    INSUFFICIENT = "insufficient"
    UNKNOWN = "unknown"


class SignalBasis(enum.StrEnum):
    """Whether the signal describes the question or the evidence gathered for it."""

    INTENT = "intent"
    EVIDENCE = "evidence"


class SignalValidation(enum.StrEnum):
    """Whether a present signal survived the check that makes it usable by the policy."""

    VALIDATED = "validated"
    UNVALIDATED = "unvalidated"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True)
class Signal:
    """One typed observation, traceable to the function that produced it."""

    name: str
    status: SignalStatus
    basis: SignalBasis
    origin: str
    validation: SignalValidation
    rationale: str
    value: Any = None
    refs: tuple[str, ...] = ()

    def is_actionable(self) -> bool:
        """True only when the signal is positively present *and* validated.

        The policy may act on this and on nothing else: an unvalidated present signal is
        reported in the payload for a human to inspect but never selects a mode, so a
        detector that is merely suspicious cannot change an answer's shape.
        """
        return self.status is SignalStatus.PRESENT and (
            self.validation is SignalValidation.VALIDATED
        )

    def to_payload(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": str(self.status),
            "basis": str(self.basis),
            "origin": self.origin,
            "validation": str(self.validation),
            "rationale": self.rationale,
            "value": self.value,
            "refs": list(self.refs),
            "actionable": self.is_actionable(),
        }

    @classmethod
    def from_payload(cls, name: str, raw: object) -> Signal:
        """Tolerant read-back: an unreadable signal becomes UNKNOWN, never PRESENT.

        A trace replayed from a future or partial payload must not accidentally promote a
        mode, so every failure path lands on the value that cannot act.
        """
        if not isinstance(raw, dict):
            return unknown(f"{name}_signal", "engine.signal_contract.from_payload")
        try:
            status = SignalStatus(str(raw.get("status", "unknown")))
        except ValueError:
            status = SignalStatus.UNKNOWN
        try:
            basis = SignalBasis(str(raw.get("basis", "evidence")))
        except ValueError:
            basis = SignalBasis.EVIDENCE
        try:
            validation = SignalValidation(str(raw.get("validation", "unvalidated")))
        except ValueError:
            validation = SignalValidation.UNVALIDATED
        refs = raw.get("refs")
        return cls(
            name=str(raw.get("name") or name),
            status=status,
            basis=basis,
            origin=str(raw.get("origin") or "engine.signal_contract.from_payload"),
            validation=validation,
            rationale=str(raw.get("rationale") or ""),
            value=raw.get("value"),
            refs=tuple(str(r) for r in refs) if isinstance(refs, list) else (),
        )


@dataclass(frozen=True)
class EvidenceSignals:
    """The signals the policy consumes, grouped by the question they answer.

    ``ambiguity`` and ``conflict`` decide whether the turn is answerable at all. ``asks``
    holds what the question is asking for — mechanism, comparison, relationship, prerequisite,
    cross-document synthesis and partial support — each with its own status, so "this question
    does not ask that" (ABSENT) stays distinguishable from "we could not tell"
    (INSUFFICIENT). ``adjacent`` is evidence-bound neighbourhood, never raw graph degree.
    """

    ambiguity: Signal
    conflict: Signal
    asks: dict[str, Signal] = field(default_factory=dict)
    adjacent: Signal | None = None

    def to_payload(self) -> dict[str, Any]:
        container: dict[str, Any] = {
            "ambiguity": self.ambiguity.to_payload(),
            "conflict": self.conflict.to_payload(),
            "asks": {name: signal.to_payload() for name, signal in self.asks.items()},
        }
        if self.adjacent is not None:
            container["adjacent"] = self.adjacent.to_payload()
        return container

    def ask(self, name: str) -> Signal:
        """The named ask signal, or an UNKNOWN one so callers need no ``None`` checks."""
        return self.asks.get(name) or unknown(f"ask_{name}", "engine.signal_contract.ask")

    @classmethod
    def parse(cls, payload: dict[str, object]) -> EvidenceSignals:
        raw = payload.get("signals")
        container = raw if isinstance(raw, dict) else {}
        asks_raw = container.get("asks")
        asks = (
            {str(name): Signal.from_payload(str(name), value) for name, value in asks_raw.items()}
            if isinstance(asks_raw, dict)
            else {}
        )
        adjacent_raw = container.get("adjacent")
        return cls(
            ambiguity=Signal.from_payload("ambiguity", container.get("ambiguity")),
            conflict=Signal.from_payload("conflict", container.get("conflict")),
            asks=asks,
            adjacent=(
                Signal.from_payload("adjacent", adjacent_raw)
                if isinstance(adjacent_raw, dict)
                else None
            ),
        )


def unknown(name: str, origin: str, rationale: str = "") -> Signal:
    """A signal whose detector did not run, or that has no meaning for this turn."""
    return Signal(
        name=name,
        status=SignalStatus.UNKNOWN,
        basis=SignalBasis.EVIDENCE,
        origin=origin,
        validation=SignalValidation.NOT_APPLICABLE,
        rationale=rationale or "detector did not run for this turn",
    )


def absent(
    name: str, origin: str, rationale: str, *, basis: SignalBasis, refs: tuple[str, ...] = ()
) -> Signal:
    """The detector ran over real material and found no instance of the signal."""
    return Signal(
        name=name,
        status=SignalStatus.ABSENT,
        basis=basis,
        origin=origin,
        validation=SignalValidation.VALIDATED,
        rationale=rationale,
        refs=refs,
    )


def present(
    name: str,
    origin: str,
    rationale: str,
    *,
    basis: SignalBasis,
    value: Any = None,
    refs: tuple[str, ...] = (),
    validation: SignalValidation = SignalValidation.VALIDATED,
) -> Signal:
    """The detector established the signal. Validation has to be argued by the caller."""
    return Signal(
        name=name,
        status=SignalStatus.PRESENT,
        basis=basis,
        origin=origin,
        validation=validation,
        rationale=rationale,
        value=value,
        refs=refs,
    )
