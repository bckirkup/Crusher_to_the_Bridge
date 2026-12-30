"""Zero-epoch Norovirus provisioned-receipt stream probe.

The probe reproduces the deterministic pre-voyage portion of
``TransmissionCore``'s PROVISIONED-SOURCE receipt planner for the proven
``single_line_receipt`` layer. Multi-receipt layers fail closed because their
service-venue allocation cannot be represented by this probe's compact
service-availability contract. This is deliberately not a simulation: no ship,
agents, venues beyond that contract, or epoch state are constructed.

Strata are a population partition. A seed is assigned to the first canonical
item line carrying an infectious, service-eligible receipt; ``null`` means no
such receipt. This canonical-first rule makes multi-line seeds exactly one
stratum member, so the stratum probabilities sum to one and exact unconditional
importance weighting is defined. Multi-line composition remains visible in the
selected-seed receipt rows rather than being hidden.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations
from typing import Any

import numpy as np

from engines.transmission_core import (
    _COMMON_SOURCE_ARM_VOYAGE_RATES,
    _COMMON_SOURCE_ITEM_LINE_META,
    _COMMON_SOURCE_LOT_MINT_VOYAGE_RATES,
    _COMMON_SOURCE_SPECS,
    _COMMON_SOURCE_STREAM_KEY,
    _PROVISIONED_SOURCE_FALLBACK_ID,
    COMMON_SOURCE_LOT_ITEM_LINES,
    COMMON_SOURCE_LOT_LAYER_MODE_ABSENT,
    COMMON_SOURCE_LOT_LAYER_MODES,
    COMMON_SOURCE_LOT_MINT_MODEL_ABSENT,
    COMMON_SOURCE_PREPARATION_SURVIVAL_MODE_ABSENT,
    COMMON_SOURCE_PREPARATION_SURVIVAL_MODES,
    _provisioning_source_registry,
)
from picard_framework.analysis.pre_voyage_seed_bank import (
    NULL_STRATUM,
    PreVoyageProbeResult,
)
from simulation_utils.witness_digest import canonical_json, sha256_json_lines


def _normalized_mode(raw: Any, valid_modes: Any, default: str) -> str:
    mode = str(raw or default).strip().lower()
    return mode if mode in valid_modes else default


def _clamped_uniform_bounds(spec: Any) -> tuple[float, float]:
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        lo, hi = float(spec[0]), float(spec[1])
    else:
        try:
            lo = hi = float(spec)
        except (TypeError, ValueError):
            lo = hi = 0.0
    lo = max(0.0, lo)
    return lo, max(lo, hi)


def _uniform_mean(spec: Any) -> float:
    lo, hi = _clamped_uniform_bounds(spec)
    return 0.5 * (lo + hi)


def _uniform_raw_moment(spec: Any, order: int) -> float:
    """Raw moment E[U^order] after the engine's scalar/range clamping."""
    lo, hi = _clamped_uniform_bounds(spec)
    if order == 0:
        return 1.0
    if lo == hi:
        return lo ** order
    return (hi ** (order + 1) - lo ** (order + 1)) / ((order + 1) * (hi - lo))


def _draw_spec(rng: np.random.Generator, spec: Any) -> float:
    """Mirror the engine receipt-spec draw, including degenerate ranges."""
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        lo, hi = _clamped_uniform_bounds(spec)
        return float(rng.uniform(lo, hi))
    try:
        return max(0.0, float(spec))
    except (TypeError, ValueError):
        return 0.0


def _draw_count(rng: np.random.Generator, spec: Any) -> int:
    if isinstance(spec, (list, tuple)) and len(spec) == 2:
        lo, hi = int(float(spec[0])), int(float(spec[1]))
        lo, hi = max(1, lo), max(lo, hi)
        return int(rng.integers(lo, hi + 1))
    try:
        return max(1, int(float(spec)))
    except (TypeError, ValueError):
        return 1


def _rate_names(lot_mode: str, handler_mode: str, diner_mode: str) -> tuple[str, ...]:
    return (
        _COMMON_SOURCE_LOT_MINT_VOYAGE_RATES["provisioned_source"][lot_mode]
        + _COMMON_SOURCE_ARM_VOYAGE_RATES["ill_handler"][handler_mode]
        + _COMMON_SOURCE_ARM_VOYAGE_RATES["ill_diner"][diner_mode]
    )


def _arm_mode(raw: Any) -> str:
    return (
        "independent"
        if str(raw or "object").strip().lower() == "independent"
        else "object"
    )


def _first_canonical(lines: list[str]) -> str:
    return lines[0] if lines else NULL_STRATUM


@dataclass(frozen=True)
class FoodReceiptStreamProbe:
    """Zero-epoch probe for the active provisioned-source receipt layer."""

    pathogen_id: str
    source_id: str
    lot_layer_mode: str
    preparation_survival_mode: str
    prevalence_scale_spec: Any
    receipts_per_item_line_spec: Any
    q_source_by_item_line: Mapping[str, Any] | None
    rate_names: tuple[str, ...]
    rate_specs: Mapping[str, Any]
    service_venues_present: bool = True
    stream_key: int = _COMMON_SOURCE_STREAM_KEY

    @classmethod
    def from_transmission_config(
        cls,
        transmission_config: Mapping[str, Any],
        pathogen_profile: Mapping[str, Any],
        *,
        pathogen_id: str = "norwalk_gi",
        service_venues_present: bool = True,
    ) -> "FoodReceiptStreamProbe":
        """Resolve the same single-source configuration the engine resolves."""
        cs = dict(transmission_config.get("common_source") or {})
        mint_raw = cs.get("lot_mint_model", COMMON_SOURCE_LOT_MINT_MODEL_ABSENT)
        if str(mint_raw).strip().lower() != "provisioned_source":
            raise ValueError("only provisioned_source receipt probing is supported")
        ps = cs.get("provisioned_source")
        if not isinstance(ps, Mapping):
            ps = {}
        registry = _provisioning_source_registry()
        source_id = str(
            ps.get("source_id")
            or registry.get("default_source")
            or _PROVISIONED_SOURCE_FALLBACK_ID
        )
        entry = (registry.get("sources") or {}).get(source_id) or {}
        q_source_spec = ps.get("q_source", entry.get("q_source"))
        q_by_line = ps.get("q_source_by_item_line", entry.get("q_source_by_item_line"))
        cs_cfg = dict(cs)
        if q_source_spec is not None:
            cs_cfg["q_source"] = q_source_spec
        profile_block = dict(pathogen_profile.get("common_source_events") or {})
        names = _rate_names(
            _arm_mode(cs.get("lot_mode")),
            _arm_mode(cs.get("handler_mode")),
            _arm_mode(cs.get("diner_mode")),
        )
        rate_specs = {
            name: _effective_rate_spec(cs_cfg, profile_block, name)
            for name in names
        }
        return cls(
            pathogen_id=str(pathogen_id),
            source_id=source_id,
            lot_layer_mode=_normalized_mode(
                ps.get("lot_layer_mode"),
                COMMON_SOURCE_LOT_LAYER_MODES,
                COMMON_SOURCE_LOT_LAYER_MODE_ABSENT,
            ),
            preparation_survival_mode=_normalized_mode(
                ps.get("preparation_survival_mode"),
                COMMON_SOURCE_PREPARATION_SURVIVAL_MODES,
                COMMON_SOURCE_PREPARATION_SURVIVAL_MODE_ABSENT,
            ),
            prevalence_scale_spec=ps.get("prevalence_scale", 1.0),
            receipts_per_item_line_spec=ps.get("receipts_per_item_line"),
            q_source_by_item_line=(
                dict(q_by_line) if isinstance(q_by_line, Mapping) else None
            ),
            rate_names=names,
            rate_specs=rate_specs,
            service_venues_present=bool(service_venues_present),
        )

    def _draw_rate(self, rng: np.random.Generator, name: str) -> float:
        spec = self.rate_specs[name]
        lo, hi = _clamped_uniform_bounds(spec)
        if lo == hi:
            return lo
        _range, kind = _COMMON_SOURCE_SPECS[name]
        if kind == "int":
            return float(rng.integers(int(lo), int(hi) + 1))
        if kind == "loguniform":
            return float(10.0 ** rng.uniform(math.log10(lo), math.log10(hi)))
        return float(rng.uniform(lo, hi))

    def _line_specs(
        self,
        rng: np.random.Generator,
        rates: Mapping[str, float],
    ) -> tuple[dict[str, float], float]:
        scale = _draw_spec(rng, self.prevalence_scale_spec)
        if self.q_source_by_item_line is None:
            q = float(rates.get("q_source", 0.0)) * scale
            return dict.fromkeys(COMMON_SOURCE_LOT_ITEM_LINES, q), scale
        specs: dict[str, float] = {}
        for item in COMMON_SOURCE_LOT_ITEM_LINES:
            entry = self.q_source_by_item_line.get(item)
            if not isinstance(entry, Mapping):
                continue
            try:
                share = max(0.0, float(entry.get("implicated_share", 1.0)))
            except (TypeError, ValueError):
                share = 0.0
            specs[item] = _draw_spec(rng, entry.get("prevalence")) * share * scale
        return specs, scale

    def probe_seed(self, seed: int) -> PreVoyageProbeResult:
        """Classify one seed by replaying only pre-voyage receipt draws."""
        if self.lot_layer_mode != "single_line_receipt":
            raise ValueError(
                "zero-epoch receipt probing is implemented only for "
                "single_line_receipt; multi-receipt venue allocation requires "
                "the venue-count contract not yet modelled",
            )
        seed_sequence = np.random.SeedSequence(
            int(seed),
            spawn_key=(self.stream_key,),
        )
        rng = np.random.default_rng(seed_sequence)
        rates = {
            name: self._draw_rate(rng, name)
            for name in self.rate_names
        }
        specs, scale = self._line_specs(rng, rates)
        rows: list[dict[str, Any]] = []
        positive_lines: list[str] = []
        for item in COMMON_SOURCE_LOT_ITEM_LINES:
            count = self._line_receipt_count(rng)
            q = float(specs.get(item, 0.0))
            for receipt_index in range(count):
                row = self._probe_receipt(
                    rng,
                    item=item,
                    q=q,
                    scale=scale,
                    receipt_index=receipt_index,
                )
                rows.append(row)
                if row["receipt_positive"]:
                    positive_lines.append(item)
        positive_lines = sorted(set(positive_lines), key=COMMON_SOURCE_LOT_ITEM_LINES.index)
        positive_rows = [row for row in rows if row["receipt_positive"]]
        negative_rows = [row for row in rows if not row["receipt_positive"]]
        detail = {
            "pathogen_id": self.pathogen_id,
            "source_id": self.source_id,
            "lot_layer_mode": self.lot_layer_mode,
            "preparation_survival_mode": self.preparation_survival_mode,
            "voyage_rate_draws": rates,
            "q_line_draws": specs,
            "prevalence_scale_draw": scale,
            "positive_item_lines": positive_lines,
            "canonical_first_assignment": positive_lines[0] if positive_lines else None,
            "receipt_rows": rows,
        }
        return PreVoyageProbeResult(
            seed=int(seed),
            stratum=_first_canonical(positive_lines),
            draw_count=len(rows),
            negative_draw_count=len(negative_rows),
            draw_sha256=sha256_json_lines(rows),
            negative_draw_sha256=sha256_json_lines(negative_rows),
            positive_draw_sha256=sha256_json_lines(positive_rows),
            detail=detail,
            manifest_detail={
                "pathogen_id": self.pathogen_id,
                "positive_item_lines": positive_lines,
                "canonical_first_assignment": positive_lines[0] if positive_lines else None,
            },
        )

    def _line_receipt_count(self, rng: np.random.Generator) -> int:
        if self.lot_layer_mode == "single_line_receipt":
            return 1
        return _draw_count(rng, self.receipts_per_item_line_spec)

    def _probe_receipt(
        self,
        rng: np.random.Generator,
        *,
        item: str,
        q: float,
        scale: float,
        receipt_index: int,
    ) -> dict[str, Any]:
        meta = _COMMON_SOURCE_ITEM_LINE_META[item]
        service_eligible = meta["preparation_class"] == "raw_or_rte_no_kill"
        uniform = float(rng.random())
        contaminated = uniform < q
        state = "none"
        if contaminated:
            state = (
                "infectious"
                if service_eligible
                else "rna_positive_noninfectious"
            )
        positive = bool(
            contaminated and service_eligible and self.service_venues_present,
        )
        return {
            "seed_stream_key": hex(self.stream_key),
            "pathogen_id": self.pathogen_id,
            "source_id": self.source_id,
            "supply_stratum": meta["supply_stratum"],
            "item_line": item,
            "scale_class": meta["scale_class"],
            "preparation_class": meta["preparation_class"],
            "service_eligible": service_eligible,
            "service_venues_present": self.service_venues_present,
            "q_line": q,
            "prevalence_scale": scale,
            "receipt_index": receipt_index,
            "uniform": uniform,
            "contamination": state,
            "receipt_positive": positive,
        }

    def analytic_stratum_probabilities(self) -> Mapping[str, float]:
        """Exact canonical-first probabilities for independent per-line draws.

        Per-line prevalence uniforms are independent; ``prevalence_scale`` may
        be scalar or one shared uniform range. The exact shared-scale raw
        moments enter every product, so no plug-in independence approximation
        is used. A fallback common ``q_source`` is correlated across lines in a
        way this compact helper does not identify and therefore fails closed.
        """
        if not self.service_venues_present:
            return {NULL_STRATUM: 1.0}
        if self.q_source_by_item_line is None:
            raise ValueError(
                "analytic canonical-first probabilities are not identifiable "
                "for fallback common q_source across correlated lines",
            )
        if self.lot_layer_mode != "single_line_receipt":
            raise ValueError(
                "analytic canonical-first probabilities are implemented only "
                "for single_line_receipt; multi-receipt line probabilities "
                "require receipt-count moments not yet modelled",
            )
        active = [
            item for item in COMMON_SOURCE_LOT_ITEM_LINES
            if self._analytic_line_active(item)
        ]
        self._validate_analytic_support(active)
        probabilities: dict[str, float] = {}
        for position, item in enumerate(active):
            probabilities[item] = self._first_positive_probability(active, position)
        probabilities[NULL_STRATUM] = self._null_probability(active)
        return {
            key: max(0.0, min(1.0, value))
            for key, value in probabilities.items()
        }

    def _analytic_line_active(self, item: str) -> bool:
        entry = (self.q_source_by_item_line or {}).get(item)
        meta = _COMMON_SOURCE_ITEM_LINE_META[item]
        if meta["preparation_class"] != "raw_or_rte_no_kill":
            return False
        return isinstance(entry, Mapping)

    def _validate_analytic_support(self, active: list[str]) -> None:
        scale_lo, scale_hi = _clamped_uniform_bounds(self.prevalence_scale_spec)
        del scale_lo
        for item in active:
            entry = (self.q_source_by_item_line or {})[item]
            _prevalence_lo, prevalence_hi = _clamped_uniform_bounds(
                entry.get("prevalence"),
            )
            share = max(0.0, float(entry.get("implicated_share", 1.0)))
            if prevalence_hi * share * scale_hi > 1.0 + 1e-15:
                raise ValueError(
                    f"receipt probability support for {item} exceeds [0, 1]",
                )

    def _q_product_expectation(self, items: tuple[str, ...]) -> float:
        if not items:
            return 1.0
        product = _uniform_raw_moment(self.prevalence_scale_spec, len(items))
        for item in items:
            entry = (self.q_source_by_item_line or {})[item]
            share = max(0.0, float(entry.get("implicated_share", 1.0)))
            product *= share * _uniform_mean(entry.get("prevalence"))
        return product

    def _signed_subset_sum(
        self,
        base: tuple[str, ...],
        extra: tuple[str, ...] = (),
    ) -> float:
        total = 0.0
        for size in range(len(base) + 1):
            sign = (-1.0) ** size
            for subset in combinations(base, size):
                total += sign * self._q_product_expectation(tuple(subset) + extra)
        return total

    def _first_positive_probability(self, active: list[str], position: int) -> float:
        previous = tuple(active[:position])
        return self._signed_subset_sum(previous, (active[position],))

    def _null_probability(self, active: list[str]) -> float:
        return self._signed_subset_sum(tuple(active))

    def manifest_context(self) -> Mapping[str, Any]:
        """Configuration witness recorded in seed-bank manifests."""
        context = {
            "probe_type": "norovirus_provisioned_receipt_stream",
            "pathogen_id": self.pathogen_id,
            "source_id": self.source_id,
            "stream_key": hex(self.stream_key),
            "lot_layer_mode": self.lot_layer_mode,
            "preparation_survival_mode": self.preparation_survival_mode,
            "service_venues_present": self.service_venues_present,
            "prevalence_scale_spec": self.prevalence_scale_spec,
            "receipts_per_item_line_spec": self.receipts_per_item_line_spec,
            "q_source_by_item_line": self.q_source_by_item_line,
            "rate_names": list(self.rate_names),
            "rate_specs": dict(self.rate_specs),
            "stratum_assignment": "first canonical positive item line; null otherwise",
            "analytic_method": (
                "independent per-line prevalence uniforms with exact shared "
                "prevalence-scale moments; canonical-first partition"
            ),
        }
        context["config_sha256"] = hashlib.sha256(
            canonical_json(context).encode("utf-8"),
        ).hexdigest()
        return context


def _effective_rate_spec(
    cs_cfg: Mapping[str, Any],
    profile_block: Mapping[str, Any],
    name: str,
) -> Any:
    """Resolve profile override > transmission override > frozen range."""
    if name in profile_block:
        return profile_block[name]
    if name in cs_cfg:
        return cs_cfg[name]
    default_range, _kind = _COMMON_SOURCE_SPECS[name]
    return list(default_range)
