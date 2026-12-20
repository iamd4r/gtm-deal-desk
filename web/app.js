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
const icons={
  home:'M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
  phone:'M6 3H4a2 2 0 0 0-2 2c0 9 8 17 17 17a2 2 0 0 0 2-2v-3l-5-2-2 2q-5-2-7-7l2-2-2-5Z',
  book:'M12 6q-4-4-10-2v15q5-2 10 2 4-4 10-2V4q-6-2-10 2v15',
  chart:'M4 20v-8h3v8zm7 0V4h3v16zm7 0V8h3v12Z',
  plug:'m14 3-3 3 7 7 3-3M13 8 6 15v3H3v3h3v-3h3l7-7m1-5 4-4m-8 0-2 2',
  flow:'M3 3h6v6H3zM15 15h6v6h-6zM9 6h6a3 3 0 0 1 3 3v6M6 9v7a2 2 0 0 0 2 2h2',
  building:'M4 21V4h10v17M14 10h6v11M2 21h20M8 8h2m-2 4h2m-2 4h2',
  code:'m7 6-6 6 6 6m10-12 6 6-6 6M14 3l-4 18',
  check:'m4 12 5 5 11-11',reset:'M4 5v6h6M4 11a8 8 0 1 1 2 7',
  right:'m9 5 7 7-7 7',search:'M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Zm-2 6 6 6',
  menu:'M3 6h18M3 12h18M3 18h18',x:'M5 5l14 14M19 5 5 19'
};
function icon(key){
  const ns='http://www.w3.org/2000/svg',s=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
  Object.entries({viewBox:'0 0 24 24',width:20,height:20,fill:'none',stroke:'currentColor','stroke-width':1.85,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'}).forEach(([k,v])=>s.setAttribute(k,v));
  path.setAttribute('d',icons[key]);s.append(path);return s;
}
all('[data-icon]').forEach(el=>el.prepend(icon(el.dataset.icon)));
const pages={home:'Overview',prospecting:'Prospecting',call:'Call review',play:'Sales playbook',pipe:'Pipeline',mcp:'MCP tools'};
const finished=new Set();
function menu(on){
  document.body.classList.toggle('railOpen',on);
  $('menu').setAttribute('aria-expanded',on);
  $('shade').hidden=!on;
  if(on)$('closeMenu').focus();
}
$('menu').onclick=()=>menu(true);
$('closeMenu').onclick=$('shade').onclick=()=>{menu(false);$('menu').focus()};
document.addEventListener('keydown',e=>{
  if(e.key==='Escape'){
    if($('results').contains(document.activeElement))$('search').focus();
    if(!$('shade').hidden)$('closeMenu').click();
    $('results').hidden=true;
  }
});
function nav(){
  const name=location.hash.slice(1);
  const id=Object.hasOwn(pages,name)?name:'home';
  all('main>section').forEach(el=>el.hidden=el.id!==id);
  all('[data-page]').forEach(b=>{
    b.setAttribute('aria-pressed',b.dataset.page===id);
    if(b.dataset.page===id)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
  });
  $('pageName').textContent=pages[id];document.title=id==='home'?'Deal Desk · Dar Leslie':pages[id]+' · Deal Desk';
  $('results').hidden=true;menu(false);
  if(id==='play')checkDiscount();
  document.documentElement.scrollTop=0;
}
function go(id){
  if(location.hash!=='#'+id)history.pushState(null,'','#'+id);
  nav();$('workspace').focus({preventScroll:true});
}
document.querySelector('.jump').onclick=e=>{e.preventDefault();$('workspace').focus()};
all('[data-page],[data-go]').forEach(b=>b.onclick=()=>go(b.dataset.page||b.dataset.go));
window.addEventListener('hashchange',nav);
window.addEventListener('popstate',nav);
const labels = {Amount:'Annual amount',CloseDate:'Target close date',NextStep:'Next step'};
const display = (k,v)=>k==='Amount'?money(v):v;
function highlight(i){
  all('.turn').forEach((el,n)=>el.classList.toggle('active',n===i));
}
function loadCall(){
  const c=DATA.calls[+$('scenario').value];
  const current=DATA.opportunity;
  $('afterCall').hidden=true;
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
    const evidence=button('View line '+String(line+1).padStart(2,'0'),'evidence',()=>{
      show();
      if(innerWidth<=1110) $('lines').children[line].scrollIntoView({block:'center'});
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
    finished.add('Call');overview();$('afterCall').hidden=false;
    $('actions').replaceChildren(tag('span','','Review complete'),button('Review again','outline',loadCall));
    if(innerWidth<=1110)summary.scrollIntoView({block:'nearest'});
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
function checkDiscount(){
  if($('query').value===$('query').defaultValue&&!finished.has('Play')){
    finished.add('Play');overview();
  }
}
function ask(){
  if(!$('play').hidden)checkDiscount();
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
$('metrics').append(tag('p','muted','These 100 sample questions also guided the tuning. Timing and cost cover local matching only. No live model was tested.'));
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
    const line=button('','deal',()=>showDeal(d));
    const left=tag('div');left.append(tag('strong','',d.account),tag('div','muted',d.owner+' · '+d.stage));
    const badges=tag('div','chips');
    for(const f of d.flags)badges.append(tag('span','flag',f));
    if(!d.flags.length)badges.append(tag('span','tag','On track'));
    line.append(left,tag('div','num',money(d.amount)),badges,tag('div','',d.action));$('deals').append(line);
  }
  $('digest').textContent=data.digest;
}
$('days').onchange=()=>{pipeline();overview()};
$('viewSlack').onclick=()=>{finished.add('Pipe');overview();$('copy').textContent='Copy digest';$('slack').showModal()};
$('closeSlack').onclick=()=>$('slack').close();
$('copy').onclick=async()=>{
  try{await navigator.clipboard.writeText($('digest').textContent);$('copy').textContent='Copied'}
  catch{const range=document.createRange();range.selectNodeContents($('digest'));
    const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);$('copy').textContent='Selected · Ctrl/Cmd+C'}
};
pipeline();
const base=DATA.snapshots[14];
// A look back at the first outreach behind three open opportunities.
const briefs=[
  {
    id:'D-101',size:240,role:'Payroll manager',event:'Second shift',
    signal:'Bayline is adding a second shift at its fabrication yard. Some crews move between jobs midweek, so payroll needs the right hours on each job.',
    opener:'I saw Bayline is hiring for a second shift. When someone switches jobs halfway through a shift, who checks the hours before payroll runs?',
    question:'How many hours did your team spend fixing job codes last pay period?'
  },
  {
    id:'D-103',size:185,role:'HR director',event:'New location',
    signal:'Magnolia Coast is opening a third community. Staff will cover shifts at multiple locations, each with a separate scheduling process.',
    opener:'I noticed you’re opening another community. When an aide picks up shifts at two locations, how do the managers see that person’s total hours?',
    question:'Who reviews overtime across all three locations before the schedule goes out?'
  },
  {
    id:'D-110',size:156,role:'Controller',event:'Separate pay cycles',
    signal:'Copper Oak pays drivers weekly and office staff twice a month. Its new depot will add another supervisor to the approval process.',
    opener:'With the new depot coming online, how will your team catch a missed driver approval before the weekly payroll cutoff?',
    question:'Can you walk me through what happened the last time a supervisor missed the cutoff?'
  }
];
const drafts=new Map();
function selectAccount(i){
  const b=briefs[i],deal=current().deals.find(d=>d.id===b.id);
  all('#accounts button').forEach((btn,j)=>btn.setAttribute('aria-pressed',i===j));
  $('accountTitle').textContent=deal.account;
  $('accountSize').textContent=b.size+' employees';
  $('signal').textContent=b.signal;
  $('discovery').textContent=b.question;
  const field=$('opener'),copy=$('copyOpener');
  field.value=drafts.get(b.id)??b.opener;
  const update=()=>{
    copy.disabled=!field.value.trim();
    copy.textContent='Copy opener';
    $('restoreOpener').disabled=field.value===b.opener;
  };
  update();
  field.oninput=()=>{drafts.set(b.id,field.value);update()};
  $('restoreOpener').onclick=()=>{drafts.delete(b.id);field.value=b.opener;update()};
  copy.onclick=async()=>{
    const value=field.value;
    try{
      await navigator.clipboard.writeText(value);
      if(field.value===value)copy.textContent='Copied';
    }catch{
      if(field.value===value){field.select();copy.textContent='Press Ctrl/Cmd+C'}
    }
  };
  $('openCall').hidden=b.id!=='D-101';
  $('openRecord').onclick=()=>showDeal(current().deals.find(d=>d.id===b.id));
}
briefs.forEach((b,i)=>{
  const d=base.deals.find(v=>v.id===b.id);
  const row=button('','accountOption',()=>selectAccount(i));
  const name=tag('span');
  name.append(tag('b','',d.account),tag('small','',b.role+' · '+b.event));
  row.append(tag('span','initials',d.account.split(' ').slice(0,2).map(a=>a[0]).join('')),name);
  $('accounts').append(row);
});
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
function showDeal(d){
  $('detailTitle').textContent=d.account;
  const el=$('detailBody');
  el.replaceChildren(tag('p','muted',d.id+'  /  '+d.stage+'  /  '+d.owner));
  const rows=[['Amount',money(d.amount)],['Close date',d.close_date],['Last activity',d.last_activity||'No activity yet'],
    ['Contacts',d.contacts],['Economic buyer',d.buyer?'Confirmed':'Missing'],['Risk flags',d.flags.join(', ')||'No flags']];
  for(const [key,value] of rows){
    const row=tag('div','lineItem');
    row.append(tag('span','muted',key),tag('b','',value));el.append(row);
  }
  const tip=tag('div','tip');tip.append(tag('b','','Suggested follow-up'),tag('p','',d.action));el.append(tip);
  if(d.id==='D-101')el.append(button('Review Bayline’s call','primary',()=>{$('detail').close();go('call')}));
  else el.append(button('View full pipeline','primary',()=>{$('detail').close();filter='All';pipeline();go('pipe')}));
  $('detail').showModal();
}
$('closeDeal').onclick=()=>$('detail').close();
const current=()=>DATA.snapshots[$('days').value];
selectAccount(0);
function overview(){
  const s=current();
  $('progress').textContent=finished.size+' of 3 done';
  $('greeting').textContent=finished.size===3?'All caught up. Your pipeline is ready for review.':'Here’s what needs your attention today.';
  $('riskText').textContent=s.flagged+' deals need attention. Preview the Slack summary.';
  $('navCall').hidden=finished.has('Call');
  $('navPipe').textContent=s.flagged;
  for(const key of ['Call','Play','Pipe']){
    const task=$('task'+key),tile=task.querySelector('.tile');
    task.classList.toggle('done',finished.has(key));
    tile.replaceChildren(icon(finished.has(key)?'check':tile.dataset.icon));
    task.querySelector('button').textContent=finished.has(key)?'Reopen':({Call:'Review call',Play:'See policy',Pipe:'View digest'})[key];
  }
  $('ring').style.setProperty('--fill',s.flagged/s.open*100+'%');
  $('dealCount').textContent=s.open;
  $('health').replaceChildren();
  for(const [title,value] of [['Flagged',s.flagged],['On track',s.open-s.flagged]]){
    const line=tag('div','legend');line.append(tag('span','',title),tag('b','',value));$('health').append(line);
  }
  $('total').textContent=money(s.value);
  const table=$('priority');
  table.replaceChildren();
  const header=tag('div','priorityRow caption');
  for(const text of ['Company','Value','Last activity','Risk flags',''])header.append(tag('span','',text));
  table.append(header);
  for(const d of s.deals.slice(0,3)){
    const row=button('','priorityRow',()=>showDeal(d));
    const title=tag('span','company');
    const name=tag('span');name.append(tag('b','',d.account),tag('small','',d.stage+' · '+d.owner));
    title.append(tag('span','initials',d.account.split(' ').slice(0,2).map(a=>a[0]).join('')),name);
    row.append(title,tag('span','value',money(d.amount)),tag('span','activity',d.age_days==null?'No activity':d.age_days+' days ago'),
      tag('span','flag',d.flag_count+(d.flag_count===1?' flag':' flags')),icon('right'));table.append(row);
  }
}
function seePolicy(){
  $('query').value=$('query').defaultValue;ask();go('play');
}
$('taskPolicy').onclick=$('nextPolicy').onclick=seePolicy;
$('taskRisk').onclick=()=>{go('pipe');$('viewSlack').click()};
function search(){
  const needle=$('search').value.trim().toLowerCase();
  $('results').replaceChildren();$('results').hidden=!needle;
  if(!needle)return;
  const matches=current().deals.filter(d=>(d.account+' '+d.id+' '+d.owner).toLowerCase().includes(needle));
  for(const d of matches){
    $('results').append(button(d.account,'searchResult',()=>{$('results').hidden=true;$('search').value='';showDeal(d)}));
  }
  if(!matches.length)$('results').append(tag('div','empty','No matching open deals.'));
}
$('search').onfocus=$('search').oninput=search;
$('search').onkeydown=e=>{if(e.key==='Enter'&&!$('results').hidden)$('results').querySelector('button')?.click();
  if(e.key==='ArrowDown'){$('results').querySelector('button')?.focus();e.preventDefault()}};
$('results').onkeydown=e=>{
  if(e.key==='ArrowDown'){e.preventDefault();e.target.nextElementSibling?.focus()}
  if(e.key==='ArrowUp'){e.preventDefault();(e.target.previousElementSibling||$('search')).focus()}
};
for(const event of ['click','focusin']){
  document.addEventListener(event,e=>{if(!e.target.closest('.search'))$('results').hidden=true});
}
$('reset').onclick=()=>{
  finished.clear();$('afterCall').hidden=true;$('search').value='';$('results').hidden=true;
  $('scenario').value='0';$('days').value='14';filter='Flagged';$('query').value=$('query').defaultValue;
  $('evalFilter').value='miss';all('details').forEach(d=>d.open=false);
  drafts.clear();selectAccount(0);
  loadCall();ask();renderCases();pipeline();tool(0);overview();go('home');
};
overview();
nav();
