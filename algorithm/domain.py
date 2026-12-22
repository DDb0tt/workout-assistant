"""Input, candidate construction and metrics. Times are local, minute-precision."""
from collections import Counter
from datetime import datetime, timedelta
from itertools import combinations
import json
from pathlib import Path
from .rhythm import score_days
from .catalog import PAIR_POINTS, solo_points, compile_selection, weekly_pairs


def dt(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is not None or result.second or result.microsecond:
        raise ValueError("Use local minute-precision timestamps without UTC offsets")
    return result


def stamp(value):
    return value.isoformat(timespec="minutes")


def bounds(data):
    start = dt(data["start"])
    return start, start + timedelta(weeks=data["weeks"])


def week(data, start):
    origin, _ = bounds(data)
    return (dt(start).date() - origin.date()).days // 7


def key(session):
    return session["combo"], session["start"]


def session(data, combo, start):
    mod = data["modules"][combo]
    t = dt(start) if isinstance(start, str) else start
    end = t + timedelta(minutes=mod["duration"])
    if "catalog_limits" in data:
        travel = data["catalog_limits"]["travel_minutes"]
        outbound = travel // 2
        return dict(combo=combo, start=stamp(t), training_end=stamp(end),
                    occupied_start=stamp(t-timedelta(minutes=outbound)),
                    end=stamp(end+timedelta(minutes=travel-outbound)))
    step = 30
    reserve = ((mod["duration"] + mod.get("after", 0) + step - 1) // step) * step
    if mod.get("fixed"):
        reserve = mod["duration"]
    return dict(combo=combo, start=stamp(t), training_end=stamp(end),
                occupied_start=stamp(t-timedelta(minutes=mod.get("before", 0))),
                end=stamp(t+timedelta(minutes=reserve)))


def overlap(a, b, c, d):
    return a < d and c < b


def minutes(s):
    return int((dt(s["end"])-dt(s["occupied_start"])).total_seconds() // 60)


def history(data):
    return [session(data, h["combo"], h["start"])
            for h in data.get("history", []) if h["status"] == "completed"]


def preference(data, s):
    lo, hi = dt(s["occupied_start"]), dt(s["end"])
    costs = [w.get("penalty", 0) for w in data["windows"]
             if dt(w["start"]) <= lo and hi <= dt(w["end"])]
    return min(costs) if costs else 0


def conflict(data, a, b):
    if overlap(dt(a["occupied_start"]), dt(a["end"]),
               dt(b["occupied_start"]), dt(b["end"])):
        return True
    first, second = sorted((a, b), key=lambda x: x["start"])
    if "rest_days" in data:
        delta = (dt(second["start"]).date() - dt(first["start"]).date()).days
        parts = data["modules"][first["combo"]]["contributions"]
        others = data["modules"][second["combo"]]["contributions"]
        if not delta:
            return bool(parts.keys() & others.keys())
        return any(delta <= data["rest_days"][p].get(q, 0) for p in parts for q in others)
    # Legacy non-catalog inputs use explicit minute intervals.
    shared = (set(data["modules"][first["combo"]]["recovery_groups"]) &
              set(data["modules"][second["combo"]]["recovery_groups"]))
    gap = (dt(second["start"])-dt(first["training_end"])).total_seconds() / 60
    intervals = data["modules"][first["combo"]].get("recovery_after_minutes", data["recovery_minutes"])
    return any(gap < intervals[g] for g in shared)


def check_input(data):
    start, end = bounds(data)
    if start.weekday() or start.hour or start.minute:
        raise ValueError("Planning start must be Monday 00:00")
    if not isinstance(data["weeks"], int) or not 1 <= data["weeks"] <= 8:
        raise ValueError("weeks must be an integer from 1 to 8")
    if not start <= dt(data["now"]) <= end:
        raise ValueError("now must lie within the planning horizon")
    for name in ("weekly_days", "max_session_minutes"):
        if not isinstance(data[name], int) or data[name] < 0:
            raise ValueError(f"Invalid budget {name}")
    for group, rule in data.get("recovery_minutes", {}).items():
        if not isinstance(rule, int) or rule < 0:
            raise ValueError(f"Invalid recovery interval {group}")
    for group, goal in data["goals"].items():
        if any(not isinstance(goal[x], int) for x in ("target", "max", "weight")):
            raise ValueError(f"Goals must use integers: {group}")
        if not 0 <= goal["target"] <= goal["max"] or goal["weight"] <= 0:
            raise ValueError(f"Invalid goal {group}")
    for name, mod in data["modules"].items():
        if (not isinstance(mod["duration"], int) or mod["duration"] <= 0
                or any(not isinstance(mod.get(k, 0), int) or mod.get(k, 0) < 0
                       for k in ("before", "after"))):
            raise ValueError(f"Invalid duration {name}")
        if "rest_days" not in data and any(g not in data["recovery_minutes"] for g in mod["recovery_groups"]):
            raise ValueError(f"Unknown recovery group {name}")
        if any(g not in data["goals"] or not isinstance(n, int) or n < 0
               for g, n in mod["contributions"].items()):
            raise ValueError(f"Invalid direct contributions {name}")
    for interval in data["windows"] + data["events"]:
        if dt(interval["start"]) >= dt(interval["end"]):
            raise ValueError("Interval must have positive length")
        if (not isinstance(interval.get("penalty", 0), int)
                or interval.get("penalty", 0) < 0):
            raise ValueError("Preference penalties must be nonnegative integers")
    for h in data.get("history", []):
        if h["status"] not in ("completed", "missed"):
            raise ValueError("History status must be completed or missed")
        s = session(data, h["combo"], h["start"])
        if dt(s["training_end"]) > dt(data["now"]):
            raise ValueError("History must finish by now; ongoing sessions unsupported")
    for s in data.get("locked", []):
        session(data, s["combo"], s["start"])
    if len({key(s) for s in data.get("locked", [])}) != len(data.get("locked", [])):
        raise ValueError("Duplicate locked session")


def load(path, selection=None, previous=None):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if selection is not None or "selected" in data:
        exported = json.loads(Path(selection).read_text(encoding="utf-8-sig")) if selection else None
        if previous and "recommendation_seed" in previous:
            data["recommendation_seed"] = previous["recommendation_seed"]
        data = compile_selection(data, exported)
    check_input(data)
    return data


def required(data):
    """Fixed occurrences and temporary locks refer to the same candidate when keys match."""
    instances = [s for s in data.get("fixed", []) if dt(s["start"]) >= dt(data["now"])]
    return list({key(s): s for s in instances + data.get("locked", [])}.values())


def candidates(data, *, buffered=False, reference=()):
    start, end = bounds(data)
    now = dt(data["now"])
    # Required starts, including off-grid locks, have already passed full validation.
    result = {key(s): session(data, *key(s)) for s in required(data)}
    outbound = data.get("catalog_limits", {}).get("travel_minutes", 0) // 2
    completed = history(data)
    prior = data.get("prior_part_dates", {})
    busy_ends = [dt(e["end"]) for e in data["events"]]
    extra = {dt(s["start"]) for s in reference}
    if buffered:
        extra.update(edge + timedelta(minutes=outbound+delay)
                     for edge in busy_ends for delay in (10, 20))
    busy_ends.extend(dt(s["end"]) for s in completed + list(result.values()))
    for window in data["windows"]:
        first = max(start, now, dt(window["start"]))
        stop = min(end, dt(window["end"]))
        t = first + timedelta(minutes=(-first.minute) % 30)
        starts = {t for t in extra if first <= t < stop}
        while t < stop:
            starts.add(t)
            t += timedelta(minutes=30)
        if "catalog_limits" in data:
            # Also allow immediate departure at the edge of a free interval.
            starts.update(edge + timedelta(minutes=outbound) for edge in [first, *busy_ends]
                          if first <= edge < stop)
        for t in sorted(starts):
            for combo, mod in data["modules"].items():
                if mod.get("fixed"):
                    continue
                s = session(data, combo, t)
                lo, hi = dt(s["occupied_start"]), dt(s["end"])
                fits = (lo >= start and lo >= now and hi <= end
                        and lo.date() == (hi-timedelta(microseconds=1)).date()
                        and mod["duration"] <= data["max_session_minutes"]
                        and ("catalog_limits" in data or minutes(s) <= data["max_session_minutes"])
                        and any(dt(w["start"]) <= lo and hi <= dt(w["end"])
                                for w in data["windows"]))
                if fits and any((t.date()-day).days <= data["rest_days"][p].get(q, 0)
                                for p, day in prior.items() for q in mod["contributions"]):
                    continue
                if (fits and not any(overlap(lo, hi, dt(e["start"]), dt(e["end"]))
                                     for e in data["events"])
                        and not any(conflict(data, s, h) for h in completed)):
                    result[key(s)] = s
    return sorted(result.values(), key=lambda s: (s["start"], s["combo"]))


# Soft scheduling preference, indexed by calendar days before a training date.
RECENT_WEIGHTS = {1: 3, 2: 1}


def recent_load(data, sessions):
    daily = Counter()
    for s in sessions:
        daily[dt(s["start"]).date()] += data["modules"][s["combo"]]["duration"]
    active = set(daily).union(data.get("prior_training_days", []))
    return sum(minutes * weight for day, minutes in daily.items()
               for lag, weight in RECENT_WEIGHTS.items() if day - timedelta(days=lag) in active)


def evaluate(data, selected, reference=None):
    start, end = bounds(data)
    counts = Counter()
    completed = history(data)
    for s in completed + list(selected):
        w = week(data, s["start"])
        if 0 <= w < data["weeks"]:
            for g, amount in data["modules"][s["combo"]]["contributions"].items():
                counts[w, g] += amount
    active = [w for w in range(data["weeks"])
              if start+timedelta(weeks=w+1) > dt(data["now"])]
    gaps = {f"{w}:{g}": max(0, goal["target"]-counts[w, g])
            for w in active for g, goal in data["goals"].items()}
    old = {key(s) for s in (reference or []) if dt(s["start"]) >= dt(data["now"])}
    new = {key(s) for s in selected}
    metrics = dict(D=sum(data["goals"][g]["weight"]*gap
                      for label, gap in gaps.items() for g in [label.split(":", 1)[1]]),
                M=len(old ^ new) if reference is not None else 0,
                P=sum(preference(data, s) for s in selected),
                T=sum(minutes(s) for s in selected),
                training_minutes=sum(data["modules"][s["combo"]]["duration"]
                                     for s in selected),
                gaps=gaps, counts={f"{w}:{g}": n for (w, g), n in counts.items()},
                removed=[list(k) for k in sorted(old-new)] if reference is not None else [],
                added=[list(k) for k in sorted(new-old)] if reference is not None else [])
    if "catalog_limits" in data:
        metrics["B"] = recent_load(data, completed + list(selected))
        pairs = weekly_pairs(data, completed + list(selected), week)
        metrics["Q"] = sum(PAIR_POINTS[pair] for _, pair in pairs) + sum(
            solo_points(data["modules"][s["combo"]]["contributions"])
            for s in completed + list(selected))
        auto = [p for p, g in data["goals"].items() if g["auto"]]
        dates = {(week(data, s["start"]), dt(s["start"]).date()) for s in completed + list(selected)}
        metrics.update(score_days(data, {day for _, day in dates}))
        metrics["U"] = sum(data["weekly_days"] - sum(i == w for i, _ in dates) for w in active)
        metrics["E"] = sum(max(0, g["lower"] - counts[w, p], counts[w, p] - g["upper"])
                           for w in active for p, g in data["goals"].items() if g["auto"])
        metrics["F"] = sum(abs(counts[w, a] - counts[w, b])
                           for w in active for a, b in combinations(auto, 2))
    return metrics
