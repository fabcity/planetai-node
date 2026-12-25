/* The layers on Now, one lying over the other: a sheet for each layer the node holds and, beside it, the key that
   says what it reads. Both open the layer. Everything written here comes from /layers and /issues; the script
   places it and works nothing out. The hexagons say how far a figure reaches, from the house out to the region:
   one for each distance that has a figure, and a single one for a layer that is read at no distance. */
const NXStack = (() => {
  const { esc, say, num } = NX;
  const KINDS = ['streams', 'hexagons', 'outlines', 'contours', 'picture', 'rings'];
  const REACH = { region: .86, ring: .62, yard: .4, room: .2 };
  const WORDS = { live: 'live', partial: 'partial', absent: 'not read' };
  let open = false, last = null, drawn = null, wired = null;

  /* The square of ground seen from a corner: east to the right and down, north up and to the right. */
  const at = (x, y) => `${((x - y) * 50).toFixed(1)} ${((x + y) * 26).toFixed(1)}`;
  const shape = points => 'M' + points.map(([x, y]) => at(x, y)).join('L') + 'Z';
  const PLATE = shape([[-1, -1], [1, -1], [1, 1], [-1, 1]]);
  const hexagon = r => shape([0, 1, 2, 3, 4, 5].map(i => [r * Math.sin(i * Math.PI / 3), -r * Math.cos(i * Math.PI / 3)]));

  const issueOf = l => ((((NX.data.issues || {}).issues || {})[l.issue]) || null);
  const reach = (l, lit) => {
    const stack = (issueOf(l) || {}).stack || {}, far = Object.keys(REACH).filter(d => stack[d]);
    return far.length ? far.map(d => `<path class="nx-hex${d === lit ? ' lit' : ''}" data-distance="${d}" d="${hexagon(REACH[d])}"/>`).join('')
      : `<path class="nx-hex" d="${hexagon(REACH.ring)}"/>`;
  };
  const kind = l => { const k = (l.drawing || {}).kind; return KINDS.includes(k) ? k : 'hexagons'; };
  const sheet = (attr, inside, k = '') => `<svg class="nx-sheet" viewBox="-101 -53 202 106" aria-hidden="true" focusable="false"${k ? ` data-kind="${k}"` : ''}>`
    + `<path class="nx-plate" ${attr} d="${PLATE}"/>${inside}</svg>`;

  /* An ask waits, or somebody answered it: said on the key, answered in the opened layer. */
  const asking = l => {
    const issue = issueOf(l), events = (((NX.data.issues || {}).events || {}).open) || [];
    if (((issue || {}).asking || []).length || NX.asks(l.pack).some(a => a.rows.length)) return '<span class="nx-kask" data-ask="open">an ask is open</span>';
    return issue && events.some(e => e.issue === l.issue && e.answer) ? '<span class="nx-kask" data-ask="answered">an ask, answered</span>' : '';
  };
  const word = l => (l.figure && l.figure.model ? 'a model' : NX.silent() && l.state === 'live' ? 'last read' : WORDS[l.state] || l.state);
  const figure = f => `<span class="nx-kf"><b>${esc(num(f.value, f.dp))}</b> ${esc(f.unit)}</span>`;
  function key(l, on) {
    const when = NX.readAt(l);
    return `<button type="button" class="nx-key" data-layer="${esc(l.key)}" aria-pressed="${on}">`
      + `<span class="nx-krow"><span class="nx-kn">${esc(say(l.name))}</span> <span class="nx-ks" data-state="${esc(l.state)}">${esc(word(l))}</span></span> `
      + (l.figure ? `<span class="nx-krow">${figure(l.figure)} <span class="nx-kt"${NX.recent(l) ? ' data-now' : ''}>${esc(when)}</span></span> <span class="nx-kl">${esc(say(l.figure.label))}</span> `
        : `<span class="nx-kl">${esc(say(l.reason))}</span> `)
      + asking(l) + '</button>';
  }
  const row = (n, colour, on, gone, inside) => `<li class="nx-lay${on ? ' on' : ''}${gone ? ' gone' : ''}" data-colour="${esc(colour)}" style="z-index:${n}">${inside}</li>`;
  const layer = (l, n, chosen, lit) => {
    const on = l.key === chosen, gone = !l.figure;
    return row(n, l.colour, on, gone, sheet(`data-layer="${esc(l.key)}"`, gone ? '' : reach(l, on && lit), kind(l)) + key(l, on));
  };
  const rest = (hidden, n) => row(n, '', false, true, sheet('data-more', '')
    + `<button type="button" class="nx-key" data-more aria-expanded="${open}"><span class="nx-kn">more</span> `
    + `<span class="nx-kl">${hidden.map(l => esc(say(l.name))).join(', ')}</span></button>`);

  function draw(el, layers, chosen, lit) {
    const hidden = layers.filter(l => l.more), first = layers.filter(l => !l.more);
    if (chosen !== last && hidden.some(l => l.key === chosen)) open = true;
    last = chosen; drawn = { el, layers, chosen, lit };
    const shown = [...first, ...(open ? hidden : [])], total = shown.length + 1;
    const rows = first.map((l, i) => layer(l, total - i, chosen, lit));
    if (hidden.length) rows.push(rest(hidden, total - first.length));
    if (open) rows.push(...hidden.map((l, i) => layer(l, total - first.length - 1 - i, chosen, lit)));
    const held = el.contains(document.activeElement) ? document.activeElement.dataset : null;
    el.innerHTML = `<ol class="nx-lays">${rows.join('')}</ol><p class="nx-foot">Press a sheet or its key to open the layer.</p>`;
    if (held) {
      const again = [...el.querySelectorAll('button')].find(b => b.dataset.layer === held.layer && b.dataset.more === held.more);
      if (again) again.focus({ preventScroll: true });
    }
    if (wired !== el) { wired = el; el.addEventListener('click', press); }
  }
  function press(ev) {
    const hit = ev.target.closest('[data-layer], [data-more]');
    if (!hit) return;
    if ('more' in hit.dataset) { open = !open; draw(drawn.el, drawn.layers, drawn.chosen, drawn.lit); } else NX.emit('layer', hit.dataset.layer);
  }
  return { draw };
})();
