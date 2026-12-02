/* Run against actual Django filters.js, either installed beside nav_sidebar.js
   or extracted beside a pinned django-X.Y.Z.js by scripts/ci_support.py. */
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import path from 'node:path';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
const {JSDOM,VirtualConsole}=createRequire(import.meta.url)('jsdom');
const source=readFileSync(new URL('../src/nova_admin/static/nova_admin/appearance.js',import.meta.url),'utf8');
const enhancements=readFileSync(new URL('../src/nova_admin/static/nova_admin/enhancements.js',import.meta.url),'utf8');
let paths=process.argv.slice(2);
if(!paths.length)paths=[execFileSync(process.env.PYTHON||'python3',['-c','from pathlib import Path; import django; print(Path(django.__file__).parent / "contrib/admin/static/admin/js/filters.js")'],{encoding:'utf8'}).trim()];
paths=paths.map(file=>path.basename(file)==='nav_sidebar.js'?path.join(path.dirname(file),'filters.js'):/^django-\d+\.\d+\.\d+\.js$/.test(path.basename(file))?file.replace(/\.js$/,'-filters.js'):file);
const delay=()=>new Promise(resolve=>setTimeout(resolve,0));
let count=0;
for(const file of paths){
 const upstream=readFileSync(file,'utf8');
 async function setup(options={}){
  const errors=[],console=new VirtualConsole();console.on('jsdomError',e=>errors.push(e));
  const form='<form class="nova-theme-switcher" method="post" action="/admin/_theme/preference/"><input type="hidden" name="csrfmiddlewaretoken" value="test-only"><input type="hidden" name="next" value="/admin/catalog/product/?q=x"><select id="nova-admin-mode" name="mode"><option value="light">Light</option><option value="dark">Dark</option></select><select id="nova-admin-palette" name="palette"><option value="default">Default</option><option value="plum">Plum</option></select><button type="submit">Apply</button></form>';
  const dom=new JSDOM(`<!doctype html><body class="nova-admin">${options.noAppearance?form:`<details class="nova-appearance"><summary>Appearance settings</summary>${form}</details>`}<details data-filter-title="Status" open><summary>By status</summary><p>Native filter</p></details><form id="business"><input name="unsaved" value="preserved"></form></body>`,{runScripts:'outside-only',url:'https://example.invalid/admin/catalog/product/',virtualConsole:console});
  const w=dom.window,d=w.document,values=new Map(Object.entries(options.storage||{}));const writes=[];
  const storage={getItem:k=>values.get(k)??null,setItem:(k,v)=>{writes.push([k,String(v)]);values.set(k,String(v));}};
  const storageDenied=new w.DOMException('Storage denied','SecurityError');let storageDenials=0;
  const denyStorage=()=>{storageDenials++;throw storageDenied;};
  if(options.denyStorage)assert.throws(denyStorage,error=>error===storageDenied&&error.name==='SecurityError');
  Object.defineProperty(w,'sessionStorage',{get(){if(options.denyStorage)return denyStorage();return storage;}});
  Object.defineProperty(w,'localStorage',{get(){throw Error('Appearance must not use storage');}});
  for(const key of ['fetch','XMLHttpRequest','open'])w[key]=()=>{throw Error('No preference requests or windows');};
  w.CSS={escape:value=>String(value)};
  const preference=d.querySelector('.nova-appearance'),filter=d.querySelector('[data-filter-title]'),originalForm=d.querySelector('.nova-theme-switcher');
  let nativeError,nativeStorageDenials=0,submits=0;originalForm.addEventListener('submit',event=>{event.preventDefault();submits++;});
  const runNative=()=>{const before=storageDenials;try{w.eval(upstream);}catch(error){nativeError=error;}finally{nativeStorageDenials+=storageDenials-before;}};
  if(options.nativeFirst){runNative();w.eval(source);}else{w.eval(source);runNative();}
  await delay();
  return{w,d,preference,filter,originalForm,nativeError,nativeStorageDenials,writes,storage,
   async toggle(element,open){element.open=open;await delay();},
   finish(){assert.deepEqual(errors,[]);assert.equal(submits,0);w.close();}};
 }
 async function test(name,run){try{await run();count++;}catch(error){error.message=`${file}: appearance ${name}: ${error.message}`;throw error;}}
 await test('guard before native hook prevents undefined filter storage',async()=>{const r=await setup();const before=r.storage.getItem('django.admin.filtersState');await r.toggle(r.preference,true);await r.toggle(r.preference,false);assert.equal(r.storage.getItem('django.admin.filtersState'),before);assert.equal(r.preference.hasAttribute('data-filter-title'),false);r.finish();});
 await test('capture guard also works when native listener was registered first',async()=>{const r=await setup({nativeFirst:true});const before=r.storage.getItem('django.admin.filtersState');await r.toggle(r.preference,true);await r.toggle(r.preference,false);assert.equal(r.storage.getItem('django.admin.filtersState'),before);r.finish();});
 await test('genuine native filter still persists open and closed state',async()=>{const r=await setup();await r.toggle(r.filter,false);assert.equal(JSON.parse(r.storage.getItem('django.admin.filtersState')).Status,false);await r.toggle(r.filter,true);const state=JSON.parse(r.storage.getItem('django.admin.filtersState'));assert.equal(state.Status,true);assert.equal(Object.hasOwn(state,'undefined'),false);r.finish();});
 await test('stored native filter states restored without appearance history or key cleanup',async()=>{const r=await setup({storage:{'django.admin.filtersState':'{"Status":false,"undefined":true}'}});assert.equal(r.filter.open,false);assert.equal(r.preference.open,false);const before=r.storage.getItem('django.admin.filtersState');await r.toggle(r.preference,true);await r.toggle(r.preference,false);assert.equal(r.storage.getItem('django.admin.filtersState'),before);r.finish();});
 // Node 26/JSDOM may turn a denied bare-global getter into ReferenceError; strict SecurityError preflight plus native denial/interruption checks preserve this scenario.
 await test('blocked storage does not disable the disclosure or original form',async()=>{const r=await setup({denyStorage:true});assert.ok(r.nativeStorageDenials>0,'Native filters must reach the controlled storage denial');assert.ok(r.nativeError,'Native filters must stop when storage is denied');await r.toggle(r.preference,true);assert.equal(r.preference.open,true);assert.equal(r.d.querySelector('#nova-admin-mode').disabled,false);assert.equal(r.originalForm.isConnected,true);assert.deepEqual(r.writes,[]);r.finish();});
 await test('form nodes values tokens business state and host change listeners remain original',async()=>{const r=await setup(),mode=r.d.querySelector('#nova-admin-mode'),token=r.d.querySelector('[name=csrfmiddlewaretoken]');let changed=0;mode.addEventListener('change',()=>changed++);mode.value='dark';mode.dispatchEvent(new r.w.Event('change',{bubbles:true}));const values=[...new r.w.FormData(r.originalForm)];await r.toggle(r.preference,true);await r.toggle(r.preference,false);assert.equal(changed,1);assert.equal(r.d.querySelector('.nova-theme-switcher'),r.originalForm);assert.equal(r.d.querySelector('[name=csrfmiddlewaretoken]'),token);assert.deepEqual([...new r.w.FormData(r.originalForm)],values);assert.equal(r.d.querySelector('#business input').value,'preserved');r.finish();});
 await test('reinitialization affects only the settings toggle and no field events',async()=>{const r=await setup();r.w.eval(source);let changes=0;r.originalForm.addEventListener('change',()=>changes++);r.d.querySelector('#nova-admin-palette').dispatchEvent(new r.w.Event('change',{bubbles:true}));await r.toggle(r.preference,true);await r.toggle(r.filter,false);assert.equal(changes,1);assert.equal(JSON.parse(r.storage.getItem('django.admin.filtersState')).Status,false);r.finish();});
 await test('missing settings disclosure leaves native recovery form and native filter untouched',async()=>{const r=await setup({noAppearance:true});assert.equal(r.preference,null);assert.equal(r.originalForm.method,'post');await r.toggle(r.filter,false);assert.equal(JSON.parse(r.storage.getItem('django.admin.filtersState')).Status,false);r.finish();});

 // Run the generated date filter against the same real Django script supplied
 // by CI. The enhancement must run first; filters.js alone owns group state.
 async function dateSetup({structure='external',pathname='/admin/catalog/product/',field='starts_on',state={}}={}) {
  const errors=[],virtualConsole=new VirtualConsole();
  virtualConsole.on('jsdomError',error=>errors.push(error));
  const filterTag=structure==='internal'?'search':'nav';
  const filter=`<${filterTag} id="changelist-filter"><h2>筛选</h2>
    <details data-filter-title="专题开始日期" open><summary>以 专题开始日期</summary><ul><li><a href="?status=active">有效</a></li></ul></details>
    <details data-filter-title="Category"><summary>以 分类</summary><ul><li><a href="?category=2">分类</a></li></ul></details>
   </${filterTag}>`;
  const dates=`<section data-nova-date-hierarchy data-nova-date-field="${field}" data-nova-date-summary="以 专题开始日期">
    <h3 id="nova-date-hierarchy-heading" hidden>专题开始日期</h3>
    <nav class="toplinks"${structure==='internal'?' aria-labelledby="date-hierarchy-label"':''}>
     ${structure==='internal'?'<span id="date-hierarchy-label">Filter by 专题开始日期</span>':''}
     <a href="?q=kept&amp;o=-1&amp;_facets=True&amp;tag=one&amp;tag=two">全部日期</a>
     <a href="?q=kept&amp;o=-1&amp;_facets=True&amp;tag=one&amp;tag=two&amp;starts_on__year=2026">2026</a>
    </nav></section>`;
  const main=`<div>${dates}
    <form id="date-export" method="post"><input name="csrfmiddlewaretoken" value="export-token"><textarea name="note">Original export note</textarea><button name="export" value="1">Export</button></form>
    <form id="changelist-form" method="post"><input name="csrfmiddlewaretoken" value="business-token"><input name="form-0-stock" value="7"><input type="checkbox" name="_selected_action" value="3" checked><button name="_save" value="Save">Save</button></form>
   </div>`;
  const inner=structure==='internal'?`<div class="changelist-form-container">${filter}${main}</div>`:`<div class="changelist-form-container">${main}</div>${filter}`;
  const dom=new JSDOM(`<!doctype html><body class="nova-admin"><div id="changelist">${inner}</div></body>`,{runScripts:'outside-only',url:`https://example.invalid${pathname}`,virtualConsole});
  const w=dom.window,d=w.document;
  w.CSS={escape:value=>String(value)}; // Fixture keys need no escaping inside a quoted selector.
  const stateKey='django.admin.filtersState';
  w.sessionStorage.setItem(stateKey,JSON.stringify(state));
  const writes=[],originalSet=w.Storage.prototype.setItem;
  w.Storage.prototype.setItem=function(key,value){writes.push([key,String(value)]);return originalSet.call(this,key,value);};
  const section=d.querySelector('[data-nova-date-hierarchy]');
  const links=[...section.querySelectorAll('a')],linkMarkup=links.map(link=>link.outerHTML);
  const forms=[...d.forms],controls=[...d.querySelectorAll('input,textarea,button')],owners=controls.map(control=>control.form);
  d.querySelector('[name="form-0-stock"]').value='31';
  d.querySelector('[name="note"]').value='Unsaved export & note';
  const payloads=forms.map(form=>[...new w.FormData(form)]);
  w.eval(enhancements);
  const group=d.querySelector('details[data-nova-date-hierarchy]');
  assert.ok(group,'Date enhancement must provide a native details before filters.js runs');
  assert.equal(group.open,true,'Date groups start open before native state is restored');
  assert.equal(group.dataset.filterTitle,`nova.date_hierarchy:${pathname}:${field}`);
  w.eval(upstream);
  await delay();
  return {w,d,group,writes,stateKey,dateKey:group.dataset.filterTitle,
   plain:d.querySelector('[data-filter-title="专题开始日期"]'),category:d.querySelector('[data-filter-title="Category"]'),
   state:()=>JSON.parse(w.sessionStorage.getItem(stateKey)),
   async clickSummary(element){element.querySelector(':scope > summary').click();await delay();},
   assertContracts(){
    assert.deepEqual([...group.querySelectorAll(':scope > ul > li > a')],links);
    assert.deepEqual(links.map(link=>link.outerHTML),linkMarkup);
    assert.deepEqual([...d.forms],forms);
    assert.deepEqual(controls.map(control=>control.form),owners);
    assert.deepEqual(forms.map(form=>[...new w.FormData(form)]),payloads);
    assert.equal(d.querySelector('#date-export').closest('#changelist-filter'),null);
    assert.equal(section.isConnected,false);
    assert.deepEqual(errors,[]);
   },close:()=>w.close()};
 }
 for(const structure of ['external','internal']) {
  await test(`${structure} native date group uses Django persistence and survives a fresh document`,async()=>{
   const unrelatedKey='nova.date_hierarchy:/admin/catalog/event/:starts_on';
   const r=await dateSetup({structure,state:{'专题开始日期':false,Category:true,[unrelatedKey]:false}});
   let saved;
   try {
    assert.equal(r.group.open,true,'A normal filter with the same label must not collapse the date group');
    assert.equal(r.plain.open,false);
    assert.equal(r.category.open,true);
    assert.equal(r.group.querySelector('summary').textContent,r.plain.querySelector('summary').textContent);
    r.writes.length=0;
    await r.clickSummary(r.group);
    assert.equal(r.group.open,false);
    assert.equal(r.plain.open,false);
    assert.equal(r.category.open,true);
    assert.deepEqual(r.state(),{'专题开始日期':false,Category:true,[unrelatedKey]:false,[r.dateKey]:false});
    assert.ok(r.writes.length>0,'Native toggle must persist through Django filters.js');
    assert.ok(r.writes.every(([key])=>key===r.stateKey),'Date disclosure must not create separate persistence');
    saved=r.state();
    r.assertContracts();
   } finally {r.close();}
   const refreshed=await dateSetup({structure,state:saved});
   try {
    assert.equal(refreshed.group.open,false,'A new document restores the date group from Django state');
    assert.equal(refreshed.plain.open,false);
    assert.equal(refreshed.category.open,true);
    await refreshed.clickSummary(refreshed.group);
    assert.equal(refreshed.group.open,true);
    assert.equal(refreshed.state()[refreshed.dateKey],true);
    assert.equal(refreshed.state()['专题开始日期'],false);
    assert.equal(refreshed.state()[unrelatedKey],false);
    await refreshed.clickSummary(refreshed.plain);
    assert.equal(refreshed.plain.open,true);
    assert.equal(refreshed.group.open,true);
    assert.equal(refreshed.state()['专题开始日期'],true);
    assert.equal(refreshed.state()[refreshed.dateKey],true);
    refreshed.assertContracts();
   } finally {refreshed.close();}
  });
  await test(`${structure} date state is isolated by model path and date field`,async()=>{
   const originalKey='nova.date_hierarchy:/admin/catalog/product/:starts_on';
   for(const options of [{pathname:'/admin/catalog/event/'},{field:'ends_on'}]) {
    const r=await dateSetup({structure,...options,state:{[originalKey]:false,'专题开始日期':true}});
    try {
     assert.notEqual(r.dateKey,originalKey);
     assert.equal(r.group.open,true);
     assert.equal(r.plain.open,true);
     await r.clickSummary(r.group);
     assert.equal(r.state()[r.dateKey],false);
     assert.equal(r.state()[originalKey],false);
     assert.equal(r.state()['专题开始日期'],true);
     r.assertContracts();
    } finally {r.close();}
   }
  });
 }
 console.log(`Appearance DOM: passed with ${file}`);
}
console.log(`${count} appearance DOM scenarios passed (${paths.length} Django script versions).`);
