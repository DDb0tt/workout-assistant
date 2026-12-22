"""JSON contracts. The algorithm owns scheduling defaults and business rules."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def valid_minute(value: str) -> str:
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("日期或时间无效") from exc
    return value


Minute = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}$",
                              examples=["2026-12-21T18:00"]), AfterValidator(valid_minute)]
Clock = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Name = Annotated[str, Field(min_length=1)]
Count = Annotated[int, Field(ge=0)]
Positive = Annotated[int, Field(gt=0)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Interval(Input):
    start: Minute
    end: Minute


class Window(Interval):
    penalty: int = Field(default=0, ge=0, le=1, description="偏好时段填 0，备选时段填 1")


class Event(Interval):
    name: str | None = None


class FixedTraining(Input):
    weekday: int = Field(ge=1, le=7, description="周一为 1，周日为 7，每周重复")
    start: Clock
    end: Clock
    exercises: list[Name] = Field(min_length=1)


class SessionKey(Input):
    combo: Name
    start: Minute
    # Accept a complete session from the last response. Derived fields are recomputed.
    training_end: Minute | None = None
    occupied_start: Minute | None = None
    end: Minute | None = None


class History(SessionKey):
    status: Literal["completed", "missed"]
    planned_start: Minute | None = Field(default=None, description="实际开始时间改变时填写原定时间")


class Goal(Input):
    target: Count | None = None
    max: Count | None = None
    weight: Positive | None = None


class Settings(Input):
    pairs: dict[str, bool] | None = None
    weekly_days: int | None = Field(default=None, ge=0, le=7)
    daily_sessions: Positive | None = None
    max_session_minutes: Positive | None = None
    max_parts: Positive | None = None
    warmup_minutes: Count | None = None
    travel_minutes: Count | None = None
    part_minutes: dict[str, Positive] | None = None
    goals: dict[str, Goal] | None = None
    recovery_days: dict[str, Count] | None = None
    linked_days: dict[str, Count] | None = None


class CustomExercise(Input):
    name: Name
    part: Name


class PlanRequest(Input):
    start: Minute = Field(description="规划首周周一 00:00，时间均按本地时间填写")
    weeks: int = Field(default=1, ge=1, le=8)
    now: Minute | None = None
    windows: list[Window]
    custom_exercises: list[CustomExercise] = Field(default_factory=list)
    prior_part_dates: dict[str, str] = Field(default_factory=dict, description="各部位在规划期之前最后一次已完成的训练日期")
    events: list[Event] = Field(default_factory=list)
    fixed: list[FixedTraining] = Field(default_factory=list)
    selected: list[Name] = Field(default_factory=list, description="个人动作库，只有固定训练时可为空")
    settings: Settings = Field(default_factory=Settings)
    history: list[History] = Field(default_factory=list)
    prior_training_days: list[str] = Field(default_factory=list, description="规划前最近已完成的训练日期，YYYY-MM-DD，仅用于软目标")
    recommendation_seed: Count | None = None


class RevisedRequest(PlanRequest):
    locked: list[SessionKey] = Field(default_factory=list, description="仅引用上一份计划的 sessions")


class PriorSelection(BaseModel):
    model_config = ConfigDict(strict=True)
    selected: list[Name]
    recommendation_seed: Count


class PreviousPlan(BaseModel):
    """Accept the full previous response, retaining only these fields."""
    model_config = ConfigDict(strict=True)
    selection: PriorSelection
    sessions: list[SessionKey]


class ReplanRequest(Input):
    input: RevisedRequest
    previous: PreviousPlan


class Exercise(BaseModel):
    name: str
    english: str
    primary_body_part: str
    areas: list[str]
    aliases: list[str]


class PlannerConfig(BaseModel):
    items: list[Exercise]
    parts: list[str]
    muscles: dict[str, str]
    defaults: Settings


class Selection(PriorSelection):
    offered: dict[str, list[str]]
    unscheduled_selected: list[str]


class Memo(BaseModel):
    name: str
    part: str


class Session(SessionKey):
    training_end: Minute
    occupied_start: Minute
    end: Minute


class Workout(Session):
    label: str
    duration: int
    fixed: bool
    exercises: list[Memo]
    contributions: dict[str, int]


class Record(Workout):
    status: Literal["completed", "missed"]
    planned_start: Minute


class Completion(BaseModel):
    completed: int
    missed: int
    completed_minutes: int
    completed_counts: dict[str, int]
    uncovered_selected: list[str]


class Progress(Completion):
    records: list[Record]


class Week(Completion):
    training_days: int
    day_gap: int
    start: str
    end: str
    closed: bool
    counts: dict[str, int]
    gaps: dict[str, int]
    weighted_gap: int
    pending: int
    pending_minutes: int
    recovery_until: dict[str, Minute]


class Scoring(BaseModel):
    coverage: float = Field(description="第一阶段加权缺口，包含完全漏练的逾期附加成本")
    quality: float = Field(description="第二阶段综合成本，越低越好")
    components: dict[str, float] = Field(description="各项加权成本，负值表示奖励")
    extra_visits: int
    buffer_misses: int
    unknown_history: list[str]


class Metrics(BaseModel):
    S0: int
    S1: int
    H: float
    E_minus: int
    E_plus: int
    D: int
    U: int
    E: int
    F: int
    P: int
    M: int
    G: int
    C: int
    R: int
    Q: int
    B: int
    T: int
    training_minutes: int
    gaps: dict[str, int]
    counts: dict[str, int]
    removed: list[list[str]]
    added: list[list[str]]


class Frequency(BaseModel):
    weekly_capacity: int
    minimum_sessions: int
    uncoverable: list[str]
    lower: int
    upper: int


class Parameters(BaseModel):
    goals: dict[str, dict[str, bool | int]]
    frequency: Frequency
    daily_sessions: int
    weekly_days: int
    max_session_minutes: int
    catalog_limits: dict[str, int | dict[str, int]]
    rest_days: dict[str, dict[str, int]]


class PlanResult(BaseModel):
    strategy: Literal["weighted"]
    scoring: Scoring
    method: Literal["cp", "stable"]
    status: Literal["OPTIMAL", "FEASIBLE"]
    sessions: list[Session]
    plan: list[Workout]
    parameters: Parameters
    selection: Selection
    progress: Progress
    weekly: list[Week]
    metrics: Metrics
    validation: list[str]
    candidate_count: int
    elapsed: float
    layers: list[dict[str, str | int | float]]
    seed: int
    candidate_seconds: float
    build_seconds: float
    search_seconds: float


class ApiError(BaseModel):
    code: str
    message: str
    fields: list[str] = Field(default_factory=list)
