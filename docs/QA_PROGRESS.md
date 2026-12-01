# QA finale — suivi d'exécution

Branche : `fix/final-platform-quality-assurance`  
Base : `integration/final-framatex-release-candidate` à `71a0a6deac254540b8514c62d8d8169ca1836cda`

## Inventaire initial

- 104 modules Python dans `app/`.
- 249 décorateurs de routes API recensés.
- 48 fichiers HTML/JavaScript sous `static/`.
- 7 migrations Alembic PostgreSQL.
- 44 fichiers de tests Python et 23 suites JavaScript.
- Workers détectés : indexation documentaire, outbox email, supervision Windows et OCR isolé.

## Lots

| Lot | État | Preuve | Commit |
|---|---|---|---|
| Inventaire et matrice de couverture | En cours | `QA_FEATURE_COVERAGE.md` | — |
| Régression PostgreSQL/extensions | Déjà validée sur la base | `POSTGRESQL_EXTENSION_FIX_REPORT.md`, Actions 46563433270 | — |
| Suites Python, migrations et JavaScript | À rejouer sur cette branche | ci-dessous | — |
| Parcours Chromium complet | À exécuter si environnement disponible | captures et recette globale | — |
| Charge et résilience | À mesurer | `FINAL_PERFORMANCE_REPORT.md` | — |
| Rapport final et livraison | À faire | `FINAL_QA_REPORT.md` | — |

Les résultats « non testé » resteront explicitement distingués des résultats réussis.
