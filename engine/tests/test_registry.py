import pytest

from assetforge_engine.ops import OPS, PlanValidationError, validate_plan
from assetforge_engine.planner import RuleBasedPlanner

MAT = [{"id": "m", "preset": "wood", "color": "#806040"}]


@pytest.mark.parametrize("op", list(OPS))
def test_defaults_valid_and_idempotent(op):
    once = validate_plan({"materials": MAT, "parts": [{"op": op, "material": "m"}]})
    assert validate_plan(once) == once


def test_rejects_unknown_op_and_params():
    with pytest.raises(PlanValidationError) as e:
        validate_plan({"materials": MAT, "parts": [{"op": "exec_python", "material": "m"}, {"op": "box", "material": "m", "params": {"size": [1, 1, 1], "code": "x"}}]})
    assert "unknown op" in str(e.value) and "unknown" in e.value.errors[1]


def test_rejects_out_of_range_and_bad_material():
    with pytest.raises(PlanValidationError) as e:
        validate_plan({"materials": MAT, "parts": [{"op": "box", "material": "nope", "params": {"size": [1, 1, 999]}}]})
    msg = str(e.value)
    assert "outside" in msg and "not a declared material" in msg


def test_instance_limit():
    parts = [{"op": "box", "material": "m", "mirror": ["x", "y", "z"], "array": {"type": "linear", "count": 64}}] * 2
    with pytest.raises(PlanValidationError, match="too many part instances"):
        validate_plan({"materials": MAT, "parts": parts})


@pytest.mark.parametrize("prompt", ["treasure chest", "crate", "barrel", "sword", "potion"])
@pytest.mark.parametrize("style", ["stylized", "lowpoly", "studded", "realistic", "simulator"])
def test_templates_produce_valid_idempotent_plans(prompt, style):
    plan = RuleBasedPlanner().plan(prompt, style, "Roblox").plan
    assert validate_plan(plan) == plan
