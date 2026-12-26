const $=id=>document.getElementById(id);
const make=(tag,text)=>{ const e=document.createElement(tag); e.textContent=text; return e; };
const display=value=>value.toLocaleString('en-US',{maximumFractionDigits:2});
const address=(row,col)=>letter(col)+row;
const pageSize=40;
let sheet,plan,out,numbers,active,selected,page,only,hash,historyStack=[],loading=0,version=0;
let controlQuestion=null;
let pinned=null;
function planKey() {
  const {op,metric,group,where,value,limit}=plan;
  return JSON.stringify([op,op==='count'?null:metric,group,where,where<0?null:value,limit]);
}
function summary() {
  const a=out?.answers[active];
  const suffix=plan.op==='share'?'%':'';
  $('pin').disabled=!a;
  $('pin').textContent=pinned?'Replace pin':'Pin results';
  $('unpin').hidden=!pinned;
  $('currentLabel').textContent=a?(a.label||'(blank)')+' · '+(plan.op==='count'?'Count':plan.op+' '+sheet.columns[plan.metric]):'Selected result';
  $('currentValue').textContent=a?display(a.result)+suffix:'—';
  $('currentRows').textContent=a?a.rows.length+' contributing rows':'Run a calculation';
  const same=pinned && a && pinned.key===planKey();
  const previous=same?pinned.values.get(a.label):undefined;
  const change=previous===undefined?null:a.result-previous;
  $('delta').textContent=change===null?'—':(change>0?'+':'')+display(change)+(suffix?' pp':'');
  $('baseline').textContent=!pinned?'Pin the results, then edit a cell.':
    !same?'Comparison paused. Restore the pinned calculation.':
    previous===undefined?'Group absent from pinned results.':'Pinned value '+display(previous)+suffix;
}
$('pin').onclick=()=>{
  if(!out) return;
  pinned={key:planKey(),values:new Map(out.answers.map(a=>[a.label,a.result]))};
  summary();
};
$('unpin').onclick=()=>{pinned=null;summary();$('pin').focus();};
function view(history) {
  $('dataView').hidden=history;
  $('changes').hidden=!history;
  $('tableView').setAttribute('aria-pressed',String(!history));
  $('editView').setAttribute('aria-pressed',String(history));
  $('editView').textContent='Edit history ('+historyStack.length+')';
  const records=$('records');
  records.replaceChildren();
  if(!history) return;
  if(!historyStack.length) records.append(make('li','No edits yet. Choose a source cell to try a change.'));
  for(const entry of historyStack.slice().reverse()) {
    const {row,col,value,after}=entry;
    const item=make('li',''), b=make('button',address(row,col));
    b.onclick=()=>{only=false;grid();jump(row,col);};
    item.append(b,make('del',value||'(empty)'),make('span','→'),make('ins',after||'(empty)'));
    records.append(item);
  }
}
$('tableView').onclick=()=>view(false);
$('editView').onclick=()=>view(true);
function message(text){ $('message').textContent=text; }
function fail(err) {
  $('error').hidden=!err;
  $('error').textContent=err?.message||'';
}
function options(el,items,value) {
  el.replaceChildren(...items.map(([i,s])=>new Option(s,i)));
  el.value=String(value);
}
function sync() {
  const fields=sheet.columns.map((s,i)=>[i,s]);
  $('op').value=plan.op;
  options($('metric'),numbers.map(i=>fields[i]),plan.metric);
  $('metric').disabled=plan.op==='count';
  options($('group'),[[-1,'All rows'],...fields],plan.group);
  options($('where'),[[-1,'All records'],...fields],plan.where);
  const values=plan.where<0?[]:[...new Set(sheet.rows.map(r=>r.cells[plan.where]))];
  options($('equal'),values.length?values.map(v=>[v,v||'(blank)']):[['','Any']],plan.value);
  $('equal').disabled=plan.where<0;
  $('undo').disabled=!historyStack.length;
}
function textPlan() {
  const col=i=>sheet.columns[i];
  return (plan.op==='count'?'count':({sum:'total',mean:'average',share:'percentage of'})[plan.op]+' '+col(plan.metric))+
    (plan.group<0?'':' by '+col(plan.group))+(plan.where<0?'':' where '+col(plan.where)+' is '+plan.value);
}
function currentRows(){
  return only&&out ? out.answers[active].rows.map(id=>sheet.rows[id-2]) : sheet.rows;
}
function select(row,col,focus) {
  const prev=$('body').querySelector('[aria-pressed=true]');
  if (prev) { prev.tabIndex=-1; prev.setAttribute('aria-pressed','false'); }
  selected={row,col};
  const name=address(row,col),button=$('cell-'+name);
  $('cell').textContent=name;
  $('edit').value=sheet.rows[row-2].cells[col];
  if (!button) return;
  button.setAttribute('aria-pressed','true');
  button.tabIndex=0;
  if (focus) {
    button.focus({preventScroll:true});
    button.scrollIntoView({block:'center',inline:'center'});
    if (matchMedia('(max-width:820px)').matches) $('grid').scrollIntoView({block:'center'});
  }
}
function jump(row,col) {
  view(false);
  const list=currentRows();
  const next=Math.floor(list.findIndex(r=>r.number===row)/pageSize);
  if (next<0) return;
  if (next!==page) {page=next; grid();}
  select(row,col,true);
}
function grid() {
  const answer=out?.answers[active];
  const refs=new Set(answer?.rows);
  const list=currentRows();
  const visible=list.slice(page*pageSize,(page+1)*pageSize);
  $('columns').replaceChildren();
  for (const labels of [sheet.columns.map((_,i)=>letter(i)),sheet.columns]) {
    const tr=make('tr','');
    tr.append(make('th','#'));
    for (const s of labels) tr.append(make('th',s));
    $('columns').append(tr);
  }
  const edited=new Set(historyStack.map(h=>address(h.row,h.col)));
  $('body').replaceChildren();
  visible.forEach(r=>{
    const tr=make('tr',''),id=make('th',r.number);
    tr.append(id);
    if(refs.has(r.number)) id.className='ref';
    r.cells.forEach((v,i)=>{
      const td=make('td',''),addr=address(r.number,i), b=make('button',v||' ');
      if (numbers.includes(i)) td.classList.add('num');
      if (refs.has(r.number)) {
        if (i===plan.group || i===plan.where) td.classList.add('ref');
        if (i===measureColumn()) td.classList.add('term');
      }
      if (edited.has(addr)) td.classList.add('modified');
      b.id='cell-'+addr;
      b.tabIndex=-1;
      b.setAttribute('aria-label',addr+' '+sheet.columns[i]+' '+v);
      b.title=addr+', CSV line '+r.line;
      b.onclick=()=>select(r.number,i,false);
      b.ondblclick=()=>{ $('edit').focus(); $('edit').select(); };
      td.append(b);
      tr.append(td);
    });
    $('body').append(tr);
  });
  const pages=Math.ceil(list.length/pageSize);
  $('prev').disabled=page===0;
  $('next').disabled=page+1>=pages;
  $('page').textContent=(page+1)+' / '+pages;
  $('size').textContent=list.length+' records · '+sheet.columns.length+' fields';
  $('focus').textContent=only?'Show all':'Show only';
  if (!visible.some(r=>r.number===selected.row)) selected.row=visible[0].number;
  select(selected.row,selected.col,false);
  $('grid').scrollTop=0;
}
function measureColumn(){ return plan.op==='count'?Math.max(0,plan.group):plan.metric; }
function showResult(index,focus=false) {
  active=index;
  summary();
  const a=out.answers[active];
  page=Math.floor((a.rows[0]-2)/pageSize);
  only=false;
  selected={row:a.rows[0],col:measureColumn()};
  for(const [i,b] of [...$('results').children].entries()) b.setAttribute('aria-pressed',String(i===index));
  const line=plan.op==='count'?a.rows.length+' matching records':
    plan.op==='share'?display(a.sum/100)+' of '+display(out.total/100)+' across all filtered records':
    plan.op==='mean'?display(a.sum/100)+' divided by '+a.rows.length+' records':
    'Sum of '+a.rows.length+' values = '+display(a.sum/100);
  $('proof').textContent=line+'. Select an address to inspect its value.';
  $('coords').replaceChildren();
  const renderPage=(offset=0)=>{
    for(const r of a.rows.slice(offset,offset+50)) {
      const b=make('button',address(r,measureColumn()));
      b.onclick=()=>jump(r,measureColumn());
      $('coords').append(b);
    }
    if(a.rows.length>offset+50) {
      const more=make('button','More');
      more.onclick=()=>{more.remove();renderPage(offset+50);};
      $('coords').append(more);
    }
  };
  renderPage();
  grid();
  if(focus) jump(a.rows[0],measureColumn());
  message((a.label||'(blank)')+' · '+a.rows.length+' contributing records');
}
function clearResults() {
  version++;
  out=null; hash=null; only=false; page=0;
  summary();
  for(const id of ['results','coords','proof','caption','audit','sql','verified']) $(id).replaceChildren();
  for(const id of ['download','receipt','focus']) $(id).disabled=true;
}
async function audit(id) {
  if(!globalThis.crypto?.subtle) { $('audit').textContent='Audit hashing requires a secure context.'; return; }
  const bytes=new TextEncoder().encode(JSON.stringify({columns:sheet.columns,rows:sheet.rows.map(r=>r.cells),plan}));
  const key=await crypto.subtle.digest('SHA-256',bytes);
  if(id!==version) return;
  hash=Array.from(new Uint8Array(key),n=>n.toString(16).padStart(2,'0')).join('');
  $('audit').textContent='Input and plan SHA-256 · '+hash;
  $('receipt').disabled=false;
}
function run(next,update=true,retainLabel) {
  clearResults();
  controlQuestion=null;
  fail();
  try {
    const p=next();
    const result=calculate(sheet,p);
    if(!verify(sheet,p,result)) throw Error('Cross-check failed. Exports disabled.');
    plan=p;
    out=result;
    sync();
    if(update) {
      $('query').value=textPlan();
      controlQuestion=$('query').value;
    }
    $('verified').textContent='✓ Recomputed';
    $('caption').textContent=out.records+' rows · '+out.answers.length+' of '+out.groups+' groups. Select a result to trace it.';
    const peak=Math.max(1,...out.answers.map(a=>Math.abs(a.result)));
    out.answers.forEach((a,i)=>{
      const b=make('button',''),bar=make('i','');
      b.className='result';
      bar.style.width=(Math.abs(a.result)*100/peak)+'%';
      b.append(make('span',a.label||'(blank)'),make('b',display(a.result)+(plan.op==='share'?'%':'')),bar);
      b.onclick=()=>showResult(i);
      b.onkeydown=e=>{ if(e.key==='Enter'){e.preventDefault();showResult(i,true);} };
      $('results').append(b);
    });
    $('sql').textContent=explain(sheet,plan);
    $('download').disabled=false;
    $('focus').disabled=false;
    showResult(Math.max(0,out.answers.findIndex(a=>a.label===retainLabel)));
    audit(version);
  } catch(e) {
    clearResults();
    fail(e);
    sync();
    grid();
    message('Calculation stopped. Change the question or controls.');
  }
}
function openSheet(parsed,name) {
  sheet=parsed;
  numbers=measures(sheet);
  historyStack=[];
  pinned=null;
  view(false);
  selected={row:2,col:0};
  $('filename').textContent=name;
  const field=s=>sheet.columns.findIndex(c=>c.toLowerCase()===s);
  const group=field('region')>=0?field('region'):sheet.columns.findIndex((_,i)=>!numbers.includes(i));
  plan={group,op:numbers.length?'sum':'count',metric:numbers.includes(field('revenue'))?field('revenue'):numbers.at(-1)??-1,where:-1,value:'',limit:100};
  run(()=>plan);
}
function commit(undo) {
  const {row,col}=undo?historyStack.at(-1):selected;
  const cells=sheet.rows[row-2].cells;
  let value=$('edit').value;
  if(!undo && value===cells[col]) return;
  if(!undo && numbers.includes(col)) {
    try { cents(value); } catch(e){ fail(e); return; }
  }
  if(undo) value=historyStack.pop().value;
  else historyStack.push({row,col,value:cells[col],after:value});
  cells[col]=value;
  numbers=measures(sheet);
  const updated={...plan};
  const dropped=plan.where>=0 && !sheet.rows.some(r=>r.cells[plan.where]===plan.value);
  if(dropped) {updated.where=-1;updated.value='';}
  const label=out?.answers[active]?.label;
  run(()=>updated,plan.limit===100,label);
  view(!$('changes').hidden);
  if(dropped) message('The filter value was removed. All rows shown.');
}
function download(text,name,type) {
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
$('ask').onsubmit=e=>{
  e.preventDefault();
  // Picker labels can contain spaces and punctuation outside the typed grammar.
  const text=$('query').value;
  const unchanged=text===controlQuestion;
  run(()=>unchanged ? plan : question(text,sheet),unchanged);
};
$('query').oninput=()=>{controlQuestion=null;clearResults();grid();message('Press Calculate to run the edited question.');};
for(const id of ['op','metric','group','where','equal']) $(id).onchange=()=>{
  const where=+$('where').value;
  const metric=$('metric').value===''?numbers[0]??-1:+$('metric').value;
  const value=where<0?'':id==='where'?sheet.rows[0].cells[where]:$('equal').value;
  run(()=>({where,metric,value,op:$('op').value,group:+$('group').value,limit:100}));
};
$('undo').onclick=()=>commit(true);
$('apply').onclick=()=>commit(false);
$('edit').onkeydown=e=>{if(e.key==='Enter')commit(false);};
$('focus').onclick=()=>{view(false);only=!only;page=0;grid();};
$('prev').onclick=()=>{page--;grid();};
$('next').onclick=()=>{page++;grid();};
$('body').onkeydown=e=>{
  const {row,col}=selected;
  if (e.key==='Escape') { $('results').children[active]?.focus();return; }
  if (e.key==='Enter') {e.preventDefault();$('edit').focus();$('edit').select();return;}
  if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)) return;
  e.preventDefault();
  const list=currentRows(), k=list.findIndex(r=>r.number===row);
  const index=k+(e.key==='ArrowDown')-(e.key==='ArrowUp');
  const c=col+(e.key==='ArrowRight')-(e.key==='ArrowLeft');
  if(list[index] && c>=0 && c<sheet.columns.length) jump(list[index].number,c);
};
$('download').onclick=()=>{if(out) download(csvResult(plan,out),'Sheetwise-results.csv','text/csv');};
$('receipt').onclick=()=>{
  if(hash && out) download(JSON.stringify({algorithm:'SHA-256',inputAndPlan:hash,rows:out.records,groups:out.groups,
    outputRows:out.answers.length,operation:plan.op,verified:true},null,2),'Sheetwise-audit.json','application/json');
};
$('help').onclick=()=>$('guide').showModal();
for(const text of ['total revenue by region','top 3 products by revenue','count by channel','average units where region is East','percentage of revenue by region']) {
  const b=make('button',text);
  b.onclick=()=>{ $('guide').close();controlQuestion=null;$('query').value=text;$('ask').requestSubmit(); };
  $('examples').append(b);
}
function replaceOK(){ return !historyStack.length || confirm('Replace the edited workbook?'); }
$('open').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const file=e.target.files[0],token=++loading;
  e.target.value='';
  if(!file) return;
  try {
    if(file.size>2_000_000) throw Error('Use a file up to 2 MB.');
    const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    const parsed=parseCSV(text,/\.tsv$/i.test(file.name)?'\t':',');
    if(token===loading && replaceOK()) openSheet(parsed,file.name);
  } catch(err) { if(token===loading)fail(Error(err.message+' Previous workbook retained.')); }
};
$('reset').onclick=()=>{ if(replaceOK()){loading++;openSheet(parseCSV(sample),'Sales · Example');} };
$('reset').click();
