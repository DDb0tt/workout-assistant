"""Independent output checks against raw input, without the candidate/conflict helpers."""
from collections import Counter
from datetime import timedelta
from itertools import combinations
from .domain import bounds, dt, key, required, session
from .catalog import PAIR_POINTS


def validate(data, selected):
    errors = []
    origin, horizon = bounds(data)
    now = dt(data["now"])
    seen = set()
    for s in selected:
        try:
            expected = session(data, s["combo"], s["start"])
        except (KeyError, ValueError):
            errors.append("Unknown module or invalid timestamp")
            continue
        if s != expected:
            errors.append(f"Derived times inconsistent: {key(s)}")
        if key(s) in seen:
            errors.append(f"Duplicate session: {key(s)}")
        seen.add(key(s))
        t, lo, hi = dt(s["start"]), dt(s["occupied_start"]), dt(s["end"])
        fixed = data["modules"][s["combo"]].get("fixed", False)
        if fixed and key(s) not in {key(r) for r in data["fixed"]}:
            errors.append(f"Invalid fixed instance: {key(s)}")
        if ("catalog_limits" not in data and not fixed and t.minute % 30) or t.second or not (origin <= lo and now <= lo and hi <= horizon):
            errors.append(f"Invalid start or horizon: {key(s)}")
        if lo.date() != (hi-timedelta(microseconds=1)).date():
            errors.append("Overnight sessions unsupported")
        duration = (hi-lo).total_seconds()/60
        if "catalog_limits" in data:
            duration = (dt(s["training_end"])-t).total_seconds()/60
        if duration > data["max_session_minutes"]:
            errors.append(f"Single-session budget exceeded: {key(s)}")
        if not any(dt(w["start"]) <= lo and hi <= dt(w["end"]) for w in data["windows"]):
            errors.append(f"Outside allowed window: {key(s)}")
        if any(lo < dt(e["end"]) and dt(e["start"]) < hi for e in data["events"]):
            errors.append(f"Busy event overlap: {key(s)}")
    for s in required(data):
        if key(s) not in seen:
            errors.append(f"Missing locked session: {key(s)}")
    # Reconstruct history directly. Missed sessions contribute nothing.
    all_s = [session(data, h["combo"], h["start"]) for h in data.get("history", [])
             if h["status"] == "completed"] + list(selected)
    days, counts = Counter(), Counter()
    for s in all_s:
        if "catalog_limits" in data:
            mod = data["modules"][s["combo"]]
            limits = data["catalog_limits"]
            for old, previous_day in data["prior_part_dates"].items():
                for part in mod["contributions"]:
                    if (dt(s["start"]).date()-previous_day).days <= data["rest_days"][old].get(part, 0):
                        errors.append(f"{old} 与 {part} 间隔不足，上一场为 {previous_day}，本次为 {s['start'][:10]}")
            parts = {a["part"] for a in mod["exercises"]}
            included = {a["name"] for a in mod["exercises"]}
            if (len(included) != len(mod["exercises"])
                    or any(a["part"] != data["exercise_parts"].get(a["name"])
                           for a in mod["exercises"])):
                errors.append(f"Invalid exercise selection: {s['combo']}")
            if mod["contributions"] != dict.fromkeys(parts, 1) or len(parts) > limits["max_parts"]:
                errors.append(f"Invalid catalog module: {key(s)}")
            if not mod["fixed"]:
                expected = {a for a in data["selection"]["selected"] if data["exercise_parts"][a] in parts}
                if included != expected:
                    errors.append(f"Incomplete memo: {s['combo']}")
                if mod["duration"] != limits["warmup_minutes"] + sum(limits["part_minutes"][p] for p in parts):
                    errors.append(f"Invalid duration: {s['combo']}")
                for pair in combinations(sorted(parts), 2):
                    default = bool({"腹", "有氧"}.intersection(pair)) or frozenset(pair) in PAIR_POINTS
                    if not data.get("pairs", {}).get("|".join(pair), default):
                        errors.append(f"Forbidden pair: {pair}")
        w = (dt(s["start"]).date()-origin.date()).days//7
        days[dt(s["start"]).date()] += 1
        if 0 <= w < data["weeks"]:
            for g, amount in data["modules"][s["combo"]]["contributions"].items():
                counts[w, g] += amount
    if any(n > data.get("daily_sessions", 1) for n in days.values()):
        errors.append("Daily session limit exceeded")
    for w in range(data["weeks"]):
        used = sum(1 for d in days if (d-origin.date()).days//7 == w)
        if used > data["weekly_days"]:
            errors.append(f"Week {w}: training day limit exceeded")
        for g, goal in data["goals"].items():
            if counts[w, g] > goal["max"]:
                errors.append(f"Week {w}: frequency cap exceeded for {g}")
    for a, b in combinations(all_s, 2):
        first, second = sorted((a, b), key=lambda s: s["start"])
        if dt(first["occupied_start"]) < dt(second["end"]) and dt(second["occupied_start"]) < dt(first["end"]):
            errors.append(f"Training intervals overlap: {key(first)}, {key(second)}")
        if "rest_days" in data:
            delta = (dt(second["start"]).date()-dt(first["start"]).date()).days
            for p in data["modules"][first["combo"]]["contributions"]:
                for q in data["modules"][second["combo"]]["contributions"]:
                    required_days = data["rest_days"][p].get(q, 0)
                    if (delta == 0 and p == q) or (0 < delta <= required_days):
                        errors.append(f"{p} 与 {q} 间隔不足，{first['start'][:10]}、{second['start'][:10]}")
            continue
        common = (set(data["modules"][first["combo"]]["recovery_groups"]) &
                  set(data["modules"][second["combo"]]["recovery_groups"]))
        interval = (dt(second["start"])-dt(first["training_end"])).total_seconds()/60
        intervals = data["modules"][first["combo"]].get("recovery_after_minutes", data["recovery_minutes"])
        for g in common:
            if interval < intervals[g]:
                errors.append(f"Recovery interval violated for {g}: {key(first)}, {key(second)}")
    return sorted(set(errors))
