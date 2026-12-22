"""Lexicographic priorities. Total time is a statistic only."""
from datetime import timedelta
from itertools import combinations

from .catalog import PAIR_POINTS, solo_points, weekly_pairs
from .domain import RECENT_WEIGHTS, bounds, dt, key, preference, week
from .models import Objective, ScheduleModel
from .rhythm import rhythm_objectives


def recent_load_cost(data, problem: ScheduleModel):
    """Charge today's minutes when a recent calendar day was active, even across weeks."""
    model = problem.model
    active = {day: flag for days in problem.days.values() for day, flag in days.items()}
    totals = {day: 0 for day in active}
    for session in problem.done:
        day = dt(session["start"]).date()
        if day in totals:
            totals[day] += data["modules"][session["combo"]]["duration"]
    for session, take in zip(problem.items, problem.x):
        day = dt(session["start"]).date()
        totals[day] += data["modules"][session["combo"]]["duration"] * take

    # Sessions cannot overlap or cross midnight, so each day has at most 1440 minutes.
    costs = []
    for day, total in totals.items():
        for lag, weight in RECENT_WEIGHTS.items():
            earlier = day - timedelta(days=lag)
            if earlier in data["prior_training_days"]:
                costs.append(weight * total)
                continue
            previous = active.get(earlier)
            if previous is None:
                continue
            charged = model.new_int_var(0, 1440, f"recent_{day}_{lag}")
            model.add(charged == total).only_enforce_if(previous)
            model.add(charged == 0).only_enforce_if(~previous)
            costs.append(weight * charged)
    return sum(costs)


def build_objectives(data, problem: ScheduleModel, method, reference) -> list[Objective]:
    model, items, x, done = problem.model, problem.items, problem.x, problem.done
    gaps = []
    deficits = {}
    origin, _ = bounds(data)
    for w in range(data["weeks"]):
        if origin+timedelta(weeks=w+1) <= dt(data["now"]):
            continue
        for g, goal in data["goals"].items():
            count = problem.counts[w, g]
            gap = model.new_int_var(0, goal["target"], f"gap_{w}_{g}")
            model.add_max_equality(gap, [0, goal["target"]-count])
            deficits[w, g] = gap
            gaps.append(goal["weight"]*gap)
    objectives = [Objective("D", sum(gaps))]
    if "catalog_limits" in data:
        capacity = data["frequency"]["weekly_capacity"]
        auto = [p for p, g in data["goals"].items() if g["auto"]]
        day_gaps, deviations, differences = [], [], []
        for w in range(data["weeks"]):
            if origin + timedelta(weeks=w+1) <= dt(data["now"]):
                continue
            day_gaps.append(data["weekly_days"] - sum(problem.days[w].values()))
            for p in auto:
                rule, n = data["goals"][p], problem.counts[w, p]
                error = model.new_int_var(0, max(1, capacity), f"band_{w}_{p}")
                model.add_max_equality(error, [0, rule["lower"]-n, n-rule["upper"]])
                deviations.append(error)
            # Pairwise differences equal the number of part pairs separated
            # by each frequency threshold, summed over all thresholds.
            if capacity * 2 <= len(auto):
                for k in range(1, capacity+1):
                    hits = []
                    for p in auto:
                        if k == 1:
                            hits.append(1 - deficits[w, p])
                        else:
                            hit = model.new_bool_var(f"hit_{w}_{k}_{p}")
                            model.add(problem.counts[w, p] >= k).only_enforce_if(hit)
                            model.add(problem.counts[w, p] < k).only_enforce_if(~hit)
                            hits.append(hit)
                    n = model.new_int_var(0, len(auto), f"hits_{w}_{k}")
                    model.add(n == sum(hits))
                    value = model.new_int_var(0, len(auto)**2//4, f"balance_{w}_{k}")
                    model.add_element(n, [i*(len(auto)-i) for i in range(len(auto)+1)], value)
                    differences.append(value)
                continue
            for a, b in combinations(auto, 2):
                delta = model.new_int_var(0, capacity, f"balance_{w}_{a}_{b}")
                model.add_abs_equality(delta, problem.counts[w, a] - problem.counts[w, b])
                differences.append(delta)
        objectives.extend([Objective("U", sum(day_gaps)), Objective("E", sum(deviations)),
                           Objective("F", sum(differences))])
    objectives.append(Objective("P", sum(preference(data, s)*x[i] for i, s in enumerate(items))))
    if method == "stable" and reference is not None:
        old = {key(s) for s in reference if dt(s["start"]) >= dt(data["now"])}
        # Start by counting all old sessions as removed, including infeasible ones.
        # Reusing an old slot cancels its removal. A new slot costs one change.
        expression = len(old) + sum(-x[i] if key(s) in old else x[i]
                                    for i, s in enumerate(items))
        objectives.append(Objective("M", expression))
    if "catalog_limits" in data:
        objectives.extend(rhythm_objectives(data, problem))
        past_pairs = weekly_pairs(data, done, week)
        rewards = [solo_points(data["modules"][s["combo"]]["contributions"]) for s in done]
        rewards.extend(solo_points(data["modules"][s["combo"]]["contributions"]) * x[i]
                       for i, s in enumerate(items))
        for w in range(data["weeks"]):
            options = [(x[i], data["modules"][s["combo"]]["contributions"])
                       for i, s in enumerate(items) if week(data, s["start"]) == w]
            for j, (pair, score) in enumerate(PAIR_POINTS.items()):
                if (w, pair) in past_pairs:
                    rewards.append(score)
                    continue
                matches = [v for v, parts in options if pair.issubset(parts)]
                if matches:
                    hit = model.new_bool_var(f"pair_{w}_{j}")
                    model.add_max_equality(hit, matches)
                    rewards.append(score * hit)
        objectives.append(Objective("Q", sum(rewards), maximize=True))
        objectives.append(Objective("B", recent_load_cost(data, problem)))
    return objectives
