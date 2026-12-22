# J.A.R.V.I.S. Desktop Assistant

**Version 1.2** · [Download ZIP](https://github.com/asimayazmrd0987-glitch/JARVIS_Desktop_AI/archive/refs/heads/main.zip) · [Windows setup](#windows-setup) · [Voice](#talk-to-jarvis) · [Gestures](#control-the-globe) · [Troubleshooting](#troubleshooting)

JARVIS lets you control your computer by typing, speaking or moving your hand in front of a webcam. You can check system usage, save reminders, launch apps and control music. Add Ollama to chat with an AI model running on your computer.

> **About this copy.** Based on [asimayazmrd0987-glitch/JARVIS_Desktop_AI](https://github.com/asimayazmrd0987-glitch/JARVIS_Desktop_AI) version 1.2. This copy adds an optional holographic core that replaces the globe. See [Holographic core](#holographic-core).

<p align="center">
  <img src="snapshot.png" alt="JARVIS dashboard with the interactive globe, system readings, hand tracking and command bar" width="900">
</p>

> **Already set up on Windows?** Double-click **Start-JARVIS.cmd** in the extracted folder. Keep the entire folder together. You only need to run setup again if something is missing or you want to add voice.

## What do I need?

| What you want to do | What you need |
| --- | --- |
| Use the dashboard, notes, reminders and desktop commands | [Windows setup](#windows-setup) or [macOS and Linux setup](#macos-and-linux-setup) |
| Ask open-ended questions | [Ollama and a local model](#set-up-ai-chat) |
| Speak to JARVIS and hear replies | [Voice setup](#talk-to-jarvis), a microphone and speakers or headphones |
| Rotate the globe with your hand | A webcam and [hand tracking](#control-the-globe) |
| Check the weather | An internet connection and a city name |

You need internet for the initial downloads. You can try the desktop before you download an AI model. The camera and microphone start off.

## Windows setup

### 1. Install the prerequisites once

- [Python for Windows](https://www.python.org/downloads/windows/) — choose **3.11 or 3.12, 64-bit**, with the Python Launcher.
- [Node.js](https://nodejs.org/en/download) — choose **24 LTS** and keep **npm** selected.

Close any open terminal windows after installation. You don't need Git.

### 2. Download and extract the project

1. Select **Code → Download ZIP** on GitHub or [download the ZIP directly](https://github.com/asimayazmrd0987-glitch/JARVIS_Desktop_AI/archive/refs/heads/main.zip).
2. Right-click the ZIP and select **Extract All**. Choose a new folder you can write to, such as a folder under Documents.
3. Open the extracted folder until you see **Start-JARVIS.cmd** and **Setup-Windows.cmd** together. Windows may hide the `.cmd` extension.

### 3. Run these files in order

Keep JARVIS closed during setup. Double-click each file and wait for it to finish before starting the next one.

| Order | File | What happens |
| --- | --- | --- |
| 1 | **Setup-Windows.cmd** | Sets up the desktop, Python environment and hand tracking. Wait for **Setup complete**. |
| 2 | **Setup-Voice.cmd** | Downloads English speech recognition and a British English voice. Wait for **Voice installed**. Skip this step if you only want to type. |
| 3 | **Start-JARVIS.cmd** | Opens JARVIS. Use this file every time you launch the app. |

**Alternative:** `Install-JARVIS.cmd` runs both setup steps together. If you already completed steps 1 and 2, skip it. If only the voice download failed, retry **Setup-Voice.cmd**.

> **“Press any key to continue”** means the window is waiting to close. Read the lines above it to see whether setup succeeded. If you see an error, go to [Troubleshooting](#troubleshooting).

### 4. Check that it works

1. Wait for **Connected** in the upper-right corner. CPU and RAM readings should start updating.
2. Type **What time is it?** in the bottom bar and press Enter. This works without Ollama.
3. Type `/note Test the globe`. Open **Memory** and search for `globe` to find your saved note.

**Connected** means the dashboard can reach the local Python engine. AI chat has a separate connection check.

To close JARVIS, click **X**. To make a desktop shortcut, right-click **Start-JARVIS.cmd** and choose **Show more options → Send to → Desktop (create shortcut)**. Leave the original file in the project folder.

## Set up AI chat

1. Install and open [Ollama](https://ollama.com/download) on the same computer.
2. Open PowerShell or Terminal and run `ollama list`. If you already see `qwen3.5:4b`, skip the download.
3. Otherwise, run the following command and wait for it to finish.

```sh
ollama pull qwen3.5:4b
```

4. In JARVIS, open **Settings → Check**. Try **Write a two-line greeting for ClickLytics.**

The first reply may take longer while the model loads. Text appears as it is generated. **Stop** cancels generation. An action already sent to another app may still finish, so check **Activity** before repeating it.

To use another model, choose one that supports [tool calling](https://docs.ollama.com/capabilities/tool-calling). Set `JARVIS_MODEL` to its exact name from `ollama list` in [your settings file](#save-your-settings) and restart JARVIS.

## Talk to JARVIS

On Windows, complete **Setup-Voice.cmd** first. For other platforms, see [manual voice setup](#manual-voice-setup).

1. Open **Settings**. If voice is already armed, choose **Sleep** before testing devices.
2. Select your microphone and output device. Click **Test speakers**, then **Test mic** and speak during the short test.
3. Close Settings. Click the microphone, choose **Enable voice** and wait for **Armed**.
4. Click the microphone **again**. When you see **Listening**, say **“What time is it?”**

For hands-free use while armed, say **“Jarvis”**, wait for the chime, then ask your question. Choose **Sleep** to release the microphone. Enable **Read typed replies while armed** in Settings if you also want spoken answers to typed questions.

## Control the globe

**With a mouse**, drag to rotate and scroll to zoom. The buttons below the globe let you zoom, pause rotation and recenter. With the globe focused, use the arrow keys and `+` or `-`.

**With a webcam**, turn on **Hand tracking** in the lower-left panel. Face your whole palm toward the camera in good light. The hand shown while the camera is off is a guide. When tracking works, the dots follow your fingers.

| Gesture | Result |
| --- | --- |
| Show an open palm, then pinch your thumb and index finger | Keep the other fingers open and move your hand to rotate the globe on Overview. |
| Move your pinched hand closer or farther away | Zoom in or out. Release the pinch to let go. |
| Swipe an open palm across a quarter of the frame in under half a second | Left goes forward, right goes back. Choose **Settings → Swipe action → Skip tracks** to control music instead. |
| Hold a thumbs-up for about 0.6 seconds | Start listening after voice has been set up and enabled. |
| Hold a fist for about 0.6 seconds | Put voice to sleep. The camera stays on. |

The eye icon hides the hand drawing. **Switch Hand tracking off to release the webcam.** JARVIS processes frames locally and does not save them.

## Holographic core

The center display can project your own picture as a tilting 3D hologram in place of the globe.

1. Save a square image as `hud/local/core.png`, `core.jpg` or `core.webp`.
2. Run `npm run build` in the project folder and restart JARVIS.

Drag, scroll, arrow keys and hand gestures work as they do on the globe. The core brightens with microphone and speech audio. `hud/local` is ignored by git, so your picture stays on your computer. Remove the picture and rebuild to bring the globe back.

## Everyday commands

Press **Ctrl+K** or click **Commands** to browse actions. You can also type these examples in the bottom bar and press Enter.

| Type | What it does |
| --- | --- |
| `/vitals` | Show live system readings |
| `/note Review the demo` | Save a local note |
| `/memory` | Find notes or set a reminder |
| `/activity` | Review this session's replies and actions |
| `/weather Karachi` | Look up current weather and a five-day forecast |
| `/camera` | Turn hand tracking on or off |
| `/listen` or `/sleep` | Start a voice turn or put voice to sleep |
| `/open vscode` | Open Visual Studio Code if installed |
| `/close spotify` | Ask for confirmation before closing Spotify |
| `/media pause`, `/media next`, `/media volume_up` | Control a compatible player or adjust volume |

Supported app names are `browser`, `vscode`, `terminal` and `spotify`. Save your work before approving a close request. It can affect multiple windows.

- **Memory** — choose a date and local time for a reminder. Keep JARVIS running for on-time alerts. Overdue reminders return when you reopen it. Click **Done** to acknowledge one.
- **Activity** — select a reply for details. Clearing the view leaves saved notes intact.
- **Weather** — check the country when several cities share a name. Results are cached for ten minutes.
- **Keyboard** — **Ctrl+1**, **Ctrl+2** and **Ctrl+3** switch tabs. **F11** toggles full screen. **Esc** dismisses the current dialog or reply.

## Save your settings

Device selections in Settings last for the current session. To keep them, close JARVIS and open the `.env` file beside the startup scripts in a text editor. Setup creates it from [the example](.env.example). Edit existing lines, remove a leading `#` to activate a setting, save and reopen JARVIS.

| Setting | When to change it |
| --- | --- |
| `JARVIS_INPUT_DEVICE` and `JARVIS_OUTPUT_DEVICE` | Use the microphone and speaker numbers shown in Settings. |
| `JARVIS_CAMERA_INDEX` | Try `1` if the default camera `0` is wrong. |
| `JARVIS_VOICE_ENABLED=true` | Start listening for the wake phrase on launch after voice setup. |
| `JARVIS_WAKE_PHRASE=Jarvis` | Replace Jarvis with your preferred phrase in Whisper mode. |
| `JARVIS_DESKTOP_ENABLED=true` | Allow app and media commands. Set to `false` to block them. |
| `JARVIS_CITY=Karachi` | Look up this city on connection. Leave it blank for manual searches. |
| `JARVIS_WEATHER_ENABLED=false` | Disable online weather lookups. |

## Troubleshooting

**On Windows, close JARVIS and double-click `Check-JARVIS.cmd`.** Look for lines marked `CHECK`. It checks installed components without opening your microphone or webcam. A missing optional app such as Spotify affects only that launcher.

| What you see | What to try |
| --- | --- |
| Setup cannot find Python or Node.js | Open a new terminal. Check `py -3.12 --version` or `py -3.11 --version`, then `node -v` and `npm -v`. Check the prerequisites above. |
| Launch asks for setup again | Check that you extracted the whole ZIP and opened the same folder you installed into. A shortcut must point to that folder's startup file. |
| **Offline**, **Engine stopped** or empty CPU and RAM readings | Use the engine check below to see the underlying error. |
| **Connected** but chat hangs | Check that Ollama is running. Compare `ollama list` with `JARVIS_MODEL`, then use **Settings → Check**. |
| App or media buttons are disabled | Check the connection and `JARVIS_DESKTOP_ENABLED`. Confirm the target app is installed and supports the requested action. |
| Mic is silent or no speech plays | Allow desktop microphone access in Windows privacy settings. Test both devices in Settings. If speech models are missing, close JARVIS and run **Setup-Voice.cmd**. |
| Camera won't open | Allow desktop camera access, close video-call apps, stop tracking and try another camera in Settings. |
| Globe is slow or blank | Update graphics drivers, close other graphics-heavy apps and restart JARVIS. |

<details>
<summary><strong>Windows engine check for “Offline” or “Engine stopped”</strong></summary>

Close JARVIS. In File Explorer, open the folder containing **Start-JARVIS.cmd**. Type `powershell` in the address bar and press Enter. Run this command.

```powershell
.\.venv\Scripts\python.exe -m jarvis serve
```

- If the server starts, press **Ctrl+C** before opening the desktop again.
- If port `8765` is busy, close the earlier JARVIS server or change `JARVIS_PORT` in `.env` and restart.
- If the error mentions `cryptography`, `fernet` or `_rust`, try a fresh extraction in a new folder and repeat setup. Leave the old folder intact. Do not copy `.venv` or `node_modules` between installations.

If you need help, share your operating system, the step that failed and the last error lines. Remove private paths, tokens and personal information. Never post your entire `.env` file.

</details>

## Privacy and backups

- **Voice** runs locally after setup. Anyone near the microphone can trigger enabled actions. Use Sleep when you don't want JARVIS listening.
- **Weather** sends your city and coordinates to [Open-Meteo](https://open-meteo.com/). For offline use, disable weather and set `OLLAMA_NO_CLOUD=1` in [Ollama's own environment](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features), then restart Ollama. Apps you open may still use the internet.
- **Notes** are encrypted, but the key is stored alongside the database. Anyone with both can read them. Keep passwords out of notes and chat.
- **Backups** — close JARVIS and protect the whole `~/.jarvis` folder, including the database and matching key. On Windows, enter `%USERPROFILE%\.jarvis` in File Explorer. If you changed `JARVIS_DATA_DIR`, back up that location instead.

For an upgrade from version 1.1, follow [START-HERE.txt](START-HERE.txt). Back up any source changes before replacing project files.

## macOS and Linux setup

Install CPython 3.11 or 3.12 with venv support and Node.js 24 with npm. On Debian or Ubuntu, install GTK 3, the usual Electron desktop libraries, OpenGL and libportaudio2. Install any desired system media helpers listed below. Run from the extracted project folder in a graphical desktop session.

```bash
bash setup.sh
npm start
```

Run `npm start` for later launches. On macOS grant camera and microphone permissions when requested and allow automation for the apps you control. Availability of transparency and native media controls depends on the operating system and window manager. Use a supported Python wheel architecture. The desktop dependency sets target Windows x64, Linux x64 and Apple Silicon.

## Manual voice setup

Windows users can use **Setup-Voice.cmd**. For the commands below, use `.venv/bin/python` on macOS or Linux and `.\.venv\Scripts\python.exe` on Windows wherever you see `python`.

<details>
<summary><strong>Install speech models and configure wake detection</strong></summary>

Voice starts disabled so installing the service leaves the microphone closed. On Debian or Ubuntu install the PortAudio runtime with `sudo apt install libportaudio2`. On macOS, install PortAudio with Homebrew if sounddevice cannot find it. Allow microphone access for the terminal or Python on systems that require it.

```bash
python -m pip install -r requirements-desktop.txt -r requirements-voice.txt
python -m jarvis models
python -m jarvis doctor
```

The explicit models command downloads [faster-whisper](https://github.com/SYSTRAN/faster-whisper) `tiny.en` and the [British English Piper voice](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_GB/northern_english_male/medium). Installers and weights require internet or an equivalent offline transfer. No weights are bundled. Review the voice and model licenses before redistribution.

For automatic wake detection at startup, set these values in `.env` and restart.

```dotenv
JARVIS_VOICE_ENABLED=true
JARVIS_WAKE_ENGINE=whisper
JARVIS_WAKE_PHRASE=Jarvis
```

Say **“Jarvis”**, pause for the chime, then speak a command. You can also say **“Jarvis, what is my battery level?”** in one utterance. In that case the chime follows end-of-speech detection. A new phrase such as `Night Watch` works after editing the setting and restarting. The default mode transcribes above-threshold speech locally and checks the beginning of the utterance. This costs more CPU than a trained detector and can miss speech while processing the previous utterance.

- `python -m jarvis voice listen` starts one manual turn. Wait for the chime.
- `python -m jarvis voice sleep` stops listening and interrupts playback. Wait for the `sleeping` event before resuming. A dispatched OS action can still finish.
- `python -m jarvis voice resume` returns to wake detection.
- `python -m jarvis events --audio` shows microphone, chime and speech frequency frames. Voice turns play spoken replies. Settings can also read typed replies while voice is armed.

If the noise floor triggers capture, increase `JARVIS_SPEECH_RMS` from 0.008. If short phrases are missed, lower it. The voice worker converts native device rates when direct mono capture or playback fails. Use the device indices from `doctor` to select another input or output. Restart after changing devices or settings.

**Optional trained wake detector**

Install `requirements-wake.txt` in place of the voice manifest. It includes the voice dependencies. Set `JARVIS_WAKE_ENGINE=openwakeword` and `JARVIS_WAKE_PHRASE=Hey Jarvis`, then run `python -m jarvis models` again. The bundled selection in the downloader is the pretrained **Hey Jarvis** detector. Say it separately and wait for the chime. To use a custom trained detector, set `JARVIS_WAKE_MODEL` to its trusted local ONNX path and match the phrase label. Changing the label alone cannot retrain a detector. See [openWakeWord](https://github.com/dscripka/openWakeWord) for model licensing and training.

</details>

## Advanced reference

Run commands from the project folder using the project interpreter described above. Keep the desktop running for commands that contact the service. Close it before starting a separate server.

<details>
<summary><strong>Terminal commands, supported apps and platform differences</strong></summary>

Use `python -m jarvis tools` for current schemas. The following table is for terminal users. The HUD slash commands are listed above. The table shows JSON arguments for `python -m jarvis tool NAME`. PowerShell can pipe a single-quoted JSON string to the command with a trailing `-` such as '{"city":"Karachi"}' piped into `python -m jarvis tool get_weather -`.

| Tool | Example input | Effect |
| --- | --- | --- |
| `get_telemetry` | `{}` | Read the latest hardware sample |
| `get_weather` | `{"city":"Karachi"}` | Return current conditions and five forecast days |
| `open_app` | `{"app":"vscode"}` | Request a desktop launch |
| `close_app` | `{"app":"spotify"}` | Create a 45-second one-use confirmation |
| `control_media` | `{"action":"next"}` | Send a playback command |
| `save_memory` | `{"text":"Review prototype","due_at":"2030-04-06T17:30:00+05:00"}` | Save a reminder with an explicit offset. Omit the time for a note |
| `recall_memory` | `{"query":"prototype","limit":5}` | Rank matching notes by shared words, then recency |

Weather uses [Open-Meteo](https://open-meteo.com/) and its geocoder. The city and resolved coordinates leave the computer during a lookup. The first city match is used. Check the country in the result. The cache lasts ten minutes. Set `JARVIS_CITY` to choose a default, or leave it blank and name a city in each request.

Approve a close with `python -m jarvis approve ID` or decline with `python -m jarvis reject ID`, replacing ID with the returned `approval_id`. Review the app first. On some platforms the close request reaches multiple windows. The assistant never force-kills a process. Desktop requests report dispatch, and applications can ignore them or prompt to save work.

| Platform | Browser and terminal selection | Controls |
| --- | --- | --- |
| Windows | Edge, Chrome or Firefox. Windows Terminal or Command Prompt | Win32 media commands and PowerShell CloseMainWindow. Store-only apps may lack a discoverable executable |
| macOS | Safari and Terminal | AppleScript controls Spotify when running, otherwise Music. Grant Automation permissions if prompted |
| Linux | Firefox, Chrome or Chromium. GNOME Terminal, Konsole or xterm | Install playerctl and wpctl or pactl. Graceful close uses wmctrl under X11 or compatible XWayland windows |

All platforms also support `vscode` and `spotify` when installed in a recognized location. The other IDs are `browser` and `terminal`. Media actions are `play`, `pause`, `play_pause`, `next`, `previous`, `volume_up` and `volume_down`. No command accepts a shell string, arbitrary path or URL. Set `JARVIS_DESKTOP_ENABLED=false` to disable all desktop actions. Wake detection cannot authenticate a person. Anyone audible to the microphone may trigger enabled actions.

</details>


<details>
<summary><strong>Reminders, encryption and credential storage</strong></summary>

`python -m jarvis reminders` lists the oldest 50 due, unacknowledged reminders. The service emits each due item over the event stream and repeats outstanding reminders in reconnect snapshots. Acknowledge with `python -m jarvis ack ID`. Delete a memory or cancel a reminder with `python -m jarvis forget ID`. The scheduler runs while the server is open and recovers overdue items after a restart.

Normal note text is encrypted with Fernet before SQLite receives it. IDs and timestamps remain visible. The encryption key lives alongside the database in the private user directory. A process that can read both can decrypt notes. Keep backups of the database and its matching key together in protected storage. Stop the server before copying them. Shell history, terminal output and authenticated event clients may contain private information.

Use these interactive commands for credentials. The set command accepts hidden input and can replace an existing entry. The get command displays it locally.

```bash
python -m jarvis secret set "Wi-Fi password"
python -m jarvis secret get "Wi-Fi password"
```

An explicit request in the form “Remember my Wi-Fi password is …” is intercepted before Ollama and saved only to an available native OS credential store. Voice cannot replace existing entries or retrieve them. Recognition can change punctuation and case. Use the hidden prompt for exact values. Credential detection is heuristic. Keep secrets out of general chat and ordinary notes. If no compatible OS store is available, credential storage fails closed.

</details>


<details>
<summary><strong>Project folders, rebuilding the interface and running tests</strong></summary>

- `electron/main.cjs` and `electron/preload.cjs` implement desktop lifecycle, authentication, native window controls and the restricted IPC bridge.
- `hud/` contains the React screens, Web Audio feedback, Three.js globe, FFT ring and styling. `shared/protocol.ts` defines typed events. `dist/` contains the compiled interface, local fonts and coastline geometry.
- `jarvis/` contains the backend and capture worker. `tests/` contains the automated suite. Read [architecture and protocol](docs/architecture.md) for the data flow. See [third-party notices](docs/THIRD_PARTY_NOTICES.txt) for bundled assets.

The desktop scripts install all dependencies into the project. To modify and rebuild the HUD, run `npm run build`, then `npm start`. Use `npm run dev` to build and start in one command. The Vite output runs through Electron’s preload bridge. Opening index.html directly in a browser does not provide backend access.

For Windows tests, use PowerShell from this directory.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check jarvis tests
npm run typecheck
```

On Linux and macOS replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`. The suite uses isolated temporary data, mocked desktop controls and model replies, synthetic hand paths, simulated video frames and audio samples. For a manual device check, enable the camera, show a palm, pinch to drag and toggle the camera off. Check the microphone with a short harmless request before allowing voice automation.

</details>
