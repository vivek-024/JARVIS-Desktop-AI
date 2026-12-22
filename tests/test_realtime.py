import json
import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from jarvis import desktop, devices
from jarvis.server import create_app
from jarvis.voice import Voice


@pytest.mark.parametrize(
    "text,tool",
    [
        ("Jarvis, please open VS Code.", "open_app"),
        ("What is my CPU usage?", "get_telemetry"),
        ("Check my CPU and RAM usage.", "get_telemetry"),
        ("What is my battery level?", "get_telemetry"),
        ("Next track!", "control_media"),
        ("Close Spotify", "close_app"),
    ],
)
def test_skip_generation(client, monkeypatch, text, tool):
    monkeypatch.setattr(desktop, "application", Mock(return_value={"requested": "open"}))
    monkeypatch.setattr(desktop, "media", Mock(return_value={"requested": "next"}))
    data = client.post("/v1/chat", json={"text": text}).json()
    assert data["details"][0]["name"] == tool
    if tool == "close_app":
        desktop.application.assert_not_called()
        assert data["details"][0]["result"]["status"] == "confirmation_required"


def test_qwen_stream(cfg, headers):
    def respond(req):
        payload = json.loads(req.content)
        assert payload["stream"] and not payload["think"]
        frames = [
            {
                "message": {"role": "assistant", "content": text, "thinking": "private"},
                "done": i == 2,
            }
            for i, text in enumerate(["First", " second", ", Sir."])
        ]
        return httpx.Response(
            200,
            text="\n".join(map(json.dumps, frames)),
            headers={"Content-Type": "application/x-ndjson"},
        )

    with (
        TestClient(
            create_app(cfg, transport=httpx.MockTransport(respond)),
            base_url=cfg.base_url,
            headers=headers,
        ) as client,
        client.websocket_connect("ws://127.0.0.1:8765/v1/events") as ws,
    ):
        assert ws.receive_json()["type"] == "hello"
        result = client.post("/v1/chat", json={"text": "Tell me something."})
        assert result.json()["text"] == "First second, Sir."
        while (event := ws.receive_json())["type"] != "draft":
            assert event["type"] in {"turn", "telemetry"}
        assert event["data"] == {"text": "First"}


def test_partial_stream_never_executes(cfg, headers, monkeypatch):
    launch = Mock()
    monkeypatch.setattr(desktop, "application", launch)

    def respond(req):
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "tool_calls": [
                        {"function": {"name": "open_app", "arguments": {"app": "browser"}}}
                    ],
                },
                "done": False,
            },
        )

    with TestClient(
        create_app(cfg, transport=httpx.MockTransport(respond)),
        base_url=cfg.base_url,
        headers=headers,
    ) as client:
        assert client.post("/v1/chat", json={"text": "Try it"}).status_code == 400
    launch.assert_not_called()


def test_device_api(client, monkeypatch):
    probe = Mock(return_value={"message": "Tested"})
    monkeypatch.setattr("jarvis.server.probe", probe)
    for key, index in [("input", 4), ("output", 5), ("camera", 1)]:
        assert client.post("/v1/device", json={"action": key, "index": index}).is_success
    status = client.get("/v1/status").json()
    assert (status["input_device"], status["output_device"], status["camera_index"]) == (4, 5, 1)
    assert client.post("/v1/device", json={"action": "camera", "index": 25}).status_code == 400
    assert client.post("/v1/device", json={"action": "mic"}).json()["message"] == "Tested"
    assert probe.call_args.args[:2] == ("mic", 4)
    assert client.post("/v1/cancel", json={}).json() == {"stopped": False}


def test_resample_and_fallback(cfg):
    speaker = Mock()

    def open_stream(**kw):
        if kw["samplerate"] != 48000 or kw["channels"] != 2:
            raise OSError("Unsupported format")
        return nullcontext(speaker)

    sd = SimpleNamespace(
        OutputStream=open_stream,
        query_devices=lambda *args: {"default_samplerate": 48000, "max_output_channels": 2},
    )
    voice = Voice(cfg, None, None)
    voice.emit = Mock()
    voice.sd = sd
    voice.play(np.ones(640, dtype=np.int16), 16000, "chime")
    assert speaker.write.call_args.args[0].shape == (1920, 2)
    pcm = devices.microphone_block(
        np.column_stack([np.zeros(1920), np.full(1920, 3000)]), 48000, 640
    )
    assert pcm.shape == (640,) and np.mean(pcm) > 2900


def test_camera_fallback(cfg, monkeypatch):
    from queue import Queue
    from threading import Event

    from jarvis.vision import Vision

    first, second = Mock(), Mock()
    first.isOpened.return_value = False
    stop = Event()

    def frame():
        stop.set()
        return True, np.ones((20, 30, 3))

    second.read.side_effect = frame
    cv = SimpleNamespace(
        CAP_DSHOW=1,
        CAP_MSMF=2,
        CAP_PROP_FRAME_WIDTH=3,
        CAP_PROP_FRAME_HEIGHT=4,
        CAP_PROP_BUFFERSIZE=5,
        VideoCapture=Mock(side_effect=[first, second]),
        flip=lambda f, n: f,
    )
    monkeypatch.setitem(sys.modules, "cv2", cv)
    monkeypatch.setattr(sys, "platform", "win32")
    q = Queue(maxsize=1)
    Vision.capture(SimpleNamespace(cfg=cfg), q, stop)
    assert q.get_nowait().shape == (20, 30, 3)
    assert first.release.called and second.release.called


@pytest.mark.parametrize("allowed", [True, False])
def test_startup_capabilities(cfg, headers, allowed):
    cfg.desktop_enabled = allowed
    with (
        TestClient(create_app(cfg), base_url=cfg.base_url, headers=headers) as c,
        c.websocket_connect("ws://127.0.0.1:8765/v1/events") as ws,
    ):
        status = ws.receive_json()["data"]["status"]
        assert status["tools"] == c.get("/v1/status").json()["tools"]
        assert ("open_app" in status["tools"]) == allowed
        assert ("control_media" in status["tools"]) == allowed
        assert "token" not in status
