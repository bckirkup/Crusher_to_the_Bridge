"""Guard tests for the ADV-020 reproducibility runner."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from tools.reproducibility.adv020_cmdstan_verification import verification_checks

REPO = Path(__file__).resolve().parent.parent
RECEIPT = REPO / "docs/norovirus/adv020_cmdstan_verification_receipt.json"


def test_sbc_replicate_gate_has_fixed_protocol_floor() -> None:
    receipt = copy.deepcopy(json.loads(RECEIPT.read_text()))
    assert receipt["results"]["sbc"]["n_replicates"] == 100
    assert verification_checks(receipt)["sbc_replicate_count_met"] is True

    receipt["results"]["sbc"]["n_replicates"] = 50
    assert verification_checks(receipt)["sbc_replicate_count_met"] is False
