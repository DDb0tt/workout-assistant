from datetime import timedelta
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import unittest

from algorithm.catalog import CATALOG, PAIR_POINTS, allowed, compile_selection, recommend
from algorithm.domain import conflict, dt, load, session, stamp
from algorithm import plan, replan
import pytest
from algorithm.solver import solve
from algorithm.validate import validate

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/selected.json"


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_catalog_and_whitelist(self):
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        parts = catalog["body_part_options"]
        self.assertEqual(len(catalog["items"]), 44)
        self.assertEqual(len(PAIR_POINTS), 6)
        for n, expected in [(1, 8), (2, 19), (3, 20)]:
            self.assertEqual(sum(allowed(p) for p in combinations(parts, n)), expected)
        self.assertFalse(allowed(["胸", "背", "腹"]))
        self.assertFalse(allowed(["胸", "臀腿", "有氧"]))
        for item in catalog["items"]:
            data = compile_selection(self.raw, {"selected_items": [item]})
            self.assertEqual(list(data["goals"]), [item["primary_body_part"]])
            self.assertEqual(len(data["modules"]), 1)

    def test_preference_precedes_old_time(self):
        preferred = dict(start="2026-12-21T18:00", end="2026-12-21T18:50")
        backup = dict(start="2026-12-22T18:00", end="2026-12-22T19:00", penalty=1)
        raw = self.raw | dict(selected=["哑铃弯举", "锤式弯举"], windows=[backup],
                              settings={"weekly_days": 1})
        previous = solve(compile_selection(raw))
        self.assertEqual(previous["metrics"]["P"], 1)
        data = compile_selection(raw | dict(windows=[preferred, backup]))
        for method in ("cp", "stable"):
            result = solve(data, method, previous["sessions"])
            self.assertEqual([s["occupied_start"] for s in result["sessions"]], [preferred["start"]])
            self.assertEqual(result["metrics"]["P"], 0)
            self.assertEqual(result["metrics"]["Q"], 0)

    def test_weighted_triceps_draws(self):
        items = {a["name"]: a for a in json.loads(CATALOG.read_text(encoding="utf-8"))["items"]}
        part = "臂（三头）"
        seen, counts = set(), Counter()
        for seed in range(1000):
            names = recommend({"臂（二头）": ["哑铃弯举"]}, [part], items, seed)[part]
            self.assertEqual(len(set(names)), 2)
            seen.add(frozenset(names))
            counts.update(names)
        self.assertEqual(len(seen), 6)
        self.assertEqual(set(counts), {"三头下压", "三头后伸", "仰卧臂屈伸", "过顶臂屈伸"})
        self.assertGreater(min(counts["三头下压"], counts["三头后伸"]),
                           max(counts["仰卧臂屈伸"], counts["过顶臂屈伸"]))

    def test_shortage(self):
        data = compile_selection(self.raw | {"settings": {"weekly_days": 2}})
        self.assertEqual(data["weekly_days"], 2)
        self.assertEqual(solve(data)["metrics"]["D"], 1)

    def test_pair_score_changes_choice(self):
        self.raw.update(selected=["平板卧推", "侧平举", "三头下压"],
                        settings={"max_parts": 2, "weekly_days": 2})
        data = compile_selection(self.raw)
        r = solve(data)
        self.assertEqual(r["metrics"]["Q"], 4)
        self.assertIn("胸＋臂（三头）", [s["combo"] for s in r["sessions"]])

    def test_validator_checks_parts(self):
        data = load(EXAMPLE)
        result = solve(data)
        data["modules"]["胸＋臂（三头）"]["exercises"][0]["part"] = "背"
        self.assertTrue(any("Forbidden pair" in err for err in validate(data, result["sessions"])))


    def test_all_exercises_have_distinct_offers_and_exact_recovery_boundary(self):
        items = json.loads(CATALOG.read_text(encoding="utf-8"))["items"]
        from algorithm.catalog import post_plan_offers
        for item in items:
            name, part = item["name"], item["primary_body_part"]
            data = compile_selection(self.raw | dict(selected=[name, name]))
            self.assertNotIn("offered", data["selection"])
            offers = post_plan_offers(data["selection"])[part]
            self.assertIn(len(offers), (1, 2))
            self.assertNotIn(name, offers)
            self.assertEqual(len(offers), len(set(offers)))
            a = session(data, part, self.raw["start"])
            rest = {"臀腿": 2, "有氧": 0}.get(part, 1)
            limit = dt(a["start"]) + timedelta(days=rest+1)
            self.assertFalse(conflict(data, a, session(data, part, limit)))
            self.assertTrue(conflict(data, a, session(data, part, limit-timedelta(minutes=1))))


@pytest.fixture
def raw():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("names,k,lo,hi", [
    (["杠铃深蹲"], 1, 3, 3),
    (["平板卧推", "三头下压"], 1, 3, 3),
    (["平板卧推", "引体向上"], 2, 1, 2),
    (["平板卧推", "引体向上", "杠铃深蹲", "三头下压"], 3, 1, 1),
    (["侧平举", "杠铃深蹲", "卷腹", "臀推"], 2, 1, 2),
])
def test_exact_cover(raw, names, k, lo, hi):
    freq = compile_selection(raw | dict(selected=names))["frequency"]
    assert freq == dict(weekly_capacity=3, minimum_sessions=k, uncoverable=[], lower=lo, upper=hi)


@pytest.mark.parametrize("settings", [
    {"max_parts": 1}, {"max_session_minutes": 69}
])
def test_reference_respects_per_session_limits(raw, settings):
    data = compile_selection(raw | dict(selected=["平板卧推", "三头下压"], settings=settings))
    assert data["frequency"]["minimum_sessions"] == 2
    assert "胸＋臂（三头）" not in data["modules"]


def test_many_memos_do_not_change_plan(raw):
    selected = [x["name"] for x in json.loads(CATALOG.read_text(encoding="utf-8"))["items"]
                if x["primary_body_part"] == "臀腿"]
    first = plan(raw | dict(selected=selected[:1]))
    many = plan(raw | dict(selected=selected))
    assert len(selected) > 6
    assert first["sessions"] == many["sessions"]
    assert first["parameters"] == many["parameters"]
    assert all(s["duration"] == 50 and len(s["exercises"]) == len(selected) for s in many["plan"])
    assert first["metrics"]["E"] == first["metrics"]["U"] == 1
    assert first["metrics"]["D"] == 0
    assert not many["selection"]["offered"]


def test_single_arm_has_no_unsolicited_training(raw):
    r = plan(raw | dict(selected=["三头下压"]))
    assert len(r["selection"]["offered"]["臂（二头）"]) == 2
    assert r["selection"]["selected"] == ["三头下压"]
    assert set(r["parameters"]["goals"]) == {"臂（三头）"}
    assert all(s["combo"] == "臂（三头）" and s["duration"] == 30 for s in r["plan"])


def test_time_rounding_and_no_room(raw):
    raw.update(selected=["杠铃深蹲"], settings={"part_minutes": {"臀腿": 35}})
    assert plan(raw)["plan"][0]["duration"] == 50
    raw["settings"]["max_session_minutes"] = 45
    r = plan(raw)
    assert r["parameters"]["frequency"]["uncoverable"] == ["臀腿"]
    assert r["metrics"]["D"] == 1 and not r["sessions"]


def test_memo_validation(raw):
    data = compile_selection(raw)
    r = solve(data)
    data["modules"]["胸＋臂（三头）"]["exercises"].pop(0)
    assert any("Incomplete memo" in err for err in validate(data, r["sessions"]))


@pytest.mark.parametrize("settings", [
    {"part_minutes": {"胸": 0}}, {"part_minutes": {"其他": 20}}, {"daily_sessions": 0},
    {"max_exercises": 2}, {"exercise_minutes": {}}, {"max_parts": False},
    {"weekly_days": 8}, {"recovery_hours_by_group": {"legs": -1}},
    {"goals": {"臀腿": {"max": 1, "target": 2}}}, {"goals": {"肩": {"target": 2}}},
])
def test_invalid_settings(raw, settings):
    with pytest.raises(ValueError):
        plan(raw | dict(settings=settings))


def test_session_count_and_day_count_are_distinct(raw):
    raw.update(selected=["平板卧推", "引体向上"], settings=dict(daily_sessions=2, weekly_days=1),
               windows=[dict(start="2026-12-21T18:00", end="2026-12-21T20:30")])
    result = plan(raw)
    assert result["parameters"]["frequency"]["weekly_capacity"] == 2
    a, b = result["sessions"]
    assert a["end"] <= b["start"]
    assert result["weekly"][0]["training_days"] == 1 and result["metrics"]["D"] == 0
    raw["windows"][0]["end"] = "2026-12-21T19:30"
    assert len(plan(raw)["sessions"]) == 1


def test_day_goal_before_time_preference(raw):
    raw["windows"][2]["penalty"] = 1
    raw.update(selected=["卷腹"])
    r = plan(raw)
    assert r["metrics"]["P"] == 1 and r["metrics"]["U"] == 0
    assert r["weekly"][0]["counts"] == {"腹": 3}


def test_manual_cap_and_empty_capacity(raw):
    raw.update(selected=["卷腹"], settings={"goals": {"腹": {"max": 1}}})
    assert len(plan(raw)["sessions"]) == 1
    raw["settings"] = {"weekly_days": 0}
    assert plan(raw)["sessions"] == []


def test_fixed_pair_exception_is_local_and_time_is_exact(raw):
    raw.update(selected=["平板卧推", "引体向上"],
               fixed=[dict(weekday=3, start="18:10", end="19:15", exercises=["平板卧推", "引体向上"])])
    data = compile_selection(raw)
    assert "胸＋背" not in data["modules"]
    result = plan(raw)
    fixed, = [s for s in result["plan"] if s["fixed"]]
    assert fixed["duration"] == 65 and fixed["training_end"].endswith("19:15")
    assert fixed["end"].endswith("19:25")
    assert result["metrics"]["D"] == 0
    lock = [s for s in result["sessions"] if s["combo"] == fixed["combo"]]
    assert replan(raw | dict(locked=lock), result)["sessions"] == result["sessions"]
    with pytest.raises(ValueError, match="2026-12-23"):
        plan(raw | dict(events=raw["windows"][1:2]))


def test_fixed_only_repeat_completed_and_missed(raw):
    raw.update(selected=[], weeks=2, fixed=[dict(weekday=1, start="18:10", end="19:15", exercises=["臀推"])])
    raw["windows"].append(dict(start="2026-12-28T18:00", end="2026-12-28T19:30"))
    first = plan(raw)
    assert first["parameters"]["frequency"]["minimum_sessions"] == 0
    a, b = first["sessions"]
    raw.update(now="2026-12-22T00:00")
    for status, n in [("completed", 1), ("missed", 0)]:
        updated = replan(raw | dict(history=[dict(a, status=status)]), first)
        assert updated["weekly"][0]["counts"]["臀腿"] == n
        assert updated["sessions"] == [b]


def test_legacy_frequency_layers_agree_with_independent_recount(raw):
    raw.update(selected=["平板卧推", "引体向上"], settings=dict(recovery_days={"胸": 0, "背": 0}))
    r = plan(raw, strategy="legacy")
    assert sorted(r["weekly"][0]["counts"].values()) == [1, 2]
    assert r["metrics"]["F"] == 1
    assert all(layer["value"] == r["metrics"][layer["objective"]] for layer in r["layers"])


def test_full_selection_scarce_slots_and_balance(raw):
    items = json.loads(CATALOG.read_text(encoding="utf-8"))["items"]
    raw["selected"] = [a["name"] for a in items]
    r = plan(raw)
    assert r["parameters"]["frequency"]["minimum_sessions"] == 4
    assert r["metrics"]["D"] == 2
    assert r["metrics"]["F"] == 12
    assert r["metrics"]["Q"] == 6
    assert r["scoring"]["components"]["Q"] == -6
    assert len({p for s in r["plan"] for p in s["contributions"]}) == 6


def test_all_subsets_against_independent_single_or_pair_enumeration(raw):
    from functools import cache
    from algorithm.frequency import frequency_reference

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    raw["selected"] = [a["name"] for a in catalog["items"]]
    modules = compile_selection(raw)["modules"]

    @cache
    def cover(parts):
        if not parts:
            return 0
        a, *rest = parts
        options = [cover(tuple(rest))]
        for b in rest:
            if allowed((a, b)):
                options.append(cover(tuple(x for x in rest if x != b)))
        return 1 + min(options)

    for n in range(len(catalog["body_part_options"])+1):
        for subset in combinations(catalog["body_part_options"], n):
            assert frequency_reference(subset, modules, 3)["minimum_sessions"] == cover(subset)
