"""EPS aus dem Geschäftsbericht (eps_geschaeftsbericht_v1, seit 21.12.2026, Entscheidung des Nutzers für OHB).

Anlass: Yahoo liefert für OHB (XETR:OHB) kein verwässertes EPS und keine Aktienzahl; für ROIC gibt es keine Freigabe,
weil eine Messung ohne Yahoo-Vergleichswert nicht möglich ist. Ohne EPS fehlen KGV, KGV-Historie und die EPS-Zeile.

Regeln (Liste eps_bericht.json, je Geschäftsjahr ein Eintrag):
- Eintrag gültig nur mit Notierung, ISIN, Währung, Geschäftsjahresende, Quell-URL (https), SHA-256 der PDF (64 Zeichen),
  Fundstelle, Beleg und nicht abgelaufener Prüfung (reviewed_on ≤ heute ≤ review_expires).
- Eingesetzt nur, wenn der Anbieter für dieses Jahr kein EPS hat (ein Anbieterwert hat Vorrang), Notierung und ISIN der
  Zeile gleich sind, die Währung des Abschlusses gleich ist, das Geschäftsjahresende höchstens 15 Tage abweicht und der
  Aktionärsanteil am Jahresergebnis höchstens GEWINN_TOLERANZ vom Jahresgewinn der Datei abweicht. Sonst bleibt das EPS
  offen, mit Grund.
- Kein Einsatz nach einem Aktiensplit seit dem Stichtag (Kurs und Aktienzahl stünden auf anderer Basis).
- Aktienzahl: Der Bericht nennt den Durchschnitt; sie wird nur als verwässerte Zahl übernommen, wenn verwässertes und
  unverwässertes EPS gleich sind (keine Verwässerung) und die Datei keine eigene Aktienzahl hat. Nennt der Bericht die
  verwässerte Zahl selbst (aktien_verwaessert), gilt diese.
- Gewinn (seit 31.12.2026, P115, Entscheidung des Nutzers für Genmab): Fehlt der Jahresgewinn in der Datei, gibt es keinen
  Gewinnabgleich. Dann gilt der Eintrag nur, wenn er den Umsatz belegt (umsatz) und dieser höchstens UMSATZ_TOLERANZ vom Umsatz
  der Datei abweicht und Gewinn ÷ verwässerte Aktien zum EPS passt. Eingesetzt werden Gewinn, EPS und Aktienzahl, gekennzeichnet.
"""
import datetime as dt
import json
import math
import pathlib

METHODE = 'eps_geschaeftsbericht_v1'
LISTE = pathlib.Path(__file__).with_name('eps_bericht.json')
GEWINN_TOLERANZ = 0.02
STICHTAG_TOLERANZ_TAGE = 15
UMSATZ_TOLERANZ = 0.005
EPS_TOLERANZ = 0.01
PFLICHT = ('listing_symbol', 'isin', 'waehrung', 'source_url', 'sha256', 'seite', 'beleg')


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _datum(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def liste_laden(pfad=None):
    try:
        d = json.loads(pathlib.Path(pfad or LISTE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return d if d.get('method') == METHODE else {}


def eintrag_gueltig(e, heute):
    if not isinstance(e, dict) or e.get('method') != METHODE:
        return False
    if not all(isinstance(e.get(k), str) and e[k].strip() for k in PFLICHT):
        return False
    if not (_zahl(e.get('eps_verwaessert')) and _zahl(e.get('gewinn_aktionaere'))):
        return False
    gj, rv, ab = _datum(e.get('geschaeftsjahr_ende')), _datum(e.get('reviewed_on')), _datum(e.get('review_expires'))
    return bool(gj and rv and ab and rv <= heute <= ab and len(e['sha256']) == 64 and e['source_url'].startswith('https://'))


def _ueber_umsatz(e, umsatz):
    """None, wenn der Eintrag ohne Gewinnabgleich gilt (Umsatz gleich, EPS × Aktien = Gewinn), sonst der Grund."""
    u, sh = e.get('umsatz'), e.get('aktien_verwaessert')
    if not (_zahl(u) and u > 0 and _zahl(sh) and sh > 0):
        return 'Jahresgewinn der Datei fehlt'
    if not (_zahl(umsatz) and umsatz > 0) or abs(u - umsatz) / max(u, umsatz) > UMSATZ_TOLERANZ:
        return 'Jahresgewinn der Datei fehlt und Umsatz abweichend oder unbekannt'
    if abs(e['gewinn_aktionaere'] / sh - e['eps_verwaessert']) > EPS_TOLERANZ * max(abs(e['eps_verwaessert']), 1e-9):
        return 'Gewinn, Aktienzahl und EPS des Eintrags passen nicht zusammen'
    return None


def _passend(e, ende, waehrung, gewinn, umsatz=None):
    """None, wenn der Eintrag zu diesem Jahr passt, sonst der Grund."""
    gj = _datum(e['geschaeftsjahr_ende'])
    if not ende or abs((ende - gj).days) > STICHTAG_TOLERANZ_TAGE:
        return 'anderes Geschäftsjahr'
    if e['waehrung'] != waehrung:
        return f'Währung abweichend ({e["waehrung"]} gegen {waehrung})'
    if not _zahl(gewinn):
        return _ueber_umsatz(e, umsatz)
    g = e['gewinn_aktionaere']
    nenner = max(abs(gewinn), abs(g))
    if nenner and abs(g - gewinn) / nenner > GEWINN_TOLERANZ:
        return f'Jahresgewinn abweichend ({g:,.0f} laut Bericht, {gewinn:,.0f} in der Datei)'
    return None


def _split_seit(splits, ende):
    return any(isinstance(s, dict) and str(s.get('date', ''))[:10] > str(ende)[:10] for s in splits or [])


def _quelle(e):
    return {'derivation': METHODE, 'source': f'Geschäftsbericht {e.get("name") or e["listing_symbol"]}',
            'source_url': e['source_url'], 'sha256': e['sha256'], 'seite': e['seite'], 'beleg': e['beleg'][:300],
            'geschaeftsjahr_ende': e['geschaeftsjahr_ende'], 'reviewed_on': e['reviewed_on'], 'review_expires': e['review_expires']}


def _hinweis(data, text):
    if text not in data.setdefault('issues', []):
        data['issues'].append(text)


def einsetzen(data, isin, liste=None, heute=None):
    """Jahresabschluss (annual) und Jahre je Aktie (per_share) aus gültigen Einträgen derselben Notierung ergänzen."""
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    liste = liste_laden() if liste is None else liste
    sym = data.get('symbol')
    eintraege = [e for e in (liste or {}).get('eintraege') or [] if isinstance(e, dict) and e.get('listing_symbol') == sym]
    if not eintraege:
        return data
    gueltig = [e for e in eintraege if eintrag_gueltig(e, heute)]
    if not gueltig:
        _hinweis(data, 'EPS aus dem Geschäftsbericht verworfen: Eintrag unvollständig oder Prüfung abgelaufen')
        return data
    if not isin or any(e['isin'] != isin for e in gueltig):
        _hinweis(data, 'EPS aus dem Geschäftsbericht verworfen: ISIN abweichend oder unbekannt')
        return data
    splits = data.get('splits')

    a = data.get('annual')
    if isinstance(a, dict) and isinstance(a.get('fields'), dict) and not _zahl(a['fields'].get('eps_trailing')):
        f, ende = a['fields'], _datum(a.get('end'))
        treffer, gruende = None, []
        for e in gueltig:
            g = _passend(e, ende, a.get('currency'), f.get('net_income'), f.get('revenue'))
            if g is None:
                treffer = e
                break
            if g != 'anderes Geschäftsjahr':
                gruende.append(g)
        if treffer and _split_seit(splits, a.get('end')):
            _hinweis(data, 'EPS aus dem Geschäftsbericht nicht eingesetzt: Aktiensplit nach dem Stichtag')
        elif treffer:
            q = _quelle(treffer)
            f['eps_trailing'] = float(treffer['eps_verwaessert'])
            a.setdefault('field_sources', {})['eps_trailing'] = {**q, 'end': a.get('end')}
            if not _zahl(f.get('net_income')):
                f['net_income'] = float(treffer['gewinn_aktionaere'])
                a['field_sources']['net_income'] = {**q, 'end': a.get('end'), 'ersetzter_wert': None, 'umsatz': float(treffer['umsatz'])}
            sh = treffer.get('aktien_durchschnitt')
            if not _zahl(f.get('weighted_shares')) and _zahl(treffer.get('aktien_verwaessert')) and treffer['aktien_verwaessert'] > 0:
                f['weighted_shares'] = float(treffer['aktien_verwaessert'])
                a['field_sources']['weighted_shares'] = {**q, 'end': a.get('end'), 'hinweis': 'Verwässerte durchschnittliche Aktienzahl laut Bericht'}
            if (not _zahl(f.get('weighted_shares')) and _zahl(sh) and sh > 0
                    and treffer.get('eps_unverwaessert') == treffer['eps_verwaessert']):
                f['weighted_shares'] = float(sh)
                a['field_sources']['weighted_shares'] = {**q, 'end': a.get('end'),
                                                         'hinweis': 'Durchschnittliche Aktienzahl laut Bericht; verwässert = unverwässert (gleiches EPS)'}
            a['missing_fields'] = [k for k in (a.get('missing_fields') or []) if k not in ('eps_trailing', 'weighted_shares', 'net_income') or f.get(k) is None]
            d = data.get('annual_diagnostics')
            if isinstance(d, dict) and isinstance(d.get('missing_fields'), list):
                d['missing_fields'] = [k for k in d['missing_fields'] if k != 'eps_trailing']
            data['issues'] = [i for i in data.get('issues', []) if not str(i).startswith('EPS weiter offen')] + [
                f'EPS aus dem Geschäftsbericht ({treffer["geschaeftsjahr_ende"][:4]}, {treffer["seite"]})']
        elif gruende:
            _hinweis(data, 'EPS aus dem Geschäftsbericht verworfen: ' + '; '.join(gruende))

    # Jahre je Aktie nennen keinen Umsatz: Für dasselbe Geschäftsjahr gilt der Umsatz des Jahresabschlusses.
    au, ae = ((a.get('fields') or {}).get('revenue'), str(a.get('end'))[:10]) if isinstance(a, dict) else (None, None)
    ps = data.get('per_share')
    for j in (ps or {}).get('jahre') or [] if isinstance(ps, dict) else []:
        fl = j.get('fields') if isinstance(j, dict) else None
        if not isinstance(fl, dict):
            continue
        # Bis 01.01.2027 trug der eigene Wert ab dem zweiten Lauf die Kennzeichnung eines früheren Yahoo-Abrufs (OHB, Genmab). Nur genau
        # dieser Fall wird berichtigt: gleicher Wert wie im Eintrag und Herkunft „vorheriger Abruf“.
        q = (j.get('feld_quellen') or {}).get('eps_diluted') or {}
        falsch = q.get('derivation') == 'per_share_eps_frueher_v1' and q.get('herkunft') == 'vorheriger Abruf'
        if _zahl(fl.get('eps_diluted')) and not falsch:
            continue
        ende = _datum(j.get('end'))
        e = next((e for e in gueltig if _passend(e, ende, j.get('currency'), fl.get('net_income'),
                                                  au if str(j.get('end'))[:10] == ae else None) is None), None)
        if not e or _split_seit(splits, j.get('end')) or (_zahl(fl.get('eps_diluted')) and fl['eps_diluted'] != e['eps_verwaessert']):
            continue
        fl['eps_diluted'] = float(e['eps_verwaessert'])
        j.setdefault('feld_quellen', {})['eps_diluted'] = _quelle(e)
        if not _zahl(fl.get('net_income')):
            fl['net_income'] = float(e['gewinn_aktionaere'])
            j['feld_quellen']['net_income'] = _quelle(e)
    return data
