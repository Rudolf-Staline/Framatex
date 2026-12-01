# FRAMATEX — Refonte graphique : progression

- **Base** : `feat/final-multimodal-document-intelligence` @ `7f92e4ea2b8ebfdaa49862f114d0a9aaf5984a5a`
- **Branche** : `feat/landing-savoir-faire` (créée pour cette mission ; aucune modification de `main`)
- **Objectif** : landing institutionnelle textile et espaces FRAMATEX / Client avec une identité unique
  (logo officiel, Open Sans + Source Serif 4, palette framatex.net, icônes Phosphor/Material).
- **Périmètre** : présentation et ergonomie. Aucun changement backend, route, droit, donnée ni secret.

## Checklist

- [x] Lot 1 — charte, ressources, logos, icônes, typographie
- [ ] Lot 2 — landing (contenu, photos, effets, responsive)
- [ ] Lot 3 — espace FRAMATEX (menu, tableau de bord, dossier jaune)
- [ ] Lot 4 — espace technicien/client, interfaces IA, notifications, messagerie, formulaires
- [ ] Lot 5 — tests, régressions, comparaison visuelle, rapport, publication

## Lot 1 — décisions

- **Typographie (2 familles, SIL OFL, locales)** : Open Sans (police de framatex.net) pour tout le texte
  et les chiffres (`tabular-nums`) ; Source Serif 4 (`@fontsource-variable/source-serif-4` 5.2.8) pour les
  grands titres de la landing et des pages d'accueil/connexion. DM Sans et Manrope retirés ; la pile serif
  système (« Iowan Old Style… ») qui tombait sur Times New Roman sous Windows est remplacée.
- **Palette** (`static/brand/tokens.css`) : bleu `#003B70`, cyan `#2DAAE1` alignés sur framatex.net pour les
  trois espaces ; codes des sous-dossiers jaune/rose/bleu/vert inchangés.
- **Icônes** : table `ICON` de `static/app.js` régénérée depuis Phosphor 2.1.1 Regular (noms existants
  conservés + nouveaux : dashboard, folder-open, tasks, bell, chat, compass, clipboard, mail, inbox,
  history, brain). Classe `svg.ph` (remplissage) dans `tokens.css`. Dossiers colorés (Phosphor duotone)
  et formats PDF/Word/tableur (Material Icon Theme 5.23.0) dans `static/brand/icons/` (voir `NOTICE.md`).
- **Navigation** : « Vue d'ensemble » → « Tableau de bord » ; « Assistant » → « Assistant de navigation »
  (distinct du « Chatbot métier ») ; vues, routes et `data-view` inchangés.
- **Logo** : logo officiel horizontal récupéré sur framatex.net (`wp-content/uploads/2023/03/framatex-02.png`,
  PNG transparent 1667×834, lettrage blanc/cyan) → `static/brand/logo-framatex-blanc-{480,960}.{png,webp}`
  (rogné, pour fonds bleu nuit). Logo carré existant conservé ; favicons 32 px et 180 px dérivés de celui-ci.
- **Logo ECC** : aucun fichier institutionnel disponible dans le dépôt ni fourni → **bloqué**, le partenariat
  reste nommé en texte (pas de logo reconstitué).

## Fichiers modifiés (cumul)

`static/brand/tokens.css`, `static/app.js`, `static/styles.css`, `static/design-019.css`,
`static/landing/landing.css`, `static/brand/internal-premium.css`, `static/client/client.css`,
`static/index.html`, `static/landing/index.html`, `static/client/index.html`, `static/brand/fonts/*`,
`static/brand/icons/*`, `static/brand/logo-framatex-blanc-*`, `static/brand/favicon-32.png`,
`static/brand/apple-touch-icon.png`, `tests/test_design_019.cjs`, `tests/test_email_frontend.cjs`,
`tests/test_windows_local.py`, `scripts/qa_platform_review.py`.

## Tests

- Lot 1 : 23/23 tests JavaScript (`tests/*.cjs`), `node --check` sur `static/*.js`.
