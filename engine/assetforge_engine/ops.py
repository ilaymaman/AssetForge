"""Load the toolkit's pure-Python op registry (single source of truth shared with Blender)."""
from __future__ import annotations

import importlib.util

from .config import TOOLKIT_DIR

_spec = importlib.util.spec_from_file_location("afk_registry", TOOLKIT_DIR / "afk" / "registry.py")
registry = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(registry)

OPS = registry.OPS
MATERIAL_PRESETS = registry.MATERIAL_PRESETS
LIMITS = registry.LIMITS
PlanValidationError = registry.PlanValidationError
validate_plan = registry.validate_plan
ops_reference = registry.ops_reference
