import { Devices } from './devices'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Activity,
  AudioLines,
  Bell,
  Boxes,
  Braces,
  ChevronRight,
  Command,
  Database,
  Globe2,
  Hand,
  HelpCircle,
  LayoutGrid,
  Mic,
  MicOff,
  Minus,
  Music,
  OctagonAlert,
  Pause,
  Play,
  SendHorizontal,
  Settings2,
  SkipBack,
  SkipForward,
  Square,
  Terminal,
  Volume1,
  Volume2,
  X,
} from 'lucide-react'
import '@fontsource/orbitron/latin-600.css'
import '@fontsource/orbitron/latin-800.css'
import '@fontsource/jetbrains-mono/latin-400.css'
import '@fontsource/jetbrains-mono/latin-600.css'
import './style.css'
import { api, type Link, type Model, type Status } from './bridge'
import { change } from './earth'
import { signal } from './signal'
import {
  clock,
  Earth,
  err,
  Forecast,
  label,
  LogPanel,
  Memories,
  Modal,
  Panel,
  Switch,
  TimePanel,
  Tracking,
  Vitals,
  type Log,
} from './widgets'
import type {
  App as AppId,
  EventPayload,
  Hand as HandData,
  Media,
  Note,
  Reply,
  Telemetry,
  Vision,
  Voice,
  Weather,
} from '../shared/protocol'

const pages = ['Overview', 'Memory', 'Activity'] as const
type ModalId =
  'commands' | 'weather' | 'settings' | 'gestures' | 'voice' | 'details' | null
const apps = [
  ['browser', 'Browser', Globe2],
  ['vscode', 'VS Code', Braces],
  ['terminal', 'Terminal', Terminal],
  ['spotify', 'Spotify', Music],
] as const
const mediaKeys = [
  ['volume_down', 'Volume down', Volume1],
  ['previous', 'Previous track', SkipBack],
  ['play_pause', 'Play or pause', Play],
  ['next', 'Next track', SkipForward],
  ['volume_up', 'Volume up', Volume2],
] as const
const noHand: HandData = { points: [], pose: 'none' }
const actions: Record<string, string> = {
  control_media: 'Media command sent',
  save_memory: 'Memory stored',
  get_weather: 'Weather updated',
  get_telemetry: 'Vitals requested',
  close_app: 'Awaiting confirmation',
  open_app: 'Launch requested',
}
const initialVoice: Voice = { state: 'disabled' }
function Brand() {
  return (
    <div className="brand">
      <svg
        width="46"
        height="46"
        viewBox="0 0 48 48"
        fill="none"
        stroke="currentColor"
      >
        <circle
          cx="24"
          cy="24"
          r="21.5"
          strokeWidth="1"
          strokeDasharray="33 3 5 4"
        />
        <circle
          cx="24"
          cy="24"
          r="18"
          strokeWidth="2.5"
          strokeDasharray="29 8.7"
        />
        <path
          d="M10 17H38L24 40Z"
          fill="currentColor"
          fillOpacity=".17"
          strokeWidth="1.75"
          strokeLinejoin="round"
        />
        <path d="M17 21H31L24 32Z" fill="#8effff" />
        <path d="M9 14H39M21 11H27" strokeWidth="1.5" />
      </svg>
      <h1>J.A.R.V.I.S.</h1>
    </div>
  )
}

function App() {
  const [link, setLink] = useState<Link>({ state: 'starting' }),
    [status, configure] = useState<Status>(),
    [model, setModel] = useState<Model>()
  const [page, navigate] = useState(0),
    [modal, show] = useState<ModalId>(null),
    [input, setInput] = useState('')
  const [logs, log] = useState<Log[]>([]),
    [replies, store] = useState<Reply[]>([]),
    [reply, answer] = useState<Reply>(),
    [detail, read] = useState<Reply>()
  const [due, remind] = useState<Note[]>([]),
    [approvals, approve] = useState<
      (EventPayload['approval'] & { until: number })[]
    >([])
  const [data, gauges] = useState<Telemetry>(),
    [weather, forecast] = useState<Weather>(),
    [voice, speak] = useState<Voice>(initialVoice)
  const [vision, tracking] = useState<Vision>({ state: 'off', mode: 'panels' }),
    [hand, locate] = useState<HandData>(noHand)
  const [draft, setDraft] = useState('')
  const [aloud, readAloud] = useState(false)
  const [busy, think] = useState(false),
    [refresh, changed] = useState(0),
    [message, toast] = useState<{ text: string; bad: boolean }>()
  const [channelReady, ready] = useState(false)
  const [glass, translucent] = useState(localStorage.getItem('glass') === 'on')
  const [pip, preview] = useState(localStorage.getItem('preview') !== 'off')
  const [sounds, tone] = useState(localStorage.getItem('feedback') !== 'off')
  const toastTimer = useRef<number>(0),
    field = useRef<HTMLInputElement>(null)
  const connected = link.state === 'online' && !!status && channelReady,
    approval = approvals[0],
    reminder = due[0]
  function record(text: string, kind: Log['kind'] = 'info') {
    log((old) =>
      [{ text, kind, time: clock(new Date()) }, ...old].slice(0, 120),
    )
  }
  function notify(text: string, bad = false) {
    window.clearTimeout(toastTimer.current)
    toast({ text, bad })
    if (bad) record(text, 'warning')
    toastTimer.current = window.setTimeout(
      () => toast(undefined),
      bad ? 6500 : 3200,
    )
  }
  function fail(e: unknown) {
    notify(err(e), true)
  }
  function setPreview() {
    localStorage.setItem('preview', pip ? 'off' : 'on')
    preview(!pip)
  }
  function inspect(r: Reply) {
    read(r)
    show('details')
  }
  function receive(r: Reply) {
    store((old) => [r, ...old.filter((o) => o.id !== r.id)].slice(0, 20))
    answer(r)
  }
  function checkModel() {
    api
      .request('model')
      .then((m) => setModel(m))
      .catch(() => setModel(undefined))
  }
  useEffect(() => {
    let checked = 0,
      generation = 0,
      lastSample = 0,
      online = false,
      polling = false,
      verified = false
    async function sync() {
      if (!online || polling) return
      polling = true
      const current = generation
      try {
        const st = await api.request('status')
        if (current !== generation) return
        configure(st)
        checked = Date.now()
        ready(true)
        if (!verified) record('Command channel ready', 'ok')
        verified = true
        if (st.latest.telemetry) gauges(st.latest.telemetry)
        if (st.latest.voice) speak(st.latest.voice)
        if (st.latest.vision) tracking(st.latest.vision)
      } catch {
        if (current === generation) {
          if (verified) record('Command channel lost', 'warning')
          ready(false)
          verified = false
          notify('Command channel unavailable. Retrying…', true)
        }
      } finally {
        polling = false
      }
    }
    const recovery = setInterval(() => {
      if (
        online &&
        (!verified ||
          Date.now() - checked > 12000 ||
          Date.now() - lastSample > 4000)
      )
        void sync()
    }, 2500)
    const unsubscribe = api.events((e) => {
      switch (e.type) {
        case 'hello': {
          const s = e.data.latest
          gauges(s.telemetry)
          forecast(s.weather)
          s.voice && speak(s.voice)
          s.vision && tracking(s.vision)
          remind(e.data.reminders)
          locate(noHand)
          record('Local engine online', 'ok')
          online = true
          const st = e.data.status
          if (st) {
            configure(st)
            think(st.busy)
            if (!s.weather && st.city && st.tools.includes('get_weather'))
              api.request('weather', { city: st.city }).catch(fail)
          }
          lastSample = s.telemetry ? Date.now() : 0
          void sync()
          checkModel()
          break
        }
        case 'telemetry':
          lastSample = Date.now()
          gauges(e.data)
          break
        case 'weather':
          forecast(e.data)
          break
        case 'audio':
          signal.input(e.data)
          break
        case 'vision':
          tracking(e.data)
          if (e.data.state !== 'active') locate(noHand)
          if (e.data.message) notify(e.data.message, true)
          else if (e.data.state === 'active' || e.data.state === 'off')
            record('Camera ' + e.data.state)
          break
        case 'hand':
          locate(e.data)
          break
        case 'gesture': {
          const g = e.data
          if (g.action === 'globe') {
            change(g.dx, g.dy, g.zoom)
            break
          }
          if (g.action === 'swipe' && g.mode === 'panels')
            navigate((n) => (n + (g.direction === 'left' ? 1 : 2)) % 3)
          record('Gesture · ' + (g.action === 'swipe' ? g.direction : g.action))
          break
        }
        case 'voice':
          speak(e.data)
          if (e.data.message) notify(e.data.message, true)
          else record('Voice · ' + label(e.data.state))
          break
        case 'draft':
          setDraft(e.data.text)
          break
        case 'turn':
          setDraft('')
          think(e.data.state === 'thinking')
          if (e.data.state === 'thinking') answer(undefined)
          break
        case 'tool':
          if (e.data.name === 'save_memory') changed((i) => i + 1)
          if (e.data.name !== 'recall_memory')
            record(
              e.data.ok
                ? actions[e.data.name] || label(e.data.name)
                : label(e.data.name) + ' failed',
              e.data.ok ? 'ok' : 'warning',
            )
          break
        case 'error':
          notify(e.data.message, true)
          break
        case 'reply':
          record('Response received', 'ok')
          receive(e.data)
          break
        case 'approval':
          approve((old) => [
            ...old,
            { ...e.data, until: Date.now() + e.data.expires_in * 1000 },
          ])
          show(null)
          break
        case 'decision':
          record(
            'status' in e.data
              ? 'Close cancelled'
              : 'Close sent · ' + e.data.app,
          )
          break
        case 'reminder':
          remind((old) =>
            old.some((n) => n.id === e.data.id) ? old : [...old, e.data],
          )
          record('Reminder due')
          break
        case 'ack':
        case 'forgotten':
          remind((old) => old.filter((n) => n.id !== e.data.id))
          changed((i) => i + 1)
          break
      }
    })
    const off = api.link((l) => {
      setLink(l)
      if (l.state !== 'online') {
        online = false
        verified = false
        generation++
        ready(false)
        configure(undefined)
        think(false)
        setDraft('')
        gauges(undefined)
        locate(noHand)
        setModel(undefined)
        tracking({ state: 'off', mode: 'panels' })
        speak(initialVoice)
      }
    })
    api.window('ready')
    const poll = setInterval(checkModel, 30000)
    return () => {
      generation++
      clearInterval(recovery)
      unsubscribe()
      off()
      clearInterval(poll)
      clearTimeout(toastTimer.current)
    }
  }, [])
  useEffect(() => {
    if (!approval) return
    const timer = setTimeout(
      () => {
        approve((old) => old.slice(1))
        record('Close request expired', 'warning')
      },
      Math.max(0, approval.until - Date.now()),
    )
    return () => clearTimeout(timer)
  }, [approval])
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'F11') {
        e.preventDefault()
        api.window('fullscreen')
      }
      if (modal) return
      if (e.key === 'Escape') {
        answer(undefined)
        toast(undefined)
        field.current?.blur()
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        show('commands')
      }
      if ((e.ctrlKey || e.metaKey) && ['1', '2', '3'].includes(e.key)) {
        e.preventDefault()
        navigate(Number(e.key) - 1)
      }
      if (
        e.key === '/' &&
        !(
          e.target instanceof HTMLInputElement ||
          e.target instanceof HTMLTextAreaElement
        )
      ) {
        e.preventDefault()
        show('commands')
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [modal])
  async function decide(yes: boolean) {
    if (!approval) return
    approve((old) => old.slice(1))
    try {
      await api.request('decision', { id: approval.approval_id, approve: yes })
      notify(yes ? 'Close request sent' : 'Cancelled')
    } catch (e) {
      fail(e)
    }
  }
  function camera(enabled: boolean) {
    api.request('vision', { enabled }).catch(fail)
  }
  function microphone() {
    if (voice.state === 'disabled' || voice.state === 'error') {
      show('voice')
      return
    }
    api
      .request('voice', {
        action:
          voice.state === 'armed' || voice.state === 'sleeping'
            ? 'listen'
            : 'sleep',
      })
      .catch(fail)
  }
  function media(action: Media) {
    api
      .request('media', { action })
      .then(() => notify('Media · ' + label(action)))
      .catch(fail)
  }
  async function launch(app: AppId, closing = false) {
    show(null)
    try {
      if (closing) await api.request('close', { app })
      else {
        const r = await api.request('open', { app })
        notify('Opening ' + r.target)
      }
    } catch (e) {
      fail(e)
    }
  }
  async function run(text: string) {
    if (!text.trim()) return
    if (busy && !text.trim().startsWith('/')) {
      notify('Stop the current answer first, or use a / command.')
      return
    }
    setInput('')
    const match = text.trim().match(/^\/(\S*)\s*(.*)$/)
    if (match) {
      const [, op, arg] = match
      try {
        if (op === 'weather') {
          if (arg) await api.request('weather', { city: arg })
          show('weather')
        } else if (op === 'note' && arg) {
          await api.request('save', { text: arg })
          notify('Memory saved')
        } else if (op === 'memory') navigate(1)
        else if (op === 'activity') navigate(2)
        else if (op === 'camera') {
          navigate(0)
          camera(vision.state !== 'active')
        } else if (op === 'listen') microphone()
        else if (op === 'sleep') await api.request('voice', { action: 'sleep' })
        else if (op === 'vitals') {
          navigate(0)
          notify('Current system measurements are on the left.')
        } else if (op === 'open' || op === 'close') {
          if (!apps.some(([id]) => id === arg))
            throw Error('Choose browser, vscode, terminal or spotify.')
          await launch(arg as AppId, op === 'close')
        } else if (op === 'media') media(arg as Media)
        else show('commands')
      } catch (e) {
        fail(e)
      }
      return
    }
    think(true)
    try {
      const result = await api.request('chat', {
        text: text.trim(),
        speak: aloud && voice.state === 'armed',
      })
      receive(result)
      checkModel()
    } catch (e) {
      fail(e)
      checkModel()
    } finally {
      think(false)
    }
  }
  const mode = busy
    ? 'Thinking'
    : voice.state === 'disabled'
      ? 'Standby'
      : voice.state === 'error'
        ? 'Voice offline'
        : label(voice.state)
  const voiceBusy = [
    'listening',
    'activated',
    'speaking',
    'thinking',
    'transcribing',
  ].includes(voice.state)
  const closeModal = () => show(null)
  const onlineText = connected
    ? 'Connected'
    : link.state === 'error'
      ? 'Offline'
      : 'Connecting'
  return (
    <div
      className={'shell ' + (glass ? 'glass' : 'solid')}
      onClickCapture={(e) => {
        if ((e.target as HTMLElement).closest('button')) signal.sound()
      }}
    >
      <div className="sky" />
      <header className="topbar">
        <Brand />
        <nav>
          {pages.map((name, i) => {
            const Icon = [LayoutGrid, Database, Activity][i]
            return (
              <button
                key={name}
                title={'Ctrl + ' + (i + 1)}
                className={i === page ? 'selected' : ''}
                onClick={() => navigate(i)}
              >
                <Icon size={16} />
                {name}
              </button>
            )
          })}
        </nav>
        <div className="system">
          <span
            className={'link ' + (connected ? 'up' : '')}
            title="JARVIS 1.2 · Local command connection"
          >
            <i className={'dot ' + (connected ? 'green' : '')} />
            {onlineText}
          </span>
          <button
            title="Settings"
            onClick={() => {
              checkModel()
              show('settings')
            }}
          >
            <Settings2 size={19} />
          </button>
          <i className="sep" />
          <button title="Minimize" onClick={() => api.window('minimize')}>
            <Minus size={16} />
          </button>
          <button
            title="Maximize or restore"
            onClick={() => api.window('maximize')}
          >
            <Square size={13} />
          </button>
          <button
            className="quit"
            title="Close JARVIS"
            onClick={() => api.window('quit')}
          >
            <X size={17} />
          </button>
        </div>
      </header>
      <main>
        <aside className="left-rail">
          <Vitals data={data} />
          <Tracking
            vision={vision}
            setVision={camera}
            hand={hand}
            help={() => show('gestures')}
            pip={pip}
            toggle={setPreview}
          />
        </aside>
        <section className="center">
          {page === 0 ? (
            <Earth status={connected ? mode : onlineText} />
          ) : page === 1 ? (
            <Memories notify={notify} refresh={refresh} />
          ) : (
            <Panel
              title="Activity"
              icon={Terminal}
              cls="workspace"
              actions={
                <button
                  className="text-button"
                  onClick={() => {
                    log([])
                    store([])
                    answer(undefined)
                  }}
                >
                  Clear view
                </button>
              }
            >
              <div className="work-scroll">
                {replies.length > 0 && <h3>Assistant replies</h3>}
                {replies.map((r) => (
                  <button
                    key={r.id}
                    className="reply-entry"
                    onClick={() => inspect(r)}
                  >
                    <span>{r.text}</span>
                    <ChevronRight size={17} />
                  </button>
                ))}
                <h3>Session events</h3>
                {logs.map((l, i) => (
                  <div className={'log ' + l.kind} key={i}>
                    <time>{l.time}</time>
                    <span>{l.text}</span>
                  </div>
                ))}
                {!logs.length && <p className="muted">No recent events.</p>}
              </div>
            </Panel>
          )}
          <section className="floating" aria-live="polite">
            {link.state === 'online' && !connected && (
              <div className="notice">
                <span>Checking command channel…</span>
                <button
                  className="text-button"
                  onClick={() => api.window('retry')}
                >
                  Reconnect
                </button>
              </div>
            )}
            {link.state === 'error' && (
              <div className="notice bad">
                <span>{link.message}</span>
                <button className="primary" onClick={() => api.window('retry')}>
                  Retry
                </button>
              </div>
            )}
            {busy && (
              <div className="notice response">
                <div className="grow">
                  <strong>{draft ? 'J.A.R.V.I.S.' : 'Processing…'}</strong>
                  <p>{draft.slice(-360)}</p>
                </div>
                <button
                  className="text-button"
                  onClick={() => api.request('cancel').catch(fail)}
                >
                  Stop
                </button>
              </div>
            )}
            {message && (
              <div className={'notice ' + (message.bad ? 'bad' : '')}>
                <span>{message.text}</span>
                <button title="Dismiss" onClick={() => toast(undefined)}>
                  <X size={17} />
                </button>
              </div>
            )}
            {approval ? (
              <div className="notice">
                <OctagonAlert />
                <span>Close {approval.app}? Save your work first.</span>
                <button className="text-button" onClick={() => decide(false)}>
                  Cancel
                </button>
                <button className="primary" onClick={() => decide(true)}>
                  Close app
                </button>
              </div>
            ) : reminder ? (
              <div className="notice">
                <Bell />
                <span>{reminder.text}</span>
                <button
                  className="primary"
                  onClick={() =>
                    api.request('ack', { id: reminder.id }).catch(fail)
                  }
                >
                  Done
                </button>
              </div>
            ) : (
              reply && (
                <div className="notice response">
                  <AudioLines />
                  <div className="grow">
                    <strong>J.A.R.V.I.S.</strong>
                    <p>{reply.text}</p>
                    <button
                      className="text-button"
                      onClick={() => inspect(reply)}
                    >
                      View details <ChevronRight size={14} />
                    </button>
                  </div>
                  <button
                    title="Dismiss response"
                    onClick={() => answer(undefined)}
                  >
                    <X size={17} />
                  </button>
                </div>
              )
            )}
          </section>
        </section>
        <aside className="right-rail">
          <TimePanel weather={weather} open={() => show('weather')} />
          <LogPanel logs={logs} open={() => navigate(2)} />
        </aside>
      </main>
      <footer>
        <button
          className="launcher"
          title="Commands and apps (Ctrl+K)"
          onClick={() => show('commands')}
        >
          <Boxes size={22} />
          <span>Commands</span>
        </button>
        <form
          className="command"
          onSubmit={(e) => {
            e.preventDefault()
            run(input)
          }}
        >
          <Terminal size={21} />
          <input
            ref={field}
            type="text"
            autoComplete="off"
            maxLength={4000}
            placeholder={
              busy
                ? 'Processing request…'
                : 'Ask J.A.R.V.I.S. or type / for commands'
            }
            aria-label="Ask JARVIS"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button
            type="submit"
            title="Send command"
            disabled={
              !connected ||
              (busy && !input.trim().startsWith('/')) ||
              !input.trim()
            }
          >
            <SendHorizontal size={19} />
          </button>
          <i className="sep" />
          <button
            type="button"
            className={'mic ' + (voiceBusy ? 'listening' : '')}
            onClick={microphone}
            title={voiceBusy ? 'Sleep' : 'Voice controls'}
          >
            {voiceBusy ? <MicOff /> : <Mic />}
          </button>
        </form>
        <div className="media">
          {mediaKeys.map(([action, title, Icon]) => (
            <button
              key={action}
              title={title}
              onClick={() => media(action)}
              disabled={!connected || !status?.tools.includes('control_media')}
            >
              {action === 'play_pause' ? (
                <span className="toggleplay">
                  <Play size={13} fill="currentColor" />
                  <Pause size={13} fill="currentColor" />
                </span>
              ) : (
                <Icon size={17} />
              )}
            </button>
          ))}
        </div>
      </footer>
      {modal === 'weather' && (
        <Forecast
          enabled={connected && !!status?.tools.includes('get_weather')}
          weather={weather}
          city={status?.city || ''}
          close={closeModal}
        />
      )}
      {modal === 'gestures' && (
        <Modal title="Gesture guide" icon={Hand} onClose={closeModal}>
          <p className="muted">
            Use one hand, facing the webcam, in even light. The preview is
            mirrored. Keep your wrist and fingertips visible.
          </p>
          {[
            [
              'Open palm → pinch',
              'Show your palm, then touch your index finger and thumb. Keep the other fingers open. Drag to rotate the hologram.',
            ],
            [
              'Zoom',
              'Keep pinching. Move toward the camera to zoom in, or away to zoom out. Release to let go.',
            ],
            [
              'Swipe',
              'Move an open palm briskly across a quarter of the frame. Left goes forward. Right goes back.',
            ],
            [
              'Thumbs up',
              'Hold for half a second to start one voice command. Voice must be enabled first.',
            ],
            [
              'Fist',
              'Hold for half a second to put voice to sleep. The camera stays on.',
            ],
          ].map(([name, body]) => (
            <div className="explain" key={name}>
              <b>{name}</b>
              <p>{body}</p>
            </div>
          ))}
          <button
            className="primary"
            onClick={() => {
              camera(vision.state !== 'active')
              closeModal()
            }}
          >
            {vision.state === 'active' ? 'Stop' : 'Enable'} camera
          </button>
        </Modal>
      )}
      {modal === 'commands' && (
        <Modal title="Command center" icon={Command} onClose={closeModal}>
          <h3>Applications</h3>
          <div className="app-grid">
            {apps.map(([id, name, Icon]) => (
              <button
                key={id}
                onClick={() => launch(id)}
                disabled={!connected || !status?.tools.includes('open_app')}
              >
                <Icon size={23} />
                {name}
              </button>
            ))}
          </div>
          <h3>Quick commands</h3>
          <div className="command-list">
            {[
              ['/note', 'Write a note in Memory'],
              ['/weather', 'Look up a city'],
              [
                '/camera',
                vision.state === 'active'
                  ? 'Turn off hand tracking'
                  : 'Turn on hand tracking',
              ],
              ['/listen', 'Voice controls'],
              ['/vitals', 'Show live system readings'],
            ].map(([cmd, desc]) => (
              <button
                key={cmd}
                onClick={() => {
                  closeModal()
                  if (cmd === '/note') {
                    navigate(1)
                    requestAnimationFrame(() =>
                      document
                        .querySelector<HTMLTextAreaElement>(
                          'textarea[aria-label="New memory"]',
                        )
                        ?.focus(),
                    )
                  } else run(cmd)
                }}
              >
                <strong>{cmd}</strong>
                <span>{desc}</span>
                <ChevronRight size={14} />
              </button>
            ))}
          </div>
          <h3>/media · Playback and volume</h3>
          <div className="action-grid">
            {(
              [
                'play',
                'pause',
                'play_pause',
                'previous',
                'next',
                'volume_down',
                'volume_up',
              ] as const
            ).map((action) => (
              <button
                key={action}
                disabled={
                  !connected || !status?.tools.includes('control_media')
                }
                onClick={() => {
                  closeModal()
                  media(action)
                }}
              >
                {label(action)}
              </button>
            ))}
          </div>
          <h3>/close · Confirm before closing</h3>
          <div className="action-grid">
            {apps.map(([id, name]) => (
              <button
                key={id}
                disabled={!connected || !status?.tools.includes('close_app')}
                onClick={() => launch(id, true)}
              >
                Close {name}
              </button>
            ))}
          </div>
          <p className="muted">
            {!connected
              ? 'Synchronizing command channel. If this persists, close JARVIS and restart.'
              : !status?.tools.includes('open_app')
                ? 'Desktop commands are off. Check JARVIS_DESKTOP_ENABLED in .env.'
                : 'These controls work independently of Ollama. Apps must be installed.'}
          </p>
        </Modal>
      )}
      {modal === 'voice' && (
        <Modal title="Voice controls" icon={Mic} onClose={closeModal}>
          <div className="explain">
            <b>Wake phrase · {status?.wake_phrase}</b>
            <p>
              Starting voice opens the microphone for local wake detection. Wait
              for the chime before speaking a command.
            </p>
          </div>
          <button className="text-button" onClick={() => show('settings')}>
            Test mic and speakers in Settings
          </button>
          {voice.message && <p className="warning">{voice.message}</p>}
          {!status?.voice_ready ? (
            <div className="explain">
              <b>Voice setup required</b>
              <p>
                Run Setup-Voice.cmd on Windows, then restart J.A.R.V.I.S. For
                other platforms follow the voice instructions in README.md.
              </p>
            </div>
          ) : (
            <button
              className="primary"
              onClick={() => {
                api.request('voice', { action: 'start' }).catch(fail)
                closeModal()
              }}
            >
              Enable voice
            </button>
          )}
        </Modal>
      )}
      {modal === 'settings' && (
        <Modal title="Settings" icon={Settings2} onClose={closeModal}>
          <h3>Local engine · v1.2</h3>
          <div className="setting">
            <span>{status?.model || 'Ollama'}</span>
            <button className="text-button" onClick={checkModel}>
              {model?.state || 'Checking'} · Check
            </button>
          </div>
          {model?.state !== 'ready' && (
            <p className="muted">
              Start Ollama and run{' '}
              <code>ollama pull {status?.model || 'qwen3.5:4b'}</code> for chat.
              Direct commands are available now.
            </p>
          )}
          <div className="setting">
            <span>Voice · {label(voice.state)}</span>
            <button
              className="text-button"
              onClick={() => {
                if (['disabled', 'error'].includes(voice.state)) show('voice')
                else {
                  api
                    .request('voice', {
                      action: voice.state === 'sleeping' ? 'resume' : 'sleep',
                    })
                    .catch(fail)
                  closeModal()
                }
              }}
            >
              {['disabled', 'error'].includes(voice.state)
                ? 'Set up'
                : voice.state === 'sleeping'
                  ? 'Resume'
                  : 'Sleep'}
            </button>
          </div>
          <div className="setting">
            <span>Wake phrase</span>
            <b>{status?.wake_phrase}</b>
          </div>
          <div className="setting">
            <span>Read typed replies while armed</span>
            <Switch
              title="Read typed replies"
              on={aloud}
              click={() => readAloud(!aloud)}
            />
          </div>
          {status && (
            <Devices
              status={status}
              voice={voice}
              vision={vision}
              refresh={configure}
              camera={camera}
            />
          )}
          <h3>Vision and display</h3>
          <div className="setting">
            <span>Swipe action</span>
            <select
              value={vision.mode}
              onChange={(e) =>
                api
                  .request('vision', { mode: e.target.value as Vision['mode'] })
                  .catch(fail)
              }
            >
              <option value="panels">Cycle panels</option>
              <option
                disabled={
                  !connected || !status?.tools.includes('control_media')
                }
                value="media"
              >
                Skip tracks
              </option>
            </select>
          </div>
          <div className="setting">
            <span>Skeleton preview</span>
            <Switch on={pip} click={setPreview} title="Skeleton preview" />
          </div>
          <div className="setting">
            <span>Translucent background</span>
            <Switch
              on={glass}
              title="Transparency"
              click={() => {
                localStorage.setItem('glass', glass ? 'off' : 'on')
                translucent(!glass)
              }}
            />
          </div>
          <div className="setting">
            <span>Interface sounds</span>
            <Switch
              on={sounds}
              title="Interface sounds"
              click={() => {
                localStorage.setItem('feedback', sounds ? 'off' : 'on')
                tone(!sounds)
              }}
            />
          </div>
          <div className="setting">
            <button className="text-button" onClick={() => show('gestures')}>
              Gesture guide <HelpCircle size={15} />
            </button>
            <button
              className="text-button"
              onClick={() => {
                closeModal()
                api.window('fullscreen')
              }}
            >
              Full screen · F11
            </button>
          </div>
        </Modal>
      )}
      {modal === 'details' && detail && (
        <Modal title="Assistant reply" icon={AudioLines} onClose={closeModal}>
          <p className="reply-text">{detail.text}</p>
          {detail.details.map((d, i) => (
            <details key={i} open>
              <summary>{label(d.name)}</summary>
              <pre>{JSON.stringify(d.result, null, 2)}</pre>
            </details>
          ))}
        </Modal>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
