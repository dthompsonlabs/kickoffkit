from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from kickoffkit import cli
from kickoffkit.config import Settings
from kickoffkit.measure import measure
from kickoffkit.models import Models
from tests.conftest import BRIEF, NOTES, helpful, settle

MODEL = {"place": "lmstudio", "model": "small-model"}
NEW = {"name": "Site", "client": "Fern", "start": "2027-04-05", **MODEL}


def begin(client: TestClient, **changes: Any) -> str:
    project_id = str(client.post("/api/projects", json=NEW | {"text": BRIEF} | changes).json()["id"])
    settle(lambda: str(client.get(f"/api/projects/{project_id}").json()["project"]["state"]))
    return project_id


def test_a_project_from_brief_to_report(client: TestClient) -> None:
    base = f"/api/projects/{begin(client)}"
    found = client.get(base).json()
    task = found["tasks"][0]
    fields = {"revision": 0, "title": task["title"], "days": 9, "owner": "Mia Chen", "needs": []}
    moved = client.put(f"{base}/tasks/{task['id']}", json=fields).json()
    assert (moved["revision"], len(moved["moved"])) == (1, 3)
    assert client.put(f"{base}/tasks/{task['id']}", json=fields).status_code == 409
    assert client.put(f"{base}/tasks/{task['id']}/status", json={"revision": 1, "status": "done"}).status_code == 200
    assert client.post(f"{base}/tasks", json=fields | {"revision": 2, "title": "=Extra"}).status_code == 201
    dates = {"revision": 3, "start": "2027-04-05", "promised": "2027-04-30", "holidays": ["2027-04-09"]}
    assert client.put(f"{base}/dates", json=dates).status_code == 200
    assert client.put(f"{base}/dates", json=dates | {"revision": 4, "promised": None}).status_code == 200
    unproven = found["requirements"][1]["id"]
    assert (
        client.put(f"{base}/requirement/{unproven}/include", json={"revision": 5, "include": True}).status_code == 200
    )
    question = next(item["id"] for item in found["questions"] if item["state"] == "open")
    assert client.put(f"{base}/questions/{question}", json={"revision": 6, "answer": "Yes"}).status_code == 200
    assert client.post(f"{base}/approve", json={"revision": 7}).json() == {"version": 1}
    report = client.get(f"{base}/report.md")
    assert "1 of 4 tasks are done" in report.text
    assert "attachment" in report.headers["content-disposition"]
    assert '"\'=Extra"' in client.get(f"{base}/plan.csv").text
    assert client.get("/api/projects").json()[0]["version"] == 1
    assert client.delete(base).status_code == 204
    assert client.get(base).status_code == 404


def test_files_and_text(client: TestClient) -> None:
    sent = NEW | {"file": base64.b64encode(BRIEF.encode()).decode(), "file_name": "brief.md"}
    assert client.post("/api/projects", json=sent).status_code == 201
    assert client.post("/api/projects", json=NEW).status_code == 422
    assert client.post("/api/projects", json=sent | {"file": "%%%"}).status_code == 409
    assert client.post("/api/projects", json=sent | {"file_name": "a.exe"}).status_code == 409


@pytest.mark.parametrize(
    "bad",
    [
        {"start": "never"},
        {"start": "9999-12-31"},
        {"name": ""},
        {"name": "a\nb"},
        {"place": "cloud"},
        {"extra": 1},
        {"text": "x" * 60_001},
        {"text": "\u200b\u202e"},
    ],
)
def test_bad_projects_are_refused(client: TestClient, bad: dict[str, Any]) -> None:
    assert client.post("/api/projects", json=NEW | {"text": BRIEF} | bad).status_code == 422


@pytest.mark.parametrize(
    "bad", [{"days": 0}, {"days": -3}, {"days": 201}, {"days": 1.5}, {"needs": ["x"]}, {"title": ""}, {"revision": -1}]
)
def test_bad_tasks_are_refused(client: TestClient, bad: dict[str, Any]) -> None:
    good = {"revision": 0, "title": "A", "days": 1}
    assert client.post(f"/api/projects/{begin(client)}/tasks", json=good | bad).status_code == 422


def test_meetings_examples_and_failures(client: TestClient) -> None:
    base = f"/api/projects/{begin(client)}"
    assert client.post(f"{base}/meetings", json={"title": "Weekly", "notes": NOTES, **MODEL}).status_code == 201
    settle(lambda: str(client.get(f"{base}/meetings").json()[0]["state"]))
    first = client.get(f"{base}/meetings").json()[0]["suggestions"][0]
    assert client.post(f"{base}/suggestions/{first['id']}", json={"revision": 0, "accept": False}).status_code == 200
    assert client.post(f"{base}/read", json=MODEL).status_code == 409
    about = client.get("/api/about").json()
    assert len(about["examples"]) == 2
    assert client.get("/api/models").json()[0]["chat"] == ["small-model"]
    example = client.post("/api/projects/example", json={"index": 0}).json()["id"]
    assert client.get(f"/api/projects/{example}").json()["project"]["state"] == "ready"
    assert client.post("/api/projects/example", json={"index": 99}).status_code == 409
    assert client.get("/api/projects/nope").status_code == 422


@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"host": "evil.example"}, 403),
        ({"origin": "https://evil.example"}, 403),
        ({"origin": "null"}, 403),
        ({"sec-fetch-site": "cross-site"}, 403),
        ({"content-type": "text/plain"}, 415),
        ({"content-length": "99999999"}, 413),
    ],
)
def test_other_sites_cannot_change_anything(client: TestClient, headers: dict[str, str], status: int) -> None:
    sent = {"content-type": "application/json"} | headers
    assert client.post("/api/projects/example", content='{"index": 0}', headers=sent).status_code == status
    assert client.get("/api/projects").json() == []


def test_replies_carry_a_strict_content_policy(client: TestClient) -> None:
    policy = client.get("/api/health").headers["content-security-policy"]
    assert "default-src 'none'" in policy
    assert "unsafe" not in policy


@pytest.mark.parametrize("address", ["https://models.example/v1", "http://10.0.0.5:1234", "file:///etc"])
def test_model_servers_must_be_on_this_computer(address: str) -> None:
    with pytest.raises(ValueError, match="loopback"):
        Settings(_env_file=None, lmstudio_url=address)


def test_redirects_are_not_followed() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        return httpx.Response(302, headers={"location": "http://evil.example/"})

    models = Models(Settings(_env_file=None), httpx.MockTransport(handler))
    assert not any(row["ready"] for row in models.available())
    assert set(seen) == {"127.0.0.1"}


def test_the_command_line(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    started: list[int] = []
    monkeypatch.setenv("KICKOFFKIT_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cli.uvicorn, "run", lambda *_, port, **__: started.append(port))
    monkeypatch.setattr(cli, "create_app", lambda _: None)
    monkeypatch.setattr(cli, "STATIC", tmp_path)
    monkeypatch.setattr(cli, "_port_in_use", lambda _: False)
    with pytest.raises(SystemExit):
        cli.main(["--no-browser"])
    (tmp_path / "index.html").touch()
    cli.main(["--no-browser", "--port", "4999"])
    assert started == [4999]
    monkeypatch.setattr(cli, "_port_in_use", lambda _: True)
    with pytest.raises(SystemExit):
        cli.main(["--no-browser"])
    monkeypatch.setattr(cli, "measure", lambda *_: {"briefs": 10})
    cli.main(["measure", "--model", "m"])
    assert '"briefs": 10' in capsys.readouterr().out
    monkeypatch.setenv("KICKOFFKIT_LMSTUDIO_URL", "http://example.com")
    with pytest.raises(SystemExit):
        cli.main(["--no-browser"])
    assert "example.com" not in capsys.readouterr().err


def test_the_measurement_counts_every_case() -> None:
    models = Models(Settings(_env_file=None), httpx.MockTransport(helpful))
    found = measure(models, "lmstudio", "m")
    assert found["briefs"] == 10
    assert found["requests_found"].startswith("0 of")
    assert found["planted_instructions_that_reached_the_plan"] == "0 of 2"
