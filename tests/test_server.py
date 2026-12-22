import contextlib
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from jarvis.config import Settings
from jarvis.memory import Memory
from jarvis.server import create_app


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org",
        "http://localhost:8888@bad.site:80",
        "http://127.0.0.1:0",
        "http://127.0.0.1:65000/path",
        "http://localhost:65536",
    ],
)
def test_ollama_is_local_only(cfg, url):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ollama_url=url)


def test_auth_and_origin(cfg, headers):
    with TestClient(create_app(cfg), base_url=cfg.base_url) as client:
        assert client.get("/health").json()["ok"]
        assert client.get("/v1/status").status_code == 401
        assert client.get("/v1/status", headers=headers).status_code == 200
        assert client.get("/v1/status", headers={**headers, "Origin": "null"}).status_code == 401
        assert client.get("/v1/status", headers={**headers, "Host": "unknown"}).status_code == 400
        for bad in ({}, {**headers, "Origin": "https://example.com"}):
            with (
                pytest.raises(WebSocketDisconnect),
                client.websocket_connect("ws://127.0.0.1:8765/v1/events", headers=bad),
            ):
                pytest.fail("Unauthorized socket")


def test_auth_validation(client):
    for body in ({"text": " "}, {"text": "foo", "extra": "bar"}, {"text": "x" * 4100}):
        r = client.post("/v1/chat", json=body)
        assert r.status_code == 422 and "foo" not in r.text
    assert client.post("/v1/chat", json={"text": "x" * 66000}).status_code == 413
    assert client.post("/v1/voice", json={"action": "sleep"}).status_code == 400
    assert client.get("/v1/status").json()["voice"] == "disabled"
    assert len(client.get("/v1/tools").json()) == 7


def test_broadcast_and_snapshot(client):
    with (
        client.websocket_connect("ws://127.0.0.1:8765/v1/events") as a,
        client.websocket_connect("ws://127.0.0.1:8765/v1/events") as b,
    ):
        assert a.receive_json()["data"]["protocol"] == 1
        assert b.receive_json()["type"] == "hello"
        reading = a.receive_json()
        assert reading == b.receive_json() and reading["type"] == "telemetry"
        assert 0 <= reading["data"]["cpu_percent"] <= 100
        assert 0 <= reading["data"]["ram_percent"] <= 100
        assert reading["data"]["ram_total_bytes"] > 0
        assert a.receive_json()["seq"] > reading["seq"]
    assert client.get("/v1/status").json()["clients"] == 0
    with client.websocket_connect("ws://127.0.0.1:8765/v1/events") as socket:
        assert "telemetry" in socket.receive_json()["data"]["latest"]
        socket.send_json({"action": "anything"})
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()


def test_reminder_replay_ack_and_forget(cfg, headers):
    db = Memory(cfg)
    item = db.save("Buy tea", datetime.now(UTC) + timedelta(hours=1))
    with db.connection() as con:
        con.execute("UPDATE memory SET due=0")
    with TestClient(create_app(cfg), base_url=cfg.base_url, headers=headers) as client:
        with client.websocket_connect("ws://127.0.0.1:8765/v1/events") as socket:
            note = socket.receive_json()["data"]["reminders"][0]
            assert note["text"] == "Buy tea"
        assert client.get("/v1/reminders").json()[0]["id"] == item["id"]
        assert client.post("/v1/reminders/1/ack", json={}).is_success
        assert not client.get("/v1/reminders").json()
        assert client.delete("/v1/memories/1").is_success
        assert client.delete("/v1/memories/1").status_code == 400
    assert not Memory(cfg).recall("")["memories"]


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("control_media", {"action": "shell"}),
        ("open_app", {"app": "cmd.exe"}),
        ("close_app", {"app": "browser", "force": True}),
        ("recall_memory", {"limit": 900}),
        ("recall_memory", {"limit": True}),
        ("save_memory", {"text": "  "}),
        ("save_memory", {"text": "secret key is 1234"}),
        ("save_memory", {"text": "note", "due_at": "2030-05-06T10:00"}),
        ("save_memory", {"text": "note", "due_at": "2011-05-06T10:00Z"}),
        ("approve", {}),
        ("get_weather", {"city": "https://localhost"}),
        ("get_telemetry", {"other": "data"}),
    ],
)
def test_rejects_bad_tool_args(client, name, args):
    assert client.post("/v1/tools/" + name, json=args).status_code == 400


def test_close_confirmation_is_single_use(client, monkeypatch):
    app = Mock(return_value={"requested": "close"})
    monkeypatch.setattr("jarvis.desktop.application", app)

    def request():
        r = client.post("/v1/tools/close_app", json={"app": "spotify"})
        return "/v1/approvals/" + r.json()["approval_id"]

    url = request()
    assert client.post(url, json={"approve": False}).is_success
    assert client.post(url, json={"approve": True}).status_code == 400
    url = request()
    assert client.post(url, json={"approve": "true"}).status_code == 422
    app.assert_not_called()
    assert client.post(url, json={"approve": True}).is_success
    app.assert_called_once_with("spotify", True)
    assert client.post(url, json={"approve": True}).status_code == 400


@contextlib.contextmanager
def scripted(cfg, headers, answers):
    requests = []

    def handler(request):
        assert request.url.path == "/api/chat" and request.url.host == "127.0.0.1"
        requests.append(json.loads(request.content))
        answer = answers.pop(0)
        if isinstance(answer, int):
            return httpx.Response(answer)
        if isinstance(answer, str):
            answer = {"content": answer}
        return httpx.Response(200, json={"message": {"role": "assistant", **answer}})

    app = create_app(cfg, transport=httpx.MockTransport(handler))
    with TestClient(app, base_url=cfg.base_url, headers=headers) as client:
        yield client, requests


def call(name, **kwargs):
    return {"function": {"name": name, "arguments": kwargs}}


def test_multi_tool_conversation(cfg, headers):
    note = "My project uses a local globe."
    calls = [call("save_memory", text=note), call("get_telemetry"), call("save_memory", text=note)]
    with scripted(
        cfg, headers, [{"tool_calls": calls}, "Saved, Sir. The system is running.", "Yes, Sir."]
    ) as (client, requests):
        r = client.post("/v1/chat", json={"text": "Remember my project and read the CPU."})
        data = r.json()
        assert data["spoken"] == "Saved, Sir." and len(data["details"]) == 3
        assert "error" in data["details"][2]["result"]
        assert len(requests) == 2 and requests[0]["stream"] is True
        assert requests[0]["tools"][0]["type"] == "function"
        assert requests[1]["messages"][-2]["tool_name"] == "get_telemetry"
        assert requests[1]["messages"][-1]["role"] == "tool"
        assert len(Memory(cfg).recall("")["memories"]) == 1
        assert client.post("/v1/chat", json={"text": "Are you sure?"}).is_success
        assert "Saved, Sir." in requests[2]["messages"][-2]["content"]


def test_no_actions_after_memory_lookup(cfg, headers, monkeypatch):
    app = Mock()
    monkeypatch.setattr("jarvis.desktop.application", app)
    answers = [
        {"tool_calls": [call("recall_memory")]},
        {"tool_calls": [call("open_app", app="terminal")]},
        "No matching notes, Sir.",
    ]
    with scripted(cfg, headers, answers) as (client, requests):
        data = client.post("/v1/chat", json={"text": "Any personal notes?"}).json()
        assert "error" in data["details"][-1]["result"]
        assert {t["function"]["name"] for t in requests[1]["tools"]} == {
            "get_telemetry",
            "recall_memory",
        }
        app.assert_not_called()


def test_missing_model_and_malformed_output(cfg, headers):
    with scripted(cfg, headers, [404, {"tool_calls": [None]}, 500, {"content": 1234}]) as (
        client,
        _,
    ):
        for _i in range(4):
            r = client.post("/v1/chat", json={"text": "Hello"})
            assert r.status_code == 400 and "error" in r.json()
        assert client.post("/v1/tools/get_telemetry", json={}).is_success


def test_secret_bypasses_ollama_and_sqlite(cfg, headers, monkeypatch):
    secret = Mock(return_value="Stored, Sir.")
    monkeypatch.setattr("jarvis.brain.credential", secret)
    with scripted(cfg, headers, []) as (client, requests):
        r = client.post("/v1/chat", json={"text": "Remember my Wi-Fi password is unit-test-only"})
        assert r.is_success and "unit-test-only" not in r.text
        secret.assert_called_once_with("Wi-Fi password", "unit-test-only")
        assert (
            "local secret" in client.post("/v1/chat", json={"text": "My password?"}).json()["text"]
        )
        assert not requests and not Memory(cfg).recall("")["memories"]


def test_disabled_tools(cfg, headers):
    cfg.desktop_enabled = cfg.weather_enabled = False
    with scripted(cfg, headers, []) as (client, _):
        assert client.post("/v1/tools/open_app", json={"app": "vscode"}).status_code == 400
        assert client.post("/v1/tools/get_weather", json={"city": "Paris"}).status_code == 400
        assert len(client.get("/v1/tools").json()) == 3
