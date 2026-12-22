"""Small calibration checks for the default two-stage planner."""
from datetime import date, timedelta
from math import isclose

from algorithm import plan, replan

MONDAY = date(2026, 12, 21)


def slot(day, start, end, penalty=0):
    prefix = (MONDAY + timedelta(days=day)).isoformat() + "T"
    return dict(start=prefix+start, end=prefix+end, penalty=penalty)


def schedule(selected, windows, settings, **extra):
    raw = dict(start="2026-12-21T00:00", selected=selected, windows=windows,
               settings=settings, recommendation_seed=1, **extra)
    result = plan(raw, strategy="weighted")
    assert result["status"] == "OPTIMAL"
    assert [o["objective"] for o in result["layers"]] == ["coverage", "quality"]
    assert isclose(sum(result["scoring"]["components"].values()),
                   result["scoring"]["quality"], abs_tol=1e-8)
    return result


def test_buffer_is_optional_and_lock_is_exact():
    raw = dict(start="2026-12-21T00:00", selected=["平板卧推"],
               settings=dict(weekly_days=1), windows=[slot(1, "17:30", "19:00")],
               events=[slot(1, "16:00", "17:30")])
    result = plan(raw, strategy="weighted")
    s, = result["sessions"]
    assert s["occupied_start"][11:] in ("17:40", "17:50")
    locked = dict(combo=s["combo"], start=s["start"])
    again = replan(dict(raw, locked=[locked]), result, strategy="weighted")
    assert again["sessions"] == [s] and again["metrics"]["M"] == 0
    tight = plan(dict(raw, windows=[slot(1, "17:30", "18:40")]), strategy="weighted")
    assert tight["sessions"][0]["occupied_start"][11:] == "17:30"


def test_one_trip_if_other_terms_tie():
    result = schedule(["杠铃深蹲", "跑步"], [slot(5, "09:00", "10:40"), slot(5, "17:00", "18:40")],
                      dict(weekly_days=1, daily_sessions=2,
                           goals={p: dict(target=1) for p in ("臀腿", "有氧")}))
    assert len(result["sessions"]) == 1
    assert result["metrics"]["D"] == 0


def test_missed_lower_body_can_outweigh_two_recent_parts():
    result = schedule(["杠铃深蹲", "平板卧推", "三头下压"], [slot(6, "16:00", "17:30")],
                      dict(weekly_days=1), now="2026-12-27T10:00",
                      prior_part_dates={"臀腿": "2026-12-11", "胸": "2026-12-20",
                                        "臂（三头）": "2026-12-20"})
    assert result["sessions"][0]["combo"] == "臀腿"
    assert result["scoring"]["coverage"] == 2


def test_short_slots_favor_more_overdue_part_and_count_sunday():
    result = schedule(["侧平举", "哑铃弯举"], [slot(d, "16:00", "17:00") for d in (0, 2)],
                      dict(weekly_days=2, goals={p: dict(target=1) for p in ("肩", "臂（二头）")}),
                      prior_part_dates={"肩": "2026-12-11", "臂（二头）": "2026-12-07"},
                      prior_training_days=["2026-12-20"])
    assert [s["combo"] for s in result["sessions"]] == ["臂（二头）", "肩"]
    assert result["metrics"]["C"] == 1
    assert (result["metrics"]["S0"], result["metrics"]["S1"]) == (2, 0)


def test_alternating_order_preserves_small_age_differences():
    result = schedule(["平板卧推", "坐姿高位下拉"],
                      [slot(d, "16:00", "17:10") for d in (0, 2, 4, 6)],
                      dict(weekly_days=4, goals={p: dict(target=2) for p in ("胸", "背")}))
    combos = [s["combo"] for s in result["sessions"]]
    assert len(combos) == 4 and combos[:2] == combos[2:] and combos[0] != combos[1]
    assert result["metrics"]["H"] == 0


def test_default_replan_uses_friday_backup_to_avoid_weekend_streak():
    raw = dict(start="2026-12-21T00:00",
               selected=["杠铃深蹲", "侧平举", "引体向上", "哑铃弯举"],
               windows=[slot(d, "16:00", "17:40", int(d == 4)) for d in (0, 4, 5, 6)],
               settings=dict(goals={p: dict(target=1, max=1)
                                    for p in ("臀腿", "肩", "背", "臂（二头）")}))
    old = [dict(combo=part, start=slot(d, "16:10", "17:30")["start"])
           for d, part in [(0, "臀腿"), (5, "肩"), (6, "背＋臂（二头）")]]
    previous = dict(sessions=old, selection=dict(selected=raw["selected"], recommendation_seed=1))
    raw["locked"] = [old[0], old[2]]
    result = replan(raw, previous)
    assert result["sessions"][1]["start"].startswith("2026-12-25")
    assert result["metrics"]["M"] == 2 and result["metrics"]["C"] == 0
    assert result["scoring"]["components"]["P"] == 3.7
    assert replan(raw, previous, strategy="legacy")["metrics"]["M"] == 0
