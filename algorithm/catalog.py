"""Compile selected exercises and editable scheduling estimates into fixed modules."""
from datetime import date, datetime, timedelta
from unicodedata import normalize
from itertools import combinations
from .frequency import frequency_reference
from .rhythm import prior_days
import json
from pathlib import Path
from random import Random
from secrets import randbits

HERE = Path(__file__).resolve().parent / "data"
CATALOG = HERE / "catalog.json"
BICEPS, TRICEPS = "臂（二头）", "臂（三头）"
PRIMARY_GROUP = {
    "臀腿": "lower_body", "胸": "chest", "背": "back", "肩": "shoulders",
    "腹": "core", BICEPS: "biceps", TRICEPS: "triceps", "有氧": "cardio",
}
PAIR_POINTS = {
    frozenset(pair): score
    for score, pairs in [
        (3, [("胸", TRICEPS), ("背", BICEPS)]),
        (1, [("胸", "肩"), ("肩", TRICEPS), ("肩", BICEPS), (BICEPS, TRICEPS)]),
    ]
    for pair in pairs
}


def solo_points(parts):
    return -2 if len(parts) == 1 and next(iter(parts)) in {"肩", "腹", BICEPS, TRICEPS} else 0


def allowed(parts, overrides=None):
    for pair in combinations(parts, 2):
        default = "腹" in pair or "有氧" in pair or frozenset(pair) in PAIR_POINTS
        if not (overrides or {}).get("|".join(sorted(pair)), default):
            return False
    return True


def weekly_pairs(data, sessions, week_of):
    """Count each positively scored unordered pair once per calendar week."""
    found = set()
    for s in sessions:
        w = week_of(data, s["start"])
        if 0 <= w < data["weeks"]:
            parts = data["modules"][s["combo"]]["contributions"]
            found.update((w, pair) for pair in PAIR_POINTS if pair.issubset(parts))
    return found


def integer(value, label, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} 需要使用不小于 {minimum} 的整数")
    return value


def estimate(value, name):
    """Round positive estimates to the nearest ten minutes, with a one-block minimum."""
    return max(10, (integer(value, name, 1) + 5) // 10 * 10)


def rest_matrix(defaults, settings):
    """Rows are earlier parts, columns are later parts. Only the diagonal forbids repeats on the same day."""
    def merged(field):
        values = settings.get(field, {})
        if not isinstance(values, dict) or values.keys() - defaults[field].keys():
            raise ValueError(f"请检查 {field} 的部位名称")
        return {k: integer(v, k) for k, v in (defaults[field] | values).items()}

    matrix = {p: {p: days} for p, days in merged("recovery_days").items()}
    for pair, days in merged("linked_days").items():
        a, b = pair.split("|")
        matrix[a][b] = days
    return matrix


def catalog_items(catalog, custom):
    def canonical(name):
        return "".join(normalize("NFKC", name).lower().split())

    items = {x["name"]: x for x in catalog["items"]}
    reserved = {canonical(n) for x in items.values() for n in [x["name"], x["english"], *x["aliases"]]}
    if not isinstance(custom, list):
        raise ValueError("自定义动作须为列表")
    for entry in custom:
        if not isinstance(entry, dict) or entry.get("part") not in catalog["body_part_options"]:
            raise ValueError("请为自定义动作选择有效部位")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            raise ValueError("请填写动作名称并去掉首尾空格")
        if canonical(name) in reserved:
            raise ValueError(f"动作名称已存在：{name}")
        reserved.add(canonical(name))
        items[name] = dict(name=name, primary_body_part=entry["part"])
    return items


def previous_dates(raw):
    days = {}
    for part, value in raw.get("prior_part_dates", {}).items():
        if part not in PRIMARY_GROUP or not isinstance(value, str):
            raise ValueError("请检查历史部位与日期")
        day = date.fromisoformat(value)
        if day.isoformat() != value or value >= raw["start"][:10]:
            raise ValueError("部位训练日期必须早于规划首周")
        days[part] = day
    return days


def recommend(groups, parts, items, seed):
    """Draw without replacement per primary part after solving."""
    rules = json.loads((HERE / "recommendations.json").read_text(encoding="utf-8"))
    offers = {}
    for part in parts:
        selected = groups.get(part, [])
        if len(selected) == 1:
            preferred = rules["same"].get(selected[0], [])
        elif not selected and part in rules["opposite"] and groups.keys() & rules["opposite"].keys():
            preferred = rules["opposite"][part]
        else:
            continue
        pool = [name for name, item in items.items()
                if item["primary_body_part"] == part and name not in selected]
        count = min(len(preferred) or 1, len(pool))
        rng = Random(f"{seed}:{part}")
        offers[part] = []
        for _ in range(count):
            weights = [rules["preferred_weight"] if a in preferred else 1 for a in pool]
            name = rng.choices(pool, weights=weights)[0]
            offers[part].append(name)
            pool.remove(name)
    return offers


def group_names(names, items):
    if not isinstance(names, list) or any(not isinstance(n, str) or n not in items for n in names):
        raise ValueError("请使用目录中的动作名称列表")
    groups = {}
    for name in dict.fromkeys(names):
        groups.setdefault(items[name]["primary_body_part"], []).append(name)
    return groups


def post_plan_offers(selection, exercise_parts=None):
    if exercise_parts is None:
        exercise_parts = {x["name"]: x["primary_body_part"]
                          for x in json.loads(CATALOG.read_text(encoding="utf-8"))["items"]}
    items = {name: {"primary_body_part": part} for name, part in exercise_parts.items()}
    return recommend(group_names(selection["selected"], items), PRIMARY_GROUP, items,
                     selection["recommendation_seed"])


def module(parts, names, items, duration, fixed=False):
    return dict(label="＋".join(parts), duration=duration, fixed=fixed,
                contributions=dict.fromkeys(parts, 1),
                exercises=[dict(name=a, part=items[a]["primary_body_part"]) for a in names])


def fixed_sessions(raw, items, modules):
    """Expand weekly rules only at their explicit start times."""
    instances = []
    origin = datetime.fromisoformat(raw["start"])
    for rule in raw.get("fixed", []):
        day = integer(rule["weekday"], "weekday", 1)
        if day > 7:
            raise ValueError("固定训练星期应为 1 至 7")
        start, end = [datetime.strptime(rule[k], "%H:%M") for k in ("start", "end")]
        if end <= start:
            raise ValueError("固定训练须在同一天内结束")
        groups = group_names(rule["exercises"], items)
        if not groups:
            raise ValueError("请为固定训练选择动作")
        names = list(dict.fromkeys(rule["exercises"]))
        duration = (end - start).seconds // 60
        combo = f"固定{day}@{start:%H:%M}｜" + "＋".join(groups)
        if combo in modules:
            raise ValueError("固定训练时间重复")
        modules[combo] = module(groups, names, items, duration, fixed=True)
        for w in range(raw.get("weeks", 1)):
            t = origin + timedelta(weeks=w, days=day-1, hours=start.hour, minutes=start.minute)
            instances.append(dict(combo=combo, start=t.isoformat(timespec="minutes")))
    return instances


def compile_selection(raw, exported=None):
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    items = catalog_items(catalog, raw.get("custom_exercises", []))
    defaults = json.loads((HERE / "defaults.json").read_text(encoding="utf-8"))
    settings = raw.get("settings", {})
    unknown = set(settings) - set(defaults) - {"goals", "pairs"}
    if unknown:
        raise ValueError(f"未知设置 {sorted(unknown)}")
    pairs = settings.get("pairs", {})
    keys = {"|".join(sorted(pair)) for pair in combinations(PRIMARY_GROUP, 2)}
    if not isinstance(pairs, dict) or any(k not in keys or type(v) is not bool for k, v in pairs.items()):
        raise ValueError("请检查部位搭配，部位名称须排序并用 | 分隔")
    cfg = defaults | settings
    for key in ("max_parts", "daily_sessions", "max_session_minutes"):
        integer(cfg[key], key, 1)
    if integer(cfg["weekly_days"], "weekly_days") > 7:
        raise ValueError("每周训练天数不能超过 7 天")
    warmup = integer(cfg["warmup_minutes"], "warmup_minutes")
    warmup = estimate(warmup, "warmup_minutes") if warmup else 0
    times = defaults["part_minutes"] | settings.get("part_minutes", {})
    if times.keys() != PRIMARY_GROUP.keys():
        raise ValueError("训练时长包含未知部位")
    times = {p: estimate(t, p) for p, t in times.items()}
    recovery = rest_matrix(defaults, settings)
    selected = ([x["name"] for x in exported["selected_items"]] if exported is not None
                else raw.get("selected", []))
    groups = group_names(selected, items)
    if not groups and not raw.get("fixed"):
        raise ValueError("请至少选择一个动作或添加固定训练")
    parts = [p for p in catalog["body_part_options"] if p in groups]
    modules = {}
    for size in range(1, min(len(parts), cfg["max_parts"]) + 1):
        for combo in combinations(parts, size):
            duration = warmup + sum(times[p] for p in combo)
            if not allowed(combo, pairs) or duration > cfg["max_session_minutes"]:
                continue
            names = [a for p in combo for a in groups[p]]
            modules["＋".join(combo)] = module(combo, names, items, duration)
    fixed = fixed_sessions(raw, items, modules)
    fixed_parts = {p for mod in modules.values() if mod["fixed"] for p in mod["contributions"]}
    capacity = cfg["weekly_days"] * cfg["daily_sessions"]
    overrides = cfg.get("goals", {})
    if set(overrides) - set(parts) - fixed_parts:
        raise ValueError("频次设置包含未选择的部位")
    goals = {}
    for p in parts + sorted(fixed_parts - set(parts)):
        rule = overrides.get(p, {})
        if set(rule) - {"target", "max", "weight"}:
            raise ValueError(f"未知频次设置 {p}")
        cap = integer(rule.get("max", capacity), p)
        auto = p in groups and "target" not in rule and cap > 0
        target = integer(rule.get("target", int(auto)), p)
        if target > cap:
            raise ValueError(f"{p} 的每周目标超过上限")
        goals[p] = dict(target=target, max=cap, weight=integer(rule.get("weight", 1), p, 1), auto=auto)
    freq = frequency_reference([p for p in parts if goals[p]["max"]], modules, capacity)
    for p, g in goals.items():
        if g["auto"]:
            for field in ("lower", "upper"):
                g[field] = min(g["max"], freq[field]) if p not in freq["uncoverable"] else 1
    seed = integer(raw.get("recommendation_seed", randbits(32)), "推荐种子")
    data = {k: raw[k] for k in ("start", "windows")}
    data["exercise_parts"] = {a: item["primary_body_part"] for a, item in items.items()}
    data["selection"] = dict(selected=list(dict.fromkeys(selected)), recommendation_seed=seed)
    data.update(weeks=raw.get("weeks", 1), now=raw.get("now", raw["start"]),
                events=raw.get("events", []), history=raw.get("history", []),
                prior_training_days=prior_days(raw),
                locked=raw.get("locked", []), fixed=fixed, pairs=pairs, modules=modules, goals=goals,
                weekly_days=cfg["weekly_days"], daily_sessions=cfg["daily_sessions"],
                max_session_minutes=cfg["max_session_minutes"], frequency=freq,
                rest_days=recovery, prior_part_dates=previous_dates(raw),
                catalog_limits=dict(max_parts=cfg["max_parts"],
                    warmup_minutes=warmup, reserve_step_minutes=10, part_minutes=times,
                    travel_minutes=integer(cfg["travel_minutes"], "往返路程")))
    for rec in data["history"] + data["locked"]:
        if rec["combo"] not in modules:
            raise ValueError(f"历史或锁定组合与本次选择不兼容 {rec['combo']}")
    return data
