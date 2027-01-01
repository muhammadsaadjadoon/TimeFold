import { Knob } from './knob.js'
import { Screen } from './screen.js'
import { leaflet } from './leaflet.js'
import { Meter } from './meter.js'
import { noise } from './noise.js'
import { demo } from './demo.js'

const $ = (id) => document.getElementById(id), num = (n) => n.toLocaleString('en-US'), esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c])
const keep = { get: (k, or) => { try { return JSON.parse(localStorage.getItem(`timefold-${k}`)) ?? or } catch { return or } }, set: (k, v) => { try { localStorage.setItem(`timefold-${k}`, JSON.stringify(v)) } catch { /* storage can be blocked */ } } }
const title = () => { const f = s.field, u = (f?.unit ?? 'groups').toUpperCase(); return f ? `${s.cart.name}, ${num(f.groups)} ${u}` : s.cart.name }
const NAMES = { shuffle: 'SHUFFLED K-FOLD', blocks: 'BLOCKS OF TIME', groups: 'GROUP K-FOLD', forward: 'FORWARD IN TIME', timefold: 'TIMEFOLD' }

async function call(path, method = 'GET', body) {
  let r
  try { r = await fetch(`api/${path}`, { method, headers: { 'X-TimeFold': '1', ...(body && !(body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}) }, body: body instanceof FormData ? body : body && JSON.stringify(body) }) } catch { throw new Error('The machine has no power. Start it again with "python run.py".') }
  if (r.status === 204) return null
  const v = await r.json().catch(() => null)
  if (!r.ok) throw new Error(typeof v?.detail === 'string' ? v.detail : 'The machine did not understand this.')
  return v
}

const screen = new Screen($('field')), meter = new Meter($('dial'), $('says'), $('said'))
const s = { carts: [], cart: null, field: null, split: null, period: 0, part: 0, playing: false, meets: 'new', busy: false }
let asked = 0, timer = 0

// Knobs ---------------------------------------------------------------------------------------------------
const method = new Knob($('method'), { title: 'Method', big: true, from: -118, to: 118, onTurn: () => change(), click: noise.tick })
const folds = new Knob($('folds'), { title: 'Folds', onTurn: () => change(), click: noise.tick })
const gap = new Knob($('gap'), { title: 'Gap', onTurn: () => change(), click: noise.tick })
const look = new Knob($('look'), { title: 'Looks back', onTurn: () => change(), click: noise.tick })
method.set([['shuffle', 'Shuffled'], ['blocks', 'Blocks'], ['groups', 'Groups'], ['forward', 'Forward'], ['timefold', 'TimeFold']].map(([value, label]) => ({ value, label, text: '' })), 'shuffle')
folds.set([3, 4, 5, 6, 7, 8].map((v) => ({ value: v, text: String(v) })), 5)
const knobs = () => ({ scheme: method.value, folds: folds.value, gap: gap.value ?? 0, window: look.value ?? null, meets: s.meets })

function change() { s.period = 0; s.part = 0; meter.rest(); screen.seal(true); return split() }

async function split() {
  if (!s.field) return
  const mine = ++asked, k = knobs(), slow = ['shuffle', 'blocks', 'groups'].includes(k.scheme)
  $('gap').classList.toggle('off', slow); $('look').classList.toggle('off', slow)
  try {
    const v = await call(`cartridges/${s.cart.id}/split`, 'POST', k)
    if (mine !== asked) return
    s.split = v; keys(); show()
  } catch (e) { if (mine === asked) { s.split = null; keys(); screen.paint(null); screen.text(title(), '', e.message.toUpperCase().slice(0, 78), 'bad') } }
}
const periods = () => [...new Set(s.split?.pairs.map((p) => p.period) ?? [])]
function show(slow = true) {
  const pairs = s.split.pairs.filter((p) => p.period === periods()[s.period]), p = pairs[s.part % pairs.length]
  screen.paint(p.dots, slow)
  const right = `TEST ${s.period + 1} OF ${periods().length}${pairs.length > 1 ? `, PART ${s.part % pairs.length + 1}` : ''}`
  screen.text(title(), right, p.bad ? `${num(p.bad)} OF ${num(p.train)} TRAINING ROWS KNOW TOO MUCH` : `${num(p.train)} ROWS TEACH, ${num(p.test)} ROWS TEST. ALL CLEAN`, p.bad ? 'bad' : 'good')
  $('field').setAttribute('aria-label', `${s.cart.name}, ${NAMES[method.value]}, ${right}. ${screen.foot}`)
  document.querySelectorAll('#foldkeys button').forEach((b, i) => b.setAttribute('aria-pressed', i === s.period))
}
function keys() {
  for (const b of ['run', 'every', 'file']) $(b).disabled = !s.split
  $('foldkeys').innerHTML = periods().map((_, i) => `<button type="button" aria-label="Test ${i + 1}" aria-pressed="${i === s.period}"><i></i>${i + 1}</button>`).join('')
  ;[...$('foldkeys').children].forEach((b, i) => b.addEventListener('click', () => { noise.key(i); play(false); const many = s.split.pairs.filter((p) => p.period === periods()[i]).length; s.part = i === s.period ? (s.part + 1) % many : 0; s.period = i; show() }))
}
function play(on) {
  s.playing = on; $('play').setAttribute('aria-pressed', on); clearInterval(timer)
  if (on) timer = setInterval(() => { if (!s.split || document.hidden) return; const n = s.split.pairs.length; let i = s.split.pairs.findIndex((p) => p.period === periods()[s.period]) + s.part; i = (i + 1) % n; const p = s.split.pairs[i]; s.period = periods().indexOf(p.period); s.part = i - s.split.pairs.findIndex((q) => q.period === p.period); noise.key(s.period); show() }, 950)
}
$('play').addEventListener('click', () => play(!s.playing))

// Switch ------------------------------------------------------------------------------------------------------
function flip(to) { s.meets = to; $('switch').setAttribute('aria-checked', to === 'new'); noise.clack(); return change() }
$('switch').addEventListener('click', () => flip(s.meets === 'new' ? 'known' : 'new'))

// Cartridges ---------------------------------------------------------------------------------------------------
function rack() {
  $('rack').innerHTML = s.carts.map((c, i) => `<div class="cart c${c.ready ? i % 3 : 3} ${c.id === s.cart?.id ? 'in' : ''}"><button type="button" data-id="${c.id}" title="${esc(c.about)}"><b>${esc(c.name)}</b><small>${c.setup ? `${num(c.rows)} rows` : 'Not set up yet'}</small></button>${c.ready ? '' : `<button type="button" class="bin" data-bin="${c.id}" aria-label="Throw ${esc(c.name)} away">×</button>`}</div>`).join('') + '<div class="cart blank"><button type="button" id="own"><b>YOUR FILE</b><small>Press, or drop it anywhere</small></button></div>'
}
$('rack').addEventListener('scroll', (e) => { e.target.scrollTop = 0 })
$('rack').addEventListener('click', (e) => {
  const id = e.target.closest('[data-id]')?.dataset.id, bin = e.target.closest('[data-bin]')?.dataset.bin
  if (e.target.closest('#own')) $('pick').click()
  else if (bin) ask(`Throw ${esc(s.carts.find((c) => c.id === bin).name)} away?`, 'The file is deleted from this computer.', 'Throw away', async () => { await call(`cartridges/${bin}`, 'DELETE'); s.carts = s.carts.filter((c) => c.id !== bin); if (s.cart?.id === bin) await insert(s.carts[0].id); else rack() })
  else if (id && id !== s.cart?.id) insert(id)
})
async function insert(id) {
  const c = s.carts.find((x) => x.id === id); if (!c) return
  closeMenu(); play(false); s.cart = c; s.split = null; rack(); noise.clack(); meter.rest()
  if (!c.setup) { s.field = null; keys(); try { setup(await call(`cartridges/${id}/columns`)) } catch (e) { say(e.message) } return }
  screen.text(c.name, 'READING', '')
  try {
    const f = await call(`cartridges/${id}/field`); if (s.cart.id !== id) return
    s.field = f; meter.scale(f.task)
    const time = (v) => `${num(v)} ${f.unit_time.toLowerCase()}`
    gap.set(f.gaps.map((v) => ({ value: v, text: v ? time(v) : 'none' })), 0); look.set(f.windows.map((v) => ({ value: v, text: v ? time(v) : 'all the way' })), null)
    screen.load(f); keep.set('last', id); await change()
  } catch (e) { s.field = null; say(e.message) }
}

// Your own file ---------------------------------------------------------------------------------------------------
async function burn(file) {
  if (!file) return
  play(false); meter.rest(); s.split = null; keys()
  screen.text(file.name.toUpperCase().slice(0, 24), 'READING', '')
  const form = new FormData(); form.append('file', file)
  try { const c = await call('cartridges', 'POST', form); s.carts.push(c); s.cart = c; s.field = null; rack(); noise.clack(); setup(c) } catch (e) { say(e.message) }
}
$('pick').addEventListener('change', (e) => { burn(e.target.files[0]); e.target.value = '' })
let over = 0
addEventListener('dragenter', (e) => { if (e.dataTransfer?.types.includes('Files')) { over++; $('drop').hidden = false } }); addEventListener('dragleave', () => { over = Math.max(0, over - 1); if (!over) $('drop').hidden = true })
addEventListener('dragover', (e) => e.preventDefault()); addEventListener('drop', (e) => { e.preventDefault(); over = 0; $('drop').hidden = true; burn(e.dataTransfer.files[0]) })

const menu = $('menu'), closeMenu = () => { menu.hidden = true; menu.innerHTML = '' }
function say(text) { ask('Stop', esc(text), 'OK', () => { if (s.cart && !s.field) return insert(s.carts.find((c) => c.setup).id) }, false) }
function ask(title, text, yes, act, no = true) {
  menu.hidden = false; menu.innerHTML = `<form class="note"><h2>${title}</h2><p>${text}</p><div><button class="lcd on">${yes}</button>${no ? '<button type="button" class="lcd">Back</button>' : ''}</div></form>`
  menu.querySelector('form').onsubmit = async (e) => { e.preventDefault(); closeMenu(); try { await act() } catch (x) { say(x.message) } }
  if (no) menu.querySelector('[type=button]').onclick = closeMenu
  menu.querySelector('.on').focus({ preventScroll: true })
}
/** Three questions on the display: which column is the time, the group, and the answer? */
function setup(c) {
  const off = new Set(c.columns.filter((x) => !x.use).map((x) => x.name)), role = { time: c.time, group: c.group, target: c.target }
  screen.text(c.name, 'NEW CARTRIDGE', '')
  const list = (key) => `<option value="">Choose</option>${c.columns.filter((x) => x[key]).map((x) => `<option ${role[key] === x.name ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}`
  menu.hidden = false
  menu.innerHTML = `<form class="roles"><h2>${esc(c.name)}: which column is which?</h2><div class="three"><label>When did it happen?<select name="time">${list('time')}</select></label><label>Who does it belong to?<select name="group">${list('group')}</select></label><label>What should be predicted?<select name="target">${list('target')}</select></label><label class="class" hidden>Which answer?<select name="positive"></select></label></div><p>The model may look at:</p><div class="chips"></div><p class="why" role="alert"></p><div class="end"><button class="lcd on">Start</button><span>${num(c.rows)} rows</span></div></form>`
  const form = menu.firstChild, chips = form.querySelector('.chips'), pos = form.positive
  const draw = () => {
    for (const k of ['time', 'group', 'target']) role[k] = form[k].value
    chips.innerHTML = c.columns.filter((x) => ![role.time, role.target].includes(x.name) && x.kind !== 'date').map((x) => `<button type="button" aria-pressed="${!off.has(x.name)}" ${x.why ? `title="${esc(x.why)}"` : ''}>${esc(x.name)}</button>`).join('')
  }
  const answer = () => { const t = c.columns.find((x) => x.name === form.target.value), many = t && t.values.length > 2 && (t.kind === 'text' || t.unique <= 10); form.querySelector('.class').hidden = !many; pos.innerHTML = many ? `<option value="">${t.kind === 'number' ? 'The number itself' : 'Choose'}</option>${t.values.map((v) => `<option>${esc(v)}</option>`).join('')}` : '' }
  chips.onclick = (e) => { const b = e.target.closest('button'); if (!b) return; off.has(b.textContent) ? off.delete(b.textContent) : off.add(b.textContent); b.setAttribute('aria-pressed', !off.has(b.textContent)); noise.tick() }
  form.onchange = (e) => { form.querySelector('.why').textContent = ''; if (e.target === form.target) answer(); if (e.target !== pos) draw() }
  form.onsubmit = async (e) => {
    e.preventDefault(); const why = form.querySelector('.why'); why.textContent = ''
    if (!role.time || !role.group || !role.target) { why.textContent = 'Answer all three questions first.'; return }
    try {
      const v = await call(`cartridges/${c.id}/roles`, 'POST', { ...role, positive: pos.value || null, features: c.columns.map((x) => x.name).filter((n) => !off.has(n) && ![role.time, role.target].includes(n)) })
      Object.assign(s.carts.find((x) => x.id === c.id), v); await insert(c.id)
    } catch (x) { why.textContent = x.message }
  }
  answer(); draw()
}

// The button ----------------------------------------------------------------------------------------------------------
async function run(every = false) {
  if (s.busy || !s.field || !s.split) return null
  s.busy = true; play(false); document.body.classList.add('busy'); noise.start(); meter.rest(); screen.seal(true)
  const lamps = [...$('foldkeys').querySelectorAll('button')]; lamps.forEach((l) => l.classList.remove('lit'))
  let out = null
  try {
    const { run: id } = await call(`cartridges/${s.cart.id}/run${every ? '?every=true' : ''}`, 'POST', knobs()); let seen = 0
    for (;;) {
      const v = await call(`runs/${id}`)
      for (; seen < v.done.length; seen++) { const [name, p] = v.done[seen], i = periods().indexOf(p); if (every) { lamps.forEach((l, k) => l.classList.toggle('lit', k <= p)); screen.text(s.cart.name, `${seen + 1} OF ${v.total}`, `${NAMES[name]} TAKES ITS TEST`) } else { lamps[i]?.classList.add('lit'); s.period = i; s.part = 0; show(false) } noise.key(p) }
      if (v.step === 'seal' && v.state === 'running') screen.text(s.cart.name, 'NOW THE TRUTH', 'THE SAME MODEL MEETS THE SEALED ROWS')
      if (v.state === 'failed') throw new Error(v.why)
      if (v.state === 'done') { out = v; break }
      await wait(130)
    }
    screen.seal(false); noise.seal(); await wait(650)
    const r = every ? out.results.find((x) => x.scheme === method.value) : out.results[0]
    meter.point(r.guess.score, r.truth); screen.text(title(), r.word, `SAYS ${r.guess.score.toFixed(3)}, THE FUTURE SAID ${r.truth.score.toFixed(3)}`, r.word === 'TRUE' ? 'good' : 'bad')
    feed(out.tape)
  } catch (e) { say(e.message) }
  document.body.classList.remove('busy'); lamps.forEach((l) => l.classList.remove('lit')); s.busy = false
  return out
}
const wait = (ms) => new Promise((r) => setTimeout(r, ms))
$('run').addEventListener('click', () => run()); $('every').addEventListener('click', () => { noise.tick(); run(true) })
$('file').addEventListener('click', () => { noise.tick(); if (!s.field) return; const k = knobs(), q = new URLSearchParams({ folds: k.folds, gap: k.gap, meets: k.meets, ...(k.window ? { window: k.window } : {}) }), a = document.createElement('a'); a.href = `api/cartridges/${s.cart.id}/timefold_cv.py?${q}`; a.download = 'timefold_cv.py'; a.click(); screen.text(s.cart.name, 'SAVED', 'TIMEFOLD_CV.PY HAS THE SAME RULES FOR YOUR CODE', 'good') })

// Printer --------------------------------------------------------------------------------------------------------------------
const roll = $('roll')
const strip = (text) => { const p = document.createElement('pre'); p.textContent = text; p.innerHTML = p.innerHTML.replace(/^( *)(\*\*\* .+ \*\*\*)$/m, '$1<b>$2</b>').replace(/^( *)TIMEFOLD$/m, '$1<b>TIMEFOLD</b>'); return p }
function feed(text) {
  const all = [text, ...keep.get('tape', [])].slice(0, 12); keep.set('tape', all)
  const p = strip(text); roll.prepend(p); const h = p.offsetHeight; noise.print(h)
  if (!screen.calm) roll.animate([{ transform: `translateY(${-h}px)` }, { transform: 'none' }], { duration: Math.min(2600, h * 5), easing: `steps(${Math.round(h / 9)})` })
  $('paper').scrollTop = 0
}
$('print').addEventListener('click', () => window.print())
$('tear').addEventListener('click', async () => { if (!roll.children.length) return; noise.tear(); keep.set('tape', []); if (!screen.calm) await roll.animate([{ transform: 'none', opacity: 1 }, { transform: 'translate(20px, 60px) rotate(5deg)', opacity: 1, offset: 0.3 }, { transform: 'translate(90px, 900px) rotate(14deg)', opacity: 1 }], { duration: 620, easing: 'ease-in' }).finished; roll.innerHTML = ''; hello() })

// Manual, demo, sound ------------------------------------------------------------------------------------------------------------
const paper = $('leaflet')
function manual(open = paper.hidden) { if (open && !paper.innerHTML) { paper.innerHTML = leaflet; paper.querySelector('.close').onclick = () => manual(false) } paper.hidden = !open; $('manual').setAttribute('aria-expanded', open); document.body.classList.toggle('reading', open); noise.paper(); if (open) paper.querySelector('.close').focus({ preventScroll: true }); else $('manual').focus({ preventScroll: true }) }
$('manual').addEventListener('click', () => manual()); addEventListener('keydown', (e) => { if (e.key === 'Escape') { if (!paper.hidden) manual(false); stop?.() } })
$('sound').addEventListener('click', () => { const on = !noise.on; noise.set(on); $('sound').setAttribute('aria-checked', on); keep.set('sound', on); noise.clack() })
let stop = null
const hands = { insert, run, flip, show, play, manual, wait, screen, state: s, turn: async (name, value) => { const k = { method, folds, gap, look }[name]; while (k.value !== value) { const a = k.at, b = k.stops.findIndex((x) => x.value === value); if (b < 0) break; k.turn(a + Math.sign(b - a), true); await wait(230) } await change() }, caption: (t) => { $('caption').hidden = !t; $('caption').textContent = t ?? '' } }
$('demo').addEventListener('click', async () => { if (stop) { stop(); return } noise.tick(); document.body.classList.add('demo'); const d = demo(hands); stop = d.stop; await d.done; stop = null; document.body.classList.remove('demo'); hands.caption(null); document.querySelectorAll('.hand').forEach((x) => x.classList.remove('hand')) })
document.addEventListener('pointerdown', (e) => { if (stop && e.isTrusted && !e.target.closest('#demo')) stop() }, true)

// The machine fits the window -----------------------------------------------------------------------------------------------------------
const fit = () => { const wide = innerWidth >= 900 && innerWidth / innerHeight > 1.05; document.body.classList.toggle('tall', !wide); document.documentElement.style.setProperty('--u', wide ? Math.min(innerWidth / 1440, innerHeight / 900) : 1) }
addEventListener('resize', fit); fit()

// Power on -------------------------------------------------------------------------------------------------------------------------------
noise.set(keep.get('sound', false)); $('sound').setAttribute('aria-checked', noise.on)
const hello = () => { roll.append(strip(['TIMEFOLD', 'MODEL TF-5'].map((t) => t.padStart(19 + t.length / 2)).concat('', '-'.repeat(38), 'READY.', '', '1. PRESS A CARTRIDGE', '2. TURN THE KNOB, WATCH THE DOTS', '3. PRESS RUN', '', 'THE RESULT COMES OUT HERE.', '', 'FIRST TIME? PRESS DEMO.', '').join('\n'))) }
const old = keep.get('tape', []); if (old.length) old.forEach((t) => roll.append(strip(t))); else hello()
try {
  await Promise.all([document.fonts.load('900 20px Doto'), document.fonts.load('400 11px "Martian Mono"')]).catch(() => null)
  s.carts = await call('cartridges'); rack(); await insert(s.carts.some((c) => c.id === keep.get('last', '') && c.setup) ? keep.get('last', '') : s.carts[0].id)
} catch (e) { say(e.message) }
document.body.classList.add('on')
