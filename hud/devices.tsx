import { useState, useEffect } from 'react'
import { api, type Status, type Device } from './bridge'
import { err } from './widgets'
import type { Voice, Vision } from '../shared/protocol'

export function Devices({
  status,
  voice,
  vision,
  refresh,
  camera,
}: {
  status: Status
  voice: Voice
  vision: Vision
  refresh: (s: Status) => void
  camera: (on: boolean) => void
}) {
  const [devices, set] = useState<Device[]>([])
  const [result, report] = useState('')
  const [waiting, wait] = useState(false)
  const audioLocked = !['sleeping', 'disabled', 'error'].includes(voice.state)
  const active = vision.state === 'active'
  const pending = ['starting', 'stopping'].includes(vision.state)
  useEffect(() => {
    api
      .request('devices')
      .then((r) => {
        set(r.items)
        if (!r.items.length)
          report('No audio devices detected. Check permissions and restart.')
      })
      .catch((e) => report(err(e)))
  }, [])
  async function select(
    action: 'input' | 'output' | 'mic' | 'speaker' | 'camera',
    id = '',
  ) {
    wait(true)
    report(
      action === 'mic'
        ? 'Speak now for 2 seconds…'
        : action === 'speaker'
          ? 'Playing test chime…'
          : 'Selecting device…',
    )
    try {
      const r = await api.request('device', {
        action,
        index: id === '' ? null : Number(id),
      })
      report(r.message)
      refresh(await api.request('status'))
    } catch (e) {
      report(err(e))
    } finally {
      wait(false)
    }
  }
  return (
    <>
      <h3>Audio devices</h3>
      <p className="muted">
        {audioLocked
          ? 'Put voice to sleep above to test or change audio.'
          : 'Test mic checks volume for 2.4 seconds. No recording is saved.'}{' '}
        Device choices apply until restart.
      </p>
      {(['input', 'output'] as const).map((kind) => (
        <label key={kind} className="setting">
          <span>{kind === 'input' ? 'Microphone' : 'Speakers'}</span>
          <select
            aria-label={kind}
            disabled={waiting || audioLocked}
            value={
              status[kind === 'input' ? 'input_device' : 'output_device'] ?? ''
            }
            onChange={(e) => select(kind, e.target.value)}
          >
            <option value="">System default</option>
            {devices
              .filter((d) => d[kind])
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.id} · {d.label}
                </option>
              ))}
          </select>
        </label>
      ))}
      <div className="setting">
        <button
          className="text-button"
          disabled={waiting || audioLocked}
          onClick={() => select('mic')}
        >
          Test mic
        </button>
        <button
          className="text-button"
          disabled={waiting || audioLocked}
          onClick={() => select('speaker')}
        >
          Test speakers
        </button>
      </div>
      {result && (
        <p className="warning" role="status">
          {result}
        </p>
      )}
      {voice.message && <p className="warning">{voice.message}</p>}
      <h3>Camera</h3>
      <div className="setting">
        <select
          aria-label="Camera index"
          value={status.camera_index}
          disabled={active || pending || waiting}
          onChange={(e) => select('camera', e.target.value)}
        >
          {Array.from({ length: 25 }, (_, i) => (
            <option key={i} value={i}>
              Camera {i}
            </option>
          ))}
        </select>
        <button
          className="text-button"
          disabled={pending || waiting}
          onClick={() => camera(!active)}
        >
          {active ? 'Stop tracking' : pending ? vision.state : 'Start tracking'}
        </button>
      </div>
      <p className={vision.message ? 'warning' : 'muted'}>
        {vision.message ||
          (active
            ? 'Frames received. Close Settings and show your palm.'
            : 'If tracking fails, close camera apps and try another camera number.')}
      </p>
    </>
  )
}
