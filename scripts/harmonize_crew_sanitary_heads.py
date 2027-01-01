#!/usr/bin/env python3
"""ADV-117: Harmonize crew sanitary-head layouts across canonical cruise hulls.

Addresses the 4-vs-19 crew sanitary-head discontinuity between the mid-size
canonical cruise hulls (``classic_cruise_1900``, ``spirit_cruise_3000``,
``explorer_seas_06``: 4 crew head blocks each, 70-112.5 crew/WC) and
``mega_cruise_5000`` (19 crew head blocks, 43 WCs, 46.5 crew/WC, 0.1335 m3/crew).

Each harmonized hull splits the monolithic deck-1 crew head into dedicated
M/F crew sanitary blocks serving ``MainGalley``, ``CrewMess`` / ``CrewMessOff``,
and service ``Laundry`` / ``Stores`` spaces using the exact regulatory geometry
and ventilation constants from ``scripts/derive_sanitary_provisioning.py``:
  - 2.7 m^2 / WC, 2.3 m ceiling, 6.21 m^3 / WC, 19.2 ACH exhaust-only
  - Dedicated exhaust-only ``AHU_<head_id>`` (``oa_fraction=1.0, hvac_duty=0.0``)
  - Single one-way ``Sanitary_Makeup`` ``cross_zone_links`` edge from the
    served space's AHU (``flow_rate_m3h = wc * EXHAUST_M3H_PER_WC``)
  - Zero ``adjacency`` edges and zero VSP Sec. 7.3.1 medical-zone sharing.

Safety gate (CONTAM Re-Commissioning Invariant):
  - ``--dry-run`` (default) applies the transformation in a temporary staging
    directory, prints before/after fleet crew-head metrics, verifies VSP
    sanitary segregation and schema invariants, and runs ContamW emission
    verification (``export_platform_to_prj`` + ``_check_emission``) without
    mutating ``data/platforms/``.
  - ``--apply`` is fail-closed: it checks ``find_contamx() is not None`` BEFORE
    mutating any file in ``data/platforms/`` and automatically invokes
    ``scripts/generate_platform_contam_prj.py``,
    ``scripts/commission_platform_contam.py``, and
    ``tools/contam_commissioned_check.py`` on every updated hull.
"""

from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engines.contamx_runner import find_contamx  # noqa: E402
from scripts.derive_sanitary_provisioning import (  # noqa: E402
    CEILING_HEIGHT_M,
    EXHAUST_M3H_PER_WC,
    FLOOR_AREA_M2_PER_WC,
    SANITARY_ACH,
    VOLUME_M3_PER_WC,
    sanitary_makeup_link,
)
from tools.contam_commissioned_check import (  # noqa: E402
    _check_emission,
    declared_terminal_flows,
)
from tools.contam_prj_bridge import export_platform_to_prj  # noqa: E402


@dataclass(frozen=True)
class CrewHeadSpec:
    """Declarative specification for one crew sanitary head block."""

    zone_id: str
    deck: str
    sex: str
    water_closets: int
    serves: tuple[str, ...]
    traffic: str
    display_x: float
    display_y: float


# Target harmonization plans matching mega_cruise_5000 (~46.5 crew/WC, ~0.133 m3/crew).
HARMONIZATION_PLANS: dict[str, dict[str, Any]] = {
    "classic_cruise_1900": {
        "crew_complement": 560,
        "replace_head_ids": ("HD_1C_M", "HD_1C_F"),
        "blocks": (
            CrewHeadSpec("HD_1C_M", "1_Crew", "male", 2, ("CrewMess",), "high", 78.0, 88.0),
            CrewHeadSpec("HD_1C_F", "1_Crew", "female", 2, ("CrewMess",), "high", 82.0, 88.0),
            CrewHeadSpec("HD_1L_M", "1_Crew", "male", 1, ("Laundry",), "medium", 88.0, 88.0),
            CrewHeadSpec("HD_1L_F", "1_Crew", "female", 1, ("Laundry",), "medium", 92.0, 88.0),
            CrewHeadSpec("HD_4G_M", "4_Main", "male", 2, ("MainGalley",), "high", 78.0, 74.0),
            CrewHeadSpec("HD_4G_F", "4_Main", "female", 2, ("MainGalley",), "high", 82.0, 74.0),
        ),
    },
    "spirit_cruise_3000": {
        "crew_complement": 900,
        "replace_head_ids": ("HD_1C_M", "HD_1C_F"),
        "blocks": (
            CrewHeadSpec("HD_1C_M", "1_Crew", "male", 3, ("CrewMessMain",), "high", 88.0, 91.0),
            CrewHeadSpec("HD_1C_F", "1_Crew", "female", 3, ("CrewMessMain",), "high", 92.0, 91.0),
            CrewHeadSpec("HD_1L_M", "1_Crew", "male", 2, ("Laundry",), "medium", 98.0, 91.0),
            CrewHeadSpec("HD_1L_F", "1_Crew", "female", 2, ("Laundry",), "medium", 102.0, 91.0),
            CrewHeadSpec("HD_2O_M", "2_Crew", "male", 2, ("CrewMessOff",), "medium", 88.0, 86.0),
            CrewHeadSpec("HD_2O_F", "2_Crew", "female", 2, ("CrewMessOff",), "medium", 92.0, 86.0),
            CrewHeadSpec("HD_4G_M", "4_Main", "male", 3, ("MainGalley",), "high", 88.0, 74.0),
            CrewHeadSpec("HD_4G_F", "4_Main", "female", 3, ("MainGalley",), "high", 92.0, 74.0),
        ),
    },
    "explorer_seas_06": {
        "crew_complement": 1183,
        "replace_head_ids": ("HD_1S_M", "HD_1S_F"),
        "blocks": (
            CrewHeadSpec("HD_1S_M", "1_Service", "male", 4, ("CrewMess",), "high", 116.0, 78.0),
            CrewHeadSpec("HD_1S_F", "1_Service", "female", 4, ("CrewMess",), "high", 120.0, 78.0),
            CrewHeadSpec("HD_1O_M", "1_Service", "male", 2, ("CrewMessOff",), "medium", 124.0, 78.0),
            CrewHeadSpec("HD_1O_F", "1_Service", "female", 2, ("CrewMessOff",), "medium", 128.0, 78.0),
            CrewHeadSpec("HD_1L_M", "1_Service", "male", 2, ("Laundry",), "medium", 116.0, 83.0),
            CrewHeadSpec("HD_1L_F", "1_Service", "female", 2, ("Laundry",), "medium", 120.0, 83.0),
            CrewHeadSpec("HD_1ST_M", "1_Service", "male", 1, ("Stores",), "low", 124.0, 83.0),
            CrewHeadSpec("HD_1ST_F", "1_Service", "female", 1, ("Stores",), "low", 128.0, 83.0),
            CrewHeadSpec("HD_4G_M", "4_Public", "male", 4, ("MainGalley",), "high", 116.0, 68.0),
            CrewHeadSpec("HD_4G_F", "4_Public", "female", 4, ("MainGalley",), "high", 120.0, 68.0),
        ),
    },
    # ADV-158: bring diamond_princess from 8 blocks / 12 WCs (91.67 nominal / 87.08
    # DP-2020 crew/WC) to 12 blocks / 24 WCs (45.83 nominal / 43.54 DP-2020 crew/WC),
    # splitting monolithic HD_3C_M/F (Laundry/Stores/MainGalley) and preserving
    # HD_0E_M, HD_18B_M, and deck-4 medical heads HD_4G_M/F (VSP Sec. 7.3.1).
    "diamond_princess": {
        "crew_complement": 1100,
        "replace_head_ids": (
            "HD_1C_M",
            "HD_1C_F",
            "HD_2C_M",
            "HD_2C_F",
            "HD_3C_M",
            "HD_3C_F",
        ),
        "blocks": (
            CrewHeadSpec("HD_1C_M", "1_Crew", "male", 3, ("CrewMess",), "high", 68.0, 91.0),
            CrewHeadSpec("HD_1C_F", "1_Crew", "female", 3, ("CrewMess",), "high", 72.0, 91.0),
            CrewHeadSpec("HD_2C_M", "2_Crew", "male", 2, ("CrewMessOff",), "medium", 68.0, 80.0),
            CrewHeadSpec("HD_2C_F", "2_Crew", "female", 2, ("CrewMessOff",), "medium", 72.0, 80.0),
            CrewHeadSpec("HD_3L_M", "3_Crew", "male", 2, ("Laundry",), "medium", 108.0, 68.0),
            CrewHeadSpec("HD_3L_F", "3_Crew", "female", 2, ("Laundry",), "medium", 112.0, 68.0),
            CrewHeadSpec("HD_3ST_M", "3_Crew", "male", 1, ("Stores",), "low", 128.0, 68.0),
            CrewHeadSpec("HD_3ST_F", "3_Crew", "female", 1, ("Stores",), "low", 132.0, 68.0),
            CrewHeadSpec("HD_5G_M", "5_Plaza", "male", 3, ("MainGalley",), "high", 28.0, 52.0),
            CrewHeadSpec("HD_5G_F", "5_Plaza", "female", 3, ("MainGalley",), "high", 32.0, 52.0),
        ),
    },
}

REFERENCE_HULL_CREW_COMPLEMENTS: dict[str, int] = {
    "expedition_cruise_450": 150,
    "classic_cruise_1900": 560,
    "spirit_cruise_3000": 900,
    "diamond_princess": 1100,
    "explorer_seas_06": 1183,
    "mega_cruise_5000": 2000,
}

_MEDICAL_TOKENS = ("medical", "isol", "infirmary")


def _zone_dict_for_spec(spec: CrewHeadSpec) -> dict[str, Any]:
    served_str = ", ".join(spec.serves)
    return {
        "id": spec.zone_id,
        "type": "Sanitary",
        "traffic": spec.traffic,
        "volume_m3": round(spec.water_closets * VOLUME_M3_PER_WC, 2),
        "floor_area_m2": round(spec.water_closets * FLOOR_AREA_M2_PER_WC, 2),
        "ceiling_height_m": CEILING_HEIGHT_M,
        "deck": spec.deck,
        "base_ach": round(SANITARY_ACH, 1),
        "max_occupancy": int(spec.water_closets),
        "serves": list(spec.serves),
        "display": {"x": float(spec.display_x), "y": float(spec.display_y)},
        "description": (
            f"Crew head ({spec.sex}, {spec.water_closets} water closets) serving "
            f"{served_str} (ADV-117 harmonized; VSP Sec. 7.3.1 segregated)."
        ),
        "zone_function": "sanitary_crew",
    }


def _find_served_ahu(
    serves: tuple[str, ...],
    deck: str,
    hvac_zones: list[dict[str, Any]],
    zones_by_id: dict[str, dict[str, Any]],
) -> str:
    branches = [g for g in hvac_zones if not str(g.get("id", "")).startswith("AHU_HD_")]
    if not branches:
        raise RuntimeError("No non-sanitary AHU branches found in air_flow_paths.json")
    serves_set = set(serves)
    scored = sorted(
        branches,
        key=lambda g: (-len(serves_set & set(g.get("rooms", []))), str(g["id"])),
    )
    if serves_set & set(scored[0].get("rooms", [])):
        return str(scored[0]["id"])
    deck_no = deck.split("_")[0]
    same_deck = {
        zid
        for zid, z in zones_by_id.items()
        if str(z.get("deck", "")).split("_")[0] == deck_no
    }
    scored = sorted(
        branches,
        key=lambda g: (-len(same_deck & set(g.get("rooms", []))), str(g["id"])),
    )
    if same_deck & set(scored[0].get("rooms", [])):
        return str(scored[0]["id"])
    return str(sorted(branches, key=lambda g: str(g["id"]))[0]["id"])


def build_harmonized_platform_data(
    platform_id: str,
    spatial: dict[str, Any],
    airflow: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return harmonized deep copies of (spatial_layout, air_flow_paths) for one hull."""
    if platform_id not in HARMONIZATION_PLANS:
        raise ValueError(f"Unsupported platform for ADV-117 harmonization: {platform_id}")
    plan = HARMONIZATION_PLANS[platform_id]
    new_spatial = copy.deepcopy(spatial)
    new_airflow = copy.deepcopy(airflow)

    new_ids = {b.zone_id for b in plan["blocks"]}
    remove_ids = set(plan["replace_head_ids"]) | new_ids
    kept_zones = [z for z in new_spatial["zones"] if z.get("id") not in remove_ids]
    zones_by_id = {z["id"]: z for z in kept_zones}
    for block in plan["blocks"]:
        for served in block.serves:
            if served not in zones_by_id:
                raise RuntimeError(
                    f"{platform_id}: served zone {served!r} missing from spatial_layout.json",
                )
        kept_zones.append(_zone_dict_for_spec(block))
    new_spatial["zones"] = kept_zones

    remove_ahus = {f"AHU_{zid}" for zid in remove_ids}
    kept_hvac = [
        g for g in new_airflow.get("hvac_zones", []) if str(g.get("id")) not in remove_ahus
    ]
    kept_cross = [
        c
        for c in new_airflow.get("cross_zone_links", [])
        if str(c.get("to")) not in remove_ahus and str(c.get("from")) not in remove_ahus
    ]
    zones_by_id_all = {z["id"]: z for z in kept_zones}
    for block in plan["blocks"]:
        ahu_id = f"AHU_{block.zone_id}"
        kept_hvac.append({
            "id": ahu_id,
            "rooms": [block.zone_id],
            "ach": round(SANITARY_ACH, 1),
            "oa_fraction": 1.0,
            "hvac_duty": 0.0,
            "description": (
                f"Exhaust-only sanitary branch ({block.zone_id}, {block.water_closets} WC); "
                f"makeup air enters from the served space's branch and leaves overboard."
            ),
        })
        source = _find_served_ahu(block.serves, block.deck, kept_hvac, zones_by_id_all)
        kept_cross.append(
            sanitary_makeup_link(
                source=source,
                target_ahu_id=ahu_id,
                head_zone_id=block.zone_id,
                flow_rate_m3h=block.water_closets * EXHAUST_M3H_PER_WC,
            ),
        )
    new_airflow["hvac_zones"] = kept_hvac
    new_airflow["cross_zone_links"] = kept_cross
    return new_spatial, new_airflow


def summarize_crew_head_metrics(
    spatial: dict[str, Any],
    crew_complement: int,
) -> dict[str, Any]:
    """Compute crew sanitary-head block count, WC count, crew/WC, and m3/crew."""
    crew_heads = [
        z for z in spatial.get("zones", []) if z.get("zone_function") == "sanitary_crew"
    ]
    total_wcs = sum(int(z.get("max_occupancy", 0) or 0) for z in crew_heads)
    total_vol = sum(float(z.get("volume_m3", 0.0) or 0.0) for z in crew_heads)
    return {
        "crew_complement": int(crew_complement),
        "crew_head_blocks": len(crew_heads),
        "crew_wcs": total_wcs,
        "crew_head_volume_m3": round(total_vol, 2),
        "crew_per_wc": round(crew_complement / total_wcs, 2) if total_wcs > 0 else None,
        "m3_per_crew": round(total_vol / crew_complement, 4) if crew_complement > 0 else None,
    }


def validate_vsp_and_airflow_invariants(
    platform_id: str,
    spatial: dict[str, Any],
    airflow: dict[str, Any],
) -> list[str]:
    """Verify zero VSP Sec. 7.3.1 violations, unique IDs, and exhaust-only head wiring."""
    errors: list[str] = []
    zones = spatial.get("zones", [])
    seen_ids: set[str] = set()
    crew_head_ids: set[str] = set()
    served_by_sanitary: set[str] = set()
    isolation_zone_ids: set[str] = set()
    for z in zones:
        zid = str(z.get("id", ""))
        if zid in seen_ids:
            errors.append(f"{platform_id}: duplicate zone id {zid}")
        seen_ids.add(zid)
        if z.get("zone_function") == "medical_isolation" or "isol" in zid.lower():
            isolation_zone_ids.add(zid)
        if z.get("type") == "Sanitary":
            served_by_sanitary.update(str(served) for served in z.get("serves", []))
        if z.get("zone_function") != "sanitary_crew":
            continue
        crew_head_ids.add(zid)
        for served in z.get("serves", []):
            low = str(served).lower()
            if any(tok in low for tok in _MEDICAL_TOKENS):
                errors.append(
                    f"{platform_id}: VSP 7.3.1 violation: crew head {zid} serves medical zone {served}",
                )
    for zid in sorted(isolation_zone_ids - served_by_sanitary):
        errors.append(
            f"{platform_id}: VSP 7.3.1 violation: isolation zone {zid} has no mapped sanitary zone",
        )

    hvac_by_id = {str(g.get("id")): g for g in airflow.get("hvac_zones", [])}
    cross = airflow.get("cross_zone_links", [])
    for hid in sorted(crew_head_ids):
        ahu_id = f"AHU_{hid}"
        grp = hvac_by_id.get(ahu_id)
        if grp is None:
            errors.append(f"{platform_id}: missing exhaust AHU {ahu_id}")
        elif float(grp.get("oa_fraction", 0.0)) < 1.0 or float(grp.get("hvac_duty", 1.0)) > 0.0:
            errors.append(f"{platform_id}: {ahu_id} is not exhaust-only (oa=1.0, duty=0.0)")
        incoming = [c for c in cross if str(c.get("to")) == ahu_id]
        outgoing = [c for c in cross if str(c.get("from")) == ahu_id]
        if len(incoming) != 1 or incoming[0].get("path") != "Sanitary_Makeup":
            errors.append(f"{platform_id}: {ahu_id} expected 1 Sanitary_Makeup link, got {len(incoming)}")
        if outgoing:
            errors.append(f"{platform_id}: {ahu_id} has {len(outgoing)} forbidden outgoing air links")
    return errors


def dry_run_platform(platform_id: str) -> dict[str, Any]:
    """Stage harmonized files in a temp directory and verify VSP + CONTAM emission."""
    src_dir = REPO_ROOT / "data" / "platforms" / platform_id
    spatial = json.loads((src_dir / "spatial_layout.json").read_text(encoding="utf-8"))
    airflow = json.loads((src_dir / "air_flow_paths.json").read_text(encoding="utf-8"))
    crew_n = HARMONIZATION_PLANS[platform_id]["crew_complement"]
    before = summarize_crew_head_metrics(spatial, crew_n)
    new_spatial, new_airflow = build_harmonized_platform_data(platform_id, spatial, airflow)
    after = summarize_crew_head_metrics(new_spatial, crew_n)
    vsp_errors = validate_vsp_and_airflow_invariants(platform_id, new_spatial, new_airflow)

    emission_errors: list[str] = []
    with tempfile.TemporaryDirectory(dir=REPO_ROOT, prefix=f".adv117_{platform_id}_") as tmp:
        staged = Path(tmp) / platform_id
        shutil.copytree(src_dir, staged)
        (staged / "spatial_layout.json").write_text(
            json.dumps(new_spatial, indent=2) + "\n", encoding="utf-8",
        )
        (staged / "air_flow_paths.json").write_text(
            json.dumps(new_airflow, indent=2) + "\n", encoding="utf-8",
        )
        prj_path = staged / "contam" / "platform.prj"
        prj_path.parent.mkdir(parents=True, exist_ok=True)
        export_platform_to_prj(
            str(staged),
            str(prj_path),
            write_path_map=True,
            hobbyist=True,
            ahs_terminal_mode="commissioned",
        )
        path_map = json.loads((staged / "contam" / "path_map.json").read_text(encoding="utf-8"))
        declared = declared_terminal_flows(new_spatial, new_airflow)
        emission_errors.extend(_check_emission(path_map, declared))

    return {
        "platform_id": platform_id,
        "before": before,
        "after": after,
        "vsp_errors": vsp_errors,
        "contam_emission_errors": emission_errors,
        "dry_run_ok": (len(vsp_errors) == 0 and len(emission_errors) == 0),
    }


def apply_and_recommission(platforms: list[str]) -> int:
    """Fail-closed apply: requires ContamX binary before touching data/platforms/."""
    contamx = find_contamx()
    if contamx is None:
        print(
            "ERROR (fail-closed): NIST ContamX binary (`contamx3`) is unavailable "
            "(CONTAMX_BINARY / third_party/contamx). Refusing to mutate "
            "data/platforms/*/air_flow_paths.json or spatial_layout.json without "
            "ContamX re-commissioning. Run with --dry-run to validate VSP & CONTAM "
            "emission parity, or install ContamX and re-run with --apply.",
            file=sys.stderr,
        )
        return 2

    for pid in platforms:
        check = dry_run_platform(pid)
        if not check["dry_run_ok"]:
            print(f"ERROR: dry-run failed for {pid}: {check}", file=sys.stderr)
            return 1
        src_dir = REPO_ROOT / "data" / "platforms" / pid
        spatial_path = src_dir / "spatial_layout.json"
        airflow_path = src_dir / "air_flow_paths.json"
        contam_dir = src_dir / "contam"
        spatial = json.loads(spatial_path.read_text(encoding="utf-8"))
        airflow = json.loads(airflow_path.read_text(encoding="utf-8"))
        new_spatial, new_airflow = build_harmonized_platform_data(pid, spatial, airflow)
        with tempfile.TemporaryDirectory(prefix=f"harmonize_backup_{pid}_") as backup_tmp:
            backup_root = Path(backup_tmp)
            shutil.copy2(spatial_path, backup_root / "spatial_layout.json")
            shutil.copy2(airflow_path, backup_root / "air_flow_paths.json")
            had_contam_dir = contam_dir.exists()
            if had_contam_dir:
                shutil.copytree(contam_dir, backup_root / "contam")
            try:
                spatial_path.write_text(
                    json.dumps(new_spatial, indent=2) + "\n", encoding="utf-8",
                )
                airflow_path.write_text(
                    json.dumps(new_airflow, indent=2) + "\n", encoding="utf-8",
                )
                for cmd in (
                    [sys.executable, str(REPO_ROOT / "scripts/generate_platform_contam_prj.py"),
                     "--platform", pid, "--ahs-terminal-mode", "commissioned"],
                    [sys.executable, str(REPO_ROOT / "scripts/commission_platform_contam.py"),
                     "--platform", pid],
                    [sys.executable, str(REPO_ROOT / "tools/contam_commissioned_check.py"),
                     "--platform", pid],
                ):
                    subprocess.run(cmd, check=True)
            except BaseException:
                shutil.copy2(backup_root / "spatial_layout.json", spatial_path)
                shutil.copy2(backup_root / "air_flow_paths.json", airflow_path)
                if contam_dir.exists():
                    shutil.rmtree(contam_dir)
                if had_contam_dir:
                    shutil.copytree(backup_root / "contam", contam_dir)
                raise
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--platform",
        action="append",
        dest="platforms",
        choices=tuple(HARMONIZATION_PLANS),
        help="Target hull(s) to harmonize (default: all planned cruise hulls).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Verify VSP invariants and ContamW emission parity without editing data/platforms/.",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Mutate data/platforms/ and run full ContamX re-commissioning (fail-closed if contamx3 absent).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    platforms = args.platforms or list(HARMONIZATION_PLANS)
    if args.apply:
        return apply_and_recommission(platforms)
    results = [dry_run_platform(pid) for pid in platforms]
    print(json.dumps({"mode": "dry_run", "contamx_available": find_contamx() is not None, "results": results}, indent=2))
    return 0 if all(r["dry_run_ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
