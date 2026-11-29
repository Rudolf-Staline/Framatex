/* Framatex Assist — guide local et conversation avec sources. */
'use strict';
const FRAMAT_GUIDE_QUICK = [
 ['Où déposer une facture ?', 'Déposer une facture','folder'],
 ['Voir mes priorités', 'Mes priorités','activity'],
 ['Comment vérifier une exigence client ?', 'Exigences client','file'],
 ['Comment retrouver une pièce ?', 'Retrouver un document','search'],
 ['Expliquer le statut d’un dossier', 'Comprendre un statut','info'],
 ['Quelles sont les anomalies et les priorités ?', 'Analyser les priorités','activity'],
];
let assistantThread = [];
let assistantContextLaunch = null;
let assistantConversation = null;
let assistantRailConversation = null;
let assistantGeneration = 0;
function resetAssistant(){
 assistantThread=[];assistantContextLaunch=null;assistantConversation=null;assistantRailConversation=null;assistantGeneration++;
}
function openGuide(){return assistantPage()}
function assistantQuickButtons(className='assistant-quick-chip'){
 return FRAMAT_GUIDE_QUICK.map(([question,label,ico])=>`<button type="button" class="${className}" data-assistant-question="${e(question)}">${icon(ico)} ${e(label)}</button>`).join('');
}
function guideNavigation(response){
 return response?.destination?`<button class="assistant-followup" type="button" data-guide-destination>${icon('folder')} Ouvrir la rubrique ${icon('arrow')}</button>`:'';
}
const ASSISTANT_BADGES=Object.freeze({
 missing:'Manquant',pending_validation:'À valider',to_verify:'À vérifier',incompatible:'Incompatible',
 urgent:'Échéance dépassée',high:'À traiter',normal:'À suivre',
});
function assistantSourceButton(source,shortLabel){
 if(!source)return '';
 const label=e(source.entry.label);
 return `<button class="assistant-followup" type="button" data-assistant-source="${source.index}" title="${label}">${icon('folder')} <span>${shortLabel?`${e(shortLabel)}<span class="sr-only"> · ${label}</span>`:label}</span></button>`;
}
function assistantComparison(section,sources){
 const rows=section.items.map(item=>{
  const order=item.order;
  const fields=Object.entries(order.fields).map(([label,value])=>`<div><dt>${e(label)}</dt><dd>${e(value)}</dd></div>`).join('');
  return `<tr><th scope="row"><strong>${e(order.reference)}</strong>${order.name!==order.reference?`<span class="assistant-comparison-name">${e(order.name)}</span>`:''}${assistantSourceButton(sources.get(item.source_id),'Ouvrir le dossier')}</th><td><span class="assistant-status">${e(order.status||'Non renseigné')}</span></td><td>${fields?`<dl>${fields}</dl>`:'<span class="assistant-muted">Non renseigné</span>'}</td></tr>`;
 }).join('');
 return `<div class="assistant-table-scroll" role="region" aria-label="${e(section.title)}" tabindex="0"><table class="assistant-comparison"><caption class="sr-only">${e(section.title)}</caption><thead><tr><th scope="col">Commande</th><th scope="col">Statut</th><th scope="col">Données de production</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function assistantAnswerItems(section,sources){
 const tag=section.ordered?'ol':'ul';
 const items=section.items.map(item=>{
  const link=assistantSourceButton(sources.get(item.source_id), sources.get(item.source_id)?.entry.note_id ? "Ouvrir la note" : null);
  const badge=Object.hasOwn(ASSISTANT_BADGES,item.status)?ASSISTANT_BADGES[item.status]:null;
  if(!badge)return `<li><p>${e(item.text)}</p>${link}</li>`;
  return `<li><div class="assistant-finding"><div class="assistant-finding-head"><strong>${e(item.heading)}</strong><span class="assistant-status" data-status="${e(item.status)}">${e(badge)}</span></div><p>${e(item.detail||item.text)}</p>${link}</div></li>`;
 }).join('');
 return items?`<${tag} class="${section.ordered?'assistant-answer-steps':'assistant-answer-items'}">${items}</${tag}>`:'';
}
function assistantResponseContent(response){
 const sources=new Map((response.citations||[]).map((entry,index)=>[entry.id,{entry,index}]));
 const sections=(response.sections||[]).map(section=>{
  const content=section.comparison&&section.items.length&&section.items.every(item=>item.order)
   ?assistantComparison(section,sources):assistantAnswerItems(section,sources);
  return `<section class="assistant-answer-section"><h3>${e(section.title)}</h3>${section.note?`<p class="assistant-answer-note">${e(section.note)}</p>`:''}${content}</section>`;
 }).join('');
 return `<h2 class="assistant-answer-title">${e(response.title||'Framatex Assist')}</h2>${sections||`<p class="assistant-answer-paragraph">${e(response.answer)}</p>`}${guideNavigation(response)}${response.source?`<small class="assistant-answer-origin">${e(response.source)}</small>`:''}`;
}
function guideMessage(kind, value, response=null){
 const isBot=kind==='bot';
 return `<div class="assistant-msg assistant-msg-${isBot?'bot':'user'}">${isBot?`<span class="assistant-msg-avatar">${icon('layers')}</span>`:''}<div class="assistant-bubble">${isBot?assistantResponseContent(response||{answer:value}):`<p>${e(value)}</p>`}</div></div>`;
}
function bindGuideNavigation(bubble,response){
 bubble.querySelectorAll('[data-guide-destination], [data-assistant-source]').forEach(button=>{
  button.addEventListener('click',async()=>{try{
   const source=response.citations?.[button.dataset.assistantSource];
   const target=source||response;
   if(source?.note_id){
    const note=await api('/api/workspace/business-memory/'+encodeURIComponent(source.note_id));
    modal('Note de mémoire métier',bmNoteCard(note),true);
    bmBindNotes(overlay,()=>Promise.resolve());
   }else if(target.launch_id&&(source||target.destination==='detail')){
    await openLaunch(target.launch_id,target.folder||state.folder);
    if(source?.document_id)openVersions(source.document_id);
    else focusWorkspaceArea(target.area);
   }else if(target.destination)await navigate(target.destination);
  }catch(err){showErr(err)}});
 });
}
function paintAssistantThread(revealResponse=false){
 const area=app.querySelector('#assistant-thread');if(!area)return;
 area.innerHTML=`<div class="assistant-msg assistant-msg-bot"><span class="assistant-msg-avatar">${icon('layers')}</span><div class="assistant-bubble"><strong>Bonjour !</strong><p>Je peux vous guider dans Framatex, retrouver une rubrique, expliquer une procédure ou consulter la mémoire métier. Que souhaitez-vous faire ?</p></div></div>`+assistantThread.map(item=>guideMessage(item.kind,item.text,item.response)).join('');
 area.querySelectorAll('.assistant-msg').forEach((message,index)=>{
  const response=assistantThread[index-1]?.response;
  if(response)bindGuideNavigation(message,response);
 });
 if(revealResponse)revealAssistantMessage(area,area.lastElementChild);
 else area.scrollTop=area.scrollHeight;
}
function revealAssistantMessage(area,message){
 if(message)area.scrollTop+=message.getBoundingClientRect().top-area.getBoundingClientRect().top-12;
}
async function askGuide(question, area='assistant'){
 const q=String(question||'').trim();if(q.length<2||q.length>1000)return;
 const isMain=area==='assistant';
 const generation=assistantGeneration;
 const input=app.querySelector(isMain?'#assistant-question':'#rail-question');
 const form=app.querySelector(isMain?'#assistant-form':'#rail-form');
 if(form?.dataset.busy==='1')return;
 if(form)form.dataset.busy='1';if(input)input.disabled=true;
 const submit=form?.querySelector('button[type="submit"]');if(submit)submit.disabled=true;
 let miniResult=null;
 if(isMain){assistantThread.push({kind:'user',text:q});paintAssistantThread()}
 else {
  const panel=app.querySelector('#inline-chat');if(panel){
   panel.insertAdjacentHTML('beforeend',guideMessage('user',q));
   panel.insertAdjacentHTML('beforeend',`<div class="assistant-msg assistant-msg-bot pending"><span class="assistant-msg-avatar">${icon('layers')}</span><div class="assistant-bubble"><p>Je vérifie la procédure…</p></div></div>`);
   miniResult=panel.querySelector('.pending:last-child');panel.scrollTop=panel.scrollHeight;
  }
 }
 try{
  const response=await api('/api/assistant/chat',{method:'POST',body:JSON.stringify({
   question:q,launch_id:isMain?assistantContextLaunch:null,conversation:isMain?assistantConversation:assistantRailConversation
  })});
  if(generation!==assistantGeneration||!state.me)return;
  if(Object.hasOwn(response,'conversation')){
   if(isMain){assistantContextLaunch=null;assistantConversation=response.conversation}
   else if(form?.isConnected)assistantRailConversation=response.conversation;
  }
  if(isMain){assistantThread.push({kind:'bot',text:response.answer,response});paintAssistantThread(true)}
  else if(miniResult){
   const b=miniResult.querySelector('.assistant-bubble');
   b.innerHTML=assistantResponseContent(response);
   bindGuideNavigation(b,response);
   miniResult.classList.remove('pending');revealAssistantMessage(miniResult.parentElement,miniResult);
  }
 }catch(err){
  if(generation!==assistantGeneration||!state.me||err.cancelled)return;
  if(isMain){assistantThread.push({kind:'bot',text:'Impossible de traiter cette question pour le moment. '+(err.message||'')});paintAssistantThread()}
  else if(miniResult)miniResult.querySelector('.assistant-bubble').textContent=err.message||'Réponse indisponible.';
 }finally{
  if(form)form.dataset.busy='0';if(input)input.disabled=false;if(submit)submit.disabled=false;
  if(input){input.value='';input.focus({preventScroll:true})}
 }
}
function bindInlineAssistant(){
 assistantRailConversation=null;
 const form=app.querySelector('#rail-form');
 form?.addEventListener('submit',ev=>{ev.preventDefault();askGuide(form.querySelector('input')?.value,'rail')});
 app.querySelectorAll('[data-rail-question]').forEach(b=>b.addEventListener('click',()=>askGuide(b.dataset.railQuestion,'rail')));
}
async function assistantPage(){
 if(state.view==='detail'&&state.detail?.id)assistantContextLaunch=state.detail.id;
 state.view='assistant';
 if(!state.launches?.length)try{state.launches=await api('/api/launches')}catch{state.launches=[]}
 const recent=state.launches.slice(0,3);
 mount(`<div class="assistant-page"><div class="assistant-main"><div class="assistant-page-heading"><div><div class="page-kicker"><span class="assistant-page-dot"></span> VOTRE ASSISTANT DOCUMENTAIRE</div><h1>Framatex <span>Assist</span></h1><p>Je vous aide à retrouver une information, comprendre une procédure<br> ou naviguer dans Framatex.</p></div><button type="button" id="assistant-reset" class="secondary">${icon('plus')} Nouvelle conversation</button></div><div class="assistant-thread" id="assistant-thread" role="log" aria-live="polite" aria-label="Conversation"></div><div class="assistant-composer-sticky"><div class="assistant-quick">${assistantQuickButtons()}</div><form id="assistant-form" class="assistant-chat-form"><label for="assistant-question" class="sr-only">Votre question</label>${icon('file')}<textarea id="assistant-question" rows="2" autocomplete="off" maxlength="1000" minlength="2" required placeholder="Écrivez votre question…"></textarea><button type="submit" aria-label="Envoyer">${icon('arrow')}</button></form><small>Réponses basées sur les procédures locales et les données accessibles.</small></div></div><aside class="assistant-context"><section class="assistant-context-card assistant-context-top"><span class="assistant-context-brand">${icon('layers')}</span><div><span class="section-index">CONTEXTE DANS FRAMATEX</span><h3>Framatex Assist <i class="chat-online"></i></h3><p>Connecté à votre espace de travail</p></div></section><section class="assistant-context-card"><span class="section-index">RUBRIQUES FRÉQUENTES</span><div class="assistant-context-links"><button data-assistant-question="Où déposer une facture ?">${icon('folder')}<span><strong>Déposer une facture</strong><small>Procédure et emplacements</small></span>${icon('arrow')}</button><button data-assistant-question="Comment retrouver une pièce ?">${icon('search')}<span><strong>Rechercher un document</strong><small>Filtres et critères</small></span>${icon('arrow')}</button><button data-assistant-question="Expliquer le statut d’un dossier">${icon('file')}<span><strong>Comprendre un statut</strong><small>En validation, en cours, à compléter…</small></span>${icon('arrow')}</button><button data-assistant-question="Quelles sont les règles de classement ?">${icon('folder')}<span><strong>Règles de classement</strong><small>Arborescence et types de pièces</small></span>${icon('arrow')}</button></div></section><section class="assistant-context-card"><div class="assistant-context-card-head"><span class="section-index">DOSSIERS RÉCENTS</span><button class="text-arrow" id="assistant-show-launches">Tous les dossiers ${icon('arrow')}</button></div><div class="assistant-context-links">${recent.length?recent.map(l=>`<button data-assistant-launch="${e(l.id)}">${icon('folder')}<span><strong>${e(l.name)}</strong><small>${e(l.order_ref||'Lancement sans référence de commande')}</small></span>${icon('arrow')}</button>`).join(''):'<p class="assistant-context-empty">Aucun dossier accessible.</p>'}</div></section><section class="assistant-context-card assistant-context-help">${icon('info')}<div><span class="section-index">BESOIN D’AIDE ?</span><h3>Une autre question ?</h3><p>Je peux vous guider vers une fonction ou expliquer une procédure existante.</p></div></section></aside></div>`,'Framatex Assist');
 paintAssistantThread();
 app.querySelector('#assistant-question')?.addEventListener('keydown',event=>{
  if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();event.target.form.requestSubmit()}
 });
 app.querySelector('#assistant-form')?.addEventListener('submit',ev=>{ev.preventDefault();askGuide(app.querySelector('#assistant-question')?.value)});
 app.querySelectorAll('[data-assistant-question]').forEach(b=>b.addEventListener('click',()=>askGuide(b.dataset.assistantQuestion)));
 app.querySelector('#assistant-reset')?.addEventListener('click',()=>{resetAssistant();paintAssistantThread();app.querySelector('#assistant-question')?.focus()});
 app.querySelector('#assistant-show-launches')?.addEventListener('click',()=>navigate('launches'));
 app.querySelectorAll('[data-assistant-launch]').forEach(b=>b.addEventListener('click',()=>openLaunch(b.dataset.assistantLaunch)));
}
