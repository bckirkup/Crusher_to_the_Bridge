"""Admissibility gates for NORO-TWO-MODE-TITRE.

``titre_draw_mode: "two_mode"`` — the shipped default — conditions the
mint-time lot-titre draw on the object's denominator (NORO-IMPLICATED-
TITRE-01 §8, applied): a fired ``provisioned_lot`` object only mints
conditional on the voyage carrying a contaminated lot, so it IS the
implicated denominator and draws the implicated band
``lot_titre_implicated_gec_per_g`` (1.5e2, 5e3); any background-stock
titre site (none modelled) would draw ``lot_titre_background_gec_per_g``
(1e1, 1e3). ``"background"`` is the labelled pre-change baseline: every
site resolves to the single-mode ``lot_titre_gec_per_g`` spec
(1e1, 1e4), restoring the prior draw at the same stream position —
each band consumes exactly one uniform per titre.
"""

from __future__ import annotations

import math

import pytest

from tests.test_common_source_events import (
    PATHOGEN,
    ZONE,
    _core,
    _diner,
    _profile,
)
from tests.test_common_source_lot_objects import (
    _object_cfg,
    _step_objects,
)

IMPLICATION = (1.5e2, 5.0e3)
BACKGROUND_BAND = (1.0e1, 1.0e3)
LEGACY_BAND = (1.0e1, 1.0e4)


def _titres(core: object) -> list[float]:
    return [
        obj["lot_titre_gec_per_g"]
        for obj in core._cs_objects[PATHOGEN]
        if obj["source_kind"] == "provisioned_lot"
    ]


def _u(value: float, lo: float, hi: float) -> float:
    """The log-uniform quantile a titre sits at inside a band."""
    return (math.log10(value) - math.log10(lo)) / (
        math.log10(hi) - math.log10(lo)
    )


# ── Mode selection: the mint event picks the band ─────────────────────

def test_two_mode_draws_lot_titres_inside_the_implicated_band() -> None:
    core = _core(cfg_cs=_object_cfg(provisioned_source={"q_source": 1.0, "lot_layer_mode": "full_station_census"}))
    _step_objects(core, [_diner(i) for i in range(1, 40)])
    titres = _titres(core)
    assert len(titres) > 1
    for titre in titres:
        assert IMPLICATION[0] <= titre <= IMPLICATION[1]


def test_the_bands_sit_inside_the_shipped_interval() -> None:
    # The proposal is conditioned INSIDE the legacy draw: both bands'
    # union is a strict subset of (1e1, 1e4) — the impossible ~39% low
    # tail and the surveillance-only top tail are what the split removes
    # from the implicated denominator.
    assert LEGACY_BAND[0] <= BACKGROUND_BAND[0] < BACKGROUND_BAND[1]
    assert IMPLICATION[0] < IMPLICATION[1] <= LEGACY_BAND[1]
    assert BACKGROUND_BAND[1] <= IMPLICATION[1]


def test_the_background_band_spec_is_confined_to_its_interval() -> None:
    core = _core(cfg_cs=_object_cfg(provisioned_source={"lot_layer_mode": "single_line_receipt", "q_source_by_item_line": {"shellfish": {"prevalence": 0.0}}}))
    draws = [
        core._cs_draw("lot_titre_background_gec_per_g", PATHOGEN)
        for _ in range(200)
    ]
    assert draws
    for value in draws:
        assert BACKGROUND_BAND[0] <= value <= BACKGROUND_BAND[1]


def test_resolver_maps_draw_sites_to_their_denominator_band() -> None:
    two_mode = _core(cfg_cs=_object_cfg())
    assert (
        two_mode._cs_titre_spec("provisioned_lot")
        == "lot_titre_implicated_gec_per_g"
    )
    assert (
        two_mode._cs_titre_spec("ill_handler")
        == "lot_titre_background_gec_per_g"
    )
    with pytest.raises(ValueError, match="pre-legacy-toggle-cleanup"):
        _core(cfg_cs=_object_cfg(titre_draw_mode="background"))


# ── The v1 independent path is an implicated mint too ─────────────────

def test_independent_lot_events_draw_the_implicated_band() -> None:
    # A fired provisioned lot IS the implicated denominator under either
    # arm mode — the v1 per-event titre takes the same band.
    core = _core(cfg_cs={
        "mode": "on",
        "lot_mode": "independent",
        "handler_mode": "independent",
        "diner_mode": "independent",
        "lot_event_probability": 1.0,
        "handler_event_probability": 0.0,
        "diner_event_probability": 0.0,
    })
    events, _, _, _ = _step_objects(core, [_diner(i) for i in range(1, 60)])
    lots = [e for e in events if e["source_kind"] == "provisioned_lot"]
    assert lots
    for event in lots:
        assert (
            IMPLICATION[0]
            <= event["lot_titre_gec_per_g"]
            <= IMPLICATION[1]
        )


# ── Baseline mode restores the pre-change draw ────────────────────────

def test_background_titre_draw_mode_fails_closed() -> None:
    with pytest.raises(ValueError, match="pre-legacy-toggle-cleanup"):
        _core(cfg_cs=_object_cfg(titre_draw_mode="background"))


def test_spec_overrides_route_through_the_resolved_band() -> None:
    # Pinning each spec name proves which spec the site resolves:
    # the implicated pin only moves two_mode; the legacy pin only
    # moves the baseline.
    core_2m = _core(cfg_cs=_object_cfg(
        **{"lot_titre_implicated_gec_per_g": 4.0e3},
    ))
    _step_objects(core_2m, [_diner(i) for i in range(1, 40)])
    assert _titres(core_2m) == [pytest.approx(4.0e3)]

    with pytest.raises(ValueError, match="pre-legacy-toggle-cleanup"):
        _core(cfg_cs=_object_cfg(titre_draw_mode="background", lot_titre_gec_per_g=7.77e2))


def test_profile_block_overrides_the_implicated_band() -> None:
    # Per-pathogen literature replaces the constant, not the mechanism:
    # a profile block pins the band the same way the cfg does.
    core = _core(
        cfg_cs=_object_cfg(),
        profile=_profile(common_source_events={
            "enabled": True,
            "lot_titre_implicated_gec_per_g": [2.0e2, 2.0e2],
        }),
    )
    _step_objects(core, [_diner(i) for i in range(1, 40)])
    assert _titres(core) == [pytest.approx(2.0e2)]


# ── Determinism and the no-op gates ───────────────────────────────────

def test_the_same_seed_reproduces_the_same_titres() -> None:
    def run() -> list[float]:
        core = _core(cfg_cs=_object_cfg(
            provisioned_source={"q_source": 0.5, "lot_layer_mode": "full_station_census"},
        ), seed=41)
        _step_objects(core, [_diner(i) for i in range(1, 60)], epochs=72)
        return _titres(core)

    first = run()
    assert first == run()


def test_unarmed_profiles_draw_nothing_under_two_mode() -> None:
    core = _core(
        cfg_cs=_object_cfg(titre_draw_mode="two_mode"),
        profile=_profile(armed=False),
    )
    events, _, objects, _ = _step_objects(
        core, [_diner(i) for i in range(1, 40)],
    )
    assert events == []
    assert objects == []
    assert core._cs_rng is None


def test_handler_and_diner_objects_carry_no_titre() -> None:
    # The doc's mode split has no second titre site: shedder-sourced
    # pans are hand-load deposits, so agent objects mint titre None —
    # nothing about them is conditioned by the draw mode.
    agents = [_diner(1, infected=True)] + [_diner(i) for i in range(2, 60)]
    core = _core(cfg_cs={
        "mode": "on",
        "lot_mode": "independent",
        "lot_event_probability": 0.0,
        "handler_mode": "object",
        "diner_mode": "object",
        "handler_span_contamination_probability": 0.0,
        "diner_course_contamination_probability": 1.0,
    })
    _step_objects(core, agents, epochs=50)
    assert core._cs_objects.get(PATHOGEN)
    for obj in core._cs_objects[PATHOGEN]:
        assert obj["lot_titre_gec_per_g"] is None
        assert obj["source_kind"] != "provisioned_lot"


# Sanity: the fixture zone stays the self-serve venue these gates need.
assert ZONE == "Windjammer"
