"""Calendar-day spacing, within-week adjacency and recurring weekdays."""
from datetime import date, timedelta
from itertools import combinations, pairwise

from .models import Objective


def prior_days(raw):
    """Only confirmed days before the horizon may seed spacing and recent load."""
    values = raw.get("prior_training_days", [])
    try:
        days = {date.fromisoformat(v) for v in values}
        if not isinstance(values, list) or any(d.isoformat() not in values for d in days):
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError("历史训练日期应为 YYYY-MM-DD") from exc
    if any(d.isoformat() >= raw["start"][:10] for d in days):
        raise ValueError("历史训练日期必须早于规划首周")
    return sorted(days)[-2:]


def cyclic(data):
    # A complete horizon with no earlier observations can repeat as one cycle.
    return not data["prior_training_days"] and data["now"][:10] == data["start"][:10]


def score_days(data, days):
    """Recount from the final distinct dates independently of the CP variables."""
    ordered = sorted(days)
    k = data["weekly_days"]
    previous = data["prior_training_days"]
    intervals = [(b-a).days for a, b in pairwise(ordered)]
    if ordered:
        if previous:
            intervals.append((ordered[0]-previous[-1]).days)
        if cyclic(data):
            intervals.append(7*data["weeks"] - (ordered[-1]-ordered[0]).days)
        else:
            last_monday = date.fromisoformat(data["start"][:10]) + timedelta(weeks=data["weeks"]-1)
            final = [d for d in ordered if d >= last_monday]
            if final:
                intervals.append(7 - (final[-1]-final[0]).days)
    weeks = [set() for _ in range(data["weeks"])]
    origin = date.fromisoformat(data["start"][:10])
    for d in ordered:
        weeks[(d-origin).days//7].add(d.weekday())
    return dict(G=sum((k*gap-7)**2 for gap in intervals) if k else 0,
                C=sum(day+1 in week for week in weeks for day in week),
                R=sum(len(a ^ b) for a, b in pairwise(weeks)))


def spacing_cost(data, model, active):
    """One forward path through the selected dates. Its arcs are consecutive gaps."""
    k, n = data["weekly_days"], 7*data["weeks"]
    if not k or not active:
        return 0
    first = {i: model.new_bool_var(f"first_{i}") for i in active}
    last = {i: model.new_bool_var(f"last_{i}") for i in active}
    incoming = {i: [first[i]] for i in active}
    outgoing = {i: [last[i]] for i in active}
    cost = []
    for i, j in combinations(sorted(active), 2):
        edge = model.new_bool_var(f"gap_{i}_{j}")
        outgoing[i].append(edge)
        incoming[j].append(edge)
        cost.append((k*(j-i)-7)**2 * edge)
    # Acyclic edges and at most one source imply exactly one path if any day is active.
    model.add_at_most_one(first.values())
    for i, y in active.items():
        model.add(sum(incoming[i]) == y)
        model.add(sum(outgoing[i]) == y)

    if data["prior_training_days"]:
        distance = (date.fromisoformat(data["start"][:10])-data["prior_training_days"][-1]).days
        cost.extend((k*(distance+i)-7)**2 * flag for i, flag in first.items())

    # A forecast closes the last interval without creating another session.
    if cyclic(data):
        gap = sum((n+i)*first[i] - i*last[i] for i in active)
        size = n
    else:
        final = {i % 7: y for i, y in active.items() if i >= n-7}
        if not final:
            return sum(cost)
        # If the final week is empty both earliest and latest are 0.
        earliest = model.new_int_var(0, 7, "final_first")
        model.add_min_equality(earliest, [i+1+7*(1-y) for i, y in final.items()]
                               + [7*sum(last[i] for i in active if i >= n-7)])
        gap = earliest + sum((6-i%7)*last[i] for i in active if i >= n-7)
        size = 7
    index = model.new_int_var(0, size, "closing_gap")
    model.add(index == gap)
    values = [0] + [(k*d-7)**2 for d in range(1, size+1)]
    closing = model.new_int_var(0, max(values), "closing_cost")
    model.add_element(index, values, closing)
    return sum(cost) + closing


def rhythm_objectives(data, problem, *, cross_week=False):
    model = problem.model
    origin = date.fromisoformat(data["start"][:10])
    active = {(day-origin).days: flag for week in problem.days.values()
              for day, flag in week.items()}
    adjacent, changed = [], []
    if cross_week and origin - timedelta(days=1) in data["prior_training_days"]:
        adjacent.append(active.get(0, 0))
    for i in range(7*data["weeks"]):
        if (cross_week or i % 7) and i in active and i-1 in active:
            both = model.new_bool_var(f"consecutive_{i}")
            model.add_min_equality(both, [active[i-1], active[i]])
            adjacent.append(both)
        if i >= 7 and (i in active or i-7 in active):
            delta = model.new_bool_var(f"weekday_change_{i}")
            model.add_abs_equality(delta, active.get(i, 0)-active.get(i-7, 0))
            changed.append(delta)
    return [Objective("G", spacing_cost(data, model, active)),
            Objective("C", sum(adjacent)), Objective("R", sum(changed))]
