"""Index plein texte local du contenu documentaire déjà analysé (OCR compris).

SQLite : table virtuelle FTS5 `document_content_fts` (migrateur historique).
PostgreSQL : table `document_search_index` (tsvector généré, index GIN, insensible aux accents via
`framatex_unaccent`, révision Alembic 0020) ; recherche par préfixe de chaque mot.
Dans les deux cas, la fonction ne renvoie que des identifiants de versions : les droits (commande,
sous-dossier, éléments supprimés) sont appliqués par l'appelant avant toute restitution.
"""
from __future__ import annotations

import re

from sqlalchemy import bindparam, text

TOKENS = re.compile(r'[\wÀ-ÿ]{2,}', flags=re.UNICODE)


def _postgres(db) -> bool:
    return db.get_bind().dialect.name == 'postgresql'


def _payload(version, analysis):
    content = (analysis.get('comparison_text') or analysis.get('text_excerpt') or '').strip()
    references = ' '.join(str(field.get('value', '')) for field in analysis.get('fields', [])
                          if field.get('key', '').startswith('reference_') or field.get('key') == 'numero_lancement')
    return {'version_id': version.id, 'content': content,
            'title': f'{version.document.title} {version.original_name}', 'references': references}


def index_document_version(db, version, analysis: dict | None):
    if not analysis:
        return
    values = _payload(version, analysis)
    if _postgres(db):
        db.execute(text('INSERT INTO document_search_index (version_id, content, title, "references") '
                        'VALUES (:version_id, :content, :title, :references) '
                        'ON CONFLICT (version_id) DO UPDATE SET content = EXCLUDED.content, title = EXCLUDED.title, '
                        '"references" = EXCLUDED."references"'), values)
        return
    db.execute(text('DELETE FROM document_content_fts WHERE version_id = :version_id'), {'version_id': version.id})
    db.execute(text('INSERT INTO document_content_fts(version_id, content, title, "references") '
                    'VALUES (:version_id, :content, :title, :references)'), values)


def remove_version(db, version_id: str):
    table = 'document_search_index' if _postgres(db) else 'document_content_fts'
    db.execute(text(f'DELETE FROM {table} WHERE version_id = :v'), {'v': version_id})


def search_content(db, query: str, limit: int = 500) -> dict[str, str]:
    tokens = TOKENS.findall(query)[:12]
    if not tokens:
        return {}
    if _postgres(db):
        # Mots saisis (caractères de mot uniquement : aucune syntaxe tsquery injectable), chacun en préfixe.
        expression = ' & '.join(f'{token.lower()}:*' for token in tokens)
        rows = db.execute(text('''SELECT version_id,
            ts_headline('simple', content, to_tsquery('simple', framatex_unaccent(:query)),
                        'StartSel=[, StopSel=], MaxWords=18, MinWords=6, MaxFragments=1, FragmentDelimiter=" … "') AS excerpt
            FROM document_search_index WHERE search_vector @@ to_tsquery('simple', framatex_unaccent(:query))
            LIMIT :limit'''), {'query': expression, 'limit': limit}).all()
        return {version_id: excerpt for version_id, excerpt in rows}
    expression = ' AND '.join('"' + token.replace('"', '""') + '"*' for token in tokens)   # préfixes, comme PostgreSQL
    rows = db.execute(text('''SELECT version_id,
        snippet(document_content_fts, 1, '[', ']', ' … ', 18) AS excerpt
        FROM document_content_fts WHERE document_content_fts MATCH :query LIMIT :limit'''),
        {'query': expression, 'limit': limit}).all()
    return {version_id: excerpt for version_id, excerpt in rows}


def search_visible_versions(db, folder_ids: list[str], terms: list[str], limit: int = 5, *, history: bool = False):
    """Search within authorized folders, including previous versions on request."""
    if not folder_ids or not _postgres(db):
        return []
    tokens = TOKENS.findall(" ".join(terms))[:8]
    query = " | ".join(f"{token.lower()}:*" for token in tokens)
    statement = text("""
        WITH search AS (
            SELECT to_tsquery('simple', framatex_unaccent(:query)) AS terms,
                   to_tsquery('simple', framatex_unaccent(:all_terms)) AS all_terms
        )
        SELECT d.id AS document_id, d.title, d.doc_type, l.id AS launch_id, l.order_ref,
               f.slug AS folder, v.number AS version, v.number = latest_version.number AS is_current,
               CASE WHEN i.search_vector @@ search.terms THEN
                  ts_headline('simple', i.content, search.terms,
                              'StartSel=[, StopSel=], MaxWords=24, MinWords=6, MaxFragments=1')
               END AS excerpt
        FROM folders f
        JOIN launches l ON l.id = f.launch_id
        JOIN documents d ON d.folder_id = f.id AND d.deleted_at IS NULL
        JOIN document_versions v ON v.document_id = d.id AND v.deleted_at IS NULL
        LEFT JOIN document_search_index i ON i.version_id = v.id
        CROSS JOIN search
        CROSS JOIN LATERAL (
            SELECT max(latest.number) AS number FROM document_versions latest
            WHERE latest.document_id = d.id AND latest.deleted_at IS NULL
        ) latest_version
        CROSS JOIN LATERAL (
            SELECT to_tsvector('simple', framatex_unaccent(concat_ws(' ', d.title, d.doc_type,
                                                                      v.original_name))) AS vector
        ) metadata
        WHERE f.id IN :folder_ids
          AND (:history OR v.number = latest_version.number)
          AND (:query = '' OR i.search_vector @@ search.terms OR metadata.vector @@ search.terms)
        ORDER BY COALESCE(metadata.vector @@ search.all_terms, false) DESC,
                 COALESCE(metadata.vector @@ search.terms, false) DESC,
                 COALESCE(i.search_vector @@ search.all_terms, false) DESC,
                 ts_rank(i.search_vector, search.terms) DESC NULLS LAST,
                 v.created_at DESC, v.id
        LIMIT :limit
    """).bindparams(bindparam("folder_ids", expanding=True))
    return db.execute(statement, {"folder_ids": folder_ids, "query": query,
                                  "all_terms": query.replace(" | ", " & "),
                                  "history": history, "limit": limit}).mappings().all()
