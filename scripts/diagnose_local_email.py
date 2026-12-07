"""Local read-only email diagnostics (no message is sent)."""
from __future__ import annotations

import argparse
import json
import os
import smtplib
import ssl
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.pool import NullPool


def load_local_env():
    if os.getenv("FRAMATEX_ON_PREMISES") == "1":
        url = make_url(os.environ["DATABASE_URL"])
        if url.get_backend_name() != "postgresql" or url.host != "db" or os.getenv("FRAMATEX_STORAGE_BACKEND") != "local":
            raise RuntimeError("Le diagnostic exige la base Compose locale.")
        return url
    root = Path(__file__).resolve().parents[1]
    env = root / ".env"
    if not env.is_file():
        raise RuntimeError(".env local introuvable")
    for line in env.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep or not key or key.startswith("#"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ[key] = value
    if os.getenv("FRAMATEX_PG_HOST", "127.0.0.1") not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("Le diagnostic exige un PostgreSQL local.")
    if os.getenv("FRAMATEX_STORAGE_BACKEND", "local") != "local":
        raise RuntimeError("Le diagnostic exige le stockage local.")
    return URL.create("postgresql+psycopg", username=os.getenv("FRAMATEX_PG_USER"),
                      password=os.getenv("FRAMATEX_PG_PASSWORD"), host=os.getenv("FRAMATEX_PG_HOST", "127.0.0.1"),
                      port=int(os.getenv("FRAMATEX_PG_PORT", "5432")),
                      database=os.getenv("FRAMATEX_PG_DATABASE"))


def flag(name, default=False):
    return os.getenv(name, "1" if default else "0").strip().lower() in {"1", "true", "yes", "on"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-provider", action="store_true", help="Authentification seulement, aucun envoi")
    args = parser.parse_args()
    url = load_local_env()
    mode = os.getenv("FRAMATEX_EMAIL_MODE", "simulation").strip().lower().replace("-", "_")
    provider = os.getenv("FRAMATEX_EMAIL_PROVIDER", "smtp").strip().lower()
    keys = ({"FRAMATEX_GMAIL_CLIENT_ID", "FRAMATEX_GMAIL_CLIENT_SECRET", "FRAMATEX_GMAIL_REFRESH_TOKEN"}
            if provider == "gmail_api" else {"FRAMATEX_SMTP_HOST", "FRAMATEX_SMTP_USER", "FRAMATEX_SMTP_PASSWORD"})
    keys.add("FRAMATEX_EMAIL_FROM_ADDRESS")
    missing = sorted(key for key in keys if not os.getenv(key, "").strip())
    report = {"mode": mode, "provider": provider, "missing_settings": missing,
              "automation_enabled": flag("FRAMATEX_EMAIL_AUTOMATION_ENABLED"),
              "worker_enabled": flag("FRAMATEX_EMAIL_WORKER_ENABLED", True),
              "test_allowlist_configured": bool(os.getenv("FRAMATEX_EMAIL_ALLOWED_TEST_RECIPIENTS", "").strip())}
    issues = []
    if mode not in {"simulation", "test_real", "real"}: issues.append("Mode invalide.")
    if provider not in {"smtp", "gmail_api"}: issues.append("Fournisseur invalide.")
    if mode == "simulation": issues.append("Simulation : aucun email réel n'est expédié.")
    if mode != "simulation" and missing: issues.append("Configuration du fournisseur incomplète.")
    if mode == "test_real" and not report["test_allowlist_configured"]: issues.append("Liste de test vide.")
    if not report["automation_enabled"]: issues.append("Automatisations désactivées globalement.")
    if not report["worker_enabled"]: issues.append("Worker désactivé.")
    schema = (os.getenv("FRAMATEX_DB_SCHEMA") or os.getenv("FRAMATEX_BILAL_DB_SCHEMA") or "public").strip()
    if not schema.isascii() or not schema.replace("_", "").isalnum() or schema[0].isdigit():
        raise RuntimeError("Schéma PostgreSQL invalide.")
    engine = create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            conn.execute(text('SET LOCAL search_path TO "' + schema + '", public, pg_catalog'))
            state = conn.execute(text("SELECT suspended, worker_heartbeat_at, last_smtp_test_ok FROM email_system_state WHERE id='global'")).mappings().first()
            rules = conn.execute(text("SELECT count(*) AS total, count(*) FILTER (WHERE enabled) AS enabled FROM email_automation_rules")).mappings().one()
            queue = conn.execute(text("SELECT status, last_error_code, count(*) AS count FROM outgoing_emails GROUP BY 1,2 ORDER BY 1,2")).mappings().all()
            report["rules"] = dict(rules)
            report["queue"] = [dict(row) for row in queue]
            if not rules["enabled"]: issues.append("Aucune règle individuelle activée.")
            if state:
                report["suspended"] = state["suspended"]
                report["last_provider_test_ok"] = state["last_smtp_test_ok"]
                heartbeat = state["worker_heartbeat_at"]
                age = (datetime.now(timezone.utc) - heartbeat).total_seconds() if heartbeat else None
                report["heartbeat_age_seconds"] = round(age) if age is not None else None
                if state["suspended"]: issues.append("File suspendue : examiner les codes d'erreur.")
                if age is None or age > 60: issues.append("Heartbeat worker absent ou ancien.")
            else:
                issues.append("État messagerie absent : vérifier les migrations et le démarrage.")
    except Exception as exc:
        report["database_error_type"] = type(exc).__name__
        issues.append("PostgreSQL ou tables messagerie indisponibles.")
    finally:
        engine.dispose()
    if args.check_provider and mode != "simulation" and not missing and provider in {"smtp", "gmail_api"}:
        try:
            from types import SimpleNamespace
            timeout = max(1, int(os.getenv("FRAMATEX_SMTP_TIMEOUT_SECONDS", "20")))
            if provider == "gmail_api":
                from app.gmail_api import check
                check(SimpleNamespace(gmail_client_id=os.environ["FRAMATEX_GMAIL_CLIENT_ID"],
                                      gmail_client_secret=os.environ["FRAMATEX_GMAIL_CLIENT_SECRET"],
                                      gmail_refresh_token=os.environ["FRAMATEX_GMAIL_REFRESH_TOKEN"],
                                      from_address=os.environ["FRAMATEX_EMAIL_FROM_ADDRESS"], smtp_timeout=timeout))
            else:
                if not flag("FRAMATEX_SMTP_STARTTLS", True):
                    raise RuntimeError("STARTTLS requis")
                with smtplib.SMTP(os.environ["FRAMATEX_SMTP_HOST"], int(os.getenv("FRAMATEX_SMTP_PORT", "587")), timeout=timeout) as smtp:
                    smtp.ehlo()
                    smtp.starttls(context=ssl.create_default_context())
                    smtp.ehlo()
                    smtp.login(os.environ["FRAMATEX_SMTP_USER"], os.environ["FRAMATEX_SMTP_PASSWORD"])
            report["provider_connection_ok"] = True
        except Exception as exc:
            report["provider_connection_ok"] = False
            report["provider_error_code"] = getattr(exc, "code", type(exc).__name__)
            issues.append("Authentification fournisseur échouée.")
    report["issues"] = issues
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
