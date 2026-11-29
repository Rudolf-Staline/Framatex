import secrets
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import SessionLocal, hash_password
from app.document_control import KINDS, RULES, compare, extract, parse_quantity
from app.document_control_demo import demo_pdfs
from app.main import app
from app.models import Role, RolePermission, User

H = {'X-Framatex-Request': '1'}


def test_table_total_and_ambiguous_extraction():
    analysis = {'sources': [{'page': 2, 'method': 'pdf_text',
                             'text': 'Article     Quantité     Unité\nA1     20     pièces\nB2     30     pièces\nTotal'}]}
    result = extract(analysis, 'order')
    assert result['quantity']['value'] == '50' and result['quantity']['page'] == 2
    analysis['sources'][0]['text'] = 'Quantité commandée : 20 pièces\nQuantité commandée : 40 pièces'
    assert extract(analysis, 'order')['quantity']['state'] == 'ambiguous'
    assert Decimal(parse_quantity('1\u202f234,50')) == Decimal('1234.5')


def test_rules_distinguish_tolerance_units_missing_and_unmatched():
    from dataclasses import replace

    rule = next(rule for rule in RULES if rule.code == 'ordered-delivered')
    def source(id_, amount, unit='pièce', reference='cmd-01'):
        return dict(title=id_, document_id=id_, version_id=id_, version=1, folder='jaune',
                    fields={'quantity': dict(value=amount, unit=unit, page=1),
                            'reference': dict(value=reference)})
    documents = {'order': source('1', '120'), 'delivery': source('2', '115')}
    result = compare(rule, documents)
    assert result['status'] == 'potential' and result['delta'] == '-5'
    assert compare(replace(rule, tolerance=5), documents)['status'] == 'consistent'
    for sample in ({'order': documents['order']}, {**documents, 'delivery': source('2', '115', 'kg')},
                   {**documents, 'delivery': source('2', '115', reference='cmd-02')}):
        assert compare(rule, sample)['status'] == 'to_verify'
    assert compare(rule, {**documents, 'delivery': source('new-version', '115')})['signature'] != result['signature']


def test_pdf_workflow_review_memory_and_rights(monkeypatch):
    from app import assistant_gemini, document_control_routes
    from app.intake import tesseract_diagnostics
    from app.migrate import migrate

    ocr = tesseract_diagnostics()
    assert ocr['available'], f"Tesseract requis pour la recette du PDF tourné : {ocr['message']}"
    migrate()  # Some integration modules intentionally drop their schema on teardown.
    suffix, password = secrets.token_hex(6), secrets.token_urlsafe(22)
    admin_email, restricted_email = f'doc-admin-{suffix}@example.test', f'doc-user-{suffix}@example.test'
    with SessionLocal.begin() as db:
        admin_role = db.scalar(select(Role).where(Role.name == 'Administrateur')) or Role(name='Administrateur')
        limited = Role(name=f'Lecture jaune {suffix}', grants=[
            RolePermission(action='launch.read'), RolePermission(action='launch.create'),
            RolePermission(action='document.read', folder_slug='jaune'),
            RolePermission(action='controls.read', folder_slug='jaune'),
        ])
        db.add_all([User(name='Admin recette contrôle', email=admin_email, roles=[admin_role], password_hash=hash_password(password)),
                    User(name='Lecture jaune', email=restricted_email, roles=[limited], password_hash=hash_password(password))])
    with TestClient(app) as admin, TestClient(app) as reader:
        for client, email in ((admin, admin_email), (reader, restricted_email)):
            assert client.post('/api/auth/login', headers=H, json={'email':email,'password':password}).status_code == 200
        launch = admin.post('/api/launches', headers=H, json={'name':f'Recette contrôle {suffix}'}).json()['id']
        root = f'/api/launches/{launch}'
        base = root + '/document-control'
        selected = {}
        doc_ids = {}

        def upload(key, document_id=None, content=None):
            name, data = demo_pdfs(True)[key]
            kind = KINDS[key]
            response = admin.post(root+'/document-uploads', headers=H, data={'folder':kind.folder},
                                  files={'file':(name, data if content is None else content, 'application/pdf')})
            assert response.status_code == 201, response.text
            upload_id = response.json()['id']
            response = admin.post(root+f'/document-uploads/{upload_id}/publish', headers=H, json={
                'folder':kind.folder,'doc_type':kind.label,'title':kind.label,
                'confirm_type':True,'relationship_action':'new_document','document_id':document_id})
            assert response.status_code == 201, response.text
            return response.json()

        for key in demo_pdfs(True):
            published = upload(key)
            selected[key] = published['latest']['id']
            doc_ids[key] = published['id']
        result = admin.get(base)
        assert result.status_code == 200, result.text
        report = result.json()
        assert report['selected']['receipt']['fields']['quantity']['method'] == 'pdf_ocr'
        assert report['selected']['receipt']['fields']['quantity']['page'] == 2
        checks = {check['rule']:check for check in report['checks'] if not check['variant']}
        assert checks['ordered-delivered']['delta'] == '-10'
        assert checks['delivered-received']['delta'] == '-5'
        assert checks['planned-delivery']['delta'] == '2'
        assert checks['order-delivery-ref']['status'] == 'consistent'
        assert checks['material-need']['calculation']['value'] == '174'
        assert checks['material-stock']['delta'] == '-19'
        assert checks['workshop-amount']['delta'] == '-22'
        assert checks['client-amount']['delta'] == '40'
        assert any(check['variant'] == ['art-001','marine','m'] and check['delta'] == '-5'
                   and check['rule'] == 'delivered-received' for check in report['checks'])
        proof = checks['delivered-received']
        request = {**selected, 'signature':proof['signature']}
        assert admin.get(f"/api/document-versions/{selected['receipt']}/preview/page/2").status_code == 200
        assert reader.get(f"/api/document-versions/{selected['receipt']}/preview/page/2").status_code == 403
        assert all(source.get('folder') != 'rose' for check in reader.get(base).json()['checks']
                   for source in check['sources'])
        assert reader.get(base, params={'receipt':selected['receipt']}).status_code == 404
        assert admin.post(base+'/explain', headers=H, json=request).status_code == 403
        captured = []
        monkeypatch.setattr(document_control_routes, 'demo_source_allowed', lambda *_: True)
        monkeypatch.setattr(assistant_gemini, 'enabled', lambda: True)
        def simulated(facts):
            captured.append(facts)
            return assistant_gemini.DocumentControlExplanation(checks=['recount'])
        monkeypatch.setattr(assistant_gemini, 'explain_document_control', simulated)
        answer = admin.post(base+'/explain', headers=H, json=request)
        assert answer.json()['provider'] == 'gemini'
        assert captured[0]['values'] == ['110','105'] and set(captured[0]) == {
            'values','rule','kind','delta','tolerance','allowed_checks'}

        partner = admin.post('/api/workspace/partners', headers=H,
                             json={'party_type':'fournisseur','name':f'Fournisseur documentaire {suffix}'}).json()['id']
        assert admin.post(root+'/partners', headers=H, json={'partner_id':partner}).status_code == 201
        payload = {**request, 'partner_id':partner}
        assert admin.post(base+'/memory', headers=H, json=payload).status_code == 409
        assert admin.post(base+'/decisions', headers=H, json={**request, 'status':'confirmed',
                          'reason':'Le recomptage fictif confirme l’écart constaté.'}).status_code == 200
        result = admin.post(base+'/memory', headers=H, json=payload)
        assert result.status_code == 201, result.text
        note = result.json()['note_id']
        assert admin.post(base+'/memory', headers=H, json=payload).json()['note_id'] == note
        note_url = f'/api/workspace/business-memory/{note}'
        saved = admin.get(note_url).json()
        assert saved['validation_status'] == 'pending' and not saved['preventive_alert_enabled']
        assert reader.get(note_url).status_code == 404
        manual = admin.post('/api/workspace/business-memory', headers=H, json={
            'partner_id':partner,'launch_id':launch,'folder_slug':'jaune','category':'incident',
            'event_date':'2026-11-18','body':'Retour manuel de recette toujours disponible.'})
        assert manual.status_code == 201
        assert admin.post(note_url+'/validation', headers=H, json={'validation_status':'validated',
                          'preventive_alert_enabled':True,'reason':'Le retour fictif est vérifié.'}).status_code == 200
        params = {'partner_id':partner}
        assert admin.get('/api/workspace/risk-alerts', params=params).json()['items'][0]['id'] == note
        assert all(item['id'] != note for item in reader.get('/api/workspace/risk-alerts', params=params).json()['items'])
        dashboard = '/api/workspace/risk-dashboard'
        risks = admin.get(dashboard, params={**params, 'category':'documentaire'}).json()
        assert risks['counts']['incidents'] == 1 and risks['counts']['alerts'] == 1
        assert risks['counts']['anomalies'] > 0 and risks['partners'][0]['id'] == partner
        assert admin.get(dashboard, params={**params, 'date_to':'2000-01-01'}).json()['counts'] == {
            'incidents':0,'anomalies':0,'alerts':0}
        reduced = reader.get(dashboard, params=params).json()['counts']
        assert reduced['incidents'] == 0 and reduced['alerts'] == 0
        monkeypatch.setattr(assistant_gemini, 'suggest_memory_draft', lambda data: (
            captured.append(data) or assistant_gemini.MemoryDraftSuggestion(category='retard', checks=['verify_dates'])))
        raw = 'Le retard de livraison a affecté la référence fictive EXTRA-SECRET-42.'
        drafted = admin.post('/api/workspace/risk-memory-draft', headers=H, json={'description':raw,'gemini':True})
        assert drafted.json()['body'] == raw and drafted.json()['provider'] == 'gemini'
        assert 'EXTRA-SECRET-42' not in str(captured[-1])
        assert set(captured[-1]) == {'categories','allowed_checks','signals'}
        import pymupdf as fitz
        with fitz.open(stream=demo_pdfs()['receipt'][1], filetype='pdf') as revised:
            revised[0].insert_text((42, 110), 'Revision du document fictif.')
            new = upload('receipt', doc_ids['receipt'], revised.tobytes())
        assert new['latest']['id'] != selected['receipt']
        assert admin.get(base, params=selected).status_code == 404
        assert next(check for check in admin.get(base).json()['checks']
                    if check['rule'] == 'delivered-received')['decision'] is None
