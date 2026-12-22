import asyncio
import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from jarvis import desktop, services
from jarvis.memory import Memory, UserError, credential
from jarvis.services import Events, Weather


def test_private_storage_and_missing_key(cfg):
    first = Memory(cfg)
    token = cfg.token()
    assert token == cfg.token() and len(token) > 32
    if os.name == "posix":
        for name in ("api.token", "memory.key"):
            assert (cfg.data_dir / name).stat().st_mode & 0o077 == 0
    first.save("My current project is Halcyon")
    first.save("Current plans")
    first.save("Plan a walk")
    assert b"Halcyon" not in first.path.read_bytes()
    result = Memory(cfg).recall("what do you know about my current project?")["memories"]
    assert [n["id"] for n in result] == [1, 2]
    assert [n["id"] for n in first.recall("", 2)["memories"]] == [3, 2]
    assert first.recall("unused")["memories"] == []
    (cfg.data_dir / "memory.key").unlink()
    with pytest.raises(RuntimeError):
        Memory(cfg)


async def test_storage_concurrency(cfg):
    db = Memory(cfg)
    rows = await asyncio.gather(*(asyncio.to_thread(db.save, f"note {i}") for i in range(20)))
    assert len({r["id"] for r in rows}) == 20
    assert len(db.recall("note", 10)["memories"]) == 10


def test_reminder_validation(cfg):
    db = Memory(cfg)
    for bad in (datetime.now(UTC) - timedelta(hours=2), datetime.now() + timedelta(hours=2)):
        with pytest.raises(UserError):
            db.save("note", bad)
    saved = db.save("note", datetime.now(UTC) + timedelta(days=1))
    assert db.due() == []
    assert not db.ack(saved["id"])


def test_keychain_separate_and_no_voice_overwrite(monkeypatch):
    key = Mock()
    key.get_password.return_value = None
    monkeypatch.setattr("jarvis.memory.keychain", lambda: key)
    assert "Stored" in credential("WIFI password", "sample")
    key.set_password.assert_called_once_with("jarvis-desktop", "wifi password", "sample")
    key.get_password.return_value = "sample"
    assert credential("wifi password") == "sample"
    with pytest.raises(UserError):
        credential("WIFI password", "replacement")
    assert "Stored" in credential("WIFI password", "replacement", replace=True)


def test_approval_expiry(monkeypatch):
    approvals = desktop.Approvals()
    item = approvals.request("terminal")
    future = desktop.time.monotonic() + 46
    monkeypatch.setattr(desktop.time, "monotonic", lambda: future)
    with pytest.raises(UserError):
        approvals.take(item["approval_id"])


@pytest.mark.parametrize(
    ("system", "app", "target"),
    [
        ("Windows", "terminal", "WindowsTerminal"),
        ("Linux", "vscode", "Code"),
        ("Darwin", "spotify", "Spotify"),
    ],
)
def test_platform_launcher_and_graceful_close(monkeypatch, system, app, target):
    monkeypatch.setattr(desktop.platform, "system", lambda: system)
    monkeypatch.setattr(desktop.shutil, "which", lambda name: "/usr/bin/" + name)
    execute = Mock()
    launch = Mock()
    monkeypatch.setattr(desktop, "execute", execute)
    monkeypatch.setattr(desktop, "launch", launch)
    assert desktop.application(app)["target"] == target
    assert desktop.application(app, True)["requested"] == "close"
    command = execute.call_args.args[0]
    assert isinstance(command, list) and "kill" not in str(command).lower()
    if system == "Windows":
        assert "CloseMainWindow" in command[-1]
    if system == "Linux":
        assert command == ["wmctrl", "-x", "-c", "Code"]


def test_linux_player(monkeypatch):
    monkeypatch.setattr(desktop.platform, "system", lambda: "Linux")
    execute = Mock()
    monkeypatch.setattr(desktop, "execute", execute)
    desktop.media("pause")
    execute.assert_called_once_with(["playerctl", "pause"])
    desktop.media("play")
    assert execute.call_args.args[0] == ["playerctl", "play"]


@pytest.mark.parametrize(
    ("battery", "expected"),
    [
        (None, None),
        (SimpleNamespace(percent=75, power_plugged=True), "plugged_in"),
        (SimpleNamespace(percent=100, power_plugged=True), "full"),
        (SimpleNamespace(percent=60, power_plugged=False), "discharging"),
        (SimpleNamespace(percent=60, power_plugged=None), "unknown"),
    ],
)
def test_battery(monkeypatch, battery, expected):
    monkeypatch.setattr(services.psutil, "sensors_battery", lambda: battery, raising=False)
    b = services.sample()["battery"]
    assert (b and b["state"]) == expected


async def test_weather_cache_and_offline():
    requests = []

    def transport(request):
        requests.append(request.url)
        if request.url.host == "geocoding-api.open-meteo.com":
            return httpx.Response(
                200, json={"results": [{"name": "London", "latitude": 51, "longitude": 0}]}
            )
        assert request.url.host == "api.open-meteo.com"
        assert request.url.params["forecast_days"] == "5"
        return httpx.Response(
            200,
            json={
                "current": {"temperature_2m": 6},
                "current_units": {},
                "daily": {"time": ["2026-01-01"]},
                "daily_units": {},
                "timezone": "Europe/London",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
        weather = Weather(client, True)
        data = await weather.fetch("London")
        assert data["current"]["temperature_2m"] == 6 and await weather.fetch("london") == data
        with pytest.raises(UserError):
            await Weather(client, False).fetch("Paris")
        assert len(requests) == 2


async def test_weather_malformed_response():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text="no"))
    ) as client:
        with pytest.raises(UserError):
            await Weather(client, True).fetch("London")


def test_slow_client_isolation():
    events = Events()
    slow = events.subscribe()
    for _ in range(slow.maxsize + 1):
        events.emit("audio", {"bands": [0] * 32})
    assert slow in events.clients
    good = events.subscribe()
    events.emit("voice", {"state": "sleeping"})
    assert slow not in events.clients and slow.get_nowait() is None
    assert good.get_nowait()["data"] == {"state": "sleeping"}
