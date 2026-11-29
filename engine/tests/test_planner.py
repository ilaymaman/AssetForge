import pytest

from assetforge_engine.planner import PlanError, RuleBasedPlanner

P = RuleBasedPlanner()


@pytest.mark.parametrize("prompt,cat", [
    ("a treasure chest", "chest"), ("old wooden crate", "crate"), ("beer keg", "barrel"),
    ("legendary sword", "sword"), ("green potion", "potion"),
])
def test_category(prompt, cat):
    assert P.plan(prompt, "stylized", "Roblox").category == cat


def test_unknown_category_is_rejected_not_guessed():
    with pytest.raises(PlanError):
        P.plan("a spaceship", "stylized", "Roblox")


def test_gem_word_colors_gem_not_body():
    spec = P.plan("chest with a ruby", "realistic", "Roblox")
    assert spec.gem and "gem" in spec.palette
    assert spec.palette["primary"] != spec.palette["gem"]


def test_styles_change_geometry_params():
    a = P.plan("crate", "lowpoly", "Roblox").style_params
    b = P.plan("crate", "studded", "Roblox").style_params
    assert a["flat"] and a["bevel_abs"] == 0 and not a["studs"]
    assert b["studs"]


def test_size_words():
    assert P.plan("small barrel", "stylized", "Roblox").scale < 1
    assert P.plan("huge barrel", "stylized", "Roblox").scale > 1
