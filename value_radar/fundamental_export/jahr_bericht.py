"""Fehlendes ältestes Geschäftsjahr aus dem Originalbericht (jahr_bericht_v1, seit 30.12.2026, Entscheidung des Nutzers für SanDisk).

Anlass: ROIC und die SEC-Unternehmensdaten nennen für SanDisk nur 2023 bis 2026, davon zwei Jahre mit negativem EBITDA. Die Zyklusmitte
bleibt dann offen (zyklus_tief_historie_v1). Das Jahr 2022 steht im geprüften Abschluss des Registrierungsdokuments S-1.

Der Eintrag wird nur als eigener Block neben die Daten gestellt; Umsatz-, Gewinn- und Cashflow-Reihen bleiben unverändert. Gültig nur mit
Notierung, ISIN, Währung, Quell-URL, SHA-256, Fundstelle, nicht abgelaufener Prüfung und plausiblen Beträgen. Die App prüft erneut und
hängt das Jahr nur an, wenn es direkt vor der Reihe liegt und der Umsatz des Anschlussjahres auf 1 % gleich ist.
"""
import datetime as dt
import json
import pathlib

from eps_bericht import _datum, _zahl

METHODE = 'jahr_bericht_v1'
LISTE = pathlib.Path(__file__).with_name('jahr_bericht.json')
TEXTE = ('listing_symbol', 'isin', 'waehrung', 'source_url', 'sha256', 'seite', 'beleg')
ZAHLEN = ('umsatz', 'ebit', 'abschreibungen', 'gewinn', 'anschluss_umsatz')


def liste_laden(pfad=None):
    try:
        d = json.loads(pathlib.Path(pfad or LISTE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d if d.get('method') == METHODE else {}


def eintrag_gueltig(e, heute):
    if not isinstance(e, dict) or e.get('method') != METHODE:
        return False
    if not all(isinstance(e.get(k), str) and e[k].strip() for k in TEXTE) or not all(_zahl(e.get(k)) for k in ZAHLEN):
        return False
    gj, rv, ab = _datum(e.get('geschaeftsjahr_ende')), _datum(e.get('reviewed_on')), _datum(e.get('review_expires'))
    return bool(gj and rv and ab and gj <= rv <= heute <= ab and isinstance(e.get('jahr'), int) and abs(gj.year - e['jahr']) <= 1
                and len(e['sha256']) == 64 and e['source_url'].startswith('https://')
                and e['umsatz'] > 0 and e['anschluss_umsatz'] > 0 and e['abschreibungen'] >= 0
                and abs(e['ebit'] + e['abschreibungen']) <= e['umsatz'] and abs(e['gewinn']) <= e['umsatz'])


def einsetzen(data, isin, liste=None, heute=None):
    """Block jahr_bericht neu setzen oder entfernen; ein abgelaufener oder fremder Eintrag bleibt nie stehen."""
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    liste = liste_laden() if liste is None else liste
    data.pop('jahr_bericht', None)
    for e in (liste or {}).get('eintraege') or []:
        if isinstance(e, dict) and e.get('listing_symbol') == data.get('symbol') and eintrag_gueltig(e, heute) and isin and e['isin'] == isin:
            data['jahr_bericht'] = {'method': METHODE, 'derivation': METHODE, 'isin': isin, 'jahr': e['jahr'], 'geschaeftsjahr_ende': e['geschaeftsjahr_ende'],
                                    **{k: e[k] for k in ('waehrung', 'source_url', 'sha256', 'seite', 'beleg', 'reviewed_on', 'review_expires')},
                                    **{k: float(e[k]) for k in ZAHLEN}}
            break
    return data
