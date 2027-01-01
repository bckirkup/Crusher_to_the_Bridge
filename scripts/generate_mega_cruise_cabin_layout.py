#!/usr/bin/env python3
"""
Regenerate mega_cruise_5000 spatial_layout.json and air_flow_paths.json with
cabin-corridor resolution (see docs/PLATFORM_CABIN_REVISION.md).

Usage::

    python3 scripts/generate_mega_cruise_cabin_layout.py
    python3 scripts/generate_mega_cruise_cabin_layout.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
from copy import deepcopy
from typing import Any

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys

sys.path.insert(0, os.path.join(REPO, "scripts"))
from derive_sanitary_provisioning import (  # noqa: E402
    sanitary_airflow_augment,
    sanitary_zone_dicts,
)
from platform_generation_guard import ensure_platform_output_dir  # noqa: E402

LEGACY_LAYOUT = os.path.join(REPO, "data", "platforms", "messy_cruise_500", "spatial_layout.json")
OUT_DIR = os.path.join(REPO, "data", "platforms", "mega_cruise_5000")

PAX_DECKS = [6, 7, 8, 9, 10, 11, 12, 13, 14]
PAX_SECTIONS = ("Port", "Stbd", "Central")
PAX_SUBSECTIONS = ("Fwd", "Mid", "Aft")
CREW_DECKS = [1, 2, 3, 4]
CREW_SECTIONS = ("Fwd", "Mid", "Aft")
EXTERIOR_ZONES = {
    "Main_Pool_Deck",
    "Sports_Court",
    "Waterpark",
    "CentralPark",
    "Aqua_Theater",
}
LEGACY_TO_MEGA_ZONE = {
    "Spa_Fitness_Complex": "SpaFitness",
    "Central_Park_Open_Atrium": "CentralPark",
    "Shopping_Retail_Block": "ShopRetail",
    "Library_Card_Room": "LibraryCard",
    "Comedy_Club_Lounge": "ComedyClub",
    "Main_Dining_Room_Lower": "MainDining_L",
    "Main_Dining_Room_Upper": "MainDining_U",
    "Windjammer_Buffet": "Windjammer",
    "Specialty_Restaurant_Block_A": "SpecRest_A",
    "Specialty_Restaurant_Block_B": "SpecRest_B",
    "Cafe_Bakery_Block": "CafeBakery",
    "Crew_Mess_Forward": "CrewMess_Fwd",
    "Buffet_Galley_Upper": "BuffetGal_U",
    "Specialty_Galley_Block": "SpecGalley",
    "Waste_Treatment_Plant": "WasteTreat",
    "Engine_Control_Room": "EngControl",
}

# Dining venue fields added to this platform's committed layout by the
# SEAT-01/02 change but never present on the legacy messy hull this file
# derives from -- so they are applied here, keyed by the renamed id.
DINING_FIELD_OVERRIDES = {
    "Pool_Bar_Grill": {"dining_service_type": "buffet",
                       "food_contamination_multiplier": 3.0, "meal_seatings": 2},
    "MainDining_L": {"dining_service_type": "mdr",
                     "food_contamination_multiplier": 1.0, "meal_seatings": 2},
    "MainDining_U": {"dining_service_type": "mdr",
                     "food_contamination_multiplier": 1.0, "meal_seatings": 2},
    "Windjammer": {"dining_service_type": "buffet",
                   "food_contamination_multiplier": 3.0, "meal_seatings": 2},
    "SpecRest_A": {"dining_service_type": "specialty",
                   "food_contamination_multiplier": 0.5, "meal_seatings": 2},
    "SpecRest_B": {"dining_service_type": "specialty",
                   "food_contamination_multiplier": 0.5, "meal_seatings": 2},
    "CafeBakery": {"dining_service_type": "buffet",
                   "food_contamination_multiplier": 3.0, "meal_seatings": 2},
    "Crew_Mess_Main": {"dining_service_type": "crew_mess",
                       "food_contamination_multiplier": 1.0, "meal_seatings": 3},
    "CrewMess_Fwd": {"dining_service_type": "crew_mess",
                     "food_contamination_multiplier": 1.0, "meal_seatings": 3},
    "ComedyClub": {"dining_service_type": "specialty",
                   "food_contamination_multiplier": 0.5, "meal_seatings": 2},
    "Main_Galley_Aft": {"dining_service_type": "galley",
                        "food_contamination_multiplier": 0.5},
    "BuffetGal_U": {"dining_service_type": "galley",
                    "food_contamination_multiplier": 0.5},
    "SpecGalley": {"dining_service_type": "galley",
                   "food_contamination_multiplier": 0.5},
}

PAX_DECK_Y = {6: 51.5, 7: 47.0, 8: 42.5, 9: 38.0, 10: 33.5, 11: 29.0, 12: 24.5, 13: 20.0, 14: 15.5}
CREW_DECK_Y = {1: 88, 2: 82, 3: 76, 4: 70}
SECTION_X = {"Port": 320, "Stbd": 320, "Central": 270}


_SIDE = {"Port": "P", "Stbd": "S", "Central": "C"}
_POS = {"Fwd": "F", "Mid": "M", "Aft": "A"}


def _pax_zone_id(deck: int, section: str, sub: str) -> str:
    """Contam-safe ≤15-char pax corridor id (PC_D{n}_{P|S|C}_{F|M|A})."""
    return f"PC_D{deck}_{_SIDE[section]}_{_POS[sub]}"


def _crew_zone_id(deck: int, section: str) -> str:
    """Contam-safe ≤15-char crew corridor id (CC_D{n}_{F|M|A})."""
    return f"CC_D{deck}_{_POS[section]}"


def _pax_ventilation(deck: int, section: str) -> str:
    if section in ("Port", "Stbd"):
        return "balcony_partial"
    if section == "Central" and deck in (6, 7, 8):
        return "atrium_view"
    return "interior_hvac"


def _pax_display(deck: int, section: str, sub: str) -> dict[str, float]:
    base_y = PAX_DECK_Y[deck]
    y_off = {"Port": -1.5, "Stbd": 1.5, "Central": 0}[section]
    x_off = {"Fwd": -25, "Mid": 0, "Aft": 25}[sub]
    return {"x": SECTION_X[section] + x_off, "y": base_y + y_off}


def _crew_display(deck: int, section: str) -> dict[str, float]:
    x_off = {"Fwd": -20, "Mid": 0, "Aft": 20}[section]
    return {"x": 300 + x_off, "y": CREW_DECK_Y[deck]}


# ADV-149: Cross-hull modern large/extra-large/mega cruise crew berthing rule
# (matching spirit_cruise_3000, diamond_princess, and explorer_seas_06):
# ratings/hotel/galley share 3-berth crew cabins; technical/medical officers
# berth 2 per cabin (MLC 2006 Standard A3.1.9 stratification).
CREW_CABIN_SIZE = 3
CREW_CABIN_SIZE_BY_CLASS: dict[str, int] = {
    "crew_engineering": 2,
    "crew_medical": 2,
}

# ADV-149: Explicit physical floor_area_m2 + ceiling_height_m (preserving exact
# volume_m3 = floor_area_m2 * ceiling_height_m) and conservative disaggregation
# of the three monolithic assembly hubs (ShopRetail, Casino, Main_Theater) so
# mega_cruise_5000 matches the cruise fleet on both pax/zone (~227 vs 203-225)
# and floor area/occupant (~1.81 vs 1.58-1.93 m^2/occ) with exact deck-level
# volume and occupancy conservation.
MEGA_PUBLIC_ENT_OVERRIDES: dict[str, dict[str, Any]] = {
    "Solarium": {
        "floor_area_m2": 1000.0,
        "ceiling_height_m": 4.2,
    },
    "Kids_Club": {
        "floor_area_m2": 500.0,
        "ceiling_height_m": 3.6,
    },
    "Teen_Zone": {
        "floor_area_m2": 300.0,
        "ceiling_height_m": 4.0,
    },
    "LibraryCard": {
        "floor_area_m2": 140.0,
        "ceiling_height_m": 3.0,
    },
    "Ice_Rink_Studio": {
        "floor_area_m2": 1575.0,
        "ceiling_height_m": 8.0,
    },
    "ShopRetail": {
        "volume_m3": 1400.0,
        "floor_area_m2": 350.0,
        "ceiling_height_m": 4.0,
        "max_occupancy": 200,
        "description": (
            "Royal Promenade duty-free shops and boutiques (ADV-149 disaggregated "
            "from monolithic 900-occ retail hub; Deck 5 Promenade)."
        ),
    },
    "Casino": {
        "volume_m3": 1968.75,
        "floor_area_m2": 525.0,
        "ceiling_height_m": 3.75,
        "max_occupancy": 300,
        "description": (
            "Casino Royale main gaming floor (ADV-149 disaggregated from "
            "monolithic 800-occ Deck 4 Entertainment hub)."
        ),
    },
    "Main_Theater": {
        "volume_m3": 24000.0,
        "floor_area_m2": 2400.0,
        "ceiling_height_m": 10.0,
        "max_occupancy": 1400,
        "description": (
            "Royal Theater 3-deck main auditorium (~1,400 seats, 10 m ceiling; "
            "ADV-149 explicit floor area and Deck 4 Theater disaggregation)."
        ),
    },
}

MEGA_PUBLIC_ENT_SUBVENUES: tuple[dict[str, Any], ...] = (
    # Deck 5_Promenade (conserves ShopRetail 900 occ, 6,300 m^3, 1,575 m^2)
    {
        "id": "BolerosLounge",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "high",
        "volume_m3": 1050.0,
        "floor_area_m2": 262.5,
        "ceiling_height_m": 4.0,
        "deck": "5_Promenade",
        "max_occupancy": 150,
        "display": {"x": 212, "y": 55},
        "description": "Latin music and dance lounge off Royal Promenade (Deck 5; ADV-149).",
    },
    {
        "id": "OnAirClub",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "medium",
        "volume_m3": 1050.0,
        "floor_area_m2": 262.5,
        "ceiling_height_m": 4.0,
        "deck": "5_Promenade",
        "max_occupancy": 150,
        "display": {"x": 221, "y": 52},
        "description": "Karaoke and sports lounge off Royal Promenade (Deck 5; ADV-149).",
    },
    {
        "id": "PromenadePub",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "high",
        "volume_m3": 840.0,
        "floor_area_m2": 210.0,
        "ceiling_height_m": 4.0,
        "deck": "5_Promenade",
        "max_occupancy": 120,
        "display": {"x": 221, "y": 58},
        "description": "English pub and tavern on Royal Promenade (Deck 5; ADV-149).",
    },
    {
        "id": "RisingTide",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "medium",
        "volume_m3": 700.0,
        "floor_area_m2": 175.0,
        "ceiling_height_m": 4.0,
        "deck": "5_Promenade",
        "max_occupancy": 100,
        "display": {"x": 238, "y": 52},
        "description": "Promenade atrium lounge venue (Deck 5; ADV-149).",
    },
    {
        "id": "ChampagneLounge",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "medium",
        "volume_m3": 700.0,
        "floor_area_m2": 175.0,
        "ceiling_height_m": 4.0,
        "deck": "5_Promenade",
        "max_occupancy": 100,
        "display": {"x": 238, "y": 58},
        "description": "Champagne and wine lounge on Royal Promenade (Deck 5; ADV-149).",
    },
    {
        "id": "PhotoGallery",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "low",
        "volume_m3": 560.0,
        "floor_area_m2": 140.0,
        "ceiling_height_m": 4.0,
        "deck": "5_Promenade",
        "max_occupancy": 80,
        "display": {"x": 247, "y": 55},
        "description": "Focus photo gallery and retail venue (Deck 5; ADV-149).",
    },
    # Deck 4_Entertainment (conserves Casino 800 occ, 5,250 m^3, 1,400 m^2)
    {
        "id": "MusicHall",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "high",
        "volume_m3": 1050.0,
        "floor_area_m2": 280.0,
        "ceiling_height_m": 3.75,
        "deck": "4_Entertainment",
        "max_occupancy": 160,
        "display": {"x": 132, "y": 60},
        "description": "Live music and dance hall in Entertainment Place (Deck 4; ADV-149).",
    },
    {
        "id": "JazzClub",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "medium",
        "volume_m3": 656.25,
        "floor_area_m2": 175.0,
        "ceiling_height_m": 3.75,
        "deck": "4_Entertainment",
        "max_occupancy": 100,
        "display": {"x": 132, "y": 65},
        "description": "Jazz on 4 lounge in Entertainment Place (Deck 4; ADV-149).",
    },
    {
        "id": "BlazeLounge",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "medium",
        "volume_m3": 656.25,
        "floor_area_m2": 175.0,
        "ceiling_height_m": 3.75,
        "deck": "4_Entertainment",
        "max_occupancy": 100,
        "display": {"x": 166, "y": 60},
        "description": "Late-night lounge in Entertainment Place (Deck 4; ADV-149).",
    },
    {
        "id": "ArtGallery",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "low",
        "volume_m3": 525.0,
        "floor_area_m2": 140.0,
        "ceiling_height_m": 3.75,
        "deck": "4_Entertainment",
        "max_occupancy": 80,
        "display": {"x": 166, "y": 65},
        "description": "Art gallery in Entertainment Place (Deck 4; ADV-149).",
    },
    {
        "id": "VideoArcade",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "low",
        "volume_m3": 393.75,
        "floor_area_m2": 105.0,
        "ceiling_height_m": 3.75,
        "deck": "4_Entertainment",
        "max_occupancy": 60,
        "display": {"x": 176, "y": 62},
        "description": "Arcade and games venue in Entertainment Place (Deck 4; ADV-149).",
    },
    # Deck 4_Theater (conserves Main_Theater 2,000 occ, 30,000 m^3)
    {
        "id": "ConferenceCtr",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "medium",
        "volume_m3": 3000.0,
        "floor_area_m2": 600.0,
        "ceiling_height_m": 5.0,
        "deck": "4_Theater",
        "max_occupancy": 300,
        "display": {"x": 300, "y": 57},
        "description": "Forward conference and lecture hall (Deck 4 Theater; ADV-149).",
    },
    {
        "id": "SchoonerLounge",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "medium",
        "volume_m3": 1500.0,
        "floor_area_m2": 300.0,
        "ceiling_height_m": 5.0,
        "deck": "4_Theater",
        "max_occupancy": 150,
        "display": {"x": 300, "y": 63},
        "description": "Forward piano and trivia lounge (Deck 4 Theater; ADV-149).",
    },
    {
        "id": "CinemaLounge",
        "type": "Free",
        "zone_function": "public_entertainment",
        "traffic": "low",
        "volume_m3": 1500.0,
        "floor_area_m2": 300.0,
        "ceiling_height_m": 5.0,
        "deck": "4_Theater",
        "max_occupancy": 150,
        "display": {"x": 330, "y": 60},
        "description": "Forward screening and lecture lounge (Deck 4 Theater; ADV-149).",
    },
)

MEGA_PUBLIC_ENT_AHU_ROOMS: dict[str, tuple[str, ...]] = {
    "AHU_Network_Midship_Atrium": (
        "BolerosLounge",
        "OnAirClub",
        "PromenadePub",
        "RisingTide",
        "ChampagneLounge",
        "PhotoGallery",
        "MusicHall",
        "JazzClub",
        "BlazeLounge",
        "ArtGallery",
        "VideoArcade",
    ),
    "AHU_Network_Forward_Public": (
        "ConferenceCtr",
        "SchoonerLounge",
        "CinemaLounge",
    ),
}

MEGA_PUBLIC_ENT_ADJACENCIES: tuple[dict[str, str], ...] = (
    {"from": "Royal_Promenade", "to": "BolerosLounge", "type": "open_front"},
    {"from": "Royal_Promenade", "to": "OnAirClub", "type": "open_front"},
    {"from": "Royal_Promenade", "to": "PromenadePub", "type": "open_front"},
    {"from": "Royal_Promenade", "to": "RisingTide", "type": "open_front"},
    {"from": "Royal_Promenade", "to": "ChampagneLounge", "type": "open_front"},
    {"from": "Royal_Promenade", "to": "PhotoGallery", "type": "open_front"},
    {"from": "Casino", "to": "MusicHall", "type": "passageway"},
    {"from": "Casino", "to": "JazzClub", "type": "passageway"},
    {"from": "Casino", "to": "BlazeLounge", "type": "passageway"},
    {"from": "Casino", "to": "ArtGallery", "type": "passageway"},
    {"from": "Casino", "to": "VideoArcade", "type": "passageway"},
    {"from": "Main_Theater", "to": "ConferenceCtr", "type": "passageway"},
    {"from": "Main_Theater", "to": "SchoonerLounge", "type": "passageway"},
    {"from": "Main_Theater", "to": "CinemaLounge", "type": "passageway"},
)

MEGA_SUBVENUES_BY_DECK: dict[str, tuple[str, ...]] = {
    "5_Promenade": (
        "BolerosLounge",
        "OnAirClub",
        "PromenadePub",
        "RisingTide",
        "ChampagneLounge",
        "PhotoGallery",
    ),
    "4_Entertainment": (
        "MusicHall",
        "JazzClub",
        "BlazeLounge",
        "ArtGallery",
        "VideoArcade",
    ),
    "4_Theater": (
        "ConferenceCtr",
        "SchoonerLounge",
        "CinemaLounge",
    ),
}


def _public_zones(legacy: dict[str, Any]) -> list[dict[str, Any]]:
    skip_prefixes = ("Passenger_Cabins_", "Crew_Quarters_")
    zones = [
        deepcopy(z) for z in legacy["zones"]
        if not z["id"].startswith(skip_prefixes)
        # Legacy sanitary blocks are regenerated by provisioning on this
        # hull's own zones, not copied -- their serves lists reference the
        # legacy ids this pass renames.
        and z.get("type") != "Sanitary"
    ]
    for zone in zones:
        zone["id"] = LEGACY_TO_MEGA_ZONE.get(zone["id"], zone["id"])
        zone.update(DINING_FIELD_OVERRIDES.get(zone["id"], {}))
    return zones


def _rename_zone(value: str) -> str:
    return LEGACY_TO_MEGA_ZONE.get(value, value)


def _rename_link(link: dict[str, Any]) -> dict[str, Any]:
    renamed = dict(link)
    for endpoint in ("from", "to"):
        if endpoint in renamed:
            renamed[endpoint] = _rename_zone(renamed[endpoint])
    return renamed


def _pax_corridor_zones() -> list[dict[str, Any]]:
    zones: list[dict[str, Any]] = []
    for deck in PAX_DECKS:
        for section in PAX_SECTIONS:
            vent = _pax_ventilation(deck, section)
            for sub in PAX_SUBSECTIONS:
                zid = _pax_zone_id(deck, section, sub)
                zones.append({
                    "id": zid,
                    "type": "Cabin_Corridor",
                    "traffic": "low",
                    "volume_m3": 1200,
                    "deck": f"{deck}_Cabins",
                    "max_occupancy": 67,
                    "display": _pax_display(deck, section, sub),
                    "cabin_ventilation_type": vent,
                    "cabin_size": 2,
                    "description": (
                        f"Passenger cabin corridor, Deck {deck} {section} {sub}. "
                        f"~10 cabins, ~67 pax, ventilation={vent}."
                    ),
                })
    return zones


def _crew_corridor_zones() -> list[dict[str, Any]]:
    zones: list[dict[str, Any]] = []
    for deck in CREW_DECKS:
        for section in CREW_SECTIONS:
            zid = _crew_zone_id(deck, section)
            zones.append({
                "id": zid,
                "type": "Cabin_Corridor",
                "traffic": "medium",
                "volume_m3": 900,
                "deck": f"{deck}_Crew",
                "max_occupancy": 170,
                "display": _crew_display(deck, section),
                "cabin_ventilation_type": "interior_hvac",
                "cabin_size": CREW_CABIN_SIZE,
                "cabin_size_by_class": dict(CREW_CABIN_SIZE_BY_CLASS),
                "description": (
                    f"Crew cabin corridor, Deck {deck} {section}. "
                    "~35 shared cabins (3-berth base; 2-berth engineering/medical), "
                    "higher density, interior HVAC."
                ),
            })
    return zones


def _reconcile_mega_spatial_zones(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Apply ADV-149 berthing & public_entertainment reconciliation to zone dicts."""
    out: list[dict[str, Any]] = []
    sub_ids = {s["id"] for s in MEGA_PUBLIC_ENT_SUBVENUES}
    insert_after = {"ShopRetail": "5_Promenade", "Casino": "4_Entertainment", "Main_Theater": "4_Theater"}
    subs_by_deck: dict[str, list[dict[str, Any]]] = {}
    for sub in MEGA_PUBLIC_ENT_SUBVENUES:
        subs_by_deck.setdefault(sub["deck"], []).append(deepcopy(sub))

    for zone in zones:
        zid = zone["id"]
        if zid in sub_ids:
            continue
        updated = deepcopy(zone)
        if updated.get("zone_function") == "cabin_crew" or zid.startswith("CC_"):
            updated["cabin_size"] = CREW_CABIN_SIZE
            updated["cabin_size_by_class"] = dict(CREW_CABIN_SIZE_BY_CLASS)
        if zid in MEGA_PUBLIC_ENT_OVERRIDES:
            updated.update(MEGA_PUBLIC_ENT_OVERRIDES[zid])
        if updated.get("type") == "Sanitary" and updated.get("deck") in MEGA_SUBVENUES_BY_DECK:
            serves = list(updated.get("serves") or [])
            for extra_id in MEGA_SUBVENUES_BY_DECK[updated["deck"]]:
                if extra_id not in serves:
                    serves.append(extra_id)
            updated["serves"] = serves
        out.append(updated)
        if zid in insert_after:
            out.extend(subs_by_deck.get(insert_after[zid], ()))
    return out


def _reconcile_mega_airflow(airflow: dict[str, Any]) -> dict[str, Any]:
    """Wire ADV-149 public_entertainment subvenues into existing AHUs and adjacency."""
    updated = deepcopy(airflow)
    for grp in updated.get("hvac_zones", []):
        extra_rooms = MEGA_PUBLIC_ENT_AHU_ROOMS.get(str(grp.get("id")))
        if not extra_rooms:
            continue
        rooms = list(grp.get("rooms") or [])
        for rid in extra_rooms:
            if rid not in rooms:
                rooms.append(rid)
        grp["rooms"] = rooms

    adj = list(updated.get("adjacency") or [])
    existing_pairs = {(a["from"], a["to"]) for a in adj}
    for edge in MEGA_PUBLIC_ENT_ADJACENCIES:
        pair = (edge["from"], edge["to"])
        if pair not in existing_pairs:
            adj.append(dict(edge))
            existing_pairs.add(pair)
    updated["adjacency"] = adj
    return updated


def reconcile_committed_mega_platform(
    spatial: dict[str, Any],
    airflow: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Idempotently apply ADV-149 crew berthing & entertainment reconciliation."""
    new_spatial = deepcopy(spatial)
    new_spatial["zones"] = _reconcile_mega_spatial_zones(spatial["zones"])
    new_airflow = _reconcile_mega_airflow(airflow)
    return new_spatial, new_airflow


def _base_unsplit_zones(legacy: dict[str, Any]) -> list[dict[str, Any]]:
    """Return unsplit mega_cruise_5000 zones prior to sanitary provisioning and ADV-149 splits."""
    return _public_zones(legacy) + _pax_corridor_zones() + _crew_corridor_zones()


def build_spatial_layout(legacy: dict[str, Any]) -> dict[str, Any]:
    # Provision sanitary blocks on the unsplit layout first so deck-level
    # fixture rounding preserves the 63 committed head blocks (including
    # HD_4E_F), then apply ADV-149 venue splits and extend their serves lists.
    base_zones = _base_unsplit_zones(legacy)
    zones = _reconcile_mega_spatial_zones(base_zones + sanitary_zone_dicts(base_zones))
    return {
        "platform": "mega_cruise_5000",
        "description": (
            "Mega cruise ship (~5,000 passengers, ~2,000 crew), Oasis-class scale. "
            "Cabin-corridor resolution: 81 passenger corridor sections (~67 pax each) "
            "and 12 crew corridor sections (~170 crew each) replace legacy well-mixed "
            "berthing blocks. See docs/PLATFORM_CABIN_REVISION.md; legacy topology "
            "archived as messy_cruise_500."
        ),
        "isolation_unit_capacity": 0,
        "deck_dimensions": legacy.get("deck_dimensions", {"length_m": 362, "beam_m": 64}),
        "confinement_isolation_factor": 0.05,
        "corridor_direct_contact_factor": 0.15,
        "graywater_zones": ["Engine_Room_Aft"],
        "nominal_complement": {"passengers": 5000, "crew": 2000},
        "zones": zones,
    }


def _pax_zones_on_deck(deck: int) -> list[str]:
    return [_pax_zone_id(deck, s, sub) for s in PAX_SECTIONS for sub in PAX_SUBSECTIONS]


def _crew_zones_on_deck(deck: int) -> list[str]:
    return [_crew_zone_id(deck, s) for s in CREW_SECTIONS]


def _pax_section_adjacency(deck: int) -> list[dict[str, str]]:
    adj: list[dict[str, str]] = []
    for section in PAX_SECTIONS:
        subs = [_pax_zone_id(deck, section, sub) for sub in PAX_SUBSECTIONS]
        for a, b in zip(subs, subs[1:]):
            adj.append({"from": a, "to": b, "type": "corridor"})
        if section != "Central":
            for sub in PAX_SUBSECTIONS:
                adj.append({
                    "from": _pax_zone_id(deck, section, sub),
                    "to": _pax_zone_id(deck, "Central", sub),
                    "type": "corridor",
                })
    return adj


def _pax_vertical_links(deck: int) -> list[dict[str, str]]:
    adj: list[dict[str, str]] = []
    if deck + 1 in PAX_DECK_Y:
        central_subs = [_pax_zone_id(deck, "Central", sub) for sub in PAX_SUBSECTIONS]
        next_central = [_pax_zone_id(deck + 1, "Central", sub) for sub in PAX_SUBSECTIONS]
        for a, b in zip(central_subs, next_central):
            adj.append({"from": a, "to": b, "type": "elevator_bank"})
    if deck in (6, 7, 8):
        mid = _pax_zone_id(deck, "Central", "Mid")
        adj.append({"from": mid, "to": "Royal_Promenade", "type": "stairwell"})
        adj.append({"from": mid, "to": "CentralPark", "type": "stairwell"})
    return adj


def _pax_adjacency() -> list[dict[str, str]]:
    adj: list[dict[str, str]] = []
    for deck in PAX_DECKS:
        adj.extend(_pax_section_adjacency(deck))
        adj.extend(_pax_vertical_links(deck))
    return adj


def _crew_adjacency() -> list[dict[str, str]]:
    adj: list[dict[str, str]] = []
    for deck in CREW_DECKS:
        sections = [_crew_zone_id(deck, s) for s in CREW_SECTIONS]
        for a, b in zip(sections, sections[1:]):
            adj.append({"from": a, "to": b, "type": "corridor"})
        if deck + 1 in CREW_DECK_Y:
            next_sections = [_crew_zone_id(deck + 1, s) for s in CREW_SECTIONS]
            for a, b in zip(sections, next_sections):
                adj.append({"from": a, "to": b, "type": "stairwell"})
    adj.extend([
        {"from": "Crew_Mess_Main", "to": "CC_D2_M", "type": "corridor"},
        {"from": "CrewMess_Fwd", "to": "CC_D3_M", "type": "corridor"},
        {"from": "Medical_Center", "to": "CC_D2_M", "type": "corridor"},
        {"from": "CC_D1_F", "to": "Engine_Room_Aft", "type": "ladder_well"},
        {"from": "CC_D1_F", "to": "EngControl", "type": "ladder_well"},
        {"from": "CC_D1_M", "to": "Central_Stores", "type": "service_corridor"},
        {"from": "CC_D1_A", "to": "Laundry_Main", "type": "service_corridor"},
        {"from": "CC_D4_M", "to": "MainDining_L", "type": "service_stairwell"},
    ])
    return adj


def _public_adjacency(legacy_airflow: dict[str, Any]) -> list[dict[str, str]]:
    skip = ("Passenger_Cabins", "Crew_Quarters")
    out = [
        _rename_link(link) for link in legacy_airflow.get("adjacency", [])
        if not any(link["from"].startswith(p) or link["to"].startswith(p) for p in skip)
    ]
    out.extend([
        {"from": "SpaFitness", "to": "PC_D14_C_M", "type": "elevator_bank"},
        {"from": "Main_Pool_Deck", "to": "PC_D14_C_M", "type": "elevator_bank"},
        {"from": "Windjammer", "to": "PC_D10_C_M", "type": "elevator_bank"},
        *(dict(edge) for edge in MEGA_PUBLIC_ENT_ADJACENCIES),
    ])
    return out


def build_air_flow_paths(
    legacy_airflow: dict[str, Any],
    zone_ids: set[str],
    *,
    legacy_layout: dict[str, Any] | None = None,
) -> dict[str, Any]:
    public_hvac: list[dict[str, Any]] = []
    for hz in legacy_airflow["hvac_zones"]:
        if hz["id"].startswith("AHU_Network_Cabins"):
            continue
        if hz["id"].startswith("AHU_HD_"):
            continue  # regenerated below from this hull's provisioning
        entry = dict(hz)
        entry["rooms"] = [_rename_zone(room) for room in entry.get("rooms", [])]
        entry["rooms"] = [
            room for room in entry.get("rooms", [])
            if room not in EXTERIOR_ZONES
        ]
        if entry["id"] == "AHU_Network_Crew_Accommodation":
            entry["rooms"] = [
                r for r in entry["rooms"] if r in {"Crew_Mess_Main", "CrewMess_Fwd"}
            ]
        extra_rooms = MEGA_PUBLIC_ENT_AHU_ROOMS.get(entry["id"], ())
        entry["rooms"].extend(r for r in extra_rooms if r not in entry["rooms"])
        public_hvac.append(entry)

    pax_hvac = [{
        "id": f"AHU_Pax_Deck_D{deck}",
        "rooms": _pax_zones_on_deck(deck),
        "ach": 6.0,
        "description": f"Deck {deck} passenger cabin fan-coil branch (corridor sections).",
    } for deck in PAX_DECKS]

    crew_hvac = [{
        "id": f"AHU_Crew_Deck_D{deck}",
        "rooms": _crew_zones_on_deck(deck),
        "ach": 5.0,
        "description": f"Deck {deck} crew accommodation branch.",
    } for deck in CREW_DECKS]

    cross_links = [
        _rename_link(cl) for cl in legacy_airflow.get("cross_zone_links", [])
        if not cl["from"].startswith("AHU_Network_Cabins")
        and cl.get("path") != "Sanitary_Makeup"
    ]
    for i, deck in enumerate(PAX_DECKS[:-1]):
        nxt = PAX_DECKS[i + 1]
        cross_links.append({
            "from": f"AHU_Pax_Deck_D{deck}",
            "to": f"AHU_Pax_Deck_D{nxt}",
            "flow_rate_m3h": 1200.0,
            "is_hvac_ducted": True,
            "path": f"Pax_Trunk_D{deck}_D{nxt}",
            "description": "Main AHU trunk cross-deck recirculation (passenger cabins).",
        })
    for i, deck in enumerate(CREW_DECKS[:-1]):
        nxt = CREW_DECKS[i + 1]
        cross_links.append({
            "from": f"AHU_Crew_Deck_D{deck}",
            "to": f"AHU_Crew_Deck_D{nxt}",
            "flow_rate_m3h": 800.0,
            "is_hvac_ducted": True,
            "path": f"Crew_Trunk_D{deck}_D{nxt}",
            "description": "Crew accommodation trunk cross-deck link.",
        })
    for deck in PAX_DECKS:
        cross_links.append({
            "from": f"AHU_Pax_Deck_D{deck}",
            "to": "AHU_Network_Midship_Atrium",
            "flow_rate_m3h": 1500.0,
            "is_hvac_ducted": True,
            "path": f"Cabin_Relief_D{deck}",
            "description": "Corridor relief exhaust to atrium/promenade trunk.",
        })
    cross_links.append({
        "from": "AHU_Crew_Deck_D4",
        "to": "AHU_Dedicated_Engine",
        "flow_rate_m3h": 2000.0,
        "is_hvac_ducted": False,
        "path": "Crew_to_Engine_Stairwell",
        "description": "Lower crew decks draw toward engine negative pressure.",
    })

    adjacency = [
        a for a in (_public_adjacency(legacy_airflow) + _pax_adjacency() + _crew_adjacency())
        if a["from"] in zone_ids and a["to"] in zone_ids
    ]

    # Sanitary head blocks: exhaust-only group + one-way makeup link each,
    # derived from the same unsplit base zone list as build_spatial_layout so
    # head AHU IDs and fixture exhaust flows match the locked 63-block inventory.
    if legacy_layout is None:
        with open(LEGACY_LAYOUT, encoding="utf-8") as fh:
            legacy_layout = json.load(fh)
    base_zones = _base_unsplit_zones(legacy_layout)
    augmented = sanitary_airflow_augment(base_zones, {
        "hvac_zones": public_hvac + pax_hvac + crew_hvac,
        "cross_zone_links": cross_links,
    })

    return {
        "platform": "mega_cruise_5000",
        "description": (
            "HVAC for mega_cruise_5000 cabin-corridor layout. Nine deck-level "
            "passenger AHU branches, four crew-deck branches, plus existing "
            "public/service networks. Cross-deck trunk links at reduced flow "
            "vs legacy two-zone cabin model."
        ),
        "oa_fraction": legacy_airflow.get("oa_fraction", 0.2),
        "hvac_duty": legacy_airflow.get("hvac_duty", 0.5),
        "hvac_zones": augmented["hvac_zones"],
        "cross_zone_links": augmented["cross_zone_links"],
        "adjacency": adjacency,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow replacing an existing committed platform directory",
    )
    args = parser.parse_args(argv)
    ensure_platform_output_dir(
        OUT_DIR,
        platform_id="mega_cruise_5000",
        overwrite=args.overwrite,
        dry_run=args.dry_run,
    )

    with open(LEGACY_LAYOUT, encoding="utf-8") as fh:
        legacy = json.load(fh)
    legacy_airflow_path = os.path.join(
        REPO, "data", "platforms", "messy_cruise_500", "air_flow_paths.json",
    )
    with open(legacy_airflow_path, encoding="utf-8") as fh:
        legacy_airflow = json.load(fh)

    spatial = build_spatial_layout(legacy)
    zone_ids = {z["id"] for z in spatial["zones"]}
    airflow = build_air_flow_paths(legacy_airflow, zone_ids, legacy_layout=legacy)

    print(f"zones: {len(spatial['zones'])}")
    if args.dry_run:
        return 0

    os.makedirs(OUT_DIR, exist_ok=True)
    for name, data in (("spatial_layout.json", spatial), ("air_flow_paths.json", airflow)):
        path = os.path.join(OUT_DIR, name)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
