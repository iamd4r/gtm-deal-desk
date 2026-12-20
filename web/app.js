"use strict";
const $ = id => document.getElementById(id);
const all = sel => Array.from(document.querySelectorAll(sel));
const money = n => '$'+Number(n).toLocaleString('en-US');
function tag(name, cls='', text=''){
  const el = document.createElement(name);
  el.className = cls;
  el.textContent = text;
  return el;
}
function button(label, cls, onClick){
  const b = tag('button', cls, label);
  b.type = 'button';
  b.onclick = onClick;
  return b;
}
function nav(){
  const id = ['call','play','pipe','mcp'].includes(location.hash.slice(1)) ? location.hash.slice(1) : 'call';
  all('main>section').forEach(el=>el.hidden = el.id!==id);
  all('[data-page]').forEach(b=>b.setAttribute('aria-pressed', b.dataset.page===id));
}
all('[data-page]').forEach(b=>b.onclick=()=>{history.replaceState(null,'','#'+b.dataset.page);nav()});
window.addEventListener('hashchange',nav);
nav();

const labels = {Amount:'Annual amount',CloseDate:'Target close date',NextStep:'Next step'};
const display = (k,v)=>k==='Amount'?money(v):v;
function highlight(i){
  all('.turn').forEach((el,n)=>el.classList.toggle('active',n===i));
}
function loadCall(){
  const c=DATA.calls[+$('scenario').value];
  const current=DATA.opportunity;
  for (const id of ['lines','fields','actions','saved']) $(id).replaceChildren();
  c.lines.forEach((line,n)=>{
    const box=tag('div','turn'+(line.startsWith('Buyer:')?' buyer':''));
    const p=tag('div');
    p.append(tag('strong','',line.split(':')[0]),document.createTextNode(line.slice(line.indexOf(':')+2)));
    box.append(tag('span','num',String(n+1).padStart(2,'0')),p);
    $('lines').append(box);
  });
  $('note').textContent = c.proposals.length ? 'The target date is provisional. The CFO has not signed, so the stage stays in Discovery.' : 'A rep suggested terms. The buyer did not confirm them.';
  if(!c.proposals.length){
    const msg=tag('div','pad');
    msg.append(tag('h3','','No changes proposed'),tag('p','muted','Confirm the amount and signature date with the buyer first. The opportunity is unchanged.'));
    $('fields').append(msg);
    $('actions').append(button('Load confirmed call','outline',()=>{$('scenario').value='0';loadCall()}));
    return;
  }
  const rows=c.proposals.map((r,i)=>{
    const section=tag('div','field');
    const head=tag('div','row');
    const line=c.lines.indexOf(r.evidence);
    const show=()=>highlight(line);
    const evidence=button('↖ Line '+String(line+1).padStart(2,'0'),'evidence',()=>{
      show();
      if(innerWidth<851) $('lines').children[line].scrollIntoView({block:'center'});
    });
    evidence.title=r.evidence;
    const label=tag('label','',labels[r.field]);
    label.htmlFor='field'+i;
    head.append(label,evidence);
    const controls=tag('div','inputrow');
    const input=tag(r.field==='NextStep'?'textarea':'input');
    input.id='field'+i;
    input.value=r.value;
    input.required=true;
    input.onfocus=show;
    if(r.field==='CloseDate') input.type='date';
    if(r.field==='Amount') {input.pattern='[1-9][0-9]{0,8}';input.inputMode='numeric';input.title='Whole dollars only, without separators';}
    if(r.field==='NextStep'){ input.rows=2; input.maxLength=255; }
    const skip=button('Skip','skip',()=>{
      input.disabled=!input.disabled;
      skip.textContent=input.disabled?'Undo':'Skip';
      skip.setAttribute('aria-pressed',input.disabled);
      show();
    });
    controls.append(input,skip);
    section.append(head,tag('div','old','Current record · '+display(r.field,current[r.field])),controls);
    $('fields').append(section);
    return {r,input,skip};
  });
  highlight(1);
  const save=button('Approve locally','primary',()=>{
    for(const {input} of rows){
      input.setCustomValidity(!input.disabled && (!input.value.trim() || /[\r\n]/.test(input.value))?'Enter a single non-empty line.':'');
      if(!input.reportValidity())return;
    }
    let accepted=0,edited=0,skipped=0;
    const summary=tag('div','reviewed');
    const result={...current};
    for(const {r,input,skip} of rows){
      if(input.disabled){skipped++}
      else{
        result[r.field]=input.value.trim();
        if(result[r.field]===r.value)accepted++;else edited++;
      }
      input.readOnly=true;skip.disabled=true;
    }
    summary.append(tag('h3','',Math.round(100*accepted/rows.length)+'% unchanged · '+accepted+' accepted, '+edited+' edited, '+skipped+' skipped'),
      tag('p','','Local preview only. No record was sent to Salesforce.'));
    const d=tag('details');
    const preview={...result,Amount:Number(result.Amount)};
    d.append(tag('summary','','View reviewed record'),tag('pre','',JSON.stringify(preview,null,2)));
    summary.append(d);
    $('saved').replaceChildren(summary);
    $('actions').replaceChildren(tag('span','','Review complete'),button('Review again','outline',loadCall));
    if(innerWidth<851)summary.scrollIntoView({block:'nearest'});
  });
  $('actions').append(tag('span','','Edit a field or skip it to keep the current value.'),save);
}
$('scenario').onchange=loadCall;
loadCall();

const book=DATA.book;
const block=new RegExp(book.block,'i');
function answerFor(q){
  const matches=block.test(q)?[]:book.topics.filter(t=>new RegExp(t.pattern,'i').test(q));
  const item=matches.length===1?matches[0]:null;
  return {source:item?item.id:'UNKNOWN',answer:item?item.answer:DATA.unknown,
    citation:item?item.id+' · '+item.title+' · '+book.edition:null,usage:{}};
}
function ask(){
  const a=answerFor($('query').value);
  $('answer').className='answer'+(a.citation?'':' unknown');
  $('answer').replaceChildren(tag('div','eyebrow',a.citation?'Approved passage':'Outside the playbook'),
    tag('p','',a.answer),tag('div','muted',a.citation||'No single supporting passage found.'));
}
$('ask').onsubmit=e=>{e.preventDefault();ask()};
for(const [label,q] of [['Pricing','What is the Core price?'],['Discounts','Can I offer a 15% discount?'],['Objection','They say it is too expensive.'],['Unknown','Do we have a nonprofit discount?']]){
  $('prompts').append(button(label,'chip',()=>{$('query').value=q;ask()}));
}
ask();
function addMetric(title,n){
  const row=tag('div','row');
  row.append(tag('span','muted',title),tag('strong','',n));$('metrics').append(row);
}
const audit=DATA.audit;
const track=tag('div','track');const fill=tag('span');fill.style.width=100*audit.accuracy+'%';track.append(fill);
$('metrics').append(tag('span','eyebrow','Correct source or abstention'),tag('strong','big',audit.correct+' / '+audit.questions),track);
addMetric('Correct refusals',audit.correct_abstentions+' / '+audit.unknown_count);
addMetric('Incorrect answers given',audit.false_answers);
addMetric('Uncited or invented text',audit.unsupported_text);
addMetric('Median / p95',audit.median_ms.toFixed(3)+' / '+audit.p95_ms.toFixed(3)+' ms');
addMetric('API cost per answer','$'+audit.api_usd_per_answer.toFixed(2));
$('metrics').append(tag('p','muted','Saved Python run, tuned on these same synthetic questions. Times measure local matching. Claude API performance has not been measured.'));
function renderCases(){
  const f=$('evalFilter').value;
  $('cases').replaceChildren();
  for(const [q,expected,pred] of [['Question','Expected','Returned'],...audit.cases.filter(r=>f==='all'||(f==='miss'?!r.correct:r.expected==='UNKNOWN')).map(r=>[r.question,r.expected,r.actual])]){
    const line=tag('div','case');
    line.append(tag('span','',q),tag('span','',expected),tag('span',expected===pred?'pass':q==='Question'?'':'miss',pred));
    $('cases').append(line);
  }
}
$('evalFilter').onchange=renderCases;
renderCases();
for(const t of book.topics) $('sources').append(tag('p','',t.id+' · '+t.title+' — '+t.answer));

let filter='Flagged';
function pipeline(){
  const data=DATA.snapshots[$('days').value];
  $('stats').replaceChildren();
  for(const [title,num] of [['Open pipeline',money(data.value)],['Flagged value',money(data.flagged_value)],['Deals flagged',data.flagged+' / '+data.open],['No economic buyer',data.deals.filter(d=>d.missing_buyer).length]]){
    const item=tag('div','stat');
    item.append(tag('div','muted',title),tag('strong','',num));
    $('stats').append(item);
  }
  $('filters').replaceChildren();
  const conditions={'Flagged':d=>d.flag_count,'Stale':d=>d.stale,'One contact':d=>d.single_contact,
    'No buyer':d=>d.missing_buyer,'All':()=>true};
  for(const key of Object.keys(conditions)){
    const b=button(key,'chip',()=>{filter=key;pipeline()});
    b.setAttribute('aria-pressed',key===filter);$('filters').append(b);
  }
  const head=tag('div','deal header');
  for(const v of ['Opportunity','Value','Risk flags','Next action'])head.append(tag('span','',v));
  $('deals').replaceChildren(head);
  for(const d of data.deals.filter(conditions[filter])){
    const line=tag('div','deal');
    const left=tag('div');left.append(tag('strong','',d.account),tag('div','muted',d.owner+' · '+d.stage));
    const badges=tag('div','chips');
    for(const f of d.flags)badges.append(tag('span','flag',f));
    if(!d.flags.length)badges.append(tag('span','tag','On track'));
    line.append(left,tag('div','num',money(d.amount)),badges,tag('div','',d.action));$('deals').append(line);
  }
  $('digest').textContent=data.digest;
}
$('days').onchange=pipeline;
$('viewSlack').onclick=()=>{$('copy').textContent='Copy digest';$('slack').showModal()};
$('closeSlack').onclick=()=>$('slack').close();
$('copy').onclick=async()=>{
  try{await navigator.clipboard.writeText($('digest').textContent);$('copy').textContent='Copied'}
  catch{const range=document.createRange();range.selectNodeContents($('digest'));
    const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);$('copy').textContent='Selected · Ctrl/Cmd+C'}
};
pipeline();
const base=DATA.snapshots[14];
const exchanges=[
  ['get_opportunity','Fetch the sample discovery record by ID.',{deal_id:'D-101'},{origin:'synthetic',record:DATA.opportunity}],
  ['list_deal_risks','Inspect the SQL results for all flagged deals.',{days:14},{origin:'synthetic',as_of:base.as_of,flagged_value:base.flagged_value,
    deals:base.deals.filter(d=>d.flag_count).map(({id,account,flags,action})=>({id,account,flags,action}))}],
  ['ask_playbook','Find a cited answer to a pricing question.',{question:'What is the Core price?'},answerFor('What is the Core price?')]
];
function tool(i){
  const [name,,args,result]=exchanges[i];
  all('.tool').forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
  $('request').textContent=JSON.stringify({name,arguments:args},null,2);
  $('response').textContent=JSON.stringify(result,null,2);
}
exchanges.forEach(([name,desc],i)=>{const b=button(name,'tool',()=>tool(i));b.append(tag('p','muted',desc));$('tools').append(b)});
tool(0);
$('reset').onclick=()=>{
  $('scenario').value='0';$('days').value='14';filter='Flagged';$('query').value=$('query').defaultValue;
  $('evalFilter').value='miss';all('details').forEach(d=>d.open=false);
  loadCall();ask();renderCases();pipeline();tool(0);
};
