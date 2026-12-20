// Keep both the spreadsheet record number and the physical line of a CSV record.
export function parseCSV(text, sep = ',') {
  if (text.length > 2_000_000) throw Error('This workbook accepts files up to 2 MB.');
  text = text.replace(/^\uFEFF/, '');
  let line = 1, origin = 1, quoted = false, closed = false, value = '', fields = [];
  const rows = [];
  function push() {
    if (fields.length >= 30 || value.length > 4096) throw Error('Limit of 30 columns and 4,096 characters per cell.');
    fields.push(value);
    value = '';
    closed = false;
  }
  function finish() {
    push();
    if (rows.length && fields.length !== rows[0].cells.length)
      throw Error('Line '+origin+' has '+fields.length+' columns. Expected '+rows[0].cells.length+'.');
    if (rows.length > 10000) throw Error('Limit of 10,000 data rows.');
    rows.push({cells:fields, number:rows.length+1, line:origin});
    fields = [];
  }
  for (let i=0; i<text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"') {
        if (text[i+1] === '"') { value += '"'; i++; }
        else { quoted = false; closed = true; }
      } else {
        if (c === '\n' || (c === '\r' && text[i+1] !== '\n')) line++;
        value += c;
      }
    } else if (c === sep) push();
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i+1] === '\n') i++;
      finish();
      origin = ++line;
    } else if (c === '"' && !value && !closed) quoted = true;
    else if (c === '"' || closed) throw Error('Invalid quote on line '+line+'.');
    else value += c;
  }
  if (quoted) throw Error('Unclosed quote starting in the record at line '+origin+'.');
  if (closed || fields.length || value) finish();
  if (rows.length < 2) throw Error('Include column names and at least one data row.');
  const columns = rows.shift().cells.map(s=>s.trim());
  if (columns.some(s=>!s || s.length>64 || /[\x00-\x1f]/.test(s)) ||
      new Set(columns.map(s=>s.toLowerCase())).size !== columns.length)
    throw Error('Use distinct, nonempty column names of up to 64 characters.');
  return {columns,rows};
}

export function letter(i) {
  return (i<26 ? '' : 'A')+String.fromCharCode(65 + i%26);
}

// Fixed scale. Reject nonnumeric values rather than dropping a row or rounding it.
export function cents(text) {
  if (!/^[+-]?\d{1,9}(?:\.\d{1,2})?$/.test(text.trim())) throw Error('Expected a decimal with at most two places.');
  const [whole,frac=''] = text.trim().replace(/^[+-]/,'').split('.');
  return (text.trim().startsWith('-') ? -1 : 1)*(Number(whole)*100+Number(frac.padEnd(2,'0')));
}

export function measures(sheet) {
  return sheet.columns.map((_,i)=>i).filter(i=>{
    try {
      for (const r of sheet.rows) cents(r.cells[i]);
      return true;
    } catch { return false; }
  });
}

export function validate(sheet,p) {
  const index=i=>Number.isInteger(i) && i>=0 && i<sheet.columns.length;
  if (!['sum','count','mean','share'].includes(p.op) ||
      (p.op!=='count' && !index(p.metric)) || (p.group!==-1 && !index(p.group)) ||
      (p.where!==-1 && !index(p.where)) || !Number.isInteger(p.limit) || p.limit<1 || p.limit>100)
    throw Error('Choose columns from the current sheet and a limit from 1 to 100.');
}

// The question parser returns a plan, never executable text. Column pickers also
// support labels with spaces or punctuation that the question grammar excludes.
export function question(text, sheet) {
  const find=word=>{
    const n=sheet.columns.findIndex(c=>c.toLowerCase()===word.toLowerCase());
    if (n===-1) throw Error('Unknown column. Choose a column from the current sheet.');
    return n;
  };
  const s=text.trim().replace(/\?$/,'').replace(/\s+/g,' ');
  const top=/^top (\d{1,3}) (\w+) by (\w+)$/i.exec(s);
  if (top) {
    const name=sheet.columns.some(c=>c.toLowerCase()===top[2].toLowerCase()) ? top[2] : top[2].replace(/s$/i,'');
    const p={op:'sum',metric:find(top[3]),group:find(name),where:-1,value:'',limit:+top[1]};
    validate(sheet,p);
    return p;
  }
  const m=/^(count|(?:total|sum|average|mean|percentage of) (\w+))(?: by (\w+))?(?: where (\w+) is ([\w .-]+))?$/i.exec(s);
  if (!m) throw Error('Unsupported question. Try “total revenue by region”. SQL and forecasts are unavailable.');
  const op=/^count/i.test(s)?'count':/^(average|mean)/i.test(s)?'mean':/^percentage/i.test(s)?'share':'sum';
  const where=m[4]?find(m[4]):-1;
  const values=where<0?[]:[...new Set(sheet.rows.map(r=>r.cells[where]))].filter(v=>v.toLowerCase()===m[5].toLowerCase());
  if (where>=0 && values.length!==1) throw Error('Choose a unique filter value from the column.');
  return {op,metric:m[2]?find(m[2]):-1,group:m[3]?find(m[3]):-1,where,value:values[0]??'',limit:100};
}

export function calculate(sheet,p) {
  validate(sheet,p);
  const groups=new Map();
  let total=0, records=0;
  for (const row of sheet.rows) {
    const {cells,number}=row;
    if (p.where>=0 && cells[p.where]!==p.value) continue;
    const label=p.group===-1?'All rows':cells[p.group];
    if (!groups.has(label)) groups.set(label,{label,sum:0,rows:[]});
    const group=groups.get(label);
    let x=1;
    if (p.op!=='count') {
      try { x=cents(cells[p.metric]); }
      catch { throw Error('Cell '+letter(p.metric)+number+' needs a decimal with at most two places.'); }
    }
    if (p.op==='share' && x<0) throw Error('Shares require nonnegative values.');
    group.sum+=x;
    group.rows.push(number);
    total+=x;
    records++;
  }
  if (!records) throw Error('No rows match this filter.');
  if (p.op==='share' && !total) throw Error('A zero total has no percentage breakdown.');
  const answers=Array.from(groups.values());
  for (const g of answers) {
    g.divisor=p.op==='mean'?g.rows.length:p.op==='share'?total:1;
    g.result=g.sum/g.divisor*(p.op==='share'?100:p.op==='count'?1:.01);
  }
  // Compare rational values exactly, including nearly equal means.
  answers.sort((a,b)=>Number(BigInt(b.sum)*BigInt(a.divisor)-BigInt(a.sum)*BigInt(b.divisor)) ||
    a.rows[0]-b.rows[0]);
  return {total,records,groups:answers.length,answers:answers.slice(0,p.limit)};
}

// Rebuild the full grouping via sorted runs. Parse decimals independently as
// BigInts, then compare the numerator, denominator, rank, and source coordinates.
export function verify(sheet,p,out) {
  validate(sheet,p);
  const sorted=sheet.rows.filter(r=>p.where===-1||r.cells[p.where]===p.value)
    .map(r=>({r,key:p.group===-1?'All rows':r.cells[p.group]}))
    .sort((a,b)=>a.key<b.key?-1:a.key>b.key?1:a.r.number-b.r.number);
  let total=0n;
  const runs=[];
  for (const {r,key} of sorted) {
    let x=1n;
    if (p.op!=='count') {
      const m=/^([+-]?)(\d{1,9})(?:\.(\d{1,2}))?$/.exec(r.cells[p.metric].trim());
      if (!m) return false;
      x=BigInt(m[2]+((m[3]||'')+'00').slice(0,2))*(m[1]==='-'?-1n:1n);
    }
    if (p.op==='share' && x<0n) return false;
    total+=x;
    if (runs.at(-1)?.key!==key) runs.push({key,n:0n,ids:[]});
    runs.at(-1).ids.push(r.number);
    runs.at(-1).n+=x;
  }
  if (!runs.length || (p.op==='share' && total===0n) || Number(total)!==out.total ||
      out.groups!==runs.length || sorted.length!==out.records || out.answers.length!==Math.min(p.limit,runs.length)) return false;
  const denom=r=>p.op==='share'?total:p.op==='mean'?BigInt(r.ids.length):1n;
  runs.sort((a,b)=>Number(b.n*denom(a)-a.n*denom(b))||a.ids[0]-b.ids[0]);
  return out.answers.every((a,i)=>{
    const r=runs[i], d=Number(denom(r));
    const value=Number(r.n)/d*(p.op==='count'?1:p.op==='share'?100:.01);
    return a.label===r.key && a.sum===Number(r.n) && a.divisor===d && a.result===value &&
      a.rows.length===r.ids.length && r.ids.every((id,j)=>a.rows[j]===id);
  });
}

export function explain(sheet,p) {
  const id=i=>'"'+sheet.columns[i].replaceAll('"','""')+'"';
  const col=p.op==='count'?'*':id(p.metric);
  const term=p.op==='count'?'COUNT(*)':p.op==='mean'?'AVG('+col+')':'SUM('+col+')';
  const metric=p.op==='share'?term+' * 100.0 / NULLIF(SUM('+term+') OVER (), 0)':term;
  return 'SELECT '+(p.group<0?'':id(p.group)+', ')+metric+' AS result\nFROM sheet'+
    (p.where<0?'':'\nWHERE '+id(p.where)+' = ?')+(p.group<0?'':'\nGROUP BY '+id(p.group))+
    '\nORDER BY result DESC, MIN(_row_number) ASC\nLIMIT '+p.limit;
}

export function csvResult(p,out) {
  const escape=s=>'"'+(/^[\s\uFEFF]*[=+\-@]/.test(s)?"'":"")+s.replaceAll('"','""')+'"';
  return ['group,operation,result,records,source_rows', ...out.answers.map(a=>
    [escape(a.label),p.op,a.result.toFixed(6),a.rows.length,escape(a.rows.join(' '))].join(','))].join('\r\n')+'\r\n';
}
