'use strict';

function riskBars(data, labels) {
  const rows = Object.entries(data);
  const maximum = Math.max(1, ...rows.map(([, count]) => count));
  return rows.length ? '<ul class="risk-bars">'+rows.map(([key, count]) =>
    '<li><span>'+e(labels[key] || key)+'</span><div class="risk-track" aria-hidden="true"><i style="width:'+
    Math.round(count/maximum*100)+'%"></i></div><strong>'+e(count)+'</strong></li>').join('')+'</ul>'
    : opsEmpty('Aucune donnée pour ces filtres.');
}

async function riskDashboard() {
  state.view='risk-dashboard';
  mount(opsHeading('Tableau de bord des risques','Incidents, anomalies et alertes dans votre périmètre.',
    '<button class="secondary" id="risk-back">Retour à la Mémoire métier</button>')+
    '<form id="risk-filters" class="ops-filters"><div class="field"><label for="risk-partner">Partenaire</label>'+
    '<select id="risk-partner" name="partner_id"><option value="">Tous</option></select></div>'+
    '<div class="field"><label for="risk-category">Catégorie</label><select id="risk-category" name="category">'+
    bmOptions(Object.entries(BM_CATEGORY).filter(([key])=>!['retour','recommandation'].includes(key)),'Toutes')+'</select></div>'+
    '<div class="field"><label for="risk-from">Du</label><input id="risk-from" type="date" name="date_from"></div>'+
    '<div class="field"><label for="risk-to">Au</label><input id="risk-to" type="date" name="date_to"></div></form>'+
    '<section id="risk-results" aria-live="polite"></section>','Tableau de bord des risques');
  const form=app.querySelector('#risk-filters'), outlet=app.querySelector('#risk-results');
  app.querySelector('#risk-back').onclick=()=>operationsExperience().catch(showErr);
  let sequence=0;
  const draw=async()=>{
    const current=++sequence;
    outlet.innerHTML='<p class="ops-muted">Calcul des indicateurs…</p>';
    const params=new URLSearchParams([...new FormData(form)].filter(([, value])=>value));
    try{
      const data=await api('/api/workspace/risk-dashboard?'+params);
      if(!outlet.isConnected||current!==sequence)return;
      const measures={incidents:'Incidents confirmés',anomalies:'Anomalies documentaires à examiner',alerts:'Alertes préventives actives'};
      const cards=Object.entries(measures).map(([key,label])=>'<div><strong>'+e(data.counts[key])+'</strong><span>'+e(label)+'</span></div>').join('');
      const partners=data.partners.length?'<ul class="risk-partners">'+data.partners.map(row=>'<li><strong>'+e(row.name)+
        '</strong><span>'+e(BM_TYPE[row.type])+' · '+e(row.count)+' incident(s)</span></li>').join('')+'</ul>'
        :opsEmpty('Aucun partenaire avec incident confirmé pour ces filtres.');
      const section=(label,content)=>'<section class="ops-panel"><h2>'+e(label)+'</h2>'+content+'</section>';
      outlet.innerHTML='<div class="bm-metrics" id="risk-counts">'+cards+'</div><div class="risk-grid">'+
        section('Incidents par catégorie',riskBars(data.categories,BM_CATEGORY))+
        section('Incidents par criticité',riskBars(data.criticalities,BM_CRITICALITY))+
        section('Évolution mensuelle',riskBars(data.timeline,{}))+
        section('Partenaires avec incidents confirmés',partners)+'</div>';
    }catch(error){if(outlet.isConnected&&current===sequence)outlet.innerHTML=opsEmpty(error.message)}
  };
  form.onchange=draw;
  await Promise.all([draw(),api('/api/workspace/partners').then(partners=>{
    if(form.isConnected)form.querySelector('#risk-partner').insertAdjacentHTML('beforeend',
      partners.map(row=>'<option value="'+e(row.id)+'">'+e(row.name)+' · '+e(BM_TYPE[row.party_type])+'</option>').join(''));
  })]);
}
