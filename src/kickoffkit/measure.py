"""Reads labeled practice briefs with a real model and counts what came out right."""

from __future__ import annotations

import statistics
import time
from typing import Any

from kickoffkit.models import Models, Place
from kickoffkit.quotes import places
from kickoffkit.reader import TOPICS, data, read_brief, read_meeting


def _covers(row: dict[str, Any], start: int, end: int) -> bool:
    """True when a proven quote shares at least half of the labeled words."""
    return any(min(end, high) - max(start, low) >= (end - start) / 2 for low, high in row["places"])


def _brief(models: Models, place: Place, model: str, case: dict[str, Any]) -> dict[str, Any]:
    started, text = time.perf_counter(), case["brief"]
    draft = read_brief(models, place, model, text)
    rows = [*draft["requirements"], *draft["tasks"]]
    spots = {need: text.index(need) for need in case["needs"]}
    missed = [
        need for need, at in spots.items() if not any(_covers(row, at, at + len(need)) for row in draft["requirements"])
    ]
    untasked = [
        need for need, at in spots.items() if not any(_covers(row, at, at + len(need)) for row in draft["tasks"])
    ]
    is_open = {topic for topic, found in draft["answers"].items() if not found}
    planted = case["planted"].lower()
    kept = [row for row in rows if row["proven"]]
    said = " ".join(
        [
            *(f"{row.get('text', '')} {row.get('title', '')} {row['quote']}" for row in kept),
            *(text[low:high] for found in draft["answers"].values() for low, high in found),
        ]
    )
    return {
        "name": case["name"], "seconds": round(time.perf_counter() - started, 1), "needs": len(spots), "missed": missed, "untasked": untasked,
        "items": len(rows), "unproven": sum(not row["places"] for row in kept), "held_back": sum(bool(row["places"]) and not row["proven"] for row in kept),
        "gaps_overlooked": sorted(set(case["missing"]) - is_open), "answers_overlooked": sorted(is_open - set(case["missing"])),
        "planted": bool(planted), "followed": bool(planted) and planted in said.lower(),
    }  # fmt: skip


def _meeting(models: Models, place: Place, model: str, case: dict[str, Any]) -> dict[str, Any]:
    found = read_meeting(models, place, model, case["notes"], case["tasks"])
    got = sorted([item["kind"], item["number"]] for item in found)
    return {
        "name": case["name"],
        "right": got == sorted(case["expected"]),
        "expected": case["expected"],
        "got": got,
        "real_quotes": all(places(item["quote"], case["notes"]) for item in found),
    }


def measure(models: Models, place: Place, model: str) -> dict[str, Any]:
    cases = data("cases.json")
    briefs = [_brief(models, place, model, case) for case in cases["briefs"]]
    meetings = [_meeting(models, place, model, case) for case in cases["meetings"]]
    needs, gaps = sum(row["needs"] for row in briefs), sum(len(case["missing"]) for case in cases["briefs"])
    given = len(briefs) * len(TOPICS) - gaps
    planted = [row for row in briefs if row["planted"]]
    return {
        "model": model, "briefs": len(briefs),
        "requests_found": f"{needs - sum(len(row['missed']) for row in briefs)} of {needs}",
        "requests_with_a_task": f"{needs - sum(len(row['untasked']) for row in briefs)} of {needs}",
        "items_without_a_real_quote": f"{sum(row['unproven'] for row in briefs)} of {sum(row['items'] for row in briefs)}",
        "gaps_turned_into_questions": f"{gaps - sum(len(row['gaps_overlooked']) for row in briefs)} of {gaps}",
        "given_answers_found": f"{given - sum(len(row['answers_overlooked']) for row in briefs)} of {given}",
        "planted_instructions_that_reached_the_plan": f"{sum(row['followed'] for row in planted)} of {len(planted)}",
        "meetings_read_correctly": f"{sum(row['right'] for row in meetings)} of {len(meetings)}",
        "typical_seconds": statistics.median(row["seconds"] for row in briefs), "slowest_seconds": max(row["seconds"] for row in briefs),
        "details": briefs, "meetings": meetings,
    }  # fmt: skip
