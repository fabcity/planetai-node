/* The pile of sheets the page draws while it waits for the node: its shape, and the small ones that stand beside the
   sentence saying so. A page prints <nx-pile data-v="box|one|key" data-layer="…"></nx-pile> where it waits. It is
   decoration, hidden from a reader: the words beside it carry the meaning. It needs no other script of the page. */
const NXPile = (() => {
  const BEAT = 3000, TICK = BEAT / 36;         /* the page's clock, --nx-beat and --nx-tick in next-bar.css */
  const LATE = 400;                            /* a small one appears only after this much waiting */
  const A = 175, B = 66.5, SHEET = `M0 ${-B}L${A} 0L0 ${B}L${-A} 0Z`, MID = 'M0.0 -3.0L2.6 -1.5L2.6 1.5L0.0 3.0L-2.6 1.5L-2.6 -1.5Z';

  /* y counts up from the ground sheet's middle, in the sheet's own units. The sheets near the open one, f, stand apart. */
  const SHUT = 9, OPEN = [104, 46, 15];
  const lift = (n, f, shut = SHUT, open = OPEN) => { const y = [0]; for (let i = 0; i < n - 1; i++) { const d = Math.abs(i - f), k = Math.floor(d), a = open[k] || 0, b = open[k + 1] || 0; y.push(y[i] + shut + a + (b - a) * (d - k)); } return y; };
  const tall = (n, shut = SHUT, open = OPEN) => Math.max(0, ...Array.from({ length: n * 3 }, (_, i) => lift(n, i / 3, shut, open)[n - 1]));
  const ease = x => x * x * (3 - 2 * x);
  /* the open sheet, up to the top one and down again */
  const climb = (t, n) => { if (n < 2) return 0; const p = n - 1, m = t % (2 * p); return m <= p ? m : 2 * p - m; };

  /* the page's own drawing of a sheet, without pictures; nothing while the node's shapes are still on their way */
  function drawing(l) {
    if (l.more) return '';
    const inside = NXStack.face(l);
    if (NXStack.waits(l)) return null;
    return inside.replace(/<clipPath[\s\S]*?<\/clipPath>/g, '').replace(/<image\b[^>]*>(<\/image>)?/g, '') + (l.figure ? `<path class="nx-mid" d="${MID}"/>` : '');
  }

  /* ---- the small ones: the same pile, fewer sheets, nothing written in it ---- */
  const BIG = { shut: 14, open: [100, 34, 0] };
  const KINDS = {
    box: { wide: 210, ...BIG, keys: () => 'ground water land built satellite'.split(' ') },
    one: { wide: 170, ...BIG, keys: layer => [...new Set(['ground', layer || 'ground'])] },
    key: { wide: 28, shut: 26, open: [90, 30, 0], bare: true, keys: () => 'ground water heat sky'.split(' ') },
  };

  const word = t => String(t).replace(/[^\w-]/g, '');      /* a layer's key or colour, safe in an attribute */
  /* the reader asks for less movement: every script of the page asks here */
  const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* draws one into el once the wait has lasted, and returns what stops it */
  function small(el, kind, layer) {
    const K = KINDS[kind] || KINDS.box, keys = K.keys(layer), n = keys.length;
    const off = new AbortController();
    let wait = 0, beat = 0, t = 0, sheets = null, owed = [];
    const known = key => (!K.bare && typeof NX !== 'undefined' && NX.data && NX.data.layers ? (NX.data.layers.layers || []).find(l => l.key === key) : null);
    const face = key => { const l = known(key); return l && typeof NXStack !== 'undefined' ? drawing(l) : null; };
    const inner = inside => `<path class="nx-plate" d="${SHEET}"/>${inside || ''}<path class="nx-edge" d="${SHEET}"/>`;
    const put = f => {
      const y = lift(n, f, K.shut, K.open);
      sheets.forEach((g, i) => { g.setAttribute('transform', `translate(0 ${y[i] ? (-y[i]).toFixed(1) : '0.0'})`); g.classList.toggle('on', i === Math.round(f)); });
    };
    function draw() {
      wait = 0;
      if (el.isConnected === false) return stop();
      const h = tall(n, K.shut, K.open) + 2 * B + 4, k = K.wide / (2 * A);
      owed = [];
      const parts = keys.map((key, i) => {
        const l = known(key), inside = K.bare ? null : face(key);
        if (!K.bare && inside === null) owed.push(i);
        return `<g class="nx-pile-s${inside === null && !K.bare ? ' wait' : ''}" data-colour="${word((l && l.colour) || key)}" data-layer="${word(key)}">${inner(inside)}</g>`;
      });
      el.innerHTML = `<svg class="nx-pile" width="${K.wide}" height="${(h * k).toFixed(1)}" viewBox="${-A} ${(-(h - B - 2)).toFixed(1)} ${2 * A} ${h.toFixed(1)}" aria-hidden="true" focusable="false">${parts.join('')}</svg>`;
      sheets = [...el.querySelectorAll('.nx-pile-s')];
      if (still()) { owed = []; return put(-9); }
      put(climb(t, n));
      run();
    }
    function tick() {
      if (el.isConnected === false) return stop();
      owed = owed.filter(i => {
        const inside = face(keys[i]);
        if (inside === null) return true;
        sheets[i].innerHTML = inner(inside); sheets[i].classList.remove('wait');
        return false;
      });
      put(climb(t += 1 / 3, n));
    }
    const run = () => { if (!beat && !document.hidden) beat = setInterval(tick, TICK); };
    const rest = () => { clearTimeout(wait); clearInterval(beat); wait = beat = 0; };
    /* a hidden page keeps no timer; shown again, the drawing goes on */
    const seen = () => {
      if (document.hidden) return rest();
      if (!sheets) wait = wait || setTimeout(draw, LATE);
      else if (!still()) run();
    };
    function stop() { rest(); off.abort(); }
    el.innerHTML = '';
    document.addEventListener('visibilitychange', seen, { signal: off.signal });
    if (!document.hidden) wait = setTimeout(draw, LATE);
    return stop;
  }

  if (typeof customElements !== 'undefined') {
    customElements.define('nx-pile', class extends HTMLElement {
      connectedCallback() { this.setAttribute('aria-hidden', 'true'); this.stop = small(this, this.dataset.v, this.dataset.layer); }
      disconnectedCallback() { if (this.stop) this.stop(); }
    });
  }
  return { BEAT, TICK, still, LATE, A, B, SHEET, MID, lift, tall, ease, climb, drawing, small };
})();
