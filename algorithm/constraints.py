"""Build the feasible set after candidate filtering."""
from itertools import combinations

from ortools.sat.python import cp_model

from .domain import bounds, conflict, dt, history, key, week
from .models import ScheduleModel


def catalog_intervals(model, data, items, x):
    """A session occupies each muscle until its own recovery deadline."""
    origin, _ = bounds(data)
    by_group = {}
    for i, s in enumerate(items):
        mod = data["modules"][s["combo"]]
        start = int((dt(s["start"]) - origin).total_seconds() // 60)
        by_group.setdefault("occupied", []).append(model.new_optional_fixed_size_interval_var(
            start, mod["duration"], x[i], f"occupied_{i}"))
        for group, gap in mod["recovery_after_minutes"].items():
            interval = model.new_optional_fixed_size_interval_var(
                start, mod["duration"] + gap, x[i], f"{group}_{i}")
            by_group.setdefault(group, []).append(interval)
    for intervals in by_group.values():
        model.add_no_overlap(intervals)


def build_constraints(data, items, locked, lookup) -> ScheduleModel:
    """Create x[i] per candidate and reuse the weekly counts for goal deficits."""
    model = cp_model.CpModel()
    x = [model.new_bool_var(f"x_{i}") for i in range(len(items))]
    done = history(data)
    days = {w: {} for w in range(data["weeks"])}
    for day in sorted({dt(s["start"]).date() for s in items+done}):
        w = week(data, day.isoformat())
        if w not in days:
            continue
        total = sum(x[i] for i, s in enumerate(items) if dt(s["start"]).date() == day)
        total += sum(dt(s["start"]).date() == day for s in done)
        active = model.new_bool_var(f"day_{day}")
        model.add(active <= total)
        model.add(total <= data.get("daily_sessions", 1) * active)
        days[w][day] = active
    counts = {}
    for w in range(data["weeks"]):
        idx = [i for i, s in enumerate(items) if week(data, s["start"]) == w]
        past = [s for s in done if week(data, s["start"]) == w]
        model.add(sum(days[w].values()) <= data["weekly_days"])
        for g, goal in data["goals"].items():
            fixed = sum(data["modules"][s["combo"]]["contributions"].get(g, 0)
                        for s in past)
            count = fixed+sum(data["modules"][items[i]["combo"]]["contributions"].get(g, 0)*x[i]
                             for i in idx)
            counts[w, g] = count
            model.add(count <= goal["max"])
    if "catalog_limits" in data:
        catalog_intervals(model, data, items, x)
    else:
        for i, j in combinations(range(len(items)), 2):
            if conflict(data, items[i], items[j]):
                model.add(x[i]+x[j] <= 1)
    for s in locked:
        model.add(x[lookup[key(s)]] == 1)
    return ScheduleModel(model, items, x, done, days, counts)
