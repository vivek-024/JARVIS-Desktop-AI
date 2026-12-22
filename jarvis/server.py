"""Authenticated local API and server-push event channel."""

import asyncio
import secrets
from contextlib import asynccontextmanager
from typing import Literal

import anyio
import httpx
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .brain import Brain
from .config import Settings
from .devices import inventory, probe
from .memory import Memory, UserError
from .services import Events, monitor, watch_reminders
from .tools import Args, Router
from .vision import Vision
from .voice import Voice


class Chat(Args):
    text: str = Field(min_length=1, max_length=4000)
    speak: bool = Field(False, strict=True)
    session: str = Field("desktop", pattern=r"^[\w-]{1,48}$")


class Control(Args):
    action: Literal["listen", "resume", "sleep", "start"]


class Camera(Args):
    enabled: bool | None = Field(None, strict=True)
    mode: Literal["panels", "media"] | None = None


class Device(Args):
    action: Literal["input", "output", "mic", "speaker", "camera"]
    index: int | None = Field(None, ge=0, le=4096, strict=True)


class Decision(Args):
    approve: bool = Field(strict=True)


def create_app(settings: Settings | None = None, *, transport=None) -> FastAPI:
    cfg = settings or Settings()
    state = {}
    hardware_lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app):
        cfg.prepare()
        state["token"] = cfg.token()
        events = Events()
        memory = Memory(cfg)
        async with httpx.AsyncClient(
            transport=transport, trust_env=False, follow_redirects=False
        ) as client:
            router = Router(cfg, events, memory, client)
            brain = Brain(cfg, events, router, client)
            voice = Voice(cfg, events, brain)
            state.update(events=events, memory=memory, router=router, brain=brain, voice=voice)
            vision = Vision(cfg, events, voice, router)
            state.update(vision=vision, client=client)
            workers = [
                asyncio.create_task(monitor(events), name="jarvis-monitor"),
                asyncio.create_task(watch_reminders(events, memory), name="jarvis-reminders"),
            ]
            voice.start()
            if cfg.camera_enabled:
                vision.control(True)
            try:
                yield
            finally:
                await vision.stop()
                await voice.stop()
                for worker in workers:
                    worker.cancel()
                await asyncio.gather(*workers, return_exceptions=True)
                state.clear()

    api = FastAPI(
        title="J.A.R.V.I.S.",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    def authenticated(headers):
        supplied = headers.get("authorization", "").encode("utf-8")
        return "origin" not in headers and secrets.compare_digest(
            supplied, ("Bearer " + state["token"]).encode("ascii")
        )

    @api.middleware("http")
    async def protect(request: Request, call_next):
        if request.url.path != "/health" and not authenticated(request.headers):
            return JSONResponse({"error": "Unauthorized local client."}, 401)
        if request.method in {"POST", "PUT", "PATCH"}:
            size = request.headers.get("content-length", "")
            if not size.isascii() or not size.isdigit() or len(size) > 6 or int(size) > 65536:
                return JSONResponse({"error": "Provide Content-Length up to 65536 bytes."}, 413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @api.exception_handler(UserError)
    async def action_error(request, exc):
        return JSONResponse({"error": str(exc)}, 400)

    @api.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse({"error": "Invalid request."}, 422)

    @api.get("/health")
    async def health():
        return {"ok": True, "version": __version__}

    @api.get("/v1/status")
    async def status():
        from importlib.util import find_spec

        ready = False
        if all(
            find_spec(lib)
            for lib in ("numpy", "sounddevice", "faster_whisper", "piper_tts", "onnxruntime")
        ):
            ready = all(
                f.is_file() and f.stat().st_size > 0
                for f in (
                    cfg.tts_file,
                    cfg.tts_file.with_suffix(".onnx.json"),
                    *(
                        cfg.stt_dir / name
                        for name in ("model.bin", "config.json", "tokenizer.json")
                    ),
                )
            )
        return {
            "model": cfg.model,
            "city": cfg.city,
            "input_device": cfg.input_device,
            "output_device": cfg.output_device,
            "camera_index": cfg.camera_index,
            "voice_ready": ready,
            "voice": state["voice"].state,
            "wake_phrase": cfg.wake_phrase,
            "tools": sorted(state["router"].enabled),
            "busy": state["brain"].lock.locked(),
            "clients": len(state["events"].clients),
            "latest": state["events"].latest,
        }

    @api.get("/v1/model")
    async def model_status():
        try:
            response = await state["client"].get(cfg.ollama_url + "/api/tags", timeout=2)
            names = [m["name"] for m in response.raise_for_status().json()["models"]]
            ready = cfg.model in names or cfg.model + ":latest" in names
            return {"state": "ready" if ready else "missing", "model": cfg.model}
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return {"state": "offline", "model": cfg.model}

    @api.get("/v1/devices")
    async def devices():
        return await asyncio.to_thread(inventory)

    @api.post("/v1/device")
    async def device(body: Device):
        voice = state["voice"]
        camera = state["vision"]
        if body.action == "camera":
            if body.index is None or body.index > 24:
                raise UserError("Choose a camera index between 0 and 24.")
            if camera.state not in {"off", "error"}:
                raise UserError("Turn hand tracking off before changing camera.")
            cfg.camera_index = body.index
            return {"message": f"Camera {body.index} selected. Turn on hand tracking to test it."}
        if voice.state not in {"disabled", "sleeping", "error"}:
            raise UserError("Put voice to sleep before testing or changing devices.")
        if hardware_lock.locked():
            raise UserError("Wait for the current audio test to finish.")
        if body.action in {"input", "output"}:
            setattr(cfg, body.action + "_device", body.index)
            return {"message": f"Selected {body.action}. Test it before enabling voice."}
        async with hardware_lock:
            index = cfg.input_device if body.action == "mic" else cfg.output_device
            return await asyncio.to_thread(probe, body.action, index, cfg.speech_rms)

    @api.post("/v1/vision")
    async def camera(body: Camera):
        return state["vision"].control(body.enabled, body.mode)

    @api.get("/v1/tools")
    async def schemas():
        return state["router"].schemas()

    @api.post("/v1/tools/{name}")
    async def invoke(name: str, args: dict):
        return await state["router"].run(name, args)

    @api.post("/v1/cancel")
    async def cancel():
        return {"stopped": state["brain"].cancel()}

    @api.post("/v1/chat")
    async def chat(body: Chat):
        reply = await state["brain"].ask(body.text, body.session)
        if body.speak:
            try:
                state["voice"].read_reply(reply["spoken"])
            except UserError as exc:
                state["events"].emit("error", {"message": str(exc)})
        return reply

    @api.post("/v1/voice")
    async def control(body: Control):
        if hardware_lock.locked() and body.action != "sleep":
            raise UserError("Wait for the audio test to finish.")
        if body.action == "start":
            voice = state["voice"]
            if not (voice.worker and voice.worker.is_alive()):
                voice.start(force=True)
            return {"requested": "start"}
        return state["voice"].control(body.action)

    @api.post("/v1/approvals/{identifier}")
    async def decide(identifier: str, body: Decision):
        return await state["router"].decide(identifier, body.approve)

    @api.get("/v1/reminders")
    async def reminders():
        return await asyncio.to_thread(state["memory"].due)

    @api.post("/v1/reminders/{identifier}/ack")
    async def ack(identifier: int):
        if not 0 < identifier < 2**63 or not await asyncio.to_thread(
            state["memory"].ack, identifier
        ):
            raise UserError("No pending reminder with that ID.")
        state["events"].emit("ack", {"id": identifier})
        return {"acknowledged": identifier}

    @api.delete("/v1/memories/{identifier}")
    async def forget(identifier: int):
        if not 0 < identifier < 2**63 or not await asyncio.to_thread(
            state["memory"].forget, identifier
        ):
            raise UserError("Unknown memory ID.")
        state["events"].emit("forgotten", {"id": identifier})
        return {"deleted": identifier}

    @api.websocket("/v1/events")
    async def channel(ws: WebSocket):
        events = state["events"]
        if not authenticated(ws.headers) or len(events.clients) >= 12:
            await ws.close(code=1008)
            return
        await ws.accept()
        queue = events.subscribe()

        async def send():
            while True:
                item = await queue.get()
                if item is None:
                    await ws.close(code=1013)
                    return
                await asyncio.wait_for(ws.send_json(item), timeout=4)

        async def receive():
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    return
                # Commands go through the same HTTP validation path for all clients.
                await ws.close(code=1008)
                return

        tasks = []
        try:
            from datetime import UTC, datetime

            # Snapshot at the subscription sequence boundary. Reminder IDs are idempotent.
            sequence = events.seq
            latest = dict(events.latest)
            inbox = await asyncio.to_thread(state["memory"].due)
            await ws.send_json(
                {
                    "type": "hello",
                    "seq": sequence,
                    "at": datetime.now(UTC).isoformat(),
                    "data": {
                        "protocol": 1,
                        "latest": latest,
                        "reminders": inbox,
                        "status": await status(),
                    },
                }
            )
            tasks = [asyncio.create_task(send()), asyncio.create_task(receive())]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except (WebSocketDisconnect, TimeoutError, OSError):
            pass
        finally:
            events.clients.discard(queue)
            for task in tasks:
                task.cancel()
            # Finish both socket tasks even when the client cancels during teardown.
            with anyio.CancelScope(shield=True):
                await asyncio.gather(*tasks, return_exceptions=True)

    return api
