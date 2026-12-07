const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(root,p),'utf8');
const ctx = vm.createContext({});
vm.runInContext(read('static/faq.js')+'\nglobalThis.faq={entries:FRAMAT_FAQ,visible:faqVisible,matches:faqMatches};',ctx);
const {entries,visible,matches}=ctx.faq;
test('unique FAQ identifiers and complete local procedures',()=>{
 assert.equal(new Set(entries.map(e=>e.id)).size,entries.length);
 assert.ok(entries.length>=15);
 for(const item of entries) assert.ok(item.question&&item.answer&&item.category);
});
test('accent-insensitive search and combined keywords',()=>{
 assert.ok(matches(entries.find(e=>e.id==='search'),'apercu PDF'));
 assert.ok(matches(entries.find(e=>e.id==='create'),'créér ORLI'));
 assert.ok(!matches(entries.find(e=>e.id==='search'),'zzzz-no-result'));
});
test('admin and permission filters',()=>{
 assert.ok(!visible(entries.find(e=>e.id==='admin'),{admin:false},()=>true));
 assert.ok(visible(entries.find(e=>e.id==='admin'),{admin:true},()=>true));
 assert.ok(!visible(entries.find(e=>e.id==='create'),{admin:false},()=>false));
 assert.ok(visible(entries.find(e=>e.id==='create'),{admin:false},()=>true));
});
test('FAQ integrated into navigation, chatbot remains separate',()=>{
 assert.match(read('static/app.js'),/\['assistant','info','FAQ'\]/);
 assert.match(read('static/internal-premium.js'),/assistant: 'FAQ'/);
 assert.match(read('static/assistant.js'),/function assistantPage\(\)\{return faqPage\(\)\}/);
 assert.match(read('static/assistant.js'),/function chatbotPage\(\)\{return renderAssistantPage\(true\)\}/);
 assert.match(read('static/index.html'),/assets\/faq\.js/);
 assert.match(read('static/index.html'),/assets\/brand\/faq\.css/);
 assert.match(read('static/app.js'),/\['pilot','clipboard','Recette pilote'\]/);
});
