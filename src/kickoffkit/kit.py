"""Ties the parts together: the AI reads in the background, and code works out everything else."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from contextlib import nullcontext
from datetime import date, timedelta
from typing import Any

from kickoffkit import planning
from kickoffkit.config import Settings
from kickoffkit.models import ModelError, Models, Place
from kickoffkit.reader import data, read_brief, read_meeting
from kickoffkit.store import Store

log = logging.getLogger("kickoffkit")


def today() -> date:
    return date.today()


class Kit:
    def __init__(self, settings: Settings, models: Models | None = None) -> None:
        self.settings = settings
        self.store = Store(settings.data_dir)
        self.models = models or Models(settings)
        self._one_at_a_time = threading.Lock()  # a local model handles one request well

    # AI work

    def _in_background(
        self, table: str, identity: str, place: Place | None, work: Callable[[], None]
    ) -> threading.Thread:
        def run() -> None:
            with self._one_at_a_time if place else nullcontext():
                try:
                    work()
                except ModelError as error:
                    self.store.fail(table, identity, str(error))
                except Exception:
                    log.exception("Reading failed")
                    self.store.fail(
                        table, identity, "Something went wrong inside KickoffKit. Your terminal has the details."
                    )

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    def _read(self, project_id: str, text: str, place: Place | None, model: str) -> threading.Thread:
        return self._in_background(
            "project",
            project_id,
            place,
            lambda: self.store.save_draft(project_id, read_brief(self.models, place, model, text)),
        )

    def add_project(
        self,
        name: str,
        client: str,
        start: date,
        text: str,
        breaks: list[int],
        place: Place | None,
        model: str,
        example: bool = False,
    ) -> str:
        project_id = self.store.add_project(name, client, start.isoformat(), text, breaks, place, model, example)
        thread = self._read(project_id, text, place, model)
        if place is None:
            thread.join(10)  # a recording is ready at once
        return project_id

    def read_again(self, project_id: str, place: Place | None, model: str) -> None:
        text = self.store.load(project_id)["project"]["brief"]
        self.store.read_again(project_id, place, model)
        self._read(project_id, text, place, model)

    def add_meeting(self, project_id: str, title: str, notes: str, place: Place | None, model: str) -> str:
        meeting_id, tasks = self.store.add_meeting(project_id, title, notes)

        def work() -> None:
            rows = read_meeting(self.models, place, model, notes, [task["title"] for task in tasks])
            self.store.save_suggestions(meeting_id, rows, tasks)

        thread = self._in_background("meeting", meeting_id, place, work)
        if place is None:
            thread.join(10)
        return meeting_id

    # Reading a project

    def _slots(self, project: dict[str, Any], tasks: list[dict[str, Any]]) -> dict[str, planning.Slot]:
        kept = [task for task in tasks if task["state"] == "in"]
        return planning.schedule(
            kept, date.fromisoformat(project["start"]), {date.fromisoformat(day) for day in project["holidays"]}
        )

    def project(self, project_id: str) -> dict[str, Any]:
        found = self.store.load(project_id)
        project, tasks, slots = found["project"], found["tasks"], self._slots(found["project"], found["tasks"])
        kept = [task for task in tasks if task["state"] == "in"]
        waiting = sum(item["state"] == "open" for item in found["questions"])
        flags = planning.risks(project, kept, slots, waiting, today())
        for task in tasks:
            slot = slots.get(task["id"])
            task |= (
                {"start": slot.start.isoformat(), "finish": slot.finish.isoformat(), "critical": slot.critical}
                if slot
                else {"start": "", "finish": "", "critical": False}
            )
        finish = max((slot.finish for slot in slots.values()), default=None)
        return found | {"tasks": tasks, "risks": flags, "forecast": finish.isoformat() if finish else ""}

    def projects(self) -> list[dict[str, Any]]:
        rows = []
        for item in self.store.projects():
            full = self.project(item["id"])
            kept = [task for task in full["tasks"] if task["state"] == "in"]
            rows.append(
                {key: item[key] for key in ("id", "name", "client", "state", "problem", "example", "promised")}
                | {
                    "forecast": full["forecast"],
                    "tasks": len(kept),
                    "done": sum(task["status"] == "done" for task in kept),
                    "questions": sum(row["state"] == "open" for row in full["questions"]),
                    "risks": full["risks"][:3],
                    "risk_count": len(full["risks"]),
                    "version": full["versions"][0]["number"] if full["versions"] else 0,
                    "changed": bool(full["changes"]),
                    "unproven": sum(row["state"] == "unproven" for row in [*full["tasks"], *full["requirements"]]),
                }
            )
        return rows

    def changing(self, project_id: str, change: Callable[[], object]) -> dict[str, Any]:
        """Makes a change and says which tasks moved because of it."""
        before = self.store.load(project_id)
        old = self._slots(before["project"], before["tasks"])
        change()
        after = self.store.load(project_id)
        titles = {task["id"]: task["title"] for task in after["tasks"]}
        return {
            "moved": planning.moved(old, self._slots(after["project"], after["tasks"]), titles),
            "revision": after["project"]["revision"],
        }

    def _parts(self, project_id: str) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, planning.Slot]]:
        found = self.store.load(project_id)
        slots = self._slots(found["project"], found["tasks"])
        kept = [task for task in found["tasks"] if task["state"] == "in"]
        return found, planning.in_order(kept), slots

    def report(self, project_id: str) -> str:
        found, tasks, slots = self._parts(project_id)
        waiting = sum(item["state"] == "open" for item in found["questions"])
        flags = planning.risks(found["project"], tasks, slots, waiting, today())
        version = found["versions"][0]["number"] if found["versions"] else 0
        return planning.report(found["project"], tasks, slots, flags, found["questions"], version, today())

    def table(self, project_id: str) -> str:
        _, tasks, slots = self._parts(project_id)
        return planning.table(tasks, slots)

    # Life cycle

    def start(self) -> None:
        self.store.recover()
        if self.settings.samples and self.store.once("seeded"):
            self.seed()

    def seed(self) -> None:
        """Two made-up projects, read from recorded AI replies: one already under way and one new brief."""
        for item in data("examples.json"):
            start = planning.next_working(today() + timedelta(days=item["starts_in"]), set())
            project_id = self.add_project(item["name"], item["client"], start, item["brief"], [], None, "", True)
            if item.get("under_way"):
                self._get_going(project_id, item, start)

    def _get_going(self, project_id: str, item: dict[str, Any], start: date) -> None:
        """Practice progress for the first example, so risks and the report have something to show."""
        store = self.store
        store.approve(project_id, 0)
        promised = planning.add_working(start, item["promised_after"], set()).isoformat()
        store.set_dates(project_id, 0, start.isoformat(), promised, [])
        tasks = [task for task in store.load(project_id)["tasks"] if task["state"] == "in"]
        for index, status in enumerate(item["under_way"]):
            if index < len(tasks) and status != "todo":
                revision = store.load(project_id)["project"]["revision"]
                since = planning.add_working(start, 1, set()) if status == "blocked" else today()
                store.set_status(project_id, tasks[index]["id"], revision, status, min(since, today()))
        self.add_meeting(project_id, item["meeting"]["title"], item["meeting"]["notes"], None, "")

    def close(self) -> None:
        self.models.close()
