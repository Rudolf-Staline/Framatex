# Progression QA performance et OCR

Branche : `fix/final-performance-ocr-stability`
Base : `6bdf0d837e2892a4e0a4b776182f473aedebd867`

## Lot 1 — dashboard mensuel (implémenté)

- Filtrage des commandes par mois/année dans PostgreSQL avant calcul des synthèses.
- Sélecteur de période dans l'interface existante.
- Rubrique dédiée aux commandes antérieures encore actives, bloquées ou à traiter.
- Index additifs sur les dates de commande et les jointures d'habilitation (migration 0025).
- Les règles d'accès serveur restent inchangées ; aucune ligne historique n'est supprimée.

## Lot 2 — profilage et charge

À exécuter sur une base PostgreSQL jetable : plans `EXPLAIN (ANALYZE, BUFFERS)`, répétitions
10/25/50/100 utilisateurs, puis charge soutenue d'au moins cinq minutes si la machine le permet.

## Lot 3 — OCR indépendant

Reproduire l'erreur PP-StructureV3/oneDNN dans l'environnement OCR séparé, comparer
Tesseract et PaddleOCR classique sur les formats de recette, puis documenter la décision
d'activation ou de repli sans modifier l'environnement principal.

## Lot 4 — non-régression et publication

Suites Python, JavaScript, Chromium/API, migrations, habilitations, mémoire métier,
messagerie, assistant, sécurité, captures et workflow GitHub Actions.
