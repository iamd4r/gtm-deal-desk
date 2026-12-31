"use strict";
// Which open deals need work, and why. The browser version of desk/pipeline.py and sql/risks.sql.
const Pipeline = (() => {
  const COLUMNS = {
    id: 'opportunityid opportunityid18 dealid recordid id',
    account: 'accountname account companyname company associatedcompany primarycompany customer client',
    name: 'opportunityname dealname opportunity deal name',
    amount: 'amount dealamount acv arr annualamount opportunityamount dealvalue value totalcontractvalue tcv',
    stage: 'stage stagename dealstage salesstage',
    close_date: 'closedate expectedclosedate closingdate targetclosedate',
    next_step: 'nextstep nextsteps nextaction',
    last_activity: 'lastactivity lastactivitydate lastcontacted lasttouch',
    owner: 'opportunityowner owner dealowner ownername opportunityownername accountexecutive salesrep',
    contacts: 'contacts numberofcontacts contactcount numberofassociatedcontacts contactroles',
    buyer: 'economicbuyer decisionmaker primarydecisionmaker',
  };
  const NEEDED = { amount: 'Amount', stage: 'Stage', close_date: 'Close Date' };
  const MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split(' ');
  const PHASES = [
    ['closed', /\b(?:won|lost|closed|dead|disqualified|abandoned)\b|closed ?(?:won|lost)/i],
    ['late', /negotiat|contract|legal|verbal|commit|procure|paper|redline|sign/i],
    ['early', /prospect|qualif|discover|needs|appoint|lead|new|intro|interest|research|connect/i],
  ];
  const KNOWN = { knows_contacts: 1, knows_buyer: 1, knows_activity: 1, knows_next: 1 };
  const phase = stage => (PHASES.find(([, p]) => p.test(stage || '')) || ['middle'])[0];
  const day = s => Date.parse(s + 'T00:00:00Z') / 864e5;

  function toAmount(text) {
    const digits = (text || '').replace(/[^\d.]/g, '');
    return /^(?:\d+(?:\.\d*)?|\.\d+)$/.test(digits) ? Math.trunc(Number(digits)) : 0;
  }

  // 12/31/2026 or 31/12/2026? One value above 12 settles it for the whole column.
  function dayFirst(values) {
    const pairs = values.map(v => /^(\d{1,2})[/.](\d{1,2})[/.]\d/.exec((v || '').trim())).filter(Boolean);
    return pairs.some(m => +m[1] > 12) && !pairs.some(m => +m[2] > 12);
  }

  function toDay(text, dmy) {
    const t = (text || '').trim();
    let m, y, mo, d;
    if ((m = /^(\d{4})-(\d{1,2})-(\d{1,2})/.exec(t))) [y, mo, d] = [+m[1], +m[2], +m[3]];
    else if ((m = /^(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d{2})(?!\d)/.exec(t))) {
      [mo, d] = dmy ? [+m[2], +m[1]] : [+m[1], +m[2]];
      y = +m[3] + (+m[3] < 100 ? 2000 : 0);
    } else if ((m = /^([A-Za-z]{3})[a-z]*\.? (\d{1,2}),? (\d{4})/.exec(t))) [mo, d, y] = [MONTHS.indexOf(m[1].toLowerCase()) + 1, +m[2], +m[3]];
    else if ((m = /^(\d{1,2})[ -]([A-Za-z]{3})[a-z]*[ -](\d{4})/.exec(t))) [d, mo, y] = [+m[1], MONTHS.indexOf(m[2].toLowerCase()) + 1, +m[3]];
    else return null;
    const when = new Date(Date.UTC(y, mo - 1, d));
    return y >= 1 && when.getUTCFullYear() === y && when.getUTCMonth() === mo - 1 && when.getUTCDate() === d ? when.toISOString().slice(0, 10) : null;
  }

  function cells(text, delimiter) {
    const rows = [];
    let row = [], value = '', quoted = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (quoted) {
        if (c === '"' && text[i + 1] === '"') { value += '"'; i++; } else if (c === '"') quoted = false; else value += c;
      } else if (c === '"' && value === '') quoted = true;
      else if (c === delimiter) { row.push(value); value = ''; }
      else if (c === '\n' || c === '\r') {
        if (c === '\r' && text[i + 1] === '\n') i++;
        row.push(value); rows.push(row); row = []; value = '';
      } else value += c;
    }
    if (value !== '' || row.length) { row.push(value); rows.push(row); }
    return rows.filter(r => r.some(c => c.trim()));
  }

  // Turn a CRM export into deals, with notes on skipped rows and which columns we can trust.
  function readCsv(text) {
    text = text.replace(/^\ufeff/, '');
    const first = text.split('\n', 1)[0];
    const delimiter = [',', ';', '\t'].reduce((a, b) => first.split(b).length > first.split(a).length ? b : a);
    const rows = cells(text, delimiter);
    if (rows.length < 2) throw new Error('That file has no rows under its header.');
    const keys = rows[0].map(c => c.toLowerCase().replace(/[^a-z0-9]/g, '')), where = {};
    for (const [field, names] of Object.entries(COLUMNS)) {
      const hit = names.split(' ').find(n => keys.includes(n));
      if (hit) where[field] = keys.indexOf(hit);
    }
    const lost = Object.entries(NEEDED).filter(([f]) => !(f in where)).map(([, label]) => label);
    if (!('account' in where) && !('name' in where)) lost.unshift('Account Name');
    if (lost.length) throw new Error('Add these columns to the export and try again: ' + lost.join(', ') + '.');
    const cell = (row, f) => f in where && where[f] < row.length ? row[where[f]].trim() : '';
    const body = rows.slice(1), dmy = dayFirst(body.flatMap(r => [cell(r, 'close_date'), cell(r, 'last_activity')]));
    const deals = [], notes = [], seen = new Set();
    body.forEach((r, i) => {
      const account = cell(r, 'account') || cell(r, 'name'), stage = cell(r, 'stage'), close = toDay(cell(r, 'close_date'), dmy);
      if (!account || !stage || !close) { notes.push(`Row ${i + 2} skipped: it needs a name, a stage and a close date.`); return; }
      const id = cell(r, 'id') || 'R' + String(i + 1).padStart(3, '0');
      if (seen.has(id)) { notes.push(`Row ${i + 2} skipped: ${id} appears twice.`); return; }
      seen.add(id);
      const contacts = /^\d+/.exec(cell(r, 'contacts'));
      deals.push({ id, account, amount: toAmount(cell(r, 'amount')), stage, close_date: close, next_step: cell(r, 'next_step'),
        last_activity: toDay(cell(r, 'last_activity'), dmy), owner: cell(r, 'owner'), contact_count: contacts ? +contacts[0] : 0,
        has_buyer: ['', 'no', 'false', '0', 'n', 'none', '-'].includes(cell(r, 'buyer').toLowerCase()) ? 0 : 1 });
    });
    if (!deals.length) throw new Error('No usable deals in that file. Each row needs a name, a stage and a close date.');
    return { deals, notes, known: { knows_contacts: +('contacts' in where), knows_buyer: +('buyer' in where),
      knows_activity: +('last_activity' in where), knows_next: +('next_step' in where) } };
  }

  const LABELS = [['stale', r => `${r.age_days}d idle`], ['never_contacted', () => 'No activity'], ['single_contact', () => 'One contact'],
    ['no_contacts', () => 'No contacts'], ['missing_buyer', () => 'No economic buyer'], ['past_close', () => 'Close date passed'],
    ['closing_early', r => `Closes in ${r.days_to_close}d, still ${r.stage}`], ['no_next_step', () => 'No next step']];
  const MOVES = [['past_close', 'Agree a new signing date, or close it out.'], ['no_contacts', 'Find a project sponsor.'],
    ['missing_buyer', 'Ask who signs the budget and request an introduction.'],
    ['closing_early', 'Move the date or move the deal. It is still early for this month.'],
    ['single_contact', 'Bring an operational lead into the next call.'], ['never_contacted', 'Log a first conversation.'],
    ['stale', 'Reconfirm timing and the next meeting.'], ['no_next_step', 'Agree a next step and put a date on it.']];

  function report(deals, asOf, days = 14, known = KNOWN) {
    const now = day(asOf);
    const rows = deals.filter(d => phase(d.stage) !== 'closed').map(d => {
      const r = { ...d, phase: phase(d.stage), contacts: d.contact_count, buyer: d.has_buyer };
      r.age_days = d.last_activity ? now - day(d.last_activity) : null;
      r.days_to_close = day(d.close_date) - now;
      r.stale = +(r.age_days !== null && r.age_days >= days);
      r.never_contacted = +(r.age_days === null && !!known.knows_activity);
      r.single_contact = +(r.contacts === 1 && !!known.knows_contacts);
      r.no_contacts = +(r.contacts === 0 && !!known.knows_contacts);
      r.missing_buyer = +(!r.buyer && !!known.knows_buyer);
      r.past_close = +(r.days_to_close < 0);
      r.closing_early = +(r.phase === 'early' && r.days_to_close >= 0 && r.days_to_close <= 30);
      r.no_next_step = +(!d.next_step.trim() && !!known.knows_next);
      r.flag_count = LABELS.reduce((n, [k]) => n + r[k], 0);
      r.flags = LABELS.filter(([k]) => r[k]).map(([, label]) => label(r));
      r.action = (MOVES.find(([k]) => r[k]) || [0, d.next_step])[1];
      return r;
    }).sort((a, b) => b.flag_count - a.flag_count || b.amount - a.amount || (a.id < b.id ? -1 : 1));
    const flagged = rows.filter(r => r.flag_count), sum = xs => xs.reduce((n, r) => n + r.amount, 0);
    return { as_of: asOf, days, open: rows.length, flagged: flagged.length, value: sum(rows), flagged_value: sum(flagged), deals: rows };
  }

  const dollars = n => '$' + Number(n).toLocaleString('en-US');
  function digest(s, title = 'Sample data') {
    const lines = [`Deal review | ${s.as_of} | ${title} | Idle threshold ${s.days}d`,
      `${s.flagged}/${s.open} open deals flagged | ${dollars(s.flagged_value)} in flagged pipeline`];
    for (const r of s.deals) if (r.flags.length) {
      lines.push(`${r.account} (${dollars(r.amount)})${r.owner ? ' · ' + r.owner : ''} · ${r.flags.join(', ')}\n  ${r.action}`);
    }
    return lines.join('\n');
  }

  // A leading = + - or @ would run as a formula when the file is opened in Excel.
  const safe = v => { const s = String(v ?? ''); return /^[=+\-@\t]/.test(s) ? "'" + s : s; };
  const toCsv = rows => rows.map(r => r.map(v => { const s = safe(v); return /[",\r\n]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s; }).join(',')).join('\r\n') + '\r\n';

  return { readCsv, report, digest, toCsv, toDay, phase, dollars, KNOWN };
})();
if (typeof module === 'object') module.exports = { Pipeline };
