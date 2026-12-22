"""Half-duplex voice worker. Only bounded spectral data crosses into the HUD."""

import asyncio
import threading
import time
from concurrent.futures import CancelledError
from concurrent.futures import TimeoutError as FutureTimeout

from .memory import UserError


class Voice:
    def __init__(self, cfg, events, brain):
        self.cfg, self.events, self.brain = cfg, events, brain
        self.stop_event = threading.Event()
        self.paused = threading.Event()
        self.manual = threading.Event()
        self.worker = None
        self.pending_speech = None
        self.state = "disabled"

    def start(self, force=False):
        if not (self.cfg.voice_enabled or force):
            self.events.emit("voice", {"state": "disabled"})
            return
        self.paused.clear()
        self.manual.clear()
        self.state = "loading"
        self.loop = asyncio.get_running_loop()
        self.worker = threading.Thread(target=self.run, name="jarvis-voice", daemon=True)
        self.worker.start()

    async def stop(self):
        self.stop_event.set()
        if self.worker:
            await asyncio.to_thread(self.worker.join, 3)

    def control(self, action: str):
        if not self.worker or not self.worker.is_alive():
            raise UserError("Voice is unavailable. Check the setup with python -m jarvis doctor.")
        if action == "sleep":
            self.paused.set()
            self.pending_speech = None
            self.manual.clear()
        elif action in {"listen", "resume"}:
            if self.paused.is_set() and self.state != "sleeping":
                raise UserError(
                    "Waiting for microphone capture to stop. Retry after the sleeping event."
                )
            if action == "listen":
                if self.state in {"activated", "speaking", "thinking", "listening", "transcribing"}:
                    raise UserError("A voice turn is already in progress.")
                self.manual.set()
            self.paused.clear()
        else:
            raise UserError("Unsupported voice action.")
        return {"requested": action}

    def emit(self, event, data):
        if not self.stop_event.is_set() and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.events.emit, event, data)

    def phase(self, state, **extra):
        self.state = state
        self.emit("voice", {"state": state, **extra})

    @property
    def interrupted(self):
        return self.paused.is_set() or self.stop_event.is_set()

    def play(self, samples, rate, source):
        import numpy as np

        from .audio import spectrum
        from .devices import convert, stream

        try:
            with stream(self.sd, self.cfg.output_device, rate, round(rate * 0.04), False) as (
                speaker,
                hz,
                channels,
                block,
            ):
                samples = convert(samples, rate, hz)
                for i in range(0, len(samples), block):
                    if self.interrupted:
                        speaker.abort()
                        return
                    chunk = samples[i : i + block]
                    if len(chunk) > 8:
                        self.emit("audio", spectrum(chunk, hz, source))
                    speaker.write(np.repeat(chunk[:, None], channels, axis=1))
        except Exception as exc:
            # Keep recognition and on-screen replies available without a speaker.
            self.emit(
                "error",
                {
                    "message": str(exc)
                    if isinstance(exc, UserError)
                    else "Playback failed. Test your output in Settings."
                },
            )

    def capture(self, armed):
        """Return None on timeout, an empty string for activation, or a command."""
        from .audio import BLOCK, RATE, Endpoint, command_after_wake, spectrum
        from .devices import microphone_block, stream

        gate = Endpoint(self.cfg)
        detector = self.speech.detector if armed else None
        if detector is not None:
            detector.reset()
        size = BLOCK * 2 if detector is not None else BLOCK
        started = time.monotonic()
        with stream(self.sd, self.cfg.input_device, RATE, size, True) as (mic, hz, _, frames):
            while not self.interrupted:
                if armed and self.pending_speech:
                    return None
                if armed and self.manual.is_set():
                    return ""
                if not armed and not gate.frames and time.monotonic() - started > 8:
                    return None
                data, overflow = mic.read(frames)
                if overflow:
                    gate = Endpoint(self.cfg)
                    if detector is not None:
                        detector.reset()
                block = microphone_block(data, hz, size)
                if detector is not None:
                    if max(detector.predict(block).values(), default=0) >= self.cfg.wake_threshold:
                        return ""
                    continue
                if not armed or self.state == "armed":
                    self.emit("audio", spectrum(block, RATE, "mic"))
                samples = gate.push(block)
                if samples is not None:
                    break
            else:
                return None
        if self.interrupted:
            return None
        if not armed:
            self.phase("transcribing")
        text = self.speech.recognize(samples)
        if not text:
            return None
        command = command_after_wake(text, self.cfg.wake_phrase)
        if armed:
            return command
        return text if command is None else command

    def read_reply(self, text):
        if self.state != "armed" or self.interrupted:
            raise UserError("Enable voice and wait for Armed before playing replies.")
        self.pending_speech = text

    def answer(self, command):
        self.phase("thinking")
        job = asyncio.run_coroutine_threadsafe(
            self.brain.ask(command, "desktop", "voice"), self.loop
        )
        while not self.interrupted:
            try:
                reply = job.result(timeout=0.1)
                break
            except FutureTimeout:
                continue
        else:
            job.cancel()
            return
        self.say(reply["spoken"])

    def say(self, text):
        self.phase("speaking")
        for pcm, rate in self.speech.synthesize(text):
            if self.interrupted:
                break
            self.play(pcm, rate, "tts")

    def run(self):
        try:
            self.phase("loading")
            import sounddevice as sd

            from .audio import RATE, Speech, chime

            self.sd = sd
            self.speech = Speech(self.cfg)
            while not self.stop_event.is_set():
                if self.paused.is_set():
                    self.phase("sleeping")
                    while self.paused.is_set() and not self.stop_event.wait(0.1):
                        pass
                    continue
                if self.pending_speech:
                    text, self.pending_speech = self.pending_speech, None
                    self.say(text)
                    continue
                if self.state != "armed":
                    self.phase("armed")
                command = "" if self.manual.is_set() else self.capture(armed=True)
                if self.interrupted or command is None:
                    continue
                self.manual.clear()
                self.phase("activated")
                self.play(chime(), RATE, "chime")
                if not command and not self.interrupted:
                    self.phase("listening")
                    command = self.capture(armed=False)
                    if not command and not self.interrupted:
                        self.emit(
                            "error",
                            {
                                "message": "No speech recognized. Try Settings → Test mic and speak after Listening."
                            },
                        )
                if command and not self.interrupted:
                    try:
                        self.answer(command[:4000])
                    except UserError as exc:
                        self.emit("error", {"message": str(exc)})
                    except CancelledError:
                        continue
        except UserError as exc:
            self.phase("error", message=str(exc))
        except Exception as exc:
            self.phase(
                "error",
                message=f"Voice failed during {self.state} ({type(exc).__name__}). Check Settings → Audio devices or run Setup-Voice.cmd.",
            )
