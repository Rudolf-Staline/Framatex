"""Chromium recipe for the fictional document-control workflow."""
import argparse
import os
import re
import secrets
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from qa_platform_review import H, QA, ROOT, platform_server, start_recipe_server, stop_recipe_server, write_report
from windows_runtime import browser_executable


def exercise(page, base, email, password, *, live=False, resume=None, complete=False):
    sys.path.insert(0, str(ROOT))
    from app.document_control_demo import demo_pdfs

    page.set_default_timeout(35000)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    assert page.goto(base + '/espace-framatex').ok
    page.fill('#email', email)
    page.fill('#password', password)
    page.click('#login-form button[type=submit]')
    page.locator('.sidebar [data-view="launches"]').click()
    suffix = resume or secrets.token_hex(3)
    name = f'Démo contrôle documentaire {suffix}'
    if resume:
        result = page.request.get(base + '/api/launches', headers=H)
        launch = next(row for row in result.json() if row['name'] == name)
        page.evaluate('(id) => openLaunch(id, "jaune")', launch['id'])
    else:
        page.locator('#ops-create').click()
        page.fill('#l-name', name)
        page.locator('#new-launch-form [type=submit]').click()
    page.locator('#dj-tab-controles').click()
    page.locator('[data-dj-module="controles:document-control"]').click()
    expect(page.locator('#dj-module-document-control')).to_be_visible()
    if not resume:
        partner = page.request.post(base + '/api/workspace/partners', headers=H,
                                    data={'name': f'Atelier fictif contrôle {suffix}', 'party_type': 'atelier'})
        assert partner.status == 201
        launch_id = page.evaluate('state.detail.id')
        link = page.request.post(base + f'/api/launches/{launch_id}/partners', headers=H,
                                 data={'partner_id': partner.json()['id']})
        assert link.status == 201

    for key, (filename, raw) in demo_pdfs(complete).items():
        upload = page.locator(f'[data-dc-upload="{key}"]')
        expect(upload).to_be_visible(timeout=35000)
        if resume and page.locator(f'#dc-{key} option').count() > 1:
            continue
        upload.click()
        page.locator('#ops-file').set_input_files({'name': filename, 'mimeType': 'application/pdf', 'buffer': raw})
        expect(page.locator('#ops-analysis .du-analysis')).to_be_visible(timeout=35000)
        related = page.locator('#du-relationship-action')
        if related.count():
            related.select_option('new_document')
        confirm = page.locator('#du-confirm-type')
        if confirm.is_visible():
            confirm.check()
        page.locator('#ops-upload-form [type=submit]').click()
        expect(page.locator('#ops-upload-form')).to_have_count(0)
        expect(page.locator('#dj-module-document-control')).to_be_visible()

    incident = page.locator('[data-dc-check="delivered-received"]')
    if not resume:
        expect(incident).to_contain_text('Anomalie potentielle')
    expect(incident).to_contain_text('Écart -5 pièce')
    expect(page.locator('[data-dc-check="planned-delivery"]')).to_contain_text('Écart 2 jour(s)')
    expect(page.locator('[data-dc-check="ordered-delivered"]')).to_contain_text('Écart -10 pièce')
    if complete:
        expect(page.locator('[data-dc-check="material-need"]')).to_contain_text('174 m')
        expect(page.locator('[data-dc-check="material-stock"]')).to_contain_text('Écart -19 m')
        expect(page.locator('[data-dc-check="workshop-amount"]')).to_contain_text('Écart -22 MAD')
        expect(page.locator('[data-dc-check="client-amount"]')).to_contain_text('Écart 40 MAD')
        expect(page.locator('[data-dc-check="delivered-received-variant"]').filter(has_text='art-001 / marine / m')).to_contain_text('Écart -5 pièce')
    incident.locator('[data-dc-page="2"]').click()
    expect(page.locator('.dv-pdf')).to_have_attribute('src', re.compile(r'/page/2\?'))
    page.locator('#close-modal').click()
    provider = 'hors appel externe'
    if live:
        explain = incident.locator('[data-dc-explain]')
        expect(explain).to_be_visible()
        with page.expect_response(lambda res: '/document-control/explain' in res.url, timeout=20000) as request:
            explain.click()
        assert request.value.ok, request.value.status
        provider = request.value.json()['provider']
        expect(incident.locator('[data-dc-advice] li').first).to_be_visible()

    if not resume or incident.locator('[data-dc-review]').count():
        incident.locator('[data-dc-review]').click()
        page.fill('#dc-reason', 'Le recomptage des colis fictifs confirme le manque de cinq pièces.')
        page.locator('#dc-review [type=submit]').click()
    expect(incident).to_contain_text('Incident confirmé')
    if not resume or incident.locator('[data-dc-memory]').count():
        incident.locator('[data-dc-memory]').click()
        partner_name = f'Atelier fictif contrôle {suffix}'
        page.fill('#dc-partner', partner_name)
        page.locator('#dc-memory [data-bm-id]').filter(has_text=partner_name).click()
        page.locator('#dc-memory [type=submit]').click()
    expect(incident).to_contain_text('Retour métier créé')
    if complete:
        page.locator('.sidebar [data-ops-view="experience"]').click()
        page.locator('#bm-add').click()
        page.fill('#bm-body', 'La livraison fictive est arrivée avec un retard de deux jours.')
        page.locator('.dc-assist summary').click()
        page.locator('#bm-ai-draft').click()
        expect(page.locator('#bm-ai-status')).to_contain_text('Vérifiez la catégorie', timeout=20000)
        expect(page.locator('#bm-category')).to_have_value('retard')
        expect(page.locator('#bm-body')).to_have_value('La livraison fictive est arrivée avec un retard de deux jours.')
        if live:
            provider += ' / saisie : '+page.locator('#bm-ai-status').inner_text().split(' · ')[0]
        page.locator('#close-modal').click()
        page.locator('#bm-risk-dashboard').click()
        expect(page.locator('#risk-counts')).to_contain_text('Anomalies documentaires à examiner')
        expect(page.locator('#risk-results')).to_contain_text('Évolution mensuelle')
        page.select_option('#risk-category','documentaire')
        expect(page.locator('#risk-counts')).to_contain_text('Incidents confirmés')
        page.select_option('#risk-partner',label=f'Atelier fictif contrôle {suffix} · Atelier')
        expect(page.locator('.risk-partners')).to_contain_text(f'Atelier fictif contrôle {suffix}')
    page.set_viewport_size({'width': 390, 'height': 850})
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
    assert not errors, errors
    return name, provider


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--resume', help='Suffixe du dossier fictif existant pour la recette locale')
    parser.add_argument('--complete', action='store_true', help='Tester les huit familles et le tableau des risques')
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=browser_executable(), headless=True)
        try:
            page = browser.new_page(viewport={'width': 1440, 'height': 900})
            if args.live:
                password = os.environ['FRAMATEX_TEST_DEMO_PASSWORD']
                try:
                    name, provider = exercise(page, 'http://127.0.0.1:8000', 'admin.test@framatex.com', password,
                                              live=True, resume=args.resume, complete=args.complete)
                except Exception as error:
                    print(str(error).replace(password, '[masqué]'), file=sys.stderr)
                    return 1
                print(f'Dossier de démonstration : {name} · recommandations : {provider}')
                return 0
            if not args.output:
                parser.error('--output est obligatoire pour la recette isolée')
            qa = QA()
            with platform_server(qa, start=start_recipe_server, stop=stop_recipe_server) as server:
                exercise(page, server.base, 'recette@framatex.test', server.password, complete=args.complete)
                qa.check('Contrôle documentaire', ('Huit PDF, variants, matières, factures, décision, mémoire et tableau de bord'
                         if args.complete else 'Trois dépôts PDF, OCR tourné, écarts, page source, décision, mémoire et mobile'), True)
            return write_report(qa, args.output, 'document-control-results.json')
        finally:
            browser.close()


if __name__ == '__main__':
    raise SystemExit(main())
