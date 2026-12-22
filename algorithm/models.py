"""Internal model shared by constraint builders, objectives and the solver."""
from dataclasses import dataclass
from datetime import date
from typing import Literal

from ortools.sat.python import cp_model


@dataclass(frozen=True)
class ScheduleModel:
    model: cp_model.CpModel
    items: list[dict]
    x: list[cp_model.IntVar]
    done: list[dict]
    days: dict[int, dict[date, cp_model.IntVar]]
    counts: dict[tuple[int, str], cp_model.LinearExpr | int]


@dataclass(frozen=True)
class Objective:
    name: Literal["D", "P", "M", "Q", "U", "E", "F", "G", "C", "R", "B", "coverage", "quality"]
    expression: cp_model.LinearExpr | int
    maximize: bool = False
