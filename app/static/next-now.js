/* Now: the sentence on top, the layer that stands open with its ask, its dials and its day, and what packs show below. */
const NXNow = (() => {
  const $ = id => document.getElementById(id), { esc, say, num, when, time } = NX;
  const STATE = { act: 'act now', notable: 'worth a look', quiet: 'no alert', context: 'for context', none: 'not read' };
  const KIND = { spike: 'a sudden rise', unusual: 'higher than usual for this hour', sustained: 'high for an hour', danger: 'dangerous' };
  const STAGE = { done: 'acted', not_now: 'acknowledged', doesnt_fit: 'dismissed' };
  const LOCKED = 'This screen cannot answer yet. Ask whoever set up the node to unlock it, or answer on Telegram.';
  const SILENT = 'The node did not answer. Check that this screen is on the same network, then try again.';
  const NARROW = '(max-width: 960px)', NAME = 'planetai_actor';

  let chosen = null, lit = null, hour = null;               /* the layer that stands open, the distance pressed, the hour read */
  let sending = false, fault = null, asked = null, noting = null, typed = '';   /* an answer on its way, and the words being typed */
  let names = null, naming = false;                         /* what the packs call themselves */
  const taken = {}, mine = new Set();                       /* answers the node took from this page */
  const stood = id => { const e = ((body().events || {}).open || []).find(x => x.id === Number(id)); return e && e.answer ? e.answer.ts : null; };   /* the hour of the answer an event has */

  /* ---- what the node says ---- */
  const body = () => NX.data.issues || {};
  const layers = () => (NX.data.layers || {}).layers || [];
  const layer = () => layers().find(l => l.key === chosen);
  const issueOf = l => (l && l.issue && (body().issues || {})[l.issue]) || null;
  const lead = () => { const key = (body().lead || {}).issue || body().headline; return { key, issue: (body().issues || {})[key] || null }; };
  const label = d => say(Object.fromEntries(Object.entries(body().labels || {}).map(([tongue, words]) => [tongue, words[d]]))) || d;
  const some = list => Array.isArray(list) && list.some(v => v != null);
  const distances = issue => (body().distances || []).filter(d => d !== 'room' || (NX.data.layers || {}).kind !== 'community' || (issue.stack || {})[d]);
  const read = issue => distances(issue).some(d => (issue.stack || {})[d] || some((issue.series || {})[d]));

  function first() {
    const key = lead().key, all = layers();
    return (all.find(l => key && l.issue === key) || all.find(l => l.figure) || all[0] || {}).key || null;
  }

  /* ---- one scale for the dials and the day: wide enough for every figure the node serves for them, and for the limit ---- */
  function scale(issue) {
    let low = Infinity, high = -Infinity;
    const take = v => { if (v == null || !Number.isFinite(Number(v))) return; if (v < low) low = v; if (v > high) high = v; };
    for (const d of distances(issue)) { take(((issue.stack || {})[d] || {}).value); ((issue.series || {})[d] || []).forEach(take); }
    take((issue.line || {}).value);
    return { low, high, flat: !(high > low), at: v => (high > low ? (v - low) / (high - low) : .5) };
  }
  const turn = (cx, cy, r, deg) => { const a = deg * Math.PI / 180; return `${(cx + r * Math.sin(a)).toFixed(1)} ${(cy - r * Math.cos(a)).toFixed(1)}`; };
  const arc = (from, to) => `M${turn(36, 36, 30, from)}A30 30 0 ${to - from > 180 ? 1 : 0} 1 ${turn(36, 36, 30, to)}`;
  const spot = (cls, at, r, more = '') => { const [x, y] = at.split(' '); return `<circle class="${cls}"${more} cx="${x}" cy="${y}" r="${r}"/>`; };

  /* ---- the dials ---- */
  function dial(issue, d, s) {
    const f = (issue.stack || {})[d], line = issue.line, on = lit === d, degrees = v => -135 + 270 * s.at(v);
    if (!f || f.value == null) return `<div class="nx-dial none"><span class="nx-dname">${esc(label(d))}</span> <span class="nx-dsub">${some((issue.series || {})[d]) ? 'silent now' : 'no reading here'}</span></div>`;
    const by = f.provenance === 'model' ? 'a model' : (f.sensors || []).length ? `${f.sensors.length} sensor${f.sensors.length === 1 ? '' : 's'}` : '';
    const drawing = s.flat ? '' : `<path class="nx-arc" d="${arc(-135, degrees(f.value))}"/>`
      + (line ? `<path class="nx-tick" d="M${turn(36, 36, 24, degrees(line.value))}L${turn(36, 36, 36, degrees(line.value))}"/>` : '')
      + spot('nx-knob', turn(36, 36, 30, degrees(f.value)), 5);
    return `<button type="button" class="nx-dial" data-dial="${esc(d)}" aria-pressed="${on}" data-key="dial-${esc(d)}"><span class="nx-dname">${esc(label(d))}</span> `
      + `<span class="nx-dface"><svg viewBox="0 0 72 72" aria-hidden="true" focusable="false"><path class="nx-track" d="${arc(-135, 135)}"/>${drawing}</svg><b>${esc(num(f.value, issue.dp))}</b></span> `
      + `<span class="nx-dsub">${esc(issue.unit)}</span> <span class="nx-dsub">${esc(by)}</span></button>`;
  }

  /* ---- the day: the hours the node served, on a clock with midnight at the top. The newest hour never joins the oldest.
     An hour nobody read is not in the answer, so each hour is placed by its own time, and where hours are missing the answer
     reaches back past a day: `oldest` is the first one still inside it. ---- */
  const oldest = issue => { const b = issue.buckets || [], end = Date.parse(b[b.length - 1]); return Math.max(0, b.findIndex(x => end - Date.parse(x) < 864e5)); };
  const days = issue => distances(issue).filter(d => some(((issue.series || {})[d] || []).slice(oldest(issue))));
  const index = issue => { const i = (issue.buckets || []).indexOf(hour); return i < oldest(issue) ? (issue.buckets || []).length - 1 : i; };
  const clock = issue => i => (Number(time(issue.buckets[i]).slice(0, 2)) || 0) * 15;
  function track(issue, d, s) {
    const b = issue.buckets, from = oldest(issue), joins = i => i > from && i < b.length && Date.parse(b[i]) - Date.parse(b[i - 1]) === 36e5;
    const at = clock(issue), v = issue.series[d], on = lit === d ? ' lit' : '', where = i => turn(120, 120, 40 + 52 * s.at(v[i]), at(i));
    let path = '', alone = '';
    v.forEach((x, i) => {
      if (x == null || i < from) return;
      const before = joins(i) && v[i - 1] != null, after = joins(i + 1) && v[i + 1] != null;
      if (before) path += `L${where(i)}`; else if (after) path += `M${where(i)}`; else alone += spot('nx-lone' + on, where(i), 3, ` data-distance="${esc(d)}"`);
    });
    return (path ? `<path class="nx-day${on}" data-distance="${esc(d)}" d="${path}"/>` : '') + alone;
  }
  const hand = issue => { const a = clock(issue)(index(issue)); return `<path class="nx-hand" d="M${turn(120, 120, 34, a)}L${turn(120, 120, 98, a)}"/>`; };
  const cell = (at, i) => `<path class="nx-cellhour" data-hour="${i}" d="M${turn(120, 120, 30, at(i) - 7.5)}L${turn(120, 120, 98, at(i) - 7.5)}A98 98 0 0 1 ${turn(120, 120, 98, at(i) + 7.5)}L${turn(120, 120, 30, at(i) + 7.5)}Z"/>`;
  const mark = (h, i) => { const [x, y] = turn(120, 120, 109, i * 90).split(' '); return `<text class="nx-mark" data-mark x="${x}" y="${y}" dy=".35em">${h}</text>`; };
  const hours = (issue, i) => days(issue).map(d => { const v = issue.series[d][i]; return [d, label(d), v == null ? 'no reading' : num(v, issue.dp)]; });
  const spoken = issue => { const i = index(issue); return [when(issue.buckets[i]), ...hours(issue, i).map(h => `${h[1]} ${h[2]}`)].join(', '); };
  const readout = issue => { const i = index(issue); return `<b class="nx-rh">${esc(when(issue.buckets[i]))}</b> ` + hours(issue, i).map(h => `<span class="nx-r" data-distance="${esc(h[0])}">${esc(h[1])} <b>${esc(h[2])}</b></span> `).join('') + esc(issue.unit); };
  function ring(issue, s) {
    const all = days(issue), b = issue.buckets || [];
    if (!all.length || !b.length) return '';
    const at = clock(issue);
    return `<div class="nx-hours"><svg class="nx-ring" viewBox="0 0 240 240" aria-hidden="true" focusable="false"><circle class="nx-wire" cx="120" cy="120" r="40"/><circle class="nx-wire" cx="120" cy="120" r="92"/>`
      + ['00', '06', '12', '18'].map(mark).join('') + (issue.line && !s.flat ? `<circle class="nx-limit" cx="120" cy="120" r="${(40 + 52 * s.at(issue.line.value)).toFixed(1)}"/>` : '')
      + all.map(d => track(issue, d, s)).join('') + hand(issue) + b.map((_, i) => (i < oldest(issue) ? '' : cell(at, i))).join('') + '</svg>'
      + `<div class="nx-hside"><h3>The last day, hour by hour</h3><p class="nx-read">${readout(issue)}</p>`
      + `<input type="range" id="nx-hour" data-key="hour" min="${oldest(issue)}" max="${b.length - 1}" step="1" value="${index(issue)}" aria-label="Hour" aria-valuetext="${esc(spoken(issue))}">`
      + '<p class="nx-small">Press an hour on the ring, or slide. A gap is an hour without a reading.</p></div></div>';
  }
  /* The hand moves without drawing the slider again, or it would leave the finger that holds it. */
  function readHour(i) {
    const issue = issueOf(layer()), box = $('nx-open').querySelector('.nx-hours');
    hour = ((issue || {}).buckets || [])[i] || null;
    if (!box || !issue) return draw();
    box.querySelector('.nx-hand').outerHTML = hand(issue);
    box.querySelector('.nx-read').innerHTML = readout(issue);
    const slide = box.querySelector('input');
    slide.value = index(issue); slide.setAttribute('aria-valuetext', spoken(issue));
  }

  /* ---- the ask: a person answers it ---- */
  const actor = () => { try { return localStorage.getItem(NAME) || ''; } catch (e) { return ''; } };
  const button = (words, data, key) => `<button type="button" class="nx-tool" ${data} data-key="${esc(key)}"${sending ? ' disabled' : ''}>${esc(words)}</button>`;
  const form = (kind, words, send) => `<form class="nx-words" data-form="${kind}"><label for="nx-words1">${esc(words)}</label><input id="nx-words1" name="words" data-key="words" value="${esc(typed)}" required`
    + `${kind === 'name' ? ' maxlength="80" autocomplete="name"' : ' maxlength="500" autocomplete="off"'}><button class="nx-tool" data-key="send"${sending ? ' disabled' : ''}>${send}</button></form>`;
  const said = key => (fault && fault.key === key ? `<p class="nx-fault" role="alert" tabindex="-1" data-key="fault-${esc(key)}">${esc(fault.words)}</p>` : '');
  const took = (key, words) => (words ? `<p class="nx-took" role="status" tabindex="-1" data-key="took-${esc(key)}">${esc(words)}</p>` : '');
  /* another ask of the same subject, said by the node, with the way it wants to be answered */
  const plain = ask => (ask ? `<section class="nx-ask"><p class="nx-q">${esc(say(ask.says))}</p><p class="nx-small">asked at ${esc(when(ask.since))}</p><p>${esc(say(ask.how))}</p></section>` : '');
  const keys = (key, buttons) => (NX.state.viewOnly ? '<p class="nx-small">This screen can read the node and cannot answer it.</p>'
    : asked && asked.key === key ? form('name', 'Your name, so the others know who answered', 'Send the answer') : `<p class="nx-answers">${buttons}</p>`) + said(key);
  function eventAsk(issue, key) {
    const events = body().events || {}, open = events.open || [], asking = issue.asking || [], ask = asking.find(x => x.event_id != null);
    const e = open.find(x => (ask ? x.id === ask.event_id : x.issue === key));
    if (!e) return plain(asking[0]);
    const word = stage => say((events.buttons || {})[Object.keys(STAGE).find(k => STAGE[k] === stage)]) || stage, a = e.answer, asks = !!ask && !e.cleared_at;
    const sent = taken[e.id], t = sent && sent.after === stood(e.id) ? sent : null;   /* what this page sent, until a load brings it back */
    const state = t || a && !asks ? 'answered, watching until it clears' : e.cleared_at ? `cleared ${when(e.cleared_at)}` : 'still open';
    const answer = t ? `${word(t.stage)}, by ${t.actor}. ${t.stage === 'acknowledged' ? 'The node holds this for three hours, unless it reaches danger.' : 'The node has it.'}`
      : a ? `${word(a.stage)}, by ${a.actor || 'somebody'} at ${when(a.ts)}${a.held_until ? `, held until ${when(a.held_until)}` : ''}.` : '';
    const buttons = Object.keys(STAGE).filter(k => (events.buttons || {})[k]).map(k => button(say(events.buttons[k]), `data-answer="${k}" data-event="${esc(e.id)}"`, 'answer-' + k)).join('');
    return `<section class="nx-ask"><p class="nx-small">${esc(KIND[e.kind] || e.kind)} since ${esc(when(e.opened_at))}, ${esc(state)}${e.peak == null ? '' : `, peak ${esc(num(e.peak, issue.dp))} ${esc(issue.unit)}`}</p>`
      + `<p class="nx-q">${esc(e.action ? say(e.action.text) : 'The node asked for nothing specific.')}</p>`
      + took('event-' + e.id, answer) + (asks && !t ? keys('event-' + e.id, buttons) : '') + '</section>' + (ask ? '' : plain(asking[0]));
  }
  function packAsks(pack) {
    return NX.asks(pack).filter(x => x.rows.length || mine.has(x.alert.id)).map(({ alert: a, rows, answers }) => {
      const words = answers.map(x => `${x.button ? say(x.button.text) : x.stage}, by ${x.actor || 'somebody'}.`).join(' '), key = 'alert-' + a.id;
      const buttons = rows.flat().map(b => button(say(b.text), `data-choice="${esc(b.value)}" data-alert="${esc(a.id)}"`, `choice-${a.id}-${b.value}`)).join('');
      return `<section class="nx-ask"><p class="nx-small">asked at ${esc(when(a.ts))}</p><p class="nx-q">${esc(say(a.text))}</p>${took(key, words)}`
        + (noting && noting.alert_id === a.id ? form('note', say(noting.ask), 'Send') + said(key) : rows.length ? keys(key, buttons) : said(key)) + '</section>';
    }).join('');
  }
  /* One answer: { key, body, done }. It waits for a name the first time somebody answers on this browser. */
  async function answer(it) {
    if (sending || NX.state.viewOnly) return;
    fault = null;
    if (!actor()) { asked = it; typed = ''; draw(); focus('words'); return; }
    sending = true; draw();
    const who = actor();
    try {
      await NX.get('actions', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ ...it.body, actor: who }) });
      it.done(who); NX.load();
    } catch (e) {
      fault = { key: it.key, words: e.status === 401 || e.status === 403 ? LOCKED : !e.status ? SILENT : e.message || `The node refused it (${e.status}).` };
    }
    sending = false; draw();
    focus(fault ? 'fault-' + it.key : noting ? 'words' : 'took-' + it.key);
  }
  function choose(alert_id, choice, note) {
    const hit = NX.asks().map(x => x.alert).find(a => a.id === alert_id), b = ((hit || {}).buttons || []).flat().find(x => x.value === choice) || {};
    return answer({ key: 'alert-' + alert_id, body: { alert_id, choice, note }, done: who => {
      mine.add(alert_id); typed = '';
      if (!note) NX.answers.push({ alert_id, choice, stage: b.stage, actor: who });
      noting = b.ask && !note ? { alert_id, choice, ask: b.ask } : null;
    } });
  }

  /* ---- the opened layer ---- */
  const outs = list => (list && list.length ? `<dl class="nx-outs">${list.map(r => `<div><dt>${esc(say(r.label))}</dt> <dd>${r.value == null ? 'no reading' : `<b>${esc(num(r.value, r.dp))}</b> ${esc(r.unit)}`}${r.provenance === 'model' ? ' <small>a model</small>' : ''}</dd></div> `).join('')}</dl>` : '');
  function face(l, issue) {
    const s = scale(issue), line = issue.line, u = issue.unit || '', n = v => `${num(v, issue.dp)} ${u}`.trim();
    const words = [s.flat ? '' : `The dials share one scale, from ${n(s.low)} to ${n(s.high)}.`,
      line ? `The red mark is the line, ${n(line.value)}: ${say(line.source)}.` : 'There is no limit for this, so the node reports it and never asks you to act.'].filter(Boolean).join(' ');
    return `<div class="nx-face nx-screen" data-colour="${esc(l.colour)}"><div class="nx-four">${distances(issue).map(d => dial(issue, d, s)).join('')}</div><p class="nx-small">${esc(words)}</p>${ring(issue, s)}</div>`;
  }
  function opened(l) {
    const issue = issueOf(l), top = lead().issue === issue && issue ? [issue.title, issue.tagline || issue.sentence].map(say) : [];
    const event = issue ? eventAsk(issue, l.issue) : '', at = NX.readAt(l), credit = l.licence || {};
    const lines = (l.lines || []).map(say).filter(x => x && !top.includes(x));
    return '<p class="nx-back"><button type="button" class="nx-tool" data-back data-key="back">← the layers</button></p>'
      + `<header class="nx-ohead"><h2>${esc(say(l.name))}</h2> ${issue && l.state !== 'absent' ? `<span class="nx-ostate" data-state="${esc(issue.state)}">${esc(STATE[issue.state] || issue.state)}</span> ` : ''}${at ? `<span class="nx-otime"${NX.recent(l) ? ' data-now' : ''}>${esc(at)}</span>` : ''}</header>`
      + (l.state === 'absent' ? `<p>${esc(say(l.reason))}</p>` : '') + event + packAsks(l.pack)
      + (issue && !event && l.state !== 'absent' && issue.reason_text ? `<p class="nx-small">${esc(say(issue.reason_text))}</p>` : '')
      + lines.map(x => `<p>${esc(x)}</p>`).join('') + (issue && read(issue) ? face(l, issue) : '') + (issue ? outs(issue.readouts) : '')
      + (!issue && l.figure ? outs([{ ...l.figure, label: NX.labelOf(l) || l.name, provenance: l.figure.model ? 'model' : 'live' }]) : '')
      + (credit.credit || credit.name ? `<p class="nx-small">${esc([credit.credit, credit.name].filter(Boolean).join(', '))}</p>` : '');
  }

  /* ---- what packs show on Now, under the name each gives itself ---- */
  const called = id => ((names || []).find(p => p.id === id) || {}).name || id;
  function learnNames() {
    if (names || naming || NX.state.phase === 'recording') return;
    naming = true;
    NX.get('packs').then(list => { names = Array.isArray(list) ? list : []; packs(); }).catch(() => {}).finally(() => { naming = false; });
  }
  function packs() {
    const shown = (body().sections || []).filter(s => s.stage === 'observe'), held = new Set(layers().map(l => l.pack));
    const loose = NX.asks().map(x => String(x.alert.rule_id).split('/')[0]).filter(p => !held.has(p)), all = [...new Set([...shown.map(s => s.pack), ...loose])];
    if (all.length) learnNames();
    const back = keep($('nx-packs'));
    $('nx-packs').innerHTML = all.map(p => {
      const cards = shown.filter(s => s.pack === p), asks = held.has(p) ? '' : packAsks(p);
      return cards.length || asks ? `<section class="nx-pack"><h2>${esc(called(p))}</h2>${asks}<div class="nx-cards">${cards.map(s => `<article class="nx-card"><h3>${esc(say(s.title))}</h3>`
        + (outs(s.readouts) || '<p>No reading yet.</p>') + (s.note ? `<p class="nx-small">${esc(say(s.note))}</p>` : '') + '</article>').join('')}</div></section>` : '';
    }).join('');
    back();
  }

  /* ---- drawing: the reader keeps the key they are on, and the place in the words they are typing ---- */
  function keep(el) {
    const a = el.contains(document.activeElement) ? document.activeElement : null, key = a && a.dataset.key, place = a && a.name === 'words' ? a.selectionStart : null;
    return () => {
      const again = key && [...el.querySelectorAll('[data-key]')].find(x => x.dataset.key === key);
      if (!again) return;
      again.focus({ preventScroll: true });
      if (place != null) again.setSelectionRange(place, place);
    };
  }
  const focus = key => { for (const id of ['nx-open', 'nx-packs']) { const el = [...$(id).querySelectorAll('[data-key]')].find(x => x.dataset.key === key); if (el) return el.focus(); } };
  function draw() {
    if (!NX.data.layers) return;
    if (!layer()) { chosen = first(); lit = hour = null; }
    const top = lead().issue, l = layer(), health = NX.data.health || {}, as_of = NX.data.layers.as_of, line = top ? say(top.tagline || top.sentence) : '';
    $('nx-kick').textContent = ['Now', health.city, `${NX.day(as_of)}, ${time(as_of)}`].filter(Boolean).join(' · ');
    $('nx-head').textContent = (top && say(top.title || top.name)) || 'Now';
    $('nx-lead').textContent = line; $('nx-lead').hidden = !line;
    NXStack.draw($('nx-stack'), layers(), chosen, lit);
    const back = keep($('nx-open'));
    $('nx-open').hidden = !l;
    if (l) { $('nx-open').dataset.colour = l.colour; $('nx-open').innerHTML = opened(l); }
    back(); packs();
  }

  /* ---- presses ---- */
  function press(ev) {
    const hit = ev.target.closest('[data-dial], [data-hour], [data-answer], [data-choice], [data-back]'), d = hit && hit.dataset;
    if (!d) return;
    if ('dial' in d) { lit = lit === d.dial ? null : d.dial; draw(); }
    else if ('hour' in d) readHour(Number(d.hour));
    else if ('answer' in d) answer({ key: 'event-' + d.event, body: { event_id: Number(d.event), stage: STAGE[d.answer], note: '' }, done: who => { taken[d.event] = { stage: STAGE[d.answer], actor: who, after: stood(d.event) }; } });
    else if ('choice' in d) choose(Number(d.alert), d.choice, '');
    else {
      $('nx-stack').scrollIntoView();
      const key = $('nx-stack').querySelector('[aria-pressed="true"]');
      if (key) key.focus({ preventScroll: true });
    }
  }
  function submit(ev) {
    ev.preventDefault();
    const words = ev.target.elements.words.value.trim(), kind = ev.target.dataset.form;
    if (!words) return;
    if (kind === 'note' && noting) return choose(noting.alert_id, noting.choice, words);
    if (!asked) return;
    try { localStorage.setItem(NAME, words); } catch (e) { fault = { key: asked.key, words: 'This browser keeps no name, so it cannot answer.' }; asked = null; return draw(); }
    const it = asked; asked = null; typed = ''; answer(it);
  }
  function input(ev) {
    if (ev.target.name === 'words') typed = ev.target.value;
    else if (ev.target.id === 'nx-hour') readHour(Number(ev.target.value));
  }
  for (const id of ['nx-open', 'nx-packs']) {
    $(id).addEventListener('click', press); $(id).addEventListener('submit', submit); $(id).addEventListener('input', input);
  }
  NX.on('data', draw);
  NX.on('layer', key => {
    if (key !== chosen) { chosen = key; lit = null; asked = null; fault = null; }
    draw();
    if (matchMedia(NARROW).matches) { $('nx-open').scrollIntoView(); $('nx-open').focus({ preventScroll: true }); }
  });
  return { draw };
})();
