"""Offline checks, without opening the camera or microphone."""

import platform
import sys
import time

import httpx

from .config import Settings


def main():
    cfg = Settings()
    print("JARVIS Desktop 1.2", platform.system(), platform.machine(), sys.version.split()[0])
    print("Desktop actions", cfg.desktop_enabled, "Camera index", cfg.camera_index)
    print("Microphone", cfg.input_device, "speaker", cfg.output_device, "(None = default)")

    def check(name, fn):
        try:
            before = time.perf_counter()
            detail = fn()
            print(f"OK    {name}    {detail} ({time.perf_counter() - before:.2f}s)")
        except Exception as exc:
            print("CHECK", name, type(exc).__name__, str(exc)[:250])

    def model():
        with httpx.Client(trust_env=False, timeout=4) as c:
            r = c.get(cfg.ollama_url + "/api/tags").raise_for_status()
            names = [m["name"] for m in r.json()["models"]]
            if cfg.model not in names and cfg.model + ":latest" not in names:
                raise ValueError(f"{cfg.model} missing. Check ollama list and .env.")
            return cfg.model + " installed"

    def hands():
        import cv2
        import numpy as np

        from .vision import detect, detector

        with detector(cfg.hand_confidence) as engine:
            detect(engine, np.zeros((240, 320, 3), dtype=np.uint8))
        return f"MediaPipe inference with OpenCV {cv2.__version__}"

    def audio():
        import sounddevice as sd

        items = sd.query_devices()
        i = sum(bool(d["max_input_channels"]) for d in items)
        o = sum(bool(d["max_output_channels"]) for d in items)
        if not i or not o:
            raise ValueError(f"{i} inputs, {o} outputs. Check system audio devices.")
        return f"{i} input and {o} output endpoints"

    def speech():
        from .audio import Speech

        voice = Speech(cfg)
        if not any(len(pcm) for pcm, _ in voice.synthesize("Ready, Sir.")):
            raise ValueError("No samples from Piper")
        return cfg.whisper_model + " loaded, Piper synthesized audio"

    check("Ollama", model)
    check("Audio", audio)
    check("Vision", hands)
    check("Speech", speech)
    if platform.system() == "Windows":
        from .desktop import WINDOWS_APPS, windows_target

        for app in WINDOWS_APPS:
            check(app, lambda app=app: windows_target(app)[1])
        print("Spotify Store may also open via its registered app link.")
    print("Use Settings to test actual hardware. Test chat separately with Ollama running.")


if __name__ == "__main__":
    main()
