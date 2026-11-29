"""Mémoire métier : identité stable, visibilité des dossiers et historique conservé."""
import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core import SessionLocal, hash_password
from app.main import app
from app.models import Role, RolePermission, User
from app.internal_models import ExperienceNote

H = {'X-Framatex-Request': '1'}
PASSWORD = 'BusinessMemoryRecipe2026!'


@pytest.fixture(scope='module')
def setup():
    suffix = uuid.uuid4().hex[:10]
    with TestClient(app) as admin:
        with SessionLocal() as db:
            role = db.scalar(select(Role).where(Role.name == 'Administrateur'))
            if not role:
                role = Role(name='Administrateur'); db.add(role)
            worker_role = Role(name='Mémoire limitée ' + suffix, grants=[RolePermission(action='launch.read'),
                RolePermission(action='document.read', folder_slug='jaune'), RolePermission(action='document.write', folder_slug='jaune')])
            admin_user = User(email=f'bm-admin-{suffix}@example.test', name='Admin mémoire',
                password_hash=hash_password(PASSWORD), roles=[role])
            worker = User(email=f'bm-worker-{suffix}@example.test', name='Collaborateur mémoire',
                password_hash=hash_password(PASSWORD), roles=[worker_role])
            db.add_all([admin_user, worker]); db.commit()
        assert admin.post('/api/auth/login', headers=H, json={'email': admin_user.email, 'password': PASSWORD}).status_code == 200
        launch = admin.post('/api/launches', headers=H, json={'name': 'Commande mémoire ' + suffix}).json()
        other = admin.post('/api/launches', headers=H, json={'name': 'Commande privée ' + suffix}).json()
        assert admin.put(f"/api/launches/{other['id']}/access", headers=H, json={'restricted': True}).status_code == 200
        yield {'admin': admin, 'launch': launch, 'other': other, 'worker_email': worker.email, 'suffix': suffix}


def test_partner_unique_lookup_legacy_and_note_flow(setup):
    api, lid = setup['admin'], setup['launch']['id']
    name = 'Tissage Atlas ' + setup['suffix']
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == f"bm-admin-{setup['suffix']}@example.test"))
        old = ExperienceNote(launch_id=lid, party_type='fournisseur', party_name='  TISSAGE   ÁTLAS ' + setup['suffix'],
            category='retard', body='Livraison avec douze jours de retard.', author_id=user.id)
        db.add(old); db.commit(); old_id = old.id
    created = api.post('/api/workspace/partners', headers=H, json={'party_type':'fournisseur','name':name})
    assert created.status_code == 201, created.text
    partner = created.json()
    assert api.post('/api/workspace/partners', headers=H, json={'party_type':'fournisseur','name':'TISSAGE  ATLAS ' + setup['suffix']}).status_code == 409
    lookup = api.get('/api/workspace/partners', params={'q':name.lower()}).json()
    assert any(item['id'] == partner['id'] and item['match'] == 'exact' for item in lookup)
    assert any(item['id'] == partner['id'] for item in api.get('/api/workspace/partners', params={'q':'tissage atla ' + setup['suffix']}).json())
    detail = api.get(f"/api/workspace/partners/{partner['id']}").json()
    assert any(n['id'] == old_id for n in detail['notes'])
    classified = api.patch(f'/api/workspace/business-memory/{old_id}', headers=H, json={
        'folder_slug': 'jaune', 'reason': 'Classement historique confirmé par le chef.'})
    assert classified.status_code == 200 and classified.json()['folder_slug'] == 'jaune'
    similar = api.post('/api/workspace/partners', headers=H, json={'party_type':'fournisseur','name':'Tissage Atlas Sud ' + setup['suffix']})
    assert similar.status_code == 201 and similar.json()['id'] != partner['id']
    assert api.post(f'/api/launches/{lid}/partners', headers=H, json={'partner_id':partner['id']}).status_code == 201
    assert api.post(f'/api/launches/{lid}/partners', headers=H, json={'partner_id':partner['id']}).status_code == 201
    assert len(api.get(f'/api/launches/{lid}/partners').json()) == 1
    for category in ('documentaire','retour'):
        result = api.post('/api/workspace/business-memory', headers=H, json={'partner_id':partner['id'],
            'launch_id':lid,'category':category,'event_date':'2026-11-12','body':'Faits contrôlés sur la commande précédente.',
            'importance':'important','recommendation':'Confirmer les documents avant expédition.'})
        assert result.status_code == 201, result.text
    general = api.post('/api/workspace/business-memory', headers=H, json={'partner_id':partner['id'],
        'category':'incident','event_date':'2026-11-13','body':'Incident général documenté pour ce fournisseur.',
        'importance':'critique'})
    assert general.status_code == 201, general.text
    vigilance = api.get(f"/api/workspace/partners/{partner['id']}/vigilance").json()
    assert vigilance['counts']['open_vigilance'] >= 2
    assert any(item['launch_id'] is None for item in vigilance['items'])
    closed = api.patch(f"/api/workspace/business-memory/{general.json()['id']}", headers=H,
        json={'status':'resolved','reason':'Action vérifiée après réception complète.'})
    assert closed.status_code == 200 and closed.json()['status'] == 'resolved'
    decisions = api.get(f"/api/workspace/business-memory/{general.json()['id']}/decisions").json()
    assert decisions[0]['action'] == 'close'
    report = api.get('/api/workspace/business-memory', params={'q':setup['suffix'],'category':'incident','status':'resolved'}).json()
    assert any(item['id'] == general.json()['id'] for item in report['items'])
    setup['partner'] = partner


def test_partner_lookup_prioritizes_exact_identity(setup):
    admin = setup['admin']
    token = setup['suffix']
    for variant in ('A', 'B'):
        exact = admin.post('/api/workspace/partners', headers=H, json={
            'party_type':'atelier','name':f'Atelier contrôle {variant}{token}'})
        assert exact.status_code == 201
    candidates = admin.get('/api/workspace/partners', params={
        'q':f'Atelier contrôle B{token}', 'party_type':'atelier'}).json()
    assert [item['match'] for item in candidates[:2]] == ['exact','possible']
    assert candidates[0]['id'] == exact.json()['id']


def test_internal_only_and_persistence(setup):
    api, partner = setup['admin'], setup['partner']
    with TestClient(app) as anonymous:
        assert anonymous.get('/api/workspace/business-memory').status_code == 401
        assert anonymous.get(f"/api/workspace/partners/{partner['id']}").status_code == 401
        assert anonymous.get(f"/api/workspace/partners/{partner['id']}/vigilance").status_code == 401
    with SessionLocal() as db:
        assert db.scalar(select(ExperienceNote).where(ExperienceNote.partner_id == partner['id'])) is not None
    assert api.get(f"/api/workspace/partners/{partner['id']}").json()['counts']['documentaire'] >= 1


def test_restricted_launch_notes_are_not_in_memory_results(setup):
    admin, hidden = setup['admin'], setup['other']['id']
    partner = setup['partner']
    secret = admin.post('/api/workspace/business-memory', headers=H, json={'partner_id':partner['id'],
        'launch_id':hidden,'category':'incident','event_date':'2026-11-14',
        'body':'Incident privé lié uniquement au dossier restreint.', 'importance':'critique'})
    assert secret.status_code == 201, secret.text
    private_partner = admin.post('/api/workspace/partners', headers=H,
        json={'party_type':'atelier','name':'Atelier privé ' + setup['suffix']}).json()
    assert admin.post(f'/api/launches/{hidden}/partners', headers=H,
        json={'partner_id':private_partner['id']}).status_code == 201
    with TestClient(app) as worker:
        assert worker.post('/api/auth/login', headers=H,
            json={'email':setup['worker_email'],'password':PASSWORD}).status_code == 200
        ids = {row['id'] for row in worker.get('/api/workspace/business-memory').json()['items']}
        assert secret.json()['id'] not in ids
        assert worker.get(f"/api/workspace/business-memory/{secret.json()['id']}/decisions").status_code == 404
        assert worker.patch(f"/api/workspace/business-memory/{secret.json()['id']}", headers=H,
            json={'status':'resolved','reason':'Vérification interdite pour ce dossier.'}).status_code == 404
        # Le retour historique classé Jaune est visible ; l'incident non
        # classé de la commande restreinte reste totalement absent.
        detail = worker.get(f"/api/workspace/partners/{partner['id']}").json()
        assert all(row['id'] != secret.json()['id'] for row in detail['notes'])
        assert worker.get(f"/api/workspace/partners/{private_partner['id']}").status_code == 404
        assert all(row['id'] != private_partner['id'] for row in worker.get('/api/workspace/partners').json())


def test_legacy_migration_preserves_note_and_allows_general_note(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, text, inspect
    from app.core import Base
    import app.migrate as migrator
    path = tmp_path / 'ancienne.sqlite'
    isolated = create_engine(f'sqlite:///{path}')
    Base.metadata.create_all(isolated)
    with isolated.begin() as conn:
        conn.execute(text('DROP TABLE internal_experience_notes'))
        conn.execute(text('''CREATE TABLE internal_experience_notes (
            id VARCHAR(36) PRIMARY KEY, launch_id VARCHAR(36) NOT NULL,
            party_type VARCHAR(20) NOT NULL, party_name VARCHAR(150) NOT NULL,
            category VARCHAR(30) NOT NULL, body TEXT NOT NULL,
            author_id VARCHAR(36) NOT NULL, created_at DATETIME NOT NULL)'''))
        conn.execute(text("INSERT INTO internal_experience_notes VALUES ('old', 'launch', 'fournisseur', 'Atelier ancien', 'retard', 'Historique conservé', 'author', '2026-01-01')"))
        # Cette base représente explicitement l'état juste avant 0011, même si
        # des révisions documentaires sont ajoutées après 0011.
        for revision in migrator.REVISIONS[:migrator.REVISIONS.index('0011_business_memory')]:
            conn.execute(text('INSERT INTO schema_migrations VALUES (:v, :d)'), {'v':revision,'d':'2026-01-01'})
    monkeypatch.setattr(migrator, 'engine', isolated)
    migrator.migrate()
    with isolated.connect() as conn:
        assert conn.execute(text("SELECT body, updated_at FROM internal_experience_notes WHERE id='old'")).one() == ('Historique conservé', '2026-01-01')
        assert next(c for c in inspect(conn).get_columns('internal_experience_notes') if c['name']=='launch_id')['nullable']
        assert next(c for c in inspect(conn).get_columns('internal_experience_notes') if c['name']=='folder_slug')['nullable']
        assert conn.execute(text("SELECT folder_slug FROM internal_experience_notes WHERE id='old'")).scalar() is None
        revisions = {row[0] for row in conn.execute(text('SELECT version FROM schema_migrations'))}
        assert {'0014_business_memory_folder_access', '0020_business_memory_risk'} <= revisions
        assert conn.execute(text("SELECT validation_status, preventive_alert_enabled FROM internal_experience_notes WHERE id='old'")).one() == ('pending', 0)
        assert 'business_partners' in inspect(conn).get_table_names()
    isolated.dispose()


def test_client_account_mapping_is_explicit_and_client_cannot_read_memory(setup):
    admin = setup['admin']
    name = 'Client mémoire ' + setup['suffix']
    existing = admin.post('/api/workspace/partners', headers=H,
        json={'party_type':'client','name':name})
    assert existing.status_code == 201, existing.text
    with TestClient(app) as client:
        account = client.post('/api/client/register', headers=H, json={
            'raison_sociale':name,'nom_contact':'Contact recette','email':f"bm-client-{setup['suffix']}@example.test",
            'telephone':'0600000000','adresse':'1 rue de la Recette','pays':'Maroc','password':PASSWORD})
        assert account.status_code == 201, account.text
        account_id = account.json()['id']
        assert admin.patch(f'/api/admin/clients/{account_id}/status', headers=H,
            json={'status':'active'}).status_code == 200
        candidates = admin.get('/api/workspace/partners', params={'q':name,'party_type':'client'}).json()
        assert len([row for row in candidates if row['name'] == name]) == 1
        assert candidates[0]['client_account_id'] is None
        linked = admin.post(f"/api/workspace/partners/{existing.json()['id']}/client-account",
            headers=H, json={'client_account_id':account_id})
        assert linked.status_code == 200 and linked.json()['client_account_id'] == account_id
        assert admin.post(f"/api/workspace/partners/{existing.json()['id']}/client-account",
            headers=H, json={'client_account_id':account_id}).status_code == 200
        risk = admin.get('/api/workspace/risk-alerts', params={'client_account_id': account_id}).json()
        assert risk['partner']['id'] == existing.json()['id'] and risk['count'] == 0
        note = admin.post('/api/workspace/business-memory', headers=H, json={
            'partner_id': existing.json()['id'], 'category': 'modification', 'criticality': 'moyen',
            'event_date': '2026-11-11', 'body': 'Le tableau des tailles a changé après accord.',
            'recommendation': 'Faire confirmer la version du tableau avant coupe.',
        })
        assert note.status_code == 201, note.text
        note_id = note.json()['id']
        assert admin.post(f'/api/workspace/business-memory/{note_id}/validation', headers=H, json={
            'validation_status': 'validated', 'preventive_alert_enabled': True,
            'reason': 'Le changement a été confirmé pour la recette.',
        }).status_code == 200
        account_result = admin.get('/api/workspace/risk-alerts', params={'client_account_id': account_id})
        direct_result = admin.get('/api/workspace/risk-alerts', params={'partner_id': existing.json()['id']})
        assert account_result.json() == direct_result.json()
        assert [incident['id'] for incident in account_result.json()['items']] == [note_id]
        assert client.post('/api/client/login', headers=H,
            json={'email':account.json()['email'],'password':PASSWORD}).status_code == 200
        assert client.get('/api/workspace/business-memory').status_code == 401
        assert client.get('/api/workspace/risk-alerts', params={'client_account_id': account_id}).status_code == 401
        assert client.get(f"/api/workspace/partners/{existing.json()['id']}").status_code == 401
        assert client.get(f"/api/workspace/partners/{existing.json()['id']}/vigilance").status_code == 401


def test_risk_fields_review_and_permissions(setup):
    admin, launch, partner = setup['admin'], setup['launch'], setup['partner']
    base = '/api/workspace/business-memory'
    reason = 'Contrôle réalisé sur les éléments du dossier.'
    payload = {
        'partner_id': partner['id'], 'launch_id': launch['id'], 'folder_slug': 'jaune',
        'category': 'qualite', 'criticality': 'eleve', 'event_date': '2026-11-12',
        'body': 'Le rouleau présente des défauts d’aspect.', 'cause': 'Réglage non vérifié.',
        'impact': 'Douze pièces à contrôler.', 'solution': 'Rouleau isolé.',
        'recommendation': 'Vérifier chaque rouleau à réception.',
    }
    with TestClient(app) as worker:
        assert worker.post('/api/auth/login', headers=H,
                           json={'email': setup['worker_email'], 'password': PASSWORD}).status_code == 200
        assert worker.post(base, headers=H, json={**payload, 'folder_slug': 'rose'}).status_code == 403
        admin_note = admin.post(base, headers=H, json={**payload, 'category': 'incident'}).json()
        admin_url = f"{base}/{admin_note['id']}"
        assert not worker.get(admin_url).json()['can_edit']
        assert worker.patch(admin_url, headers=H, json={'cause': 'Correction interdite.', 'reason': reason}).status_code == 403
        response = worker.post(base, headers=H, json=payload)
        assert response.status_code == 201, response.text
        note = response.json()
        url = f"{base}/{note['id']}"
        assert all(note[key] == payload[key] for key in ('cause', 'impact', 'solution', 'recommendation', 'criticality'))
        assert note['order_ref'] == (launch.get('order_ref') or launch['name'])
        assert note['can_edit'] and not note['can_validate']
        assert note['validation_status'] == 'pending' and not note['preventive_alert_enabled']
        decision = {'validation_status': 'validated', 'preventive_alert_enabled': True, 'reason': reason}
        assert worker.post(f'{url}/validation', headers=H, json=decision).status_code == 403
        assert admin.post(f'{url}/validation', headers=H,
                          json={**decision, 'validation_status': 'pending'}).status_code == 422
        reviewed = admin.post(f'{url}/validation', headers=H, json=decision)
        assert reviewed.status_code == 200 and reviewed.json()['preventive_alert_enabled']
        assert admin.get(f'{url}/decisions').json()[0]['action'] == 'validation_validated'
        filters = {'q': partner['name'].upper(), 'party_type': 'fournisseur', 'category': 'qualite',
                   'criticality': 'eleve', 'validation_status': 'validated'}
        result = worker.get(base, params=filters)
        assert result.status_code == 200 and [item['id'] for item in result.json()['items']] == [note['id']]
        edited = worker.patch(url, headers=H, json={'cause': 'Cause confirmée après contrôle.', 'reason': reason})
        assert edited.status_code == 200 and edited.json()['cause'] == 'Cause confirmée après contrôle.'
        assert edited.json()['validation_status'] == 'pending' and not edited.json()['preventive_alert_enabled']
        assert worker.get(base, params=filters).json()['items'] == []


def test_risk_detection_only_returns_authorized_enabled_incidents(setup):
    admin, launch, partner = setup['admin'], setup['launch'], setup['partner']
    base = '/api/workspace/business-memory'
    risk = '/api/workspace/risk-alerts'
    params = {'partner_id': partner['id']}
    body = {'partner_id': partner['id'], 'launch_id': launch['id'], 'folder_slug': 'jaune',
            'category': 'qualite', 'event_date': '2026-11-12', 'body': 'Incident sur la découpe du lot fictif.',
            'recommendation': 'Contrôler la coupe avant lancement.'}

    def add(**changes):
        response = admin.post(base, headers=H, json={**body, **changes})
        assert response.status_code == 201, response.text
        return response.json()['id']

    def review(note, **changes):
        response = admin.post(f'{base}/{note}/validation', headers=H, json={
            'validation_status': 'validated', 'preventive_alert_enabled': True,
            'reason': 'Décision de validation pour cette recette.', **changes})
        assert response.status_code == 200, response.text

    low = add(criticality='faible', status='resolved')
    review(low)
    private = add(launch_id=setup['other']['id'], criticality='eleve')
    review(private)
    high = add(criticality='eleve', event_date='2026-11-13')
    review(high)
    add(criticality='eleve')
    review(add(criticality='eleve'), preventive_alert_enabled=False)
    review(add(category='retour'))
    assert admin.get(risk).status_code == 422
    assert admin.get(risk, params={**params, 'client_account_id': 'autre'}).status_code == 422
    assert [row['id'] for row in admin.get(risk, params=params).json()['items']] == [high, private, low]

    email = f"bm-creator-{setup['suffix']}@example.test"
    with SessionLocal() as db:
        db.add(User(email=email, name='Créateur sur le jaune', password_hash=hash_password(PASSWORD),
                    roles=[Role(name=f'Créateur risques {setup["suffix"]}', grants=[
                        RolePermission(action='launch.create'), RolePermission(action='launch.read'),
                        RolePermission(action='document.read', folder_slug='jaune'),
                    ])]))
        db.commit()
    with TestClient(app) as creator:
        assert creator.post('/api/auth/login', headers=H, json={'email': email, 'password': PASSWORD}).status_code == 200
        visible = creator.get(risk, params=params).json()
        assert visible['count'] == 2 and [item['id'] for item in visible['items']] == [high, low]
        assert creator.get(risk, params={'client_account_id': 'autre'}).status_code == 403
        assert creator.get(risk, params={'partner_id': 'inexistant'}).status_code == 404
    with TestClient(app) as viewer:
        assert viewer.post('/api/auth/login', headers=H, json={
            'email': setup['worker_email'], 'password': PASSWORD}).status_code == 200
        assert viewer.get(risk, params=params).status_code == 403
