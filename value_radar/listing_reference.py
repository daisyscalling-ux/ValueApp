"""Source-backed listing metadata corrections; never alter financial values."""
import datetime as dt
import json
from pathlib import Path

def apply_reference(row,today=None):
    today=today or dt.date.today()
    records=json.loads(Path(__file__).with_name('reviewed_listing_reference.json').read_text(encoding='utf8'))
    for r in records:
        if row.get('listing_symbol')!=r['listing_symbol']:continue
        if not dt.date.fromisoformat(r['reviewed_at'])<=today<=dt.date.fromisoformat(r['review_until']):
            return {**row,'listing_reference_status':'expired'}
        if (row.get('ticker')!=r['ticker'] or row.get('currency')!=r['currency'] or
            row.get('isin') not in r['accepted_input_isins'] or
            row.get('name_full',row.get('name')) not in r['accepted_input_names']):
            return {**row,'listing_reference_status':'input_mismatch'}
        original=row.get('listing_reference_original') or {k:row.get(k) for k in ['isin','name','name_full','share_class']}
        return {**row,'isin':r['isin'],'name':r['issuer_name'],'name_full':r['issuer_name'],'share_class':r['share_class'],
                'listing_reference_status':'applied','listing_reference_original':original,
                'listing_reference_sources':r['sources'],'listing_reference_reviewed_at':r['reviewed_at']}
    return row



def korrigierte_isin(gespeichert, row):
    """Gespeicherte Identität (Archiv, Verlauf) gegen die heutige Zeile, seit 28.11.2026.

    Rückgabe: None, wenn die ISIN gleich ist oder fehlt; ein Korrekturvermerk, wenn die gespeicherte ISIN die Ausgangs-ISIN
    einer heute angewendeten, geprüften Korrektur ist (gleiche Notierung, Quelle, Prüfdatum); sonst False (abweichend).
    Kurs- und Finanzwerte ändert eine Korrektur nie, nur die Identität der Notierung.
    """
    neu = row.get('isin')
    if not gespeichert or not neu or gespeichert == neu:
        return None
    original = row.get('listing_reference_original') or {}
    quellen = [q for q in (row.get('listing_reference_sources') or []) if isinstance(q, str) and q.startswith('https://')]
    if row.get('listing_reference_status') == 'applied' and original.get('isin') == gespeichert and quellen:
        return {'von': gespeichert, 'nach': neu, 'geprueft_am': row.get('listing_reference_reviewed_at'), 'quellen': quellen[:5]}
    return False


def gleiche_notierung(listing, isin_a, isin_b, heute=None):
    """Gehören zwei ISIN zu derselben Notierung (seit 23.12.2026)? Gleich, oder beide in einer gültigen geprüften Korrektur
    dieser Notierung. Für Kursvergleiche über den Tag der Korrektur hinweg: Die Notierung blieb dieselbe, nur die ISIN war falsch.
    """
    if not isin_a or not isin_b or isin_a == isin_b:
        return True
    heute = heute or dt.date.today()
    records = json.loads(Path(__file__).with_name('reviewed_listing_reference.json').read_text(encoding='utf8'))
    return any(r['listing_symbol'] == listing and isin_a in r['accepted_input_isins'] and isin_b in r['accepted_input_isins']
               and dt.date.fromisoformat(r['reviewed_at']) <= heute <= dt.date.fromisoformat(r['review_until']) for r in records)


def hinterlegungsschein(row, gelieferte_isin, heute=None, eintraege=None):
    """Geprüfter Hinterlegungsschein (seit 23.12.2026, P56): Das Universum führt bei einigen US-Notierungen die ISIN der Heimataktie,
    ROIC die des ADR. Rückgabe: Vermerk, wenn genau dieses Paar für diese Notierung geprüft und gültig ist, sonst None.
    Belegt nur dieselbe Firma (gleiche LEI), nicht dieselbe Einheit: Werte je Aktie dürfen darüber nie übernommen werden.
    """
    heute = heute or dt.date.today()
    if eintraege is None:
        eintraege = json.loads(Path(__file__).with_name('reviewed_depositary_isin.json').read_text(encoding='utf8'))
    for e in eintraege:
        if (e['listing_symbol'] == row.get('listing_symbol') and e['currency'] == row.get('currency') and row.get('security_type') == 'dr'
                and e['home_isin'] == row.get('isin') and e['listing_isin'] == gelieferte_isin
                and dt.date.fromisoformat(e['reviewed_on']) <= heute <= dt.date.fromisoformat(e['review_expires'])
                and all(b.get('lei') for b in e['evidence'].values()) and len({b['lei'] for b in e['evidence'].values()}) == 1 and set(e['evidence']) == {e['home_isin'], e['listing_isin']}):
            return {'art': e['art'], 'isin': e['listing_isin'], 'heimat_isin': e['home_isin'], 'geprueft_am': e['reviewed_on'], 'quellen': e['sources']}
    return None
