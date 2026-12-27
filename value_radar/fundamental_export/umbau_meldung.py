"""SEC-Meldungen über abgeschlossene Käufe und Verkäufe je Titel (umbau_nach_abschluss_v1, seit 27.12.2026, P81).

Überträgt aus daten/cf_sec_8k.json (sec_8k_items_v1) die Meldungen 8-K mit Item 2.01 in die Fundamentaldatei. Ob der Umbau den
Fair Value öffnet, entscheidet der gemeinsame Rechenweg (umbauNachAbschluss in fundamental-supplement.ts): Meldung nach dem
Jahresabschluss und deutlich anderes Umsatzwachstum.

- Nur bei gleicher Notierung, ISIN und Währung; Link nur ins SEC-Archiv der eigenen oder der geprüften Vorgängernummer.
- Berichtigungen (8-K/A) zählen nicht: Sie kommen oft Monate nach dem Abschluss des Geschäfts.
- Fehlt die Meldungsliste oder ist der Titel dort offen (Abruf gescheitert), bleibt der vorhandene Block: Eine eingereichte
  Meldung veraltet nicht, und der Fair Value soll nicht wegen eines Ausfalls zurückkehren.
"""
import json
import pathlib
import re

METHODE, SEC_METHODE, ITEM = 'umbau_nach_abschluss_v1', 'sec_8k_items_v1', '2.01'


def sec_laden(pfad):
    try:
        d = json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d.get('titel') or {} if d.get('schema') == 1 and d.get('method') == SEC_METHODE else {}


def _meldungen(liste, cik):
    out = []
    for m in liste or []:
        acc, tag = str(m.get('accession', '')), str(m.get('datum', ''))
        if (m.get('form') == '8-K' and ITEM in (m.get('items') or []) and re.fullmatch(r'\d{10}-\d{2}-\d{6}', acc)
                and re.fullmatch(r'\d{4}-\d{2}-\d{2}', tag)
                and str(m.get('url', '')).startswith(f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/')):
            out.append({'datum': tag, 'accession': acc, 'url': m['url']})
    return out


def einsetzen(data, row, sec_titel, alt=None):
    alt = alt if alt is not None else data.get('umbau_meldung')
    alt = alt if isinstance(alt, dict) and alt.get('method') == METHODE and alt.get('isin') == row.get('isin') else None
    e = (sec_titel or {}).get(data.get('symbol')) or {}
    ident, vor = e.get('identity') or {}, e.get('vorgaenger') or {}
    data.pop('umbau_meldung', None)
    passt = (ident.get('listing_symbol') == data.get('symbol') and row.get('isin') and ident.get('isin') == row['isin']
             and ident.get('currency') == (data.get('market') or {}).get('currency') and isinstance(ident.get('cik'), int))
    if not passt or ('meldungen' not in e and 'meldungen' not in vor):
        if alt:
            data['umbau_meldung'] = alt
        return data
    ciks, gefunden = [ident['cik']], _meldungen(e.get('meldungen'), ident['cik'])
    if isinstance(vor.get('cik'), int):
        ciks.append(vor['cik'])
        gefunden += _meldungen(vor.get('meldungen'), vor['cik'])
    # Ist nur eine der beiden Listen lesbar, gehen bereits bekannte Meldungen nicht verloren.
    if alt and ('meldungen' not in e or (len(alt.get('cik') or []) > 1 and 'meldungen' not in vor)):
        ciks += [c for c in alt.get('cik') or [] if c not in ciks]
        gefunden += [m for m in alt.get('meldungen') or [] if m['accession'] not in {x['accession'] for x in gefunden}]
    if gefunden:
        data['umbau_meldung'] = {'method': METHODE, 'isin': row['isin'], 'cik': ciks, 'quelle': 'SEC EDGAR, Meldungen 8-K mit Item 2.01',
                                 'meldungen': sorted(gefunden, key=lambda m: (m['datum'], m['accession']), reverse=True)}
    return data
