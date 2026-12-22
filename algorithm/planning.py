"""The CLI and local planner expose the same plan and optional suggestions."""
from .solver import solve
from .catalog import post_plan_offers


def make_plan(data, *args, **kwargs):
    result = solve(data, *args, **kwargs)
    if "catalog_limits" not in data:
        return result
    result["plan"] = [dict(**s, **data["modules"][s["combo"]]) for s in result["sessions"]]
    result["parameters"] = {k: data[k] for k in (
        "goals", "frequency", "daily_sessions", "weekly_days", "max_session_minutes", "catalog_limits", "rest_days")}
    selection = result["selection"] = data["selection"].copy()
    if result["metrics"] is not None:
        scheduled = {a["name"] for s in result["plan"] for a in s["exercises"]}
        selection["unscheduled_selected"] = [a for a in selection["selected"] if a not in scheduled]
        selection["offered"] = post_plan_offers(selection, data["exercise_parts"])
    return result
