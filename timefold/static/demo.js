/** The machine shows itself. It uses the same controls as a person. Any press takes over. */
export function demo(m) {
  let going = true
  const point = (id) => { document.querySelectorAll('.hand').forEach((x) => x.classList.remove('hand')); if (id) document.getElementById(id).classList.add('hand') }
  const say = async (text, ms, id) => { if (!going) throw 0; point(id); m.caption(text); for (let t = 0; t < ms; t += 100) { await m.wait(100); if (!going) throw 0 } }
  const act = async (f) => { if (!going) throw 0; const v = await f(); if (!going) throw 0; return v }
  const score = (o) => o.results[0].guess.score.toFixed(2), real = (o) => o.results[0].truth.score.toFixed(2)
  const done = (async () => {
    try {
      if (m.state.cart?.id !== 'voices') await act(() => m.insert('voices'))
      if (m.state.meets !== 'new') await act(() => m.flip('new'))
      await act(() => m.turn('method', 'shuffle'))
      await say('42 patients recorded their voice at home for six months. Every dot is one recording.', 5200, 'screen')
      await say('We want to guess how strong the symptoms of a new patient are, from the voice alone.', 4800)
      await say('Most people test like this: shuffle all rows, then test on one fifth. Yellow is the test.', 5000, 'method')
      await say('Pink rows teach the model, but they know too much: the same patients, and later days.', 5200, 'screen')
      await say('Let us run it.', 1400, 'start')
      const a = await act(() => m.run()); await say(`The test says ${score(a)}. Almost perfect. But new patients in the future gave ${real(a)}, worse than a plain guess of the average.`, 8200, 'meter')
      await say('The model had learned to recognise the patients, not the illness.', 4600)
      await act(() => m.turn('method', 'timefold')); await say('TimeFold only learns from the past, and never from the patients in the test.', 5400, 'method')
      m.play(true); await say('The test walks forward through time. No row is pink any more.', 5600, 'screen'); m.play(false)
      const b = await act(() => m.run()); await say(`TimeFold says ${score(b)}. The future said ${real(b)}. Bad news, but true, and you know it before anyone relies on the model.`, 8000, 'meter')
      await say('Now it is your turn. Press a cartridge, or drop your own file anywhere.', 4200, 'rack')
    } catch (e) { if (e !== 0) throw e }
    m.play(false); point(null)
  })()
  return { done, stop: () => { going = false } }
}
