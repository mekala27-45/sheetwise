import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {parseCSV,cents,letter,question,calculate,verify,explain,csvResult} from './analysis.mjs';

const sample=parseCSV(readFileSync(new URL('../examples/sales.csv',import.meta.url),'utf8'));
const p=question('total revenue by region',sample);

test('region totals match all 24 original records',()=>{
  const result=calculate(sample,p);
  assert.equal(result.total,352000);
  assert.deepEqual(result.answers.map(a=>[a.label,a.sum]),[['West',127000],['South',83000],['North',77000],['East',65000]]);
  assert.deepEqual(result.answers[0].rows,[2,3,8,12,16,20,24]);
  assert.ok(verify(sample,p,result));
});
test('the second path rejects damaged values, row sets, denominators, ordering and omissions',()=>{
  for(const damage of [r=>r.answers[0].result++,r=>r.answers[1].rows.reverse(),
    r=>r.answers[0].sum++,r=>r.answers.reverse(),r=>r.answers.pop(),r=>r.answers[0].divisor++]) {
    const result=calculate(sample,p);
    damage(result);
    assert.equal(verify(sample,p,result),false);
  }
});
test('quoted delimiters, escaped quotes, CRLF and physical source lines',()=>{
  const s=parseCSV('\uFEFFid,x\r\n"one,""two""\nthree",4\r\nfour,8\r\n');
  assert.equal(s.rows[0].cells[0],'one,"two"\nthree');
  assert.deepEqual(s.rows.map(r=>[r.number,r.line]),[[2,2],[3,4]]);
  assert.equal(parseCSV('a\tb\n1\t2','\t').rows[0].cells[1],'2');
  assert.equal(letter(29),'AD');
});
test('broken records and ambiguous headers stop with a useful error',()=>{
  for(const text of ['a,b\n"x"y,3','a,b\n"abc,4','id,name,ID\n1,a,2','a,b\n1,2,3','a,\n1,2'])
    assert.throws(()=>parseCSV(text));
  assert.throws(()=>parseCSV('a,b\r\n"x\ny",1\r\nbad'),/Line 4/);
  assert.throws(()=>parseCSV('id\n'+'a\n'.repeat(10001)));
});
test('ties resolve in source order, filter values are bound and filter checks are exact',()=>{
  const q=question('count by channel',sample);
  assert.deepEqual(calculate(sample,q).answers.map(a=>a.label),['online','retail']);
  const f=question('average units where region is east',sample);
  assert.equal(calculate(sample,f).answers[0].result,5.5);
  assert.ok(!explain(sample,f).includes('East'));
  assert.equal(calculate(sample,question('top 2 products by revenue',sample)).answers.length,2);
  assert.throws(()=>question('forecast revenue by product',sample));
  assert.throws(()=>question('select count(*) from sheet',sample));
});
test('negative credits, fractions and zero denominators',()=>{
  assert.equal(cents('-0.02'),-2);
  assert.throws(()=>cents('1.001'));
  const s=parseCSV('a,b\nx,0.10\nx,0.20\ny,-0.30');
  const result=calculate(s,question('sum b by a',s));
  assert.equal(result.total,0);
  assert.ok(verify(s,question('sum b by a',s),result));
  for(const t of [s,parseCSV('a,b\nx,0\ny,0')])
    assert.throws(()=>calculate(t,question('percentage of b by a',t)));
});
test('spreadsheet exports protect formula-like labels and retain source coordinates',()=>{
  const s=parseCSV('a,b\n=2+4,22\n__proto__,10');
  const p=question('sum b by a',s);
  const result=calculate(s,p);
  assert.ok(csvResult(p,result).includes('"\'=2+4"'));
  assert.equal(result.groups,2);
  assert.ok(verify(s,p,result));
});
test('reordering columns on a second import changes the evidence addresses',()=>{
  const s=parseCSV('amount,region\n3,West'),t=parseCSV('region,amount\nWest,3');
  assert.equal(letter(question('sum amount by region',s).metric),'A');
  assert.equal(letter(question('sum amount by region',t).metric),'B');
});
