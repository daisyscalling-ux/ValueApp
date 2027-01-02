"""Mitglieder des Hang Seng China Enterprises Index (hscei_liste_v1, im Universum seit 02.01.2027, P132).

Gepflegt in daten/hscei_liste.json: 50 Titel mit Notierung, ISIN und Waehrung laut Boersenliste der HKEX, Quellen mit Pruefsumme
und Ablauf. Der Index wird vierteljaehrlich ueberprueft. Abgelaufene oder fehlerhafte Liste: keine Titel, Grund in der Quelle
(index_scope.sources.HSCEI.problem), wie bei den Zusatztiteln. Im Export muss jede Zeile zu Notierung, ISIN und Waehrung passen,
sonst wird sie verworfen (hscei_mismatch:<feld>).
"""
import datetime as dt
import json
import pathlib

METHODE, INDEX = 'hscei_liste_v1', 'HSCEI'
LISTE = pathlib.Path(__file__).resolve().parent / 'daten' / 'hscei_liste.json'


def liste_laden(pfad=LISTE, heute=None):
    """Gepruefte Liste oder ValueError: genau 50 eindeutige Titel, gueltige ISIN, HKD, Kuerzel passt zur Notierung, nicht abgelaufen."""
    import universe_additions as U
    from listing_identity import listing_matches
    d = json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    if d.get('schema') != 1 or d.get('method') != METHODE:
        raise ValueError('unbekanntes Format')
    if heute >= dt.date.fromisoformat(d['review_expires']):
        raise ValueError('Pruefung abgelaufen')
    if not d.get('sources') or any(not str(q.get('url', '')).startswith('https://') or len(q.get('sha256', '')) != 64 for q in d['sources']):
        raise ValueError('Quelle ohne Adresse oder Pruefsumme')
    t = d['titles']
    if len(t) != 50 or any(len({x[k] for x in t}) != 50 for k in ('ticker', 'listing_symbol', 'isin')):
        raise ValueError('nicht genau 50 eindeutige Titel')
    for x in t:
        if not U.isin_valid(x['isin']) or x['currency'] != 'HKD' or not x['listing_symbol'].startswith('HKEX:') or not listing_matches(x['ticker'], x['listing_symbol']):
            raise ValueError(f"{x['ticker']}: ISIN, Waehrung oder Notierung ungueltig")
    return t


def mitglieder(pfad=LISTE, heute=None):
    """({ticker: eintrag}, Quelle). Nie ein Abbruch: ohne gueltige Liste leer, mit Grund."""
    quelle = {'kind': 'curated_list', 'file': 'daten/hscei_liste.json', 'method': METHODE}
    try:
        t = {x['ticker']: x for x in liste_laden(pfad, heute)}
    except (OSError, ValueError, KeyError, TypeError) as e:
        return {}, {**quelle, 'count': 0, 'problem': f'{type(e).__name__}: {e}'[:200]}
    return t, {**quelle, 'count': len(t)}


def pruefe_zeile(row, eintrag):
    """None bei passender Identitaet, sonst Grund."""
    for k in ('listing_symbol', 'isin', 'currency'):
        if row.get(k) != eintrag.get(k):
            return f'hscei_mismatch:{k}'
    return None
