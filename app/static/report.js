/* The reports' page. The whole report asks the node for one thing, POST /report/write, and draws what that answer
   holds; what its bar says comes from /health and /settings. The place and the week are in report-place.js and
   report-week.js, and are made of readings the node already answers.
   Every word and figure on it is the node's; the script sets them out and draws the shapes it was sent.
   The first block is the little that next-stack.js, which draws the sheets, expects to find. */
const NX = (() => {
  const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const say = t => (!t || typeof t === 'string' ? t || '' : t.en || Object.values(t)[0] || '');
  const num = (v, dp) => {
    if (v == null || !Number.isFinite(Number(v))) return '';
    const digits = dp == null ? { maximumFractionDigits: 6 } : { minimumFractionDigits: dp, maximumFractionDigits: dp };
    digits.useGrouping = Math.abs(v) >= 10000;           // a year is no thousand: 2016, and 12,345, as in the sentences
    return new Intl.NumberFormat('en-US', digits).format(v).replace(/^-(?=[0.,]*$)/, '');
  };
  const caps = s => String(s == null ? '' : s).split(' ').map(w => (/[\d/\u00b5\u03bc]/.test(w) ? w : w.toLocaleUpperCase())).join(' ');
  return { esc, say, num, caps, on() {}, emit() {}, data: {}, state: {}, asks: () => [], silent: () => false, recording: () => null };
})();

(() => {
  const { esc, num } = NX;
  const $ = id => document.getElementById(id);
  const list = v => (Array.isArray(v) ? v : []);
  const held = k => { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } };
  const keep = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* a private window keeps nothing */ } };
  const refused = new Set();
  const token = () => ['planetai_admin', 'planetai_act'].map(held).find(t => t && !refused.has(t)) || '';
  const WORDS = { live: 'live', partial: 'partial', absent: 'not read', held: 'held', model: 'model' };
  const KINDS = { home: 'a house node', community: 'a community node' };
  let rooms = true, report = null, busy = false;

  /* ---- when ---- */
  const at = (iso, asked) => {
    const d = new Date(iso);
    /* a day with no hour is that day everywhere: no zone, no hour */
    const shape = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? { ...asked, timeZone: 'UTC', hour: undefined, minute: undefined } : asked;
    if (!iso || Number.isNaN(d.getTime())) return '';
    const known = { timeZone: (report || {}).tz || undefined, hourCycle: 'h23' };
    let fmt;
    try { fmt = new Intl.DateTimeFormat('en-GB', { ...known, ...shape }); } catch (e) { fmt = new Intl.DateTimeFormat('en-GB', { ...shape, hourCycle: 'h23' }); }
    return fmt.format(d);
  };
  const FULL = { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' };
  const SHORT = { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' };
  const DAY = { day: 'numeric', month: 'long', year: 'numeric' };
  /* Two moments in words. Whole days lose their hours and the end is the last day in it, and a span over more than one
     year says which years: 1 Jan 2025 to 31 Dec 2025. */
  const between = (from, to) => {
    const clock = { hour: '2-digit', minute: '2-digit' }, whole = [from, to].every(x => ['', '00:00'].includes(at(x, clock)));
    const last = whole && to.length > 10 && to !== from ? new Date(new Date(to).getTime() - 1).toISOString() : to;
    const year = x => at(x, { year: 'numeric' }), asked = { ...(whole ? { day: 'numeric', month: 'short' } : SHORT), ...(year(from) === year(last) && !whole ? {} : { year: 'numeric' }) };
    const [a, b] = [at(from, asked), at(last, asked)];
    return a === b ? a : `${a} to ${b}`;
  };
  const when = t => {
    const span = t.grain === 'year' && t.word ? '' : t.from && t.to ? between(t.from, t.to) : at(t.at || t.due || t.from, SHORT);
    return [t.word, span].filter(Boolean).join(' · ');
  };

  /* ---- the pieces ---- */
  const badge = (state, model) => {
    const w = model ? 'model' : state;
    return `<span class="rp-state">${NXStack.badge(w === 'absent' ? 'held' : w)}${esc(WORDS[w] || w)}</span>`;
  };
  const lines = (cls, all) => list(all).map(t => `<p class="${cls}">${esc(t)}</p>`).join('');
  const part = (title, inside, cls = '') => `<section class="rp-part ${cls}"><h2>${esc(title)}</h2>${inside}</section>`;
  const colourOf = key => (list(report.layers).find(x => x.key === key) || {}).colour || '';

  /* ---- where it is: the cells held, and the shapes the node cut to them, seen from above ---- */
  const points = ring => list(ring).map(p => [Number(p[0]), -Number(p[1])]).filter(p => p.every(Number.isFinite));
  const path = (cls, all, end) => `<path class="${cls}" d="${list(all).map(r => {
    const p = points(r);
    return p.length > 1 ? 'M' + p.map(([x, y]) => `${x.toFixed(0)} ${y.toFixed(0)}`).join('L') + end : '';
  }).join('')}"/>`;
  const map = where => {
    const all = list(where.outline).flatMap(points);
    if (!all.length) return '';
    const half = all.reduce((m, [x, y]) => Math.max(m, Math.abs(x), Math.abs(y)), 1) * 1.04;
    const drawn = Object.values(((where.drawing || {}).cuts) || {}).map(c => {
      const layer = list(report.layers).find(x => (x.drawing || {}).shape === c.shape) || {};
      return `<g data-colour="${esc(layer.colour || '')}">${path('rp-areas', c.polygons, 'Z')}${path('rp-lines', c.lines, '')}</g>`;
    }).join('');
    const box = [-half, -half, 2 * half, 2 * half].map(v => v.toFixed(0)).join(' ');
    return `<svg class="rp-map" viewBox="${box}" role="img" aria-label="The cells the node holds, seen from above">`
      + `${drawn}${path('rp-cells', where.outline, 'Z')}</svg>`;
  };
  const shares = x => [['roofs', x.roof], ['green cover', x.green]].filter(([, v]) => v != null).map(([k, v]) => `${k} ${num(v)}%`).join(' · ');
  const whereIs = where => {
    const places = list(where.places).map(p => (p.state === 'waiting' ? p.text : shares(p) ? shares(p) + (p.model ? ' (model)' : '') : 'no share of roofs or green cover yet'));
    const ground = where.ground && shares(where.ground) ? `<p class="rp-mono">All the cells: ${esc(shares(where.ground))}${where.ground.model ? ' (model)' : ''}</p>` : '';
    return part('Where it is', `<div class="rp-where">${map(where)}<div>${lines('rp-p', where.text)}`
      + (places.length ? `<ol class="rp-rings">${places.map(t => `<li>${esc(t)}</li>`).join('')}</ol>` : '') + `${ground}</div></div>`);
  };

  /* ---- the layers ---- */
  const figure = f => (f ? `<p class="rp-figure"><b>${esc(num(f.value, f.dp))}</b> ${esc(f.unit)}</p>`
    + (f.label ? `<p class="rp-mono">${esc(f.label)}</p>` : '') : '');
  const layers = () => {
    let said = false;
    const rows = list(report.layers).map(x => {
      const could = x.could;
      let unread = '';
      if (!said && could && could.read === false && report.unread_text) { said = true; unread = `<p class="rp-unread">${esc(report.unread_text)}</p>`; }
      const use = (x.usable || {}).said;
      return `<div class="rp-layer${x.figure ? '' : ' gone'}" data-colour="${esc(x.colour || '')}">`
        + `<div class="rp-face">${NXStack.cut(x, (report.where.drawing || {}).cuts)}</div>`
        + `<div class="rp-read"><h3>${esc(x.name)}</h3><p class="rp-meta">${badge(x.state, (x.figure || {}).model)} <span>${esc(when(x.time || {}))}</span></p>`
        + figure(x.figure) + (x.line ? `<p class="rp-p">${esc(x.line)}</p>` : '') + (x.reason ? `<p class="rp-small">${esc(x.reason)}</p>` : '')
        + (use ? `<p class="rp-small">${esc(use)}</p>` : '') + '</div>'
        + `<div class="rp-could">${unread}${could ? `<p class="rp-do">${esc(could.text)}</p>` : ''}</div></div>`;
    }).join('');
    return { rows: `<div class="rp-heads" aria-hidden="true"><span></span><span>What it shows</span><span>What could be done</span></div>${rows}`, said };
  };

  /* ---- the day, hour by hour: a petal for each hour, the latest just before the top ---- */
  const dial = h => {
    const have = list(h.values).filter(v => v != null).map(Number);
    if (!have.length) return `<div class="rp-dial"><h3>${esc(h.title)}</h3><p class="rp-small">${esc(h.reason || 'No hours yet.')}</p></div>`;
    /* the petals start a quarter of the spread under the lowest hour, so a day that moves little still shows it */
    const least = Math.min(...have), most = Math.max(...have), low = Math.max(Math.min(0, least), least - (most - least) / 4), high = Math.max(most, low + 1);
    const late = 24 - list(h.values).length;             /* the hours run oldest first, and the latest sits left of the top */
    const to = (r, a) => `${(r * Math.sin(a)).toFixed(1)} ${(-r * Math.cos(a)).toFixed(1)}`;
    const petals = list(h.values).map((v, i) => {
      const a = (late + i + .1) * Math.PI / 12, b = (late + i + .9) * Math.PI / 12, r = v == null ? 34 : 34 + 58 * (v - low) / (high - low);
      return `<path class="${v == null ? 'rp-none' : 'rp-petal'}" d="M${to(30, a)}L${to(r, a)}L${to(r, b)}L${to(30, b)}Z"/>`;
    }).join('');
    const hours = ['now', '18 h ago', '12 h ago', '6 h ago'].map((w, i) => `<text x="${to(104, i * Math.PI / 2).split(' ')[0]}" y="${to(104, i * Math.PI / 2).split(' ')[1]}">${w}</text>`).join('');
    const spoken = list(h.values).map(v => (v == null ? 'no reading' : num(v))).join(', ');
    return `<div class="rp-dial" data-colour="${esc(colourOf(h.key))}"><h3>${esc(h.title)}</h3>`
      + `<svg viewBox="-132 -118 264 236" role="img" aria-label="${esc(`${h.title}, ${h.unit}, hour by hour, oldest first: ${spoken}`)}">${petals}${hours}<text class="rp-unit" x="0" y="0">${esc(h.unit)}</text></svg></div>`;
  };

  /* ---- what could be started: each idea beside the layers, its own one in colour ---- */
  const pile = key => `<svg class="rp-pile" viewBox="-20 -6 40 ${6 * list(report.layers).length + 8}" aria-hidden="true" focusable="false">`
    + list(report.layers).map((x, i) => `<path ${x.key === key ? `class="on" data-colour="${esc(x.colour || '')}" ` : ''}d="M0 ${6 * i - 5}L18 ${6 * i}L0 ${6 * i + 5}L-18 ${6 * i}Z"/>`).join('') + '</svg>';
  const ideas = said => {
    let told = said;
    return list(report.ideas).map(x => {
      let unread = '';
      if (!told && x.read === false && report.unread_text) { told = true; unread = `<p class="rp-unread">${esc(report.unread_text)}</p>`; }
      const layer = list(report.layers).find(l => l.key === x.layer) || {};
      return `<li class="rp-idea" data-colour="${esc(layer.colour || '')}">${unread}<div class="rp-ih">${pile(x.layer)}<p class="rp-mono">${esc(layer.name || '')}</p></div>`
        + `<h3>${esc(x.title)}</h3><p class="rp-p">${esc(x.why)}</p><p class="rp-first">${esc(x.first_step)}</p></li>`;
    }).join('');
  };

  /* ---- every figure used, by the day it was read ---- */
  const figures = () => {
    const days = new Map();
    for (const f of list(report.figures)) {
      const d = at(f.at, DAY) || 'No date';
      if (!days.has(d)) days.set(d, []);
      days.get(d).push(f);
    }
    return [...days].map(([d, all]) => `<div class="rp-day"><h3>${esc(d)}</h3><dl>${all.map(f =>
      `<div><dt>${esc(f.name)} ${badge(f.state, f.model)}</dt><dd>${esc(num(f.value))} ${esc(f.unit)}</dd></div>`).join('')}</dl></div>`).join('');
  };

  function sheet() {
    const r = report, shown = layers();
    const three = [['Right now', lines('rp-p', r.now)], ['The last 24 hours', lines('rp-p', r.last24)],
      ['One thing to do', `<p class="rp-do">${esc((r.do || {}).text)}</p>` + (r.ask ? `<h3>One thing to ask</h3><p class="rp-p">${esc(r.ask.text)}</p>` : '')]];
    return `<header class="rp-title"><p class="rp-mono">Report of ${esc(KINDS[r.kind] || 'a node')}</p><h1>${esc(r.title)}</h1></header>`
      + whereIs(r.where || {})
      + `<div class="rp-three">${three.map(([t, inside]) => part(t, inside)).join('')}</div>`
      + part('The place in layers', shown.rows)
      + part('The place around it', list(r.around).map(p => `<div class="rp-row"><h3>${esc(p.title)}</h3><div>${lines('rp-p', p.text)}</div></div>`).join(''))
      + part('Hour by hour', `<div class="rp-dials">${list(r.hours).map(dial).join('')}</div>`)
      + part('What could be started', `<ul class="rp-ideas">${ideas(shown.said)}</ul>`)
      + part('What the node does not hold yet', `<ul class="rp-missing">${list(r.missing).map(t => `<li>${esc(t)}</li>`).join('')}</ul>`)
      + part('The figures in this report', `<div class="rp-figures">${figures()}</div>`)
      + `<footer class="rp-credits">${lines('rp-small', r.credits)}</footer>`;
  }

  /* The foot of every printed page: which report it is, when it was written and the page number. A browser that
     does not take words in the page margin prints without it. */
  const foot = (title = `Report of ${KINDS[report.kind] || 'a node'}, written ${at(report.written_at, FULL)}`) => {
    if (typeof CSSStyleSheet !== 'function' || !document.adoptedStyleSheets) return;
    const said = title.replace(/["\\]/g, '');
    const css = new CSSStyleSheet();
    try {
      css.replaceSync(`@page { @bottom-left { content: "${said}"; font: 8pt sans-serif; } @bottom-right { content: counter(page) " of " counter(pages); font: 8pt sans-serif; } }`);
      document.adoptedStyleSheets = [css];
    } catch (e) { /* the report prints without a foot */ }
  };

  const KEYS = ['rp-rooms', 'rp-again', 'rp-download', 'rp-print'];
  const off = () => { report = null; $('rp-sheet').hidden = true; $('rp-sheet').innerHTML = ''; $('rp-note').hidden = true; for (const id of KEYS) $(id).hidden = true; };
  const ASK = ['rp-rooms', 'rp-again'], waiting = on => { busy = on; for (const id of ASK) $(id).disabled = on; };
  const status = text => { $('rp-status').textContent = text; $('rp-status').hidden = !text; };

  function draw() {
    $('rp-sheet').innerHTML = sheet();
    $('rp-sheet').hidden = false;
    for (const id of KEYS) $(id).hidden = false;
    const home = report.kind === 'home';
    $('rp-rooms').hidden = !home;
    $('rp-rooms').textContent = report.rooms ? 'Without the rooms' : 'With the rooms';
    $('rp-note').textContent = 'Writing this report sent nothing to anybody, and the node keeps no copy. Somebody who knows these streets can still recognise the place from its drawings.'
      + (home && !report.rooms ? ' This one leaves the rooms out, and it can be passed on.' : '');
    $('rp-note').hidden = false;
    foot();
  }

  async function write(want = rooms) {
    if (busy) return;
    const at = document.activeElement;
    waiting(true);
    status('The node is writing the report.');
    $('rp-status').innerHTML = '<nx-pile data-v="key"></nx-pile>The node is writing the report.';
    try {
      let answer;
      for (;;) {
        const sent = token();
        answer = await fetch('report/write', { method: 'POST', body: JSON.stringify({ rooms: want }),
          headers: { 'content-type': 'application/json', ...(sent ? { authorization: 'Bearer ' + sent } : {}) } });
        if (!(sent && (answer.status === 401 || answer.status === 403))) break;
        refused.add(sent);
        if (!token()) break;
      }
      if (answer.status === 401 || answer.status === 403) {
        off();
        $('rp-unlock').hidden = false;
        status('The report is for the people of this place. It needs one of the node\u2019s words.');
        return;
      }
      if (!answer.ok) throw new Error(String(answer.status));
      report = await answer.json();
      rooms = report.rooms !== false;
      $('rp-unlock').hidden = true;
      draw();
      status('');
    } catch (e) {
      status('The node did not answer. Try again in a moment.');
      $('rp-again').hidden = false;
    } finally { waiting(false); if (at && ASK.some(id => $(id) === at) && [at, document.body, null].includes(document.activeElement)) at.focus(); }   // unless the reader has moved on
  }

  function download() {
    if (!report) return;
    const link = document.createElement('a'), url = URL.createObjectURL(new Blob([report.text], { type: 'text/plain;charset=utf-8' }));
    link.href = url;
    link.download = `report-${String(report.written_at).slice(0, 10)}.txt`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  /* The bar says whose node this is. A read that fails leaves it as it is written, and the report does not wait for it. */
  async function bar() {
    const read = p => fetch(p, { headers: token() ? { authorization: 'Bearer ' + token() } : {} }).then(r => (r.ok ? r.json() : {})).catch(() => ({}));
    const [h, set] = await Promise.all([read('health'), read('settings')]);
    const asked = list(set.runtime).find(x => x.key === 'UI_ASK'), on = String((asked || {}).value || '').trim();
    NXBar.say({ name: h.node, city: h.city });
    NXBar.reader(h.kind, !token());
    $('rp-whole').hidden = h.kind === 'community' && !token() && !!pages[which];   // a visitor cannot ask for it
    NXBar.asks(!!asked && !on.startsWith('\u2022') && on !== 'off');
  }

  /* What the other two reports are drawn with. Each is a file of its own and gives NXReport.pages its name. */
  const sheetOf = html => { $('rp-sheet').innerHTML = html; $('rp-sheet').hidden = false; };
  const zone = (tz, kind) => { report = { ...(report || {}), tz, kind }; };
  const ask = async (path, opt = {}) => {
    const sent = opt.open ? '' : token(), head = { ...(opt.body ? { 'content-type': 'application/json' } : {}), ...(sent ? { authorization: 'Bearer ' + sent } : {}) };
    const answer = await fetch(path, { method: opt.method || 'GET', headers: head, body: opt.body });
    if (sent && (answer.status === 401 || answer.status === 403) && !refused.has(sent)) { refused.add(sent); return ask(path, opt); }
    return answer;
  };
  const read = (path, opt) => ask(path, opt).then(r => (r.ok ? r.json() : null)).catch(() => null);
  const locked = () => { $('rp-unlock').hidden = false; status('This report is for the people of this place. It needs one of the node\u2019s words.'); };
  const pages = {};
  window.NXReport = { $, list, at, between, when, esc, num, badge, lines, part, token, ask, read, status, sheet: sheetOf, locked, zone, foot, pages, DAY, FULL };

  /* Three reports, one page. The address says which after its #: nothing is the whole report, written when it is asked
     for; place and week are made of what the node already answers, so they need no key. */
  const [, which = '', rest = ''] = /^#?([a-z]*)(?:\?(.*))?$/.exec(location.hash) || [];

  document.addEventListener('DOMContentLoaded', () => {
    addEventListener('hashchange', () => location.reload());
    bar();
    for (const a of document.querySelectorAll('.rp-which a')) if ((a.hash || '#').slice(1) === (pages[which] ? which : '')) a.setAttribute('aria-current', 'page');
    if (!pages[which]) $('rp-again').addEventListener('click', () => write());
    if (!pages[which]) $('rp-rooms').addEventListener('click', () => write(!rooms));
    $('rp-download').addEventListener('click', download);
    if (!pages[which]) $('rp-print').addEventListener('click', () => print());
    $('rp-unlock').addEventListener('submit', ev => {
      ev.preventDefault();
      const admin = $('rp-admin').value.trim(), act = $('rp-act').value.trim();
      if (admin) keep('planetai_admin', admin);
      if (act) keep('planetai_act', act);
      refused.clear();
      return pages[which] ? location.reload() : write();
    });
    return pages[which] ? pages[which](rest) : write();
  });
})();
