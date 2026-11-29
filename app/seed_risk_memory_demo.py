"""Load fictional Risk Alert notes into the local PostgreSQL demo database."""

import argparse
import os
from datetime import date
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select, text
from sqlalchemy.engine import make_url


PARTNERS = {
    "client": "Collection Atlas — client fictif",
    "fournisseur": "Tissage Atlas (fictif)",
    "atelier": "Atelier Nord (fictif)",
}

# Identifiant stable, scénario, partenaire, dossier, catégorie, importance, validation.
CASES = (
    ("client-spec", "A", "client", "jaune", "modification", "surveiller", "validated",
     "Le client a modifié le tableau des tailles après validation du prototype.",
     "Deux versions du cahier des charges circulaient dans le fil de validation.",
     "La coupe de 120 pièces a été reportée d’une demi-journée.",
     "Le tableau daté a été approuvé puis transmis à l’équipe de coupe.",
     "Faire approuver une version unique du tableau des tailles avant lancement."),
    ("client-label", "C", "client", "bleu", "documentaire", "information", "pending",
     "Le libellé d’origine demandé par le client manquait sur la maquette.",
     "La consigne d’étiquetage n’a pas été reprise dans la fiche d’expédition.",
     "La validation des cartons a été retardée d’une heure.",
     "La maquette a été complétée et confirmée avec le client fictif.",
     "Comparer le marquage des cartons à la fiche client avant impression."),
    ("supplier-lot", "B", "fournisseur", "rose", "documentaire", "important", "validated",
     "Le bon de réception ne comportait pas le numéro de lot du tissu.",
     "Le fournisseur a utilisé un ancien modèle de bon de livraison.",
     "Les rouleaux sont restés en quarantaine jusqu’au rapprochement.",
     "Un bon rectifié a permis d’identifier et de libérer les rouleaux.",
     "Exiger le numéro de lot avant de valider chaque réception."),
    ("supplier-delay", "E", "fournisseur", "rose", "retard", "surveiller", "pending",
     "La livraison de doublure a été repoussée de deux jours.",
     "Le départ du transport n’avait pas été confirmé.",
     "L’atelier a décalé l’assemblage d’un lot.",
     "L’ordre de fabrication a été replanifié avec la matière disponible.",
     "Confirmer l’enlèvement et l’heure d’arrivée deux jours avant la coupe."),
    ("workshop-seam", "D", "atelier", "jaune", "qualite", "critique", "validated",
     "Des coutures de poche se sont ouvertes lors du contrôle de traction.",
     "La tension du fil était hors réglage sur un poste.",
     "Trente pièces ont été isolées et contrôlées à nouveau.",
     "Le réglage a été corrigé puis validé sur trois pièces témoins.",
     "Contrôler la traction sur les premières pièces après chaque changement de réglage."),
    ("workshop-label", "E", "atelier", "jaune", "incident", "information", "pending",
     "Deux tailles ont été mélangées au poste de pose des étiquettes.",
     "Les bacs d’en-cours n’étaient pas identifiés par taille.",
     "Dix pièces ont nécessité un contrôle et un réétiquetage.",
     "Les bacs ont été séparés et marqués avant reprise.",
     "Identifier le bac et contrôler la première étiquette à chaque changement de taille."),
)


def require_local_demo():
    from sqlalchemy.exc import ArgumentError

    try:
        url = make_url(os.environ.get("DATABASE_URL") or "sqlite://")
    except ArgumentError:
        raise SystemExit("Configuration de la base de démonstration invalide.") from None
    if (os.getenv("VERCEL") or url.get_backend_name() != "postgresql"
            or url.host not in {"127.0.0.1", "localhost", "::1"} or url.database != "framatex_test"
            or set(url.query) - {"sslmode"}):
        raise SystemExit("Chargement réservé à la base PostgreSQL locale framatex_test.")


def seed(db, user):
    from . import client_models  # Enregistre la table client_accounts utilisée par BusinessPartner.
    from .access_control import is_admin
    from .business_memory_routes import norm
    from .internal_models import BusinessPartner, ExperienceDecision, ExperienceNote, LaunchPartner
    from .models import AuditEvent, Folder, Launch
    from .seed_operations_demo import SCENARIOS

    if not user or not user.active or not is_admin(user):
        raise ValueError("Un administrateur de démonstration actif est requis.")
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('framatex-risk-memory-demo'))"))
    launches = {}
    for code, (reference, article, _, _) in SCENARIOS.items():
        launches[code] = db.scalar(select(Launch).join(
            AuditEvent, (AuditEvent.target_id == Launch.id) & (AuditEvent.action == "demo.launch.create")
        ).where(Launch.order_ref == reference, Launch.name == f"Démo {code} · {article}"))
        if not launches[code]:
            raise ValueError("Les cinq commandes fictives A–E doivent être chargées au préalable.")
    partners = {}
    for kind, name in PARTNERS.items():
        matches = db.scalars(select(BusinessPartner).where(
            BusinessPartner.party_type == kind, BusinessPartner.normalized_name == norm(name))).all()
        if len(matches) > 1:
            raise ValueError("Plusieurs fiches correspondent à un partenaire fictif.")
        partner = matches[0] if matches else BusinessPartner(party_type=kind, name=name, normalized_name=norm(name))
        db.add(partner)
        partners[kind] = partner
    db.flush()

    created = 0
    for index, case in enumerate(CASES, 1):
        key, code, kind, folder, category, importance, validation, body, cause, impact, solution, recommendation = case
        note_id = str(uuid5(NAMESPACE_URL, f"framatex:demo:risk-memory:{key}"))
        if db.get(ExperienceNote, note_id):
            continue
        launch, partner = launches[code], partners[kind]
        if not db.scalar(select(Folder.id).where(Folder.launch_id == launch.id, Folder.slug == folder)):
            raise ValueError("Un sous-dossier de démonstration attendu est introuvable.")
        if not db.scalar(select(LaunchPartner.id).where(
            LaunchPartner.launch_id == launch.id, LaunchPartner.partner_id == partner.id
        )):
            db.add(LaunchPartner(launch_id=launch.id, partner_id=partner.id))
        db.add(ExperienceNote(id=note_id, launch_id=launch.id, folder_slug=folder, partner_id=partner.id,
                              party_type=kind, party_name=partner.name, category=category, body=body, author_id=user.id,
                              event_date=date(2026, 10, 10 + index), importance=importance, cause=cause, impact=impact,
                              solution=solution, recommendation=recommendation, validation_status=validation,
                              preventive_alert_enabled=validation == "validated"))
        if validation == "validated":
            db.flush()
            db.add(ExperienceDecision(note_id=note_id, actor_id=user.id, action="validation_validated",
                                      reason="Validation fictive du scénario de démonstration."))
        created += 1
    return created


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admin-email", required=True)
    args = parser.parse_args()
    require_local_demo()
    from .core import SessionLocal
    from .models import User

    with SessionLocal.begin() as db:
        user = db.scalar(select(User).where(User.email == args.admin_email.strip().lower()))
        created = seed(db, user)
    print(f"Mémoire métier de démonstration : {created} retour(s) ajouté(s), {len(CASES) - created} déjà présent(s).")


if __name__ == "__main__":
    main()
