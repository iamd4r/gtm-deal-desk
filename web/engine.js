"use strict";
// The reading and scoring behind Deal Desk. No page code, no network, no storage.
// A line-for-line port of desk/calls.py, desk/retriever.py and desk/pipeline.py.
// tests/parity.test.cjs compares both languages on every call and pipeline in the repository.
function DealEngine(RULES, MODEL, RETRIEVER, VECTORS) {
  const rx = p => new RegExp(p, 'gi');
  const has = (re, s) => { re.lastIndex = 0; return re.test(s); };
  const find = (re, s) => { re.lastIndex = 0; return re.exec(s); };
  const all = (re, s) => { re.lastIndex = 0; return [...s.matchAll(re)]; };
  const swap = (re, s, to) => { re.lastIndex = 0; return s.replace(re, to); };
  const split = s => s.trim() ? s.trim().split(/\s+/) : [];
  const unique = xs => [...new Set(xs)];
  const MONTHS = 'january february march april may june july august september october november december'.split(' ');
  const DAYS = 'monday tuesday wednesday thursday friday saturday sunday'.split(' ');
  const NOT_NAMES = new Set(['call', 'calls', 'participants', 'participant', 'attendees', 'type', 'date', 'time', 'topic',
    'subject', 'title', 'duration', 'location', 'note', 'notes', 'summary', 'agenda', 'recording', 'meeting', 'present',
    'stage', 'account', 'company', 'opportunity', 're', 'from', 'to', 'cc', 'next step', 'next steps', 'action items',
    'webvtt', 'http', 'https', 'pricing', 'budget', 'status', 'context', 'goal', 'goals', 'background']);

  // ---------------------------------------------------------------- transcript formats
  const CLOCK = String.raw`\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:\s?[AaPp][Mm])?`;
  const NAME = String.raw`[A-Z][A-Za-z0-9.'\-]*(?: (?:[A-Z0-9][A-Za-z0-9.'\-]*|de|da|van|von|la|del|der))*`;
  const ONLY_CLOCK = new RegExp(`^(?:${CLOCK})$`);
  const ONLY_NAME = new RegExp(`^(?:${NAME})$`);
  const INLINE = new RegExp(String.raw`^(?:[\[(]?(${CLOCK})[\])]?\s*[|\-]?\s*)?(${NAME})(?:\s*\(([^()]*)\))?(?:\s*[\[(](${CLOCK})[\])])?\s*:\s+(\S.*)$`);
  const TIME_NAME = new RegExp(String.raw`^[\[(]?(${CLOCK})[\])]?\s*[|\-]?\s*(${NAME})(?:\s*\(([^()]*)\))?$`);
  const NAME_TIME = new RegExp(String.raw`^(${NAME})(?:\s*\(([^()]*)\))?\s*[|\-]?\s*[\[(]?(${CLOCK})[\])]?$`);
  const VOICE = /<v(?:\.[^ >]*)? ([^>]+)>/;
  const ROLE_WORD = /^(?:prospect|customer|buyer|client|lead|rep|seller|vendor|ae|csm|coordinator|manager|director|owner)$/i;

  // Straighten quotes and spaces. Nothing else about the call changes.
  function tidy(text) {
    for (const [a, b] of [['\ufeff', ''], ['\r\n', '\n'], ['\r', '\n'], ['\u200b', ''], ['\u2019', "'"], ['\u2018', "'"],
      ['\u201c', '"'], ['\u201d', '"'], ['\t', ' ']]) text = text.split(a).join(b);
    return text.replace(/[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\x0b\x0c\x1c-\x1f\x85]/g, ' ');
  }
  const turn = (speaker, note, time, text) => ({ speaker, note: note || '', time: time || '', text });

  // WebVTT and SRT from Zoom, Teams and Meet. One speaker's captions are joined back together.
  function captions(lines) {
    const turns = [];
    let time = '';
    lines.forEach((line, i) => {
      if (line.includes('-->')) { time = line.split('-->')[0].trim().split('.')[0].split(',')[0]; return; }
      if (!line || /^(?:WEBVTT|NOTE|Kind:|Language:)/.test(line)) return;
      if (/^\d+$/.test(line) && i + 1 < lines.length && lines[i + 1].includes('-->')) return;
      const voice = VOICE.exec(line), inline = INLINE.exec(line), last = turns[turns.length - 1];
      let speaker, note = '', words;
      if (voice) { speaker = voice[1].trim(); words = line.replace(/<[^>]*>/g, '').trim(); }
      else if (inline) { speaker = inline[2]; note = inline[3]; words = inline[5]; }
      else { speaker = last ? last.speaker : 'Speaker'; words = line; }
      if (last && last.speaker === speaker) last.text += ' ' + words;
      else turns.push(turn(speaker, note, time, words));
    });
    return turns;
  }

  // "Prospect (Ravi, Ops Lead)" is Ravi. The role moves into the note.
  function realNames(turns) {
    for (const t of turns) {
      const at = t.note.indexOf(','), first = (at < 0 ? t.note : t.note.slice(0, at)).trim();
      const rest = at < 0 ? '' : t.note.slice(at + 1).trim();
      if (ROLE_WORD.test(t.speaker) && ONLY_NAME.test(first)) {
        t.note = t.speaker + (rest ? ', ' + rest : '');
        t.speaker = first;
      }
    }
    return turns;
  }

  // Turn any common transcript layout into turns, and keep the header for its clues.
  function parse(text) {
    const lines = tidy(text).split('\n').map(x => x.trim()).filter(x => !ONLY_CLOCK.test(x));
    if (lines.some(x => x.includes('-->'))) return { format: 'captions', header: '', turns: captions(lines), labelled: true };
    const filled = lines.filter(Boolean);
    if (filled.filter(x => TIME_NAME.test(x) || NAME_TIME.test(x)).length >= 2) {
      const turns = [], header = [];
      for (const line of filled) {
        const a = TIME_NAME.exec(line), b = NAME_TIME.exec(line), last = turns[turns.length - 1];
        if (a) turns.push(turn(a[2], a[3], a[1], ''));
        else if (b) turns.push(turn(b[1], b[2], b[3], ''));
        else if (last) last.text = (last.text + ' ' + line).trim();
        else header.push(line);
      }
      return { format: 'name above', header: header.join(' '), turns: turns.filter(t => t.text), labelled: true };
    }
    return byLabel(lines, filled);
  }

  // "Name: words", with or without times, on one line or wrapped over several.
  function byLabel(lines, filled) {
    const seen = new Map();
    let labelled = 0;
    for (const line of filled) {
      const m = INLINE.exec(line);
      if (m && !NOT_NAMES.has(m[2].toLowerCase())) { seen.set(m[2], (seen.get(m[2]) || 0) + 1); labelled++; }
    }
    const onePerLine = labelled >= 0.85 * filled.length;
    const turns = [], header = [];
    let afterBlank = true;
    for (const line of lines) {
      if (!line) { afterBlank = true; continue; }
      const m = INLINE.exec(line), name = m ? m[2] : null;
      if (name && !NOT_NAMES.has(name.toLowerCase()) && (seen.get(name) > 1 || afterBlank || onePerLine)) {
        turns.push(turn(name, m[3], m[1] || m[4], m[5]));
      } else if (turns.length) turns[turns.length - 1].text += ' ' + line;
      else header.push(line);
      afterBlank = false;
    }
    if (turns.length >= 2) return { format: 'name first', header: header.join(' '), turns: realNames(turns), labelled: true };
    const bullet = /^[-*\u2022]\s+/, bullets = filled.filter(x => bullet.test(x));
    const rows = (bullets.length ? bullets : filled).map(x => x.replace(bullet, ''));
    return { format: 'notes', header: (bullets.length ? filled.filter(x => !bullets.includes(x)) : []).join(' '),
      turns: rows.map(r => turn('Notes', '', '', r)), labelled: false };
  }

  // ---------------------------------------------------------------- who is on our side
  const OWN_ROLE = rx(RULES.own_role), THEIR_ROLE = rx(RULES.their_role);
  const OWN_TALK = RULES.own_talk.map(([p, w]) => [rx(p), w]);
  const THEIR_TALK = RULES.their_talk.map(([p, w]) => [rx(p), w]);
  const COLLEAGUE = rx(String.raw`\b(?:our|my) (?:solutions?|sales|technical|implementation|product|account|colleague|teammate|manager|se|engineer)\b`);

  function samePerson(x, y) {
    const a = split(x.toLowerCase()), b = split(y.toLowerCase());
    return a.join(' ') === b.join(' ') || (a.length === 1 && b.includes(a[0])) || (b.length === 1 && a.includes(b[0]));
  }

  // Best guess at the selling side. The header and labels decide; talk habits only break ties.
  function guessOurs(parsed) {
    const names = unique(parsed.turns.map(t => t.speaker));
    if (!parsed.labelled || names.length < 2) return [];
    const sure = new Map(), header = parsed.header;
    for (const m of header.matchAll(new RegExp(`(${NAME}) \\(([^()]*)\\)`, 'g'))) {
      for (const n of names) if (samePerson(n, m[1])) sure.set(n, has(OWN_ROLE, m[2]));
    }
    const rep = new RegExp(`\\b(?:[Rr]ep|AE|CSM|SE|[Ss]eller): (${NAME})`).exec(header);
    for (const n of names) if (rep && samePerson(n, rep[1])) sure.set(n, true);
    for (const t of parsed.turns) {
      for (const label of [t.speaker, t.note]) {
        if (has(OWN_ROLE, label)) sure.set(t.speaker, true);
        else if (has(THEIR_ROLE, label)) sure.set(t.speaker, false);
      }
    }
    if ([...sure.values()].some(Boolean)) {
      const ours = names.filter(n => sure.get(n));
      return ours.length < names.length ? ours : ours.slice(0, 1);
    }
    const score = new Map();
    for (const n of names) {
      const said = parsed.turns.filter(t => t.speaker === n).map(t => t.text);
      let own = 0, their = 0;
      for (const s of said) for (const [p, w] of OWN_TALK) if (has(p, s)) own += w;
      for (const s of said) for (const [p, w] of THEIR_TALK) if (has(p, s)) their += w;
      let points = own - their;
      points += 3 * said.reduce((k, s) => k + s.split('?').length - 1, 0) / said.length;
      score.set(n, points / Math.sqrt(said.length) + (n === names[0] ? 0.5 : 0) - (sure.get(n) === false ? 9 : 0));
    }
    const best = names.reduce((a, b) => score.get(b) > score.get(a) ? b : a);
    const notes = new Map();
    for (const t of parsed.turns) if (t.note) notes.set(t.speaker, t.note);
    const ours = names.filter(n => n === best || (notes.get(n) && notes.get(n) === notes.get(best)));
    for (const t of parsed.turns) { // "I've got Dana on, she's our solutions engineer."
      if (t.speaker !== best) continue;
      for (const [a, b] of sentences(t.text)) {
        const s = t.text.slice(a, b);
        if (has(COLLEAGUE, s)) ours.push(...names.filter(n => !ours.includes(n)
          && new RegExp('\\b' + split(n)[0].replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\b').test(s)));
      }
    }
    return ours.length < names.length ? ours : [best];
  }

  // ---------------------------------------------------------------- sentences and clauses
  const ABBREV = /\b(?:Dr|Mr|Mrs|Ms|St|Inc|Co|vs|No|Jr|Sr|e\.g|i\.e)\.$/;

  function sentences(text) {
    const out = [];
    let start = 0;
    for (const m of text.matchAll(/[.!?]["')]*\s+(?=[A-Z0-9"'$(])/g)) {
      if (ABBREV.test(text.slice(start, m.index + 1))) continue;
      out.push([start, m.index + m[0].trimEnd().length]);
      start = m.index + m[0].length;
    }
    if (start < text.length) out.push([start, text.length]);
    return out;
  }

  function clauses(text, start, end) {
    const out = [];
    let at = start;
    for (const m of text.slice(start, end).matchAll(/[,;] |\s(?=(?:and|but|then|as long as|so) )/g)) {
      out.push([at, start + m.index]);
      at = start + m.index + m[0].length;
    }
    out.push([at, end]);
    return out.filter(([a, b]) => b > a);
  }

  // ---------------------------------------------------------------- money
  const UNITS = Object.fromEntries('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ').map((w, i) => [w, i]));
  const TENS = Object.fromEntries('twenty thirty forty fifty sixty seventy eighty ninety'.split(' ').map((w, i) => [w, 10 * (i + 2)]));
  const SCALES = { hundred: 100, thousand: 1000, grand: 1000, million: 1000000 };
  const WORD = [...Object.keys(UNITS), ...Object.keys(TENS), ...Object.keys(SCALES)].join('|');
  const SPELLED = rx(String.raw`\b(?:a )?(?:${WORD})(?:[ -](?:and )?(?:${WORD}))+\b`);
  const DOLLARS = rx(String.raw`[$\u00a3\u20ac]\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(?!,?\d)(?:\s?(k|thousand|grand|million|m)\b)?`);
  const SCALED = rx(String.raw`(?<![\d$,.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s?(k|thousand|grand|million)\b`);
  const GROUPED = rx(String.raw`(?<![\d$,.])(\d{1,3}(?:,\d{3})+)(?![\d,]*\d)`);
  const SHORT = rx(String.raw`(?<![\d$,.:/])(\d{2,3})(?:\.(5)| and a (half))?(?= (?:for year one|a year|per year|annually))`);
  const YEARLY = rx(String.raw`\b(?:a year|per year|annual(?:ly)?|yearly|for the year|(?:for )?year one|first year|each year)\b|/\s?(?:yr|year)\b`);
  const MONTHLY = rx(String.raw`\b(?:a month|per month|monthly|each month)\b|/\s?mo(?:nth)?\b`);
  const PER_HEAD = rx(String.raw`\bper (?:employee|user|seat|head|person)\b|\bpepm\b`);
  const PRICE_WORD = rx(String.raw`\b(?:price|quote|proposal|number|figure|total|deal|contract|agreed|approved)\b`);
  const AGREE = rx(RULES.agree), AGREE_OPEN = rx(RULES.agree_open), ACCEPT = rx(RULES.accept);
  const PRICE_NO = rx(RULES.price_no), HEDGE = rx(RULES.hedge_before);
  const WHY_NOT = RULES.price_not_reason.map(([p, why]) => [rx(p), why]);
  const CORRECTION = rx(RULES.correction), AFFIRM = rx(RULES.affirm), MULTI_YEAR = rx(RULES.multi_year);

  function spelled(words) {
    let total = 0, part = 0;
    for (const w of words.toLowerCase().match(/[a-z]+/g) || []) {
      if (Object.hasOwn(UNITS, w)) part += UNITS[w];
      else if (Object.hasOwn(TENS, w)) part += TENS[w];
      else if (w === 'hundred') part = Math.max(part, 1) * 100;
      else if (Object.hasOwn(SCALES, w)) { total += Math.max(part, 1) * SCALES[w]; part = 0; }
      else if (w !== 'and' && w !== 'a') return 0;
    }
    return total + part;
  }

  function number(whole, decimals, scale) {
    const size = { k: 1000, m: 1000000, ...SCALES }[(scale || '').toLowerCase()] || 1;
    return Math.floor((Number(whole.replaceAll(',', '')) * 1000 + Number(((decimals || '').slice(0, 3) + '000').slice(0, 3))) * size / 1000);
  }

  // Distance from a range to the closest match, preferring one that follows it.
  function nearest(pattern, text, start, end) {
    let best = null;
    for (const m of all(pattern, text)) {
      const a = m.index, b = m.index + m[0].length;
      if (a < end && b > start) continue; // "end of next month" is not a mention of something ending.
      const gap = a >= end ? a - end : start - b + 6;
      if (best === null || gap < best) best = gap;
    }
    return best;
  }

  function money(text, start, end) {
    const s = text.slice(start, end), found = [];
    const add = (m, value, short) => found.push([m.index, m.index + m[0].length, value, short]);
    for (const m of all(DOLLARS, s)) add(m, number(m[1], m[2], m[3]), false);
    for (const m of all(SCALED, s)) add(m, number(m[1], m[2], m[3]), false);
    const priced = has(YEARLY, s) || has(MONTHLY, s) || has(PRICE_WORD, s);
    for (const m of all(GROUPED, s)) if (priced) add(m, number(m[1], null, null), false);
    for (const m of all(SPELLED, s)) if (spelled(m[0]) >= 1000 && priced) add(m, spelled(m[0]), false);
    for (const m of all(SHORT, s)) add(m, Number(m[1]) * 1000 + (m[2] || m[3] ? 500 : 0), true);
    found.sort((x, y) => x[0] - y[0] || x[1] - y[1] || x[2] - y[2] || x[3] - y[3]);
    const out = [];
    for (const [a, b, value, short] of found) {
      if (value <= 0 || (out.length && a < out[out.length - 1].end - start)) continue;
      const year = nearest(YEARLY, s, a, b), month = nearest(MONTHLY, s, a, b);
      let period = null;
      if (year !== null && (month === null || year < month)) period = 'year';
      else if (month !== null) period = 'month';
      if (has(PER_HEAD, s.slice(b, b + 40))) period = 'head';
      out.push({ start: start + a, end: start + b, value, short, period, hedged: has(HEDGE, s.slice(0, a)) });
    }
    return out;
  }

  const NODDED = 'You said it and they said yes. Get it in writing.', IGNORED = 'You said it. They never confirmed it.';

  // The annual price a buyer agreed to, plus every number that did not qualify and why.
  function findAmount(turns) {
    let agreed = [], heard = [];
    const said = new Set();
    turns.forEach((t, i) => {
      const opener = has(AGREE_OPEN, t.text);
      sentences(t.text).forEach(([a, b], n) => {
        const s = t.text.slice(a, b);
        for (const m of money(t.text, a, b)) {
          const item = { ...m, turn: i + 1, quote: s };
          if (t.ours) {
            said.add(m.value);
            const after = turns[i + 1];
            if (m.period !== 'head' && m.value >= 1000 && !m.short) {
              heard.push({ ...item, why: after && !after.ours && has(AFFIRM, after.text) ? NODDED : IGNORED });
            }
            continue;
          }
          if (m.period === null) {
            const near = turns.slice(i + 1, i + 3).map(x => x.text);
            if (near.some(x => has(YEARLY, x)) && !near.some(x => has(MONTHLY, x))) item.period = 'year';
          }
          if (m.short) {
            const terms = money(t.text, 0, t.text.length).filter(x => !x.short);
            if (!said.has(m.value) && !terms.some(x => x.value === 2 * m.value || x.value === 3 * m.value)) {
              heard.push({ ...item, why: 'Shorthand. Confirm the full number.' });
              continue;
            }
          }
          const why = (WHY_NOT.find(([p]) => has(p, s)) || [])[1];
          const yes = has(AGREE, s) || (opener && n > 0) || (opener && has(AGREE, t.text.slice(0, b)));
          if (item.period === 'month') heard.push({ ...item, why: 'A monthly price, not an annual one.' });
          else if (item.period === 'head') heard.push({ ...item, why: 'A price per person, not the total.' });
          else if (item.period === null && (has(MULTI_YEAR, s) || agreed.some(x => m.value === 2 * x.value || m.value === 3 * x.value))) {
            heard.push({ ...item, why: 'The total over the full term, not one year.' });
          } else if (m.hedged) heard.push({ ...item, why: why || 'A rough figure, not a commitment.' });
          else if (yes && !(why || has(PRICE_NO, s))) agreed.push(item);
          else heard.push({ ...item, why: why || 'Mentioned, but nobody agreed to it.', open: item.period === 'year' && !why });
        }
      });
    });
    if (!agreed.length) agreed = laterYes(turns, heard);
    if (!agreed.length) return [null, heard];
    const values = unique(agreed.map(x => x.value));
    let last = agreed[agreed.length - 1];
    if (values.length > 1) {
      const first = agreed[0], fixed = has(CORRECTION, turns[last.turn - 1].text);
      if (!fixed || last.turn === first.turn) {
        if (last.turn !== first.turn || !has(YEARLY, first.quote)) {
          return [null, heard.concat(agreed.map(x => ({ ...x, why: 'Two different prices were agreed. Ask which one stands.' })))];
        }
        last = first;
      } else heard = heard.concat(agreed.filter(x => x.value !== last.value).map(x => ({ ...x, why: 'Replaced later in the call.' })));
    }
    let note = last.period === 'year' ? '' : 'No period given. Check that it is per year.';
    if (last.short) note = 'They used shorthand. Check the full number.';
    return [{ value: String(last.value), turn: last.turn, start: last.start, end: last.end, quote: last.quote, note },
      heard.filter(h => h.value !== last.value)];
  }

  // "So that's $66,000 a year" ... "Then we have a deal." The buyer named the number, then took it.
  function laterYes(turns, heard) {
    const named = heard.filter(h => h.open);
    if (!named.length) return [];
    for (let i = 0; i < turns.length; i++) {
      const t = turns[i];
      if (t.ours || !has(ACCEPT, t.text) || /\bnot\b|n't/i.test(t.text)) continue;
      const before = named.filter(h => h.turn <= i + 1);
      if (before.length) return [before[before.length - 1]];
    }
    return [];
  }

  // ---------------------------------------------------------------- dates, as whole days since 1970
  const MONTH = MONTHS.join('|') + '|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec', DAY = DAYS.join('|');
  const WHEN = rx([
    String.raw`\b(\d{4})-(\d{2})-(\d{2})\b`,
    String.raw`\b(${MONTH})\.? (\d{1,2})(?:st|nd|rd|th)?\b(?:,? (\d{4})\b)?`,
    String.raw`\b(\d{1,2})(?:st|nd|rd|th)? (?:of )?(${MONTH})\b(?:,? (\d{4})\b)?`,
    String.raw`(?<![\d$/])(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?(?![\d/])`,
    String.raw`\bthe (\d{1,2})(?:st|nd|rd|th)\b(?! (?:quarter|half|one|time|floor|call|meeting|phase|year))`,
    String.raw`\bend of (the |this |next )?(month|quarter|year|week)\b|\b(month|year)[- ]end\b`,
    String.raw`\bend of (${MONTH}|q[1-4])\b`,
    String.raw`\b(next |this |on |by )?(${DAY})\b`,
    String.raw`\b(today|tonight|this afternoon|tomorrow)\b`].join('|'));
  const SIGN = rx(RULES.sign), SIGN_NO = rx(RULES.sign_no), SIGN_IF = rx(RULES.sign_if_cheaper), OTHER = rx(RULES.date_other);
  const monthNumber = w => MONTHS.findIndex(m => m.slice(0, 3) === w.toLowerCase().slice(0, 3)) + 1;

  function real(y, m, d) {
    const ms = Date.UTC(y, m - 1, d), back = new Date(ms);
    return y >= 1 && back.getUTCFullYear() === y && back.getUTCMonth() === m - 1 && back.getUTCDate() === d ? ms / 864e5 : null;
  }
  const iso = day => day === null || day === undefined ? null : new Date(day * 864e5).toISOString().slice(0, 10);
  const parts = day => { const d = new Date(day * 864e5); return [d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate()]; };
  const weekday = day => (new Date(day * 864e5).getUTCDay() + 6) % 7;
  const monthEnd = (y, m) => Date.UTC(y, m, 1) / 864e5 - 1;
  function fromIso(s) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || '');
    return m ? real(+m[1], +m[2], +m[3]) : null;
  }

  function upcoming(call, m, d) {
    const y = parts(call)[0];
    for (const year of [y, y + 1]) {
      const day = real(year, m, d);
      if (day !== null && day >= call - 7) return day;
    }
    return null;
  }

  // One WHEN match -> [day or null, worked out from the call date].
  function resolve(m, call, context) {
    const g = m.slice(1);
    if (g[0]) return [real(+g[0], +g[1], +g[2]), false];
    if (g[3] || g[7]) {
      const [mon, day, year] = g[3] ? [g[3], g[4], g[5]] : [g[7], g[6], g[8]];
      if (year) return [real(+year, monthNumber(mon), +day), false];
      return [call !== null ? upcoming(call, monthNumber(mon), +day) : null, true];
    }
    if (g[9]) {
      if (g[11]) return [real(+g[11] + (g[11].length === 2 ? 2000 : 0), +g[9], +g[10]), false];
      return [call !== null && +g[9] >= 1 && +g[9] <= 12 ? upcoming(call, +g[9], +g[10]) : null, true];
    }
    if (call === null) return [null, true];
    const [cy, cm, cd] = parts(call);
    if (g[12]) {
      const day = +g[12];
      if (context !== null) {
        const [y, mo] = parts(context), same = real(y, mo, day);
        if (same !== null && same >= call) return [same, true];
      }
      if (day >= cd) return [real(cy, cm, day), true];
      return [real(cy + Math.floor(cm / 12), cm % 12 + 1, day), true];
    }
    if (g[14] || g[15]) {
      const unit = (g[14] || g[15]).toLowerCase(), ahead = (g[13] || '').trim().toLowerCase() === 'next' ? 1 : 0;
      if (unit === 'month') return [monthEnd(cy + Math.floor((cm - 1 + ahead) / 12), (cm - 1 + ahead) % 12 + 1), true];
      if (unit === 'quarter') {
        const last = Math.floor((cm - 1) / 3) * 3 + 2 + 3 * ahead;
        return [monthEnd(cy + Math.floor(last / 12), last % 12 + 1), true];
      }
      if (unit === 'week') return [call + (4 - weekday(call) + 7) % 7 + 7 * ahead, true];
      return [real(cy + ahead, 12, 31), true];
    }
    if (g[16]) {
      const word = g[16].toLowerCase(), mon = word[0] === 'q' ? +word[1] * 3 : monthNumber(word);
      return [monthEnd(cy + (mon < cm ? 1 : 0), mon), true];
    }
    if (g[18]) {
      const gap = DAYS.indexOf(g[18].toLowerCase()) - weekday(call);
      if ((g[17] || '').trim().toLowerCase() === 'next') return [call + gap + 7, true];
      return [call + (gap > 0 ? gap : gap + 7), true];
    }
    return [call + (g[19].toLowerCase() === 'tomorrow' ? 1 : 0), true];
  }

  // The day a buyer says they will sign. Go-live dates, meetings and NDAs do not count.
  function findClose(turns, call) {
    const firm = [], soft = [];
    let heard = [], context = null;
    turns.forEach((t, i) => {
      const text = t.text, before = i ? turns[i - 1] : null;
      const asked = !!(before && before.ours && !t.ours && has(SIGN, before.text) && (has(WHEN, before.text) || before.text.includes('?')));
      for (const [a, b] of sentences(text)) {
        const s = text.slice(a, b), pieces = clauses(text, a, b);
        for (const m of all(WHEN, s)) {
          const [day, worked] = resolve(m, call, context);
          if (day !== null && (m[4] || m[7] || m[1] || m[10])) context = day;
          const p0 = a + m.index, p1 = p0 + m[0].length;
          const [ca, cb] = pieces.find(([x, y]) => x <= p0 && p0 < y) || [a, b];
          const clause = text.slice(ca, cb);
          const sign = nearest(SIGN, clause, p0 - ca, p1 - ca), other = nearest(OTHER, clause, p0 - ca, p1 - ca);
          const item = { turn: i + 1, start: p0, end: p1, quote: s, text: m[0], value: iso(day), worked };
          const direct = sign !== null && (other === null || sign <= other);
          const implied = sign === null && other === null && asked;
          if (t.ours) {
            const after = turns[i + 1];
            if (direct && day !== null) heard.push({ ...item, why: after && !after.ours && has(AFFIRM, after.text) ? NODDED : IGNORED });
            continue;
          }
          if (!(direct || implied)) continue;
          if (has(SIGN_NO, s)) heard.push({ ...item, why: "They said they won't sign then, or it's an NDA." });
          else if (has(SIGN_IF, s)) heard.push({ ...item, why: 'Only if the price drops.' });
          else if (day === null) heard.push({ ...item, why: worked ? 'Needs the call date to work out the day.' : "That day doesn't exist." });
          else (direct ? firm : soft).push(item);
        }
      }
    });
    const firmTurns = new Set(firm.map(x => x.turn));
    const picks = firm.concat(soft.filter(x => !firmTurns.has(x.turn))).sort((x, y) => x.turn - y.turn || x.start - y.start);
    if (!picks.length) return [null, heard];
    const last = picks[picks.length - 1];
    heard = heard.filter(h => h.value !== last.value)
      .concat(picks.filter(x => x.value !== last.value).map(x => ({ ...x, why: 'Replaced later in the call.' })));
    let note = last.worked ? `Worked out from \u201c${last.text}\u201d and the call date.` : '';
    if (call !== null && last.value < iso(call)) note = 'This day is before the call.';
    return [{ value: last.value, turn: last.turn, start: last.start, end: last.end, quote: last.quote, note }, heard];
  }

  // ---------------------------------------------------------------- next steps
  const LABEL = rx(RULES.next_label), COMMIT = rx(RULES.commit), REQUEST = rx(RULES.request);
  const MEET = rx(RULES.meet), DO = rx(RULES.do_verb), NOT_STEP = rx(RULES.not_a_step);
  const SOON = rx(String.raw`\b(?:today|tonight|tomorrow|this (?:week|afternoon|morning)|next week|end of day|in the next hour|before five|${DAY}|week of)\b`);
  const OPENING = rx(String.raw`^(?:(?:and|so|also|ok(?:ay)?|great|perfect|alright|sure|yes|yeah|yep|fine|fair|cool|sounds good|got it|totally fair|works for me|good(?: to \w+)?|understood|then|separately|honestly|actually|noted)[,.]?\s+(?:[\u2014\u2013-]\s+)?)+`);
  const SEGMENT = rx(String.raw`, (?:so |and |but )?| [\u2014\u2013-] |; `);
  const STARTS = rx(String.raw`^(?:i'll|i will|we'll|we will|i'm going to|let me|let's|can you|could you|please|send|give|get|email|call|share)\b`);
  const VAGUE = rx(String.raw`^\w+ (?:it|that|this|them|out)\b(?! (?:to|with|over|by|on|in|up)\b)`);
  const PROMISE = rx(String.raw`^(?:i'll|i will|we'll|we will|i can|i'm going to|we're going to|let me|you'll have)\s+`);
  const afterDash = s => { const at = s.indexOf(' \u2014 '); return at < 0 ? '' : s.slice(at + 3); };

  // Trim the small talk so the step reads like a CRM entry. The words stay theirs.
  function stepText(s, kind) {
    s = swap(OPENING, s, '').trim();
    if (kind === 'label') {
      const m = find(LABEL, s);
      if (m) s = (s.slice(0, m.index) + s.slice(m.index + m[0].length)).trim();
    } else if (!has(STARTS, s)) {
      for (const m of all(SEGMENT, s)) {
        const rest = s.slice(m.index + m[0].length);
        if (has(STARTS, rest)) { s = rest; break; }
      }
    }
    if (s.toLowerCase().startsWith("let's get this moving") && has(STARTS, afterDash(s))) s = afterDash(s);
    s = s.toLowerCase().startsWith("you'll have ") ? 'Send ' + s.slice(12) : swap(PROMISE, s, '');
    return s.slice(0, 1).toUpperCase() + s.slice(1, 255);
  }

  function findSteps(turns, call) {
    const out = [];
    turns.forEach((t, i) => {
      for (const [a, b] of sentences(t.text)) {
        const s = t.text.slice(a, b), bare = swap(OPENING, s, ''), label = find(LABEL, s), commit = find(COMMIT, s);
        let kind, points;
        if (label && s.slice(label.index + label[0].length).trim()) { kind = 'label'; points = 6 + (t.ours ? 0 : 0.5); }
        else if (has(NOT_STEP, bare) || split(bare).length < 4) continue;
        else if (has(REQUEST, bare)) { kind = 'request'; points = 2.3; }
        else if (commit && has(DO, s.slice(commit.index + commit[0].length))) { kind = 'commit'; points = 2 + (t.ours ? 0 : 0.3); }
        else if (has(MEET, s)) { kind = 'meet'; points = 1.4; }
        else continue;
        const when = find(WHEN, s), due = when ? resolve(when, call, null)[0] : null;
        const dated = !!(when || has(SOON, s)), said = stepText(s, kind);
        points += (dated ? 1 : has(VAGUE, said) ? -0.4 : 0) + (i + 1) / turns.length;
        let ours = kind === 'commit' || kind === 'meet' ? t.ours : !t.ours;
        if (kind === 'label') ours = commit ? t.ours : !t.ours;
        let who = 'You';
        if (!ours) {
          const other = turns.slice(0, i).reverse().find(x => !x.ours);
          who = !t.ours ? t.speaker : other ? other.speaker : 'Them';
        }
        out.push({ turn: i + 1, start: a, end: b, quote: s, text: said, kind, ours, who, due: iso(due),
          points: Math.floor(points * 1000 + 0.5) });
      }
    });
    return out.sort((x, y) => y.points - x.points || x.turn - y.turn || x.start - y.start);
  }

  // ---------------------------------------------------------------- deal signals
  const NUMBER = rx(String.raw`\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|dozen|half|couple|third|an? (?:hour|day|week))\b`);
  const SIGNALS = RULES.signals.map(s => ({ ...s, asked: rx(s.asked), block: rx(s.block), patterns: s.patterns.map(([p, w]) => [rx(p), w]) }));
  const VENDORS = new RegExp('\\b(?:' + RULES.vendors.join('|') + ')\\b', 'g');
  const INTEGRATION = rx(RULES.integration), WATCH = RULES.watch.map(([p, w]) => [rx(p), w]);
  const THEIR_COST = rx(String.raw`\b(?:cost(?:s|ing)? (?:us|me)|los(?:e|es|t|ing)|wast\w+|spend(?:s|ing)?|spent)\b`);
  const BRUSH_OFF = rx(String.raw`^(?:no|nope|none|nothing|not (?:yet|really|sure|that)|i don't know|i do not know|hard to say|okay)\b`);
  const PROPER = /(?<![.!?] )(?<!^)\b[A-Z][a-z]{2,}/g;

  function scoreSentence(rule, s, first, question) {
    if (has(rule.block, s) || (rule.need_number && !has(NUMBER, s))) return 0;
    let points = 0;
    for (const [p, w] of rule.patterns) if (has(p, s)) points += w;
    if (rule.vendors && has(VENDORS, s) && !has(INTEGRATION, s)) points += 2;
    if (question && first && split(s).length >= 2 && has(rule.asked, question) && !has(BRUSH_OFF, s)) {
      points += 1.2;
      if (rule.vendors && has(PROPER, s)) points += 1;
    }
    return points;
  }

  // A small classifier (tools/train_signals.py) weighs these features. Weights are whole numbers,
  // so Python and JavaScript add up to exactly the same score.
  const COLUMN = new Map(MODEL.features.map((name, i) => [name, i]));
  const SWAPS = [[rx(String.raw`\$\s?\d[\d,.]*(?:\s?(?:k|m|million|thousand)\b)?`), ' money '], [rx(String.raw`\d[\d,.]*\s?(?:%|percent\b)`), ' pct '],
    [rx(String.raw`\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)\b|\d[\d,.:]*`), ' num '],
    [rx(String.raw`\b(?:${MONTHS.join('|')})\b`), ' month '], [rx(String.raw`\b(?:${DAY})s?\b`), ' weekday ']];

  function stem(w) {
    if (w.length > 4 && w.endsWith('ies')) return w.slice(0, -3) + 'y';
    if (w.length > 5 && w.endsWith('ing')) return w.slice(0, -3);
    if (w.length > 4 && w.endsWith('ed')) return w.slice(0, -2);
    if (w.length > 3 && w.endsWith('s') && !/(ss|us|is)$/.test(w)) return w.slice(0, -1);
    return w;
  }

  // A small table of word meanings: 24 whole numbers per word.
  const ROW = new Map(VECTORS.words.split(' ').map((w, i) => [w, i])), DIMS = VECTORS.dims;
  const TABLE = Int8Array.from(atob(VECTORS.data), ch => ch.charCodeAt(0));

  function meaning(s) {
    const total = new Array(DIMS).fill(0);
    for (const w of swap(PROPER, s, ' ').toLowerCase().replaceAll("'s", '').match(/[a-z]{2,}/g) || []) {
      const at = ROW.get(w);
      if (at !== undefined) for (let d = 0; d < DIMS; d++) total[d] += TABLE[at * DIMS + d];
    }
    return [total, Math.sqrt(total.reduce((n, v) => n + v * v, 0))];
  }

  function tokens(s) {
    s = swap(PROPER, swap(VENDORS, s, ' vendor '), ' name ');
    for (const [p, to] of SWAPS) s = swap(p, s, to);
    const out = [];
    for (const w of s.toLowerCase().replaceAll("'", '').match(/[a-z]+/g) || []) {
      if (!(out.length && out[out.length - 1] === w && (w === 'num' || w === 'name'))) out.push(stem(w));
    }
    return out;
  }

  function lastQuestion(text) {
    const asked = sentences(text).map(([a, b]) => text.slice(a, b)).filter(s => s.includes('?'));
    return asked.length ? asked[asked.length - 1] : '';
  }

  // The words, the pairs of words, the question it answers, and what the hand-written rules saw.
  function features(s, first, question) {
    const words = tokens(s), out = new Set(words.map(w => 'w ' + w));
    words.forEach((w, i) => out.add(`p ${i ? words[i - 1] : '^'} ${w}`));
    if (question && first) for (const w of tokens(lastQuestion(question))) out.add('q ' + w);
    for (const rule of SIGNALS) {
      const points = scoreSentence(rule, s, first, question);
      for (const level of [0.6, 1.2, 2, 3]) if (points >= level - 1e-9) out.add(`r ${rule.key} ${level}`);
    }
    return out;
  }

  function modelScores(s, first, question) {
    const found = [...features(s, first, question)].filter(f => COLUMN.has(f)).map(f => COLUMN.get(f));
    const [total, norm] = meaning(s);
    return SIGNALS.map(({ key }) => {
      const m = MODEL.signals[key], words = found.reduce((n, i) => n + m.weights[i], m.bias);
      return [key, words + (norm ? Math.floor(total.reduce((n, v, d) => n + v * m.meaning[d], 0) / norm) : 0)];
    });
  }

  const isPriceTalk = (text, a, b) => money(text, a, b).some(m => m.period) && !has(THEIR_COST, text.slice(a, b));

  function findSignals(turns) {
    const hits = Object.fromEntries(SIGNALS.map(r => [r.key, []]));
    turns.forEach((t, i) => {
      if (t.ours) return;
      const question = i && turns[i - 1].ours ? turns[i - 1].text : '';
      sentences(t.text).forEach(([a, b], n) => {
        const s = t.text.slice(a, b);
        for (const [key, points] of modelScores(s, n === 0, question)) {
          if (key === 'metrics' && (!has(NUMBER, s) || isPriceTalk(t.text, a, b))) continue;
          if (points >= MODEL.signals[key].threshold) hits[key].push({ turn: i + 1, start: a, end: b, quote: s, points });
        }
      });
    });
    const out = {};
    for (const [key, found] of Object.entries(hits)) {
      found.sort((x, y) => y.points - x.points || x.turn - y.turn || x.start - y.start);
      out[key] = { heard: found.length > 0, evidence: found.slice(0, 3) };
    }
    return out;
  }

  // Reasons this deal could slip, in the buyer's words.
  function findWatch(turns) {
    const hits = [];
    turns.forEach((t, i) => {
      if (t.ours) return;
      for (const [a, b] of sentences(t.text)) {
        let points = 0;
        for (const [p, w] of WATCH) if (has(p, t.text.slice(a, b))) points += w;
        if (points >= RULES.watch_threshold) hits.push({ turn: i + 1, start: a, end: b, quote: t.text.slice(a, b), points: Math.floor(points * 100 + 0.5) });
      }
    });
    return hits.sort((x, y) => y.points - x.points || x.turn - y.turn).slice(0, 4);
  }

  // ---------------------------------------------------------------- the whole call
  function talk(turns) {
    let mine = 0, theirs = 0, longest = 0, questions = 0;
    for (const t of turns) {
      const n = split(t.text).length;
      if (t.ours) { mine += n; longest = Math.max(longest, n); questions += t.text.split('?').length - 1; } else theirs += n;
    }
    const total = mine + theirs;
    return { our_words: mine, their_words: theirs, our_share: total ? Math.floor((200 * mine + total) / (2 * total)) : 0,
      our_questions: questions, longest };
  }

  function reviewCall(text, callDate = null, ours = null) {
    if (!text || !text.trim() || text.length > 400000) throw new Error('Paste a call of 1 to 400,000 characters.');
    const call = callDate ? fromIso(callDate) : null;
    if (callDate && call === null) throw new Error('Use a real call date.');
    const parsed = parse(text);
    if (!parsed.turns.length) throw new Error('No words found in that call.');
    const names = unique(parsed.turns.map(t => t.speaker)), guessed = ours === null;
    const mine = guessed ? guessOurs(parsed) : names.filter(n => ours.some(o => samePerson(n, o)));
    const turns = parsed.turns.map((t, i) => ({ n: i + 1, ours: mine.includes(t.speaker), ...t }));
    const [amount, heardAmounts] = findAmount(turns), [close, heardDates] = findClose(turns, call);
    const steps = findSteps(turns, call), top = steps[0], signals = findSignals(turns);
    const keep = (field, h) => ({ field, turn: h.turn, start: h.start, end: h.end, quote: h.quote, value: h.value, why: h.why });
    const heard = heardAmounts.map(h => keep('Amount', h)).concat(heardDates.map(h => keep('CloseDate', h)));
    heard.sort((x, y) => x.turn - y.turn || x.start - y.start || (x.field < y.field ? -1 : x.field > y.field ? 1 : 0));
    return {
      format: parsed.format, labelled: parsed.labelled, call_date: callDate, guessed,
      speakers: names.map(n => ({ name: n, note: (turns.find(t => t.speaker === n && t.note) || { note: '' }).note,
        ours: mine.includes(n), turns: turns.filter(t => t.speaker === n).length })),
      turns,
      fields: { Amount: amount, CloseDate: close,
        NextStep: top ? { value: top.text, turn: top.turn, start: top.start, end: top.end, quote: top.quote, note: '' } : null },
      heard, steps, signals, missing: SIGNALS.map(r => r.key).filter(k => !signals[k].heard),
      watch: findWatch(turns), talk: talk(turns),
    };
  }

  // ---------------------------------------------------------------- playbook search (BM25, with abstention)
  const synonyms = new Map(Object.entries(RETRIEVER.synonyms)), stopwords = new Set(RETRIEVER.stopwords);
  const GUARD = rx(RETRIEVER.guard);
  const round4 = x => Math.round(x * 1e4) / 1e4, pct = x => Math.round(x * 100) + '%';

  function terms(text) {
    let t = ' ' + (text.toLowerCase().match(/[a-z0-9]+/g) || []).join(' ') + ' ';
    for (const [phrase, to] of RETRIEVER.phrases) t = t.split(' ' + phrase + ' ').join(' ' + to + ' ');
    const out = [];
    for (const word of t.split(' ').filter(Boolean)) {
      let mapped = synonyms.get(word);
      if (mapped === undefined) { const root = stem(word); mapped = synonyms.has(root) ? synonyms.get(root) : root; }
      for (const x of mapped.split(' ')) if (!stopwords.has(x)) out.push(x);
    }
    return out;
  }

  function buildIndex(topics) {
    const docs = topics.map(t => {
      const title = terms(t.title), d = [];
      for (let i = 0; i < RETRIEVER.title_weight; i++) d.push(...title);
      return d.concat(terms(t.answer));
    });
    const avg = docs.reduce((n, d) => n + d.length, 0) / docs.length, df = new Map();
    for (const d of docs) for (const x of new Set(d)) df.set(x, (df.get(x) || 0) + 1);
    const idf = new Map([...df].map(([x, k]) => [x, Math.log(1 + (docs.length - k + 0.5) / (k + 0.5))]));
    const tf = docs.map(d => { const c = new Map(); for (const x of d) c.set(x, (c.get(x) || 0) + 1); return c; });
    return { ids: topics.map(t => t.id), docs, avg, idf, tf };
  }

  function search(index, q) {
    if (has(GUARD, q)) return { source: 'UNKNOWN', score: 0, margin: 0, runner_up: null, reason: 'guard',
      explain: 'Asks for an action, a document or private data, not a policy answer.' };
    const query = unique(terms(q)), { k1, b, min_score: floor, min_margin: gap } = RETRIEVER;
    const scores = index.docs.map((d, i) => {
      const norm = k1 * (1 - b + b * d.length / index.avg);
      let s = 0;
      for (const x of query) { const f = index.tf[i].get(x) || 0; if (f) s += index.idf.get(x) * f * (k1 + 1) / (f + norm); }
      return s;
    });
    const order = scores.map((_, i) => i).sort((a, c) => scores[c] - scores[a] || a - c);
    const top = scores[order[0]], second = order.length > 1 ? scores[order[1]] : 0, margin = top > 0 ? (top - second) / top : 0;
    const first = index.ids[order[0]], next = order.length > 1 ? index.ids[order[1]] : null;
    const info = { score: round4(top), margin: round4(margin), runner_up: next };
    if (top < floor) return { source: 'UNKNOWN', ...info, reason: 'low_score', explain: `Best match scores ${top.toFixed(2)}, below the ${floor} threshold.` };
    if (margin < gap) return { source: 'UNKNOWN', ...info, reason: 'ambiguous', explain: `${first} and ${next} score within ${pct(margin)} of each other (minimum gap ${pct(gap)}).` };
    return { source: first, ...info, reason: 'answered', explain: next ? `${first} scores ${top.toFixed(2)}, ${pct(margin)} ahead of ${next}.` : `${first} scores ${top.toFixed(2)}.` };
  }

  return { reviewCall, parse, sentences, money, buildIndex, search, features, iso, fromIso, parts, weekday, SIGNALS, MONTHS, DAYS };
}
if (typeof module === 'object') module.exports = { DealEngine };
