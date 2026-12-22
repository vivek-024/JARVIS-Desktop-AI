"""Offline model loading, phrase matching, endpoint detection and FFT analysis."""

import os
import re
from collections import deque
from pathlib import Path

import numpy as np

from .memory import UserError

RATE = 16000
BLOCK = 640  # 40 ms at 16 kHz


def configure_inference():
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    import onnxruntime as ort

    ort.disable_telemetry_events()


def models_ready(cfg):
    return all(
        path.is_file() and path.stat().st_size > 0
        for path in (
            cfg.tts_file,
            Path(str(cfg.tts_file) + ".json"),
            *(cfg.stt_dir / f for f in ("model.bin", "tokenizer.json", "config.json")),
        )
    )


def install_models(cfg):
    """Explicit network operation. The running assistant never downloads voice assets."""
    configure_inference()
    from faster_whisper.utils import download_model
    from piper_tts.download_voices import download_voice

    cfg.models.mkdir(parents=True, exist_ok=True)
    if not models_ready(cfg):
        print(f"Installing Whisper {cfg.whisper_model} and Piper {cfg.piper_voice}", flush=True)
        download_model(cfg.whisper_model, output_dir=str(cfg.stt_dir))
    selected = download_voice(cfg.piper_voice, cfg.models)
    if selected != cfg.piper_voice:
        raise UserError(f"Piper renamed the selected voice. Set JARVIS_PIPER_VOICE={selected}.")
    if cfg.wake_engine == "openwakeword":
        from openwakeword.utils import download_models

        download_models(["hey_jarvis"], target_directory=str(cfg.models))


def command_after_wake(text: str, phrase: str) -> str | None:
    parts = re.findall(r"\w+", phrase)
    if not parts:
        return None
    pattern = r"^\W*(?:hey\W+)?" + r"\W+".join(map(re.escape, parts)) + r"(?!\w)[\s,.:;!?—-]*"
    match = re.match(pattern, text, re.I)
    return text[match.end() :].strip() if match else None


def spectrum(pcm, rate: int, source: str) -> dict:
    x = np.asarray(pcm, dtype=np.float32) / 32768
    mag = np.abs(np.fft.rfft(x * np.hanning(len(x)))) * (4 / len(x))
    hz = np.fft.rfftfreq(len(x), 1 / rate)
    indices = np.searchsorted(hz, np.geomspace(50, min(7900, rate / 2), 33))
    power = [
        float(mag[a : max(b, a + 1)].max(initial=0))
        for a, b in zip(indices, indices[1:], strict=False)
    ]
    bands = np.clip((20 * np.log10(np.maximum(power, 1e-6)) + 72) / 72, 0, 1)
    return {
        "source": source,
        "rms": round(float(np.sqrt(np.mean(x * x))), 4),
        "bands": bands.round(3).tolist(),
    }


def chime():
    t = np.arange(int(RATE * 0.22)) / RATE
    signal = (np.sin(2 * np.pi * 880 * t) + 0.55 * np.sin(2 * np.pi * 1320 * t)) * np.exp(-16 * t)
    return (signal * np.minimum(1, t * 180) * 6000).astype(np.int16)


class Endpoint:
    """Energy gate with 240 ms of lead-in, configured silence and a hard capture cap."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.pre = deque(maxlen=6)
        self.frames = []
        self.loud = 0
        self.silence = 0

    def push(self, block):
        loud = (
            float(np.sqrt(np.mean((block.astype(np.float32) / 32768) ** 2))) >= self.cfg.speech_rms
        )
        if not self.frames:
            self.pre.append(block)
            self.loud = self.loud + 1 if loud else 0
            if self.loud >= 2:
                self.frames.extend(self.pre)
            return None
        self.frames.append(block)
        self.silence = 0 if loud else self.silence + 40
        if self.silence >= self.cfg.end_silence_ms or len(self.frames) >= 500:
            return np.concatenate(self.frames)
        return None


class Speech:
    def __init__(self, cfg):
        os.environ["HF_HUB_OFFLINE"] = "1"
        configure_inference()
        from faster_whisper import WhisperModel
        from piper_tts import PiperVoice

        if not models_ready(cfg):
            raise UserError("Missing voice models. Run python -m jarvis models.")
        self.cfg = cfg
        self.stt = WhisperModel(
            str(cfg.stt_dir),
            device="cpu",
            compute_type="int8",
            cpu_threads=min(4, max(1, (os.cpu_count() or 4) // 2)),
            local_files_only=True,
        )
        self.tts = PiperVoice.load(cfg.tts_file)
        self.detector = None
        if cfg.wake_engine == "openwakeword":
            from openwakeword.model import Model

            wake = (
                Path(cfg.wake_model).expanduser()
                if cfg.wake_model
                else cfg.models / "hey_jarvis_v0.1.onnx"
            )
            if not wake.is_file() or wake.suffix != ".onnx":
                raise UserError("Set JARVIS_WAKE_MODEL to the trained ONNX file.")
            self.detector = Model(
                wakeword_models=[str(wake)],
                inference_framework="onnx",
                melspec_model_path=str(cfg.models / "melspectrogram.onnx"),
                embedding_model_path=str(cfg.models / "embedding_model.onnx"),
            )

    def recognize(self, samples):
        parts, _ = self.stt.transcribe(
            samples.astype(np.float32) / 32768.0,
            language=self.cfg.language,
            beam_size=1,
            condition_on_previous_text=False,
            temperature=0.0,
            vad_filter=False,
        )
        return "".join(part.text for part in parts if part.no_speech_prob < 0.65).strip()

    def synthesize(self, text):
        for part in self.tts.synthesize(text):
            yield part.audio_int16_array.reshape(-1), part.sample_rate
