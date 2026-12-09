"""Genus grammatical gender: dual-mode determination.

lookup mode    : genus_gender.json hit. A verified entry (its LPSN genus page
                 was read, and the gender on that page agrees) is high
                 confidence. An entry that has not been verified is returned at
                 medium confidence and flagged needs_review, so it can never on
                 its own support a compliance assertion.
inference mode : ending/morpheme heuristics (gender_endings.json) — low
                 confidence, ALWAYS flagged needs_review. Never default to
                 masculine (the classic error this engine exists to prevent).

The two modes answer different questions and are kept apart in the result:
`mode` says how the gender was obtained, `verified` says whether the evidence
behind it has been checked. Callers must require both before asserting
agreement (see engine/validate.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import cache
from typing import Literal

from . import data
from .orthography import latinize

Mode = Literal["lookup", "inference", "unknown", "override"]
Confidence = Literal["high", "low", "none"]


class Gender(str, Enum):
    MASCULINE = "m"
    FEMININE = "f"
    NEUTER = "n"

    # short aliases (Gender.M / Gender.F / Gender.N)
    M = "m"
    F = "f"
    N = "n"


@dataclass(frozen=True)
class GenderResult:
    gender: Gender | None
    mode: Mode
    confidence: Confidence
    needs_review: bool
    reason: str
    verified: bool = False  # evidence behind the value has been checked

    def as_dict(self) -> dict:
        return {
            "gender": self.gender.value if self.gender else None,
            "mode": self.mode,
            "confidence": self.confidence,
            "verified": self.verified,
            "needs_review": self.needs_review,
            "reason": self.reason,
        }


def clear_derived_caches() -> None:
    """Drop the heuristic-table memo; re-derives from data on next use.

    Registered with prokname.engine.data.on_invalidate(), so reload_data()
    refreshes the engine's derived indexes too, not just the raw assets.
    """
    _sorted_table.cache_clear()


data.on_invalidate(clear_derived_caches)


@cache
def _sorted_table(table_name: str) -> tuple[tuple[str, str], ...]:
    """Longest-first (ending, gender) pairs of a heuristic table, cached."""
    table = data.gender_heuristics().get(table_name, {})
    return tuple(sorted(table.items(), key=lambda kv: len(kv[0]), reverse=True))


def _match_ending(word: str, table_name: str) -> tuple[str, str] | None:
    """Longest-suffix match against a named ending/morpheme table."""
    for ending, gender in _sorted_table(table_name):
        if word.endswith(ending):
            return ending, gender
    return None


def gender_of(genus: str, override: Gender | None = None) -> GenderResult:
    """Determine the grammatical gender of a genus name (dual-mode)."""
    if override is not None:
        # A user-supplied gender is a declaration, not evidence collected by the
        # tool. It may be used to propose a form, but it is not a verified
        # lookup and is recorded as such.
        return GenderResult(
            gender=override,
            mode="override",
            confidence="medium",
            needs_review=False,
            reason="gender supplied by the user (declared, not verified against LPSN)",
            verified=False,
        )

    cleaned = latinize(genus).capitalize()
    lexicon = data.gender_lexicon()
    entry = lexicon.get(cleaned)
    if entry is not None:
        verified = bool(entry.get("verified"))
        source = entry.get("source", "manual")
        accessed = entry.get("accessed")
        detail = f"source: {source}" + (f", accessed {accessed}" if accessed else "")
        if verified:
            return GenderResult(
                gender=Gender(entry["gender"]),
                mode="lookup",
                confidence="high",
                needs_review=False,
                reason=f"verified lexicon hit ({detail})",
                verified=True,
            )
        return GenderResult(
            gender=Gender(entry["gender"]),
            mode="lookup",
            confidence="medium",
            needs_review=True,
            reason=(
                f"lexicon hit but the entry is not verified ({detail}); "
                "the value is a curation proposal, not checked evidence"
            ),
            verified=False,
        )

    heuristics = data.gender_heuristics()
    for table_name in ("morphemes", "exception_endings", "generic_endings"):
        if table_name not in heuristics:
            continue
        match = _match_ending(cleaned, table_name)
        if match is not None:
            ending, gender = match
            return GenderResult(
                gender=Gender(gender),
                mode="inference",
                confidence="low",
                needs_review=True,
                verified=False,
                reason=(
                    f"{table_name} heuristic: ends in '-{ending}' → {gender}; "
                    "ending-based inference is never authoritative "
                    "(known exceptions exist, e.g. Greek -ma neuters)"
                ),
            )

    return GenderResult(
        gender=None,
        mode="unknown",
        confidence="none",
        needs_review=True,
        reason="no lexicon hit and no applicable ending heuristic; refusing to guess",
        verified=False,
    )
