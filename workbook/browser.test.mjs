import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';

const source=readFileSync(new URL('../docs/index.html',import.meta.url),'utf8');
const escaped=source.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;');
function exercise() {
  const doc=document.querySelector('iframe').contentDocument;
  const get=id=>doc.getElementById(id);
  const check=(ok,reason)=>{ if(!ok) throw Error(reason); };
  const fits=()=>doc.documentElement.scrollWidth<=doc.documentElement.clientWidth+1;
  check(fits() && get('verified').textContent.includes('Recomputed'),'initial check');
  check(get('coords').children.length===7 && get('cell').textContent==='F2','initial cells');
  get('results').children[1].click();
  check(get('proof').textContent.includes('830'),'second group');
  get('coords').firstChild.click();
  check(get('edit').value==='60.0','address jump');
  get('edit').value='61.25';
  get('apply').click();
  check(get('results').textContent.includes('831.25'),'changed group');
  get('undo').click();
  check(!get('results').textContent.includes('831.25'),'undo');
  get('focus').click();
  check(get('body').children.length===7,'focus on contributors');
  get('query').value='forecast revenue';
  get('ask').requestSubmit();
  check(get('download').disabled && !get('error').hidden && !get('coords').children.length,'refusal');
  get('reset').click();
  check(get('error').hidden && get('results').children.length===4,'reset');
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
        exercise.toString()+';window.onload=()=>{try{exercise();document.querySelector("output").textContent="passed"}'+
        'catch(e){document.querySelector("output").textContent=e.message}}</script>');
      const dom=execFileSync('google-chrome',['--headless','--disable-background-networking',
        '--user-data-dir='+join(dir,'profile'),'--dump-dom',pathToFileURL(page).href],
        {encoding:'utf8',timeout:45000,maxBuffer:4_000_000});
      assert.equal(dom.match(/<output id="result">([^<]*)<\/output>/)?.[1],'passed',dom.slice(0,250));
    } finally {rmSync(dir,{recursive:true,force:true});}
  });
}
