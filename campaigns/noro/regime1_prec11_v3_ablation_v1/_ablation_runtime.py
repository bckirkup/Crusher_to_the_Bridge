"""Runtime module loaders for the Norovirus Stage 2a mechanistic ablation campaign."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

CAMPAIGN_DIR = Path(__file__).resolve().parent
REPO_ROOT = CAMPAIGN_DIR.parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
REGIME1_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_exploratory_v1"
STAGE2A_DIR = REPO_ROOT / "campaigns" / "noro" / "regime1_prec11_v3_v1"


def _load_module_cached(path: Path, module_name: str) -> ModuleType:
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return module


def load_local_design() -> ModuleType:
    """Load this campaign's design under a collision-free module name."""
    return _load_module_cached(
        CAMPAIGN_DIR / "design.py",
        "noro_regime1_prec11_v3_ablation_v1_design",
    )


def load_local_validate() -> ModuleType:
    """Load this campaign's validator under a collision-free module name."""
    return _load_module_cached(
        CAMPAIGN_DIR / "validate.py",
        "noro_regime1_prec11_v3_ablation_v1_validate",
    )


def load_local_reduce() -> ModuleType:
    """Load this campaign's reducer under a collision-free module name."""
    return _load_module_cached(
        CAMPAIGN_DIR / "reduce.py",
        "noro_regime1_prec11_v3_ablation_v1_reduce",
    )


def load_stage2a_stage_gate() -> ModuleType:
    """Load Stage 2a's read-only ADV-127 telemetry validators."""
    return _load_module_cached(
        STAGE2A_DIR / "stage_gate.py",
        "noro_regime1_prec11_v3_v1_stage_gate",
    )


def load_regime1_module(filename: str, module_name: str) -> ModuleType:
    """Load a Regime 1 campaign module bound to this campaign's design."""
    design = load_local_design()
    missing = object()
    previous = sys.modules.get("design", missing)
    sys.modules["design"] = design
    try:
        path = REGIME1_DIR / filename
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load Regime 1 module from {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        if previous is missing:
            sys.modules.pop("design", None)
        else:
            sys.modules["design"] = previous


def load_regime1_validate_unbound() -> ModuleType:
    """Load Regime 1's validator against its own design for nondegeneracy/v3 hashing."""
    module_name = "noro_regime1_exploratory_v1_validate_shared"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    missing = object()
    previous = sys.modules.get("design", missing)
    r1_design = _load_module_cached(
        REGIME1_DIR / "design.py",
        "noro_regime1_exploratory_v1_design_shared",
    )
    sys.modules["design"] = r1_design
    try:
        return _load_module_cached(REGIME1_DIR / "validate.py", module_name)
    finally:
        if previous is missing:
            sys.modules.pop("design", None)
        else:
            sys.modules["design"] = previous
