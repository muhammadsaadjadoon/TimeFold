/** The display. Every dot is one row: time runs to the right, and each group has its own band. */
const TONE = { rest: [62, 73, 84], teach: [96, 178, 255], test: [255, 210, 58], bad: [255, 64, 148], sealed: [236, 240, 244] }
const KIND = ['rest', 'teach', 'test', 'bad']
const font = (px, w = 800) => `${w} ${px}px Doto, monospace`

export class Screen {
  constructor(canvas) {
    this.c = canvas; this.g = canvas.getContext('2d'); this.f = null; this.lid = 1; this.lidGoal = 1; this.left = ''; this.right = ''; this.foot = ''; this.mask = null; this.marks = null
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    new ResizeObserver(() => this.size()).observe(canvas); this.size()
  }
  size() { const k = Math.max(1.5, devicePixelRatio || 1); this.w = this.c.clientWidth; this.h = this.c.clientHeight; this.k = k; this.c.width = this.w * k; this.c.height = this.h * k; this.draw() }
  /** New cartridge. */
  load(f) {
    // "Patient 07", "Patient 12": the shared word says nothing, so only the rest is shown.
    const word = f.bands[0][0].split(' ')[0] + ' '; if (f.bands.every((b) => b[0].startsWith(word) && b[0].length > word.length)) f.bands = f.bands.map(([s, ...b]) => [s.slice(word.length), ...b])
    this.f = f; const n = f.x.length
    this.now = new Float32Array(n * 3); this.goal = new Float32Array(n * 3); this.wait = new Float32Array(n)
    for (let i = 0; i < n; i++) { this.wait[i] = this.calm ? 0 : f.x[i] * 420; this.goal.set(i < f.open ? TONE.rest : TONE.sealed, i * 3); this.now.set([12, 15, 18], i * 3) }
    this.lid = this.lidGoal = 1; this.marks = null; this.t0 = performance.now(); this.wake()
  }
  /** dots: one digit per open row. */
  paint(dots, slow = true) {
    if (!this.f) return
    for (let i = 0; i < this.f.open; i++) this.goal.set(TONE[KIND[dots ? dots.charCodeAt(i) - 48 : 0]], i * 3), this.wait[i] = slow && !this.calm ? this.f.x[i] * 260 : 0
    this.t0 = performance.now(); this.wake()
  }
  /** Shut or open the sealed part. */
  seal(shut) { this.lidGoal = shut ? 1 : 0; this.wake() }
  text(left, right, foot, tone = 'rest') { this.left = left; this.right = right; this.foot = foot; this.tone = tone; this.wake() }
  wake() { if (!this.id) { this.last = performance.now(); this.id = requestAnimationFrame((t) => this.step(t)) } }
  step(t) {
    this.id = 0; const dt = Math.min(50, t - this.last); this.last = t; let busy = Math.abs(this.lid - this.lidGoal) > 0.002
    this.lid = busy ? this.lid + Math.sign(this.lidGoal - this.lid) * Math.min(Math.abs(this.lidGoal - this.lid), this.calm ? 1 : dt / 900) : this.lidGoal
    if (this.f) { const e = this.calm ? 1 : 1 - Math.exp(-dt / 70); for (let i = 0; i < this.wait.length; i++) { if (t - this.t0 < this.wait[i]) { busy = true; continue } for (let j = i * 3; j < i * 3 + 3; j++) { const d = this.goal[j] - this.now[j]; if (Math.abs(d) > 0.6) { this.now[j] += d * e; busy = true } else this.now[j] = this.goal[j] } } }
    this.draw(); if (busy) { this.id = requestAnimationFrame((x) => this.step(x)) }
  }
  draw() {
    const { g, w, h, k, f } = this; g.setTransform(k, 0, 0, k, 0, 0); g.fillStyle = '#0c0f12'; g.fillRect(0, 0, w, h)
    const slim = w < 520, L = slim ? 12 : f && f.bands.every((b) => b[0].length < 5) ? 62 : 118, R = 14, T = slim ? 36 : 46, B = slim ? 50 : 56, W = w - L - R, H = h - T - B, big = slim ? 15 : 21, mid = slim ? 12 : 15
    g.textBaseline = 'alphabetic'
    g.font = font(big, 900); g.fillStyle = '#f4f6f8'; g.textAlign = 'left'; g.fillText(this.left, 14, slim ? 23 : 30)
    g.textAlign = 'right'; g.fillText(this.right, w - R, slim ? 23 : 30)
    if (!f) { g.textAlign = 'center'; g.font = font(big, 900); g.fillText('NO CARTRIDGE', w / 2, h / 2); return }
    const X = (v) => L + v * W, Y = (v) => T + v * H
    g.textAlign = 'center'; g.font = font(mid); let free = -99
    for (const [v, s] of f.ticks) { g.fillStyle = '#232b33'; g.fillRect(X(v), T, 1, H); const half = g.measureText(s).width / 2; if (X(v) - half > free && X(v) + half < w) { g.fillStyle = '#b3bfca'; g.fillText(s, X(v), T + H + 17); free = X(v) + half + 8 } }
    if (!slim) { g.textAlign = 'right'; let y = -99; g.fillStyle = '#b3bfca'; for (const [s, v] of f.bands.slice().sort((a, b) => a[1] - b[1])) { if (Y(v) - y < 17) continue; let s2 = s.toUpperCase(); while (g.measureText(s2).width > L - 20 && s2.length > 3) s2 = s2.slice(0, -1); g.fillText(s2, L - 10, Y(v) + 5); y = Y(v) } }
    const size = slim ? 2.2 : 3.2
    for (let i = 0; i < f.x.length; i++) { const r = this.now[i * 3], a = this.now[i * 3 + 1], b = this.now[i * 3 + 2]; g.fillStyle = `rgb(${r | 0},${a | 0},${b | 0})`; const s = a > 190 && b < 120 && r > 230 ? size + 1.2 : size; g.fillRect(X(f.x[i]) - s / 2, Y(f.y[i]) - s / 2, s, s) }
    // The lid over the future
    const x = X(f.seal) - 1, lw = w - x, lh = (h - B - T + 8) * this.lid
    if (lh > 0.5) {
      g.save(); g.beginPath(); g.rect(x, T - 4, lw, lh); g.clip(); g.fillStyle = '#1b2229'; g.fillRect(x, T - 4, lw, H + 8); g.strokeStyle = '#2b353f'; g.lineWidth = 5
      for (let s = -H; s < lw + H; s += 15) { g.beginPath(); g.moveTo(x + s, T + lh); g.lineTo(x + s + H, T + lh - H); g.stroke() }
      g.fillStyle = '#FFC914'; g.fillRect(x, T - 4 + lh - 4, lw, 4); g.restore()
      if (this.lid > 0.6) { g.save(); g.translate(x + lw / 2, T - 4 + lh / 2); if (lw < 150) g.rotate(-Math.PI / 2); g.textAlign = 'center'; g.font = font(slim ? 17 : 23, 900); const m = g.measureText('THE FUTURE').width + 24; g.fillStyle = '#1b2229'; g.fillRect(-m / 2, slim ? -16 : -21, m, slim ? 23 : 30); g.fillStyle = '#FFC914'; g.fillText('THE FUTURE', 0, slim ? 2 : 3); g.restore() }
    }
    g.textAlign = 'left'; g.font = font(slim ? 11.5 : 17, 900); g.fillStyle = { bad: '#ff5ca3', good: '#7be08a', rest: '#c3ccd5' }[this.tone] ?? '#c3ccd5'
    g.fillText(this.foot, 14, h - 11)
  }
}
