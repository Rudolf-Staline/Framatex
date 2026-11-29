"""Run documentary checks with the permissions of every source document."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .access import must_access
from .access_control import can, is_admin
from .active_documents import current_version
from .core import engine, get_current_user, get_db, utcnow
from .document_control import (ALL_RULES, CURRENCIES, KINDS, NUMERIC_FIELDS, RULES, UNITS, compare,
                               derived_checks, extract, parse_date, parse_quantity, variant_lines, variants)
from .document_control_models import DocumentControlDecision, DocumentControlReading
from .document_intake_models import DocumentIdentification
from .internal_models import BusinessPartner, ExperienceNote
from .models import Document, DocumentVersion, Folder, Launch, User

router = APIRouter(prefix='/api/launches/{launch_id}/document-control', tags=['Contrôle intelligent des documents'])


class Selection(BaseModel):
    order: str | None = Field(None, max_length=36)
    delivery: str | None = Field(None, max_length=36)
    receipt: str | None = Field(None, max_length=36)
    launch: str | None = Field(None, max_length=36)
    employment: str | None = Field(None, max_length=36)
    identification: str | None = Field(None, max_length=36)
    workshop_invoice: str | None = Field(None, max_length=36)
    client_invoice: str | None = Field(None, max_length=36)


class Review(Selection):
    signature: str = Field(pattern=r'^[0-9a-f]{64}$')
    status: Literal['confirmed', 'dismissed']
    reason: str = Field(min_length=12, max_length=1000)


class MemoryDraft(Selection):
    signature: str = Field(pattern=r'^[0-9a-f]{64}$')
    partner_id: str = Field(min_length=1, max_length=36)
    gemini: bool = False


class Explanation(Selection):
    signature: str = Field(pattern=r'^[0-9a-f]{64}$')


class Correction(BaseModel):
    field: Literal['reference', 'quantity', 'date', 'expected_date', 'material_reference', 'consumption',
                   'need', 'stock', 'stock_date', 'unit_price', 'amount']
    value: str = Field(min_length=1, max_length=40)
    unit: Literal['pièce', 'm', 'kg', 'm/pièce', 'kg/pièce', 'MAD', 'EUR', 'USD', 'GBP'] | None = None
    page: int = Field(ge=1, le=10000)


def source_allowed(user, launch_id, folder, action='controls.read'):
    return can(user, 'document.read', folder, launch_id) and can(user, action, folder, launch_id)


def evidence_visible(db, user, launch_id, evidence, action='controls.read'):
    for item in evidence:
        version = db.get(DocumentVersion, item['version_id'])
        if (version is None or version.deleted_at is not None or version.document.deleted_at is not None
                or version.document.folder.launch_id != launch_id
                or not source_allowed(user, launch_id, version.document.folder.slug, action)):
            return False
    return True


def scope(db, user, launch_id, *, write=False):
    from .main import must

    must(user, 'launch.read')
    must_access(db, user, launch_id)
    if not any(source_allowed(user, launch_id, kind.folder) for kind in KINDS.values()):
        raise HTTPException(403, 'Vous ne pouvez pas consulter ces contrôles documentaires.')
    if write:
        db.get(Launch, launch_id, with_for_update=True)


def document_kind(document):
    from .intake import normalized

    aliases = {'bon de lancement': 'launch', 'lancement provisoire': 'launch'}
    alias = aliases.get(normalized(document.doc_type))
    if alias and document.folder.slug == KINDS[alias].folder:
        return alias
    return next((key for key, kind in KINDS.items()
                 if (normalized(document.doc_type), document.folder.slug) == (normalized(kind.label), kind.folder)), None)


def version_for(db, user, launch_id, version_id, action):
    version = db.get(DocumentVersion, version_id)
    if (not version or version.document.folder.launch_id != launch_id or not document_kind(version.document)
            or current_version(version.document) != version or Path(version.original_name).suffix.lower() != '.pdf'):
        raise HTTPException(404, 'Version PDF courante introuvable dans ce dossier.')
    folder = version.document.folder.slug
    if not source_allowed(user, launch_id, folder) or not source_allowed(user, launch_id, folder, action):
        raise HTTPException(403, 'Droits insuffisants pour cette version.')
    return version


def document_info(db, user, version, key):
    document = version.document
    identified = db.get(DocumentIdentification, version.id)
    reading = db.get(DocumentControlReading, version.id)
    analysis = identified.analysis if identified else {}
    extraction = reading.extraction if reading and reading.extraction else {
        'fields': extract(analysis, key), 'variants': variant_lines(analysis), 'status': analysis.get('reading_status', 'unavailable'),
        'method': analysis.get('method'), 'warnings': analysis.get('warnings', []),
    }
    # Explicit corrections take precedence over page-level proposals.
    fields = {**extract(analysis, key), **extraction['fields'], **(reading.confirmed if reading else {})}
    classification_ok = identified is not None and identified.status in ('matched', 'confirmed')
    return {'title': document.title, 'document_id': document.id, 'version_id': version.id, 'version': version.number,
            'folder': document.folder.slug, 'fields': fields, 'variants': extraction.get('variants') or variant_lines(analysis),
            'status': extraction['status'],
            'method': extraction['method'], 'warnings': extraction['warnings'],
            'type_confirmed': classification_ok,
            'can_correct': source_allowed(user, document.folder.launch_id, document.folder.slug, 'value.write')}


def build_report(db, user, launch_id, selection, *, check_demo=True):
    candidates = {key: [] for key, kind in KINDS.items() if source_allowed(user, launch_id, kind.folder)}
    documents = db.scalars(select(Document).join(Folder).where(
        Folder.launch_id == launch_id, Document.deleted_at.is_(None)).order_by(
            Document.title, Document.id))
    for document in documents:
        key = document_kind(document)
        if key not in candidates:
            continue
        version = current_version(document)
        if version and Path(version.original_name).suffix.lower() == '.pdf':
            candidates[key].append(version)
    selected, details = {}, {}
    for key, versions in candidates.items():
        explicit = getattr(selection, key)
        by_hash = {}
        for version in versions:
            by_hash.setdefault(version.sha256, version)
        chosen = (next((version for version in versions if version.id == explicit), None) if explicit
                  else next(iter(by_hash.values())) if len(by_hash) == 1 else None)
        if chosen:
            selected[key] = chosen
            details[key] = document_info(db, user, chosen, key)
    if any(value and key not in selected for key, value in selection.model_dump().items()):
        raise HTTPException(404, 'Une version sélectionnée est indisponible. Actualisez les sources.')
    verified = {key: item for key, item in details.items() if item['type_confirmed']}
    checks = []
    for rule in RULES:
        if rule.left in candidates and rule.right in candidates:
            checks.extend([compare(rule, verified), *variants(rule, verified)])
    checks.extend(derived_checks(verified, set(candidates)))
    for item in details.values():
        item['date'] = item['fields']['date'].get('value')
    dates = {item['version_id']: item['date'] for item in details.values()}
    for check in checks:
        check['event_date'] = max((dates.get(source.get('version_id')) or '' for source in check['sources']), default='') or None
        check['can_review'] = check['status'] == 'potential' and evidence_visible(
            db, user, launch_id, check['sources'], 'quality.review')
        decision = db.get(DocumentControlDecision, (launch_id, check['signature'])) if check['status'] == 'potential' else None
        check['decision'] = ({'status': decision.status, 'reason': decision.reason, 'note_id': decision.note_id}
                             if decision else None)
    return {
        'kinds': {key: {'label': KINDS[key].label, 'folder': KINDS[key].folder,
                        'can_upload': can(user, 'document.write', KINDS[key].folder, launch_id),
                        'candidates': [{'id': version.id, 'title': version.document.title, 'number': version.number}
                                       for version in versions]}
                  for key, versions in candidates.items()},
        'selected': details, 'checks': checks,
        'gemini_demo': check_demo and demo_source_allowed(user, selected) and not any(
            value.get('state') == 'confirmed' for doc in details.values() for value in doc['fields'].values()),
    }


@router.get('')
def report(launch_id: str, selection: Annotated[Selection, Query()],
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    scope(db, user, launch_id)
    return build_report(db, user, launch_id, selection)


@router.post('/versions/{version_id}/extract')
def refresh_extraction(launch_id: str, version_id: str,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from . import blob_backend
    from .document_intake import read_safely
    from .main import STORAGE, audit

    scope(db, user, launch_id)
    version = version_for(db, user, launch_id, version_id, 'value.write')
    kind = document_kind(version.document)
    path = blob_backend.resolve(STORAGE, version.disk_name)
    if not path.is_file():
        raise HTTPException(503, 'Fichier PDF indisponible.')
    analysis = read_safely(path, version.original_name)
    db.expire_all()
    scope(db, user, launch_id, write=True)
    version_for(db, user, launch_id, version_id, 'value.write')
    reading = db.get(DocumentControlReading, version_id) or DocumentControlReading(version_id=version_id, confirmed={})
    reading.extraction = {'fields': extract(analysis, kind), 'variants': variant_lines(analysis), 'status': analysis['reading_status'],
                          'method': analysis['method'], 'warnings': analysis['warnings']}
    db.add(reading)
    audit(db, user, 'document.control.extract', 'document_version', version_id, {'status': analysis['reading_status']})
    db.commit()
    return {'status': analysis['reading_status']}


@router.put('/versions/{version_id}/field')
def correct_field(launch_id: str, version_id: str, payload: Correction,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import re
    import pymupdf as fitz
    from . import blob_backend
    from .main import STORAGE, audit

    scope(db, user, launch_id, write=True)
    version = version_for(db, user, launch_id, version_id, 'value.write')
    field, value, unit = payload.field, payload.value.strip(), payload.unit or ''
    if field in {'reference', 'material_reference'}:
        value = value.lower() if re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/-]{1,39}', value) else None
    elif field in NUMERIC_FIELDS:
        allowed_units = (CURRENCIES if field in {'unit_price', 'amount'} else {'m/pièce', 'kg/pièce'} if field == 'consumption'
                         else {'m', 'kg'} if field in {'need', 'stock'} else UNITS)
        value = parse_quantity(value) if unit in allowed_units else None
    else:
        value = parse_date(value)
    if value is None:
        raise HTTPException(422, 'Valeur invalide pour le champ sélectionné.')
    try:
        with fitz.open(blob_backend.resolve(STORAGE, version.disk_name), filetype='pdf') as pdf:
            if pdf.is_encrypted or payload.page > len(pdf):
                raise HTTPException(422, 'La page source est indisponible dans ce PDF.')
    except (RuntimeError, OSError):
        raise HTTPException(422, 'La page source ne peut pas être vérifiée.') from None
    reading = db.get(DocumentControlReading, version_id) or DocumentControlReading(version_id=version_id)
    reading.confirmed = {**(reading.confirmed or {}), field: {
        'value': value, 'unit': unit if field in NUMERIC_FIELDS else '', 'page': payload.page, 'method': 'manual',
        'state': 'confirmed', 'excerpt': '', 'confirmed_by': user.id}}
    db.add(reading)
    audit(db, user, 'document.control.field', 'document_version', version_id, {'field': field, 'page': payload.page})
    db.commit()
    return {'state': 'confirmed'}


def current_check(db, user, launch_id, payload):
    selection = Selection(**payload.model_dump(include=set(KINDS)))
    data = build_report(db, user, launch_id, selection)
    check = next((row for row in data['checks'] if row['signature'] == payload.signature and row['status'] == 'potential'), None)
    if not check:
        raise HTTPException(409, 'Le constat a changé. Relancez la comparaison sur les versions courantes.')
    return check, data


@router.post('/decisions')
def decide(launch_id: str, payload: Review, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from .main import audit

    scope(db, user, launch_id, write=True)
    check, _ = current_check(db, user, launch_id, payload)
    if not check['can_review']:
        raise HTTPException(403, 'La décision exige le droit de revue sur les deux sources.')
    reason = payload.reason.strip()
    if len(reason) < 12:
        raise HTTPException(422, 'Précisez le motif de votre décision.')
    key = (launch_id, check['signature'])
    decision = db.get(DocumentControlDecision, key)
    if decision and decision.note_id:
        raise HTTPException(409, 'Un retour métier est déjà rattaché à cet incident.')
    decision = decision or DocumentControlDecision(launch_id=launch_id, signature=key[1])
    decision.rule, decision.status, decision.reason = check['rule'], payload.status, reason
    decision.evidence = check['sources']
    decision.decided_by, decision.decided_at = user.id, utcnow()
    db.add(decision)
    audit(db, user, 'document.control.decision', 'launch', launch_id,
          {'rule': decision.rule, 'status': decision.status, 'signature': decision.signature})
    db.commit()
    return {'status': payload.status}


@router.post('/memory', status_code=201)
def memory(launch_id: str, payload: MemoryDraft, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from .business_memory_routes import IMPORTANCE_GROUPS, scoped_partner
    from .main import audit

    scope(db, user, launch_id, write=True)
    check, data = current_check(db, user, launch_id, payload)
    if not check['can_review'] or not source_allowed(user, launch_id, 'jaune'):
        raise HTTPException(403, 'Droits insuffisants pour créer un retour depuis cet incident.')
    decision = db.get(DocumentControlDecision, (launch_id, check['signature']))
    if not decision or decision.status != 'confirmed':
        raise HTTPException(409, 'Confirmez d’abord l’incident documentaire.')
    if decision.note_id:
        return {'note_id': decision.note_id}
    partner = db.get(BusinessPartner, payload.partner_id)
    if partner is None or scoped_partner(db, user, partner) is None:
        raise HTTPException(404, 'Partenaire introuvable.')
    recommendation = check['recommendation']
    if payload.gemini:
        recommendation = '\n'.join(explain_check(check, data)['recommendations'])
    description = draft_description(check, decision.reason)
    note = ExperienceNote(launch_id=launch_id, folder_slug='jaune', partner_id=partner.id,
                          party_type=partner.party_type, party_name=partner.name[:150], author_id=user.id,
                          category='documentaire', body=description, event_date=decision.decided_at.date(),
                          importance=IMPORTANCE_GROUPS[check['risk']][0], recommendation=recommendation,
                          validation_status='pending', preventive_alert_enabled=False)
    db.add(note)
    db.flush()
    decision.note_id = note.id
    audit(db, user, 'document.control.memory', 'experience_note', note.id, {'signature': decision.signature})
    db.commit()
    return {'note_id': note.id}


CHECK_LABELS = {
    'compare_sources': 'Comparer les valeurs aux pages sources.',
    'check_partial': 'Vérifier si une livraison partielle ou un reliquat était prévu.',
    'recount': 'Recompter les unités et rapprocher les colis des bons.',
    'verify_dates': 'Vérifier les dates réelles et la date convenue.',
    'verify_reference': 'Vérifier le rattachement des bons à la commande.',
    'verify_stock': 'Vérifier le stock disponible et sa date de relevé.',
    'verify_material': 'Vérifier la consommation unitaire et les unités de matière.',
    'verify_amount': 'Recalculer le montant HT et vérifier les éventuelles remises.',
}


def demo_source_allowed(user, selected):
    from .document_control_demo import approved_demo_hashes

    if (not is_admin(user) or os.getenv('VERCEL') or engine.url.host not in ('127.0.0.1', 'localhost', '::1')
            or engine.url.database != 'framatex_test' or not {'order', 'delivery', 'receipt'} <= selected.keys()):
        return False
    return all(version.sha256 in approved_demo_hashes(key) for key, version in selected.items())


@router.post('/explain')
def explain(launch_id: str, payload: Explanation, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    scope(db, user, launch_id)
    check, report_data = current_check(db, user, launch_id, payload)
    return explain_check(check, report_data)


def draft_description(check, reason):
    values = [f"{source['value']} {source.get('unit') or ''}".strip()
              for source in check['sources'][:3 if check.get('calculation') else 2]]
    variant = f" ({' / '.join(check['variant'])})" if check['variant'] else ''
    calculation = check.get('calculation')
    derived = f" {calculation['label']} = {calculation['value']} {calculation['unit']}." if calculation else ''
    return f"{check['label']}{variant} — {' / '.join(values)}.{derived} Constat confirmé : {reason}"


def explain_check(check, report_data):
    from .assistant_gemini import GeminiUnavailable, enabled, explain_document_control

    # Only the byte-identical synthetic set is authorized. Even for those PDFs,
    # send fixed rule names and numeric/date facts, never labels or document text.
    if not report_data['gemini_demo']:
        raise HTTPException(403, 'Gemini est réservé aux valeurs non modifiées des PDF fictifs de la recette.')
    rule = ALL_RULES[check['rule']]
    choices = {'reference': ['verify_reference'], 'quantity': ['check_partial', 'recount'],
               'date': ['verify_dates'], 'amount': ['verify_amount']}
    allowed = ['compare_sources', *choices[rule.field]]
    if rule.code.startswith('material-'):
        allowed = ['compare_sources', 'verify_material', 'verify_stock']
    facts = {'rule': rule.code, 'kind': rule.field, 'delta': check['delta'], 'tolerance': rule.tolerance,
             'allowed_checks': allowed}
    if rule.field != 'reference':
        sources = check['sources'][:3] if check.get('calculation') else check['sources']
        facts['values'] = [source['value'] for source in sources]
    recommendations, provider = [check['recommendation']], 'local'
    if enabled():
        try:
            response = explain_document_control(facts)
            selected = list(dict.fromkeys(code for code in response.checks if code in allowed))
            if selected:
                recommendations, provider = [CHECK_LABELS[code] for code in selected], 'gemini'
        except GeminiUnavailable:
            pass
    return {'provider': provider, 'reason': check['reason'], 'recommendations': recommendations,
            'draft': draft_description(check, 'à compléter après vérification humaine')}
