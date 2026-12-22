"""Hardware sampling, event fan-out and opt-in network lookups."""

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import httpx
import psutil

from .memory import UserError


class Events:
    """All mutation happens on the event loop. Slow consumers cannot stall sampling."""

    def __init__(self):
        self.clients: set[asyncio.Queue] = set()
        self.seq = 0
        self.latest: dict[str, dict] = {}

    def subscribe(self):
        queue = asyncio.Queue(maxsize=96)
        self.clients.add(queue)
        return queue

    def emit(self, event: str, data: dict):
        self.seq += 1
        frame = {"type": event, "seq": self.seq, "at": datetime.now(UTC).isoformat(), "data": data}
        if event in {"voice", "vision", "weather", "telemetry"}:
            self.latest[event] = data
        for queue in self.clients.copy():
            if queue.full():
                if event in {"audio", "hand"} or (
                    event == "gesture" and data.get("action") == "globe"
                ):
                    continue
                # Disconnect congested clients instead of silently dropping control events.
                self.clients.remove(queue)
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)
            else:
                queue.put_nowait(frame)


def sample(interval: float | None = None) -> dict:
    ram = psutil.virtual_memory()
    try:
        battery = psutil.sensors_battery()
    except (AttributeError, OSError, NotImplementedError):
        battery = None
    status = None
    if battery is not None:
        plugged = battery.power_plugged
        state = (
            "unknown"
            if plugged is None
            else "discharging"
            if not plugged
            else "full"
            if battery.percent >= 99.5
            else "plugged_in"
        )
        status = {
            "percent": round(battery.percent, 1),
            "plugged_in": plugged,
            "state": state,
            "charging": None if plugged is None else bool(plugged and battery.percent < 99.5),
        }
    return {
        "cpu_percent": psutil.cpu_percent(interval=interval),
        "ram_percent": ram.percent,
        "ram_used_bytes": ram.total - ram.available,
        "ram_total_bytes": ram.total,
        "battery": status,
    }


async def monitor(events: Events):
    loop = asyncio.get_running_loop()
    # psutil's nonblocking CPU deltas are specific to the calling thread.
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="telemetry") as worker:
        try:
            events.emit("telemetry", await loop.run_in_executor(worker, sample, 0.12))
        except Exception:
            events.emit("error", {"message": "Initial system sample unavailable. Retrying."})
        tick = loop.time()
        while True:
            tick += 1
            await asyncio.sleep(max(0, tick - loop.time()))
            try:
                events.emit("telemetry", await loop.run_in_executor(worker, sample))
            except Exception:
                events.emit("error", {"message": "System counters unavailable."})
            if loop.time() - tick >= 1:
                tick = loop.time()


async def watch_reminders(events: Events, memory):
    due_ids = set()
    while True:
        await asyncio.sleep(1)
        try:
            reminders = await asyncio.to_thread(memory.due)
            for item in reminders:
                if item["id"] not in due_ids:
                    events.emit("reminder", item)
            due_ids = {item["id"] for item in reminders}
        except Exception:
            events.emit("error", {"message": "Could not read the reminder inbox."})
            await asyncio.sleep(4)


class Weather:
    def __init__(self, client: httpx.AsyncClient, enabled: bool):
        self.client = client
        self.enabled = enabled
        self.cache: dict[str, tuple[float, dict]] = {}

    async def fetch(self, city: str) -> dict:
        if not self.enabled:
            raise UserError("Weather networking is disabled.")
        if (
            not city
            or not city.replace(" ", "")
            .replace("-", "")
            .replace("'", "")
            .replace(".", "")
            .isalpha()
        ):
            raise UserError("Specify a city name without a country or postal code.")
        key = city.casefold()
        if key in self.cache and time.monotonic() - self.cache[key][0] < 600:
            return self.cache[key][1]
        try:
            geo = await self.client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "en"},
                timeout=8,
            )
            results = geo.raise_for_status().json().get("results")
            if not results:
                raise UserError("City not found.")
            place = results[0]
            response = await self.client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": place["latitude"],
                    "longitude": place["longitude"],
                    "timezone": "auto",
                    "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "forecast_days": 5,
                },
                timeout=8,
            )
            body = response.raise_for_status().json()
            data = {
                "city": place["name"],
                "country": place.get("country"),
                "timezone": body["timezone"],
                "current": body["current"],
                "current_units": body["current_units"],
                "daily": body["daily"],
                "daily_units": body["daily_units"],
                "source": "https://open-meteo.com/",
                "fetched_at": datetime.now(UTC).isoformat(),
            }
        except (httpx.HTTPError, ValueError, LookupError, TypeError, AttributeError) as exc:
            raise UserError("Open-Meteo is unavailable or returned incomplete data.") from exc
        if len(self.cache) >= 32:
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = (time.monotonic(), data)
        return data
