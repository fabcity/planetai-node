/* The notes on the Map tab: a point, a line or an area drawn on the map, the words and the name that go with it, and
   the list of them. What the node keeps and what stays in it are the node's to say; this file sends a drawing only when
   somebody presses "keep the note" and never works out a length or an area. It also asks the node to bring the public
   map in again, holds the door to its editor, and saves the files the node makes. */
(() => {
  if (!NX.map) return;
  const { esc, num, say } = NX, the = NX.map;
  const LEAST = { point: 1, line: 2, area: 3 }, TOOL = { marker: 'point', note: 'point', line: 'line', area: 'area' };
  const WORD = { point: 'a point', line: 'a line', area: 'an area' };
  const WAIT = 8000, NEAR = 14, STEP = 2;

  let hand = null, past = [], ahead = [];       /* the drawing in hand, and the corners it had before */
  const away = new Map();                       /* the notes taken away and not yet sent: id -> its `seen` and its own timer */
  let told = '', failed = '', clash = null, pictures = null, saving = false;

  const who = () => { try { return localStorage.getItem('planetai_actor') || ''; } catch (e) { return ''; } };
  const keepWho = v => { try { localStorage.setItem('planetai_actor', v); } catch (e) { /* a private window keeps nothing */ } };
  const mine = m => { const x = the.got.maps.find(k => k.id === m.map_id); return !x || (!x.agent && !x.from_node); };
  const found = id => the.got.marks.find(m => String(m.id) === String(id));
  const key = (act, v, words, more = '') => `<button type="button" class="nx-tool${more}" data-do="${act}"${v === '' ? '' : ` data-v="${esc(v)}"`}>${words}</button>`;

  /* ---- what is sent ---- */
  async function send(method, path, body, raw) {
    const opt = { method, headers: { ...NX.auth() }, cache: 'no-store' };
    if (body && !raw) { opt.headers['content-type'] = 'application/json'; opt.body = JSON.stringify(body); }
    else if (body) opt.body = body;
    let r;
    try { r = await fetch('/' + path, opt); } catch (e) { return { lost: true }; }
    const said = await r.json().catch(() => null);
    if (r.ok ? said === null : r.status === 502 || r.status === 504) return { lost: true };   /* cut short, or a door in front of the node gave up */
    return { ok: r.ok, status: r.status, body: said, why: said && (said.detail || said.error) };
  }
  const refused = r => (r.lost ? 'The node did not answer.'
    : r.status === 401 || r.status === 403 ? 'The node did not take it. Press unlock and try again.'
      : `The node did not take it. ${typeof r.why === 'string' ? r.why : ''}`.trim());

  /* ---- the drawing in hand ---- */
  const copy = pts => pts.map(p => [...p]);
  const corners = m => {
    const c = m.geometry.coordinates;
    return m.geometry.type === 'Point' ? [c] : m.geometry.type === 'LineString' ? c : c[0].slice(0, -1);
  };
  const shape = h => (h.kind === 'point' ? { type: 'Point', coordinates: h.pts[0] }
    : h.kind === 'line' ? { type: 'LineString', coordinates: h.pts } : { type: 'Polygon', coordinates: [[...h.pts, h.pts[0]]] });
  function drop() { hand = null; past = []; ahead = []; failed = ''; clash = null; }
  function begin(kind) { drop(); told = ''; hand = { kind, pts: [], done: false, held: null, words: '', who: who(), image: null, file: null, id: null, seen: '', unsure: null }; }
  function moved(pts) { past.push(copy(hand.pts)); ahead = []; hand.pts = pts; }
  function step(from, to) {
    if (!hand || !from.length) return;
    to.push(copy(hand.pts)); hand.pts = from.pop(); hand.held = null;
    if (hand.done && hand.pts.length < LEAST[hand.kind]) { hand.done = false; the.take(hand.kind); }
  }
  function finish() {
    if (!hand || hand.pts.length < LEAST[hand.kind]) return;
    hand.done = true; hand.held = null; the.show('notes'); picturesAsked();
  }
  const apart = (a, b) => { const p = the.pixel(a), q = the.pixel(b); return Math.hypot(p.x - q.x, p.y - q.y); };
  const cornerAt = at => { const i = hand.pts.findIndex(p => apart(p, at) <= NEAR); return i < 0 ? null : i; };
  function press(at) {
    const kind = the.tool();
    if (hand && (hand.done || hand.held !== null)) {       /* a press picks a corner, and the next one moves it */
      if (kind !== hand.kind) return !!LEAST[kind];        /* the other tools work, and a second drawing waits for this one */
      const near = cornerAt(at);
      if (near !== null) hand.held = near === hand.held ? null : near;
      else if (hand.held !== null) { moved(hand.pts.map((p, i) => (i === hand.held ? at : p))); hand.held = null; }
      return true;
    }
    if (!LEAST[kind]) return false;
    if (!hand || hand.kind !== kind) begin(kind);
    const n = hand.pts.length;
    if (kind === 'area' && n >= 3 && apart(hand.pts[0], at) <= NEAR) finish();
    else if (kind !== 'point' && n >= LEAST[kind] && apart(hand.pts[n - 1], at) <= NEAR / 2) finish();
    else { moved([...hand.pts, at]); if (kind === 'point') finish(); }
    return true;
  }
  function pick() {
    if (!hand.pts.length) return;
    const next = hand.held === null ? 0 : (hand.held + 1) % hand.pts.length;
    if (the.tool() !== hand.kind) the.take(hand.kind);
    hand.held = next;
  }
  function between() {
    if (hand.pts.length < 2) return;
    const i = hand.held, end = i === hand.pts.length - 1 && hand.kind === 'line';
    const other = hand.pts[end ? i - 1 : (i + 1) % hand.pts.length], at = end ? i : i + 1;
    const mid = [(hand.pts[i][0] + other[0]) / 2, (hand.pts[i][1] + other[1]) / 2];
    moved([...hand.pts.slice(0, at), mid, ...hand.pts.slice(at)]);
    hand.held = at;
  }
  function without() {
    if (hand.pts.length <= LEAST[hand.kind]) { failed = `${WORD[hand.kind]} needs ${LEAST[hand.kind]} corners.`.replace(/^a/, 'A'); return; }
    moved(hand.pts.filter((p, i) => i !== hand.held));
    hand.held = null;
  }
  function nudge(dx, dy) {
    const p = the.pixel(hand.pts[hand.held]), to = the.lonlat([p.x + dx, p.y + dy]);
    moved(hand.pts.map((x, i) => (i === hand.held ? to : x)));
  }
  function typed(ev) {
    const k = ev.key, chord = ev.metaKey || ev.ctrlKey;
    if (!hand) {
      const to = { p: 'point', l: 'line', a: 'area' }[k];
      if (!to || chord || ev.altKey) return false;
      the.take(to); return true;
    }
    if (chord && String(k).toLowerCase() === 'z') { if (ev.shiftKey) step(ahead, past); else step(past, ahead); return true; }
    if (chord || ev.altKey) return false;
    if (k === '.' && hand.pts.length) { pick(); return true; }
    if (k === '+' && hand.held !== null && hand.kind !== 'point') { between(); return true; }
    const move = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[k];
    if (move && hand.held !== null) { const by = ev.shiftKey ? STEP * 5 : STEP; nudge(move[0] * by, move[1] * by); return true; }
    if (k === 'Backspace') {
      if (hand.held !== null) without(); else if (!hand.done) step(past, ahead);
      return true;
    }
    if (k === 'Enter' && !/^(BUTTON|A)$/.test((ev.target || {}).tagName || '')) {
      if (hand.held !== null) { hand.held = null; return true; }
      if (hand.done) return false;
      const at = the.centre(), n = hand.pts.length;
      if (n >= LEAST[hand.kind] && apart(hand.pts[n - 1], at) <= NEAR / 2) finish(); else press(at);
      return true;
    }
    return false;
  }
  function escape(writing) {
    if (clash) { clash = null; return true; }
    if (writing) return false;                             /* words being written are not dropped */
    if (!hand || (hand.done && ![hand.kind, 'read'].includes(the.tool()))) return false;     /* the other tool is put down first */
    if (hand.held !== null) hand.held = null; else drop();
    return true;
  }
  const handDrawn = () => {
    if (!hand || !hand.pts.length) return [];
    const whole = hand.kind === 'area' && hand.pts.length >= 3 ? shape(hand) : hand.kind !== 'point' && hand.pts.length >= 2 ? { type: 'LineString', coordinates: hand.pts } : null;
    return [...(whole ? [{ type: 'Feature', properties: {}, geometry: whole }] : []),
      ...hand.pts.map((p, i) => ({ type: 'Feature', properties: { held: i === hand.held }, geometry: { type: 'Point', coordinates: p } }))];
  };

  /* ---- keeping ---- */
  async function mapToDrawOn(actor) {
    const own = the.got.maps.filter(m => !m.agent && !m.from_node);
    let chosen = '';
    try { chosen = localStorage.getItem('planetai_place_map') || ''; } catch (e) { /* a private window keeps nothing */ }
    const held = own.find(m => String(m.id) === chosen) || own.find(m => !m.pack);
    if (held) return { id: held.id };
    const made = await send('POST', 'place/maps', { name: 'Notes', actor });
    return made.ok ? { id: made.body.map.id } : { no: made };
  }
  const lost = r => { failed = `${refused(r)} Your words are still here and are not saved.`; };
  const unknown = r => { failed = `${refused(r)} The note may or may not be kept, and your words are still here. Press keep again: the page looks for the note in the node before it sends it.`; };

  /* what one try sends, and whether two of them say the same */
  const asOf = h => ({ pts: copy(h.pts), words: h.words.trim(), who: h.who.trim(), image: h.image, file: h.file });
  const alike = (a, b) => a.words === b.words && a.who === b.who && a.image === b.image && a.file === b.file && JSON.stringify(a.pts) === JSON.stringify(b.pts);
  const once = pts => pts.filter((p, i) => !i || p[0] !== pts[i - 1][0] || p[1] !== pts[i - 1][1]);   /* the node drops a corner said twice */
  const onGround = (a, b) => { const p = once(a), q = once(b); return p.length === q.length && p.every((c, i) => Math.abs(c[0] - q[i][0]) < 1e-6 && Math.abs(c[1] - q[i][1]) < 1e-6); };
  const holds = (m, t) => (m.note || '').trim() === t.words.slice(0, 500).trim() && (m.capture_id || null) === t.image && onGround(corners(m), t.pts);

  /* The last try had no answer. Read what the node holds now, and if it took that try, go on from its note. */
  async function settle(mine) {
    const old = the.since('the notes');
    const maps = await send('GET', 'place/maps');
    if (!maps.ok) return maps;
    const each = await Promise.all(maps.body.maps.map(m => send('GET', `place/maps/${encodeURIComponent(m.id)}/marks`)));
    const bad = each.find(r => !r.ok);
    if (bad) return bad;
    if (old()) return { ok: false, status: 401 };          /* the key was refused meanwhile, and what it gave stays away */
    const all = each.flatMap(r => r.body.marks);
    the.hold({ maps: maps.body.maps, marks: all, from: maps.body.maps });
    const t = mine.unsure;
    const took = all.find(m => (t.id === null ? (!t.on || m.map_id === t.on) && !t.known.has(m.id) && TOOL[m.kind] === mine.kind && (m.drawn_by || '') === t.as.who : m.id === t.id && m.updated_at !== t.seen) && holds(m, t.as));
    mine.unsure = null;
    if (took) { mine.id = took.id; mine.map = took.map_id; mine.seen = took.updated_at; }
    return { ok: true, took, all: !!took && alike(t.as, asOf(mine)) };
  }
  async function keep(seen) {
    if (!hand || saving) return;
    failed = '';
    if (!hand.words.trim() || !hand.who.trim()) { failed = 'A note needs its words and the name of who wrote it.'; return draw(); }
    keepWho(hand.who.trim());
    saving = true; draw();
    try { await kept(hand, seen); } finally { saving = false; }
    draw();
  }
  /* The person can drop this drawing and begin another before the node answers, so the answer is only for `mine`:
     dropped before it is sent, it is not sent. */
  async function kept(mine, seen) {
    if (mine.unsure) {
      const r = await settle(mine);
      if (hand !== mine) return;
      if (!r.ok) return unknown(r);
      if (r.all) return keptAs(mine, mine.id);
      if (r.took) seen = '';
    }
    while (mine.file) {                                    /* another photo can be chosen while one is on its way */
      const no = await uploaded(mine);
      if (hand !== mine) return;
      if (no) { failed = no.lost ? 'The node did not answer. The photo may already be in the node, and the note was not sent. Press keep again to send both.' : `The photo is not saved, and the note was not sent. ${refused(no)}`; return; }
    }
    const as = asOf(mine), body = { geometry: shape(mine), actor: as.who };
    const on = mine.id === null ? await mapToDrawOn(as.who) : { id: mine.map };
    if (hand !== mine) return;
    if (!on.no) await the.turnOn(on.id);                   /* a note is seen on the map once it is kept */
    if (hand !== mine) return;
    const sent = { as, id: mine.id, on: on.id, seen: seen || mine.seen, known: new Set(the.got.marks.map(m => m.id)) };   /* what the page knew before it sent this */
    const doubt = r => { mine.unsure = sent; unknown(r); };
    let r;
    if (mine.id === null) {
      if (on.no) return on.no.lost ? doubt(on.no) : lost(on.no);
      r = await send('POST', `place/maps/${encodeURIComponent(on.id)}/marks`, { type: 'Feature', ...body,
        properties: { kind: mine.kind === 'point' ? 'note' : mine.kind, note: as.words, ...(as.image ? { image: as.image } : {}) } });
    } else {
      r = await send('PATCH', `place/marks/${encodeURIComponent(mine.id)}`, { ...body, note: as.words, image: as.image, seen: sent.seen });
    }
    if (!r.ok) {
      if (hand !== mine) return;
      if (r.lost) doubt(r); else if (r.status === 409 && r.why && r.why.mark) clash = { say: r.why.say, theirs: r.why.mark }; else lost(r);
      return;
    }
    const m = r.body.mark;
    if (hand === mine && !alike(as, asOf(mine))) {         /* written on while the node was answering: the rest is a change to that note */
      Object.assign(mine, { id: m.id, map: m.map_id, seen: m.updated_at });
      told = `Note ${m.id} is kept. What you changed since is still in hand.`;
      return the.reload();
    }
    return keptAs(mine, m.id);
  }
  function keptAs(mine, id) {
    if (hand === mine) { drop(); the.take('read'); the.show('notes'); }
    told = `Note ${id} is kept.`;
    return the.reload();
  }
  function change(id) {
    const m = found(id);
    if (!m) return;
    drop(); told = '';
    const kind = TOOL[m.kind];
    the.take(kind);
    hand = { kind, pts: copy(corners(m)), done: true, held: null, words: m.note || '', who: who() || m.drawn_by || '', image: m.capture_id || null, file: null, id: m.id, map: m.map_id, seen: m.updated_at, unsure: null };
    the.show('notes'); picturesAsked();
  }

  /* ---- taking one away: hidden at once, and the node hears of each one when its own "Undo" has gone ---- */
  function remove(id) {
    const m = found(id);
    if (!m || away.has(m.id)) return;
    if (hand && hand.id === m.id) drop();
    away.set(m.id, { seen: m.updated_at, timer: setTimeout(() => sendAway(m.id), WAIT) });
    told = '';
  }
  function sendAway(id, leaving) {
    const { seen, timer } = away.get(id);
    away.delete(id); clearTimeout(timer);
    const path = `place/marks/${encodeURIComponent(id)}?actor=${encodeURIComponent(who())}&seen=${encodeURIComponent(seen)}`;
    the.got.marks = the.got.marks.filter(m => m.id !== id);
    if (leaving) { fetch('/' + path, { method: 'DELETE', headers: { ...NX.auth() }, keepalive: true }).catch(() => {}); return; }
    draw();
    send('DELETE', path).then(r => {
      if (r.ok || r.status === 404) return;
      told = r.lost ? `The node did not answer, so note ${id} may or may not be there. The list is read again.`
        : `Note ${id} is still here. ${r.status === 409 && r.why && r.why.mark ? say(r.why.say) : refused(r)}`;
      the.reload();
    });
  }
  const leave = () => { for (const id of [...away.keys()]) sendAway(id, true); };
  function undoRemove(v) {
    const id = [...away.keys()].reverse().find(k => v === undefined || String(k) === String(v));
    if (id === undefined) return;
    clearTimeout(away.get(id).timer);
    away.delete(id);
    told = `Note ${id} is back.`;
  }

  /* ---- pictures ---- */
  async function picturesAsked() {
    if (pictures !== null) return;
    pictures = [];
    try { pictures = await NX.get('captures?limit=200'); } catch (e) { pictures = false; }   /* a node with no pictures has no choice to give */
    draw();
  }
  /* A photo from this device goes to the node just before its note does, and once. What went wrong, or nothing. */
  async function uploaded(mine) {
    const file = mine.file, sent = new FormData();
    sent.append('photo', file); sent.append('kind', 'phone'); sent.append('actor', mine.who.trim());
    const r = await send('POST', 'captures', sent, true);
    if (!r.ok) return r;
    const { id } = r.body.capture;
    if (mine.file === file) Object.assign(mine, { image: id, file: null });
    pictures = [{ id }, ...(pictures || []).filter(p => p.id !== id)];
    return null;
  }

  /* ---- what is printed ---- */
  const measure = m => (m.length_m ? `${num(Math.round(m.length_m))} m` : m.area_m2 ? `${num(Math.round(m.area_m2))} m²` : '');
  function row(m) {
    const can = mine(m), n = esc(String(m.id));
    const stays = m.on_house ? '<p class="nx-small">This note stays in the node: it touches the cell the house stands in.</p>' : '';
    const from = can ? '' : `<p class="nx-small">${(the.got.maps.find(k => k.id === m.map_id) || {}).agent ? 'Drawn by an agent.' : 'It came from another node.'} It can be read here and not changed.</p>`;
    return `<li><p class="nx-kick">${n} · ${WORD[TOOL[m.kind]]}${measure(m) ? ` · ${measure(m)}` : ''}</p>`
      + `<p class="nx-notes-words">${esc(m.note || m.label || 'no words')}</p>`
      + `<p class="nx-small">${esc(m.drawn_by || '')}${m.created_at ? ` · ${esc(NX.day(m.created_at))}` : ''}${m.capture_id ? ' · has a photo' : ''}</p>${stays}${from}`
      + (can ? `<div class="nx-notes-keys">${key('change', n, `change<span class="nx-map-hid"> note ${n}</span>`)}${key('remove', n, `remove<span class="nx-map-hid"> note ${n}</span>`)}</div>` : '')
      + '</li>';
  }
  function photoChoice() {
    if (pictures === false) return '';
    const now = hand.image !== null && !(pictures || []).some(p => p.id === hand.image) ? [{ id: hand.image }] : [];   /* older than the list */
    const list = [...now, ...(pictures || [])].map(p => `<option value="${esc(String(p.id))}"${!hand.file && hand.image === p.id ? ' selected' : ''}>photo ${esc(String(p.id))}${p.note ? ` · ${esc(p.note.slice(0, 40))}` : ''}</option>`);
    return `<label for="nx-notes-photo">a photo, if there is one</label><select id="nx-notes-photo"><option value="">no photo</option>${hand.file ? `<option value="file" selected>${esc(hand.file.name)}, from this device</option>` : ''}${list.join('')}</select>`
      + '<label for="nx-notes-file">or one from this device</label><input type="file" id="nx-notes-file" accept="image/*">';
  }
  function form() {
    const title = hand.id === null ? `${WORD[hand.kind]} in hand` : `Note ${hand.id}, being changed`;
    const count = hand.kind === 'point' ? '' : ` · ${num(hand.pts.length)} corners`;
    let picked = '';
    if (hand.held !== null) {
      picked = `<p class="nx-small">Corner ${num(hand.held + 1)} is picked. Press the map where it goes, or move it with the arrow keys.</p>`
        + `<div class="nx-notes-keys">${hand.pts.length < 2 ? '' : key('between', '', 'add a corner after it') + key('without', '', 'take the corner away')}${key('corner', '', 'next corner')}${key('letgo', '', 'done with this corner')}</div>`;
    } else if (hand.done) {
      picked = `${the.tool() === hand.kind ? '<p class="nx-small">Press a corner on the map to move it.</p>' : ''}<div class="nx-notes-keys">${key('corner', '', 'pick a corner')}</div>`;
    }
    const body = hand.done
      ? `<label for="nx-notes-words">the note</label><textarea id="nx-notes-words" maxlength="500" rows="3" placeholder="what is here">${esc(hand.words)}</textarea>`
        + `<label for="nx-notes-who">who wrote it</label><input id="nx-notes-who" maxlength="80" placeholder="your name" value="${esc(hand.who)}">${photoChoice()}`
      : `<p class="nx-small">Press the map for each corner${hand.kind === 'area' ? ', or the first corner again to close it' : ''}. Enter finishes, Escape drops it.</p>`;
    const keys = saving ? '<p class="nx-small" role="status">keeping the note…</p>' : hand.done ? key('keep', '', 'keep the note', ' nx-go') : key('finish', '', 'finish', ' nx-go') + key('back', '', 'undo the last corner');
    const both = clash ? `<div class="nx-notes-clash" role="alert"><p>${esc(say(clash.say))}</p>`
      + `<p class="nx-kick">kept in the node now</p><p>${esc(clash.theirs.note || 'no words')}</p>`
      + `<p class="nx-kick">yours</p><p>${esc(hand.words)}</p>`
      + (JSON.stringify(corners(clash.theirs)) === JSON.stringify(hand.pts) ? '' : '<p class="nx-small">The corners differ too.</p>')
      + `<p class="nx-small">Which one do you keep?</p><div class="nx-notes-keys">${key('mine', '', 'keep yours', ' nx-go')}${key('theirs', '', 'keep the one in the node')}</div></div>` : '';
    return `<section class="nx-notes-form" aria-label="${esc(title)}"><h3>${esc(title)}${count}</h3>${picked}${body}`
      + (failed ? `<p class="nx-small" role="alert">${esc(failed)}</p>` : '') + both
      + (clash ? '' : `<div class="nx-notes-keys">${keys}${key('drop', '', 'drop it')}</div>`) + '</section>';
  }
  const EMPTY = 'No note yet. Under the map, press point, line or area, then press the map: once for a point, once for each corner of a line or an area. Write what is there and who you are, and keep it.';
  const undoing = id => `Note ${esc(String(id))} is away. ${key('undoremove', String(id), `Undo<span class="nx-map-hid"> note ${esc(String(id))}</span>`)}`;
  function notes() {
    const list = the.got.marks.filter(m => !away.has(m.id)), off = the.got.maps.filter(m => m.marks && !the.isOn(m));
    const shut = off.length ? `<p class="nx-small">Turned off: ${off.map(m => esc(m.name || `map ${m.id}`)).join(', ')}. Turn a map on in "layers" to read its notes.</p>` : '';
    return (hand ? form() : '') + (told ? `<p class="nx-small" role="status">${esc(told)}</p>` : '') + [...away.keys()].map(id => `<p class="nx-small">${undoing(id)}</p>`).join('')
      + (list.length ? `<ol class="nx-notes-list">${list.map(row).join('')}</ol>` : shut ? '' : `<p class="nx-small">${EMPTY}</p>`) + shut;
  }
  function said() {
    if (away.size) return undoing([...away.keys()].pop());     /* the last one here, and every one in the list */
    const t = the.tool();
    if (!hand) {
      return t === 'point' ? 'Press the map once, where the note goes. Enter puts it in the middle.'
        : t === 'line' || t === 'area' ? `Press the map for each corner of the ${t}. Enter adds the middle of the map.` : '';
    }
    if (hand.held !== null) return `Corner ${num(hand.held + 1)} is picked. Press where it goes.`;
    if (hand.done && LEAST[t] && t !== hand.kind) return 'Keep the drawing in hand or drop it, then draw the next one.';
    if (hand.done) return 'Write the note and keep it. Nothing is saved yet.';
    return `Corners so far: ${num(hand.pts.length)}. Press the next one, or finish.`;
  }
  function tools(tool) {
    const off = list => (hand && list.length ? '' : ' aria-disabled="true"');
    const again = (act, list, sign, words) => `<button type="button" class="nx-tool" data-do="${act}"${off(list)}><span aria-hidden="true">${sign}</span><span>${words}</span></button>`;
    return tool('point', '●', 'point') + tool('line', '╱', 'line') + tool('area', '▱', 'area') + again('back', past, '↶', 'undo') + again('again', ahead, '↷', 'redo');
  }

  /* ---- the public map brought in again, and the door to add what it is missing ---- */
  const EDITOR = /^https:\/\/www\.openstreetmap\.org\/edit(#|$)/, AGAIN = 3000;
  let asked = false, door = undefined, state = '';
  const count = (n, one) => `${num(n)} ${n === 1 ? one : `${one}s`}`;
  const whyNot = r => (r.why && r.why.say ? say(r.why.say) : refused(r));
  const ASKING = 'Asking the node.';
  const tell = words => { state = words; the.draw(); };
  async function missing() {
    asked = !asked;
    door = undefined;
    the.draw();
    if (!asked) return;
    const r = await send('GET', 'place/redraw');
    door = r.ok && EDITOR.test((r.body || {}).editor || '') ? r.body.editor : '';
    if (!r.ok) state = whyNot(r);
    the.draw();
  }
  const watch = () => setTimeout(async () => {
    const r = await send('GET', 'place/redraw');
    if (!r.ok) return tell(`${whyNot(r)} Press Redraw later to see how it went.`);
    if (r.body.state === 'running') return watch();
    ended(r.body);
  }, AGAIN);
  async function ended(v) {
    const c = v.changed, some = !!c && Object.values(c).some(n => n > 0);
    if (v.state === 'done') {
      tell(!c ? 'Drawn again.' : some ? `Drawn again. Changed: ${Object.entries(c).map(([what, n]) => count(n, what.replace(/s$/, ''))).join(', ')}.`
        : 'Drawn again. Nothing on the public map had changed.');
    } else if (v.state === 'failed') {
      tell(`${say(v.why) || 'The map could not be brought in.'} ${some ? 'What did come in is drawn.' : 'The old map is still here.'}`);
    } else return tell('The node restarted before it said how it went. Press Redraw to try again.');
    await the.reload();
  }
  async function redrawAsked() {
    tell(ASKING);
    const r = await send('POST', 'place/redraw');
    if (r.ok) { tell('The map is being brought in. It can take a few minutes, and the old one stays until it is done.'); return watch(); }
    if (r.status === 429 && r.why) return tell(`${say(r.why.say)} Try again at ${NX.time(r.why.again_at)}.`);
    tell(whyNot(r));
    if (r.status === 409) {                      /* somebody else's run is on: say how that one ends */
      const now = await send('GET', 'place/redraw');
      if (now.ok && now.body.state === 'running') watch();
    }
  }
  function head() {
    let line = '';
    if (asked) {
      line = '<div class="nx-notes-missing"><p>This change is public, and you make it in your own name, on OpenStreetMap.</p>'
        + (door === undefined ? '<p class="nx-small"><nx-pile data-v="key"></nx-pile>Asking the node.</p>'
          : door ? `<a class="nx-tool" target="_blank" rel="noreferrer noopener" href="${esc(door)}">I have read this, open the editor</a>`
            : '<p class="nx-small">The node cannot say where its cell is, so there is no editor to open.</p>') + '</div>';
    }
    return key('redraw', '', 'Redraw') + `<button type="button" class="nx-tool" data-do="missing" aria-expanded="${asked}">Add what the map is missing</button>`
      + line + (state ? `<p class="nx-small nx-notes-state" role="status">${state === ASKING ? '<nx-pile data-v="key"></nx-pile>' : ''}${esc(state)}</p>` : '');
  }

  /* ---- files: the node's own cells and the notes, and nothing that holds a coordinate ---- */
  let filed = '';
  async function save(path) {
    const csv = /maps\/(\d+)\/notes\.csv$/.exec(path), name = csv ? `notes-${csv[1]}.csv` : path.split('/').pop();
    filed = '';
    let r, held;
    try {
      r = await fetch('/' + path + (csv && who() ? `?actor=${encodeURIComponent(who())}` : ''), { headers: { ...NX.auth() }, cache: 'no-store' });
      if (r.ok) held = await r.blob();
    } catch (e) { filed = refused({ lost: true }); return the.draw(); }
    if (!r.ok) {
      const said = await r.json().catch(() => null), why = said && said.detail;
      filed = r.status === 401 || r.status === 403 ? refused(r) : typeof why === 'string' ? why : 'The node did not make this file.';
      return the.draw();
    }
    const url = URL.createObjectURL(held);
    Object.assign(document.createElement('a'), { href: url, download: name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    filed = `${name} is saved on this device.`;
    the.draw();
  }
  function files() {
    const file = (path, words, about) => `<li>${key('save', path, words)}<p class="nx-small">${about}</p></li>`;
    const csv = the.got.maps.map(m => file(`place/maps/${encodeURIComponent(m.id)}/notes.csv`, `the notes of ${esc(m.name || `map ${m.id}`)} (CSV)`,
      'One row for each note: its number, day, kind, words, metres east and north of the middle of the node’s cell, and its length or area.'));
    return '<p class="nx-small">A drawing or a picture carries the cells the node holds and nothing past them.</p><ul class="nx-notes-files">'
      + file('frame/cell.svg', 'the cell as a drawing (SVG)', 'Buildings, green, roads, water and ground lines. The notes are not in it.')
      + file('frame/cell.png', 'the cell as a picture (PNG)', 'The satellite picture of the same ground.') + csv.join('')
      + '<li><button type="button" class="nx-tool" aria-disabled="true">GeoJSON, KML or GPX</button><p class="nx-small">Off here: it would carry where the house is.</p></li></ul>'
      + (the.got.marks.some(m => m.on_house) ? '<p class="nx-small">A note on the house is in the CSV with its words, and its place is left blank.</p>' : '')
      + (filed ? `<p class="nx-small" role="status">${esc(filed)}</p>` : '');
  }

  const draw = () => { the.redraw(); the.draw(); };
  const later = f => v => { f(v); if (the.ready()) the.redraw(); };   /* the map draws its keys again after this */
  the.add({
    panes: { notes, files }, head,
    unsaved: () => (hand ? { notes } : {}),
    tools, said, press, escape, typed, hand: handDrawn,
    hidden: () => [...away.keys(), ...(hand && hand.id !== null ? [hand.id] : [])],
    tool: v => { if (!hand || v === hand.kind) return; if (hand.done) hand.held = null; else drop(); },
    input: el => {
      if (!hand) return;
      if (el.id === 'nx-notes-words') hand.words = el.value;
      if (el.id === 'nx-notes-who') hand.who = el.value;
    },
    changed: el => {
      if (!hand) return;
      if (el.id === 'nx-notes-photo') { if (el.value !== 'file') Object.assign(hand, { image: el.value ? Number(el.value) : null, file: null }); }
      else if (el.id === 'nx-notes-file' && el.files && el.files[0]) hand.file = el.files[0];
      else return;
      draw();
    },
    does: {
      finish: later(finish), drop: later(drop), back: later(() => step(past, ahead)), again: later(() => step(ahead, past)),
      corner: later(pick),
      between: later(between), without: later(without), letgo: later(() => { hand.held = null; }),
      keep: () => { keep(); }, mine: () => { const s = clash.theirs.updated_at; clash = null; keep(s); },
      theirs: () => { drop(); the.take('read'); told = 'Yours was dropped.'; the.reload(); },
      change: later(change), remove: later(remove), undoremove: later(undoRemove),
      redraw: () => { redrawAsked(); }, missing: () => { missing(); }, save: v => { save(v); },
    },
  });
  addEventListener('pagehide', leave);
  addEventListener('hashchange', () => { if (!location.hash.startsWith('#map')) leave(); });
})();
