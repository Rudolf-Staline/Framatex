'use strict';
// Navigation de la mémoire interne : toutes les données viennent des routes /api/workspace.
const BM_CATEGORY={incident:'Incident',retard:'Retard de livraison',qualite:'Non-conformité qualité',documentaire:'Problème documentaire',modification:'Modification de commande',communication:'Problème de communication',retour:'Retour positif',recommandation:'Recommandation',autre:'Autre'};
const BM_CRITICALITY={faible:'Faible',moyen:'Moyen',eleve:'Élevé'};
const BM_VALIDATION={pending:'À valider',validated:'Validé',rejected:'Rejeté'};
const BM_STATUS={open:'Ouvert',resolved:'Résolu'};
const BM_TYPE={client:'Client',fournisseur:'Fournisseur',atelier:'Atelier'};
const BM_FOLDER={jaune:'Sous-dossier jaune',rose:'Sous-dossier rose',bleu:'Sous-dossier bleu',vert:'Sous-dossier vert'};
const bmDay=value=>value?opsDay(value):'—';
const bmOptions=(items,empty)=>`<option value="">${empty}</option>${items.map(([key,label])=>`<option value="${e(key)}">${e(label)}</option>`).join('')}`;

function bmBindSearch(root,{type,selection,showCreate=true,scope=()=>({})}){
 const input=root.querySelector('[data-bm-search]'),results=root.querySelector('[data-bm-results]');
 let timer=0,token=0;
 const lookup=async()=>{
  const t=++token,query=input.value.trim();
  if(query.length<2){results.innerHTML='';return}
  const rows=await api('/api/workspace/partners?'+new URLSearchParams({q:query,party_type:type(),...scope()}));
  if(t!==token||!results.isConnected)return;
  results.innerHTML=rows.map(row=>`<button class="bm-choice" type="button" data-bm-id="${e(row.id)}"><strong>${e(row.name)}</strong><small>${e(BM_TYPE[row.party_type])} · ${row.match==='exact'?'Correspondance exacte':'Vérifier la correspondance'}</small></button>`).join('')
   +(showCreate?`<button class="bm-choice bm-new" type="button" data-bm-new>+ Créer « ${e(query)} » après vérification</button>`:'');
  results.querySelectorAll('[data-bm-id]').forEach(button=>button.onclick=()=>{const row=rows.find(item=>item.id===button.dataset.bmId);input.value=row.name;results.innerHTML='';selection(row)});
  results.querySelector('[data-bm-new]')?.addEventListener('click',async()=>{
   if(rows.some(row=>row.match==='exact')){toast('Sélectionnez la fiche existante.');return}
   if(rows.length&&!window.confirm('Des noms proches existent. Confirmez qu’il s’agit d’une entreprise distincte.'))return;
   try{const row=await api('/api/workspace/partners',{method:'POST',body:JSON.stringify({name:query,party_type:type()})});input.value=row.name;results.innerHTML='';selection(row);toast('Partenaire référencé')}catch(error){showErr(error)}
  });
 };
 input.addEventListener('input',()=>{selection(null);token++;results.innerHTML='';clearTimeout(timer);timer=setTimeout(()=>lookup().catch(showErr),250)});
 return ()=>{token++;clearTimeout(timer);results.innerHTML=''};
}

function bmNoteCard(row,actions=false){
 const details=[['Cause identifiée',row.cause],['Impact sur l’activité',row.impact],['Solution appliquée',row.solution],['Action préventive recommandée',row.recommendation]]
  .filter(([,value])=>value).map(([label,value])=>`<div><dt>${e(label)}</dt><dd>${e(value)}</dd></div>`).join('');
 return `<article class="bm-note" data-criticality="${e(row.criticality)}"><div class="bm-note-head"><strong>${e(row.party_name)} · ${e(BM_CATEGORY[row.category]||row.category)}</strong><span class="ops-pill">${e(BM_TYPE[row.party_type])}</span><span class="ops-pill ${row.status==='resolved'?'ok':'warn'}">${e(BM_STATUS[row.status]||row.status)}</span><span class="bm-criticality">Criticité : ${e(BM_CRITICALITY[row.criticality])}</span><span class="ops-pill ${row.validation_status==='validated'?'ok':''}">${e(BM_VALIDATION[row.validation_status])}</span>${row.preventive_alert_enabled?'<span class="ops-pill ok">Alerte préventive activée</span>':''}</div>
 <p>${e(row.body)}</p>${details?`<dl class="bm-risk-details">${details}</dl>`:''}
 <small>${bmDay(row.event_date||row.created_at)} · ${e(row.author)}${row.launch_id?` · ${e(row.order_ref||'Commande associée')}${row.folder_slug?` · ${e(BM_FOLDER[row.folder_slug]||row.folder_slug)}`:''}`:' · Note générale'}</small>
 <div class="bm-links">${row.launch_id?`<button class="link" data-bm-order="${e(row.launch_id)}">Ouvrir la commande</button>`:''}
 ${row.evidence_version_id?`<button class="link" data-bm-proof="${e(row.evidence_version_id)}">Voir le justificatif</button>`:''}
 ${actions&&row.can_edit?`<button class="link" data-bm-edit="${e(row.id)}">Modifier / clôturer</button>`:''}
 ${actions&&row.can_validate?`<button class="link" data-bm-validate="${e(row.id)}">Statuer sur la validation</button>`:''}</div></article>`;
}
function bmBindNotes(root,refresh){
 root.querySelectorAll('[data-bm-order]').forEach(b=>b.onclick=()=>{closeModal();openLaunch(b.dataset.bmOrder).catch(showErr)});
 root.querySelectorAll('[data-bm-proof]').forEach(b=>b.onclick=()=>paperPassport(b.dataset.bmProof));
 root.querySelectorAll('[data-bm-edit]').forEach(b=>b.onclick=()=>bmEditNote(b.dataset.bmEdit,refresh).catch(showErr));
 root.querySelectorAll('[data-bm-validate]').forEach(b=>b.onclick=()=>bmValidateNote(b.dataset.bmValidate,refresh).catch(showErr));
}
function bmRiskFields(prefix,note={}){
 const fields=[['cause','Cause identifiée'],['impact','Impact sur l’activité'],['solution','Solution appliquée'],['recommendation','Action préventive recommandée']];
 return `<div class="field"><label for="${prefix}-criticality">Criticité</label><select id="${prefix}-criticality">${Object.entries(BM_CRITICALITY).map(([k,v])=>`<option value="${k}" ${k===note.criticality?'selected':''}>${v}</option>`).join('')}</select></div>
 <div class="two-fields">${fields.map(([key,label])=>`<div class="field"><label for="${prefix}-${key}">${label} · facultatif</label><textarea id="${prefix}-${key}" maxlength="2000">${e(note[key]||'')}</textarea></div>`).join('')}</div>`;
}
function bmRiskValues(prefix){
 return {criticality:val(prefix+'-criticality'),cause:val(prefix+'-cause')||null,impact:val(prefix+'-impact')||null,
         solution:val(prefix+'-solution')||null,recommendation:val(prefix+'-recommendation')||null};
}
async function bmValidateNote(id,refresh){
 const note=await api(`/api/workspace/business-memory/${encodeURIComponent(id)}`);
 modal('Valider un retour métier',`<form id="bm-validation">
 <p class="modal-desc">${e(note.party_name)} · ${e(note.order_ref||'Note générale')}</p>
 <div class="field"><label for="bm-validation-status">Décision</label><select id="bm-validation-status">${Object.entries(BM_VALIDATION).map(([k,v])=>`<option value="${k}" ${k===note.validation_status?'selected':''}>${v}</option>`).join('')}</select></div>
 <label><input id="bm-alert" type="checkbox" ${note.preventive_alert_enabled?'checked':''}> Activer l’alerte préventive pour ce retour</label>
 <p class="ops-muted">Un retour validé, une fiche partenaire et une action préventive sont requis. Le déclenchement dans les commandes sera raccordé ultérieurement.</p>
 <div class="field"><label for="bm-validation-reason">Motif de la décision</label><textarea id="bm-validation-reason" minlength="12" maxlength="1000" required></textarea></div>
 <button class="primary" type="submit">Enregistrer la décision</button></form>`);
 const status=overlay.querySelector('#bm-validation-status'),alert=overlay.querySelector('#bm-alert');
 const toggle=()=>{alert.disabled=status.value!=='validated'||!note.recommendation||!note.partner_id;if(alert.disabled)alert.checked=false};
 status.onchange=toggle;toggle();
 overlay.querySelector('#bm-validation').onsubmit=async event=>{event.preventDefault();try{
  await api(`/api/workspace/business-memory/${encodeURIComponent(id)}/validation`,{method:'POST',body:JSON.stringify({validation_status:status.value,preventive_alert_enabled:alert.checked,reason:val('bm-validation-reason')})});
  closeModal();await refresh();
 }catch(error){showErr(error)}};
}
async function bmEditNote(id,refresh){
 const note=await api(`/api/workspace/business-memory/${id}`);
 modal('Modifier un retour métier',`<form id="bm-edit">
 <p class="modal-desc">${e(note.party_name)} · ${e(note.order_ref||'Note générale')}. Une modification du contenu remet le retour à valider.</p>
 <div class="field"><label for="bm-edit-partner">Changer de partenaire · facultatif</label><input id="bm-edit-partner" data-bm-search autocomplete="off" placeholder="Rechercher une fiche existante"><div class="bm-suggestions" data-bm-results></div></div>
 ${state.me.admin&&note.launch_id?`<div class="field"><label for="bm-edit-folder">Sous-dossier concerné</label><select id="bm-edit-folder">${note.folder_slug?'':'<option value="">Non classé</option>'}${Object.entries(BM_FOLDER).map(([k,v])=>`<option value="${k}" ${k===note.folder_slug?'selected':''}>${v}</option>`).join('')}</select><small>Le reclassement est réservé au chef et conservé dans l’historique.</small></div>`:''}
 <div class="field"><label for="bm-edit-category">Catégorie</label><select id="bm-edit-category">${Object.entries(BM_CATEGORY).map(([k,v])=>`<option value="${k}" ${k===note.category?'selected':''}>${v}</option>`).join('')}</select></div>
 <div class="field"><label for="bm-edit-date">Date de l’événement</label><input type="date" id="bm-edit-date" value="${e(note.event_date||'')}"></div>
 <div class="field"><label for="bm-edit-body">Description factuelle</label><textarea id="bm-edit-body" minlength="12" maxlength="2000" required>${e(note.body)}</textarea></div>
 ${bmRiskFields('bm-edit',note)}
 ${note.evidence_version_id?'<label><input type="checkbox" id="bm-edit-unlink-proof"> Retirer le justificatif de ce retour</label>':''}
 <div class="field"><label for="bm-edit-status">Statut</label><select id="bm-edit-status">${Object.entries(BM_STATUS).map(([k,v])=>`<option value="${k}" ${k===note.status?'selected':''}>${v}</option>`).join('')}</select></div>
 <div class="field"><label for="bm-edit-reason">Justification de la modification</label><textarea id="bm-edit-reason" minlength="12" maxlength="1000" required></textarea></div><button class="primary" type="submit">Enregistrer la décision</button></form>`,true);
 let partner=null;
 bmBindSearch(overlay,{type:()=>'',selection:row=>partner=row,showCreate:false});
 overlay.querySelector('#bm-edit').onsubmit=async event=>{event.preventDefault();if(val('bm-edit-partner')&&!partner){toast('Sélectionnez une fiche partenaire.');return}try{
  const folder=overlay.querySelector('#bm-edit-folder')?.value;
  const changes={category:val('bm-edit-category'),event_date:val('bm-edit-date')||null,body:val('bm-edit-body'),
   ...bmRiskValues('bm-edit'),partner_id:partner?.id,status:val('bm-edit-status'),
   folder_slug:folder&&folder!==note.folder_slug?folder:undefined,
   evidence_version_id:overlay.querySelector('#bm-edit-unlink-proof')?.checked?null:undefined,reason:val('bm-edit-reason')};
  await api(`/api/workspace/business-memory/${id}`,{method:'PATCH',body:JSON.stringify(changes)});closeModal();await refresh()
 }catch(error){showErr(error)}};
}
async function bmPartnerSheet(id){
 const row=await api(`/api/workspace/partners/${encodeURIComponent(id)}`);
 modal(`Fiche partenaire · ${row.name}`,`<div class="bm-sheet"><p>${e(BM_TYPE[row.party_type])} · ${e(row.business_reference||'Sans référence métier')} · ${row.order_count} commande(s) accessible(s)</p>
 <div class="bm-metrics">${[['incident','Incidents'],['retard','Retards'],['qualite','Qualité'],['documentaire','Documents'],['retour','Positifs'],['open_vigilance','Vigilances ouvertes']].map(([key,label])=>`<div><strong>${row.counts[key]||0}</strong><span>${label}</span></div>`).join('')}</div>
 <h3>Chronologie des expériences</h3>${row.notes.map(n=>bmNoteCard(n,true)).join('')||opsEmpty('Aucun retour pour ce partenaire.')}</div>`,true);
 bmBindNotes(overlay,()=>bmPartnerSheet(id));
}
async function bmContext(partnerId){
 const data=await api(`/api/workspace/partners/${encodeURIComponent(partnerId)}/vigilance`);
 const c=data.counts;
 return `<section class="bm-context ops-panel"><div class="ops-panel-head"><h3>Historique du ${e(BM_TYPE[data.partner.party_type].toLowerCase())} — ${e(data.partner.name)}</h3><button class="link" data-bm-partner="${e(partnerId)}">Consulter la fiche partenaire</button></div>
 <p>${c.retard} retard(s) · ${c.documentaire} problème(s) documentaire(s) · ${c.retour} retour(s) positif(s) · ${c.open_vigilance} vigilance(s) ouverte(s)</p>
 ${data.items.slice(0,4).map(n=>`<div class="bm-vigilance ${n.status==='resolved'?'is-resolved':''}"><strong>${e(BM_CATEGORY[n.category]||n.category)} · ${e(BM_STATUS[n.status])}</strong><p>${e(n.recommendation||n.body)}</p><small>Source : ${bmDay(n.event_date||n.created_at)}${n.launch_id?` · ${e(n.order_ref||'commande liée')}`:''}</small>${n.launch_id?`<button class="link" data-bm-order="${e(n.launch_id)}">Voir la source</button>`:''}</div>`).join('')||'<p class="ops-muted">Aucun point de vigilance significatif enregistré.</p>'}</section>`;
}
function bmBindContext(root){root.querySelectorAll('[data-bm-partner]').forEach(b=>b.onclick=()=>bmPartnerSheet(b.dataset.bmPartner).catch(showErr));bmBindNotes(root,()=>Promise.resolve())}

operationsExperience=async function(){
 state.view='experience';
 const access=await api('/api/workspace/business-memory/options');
 const launchOptions=access.launches.map(l=>`<option value="${e(l.id)}">${e(l.order_ref||l.name)}</option>`).join('');
 mount(`${opsHeading('Mémoire métier','Retours d’expérience internes et fiches partenaires, selon vos habilitations.',
 '<button class="secondary" id="bm-risk-dashboard">Tableau de bord des risques</button>'+
 (access.can_create?'<button class="primary" id="bm-add">+ Ajouter un retour</button>':''))}
 <section class="bm-metrics" id="bm-stats" aria-label="Indicateurs réels"></section>
 <form class="ops-filters bm-filters" id="bm-filters">${opsField('q','Nom du partenaire ou description')}
 <div class="field"><label for="launch_id">Commande</label><select id="launch_id" name="launch_id"><option value="">Toutes les commandes</option>${launchOptions}</select></div>
 <div class="field"><label for="folder_slug">Sous-dossier</label><select id="folder_slug" name="folder_slug"><option value="">Tous les sous-dossiers</option>${Object.entries(BM_FOLDER).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></div>
 <div class="field"><label for="party_type">Partenaire</label><select id="party_type" name="party_type">${bmOptions(Object.entries(BM_TYPE),'Tous')}</select></div>
 <div class="field"><label for="category">Catégorie</label><select id="category" name="category">${bmOptions(Object.entries(BM_CATEGORY),'Toutes')}</select></div>
 <div class="field"><label for="criticality">Criticité</label><select id="criticality" name="criticality">${bmOptions(Object.entries(BM_CRITICALITY),'Toutes')}</select></div>
 <div class="field"><label for="status">Statut</label><select id="status" name="status">${bmOptions(Object.entries(BM_STATUS),'Tous')}</select></div>
 <div class="field"><label for="validation_status">Validation</label><select id="validation_status" name="validation_status">${bmOptions(Object.entries(BM_VALIDATION),'Toutes')}</select></div>
 ${opsField('date_from','Depuis','date')}${opsField('date_to','Jusqu’au','date')}
 <div class="field"><label for="sort">Trier</label><select id="sort" name="sort"><option value="date">Date récente</option><option value="importance">Criticité</option></select></div></form>
 <section class="ops-panel"><h2>Partenaires référencés</h2><div id="bm-partners" class="bm-partners"></div></section>
 <section class="ops-panel"><h2>Retours enregistrés</h2><div id="bm-results"></div></section>`,'Mémoire métier');
 const form=app.querySelector('#bm-filters');let timer,seq=0;
 const draw=async()=>{const mine=++seq,params=opsParams(form);const [report,partners]=await Promise.all([api('/api/workspace/business-memory?'+params),api('/api/workspace/partners?'+new URLSearchParams({q:params.get('q')||'',party_type:params.get('party_type')||''}))]);if(mine!==seq||state.view!=='experience')return;
  const s=report.stats;app.querySelector('#bm-stats').innerHTML=[['partners','Partenaires'],['returns','Retours'],['incident','Incidents'],['retard','Retards'],['qualite','Qualité'],['retour','Positifs'],['open_vigilance','Vigilances ouvertes']].map(([k,l])=>`<div><strong>${s[k]||0}</strong><span>${l}</span></div>`).join('');
  app.querySelector('#bm-partners').innerHTML=partners.map(p=>`<button class="bm-partner" data-bm-partner="${e(p.id)}"><strong>${e(p.name)}</strong><small>${e(BM_TYPE[p.party_type])}${p.match==='possible'?' · correspondance à vérifier':''}</small></button>`).join('')||opsEmpty('Aucun partenaire correspondant.');
  app.querySelector('#bm-results').innerHTML=report.items.map(n=>bmNoteCard(n,true)).join('')||opsEmpty(s.returns?'Aucun retour correspondant aux filtres.':'Aucun retour d’expérience dans votre périmètre.');bmBindContext(app);bmBindNotes(app,draw);
 };
 form.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>draw().catch(showErr),250)});
 app.querySelector('#bm-risk-dashboard')?.addEventListener('click',()=>riskDashboard().catch(showErr));
 app.querySelector('#bm-add')?.addEventListener('click',()=>operationsAddNote());await draw();
};

operationsAddNote=async function(launchId=null,folderSlug=null){
 const access=await api('/api/workspace/business-memory/options');
 const launches=launchId?access.launches.filter(l=>l.id===launchId):access.launches;
 if(!access.can_create||!launches.length){toast('Aucun sous-dossier accessible pour enregistrer un retour.');return}
 modal('Ajouter un retour métier',`<form id="bm-note-form" class="bm-form">
 <div class="two-fields"><div class="field"><label for="bm-type">Type de partenaire</label><select id="bm-type">${Object.entries(BM_TYPE).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></div><div class="field"><label for="bm-partner-search">Partenaire</label><input id="bm-partner-search" data-bm-search autocomplete="off" required placeholder="Rechercher ou créer"><div class="bm-suggestions" data-bm-results></div></div></div>
 <div class="two-fields"><div class="field"><label for="bm-launch">Commande concernée</label><select id="bm-launch" ${access.can_general?'':'required'}>${access.can_general?'<option value="">Retour général · chef uniquement</option>':''}${launches.map(l=>`<option value="${e(l.id)}" ${l.id===launchId?'selected':''}>${e(l.order_ref||l.name)}</option>`).join('')}</select></div><div class="field"><label for="bm-folder">Sous-dossier concerné</label><select id="bm-folder" required></select></div></div>
 <div class="two-fields"><div class="field"><label for="bm-category">Catégorie</label><select id="bm-category">${Object.entries(BM_CATEGORY).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></div><div class="field"><label for="bm-event-date">Date de l’événement</label><input id="bm-event-date" type="date" required value="${new Date().toISOString().slice(0,10)}"></div></div>
 <div class="field"><label for="bm-body">Description factuelle</label><textarea id="bm-body" minlength="12" maxlength="2000" required placeholder="Décrivez les faits observés et leur contexte."></textarea></div>
 <details class="dc-assist"><summary>Préparer la fiche avec l’IA</summary>
 <p class="ops-muted">Décrivez les faits ci-dessus. Gemini reçoit uniquement des catégories et des indicateurs, sans votre texte.</p>
 <button type="button" class="secondary tiny" id="bm-ai-draft">Proposer une fiche avec Gemini</button><p role="status" id="bm-ai-status"></p></details>
 ${bmRiskFields('bm')}
 <div class="field"><label for="bm-status">Statut</label><select id="bm-status">${Object.entries(BM_STATUS).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select></div>
 <div class="field"><label for="bm-evidence">Document justificatif existant · facultatif</label><select id="bm-evidence"><option value="">Aucun</option></select></div>
 <button class="primary" type="submit">Enregistrer le retour</button></form>`,true);
 let selected=null;const type=overlay.querySelector('#bm-type');const name=overlay.querySelector('#bm-partner-search');
 const cancelSearch=bmBindSearch(overlay,{type:()=>type.value,selection:row=>{selected=row},scope:()=>({launch_id:overlay.querySelector('#bm-launch').value,folder_slug:overlay.querySelector('#bm-folder').value})});
 const ai=overlay.querySelector('#bm-ai-draft'), aiStatus=overlay.querySelector('#bm-ai-status');
 ai.onclick=async()=>{
  const description=val('bm-body');
  if(description.length<12){aiStatus.textContent='Décrivez les faits en au moins 12 caractères.';return}
  ai.disabled=true;aiStatus.textContent='Préparation du brouillon…';
  try{
   const draft=await api('/api/workspace/risk-memory-draft',{method:'POST',body:JSON.stringify({description,gemini:true})});
   if(!ai.isConnected)return;
   if(description!==val('bm-body')){aiStatus.textContent='La description a changé. Relancez la préparation.';return}
   overlay.querySelector('#bm-category').value=draft.category;
   if(!val('bm-recommendation'))overlay.querySelector('#bm-recommendation').value=draft.recommendation;
   aiStatus.textContent=(draft.provider==='gemini'?'Gemini':'Guide local')+' · Vérifiez la catégorie et la recommandation avant enregistrement.';
  }catch(error){if(ai.isConnected)aiStatus.textContent=error.message}
  finally{ai.disabled=false}
 };
 const clearPartner=()=>{selected=null;name.value='';cancelSearch()};
 type.onchange=clearPartner;
 const order=overlay.querySelector('#bm-launch'),folder=overlay.querySelector('#bm-folder'),evidence=overlay.querySelector('#bm-evidence');
 const loadFolders=()=>{const launch=access.launches.find(l=>l.id===order.value);const folders=launch?.folders||[];folder.innerHTML=folders.map(slug=>`<option value="${slug}" ${slug===folderSlug?'selected':''}>${e(BM_FOLDER[slug])}</option>`).join('');folder.disabled=!folders.length};
 let evidenceRequest=0;
 const loadEvidence=async()=>{
  const request=++evidenceRequest,launchId=order.value,folderSlug=folder.value;
  evidence.innerHTML='<option value="">Aucun</option>';
  if(!launchId||!folderSlug)return;
  try{
   const detail=await api(`/api/launches/${encodeURIComponent(launchId)}`);
   if(request!==evidenceRequest||!evidence.isConnected)return;
   evidence.insertAdjacentHTML('beforeend',detail.folders.filter(f=>f.slug===folderSlug&&f.can_read).flatMap(f=>f.documents.flatMap(d=>d.versions.map(v=>`<option value="${e(v.id)}">${e(d.title)} · V${v.number}</option>`))).join(''));
  }catch(error){if(request===evidenceRequest&&evidence.isConnected)showErr(error)}
 };
 order.onchange=async()=>{clearPartner();loadFolders();await loadEvidence()};folder.onchange=()=>{clearPartner();return loadEvidence()};loadFolders();
 overlay.querySelector('#bm-note-form').onsubmit=async event=>{event.preventDefault();if(!selected){toast('Sélectionnez ou créez la fiche partenaire.');return}try{
  await api('/api/workspace/business-memory',{method:'POST',body:JSON.stringify({partner_id:selected.id,launch_id:order.value||null,folder_slug:folder.value||null,category:val('bm-category'),event_date:val('bm-event-date'),body:val('bm-body'),...bmRiskValues('bm'),status:val('bm-status'),evidence_version_id:evidence.value||null})});
  closeModal();toast('Retour enregistré dans la mémoire métier');if(launchId)await openLaunch(launchId,state.folder);else await operationsExperience();
 }catch(error){showErr(error)}};
 await loadEvidence();
};

// Raccordement discret dans le parcours commande, y compris les demandes Client.
const bmOriginalLoadExtras=djLoadExtras;
djLoadExtras=async function(id){
 const extras=await bmOriginalLoadExtras(id);
 const links=await api(`/api/launches/${encodeURIComponent(id)}/partners`).catch(()=>[]);
 const contexts=await Promise.all(links.map(p=>bmContext(p.id).catch(()=>'')));
 return {...extras,bmLaunchPartners:links,bmContexts:contexts};
};
const bmOriginalHeader=djHeader;
djHeader=function(){
 const header=bmOriginalHeader();
 const qr='<button class="secondary" id="bm-qr" type="button" aria-label="QR du dossier">▦ QR du dossier</button>';
 const contexts=(state.bmContexts||[]).join('');
 const associate=can('document.write','jaune')?'<button class="link" id="bm-link-partner">Associer un fournisseur ou un atelier</button>':'';
 return header.replace('<div class="dj-head-actions">',`<div class="dj-head-actions">${qr}`)
   +`<div class="bm-order-context">${contexts}${associate}</div>`;
};
const bmOriginalBind=djBind;
djBind=function(){
 bmOriginalBind();app.querySelector('#bm-qr')?.addEventListener('click',paperQR);
 bmBindContext(app);
 app.querySelector('#bm-link-partner')?.addEventListener('click',()=>bmLinkPartner(state.detail.id));
 app.querySelectorAll('[data-bm-passport]').forEach(b=>b.onclick=()=>paperPassport(b.dataset.bmPassport));
 // Le bouton est décidé par l'API sur la commande et le sous-dossier ouverts,
 // jamais par le droit de dépôt Jaune ou une permission d'une autre commande.
 api('/api/workspace/business-memory/options').then(access=>{
  const launch=access.launches.find(item=>item.id===state.detail?.id);
  if(!launch||!launch.folders.includes(state.folder)||app.querySelector('#bm-add-folder-note'))return;
  const host=app.querySelector('.dj-head-actions');if(!host)return;
  const button=document.createElement('button');button.id='bm-add-folder-note';button.type='button';button.className='secondary';button.textContent='+ Ajouter un retour';
  button.onclick=()=>operationsAddNote(state.detail.id,state.folder).catch(showErr);host.prepend(button);
 }).catch(()=>{});
};
async function bmLinkPartner(launchId){
 modal('Associer un partenaire à la commande',`<form id="bm-link-form"><div class="field"><label for="bm-link-type">Type</label><select id="bm-link-type"><option value="fournisseur">Fournisseur</option><option value="atelier">Atelier</option><option value="client">Client</option></select></div>
 <div class="field"><label for="bm-link-search">Partenaire</label><input id="bm-link-search" data-bm-search required autocomplete="off"><div class="bm-suggestions" data-bm-results></div></div><button class="primary" type="submit">Associer à cette commande</button></form>`);
 let selected=null;const type=overlay.querySelector('#bm-link-type'),search=overlay.querySelector('#bm-link-search');
 bmBindSearch(overlay,{type:()=>type.value,selection:p=>selected=p});type.onchange=()=>{search.value='';selected=null};
 overlay.querySelector('#bm-link-form').onsubmit=async event=>{event.preventDefault();if(!selected){toast('Sélectionnez une fiche partenaire.');return}try{
  await api(`/api/launches/${encodeURIComponent(launchId)}/partners`,{method:'POST',body:JSON.stringify({partner_id:selected.id})});closeModal();await openLaunch(launchId,state.folder);
 }catch(error){showErr(error)}};
}
const bmOriginalNewLaunch=openNewLaunch;
openNewLaunch=function(){
 bmOriginalNewLaunch();
 const form=overlay.querySelector('#new-launch-form');if(!form)return;
 form.querySelector('.modal-actions').insertAdjacentHTML('beforebegin',`<fieldset class="sheet-group bm-risk-partners"><legend>Partenaires et risques historiques</legend>
 <div class="field" data-risk-client><label for="bm-launch-client">Fiche client · facultatif</label><input id="bm-launch-client" data-bm-search autocomplete="off" placeholder="Rechercher une fiche client"><div class="bm-suggestions" data-bm-results></div><input type="hidden" name="partner_id"><div class="bm-risk-results" aria-live="polite"></div></div>
 <div class="field" data-risk-production><label for="bm-launch-kind">Type de partenaire de production</label><select id="bm-launch-kind"><option value="fournisseur">Fournisseur</option><option value="atelier">Atelier</option></select>
 <label for="bm-launch-supplier">Fiche fournisseur ou atelier · facultatif</label><input id="bm-launch-supplier" data-bm-search autocomplete="off" placeholder="Rechercher une fiche partenaire"><div class="bm-suggestions" data-bm-results></div><input type="hidden" name="partner_id"><div class="bm-risk-results" aria-live="polite"></div></div></fieldset>`);
 const client=form.querySelector('[data-risk-client]'), production=form.querySelector('[data-risk-production]');
 const kind=production.querySelector('#bm-launch-kind');
 const showClient=bmRiskLookup(client), showProduction=bmRiskLookup(production);
 const selectPartner=(root,show,row)=>{
  root.querySelector('input[type=hidden]').value=row?.id||'';
  show(row?{partner_id:row.id}:null);
 };
 const cancelClient=bmBindSearch(client,{type:()=> 'client',showCreate:false,selection:row=>{
  const account=form.querySelector('select#sheet-client_account_id');
  if(!row&&account?.value)return;
  if(row&&account)account.value='';
  selectPartner(client,showClient,row);
 }});
 const cancelProduction=bmBindSearch(production,{type:()=>kind.value,showCreate:false,selection:row=>selectPartner(production,showProduction,row)});
 kind.addEventListener('change',()=>{
  cancelProduction();production.querySelector('[data-bm-search]').value='';selectPartner(production,showProduction,null);
 });
 form.addEventListener('change',event=>{
  if(event.target.id!=='sheet-client_account_id')return;
  cancelClient();client.querySelector('[data-bm-search]').value='';client.querySelector('input[type=hidden]').value='';
  showClient(event.target.value?{client_account_id:event.target.value}:null);
 });
};

function bmRiskLookup(root){
 const target=root.querySelector('.bm-risk-results');
 let request=0;
 return async selection=>{
  const current=++request;
  target.textContent=selection?'Recherche des incidents historiques…':'';
  if(!selection)return;
  try{
   const {partner,count,items}=await api('/api/workspace/risk-alerts?'+new URLSearchParams(selection));
   if(current!==request||!target.isConnected)return;
   if(!count){target.textContent=partner?'Aucun incident historique avec alerte active dans votre périmètre.':'Aucune fiche de Mémoire métier rattachée à ce compte client.';return}
   target.innerHTML=`<section class="bm-risk-alert"><h3>Alerte préventive · ${e(partner.name)}</h3>
   <p>${count} incident(s) historique(s) avec alerte active${count>items.length?` · ${items.length} affichés`:''}.</p>
   ${items.map(item=>`<article class="bm-note" data-criticality="${e(item.criticality)}"><div class="bm-note-head"><strong>${e(BM_CATEGORY[item.category]||item.category)}</strong><span class="bm-criticality">Criticité : ${e(BM_CRITICALITY[item.criticality])}</span><span class="ops-pill">${e(BM_STATUS[item.status]||item.status)}</span></div>
   <p>${e(item.body)}</p><p><strong>Action préventive</strong> · ${e(item.recommendation)}</p><small>${e(bmDay(item.event_date))}${item.order_ref?` · Commande ${e(item.order_ref)}`:''}</small></article>`).join('')}</section>`;
  }catch(error){
   if(current===request&&target.isConnected)target.textContent='Vérification des incidents indisponible. Vous pouvez poursuivre la saisie.';
  }
 };
}
const bmOriginalEditLaunch=openEditLaunch;
openEditLaunch=function(){bmOriginalEditLaunch();const form=overlay.querySelector('#edit-launch-form');if(!form)return;
 form.querySelector('.modal-actions').insertAdjacentHTML('beforebegin',`<p class="ops-muted">Les partenaires associés et leurs vigilances sont visibles dans l’en-tête de cette commande.</p><button type="button" class="secondary tiny" id="bm-associate-from-edit">Associer un partenaire</button>`);
 form.querySelector('#bm-associate-from-edit').onclick=()=>bmLinkPartner(state.detail.id);
};
const bmOriginalRequest=operationsClientRequest;
operationsClientRequest=async function(id){
 await bmOriginalRequest(id);
 const request=await api(`/api/admin/client-order-requests/${encodeURIComponent(id)}`);
 const matches=await api('/api/workspace/partners?'+new URLSearchParams({q:request.client.raison_sociale,party_type:'client'}));
 const partner=matches.find(p=>p.client_account_id===request.client.id);
 if(partner&&overlay.querySelector('.modal-body')){
  overlay.querySelector('.modal-body').insertAdjacentHTML('afterbegin',await bmContext(partner.id));bmBindContext(overlay);
 }else if(matches.length&&overlay.querySelector('.modal-body')){
  overlay.querySelector('.modal-body').insertAdjacentHTML('afterbegin',`<section class="ops-panel bm-context"><h3>Fiche Client à confirmer</h3><p>Une fiche porte ce nom. Vérifiez son identité avant de rattacher le compte.</p>${matches.map(p=>`<button class="secondary tiny" data-bm-client-link="${e(p.id)}">Rattacher ${e(p.name)}</button>`).join('')}</section>`);
  overlay.querySelectorAll('[data-bm-client-link]').forEach(button=>button.onclick=async()=>{try{
   await api(`/api/workspace/partners/${button.dataset.bmClientLink}/client-account`,{method:'POST',body:JSON.stringify({client_account_id:request.client.id})});await operationsClientRequest(id);
  }catch(error){showErr(error)}});
 }
};
