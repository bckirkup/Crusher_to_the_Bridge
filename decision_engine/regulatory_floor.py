"""CDC VSP 4.4.1.1.1 regulatory floor validation for decision actions (ADV-028).

Ensures Stackelberg command policies and external utility optimizers cannot
suppress legally mandated crew duty exclusion, symptomatic isolation, or VSP
reporting SOPs by omitting them from ``authorize_sop_subset`` or issuing
``deactivate_sop``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

# Default non-suppressible CDC VSP 4.4.1.1.1 / VSP reporting floor SOPs.
DEFAULT_VSP_REGULATORY_FLOOR_SOPS: frozenset[str] = frozenset({
    "SOP-008",  # Individual Symptomatic Confinement / crew exclusion
    "SOP-010",  # VSP-Threshold Mass Isolation / reporting floor
})

DEFAULT_VSP_STANDARD_REF = "CDC VSP 4.4.1.1.1"


class RegulatoryFloorViolationError(ValueError):
    """Raised when a decision action attempts to suppress a VSP floor SOP."""


@dataclass(frozen=True)
class RegulatoryFloorConfig:
    """Configurable VSP regulatory floor enforced fail-closed by default."""

    enabled: bool = True
    required_sops: frozenset[str] = DEFAULT_VSP_REGULATORY_FLOOR_SOPS
    require_crew_duty_exclusion: bool = True
    require_vsp_reporting: bool = True
    standard_ref: str = DEFAULT_VSP_STANDARD_REF

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "required_sops": sorted(self.required_sops),
            "require_crew_duty_exclusion": self.require_crew_duty_exclusion,
            "require_vsp_reporting": self.require_vsp_reporting,
            "standard_ref": self.standard_ref,
        }


def resolve_regulatory_floor(
    decision_cfg: Mapping[str, Any] | None = None,
) -> RegulatoryFloorConfig:
    """Resolve regulatory floor settings, defaulting to fail-closed ON."""
    if not isinstance(decision_cfg, Mapping):
        return RegulatoryFloorConfig()
    raw = decision_cfg.get("regulatory_floor")
    if not isinstance(raw, Mapping) and isinstance(decision_cfg.get("decision_engine"), Mapping):
        raw = decision_cfg["decision_engine"].get("regulatory_floor")
    if not isinstance(raw, Mapping):
        return RegulatoryFloorConfig()
    enabled = bool(raw.get("enabled", True))
    raw_sops = raw.get("required_sops")
    if isinstance(raw_sops, (list, tuple, set, frozenset)):
        sops = frozenset(str(s).strip() for s in raw_sops if str(s).strip())
    else:
        sops = DEFAULT_VSP_REGULATORY_FLOOR_SOPS
    return RegulatoryFloorConfig(
        enabled=enabled,
        required_sops=sops,
        require_crew_duty_exclusion=bool(raw.get("require_crew_duty_exclusion", True)),
        require_vsp_reporting=bool(raw.get("require_vsp_reporting", True)),
        standard_ref=str(raw.get("standard_ref") or DEFAULT_VSP_STANDARD_REF),
    )


def _action_protocol_id(action: Mapping[str, Any]) -> str:
    return str(action.get("protocol_id") or action.get("sop_id") or "").strip()


def validate_action_against_regulatory_floor(
    action: Mapping[str, Any],
    floor: RegulatoryFloorConfig | None = None,
    *,
    eligible_sops: Iterable[str] | None = None,
) -> None:
    """Fail closed if *action* attempts to suppress any mandated VSP floor SOP."""
    cfg = floor if floor is not None else RegulatoryFloorConfig()
    if not cfg.enabled or not cfg.required_sops:
        return

    kind = str(action.get("kind") or "")
    if kind == "deactivate_sop":
        pid = _action_protocol_id(action)
        if pid in cfg.required_sops:
            raise RegulatoryFloorViolationError(
                f"Action 'deactivate_sop' cannot suppress mandated {cfg.standard_ref} "
                f"regulatory-floor protocol {pid!r}."
            )
        return

    if kind == "authorize_sop_subset":
        ids = action.get("protocol_ids")
        if not isinstance(ids, list):
            return
        authorized = {str(x).strip() for x in ids}
        if eligible_sops is not None:
            mandated = cfg.required_sops & {str(x).strip() for x in eligible_sops}
        else:
            mandated = set(cfg.required_sops)
        omitted = sorted(mandated - authorized)
        if omitted:
            raise RegulatoryFloorViolationError(
                f"Action 'authorize_sop_subset' omits mandated {cfg.standard_ref} "
                f"regulatory-floor protocol(s): {omitted}."
            )
