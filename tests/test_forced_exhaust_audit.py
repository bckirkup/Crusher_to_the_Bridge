"""Fleet audit invariants for sanitary makeup direction (D1)."""

from __future__ import annotations

from tools.diag import forced_exhaust_audit


def test_sanitary_makeup_links_are_oneway_with_no_native_reverse() -> None:
    rows, summary = forced_exhaust_audit.build_audit()

    assert summary["reconciliation"]["reconciled"] is True
    sanitary = [row for row in rows if row["path"] == "Sanitary_Makeup"]
    # 587 -> 625: CONTAM-GROUPED-WEATHER-AUXILIARY-01 split group-addressed
    # Sanitary_Makeup links for opened weather zones, preserving per-room-pair flow;
    # CONTAM-GROUPED-WEATHER-AMPHIBIOUS-01 adds two more San Antonio legs;
    # explorer_seas_06 adds 34 sanitary exhaust-only branches (WP0 platform);
    # C4-P3 (ADV-045) adds 2 medical heads on explorer_seas_06 (HD_1M_M/F)
    # and 3 dedicated heads on greg_mortimer (HD_3M_M/F, HD_7B_M) -> 666.
    # ADV-117 crew-head harmonization adds 4 links on classic_cruise_1900,
    # 6 on spirit_cruise_3000 (the two HD_2O officer-mess heads preserve the
    # existing HD_2C medical heads), and 8 on explorer_seas_06 -> 684.
    # ADV-158 crew-head harmonization adds 4 net links on diamond_princess
    # (12 crew head blocks / 24 WCs, preserving HD_4G medical heads) -> 688.
    assert len(sanitary) == 688
    assert summary["fleet"]["sanitary_makeup_links"] == 688
    assert all(row["direction_declared"] == "oneway" for row in sanitary)
    assert all(row["native_reverse_paths"] == 0 for row in sanitary)
    assert not any(
        forced_exhaust_audit.FLAG_REVERSE in row["flags"].split(";")
        for row in sanitary
    )


GALLEY_PATHS = {
    "Dining_Galley_Exhaust",
    "Galley_Service_Exhaust",
    "Galley_Exhaust_Return",
    "galley_exhaust_to_mess",
}


def test_galley_class_links_report_no_native_reverse_on_stated_oneway() -> None:
    rows, _summary = forced_exhaust_audit.build_audit()

    galley = [row for row in rows if row["path"] in GALLEY_PATHS]
    # explorer_seas_06 adds one commissioned Dining_Galley_Exhaust leg.
    assert len(galley) == 10
    assert all(row["direction_declared"] == "oneway" for row in galley)
    assert all(row["native_reverse_paths"] == 0 for row in galley)
    assert not any(
        forced_exhaust_audit.FLAG_REVERSE in row["flags"].split(";")
        for row in galley
    )


def test_pressure_directed_class_links_report_no_native_reverse_on_stated_oneway() -> None:
    rows, _summary = forced_exhaust_audit.build_audit()

    pressure_directed = [
        row for row in rows if row["intent_class"] == "pressure_directed"
    ]
    # 7 -> 13: ADV-057 SOLAS II-2 / ISO 7547 remediation converted six cruise
    # hulls' Medical_Door_Leakage links (classic_cruise_1900, diamond_princess,
    # expedition_cruise_450, explorer_seas_06, greg_mortimer, spirit_cruise_3000)
    # to one-way inward negative-pressure leakage with zero outward return.
    assert len(pressure_directed) == 13
    assert all(row["direction_declared"] == "oneway" for row in pressure_directed)
    assert all(row["native_reverse_paths"] == 0 for row in pressure_directed)
    assert not any(
        forced_exhaust_audit.FLAG_REVERSE in row["flags"].split(";")
        for row in pressure_directed
    )
