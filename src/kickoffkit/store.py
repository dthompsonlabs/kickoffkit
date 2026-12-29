"""Projects, plans, versions and suggestions. Every change to a plan happens here, inside one transaction."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from kickoffkit.database import Conflict, Database, NotFound, new_id, now
from kickoffkit.planning import Loop, differences, in_order, snapshot
from kickoffkit.quotes import alike, sentence
from kickoffkit.reader import TOPICS

MAX_TASKS = 150
MAX_PROJECTS = 200
SCHEMA = """
CREATE TABLE IF NOT EXISTS project (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, client TEXT NOT NULL, start TEXT NOT NULL, promised TEXT NOT NULL DEFAULT '',
  holidays TEXT NOT NULL DEFAULT '[]', revision INTEGER NOT NULL DEFAULT 0, example INTEGER NOT NULL DEFAULT 0,
  brief TEXT NOT NULL, breaks TEXT NOT NULL, place TEXT, model TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('reading', 'ready', 'failed')), problem TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS requirement (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES project ON DELETE CASCADE, text TEXT NOT NULL, quote TEXT NOT NULL,
  places TEXT NOT NULL, origin TEXT NOT NULL, state TEXT NOT NULL CHECK (state IN ('in', 'unproven', 'out'))
);
CREATE TABLE IF NOT EXISTS task (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES project ON DELETE CASCADE, title TEXT NOT NULL, days INTEGER NOT NULL,
  owner TEXT NOT NULL, quote TEXT NOT NULL, places TEXT NOT NULL, origin TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('in', 'unproven', 'out')),
  status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'doing', 'blocked', 'done')), blocked_since TEXT
);
CREATE TABLE IF NOT EXISTS needs (
  task_id TEXT NOT NULL REFERENCES task ON DELETE CASCADE, other_id TEXT NOT NULL REFERENCES task ON DELETE CASCADE,
  PRIMARY KEY (task_id, other_id), CHECK (task_id != other_id)
);
CREATE TABLE IF NOT EXISTS question (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES project ON DELETE CASCADE, topic TEXT NOT NULL, text TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('open', 'answered')), answer TEXT NOT NULL, places TEXT NOT NULL, origin TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS version (
  project_id TEXT NOT NULL REFERENCES project ON DELETE CASCADE, number INTEGER NOT NULL, content TEXT NOT NULL, at TEXT NOT NULL,
  changes TEXT NOT NULL, PRIMARY KEY (project_id, number)
);
CREATE TABLE IF NOT EXISTS meeting (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES project ON DELETE CASCADE, title TEXT NOT NULL, notes TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('reading', 'ready', 'failed')), problem TEXT NOT NULL DEFAULT '', at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS suggestion (
  id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meeting ON DELETE CASCADE, task_id TEXT REFERENCES task ON DELETE CASCADE,
  kind TEXT NOT NULL, days INTEGER NOT NULL, text TEXT NOT NULL, quote TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'accepted', 'refused'))
);
CREATE TABLE IF NOT EXISTS mark (name TEXT PRIMARY KEY);
"""


def _project(db: sqlite3.Connection, project_id: str) -> dict[str, Any]:
    row = db.execute("SELECT * FROM project WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise NotFound("That project does not exist")
    return dict(row) | {"holidays": json.loads(row["holidays"]), "breaks": json.loads(row["breaks"])}


def _tasks(db: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        dict(row) | {"places": json.loads(row["places"]), "needs": []}
        for row in db.execute("SELECT * FROM task WHERE project_id = ? ORDER BY rowid", (project_id,))
    ]
    by_id = {row["id"]: row for row in rows}
    links = db.execute(
        "SELECT n.* FROM needs n JOIN task t ON t.id = n.task_id WHERE t.project_id = ? ORDER BY n.rowid", (project_id,)
    )
    for link in links:
        if by_id[link["other_id"]]["state"] == "in":
            by_id[link["task_id"]]["needs"].append(link["other_id"])
    return rows


def _requirements(db: sqlite3.Connection, project_id: str) -> list[dict[str, Any]]:
    rows = db.execute("SELECT * FROM requirement WHERE project_id = ? ORDER BY rowid", (project_id,))
    return [dict(row) | {"places": json.loads(row["places"])} for row in rows]


def _kept(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [row for row in rows if row["state"] == "in"]


def _content(db: sqlite3.Connection, project: dict[str, Any]) -> dict[str, Any]:
    return snapshot(project, _kept(_tasks(db, project["id"])), _kept(_requirements(db, project["id"])))


class Store:
    def __init__(self, folder: Path) -> None:
        self.db = Database(folder, SCHEMA)

    def once(self, name: str) -> bool:
        with self.db.connect(write=True) as db:
            return bool(db.execute("INSERT INTO mark (name) VALUES (?) ON CONFLICT DO NOTHING", (name,)).rowcount)

    def recover(self) -> None:
        """Reading stops when the app closes. Say so instead of showing it as still running."""
        text = "KickoffKit closed before the AI finished. Try again."
        with self.db.connect(write=True) as db:
            db.execute("UPDATE project SET state = 'failed', problem = ? WHERE state = 'reading'", (text,))
            db.execute("UPDATE meeting SET state = 'failed', problem = ? WHERE state = 'reading'", (text,))

    # Projects

    def add_project(
        self,
        name: str,
        client: str,
        start: str,
        text: str,
        breaks: list[int],
        place: str | None,
        model: str,
        example: bool = False,
    ) -> str:
        identity = new_id()
        with self.db.connect(write=True) as db:
            if db.execute("SELECT count(*) FROM project").fetchone()[0] >= MAX_PROJECTS:
                raise Conflict(f"There can be {MAX_PROJECTS} projects. Delete one first.")
            db.execute(
                "INSERT INTO project (id, name, client, start, brief, breaks, place, model, example, state, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'reading', ?)",
                (identity, name, client, start, text, json.dumps(breaks), place, model, int(example), now()),
            )
        return identity

    def read_again(self, project_id: str, place: str | None, model: str) -> None:
        with self.db.connect(write=True) as db:
            if _project(db, project_id)["state"] != "failed":
                raise Conflict("This brief was already read")
            db.execute(
                "UPDATE project SET state = 'reading', problem = '', place = ?, model = ? WHERE id = ?",
                (place, model, project_id),
            )

    def save_draft(self, project_id: str, draft: dict[str, Any]) -> None:
        with self.db.connect(write=True) as db:
            row = db.execute("SELECT state FROM project WHERE id = ?", (project_id,)).fetchone()
            if row is None or row["state"] != "reading":
                return  # deleted while the AI was working
            for item in draft["requirements"]:
                state = "in" if item["proven"] else "unproven"
                db.execute(
                    "INSERT INTO requirement VALUES (?, ?, ?, ?, ?, 'brief', ?)",
                    (new_id(), project_id, item["text"], item["quote"], json.dumps(item["places"]), state),
                )
            ids = [new_id() for _ in draft["tasks"]]
            for identity, item in zip(ids, draft["tasks"], strict=True):
                db.execute(
                    "INSERT INTO task (id, project_id, title, days, owner, quote, places, origin, state) VALUES (?, ?, ?, ?, ?, ?, ?, 'brief', ?)",
                    (identity, project_id, item["title"], item["days"], item["owner"], item["quote"], json.dumps(item["places"]),
                     "in" if item["proven"] else "unproven"),
                )  # fmt: skip
            links = [
                (identity, ids[need])
                for identity, item in zip(ids, draft["tasks"], strict=True)
                for need in item["after"]
            ]
            db.executemany("INSERT INTO needs VALUES (?, ?)", links)
            text = _project(db, project_id)["brief"]
            for topic, found in draft["answers"].items():
                state, answer = ("answered", sentence(text, found[0])) if found else ("open", "")
                db.execute(
                    "INSERT INTO question VALUES (?, ?, ?, ?, ?, ?, ?, 'brief')",
                    (new_id(), project_id, topic, TOPICS[topic][1], state, answer, json.dumps(found)),
                )
            db.execute("UPDATE project SET state = 'ready' WHERE id = ?", (project_id,))

    def fail(self, table: str, identity: str, problem: str) -> None:
        sql = {
            "project": "UPDATE project SET state = 'failed', problem = ? WHERE id = ?",
            "meeting": "UPDATE meeting SET state = 'failed', problem = ? WHERE id = ?",
        }
        with self.db.connect(write=True) as db:
            db.execute(sql[table], (problem, identity))

    def projects(self) -> list[dict[str, Any]]:
        with self.db.connect() as db:
            return [
                _project(db, row["id"])
                for row in db.execute("SELECT id FROM project ORDER BY created_at DESC, rowid DESC").fetchall()
            ]

    def remove_project(self, project_id: str) -> None:
        with self.db.connect(write=True) as db:
            _project(db, project_id)
            db.execute("DELETE FROM project WHERE id = ?", (project_id,))
        with self.db.connect() as db:
            db.execute("COMMIT")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    def load(self, project_id: str) -> dict[str, Any]:
        with self.db.connect() as db:
            project = _project(db, project_id)
            versions = [dict(row) | {"changes": json.loads(row["changes"])} for row in db.execute(
                "SELECT number, at, changes FROM version WHERE project_id = ? ORDER BY number DESC", (project_id,))]  # fmt: skip
            latest = db.execute(
                "SELECT content FROM version WHERE project_id = ? ORDER BY number DESC LIMIT 1", (project_id,)
            ).fetchone()
            questions = [dict(row) | {"places": json.loads(row["places"])} for row in db.execute(
                "SELECT * FROM question WHERE project_id = ? ORDER BY rowid", (project_id,))]  # fmt: skip
            changes = differences(json.loads(latest["content"]), _content(db, project)) if latest else []
            return {
                "project": project, "tasks": _tasks(db, project_id), "requirements": _requirements(db, project_id), "questions": questions,
                "versions": versions, "changes": changes,
            }  # fmt: skip

    # Changing a plan

    @staticmethod
    def _claim(db: sqlite3.Connection, project_id: str, revision: int) -> dict[str, Any]:
        """Every change names the revision it was made from, so two open windows can't overwrite each other."""
        project = _project(db, project_id)
        if project["state"] != "ready":
            raise Conflict("The brief hasn't been read yet")
        if project["revision"] != revision:
            raise Conflict("This plan changed in another window. It has been reloaded, so check it and try again.")
        db.execute("UPDATE project SET revision = revision + 1 WHERE id = ?", (project_id,))
        return project

    @staticmethod
    def _task(db: sqlite3.Connection, project_id: str, task_id: str) -> sqlite3.Row:
        row: sqlite3.Row | None = db.execute(
            "SELECT * FROM task WHERE id = ? AND project_id = ?", (task_id, project_id)
        ).fetchone()
        if row is None:
            raise NotFound("That task does not exist")
        return row

    def set_dates(self, project_id: str, revision: int, start: str, promised: str, holidays: list[str]) -> None:
        with self.db.connect(write=True) as db:
            self._claim(db, project_id, revision)
            db.execute(
                "UPDATE project SET start = ?, promised = ?, holidays = ? WHERE id = ?",
                (start, promised, json.dumps(sorted(set(holidays))), project_id),
            )

    def add_task(
        self,
        project_id: str,
        revision: int,
        title: str,
        days: int,
        owner: str,
        needs: list[str],
        origin: str = "person",
        quote: str = "",
    ) -> str:
        with self.db.connect(write=True) as db:
            self._claim(db, project_id, revision)
            return self._insert_task(db, project_id, title, days, owner, needs, origin, quote)

    def _insert_task(
        self,
        db: sqlite3.Connection,
        project_id: str,
        title: str,
        days: int,
        owner: str,
        needs: list[str],
        origin: str,
        quote: str,
    ) -> str:
        if db.execute("SELECT count(*) FROM task WHERE project_id = ?", (project_id,)).fetchone()[0] >= MAX_TASKS:
            raise Conflict(f"A plan can have {MAX_TASKS} tasks")
        identity = new_id()
        db.execute(
            "INSERT INTO task (id, project_id, title, days, owner, quote, places, origin, state) VALUES (?, ?, ?, ?, ?, ?, '[]', ?, 'in')",
            (identity, project_id, title, days, owner, quote, origin),
        )
        self._set_needs(db, project_id, identity, needs)
        return identity

    def _set_needs(self, db: sqlite3.Connection, project_id: str, task_id: str, needs: list[str]) -> None:
        if task_id in needs:
            raise Conflict("A task can't wait for itself")
        for need in needs:
            if self._task(db, project_id, need)["state"] != "in":
                raise Conflict("A task can only wait for tasks in the plan")
        db.execute(
            "DELETE FROM needs WHERE task_id = ? AND other_id IN (SELECT id FROM task WHERE state = 'in')", (task_id,)
        )
        db.executemany("INSERT INTO needs VALUES (?, ?)", [(task_id, need) for need in dict.fromkeys(needs)])
        self._no_loops(db, project_id)

    @staticmethod
    def _no_loops(db: sqlite3.Connection, project_id: str) -> None:
        try:
            in_order(_kept(_tasks(db, project_id)))
        except Loop as error:
            raise Conflict(str(error)) from None

    def change_task(
        self, project_id: str, task_id: str, revision: int, title: str, days: int, owner: str, needs: list[str]
    ) -> None:
        with self.db.connect(write=True) as db:
            self._claim(db, project_id, revision)
            self._task(db, project_id, task_id)
            db.execute("UPDATE task SET title = ?, days = ?, owner = ? WHERE id = ?", (title, days, owner, task_id))
            self._set_needs(db, project_id, task_id, needs)

    def set_status(self, project_id: str, task_id: str, revision: int, status: str, today: date) -> None:
        with self.db.connect(write=True) as db:
            self._claim(db, project_id, revision)
            self._status(db, self._task(db, project_id, task_id), status, today)

    @staticmethod
    def _status(db: sqlite3.Connection, task: sqlite3.Row, status: str, today: date) -> None:
        since = (task["blocked_since"] or today.isoformat()) if status == "blocked" else None
        db.execute("UPDATE task SET status = ?, blocked_since = ? WHERE id = ?", (status, since, task["id"]))

    def place_item(self, project_id: str, kind: str, item_id: str, revision: int, include: bool) -> None:
        """Puts an item in the plan or takes it out. Taking it out keeps it, so the choice can be undone."""
        with self.db.connect(write=True) as db:
            self._claim(db, project_id, revision)
            state = "in" if include else "out"
            if kind == "task":
                self._task(db, project_id, item_id)
                db.execute("UPDATE task SET state = ? WHERE id = ?", (state, item_id))
                self._no_loops(db, project_id)
            elif not db.execute(
                "UPDATE requirement SET state = ? WHERE id = ? AND project_id = ?", (state, item_id, project_id)
            ).rowcount:
                raise NotFound("That requirement does not exist")

    def answer(self, project_id: str, question_id: str, revision: int, answer: str) -> None:
        with self.db.connect(write=True) as db:
            self._claim(db, project_id, revision)
            state = "answered" if answer else "open"
            sql = "UPDATE question SET answer = ?, state = ?, places = '[]', origin = 'person' WHERE id = ? AND project_id = ?"
            if not db.execute(sql, (answer, state, question_id, project_id)).rowcount:
                raise NotFound("That question does not exist")

    def approve(self, project_id: str, revision: int) -> int:
        """Saves the plan as a numbered version. Approving the same plan again gives the same number."""
        with self.db.connect(write=True) as db:
            project = _project(db, project_id)
            if project["state"] != "ready" or project["revision"] != revision:
                raise Conflict("This plan changed in another window. It has been reloaded, so check it and try again.")
            content = _content(db, project)
            if not content["tasks"]:
                raise Conflict("Add at least one task first")
            row = db.execute(
                "SELECT number, content FROM version WHERE project_id = ? ORDER BY number DESC LIMIT 1", (project_id,)
            ).fetchone()
            changes = differences(json.loads(row["content"]), content) if row else []
            if row and not changes:
                return int(row["number"])
            number = row["number"] + 1 if row else 1
            db.execute(
                "INSERT INTO version VALUES (?, ?, ?, ?, ?)",
                (project_id, number, json.dumps(content), now(), json.dumps(changes)),
            )
            return int(number)

    # Meetings

    def add_meeting(self, project_id: str, title: str, notes: str) -> tuple[str, list[dict[str, Any]]]:
        identity = new_id()
        with self.db.connect(write=True) as db:
            if _project(db, project_id)["state"] != "ready":
                raise Conflict("The brief hasn't been read yet")
            db.execute(
                "INSERT INTO meeting (id, project_id, title, notes, state, at) VALUES (?, ?, ?, ?, 'reading', ?)",
                (identity, project_id, title, notes, now()),
            )
            return identity, _kept(_tasks(db, project_id))

    def save_suggestions(self, meeting_id: str, rows: list[dict[str, Any]], tasks: list[dict[str, Any]]) -> None:
        with self.db.connect(write=True) as db:
            if not db.execute(
                "UPDATE meeting SET state = 'ready' WHERE id = ? AND state = 'reading'", (meeting_id,)
            ).rowcount:
                return
            for row in rows:
                task_id = tasks[row["number"] - 1]["id"] if row["number"] else None
                if task_id and not db.execute("SELECT 1 FROM task WHERE id = ?", (task_id,)).fetchone():
                    continue
                db.execute(
                    "INSERT INTO suggestion (id, meeting_id, task_id, kind, days, text, quote) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (new_id(), meeting_id, task_id, row["kind"], row["days"], row["text"], row["quote"]),
                )

    def meetings(self, project_id: str) -> list[dict[str, Any]]:
        with self.db.connect() as db:
            _project(db, project_id)
            tasks = _kept(_tasks(db, project_id))
            names = {task["id"]: task for task in tasks}
            found = [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM meeting WHERE project_id = ? ORDER BY at DESC, rowid DESC", (project_id,)
                )
            ]
            for meeting in found:
                meeting["suggestions"] = []
                for row in db.execute("SELECT * FROM suggestion WHERE meeting_id = ? ORDER BY rowid", (meeting["id"],)):
                    task = names.get(row["task_id"])
                    twin = next(
                        (
                            item["title"]
                            for item in tasks
                            if row["kind"] == "new_task" and alike(row["text"], item["title"])
                        ),
                        "",
                    )
                    meeting["suggestions"].append(
                        dict(row)
                        | {"task": task["title"] if task else "", "days_now": task["days"] if task else 0, "like": twin}
                    )
            return found

    def decide(self, project_id: str, suggestion_id: str, revision: int, accept: bool, today: date) -> None:
        with self.db.connect(write=True) as db:
            row = db.execute(
                "SELECT s.* FROM suggestion s JOIN meeting m ON m.id = s.meeting_id WHERE s.id = ? AND m.project_id = ?",
                (suggestion_id, project_id),
            ).fetchone()
            if row is None:
                raise NotFound("That suggestion does not exist")
            if row["state"] != "waiting":
                raise Conflict("This suggestion was already decided")
            self._claim(db, project_id, revision)
            db.execute(
                "UPDATE suggestion SET state = ? WHERE id = ?", ("accepted" if accept else "refused", suggestion_id)
            )
            if not accept:
                return
            if row["kind"] == "new_task":
                self._insert_task(db, project_id, row["text"][:200], 1, "", [], "meeting", row["quote"])
                return
            task = self._task(db, project_id, row["task_id"])
            if task["state"] != "in":
                raise Conflict("That task is no longer in the plan")
            if row["kind"] == "estimate":
                db.execute("UPDATE task SET days = ? WHERE id = ?", (row["days"], task["id"]))
            else:
                self._status(db, task, row["kind"], today)
