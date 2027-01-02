/* A browser small enough to run the new page's scripts in node: what they touch and nothing else. Read by
   tests/test_next_page.py, which puts its own fetch answers and its own steps after it. */
const vm = require('node:vm'), fs = require('node:fs');
const EV = {}, CALLS = [], STORE = {}, TIMERS = new Map(); let TID = 0;
globalThis.window = globalThis;
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
  getItem: k => (k in STORE ? STORE[k] : null), setItem: (k, v) => { STORE[k] = String(v); }, removeItem: k => { delete STORE[k]; } } });
/* The address: a hash set by the page or by a link is a step in the browser's history, and tells the page. `gone` is where the
   page was sent, for an address that is not this page. */
const HISTORY = [''], GONE = []; let STEP = 0;
Object.defineProperty(globalThis, 'location', { configurable: true, value: { search: '?layout=next', pathname: '/', reload() { CALLS.push(['reload']); },
  get hash() { return HISTORY[STEP]; },
  set hash(to) { const h = to && !to.startsWith('#') ? '#' + to : to; if (h === HISTORY[STEP]) return; HISTORY.splice(++STEP, Infinity, h); for (const f of EV.hashchange || []) f({}); },
  assign(to) { GONE.push(['assign', to]); }, replace(to) { GONE.push(['replace', to]); } } });
const back = () => { STEP--; for (const f of EV.hashchange || []) f({}); };
class El {
  constructor() { this.innerHTML = ''; this.textContent = ''; this.hidden = false; this.dataset = {}; this.value = ''; this.on = {}; this.attrs = {}; this.disabled = false; this.open = false;
    this.classList = { set: new Set(), toggle(c, f) { (f === undefined ? !this.set.has(c) : f) ? this.set.add(c) : this.set.delete(c); }, add(c) { this.set.add(c); }, remove(c) { this.set.delete(c); }, contains(c) { return this.set.has(c); } }; }
  addEventListener(n, f) { (this.on[n] = this.on[n] || []).push(f); }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return this.attrs[k] ?? null; }
  querySelector() { return null; } prepend() {} before(...els) { this.ahead = els; } remove() {} querySelectorAll() { return []; } contains() { return false; } closest() { return null; } removeAttribute(k) { delete this.attrs[k]; } focus() { this.focused = (this.focused || 0) + 1; } scrollIntoView() {} showModal() { this.open = true; } close() { this.open = false; }
}
const ELS = {}, LISTS = {};            /* LISTS: what a selector finds, for the few a test needs */
globalThis.document = { hidden: false, title: '', activeElement: null, documentElement: Object.assign(new El(), { lang: 'en' }),
  addEventListener(n, f) { (EV[n] = EV[n] || []).push(f); }, getElementById: id => (ELS[id] = ELS[id] || Object.assign(new El(), { id })),
  querySelector: s => (/^#[\w-]+$/.test(s) ? document.getElementById(s.slice(1)) : null), querySelectorAll: s => LISTS[s] || [] };
globalThis.addEventListener = (n, f) => { (EV[n] = EV[n] || []).push(f); };
let NARROW = false; globalThis.matchMedia = () => ({ matches: NARROW, addEventListener() {} });
globalThis.scrollY = 0; globalThis.scrollTo = () => {};
/* a wait of seconds does not keep this small browser open after the steps of a test are done */
const WAIT = globalThis.setTimeout; globalThis.setTimeout = (f, ms, ...x) => { const t = WAIT(f, ms, ...x); if (ms >= 5000) t.unref?.(); return t; };
globalThis.setInterval = (f, ms) => { TIMERS.set(++TID, { f, ms }); return TID; };
globalThis.clearInterval = id => { TIMERS.delete(id); };
const fire = async (n, x = {}) => { for (const f of EV[n] || []) await f(x); };
/* answers: path (without its query) -> a value, a status number, 'down' for a node that is not there, or a function of the request,
   which may take its time. A refusal carries `body` as the node sends it, or a `detail`. */
let ANSWERS = {};
globalThis.fetch = async (url, opt = {}) => {
  const path = String(url).replace(/\?.*$/, '').replace(/^\//, ''); CALLS.push([path, opt, String(url)]);
  await null; const a = typeof ANSWERS[path] === 'function' ? await ANSWERS[path](opt) : ANSWERS[path];
  if (a === 'down' || a === undefined && ANSWERS['*'] === 'down') throw new TypeError('Failed to fetch');
  if (typeof a === 'number') return { ok: false, status: a, json: async () => ANSWERS.body || { detail: ANSWERS.detail || 'no' }, text: async () => '' };
  const pieces = a && a.stream ? [...a.stream] : null;                 /* an answer that arrives in pieces */
  const body = pieces && { getReader: () => ({ read: async () => (pieces.length ? { done: false, value: new TextEncoder().encode(pieces.shift()) } : { done: true }) }) };
  return { ok: a !== undefined, status: a === undefined ? 404 : 200, body, json: async () => a, text: async () => JSON.stringify(a),
    blob: async () => a, headers: { get: () => null } };
};
const asked = p => CALLS.filter(c => c[0] === p).length;
/* every page with the bar loads next-bar.js before its own core */
const use = (...names) => { for (const n of names.flatMap(n => (n === 'next-core.js' ? ['next-bar.js', n] : [n]))) vm.runInThisContext(fs.readFileSync('app/static/' + n, 'utf8'), { filename: n }); };
