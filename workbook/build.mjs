import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
const read=name=>readFileSync(new URL(name,import.meta.url),'utf8').replaceAll('\r\n','\n');
const sample=JSON.stringify(read('../examples/sales.csv')).replaceAll('<','\\u003c');
const code=read('analysis.mjs').replace(/^export function /gm,'function ')+'\n'+read('ui.js');
if (/<\/script/i.test(code)) throw Error('Unexpected script end');
const html=read('page.html').replace('/* CSS */',()=>read('style.css'))
  .replace('/* JS */',()=>"(()=>{\n'use strict';\nconst sample="+sample+';\n'+code+'\n})();');
if(process.argv.includes('--check')){
  if(read('../docs/index.html')!==html) throw Error('Rebuild docs/index.html');
} else {
  mkdirSync(new URL('../docs/',import.meta.url),{recursive:true});
  writeFileSync(new URL('../docs/index.html',import.meta.url),html);
}
