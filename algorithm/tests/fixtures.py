"""Simulated fixed modules for small exhaustive tests."""
from datetime import datetime, timedelta


def sample(weeks=1):
    start = datetime(2026, 12, 21)
    iso = lambda d: d.isoformat(timespec="minutes")
    modules = {}
    for name, label, groups in [
        ("chest", "胸", ["chest", "arms"]), ("back", "背", ["back", "arms"]),
        ("legs", "腿", ["legs"]), ("arms", "手臂", ["arms"]),
        ("cardio", "有氧", ["cardio"])]:
        modules[name] = dict(label=label, duration=60, before=0, after=0,
                             contributions={name: 1}, recovery_groups=groups,
                             exercises=[])
    modules["chest_arms"] = dict(label="胸＋手臂", duration=70, before=0, after=0,
                                 contributions={"chest": 1, "arms": 1},
                                 recovery_groups=["chest", "arms"], exercises=[])
    windows, events = [], []
    for d in range(weeks*7):
        day = start+timedelta(days=d)
        windows += [dict(start=iso(day.replace(hour=17, minute=30)),
                         end=iso(day.replace(hour=21)), penalty=2),
                    dict(start=iso(day.replace(hour=18)),
                         end=iso(day.replace(hour=20)), penalty=0)]
        if d % 7 < 5:
            events += [dict(label="模拟课程", start=iso(day.replace(hour=9)),
                            end=iso(day.replace(hour=11, minute=40)))]
    return dict(schema_version=1, name=f"模拟{weeks}周课程与训练",
                simulation_notice="所有日程、目标和恢复数值均为软件测试假设，不是个体训练建议。",
                start=iso(start), now=iso(start), weeks=weeks,
                weekly_days=5, max_session_minutes=90,
                modules=modules,
                recovery_minutes=dict(chest=2880, back=2880, legs=4320,
                                      arms=1440, cardio=1440),
                goals={g: dict(target=2 if g == "chest" else 1,
                               max=2 if g == "chest" else 1, weight=1)
                       for g in ("chest", "back", "legs", "arms", "cardio")},
                windows=windows, events=events, history=[], locked=[])
