"""Regression cases for rest-aware placement of longer training days."""
from algorithm import plan, replan
from algorithm.catalog import compile_selection
from algorithm.domain import recent_load, session


def test_same_training_volume_longest_first_when_three_days_are_forced():
    raw = dict(start="2026-12-21T00:00",
               selected=["平板卧推", "侧平举", "三头下压", "引体向上", "哑铃弯举"],
               settings=dict(max_parts=3, max_session_minutes=100,
                             goals={"胸": {"target": 2, "max": 2}, "臂（三头）": {"max": 1}, "肩": {"max": 1}}),
               windows=[dict(start=f"2026-12-{day}T{h}:00", end=f"2026-12-{day}T{h+2}:00")
                        for day, h in [(25, 15), (26, 16), (27, 18)]])
    data = compile_selection(raw)
    old = [session(data, combo, w["start"]) for combo, w in zip(
        ["胸", "背＋臂（二头）", "胸＋肩＋臂（三头）"], raw["windows"])]
    assert recent_load(data, old) == 3*70 + 4*100
    result = plan(raw)
    assert [s["duration"] for s in result["plan"]] == [100, 70, 50]
    assert result["metrics"]["B"] == 3*70 + 4*50
    assert result["metrics"]["T"] == 280 and result["metrics"]["Q"] == 8
    assert result["scoring"]["components"]["B"] == result["metrics"]["B"]/100
    assert replan(raw, result)["metrics"]["M"] == 0


def test_space_out_sessions_unless_the_spaced_window_is_a_backup():
    raw = dict(start="2026-12-21T00:00", selected=["杠铃深蹲", "卷腹"],
               settings=dict(weekly_days=2, max_parts=1),
               windows=[dict(start=f"2026-12-{d}T18:00", end=f"2026-12-{d}T19:10")
                        for d in (21, 22, 24)])
    spaced = plan(raw)
    assert spaced["metrics"]["B"] == 0
    assert [s["start"][:10] for s in spaced["plan"]] == ["2026-12-21", "2026-12-24"]
    raw["windows"][-1]["penalty"] = 1
    assert plan(raw)["metrics"]["P"] == 1
    consecutive = plan(raw, strategy="legacy")
    assert consecutive["metrics"]["P"] == 0
    assert [s["duration"] for s in consecutive["plan"]] == [50, 30]
    assert consecutive["metrics"]["B"] == 90


def test_completed_sunday_counts_for_monday_but_missed_does_not():
    raw = dict(start="2026-12-21T00:00", weeks=2, now="2026-12-28T08:00",
               selected=["杠铃深蹲", "卷腹"], settings=dict(weekly_days=1, recovery_days={"腹": 0}),
               windows=[dict(start="2026-12-28T18:00", end="2026-12-28T20:00")],
               history=[dict(combo="腹", start="2026-12-27T09:00", status="completed")])
    for status, cost in [("completed", 210), ("missed", 0)]:
        raw["history"][0]["status"] = status
        result = plan(raw)
        assert result["metrics"]["B"] == cost
        assert result["scoring"]["components"]["B"] == cost/100


def test_fixed_duration_and_multiple_sessions_on_the_same_day():
    raw = dict(start="2026-12-21T00:00", selected=[], settings=dict(daily_sessions=2),
               windows=[dict(start=f"2026-12-{d}T15:50", end=f"2026-12-{d}T20:00")
                        for d in (21, 23)],
               fixed=[dict(weekday=1, start="17:00", end="17:50", exercises=["平板卧推"]),
                      dict(weekday=3, start="16:00", end="17:05", exercises=["坐姿腿屈伸"]),
                      dict(weekday=3, start="18:00", end="18:30", exercises=["卷腹"])])
    result = plan(raw)
    assert result["metrics"]["B"] == 95
    assert result["scoring"]["components"]["B"] == .95
