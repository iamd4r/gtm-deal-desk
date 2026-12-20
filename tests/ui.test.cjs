// Optional DOM integration checks. No network or third-party content is loaded.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const { JSDOM } = require('jsdom');
const source = fs.readFileSync('index.html','utf8');
function demo(){
  const dom = new JSDOM(source, {url:'https://example.invalid/',runScripts:'outside-only'});
  const document=dom.window.document;
  dom.window.eval(document.querySelector('script').textContent);
  return sel=>document.querySelector(sel);
}
const change = (el,value)=>{el.value=value;el.onchange()};

test('edit, skip and approve. Reset and exercise a call with no supporting evidence', ()=>{
  const q=demo();
  q('#field0').value='49200';
  q('#fields .field:last-child .skip').click();
  q('#actions .primary').click();
  assert.match(q('#saved').textContent,/33% unchanged/);
  assert.match(q('#saved pre').textContent,/49200/);
  assert.match(q('#saved pre').textContent,/Confirm the business case/);
  q('#reset').click();
  change(q('#scenario'),'1');
  assert.equal(q('#field0'),null);
  assert.match(q('#fields').textContent,/No changes/);
});
test('every browser decision matches the saved Python run', ()=>{
  const q=demo();
  q('[data-page="play"]').click();
  assert.equal(q('#play').hidden,false);
  const cases=JSON.parse(fs.readFileSync('reports/local.json','utf8')).cases;
  for(const c of cases){
    q('#query').value=c.question;
    q('#ask').onsubmit({preventDefault(){}});
    const cited = q('#answer .muted').textContent;
    const source=cited.startsWith('No single')?'UNKNOWN':cited.split(' ')[0];
    assert.equal(source,c.actual,c.question);
  }
  change(q('#evalFilter'),'all');
  assert.equal(q('#cases').children.length,101);
});
test('risk threshold and filtered rows agree with the digest', ()=>{
  const q=demo();
  q('[data-page="pipe"]').click();
  assert.equal(q('#deals').children.length,8);
  change(q('#days'),'30');
  assert.match(q('#stats').textContent,/6 \/ 10/);
  q('#filters button:nth-child(2)').click();
  assert.equal(q('#deals').children.length,2);
  assert.match(q('#digest').textContent,/30d/);
});
test('MCP tool inspector selects simulated responses', ()=>{
  const q=demo();
  q('[data-page="mcp"]').click();
  q('#tools button:nth-child(2)').click();
  assert.equal(JSON.parse(q('#response').textContent).flagged_value,278000);
  q('#tools button:nth-child(3)').click();
  assert.equal(JSON.parse(q('#response').textContent).source,'P01');
});
