import type { EventPayload } from '../shared/protocol'
let audio: AudioContext | undefined, analyser: AnalyserNode | undefined
const data = new Uint8Array(128)
let mic: EventPayload['audio'] | undefined,
  received = -1000
export const signal = {
  input(frame: EventPayload['audio']) {
    mic = frame
    received = performance.now()
  },
  sound() {
    if (localStorage.getItem('feedback') === 'off') return
    try {
      if (!audio) {
        audio = new AudioContext()
        analyser = audio.createAnalyser()
        analyser.fftSize = 256
        analyser.connect(audio.destination)
      }
      if (audio.state === 'suspended') void audio.resume()
      const osc = audio.createOscillator(),
        gain = audio.createGain(),
        now = audio.currentTime
      osc.frequency.setValueAtTime(680, now)
      osc.frequency.exponentialRampToValueAtTime(1200, now + 0.085)
      gain.gain.setValueAtTime(0.018, now)
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.11)
      osc.connect(gain)
      gain.connect(analyser!)
      osc.start()
      osc.stop(now + 0.12)
    } catch {
      /* Sound feedback is optional on systems without an audio output. */
    }
  },
  spectrum: new Float32Array(32),
  tick(now: number) {
    analyser?.getByteFrequencyData(data)
    for (let i = 0; i < 32; i++) {
      const real = mic && now - received < 150 ? mic.bands[i] : 0
      const target = Math.max(real, (data[i] || 0) / 255)
      this.spectrum[i] +=
        (target - this.spectrum[i]) * (target > this.spectrum[i] ? 0.7 : 0.13)
    }
  },
}
