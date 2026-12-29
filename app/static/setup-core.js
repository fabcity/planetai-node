/* Set up, a page of its own (setup.html). This file is what doors-setup.js needs around it: the node's facts, the bar,
   the foot and the first draw. The helpers between "copied from" and "end of copy" are the same text as in the file
   named there, and tests/test_setup_page.py fails when the two part. */
'use strict';
const VIEWS = {};   /* doors-setup.js puts VIEWS.setup here */
const D = {};       /* what the helpers and Set up read about this node */
/* copied from doors-load.js */
const DOORS_TOKEN = () => { try { return localStorage.getItem('planetai_admin') || localStorage.getItem('planetai_act') || ''; } catch (e) { return ''; } };
const DOORS_AUTH = () => (DOORS_TOKEN() ? { authorization: 'Bearer ' + DOORS_TOKEN() } : {});
if (typeof window !== 'undefined') window.PAI_AUTH = DOORS_AUTH;
/* end of copy */
/* copied from doors-load.js */
const DOORS_LOCKED = /^\/?(health\/sources|aggregates|actions|alerts|geo\/(planet|measure|rings|grid)|things|learned(?!\/place)|captures|species|household|machine|storage|place\/geojson|place\/maps|place\/marks|place\/cells|place\/reading|area|predict|calibrate|warn)\b/;
const doorsFetch = (p, init = {}) => !DOORS_TOKEN() && DOORS_LOCKED.test(p) ? Promise.resolve(new Response('{}', { status: 403 }))
  : fetch(p, { ...init, headers: { ...DOORS_AUTH(), ...(init.headers || {}) } });
/* end of copy */
/* copied from doors-load.js */
const DOORS_TZF = {};
function doorsLocal(iso, tz) {
  const s = String(iso ?? '');
  if (!tz || !/(Z|[+-]\d\d:?\d\d)$/.test(s) || Number.isNaN(Date.parse(s))) return s.slice(0, 16);
  const f = DOORS_TZF[tz] ||= new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const p = Object.fromEntries(f.formatToParts(new Date(s)).map(x => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}
/* end of copy */
/* copied from doors-load.js */
const nodeKind = kind => ['community', 'district'].includes(String(kind ?? '').toLowerCase()) ? 'Community node' : 'Private node';
/* end of copy */
/* copied from doors-wallmap.js */
const HOUSELESS = [[/\bthis house's own heat line\b/gi, 'the heat line set here'], [/\bthis house's heat line\b/gi, 'the heat line set here'],
  [/\bsomebody in the house\b/gi, 'somebody here'], [/\bthis house has\b/gi, 'this node has'], [/\bin the house\b/gi, 'indoors'],
  [/\bthis house's\b/gi, "this place's"], [/\bthe house's\b/gi, "this place's"], [/\bthis house\b/gi, 'this place'], [/\bthe house\b/gi, 'this place'],
  [/\bthe household['’]s\b/gi, "the keeper's"], [/\bfrom the household\b/gi, 'from its keeper'], [/\bthis home\b/gi, 'this place']];
const houseless = s => HOUSELESS.reduce((t, [rx, to]) => t.replace(rx, m => /^[A-Z]/.test(m) ? to[0].toUpperCase() + to.slice(1) : to), String(s ?? ''));
/* end of copy */
/* copied from doors-wallmap.js */
const notHouse = kind => ['community', 'district'].includes(String(kind ?? '').toLowerCase());
/* end of copy */
/* copied from doors-core.js */
const $ = s => document.querySelector(s);
/* end of copy */
/* copied from doors-core.js */
/* a community or district node does not call itself a house (app/placewords.py): doors-wallmap.js's houseless and notHouse, read when a door draws */
const asHouse = s => notHouse(((typeof D !== 'undefined' && D && D.health) || {}).kind) ? houseless(s) : s;
/* end of copy */
/* copied from doors-core.js */
const PLACE_ATTRS = ['aria-label', 'title', 'placeholder'];
function placeWords(root) {
  const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let n = root; n; n = w.nextNode()) {
    if (n.nodeType === Node.TEXT_NODE) {
      if (!/house|this home/i.test(n.nodeValue) || (n.parentElement && n.parentElement.closest('script,style,textarea,[data-raw]'))) continue;
      const t = houseless(n.nodeValue); if (t !== n.nodeValue) n.nodeValue = t;   /* unchanged is never written: no loop */
    } else if (n.nodeType === Node.ELEMENT_NODE) {
      for (const a of PLACE_ATTRS) { const v = n.getAttribute(a); if (v && /house|this home/i.test(v)) { const t = houseless(v); if (t !== v) n.setAttribute(a, t); } }
    }
  }
}
let PLACEOBS = null;
function placeWatch(kind) {
  if (PLACEOBS || !notHouse(kind)) return;
  placeWords(document.body);
  PLACEOBS = new MutationObserver(ms => { for (const m of ms) { if (m.type === 'characterData') placeWords(m.target); else m.addedNodes.forEach(placeWords); } });
  PLACEOBS.observe(document.body, { subtree: true, childList: true, characterData: true });
}
/* the node's name at the top, its kind beside it, then where it is */
const whoHTML = (name, place, kind) => `${esc(name)}<span class="kind">${nodeKind(kind)}</span><small>${esc(place || '')}</small>`;
/* end of copy */
/* copied from doors-core.js */
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'], MO = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/* end of copy */
/* copied from doors-core.js */
const loc = iso => doorsLocal(iso, D && D.tz);
const dayOf = iso => loc(iso).slice(0, 10), hourOf = iso => +loc(iso).slice(11, 13), hhmm = iso => loc(iso).slice(11, 16), when = iso => iso ? loc(iso).replace('T', ' ') : '';
const dLabel = d => { const t = new Date(d + 'T12:00:00Z'); return `${WD[t.getUTCDay()]}, ${t.getUTCDate()} ${MO[t.getUTCMonth()]}`; };
const wdhm = iso => `${dLabel(dayOf(iso)).split(',')[0]} ${hhmm(iso)}`;
/* end of copy */
/* copied from doors-core.js */
function toast2(msg, bad) {
  let t = document.getElementById('stoast'); if (!t) { t = document.createElement('div'); t.id = 'stoast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
  t.textContent = msg; t.className = bad ? 'bad' : ''; t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => { t.hidden = true; }, 5200);
}
/* end of copy */
/* copied from doors-sheet.js */
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const longDay = iso => { const [y, m, d] = String(iso).slice(0, 10).split('-').map(Number); return `${d} ${MONTHS[m - 1]} ${y}`; };
/* end of copy */
/* copied from doors-place.js */
const notAHouse = () => typeof notHouse === 'function' && notHouse((D.health || {}).kind);
/* end of copy */
/* copied from doors-place.js */
let PWHO = false, PPDF = null;
/* end of copy */
/* copied from doors-place.js */
function printedPdf() {
  if (!notAHouse()) return Promise.resolve(null);
  return (PPDF ||= fetch('/place/report.pdf', { method: 'HEAD', headers: DOORS_AUTH() })
    .then(r => {
      const t = r.ok && Date.parse(r.headers.get('last-modified') || '');
      /* the date in the filename is printed_at's, in node time; Last-Modified is GMT and reads a day early at 06:00 in Bali */
      const m = /-(\d{4}-\d{2}-\d{2})\.pdf/.exec(r.headers.get('content-disposition') || '');
      return t ? { href: '/place/report.pdf', day: longDay(m ? m[1] : new Date(t).toISOString()) } : null; })
    .catch(() => null));
}
/* end of copy */

let userTheme = (() => { try { const t = localStorage.getItem('planetai_theme'); if (t === 'light' || t === 'dark') return t; } catch (e) { /* no storage here */ }
  return 'dark'; })();   /* the same default as the other pages; the switch offers paper */
function register() {
  document.documentElement.dataset.theme = userTheme;
  document.querySelectorAll('.bar .reg button').forEach(b => {
    b.classList.toggle('on', b.dataset.r === userTheme);
    b.onclick = () => { userTheme = b.dataset.r; try { localStorage.setItem('planetai_theme', userTheme); } catch (e) { /* no storage here */ } register(); };
  });
}

function foot() {
  const h = D.health, docs = h.docs || 'https://planetai.fab.city/docs/', rel = h.release || {};
  $('#foot').innerHTML = `<div><b>This node</b><p>${!D.heard ? 'A node' : notHouse(h.kind) ? `A ${esc(h.kind)} node` : 'A home monitor'} for air, heat, sea and land, part of Fab City’s PLANETAI.</p><p>${esc(D.node.name)}${D.node.place ? ` · ${esc(D.node.place)}` : ''} · planetai-node ${esc(h.version || '')}</p>`
    + (rel.newer ? `<p>${esc(rel.latest)} is out: <code>planetai update</code> on the node.</p>` : '') + `</div>`
    + `<div><b>Read</b><a href="${esc(docs)}" target="_blank" rel="noopener">Documentation</a><a href="${esc(docs)}dashboard/" target="_blank" rel="noopener">These pages, explained</a>`
    + `<a href="${esc(h.llms || '/llms.txt')}">For agents: llms.txt</a></div>`
    + `<div><b>${asHouse('This house')}</b><a href="?layout=setup">Set up</a><a href="?layout=setup#screen">Unlock this screen</a><a href="export${D.as_of ? `?day=${esc(dayOf(D.as_of))}` : ''}">Today’s open data, CC BY 4.0</a></div>`
    + `<div><b>Fab City</b><a href="https://planetai.fab.city/" target="_blank" rel="noopener">PLANETAI</a><a href="https://fab.city/" target="_blank" rel="noopener">Fab City</a>`
    + `<a href="https://github.com/fabcity/planetai-node" target="_blank" rel="noopener">Source, Apache-2.0</a></div>`;
}

/* what the bar and the foot say, from the node: its name and kind, how fresh it is, whether a release is waiting */
async function boot() {
  const ask = (p, or) => doorsFetch('/' + p).then(r => (r.ok ? r.json() : or)).catch(() => or);
  const [heard, issues, sensors, settings] = await Promise.all([ask('health', null), ask('issues', {}), ask('sensors', []), ask('settings', {})]);
  const h = heard || {}, share = (settings.runtime || []).find(x => x.key === 'SHARE_LEVEL') || {};
  Object.assign(D, { heard: !!heard, health: h, node: { name: h.node || 'this node', place: h.city }, tz: h.tz, as_of: issues.as_of,
    share: share.value || share.default || null, sensors: Array.isArray(sensors) ? sensors : [] });
  $('#who').innerHTML = D.heard ? whoHTML(D.node.name, D.node.place, h.kind) : esc(D.node.name);
  placeWatch(h.kind);
  $('#asof').textContent = D.as_of ? `LIVE · as of ${hhmm(D.as_of)}${DOORS_TOKEN() ? '' : ' · view only'}` : '';
  const rel = h.release || {};
  $('#relnote').hidden = !rel.newer; $('#relnote').textContent = rel.newer ? `${rel.latest} is out` : '';
  foot();
  await VIEWS.setup();
}

register();
if (matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600) document.documentElement.dataset.phone = '1';   /* shows "Phone view" */
document.addEventListener('DOMContentLoaded', () => boot().then(() => window.addEventListener('hashchange', () => { VIEWS.setup(); window.scrollTo(0, 0); })));
