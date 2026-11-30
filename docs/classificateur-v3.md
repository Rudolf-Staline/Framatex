# Classificateur documentaire V3

## Diagnostic gelé de la V2

Le modèle V2 sauvegardé, entraîné sur 1 191 pièces et utilisé au seuil de 0,58, reproduit exactement les métriques du pilote de 270 documents, dont 259 types exacts et 537 alertes justifiées sur 540. Avant seuil, 266 types sont exacts. Les règles donnent 111 types exacts.

| Panel historique | Pièces | « Type à vérifier » premier | « Facture » première | « Facture » proposée | Médiane des termes mots / caractères reconnus |
| --- | ---: | ---: | ---: | ---: | ---: |
| EuroDocBench natif | 100 | 100 | 0 | 0 | 59 / 838 |
| EuroDocBench apparié natif | 12 | 12 | 0 | 0 | 62 / 833,5 |
| EuroDocBench apparié OCR | 12 | 12 | 0 | 0 | 55,5 / 852,5 |
| CloudRaker OCR | 20 | 20 | 0 | 0 | 63,5 / 1 359,5 |
| Pilote | 270 | 77 | 62 | 62 | 158 / 1 664,5 |

Les 100 abstentions proviennent du classement explicite en « Type à vérifier ». Diminuer le seuil ne modifierait aucune première proposition. Les règles reconnaissent les 100 factures natives et les 12 scans appariés. La présence de termes reconnus confirme que le modèle reçoit du texte exploitable. Les médianes de termes reconnus mesurent des nombres de caractéristiques distinctes, qui dépendent aussi de la longueur des documents. Elles ne suffisent pas à attribuer la cause à l’OCR ou au vocabulaire. Les scans appariés aboutissent au même premier type que les versions natives.

```sh
PYTHONPATH=. python scripts/document_classifier/diagnose_v2.py \
  ~/.local/share/framatex-classifier-v2 \
  ~/.local/share/framatex-classifier-v3/diagnostic
```

Le diagnostic conserve localement les scores et motifs par pièce. Le [résumé figé](classificateur-v3/diagnostic-v2.json) contient l’empreinte du modèle et les mesures avant et après seuil. Ces panels historiques servent au diagnostic.

## Corpus élargi

23 fichiers Parquet ont été validés et lus, dont les 11 fichiers Sinabis. 27 autres fichiers Company sont hors du budget choisi, donc le corpus est partiel. Le cache vérifie la taille, l’empreinte LFS lorsqu’elle est publiée et l’ouverture Parquet. Il conserve les fichiers validés et reprend les fichiers partiels. L’[audit détaillé](classificateur-v3/audit-corpus.json) distingue fichiers lus, omis, manquants et rejetés.

Le corpus contient 15 016 textes distincts après filtrage et plafonnement par émetteur. Les catégories logistiques positives sont retenues par en-tête. Les rapprochements incertains sont exclus. Pour Company, les familles de mise en page `classic` et `modern` restent à l’entraînement, `letterhead` à la calibration et `sidebar` au test. Un émetteur n’apparaît que dans un lot. Sinabis ne fournit pas d’identifiant de gabarit et son découpage interne est par émetteur. Aucun groupe ni texte normalisé ne traverse les lots. Les couples type–langue gardent des effectifs très inégaux. En particulier, les six bons de livraison français retenus sont au test. L’augmentation française est évaluée séparément.

```sh
v3="$HOME/.local/share/framatex-classifier-v3"
python scripts/document_classifier/cache_v3.py "$v3/cache" --company-shards 1
python scripts/document_classifier/corpus_v3.py "$v3/cache" "$v3/corpus"
```
