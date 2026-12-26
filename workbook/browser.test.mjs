import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const source=readFileSync(new URL('../docs/index.html',import.meta.url),'utf8');
const escaped=source.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;');
async function exercise() {
  const doc=document.querySelector('iframe').contentDocument;
  const get=id=>doc.getElementById(id);
  const check=(ok,reason)=>{ if(!ok) throw Error(reason); };
  const fits=()=>doc.documentElement.scrollWidth<=doc.documentElement.clientWidth+1;
  check(fits() && get('verified').textContent.includes('Recomputed'),'initial check');
  check(get('coords').children.length===7 && get('cell').textContent==='F2','initial cells');
  get('results').children[1].click();
  check(get('proof').textContent.includes('830'),'second group');
  get('pin').click();
  get('coords').firstChild.click();
  check(get('edit').value==='60.0','address jump');
  get('edit').value='61.25';
  get('apply').click();
  check(get('results').textContent.includes('831.25'),'changed group');
  check(get('delta').textContent==='+1.25','change against pinned group');
  get('editView').click();
  check(get('records').textContent.includes('61.25'),'edit log');
  get('records').querySelector('button').click();
  check(!get('dataView').hidden && get('edit').value==='61.25','history link');
  get('undo').click();
  check(get('delta').textContent==='0','restore baseline');
  get('op').value='mean';
  get('op').dispatchEvent(new doc.defaultView.Event('change'));
  check(get('baseline').textContent.includes('paused'),'do not compare incompatible results');
  get('op').value='sum';
  get('op').dispatchEvent(new doc.defaultView.Event('change'));
  check(!get('results').textContent.includes('831.25'),'undo');
  get('focus').click();
  check(get('body').children.length===7,'focus on contributors');
  get('query').value='forecast revenue';
  get('ask').requestSubmit();
  check(get('download').disabled && !get('error').hidden && !get('coords').children.length,'refusal');
  get('reset').click();
  check(get('error').hidden && get('results').children.length===4,'reset');

  const win=doc.defaultView;
  const transfer=new win.DataTransfer();
  const csv='Sales team,Net revenue\n'+'North & West,10\n'.repeat(60);
  transfer.items.add(new win.File([csv],'teams.csv',{type:'text/csv'}));
  get('file').files=transfer.files;
  await get('file').onchange({target:get('file')});
  check(get('unpin').hidden && get('records').children.length===0,'new sheet clears history and pin');
  check(get('filename').textContent==='teams.csv','open custom sheet');
  get('where').value='0';
  get('where').dispatchEvent(new win.Event('change'));
  get('ask').requestSubmit();
  check(get('error').hidden && get('results').textContent.includes('600'),'calculate picker labels');
  check(get('equal').value==='North & West','retain filter value');

  get('cell-A2').click();
  get('coords').lastChild.click();
  const next=get('coords').children[50];
  check(next.textContent==='B52','expanded addresses stay on the measure');
  next.click();
  check(get('cell').textContent==='B52' && get('edit').value==='10','jump to expanded address');
  get('query').value='count by missing';
  get('query').dispatchEvent(new win.Event('input'));
  get('ask').requestSubmit();
  check(!get('error').hidden && get('download').disabled,'edited question does not use picker plan');
  check(!doc.defaultView.performance.getEntriesByType('resource').some(r=>r.name.startsWith('http')),'remote resource');
  check(fits(),'horizontal overflow');
}
for(const width of [360,1360]) {
  test('standalone browser at '+width+'px',{skip:process.env.GITHUB_ACTIONS!=='true'},()=>{
    const dir=mkdtempSync(join(tmpdir(),'workbook-view-'));
    try {
      const page=join(dir,'exercise.html');
      writeFileSync(page,'<!doctype html><meta charset="utf-8"><output id="result">waiting</output>'+
        '<iframe height="920" width="'+width+'" srcdoc="'+escaped+'"></iframe><script>'+
        exercise.toString()+';window.onload=async()=>{try{await exercise();document.querySelector("output").textContent="passed"}'+
        'catch(e){document.querySelector("output").textContent=e.message}}</script>');
      const dom=execFileSync('google-chrome',['--headless','--disable-background-networking','--virtual-time-budget=3000',
        '--user-data-dir='+join(dir,'profile'),'--dump-dom',pathToFileURL(page).href],
        {encoding:'utf8',timeout:45000,maxBuffer:4_000_000});
      assert.equal(dom.match(/<output id="result">([^<]*)<\/output>/)?.[1],'passed',dom.slice(0,250));
    } finally {rmSync(dir,{recursive:true,force:true});}
  });
}
