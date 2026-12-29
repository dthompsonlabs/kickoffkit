from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from kickoffkit.app import create_app
from kickoffkit.config import Settings
from kickoffkit.kit import Kit
from kickoffkit.models import Models

Handler = Callable[[httpx.Request], httpx.Response]
BRIEF = """Fern Dental needs a new website. Patients must book visits online.
The site has to show our opening hours. Mia Chen will write the text by May 3, 2027.
We can spend $4,000. Patients must book visits online."""
TOPICS = ("deadline", "budget", "decision_maker", "acceptance", "access", "content", "users", "support")


def answer(content: Any) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}, "finish_reason": "stop"}]})


def draft(**changes: Any) -> dict[str, Any]:
    """A sensible AI answer for the brief above, with one made-up requirement and one made-up owner."""
    tasks = [
        {
            "title": "Write the text",
            "quote": "Mia Chen will write the text",
            "days": 3,
            "owner": "Mia Chen",
            "after": [],
        },
        {
            "title": "Build the booking page",
            "quote": "Patients must book visits online",
            "days": 5,
            "owner": "Bob Smith",
            "after": [1, 2, 9],
        },
        {"title": "Launch the site", "quote": "Fern Dental needs a new website.", "days": 1, "owner": "", "after": [2]},
    ]
    needs = [
        {"text": "Online booking", "quote": "\u201cpatients must  book visits online\u201d"},
        {"text": "A mobile app", "quote": "We also want an app for phones."},
    ]
    answers = dict.fromkeys(TOPICS, "") | {"budget": "$4,000", "deadline": "It must be ready by June 1."}
    return {"requirements": needs, "tasks": tasks, "answers": answers} | changes


def helpful(request: httpx.Request) -> httpx.Response:
    if request.method == "GET":
        return httpx.Response(200, json={"data": [{"id": "small-model"}]})
    system = json.loads(request.content)["messages"][0]["content"]
    if system.startswith("You help"):
        return answer(draft())
    return answer({"suggestions": [
        {"kind": "new_task", "number": 0, "days": 0, "text": "Launch the new site", "quote": "we should launch the new site"},
        {"kind": "estimate", "number": 1, "days": 6, "text": "Longer", "quote": "the text needs six days"},
        {"kind": "done", "number": 2, "days": 0, "text": "Finished", "quote": "words that are not in the notes"},
        {"kind": "done", "number": 40, "days": 0, "text": "No such task", "quote": "we should launch the new site"},
        {"kind": "blocked", "number": 2, "days": 0, "text": "No access", "quote": "booking is stuck"},
    ]})  # fmt: skip


NOTES = "Mia said the text needs six days. Also, we should launch the new site. For now, booking is stuck."


@pytest.fixture
def make_kit(tmp_path: Path) -> Iterator[Callable[..., Kit]]:
    made: list[Kit] = []

    def build(handler: Handler = helpful, folder: str = "data", samples: bool = False) -> Kit:
        settings = Settings(_env_file=None, data_dir=tmp_path / folder, samples=samples)
        kit = Kit(settings, Models(settings, httpx.MockTransport(handler)))
        made.append(kit)
        return kit

    yield build
    for kit in made:
        kit.close()


@pytest.fixture
def kit(make_kit: Callable[..., Kit]) -> Kit:
    return make_kit()


@pytest.fixture
def client(kit: Kit) -> Iterator[TestClient]:
    with TestClient(create_app(kit.settings, kit), base_url="http://127.0.0.1:4301") as value:
        yield value


def settle(read: Callable[[], str]) -> str:
    """Waits for the AI step that runs in the background."""
    for _ in range(300):
        if (state := read()) != "reading":
            return state
        time.sleep(0.01)
    raise AssertionError("The AI step never ended")
