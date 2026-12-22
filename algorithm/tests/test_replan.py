"""Acceptance checks for the two public entry points."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from algorithm import plan, replan


def example(name):
    path = Path(__file__).resolve().parents[1] / "examples" / name
    return json.loads(path.read_text(encoding="utf-8"))


def test_only_disrupted_session_moves_to_backup():
    original = plan(example("selected.json"))
    updated = replan(example("conflict.json"), original)
    assert updated["validation"] == []
    for result in (original, updated):
        assert result["strategy"] == "weighted"
        assert [o["objective"] for o in result["layers"]] == ["coverage", "quality"]
        assert sum(result["scoring"]["components"].values()) == pytest.approx(result["scoring"]["quality"])
    assert updated["metrics"]["D"] == 0
    assert updated["metrics"]["M"] == 2
    assert updated["metrics"]["P"] == 1
    assert updated["sessions"][:2] == original["sessions"][1:]
    assert updated["sessions"][-1]["start"].startswith("2026-12-26")
    assert updated["sessions"][-1]["combo"] == original["sessions"][0]["combo"]


def test_calendar_only_replan_preserves_choices_without_mutation():
    first = plan(example("selected.json"))
    raw = example("conflict.json")
    raw.pop("recommendation_seed")
    saved = deepcopy(raw)
    new = replan(raw, first)
    assert "accepted" not in new["selection"]
    assert new["selection"]["offered"] == first["selection"]["offered"]
    assert raw == saved


def test_replan_rejects_different_selections():
    first = plan(example("selected.json"))
    with pytest.raises(ValueError, match="原选动作"):
        replan(example("selected.json") | {"selected": ["卷腹"]}, first)
