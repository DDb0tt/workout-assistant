"""Local HTTP entry point. All scheduling remains in the algorithm package."""
import json
from pathlib import Path
from typing import Annotated

from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

import algorithm
from algorithm.service import ScheduleConflict
from .schemas import ApiError, PlannerConfig, PlanRequest, PlanResult, ReplanRequest

WEB_STRATEGY = "weighted"

app = FastAPI(
    title="健身训练排程",
    version="1.1.0",
    description="先获取动作目录与默认设置，再制定计划。日程改变后，提交新输入与上一份计划进行重排。",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def examples():
    root = Path(algorithm.__file__).parent

    def read(path):
        return json.loads((root / path).read_text(encoding="utf-8"))

    # Saved demonstrations are optional. They must never prevent server startup.
    try:
        initial = read("examples/selected.json")
        previous = read("results/selected.json")
        changed = dict(input=read("examples/conflict.json"), previous={
            # The archived sample predates the combined lower-body category.
            "sessions": [dict(start=s["start"], combo="臀腿" if s["combo"] in ("腿", "臀") else s["combo"])
                         for s in previous["sessions"]],
            "selection": {k: previous["selection"][k] for k in ("selected", "recommendation_seed")},
        })
    except (OSError, ValueError, KeyError, TypeError):
        return None, None
    return initial, changed


INITIAL, CHANGED = examples()
ERRORS = {409: {"model": ApiError, "description": "固定或锁定训练冲突"},
          422: {"model": ApiError, "description": "输入不符合规则"}}


def error(status: int, code: str, message: str, fields=()):
    body = ApiError(code=code, message=message, fields=list(fields))
    return JSONResponse(status_code=status, content=body.model_dump())


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    fields = [".".join(str(k) for k in e["loc"] if k != "body") or "body" for e in exc.errors()]
    return error(422, "INVALID_REQUEST", "请检查必填字段、数据类型和日期时间格式。", fields)


@app.exception_handler(ScheduleConflict)
async def conflict(request: Request, exc: ScheduleConflict):
    return error(409, "SCHEDULE_CONFLICT", str(exc))


@app.exception_handler(ValueError)
async def invalid_plan(request: Request, exc: ValueError):
    return error(422, "INVALID_PLAN", str(exc))


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/api/health", summary="检查服务")
def health():
    return {"status": "ok"}


@app.get("/api/config", summary="读取动作目录、部位和默认设置",
         response_model=PlannerConfig, response_model_exclude_none=True)
def config():
    return algorithm.config(include_examples=False)


@app.post("/api/plan", summary="制定训练计划", response_model=PlanResult, responses=ERRORS)
def create_plan(payload: Annotated[PlanRequest, Body(openapi_examples={
    "sample": {"summary": "每周三天，六个自选动作", "value": INITIAL}
} if INITIAL else None)]):
    return algorithm.plan(payload.model_dump(exclude_none=True), strategy=WEB_STRATEGY)


@app.post("/api/replan", summary="日程变化后重新排程", response_model=PlanResult, responses=ERRORS)
def reschedule(payload: Annotated[ReplanRequest, Body(openapi_examples={
    "meeting": {"summary": "周一临时开会，周六增加备选时段", "value": CHANGED}
} if CHANGED else None)]):
    return algorithm.replan(payload.input.model_dump(exclude_none=True),
                            payload.previous.model_dump(exclude_none=True), strategy=WEB_STRATEGY)
