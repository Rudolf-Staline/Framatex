# Classificateur documentaire local V2

## Sources et périmètre

| Source | Révision | Licence | Usage |
| --- | --- | --- | --- |
| [Company Document Dataset v2](https://huggingface.co/datasets/AyoubChLin/Company-document-dataset-v2) | `0e9f5198e7e09f858834e544f96ec12436fdbb5e` | Apache-2.0 | Texte natif des factures, avoirs et commandes. Bons de réception comme cas distincts à vérifier. |
| [Sinabis](https://huggingface.co/datasets/sinabis-group/sinabis-1m-synthetic-pdf) | `92c46bb9a008cfb77cbfc9382fbf2ecfd434ded8` | CC BY 4.0 | Bons de livraison avec en-tête identifiable, lettres de voiture et connaissements. |
| [CloudRaker](https://github.com/CloudRaker/cloudraker-synthdocs) | `bf3f4a0b298c27561366a4136542699858b898de` | CC BY 4.0 | Réserve externe pour un essai OCR. |
| [Eurodocbench](https://huggingface.co/datasets/sinceaihq/eurodocbench) | `d4f23f5c9c73d779d218d85ec40d240862c1e9c0` | CC BY 4.0 pour les données | Réserve externe de factures. Le dépôt du générateur est sous Apache-2.0. |

Dans le dernier fichier Sinabis, les exemples `freight_bill` examinés incluent une lettre de voiture, un connaissement et un récépissé d’expédition. Le filtre retient les en-têtes explicites de lettre de voiture ou connaissement, et écarte les en-têtes de facture. Les documents restants de cette catégorie sont des cas à vérifier. Des entrées `delivery_note` portent l’en-tête `PACKING SLIP`. Le script exige un en-tête de livraison pour les retenir. Reçus, confirmations et listes de colisage conservent leur type source dans le manifeste.

Les sources d’entraînement sont synthétiques. Le manifeste local contient révision, licence, identifiant, type source, étiquette, langue, émetteur, gabarit si fourni, empreinte de texte et lot. Les fichiers Parquet sont lus par plages avec projection des colonnes. Les PDF, les noms de fichier et les champs annotés ne sont pas lus par le script. La déduplication porte sur le texte normalisé. Le découpage groupe les émetteurs au sein de chaque source. Les gabarits peuvent se retrouver dans plusieurs lots. Un enjeu de généralisation à des gabarits nouveaux subsiste.

```sh
python -m pip install -r requirements.txt -r scripts/document_classifier/requirements.txt
python scripts/document_classifier/corpus.py /tmp/frama-classifier-v2
```

Le dossier de sortie reste hors de Git. `audit.json` distingue les effectifs source avant filtrage, la sélection des pièces de transport et les effectifs du corpus après sélection.
