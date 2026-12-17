"""Outbreak outcome surfaces keyed by introductions k (Stan or fixture)."""

from __future__ import annotations

import csv
import json
import math
import os
from dataclasses import dataclass, field
from importlib import resources
from typing import Any, Iterable

from picard_framework.analysis._io import allowed_roots, read_json, safe_path
from simulation_utils.calibration_status import (
    MissingSurfaceKeyError,
    WithdrawnBaselineError,
    check_baseline_not_withdrawn,
    extract_calibration_status,
    is_withdrawn_record,
    withdrawn_reason,
)
from simulation_utils.paths import validated_open

SURFACE_JSON = "outbreak_surface.json"
SURFACE_CSV = "outbreak_surface.csv"
_SURFACE_SUBDIRS = ("", "posterior", "boundary")
_META_SIDECARS = ("calibration_status.json", "surface_meta.json")


@dataclass(frozen=True)
class SurfacePoint:
    p_trigger: float
    e_ar: float
    p_accel: float
    e_cost_onboard: float
    e_peak_epoch: float | None = None


@dataclass
class OutbreakSurface:
    """Collection of response curves keyed by (platform, pathogen, response)."""

    curves: dict[tuple[str, str, str], dict[str, list[float]]]
    source: str
    calibration_status: str = "research_only_open_ledger"
    withdrawn: bool = False
    withdrawn_reason: str = ""
    curve_metadata: dict[tuple[str, str, str], dict[str, Any]] = field(
        default_factory=dict,
    )

    @property
    def is_fixture(self) -> bool:
        return self.source.startswith("fixture:")

    def lookup(
        self,
        *,
        platform_class: str,
        pathogen: str,
        baseline_response: str,
        k: float,
        allow_withdrawn: bool = False,
    ) -> SurfacePoint:
        """Interpolate exact ``(platform_class, pathogen, baseline_response)`` curve.

        Fails closed with :class:`WithdrawnBaselineError` on withdrawn surfaces
        or curves and :class:`MissingSurfaceKeyError` when the requested key is
        absent (silent cross-pathogen/platform fallback is disabled, ADV-025).
        """
        if self.withdrawn and not allow_withdrawn:
            raise WithdrawnBaselineError(
                f"OutbreakSurface ({self.source}) is withdrawn"
                + (f": {self.withdrawn_reason}" if self.withdrawn_reason else "")
            )
        key = (platform_class, pathogen, baseline_response)
        curve = self.curves.get(key)
        if curve is None:
            available = sorted(self.curves)
            raise MissingSurfaceKeyError(
                f"OutbreakSurface ({self.source}) has no curve for "
                f"platform_class={platform_class!r}, pathogen={pathogen!r}, "
                f"baseline_response={baseline_response!r}; available keys: "
                f"{available}. Silent cross-pathogen/platform fallback is "
                "disabled (ADV-025)."
            )
        meta = self.curve_metadata.get(key)
        check_baseline_not_withdrawn(
            meta,
            context=f"OutbreakSurface curve {key} ({self.source})",
            allow_withdrawn=allow_withdrawn,
        )
        return _interpolate_curve(curve, float(k))


def _point_at_index(curve: dict[str, list[float]], i: int) -> SurfacePoint:
    peak = curve.get("E_peak_epoch")
    return SurfacePoint(
        p_trigger=curve["P_trigger"][i],
        e_ar=curve["E_AR"][i],
        p_accel=curve["P_accel"][i],
        e_cost_onboard=curve["E_cost_onboard"][i],
        e_peak_epoch=peak[i] if peak else None,
    )


def _interpolate_curve(curve: dict[str, list[float]], k: float) -> SurfacePoint:
    ks = curve["k"]
    if not ks:
        raise ValueError("empty outbreak curve")
    if k <= ks[0]:
        return _point_at_index(curve, 0)
    if k >= ks[-1]:
        return _point_at_index(curve, -1)

    for i in range(len(ks) - 1):
        k0, k1 = ks[i], ks[i + 1]
        if not (k0 <= k <= k1):
            continue
        t = 0.0 if k1 == k0 else (k - k0) / (k1 - k0)

        def lerp(a: list[float]) -> float:
            return float(a[i]) * (1.0 - t) + float(a[i + 1]) * t

        peak_list = curve.get("E_peak_epoch")
        return SurfacePoint(
            p_trigger=lerp(curve["P_trigger"]),
            e_ar=lerp(curve["E_AR"]),
            p_accel=lerp(curve["P_accel"]),
            e_cost_onboard=lerp(curve["E_cost_onboard"]),
            e_peak_epoch=lerp(peak_list) if peak_list else None,
        )

    nearest = min(range(len(ks)), key=lambda idx: abs(ks[idx] - k))
    return _point_at_index(curve, nearest)


def _curve_from_row_lists(
    k: list[float],
    p_trigger: list[float],
    e_ar: list[float],
    p_accel: list[float],
    e_cost: list[float],
    e_peak: list[float] | None = None,
) -> dict[str, list[float]]:
    order = sorted(range(len(k)), key=lambda i: k[i])
    curve: dict[str, list[float]] = {
        "k": [float(k[i]) for i in order],
        "P_trigger": [float(p_trigger[i]) for i in order],
        "E_AR": [float(e_ar[i]) for i in order],
        "P_accel": [float(p_accel[i]) for i in order],
        "E_cost_onboard": [float(e_cost[i]) for i in order],
    }
    if e_peak is not None:
        curve["E_peak_epoch"] = [float(e_peak[i]) for i in order]
    return curve


def _extract_curve_meta(entry: dict[str, Any]) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    for key in ("calibration_status", "baseline_status", "status", "withdrawn", "baseline_withdrawn", "withdrawn_reason"):
        if key in entry:
            meta[key] = entry[key]
    return meta


def _parse_surface_payload(
    payload: dict[str, Any],
) -> tuple[
    dict[tuple[str, str, str], dict[str, list[float]]],
    dict[tuple[str, str, str], dict[str, Any]],
]:
    curves: dict[tuple[str, str, str], dict[str, list[float]]] = {}
    curve_meta: dict[tuple[str, str, str], dict[str, Any]] = {}
    for entry in payload.get("surfaces", []):
        key = (
            str(entry["platform_class"]),
            str(entry["pathogen"]),
            str(entry.get("baseline_response", "vsp")),
        )
        peak = entry.get("E_peak_epoch")
        curves[key] = _curve_from_row_lists(
            list(entry["k"]),
            list(entry["P_trigger"]),
            list(entry["E_AR"]),
            list(entry["P_accel"]),
            list(entry["E_cost_onboard"]),
            list(peak) if peak is not None else None,
        )
        meta = _extract_curve_meta(entry)
        if meta:
            curve_meta[key] = meta
    return curves, curve_meta


def _load_default_fixture_payload() -> dict[str, Any]:
    root = resources.files("picard_framework.analysis.boundary")
    text = (root / "fixtures" / SURFACE_JSON).read_text(encoding="utf-8")
    return json.loads(text)


def _surface_from_payload(
    payload: dict[str, Any],
    *,
    source: str,
    default_status: str,
    allow_withdrawn: bool = False,
) -> OutbreakSurface:
    check_baseline_not_withdrawn(
        payload,
        context=f"outbreak surface {source}",
        allow_withdrawn=allow_withdrawn,
    )
    curves, curve_meta = _parse_surface_payload(payload)
    if not curves:
        raise ValueError(f"Empty outbreak surface at {source}")
    reason = withdrawn_reason(payload) or ""
    return OutbreakSurface(
        curves=curves,
        source=source,
        calibration_status=extract_calibration_status(payload, default=default_status),
        withdrawn=is_withdrawn_record(payload),
        withdrawn_reason=reason,
        curve_metadata=curve_meta,
    )


def load_fixture_surface(
    path: str | None = None,
    *,
    allow_withdrawn: bool = False,
) -> OutbreakSurface:
    """Load packaged or explicit fixture JSON (CLI path must be under CWD)."""
    if path is None:
        payload = _load_default_fixture_payload()
        return _surface_from_payload(
            payload,
            source="fixture:default",
            default_status="synthetic_fixture",
            allow_withdrawn=allow_withdrawn,
        )

    resolved = safe_path(path)
    payload = read_json(resolved)
    return _surface_from_payload(
        payload,
        source=f"fixture:{resolved}",
        default_status="synthetic_fixture",
        allow_withdrawn=allow_withdrawn,
    )


def _empty_curve_bucket() -> dict[str, list[float]]:
    return {
        "k": [],
        "P_trigger": [],
        "E_AR": [],
        "P_accel": [],
        "E_cost_onboard": [],
        "E_peak_epoch": [],
    }


def _all_peaks_missing(peak: list[float]) -> bool:
    return all(math.isnan(x) for x in peak)


def _parse_csv_row_meta(row: dict[str, Any]) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    for key in ("calibration_status", "baseline_status", "status", "withdrawn_reason"):
        val = row.get(key)
        if val not in (None, ""):
            meta[key] = str(val).strip()
    raw_flag = str(row.get("withdrawn") or "").strip().lower()
    if raw_flag in ("true", "1", "yes"):
        meta["withdrawn"] = True
    return meta


def _load_surface_csv(
    path: str,
) -> tuple[
    dict[tuple[str, str, str], dict[str, list[float]]],
    dict[tuple[str, str, str], dict[str, Any]],
]:
    grouped: dict[tuple[str, str, str], dict[str, list[float]]] = {}
    curve_meta: dict[tuple[str, str, str], dict[str, Any]] = {}
    with validated_open(path, allowed_roots=allowed_roots(), encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            key = (
                str(row["platform_class"]),
                str(row["pathogen"]),
                str(row.get("baseline_response") or "vsp"),
            )
            bucket = grouped.setdefault(key, _empty_curve_bucket())
            bucket["k"].append(float(row["k"]))
            bucket["P_trigger"].append(float(row["P_trigger"]))
            bucket["E_AR"].append(float(row["E_AR"]))
            bucket["P_accel"].append(float(row.get("P_accel") or 0.0))
            bucket["E_cost_onboard"].append(float(row.get("E_cost_onboard") or 0.0))
            if row.get("E_peak_epoch") not in (None, ""):
                bucket["E_peak_epoch"].append(float(row["E_peak_epoch"]))
            else:
                bucket["E_peak_epoch"].append(float("nan"))
            row_meta = _parse_csv_row_meta(row)
            if row_meta:
                curve_meta.setdefault(key, {}).update(row_meta)

    curves: dict[tuple[str, str, str], dict[str, list[float]]] = {}
    for key, raw in grouped.items():
        peak = raw["E_peak_epoch"]
        peak_out = None if _all_peaks_missing(peak) else peak
        curves[key] = _curve_from_row_lists(
            raw["k"],
            raw["P_trigger"],
            raw["E_AR"],
            raw["P_accel"],
            raw["E_cost_onboard"],
            peak_out,
        )
    return curves, curve_meta


def _find_stan_surface_files(stan_fit_dir: str) -> list[str]:
    """Candidate outbreak surface files under a Stan fit directory."""
    root = safe_path(stan_fit_dir)
    names = (SURFACE_JSON, SURFACE_CSV)
    candidates: list[str] = []
    for sub in _SURFACE_SUBDIRS:
        base = root if not sub else os.path.join(root, sub)
        for name in names:
            candidates.append(os.path.join(base, name))
    return [p for p in candidates if os.path.isfile(p)]


def _load_stan_sidecar_meta(stan_fit_dir: str, surface_path: str) -> dict[str, Any]:
    """Read optional sidecar calibration metadata next to a Stan surface."""
    dirs = [os.path.dirname(surface_path), safe_path(stan_fit_dir)]
    seen: set[str] = set()
    merged: dict[str, Any] = {}
    for directory in dirs:
        if directory in seen:
            continue
        seen.add(directory)
        for name in _META_SIDECARS:
            candidate = os.path.join(directory, name)
            if os.path.isfile(candidate):
                data = read_json(candidate)
                if isinstance(data, dict):
                    merged.update(data)
    return merged


def load_stan_surface(
    stan_fit_dir: str,
    *,
    allow_withdrawn: bool = False,
) -> OutbreakSurface:
    """Load outbreak surface tables exported beside a Stan fit.

    Expected formats:
    - outbreak_surface.json (same schema as fixtures)
    - outbreak_surface.csv with columns platform_class,pathogen,baseline_response,k,...
    """
    files = _find_stan_surface_files(stan_fit_dir)
    if not files:
        raise FileNotFoundError(
            f"No {SURFACE_JSON} or {SURFACE_CSV} under {stan_fit_dir}; "
            "export a k-indexed surface or pass --lookup fixture explicitly"
        )
    path = files[0]
    sidecar = _load_stan_sidecar_meta(stan_fit_dir, path)
    check_baseline_not_withdrawn(
        sidecar,
        context=f"Stan surface metadata under {stan_fit_dir}",
        allow_withdrawn=allow_withdrawn,
    )
    if path.endswith(".json"):
        payload = read_json(path)
        combined = {**sidecar, **payload}
        return _surface_from_payload(
            combined,
            source=f"stan:{path}",
            default_status="research_only_open_ledger",
            allow_withdrawn=allow_withdrawn,
        )

    curves, curve_meta = _load_surface_csv(path)
    if not curves:
        raise ValueError(f"Empty outbreak surface at {path}")
    return OutbreakSurface(
        curves=curves,
        source=f"stan:{path}",
        calibration_status=extract_calibration_status(
            sidecar, default="research_only_open_ledger",
        ),
        withdrawn=is_withdrawn_record(sidecar),
        withdrawn_reason=withdrawn_reason(sidecar) or "",
        curve_metadata=curve_meta,
    )


def load_outbreak_surface(
    *,
    lookup: str = "auto",
    stan_fit_dir: str | None = None,
    fixture_path: str | None = None,
    allow_fixture_fallback: bool = False,
    allow_withdrawn: bool = False,
) -> OutbreakSurface:
    """Resolve outbreak surface from Stan fit and/or fixture.

    ``lookup``: ``auto`` | ``fixture`` | ``stan``.

    Under ``auto``, silent fallback from a missing Stan surface to a synthetic
    fixture is disabled by default (ADV-025): callers must pass an existing
    ``stan_fit_dir``, pass ``lookup="fixture"`` explicitly, or opt in via
    ``allow_fixture_fallback=True`` (used by ``--smoke``).
    """
    mode = (lookup or "auto").lower()
    if mode not in ("auto", "fixture", "stan"):
        raise ValueError(f"Unknown lookup mode: {lookup}")

    if mode == "fixture":
        return load_fixture_surface(fixture_path, allow_withdrawn=allow_withdrawn)

    if mode == "stan":
        if not stan_fit_dir:
            raise ValueError("--stan-fit is required when --lookup stan")
        return load_stan_surface(stan_fit_dir, allow_withdrawn=allow_withdrawn)

    # auto: fail closed unless Stan surface exists or explicit fixture fallback opted in
    if stan_fit_dir:
        try:
            return load_stan_surface(stan_fit_dir, allow_withdrawn=allow_withdrawn)
        except FileNotFoundError:
            if not allow_fixture_fallback:
                raise
    if fixture_path or allow_fixture_fallback:
        return load_fixture_surface(fixture_path, allow_withdrawn=allow_withdrawn)
    raise FileNotFoundError(
        "No --stan-fit supplied under --lookup auto; silent fallback to "
        "synthetic fixture surfaces is disabled (ADV-025). Supply --stan-fit "
        "or pass --lookup fixture / --smoke explicitly."
    )


def surface_keys(surface: OutbreakSurface) -> Iterable[tuple[str, str, str]]:
    return surface.curves.keys()
