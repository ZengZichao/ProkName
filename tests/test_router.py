"""Unit tests: dual-code routing.

The router answers two different questions and they are kept apart:

* ``eligible_paths`` — how may THIS taxon be named? (the routing answer)
* ``conflict_guidance`` — what is already known about a name that exists?
  (an advisory note, never a route for the new taxon)

They used to share one list, so a MAG whose name was already taken appeared to
have an "ICNP path". ``status`` says which situation the result is in:
``routed`` / ``needs_source`` / ``conflict`` / ``needs_review``.

The ICNP-priority premise is community practice, not an article of either code;
the guidance keeps the SeqCode option visible and labels the advice with its
provenance and as-of date.
"""

import itertools

import pytest

from prokname.routing import RouteSource, route
from prokname.routing.router import (
    ICNP_OCCUPANCY_NOTE,
    PREEMPTION_AS_OF,
    PREEMPTION_PROVENANCE,
    ROUTE_ROLES,
)

ALL_ROUTING_INPUTS = list(itertools.product(
    [s.value for s in RouteSource], (False, True), (None, False, True),
))


def test_unknown_source_asks_first_but_stays_indexable():
    """Never hand callers an empty list they index with [0]."""
    r = route("unknown")
    assert any("specify" in w for w in r.warnings)
    assert r.status == "needs_source"
    assert len(r.eligible_paths) == 1
    entry = r.eligible_paths[0]
    assert entry.role == "needs-source"
    assert entry.code == "unknown", "must not read as a recommended code path"
    assert any("until the data source is known" in t for t in entry.tradeoffs)
    assert r.primary_path is entry
    assert r.path_for("ICNP") is None
    assert r.path_for("SeqCode") is None


def test_primary_path_is_none_only_when_there_is_really_no_path():
    r = route("pure_culture", icnp_occupied=False)
    assert r.primary_path is r.eligible_paths[0]


def test_icnp_occupancy_is_guidance_not_a_route():
    """An occupied name leaves NO eligible path; the advice is separate."""
    r = route(RouteSource.MAG, icnp_occupied=True)
    assert r.status == "conflict"
    assert r.eligible_paths == [], (
        "a name that is already taken is not a routing option for a new taxon"
    )
    assert [p.role for p in r.conflict_guidance] == [
        "conflict-guidance", "conflict-guidance"
    ]
    assert [p.code for p in r.conflict_guidance] == ["ICNP", "SeqCode"], (
        "ICNP guidance first, SeqCode kept visible"
    )
    assert any("pre-emption" in w for w in r.warnings)
    joined = " ".join(r.warnings)
    assert "not a code requirement" in joined
    assert "dual-listing" in joined
    for path in r.conflict_guidance:
        assert path.provenance == PREEMPTION_PROVENANCE
    seqcode = r.conflict_guidance[1]
    assert any("legally reachable" in t for t in seqcode.tradeoffs)
    assert any("curator" in t.lower() for t in seqcode.tradeoffs)
    icnp = r.conflict_guidance[0]
    assert any("no sequence-only type route" in t for t in icnp.tradeoffs)


def test_preemption_provenance_names_what_was_checked_and_what_was_not():
    """The provenance string must be falsifiable from the repo alone."""
    assert PREEMPTION_AS_OF in PREEMPTION_PROVENANCE
    assert "pending expert sign-off" in PREEMPTION_PROVENANCE
    assert "seqcode-documentation" in PREEMPTION_PROVENANCE
    assert "not an article of" in PREEMPTION_PROVENANCE.lower()
    assert "community practice" in PREEMPTION_PROVENANCE
    assert "not a code requirement" in PREEMPTION_PROVENANCE
    assert "recognises ICNP priority" not in PREEMPTION_PROVENANCE
    assert "recognises ICNP priority" not in ICNP_OCCUPANCY_NOTE
    assert "precondition" not in ICNP_OCCUPANCY_NOTE.lower().replace("-", ""), (
        "the occupancy check may not be phrased as a precondition any more"
    )
    assert "not a code requirement" in ICNP_OCCUPANCY_NOTE


def test_unknown_source_with_occupancy_reports_the_conflict():
    """The routing signal must survive the unknown-source branch."""
    r = route("unknown", icnp_occupied=True)
    joined = " ".join(r.warnings)
    assert "ICNP pre-emption" in joined
    assert "occupied" in joined
    assert r.status == "conflict"
    assert r.eligible_paths == []
    assert [p.code for p in r.conflict_guidance] == ["ICNP", "SeqCode"]


def test_pure_culture_yields_both_paths_with_tradeoffs():
    r = route("pure_culture", icnp_occupied=False)
    codes = {p.code: p for p in r.eligible_paths}
    assert set(codes) == {"ICNP", "SeqCode"}
    assert codes["ICNP"].role == "default"
    assert codes["SeqCode"].role == "alternative"
    assert any("type strain" in t for t in codes["ICNP"].tradeoffs)
    assert any("also accepts cultured" in t for t in codes["SeqCode"].tradeoffs)
    assert r.status == "routed"


def test_mag_routes_seqcode_only():
    r = route("MAG", icnp_occupied=False)
    assert len(r.eligible_paths) == 1
    assert r.eligible_paths[0].code == "SeqCode"
    assert r.eligible_paths[0].role == "only-viable"
    assert any("completeness" in t for t in r.eligible_paths[0].tradeoffs)


def test_candidatus_mentions_roman_prefix_formatting():
    r = route("MAG", candidatus=True, icnp_occupied=False)
    assert any("roman" in t for t in r.eligible_paths[0].tradeoffs)


def test_contradictory_pure_culture_candidatus_is_not_resolved_silently():
    """A warning followed by a single definitive path hid the contradiction."""
    r = route("pure_culture", candidatus=True, icnp_occupied=False)
    assert r.status == "needs_review"
    assert [(p.code, p.role) for p in r.eligible_paths] == [
        ("ICNP", "needs-clarification"),
        ("SeqCode", "needs-clarification"),
    ]
    assert any("contradictory input" in w for w in r.warnings)


def test_unchecked_occupancy_yields_provisional_paths():
    r = route("MAG", icnp_occupied=None)
    assert any("provisional" in w for w in r.warnings)
    assert r.eligible_paths
    assert all(p.provenance == "" for p in r.eligible_paths), (
        "only the pre-emption advice carries a provenance string"
    )


def test_guidance_serialises_provenance_only_when_present():
    r = route("MAG", icnp_occupied=True)
    payloads = r.as_dict()["conflict_guidance"]
    assert all("provenance" in p for p in payloads)
    plain = route("MAG", icnp_occupied=False).as_dict()["eligible_paths"]
    assert all("provenance" not in p for p in plain), (
        "an unremarkable path must not carry an empty provenance key"
    )


def test_gtdb_boundary_always_noted():
    for src in ("pure_culture", "MAG", "SAG"):
        assert any("GTDB" in n for n in route(src).notes)


# --------------------------------------------------------------------------- #
# Structural invariants over the whole input space
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("source,candidatus,occupied", ALL_ROUTING_INPUTS)
def test_every_routing_input_has_a_well_defined_shape(source, candidatus, occupied):
    r = route(source, candidatus=candidatus, icnp_occupied=occupied)
    assert r.status in ("routed", "needs_source", "conflict", "needs_review")
    if r.status == "conflict":
        assert r.eligible_paths == []
        assert r.primary_path is None
    else:
        assert r.eligible_paths, f"no eligible path for {source}/{candidatus}/{occupied}"
        assert r.primary_path is r.eligible_paths[0]
    assert all(p.role for p in r.eligible_paths + r.conflict_guidance)
    payload = r.as_dict()
    assert "eligible_paths" in payload and "conflict_guidance" in payload
    assert payload["status"] == r.status


def test_emitted_roles_stay_inside_the_declared_vocabulary():
    """`presentation/decision.py` styles roles by exact string; drift fails here."""
    emitted: set[str] = set()
    for source, candidatus, occupied in ALL_ROUTING_INPUTS:
        r = route(source, candidatus=candidatus, icnp_occupied=occupied)
        emitted |= {p.role for p in r.eligible_paths + r.conflict_guidance}
    assert emitted <= ROUTE_ROLES, f"undocumented role(s): {emitted - ROUTE_ROLES}"
    assert emitted == ROUTE_ROLES, (
        f"declared but never emitted: {ROUTE_ROLES - emitted}"
    )
    assert {"default", "alternative", "only-viable", "conflict-guidance"} <= emitted


def test_only_viable_is_never_simultaneously_the_default_route():
    """MAG/SAG/Candidatus = SeqCode-only is a CONSTRAINT, not a green 'recommended'."""
    for source, candidatus in (("MAG", False), ("SAG", False), ("MAG", True),
                               ("SAG", True)):
        r = route(source, candidatus=candidatus, icnp_occupied=False)
        roles = {p.role for p in r.eligible_paths}
        assert roles == {"only-viable"}
        assert [p.code for p in r.eligible_paths] == ["SeqCode"]
        assert all(p.provenance == "" for p in r.eligible_paths)
    assert {p.role for p in route("pure_culture", icnp_occupied=False).eligible_paths} == {
        "default", "alternative"
    }


def test_preempted_seqcode_guidance_carries_its_warning():
    """Keeping the SeqCode entry visible is only correct with the cost attached."""
    for source in ("pure_culture", "MAG", "SAG"):
        r = route(source, icnp_occupied=True)
        seqcode = next(p for p in r.conflict_guidance if p.code == "SeqCode")
        assert seqcode.role == "conflict-guidance"
        assert seqcode.provenance == PREEMPTION_PROVENANCE
        joined = " ".join(seqcode.tradeoffs)
        assert "dual listing" in joined or "dual-listing" in joined
        assert "legally reachable" in joined
        assert r.conflict_guidance[0].code == "ICNP", "conflict guidance comes first"
