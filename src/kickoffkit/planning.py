"""Dates, risks, changes and reports. All of it is plain code: the same records always give the same answer."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

MAX_DAYS = 200
BLOCKED_DAYS = 3
BIG_TASK = 10


class Loop(ValueError):
    """Tasks that wait for each other. The message names them."""


@dataclass(frozen=True)
class Slot:
    start: date
    finish: date
    critical: bool  # a delay here moves the end date


def next_working(day: date, holidays: set[date]) -> date:
    while day.weekday() >= 5 or day in holidays:
        day += timedelta(days=1)
    return day


def add_working(day: date, count: int, holidays: set[date]) -> date:
    """The working day that is `count` working days after this one."""
    day = next_working(day, holidays)
    for _ in range(count):
        day = next_working(day + timedelta(days=1), holidays)
    return day


def working_between(first: date, last: date, holidays: set[date]) -> int:
    """Working days after the first day, up to and including the last."""
    span = (last - first).days
    return sum(
        (first + timedelta(days=step)).weekday() < 5 and first + timedelta(days=step) not in holidays
        for step in range(1, span + 1)
    )


def in_order(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every task after the ones it needs. Refuses loops."""
    left, done, result = {task["id"]: task for task in tasks}, set[str](), []
    while left:
        ready = [task for task in left.values() if all(need in done or need not in left for need in task["needs"])]
        if not ready:
            raise Loop(f"These tasks wait for each other: {_loop(left)}")
        for task in ready:
            result.append(left.pop(task["id"]))
            done.add(task["id"])
    return result


def _loop(left: dict[str, dict[str, Any]]) -> str:
    path, seen = [next(iter(left))], set[str]()
    while path[-1] not in seen:
        seen.add(path[-1])
        path.append(next(need for need in left[path[-1]]["needs"] if need in left))
    return " → ".join(left[item]["title"] for item in reversed(path[path.index(path[-1]) :]))


def schedule(tasks: list[dict[str, Any]], start: date, holidays: set[date]) -> dict[str, Slot]:
    """The earliest dates for each task, and which ones the end date depends on."""
    if not tasks:
        return {}
    ordered = in_order(tasks)
    first = next_working(start, holidays)
    begins: dict[str, date] = {}
    ends: dict[str, date] = {}
    for task in ordered:
        after = [ends[need] for need in task["needs"] if need in ends]
        begins[task["id"]] = add_working(max(after), 1, holidays) if after else first
        ends[task["id"]] = add_working(begins[task["id"]], task["days"] - 1, holidays)
    last, critical = max(ends.values()), set[str]()
    for task in reversed(ordered):
        followers = [item for item in ordered if task["id"] in item["needs"]]
        tight = any(
            item["id"] in critical and begins[item["id"]] == add_working(ends[task["id"]], 1, holidays)
            for item in followers
        )
        if ends[task["id"]] == last or tight:
            critical.add(task["id"])
    return {key: Slot(begins[key], ends[key], key in critical) for key in begins}


def moved(before: dict[str, Slot], after: dict[str, Slot], titles: dict[str, str]) -> list[dict[str, str]]:
    return [
        {"title": titles[key], "from": before[key].finish.isoformat(), "to": slot.finish.isoformat()}
        for key, slot in after.items()
        if key in before and (before[key].start, before[key].finish) != (slot.start, slot.finish)
    ]


# Risks come from written rules only


def risks(
    project: dict[str, Any], tasks: list[dict[str, Any]], slots: dict[str, Slot], open_questions: int, today: date
) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    holidays = {date.fromisoformat(day) for day in project["holidays"]}

    def flag(level: str, title: str, why: str) -> None:
        found.append({"level": level, "title": title, "why": why})

    left = any(task["status"] != "done" for task in tasks)
    if left and project["promised"] and date.fromisoformat(project["promised"]) < today:
        flag("high", "The promised date has passed", "Agree a new date with the client")
    if left and slots and max(slot.finish for slot in slots.values()) < today:
        flag("high", "The planned finish has passed", "Update the estimates or the start date to get a new forecast")
    if (
        project["promised"]
        and slots
        and (end := max(slot.finish for slot in slots.values())) > date.fromisoformat(project["promised"])
    ):
        flag(
            "high",
            "The forecast is later than the promised date",
            f"Forecast {_day(end)}, promised {_day(date.fromisoformat(project['promised']))}",
        )
    for task in tasks:
        slot, title = slots[task["id"]], task["title"]
        if task["status"] == "blocked" and task["blocked_since"]:
            days = working_between(date.fromisoformat(task["blocked_since"]), today, holidays)
            if days >= BLOCKED_DAYS:
                flag("high" if slot.critical else "medium", f"{title}: blocked", f"Blocked for {days} working days")
        if task["status"] != "done" and slot.finish < today:
            flag("high" if slot.critical else "medium", f"{title}: late", f"Planned to finish {_day(slot.finish)}")
        if not task["owner"] and task["status"] != "done" and slot.start <= add_working(today, 5, holidays):
            flag("medium", f"{title}: no owner", f"Starts {_day(slot.start)}")
        if task["days"] > BIG_TASK:
            flag("low", f"{title}: hard to track", f"{task['days']} days. Split it into smaller tasks.")
    if open_questions:
        flag(
            "medium",
            f"{open_questions} open question{'s' if open_questions != 1 else ''} for the client",
            "The plan rests on answers you don't have yet",
        )
    return sorted(found, key=lambda item: ("high", "medium", "low").index(item["level"]))


# Versions


def snapshot(
    project: dict[str, Any], tasks: list[dict[str, Any]], requirements: list[dict[str, Any]]
) -> dict[str, Any]:
    """What an approval covers. Progress is left out, because finishing a task doesn't change the plan."""
    return {
        "start": project["start"], "promised": project["promised"], "holidays": project["holidays"],
        "requirements": [{"id": item["id"], "text": item["text"]} for item in requirements],
        "tasks": [{key: task[key] for key in ("id", "title", "days", "owner")} | {"needs": sorted(task["needs"])} for task in tasks],
    }  # fmt: skip


def differences(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    said = [
        f"{label}: {old[key] or 'none'} → {new[key] or 'none'}"
        for key, label in (("start", "Start date"), ("promised", "Promised date"))
        if old[key] != new[key]
    ]
    if old["holidays"] != new["holidays"]:
        said.append("Days off changed")
    said += _changes("Requirement", "text", old["requirements"], new["requirements"], [])
    names = {task["id"]: task["title"] for task in [*old["tasks"], *new["tasks"]]}
    return said + _changes(
        "Task",
        "title",
        old["tasks"],
        new["tasks"],
        [("days", "days"), ("owner", "owner"), ("needs", "waits for")],
        names,
    )


def _changes(
    kind: str,
    title: str,
    old: list[dict[str, Any]],
    new: list[dict[str, Any]],
    fields: list[tuple[str, str]],
    names: dict[str, str] | None = None,
) -> list[str]:
    before, after, said = {item["id"]: item for item in old}, {item["id"]: item for item in new}, []

    def show(value: Any) -> str:
        return (
            ", ".join(sorted((names or {}).get(item, "a removed task") for item in value)) or "nothing"
            if isinstance(value, list)
            else str(value or "nobody")
        )

    said += [f"{kind} added: {after[key][title]}" for key in after if key not in before]
    said += [f"{kind} removed: {before[key][title]}" for key in before if key not in after]
    for key in before.keys() & after.keys():
        if before[key][title] != after[key][title]:
            said.append(f"{kind} renamed: {before[key][title]} → {after[key][title]}")
        said += [
            f"{after[key][title]}: {label} {show(before[key][field])} → {show(after[key][field])}"
            for field, label in fields
            if before[key][field] != after[key][field]
        ]
    return sorted(said)


# Reports


def _day(value: date) -> str:
    return f"{value.strftime('%b')} {value.day}, {value.year}"


def _line(text: str) -> str:
    """One line of plain text inside Markdown, so a title can't add headings, links or HTML."""
    text = " ".join(text.split()).replace("://", ":\u200b//")
    return "".join(f"\\{char}" if char in "\\`*_[]<>#|~&" else char for char in text)


def report(
    project: dict[str, Any],
    tasks: list[dict[str, Any]],
    slots: dict[str, Slot],
    flags: list[dict[str, str]],
    questions: list[dict[str, Any]],
    version: int,
    today: date,
) -> str:
    done = [task for task in tasks if task["status"] == "done"]
    soon = add_working(today, 5, {date.fromisoformat(day) for day in project["holidays"]})
    lines = [f"# {_line(project['name'])}: status on {_day(today)}", "", f"Client: {_line(project['client'])}", ""]
    lines += [
        f"- {len(done)} of {len(tasks)} tasks are done.",
        f"- The approved plan is version {version}." if version else "- No plan has been approved yet.",
    ]
    if slots:
        lines.append(
            f"- Forecast finish: {_day(max(slot.finish for slot in slots.values()))}. This is worked out from the estimates and isn't a promise."
        )
    lines.append(
        f"- Promised date: {_day(date.fromisoformat(project['promised'])) if project['promised'] else 'none agreed'}."
    )
    groups = [
        ("Done", done),
        ("In progress", [task for task in tasks if task["status"] == "doing"]),
        ("Blocked", [task for task in tasks if task["status"] == "blocked"]),
        (
            "Next five working days",
            [task for task in tasks if task["status"] == "todo" and slots[task["id"]].start <= soon],
        ),
    ]
    for title, rows in groups:
        lines += ["", f"## {title}", ""]
        lines += [
            f"- {_line(task['title'])} ({_line(task['owner']) or 'no owner'}, planned to finish {_day(slots[task['id']].finish)})"
            for task in rows
        ] or ["- None"]
    lines += ["", "## Risks", ""] + (
        [f"- {_line(item['title'])}. {_line(item['why'])}" for item in flags] or ["- None found"]
    )
    waiting = [item for item in questions if item["state"] == "open"]
    lines += ["", "## Waiting for the client", ""] + ([f"- {_line(item['text'])}" for item in waiting] or ["- Nothing"])
    return "\n".join(lines) + "\n"


def safe_cell(value: object) -> str:
    """Spreadsheets run cells that begin like a formula, so those get a leading apostrophe."""
    text = str(value)
    return f"'{text}" if text.lstrip()[:1] in {"=", "+", "-", "@"} or text[:1] in {"\t", "\r", "\n"} else text


def table(tasks: list[dict[str, Any]], slots: dict[str, Slot]) -> str:
    names, out = {task["id"]: task["title"] for task in tasks}, io.StringIO()
    writer = csv.writer(out, quoting=csv.QUOTE_ALL)
    writer.writerow(
        ["Task", "Owner", "Status", "Working days", "Forecast start", "Forecast finish", "Waits for", "Source"]
    )
    for task in tasks:
        slot, source = (
            slots[task["id"]],
            task["quote"] or {"person": "Added by a person", "meeting": "From a meeting"}.get(task["origin"], ""),
        )
        row = [
            task["title"],
            task["owner"],
            task["status"],
            task["days"],
            slot.start,
            slot.finish,
            "; ".join(names[need] for need in task["needs"]),
            source,
        ]
        writer.writerow([safe_cell(item) for item in row])
    return "\ufeff" + out.getvalue()
