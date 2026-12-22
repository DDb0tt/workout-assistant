"""Greedy baseline and legacy or two-stage CP-SAT with a shared search budget."""
from time import perf_counter

from ortools.sat.python import cp_model

from .constraints import build_constraints
from .domain import candidates, check_input, dt, evaluate, key, required, session
from .objectives import build_objectives
from .validate import validate
from .weighted import build_weighted, reduce_candidates

DEFAULT_STRATEGY = "weighted"


def solve(data, method="cp", reference=None, limit=10.0, seed=0, *, strategy=None):
    if strategy is None:
        strategy = DEFAULT_STRATEGY if "catalog_limits" in data and method != "greedy" else "legacy"
    if strategy not in ("weighted", "legacy"):
        raise ValueError("Unknown scheduling strategy")
    weighted = strategy == "weighted"
    if weighted and ("catalog_limits" not in data or method == "greedy"):
        raise ValueError("Weighted planning requires catalog CP-SAT input")
    if method not in ("greedy", "cp", "stable"):
        raise ValueError("Unknown scheduling method")
    if limit <= 0:
        raise ValueError("Time limit must be positive")
    check_input(data)
    started = perf_counter()
    locked = [session(data, s["combo"], s["start"]) for s in required(data)]
    issues = validate(data, locked)
    if issues:
        return dict(method=method, status="INPUT_CONFLICT", sessions=[],
                    validation=issues, metrics=None, elapsed=perf_counter()-started)
    old = None
    if weighted:
        previous = [s for s in reference or [] if dt(s["start"]) >= dt(data["now"])]
        if reference is not None:
            old = {key(s) for s in previous}
        items = candidates(data, buffered=True, reference=previous)
        items = reduce_candidates(data, items, locked, old or set())
    else:
        items = candidates(data)
    lookup = {key(s): i for i, s in enumerate(items)}
    if any(key(s) not in lookup for s in locked):
        return dict(method=method, status="INPUT_CONFLICT", sessions=[],
                    validation=["Locked session is not an admissible candidate"],
                    metrics=None, elapsed=perf_counter()-started)
    candidate_time = perf_counter()-started
    if method == "greedy":
        selected = list(locked)
        while True:
            def score(sessions):
                m = evaluate(data, sessions)
                return tuple(m.get(k, 0) for k in ("D", "U", "E", "F"))
            base = score(selected)
            options = []
            for s in items:
                if key(s) in {key(x) for x in selected}:
                    continue
                cost = score(selected+[s])
                if cost < base and not validate(data, selected+[s]):
                    options.append((cost, s["start"], s["combo"], s))
            if not options:
                break
            selected.append(min(options, key=lambda x: x[:3])[3])
        return finish(data, selected, method, reference, "FEASIBLE", started,
                      candidate_count=len(items), candidate_seconds=candidate_time,
                      seed=None, layers=[])
    problem = build_constraints(data, items, locked, lookup)
    scoring = {}
    if weighted:
        objectives, explain = build_weighted(data, problem, locked, old)
    else:
        objectives = build_objectives(data, problem, method, reference)
    model, x = problem.model, problem.x
    build_seconds = perf_counter()-started-candidate_time
    search_start = perf_counter()
    deadline = search_start+limit
    layers, selected = [], None
    for objective in objectives:
        name, expression = objective.name, objective.expression
        remaining = deadline-perf_counter()
        if remaining <= 0:
            break
        if objective.maximize:
            model.maximize(expression)
        else:
            model.minimize(expression)
        engine = cp_model.CpSolver()
        engine.parameters.max_time_in_seconds = remaining
        engine.parameters.num_search_workers = 1
        # Multi-week day paths benefit from stronger linear relaxations.
        if "catalog_limits" in data and (len(data["goals"]) >= 6 or data["weeks"] >= 3):
            engine.parameters.linearization_level = 2
        engine.parameters.random_seed = seed
        stage = engine.solve(model)
        record = dict(objective=name, status=engine.status_name(stage),
                      wall_seconds=engine.wall_time)
        if stage not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            layers.append(record)
            if selected is None:
                return dict(method=method, status=engine.status_name(stage), sessions=[],
                            validation=[], metrics=None, layers=layers, seed=seed,
                            candidate_count=len(items), elapsed=perf_counter()-started)
            break
        selected = [s for i, s in enumerate(items) if engine.value(x[i])]
        value = int(engine.value(expression))
        record.update(value=value, bound=engine.best_objective_bound)
        layers.append(record)
        if weighted:
            scoring = {"strategy": strategy, "scoring": explain(engine)}
            if name == "quality" or (stage != cp_model.OPTIMAL and value > 0):
                break
        model.add(expression == value)
        model.clear_hints()
        for variable in x:
            model.add_hint(variable, engine.value(variable))
    if selected is None:
        return dict(method=method, status="UNKNOWN", sessions=[], metrics=None,
                    validation=[], elapsed=perf_counter()-started, layers=layers)
    optimal = len(layers) == len(objectives) and all(r["status"] == "OPTIMAL" for r in layers)
    return finish(data, selected, method, reference, "OPTIMAL" if optimal else "FEASIBLE",
                  started, layers=layers, seed=seed, candidate_count=len(items),
                  candidate_seconds=candidate_time, build_seconds=build_seconds,
                  search_seconds=perf_counter()-search_start, **scoring)


def finish(data, selected, method, reference, status, started, **extra):
    selected = sorted(selected, key=lambda s: (s["start"], s["combo"]))
    issues = validate(data, selected)
    if issues:
        raise AssertionError(f"Invalid solver output: {issues}")
    metrics = evaluate(data, selected, reference)
    if "scoring" in extra:
        metrics.update(extra["scoring"].pop("metrics"))
    return dict(method=method, status=status, sessions=selected,
                metrics=metrics, validation=issues,
                elapsed=perf_counter()-started, **extra)
