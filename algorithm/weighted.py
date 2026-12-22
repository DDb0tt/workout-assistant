"""Calibrated coverage and quality objectives for the exercise catalog."""
from collections import Counter, defaultdict
from datetime import timedelta
from itertools import chain
from math import lcm

from .catalog import PAIR_POINTS, solo_points
from .domain import bounds, conflict, dt, history, key, preference, week
from .models import Objective
from .objectives import recent_load_cost
from .rhythm import rhythm_objectives

SCALE = 10000
WEIGHTS = dict(U=1, E_minus=5, E_plus=2.5, H=.25, S0=2, S1=3,
               Q=-1, P=3.7, G=.5, C=2, R=.85, B=.1, M=1)


def parts(data, s):
    return data["modules"][s["combo"]]["contributions"]


def buffer_miss(data, s):
    """Only compare departures in a window directly following an event."""
    departure, end = dt(s["occupied_start"]), dt(s["end"])
    windows = [dt(w["start"]) for w in data["windows"]
               if dt(w["start"]) <= departure and end <= dt(w["end"])]
    if not windows:
        return 0
    previous = max((dt(e["end"]) for e in data["events"]
                    if dt(e["end"]) <= departure), default=None)
    if not previous or previous.date() != departure.date():
        return 0
    if min(windows) > previous + timedelta(minutes=20):
        return 0
    return int(not 600 <= (departure-previous).total_seconds() <= 1200)


def reduce_candidates(data, items, locked, old):
    """Eliminate known conflicts. With one visit/day, only the best time matters."""
    required = {key(s) for s in locked}
    visits, dates, counts = Counter(), defaultdict(set), Counter()
    for s in locked + history(data):
        day = dt(s["start"]).date()
        w = week(data, s["start"])
        visits[day] += 1
        dates[w].add(day)
        counts.update((w, p) for p in parts(data, s))
    kept, best = list(locked), {}
    for s in items:
        day, w = dt(s["start"]).date(), week(data, s["start"])
        if key(s) in required or visits[day] >= data["daily_sessions"]:
            continue
        if day not in dates[w] and len(dates[w]) >= data["weekly_days"]:
            continue
        if any(counts[w, p] >= data["goals"][p]["max"] for p in parts(data, s)):
            continue
        if any(conflict(data, s, fixed) for fixed in locked):
            continue
        if data["daily_sessions"] > 1:
            kept.append(s)
            continue
        # P costs 3.7 per unit; matching a previous start saves at most 2 in M.
        cost = WEIGHTS["P"]*preference(data, s) - 2*WEIGHTS["M"]*(key(s) in old)
        rank = (cost, buffer_miss(data, s), s["start"])
        group = day, s["combo"]
        if group not in best or rank < best[group][0]:
            best[group] = rank, s
    kept.extend(s for _, s in best.values())
    return sorted(kept, key=lambda s: (s["start"], s["combo"]))


def lookup(model, index, values, name):
    if isinstance(index, int):
        return values[index]
    if min(values) == max(values):
        return values[0]
    cost = model.new_int_var(min(values), max(values), name)
    model.add_element(index, values, cost)
    return cost


def urgency(data, problem, part, goal, missing):
    """Accumulate end-of-day cost between possible visits. Index 0 means no new hit."""
    model = problem.model
    now = dt(data["now"]).date()
    end = bounds(data)[1].date()
    prior = data["prior_part_dates"].get(part)
    choices = defaultdict(list)
    for s in problem.done:
        if part in parts(data, s):
            day = dt(s["start"]).date()
            if day < now:
                prior = max(day, prior or day)
            else:
                choices[day].append(1)
    for s, take in zip(problem.items, problem.x):
        if part in parts(data, s):
            choices[dt(s["start"]).date()].append(take)

    freq = data["frequency"]
    rate = goal["target"]
    if goal["auto"] and freq["minimum_sessions"] and part not in freq["uncoverable"]:
        rate = min(goal["max"], max(1, freq["weekly_capacity"]/freq["minimum_sessions"]))
    rate = min(7, rate)

    def overdue(day, last):
        age = (day-last).days if last else (day-now).days + 1
        return max(0, age*rate/7 - 1)

    last, dates = 0, [prior]
    exposure, missed_cost = [], []
    boundaries = sorted({now, *choices, end})
    for day, stop in zip(boundaries, boundaries[1:]):
        if day in choices:
            dates.append(day)
            current = model.new_int_var(0, len(dates)-1, f"last_{part}_{day}")
            hit = model.new_bool_var(f"hit_{part}_{day}")
            model.add(hit == sum(choices[day]))
            model.add(current == len(dates)-1).only_enforce_if(hit)
            model.add(current == last).only_enforce_if(~hit)
            last = current
            # If the week is missed entirely, assess urgency at its last opportunity.
            w = week(data, day.isoformat())
            if stop == end or week(data, stop.isoformat()) != w:
                values = [round(SCALE*min(2, overdue(day, d))) if d else 0 for d in dates]
                charge = lookup(model, last, values, f"late_{part}_{w}")
                cost = model.new_int_var(0, 2*SCALE, f"miss_{part}_{w}")
                model.add(cost == charge).only_enforce_if(missing[w])
                model.add(cost == 0).only_enforce_if(~missing[w])
                missed_cost.append(goal["weight"]*cost)
        # Group days with no decision so the table size depends on opportunities.
        values = [sum(round(SCALE*min(365, overdue(day+timedelta(days=i), d))**2)
                      for i in range((stop-day).days)) for d in dates]
        exposure.append(lookup(model, last, values, f"age_{part}_{day}"))
    return sum(exposure), sum(missed_cost), prior is None


def frequency_terms(data, problem, weeks):
    model = problem.model
    gaps, below, excess, exposure, surcharge, unknown = [], [], [], [], [], []
    for p, goal in data["goals"].items():
        target = goal["target"]
        if not target:
            continue
        missing = {}
        for w in weeks:
            count = problem.counts[w, p]
            # Same part cannot occur twice on a calendar day.
            n = model.new_int_var(0, 7, f"count_{w}_{p}")
            model.add(n == count)
            missing[w] = model.new_bool_var(f"missing_{w}_{p}")
            model.add(n == 0).only_enforce_if(missing[w])
            model.add(n >= 1).only_enforce_if(~missing[w])
            gap = model.new_int_var(0, target, f"gap_{w}_{p}")
            model.add_max_equality(gap, [0, target-n])
            gaps.append(goal["weight"]*gap)
            lower, upper = goal.get("lower", target), goal.get("upper", target)
            below.append(lookup(model, n, [max(0, lower-max(target, j)) for j in range(8)],
                                f"below_{w}_{p}"))
            excess.append(lookup(model, n, [max(0, j-upper)**2 for j in range(8)],
                                 f"above_{w}_{p}"))
        age, late, no_prior = urgency(data, problem, p, goal, missing)
        exposure.append(age)
        surcharge.append(late)
        if no_prior:
            unknown.append(p)
    return (SCALE*sum(gaps) + sum(surcharge), unknown,
            dict(E_minus=sum(below), E_plus=sum(excess), H=sum(exposure)))


def pairing_terms(data, problem, locked):
    model = problem.model
    forced = {key(s) for s in locked}
    choices, opportunities, solos = defaultdict(list), set(), []
    completed = ((s, 1) for s in problem.done)
    for s, flag in chain(completed, zip(problem.items, problem.x)):
        combo = parts(data, s)
        day = dt(s["start"]).date()
        for pair in PAIR_POINTS:
            if pair.issubset(combo):
                choices[week(data, s["start"]), pair].append(flag)
        if isinstance(flag, int) or key(s) in forced:
            continue
        if len(combo) > 1:
            opportunities.update((day, p) for p in combo)
        elif solo_points(combo):
            solos.append((flag, (day, next(iter(combo)))))
    rewards = []
    for i, ((_, pair), flags) in enumerate(choices.items()):
        score = PAIR_POINTS[pair]
        count = sum(flags)
        first = model.new_bool_var(f"pair_{i}")
        model.add_min_equality(first, [1, count])
        rewards.append(score * first)
        if score == 3:
            capped = model.new_int_var(0, 2, f"repeat_{i}")
            model.add_min_equality(capped, [2, count])
            rewards.append(capped - first)
    return dict(Q=sum(rewards), S0=sum(v for v, _ in solos),
                S1=sum(v for v, option in solos if option in opportunities))


def build_weighted(data, problem, locked, old):
    k = data["weekly_days"]
    origin, _ = bounds(data)
    weeks = [w for w in problem.days if origin+timedelta(weeks=w+1) > dt(data["now"])]
    coverage, unknown, terms = frequency_terms(data, problem, weeks)
    terms.update(pairing_terms(data, problem, locked))
    terms.update({o.name: o.expression for o in rhythm_objectives(data, problem, cross_week=True)})
    terms["B"] = recent_load_cost(data, problem)
    terms["U"] = sum(k-sum(problem.days[w].values()) for w in weeks)
    terms["P"] = sum(preference(data, s)*v for s, v in zip(problem.items, problem.x))
    terms["M"] = 0 if old is None else len(old) + sum(
        -v if key(s) in old else v for s, v in zip(problem.items, problem.x))

    # Integer scaling retains the small differences between two near-tied schedules.
    divisor = dict(H=SCALE, G=max(1, k*k), B=10)
    unit = lcm(4*SCALE, 2*divisor["G"])
    factors = {name: round(unit * weight / divisor.get(name, 1))
               for name, weight in WEIGHTS.items()}
    quality = sum(terms[name]*factor for name, factor in factors.items())
    total_days = sum(sum(days.values()) for days in problem.days.values())
    visits = sum(problem.x) + len(problem.done) - total_days if data["daily_sessions"] > 1 else 0
    buffer = sum(buffer_miss(data, s)*v for s, v in zip(problem.items, problem.x))
    # At most one occurrence per part/day. Neither tie-break can outweigh one unit.
    base = 1 + min(len(problem.items)+len(problem.done),
                   k*data["weeks"]*min(len(data["goals"]), data["daily_sessions"]))
    tie_scale = base**2 if data["daily_sessions"] > 1 else base
    combined = quality*tie_scale + visits*base + buffer

    def explain(engine):
        raw = {n: int(engine.value(t)) for n, t in terms.items()}
        return dict(coverage=engine.value(coverage)/SCALE, quality=engine.value(quality)/unit,
                    components={n: raw[n]*f/unit for n, f in factors.items()},
                    metrics={n: raw[n] for n in ("S0", "S1", "Q", "C", "E_minus", "E_plus")}
                            | {"H": raw["H"]/SCALE},
                    extra_visits=engine.value(visits), buffer_misses=engine.value(buffer),
                    unknown_history=unknown)

    return [Objective("coverage", coverage), Objective("quality", combined)], explain
