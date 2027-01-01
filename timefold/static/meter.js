/** An analog meter with two needles: what the test says, and what the future said. */
const at = (a, r) => [220 + r * Math.sin(a * Math.PI / 180), 196 - r * Math.cos(a * Math.PI / 180)]
const arc = (a, b, r) => { const [x, y] = at(a, r), [u, v] = at(b, r); return `M${x} ${y}A${r} ${r} 0 0 ${b > a ? 1 : 0} ${u} ${v}` }
export class Meter {
  constructor(svg, says, said) { Object.assign(this, { svg, says, said, low: -1, high: 1 }); this.scale('regression') }
  angle(v) { return -58 + 116 * (Math.max(this.low - (this.high - this.low) * 0.03, Math.min(this.high, v)) - this.low) / (this.high - this.low) }
  scale(task) {
    this.low = task === 'binary' ? 0.5 : -1; this.high = 1; const n = task === 'binary' ? 25 : 20, each = 5; let t = ''
    for (let i = 0; i <= n; i++) { const v = this.low + (this.high - this.low) * i / n, a = this.angle(v), big = i % each === 0, [x, y] = at(a, 148), [u, w] = at(a, big ? 134 : 141); t += `<path d="M${x} ${y}L${u} ${w}" class="${big ? 'big' : ''}"/>`; if (big) { const [p, q] = at(a, 161); t += `<text x="${p}" y="${q + 4}">${v.toFixed(1).replace('-', '−')}</text>` } }
    this.svg.innerHTML = `<g class="marks"><path d="${arc(-58, 58, 148)}"/>${t}</g><text class="unit" x="220" y="104">${task === 'binary' ? 'AUC' : 'R²'}</text><path id="lie"/><g class="needle true"><path d="M218 196L219.300 62h1.400L222 196z"/></g><g class="needle test"><path d="M218 196L219.300 52h1.400L222 196z"/></g><circle cx="220" cy="196" r="26"/>`
    this.lie = this.svg.querySelector('#lie'); this.a = this.svg.querySelector('.test'); this.b = this.svg.querySelector('.true'); this.rest()
  }
  turn(el, a) { el.style.transform = `rotate(${a}deg)` }
  rest() { this.turn(this.a, -66); this.turn(this.b, -66); this.lie.setAttribute('d', ''); this.says.textContent = '-.---'; this.said.textContent = '-.---' }
  point(guess, truth) {
    const a = this.angle(guess), b = this.angle(truth.score); this.turn(this.a, a); setTimeout(() => this.turn(this.b, b), 450)
    this.says.textContent = guess.toFixed(3); this.said.textContent = truth.score.toFixed(3)
    setTimeout(() => this.lie.setAttribute('d', Math.abs(a - b) > 1 ? arc(Math.min(a, b), Math.max(a, b), 120) : ''), 1100)
  }
}
