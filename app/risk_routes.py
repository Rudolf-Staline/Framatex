"""Risk dashboard and optional assistance for an editable memory draft."""
from collections import Counter
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .business_memory_routes import CRITICALITY, memory_launches, norm, rights, scoped_notes, scoped_partner
from .core import get_current_user, get_db
from .document_control import ALL_RULES
from .document_control_models import DocumentControlDecision
from .document_control_routes import CHECK_LABELS, Selection, build_report, evidence_visible
from .internal_models import BusinessPartner, LaunchPartner
from .models import Document, DocumentVersion, Folder, User

router = APIRouter(prefix='/api/workspace', tags=['Framatex Risk Alert'])
NON_INCIDENTS = {'retour', 'recommandation'}
INDICATORS = {
    'retard': (('retard', 'delai', 'tardive'), ('verify_dates', 'check_partial')),
    'qualite': (('defaut', 'qualite', 'couture', 'non conform'), ('recount', 'compare_sources')),
    'documentaire': (('document', 'facture', 'reference', 'certificat'), ('compare_sources', 'verify_reference')),
    'modification': (('modifie', 'change', 'revision'), ('compare_sources', 'verify_reference')),
    'communication': (('communication', 'message', 'contact'), ('compare_sources', 'verify_reference')),
}


class DraftRequest(BaseModel):
    description: str = Field(min_length=12, max_length=2000)
    gemini: bool = False


@router.post('/risk-memory-draft')
def memory_draft(payload: DraftRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from .assistant_gemini import GeminiUnavailable, enabled, suggest_memory_draft
    from .assistant_routes import allow_generation

    rights(user, db)
    body = payload.description.strip()
    if len(body) < 12:
        raise HTTPException(422, 'Décrivez les faits observés en au moins 12 caractères.')
    text = norm(body)
    scores = sorted(((sum(word in text for word in words), category)
                     for category, (words, _) in INDICATORS.items()), reverse=True)
    candidates = [category for score, category in scores if score]
    category = candidates[0] if candidates else 'incident'
    choices = list(dict.fromkeys(['compare_sources', *(choice for key in candidates for choice in INDICATORS[key][1])]))
    checks, provider = choices[:2], 'local'
    if payload.gemini and enabled() and allow_generation(user.id):
        try:
            # Raw descriptions, identifiers and document text stay on Framatex.
            suggestion = suggest_memory_draft({'categories': candidates or ['incident'],
                                               'allowed_checks': choices,
                                               'signals': {key: score for score, key in scores if score}})
            valid = list(dict.fromkeys(check for check in suggestion.checks if check in choices))
            if suggestion.category in (candidates or ['incident']):
                category, checks, provider = suggestion.category, valid or checks, 'gemini'
        except GeminiUnavailable:
            pass
    return {'body': body, 'category': category, 'recommendation': '\n'.join(CHECK_LABELS[check] for check in checks),
            'provider': provider}


@router.get('/risk-dashboard')
def dashboard(partner_id: str = '', category: str = '', date_from: date | None = None, date_to: date | None = None,
              user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rights(user, db)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, 'La date de début doit précéder la date de fin.')
    if partner_id:
        partner = db.get(BusinessPartner, partner_id)
        if partner is None or scoped_partner(db, user, partner) is None:
            raise HTTPException(404, 'Partenaire introuvable.')

    def in_period(day):
        return bool(day and (not date_from or day >= date_from) and (not date_to or day <= date_to))

    launches = {launch.id: launch for launch in memory_launches(db, user)}
    links = {}
    if launches:
        for link in db.scalars(select(LaunchPartner).where(LaunchPartner.launch_id.in_(launches))):
            links.setdefault(link.launch_id, set()).add(link.partner_id)

    # An explicit partner on a resulting note identifies the incident. Before
    # attribution, a launch is used only when its partner is unambiguous.
    def inferred_partner(launch_id):
        partners = links.get(launch_id, set())
        if len(partners) != 1:
            return None
        key = next(iter(partners))
        partner = db.get(BusinessPartner, key)
        return key if partner and scoped_partner(db, user, partner) is not None else None

    notes = scoped_notes(db, user)
    notes_by_id = {note.id: note for note in notes}
    decisions = list(db.scalars(select(DocumentControlDecision).where(
        DocumentControlDecision.launch_id.in_(launches), DocumentControlDecision.status == 'confirmed'))) if launches else []
    linked_notes = {decision.note_id for decision in decisions if decision.note_id}

    def matches(party, note_category, day):
        return (not partner_id or party == partner_id) and (not category or note_category == category) and in_period(day)

    incidents, alerts = [], 0
    for note in notes:
        if note.validation_status != 'validated' or note.category in NON_INCIDENTS:
            continue
        day = note.event_date or note.created_at.date()
        if matches(note.partner_id, note.category, day):
            if note.id not in linked_notes:
                incidents.append((note.partner_id, note.category, CRITICALITY.get(note.importance, 'faible'), day))
            if note.partner_id and note.preventive_alert_enabled and (note.recommendation or '').strip():
                alerts += 1
    for decision in decisions:
        if not evidence_visible(db, user, decision.launch_id, decision.evidence):
            continue
        note = notes_by_id.get(decision.note_id)
        if decision.note_id and note is None:
            continue
        rule = ALL_RULES.get(decision.rule)
        if not rule:
            continue
        party = note.partner_id if note else inferred_partner(decision.launch_id)
        day = decision.decided_at.date()
        if matches(party, 'documentaire', day):
            incidents.append((party, 'documentaire', rule.risk, day))

    anomalies = 0
    if launches and (not category or category == 'documentaire'):
        candidates = db.scalars(select(Folder.launch_id).join(Document, Document.folder_id == Folder.id).where(
            Folder.launch_id.in_(launches), Document.deleted_at.is_(None)).distinct())
        for launch_id in candidates:
            if partner_id and inferred_partner(launch_id) != partner_id:
                continue
            report = build_report(db, user, launch_id, Selection(), check_demo=False)
            for check in report['checks']:
                if check['status'] != 'potential' or check['decision']:
                    continue
                day = date.fromisoformat(check['event_date']) if check['event_date'] else None
                if day is None:
                    latest = [db.get(DocumentVersion, item['version_id']).created_at.date() for item in check['sources']]
                    day = max(latest, default=None)
                anomalies += int(in_period(day))

    partner_counts = Counter(party for party, _, _, _ in incidents if party)
    historical_partners = []
    for key, count in partner_counts.most_common():
        partner = db.get(BusinessPartner, key)
        if partner:
            historical_partners.append({'id': key, 'name': partner.name, 'type': partner.party_type, 'count': count})
    return {'counts': {'incidents': len(incidents), 'anomalies': anomalies, 'alerts': alerts},
            'categories': Counter(kind for _, kind, _, _ in incidents),
            'criticalities': Counter(criticality for _, _, criticality, _ in incidents),
            'partners': historical_partners,
            'timeline': dict(sorted(Counter(day.strftime('%Y-%m') for _, _, _, day in incidents).items()))}
