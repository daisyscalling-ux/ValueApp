"""Eigenkapital der Aktionäre aus dem Geschäftsbericht (eigenkapital_geschaeftsbericht_v1, seit 01.01.2027, P109, Entscheidung des Nutzers).

Befund: Bei Münchener Rück und Belimo liefert Yahoo für 2025 kein Eigenkapital; KBV und Eigenkapitalrendite fehlten. Bilanzsumme minus
Schulden ist kein Ersatz: Bei 405 von 881 geprüften Titeln weicht das um mehr als 1 % ab (Anteile Dritter).

Liste eigenkapital_bericht.json, je Geschäftsjahr ein Eintrag. Alles nötig, sonst bleibt das Eigenkapital offen:
- Notierung, ISIN, Währung und Geschäftsjahr (±STICHTAG_TAGE) gleich, Prüfung nicht abgelaufen, Quelle mit SHA-256 und Fundstelle.
- Jahresgewinn und Bilanzsumme des Berichts treffen die Datei auf TOLERANZ.
- Nur ein fehlender Wert wird ergänzt; `ohne_ersatz` nimmt ihn vor dem Abgleich mit dem Vorstand zurück.
"""
import copy
import datetime as dt
import json
import math
import pathlib

METHODE = 'eigenkapital_geschaeftsbericht_v1'
LISTE = pathlib.Path(__file__).with_name('eigenkapital_bericht.json')
STICHTAG_TAGE = 7
TOLERANZ = 0.01
TEXTE = ('listing_symbol', 'isin', 'currency', 'geschaeftsjahr_ende', 'source_url', 'sha256', 'seite', 'beleg', 'reviewed_on', 'review_expires')
ZAHLEN = ('eigenkapital', 'gewinn', 'bilanzsumme')


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _tag(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def liste_laden(pfad=LISTE):
    d = json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))
    return d if d.get('method') == METHODE else {}


def gueltig(e, heute):
    if not isinstance(e, dict) or not all(isinstance(e.get(k), str) and e[k].strip() for k in TEXTE) or not all(_zahl(e.get(k)) for k in ZAHLEN):
        return False
    gj, rv, ab, h = (_tag(x) for x in (e['geschaeftsjahr_ende'], e['reviewed_on'], e['review_expires'], heute))
    return bool(gj and rv and ab and h and rv <= h <= ab and len(e['sha256']) == 64 and e['source_url'].startswith('https://')
                and 0 < e['eigenkapital'] <= e['bilanzsumme'])


def ohne_ersatz(data):
    """Ersatzwert entfernen (Kopie, wenn etwas zu tun ist)."""
    fs = ((data or {}).get('annual') or {}).get('field_sources') or {}
    if (fs.get('equity') or {}).get('derivation') != METHODE:
        return data
    data = copy.deepcopy(data)
    data['annual']['field_sources'].pop('equity')
    data['annual']['fields'].pop('equity', None)
    return data


def einsetzen(data, isin, heute, liste=None):
    data = ohne_ersatz(data)
    a = (data or {}).get('annual') or {}
    f = a.get('fields') or {}
    if not isin or not f or f.get('equity') is not None:
        return data
    nah = lambda x, y: _zahl(y) and abs(x - y) <= TOLERANZ * abs(x)
    ende = _tag(a.get('end'))
    for e in (liste_laden() if liste is None else liste).get('eintraege') or []:
        if not gueltig(e, heute) or (e['listing_symbol'], e['isin'], e['currency']) != (data.get('symbol'), isin, a.get('currency')):
            continue
        if not ende or abs((ende - _tag(e['geschaeftsjahr_ende'])).days) > STICHTAG_TAGE:
            continue
        if not nah(e['gewinn'], f.get('net_income')) or not nah(e['bilanzsumme'], f.get('total_assets')):
            continue
        data = copy.deepcopy(data)
        data['annual']['fields']['equity'] = float(e['eigenkapital'])
        data['annual'].setdefault('field_sources', {})['equity'] = {
            'derivation': METHODE, 'source': f"Geschäftsbericht {e.get('name') or e['listing_symbol']}", 'source_url': e['source_url'], 'sha256': e['sha256'],
            'seite': e['seite'], 'beleg': e['beleg'][:300], 'end': a['end'], 'quelle_stichtag': e['geschaeftsjahr_ende'], 'currency': e['currency'],
            'inputIdentity': {'listing_symbol': e['listing_symbol'], 'isin': isin, 'currency': e['currency']}, 'wert': float(e['eigenkapital']),
            'gewinn_quelle': float(e['gewinn']), 'bilanzsumme_quelle': float(e['bilanzsumme']), 'reviewed_on': e['reviewed_on'], 'review_expires': e['review_expires']}
        return data
    return data
