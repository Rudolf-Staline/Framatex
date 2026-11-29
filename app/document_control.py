"""Structured evidence and deterministic comparisons for industrial PDFs."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .quality import source_unit


@dataclass(frozen=True)
class Kind:
    label: str
    folder: str
    quantity: str
    date_label: str


KINDS = {
    'order': Kind('Commande client', 'jaune', 'commandee', 'commande'),
    'delivery': Kind('Bon de livraison', 'rose', 'livree', 'livraison'),
    'receipt': Kind('Bon de réception', 'rose', 'recue|receptionnee', 'reception'),
    'launch': Kind('Lancement définitif', 'jaune', 'lancee|a produire', 'lancement'),
    'employment': Kind('Fiche d’emploi', 'jaune', 'lancee|a produire', 'fiche'),
    'identification': Kind('Fiche d’identification', 'jaune', 'identifiee', 'identification'),
    'workshop_invoice': Kind('Facture atelier', 'vert', 'facturee', 'facture|facturation'),
    'client_invoice': Kind('Facture client', 'vert', 'facturee', 'facture|facturation'),
}
FIELDS = ('reference', 'quantity', 'date', 'expected_date', 'material_reference', 'consumption',
          'need', 'stock', 'stock_date', 'unit_price', 'amount')
REFERENCE = r'(?:reference\s+(?:de\s+)?commande|commande\s+n[o°]|n[o°]\s+de\s+commande)'
NUMBER = r'[0-9][0-9., ]{0,21}'
DATE = r'\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{4}'
UNIT = r'pieces?|pcs?|metres?|m|kg'
UNITS = {'pièce', 'm', 'kg'}
CURRENCIES = {'MAD', 'EUR', 'USD', 'GBP'}
CURRENCY_PATTERN = r'mad|eur|usd|gbp|dh|€'
NUMERIC_FIELDS = {'quantity', 'consumption', 'need', 'stock', 'unit_price', 'amount'}
DATE_FIELDS = {'date', 'expected_date', 'stock_date'}


def parse_date(value):
    for pattern in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            continue
    return None


def parse_quantity(value):
    raw = value.strip().replace('\u202f', ' ').replace('\xa0', ' ')
    if not re.fullmatch(r'(?:\d+|\d{1,3}(?: \d{3})+)(?:[.,]\d+)?', raw):
        return None
    try:
        quantity = Decimal(raw.replace(' ', '').replace(',', '.'))
    except InvalidOperation:
        return None
    return format(quantity.normalize(), 'f') if 0 <= quantity <= Decimal('1e12') else None


def fold_line(text):
    # Preserve the spacing and separators that identify table columns.
    import unicodedata
    return ''.join(char for char in unicodedata.normalize('NFKD', text.lower())
                   if not unicodedata.combining(char))


def field_patterns(kind):
    return {
        'reference': rf'^\s*{REFERENCE}\s*[:#]?\s*([a-z0-9][a-z0-9._/-]{{1,39}})\s*$',
        'quantity': rf'^\s*(?:quantite|qte)(?:\s+(?:{kind.quantity}|totale))?\s*[:=]\s*({NUMBER})\s*({UNIT})?\s*$',
        'date': rf'^\s*date(?:\s+(?:(?:de\s+|du\s+|d[\x27’]\s*|d\s+)?(?:{kind.date_label})|document))?\s*[:=]\s*({DATE})\s*$',
        'expected_date': rf'^\s*date\s+(?:(?:de\s+)?livraison\s+prevue|prevue)\s*[:=]\s*({DATE})\s*$',
        'material_reference': r'^\s*(?:reference|ref\.)\s+(?:matiere|tissu)\s*[:=]\s*([a-z0-9][a-z0-9._/-]{1,39})\s*$',
        'consumption': rf'^\s*consommation(?:\s+(?:unitaire|matiere|tissu))?\s*[:=]\s*({NUMBER})\s*((?:m|kg)\s*/\s*(?:piece|pc))\s*$',
        'need': rf'^\s*besoin(?:\s+(?:matiere|tissu|total))?\s*[:=]\s*({NUMBER})\s*(m|kg)\s*$',
        'stock': rf'^\s*stock(?:\s+disponible)?\s*[:=]\s*({NUMBER})\s*(m|kg)\s*$',
        'stock_date': rf'^\s*date\s+(?:du\s+)?stock\s*[:=]\s*({DATE})\s*$',
        'unit_price': rf'^\s*prix\s+unitaire\s+ht\s*[:=]\s*({NUMBER})\s*({CURRENCY_PATTERN})\s*/\s*(?:piece|pc)\s*$',
        'amount': rf'^\s*(?:montant|total)\s+(?:total\s+)?ht\s*[:=]\s*({NUMBER})\s*({CURRENCY_PATTERN})\s*$',
    }


def table_total(lines):
    """Recognise an explicit reference/quantity/unit header, then sum complete rows."""
    for index, line in enumerate(lines):
        folded = fold_line(line)
        if not re.search(r'\b(article|reference)\b.*\b(quantite|qte)\b.*\bunite\b', folded):
            continue
        rows = []
        for candidate in lines[index + 1:]:
            if not candidate.strip():
                continue
            if re.match(r'^\s*(total|observations?)\b', fold_line(candidate)):
                break
            row = re.fullmatch(rf'\s*([a-z0-9][a-z0-9._/-]*)\s*[|;]?\s+({NUMBER})\s*[|;]?\s+({UNIT})\s*', fold_line(candidate))
            if not row or (value := parse_quantity(row[2])) is None:
                return None
            rows.append((row[1], Decimal(value), source_unit(row[3])))
        if rows and len({row[0] for row in rows}) == len(rows) and len({row[2] for row in rows}) == 1:
            return format(sum(row[1] for row in rows).normalize(), 'f'), rows[0][2], lines[index].strip()
    return None


def extract(analysis, key):
    patterns = field_patterns(KINDS[key])
    options = {field: [] for field in FIELDS}
    totals = []
    for source in analysis.get('sources', []):
        page = source.get('page')
        if not isinstance(page, int) or page < 1:
            continue
        lines = source.get('text', '').splitlines()
        for line in lines:
            for field, pattern in patterns.items():
                match = re.fullmatch(pattern, fold_line(line))
                if not match:
                    continue
                value = match[1].strip()
                unit = ''
                if field in NUMERIC_FIELDS:
                    value, unit = parse_quantity(value), source_unit(match[2] or '')
                    if field in {'amount', 'unit_price'}:
                        unit = unit.upper()
                elif field in DATE_FIELDS:
                    value = parse_date(value)
                if value is not None:
                    options[field].append({'value': value, 'unit': unit, 'page': page,
                                           'method': source.get('method'), 'excerpt': line.strip()[:180]})
        if total := table_total(lines):
            value, unit, excerpt = total
            totals.append({'value': value, 'unit': unit, 'page': page,
                           'method': source.get('method'), 'excerpt': excerpt})
    # A single complete table is usable without a printed total. Multiple page totals
    # require review before aggregation because repeated lines and carryovers are common.
    if totals and not options['quantity']:
        options['quantity'] = totals
    fields = {}
    for field, candidates in options.items():
        unique = {(item['value'], item['unit']) for item in candidates}
        fields[field] = ({**candidates[0], 'state': 'proposed'} if len(unique) == 1
                         else {'state': 'ambiguous', 'alternatives': candidates[:8]} if unique
                         else {'state': 'missing'})
    if len(totals) > 1 and options['quantity'] == totals:
        fields['quantity'] = {'state': 'ambiguous', 'alternatives': totals[:8]}
    return fields


def variant_lines(analysis):
    """Find complete variant rows and mark duplicates or unparseable tables for review."""
    rows, complete = {}, True
    for source in analysis.get('sources', []):
        columns = False
        for line in source.get('text', '').splitlines():
            folded = fold_line(line).strip()
            if re.match(r'^(?:reference|article)\b.*\bcouleur\b.*\btaille\b.*\b(?:quantite|qte)\b.*\bunite\b', folded):
                columns = True
                continue
            if not columns or not folded:
                continue
            if folded.startswith(('total', 'observations')):
                columns = False
                continue
            cells = re.split(r'\s*[|;]\s*|\s{2,}', folded)
            if len(cells) != 5:
                complete = False
                continue
            ref, color, size, raw, unit = cells
            value, unit = parse_quantity(raw), source_unit(unit)
            if not ref or not color or not size or value is None or unit not in UNITS:
                complete = False
                continue
            variant = (ref, ' '.join(color.split()), ' '.join(size.split()))
            if variant in rows:
                complete = False
            rows[variant] = {'value': value, 'unit': unit, 'page': source['page'], 'method': source.get('method'),
                             'excerpt': line.strip()[:180]}
    return {'complete': bool(rows) and complete and analysis.get('reading_status', 'success') == 'success',
            'rows': [{**row, 'variant': list(key)} for key, row in sorted(rows.items())]}


@dataclass(frozen=True)
class Rule:
    code: str
    label: str
    left: str
    right: str
    field: str
    risk: str
    recommendation: str
    tolerance: int = 0
    left_field: str | None = None


RULES = (
    Rule('order-delivery-ref', 'Référence commande / livraison', 'order', 'delivery', 'reference', 'eleve',
         'Vérifier la référence de commande sur le bon de livraison.'),
    Rule('order-receipt-ref', 'Référence commande / réception', 'order', 'receipt', 'reference', 'eleve',
         'Rapprocher le bon de réception de la commande avant de le valider.'),
    Rule('delivery-receipt-ref', 'Référence livraison / réception', 'delivery', 'receipt', 'reference', 'eleve',
         'Comparer les références de commande figurant sur les deux bons.'),
    Rule('ordered-delivered', 'Quantité commandée / livrée', 'order', 'delivery', 'quantity', 'moyen',
         'Vérifier si une livraison partielle était prévue et contrôler le reliquat.'),
    Rule('delivered-received', 'Quantité livrée / reçue', 'delivery', 'receipt', 'quantity', 'eleve',
         'Recompter la réception et vérifier les quantités indiquées sur le bon de livraison.'),
    Rule('order-before-delivery', 'Chronologie commande / livraison', 'order', 'delivery', 'date', 'moyen',
         'Vérifier les dates d’émission et de livraison dans les pièces sources.'),
    Rule('delivery-before-receipt', 'Chronologie livraison / réception', 'delivery', 'receipt', 'date', 'moyen',
         'Confirmer les dates de livraison et de réception avec les pièces sources.'),
    Rule('planned-delivery', 'Date prévue / livraison effective', 'order', 'delivery', 'date', 'moyen',
         'Vérifier la date convenue et la date réelle de livraison.', left_field='expected_date'),
    Rule('order-launch-ref', 'Référence commande / lancement', 'order', 'launch', 'reference', 'eleve',
         'Vérifier le rattachement du bon de lancement.'),
    Rule('ordered-launched', 'Quantité commandée / lancée', 'order', 'launch', 'quantity', 'moyen',
         'Rapprocher les quantités à produire de la commande.'),
    Rule('order-identification-ref', 'Référence commande / identification', 'order', 'identification', 'reference', 'eleve',
         'Vérifier le rattachement de la fiche d’identification.'),
    Rule('order-employment-ref', 'Référence commande / fiche d’emploi', 'order', 'employment', 'reference', 'eleve',
         'Vérifier que la fiche d’emploi est applicable à cette commande.'),
    Rule('client-invoice-ref', 'Référence commande / facture client', 'order', 'client_invoice', 'reference', 'eleve',
         'Rapprocher la facture client de la commande.'),
    Rule('workshop-invoice-ref', 'Référence lancement / facture atelier', 'launch', 'workshop_invoice', 'reference', 'eleve',
         'Rapprocher la facture atelier du lancement.'),
    Rule('delivered-invoiced', 'Quantité livrée / facturée au client', 'delivery', 'client_invoice', 'quantity', 'eleve',
         'Vérifier les quantités réellement facturables et les livraisons partielles.'),
    Rule('launched-invoiced', 'Quantité lancée / facturée par l’atelier', 'launch', 'workshop_invoice', 'quantity', 'moyen',
         'Vérifier le périmètre de facturation de l’atelier.'),
    Rule('delivery-before-invoice', 'Chronologie livraison / facture client', 'delivery', 'client_invoice', 'date', 'moyen',
         'Vérifier les dates et les conditions contractuelles de facturation.'),
    Rule('launch-before-invoice', 'Chronologie lancement / facture atelier', 'launch', 'workshop_invoice', 'date', 'moyen',
         'Vérifier les dates du lancement et de la facture atelier.'),
)

VARIANT_RULES = ('ordered-delivered', 'delivered-received', 'ordered-launched', 'delivered-invoiced', 'launched-invoiced')
DERIVED_RULES = (
    Rule('material-need', 'Besoin matière calculé / déclaré', 'launch', 'employment', 'quantity', 'moyen',
         'Vérifier la consommation unitaire et la quantité lancée avant de confirmer le besoin.'),
    Rule('material-stock', 'Besoin matière calculé / stock déclaré', 'employment', 'identification', 'quantity', 'eleve',
         'Vérifier la date du stock, les réservations et le réapprovisionnement de cette matière.'),
    Rule('workshop-amount', 'Montant HT de la facture atelier', 'workshop_invoice', 'workshop_invoice', 'amount', 'eleve',
         'Vérifier le prix unitaire HT, les quantités et les éventuelles remises.'),
    Rule('client-amount', 'Montant HT de la facture client', 'client_invoice', 'client_invoice', 'amount', 'eleve',
         'Vérifier le prix unitaire HT, les quantités et les éventuelles remises.'),
)
ALL_RULES = {rule.code: rule for rule in (*RULES, *DERIVED_RULES)}


def source_of(doc, value):
    return {**{key: doc[key] for key in ('title', 'document_id', 'version_id', 'version', 'folder')}, **value} if doc else {}


def compare(rule, documents, variant=None):
    left, right = documents.get(rule.left), documents.get(rule.right)
    values = [doc['fields'].get(field, {}) if doc else {}
              for doc, field in ((left, rule.left_field or rule.field), (right, rule.field))]
    if variant is not None:
        values = [next((row for row in doc['variants']['rows'] if row['variant'] == variant), {})
                  for doc in (left, right)]
    sources = [source_of(doc, value) for doc, value in zip((left, right), values)]
    for doc, source in zip((left, right), sources):
        if doc and rule.field != 'reference':
            source['order_reference'] = doc['fields']['reference'].get('value')
    status, delta, reason = 'to_verify', None, 'Document ou valeur manquante, ambiguë ou lecture non confirmée.'
    ready = all(value.get('value') for value in values)
    if ready and rule.field != 'reference':
        refs = [doc['fields']['reference'].get('value') for doc in (left, right)]
        if not refs[0] or refs[0].casefold() != (refs[1] or '').casefold():
            ready, reason = False, 'Rapprochez d’abord les références de commande.'
    if ready:
        a, b = values
        if rule.field == 'reference':
            difference = a['value'].casefold() != b['value'].casefold()
        elif rule.field == 'quantity':
            if a['unit'] not in UNITS or a['unit'] != b['unit']:
                return result(rule, sources, status, delta, 'Unités absentes ou incompatibles.', variant)
            amount = Decimal(b['value']) - Decimal(a['value'])
            delta, difference = format(amount, 'f'), abs(amount) > rule.tolerance
        else:
            days = (date.fromisoformat(b['value']) - date.fromisoformat(a['value'])).days
            delta = str(days)
            difference = days > rule.tolerance if rule.left_field else days < -rule.tolerance
        status, reason = ('potential', 'Écart au regard de la règle.') if difference else ('consistent', 'Règle satisfaite.')
    return result(rule, sources, status, delta, reason, variant)


def variants(rule, documents):
    left, right = documents.get(rule.left), documents.get(rule.right)
    if rule.code not in VARIANT_RULES or not all(doc and doc.get('variants', {}).get('complete') for doc in (left, right)):
        return []
    keys = sorted({tuple(row['variant']) for doc in (left, right) for row in doc['variants']['rows']})
    return [compare(rule, documents, list(key)) for key in keys]


def derived_checks(documents, visible_kinds):
    def field(kind, key):
        doc = documents.get(kind)
        return source_of(doc, doc['fields'].get(key, {}) if doc else {})

    def calculated(rule, sources, operation, label, unit, shortage=False, precision=None):
        expected, actual = operation
        expected = expected.quantize(precision, rounding=ROUND_HALF_UP) if precision else expected
        delta = actual - expected
        risk = delta < -rule.tolerance if shortage else abs(delta) > rule.tolerance
        report = result(rule, sources, 'potential' if risk else 'consistent', format(delta.normalize(), 'f'),
                        'Écart au regard de la règle.' if risk else 'Règle satisfaite.')
        report['calculation'] = {'label': label, 'value': format(expected.normalize(), 'f'), 'unit': unit}
        return report

    def missing(rule, sources, reason):
        return result(rule, sources, 'to_verify', None, reason)

    checks = []
    launched, used = field('launch', 'quantity'), field('employment', 'consumption')
    launch_ref, employment_ref = field('launch', 'reference'), field('employment', 'reference')
    material = field('employment', 'material_reference')
    unit = used.get('unit', '').split('/')[0]
    can_compute = (launched.get('unit') == 'pièce' and used.get('unit') in {'m/pièce', 'kg/pièce'}
                   and launched.get('value') and used.get('value') and launch_ref.get('value')
                   and launch_ref['value'] == employment_ref.get('value') and material.get('value'))
    for rule, required in zip(DERIVED_RULES[:2], ({'launch', 'employment'}, {'launch', 'employment', 'identification'})):
        if not required <= visible_kinds:
            continue
        stock = rule.code == 'material-stock'
        actual = field('identification', 'stock') if stock else field('employment', 'need')
        sources = [launched, used, actual, launch_ref, employment_ref, material]
        if stock:
            stock_material, stock_date, stock_ref = (field('identification', key)
                                                     for key in ('material_reference', 'stock_date', 'reference'))
            sources += [stock_material, stock_date, stock_ref]
            comparable = (stock_material.get('value') == material.get('value')
                          and stock_ref.get('value') == launch_ref.get('value') and stock_date.get('value'))
        else:
            comparable = True
        if not can_compute or not comparable or not actual.get('value') or actual.get('unit') != unit:
            checks.append(missing(rule, sources, 'Vérifiez les références, la date du stock et les unités matière.'))
            continue
        expected = Decimal(launched['value']) * Decimal(used['value'])
        checks.append(calculated(rule, sources, (expected, Decimal(actual['value'])), 'Quantité lancée × consommation unitaire', unit, stock))
    for rule in DERIVED_RULES[2:]:
        if rule.left not in visible_kinds:
            continue
        qty, price, total = (field(rule.left, key) for key in ('quantity', 'unit_price', 'amount'))
        sources = [qty, price, total]
        currency = price.get('unit')
        if (not all(source.get('value') for source in sources) or qty.get('unit') != 'pièce'
                or currency not in CURRENCIES or currency != total.get('unit')):
            checks.append(missing(rule, sources, 'Vérifiez la quantité, le prix unitaire HT, le total HT et la devise.'))
            continue
        expected = Decimal(qty['value']) * Decimal(price['value'])
        checks.append(calculated(rule, sources, (expected, Decimal(total['value'])), 'Quantité facturée × prix unitaire HT', currency,
                                 precision=Decimal('0.01')))
    return checks


def result(rule, sources, status, delta, reason, variant=None):
    proof = [rule.code, rule.tolerance,
             [(s.get('version_id'), s.get('value'), s.get('unit'), s.get('page'), s.get('order_reference')) for s in sources]]
    if variant is not None:
        proof.append(variant)
    signature = hashlib.sha256(json.dumps(proof, ensure_ascii=False).encode()).hexdigest()
    return {'rule': rule.code, 'label': rule.label, 'risk': rule.risk, 'status': status,
            'delta': delta, 'tolerance': rule.tolerance, 'reason': reason, 'sources': sources,
            'signature': signature, 'variant': variant, 'recommendation': rule.recommendation if status == 'potential' else None}
