"""Generate the approved fictional PDF set without using any application data."""
import argparse
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import pymupdf as fitz


@lru_cache(maxsize=2)
def demo_pdfs(complete=False):
    specs = {
        'order': ('01-bon-commande.pdf', 'BON DE COMMANDE', 'Date de commande : 10/11/2026',
                  'Quantite commandee : 120 pieces', 'Date de livraison prevue : 15/11/2026'),
        'delivery': ('02-bon-livraison.pdf', 'BON DE LIVRAISON', 'Date de livraison : 17/11/2026',
                     'Quantite livree : 110 pieces', ''),
        'receipt': ('03-bon-reception-scan-tourne.pdf', 'BON DE RECEPTION', 'Date de reception : 18/11/2026',
                    'Quantite recue : 105 pieces', ''),
    }
    extra = {
        'launch': ('04-bon-lancement.pdf', 'BON DE LANCEMENT', 'Date de lancement : 12/11/2026',
                   'Quantite lancee : 116 pieces', ''),
        'employment': ('05-fiche-emploi.pdf', "FICHE D'EMPLOI", 'Date de fiche : 12/11/2026',
                       'Consommation unitaire : 1,5 m/piece', 'Besoin matiere : 170 m'),
        'identification': ('06-fiche-identification.pdf', "FICHE D'IDENTIFICATION", 'Date d identification : 12/11/2026',
                           'Stock disponible : 155 m', 'Date du stock : 12/11/2026'),
        'workshop_invoice': ('07-facture-atelier.pdf', 'FACTURE ATELIER', 'Date de facture : 19/11/2026',
                             'Quantite facturee : 116 pieces', 'Prix unitaire HT : 12 MAD/piece'),
        'client_invoice': ('08-facture-client.pdf', 'FACTURE CLIENT', 'Date de facture : 20/11/2026',
                            'Quantite facturee : 112 pieces', 'Prix unitaire HT : 30 MAD/piece'),
    }
    variants = {'order': (60, 60), 'delivery': (55, 55), 'receipt': (55, 50), 'launch': (60, 56),
                'workshop_invoice': (60, 56), 'client_invoice': (55, 57)}
    if complete:
        specs.update(extra)
    result = {}
    for kind, (name, heading, issued, quantity, expected) in specs.items():
        with fitz.open() as original:
            page = original.new_page(width=540, height=480)
            page.insert_text((42, 45), heading, fontsize=22, fontname='hebo')
            lines = ['Document fictif pour la recette Framatex', 'Reference commande : DEMO-DC-2601',
                     issued, quantity, expected, 'Marchandise textile destinee au controle documentaire.',
                     'Verifier les quantites des colis avant la mise en stock.']
            if complete:
                if kind in ('employment', 'identification'):
                    lines.append('Reference matiere : TISSU-DEMO-08')
                if kind in ('workshop_invoice', 'client_invoice'):
                    lines.append('Montant total HT : '+('1370' if kind == 'workshop_invoice' else '3400')+' MAD')
                if kind in variants:
                    first, second = variants[kind]
                    lines += ['Article | Couleur | Taille | Quantite | Unite',
                              f'ART-001 | Marine | S | {first} | pieces',
                              f'ART-001 | Marine | M | {second} | pieces', 'Total du tableau']
            for index, line in enumerate(lines, 1):
                page.insert_text((42, 56 + index * 30), line, fontsize=17)
            if kind == 'receipt':
                # A bitmap on page two with its content physically turned, so text
                # extraction and PDF rotation metadata cannot solve it.
                with fitz.open() as scan:
                    cover = scan.new_page(width=540, height=480)
                    cover.insert_text((42, 70), 'Fiche de garde documentaire pour la recette locale.', fontsize=17)
                    image = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    page = scan.new_page(width=480, height=540)
                    page.insert_image(page.rect, pixmap=image, rotate=90)
                    data = scan.tobytes(no_new_id=True, deflate=True)
            else:
                data = original.tobytes(no_new_id=True, deflate=True)
        result[kind] = (name, data)
    return result


def approved_demo_hashes(kind):
    return {sha256(files[kind][1]).hexdigest() for files in (demo_pdfs(), demo_pdfs(True)) if kind in files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('data/document-control-demo'))
    parser.add_argument('--complete', action='store_true')
    args = parser.parse_args()
    path = args.output
    path.mkdir(parents=True, exist_ok=True)
    files = demo_pdfs(args.complete)
    for name, content in files.values():
        (path / name).write_bytes(content)
    print(f'{len(files)} PDF fictifs disponibles dans {path.resolve()}')


if __name__ == '__main__':
    main()
