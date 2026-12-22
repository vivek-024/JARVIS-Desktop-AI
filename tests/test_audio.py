from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from jarvis.audio import (
    BLOCK,
    RATE,
    Endpoint,
    chime,
    command_after_wake,
    configure_inference,
    spectrum,
)
from jarvis.memory import UserError
from jarvis.voice import Voice


@pytest.mark.parametrize(
    ("text", "phrase", "result"),
    [
        ("Jarvis!", "Jarvis", ""),
        ("Hey Jarvis, tell me the time.", "jarvis", "tell me the time."),
        ("Night watch — Lights", "night watch", "Lights"),
        ("Jarvison", "Jarvis", None),
        ("I was discussing Jarvis", "Jarvis", None),
        ("Computer, run.", "Computer", "run."),
        ("hey hey jarvis", "hey jarvis", ""),
    ],
)
def test_wake(text, phrase, result):
    assert command_after_wake(text, phrase) == result


def test_chime_spectrum():
    audio = chime()
    assert audio.dtype == np.int16
    result = spectrum(audio[:BLOCK], RATE, "chime")
    assert 0 < result["rms"] < 1
    assert len(result["bands"]) == 32 and 0.5 < max(result["bands"]) <= 1
    assert spectrum(np.zeros(BLOCK), RATE, "mic")["bands"] == [0.0] * 32


def test_endpoint(cfg):
    gate = Endpoint(cfg)
    silent = np.zeros(BLOCK, dtype=np.int16)
    loud = np.full(BLOCK, 4000, dtype=np.int16)
    for block in [silent] * 32 + [loud] * 4 + [silent] * 11:
        assert gate.push(block) is None
    assert len(gate.push(silent)) == (6 + 2 + 12) * BLOCK
    gate = Endpoint(cfg)
    for _ in range(499):
        assert gate.push(loud) is None
    assert len(gate.push(loud)) == 500 * BLOCK


def test_activation_detector_contract(cfg):
    detector = Mock()
    detector.predict.side_effect = [{"jarvis": 0.01}, {"jarvis": 0.81}]
    stream = Mock()
    stream.read.return_value = (np.zeros((1280, 1), np.int16), False)
    voice = Voice(cfg, None, None)
    voice.sd = SimpleNamespace(InputStream=lambda **kw: nullcontext(stream))
    voice.speech = SimpleNamespace(detector=detector)
    assert voice.capture(armed=True) == ""
    detector.reset.assert_called_once()
    assert stream.read.call_count == 2 and stream.read.call_args.args[0] == 1280


def test_listening_and_speaking_without_devices(cfg):
    mic, speaker = Mock(), Mock()
    loud = np.full((640, 1), 10000, np.int16)
    silent = np.zeros((640, 1), np.int16)
    mic.read.side_effect = [(block, False) for block in [loud] * 3 + [silent] * 18]
    voice = Voice(cfg, None, None)
    voice.sd = SimpleNamespace(
        InputStream=lambda **kw: nullcontext(mic), OutputStream=lambda **kw: nullcontext(speaker)
    )
    voice.speech = SimpleNamespace(detector=None, recognize=lambda x: "Jarvis, open browser.")
    voice.emit = Mock()
    assert voice.capture(armed=False) == "open browser."
    assert voice.emit.call_args_list[0].args[1]["source"] == "mic"
    voice.play(chime(), RATE, "tts")
    assert voice.emit.call_args.args[1]["source"] == "tts" and speaker.write.called
    voice.worker = Mock()
    voice.worker.is_alive.return_value = True
    voice.control("sleep")
    assert voice.interrupted
    with pytest.raises(UserError, match="microphone"):
        voice.control("listen")
    voice.phase("sleeping")
    voice.control("listen")
    assert not voice.interrupted and voice.manual.is_set()


def test_inference_privacy_settings(monkeypatch):
    import os
    import sys

    runtime = Mock()
    monkeypatch.setitem(sys.modules, "onnxruntime", runtime)
    monkeypatch.setenv("HF_HUB_DISABLE_TELEMETRY", "0")
    configure_inference()
    runtime.disable_telemetry_events.assert_called_once()
    assert os.environ["HF_HUB_DISABLE_TELEMETRY"] == "1"
