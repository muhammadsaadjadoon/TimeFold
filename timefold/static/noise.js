/** Small mechanical sounds, made on the spot. Silent until the switch is on. */
let ctx = null
const beep = (f, ms, type = 'square', v = 0.05, to = f) => { if (!noise.on) return; ctx ??= new AudioContext(); const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain(); o.type = type; o.frequency.setValueAtTime(f, t); o.frequency.exponentialRampToValueAtTime(to, t + ms / 1000); g.gain.setValueAtTime(v, t); g.gain.exponentialRampToValueAtTime(0.0001, t + ms / 1000); o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + ms / 1000) }
const hiss = (ms, v = 0.05, f = 2500, every = 0) => { if (!noise.on) return; ctx ??= new AudioContext(); const n = ctx.sampleRate * ms / 1000, b = ctx.createBuffer(1, n, ctx.sampleRate), d = b.getChannelData(0); for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * (every ? (i % every < every * 0.4 ? 1 : 0.1) : 1 - i / n); const s = ctx.createBufferSource(), p = ctx.createBiquadFilter(), g = ctx.createGain(); p.type = 'bandpass'; p.frequency.value = f; g.gain.value = v; s.buffer = b; s.connect(p).connect(g).connect(ctx.destination); s.start() }
const SCALE = [262, 294, 330, 392, 440, 523, 587, 659]
export const noise = {
  on: false, set(v) { this.on = v },
  tick: () => hiss(22, 0.25, 3800), clack: () => { hiss(45, 0.35, 1400); beep(140, 60, 'triangle', 0.12, 70) }, key: (i) => beep(SCALE[i % 8], 130, 'triangle', 0.09), start: () => beep(180, 260, 'sawtooth', 0.04, 620),
  seal: () => { hiss(700, 0.12, 900); beep(90, 600, 'triangle', 0.1, 260) }, print: (h) => hiss(Math.min(2600, h * 5), 0.09, 3200, 2600), tear: () => hiss(260, 0.3, 5000), paper: () => hiss(160, 0.1, 4200),
}
