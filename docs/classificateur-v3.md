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
