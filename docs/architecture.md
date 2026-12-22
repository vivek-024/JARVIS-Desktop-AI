# Backend architecture and HUD contract

## Process boundaries

One Python process owns the FastAPI service, tool router, memory and optional voice worker. Run one Uvicorn worker on the same machine and account as the desktop. Additional workers would duplicate microphone capture and reminder notifications. The CLI is a separate loopback client.

| Module | Responsibility |
| --- | --- |
| `host.py` | Bind the desktop API, transfer the token through a pipe and shut down on parent exit |
| `gestures.py` | Classify hand poses, apply threshold hysteresis and debounce discrete actions |
| `vision.py` | Capture the newest webcam image, run local MediaPipe Hands and route gestures |
| `config.py` | Load environment and local paths, restrict Ollama to loopback, create private credentials |
| `__main__.py` | Start the service, manage model downloads, inspect installation, call the API |
| `server.py` | Authenticate, validate requests, manage lifecycle, distribute event snapshots |
| `brain.py` | Handle sensitive requests first, maintain short conversations, negotiate tools with Ollama |
| `tools.py` | Define native function schemas, validate inputs, dispatch actions |
| `desktop.py` | Resolve known executables, dispatch OS commands and hold expiring close confirmations |
| `memory.py` | Encrypt notes, query SQLite, schedule reminders and isolate OS keyring access |
| `services.py` | Manage event queues, sample psutil, poll reminders, cache Open-Meteo responses |
| `audio.py` | Provision models, detect speech boundaries, match phrases, compute spectra and synthesize speech |
| `voice.py` | Coordinate the microphone, chime, manual activation, wake detector and audio output |

The event loop handles HTTP, WebSockets, weather and Ollama calls. A dedicated single-thread executor samples CPU deltas using the same thread every second. An independent reminder task runs SQLite queries in a worker. Blocking OS operations also run off the event loop. A separate audio thread sends events back with `call_soon_threadsafe` and schedules the same chat coroutine used by the CLI.

A request can have up to three tool-calling rounds followed by a final answer. Each turn permits at most six calls. Exact duplicates are suppressed. Once a model has seen notes or weather, later rounds are restricted to telemetry and memory reads. Only one chat turn runs at a time. The last four ordinary exchanges per session stay in RAM across at most 16 sessions. Notes persist independently. Conversations involving recall are excluded from history.

## Local transport

The default REST base is `http://127.0.0.1:8765`. Subscribe to `ws://127.0.0.1:8765/v1/events` for server push. The CLI reads the bearer token from `~/.jarvis/api.token`. With a custom state directory, use its `api.token`. The health check is public on loopback. All other HTTP requests and the WebSocket handshake require authentication.

Send `Authorization: Bearer <token>` in the HTTP headers for both transports. Issue requests from the Electron main process or native CLI. Clients must omit the browser Origin header. Requests with an untrusted Host are rejected. Never pass the bearer value to the renderer, URLs, logs or browser storage. This service has no remote-listening mode.

| Method | Route | Input and result |
| --- | --- | --- |
| GET | `/health` | Service liveness and version |
| GET | `/v1/status` | Model, voice, enabled tools, busy state, listener count and latest samples |
| GET | `/v1/model` | Check local Ollama for the configured model. Returns ready, missing or offline |
| POST | `/v1/vision` | Enable or disable the camera with `{"enabled":true}`. Use `{"mode":"panels"}` or `{"mode":"media"}` for swipe routing |
| GET | `/v1/tools` | Available JSON function schemas |
| POST | `/v1/chat` | `{"text":"How much RAM is in use?","session":"desktop"}` returns a reply with tool details |
| POST | `/v1/tools/{name}` | Validated argument object, including `{}` for no arguments |
| POST | `/v1/voice` | `{"action":"start"}`, `listen`, `sleep` or `resume` |
| POST | `/v1/approvals/{id}` | `{"approve":true}` or `{"approve":false}` consumes a close request |
| GET | `/v1/reminders` | Unacknowledged items whose due time has passed |
| POST | `/v1/reminders/{id}/ack` | Send `{}` to acknowledge a due reminder |
| DELETE | `/v1/memories/{id}` | Remove one note or reminder |
| WS | `/v1/events` | Authenticated, receive-only event channel |

Send JSON with a Content-Length up to 65,536 bytes. Empty chat input, messages over 4,000 characters and unrecognized fields are rejected. HTTP 400 reports a rejected operation or service problem, 401 failed authentication, 413 invalid content length and 422 invalid request structure. Check prior tool results before retrying an interrupted turn. A timeout cannot reverse a dispatched action.

## Events

The [shared TypeScript contract](../shared/protocol.ts) defines the discriminated union `HudEvent`. A telemetry frame has the following shape. Numbers here illustrate the schema.

```json
{
  "type": "telemetry",
  "seq": 18,
  "at": "2026-12-17T10:45:00+00:00",
  "data": {
    "cpu_percent": 22.3,
    "ram_percent": 61.2,
    "ram_used_bytes": 10514090720,
    "ram_total_bytes": 17179869184,
    "battery": {
      "percent": 72,
      "plugged_in": true,
      "charging": true,
      "state": "plugged_in"
    }
  }
}
```

Battery presence and AC status depend on the OS. Charging is estimated from external power and charge below 99.5 percent. Hardware charge limits can make the estimate inaccurate. Render the plugged-in status directly where precision matters.

| Events | Consumer behavior |
| --- | --- |
| `hello` | Replace latest state and merge outstanding reminders by numeric ID. Protocol version is 1 |
| `telemetry`, `weather` | Update gauges or weather widget. Display weather units, location, timestamp and attribution to [Open-Meteo](https://open-meteo.com/) |
| `voice` | Show loading, armed, activated, listening, transcribing, thinking, speaking, sleeping, disabled or error |
| `vision` | Camera state, swipe mode and any camera service error |
| `hand` | Pose and 21 normalized x, y, z landmarks, or an empty array when tracking is lost |
| `gesture` | Globe deltas, panel swipe or notification of a backend voice or media action |
| `audio` | Render 32 normalized frequency magnitudes and RMS from mic, TTS or chime |
| `turn`, `tool`, `reply`, `error` | Track turn ID and status, then show the detailed answer and action results. Escape all text |
| `approval`, `decision` | Display a time-limited app-close prompt and submit a human decision via HTTP |
| `reminder`, `ack`, `forgotten` | Add or remove an item using its memory ID |

Timestamps are UTC ISO 8601. Sequence numbers increase per process and reset at restart. A client receives a snapshot on connection and live events afterward. WebSocket control ping and pong are handled by the library. Incoming data frames close the stream. Up to 12 clients can subscribe. Each connection has a 96-frame queue. The server drops excess audio frames and disconnects clients that fall behind on other events. Reconnect with a bounded backoff and rebuild from the snapshot. Ordinary replies and tool calls are transient, so retain the HTTP result for each submitted command. Treat all connected clients as trusted for the same desktop account.

## Voice and local state

The microphone uses a 240 ms pre-roll and configurable silence detection. A command waits up to eight seconds for speech, then captures up to 20 seconds including pre-roll. The optional trained wake detector consumes 80 ms blocks. The default phrase matcher uses 40 ms blocks and local transcription. The microphone closes before the chime, model request and TTS playback. There is no simultaneous listening during playback.

FFT frames use a Hann window and logarithmically spaced bands from 50 Hz to at most 7.9 kHz. The display scale spans −72 dB to 0 dB. The server sends no raw audio or pre-activation transcripts. Device and model latency affect visual synchronization. Smooth the most recent frame and decay the ring when input stops.

The private directory defaults to `~/.jarvis`. POSIX installations require owner-only directory access and private files. On Windows use the default profile directory or a location protected by your user ACL. Keep the token, encryption key, SQLite files and downloaded models outside the source tree. Rotate the API token by stopping the server and removing only `api.token`. Preserve `memory.key` for the life of the database. The OS keyring uses the service name `jarvis-desktop`.

## Desktop integration

OpenCV and MediaPipe Hands run in separate capture and inference threads with a one-frame queue. The mirrored input goes to the local Solutions pipeline bundled with MediaPipe 0.10.21. Palm-scale normalization and two pinch thresholds avoid rapid changes near the grab threshold. Deltas are clamped. A lost hand clears the grab. Swipes have an 850 ms cooldown. Fist and thumb gestures require a stable hold. The backend owns media and voice dispatch. The renderer only navigates or manipulates the globe.

The Electron main process uses a context-isolated sandboxed renderer and a small preload API. It starts the per-project Python environment and receives credentials in a private pipe after a successful loopback bind. The renderer requests named operations. No model or renderer command can provide a raw shell string, arbitrary URL or executable. The desktop listens for its child’s exit and offers a retry if startup fails. Closing the app releases the input pipe so the backend stops.

The renderer loads the Vite production bundle from disk. Its content security policy denies network fetches. The globe uses Three.js, a local Natural Earth coastline mask, a procedurally generated point cloud, a shader grid and additive glow. Animated route markers are decorative. The screen-space frequency ring combines Python analysis with Web Audio measurements of interface feedback. A canvas projection provides a fallback on machines with no WebGL 2.

The process uses the same private directory as the original server. The Python CLI can consume its REST and WebSocket interfaces while the desktop runs. Camera activation and voice start are explicit settings. Swipe mode changes made from the GUI apply to the running process. Change `JARVIS_SWIPE_MODE` in `.env` to set a persistent default. The renderer stores only interface preferences locally.

## Desktop 1.1

GET /v1/devices lists available audio endpoints. POST /v1/device accepts an action of input, output or camera plus index to change the session selection, or mic and speaker to test the current devices. Put voice to sleep before changing audio. POST /v1/cancel stops active generation. Commands already dispatched may finish. Chat accepts an optional speak boolean. WebSocket draft events carry the partial text until the reply replaces it. Only completed model streams can dispatch tools.

## Desktop 1.2

Electron sends bounded, numbered calls to its Python child over private stdin and stdout. The child uses httpx ASGITransport to call the same authenticated FastAPI routes in process. Commands are never automatically replayed. Local HTTP and WebSocket endpoints remain available. The WebSocket handshake includes initial settings. A second status check verifies the command path before the desktop reports Connected. The HUD retries failed status checks, queries stale telemetry and reconnects after 12 seconds without events.
