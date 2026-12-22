"""Loopback configuration and per-account local state."""

import os
import secrets
import stat
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="JARVIS_",
        extra="ignore",
        str_strip_whitespace=True,
    )
    camera_enabled: bool = False
    camera_index: int = Field(0, ge=0, le=24)
    camera_fps: int = Field(24, ge=5, le=45)
    hand_confidence: float = Field(0.50, ge=0.25, le=0.95)
    swipe_mode: Literal["panels", "media"] = "panels"
    port: int = Field(8765, ge=1024, le=65535)
    data_dir: Path = Path("~/.jarvis")
    ollama_url: str = "http://127.0.0.1:11434"
    model: str = Field("qwen3.5:4b", pattern=r"^[a-zA-Z0-9_.:/-]{1,128}$")
    model_timeout: int = Field(150, ge=5, le=600)
    weather_enabled: bool = True
    city: str = Field("", max_length=80)
    desktop_enabled: bool = True
    voice_enabled: bool = False
    wake_phrase: str = Field("Jarvis", min_length=1, max_length=64)
    wake_engine: Literal["whisper", "openwakeword"] = "whisper"
    wake_model: str = ""
    wake_threshold: float = Field(0.55, gt=0, lt=1)
    whisper_model: str = Field("tiny.en", pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")
    piper_voice: str = Field(
        "en_GB-northern_english_male-medium", pattern=r"^[a-z]{2}_[A-Z]{2}-[a-zA-Z0-9_]+-[a-z_]+$"
    )
    speech_rms: float = Field(0.008, gt=0, lt=1)
    end_silence_ms: int = Field(480, ge=240, le=2400)
    language: str = Field("en", pattern=r"^[a-z]{2,3}$")
    input_device: int | None = Field(None, ge=0)
    output_device: int | None = Field(None, ge=0)

    @field_validator("data_dir")
    @classmethod
    def expand(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @field_validator("model")
    @classmethod
    def local_model(cls, value: str) -> str:
        if "cloud" in value.lower():
            raise ValueError("Choose a locally installed model")
        return value

    @field_validator("wake_phrase")
    @classmethod
    def valid_words(cls, value: str) -> str:
        if not any(c.isalnum() for c in value):
            raise ValueError("Enter a spoken phrase")
        return value

    @field_validator("ollama_url")
    @classmethod
    def local_url(cls, value: str) -> str:
        import re

        match = re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):([0-9]{1,5})/?", value)
        if not match or not 1 <= int(match[1]) <= 65535:
            raise ValueError("Ollama must use a local HTTP port")
        return "http://127.0.0.1:" + match[1]

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def models(self) -> Path:
        return self.data_dir / "models"

    @property
    def stt_dir(self) -> Path:
        return self.models / f"whisper-{self.whisper_model}"

    @property
    def tts_file(self) -> Path:
        return self.models / f"{self.piper_voice}.onnx"

    def prepare(self) -> None:
        self.data_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        if os.name == "posix":
            info = self.data_dir.stat()
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
                raise PermissionError("Use a private, user-owned JARVIS_DATA_DIR with mode 0700")

    def _load(self, name: str, generator) -> bytes:
        path = self.data_dir / name
        if not path.exists():
            data = generator()
            try:
                with open(path, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as handle:
                    handle.write(data)
            except FileExistsError:
                pass
        if path.is_symlink() or not path.is_file():
            raise PermissionError(f"Invalid private file {name}")
        if os.name == "posix" and path.stat().st_mode & 0o077:
            raise PermissionError(f"Private file {name} needs mode 0600")
        data = path.read_bytes().strip()
        if len(data) < 32:
            raise ValueError(f"Invalid private file {name}")
        return data

    def token(self) -> str:
        return self._load("api.token", lambda: secrets.token_urlsafe(36).encode()).decode("ascii")

    def cipher(self) -> Fernet:
        if (self.data_dir / "memory.sqlite3").exists() and not (
            self.data_dir / "memory.key"
        ).exists():
            raise RuntimeError("Restore the matching memory.key before opening the database")
        return Fernet(self._load("memory.key", Fernet.generate_key))
