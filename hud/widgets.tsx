import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  Activity,
  ArrowRight,
  Battery,
  BatteryCharging,
  Check,
  ChevronRight,
  Clock3,
  Cloud,
  CloudDrizzle,
  CloudFog,
  CloudLightning,
  CloudRain,
  CloudSnow,
  CloudSun,
  Cpu,
  Crosshair,
  Database,
  Eye,
  EyeOff,
  Hand as HandIcon,
  Info,
  LocateFixed,
  MapPin,
  MemoryStick,
  Minus,
  Pause,
  Play,
  Plus,
  Search,
  Sun,
  Terminal,
  Trash2,
  X,
  type LucideIcon,
} from 'lucide-react'
import { api } from './bridge'
import type { Hand, Note, Telemetry, Vision, Weather } from '../shared/protocol'
import { view, home, mountGlobe, change } from './earth'
import { coreImage } from './core'

export type Log = {
  time: string
  text: string
  kind: 'info' | 'ok' | 'warning'
}
export type Notify = (message: string, bad?: boolean) => void
export const pad = (v: number) => String(v).padStart(2, '0')
export const clock = (d: Date) =>
  [d.getHours(), d.getMinutes(), d.getSeconds()].map(pad).join(':')
export const err = (e: unknown) =>
  e instanceof Error ? e.message : 'Request failed.'
export const label = (s: string) => s.replaceAll('_', ' ')
export function Panel({
  title,
  icon: Icon,
  actions,
  children,
  cls = '',
}: {
  title: string
  icon: LucideIcon
  actions?: ReactNode
  children: ReactNode
  cls?: string
}) {
  return (
    <section className={'panel ' + cls}>
      <i className="corner" />
      <header className="panelhead">
        <Icon size={17} />
        <h2>{title}</h2>
        {actions}
      </header>
      {children}
    </section>
  )
}
export function Switch({
  on,
  click,
  title,
  disabled = false,
}: {
  on: boolean
  click: () => void
  title: string
  disabled?: boolean
}) {
  return (
    <button
      className="switch"
      role="switch"
      aria-checked={on}
      onClick={click}
      title={title}
      aria-label={title}
      disabled={disabled}
    >
      <span />
    </button>
  )
}
export function Modal({
  title,
  icon,
  onClose,
  children,
}: {
  title: string
  icon: LucideIcon
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
      aria-label={title}
    >
      <Panel
        title={title}
        icon={icon}
        cls="dialog"
        actions={
          <button title="Dismiss" onClick={onClose}>
            <X size={18} />
          </button>
        }
      >
        {children}
      </Panel>
    </dialog>
  )
}
function Metric({
  icon: Icon,
  name,
  value,
  sub,
}: {
  icon: LucideIcon
  name: string
  value?: number
  sub?: string
}) {
  return (
    <div className="metric">
      <div className="flex items-center gap-2">
        <Icon size={16} />
        <span>{name}</span>
        {sub && <small>{sub}</small>}
        <b className="ml-auto">
          {value == null ? '—' : Math.round(value) + '%'}
        </b>
      </div>
      <div className="track">
        <div style={{ width: (value || 0) + '%' }} />
      </div>
    </div>
  )
}
export function Vitals({ data }: { data?: Telemetry }) {
  const bat = data?.battery
  return (
    <Panel
      title="System vitals"
      icon={Activity}
      cls="vitals"
      actions={
        <div className="live">
          <i />
          {data ? 'Live' : 'Sync'}
        </div>
      }
    >
      <div className="measure">
        <Metric name="CPU" icon={Cpu} value={data?.cpu_percent} />
        <Metric
          name="RAM"
          icon={MemoryStick}
          value={data?.ram_percent}
          sub={data ? (data.ram_used_bytes / 2 ** 30).toFixed(1) + ' GB' : ''}
        />
        <Metric
          name="Battery"
          icon={bat?.plugged_in ? BatteryCharging : Battery}
          value={bat?.percent}
          sub={bat ? label(bat.state) : data ? 'Unavailable' : ''}
        />
      </div>
    </Panel>
  )
}
const guides = [
  [0.46, 0.91],
  [0.35, 0.79],
  [0.26, 0.67],
  [0.19, 0.55],
  [0.14, 0.43],
  [0.36, 0.51],
  [0.34, 0.36],
  [0.33, 0.25],
  [0.32, 0.16],
  [0.48, 0.48],
  [0.48, 0.3],
  [0.48, 0.18],
  [0.48, 0.08],
  [0.59, 0.51],
  [0.61, 0.35],
  [0.63, 0.25],
  [0.65, 0.16],
  [0.7, 0.56],
  [0.75, 0.45],
  [0.79, 0.37],
  [0.82, 0.29],
]
const paths = [
  [0, 1, 2, 3, 4],
  [0, 5, 6, 7, 8],
  [5, 9, 10, 11, 12],
  [9, 13, 14, 15, 16],
  [13, 17, 18, 19, 20],
  [17, 0],
  [1, 5],
]
export function Tracking({
  vision,
  hand,
  setVision,
  help,
  pip,
  toggle,
}: {
  vision: Vision
  hand: Hand
  setVision: (enabled: boolean) => void
  help: () => void
  pip: boolean
  toggle: () => void
}) {
  const active = vision.state === 'active',
    pending = vision.state === 'starting' || vision.state === 'stopping'
  const seen = active && hand.points.length === 21,
    points = seen ? hand.points : guides
  const text =
    vision.state === 'off'
      ? 'Camera off'
      : vision.state === 'error'
        ? 'Camera unavailable'
        : !active
          ? vision.state + '…'
          : seen
            ? label(hand.pose)
            : 'Looking for hand'
  return (
    <Panel
      title="Hand tracking"
      icon={HandIcon}
      cls="tracking"
      actions={
        <Switch
          on={active || vision.state === 'starting'}
          click={() => setVision(!active)}
          title={active ? 'Stop camera' : 'Enable camera'}
          disabled={pending}
        />
      }
    >
      <div className="pip" data-live={seen} title={vision.message || text}>
        <i />
        <i />
        <i />
        <i />
        {pip ? (
          <svg
            aria-label={seen ? 'Hand landmarks' : 'Open palm guide'}
            viewBox="0 0 320 240"
            className="hand"
          >
            {paths.map((path, i) => (
              <polyline
                key={i}
                points={path
                  .map((id) =>
                    [points[id][0] * 320, points[id][1] * 240].join(','),
                  )
                  .join(' ')}
              />
            ))}
            {points.map(([x, y], i) => (
              <circle
                key={i}
                cx={x * 320}
                cy={y * 240}
                r={i % 4 === 0 ? 4.6 : 3.5}
              />
            ))}
          </svg>
        ) : (
          <span>Preview hidden</span>
        )}
        <button
          className="hidepip"
          onClick={toggle}
          title={pip ? 'Hide preview' : 'Show preview'}
        >
          {pip ? <Eye size={16} /> : <EyeOff size={16} />}
        </button>
      </div>
      <div className="pip-foot">
        <span className={'dot ' + (active ? 'green' : '')} />
        <span>{text}</span>
        <button className="ml-auto" title="Gesture guide" onClick={help}>
          Guide <Info size={13} />
        </button>
      </div>
    </Panel>
  )
}
export function WeatherIcon({
  code,
  size = 32,
}: {
  code: number | null
  size?: number
}) {
  const Icon =
    code === 0
      ? Sun
      : code == null || code <= 2
        ? CloudSun
        : code === 3
          ? Cloud
          : code < 50
            ? CloudFog
            : code < 60
              ? CloudDrizzle
              : code >= 95
                ? CloudLightning
                : (code >= 71 && code <= 77) || code >= 85
                  ? CloudSnow
                  : CloudRain
  return <Icon size={size} strokeWidth={1.45} />
}
export function weatherName(c: number | null) {
  if (c == null) return 'No reading'
  if (c === 0) return 'Clear'
  if (c <= 2) return 'Partly cloudy'
  if (c === 3) return 'Overcast'
  if (c < 50) return 'Fog'
  if (c < 60) return 'Drizzle'
  if (c >= 95) return 'Thunderstorms'
  if ((c >= 71 && c <= 77) || c >= 85) return 'Snow'
  return 'Rain'
}
export function TimePanel({
  weather,
  open,
}: {
  weather?: Weather
  open: () => void
}) {
  const [now, set] = useState(new Date())
  useEffect(() => {
    const id = setInterval(() => set(new Date()), 1000)
    return () => clearInterval(id)
  }, [])
  const offset = -now.getTimezoneOffset()
  return (
    <Panel
      title="Local time"
      icon={Clock3}
      actions={
        <small>
          UTC{offset >= 0 ? '+' : '−'}
          {pad(Math.floor(Math.abs(offset) / 60))}
          {offset % 60 ? ':' + pad(Math.abs(offset) % 60) : ''}
        </small>
      }
      cls="local"
    >
      <div className="clock">
        <div>
          {clock(now).slice(0, 5)}
          <span>:{pad(now.getSeconds())}</span>
        </div>
        <p>
          {now.toLocaleDateString('en-GB', {
            weekday: 'long',
            day: 'numeric',
            month: 'short',
            year: 'numeric',
          })}
        </p>
      </div>
      <button
        className="weather"
        onClick={open}
        title="Search weather and forecast"
      >
        <WeatherIcon code={weather?.current.weather_code ?? null} size={37} />
        <div className="min-w-0">
          {weather ? (
            <>
              <strong>{weather.current.temperature_2m ?? '—'}°C</strong>
              <span className="truncate">
                {weather.city} · {weatherName(weather.current.weather_code)}
              </span>
            </>
          ) : (
            <>
              <strong>Weather</strong>
              <span>
                <MapPin size={12} /> Set location
              </span>
            </>
          )}
        </div>
        <ChevronRight size={17} className="ml-auto" />
      </button>
    </Panel>
  )
}
export function Forecast({
  weather,
  city,
  close,
  enabled,
}: {
  weather?: Weather
  city: string
  close: () => void
  enabled: boolean
}) {
  const [value, set] = useState(weather?.city || city),
    [busy, wait] = useState(false),
    [error, fail] = useState('')
  return (
    <Modal title="Weather forecast" icon={CloudSun} onClose={close}>
      <form
        className="inline-form"
        onSubmit={async (e) => {
          e.preventDefault()
          wait(true)
          fail('')
          try {
            await api.request('weather', { city: value.trim() })
          } catch (e) {
            fail(err(e))
          } finally {
            wait(false)
          }
        }}
      >
        <input
          placeholder="City name"
          aria-label="City"
          value={value}
          onChange={(e) => set(e.target.value)}
          required
          maxLength={80}
        />
        <button
          className="primary"
          disabled={!enabled || busy || !value.trim()}
        >
          {busy ? 'Searching…' : 'Search'}
          <Search size={15} />
        </button>
      </form>
      {!enabled ? (
        <p className="warning">Weather networking is disabled in .env.</p>
      ) : (
        <p className="muted">
          Open-Meteo receives the city and coordinates for this search.
        </p>
      )}
      {error && <p className="warning">{error}</p>}
      {weather && (
        <div className="forecast">
          <div className="conditions">
            <WeatherIcon code={weather.current.weather_code} size={44} />
            <div>
              <b>
                {weather.city}, {weather.country}
              </b>
              <p>
                {weather.current.temperature_2m} °C ·{' '}
                {weatherName(weather.current.weather_code)}
              </p>
            </div>
          </div>
          <p className="muted">
            Humidity {weather.current.relative_humidity_2m}% · Wind{' '}
            {weather.current.wind_speed_10m} km/h
          </p>
          {weather.daily.time.map((d, i) => (
            <div key={d} className="day">
              <span>
                {new Date(d + 'T12:00:00').toLocaleDateString('en-GB', {
                  weekday: 'short',
                  day: 'numeric',
                })}
              </span>
              <WeatherIcon code={weather.daily.weather_code[i]} size={22} />
              <span>
                {weather.daily.precipitation_probability_max[i] ?? '—'}% rain
              </span>
              <strong>
                {weather.daily.temperature_2m_min[i]}° /{' '}
                {weather.daily.temperature_2m_max[i]}°
              </strong>
            </div>
          ))}
          <p className="muted">
            Open-Meteo · {weather.current.time.replace('T', ' ')} ·{' '}
            {weather.timezone}
          </p>
        </div>
      )}
    </Modal>
  )
}
export function LogPanel({ logs, open }: { logs: Log[]; open: () => void }) {
  return (
    <Panel
      title="System log"
      icon={Terminal}
      cls="logs"
      actions={
        <button onClick={open} title="Open activity">
          <ArrowRight size={18} />
        </button>
      }
    >
      <div className="log-scroll">
        {logs.slice(0, 14).map(({ time, text, kind }, i) => (
          <div className={'log ' + kind} key={i}>
            <time>{time}</time>
            <span>{text}</span>
          </div>
        ))}
      </div>
      <div className="prompt">
        &gt; <i />
      </div>
    </Panel>
  )
}
export function Earth({ status }: { status: string }) {
  const surface = useRef<HTMLCanvasElement>(null),
    overlay = useRef<HTMLCanvasElement>(null)
  const [paused, setPaused] = useState(view.paused),
    drag = useRef<number | null>(null)
  useEffect(() => mountGlobe(surface.current!, overlay.current!), [])
  return (
    <div className="earth">
      <div
        className="orbit"
        title="Drag to rotate · Scroll to zoom"
        tabIndex={0}
        role="application"
        aria-label={coreImage ? 'Interactive core' : 'Interactive Earth'}
        onPointerDown={(e) => {
          drag.current = e.pointerId
          e.currentTarget.setPointerCapture(e.pointerId)
        }}
        onPointerMove={(e) => {
          if (drag.current === e.pointerId)
            change(
              e.movementX / e.currentTarget.clientWidth,
              e.movementY / e.currentTarget.clientHeight,
              0,
            )
        }}
        onLostPointerCapture={() => (drag.current = null)}
        onWheel={(e) => change(0, 0, -e.deltaY * 0.001)}
        onKeyDown={(e) => {
          const d = e.key
          change(
            d === 'ArrowLeft' ? -0.025 : d === 'ArrowRight' ? 0.025 : 0,
            d === 'ArrowUp' ? -0.025 : d === 'ArrowDown' ? 0.025 : 0,
            d === '+' ? 0.1 : d === '-' ? -0.1 : 0,
          )
        }}
      >
        <canvas ref={surface} />
        <canvas ref={overlay} />
      </div>
      <div className="globe-footer">
        <div className="state">
          <i />
          {status}
          <i />
        </div>
        <div className="earth-controls">
          <button title="Zoom out" onClick={() => change(0, 0, -0.1)}>
            <Minus />
          </button>
          <button
            title={paused ? 'Resume rotation' : 'Pause rotation'}
            onClick={() => {
              view.paused = !view.paused
              setPaused(view.paused)
            }}
          >
            {paused ? <Play /> : <Pause />}
          </button>
          <button
            title={coreImage ? 'Recenter core' : 'Recenter Earth'}
            onClick={() => {
              Object.assign(view, home())
              setPaused(false)
            }}
          >
            <LocateFixed />
          </button>
          <button title="Zoom in" onClick={() => change(0, 0, 0.1)}>
            <Plus />
          </button>
        </div>
      </div>
    </div>
  )
}
export function Memories({
  notify,
  refresh,
}: {
  notify: Notify
  refresh: number
}) {
  const [query, search] = useState(''),
    [notes, show] = useState<Note[]>([]),
    [text, set] = useState(''),
    [due, date] = useState(''),
    [version, update] = useState(0),
    [confirm, remove] = useState<number>(),
    [pending, wait] = useState(false)
  useEffect(() => {
    let live = true
    const id = setTimeout(
      () =>
        api
          .request('recall', { query, limit: 10 })
          .then((r) => {
            if (live) show(r.memories)
          })
          .catch((e) => {
            if (live) notify(err(e), true)
          }),
      180,
    )
    return () => {
      live = false
      clearTimeout(id)
    }
  }, [query, refresh, version])
  return (
    <Panel
      title="Personal memory"
      icon={Database}
      cls="workspace"
      actions={<small>Local · encrypted</small>}
    >
      <div className="work-scroll">
        <form
          className="note-form"
          onSubmit={async (e) => {
            e.preventDefault()
            if (!text.trim()) return
            wait(true)
            try {
              await api.request('save', {
                text,
                due_at: due ? new Date(due).toISOString() : null,
              })
              set('')
              date('')
              search('')
              update((v) => v + 1)
              notify('Memory saved')
            } catch (e) {
              notify(err(e), true)
            } finally {
              wait(false)
            }
          }}
        >
          <textarea
            placeholder="Add a note or preference…"
            aria-label="New memory"
            maxLength={2000}
            value={text}
            onChange={(e) => set(e.target.value)}
          />
          <div className="flex gap-2 items-center flex-wrap">
            <label className="muted">
              Remind me{' '}
              <input
                type="datetime-local"
                value={due}
                onChange={(e) => date(e.target.value)}
              />
            </label>
            <button
              className="primary ml-auto"
              disabled={!text.trim() || pending}
            >
              Save <Plus size={16} />
            </button>
          </div>
        </form>
        <div className="inline-form">
          <Search size={16} />
          <input
            type="search"
            placeholder="Search memories"
            value={query}
            onChange={(e) => search(e.target.value)}
            maxLength={200}
          />
        </div>
        <p className="muted">
          Showing up to 10 {query ? 'matches' : 'recent entries'}
        </p>
        {notes.map((n) => (
          <article key={n.id} className="note">
            <div className="grow">
              <p>{n.text}</p>
              <small>
                {n.due_at
                  ? (n.acknowledged_at ? 'Acknowledged · ' : 'Reminder · ') +
                    new Date(n.due_at).toLocaleString()
                  : new Date(n.created_at).toLocaleString()}
              </small>
            </div>
            {confirm === n.id ? (
              <>
                <button
                  title="Confirm deletion"
                  className="danger"
                  onClick={async () => {
                    try {
                      await api.request('forget', { id: n.id })
                      update((v) => v + 1)
                      notify('Memory deleted')
                    } catch (e) {
                      notify(err(e), true)
                    }
                    remove(undefined)
                  }}
                >
                  <Check />
                </button>
                <button title="Cancel" onClick={() => remove(undefined)}>
                  <X />
                </button>
              </>
            ) : (
              <button title="Delete memory" onClick={() => remove(n.id)}>
                <Trash2 size={16} />
              </button>
            )}
          </article>
        ))}
        {!notes.length && (
          <p className="empty">
            <Crosshair />{' '}
            {query
              ? 'No matching memories.'
              : 'Your saved notes will appear here.'}
          </p>
        )}
      </div>
    </Panel>
  )
}
