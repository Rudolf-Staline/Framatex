"""Interactive server-side enrollment. Run only on the trusted local console."""
import argparse
import getpass
import sys
from sqlalchemy import select
from app.core import IS_POSTGRES, SessionLocal, check_password
from app.models import User
from app.admin_mfa import new_secret, seal, matching_counter, provisioning_uri, recovery_codes, locked_record, revoke_sessions
from app.admin_mfa_models import AdminMFA

def main():
    from app.main import audit, is_admin
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--replace", action="store_true", help="Replace an existing factor under IT supervision.")
    args = parser.parse_args()
    if not IS_POSTGRES or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("PostgreSQL et terminal interactif privé requis.")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if not user or not user.active or not is_admin(user):
            raise SystemExit("Compte administrateur actif requis.")
        if not check_password(user.password_hash, getpass.getpass("Mot de passe actuel : ")):
            raise SystemExit("Identifiants incorrects.")
        previous_hash = user.password_hash
        user_id = user.id
        email = user.email
        exists = db.get(AdminMFA, user_id) is not None
        if exists and not args.replace:
            raise SystemExit("Récupération sécurisée déjà activée. Utilisez --replace uniquement sous supervision IT.")
    secret = new_secret()
    print("Dans une application d'authentification TOTP, ajouter manuellement :")
    print("Compte :", email, "\nClé secrète :", secret, "\nType : TOTP, 6 chiffres, 30 secondes, SHA1.")
    print("URI :", provisioning_uri(email, secret))
    counter = matching_counter(secret, getpass.getpass("Code à six chiffres : ").strip())
    if counter is None:
        raise SystemExit("Code invalide ; aucune activation effectuée.")
    codes, digests = recovery_codes()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.id == user_id).with_for_update())
        if not user or not user.active or not is_admin(user) or user.password_hash != previous_hash:
            raise SystemExit("Compte modifié pendant l'inscription. Recommencez.")
        row = locked_record(db, user_id)
        if row and not args.replace:
            raise SystemExit("Inscription concurrente ; aucune modification.")
        if not row:
            row = AdminMFA(user_id=user_id)
            db.add(row)
        row.encrypted_secret, row.recovery_digests = seal(secret), digests
        row.last_counter, row.failures, row.blocked_until = counter, 0, None
        revoke_sessions(db, user)
        audit(db, user, "security.mfa.enroll", "user", user_id, {"replaced": exists})
        db.commit()
    print("Double vérification de récupération activée. La connexion habituelle reste inchangée.")
    print("Codes de récupération à usage unique : conservez-les hors ligne, séparément du téléphone.")
    for code in codes:
        print(code)
    print("Ces codes ne seront plus affichés. Ne transmettez ni clé ni codes dans un chat ou un journal.")

if __name__ == "__main__":
    main()
