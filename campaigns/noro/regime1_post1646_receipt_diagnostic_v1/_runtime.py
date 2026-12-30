"""Runtime loader shared by the post-#1646 diagnostic campaign wrappers."""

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
    path = CAMPAIGN_DIR / "design.py"
    spec = importlib.util.spec_from_file_location(
        "noro_regime1_post1646_receipt_diagnostic_design",
        path,
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load design module from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_regime1_module(filename: str, module_name: str) -> ModuleType:
    """Load a Regime 1 campaign module while binding this campaign's design.

    The Regime 1 worker/reducer/validator use ``from design import ...``.  The
    binding is needed only while the module object is constructed; imported
    references then remain bound to this campaign's matrix and schema.
    """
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
