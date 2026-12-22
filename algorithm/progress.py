"""History validation and per-week reports, independent of HTTP."""
from datetime import timedelta

from .domain import dt, session, stamp
from .validate import validate


def execution_records(data, reference):
    """Rebuild the recorded version of each session, including its actual start."""
    now, start = dt(data["now"]), dt(data["start"])
    records, seen = [], set()
    for h in data["history"]:
        status, combo = h["status"], h["combo"]
        if status not in ("completed", "missed"):
            raise ValueError("请为过去的训练选择已完成或漏练。")
        planned = dt(h.get("planned_start", h["start"]))
        actual = dt(h["start"])
        if not start <= planned < now or planned.date() != actual.date():
            raise ValueError("记录须在计划期内且早于当前时间，实际开始时间须在训练当天。")
        if planned in seen:
            raise ValueError("同一时段不能重复记录。")
        seen.add(planned)
        if status == "missed" and planned != actual:
            raise ValueError("漏练记录请保留原定时间。")
        s = session(data, combo, actual)
        finish = dt(s["training_end"])
        if finish > now:
            raise ValueError("记录中的训练尚未结束，请核对当前时间和实际开始时间。")
        if (finish - timedelta(minutes=1)).date() != actual.date():
            raise ValueError("暂不支持跨午夜训练。")
        records.append(dict(**s, **data["modules"][combo], status=status,
                            planned_start=planned.isoformat(timespec="minutes")))
    keys = {(h["planned_start"], h["combo"]) for h in records}
    for h in records:
        if h["fixed"] and not any(s["combo"] == h["combo"] and s["start"] == h["planned_start"]
                                  for s in data["fixed"]):
            raise ValueError("固定训练记录与原定日期不匹配")
    for s in (reference or []) + data["fixed"]:
        if dt(s["start"]) < now and (s["start"], s["combo"]) not in keys:
            raise ValueError("还有过去的训练未确认，请逐项选择已完成或漏练。")
    if records and validate({**data, "locked": [], "fixed": []}, []):
        raise ValueError("已完成记录不满足每日次数、每周上限或恢复间隔，请核对记录和设置。")
    return sorted(records, key=lambda s: s["planned_start"])


def progress_summary(result, records, plan):
    done = [s for s in records if s["status"] == "completed"]
    covered = {a["name"] for s in done + plan for a in s["exercises"]}
    counts = {p: sum(s["contributions"].get(p, 0) for s in done)
              for p in result["parameters"]["goals"]}
    return dict(records=records, completed=len(done), missed=len(records) - len(done),
                completed_minutes=sum(s["duration"] for s in done), completed_counts=counts,
                uncovered_selected=[a for a in result["selection"]["selected"] if a not in covered])


def summarize_weeks(data, result, records):
    """Keep expired deficits visible, separate from the solver's active-week D."""
    origin, now = dt(data["start"]), dt(data["now"])
    goals = data["goals"]
    summaries = []
    previous = data["prior_part_dates"].copy()
    for index in range(data["weeks"]):
        start = origin + timedelta(weeks=index)
        end = start + timedelta(weeks=1)
        past = [s for s in records if start <= dt(s["start"]) < end]
        plan = [s for s in result["plan"] if start <= dt(s["start"]) < end]
        progress = progress_summary(result, past, plan)
        progress.pop("records")  # Full exercise details already live in progress.records.
        counts = {p: progress["completed_counts"][p] + sum(p in s["contributions"] for s in plan)
                  for p in goals}
        gaps = {p: max(0, goal["target"] - counts[p]) for p, goal in goals.items()}
        # Earliest allowed date at the start of the week, including linked parts.
        recovery = {}
        for p in goals:
            remaining = max((data["rest_days"][old].get(p, 0)+1-(start.date()-day).days
                             for old, day in previous.items()), default=0)
            if remaining > 0:
                recovery[p] = stamp(start + timedelta(days=remaining))
        days = len({s["start"][:10] for s in past + plan if s.get("status") != "missed"})
        summaries.append(dict(**progress, training_days=days, day_gap=data["weekly_days"]-days, start=start.date().isoformat(),
                              end=(end - timedelta(days=1)).date().isoformat(),
                              closed=end <= now, counts=counts, gaps=gaps,
                              weighted_gap=sum(goals[p]["weight"] * gap for p, gap in gaps.items()),
                              pending=len(plan), pending_minutes=sum(s["duration"] for s in plan),
                              recovery_until=recovery))
        for item in past + plan:
            if item.get("status") != "missed":
                for part in item["contributions"]:
                    day = dt(item["start"]).date()
                    previous[part] = max(day, previous.get(part, day))
    return summaries
