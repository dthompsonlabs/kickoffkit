"""The web API behind the pages."""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Path, Response
from pydantic import Field, model_validator

from kickoffkit.config import Settings
from kickoffkit.database import Conflict
from kickoffkit.documents import Unreadable, Visible, read
from kickoffkit.kit import Kit, today
from kickoffkit.reader import data
from kickoffkit.server import build

HEX = r"^[a-f0-9]{32}$"
PathId = Annotated[str, Path(pattern=HEX)]
Id = Annotated[str, Field(pattern=HEX)]
Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2100, 1, 1))]
Line = Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[^\x00-\x1f]+$")]
PlaceName = Literal["lmstudio", "ollama"]


class WithModel(Visible):
    place: PlaceName
    model: str = Field(min_length=1, max_length=200)


class NewProject(WithModel):
    name: Line
    client: Line
    start: Day
    text: str = Field(default="", max_length=60_000)
    file: str = Field(default="", max_length=14_000_000)
    file_name: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _one_source(self) -> NewProject:
        if not self.text and not self.file:
            raise ValueError("Add a file or paste the brief")
        return self


class Example(Visible):
    index: int = Field(ge=0, le=100)


class Change(Visible):
    revision: int = Field(ge=0)


class Dates(Change):
    start: Day
    promised: Day | None = None
    holidays: list[Day] = Field(default=[], max_length=100)


class TaskFields(Change):
    title: Line
    days: int = Field(ge=1, le=200)
    owner: str = Field(default="", max_length=100, pattern=r"^[^\x00-\x1f]*$")
    needs: list[Id] = Field(default=[], max_length=50)


class Status(Change):
    status: Literal["todo", "doing", "blocked", "done"]


class Include(Change):
    include: bool


class Answer(Change):
    answer: str = Field(max_length=1000)


class Decision(Change):
    accept: bool


class Notes(Visible):
    title: Line
    notes: str = Field(min_length=1, max_length=30_000)
    place: PlaceName
    model: str = Field(min_length=1, max_length=200)


def _brief(body: NewProject) -> tuple[str, list[int]]:
    if not body.file:
        return body.text, []
    try:
        content = read(body.file_name, base64.b64decode(body.file, validate=True))
    except binascii.Error:
        raise Conflict("The file arrived damaged. Try again.") from None
    except Unreadable as error:
        raise Conflict(str(error)) from None
    return content.text, content.breaks


def _plan_routes(api: APIRouter, kit: Kit) -> None:
    store = kit.store

    def change(project_id: str, work: Callable[[], object]) -> dict[str, Any]:
        return kit.changing(project_id, work)

    @api.put("/projects/{identity}/dates")
    def dates(identity: PathId, body: Dates) -> dict[str, Any]:
        promised = body.promised.isoformat() if body.promised else ""
        days = [day.isoformat() for day in body.holidays]
        return change(
            identity, lambda: store.set_dates(identity, body.revision, body.start.isoformat(), promised, days)
        )

    @api.post("/projects/{identity}/tasks", status_code=201)
    def add_task(identity: PathId, body: TaskFields) -> dict[str, Any]:
        return change(
            identity, lambda: store.add_task(identity, body.revision, body.title, body.days, body.owner, body.needs)
        )

    @api.put("/projects/{identity}/tasks/{task}")
    def change_task(identity: PathId, task: PathId, body: TaskFields) -> dict[str, Any]:
        return change(
            identity,
            lambda: store.change_task(identity, task, body.revision, body.title, body.days, body.owner, body.needs),
        )

    @api.put("/projects/{identity}/tasks/{task}/status")
    def status(identity: PathId, task: PathId, body: Status) -> dict[str, Any]:
        return change(identity, lambda: store.set_status(identity, task, body.revision, body.status, today()))

    @api.put("/projects/{identity}/{kind}/{item}/include")
    def include(identity: PathId, kind: Literal["task", "requirement"], item: PathId, body: Include) -> dict[str, Any]:
        return change(identity, lambda: store.place_item(identity, kind, item, body.revision, body.include))

    @api.put("/projects/{identity}/questions/{question}")
    def answer(identity: PathId, question: PathId, body: Answer) -> dict[str, Any]:
        return change(identity, lambda: store.answer(identity, question, body.revision, body.answer))

    @api.post("/projects/{identity}/approve")
    def approve(identity: PathId, body: Change) -> dict[str, int]:
        return {"version": store.approve(identity, body.revision)}

    @api.post("/projects/{identity}/suggestions/{suggestion}")
    def decide(identity: PathId, suggestion: PathId, body: Decision) -> dict[str, Any]:
        return change(identity, lambda: store.decide(identity, suggestion, body.revision, body.accept, today()))


def routes(kit: Kit) -> APIRouter:
    api = APIRouter()
    store = kit.store

    @api.get("/about")
    def about() -> dict[str, Any]:
        saved = data("recordings.json")
        return {
            "recorded": {key: saved[key] for key in ("model", "computer", "date")},
            "examples": [{"index": index, "name": item["name"], "client": item["client"]} for index, item in enumerate(data("examples.json"))],
        }  # fmt: skip

    @api.get("/models")
    def models() -> list[dict[str, Any]]:
        return kit.models.available()

    @api.get("/projects")
    def projects() -> list[dict[str, Any]]:
        return kit.projects()

    @api.post("/projects", status_code=201)
    def add(body: NewProject) -> dict[str, str]:
        text, breaks = _brief(body)
        return {"id": kit.add_project(body.name, body.client, body.start, text, breaks, body.place, body.model)}

    @api.post("/projects/example", status_code=201)
    def add_example(body: Example) -> dict[str, str]:
        items = data("examples.json")
        if body.index >= len(items):
            raise Conflict("That example does not exist")
        item = items[body.index]
        return {"id": kit.add_project(item["name"], item["client"], today(), item["brief"], [], None, "", True)}

    @api.get("/projects/{identity}")
    def project(identity: PathId) -> dict[str, Any]:
        return kit.project(identity)

    @api.delete("/projects/{identity}", status_code=204)
    def remove(identity: PathId) -> None:
        store.remove_project(identity)

    @api.post("/projects/{identity}/read", status_code=204)
    def read_again(identity: PathId, body: WithModel) -> None:
        kit.read_again(identity, body.place, body.model)

    @api.get("/projects/{identity}/meetings")
    def meetings(identity: PathId) -> list[dict[str, Any]]:
        return store.meetings(identity)

    @api.post("/projects/{identity}/meetings", status_code=201)
    def add_meeting(identity: PathId, body: Notes) -> dict[str, str]:
        return {"id": kit.add_meeting(identity, body.title, body.notes, body.place, body.model)}

    @api.get("/projects/{identity}/report.md")
    def report(identity: PathId) -> Response:
        return Response(
            kit.report(identity),
            media_type="text/markdown",
            headers={"content-disposition": 'attachment; filename="status-report.md"'},
        )

    @api.get("/projects/{identity}/plan.csv")
    def table(identity: PathId) -> Response:
        return Response(
            kit.table(identity),
            media_type="text/csv",
            headers={"content-disposition": 'attachment; filename="plan.csv"'},
        )

    _plan_routes(api, kit)
    return api


def create_app(settings: Settings | None = None, kit: Kit | None = None) -> FastAPI:
    settings = settings or Settings()
    core = kit or Kit(settings)
    return build(settings, routes(core), core.start, core.close)
