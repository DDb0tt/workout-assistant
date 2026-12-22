"""Exercise the complete ASGI request, validation, solver and serialization path."""
from copy import deepcopy

import httpx
import pytest

import algorithm
from backend.main import INITIAL, CHANGED, app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://testserver") as http:
        yield http


@pytest.fixture
def raw():
    return deepcopy(INITIAL)


async def test_health_docs_and_examples(client):
    assert (await client.get("/api/health")).json() == {"status": "ok"}
    assert (await client.get("/", follow_redirects=True)).status_code == 200
    paths = (await client.get("/openapi.json")).json()["paths"]
    for path in ("/api/plan", "/api/replan"):
        body = paths[path]["post"]["requestBody"]["content"]["application/json"]
        sample = next(iter(body["examples"].values()))["value"]
        assert (await client.post(path, json=sample)).status_code == 200


async def test_config_is_safe_for_library_stage(client):
    response = await client.get("/api/config")
    cfg = response.json()
    assert set(cfg) == {"items", "parts", "muscles", "defaults"}
    assert len(cfg["items"]) == 44
    assert cfg["parts"] == ["胸", "背", "臀腿", "肩", "腹", "臂（二头）", "臂（三头）", "有氧"]
    assert cfg["defaults"] == algorithm.config()["defaults"]


async def test_round_trip_full_response_and_minimal_previous(client, raw):
    first = (await client.post("/api/plan", json=raw)).json()
    reference = algorithm.plan(raw, strategy="weighted")
    assert first["strategy"] == "weighted"
    assert [o["objective"] for o in first["layers"]] == ["coverage", "quality"]
    assert first["scoring"] == reference["scoring"]
    assert sum(first["scoring"]["components"].values()) == pytest.approx(first["scoring"]["quality"])
    for k in ("plan", "selection", "metrics", "weekly", "progress", "parameters", "sessions"):
        assert first[k] == reference[k]
    changed = deepcopy(CHANGED["input"])
    changed.pop("recommendation_seed")
    changed["locked"] = [first["sessions"][1]]
    response = await client.post("/api/replan", json={"input": changed, "previous": first})
    assert response.status_code == 200
    updated = response.json()
    assert updated["metrics"]["M"] == 2 and updated["metrics"]["D"] == 0
    assert updated["sessions"][:2] == first["sessions"][1:]
    assert updated["selection"]["offered"] == first["selection"]["offered"]
    assert updated["strategy"] == "weighted"
    assert updated["scoring"]["components"]["M"] == 2
    # A previous result saved before the upgrade has no score or strategy.
    previous = {k: first[k] for k in ("sessions", "selection")}
    minimal = await client.post("/api/replan", json=dict(input=changed, previous=previous))
    assert minimal.json()["sessions"] == updated["sessions"]


async def test_no_seed_and_no_automatic_second_arm(client, raw):
    raw.pop("recommendation_seed")
    raw["selected"] = ["三头下压"]
    r = (await client.post("/api/plan", json=raw)).json()
    assert r["selection"]["offered"]["臂（二头）"]
    assert all(s["combo"] == "臂（三头）" for s in r["sessions"])
    same = (await client.post("/api/replan", json=dict(input=raw, previous=r))).json()
    assert same["selection"] == r["selection"]


@pytest.mark.parametrize("status", ["completed", "missed"])
async def test_replan_history(client, raw, status):
    first = (await client.post("/api/plan", json=raw)).json()
    raw["now"] = "2026-12-22T09:00"
    raw["history"] = [dict(first["sessions"][0], status=status)]
    raw["windows"].append(dict(start="2026-12-26T16:00", end="2026-12-26T17:30"))
    r = await client.post("/api/replan", json=dict(previous=first, input=raw))
    assert r.status_code == 200
    assert r.json()["progress"][status] == 1
    assert r.json()["metrics"]["D"] == 0
    assert len(r.json()["sessions"]) == (2 if status == "completed" else 3)


async def test_fixed_and_calendar_conflict(client, raw):
    raw["selected"] = []
    raw["fixed"] = [dict(weekday=3, start="18:10", end="19:15",
                         exercises=["平板卧推", "引体向上"])]
    result = (await client.post("/api/plan", json=raw)).json()
    assert result["plan"][0]["duration"] == 65 and result["plan"][0]["fixed"]
    raw["events"] = [raw["windows"][1]]
    r = await client.post("/api/plan", json=raw)
    assert r.status_code == 409 and r.json()["code"] == "SCHEDULE_CONFLICT"
    assert "2026-12-23" in r.json()["message"]


async def test_conflicting_lock(client, raw):
    first = (await client.post("/api/plan", json=raw)).json()
    changed = dict(CHANGED["input"], locked=first["sessions"][:1])
    r = await client.post("/api/replan", json=dict(input=changed, previous=first))
    assert r.status_code == 409


async def test_coverage_gap_is_valid_result(client, raw):
    raw["events"] = raw["windows"]
    r = await client.post("/api/plan", json=raw)
    assert r.status_code == 200 and r.json()["sessions"] == []
    assert r.json()["metrics"]["D"] > 0


@pytest.mark.parametrize("change,field", [
    ({"weeks": True}, "weeks"),
    ({"weeks": 9}, "weeks"),
    ({"start": "2026-02-30T00:00"}, "start"),
    ({"start": "2026-12-21T00:00Z"}, "start"),
    ({"settings": {"weekly_days": "3"}}, "settings.weekly_days"),
    ({"settings": {"max_exercises": 2}}, "settings.max_exercises"),
    ({"accepted": ["三头下压"]}, "accepted"),
    ({"windows": [{"start": "2026-12-21T18:00"}]}, "windows.0.end"),
])
async def test_invalid_payloads(client, raw, change, field):
    r = await client.post("/api/plan", json=raw | change)
    assert r.status_code == 422 and field in r.json()["fields"]
    assert r.json()["code"] == "INVALID_REQUEST"


@pytest.mark.parametrize("change", [{"selected": ["无此动作"]}, {"selected": []},
                                    {"start": "2026-12-22T00:00"}, {"windows": []}])
async def test_semantic_validation(client, raw, change):
    r = await client.post("/api/plan", json=raw | change)
    assert r.status_code == 422 and r.json()["code"] == "INVALID_PLAN"


async def test_cors_for_local_vite_only(client):
    for origin, status in [("http://localhost:5173", 200), ("https://other.example", 400)]:
        r = await client.options("/api/plan", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        assert r.status_code == status


@pytest.mark.parametrize("names,enabled,gap", [
    (["平板卧推", "引体向上"], True, 0),
    (["平板卧推", "三头下压"], False, 1),
    (["卷腹", "杠铃深蹲"], False, 1),
])
async def test_pair_overrides(client, raw, names, enabled, gap):
    lookup = {i["name"]: i["primary_body_part"] for i in algorithm.config()["items"]}
    key = "|".join(sorted(lookup[name] for name in names))
    # Allow 90 minutes for chest + back plus 20 minutes for the round trip.
    raw["windows"] = [dict(start="2026-12-21T18:00", end="2026-12-21T19:50")]
    raw.update(selected=names, settings=dict(weekly_days=1, pairs={key: enabled}))
    r = await client.post("/api/plan", json=raw)
    assert r.status_code == 200
    assert r.json()["metrics"]["D"] == gap
    raw["settings"]["pairs"] = {"unknown": True}
    assert (await client.post("/api/plan", json=raw)).status_code == 422


async def test_short_window_uses_last_completed_date(client, raw):
    raw.update(selected=["哑铃弯举", "侧平举"], settings={"weekly_days": 2},
               prior_part_dates={"臂（二头）": "2026-12-07", "肩": "2026-12-11"})
    for window in raw["windows"][:2]:
        window["end"] = window["end"][:11] + "19:00"
    raw["windows"] = raw["windows"][:2]
    response = await client.post("/api/plan", json=raw)
    assert response.status_code == 200
    result = response.json()
    assert [s["combo"] for s in result["sessions"]] == ["臂（二头）", "肩"]
    assert (result["metrics"]["S0"], result["metrics"]["S1"]) == (2, 0)
    assert result["scoring"]["unknown_history"] == []


async def test_cross_week_spacing_metrics(client, raw):
    raw["prior_training_days"] = ["2026-12-20"]
    response = await client.post("/api/plan", json=raw)
    assert response.status_code == 200
    scores = response.json()["metrics"]
    assert (scores["G"], scores["C"], scores["R"]) == (22, 1, 0)
    raw["prior_training_days"] = ["2026-12-21"]
    assert (await client.post("/api/plan", json=raw)).status_code == 422
