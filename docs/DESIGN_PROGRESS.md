# FRAMATEX — Refonte graphique : progression

- **Base** : `feat/final-multimodal-document-intelligence` @ `7f92e4ea2b8ebfdaa49862f114d0a9aaf5984a5a`
- **Branche** : `feat/landing-savoir-faire` (créée pour cette mission ; aucune modification de `main`)
- **Objectif** : landing institutionnelle textile et espaces FRAMATEX / Client avec une identité unique
  (logo officiel, Open Sans + Source Serif 4, palette framatex.net, icônes Phosphor/Material).
- **Périmètre** : présentation et ergonomie. Aucun changement backend, route, droit, donnée ni secret.

## Checklist

- [x] Lot 1 — charte, ressources, logos, icônes, typographie
- [x] Lot 2 — landing (contenu, photos, effets, responsive)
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

## Lot 2 — décisions

- **Ordre** : hero (inchangé) · Notre solution (photo « table de coupe ») · Dossier Jaune 3D · Choisissez votre
  espace · bandeau de gamme · chaîne de valeur (`#chaine-de-valeur`) · **Notre savoir-faire** (`#savoir-faire`,
  8 cartes) · **FRAMATEX en chiffres** (`#chiffres`) · **Notre équipe et nos services** (`#equipe`) ·
  partenariat ECC · appel à l'action · pied de page. Menu : « Savoir-faire » → la grille ; ajout « Équipe ».
- **Photos** : 11 photographies officielles framatex.net (inventaire, droits et poids :
  `static/landing/savoir-faire/SOURCES.md`), AVIF/WebP/JPG en deux tailles, `srcset`, `loading="lazy"`,
  dimensions explicites ; fond du bandeau chargé à l'approche (`data-bg-lazy`, `image-set()`).
- **Chiffres** : 35 ans (titre de framatex.net), 7 ateliers, 27 collaborateurs, 1 500 produits/j (attributs
  `data-value` des compteurs de framatex.net). Le « 1 sous-traitant » (revendication de rang) n'est **pas** repris.
- **Effets** (comportement observé sur framatex.net, réécrit en CSS/JS natif, sans Avada ni jQuery) :
  apparition au défilement (système `.reveal` existant), chevron des boutons (0,4 s, courbe
  `cubic-bezier(.21,.6,.35,1)` relevée dans leur CSS), compteurs une seule fois (« 1 500 » formaté), bandeau
  défilant, fond fixe (parallaxe) seulement ≥ 1100 px avec pointeur fin, accordéon `<details>` natif.
  Mouvement réduit : valeurs finales, bandeau arrêté, pas de parallaxe ni de zoom.
- **Logo** : logo officiel horizontal dans l'en-tête et le pied de page.
- **Tests** : `tests/test_landing.py` (+1 test), ordre des sections dans `tests/test_dossier_frontend.cjs`,
  nouvelle recette `scripts/validate_landing_savoir_faire.py` (1440/1024/768/390, mouvement réduit).

## Fichiers modifiés (cumul)

`static/brand/tokens.css`, `static/app.js`, `static/styles.css`, `static/design-019.css`,
`static/landing/landing.css`, `static/brand/internal-premium.css`, `static/client/client.css`,
`static/index.html`, `static/landing/index.html`, `static/client/index.html`, `static/brand/fonts/*`,
`static/brand/icons/*`, `static/brand/logo-framatex-blanc-*`, `static/brand/favicon-32.png`,
`static/brand/apple-touch-icon.png`, `tests/test_design_019.cjs`, `tests/test_email_frontend.cjs`,
`tests/test_windows_local.py`, `scripts/qa_platform_review.py`, `static/landing/index.html`,
`static/landing/landing.js`, `static/landing/savoir-faire/*`, `tests/test_landing.py`, `tests/test_dossier_frontend.cjs`,
`scripts/validate_landing_savoir_faire.py`, `docs/design-captures/*`.

## Tests

- Lot 1 : 23/23 tests JavaScript (`tests/*.cjs`), `node --check` sur `static/*.js` ; 316/316 tests Python
  (PostgreSQL 16 local, `FRAMATEX_DB_SCHEMA=framatex_tests`).
- Lot 2 : `validate_landing_savoir_faire` 66/66 ; `validate_landing_motion` 31/31 ; `validate_partnership_carousel`
  7/7 ; `validate_cinematic_3d` OK ; `tests/test_landing.py` 8/8. Captures : `docs/design-captures/landing-*.jpg`.
