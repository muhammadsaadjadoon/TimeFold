/** A knob with stops. Turn it with the pointer, the wheel, the arrow keys, or press one of its labels. */
export class Knob {
  constructor(el, { title, big = false, from = -130, to = 130, onTurn, click }) {
    Object.assign(this, { el, from, to, onTurn, click, at: 0, stops: [] })
    el.classList.add('knob'); if (big) el.classList.add('big')
    el.innerHTML = `<span class="title">${title}</span><div class="ring"><div class="body" role="slider" tabindex="0" aria-label="${title}"><i></i></div></div><output></output>`
    this.ring = el.querySelector('.ring'); this.body = el.querySelector('.body'); this.out = el.querySelector('output')
    this.body.addEventListener('pointerdown', (e) => this.grab(e))
    this.body.addEventListener('keydown', (e) => { const d = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]; if (d) { e.preventDefault(); this.turn(this.at + d) } })
    el.addEventListener('wheel', (e) => { e.preventDefault(); const now = performance.now(); if (now - (this.last ?? 0) > 110) { this.last = now; this.turn(this.at + (e.deltaY < 0 ? 1 : -1)) } }, { passive: false })
  }
  /** stops: [{ value, text, label? }] */
  set(stops, value) {
    this.stops = stops
    this.ring.querySelectorAll('.mark').forEach((m) => m.remove())
    stops.forEach((s, i) => {
      const m = document.createElement(s.label ? 'button' : 'span'), a = this.angle(i)
      m.className = `mark${s.label ? ' word' : ''}`; m.style.setProperty('--a', `${a}deg`)
      if (s.label) { m.type = 'button'; m.tabIndex = -1; m.textContent = s.label; m.style.setProperty('--x', Math.sin(a * Math.PI / 180)); m.style.setProperty('--y', -Math.cos(a * Math.PI / 180)); m.addEventListener('click', () => this.turn(i)) }
      this.ring.append(m)
    })
    this.body.setAttribute('aria-valuemin', 0); this.body.setAttribute('aria-valuemax', stops.length - 1)
    this.at = Math.max(0, stops.findIndex((s) => s.value === value)); this.show()
  }
  angle(i) { return this.stops.length < 2 ? 0 : this.from + (this.to - this.from) * i / (this.stops.length - 1) }
  get value() { return this.stops[this.at]?.value }
  show() {
    this.body.style.setProperty('--a', `${this.angle(this.at)}deg`)
    this.ring.querySelectorAll('.mark').forEach((m, i) => m.classList.toggle('on', i === this.at))
    const s = this.stops[this.at]; if (s) { this.out.textContent = s.text; this.body.setAttribute('aria-valuenow', this.at); this.body.setAttribute('aria-valuetext', s.text) }
  }
  turn(i, quiet = false) {
    i = Math.max(0, Math.min(this.stops.length - 1, i)); if (i === this.at) return
    this.at = i; this.show(); this.click?.(); if (!quiet) this.onTurn?.(this.value)
  }
  go(value) { const i = this.stops.findIndex((s) => s.value === value); if (i >= 0) this.turn(i, true) }
  grab(e) {
    e.preventDefault(); this.body.focus({ preventScroll: true }); this.body.setPointerCapture(e.pointerId)
    const b = this.body.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2
    const move = (m) => {
      const dx = m.clientX - x, dy = m.clientY - y; if (Math.hypot(dx, dy) < b.width * 0.16) return
      const a = Math.atan2(dx, -dy) * 180 / Math.PI
      this.turn(this.stops.reduce((best, _, i) => Math.abs(this.angle(i) - a) < Math.abs(this.angle(best) - a) ? i : best, this.at))
    }
    const up = () => { this.body.removeEventListener('pointermove', move); this.body.removeEventListener('pointerup', up); this.body.removeEventListener('pointercancel', up) }
    this.body.addEventListener('pointermove', move); this.body.addEventListener('pointerup', up); this.body.addEventListener('pointercancel', up)
  }
}
