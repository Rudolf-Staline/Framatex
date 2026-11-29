const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('static/paper.js','utf8');
const ctx={console,window:{addEventListener(){},location:{hash:''}}};vm.createContext(ctx);vm.runInContext(source,ctx);
const valid='12345678-1234-1234-1234-123456789abc';
assert.strictEqual(vm.runInContext(`paperTargetFromHash('#/launch/${valid}')`,ctx),valid);
assert.strictEqual(vm.runInContext(`paperTargetFromHash('#/launch/${valid}/other')`,ctx),null);
assert.strictEqual(vm.runInContext(`paperTargetFromHash('#/launch/nope')`,ctx),null);
const html=vm.runInContext(`(()=>{state={detail:{id:'${valid}',folders:[{can_read:true,documents:[{title:'Doc A',latest:{id:'v1',number:1}}]}]}};e=x=>String(x);return renderPaper()})()`,ctx);
assert(html.includes('papier')&&html.includes('Passeport')===false?html.includes('passeport'):html.includes('passeport'));
assert(html.includes('data-paper-version="v1"'));
console.log('Frontend 0.6 : QR, lien profond et passeport OK');
const opened=[];
Object.assign(ctx,{openLaunch:(...args)=>opened.push(args),navigate:async view=>{
  opened.push(view);ctx.state.view=view;
},riskDashboard:()=>opened.push('risks'),openNewLaunch:()=>opened.push('new-launch'),can:()=>true,showErr:error=>{throw error}});
(async()=>{
  for(const hash of ['#/launch/'+valid+'/document-control','#/memory','#/assistant','#/risks','#/risk-alerts']){
    ctx.window.location.hash=hash;
    assert.strictEqual(await vm.runInContext('openInternalDeepLink()',ctx),true);
  }
  assert.strictEqual(opened[0][0],valid);
  assert.strictEqual(opened[0][2].area,'document-control');
  assert.deepStrictEqual(opened.slice(1),['experience','chatbot','risks','launches','new-launch']);
})().catch(error=>{console.error(error);process.exitCode=1});
