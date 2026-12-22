"""Public Python entry points for the action-based planner."""
from datetime import timedelta
import json

from .catalog import CATALOG, HERE, PRIMARY_GROUP, compile_selection
from .domain import dt
from .planning import make_plan
from .solver import DEFAULT_STRATEGY
from .progress import execution_records, progress_summary, summarize_weeks


class ScheduleConflict(ValueError):
    """Mandatory sessions cannot coexist with the supplied constraints."""


def replan(raw: dict, previous: dict, *, strategy=DEFAULT_STRATEGY) -> dict:
    """Keep post-plan recommendations stable after a calendar change."""
    selection = previous["selection"]
    if set(selection["selected"]) != set(raw.get("selected", [])):
        raise ValueError("原选动作已改变，请先重新生成初始计划。")
    raw = dict(raw, recommendation_seed=selection["recommendation_seed"])
    return plan(raw, reference=previous["sessions"], strategy=strategy)


def config(*, include_examples: bool = True) -> dict:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    fields = ("name", "english", "primary_body_part", "areas", "aliases")
    result = dict(items=[{k: x[k] for k in fields} for x in catalog["items"]],
                  parts=catalog["body_part_options"], muscles=PRIMARY_GROUP,
                  defaults=json.loads((HERE / "defaults.json").read_text(encoding="utf-8")))
    if include_examples:
        example = json.loads((HERE.parent / "examples/selected.json").read_text(encoding="utf-8"))
        result["sample"] = example["selected"]
        result["rules"] = json.loads((HERE / "recommendations.json").read_text(encoding="utf-8"))
    return result


def plan(raw: dict, reference: list[dict] | None = None, *, strategy=DEFAULT_STRATEGY) -> dict:
    """Plan a selection. Supply prior sessions to minimize changes after a disruption."""
    start = dt(raw["start"])
    if start.weekday() or start.hour or start.minute or start.year >= 9999:
        raise ValueError("请从周一开始安排训练。")
    weeks = raw.get("weeks", 1)
    if type(weeks) is not int or not 1 <= weeks <= 8:
        raise ValueError("计划周期须为 1 至 8 个整周。")
    end = start + timedelta(weeks=weeks)
    if not start <= dt(raw.get("now", raw["start"])) < end:
        raise ValueError("当前时间须在计划期内。")
    if not raw["windows"] and not raw.get("history"):
        raise ValueError("请至少开放一个可训练时段。")
    for key in ("windows", "events"):
        for w in raw.get(key, []):
            lo, hi = dt(w["start"]), dt(w["end"])
            if not (start <= lo < hi <= end and lo.date() == (hi - timedelta(minutes=1)).date()):
                raise ValueError("请检查时间范围，结束须晚于开始，且在同一天内。")
            if type(w.get("penalty", 0)) is not int or w.get("penalty", 0) not in (0, 1):
                raise ValueError("请检查时段偏好。")
    settings = raw.get("settings", {})
    for key, value in settings.items():
        if key == "pairs":  # Boolean overrides are checked by compile_selection.
            continue
        values = value.values() if isinstance(value, dict) else [value]
        for item in values:
            for n in (item.values() if isinstance(item, dict) else [item]):
                if type(n) is not int or not 0 <= n <= 100000:
                    raise ValueError("请使用有效的非负整数。")
    data = compile_selection(raw)
    if reference is not None:
        for s in reference:
            if not start <= dt(s["start"]) < end or not isinstance(s["combo"], str):
                raise ValueError("参照计划须在所选计划期内。")
    records = execution_records(data, reference)
    for lock in data["locked"]:
        if dt(lock["start"]) < dt(data["now"]):
            raise ValueError("过去的训练不能继续锁定，请记录执行状态。")
        if not any(all(s[k] == lock[k] for k in ("start", "combo")) for s in reference or []):
            raise ValueError("只能锁定上一份计划中的训练。")
    result = make_plan(data, "stable" if reference is not None else "cp", reference, strategy=strategy)
    if result["metrics"] is None:
        if result["status"] == "INPUT_CONFLICT":
            raise ScheduleConflict("固定或锁定训练冲突，请核对含往返路程的可用时间、日程、恢复间隔和训练上限。"
                             + " / ".join(result["validation"]))
        raise ValueError("未找到可用计划，请缩小候选范围或调整限制后重试。")
    result["progress"] = progress_summary(result, records, result["plan"])
    result["weekly"] = summarize_weeks(data, result, records)
    return result
