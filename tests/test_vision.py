from contextlib import nullcontext
from queue import Queue
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import numpy as np
import pytest

from jarvis.gestures import Recognizer
from jarvis.memory import UserError
from jarvis.services import Events
from jarvis.vision import Vision, replace_latest


def palm(kind="palm", dx=0, dy=0, factor=1):
    points = [(0.5, 0.85), (0.38, 0.74), (0.31, 0.63), (0.23, 0.57), (0.14, 0.5)]
    for x in [0.35, 0.45, 0.55, 0.65]:
        points.extend([(x, 0.52), (x, 0.39), (x, 0.30), (x, 0.17)])
    if kind == "pinch":
        points[8] = (0.25, 0.47)
        points[4] = (0.245, 0.49)
    if kind in {"thumb_up", "fist"}:
        for k in [8, 12, 16, 20]:
            points[k] = (points[k][0], 0.61)
    if kind == "thumb_up":
        points[3] = (0.29, 0.41)
        points[4] = (0.28, 0.22)
    return [[(x - 0.5) * factor + 0.5 + dx, (y - 0.5) * factor + 0.5 + dy, 0] for x, y in points]


@pytest.mark.parametrize(("pose", "action"), [("fist", "sleep"), ("thumb_up", "listen")])
def test_hold_cooldown_and_rearm(pose, action):
    engine = Recognizer()
    hits = [engine.update(palm(pose), i / 20).gesture for i in range(42)]
    assert [g for g in hits if g] == [{"action": action}]
    assert all(v is None for v in hits[:11])
    engine.update([], 2.11)
    assert engine.update(palm(pose), 2.14).gesture is None


@pytest.mark.parametrize(("sign", "direction"), [(1, "right"), (-1, "left")])
def test_swipe(sign, direction):
    engine = Recognizer()
    hits = [engine.update(palm(dx=sign * i * 0.043), i * 0.04).gesture for i in range(8)]
    assert [hit for hit in hits if hit] == [{"action": "swipe", "direction": direction}]
    assert not engine.update(palm(), 0.33).gesture


def test_no_swipe_slow_or_vertical():
    engine = Recognizer()
    for i in range(20):
        assert not engine.update(palm(dx=i * 0.01, dy=i * 0.02), i * 0.06).gesture


def test_grab_arm_motion_and_loss():
    h = Recognizer()
    assert not h.update(palm("pinch"), 0).gesture
    assert h.update(palm(), 0.04).pose == "palm"
    assert h.update(palm("pinch"), 0.08).pose == "pinch"
    g = h.update(palm("pinch", 0.06, -0.02, 1.08), 0.12).gesture
    assert g["action"] == "globe" and g["dx"] > 0 and g["dy"] < 0 and g["zoom"] > 0
    assert h.update(palm("pinch", factor=0.92), 0.15).gesture["zoom"] < 0
    assert h.update([], 0.18).pose == "none"
    assert not h.update(palm("pinch"), 0.22).gesture
    assert h.update([[float("nan"), 0]] * 21, 0.26).pose == "none"


def test_latest_frame_wins():
    frames = Queue(maxsize=1)
    for i in range(100):
        replace_latest(frames, i)
    assert frames.get_nowait() == 99 and frames.empty()


async def test_swipe_routing_and_voice(cfg):
    router = AsyncMock()
    voice = Mock()
    events = Events()
    camera = Vision(cfg, events, voice, router)
    await camera.perform({"action": "swipe", "mode": "panels", "direction": "left"})
    router.run.assert_not_awaited()
    await camera.perform({"action": "swipe", "mode": "media", "direction": "left"})
    router.run.assert_awaited_once_with("control_media", {"action": "next"})
    await camera.perform({"action": "listen"})
    voice.control.assert_called_once_with("listen")
    voice.control.side_effect = UserError("Cannot sleep.")
    messages = events.subscribe()
    await camera.perform({"action": "sleep"})
    assert messages.get_nowait()["type"] == "error"


def test_vision_api(client):
    assert client.get("/v1/status").json()["latest"]["vision"]["state"] == "off"
    assert client.post("/v1/vision", json={"mode": "media"}).json()["mode"] == "media"
    for bad in [{"enabled": "yes"}, {"mode": "unknown"}, {"device": 42}]:
        assert client.post("/v1/vision", json=bad).status_code == 422
    assert client.post("/v1/vision", json={"enabled": False}).json()["state"] == "off"


def test_camera_worker_to_websocket(client, monkeypatch):
    import sys
    import time

    class FakeCamera:
        released = False

        def isOpened(self):
            return True

        def set(self, *args):
            pass

        def read(self):
            time.sleep(0.018)
            return True, np.zeros((48, 64, 3), dtype=np.uint8)

        def release(self):
            self.released = True

    camera = FakeCamera()
    fake = SimpleNamespace(
        VideoCapture=lambda i: camera,
        flip=lambda frame, n: frame,
        CAP_PROP_FRAME_WIDTH=3,
        CAP_PROP_FRAME_HEIGHT=4,
        CAP_PROP_BUFFERSIZE=38,
    )
    monkeypatch.setitem(sys.modules, "cv2", fake)
    monkeypatch.setattr("jarvis.vision.detector", lambda confidence: nullcontext(None))
    monkeypatch.setattr("jarvis.vision.detect", lambda *_: palm())
    with client.websocket_connect("ws://127.0.0.1:8765/v1/events") as socket:
        assert socket.receive_json()["type"] == "hello"
        assert client.post("/v1/vision", json={"enabled": True}).is_success
        for _ in range(7):
            item = socket.receive_json()
            if item["type"] == "hand":
                assert item["data"] == {"pose": "palm", "points": palm()}
                break
        else:
            pytest.fail("Missing hand event.")
        client.post("/v1/vision", json={"enabled": False})
        for _ in range(7):
            item = socket.receive_json()
            if item["type"] == "vision" and item["data"]["state"] == "off":
                break
        assert camera.released
