"""Buchwert je Aktie aus dem Geschäftsbericht (buchwert_geschaeftsbericht_v1, seit 26.12.2026, P79, Entscheidung des Nutzers für Investec).

Anlass: Investec besteht aus zwei notierten Gesellschaften (Investec plc und Investec Limited) mit einem gemeinsamen Abschluss.
Yahoo nennt das Eigenkapital beider, aber nur die Aktien der plc. Dazu enthält das Eigenkapital Vorzugsaktien und
Nachranganleihen, die den Stammaktionären nicht gehören. Ergebnis war 9,69 statt der gemeldeten 6,366 GBP je Aktie.

Regeln (Liste buchwert_bericht.json, je Geschäftsjahr ein Eintrag):
- Gültig nur mit Notierung, ISIN, Währung, Geschäftsjahresende, https-Quelle, SHA-256, Fundstelle, Beleg und nicht abgelaufener
  Prüfung. Angaben laut Bericht: Buchwert je Aktie, Eigenkapital und Gewinn der Stammaktionäre, Gewinn aller Eigentümer.
- Eingesetzt nur bei gleicher ISIN und Währung, gleichem Geschäftsjahr (±15 Tage), Jahresgewinn auf 2 % gleich, Eigenkapital der
  Stammaktionäre höchstens so hoch wie das der Datei, und wenn Eigenkapital ÷ Buchwert je Aktie auf 10 % zur gewichteten
  Aktienzahl des Abschlusses passt. Kein Split nach dem Stichtag.
- Für Titel der Liste ist der selbst gerechnete Buchwert bekannt falsch. Passt kein Eintrag (neues Geschäftsjahr, Prüfung
  abgelaufen), schreibt die Pipeline status "offen" mit Grund, und die App lässt den Buchwert offen.
"""
import datetime as dt
import json
import pathlib

from eps_bericht import _datum, _quelle, _split_seit, _zahl

METHODE = 'buchwert_geschaeftsbericht_v1'
LISTE = pathlib.Path(__file__).with_name('buchwert_bericht.json')
GEWINN_TOLERANZ, AKTIEN_TOLERANZ, STICHTAG_TOLERANZ_TAGE = 0.02, 0.10, 15
TEXTE = ('listing_symbol', 'isin', 'waehrung', 'source_url', 'sha256', 'seite', 'beleg', 'grund')
ZAHLEN = ('buchwert_je_aktie', 'eigenkapital_stammaktionaere', 'gewinn_stammaktionaere', 'gewinn_eigentuemer')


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
    return bool(gj and rv and ab and rv <= heute <= ab and len(e['sha256']) == 64 and e['source_url'].startswith('https://')
                and e['buchwert_je_aktie'] > 0 and e['eigenkapital_stammaktionaere'] > 0)


def pruefen(e, a, splits):
    """None, wenn der Eintrag zum Abschluss passt, sonst der Grund."""
    f, ende = a.get('fields') or {}, _datum(a.get('end'))
    if not ende or abs((ende - _datum(e['geschaeftsjahr_ende'])).days) > STICHTAG_TOLERANZ_TAGE:
        return 'kein geprüfter Bericht für dieses Geschäftsjahr'
    if e['waehrung'] != a.get('currency'):
        return 'Währung abweichend'
    ni, ek, sh = f.get('net_income'), f.get('equity'), f.get('weighted_shares')
    if not all(_zahl(x) for x in (ni, ek, sh)) or sh <= 0:
        return 'Gewinn, Eigenkapital oder Aktienzahl der Datei fehlt'
    if abs(e['gewinn_eigentuemer'] - ni) > GEWINN_TOLERANZ * max(abs(ni), abs(e['gewinn_eigentuemer'])):
        return 'Jahresgewinn abweichend'
    if e['gewinn_stammaktionaere'] > e['gewinn_eigentuemer'] or e['eigenkapital_stammaktionaere'] > ek * 1.001:
        return 'Anteil der Stammaktionäre größer als das Ganze'
    if abs(e['eigenkapital_stammaktionaere'] / e['buchwert_je_aktie'] / sh - 1) > AKTIEN_TOLERANZ:
        return 'Aktienzahl passt nicht zum Abschluss'
    if _split_seit(splits, a.get('end')):
        return 'Aktiensplit nach dem Stichtag'
    return None


def einsetzen(data, isin, liste=None, heute=None):
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    liste = liste_laden() if liste is None else liste
    a = data.get('annual')
    if not isinstance(a, dict):
        return data
    a.pop('buchwert_bericht', None)
    eintraege = [e for e in (liste or {}).get('eintraege') or [] if isinstance(e, dict) and e.get('listing_symbol') == data.get('symbol')]
    if not eintraege:
        return data
    gueltig = [e for e in eintraege if eintrag_gueltig(e, heute)]
    if not gueltig:
        grund = 'Eintrag unvollständig oder Prüfung abgelaufen'
    elif not isin or any(e['isin'] != isin for e in gueltig):
        grund = 'ISIN abweichend oder unbekannt'
    else:
        grund = 'kein geprüfter Bericht für dieses Geschäftsjahr'
        for e in gueltig:
            g = pruefen(e, a, data.get('splits'))
            if g is None:
                a['buchwert_bericht'] = {**_quelle(e), 'method': METHODE, 'derivation': METHODE, 'status': 'geprueft', 'end': a['end'], 'isin': isin,
                                         'waehrung': e['waehrung'], 'grund': e['grund'], **{k: float(e[k]) for k in ZAHLEN}}
                return data
            if g != grund:
                grund = g
                break
    a['buchwert_bericht'] = {'method': METHODE, 'status': 'offen', 'grund': grund, 'end': a.get('end')}
    return data
