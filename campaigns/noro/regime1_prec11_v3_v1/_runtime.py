"""Runtime loader shared by the Norovirus Pre-C11 v3 two-stage campaign."""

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


def load_local_design() -> ModuleType:
    """Load this campaign's design under a collision-free module name."""
    module_name = "noro_regime1_prec11_v3_v1_design"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    path = CAMPAIGN_DIR / "design.py"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load design module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return module


def load_local_stage_gate() -> ModuleType:
    """Load this campaign's Stage 2a/2b gate module under a collision-free name."""
    module_name = "noro_regime1_prec11_v3_v1_stage_gate"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    path = CAMPAIGN_DIR / "stage_gate.py"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load stage_gate module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return module


def load_regime1_module(filename: str, module_name: str) -> ModuleType:
    """Load a Regime 1 campaign module while binding this campaign's design."""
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
def load_local_reduce() -> ModuleType:
    """Load this campaign's reducer module under a collision-free name."""
    module_name = "noro_regime1_prec11_v3_v1_reduce"
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    path = CAMPAIGN_DIR / "reduce.py"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load reduce module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(spec.name, None)
        raise
    return module
