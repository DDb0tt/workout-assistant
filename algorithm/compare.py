"""Run with python -m algorithm.compare. Print a paired comparison without saving user data."""
import json
from datetime import date, timedelta
from pathlib import Path

from . import plan
from .catalog import BICEPS, TRICEPS

ORIGIN = date(2026, 12, 21)
CHEST, BACK, SHOULDER = "平板卧推", "坐姿高位下拉", "侧平举"
BI, TRI, LOWER = "哑铃弯举", "三头下压", "杠铃深蹲"
PUSH, PULL = "胸＋" + TRICEPS, "背＋" + BICEPS
SMALL = {"肩", "腹", BICEPS, TRICEPS}


def at(day, time):
    return f"{ORIGIN + timedelta(days=day)}T{time}"


def slot(day, start="16:00", end="17:40", penalty=0):
    return dict(start=at(day, start), end=at(day, end), penalty=penalty)


def visit(day, combo, time="16:10"):
    return dict(start=at(day, time), combo=combo)


def case(selected, windows, days=3, goals=None, **extra):
    return dict(start=at(0, "00:00"), selected=selected, windows=windows,
                settings=dict(weekly_days=days, goals=goals or {}),
                recommendation_seed=2055, **extra)


def cases():
    source = Path(__file__).with_name("examples") / "two_week_calibration.json"
    raw = json.loads(source.read_text(encoding="utf-8"))
    # Re-run the same windows once from scratch and once from the visible plan.
    yield "截图初排", raw, None
    yield "截图重排", raw, [
        visit(4, "胸＋肩", "18:30"), visit(5, PULL, "16:30"), visit(6, TRICEPS, "19:30"),
        visit(7, "肩"), visit(12, TRICEPS, "20:30"), visit(13, PULL, "14:25"),
    ]

    yield "01 充足窗口", case(raw["selected"], [slot(d) for d in (0, 3, 6)]), None
    done = [dict(visit(d, c), status="completed") for d, c in [(0, PUSH), (3, PULL)]]
    yield "03 已覆盖", case([CHEST, TRI, BACK, BI], [slot(5, end="16:50")],
                            goals={TRICEPS: dict(max=1)}, now=at(5, "09:00"), history=done), None
    yield "06 等待合练", case(
        [BACK, BI, SHOULDER, CHEST], [slot(0, end="17:00"), slot(3), slot(6)],
        goals={p: dict(target=1) for p in ["背", BICEPS, "肩", "胸"]},
        prior_part_dates={BICEPS: "2026-12-03", "肩": "2026-12-11"}), None
    reference = [visit(0, "臀腿"), visit(5, "肩"), visit(6, PULL)]
    yield "10 周五备选", case(
        [LOWER, SHOULDER, BACK, BI], [slot(0), slot(4, penalty=1), slot(5), slot(6)],
        locked=[reference[0], reference[2]],
        goals={p: dict(target=1, max=1) for p in ["臀腿", "肩", "背", BICEPS]}), reference
    yield "14 两个短窗", case(
        [SHOULDER, BI], [slot(d, end="17:00") for d in (0, 2)], 2,
        goals={p: dict(target=1) for p in [BICEPS, "肩"]},
        prior_part_dates={BICEPS: "2026-12-07", "肩": "2026-12-11"}), None
    yield "17 下课缓冲", case([CHEST], [slot(1, "17:30", "19:30")], 1,
                            events=[slot(1, "16:00", "17:30")]), None
    yield "20 最后机会", case(
        [LOWER, CHEST, TRI], [slot(6, end="17:30")], 1, now=at(6, "09:00"),
        prior_part_dates={"臀腿": "2026-12-11", "胸": "2026-12-20", TRICEPS: "2026-12-20"}), None

    # Unseen variants: direction of recovery, and a meeting that shortens one window.
    yield "新增 有氧顺序", case(
        [LOWER, "跑步"], [slot(4, end="17:10"), slot(5, end="17:10")], 2,
        goals={p: dict(target=1, max=1) for p in ["臀腿", "有氧"]}), None
    yield "新增 临时会议", case(
        [CHEST, TRI, BACK, BI, LOWER], [slot(d) for d in (0, 2, 4)] + [slot(5, penalty=1)],
        events=[slot(2, "17:10", "18:00")]), [visit(0, PUSH), visit(2, PULL), visit(4, "臀腿")]


def describe(raw, ref, strategy):
    result = plan(raw, reference=ref, strategy=strategy)
    sessions = result["sessions"]
    metrics = result["metrics"]
    mandatory = {(s["combo"], s["start"]) for s in raw.get("locked", [])}
    solos = sum(s["combo"] in SMALL and (s["combo"], s["start"]) not in mandatory
                for s in sessions)
    text = []
    for s in result["plan"]:
        start = s["start"]
        day = date.fromisoformat(start[:10])
        name = s["label"].replace(BICEPS, "二头").replace(TRICEPS, "三头")
        text.append(f"{day:%m/%d} {start[11:]} {name}")
    return ("、".join(text) or "休息", metrics["D"], solos, metrics["P"], metrics["M"],
            result["candidate_count"], result["status"])


def score_alternatives():
    """Fix decision variables after building the model so voluntary solos still cost points."""
    from ortools.sat.python import cp_model
    from .catalog import compile_selection
    from .constraints import build_constraints
    from .domain import candidates, key, required, session
    from .weighted import build_weighted, reduce_candidates

    probes = {
        "01": [("问卷 B", {0: PUSH, 3: PULL, 6: "胸＋肩"}),
               ("实际结果", {0: PULL, 3: PUSH, 6: "肩＋" + TRICEPS})],
        "03": [("周六休息", {}), ("周六二头", {5: BICEPS})],
        "06": [("先肩", {0: "肩", 3: PULL, 6: "胸"}),
               ("先二头", {0: BICEPS, 3: "背", 6: "胸＋肩"}),
               ("两次合练", {3: PULL, 6: "胸＋肩"})],
        "10": [("周五", {0: "臀腿", 4: "肩", 6: PULL}),
               ("周六", {0: "臀腿", 5: "肩", 6: PULL})],
    }
    print("\n| 题号 | 方案 | 综合成本 | 非零成本分项 |")
    print("|---|---|---:|---|")
    for name, raw, ref in cases():
        options = probes.get(name[:2])
        if not options:
            continue
        data = compile_selection(raw)
        locked = [session(data, *key(s)) for s in required(data)]
        old = {key(s) for s in ref} if ref else None
        items = candidates(data, buffered=True, reference=ref or [])
        items = reduce_candidates(data, items, locked, old or set())
        index = {key(s): i for i, s in enumerate(items)}
        for label, visits in options:
            problem = build_constraints(data, items, locked, index)
            _, explain = build_weighted(data, problem, locked, old)
            chosen = {index[key(visit(d, c))] for d, c in visits.items()}
            for i, flag in enumerate(problem.x):
                problem.model.add(flag == int(i in chosen))
            solver = cp_model.CpSolver()
            solver.parameters.num_search_workers = 1
            if solver.solve(problem.model) != cp_model.OPTIMAL:
                raise ValueError(f"{name} {label} 不可行")
            score = explain(solver)
            if score["coverage"]:
                raise ValueError("对照方案未覆盖所有部位")
            details = "，".join(f"{k}={v:.4f}" for k, v in score["components"].items() if v)
            print(f"| {name[:2]} | {label} | {score['quality']:.4f} | {details} |")


def main():
    print("| 场景 | 版本 | 正式训练起点及部位 | 缺口 | 单练 | 备选 | 改动 | 候选数 | 状态 |")
    print("|---|---|---|---:|---:|---:|---:|---:|---|")
    for name, raw, ref in cases():
        for strategy, label in [("legacy", "旧"), ("weighted", "新")]:
            values = describe(raw, ref, strategy)
            print("|", " | ".join(map(str, (name, label, *values))), "|", flush=True)
    score_alternatives()


if __name__ == "__main__":
    main()
