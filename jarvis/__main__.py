"""Local operator CLI. Run python -m jarvis --help."""

import argparse
import getpass
import json
import sys

import httpx

from .config import Settings
from .memory import UserError, credential


def doctor(cfg):
    print("State directory", cfg.data_dir)
    print("Loopback API", cfg.base_url)
    try:
        with httpx.Client(trust_env=False, timeout=3) as client:
            data = client.get(cfg.ollama_url + "/api/tags").raise_for_status().json()
            names = [m["name"] for m in data["models"]]
            installed = cfg.model in names or cfg.model + ":latest" in names
            print("Ollama", "ready" if installed else f"run ollama pull {cfg.model}")
    except (httpx.HTTPError, ValueError, KeyError):
        print("Ollama unavailable. Start Ollama for conversation. Direct tools still work.")
    try:
        from .memory import keychain

        print("Credential backend", type(keychain()).__module__)
    except UserError:
        print("No supported credential backend. Credential commands are unavailable.")
    print("Weather requests", "enabled" if cfg.weather_enabled else "disabled")
    print("Desktop actions", "enabled" if cfg.desktop_enabled else "disabled")
    from importlib.util import find_spec

    print(
        "Hand tracking",
        "installed"
        if find_spec("mediapipe") and find_spec("cv2")
        else "install requirements-vision.txt",
    )
    print("Voice", "enabled" if cfg.voice_enabled else "disabled")
    try:
        import sounddevice as sd

        print("Audio devices", sd.query_devices())
        sd.check_input_settings(
            device=cfg.input_device, samplerate=16000, dtype="int16", channels=1
        )
        sd.check_output_settings(
            device=cfg.output_device, samplerate=16000, dtype="int16", channels=1
        )
        print("Default chime and microphone formats supported.")
    except Exception as exc:
        print("Audio device check", str(exc))
    for path in [
        cfg.stt_dir / "model.bin",
        cfg.stt_dir / "tokenizer.json",
        cfg.tts_file,
        cfg.tts_file.with_suffix(".onnx.json"),
    ]:
        print("OK" if path.is_file() else "Missing", path)
    if cfg.wake_engine == "openwakeword":
        print("Wake detector", cfg.wake_model or cfg.models / "hey_jarvis_v0.1.onnx")


def parse():
    root = argparse.ArgumentParser(prog="python -m jarvis", description=__doc__)
    sub = root.add_subparsers(dest="command")
    for name in ("serve", "status", "doctor", "models", "tools", "reminders"):
        sub.add_parser(name)
    chat = sub.add_parser("ask")
    chat.add_argument("text", nargs="?", help="Omit for interactive input.")
    chat.add_argument("--session", default="desktop")
    voice = sub.add_parser("voice")
    voice.add_argument("action", choices=["start", "listen", "resume", "sleep"])
    secret = sub.add_parser("secret")
    secret.add_argument("operation", choices=["set", "get"])
    secret.add_argument("label")
    tool = sub.add_parser("tool")
    tool.add_argument("name")
    tool.add_argument("args", nargs="?", default="{}", help="JSON object or - for stdin")
    events = sub.add_parser("events")
    events.add_argument("--audio", action="store_true")
    for name in ["approve", "reject", "ack", "forget"]:
        sub.add_parser(name).add_argument("id")
    return root.parse_args()


def main():
    args = parse()
    cfg = Settings()
    command = args.command or "serve"
    if command == "serve":
        import uvicorn

        from .server import create_app

        uvicorn.run(
            create_app(cfg),
            host="127.0.0.1",
            port=cfg.port,
            access_log=False,
            proxy_headers=False,
            ws_max_size=4096,
            ws_per_message_deflate=False,
            limit_concurrency=48,
            timeout_graceful_shutdown=8,
        )
        return
    if command == "doctor":
        doctor(cfg)
        return
    if command == "models":
        from .audio import Speech, install_models

        cfg.prepare()
        install_models(cfg)
        print("Verifying speech recognition and British voice...", flush=True)
        engine = Speech(cfg)
        if not any(len(pcm) for pcm, _ in engine.synthesize("Ready, Sir.")):
            raise UserError("Piper generated no audio.")
        print("Models verified in", cfg.models)
        return
    if command == "secret":
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise UserError("Use an interactive local terminal for credentials.")
        value = getpass.getpass("Value (hidden) ") if args.operation == "set" else None
        print(credential(args.label, value, replace=True))
        return
    cfg.prepare()
    headers = {"Authorization": "Bearer " + cfg.token()}
    if command == "events":
        from websockets.sync.client import connect

        with connect(
            f"ws://127.0.0.1:{cfg.port}/v1/events", additional_headers=headers, proxy=None
        ) as socket:
            for frame in socket:
                if args.audio or json.loads(frame)["type"] != "audio":
                    print(frame, flush=True)
        return
    method, path, body = "GET", command, None
    if command == "ask":
        method, path, body = (
            "POST",
            "chat",
            {"text": args.text or input("Message "), "session": args.session},
        )
    elif command == "tool":
        data = sys.stdin.read() if args.args == "-" else args.args
        method, path, body = "POST", "tools/" + args.name, json.loads(data)
    elif command == "voice":
        method, body = "POST", {"action": args.action}
    elif command in {"approve", "reject"}:
        method, path, body = "POST", "approvals/" + args.id, {"approve": command == "approve"}
    elif command == "ack":
        method, path, body = "POST", f"reminders/{int(args.id)}/ack", {}
    elif command == "forget":
        method, path = "DELETE", f"memories/{int(args.id)}"
    with httpx.Client(
        base_url=cfg.base_url, headers=headers, trust_env=False, timeout=cfg.model_timeout + 35
    ) as client:
        response = client.request(method, "/v1/" + path, json=body)
        if response.is_error:
            raise UserError(response.json().get("error", "Request failed."))
        print(json.dumps(response.json(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (UserError, ValueError, ImportError, OSError, httpx.HTTPError) as exc:
        raise SystemExit(str(exc)) from None
