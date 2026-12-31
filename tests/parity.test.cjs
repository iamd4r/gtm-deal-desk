// Python and JavaScript must give the same answer for every call, question and pipeline here.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { execFileSync } = require('node:child_process');
const { DealEngine } = require('../web/engine.js');
const { Pipeline } = require('../web/pipeline.js');

const json = p => JSON.parse(fs.readFileSync('data/' + p, 'utf8'));
const engine = DealEngine(json('signals.json'), json('signal_model.json'), json('retriever.json'), json('word_vectors.json'));
const python = process.env.PYTHON || 'python';
const dump = JSON.parse(execFileSync(python, ['-m', 'tests.parity_dump'], { maxBuffer: 1 << 28, encoding: 'utf8' }));
const plain = x => JSON.parse(JSON.stringify(x));

test(`reads ${dump.calls.length} calls exactly as Python does`, () => {
  assert.ok(dump.calls.length > 300);
  for (const { name, text, date, ours, want } of dump.calls) {
    assert.deepStrictEqual(plain(engine.reviewCall(text, date, ours)), want, `${name} on ${date}`);
  }
});

test('answers every playbook question exactly as Python does', () => {
  const index = engine.buildIndex(json('playbook.json').topics);
  for (const { question, want } of dump.questions) {
    assert.deepStrictEqual(plain(engine.search(index, question)), want, question);
  }
});

test('flags the same deals as the SQL, for the sample and both CRM exports', () => {
  for (const { name, csv, deals, as_of, days, want, digest, notes } of dump.pipelines) {
    const file = csv === null ? { deals, notes: [], known: Pipeline.KNOWN } : Pipeline.readCsv(csv);
    const got = Pipeline.report(file.deals, as_of, days, file.known);
    const slim = r => r.deals.map(d => ({ id: d.id, account: d.account, amount: d.amount, phase: d.phase, close_date: d.close_date,
      age_days: d.age_days, days_to_close: d.days_to_close, flags: d.flags, action: d.action, flag_count: d.flag_count }));
    assert.deepStrictEqual(slim(got), slim(want), `${name} at ${days} days`);
    for (const k of ['open', 'flagged', 'value', 'flagged_value']) assert.equal(got[k], want[k], `${name} ${k}`);
    assert.equal(Pipeline.digest(got), digest);
    assert.deepStrictEqual(file.notes, notes);
  }
});
