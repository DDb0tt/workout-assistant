"""Check the weekly pattern, independent scoring and exceptions at calendar boundaries."""
from datetime import date, timedelta
from itertools import combinations, product

import pytest

from algorithm import plan, replan
from algorithm.rhythm import score_days


MONDAY = date(2026, 12, 21)


def schedule(weeks=2, available=(0, 4, 5, 6)):
    dates = [(MONDAY + timedelta(weeks=w, days=d)).isoformat()
             for w in range(weeks) for d in available]
    return dict(start="2026-12-21T00:00", weeks=weeks,
                selected=["平板卧推", "引体向上", "杠铃深蹲"],
                windows=[dict(start=d+"T18:00", end=d+"T19:10") for d in dates])


def days(result):
    return [(date.fromisoformat(s["start"][:10])-MONDAY).days for s in result["sessions"]]


def check(result):
    assert result["status"] == "OPTIMAL" and not result["validation"]
    if result.get("strategy") == "weighted":
        assert result["scoring"]["components"]["C"] == 2*result["metrics"]["C"]
        assert sum(result["scoring"]["components"].values()) == pytest.approx(result["scoring"]["quality"])
    else:
        assert all(o["value"] == result["metrics"][o["objective"]] for o in result["layers"])


def test_all_sixteen_patterns_and_solver_agree_across_new_year():
    raw = schedule()
    choices = list(combinations([0, 4, 5, 6], 3))
    scores = {}
    for a, b in product(choices, repeat=2):
        dates = a + tuple(7+i for i in b)
        actual = score_days(dict(raw, now=raw["start"], weekly_days=3, prior_training_days=[]),
                            {MONDAY+timedelta(days=i) for i in dates})
        gaps = [j-i for i, j in zip(dates, dates[1:]+(dates[0]+14,))]
        scores[dates] = (sum((3*n-7)**2 for n in gaps),
                         sum(i+1 in week for week in (a, b) for i in week),
                         len(set(a) ^ set(b)))
        assert (actual["G"], actual["C"], actual["R"]) == scores[dates]
    result = plan(raw, strategy="legacy")
    check(result)
    assert days(result) == [0, 4, 6, 7, 11, 13]
    assert scores[tuple(days(result))] == min(scores.values()) == (84, 0, 0)
    assert [result["metrics"][k] for k in "GCR"] == [84, 0, 0]


def test_temporary_event_only_displaces_one_session():
    raw = schedule()
    first = plan(raw)
    changed = replan(dict(raw, events=[raw["windows"][1]], locked=first["sessions"][-1:]), first)
    check(changed)
    assert days(changed) == [0, 5, 6, 7, 11, 13]
    assert changed["metrics"]["M"] == 2
    assert (changed["metrics"]["C"], changed["metrics"]["R"]) == (2, 2)
    assert changed["sessions"][-1] == first["sessions"][-1]


def test_prior_sunday_and_midweek_start():
    raw = schedule()
    result = plan(dict(raw, prior_training_days=["2026-12-20"]))
    check(result)
    assert days(result) == [0, 4, 6, 7, 11, 13]
    assert result["metrics"]["G"] == 100
    assert result["metrics"]["B"] == 400
    partial = plan(dict(raw, now="2026-12-27T10:00"))
    check(partial)
    assert days(partial) == [6, 7, 11, 13]
    assert partial["metrics"]["G"] == 58


def test_legacy_preference_and_weighted_recovery():
    raw = schedule(1)
    raw["windows"][-1]["penalty"] = 1
    result = plan(raw, strategy="legacy")
    check(result)
    assert days(result) == [0, 4, 5] and result["metrics"]["P"] == 0
    legs = plan(dict(schedule(), selected=["杠铃深蹲"]))
    check(legs)
    assert all(j-i >= 3 for i, j in zip(days(legs), days(legs)[1:]))


def test_zero_capacity_and_no_future_training():
    for raw in [dict(schedule(), settings={"weekly_days": 0}),
                dict(schedule(), now="2027-01-03T23:00", prior_training_days=["2026-12-19"])]:
        result = plan(raw)
        check(result)
        assert not result["sessions"]
        assert [result["metrics"][k] for k in "GCR"] == [0, 0, 0]


@pytest.mark.parametrize("prior", [["2026-12-21"], ["2026-02-30"], ["yesterday"]])
def test_invalid_prior_date(prior):
    with pytest.raises(ValueError, match="历史训练日期"):
        plan(dict(schedule(), prior_training_days=prior))


def test_eight_week_repeating_calendar():
    result = plan(schedule(8), strategy="legacy")
    check(result)
    assert days(result) == [7*w+d for w in range(8) for d in (0, 4, 6)]
    assert result["metrics"]["G"] == 8*42
    assert result["metrics"]["C"] == result["metrics"]["R"] == 0
