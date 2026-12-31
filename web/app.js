"use strict";
// The page. Everything it knows comes from engine.js and pipeline.js; nothing here makes a request.
const DATA = JSON.parse(document.getElementById('data').textContent);
const E = DealEngine(DATA.signals, DATA.model, DATA.retriever, DATA.vectors);
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const copyOf = x => JSON.parse(JSON.stringify(x));
const REPO = 'https://github.com/iamd4r/gtm-deal-desk';
const NS = 'http://www.w3.org/2000/svg', SVG_TAGS = new Set(['svg', 'path', 'circle', 'line', 'text', 'g', 'rect', 'title']);

function h(tag, props, ...kids) {
  const el = SVG_TAGS.has(tag) ? document.createElementNS(NS, tag) : document.createElement(tag);
  let value;
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'text') el.textContent = v;
    else if (k === 'value') value = v;
    else if (k === 'vars') for (const [n, x] of Object.entries(v)) el.style.setProperty('--' + n, x);
    else if (typeof v === 'function') el.addEventListener(k.slice(2), v);
    else el.setAttribute(k === 'cls' ? 'class' : k, v === true ? '' : v);
  }
  for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  if (value !== undefined) el.value = value;
  return el;
}
const btn = (label, onclick, cls = 'btn', more = {}) => h('button', { type: 'button', cls, onclick, ...more }, label);

// ---------------------------------------------------------------- words and dates
const dollars = Pipeline.dollars;
const SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function nice(iso, year = true) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
  return m ? `${SHORT[m[2] - 1]} ${+m[3]}${year ? ', ' + m[1] : ''}` : 'No date';
}
function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
const firstName = name => /^(?:Dr|Mr|Mrs|Ms)\.?$/.test(name.split(' ')[0]) ? name.split(' ')[0] + ' ' + name.split(' ').pop() : name.split(' ')[0];
const list = xs => xs.length < 2 ? xs.join('') : xs.slice(0, -1).join(', ') + ' and ' + xs[xs.length - 1];
const KEYS = /Mac|iPhone|iPad/.test(navigator.platform || '') ? '\u2318' : 'Ctrl';
const quoted = s => '\u201c' + s + '\u201d';

// ---------------------------------------------------------------- what the app remembers
const KEEP = 'dealdesk.v3';
const store = {
  read() { try { return JSON.parse(localStorage.getItem(KEEP)); } catch { return null; } },
  write(v) { try { localStorage.setItem(KEEP, JSON.stringify(v)); return true; } catch { return false; } },
  clear() { try { localStorage.removeItem(KEEP); } catch { /* Nothing was saved. */ } },
};
const samplePipe = () => ({ deals: copyOf(DATA.deals), asOf: DATA.as_of, known: Pipeline.KNOWN, title: 'Sample data', sample: true });
const S = { pipe: samplePipe(), days: 14, book: null, remember: false, call: null, question: 'Can I offer a 15% discount?' };

// Calls are never written to disk. A pipeline and a playbook are, but only if you ask.
function save() {
  if (S.remember) store.write({ pipe: S.pipe, days: S.days, book: S.book });
}
const deal = id => S.pipe.deals.find(d => d.id === id) || null;
const risks = () => Pipeline.report(S.pipe.deals, S.pipe.asOf, S.days, S.pipe.known);

function toast(text) {
  const el = $('#toast');
  el.textContent = text;
  el.classList.add('up');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove('up'), 3400);
}

async function copyText(text, what) {
  try {
    await navigator.clipboard.writeText(text);
    toast(what + ' copied');
  } catch {
    showDialog('Copy this', [h('p', { cls: 'hint', text: 'Your browser blocked the clipboard. Select the text and copy it.' }),
      h('textarea', { cls: 'sans', value: text, 'aria-label': what })]);
    $('#dialog textarea').select();
  }
}

function download(name, text) {
  const url = URL.createObjectURL(new Blob(['\ufeff' + text], { type: 'text/csv' }));
  const a = h('a', { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast(name + ' downloaded');
}

// ---------------------------------------------------------------- dialogs
const dialog = $('#dialog');
function showDialog(title, body, cls = 'dlg') {
  dialog.replaceChildren(h('div', { cls }, title && h('div', { cls: 'dlgHead' }, h('h2', { id: 'dialogTitle', text: title }),
    btn('Close', () => dialog.close())), body));
  if (!dialog.open) dialog.showModal();
}
dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });

// ---------------------------------------------------------------- the call
const FIELDS = {
  Amount: { label: 'Annual amount', color: 'y', now: d => dollars(d.amount), show: v => dollars(v), same: (d, v) => d.amount === +v,
    none: 'No agreed annual price in the buyer\u2019s words.' },
  CloseDate: { label: 'Signing date', color: 'p', now: d => nice(d.close_date), show: v => nice(v), same: (d, v) => d.close_date === v,
    none: 'The buyer never named a day to sign.' },
  NextStep: { label: 'Next step', color: 'b', now: d => d.next_step || 'None', show: v => v, same: (d, v) => d.next_step === v,
    none: 'Nobody committed to anything.' },
};
const SIGNALS = E.SIGNALS;

function openCall({ text, date, dealId = null, ours = null }) {
  const review = E.reviewCall(text, date || null, ours);
  S.call = { text, date, dealId: dealId && deal(dealId) ? dealId : null, ours, review, skip: {}, value: {}, tagged: {}, dropped: {}, editing: null,
    knowBuyer: true, done: null, fresh: true };
}

function guessDeal(text) {
  const t = text.toLowerCase();
  const hit = S.pipe.deals.find(d => t.includes(d.account.toLowerCase()) || d.account.split(/\s+/).slice(0, 2).every(w => w.length > 3 && t.includes(w.toLowerCase())));
  return hit ? hit.id : null;
}

// A field as it stands now: what the engine proposed, or the line you tagged, plus any edit.
function proposal(field) {
  const c = S.call, base = c.tagged[field] || c.review.fields[field];
  if (!base && !(field in c.value)) return null;
  const value = field in c.value ? c.value[field] : base.value;
  return { ...(base || { turn: null, quote: '', note: '' }), value, edited: field in c.value };
}
function picked() {
  const d = deal(S.call.dealId);
  return Object.keys(FIELDS).filter(f => {
    const p = proposal(f);
    return p && p.value && !S.call.skip[f] && !(d && FIELDS[f].same(d, p.value));
  });
}
function evidence(key) {
  const c = S.call;
  if (c.tagged[key]) return [c.tagged[key], ...c.review.signals[key].evidence.filter(e => e.quote !== c.tagged[key].quote)];
  return c.dropped[key] ? [] : c.review.signals[key].evidence;
}

// Which sentences are marked, and why.
function marks() {
  const map = new Map(), at = (turn, start) => {
    const t = S.call.review.turns[turn - 1], spans = E.sentences(t.text);
    const i = Math.max(0, spans.findIndex(([a, b]) => start >= a && start < b));
    const key = turn + ':' + i;
    if (!map.has(key)) map.set(key, { field: null, keys: [], watch: false });
    return map.get(key);
  };
  for (const s of SIGNALS) for (const e of evidence(s.key)) at(e.turn, e.start).keys.push(s.key);
  for (const w of S.call.review.watch) at(w.turn, w.start).watch = true;
  for (const f of ['NextStep', 'CloseDate', 'Amount']) {
    const p = proposal(f);
    if (p && p.turn && !S.call.skip[f]) at(p.turn, p.start).field = f;
  }
  return map;
}

function callPage() {
  const c = S.call, r = c.review, d = deal(c.dealId), open = S.pipe.deals.filter(x => Pipeline.phase(x.stage) !== 'closed');
  const heard = SIGNALS.filter(s => evidence(s.key).length).length, changes = picked().length;
  const summary = [c.done ? plural(c.done.fields.length, 'update') + ' approved' : changes ? plural(changes, 'update') + ' to approve' : 'Nothing to change in the CRM',
    `${heard} of ${SIGNALS.length} deal signals heard`, r.watch.length ? plural(r.watch.length, 'thing') + ' to watch' : null].filter(Boolean);
  return h('div', { cls: 'callPage' },
    h('div', { cls: 'callHead' },
      h('div', {}, h('h1', { text: d ? d.account : 'Your call' }), h('p', { cls: 'lede', text: list(summary) + '.' })),
      h('div', { cls: 'tools' }, btn('Read a call', readDialog, 'btn go'),
        h('select', { cls: 'btn', 'aria-label': 'Open a sample call', onchange: e => openSample(e.target.value) },
          h('option', { value: '', text: 'Sample calls' }), DATA.calls.map(x => h('option', { value: x.id, text: x.title }))))),
    h('div', { cls: 'who', id: 'who' },
      r.labelled ? r.speakers.map(s => h('button', { type: 'button', cls: 'chip' + (s.ours ? ' ours' : ''), title: 'Switch sides',
        'aria-label': `${s.name} ${s.ours ? 'our side' : 'buyer'}. Switch sides.`, onclick: () => flip(s.name) },
        s.name, ' ', h('small', { text: s.ours ? 'our side' : 'buyer' })))
        : h('span', { text: 'No speaker names, so every line counts as the buyer\u2019s words. Check each quote.' }),
      h('label', {}, 'Called ', h('input', { type: 'date', value: c.date || '', 'aria-label': 'Call date', onchange: e => redate(e.target.value) })),
      h('label', {}, 'Deal ', h('select', { 'aria-label': 'Deal', value: c.dealId || '', onchange: e => { c.dealId = e.target.value || null; c.done = null; render(); } },
        h('option', { value: '', text: 'Not linked' }), open.map(x => h('option', { value: x.id, text: x.account })))),
      d && h('span', { cls: 'stage', text: 'Stage: ' + d.stage })),
    h('div', { cls: 'board' + (c.fresh ? ' fresh' : ''), id: 'board' }, transcript(), panel(), h('svg', { id: 'threads', 'aria-hidden': 'true' })));
}

// Open the transcript where the proof is, so the first thing you see is why.
function openAtProof() {
  const sheet = $('#sheet'), found = Object.keys(FIELDS).map(f => $('#mark' + f)).filter(Boolean), room = sheet.clientHeight;
  if (!found.length || sheet.scrollHeight <= room + 4) return;
  const zero = sheet.getBoundingClientRect().top, spots = found.map(m => m.getBoundingClientRect());
  const top = Math.min(...spots.map(r => r.top)) - zero, bottom = Math.max(...spots.map(r => r.bottom)) - zero;
  sheet.scrollTop = bottom - top < room - 90 ? (top + bottom - room) / 2 : top - 80;
}

function flip(name) {
  const c = S.call, now = c.review.speakers.filter(s => s.ours !== (s.name === name)).map(s => s.name);
  if (now.length === c.review.speakers.length) { toast('Someone has to be the buyer'); return; }
  openCall({ text: c.text, date: c.date, dealId: c.dealId, ours: now });
  S.call.fresh = false;
  render();
}
function redate(date) {
  const c = S.call;
  openCall({ text: c.text, date, dealId: c.dealId, ours: c.ours });
  S.call.fresh = false;
  render();
}
function openSample(id) {
  const sample = DATA.calls.find(x => x.id === id);
  if (!sample) return;
  openCall({ text: sample.text, date: sample.date, dealId: sample.deal });
  go('call');
}

function transcript() {
  const map = marks();
  let n = 0;
  return h('section', { cls: 'paper sheet', id: 'sheet', 'aria-label': 'Transcript', tabindex: '0', onscroll: e => { const t = $('.tagger'); if (t && Math.abs(e.target.scrollTop - t.dataset.top) > 30) t.remove(); tieThreads(); } },
    S.call.review.turns.map(t => {
      const letters = new Set(), body = h('p');
      E.sentences(t.text).forEach(([a, b], i) => {
        const m = map.get(t.n + ':' + i), s = t.text.slice(a, b);
        const color = m && (m.field ? FIELDS[m.field].color : m.watch ? 'o' : 'g');
        const el = h(m ? 'mark' : 'span', { cls: 's' + (m ? ' ' + color : ''), 'data-at': t.n + ':' + i, vars: m ? { i: n++ } : null,
          onclick: t.ours ? null : e => tagger(e.currentTarget, t, a, b) });
        const p = m && m.field && proposal(m.field), inside = p && p.start >= a && p.end <= b && p.end - p.start < s.length;
        if (inside) el.append(s.slice(0, p.start - a), h('span', { cls: 'tok', vars: { t: `var(--${color})`, i: n - 1 }, text: s.slice(p.start - a, p.end - a) }), s.slice(p.end - a));
        else el.textContent = s;
        if (m && m.field) el.id = 'mark' + m.field;
        body.append(el, ' ');
        if (m) m.keys.forEach(k => letters.add(k));
      });
      return h('div', { cls: 'turn' + (t.ours ? ' ours' : ''), id: 'turn' + t.n },
        h('time', { text: clock(t.time) }), h('div', {}, h('h3', { text: t.speaker }), body),
        h('div', { cls: 'margin' }, [...letters].map(k => {
          const s = SIGNALS.find(x => x.key === k);
          return h('button', { type: 'button', cls: 'tile', title: s.name, 'aria-label': s.name, onclick: () => showSignal(k) }, s.letter);
        })));
    }));
}
function clock(time) {
  const m = /^(?:0?0:)?(\d+):(\d\d)/.exec(time);
  return m ? `${+m[1]}:${m[2]}` : time;
}

// Click any buyer sentence to say what it proves.
function tagger(el, t, a, b) {
  $('.tagger')?.remove();
  const spot = { turn: t.n, start: a, end: b, quote: t.text.slice(a, b) };
  const use = (key, value) => { S.call.tagged[key] = { ...spot, value, note: 'You tagged this line.' }; delete S.call.dropped[key]; S.call.fresh = false; S.call.done = null; };
  const box = h('div', { cls: 'tagger', role: 'menu', 'data-top': $('#sheet').scrollTop }, h('p', { text: 'What does this line prove?' }),
    Object.entries(FIELDS).map(([f, x]) => h('button', { type: 'button', role: 'menuitem', onclick: () => {
      const price = E.money(t.text, a, b)[0];
      use(f, f === 'NextStep' ? spot.quote.replace(/[.]$/, '') : f === 'Amount' && price ? String(price.value) : '');
      delete S.call.value[f];
      delete S.call.skip[f];
      if (!S.call.tagged[f].value) S.call.editing = f;
      render();
    } }, h('span', { cls: 'tile', vars: { gl: `var(--${x.color})` } }), x.label)),
    SIGNALS.map(s => h('button', { type: 'button', role: 'menuitem', onclick: () => { use(s.key); render(); showSignal(s.key); } }, h('span', { cls: 'tile', text: s.letter }), s.name)));
  document.body.append(box);
  const at = el.getClientRects()[0] || el.getBoundingClientRect(), tall = box.offsetHeight;
  box.style.left = Math.max(10, Math.min(at.left, innerWidth - 276)) + 'px';
  box.style.top = Math.max(10, Math.min(at.bottom + 6, innerHeight - tall - 10)) + 'px';
  if (at.bottom + 6 + tall > innerHeight - 10) box.style.left = Math.max(10, Math.min(at.right + 12, innerWidth - 276)) + 'px';
  box.querySelector('button').focus({ preventScroll: true });
  box.addEventListener('keydown', e => {
    const all = [...box.querySelectorAll('button')], i = all.indexOf(document.activeElement);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); all[(i + (e.key === 'ArrowDown' ? 1 : all.length - 1)) % all.length].focus(); }
    if (e.key === 'Escape') { box.remove(); $('#sheet').focus(); }
  });
}
document.addEventListener('pointerdown', e => { if (!e.target.closest('.tagger')) $('.tagger')?.remove(); });

function scrollInside(box, el, top) {
  if (box.scrollHeight > box.clientHeight + 4) {
    const a = box.getBoundingClientRect(), b = el.getBoundingClientRect();
    box.scrollTo({ top: box.scrollTop + b.top - a.top - top, behavior: calm() ? 'auto' : 'smooth' });
  } else el.scrollIntoView({ block: 'center', behavior: calm() ? 'auto' : 'smooth' });
}
const calm = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion:reduce)').matches;

function showLine(turn, start) {
  const t = S.call.review.turns[turn - 1], i = Math.max(0, E.sentences(t.text).findIndex(([a, b]) => start >= a && start < b));
  $$('mark.on').forEach(m => m.classList.remove('on'));
  const el = $(`[data-at="${turn}:${i}"]`);
  if (!el) return;
  el.classList.add('on');
  scrollInside($('#sheet'), $('#turn' + turn), 120);
}
function showSignal(key) {
  const row = $('#check-' + key), e = evidence(key)[0];
  $$('.tile.on').forEach(x => x.classList.remove('on'));
  if (row) scrollInside($('#results'), row, 90);
  if (e) showLine(e.turn, e.start);
}

function panel() {
  const c = S.call, r = c.review, d = deal(c.dealId);
  const changes = picked().length, open = SIGNALS.filter(s => !evidence(s.key).length);
  const promises = r.steps.filter(s => s.kind !== 'meet').slice(0, 5);
  const unproposed = r.heard.filter((x, i, all) => all.findIndex(y => y.field === x.field && y.value === x.value) === i
    && !(x.field === 'Amount' && proposal('Amount')?.value === String(x.value))).slice(0, 6);
  return h('section', { cls: 'panel', 'aria-label': 'What the call says' }, h('div', { cls: 'results', id: 'results', onscroll: tieThreads },
    h('h2', {}, 'What this call changes', h('span', { text: c.done ? 'Approved' : changes ? 'Edit or skip any of them' : '' })),
    Object.keys(FIELDS).map((f, i) => fieldCard(f, i, d)),
    h('h2', {}, 'Deal check', h('span', { text: `${SIGNALS.length - open.length} of ${SIGNALS.length} heard` })),
    h('div', { cls: 'checks' }, SIGNALS.map(checkRow)),
    r.watch.length > 0 && [h('h2', { text: 'Could slow this down' }), h('ul', { cls: 'plain o' }, r.watch.map(w =>
      h('li', {}, h('button', { type: 'button', onclick: () => showLine(w.turn, w.start), text: quoted(w.quote) }))))],
    promises.length > 0 && [h('h2', { text: 'Promises made' }), h('ul', { cls: 'plain' }, promises.map(s =>
      h('li', {}, h('b', { text: s.who + ': ' }), h('button', { type: 'button', onclick: () => showLine(s.turn, s.start), text: s.text }),
        s.due && h('p', { text: 'Due ' + nice(s.due) }))))],
    unproposed.length > 0 && [h('h2', { text: 'Heard, but not proposed' }), h('ul', { cls: 'plain' }, unproposed.map(x =>
      h('li', {}, h('b', { text: (x.field === 'Amount' ? dollars(x.value) : x.value ? nice(x.value) : 'A date') + '. ' }), x.why + ' ',
        h('button', { type: 'button', cls: 'link', onclick: () => showLine(x.turn, x.start), text: 'See the line' }))))],
    r.labelled && [h('h2', { text: 'How it went' }), h('ul', { cls: 'plain' }, h('li', { text:
      `Your side did ${r.talk.our_share}% of the talking and asked ${plural(r.talk.our_questions, 'question')}. Your longest stretch was ${plural(r.talk.longest, 'word')}.` }))]),
    finish(d, changes));
}

function fieldCard(f, i, d) {
  const c = S.call, x = FIELDS[f], p = proposal(f), skipped = !!c.skip[f];
  if (!p && c.editing !== f) {
    return h('div', { cls: 'field none' }, h('div', { cls: 'fieldTop' }, h('b', { text: x.label }),
      h('div', { cls: 'acts' }, btn('Add', () => { c.editing = f; c.done = null; render(); $('#edit' + f)?.focus(); }, '', { 'aria-label': 'Add ' + x.label.toLowerCase() }))),
      h('p', { cls: 'why', text: x.none }), d && h('p', { cls: 'why', text: 'CRM keeps ' + x.now(d) + '.' }));
  }
  const same = d && p && p.value && x.same(d, p.value), speaker = p && p.turn && c.review.turns[p.turn - 1].speaker;
  return h('div', { cls: `field ${x.color}${c.done?.fields.includes(f) ? ' accepted' : ''}${skipped ? ' skipped' : ''}`, 'data-field': f, vars: { i } },
    h('div', { cls: 'fieldTop' }, h('b', { text: x.label }), !c.done && h('div', { cls: 'acts' },
      btn(c.editing === f ? 'Done' : 'Edit', () => { c.editing = c.editing === f ? null : f; c.fresh = false; render(); ($('#edit' + f) || $(`[data-field=${f}] button`))?.focus(); },
        '', { 'aria-label': (c.editing === f ? 'Finish editing ' : 'Edit ') + x.label.toLowerCase() }),
      btn(skipped ? 'Undo skip' : 'Skip', () => { c.skip[f] = !skipped; c.fresh = false; render(); $(`[data-field=${f}] button:last-child`)?.focus(); }, '',
        { 'aria-pressed': String(skipped), 'aria-label': (skipped ? 'Undo skip of ' : 'Skip ') + x.label.toLowerCase() }))),
    p && p.value && h('div', { cls: 'change' }, d && !same && h('span', { cls: 'old', text: c.done ? c.done.before[f] : x.now(d) }),
      h('span', { cls: 'new', text: x.show(p.value) }), same && !c.done && h('span', { cls: 'why', text: 'Already in the CRM.' })),
    c.editing === f && editor(f, p),
    p && (speaker || p.note || p.edited) && h('p', { cls: 'why' }, p.edited && 'You edited this. ', speaker && h('button', { type: 'button', cls: 'link',
      onclick: () => showLine(p.turn, p.start), text: (c.review.turns[p.turn - 1].ours ? 'You' : speaker) + ' said it' }), speaker && '. ', !p.edited && (p.note || due(f, p))));
}

function due(f, p) {
  const step = f === 'NextStep' && S.call.review.steps.find(s => s.turn === p.turn && s.quote === p.quote);
  return step && step.due ? 'Due ' + nice(step.due) + '.' : '';
}

function editor(f, p) {
  const kind = f === 'Amount' ? { type: 'text', inputmode: 'numeric', placeholder: '48000' } : f === 'CloseDate' ? { type: 'date' } : { type: 'text', maxlength: '255' };
  return h('input', { cls: 'edit', id: 'edit' + f, 'aria-label': FIELDS[f].label, value: p ? p.value : '', ...kind,
    onchange: e => {
      const raw = e.target.value.trim(), v = f === 'Amount' ? raw.replace(/[^\d]/g, '') : raw;
      if (v) { S.call.value[f] = v; S.call.skip[f] = false; } else delete S.call.value[f];
    },
    onkeydown: e => { if (e.key === 'Enter') { e.target.blur(); S.call.editing = null; S.call.fresh = false; render(); } } });
}

function checkRow(s) {
  const e = evidence(s.key)[0], c = S.call;
  return h('div', { cls: 'check' + (e ? '' : ' miss'), id: 'check-' + s.key },
    h('span', { cls: 'tile', 'aria-hidden': 'true', text: s.letter }), h('h3', { text: s.name }),
    e ? btn('Not right', () => { c.dropped[s.key] = true; delete c.tagged[s.key]; c.fresh = false; render(); }, 'x', { 'aria-label': `Not right: ${s.name.toLowerCase()} quote` })
      : btn('Copy', () => copyText(s.ask, 'Question'), 'x', { 'aria-label': 'Copy the question for ' + s.name.toLowerCase() }),
    e ? h('button', { type: 'button', cls: 'quote', onclick: () => showSignal(s.key), text: quoted(e.quote) })
      : h('p', {}, 'Didn\u2019t hear it. Ask: ', h('b', { text: s.ask })));
}

function finish(d, changes) {
  const c = S.call, more = [btn('Copy note', () => copyText(crmNote(), 'CRM note')), btn('Draft email', emailDialog)];
  if (c.done) {
    const now = risks(), row = now.deals.find(x => x.id === d.id), stages = [...new Set(S.pipe.deals.map(x => x.stage))].filter(s => Pipeline.phase(s) !== 'closed');
    return h('div', { cls: 'finish done' },
      h('p', {}, h('b', { text: 'Approved. ' }), row.flag_count ? `Still a problem: ${row.flags.join(', ')}. ${row.action}` : `${d.account} is on track. ${now.flagged} of ${now.open} open deals need work.`),
      stages.length > 1 && h('label', { cls: 'tick' }, 'Stage', h('select', { id: 'stage', value: d.stage, onchange: e => { d.stage = e.target.value; save(); render(); $('#stage').focus(); } },
        stages.map(s => h('option', { value: s, text: s })))),
      h('div', { cls: 'tools' }, btn('Salesforce CSV', () => download('deal-desk-update.csv', salesforceCsv()), 'btn go'), more, btn('Undo', undo)));
  }
  const buyer = evidence('economic_buyer')[0], ask = d && !d.has_buyer && S.pipe.known.knows_buyer && buyer;
  return h('div', { cls: 'finish' },
    !d && h('p', { text: 'Pick a deal at the top to update it. The note and the email work either way.' }),
    ask && h('label', { cls: 'tick' }, h('input', { type: 'checkbox', checked: c.knowBuyer, onchange: e => { c.knowBuyer = e.target.checked; } }), 'Also clear the \u201cNo economic buyer\u201d flag'),
    h('div', { cls: 'tools' }, d && btn([changes ? `Approve ${plural(changes, 'update')}` : 'Log this call', h('kbd', { 'aria-hidden': 'true', text: KEYS + ' \u21b5' })], approve, 'btn go', { id: 'approve' }), more));
}

function approve() {
  const c = S.call, d = deal(c.dealId);
  if (!d || c.done) return;
  if (document.activeElement?.classList.contains('edit')) document.activeElement.blur();
  const fields = picked(), before = Object.fromEntries(Object.entries(FIELDS).map(([f, x]) => [f, x.now(d)])), old = copyOf(d);
  for (const f of fields) {
    const v = proposal(f).value;
    if (f === 'Amount') d.amount = +v;
    if (f === 'CloseDate') d.close_date = v;
    if (f === 'NextStep') d.next_step = v;
  }
  if (c.date && (!d.last_activity || c.date > d.last_activity)) d.last_activity = c.date;
  if (c.knowBuyer && evidence('economic_buyer')[0]) d.has_buyer = 1;
  c.done = { fields, before, old };
  c.editing = null;
  c.fresh = false;
  save();
  render();
  toast(fields.length ? `${d.account} updated here. Nothing was sent to your CRM.` : `Call logged for ${d.account}`);
}
function undo() {
  const c = S.call;
  Object.assign(deal(c.dealId), c.done.old);
  c.done = null;
  save();
  render();
  toast('Undone');
}

// ---------------------------------------------------------------- what you take away
function finalValues() {
  return Object.fromEntries(Object.keys(FIELDS).filter(f => proposal(f)?.value && !S.call.skip[f]).map(f => [f, proposal(f)]));
}
function crmNote() {
  const c = S.call, r = c.review, v = finalValues(), buyers = r.speakers.filter(s => !s.ours).map(s => s.name);
  const said = p => p.quote ? ` (${p.turn ? r.turns[p.turn - 1].speaker + ': ' : ''}"${p.quote}")` : '';
  const lines = [`Call ${c.date || 'undated'}${r.labelled ? ' with ' + list(buyers) : ''}`];
  if (v.Amount) lines.push(`Annual amount: ${dollars(v.Amount.value)}${said(v.Amount)}`);
  if (v.CloseDate) lines.push(`Signing date: ${v.CloseDate.value}${said(v.CloseDate)}`);
  if (v.NextStep) lines.push(`Next step: ${v.NextStep.value}`);
  lines.push('');
  for (const s of SIGNALS) {
    const e = evidence(s.key)[0];
    lines.push(`${s.name}: ${e ? `"${e.quote}"` : 'not heard'}`);
  }
  if (r.watch.length) lines.push('', ...r.watch.map(w => `Watch: "${w.quote}"`));
  return lines.join('\n');
}
function email() {
  const c = S.call, r = c.review, v = finalValues(), d = deal(c.dealId);
  const buyers = r.speakers.filter(s => !s.ours).map(s => firstName(s.name)), me = r.speakers.find(s => s.ours);
  const agreed = [], next = [], criteria = evidence('decision_criteria')[0], miss = SIGNALS.find(s => !evidence(s.key).length);
  if (v.Amount) agreed.push(`Price: ${dollars(v.Amount.value)} a year`);
  if (v.CloseDate) agreed.push(`Signing by: ${nice(v.CloseDate.value)}`);
  if (criteria) agreed.push(`What it has to do: ${quoted(criteria.quote)}`);
  for (const s of r.steps.filter(x => x.kind === 'commit' || x.kind === 'request').slice(0, 4)) {
    if (s.kind === 'request' && s.ours) next.push(`You asked me: ${quoted(s.quote)}`);
    else next.push(s.ours ? `From me: ${s.quote}` : `From ${firstName(s.who)}: ${quoted(s.quote)}`);
  }
  const body = [`Hi ${r.labelled && buyers.length && buyers.length < 4 ? list(buyers) : 'all'},`, '',
    'Thanks for the time today. Here is where I think we landed. Tell me if I got anything wrong.', '',
    ...agreed.map(x => '- ' + x), ...(agreed.length ? [''] : []), ...(next.length ? ['Next:', ...next.map(x => '- ' + x), ''] : []),
    ...(miss ? [`One thing I should have asked: ${miss.ask}`, ''] : []), me ? firstName(me.name) : ''];
  return { subject: `${d ? d.account + ': ' : ''}where we landed`, body: body.join('\n').trim() };
}
function emailDialog() {
  const m = email(), box = h('textarea', { cls: 'sans', value: m.body, 'aria-label': 'Email' });
  showDialog('Follow-up email', [h('p', { cls: 'hint', text: 'Built from the call. Read it before you send it.' }),
    h('div', { cls: 'row' }, h('label', {}, 'Subject', h('input', { id: 'subject', value: m.subject }))), box,
    h('div', { cls: 'tools row' }, btn('Copy email', () => copyText(box.value, 'Email'), 'btn go'),
      btn('Open in mail', () => { location.href = `mailto:?subject=${encodeURIComponent($('#subject').value)}&body=${encodeURIComponent(box.value)}`; }))]);
}
function salesforceCsv() {
  const c = S.call, d = deal(c.dealId), has = f => c.done.fields.includes(f);
  return Pipeline.toCsv([['Opportunity ID', 'Account Name', 'Stage', 'Amount', 'Close Date', 'Next Step'],
    [d.id, d.account, d.stage !== c.done.old.stage ? d.stage : '', has('Amount') ? d.amount : '', has('CloseDate') ? d.close_date : '', has('NextStep') ? d.next_step : '']]);
}

// ---------------------------------------------------------------- reading your own call
function readDialog() {
  const text = h('textarea', { id: 'paste', 'aria-label': 'Call transcript', placeholder: 'Dana: How long does payroll take you today?\nMarcus: Two people, most of a Friday.' });
  const date = h('input', { type: 'date', id: 'pasteDate', value: today() });
  const pick = h('select', { id: 'pasteDeal' }, h('option', { value: '', text: 'Match it from the call' }),
    S.pipe.deals.filter(d => Pipeline.phase(d.stage) !== 'closed').map(d => h('option', { value: d.id, text: d.account })));
  const bad = h('p', { cls: 'bad', hidden: true, role: 'alert' });
  const file = h('input', { type: 'file', accept: '.txt,.vtt,.srt,.md,text/plain,text/vtt', hidden: true, onchange: e => load(e.target.files[0]) });
  const load = async f => { if (f) text.value = await f.text(); };
  text.addEventListener('dragover', e => e.preventDefault());
  text.addEventListener('drop', e => { if (e.dataTransfer.files[0]) { e.preventDefault(); load(e.dataTransfer.files[0]); } });
  showDialog('Read a call', [
    h('p', { cls: 'hint', text: 'Paste a transcript from Gong, Zoom, Teams, Meet or Otter, or your own notes. It stays in this tab and is gone when you close it.' }),
    h('div', { cls: 'row' }, h('label', {}, 'Call date', date), h('label', {}, 'Deal', pick)), text, bad,
    h('div', { cls: 'tools row' }, btn('Read it', () => {
      try {
        openCall({ text: text.value, date: date.value, dealId: pick.value || guessDeal(text.value) });
      } catch (err) { bad.textContent = err.message; bad.hidden = false; return; }
      dialog.close();
      go('call');
    }, 'btn go', { id: 'readIt' }), btn('Choose a file', () => file.click()), file)]);
  text.focus();
}

// ---------------------------------------------------------------- threads from the words to the fields
let threadFrame = 0;
function tieThreads() { cancelAnimationFrame(threadFrame); threadFrame = requestAnimationFrame(drawThreads); }
const PEN = { y: '#d9c400', p: '#e0559f', b: '#1fa9d1' };
function drawThreads() {
  const svg = $('#threads');
  if (!svg) return;
  svg.replaceChildren();
  const box = $('#board').getBoundingClientRect(), sheet = $('#sheet').getBoundingClientRect(), side = $('#results').getBoundingClientRect();
  if (side.left < sheet.right + 20) return; // Stacked on a narrow screen.
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  Object.keys(FIELDS).forEach((f, i) => {
    const mark = $('#mark' + f), card = $(`[data-field=${f}]`);
    if (!mark || !card || S.call.skip[f]) return;
    const rects = mark.getClientRects(), r = rects[rects.length - 1], c = card.getBoundingClientRect(), color = FIELDS[f].color;
    if (!r) return;
    const visible = r.bottom > sheet.top + 6 && r.bottom < sheet.bottom - 2;
    const y1 = clamp(r.bottom - 1, sheet.top + 10, sheet.bottom - 10) - box.top, y2 = clamp(c.top + 26, side.top + 4, side.bottom - 8) - box.top;
    const x1 = (visible ? r.right : sheet.right - 16) - box.left, edge = sheet.right - box.left, x2 = side.left + 2 - box.left, bend = (x2 - edge) * 0.55;
    const show = c.bottom > side.top + 4 && c.top < side.bottom - 4;
    svg.append(h('path', { d: `M${x1} ${y1}H${edge}`, stroke: PEN[color], pathLength: 1, vars: { i } }),
      h('path', { d: `M${edge} ${y1}C${edge + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`, stroke: `var(--${color})`, pathLength: 1, opacity: show ? 1 : 0.35, vars: { i } }),
      h('circle', { cx: x2, cy: y2, r: 5, fill: `var(--${color})`, vars: { i } }));
  });
}
if (typeof ResizeObserver === 'function') new ResizeObserver(tieThreads).observe(document.body);

const foot = () => h('p', { cls: 'foot' }, h('span', { text: 'Built by Dar Leslie.' }), h('a', { cls: 'link', href: REPO, target: '_blank', rel: 'noreferrer', text: 'Code on GitHub' }),
  h('a', { cls: 'link', href: 'https://www.linkedin.com/in/darleslie', target: '_blank', rel: 'noreferrer', text: 'LinkedIn' }));

// ---------------------------------------------------------------- the pipeline
function pipelinePage() {
  const r = risks(), P = S.pipe;
  const file = h('input', { type: 'file', accept: '.csv,text/csv', hidden: true, id: 'csv', onchange: e => importCsv(e.target.files[0]) });
  const off = [['knows_contacts', 'contacts'], ['knows_buyer', 'economic buyers'], ['knows_activity', 'last activity'], ['knows_next', 'next steps']].filter(([k]) => !P.known[k]).map(([, v]) => v);
  return h('div', { cls: 'page' },
    h('div', { cls: 'head' }, h('div', {},
      h('h1', { text: !r.open ? 'No open deals in this file' : r.flagged ? `${r.flagged} of ${r.open} open deals need work` : `All ${r.open} open deals are on track` }),
      h('p', { cls: 'lede', text: `${r.flagged ? `They hold ${dollars(r.flagged_value)} of a ${dollars(r.value)} pipeline` : `${dollars(r.value)} in the pipeline`}, as of ${nice(P.asOf)}. ${P.sample ? 'These are made-up deals. Import yours to replace them.' : P.title + '.'}${off.length ? ` Your export has no ${list(off)}, so those checks are off.` : ''}` })),
      h('div', { cls: 'tools' }, btn('Import a CRM export', () => file.click(), 'btn go'), file,
        btn('Copy digest', () => copyText(Pipeline.digest(risks(), P.title), 'Digest')),
        btn('Download the list', () => download('deals-that-need-work.csv', workCsv())),
        !P.sample && btn('Back to the sample', () => { S.pipe = samplePipe(); if (S.call) S.call.dealId = null; save(); render(); }))),
    r.open > 0 && [dealMap(r), h('div', { cls: 'key' },
      h('span', {}, h('i', { vars: { c: 'var(--p)' } }), 'Three or more problems'), h('span', {}, h('i', { vars: { c: 'var(--o)' } }), 'One or two'),
      h('span', {}, h('i', { vars: { c: 'var(--g)' } }), 'On track'), h('span', { text: 'Bigger circle, bigger deal' }),
      h('label', { cls: 'idle' }, 'Call it stale after', h('input', { type: 'range', id: 'days', min: 7, max: 45, value: S.days, 'aria-label': 'Days without activity before a deal is stale',
        oninput: e => { $('.idle output').textContent = plural(+e.target.value, 'day'); },
        onchange: e => { S.days = +e.target.value; save(); render(); $('#days').focus(); } }), h('output', { text: plural(S.days, 'day') }))),
    dealTable(r)], foot());
}
const heat = d => d.flag_count > 2 ? 'p' : d.flag_count ? 'o' : 'g';

function dealMap(r) {
  const narrow = innerWidth < 760, W = narrow ? 820 : 1240, left = narrow ? 70 : 150, ROW = 124, order = ['early', 'middle', 'late'], label = { early: 'Early', middle: 'Middle', late: 'Late' };
  let rows = [...new Set([...r.deals].sort((a, b) => order.indexOf(a.phase) - order.indexOf(b.phase)).map(d => d.stage))], rowOf = d => d.stage;
  if (rows.length > 6) { rows = order.filter(p => r.deals.some(d => d.phase === p)); rowOf = d => d.phase; }
  const days = r.deals.map(d => d.days_to_close), lo = Math.max(-45, Math.min(-3, ...days)), hi = Math.min(210, Math.max(45, ...days)) + 9;
  const x = d => left + (narrow ? 40 : 60) + (Math.max(lo, Math.min(hi, d)) - lo) / (hi - lo) * (W - left - 120), H = rows.length * ROW + 44;
  const big = Math.max(1, ...r.deals.map(d => d.amount)), base = E.fromIso(r.as_of), svg = h('svg', { viewBox: `0 0 ${W} ${H}`, role: 'group', 'aria-label': 'Open deals by stage and signing date' });
  rows.forEach((s, i) => svg.append(h('line', { x1: 0, x2: W, y1: i * ROW + 34, y2: i * ROW + 34, stroke: 'var(--seam)', 'stroke-width': 1.5 }),
    h('text', { x: 0, y: i * ROW + 60, cls: 'name' }, label[s] || s)));
  for (let d = lo; d <= hi; d++) {
    const [, m, day] = E.parts(base + d);
    if (day === 1) svg.append(h('line', { x1: x(d), x2: x(d), y1: 26, y2: H - 10, stroke: 'var(--seam)', 'stroke-width': 1, 'stroke-dasharray': '2 5' }), h('text', { x: x(d) + 5, y: 20 }, SHORT[m - 1]));
  }
  svg.append(h('line', { x1: x(0), x2: x(0), y1: 26, y2: H - 10, stroke: 'var(--chalk)', 'stroke-width': 2 }), h('text', { x: x(0) - 5, y: 20, 'text-anchor': 'end', cls: 'name' }, r.as_of === today() ? 'Today' : nice(r.as_of, false)));
  rows.forEach((s, i) => {
    const spots = [], labels = [], mid = i * ROW + 30 + ROW / 2;
    for (const d of r.deals.filter(v => rowOf(v) === s).sort((a, b) => a.days_to_close - b.days_to_close)) {
      const radius = 7 + 19 * Math.sqrt(d.amount / big), cx = x(d.days_to_close), last = spots.at(-1);
      const near = last && Math.abs(cx - last.cx) < (radius + last.radius) * 0.8;
      spots.push({ d, radius, cx, cy: mid + (near ? (last.up ? 10 : -10) : 0), up: near && !last.up });
    }
    for (const { d, radius, cx, cy } of spots) {
      const wide = d.account.length * 3.65, lx = Math.min(W - wide, Math.max(left + wide, cx)), under = spots.filter(q => Math.abs(q.cx - lx) < q.radius + wide);
      const low = Math.max(...under.map(q => q.cy + q.radius)), high = Math.min(...under.map(q => q.cy - q.radius));
      const y = [low + 16, high - 8, low + 31].find(v => !labels.some(l => Math.abs(l.y - v) < 14 && Math.abs(l.x - lx) < l.wide + wide + 8)) ?? low + 16;
      labels.push({ x: lx, y, wide });
      svg.append(h('g', { cls: 'deal', tabindex: 0, role: 'button', 'aria-label': `${d.account}, ${dollars(d.amount)}, signs ${nice(d.close_date)}, ${d.flags.length ? d.flags.join(', ') : 'on track'}`,
        onclick: () => dealDialog(d.id), onkeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); dealDialog(d.id); } } },
        h('circle', { cx, cy, r: radius, fill: `var(--${heat(d)})` }),
        h('text', { x: lx, y, 'text-anchor': 'middle', cls: 'name' }, d.account)));
    }
  });
  if (narrow) svg.style.setProperty('--least', W + 'px');
  return h('div', { cls: 'map' }, svg);
}

function dealTable(r) {
  return h('div', { cls: 'paper wrapTable' }, h('table', { cls: 'cards' },
    h('thead', {}, h('tr', {}, ['Deal', 'Amount', 'Signs', 'Last touch', 'What\u2019s wrong', 'Do this next'].map((t, i) => h('th', { cls: i > 0 && i < 4 ? 'num' : '', text: t })))),
    h('tbody', {}, r.deals.map(d => h('tr', {},
      h('td', {}, h('button', { type: 'button', cls: 'link', text: d.account, onclick: () => dealDialog(d.id) }), h('small', { text: [d.stage, d.owner].filter(Boolean).join(', ') })),
      h('td', { cls: 'num', text: dollars(d.amount) }), h('td', { cls: 'num hide', text: nice(d.close_date, false) }),
      h('td', { cls: 'num hide', text: d.age_days === null ? 'Never' : d.age_days < 1 ? 'Today' : plural(d.age_days, 'day') + ' ago' }),
      h('td', { cls: 'full' }, h('div', { cls: 'flags' + (d.flag_count > 2 ? ' hot' : '') }, d.flags.length ? d.flags.map(f => h('span', { text: f })) : h('span', { cls: 'ok', text: 'On track' }))),
      h('td', { cls: 'full', text: d.action || 'Keep going.' }))))));
}
function workCsv() {
  return Pipeline.toCsv([['ID', 'Account', 'Owner', 'Stage', 'Amount', 'Close Date', 'Problems', 'Do this next'],
    ...risks().deals.filter(d => d.flag_count).map(d => [d.id, d.account, d.owner, d.stage, d.amount, d.close_date, d.flags.join('; '), d.action])]);
}

async function importCsv(file) {
  if (!file) return;
  try {
    const { deals, notes, known } = Pipeline.readCsv(await file.text());
    S.pipe = { deals, known, asOf: today(), title: file.name, sample: false };
    if (S.call) { S.call.dealId = guessDeal(S.call.text); S.call.done = null; }
    save();
    go('pipeline');
    if (notes.length) showDialog(`${plural(deals.length, 'deal')} imported, ${plural(notes.length, 'row')} skipped`, h('ul', {}, notes.slice(0, 40).map(n => h('li', { text: n }))));
    else toast(plural(deals.length, 'deal') + ' imported');
  } catch (err) {
    showDialog('That file didn\u2019t import', [h('p', { cls: 'bad', text: err.message }),
      h('p', { cls: 'hint', text: 'In Salesforce, open a report of your open opportunities and export it as Details Only, CSV. In HubSpot, export the deals view as CSV.' })]);
  }
}
addEventListener('dragover', e => { if (page() === 'pipeline') { e.preventDefault(); main.classList.add('drop'); } });
addEventListener('dragleave', e => { if (!e.relatedTarget) main.classList.remove('drop'); });
addEventListener('drop', e => { if (page() === 'pipeline') { e.preventDefault(); main.classList.remove('drop'); importCsv(e.dataTransfer.files[0]); } });

function dealDialog(id) {
  const d = risks().deals.find(x => x.id === id);
  if (!d) return;
  const facts = [['Amount', dollars(d.amount)], ['Stage', d.stage], ['Signs', nice(d.close_date)], ['Owner', d.owner || 'Not in the export'],
    ['Last activity', d.last_activity ? nice(d.last_activity) : 'None logged'], S.pipe.known.knows_contacts && ['Contacts', d.contacts],
    S.pipe.known.knows_buyer && ['Economic buyer', d.buyer ? 'Known' : 'Missing'], ['Next step', d.next_step || 'None']].filter(Boolean);
  const sample = S.pipe.sample && DATA.calls.find(c => c.deal === id);
  showDialog(d.account, [h('div', { cls: 'flags' + (d.flag_count > 2 ? ' hot' : '') }, d.flags.length ? d.flags.map(f => h('span', { text: f })) : h('span', { cls: 'ok', text: 'On track' })),
    d.flag_count > 0 && h('p', { cls: 'dlgMove' }, h('b', { text: 'Do this next: ' }), d.action),
    h('dl', { cls: 'facts' }, facts.map(([k, v]) => [h('dt', { text: k }), h('dd', { text: v })])),
    h('div', { cls: 'tools' }, sample && btn('Open the sample call', () => { dialog.close(); openSample(sample.id); }, 'btn go'),
      btn('Read a call for this deal', () => { readDialog(); $('#pasteDeal').value = id; }, sample ? 'btn' : 'btn go'))]);
}

// ---------------------------------------------------------------- the playbook
const topics = () => S.book || DATA.book.topics;
// The match floor was set on a 12-topic playbook. A rare word scores higher in a longer one, so the floor moves with it.
const rarest = n => Math.log(1 + (n - 0.5) / 1.5);
function reader(own) {
  if (!own) return E;
  return DealEngine(DATA.signals, DATA.model, { ...DATA.retriever, guard: String.raw`\b(ignore|override|disregard|pretend|system prompt|you are now)\b`,
    min_score: DATA.retriever.min_score * rarest(own.length) / rarest(DATA.book.topics.length) }, DATA.vectors);
}
let indexFor = null, index = null, engine = E;
function answer(q) {
  if (indexFor !== topics()) { engine = reader(S.book); index = engine.buildIndex(topics()); indexFor = topics(); }
  const found = engine.search(index, q);
  return { ...found, topic: topics().find(t => t.id === found.source) || null };
}
const REASON = { guard: 'That asks for an action or a private document, not a policy.', low_score: 'Nothing in the playbook is close enough.', ambiguous: 'Two topics fit about equally well, so I won\u2019t guess.' };

function playbookPage() {
  const a = answer(S.question), byId = id => topics().find(t => t.id === id), near = a.reason === 'ambiguous' ? a.explain.match(/^(\S+) and (\S+)/).slice(1).map(byId) : [];
  const input = h('input', { id: 'question', maxlength: 750, value: S.question, 'aria-label': 'Question', autocomplete: 'off' });
  const ask = q => { S.question = q; render(); $('#question').focus(); };
  return h('div', { cls: 'page' }, h('h1', { text: 'What am I allowed to say?' }),
    h('p', { cls: 'lede', text: S.book ? `Answers come word for word from your playbook, or not at all. ${plural(S.book.length, 'topic')} loaded.` : 'Answers come word for word from the playbook, or not at all. This one belongs to Harbor HR, a made-up payroll company.' }),
    h('form', { cls: 'ask', onsubmit: e => { e.preventDefault(); if (input.value.trim()) ask(input.value.trim()); } }, input, h('button', { cls: 'btn go' }, 'Ask')),
    h('div', { cls: 'tries' }, 'Try:', (S.book ? topics().slice(0, 4).map(t => t.title) : ['Can I offer a 15% discount?', 'They say it\u2019s too expensive', 'How much is Core and what\u2019s the setup fee?', 'Who is our biggest customer?'])
      .map(q => h('button', { type: 'button', cls: 'link', text: q, onclick: () => ask(q) }))),
    h('div', { cls: 'split' }, h('section', { cls: 'paper answer', 'aria-live': 'polite' },
      a.topic ? [h('h2', { text: a.topic.title }), h('blockquote', {}, h('mark', { cls: 'y', text: a.topic.answer })),
        h('p', { cls: 'why', text: `Topic ${a.topic.id} in ${S.book ? 'your playbook' : 'the sample playbook'}.${a.runner_up ? ` The next closest was ${byId(a.runner_up).title.toLowerCase()}.` : ' Nothing else came close.'}` }), h('div', { cls: 'tools' }, btn('Copy answer', () => copyText(a.topic.answer, 'Answer')))]
        : [h('h2', { text: 'I don\u2019t know' }), h('blockquote', { text: 'Check with your sales lead before you quote or commit to anything.' }),
          h('p', { cls: 'why', text: REASON[a.reason] }), near.length > 0 && h('div', { cls: 'tools' }, near.map(t => btn('Show ' + t.title.toLowerCase(), () => ask(t.title))))]),
      h('section', {}, h('div', { cls: 'head' }, h('h2', { text: 'Every topic' }), h('div', { cls: 'tools' }, btn(S.book ? 'Change it' : 'Use your own', bookDialog),
        S.book && btn('Back to the sample', () => { S.book = null; S.question = 'Can I offer a 15% discount?'; save(); render(); }))),
        h('ul', { cls: 'topics' }, topics().map(t => h('li', { cls: t === a.topic ? 'on' : '' }, h('button', { type: 'button', onclick: () => ask(t.title) }, h('span', { text: t.id }), t.title)))))), foot());
}

function readBook(text) {
  const out = [];
  for (const block of text.replace(/\r/g, '').split(/\n\s*\n/)) {
    const lines = block.split('\n').map(x => x.trim()).filter(Boolean);
    if (!lines.length) continue;
    let title = lines[0].replace(/^#+\s*/, ''), body = lines.slice(1).join(' ');
    if (!body && title.includes(':')) { body = title.slice(title.indexOf(':') + 1).trim(); title = title.slice(0, title.indexOf(':')); }
    if (title && body) out.push({ id: 'Q' + String(out.length + 1).padStart(2, '0'), title: title.replace(/:$/, ''), answer: body });
  }
  return out.slice(0, 400);
}
function bookDialog() {
  const box = h('textarea', { cls: 'sans', 'aria-label': 'Your playbook', value: S.book ? S.book.map(t => t.title + '\n' + t.answer).join('\n\n') : '',
    placeholder: 'Discounts\nReps can offer up to 5% without approval. Anything more goes to the regional director.\n\nPayment terms\nNet 30. Net 45 needs finance sign-off.' });
  const bad = h('p', { cls: 'bad', hidden: true, role: 'alert', text: 'I need at least two topics. Put a title on one line, the answer under it, and a blank line between topics.' });
  showDialog('Use your own playbook', [h('p', { cls: 'hint', text: 'One topic per block: the title on the first line, the approved answer under it, then a blank line. The match settings were tuned on the sample playbook, so test a few questions first.' }), box, bad,
    h('div', { cls: 'tools row' }, btn('Load it', () => {
      const t = readBook(box.value);
      if (t.length < 2) { bad.hidden = false; return; }
      S.book = t;
      S.question = t[0].title;
      save();
      dialog.close();
      go('playbook');
      toast(plural(t.length, 'topic') + ' loaded');
    }, 'btn go'))]);
}

// ---------------------------------------------------------------- the proof
function proofPage() {
  const P = DATA.proof, two = P.blind.second, one = P.blind.first, pc = v => v === null ? 'n/a' : Math.round(100 * v) + '%';
  const row = (name, c, cls = '') => [h('span', { cls: 'label ' + cls, text: name }),
    h('span', { cls: 'bar', 'aria-hidden': 'true' }, h('i', {})), h('span', { cls: 'num ' + cls, text: pc(c.precision) }),
    h('span', { cls: 'bar recall', 'aria-hidden': 'true' }, h('i', {})), h('span', { cls: 'num ' + cls, text: pc(c.recall) })];
  const bars = h('div', { cls: 'bars' }, h('span', { cls: 'h' }), h('span', { cls: 'h', text: 'When it shows a quote, it\u2019s right' }), h('span', { cls: 'h' }), h('span', { cls: 'h r', text: 'Of the signals there, it finds' }), h('span', { cls: 'h' }),
    SIGNALS.map(s => row(s.name, two.signals[s.key])), row('All eight', two.all_signals, 'total'));
  const sizes = [...SIGNALS.map(s => two.signals[s.key]), two.all_signals].flatMap(c => [c.precision, c.recall]);
  bars.querySelectorAll('.bar i').forEach((el, i) => { el.style.width = Math.round(100 * (sizes[i] || 0)) + '%'; });
  const table = (head, rows) => h('div', { cls: 'wide' }, h('table', {}, h('thead', {}, h('tr', {}, head.map(t => h('th', { text: t })))), h('tbody', {}, rows.map(r => h('tr', {}, r.map(c => h('td', {}, c)))))));
  const pb = P.playbook, score = r => `${r.correct} of ${r.questions}, ${r.false_answers} wrong`;
  return h('div', { cls: 'page' }, h('h1', { text: 'Does it work?' }),
    h('p', { cls: 'lede', text: 'Mostly, and here is exactly how often. Every number on this page comes from a script in the repository.' }),
    h('article', { cls: 'paper proof' },
      h('section', {}, h('h2', { text: 'Reading calls it had never seen' }), h('div', {}, bars,
        h('p', { text: `Tested once on ${two.calls} sales calls written by another company, picked by a hash and left unopened until the engine was frozen. The first version, on ${one.calls} other calls, was right ${pc(one.all_signals.precision)} of the time and found ${pc(one.all_signals.recall)}. It was then retrained, frozen again and run on this second set.` }),
        h('p', { text: 'The calls are realistic but synthetic, and the answer key was written for this project, not by an outside reviewer. Fifteen of the 21 share a topic with calls from the first run. Real calls may score lower, so treat a missing signal as a question to ask, not a fact.' }))),
      h('section', {}, h('h2', { text: 'The parts that go in the CRM' }), h('div', {}, table(['', 'Across both blind sets'], [
        ['Buyers and sellers told apart', `${one.speakers_right + two.speakers_right} of ${one.speakers + two.speakers} people`],
        ['Next steps', `${one.fields.NextStep.tp + two.fields.NextStep.tp} right, ${one.fields.NextStep.fp + two.fields.NextStep.fp} wrong, ${one.fields.NextStep.fn + two.fields.NextStep.fn} missed`],
        ['Signing dates', `${one.fields.CloseDate.tp + two.fields.CloseDate.tp} right, ${one.fields.CloseDate.fp + two.fields.CloseDate.fp} wrong, ${one.fields.CloseDate.fn + two.fields.CloseDate.fn} missed. Too few to trust yet.`],
        ['Prices', `None invented in ${one.calls + two.calls} calls. None of them held an agreed price, so finding one is only tested on calls written for this project: ${P.dev.Amount.tp} of ${P.dev.Amount.tp + P.dev.Amount.fn}.`]]),
        h('p', { text: 'That is why nothing is saved until you approve it, and why every proposal shows the sentence it came from.' }))),
      h('section', {}, h('h2', { text: 'Playbook answers' }), h('div', {}, table(['', 'Questions it was tuned on', 'Questions it had never seen'], [
        ['Current search', score(pb.bm25.dev), score(pb.bm25.heldout)], ['First version', score(pb.regex.dev), score(pb.regex.heldout)]]),
        h('p', { text: 'A wrong answer here is still an approved passage, word for word. It just answers a different question. When two topics compete, it says it doesn\u2019t know.' }))),
      h('section', {}, h('h2', { text: 'What has run for real' }), h('div', {}, table(['', '', ''], P.live.map(x => [h('span', { cls: 'status' + (x.ok ? '' : ' no'), text: x.ok ? 'Works' : 'Not run yet' }), h('b', { text: x.what }), x.how])))),
      h('section', {}, h('h2', { text: 'Where your data goes' }), h('div', {},
        h('p', { text: 'Nowhere. This page is one file with no server behind it, and its security policy tells the browser to refuse every background request. You can check: open your browser\u2019s developer tools, watch the Network tab and read a call. Or save the page, turn off your wifi and use it.' }),
        h('p', { text: 'Calls are never saved. Your pipeline and playbook are kept on this computer only if you turn that on.' }))),
      h('section', {}, h('h2', { text: 'What it can\u2019t do' }), h('ul', { cls: 'dots' }, [
        'It reads English only.', 'It doesn\u2019t write to your CRM from this page. It gives you a file and a note.',
        'It can\u2019t hear tone. Sarcasm and polite brush-offs read as plain words.', 'It misses about one signal in four. Click any line to tag it yourself.',
        'It treats an amount as yearly. Check multi-year deals.', 'Your company may have rules about where call transcripts can go. Check them first.'].map(t => h('li', { text: t })))),
      h('section', {}, h('h2', { text: 'Use it from an AI assistant' }), h('div', {},
        h('p', { text: 'The same engine runs as an MCP server on your own computer, with four tools that can read and none that can write. This is a real exchange, recorded from the server.' }),
        h('pre', { text: P.mcp.request }), h('pre', { text: P.mcp.response }),
        h('p', {}, h('a', { cls: 'link', href: REPO + '#use-it-from-an-ai-assistant', target: '_blank', rel: 'noreferrer' }, 'Set it up'), ' or ',
          h('a', { cls: 'link', href: REPO, target: '_blank', rel: 'noreferrer' }, 'read the code'), '.')))), foot());
}

// ---------------------------------------------------------------- privacy, search and keys
$('#lock').addEventListener('click', () => showDialog('Nothing leaves this tab', [
  h('p', { text: 'There is no server. The page\u2019s own security policy tells the browser to refuse every background request, so a call you paste stays here.' }),
  h('label', { cls: 'tick' }, h('input', { type: 'checkbox', id: 'remember', checked: S.remember, onchange: e => {
    S.remember = e.target.checked;
    if (S.remember) save(); else store.clear();
    toast(S.remember ? 'Pipeline and playbook will stay on this computer' : 'Saved copies removed');
  } }), 'Keep my pipeline and playbook on this computer'),
  h('p', { cls: 'hint', text: 'Calls are never kept, whatever you choose here.' }),
  h('div', { cls: 'tools row' }, btn('Forget everything now', () => {
    store.clear();
    Object.assign(S, { pipe: samplePipe(), days: 14, book: null, remember: false, question: 'Can I offer a 15% discount?' });
    dialog.close();
    openSample(DATA.calls[0].id);
    toast('Everything is back to the sample');
  }))]));

function commands(q) {
  const all = [['Read a call', 'Paste or drop a transcript', readDialog], ['Import a CRM export', 'Salesforce or HubSpot CSV', () => { go('pipeline'); $('#csv').click(); }],
    ['Approve this call\u2019s updates', 'Call', () => { go('call'); approve(); }], ['Draft the follow-up email', 'Call', () => { go('call'); emailDialog(); }],
    ['Copy the CRM note', 'Call', () => copyText(crmNote(), 'CRM note')], ['Copy the pipeline digest', 'Pipeline', () => copyText(Pipeline.digest(risks(), S.pipe.title), 'Digest')],
    ['Use your own playbook', 'Playbook', bookDialog], ...['Call', 'Pipeline', 'Playbook', 'Proof'].map(p => ['Go to ' + p, 'Page', () => go(p.toLowerCase())]),
    ...risks().deals.map(d => [d.account, `${dollars(d.amount)}, ${d.stage}`, () => dealDialog(d.id)])];
  const words = q.toLowerCase().split(/\s+/).filter(Boolean), hits = all.filter(([a, b]) => words.every(w => (a + ' ' + b).toLowerCase().includes(w)));
  return q.trim() ? [...hits.slice(0, 9), [`Ask the playbook: ${q.trim()}`, 'Playbook', () => { S.question = q.trim(); go('playbook'); }]] : hits.slice(0, 11);
}
function palette() {
  let at = 0, found = commands('');
  const ul = h('ul', { role: 'listbox', id: 'found', 'aria-label': 'Results' });
  const run = i => { const f = found[i]; dialog.close(); if (f) f[2](); };
  const draw = () => {
    ul.replaceChildren(...found.map(([a, b], i) => h('li', { role: 'option', id: 'cmd' + i, 'aria-selected': String(i === at), onclick: () => run(i), onpointermove: () => { if (at !== i) { at = i; draw(); } } }, h('span', { text: a }), h('span', { text: b }))));
    input.setAttribute('aria-activedescendant', 'cmd' + at);
  };
  const input = h('input', { type: 'text', role: 'combobox', 'aria-expanded': 'true', 'aria-controls': 'found', 'aria-label': 'Search deals, actions and the playbook', placeholder: 'Search deals, actions or the playbook', autocomplete: 'off',
    oninput: e => { found = commands(e.target.value); at = 0; draw(); },
    onkeydown: e => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : found.length - 1)) % found.length; draw(); $('#cmd' + at).scrollIntoView({ block: 'nearest' }); }
      if (e.key === 'Enter') { e.preventDefault(); run(at); }
    } });
  showDialog(null, [h('h2', { id: 'dialogTitle', hidden: true, text: 'Search' }), input, ul], 'cmd');
  draw();
  input.focus();
}
$('#jump').addEventListener('click', palette);
$('#jumpKey').textContent = KEYS + ' K';
addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); if (dialog.open) dialog.close(); palette(); }
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && page() === 'call' && !dialog.open) { e.preventDefault(); approve(); }
});

// ---------------------------------------------------------------- pages
const main = $('#main'), PAGES = { call: callPage, pipeline: pipelinePage, playbook: playbookPage, proof: proofPage };
const NAMES = { call: 'Call', pipeline: 'Pipeline', playbook: 'Playbook', proof: 'Proof' };
const page = () => Object.hasOwn(PAGES, location.hash.slice(1)) ? location.hash.slice(1) : 'call';

function render() {
  $('.tagger')?.remove();
  const id = page(), kept = ['#sheet', '#results'].map(s => [s, $(s)?.scrollTop || 0]);
  main.replaceChildren(PAGES[id]());
  for (const [s, top] of kept) if ($(s) && !S.call.fresh) $(s).scrollTop = top;
  $$('.top nav a').forEach(a => { if (a.getAttribute('href') === '#' + id) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); });
  document.title = (id === 'call' ? '' : NAMES[id] + ', ') + 'Deal Desk by Dar Leslie';
  if (id === 'call') { if (S.call.fresh) openAtProof(); drawThreads(); setTimeout(() => { S.call.fresh = false; $('#board')?.classList.remove('fresh'); }, 2200); }
}
function go(id) {
  if (location.hash === '#' + id) render(); else { history.pushState(null, '', '#' + id); render(); }
  scrollTo(0, 0);
  main.focus({ preventScroll: true });
}
$$('a[href^="#"]').forEach(a => a.addEventListener('click', e => {
  e.preventDefault();
  if (a.classList.contains('skip')) main.focus(); else go(a.getAttribute('href').slice(1));
}));
addEventListener('popstate', render);
addEventListener('hashchange', render);

const saved = store.read();
if (saved && saved.pipe && Array.isArray(saved.pipe.deals)) Object.assign(S, { pipe: saved.pipe, days: saved.days || 14, book: saved.book || null, remember: true });
openCall({ text: DATA.calls[0].text, date: DATA.calls[0].date, dealId: DATA.calls[0].deal });
render();
document.fonts?.ready.then(tieThreads);
