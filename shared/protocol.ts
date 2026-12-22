/** Wire format emitted by /v1/events. Keep bearer credentials in Electron main. */
export type App = 'browser' | 'vscode' | 'spotify' | 'terminal'
export type Media =
  | 'play'
  | 'pause'
  | 'play_pause'
  | 'previous'
  | 'next'
  | 'volume_up'
  | 'volume_down'
export interface ToolArgs {
  get_telemetry: Record<string, never>
  get_weather: { city?: string }
  open_app: { app: App }
  close_app: { app: App }
  control_media: { action: Media }
  save_memory: { text: string; due_at?: string | null }
  recall_memory: { query?: string; limit?: number }
}
export type Tool = keyof ToolArgs
export type VoiceAction = 'start' | 'listen' | 'sleep' | 'resume'
export interface Telemetry {
  cpu_percent: number
  ram_percent: number
  ram_used_bytes: number
  ram_total_bytes: number
  battery: null | {
    percent: number
    plugged_in: boolean | null
    charging: boolean | null
    state: 'unknown' | 'full' | 'plugged_in' | 'discharging'
  }
}
export interface Weather {
  city: string
  country: string | null
  timezone: string
  current: {
    time: string
    temperature_2m: number | null
    weather_code: number | null
    relative_humidity_2m: number | null
    wind_speed_10m: number | null
    apparent_temperature: number | null
  }
  daily: {
    time: string[]
    weather_code: (number | null)[]
    temperature_2m_min: (number | null)[]
    temperature_2m_max: (number | null)[]
    precipitation_probability_max: (number | null)[]
  }
  current_units: Record<string, string>
  daily_units: Record<string, string>
  source: string
  fetched_at: string
}
export interface Note {
  id: number
  text: string
  created_at: string
  due_at: string | null
  acknowledged_at: string | null
}
export interface Voice {
  state:
    | 'disabled'
    | 'loading'
    | 'armed'
    | 'activated'
    | 'listening'
    | 'transcribing'
    | 'thinking'
    | 'speaking'
    | 'sleeping'
    | 'error'
  message?: string
}
export interface Reply {
  id: string
  text: string
  spoken: string
  details: { name: Tool | 'invalid'; result: Record<string, unknown> }[]
}
export interface Vision {
  state: 'off' | 'starting' | 'active' | 'stopping' | 'error'
  mode: 'panels' | 'media'
  message?: string | null
}
export interface Hand {
  pose: 'none' | 'tracking' | 'pinch' | 'palm' | 'thumb_up' | 'fist'
  points: [number, number, number][]
}
export type Gesture = { mode: Vision['mode'] } & (
  | { action: 'globe'; dx: number; dy: number; zoom: number }
  | { action: 'swipe'; direction: 'left' | 'right' }
  | { action: 'listen' | 'sleep' }
)
export interface Snapshot {
  vision?: Vision
  telemetry?: Telemetry
  weather?: Weather
  voice?: Voice
}
export interface EventPayload {
  hello: {
    status?: import('../hud/bridge').Status
    protocol: 1
    latest: Snapshot
    reminders: Note[]
  }
  telemetry: Telemetry
  weather: Weather
  voice: Voice
  hand: Hand
  vision: Vision
  gesture: Gesture
  audio: { source: 'mic' | 'tts' | 'chime'; rms: number; bands: number[] }
  turn: { id: string; origin: 'voice' | 'text'; state: 'thinking' | 'idle' }
  tool: { name: Tool | 'invalid'; ok: boolean }
  approval: {
    approval_id: string
    app: App
    expires_in: number
    status: 'confirmation_required'
  }
  decision:
    | { app: App; status: 'cancelled' }
    | { app: App; requested: 'close'; target: string }
  draft: { text: string }
  reply: Reply
  reminder: Note
  ack: { id: number }
  forgotten: { id: number }
  error: { message: string }
}
export type HudEvent = {
  [K in keyof EventPayload]: {
    type: K
    at: string
    seq: number
    data: EventPayload[K]
  }
}[keyof EventPayload]
