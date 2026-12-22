"""One schema and validation path for both Ollama and direct local commands."""

import asyncio
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, field_validator

from . import desktop
from .memory import CREDENTIAL, UserError
from .services import Weather, sample


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class AppArgs(Args):
    app: desktop.App


class MediaArgs(Args):
    action: desktop.Media


class WeatherArgs(Args):
    city: str = Field("", max_length=80, description="City name alone. Omit for configured city.")


class SaveArgs(Args):
    text: str = Field(min_length=1, max_length=2000)
    due_at: AwareDatetime | None = Field(
        None, description="Optional ISO 8601 reminder time with UTC offset"
    )

    @field_validator("due_at", mode="before")
    @classmethod
    def iso_only(cls, v):
        if (
            v is not None
            and not isinstance(v, datetime)
            and (not isinstance(v, str) or "T" not in v)
        ):
            raise ValueError("Expected ISO 8601 timestamp")
        return v


class RecallArgs(Args):
    query: str = Field("", max_length=200)
    limit: int = Field(5, ge=1, le=10, strict=True)


DEFINITIONS = {
    "get_telemetry": (Args, "Read current CPU, RAM and battery measurements."),
    "open_app": (AppArgs, "Launch an allowed app on explicit request."),
    "close_app": (AppArgs, "Request a local confirmation to close an app. This does not close it."),
    "control_media": (MediaArgs, "Send one playback or volume action on explicit request."),
    "get_weather": (WeatherArgs, "Fetch current weather and a five-day forecast from Open-Meteo."),
    "save_memory": (
        SaveArgs,
        "Save one requested fact, note or dated reminder. Never save credentials.",
    ),
    "recall_memory": (
        RecallArgs,
        "Find matching personal notes by keywords. Empty query returns recent notes.",
    ),
}


class Router:
    def __init__(self, settings, events, memory, client):
        self.cfg = settings
        self.events = events
        self.memory = memory
        self.weather = Weather(client, settings.weather_enabled)
        self.approvals = desktop.Approvals()
        self.enabled = set(DEFINITIONS)
        if not settings.desktop_enabled:
            self.enabled -= {"open_app", "close_app", "control_media"}
        if not settings.weather_enabled:
            self.enabled.discard("get_weather")

    def schemas(self):
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": desc,
                    "parameters": model.model_json_schema(),
                },
            }
            for name, (model, desc) in DEFINITIONS.items()
            if name in self.enabled
        ]

    async def run(self, name: str, args: dict) -> dict:
        if name not in self.enabled:
            raise UserError("Unknown or disabled tool.")
        try:
            obj = DEFINITIONS[name][0].model_validate(args)
        except ValidationError as exc:
            raise UserError(
                "Invalid tool arguments. Check the schema, values and time zone."
            ) from exc
        if name == "get_telemetry":
            data = self.events.latest.get("telemetry") or await asyncio.to_thread(sample, 0.15)
        elif name == "save_memory":
            data = await asyncio.to_thread(self.memory.save, obj.text, obj.due_at)
        elif name == "recall_memory":
            data = await asyncio.to_thread(self.memory.recall, obj.query, obj.limit)
        elif name == "get_weather":
            city = obj.city or self.cfg.city
            if CREDENTIAL.search(city):
                raise UserError("Invalid city.")
            data = await self.weather.fetch(city)
            self.events.emit("weather", data)
        elif name == "open_app":
            data = await asyncio.to_thread(desktop.application, obj.app)
        elif name == "close_app":
            data = self.approvals.request(obj.app)
            self.events.emit("approval", data)
        elif name == "control_media":
            data = await asyncio.to_thread(desktop.media, obj.action)
        else:
            raise UserError("Unknown tool.")
        self.events.emit("tool", {"name": name, "ok": True})
        return data

    async def decide(self, identifier: str, approve: bool):
        app = self.approvals.take(identifier)
        if not approve:
            result = {"app": app, "status": "cancelled"}
        else:
            result = await asyncio.to_thread(desktop.application, app, True)
        self.events.emit("decision", result)
        return result
