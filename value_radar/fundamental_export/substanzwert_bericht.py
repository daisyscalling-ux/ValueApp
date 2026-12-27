"""Substanzwert je Aktie aus dem Bericht (substanzwert_bericht_v1, seit 27.12.2026, P84, Entscheidung des Nutzers für Porsche SE).

Anlass: Bei einer reinen Beteiligungsholding ist das EBITDA das anteilige Ergebnis der Beteiligungen samt Zu- und Abschreibungen.
EV/EBITDA und Ertragswert rechneten damit wie mit einem eigenen Geschäft (56,16 EUR statt 40,62 EUR Substanzwert je Aktie).

Regeln (Liste substanzwert_bericht.json, je Bericht ein Eintrag; der jüngste gültige Stichtag zählt):
- Gültig nur mit Notierung, ISIN, Währung, Stichtag, https-Quellen, SHA-256, Fundstelle, Beleg und nicht abgelaufener Prüfung;
  Marktwert der Beteiligungen minus Nettoschulden muss auf 0,1 % den Substanzwert ergeben.
- Eingesetzt nur bei gleicher ISIN und Währung, Stichtag höchstens 200 Tage alt, Aktienzahl aller Gattungen auf 2 % gleich und
  ohne Aktiensplit nach dem Stichtag.
- Passt kein Eintrag, schreibt die Pipeline status "offen" mit Grund, und die App lässt den Fair Value offen.
"""
import datetime as dt
import json
import pathlib

from eps_bericht import _datum, _split_seit, _zahl

METHODE = 'substanzwert_bericht_v1'
LISTE = pathlib.Path(__file__).with_name('substanzwert_bericht.json')
MAX_TAGE, RECHNUNG_TOLERANZ, AKTIEN_TOLERANZ = 200, 0.001, 0.02
TEXTE = ('listing_symbol', 'isin', 'waehrung', 'source_url', 'sha256', 'seite', 'beleg', 'grund', 'aktien_quelle', 'aktien_sha256', 'aktien_beleg')
ZAHLEN = ('substanzwert', 'marktwert_beteiligungen', 'nettoschulden', 'aktienzahl')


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
    st, rv, ab = _datum(e.get('stichtag')), _datum(e.get('reviewed_on')), _datum(e.get('review_expires'))
    return bool(st and rv and ab and st <= rv <= heute <= ab and len(e['sha256']) == 64 and len(e['aktien_sha256']) == 64
                and e['source_url'].startswith('https://') and e['aktien_quelle'].startswith('https://')
                and e['substanzwert'] > 0 and e['marktwert_beteiligungen'] > 0 and e['aktienzahl'] > 0
                and abs(e['marktwert_beteiligungen'] - e['nettoschulden'] - e['substanzwert']) <= RECHNUNG_TOLERANZ * e['substanzwert'])


def pruefen(e, data, isin, heute):
    """None, wenn der Eintrag zur Notierung passt, sonst der Grund."""
    m = data.get('market') or {}
    alle = (m.get('fields') or {}).get('implied_shares_out')
    if not isin or e['isin'] != isin:
        return 'ISIN abweichend oder unbekannt'
    if (heute - _datum(e['stichtag'])).days > MAX_TAGE:
        return f'gemeldeter Substanzwert älter als {MAX_TAGE} Tage'
    if e['waehrung'] != m.get('currency'):
        return 'Währung abweichend'
    if not _zahl(alle) or alle <= 0 or abs(e['aktienzahl'] / alle - 1) > AKTIEN_TOLERANZ:
        return 'Aktienzahl aller Gattungen fehlt oder weicht ab'
    if _split_seit(data.get('splits'), e['stichtag']):
        return 'Aktiensplit nach dem Stichtag'
    return None


def einsetzen(data, isin, liste=None, heute=None):
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    liste = liste_laden() if liste is None else liste
    data.pop('substanzwert_bericht', None)
    eintraege = [e for e in (liste or {}).get('eintraege') or [] if isinstance(e, dict) and e.get('listing_symbol') == data.get('symbol')]
    if not eintraege:
        return data
    grund = 'Eintrag unvollständig oder Prüfung abgelaufen'
    for e in sorted((e for e in eintraege if eintrag_gueltig(e, heute)), key=lambda e: e['stichtag'], reverse=True):
        grund = pruefen(e, data, isin, heute)
        if grund is None:
            data['substanzwert_bericht'] = {'method': METHODE, 'derivation': METHODE, 'status': 'geprueft', 'isin': isin,
                                            **{k: e[k] for k in ('source_url', 'sha256', 'seite', 'beleg', 'reviewed_on', 'review_expires')},
                                            'stichtag': e['stichtag'], 'waehrung': e['waehrung'], 'grund': e['grund'],
                                            'aktien_quelle': e['aktien_quelle'], 'aktien_sha256': e['aktien_sha256'],
                                            **{k: float(e[k]) for k in ZAHLEN}}
        break
    if grund:
        data['substanzwert_bericht'] = {'method': METHODE, 'status': 'offen', 'grund': grund}
    return data
