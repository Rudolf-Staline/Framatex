'use strict';

const DC_FIELDS = {reference: 'Référence de commande', quantity: 'Quantité', date: 'Date du document',
  expected_date: 'Date de livraison prévue', material_reference:'Référence matière', consumption:'Consommation unitaire',
  need:'Besoin déclaré', stock:'Stock disponible déclaré', stock_date:'Date du stock',
  unit_price:'Prix unitaire HT', amount:'Montant total HT'};
const DC_EXTRA = {order:['expected_date'],employment:['material_reference','consumption','need'],
  identification:['material_reference','stock','stock_date'],workshop_invoice:['unit_price','amount'],client_invoice:['unit_price','amount']};
const DC_NUMERIC = new Set(['quantity','consumption','need','stock','unit_price','amount']);
const DC_STATUS = {consistent: 'Conforme', to_verify: 'À vérifier', potential: 'Anomalie potentielle',
  confirmed: 'Incident confirmé', dismissed: 'Écart écarté'};

function documentControlPanel() {
  if (!state.detail?.folders.some(folder => ['jaune', 'rose', 'vert'].includes(folder.slug) && folder.can_read)) return '';
  return '<section class="ops-panel dc-panel" data-document-control><h2>Contrôle intelligent des documents</h2><div data-dc-body aria-live="polite"></div></section>';
}

function dcSource(source, label) {
  return '<button type="button" class="link" data-dc-source="'+e(source.document_id)+'" data-dc-version="'+
    e(source.version_id)+'" data-dc-page="'+e(source.page || 1)+'">'+e(label)+'</button>';
}

function dcValue(source) {
  return source?.value === undefined ? (source?.state === 'ambiguous' ? 'Ambigu' : 'Non renseigné')
    : [source.value, source.unit].filter(Boolean).join(' ');
}

function dcDocument(key, kind, doc) {
  const options = kind.candidates.map(candidate =>
    '<option value="'+e(candidate.id)+'" '+(doc?.version_id === candidate.id ? 'selected' : '')+'>'+
    e(candidate.title)+' · V'+e(candidate.number)+'</option>').join('');
  const list = doc ? '<dl class="dc-fields">'+Object.entries(doc.fields)
    .filter(([field]) => ['reference','quantity','date',...(DC_EXTRA[key] || [])].includes(field))
    .map(([field, source]) => '<div><dt>'+e(DC_FIELDS[field])+'</dt><dd>'+e(dcValue(source))+
      (source.page ? ' · '+dcSource({...doc, page: source.page}, 'page '+source.page) : '')+
      (source.state === 'confirmed' ? ' · confirmé' : source.value !== undefined ? ' · proposé' : '')+
      '</dd></div>').join('')+'</dl>' : '';
  return '<section class="dc-document"><h3>'+e(kind.label)+'</h3><label for="dc-'+e(key)+'">Version source</label>'+
    '<select id="dc-'+e(key)+'" data-dc-kind="'+e(key)+'"><option value="">Sélection automatique si unique</option>'+options+'</select>'+
    (kind.can_upload ? '<button class="secondary tiny" type="button" data-dc-upload="'+e(key)+'">Importer un PDF</button>' : '')+
    (doc ? '<div class="dc-actions">'+dcSource(doc,'Ouvrir le document')+
      (doc.can_correct ? '<button class="link" type="button" data-dc-extract="'+e(key)+'">Relancer la lecture</button>'+
        '<button class="link" type="button" data-dc-correct="'+e(key)+'">Confirmer ou corriger une valeur</button>' : '')+'</div>'+
      (doc.type_confirmed ? '' : '<p class="ops-muted">Confirmez le type dans la fiche du document avant comparaison.</p>')+
      '<p class="ops-muted">'+e(({pdf_text:'Texte PDF',pdf_ocr:'OCR PDF',pdf_hybrid:'Texte et OCR PDF'})[doc.method] || 'Lecture à vérifier')+'</p>'+
      doc.warnings.map(warning => '<p class="ops-muted">'+e(warning)+'</p>').join('')+list+
      (doc.variants?.rows.length ? '<p>'+e(doc.variants.rows.length)+' variante(s) lue(s)'+
        (doc.variants.complete ? '' : ' · tableau à vérifier')+'</p>' : '')
      : '<p class="ops-muted">'+(kind.candidates.length ? 'Plusieurs sources possibles. Sélectionnez la version à comparer.'
        : 'Aucun PDF de ce type disponible.')+'</p>')+'</section>';
}

function dcCheck(check, gemini) {
  const status = check.decision?.status || check.status;
  const unit = check.calculation ? ' '+check.calculation.unit :
    check.rule.includes('before') || check.rule === 'planned-delivery' ? ' jour(s)' :
    (check.sources[0]?.unit ? ' '+check.sources[0].unit : '');
  const delta = check.delta == null ? '' : '<p><strong>Écart '+e(check.delta+unit)+'</strong> · Tolérance '+e(check.tolerance+unit)+'</p>';
  const sources = check.sources.map(source => source.version_id ?
    '<div><strong>'+e(dcValue(source))+'</strong> · '+dcSource(source, source.title+' · V'+source.version+
      (source.page ? ' · page '+source.page : ''))+'</div>' : '<div>Source à renseigner</div>').join('');
  return '<article class="bm-note dc-check" data-criticality="'+e(check.status === 'potential' ? check.risk : '')+
    '" data-dc-check="'+e(check.variant ? check.rule+'-variant' : check.rule)+'" data-dc-status="'+e(status)+
    '"><div class="bm-note-head"><h3>'+e(check.label+(check.variant?' · '+check.variant.join(' / '):''))+'</h3><span class="ops-pill">'+e(DC_STATUS[status])+'</span>'+
    (check.status === 'potential' ? '<span class="bm-criticality">Risque '+e(BM_CRITICALITY[check.risk].toLowerCase())+'</span>' : '')+
    '</div><div class="dc-sources">'+sources+'</div>'+
    (check.calculation ? '<p><strong>'+e(check.calculation.label)+'</strong> = '+e(check.calculation.value+' '+check.calculation.unit)+'</p>' : '')+
    delta+'<p>'+e(check.reason)+'</p>'+
    (check.recommendation ? '<p><strong>Vérification proposée</strong> · '+e(check.recommendation)+'</p>' : '')+
    (check.decision ? '<p><strong>Motif de la décision</strong> · '+e(check.decision.reason)+'</p>' : '')+
    '<div class="dc-actions">'+
    (check.can_review && !check.decision?.note_id ? '<button class="secondary tiny" type="button" data-dc-review="'+e(check.signature)+'">Examiner le constat</button>' : '')+
    (check.can_review && check.decision?.status === 'confirmed' && !check.decision.note_id ?
      '<button class="secondary tiny" type="button" data-dc-memory="'+e(check.signature)+'">Créer un retour métier</button>' : '')+
    (check.decision?.note_id ? '<span class="ops-pill ok">Retour métier créé</span>' : '')+
    (gemini && check.status === 'potential' ? '<button class="secondary tiny" type="button" data-dc-explain="'+e(check.signature)+'">Analyser avec Gemini · démo</button>' : '')+
    '</div><div data-dc-advice role="status"></div></article>';
}

async function loadDocumentControl(root = app.querySelector('[data-document-control]'), selection = {}) {
  if (!root || (!Object.keys(selection).length && root.dataset.loaded)) return;
  const launch = state.detail.id;
  const base = '/api/launches/'+encodeURIComponent(launch)+'/document-control';
  const body = root.querySelector('[data-dc-body]');
  const request = String(Number(root.dataset.request || 0) + 1);
  root.dataset.request = request; root.dataset.loaded = '1';
  body.innerHTML = '<p class="ops-muted">Comparaison des versions courantes…</p>';
  try {
    const report = await api(base+'?'+new URLSearchParams(selection));
    if (!root.isConnected || root.dataset.request !== request) return;
    const chosen = Object.fromEntries(Object.entries(report.selected).map(([key, doc]) => [key, doc.version_id]));
    body.innerHTML = '<div class="dc-documents">'+Object.entries(report.kinds)
      .map(([key, kind]) => dcDocument(key, kind, report.selected[key])).join('')+'</div>'+
      '<h3>Résultats des comparaisons</h3><div class="field"><label for="dc-filter">Afficher les résultats</label>'+
      '<select id="dc-filter">'+bmOptions(Object.entries(DC_STATUS),'Tous')+'</select></div>'+
      (report.checks.map(check => dcCheck(check, report.gemini_demo)).join('') ||
        opsEmpty('Aucune comparaison disponible dans votre périmètre.'));
    const refresh = (selected = chosen) => { delete root.dataset.loaded; return loadDocumentControl(root, selected); };
    const lookup = signature => report.checks.find(check => check.signature === signature);
    body.querySelector('#dc-filter').onchange = event => {
      body.querySelectorAll('[data-dc-status]').forEach(card => {
        card.hidden = Boolean(event.target.value) && card.dataset.dcStatus !== event.target.value;
      });
    };
    const send = (resource, values, method = 'POST') =>
      api(base+'/'+resource,{method,body:JSON.stringify(values)});
    body.querySelectorAll('[data-dc-kind]').forEach(select => select.onchange = () => {
      const next = {...chosen}; delete next[select.dataset.dcKind];
      if (select.value) next[select.dataset.dcKind] = select.value;
      refresh(next);
    });
    body.querySelectorAll('[data-dc-source]').forEach(button => button.onclick = () =>
      operationsDocument(button.dataset.dcSource, button.dataset.dcVersion, Number(button.dataset.dcPage)).catch(showErr));
    body.querySelectorAll('[data-dc-upload]').forEach(button => button.onclick = () => {
      const kind = report.kinds[button.dataset.dcUpload];
      documentUploadDialog({folder:kind.folder,type:kind.label,title:kind.label,pdfOnly:true,
        afterPublish:() => {
          if (state.detail?.id === launch) {
            djSelectTab('controles');
            djSelectModule('controles','document-control');
          }
        }}).catch(showErr);
    });
    body.querySelectorAll('[data-dc-extract]').forEach(button => button.onclick = async () => {
      button.disabled = true;
      try {
        await send('versions/'+encodeURIComponent(chosen[button.dataset.dcExtract])+'/extract',{});
        await refresh();
      } catch (error) { button.disabled = false; showErr(error); }
    });
    body.querySelectorAll('[data-dc-correct]').forEach(button => button.onclick = () => {
      const key = button.dataset.dcCorrect;
      dcCorrect(key,report.selected[key], values =>
        send('versions/'+encodeURIComponent(chosen[key])+'/field',values,'PUT'), refresh);
    });
    body.querySelectorAll('[data-dc-review]').forEach(button => button.onclick = () => {
      const check = lookup(button.dataset.dcReview);
      dcReview(check, values => send('decisions',{...chosen,signature:check.signature,...values}), refresh);
    });
    body.querySelectorAll('[data-dc-memory]').forEach(button => button.onclick = () => {
      const check = lookup(button.dataset.dcMemory);
      dcMemory(launch, report.gemini_demo, values => send('memory',{...chosen,signature:check.signature,...values}), refresh);
    });
    body.querySelectorAll('[data-dc-explain]').forEach(button => button.onclick = async () => {
      const check = lookup(button.dataset.dcExplain);
      const target = button.closest('.dc-check').querySelector('[data-dc-advice]');
      button.disabled = true;
      target.textContent = 'Analyse des valeurs fictives…';
      try {
        const answer = await send('explain',{...chosen,signature:check.signature});
        target.innerHTML = '<h4>'+e(answer.provider === 'gemini' ? 'Vérifications prioritaires proposées par Gemini'
          : 'Guide local · Gemini indisponible')+'</h4><p>'+e(answer.reason)+'</p><ol>'+
          answer.recommendations.map(item => '<li>'+e(item)+'</li>').join('')+
          '</ol><details><summary>Brouillon de retour proposé</summary><p>'+e(answer.draft)+'</p></details>';
      } catch (error) { target.textContent = error.message; }
      finally { button.disabled = false; }
    });
  } catch (error) {
    if (root.isConnected && root.dataset.request === request) {
      body.innerHTML = opsEmpty(error.message)+'<button type="button" class="secondary tiny" data-dc-retry>Actualiser les sources</button>';
      body.querySelector('[data-dc-retry]').onclick = () => { delete root.dataset.loaded; loadDocumentControl(root); };
    }
  }
}

function dcSubmit(id, save, refresh) {
  const form = overlay.querySelector('#'+id);
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector('[type=submit]');
    button.disabled = true;
    try {
      await save(Object.fromEntries(new FormData(form)));
      closeModal();
      await refresh();
    } catch (error) { button.disabled = false; showErr(error); }
  };
}

function dcCorrect(key, doc, save, refresh) {
  const fields = Object.entries(DC_FIELDS).filter(([field]) => ['reference','quantity','date',...(DC_EXTRA[key] || [])].includes(field));
  modal('Confirmer une valeur documentaire','<form id="dc-correction"><div class="field"><label for="dc-field">Champ</label>'+
    '<select name="field" id="dc-field">'+fields.map(([field,label]) => '<option value="'+e(field)+'">'+e(label)+'</option>').join('')+'</select></div>'+
    '<div class="field"><label for="dc-value">Valeur lue</label><input name="value" id="dc-value" required maxlength="40"></div>'+
    '<div class="field"><label for="dc-unit">Unité</label><select name="unit" id="dc-unit"><option value="">Sans unité</option>'+
    ['pièce','m','kg','m/pièce','kg/pièce','MAD','EUR','USD','GBP'].map(unit=>'<option>'+e(unit)+'</option>').join('')+'</select></div>'+
    '<div class="field"><label for="dc-page">Page source</label><input name="page" id="dc-page" type="number" min="1" required></div>'+
    '<button type="submit" class="primary">Enregistrer</button></form>');
  const field = overlay.querySelector('#dc-field');
  const reset = () => {
    const source = doc.fields[field.value];
    overlay.querySelector('#dc-value').value = source.value || '';
    overlay.querySelector('#dc-unit').value = source.unit || '';
    overlay.querySelector('#dc-unit').disabled = !DC_NUMERIC.has(field.value);
    overlay.querySelector('#dc-page').value = source.page || 1;
  };
  field.onchange = reset; reset();
  dcSubmit('dc-correction', values => save({...values,unit:values.unit || null,page:Number(values.page)}), refresh);
}

function dcReview(check, save, refresh) {
  modal('Examiner le constat','<form id="dc-review"><p>'+e(check.label)+'</p>'+
    '<div class="field"><label for="dc-state">Décision</label><select id="dc-state" name="status">'+
    '<option value="confirmed">Confirmer l’incident</option><option value="dismissed">Écarter le constat</option></select></div>'+
    '<div class="field"><label for="dc-reason">Motif factuel</label><textarea id="dc-reason" name="reason" required minlength="12" maxlength="1000"></textarea></div>'+
    '<button type="submit" class="primary">Enregistrer la décision</button></form>');
  dcSubmit('dc-review',save,refresh);
}

function dcMemory(launch, gemini, save, refresh) {
  modal('Créer un retour dans la Mémoire métier','<form id="dc-memory"><p>Le retour sera à valider dans la Mémoire métier.</p>'+
    '<div class="field"><label for="dc-partner">Partenaire concerné</label><input id="dc-partner" data-bm-search required autocomplete="off">'+
    '<div class="bm-suggestions" data-bm-results></div></div>'+
    (gemini ? '<label><input type="checkbox" name="gemini"> Proposer des vérifications Gemini avec les valeurs fictives</label><br>' : '')+
    '<button type="submit" class="primary">Créer le brouillon</button></form>');
  let partner = null;
  bmBindSearch(overlay,{type:() => '', selection:row => { partner = row; }, showCreate:false,
    scope:() => ({launch_id:launch,folder_slug:'jaune'})});
  dcSubmit('dc-memory',values => {
    if (!partner) throw new Error('Sélectionnez une fiche partenaire.');
    return save({partner_id:partner.id,gemini:values.gemini==='on'});
  },refresh);
}
