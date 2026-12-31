"""Geschäftsjahresende aus dem Abschluss (geschaeftsjahr_abschluss_v1, seit 31.12.2026, P115, Entscheidung des Nutzers).

Anlass: Yahoo nennt bei einzelnen Titeln tageweise weder das letzte noch das nächste Geschäftsjahresende (am 31.12.2026 Tritax Big Box,
Michelin, Archion; zeitweise 3i). Die Schätzungen selbst liegen vor, galten ohne Datum aber als unbrauchbar, und der Fair Value sprang.

Regel, je Schätzungsblock (estimates, revenue_estimates):
- Nur wenn beide Yahoo-Daten fehlen. Widersprüchliche oder einzelne Daten bleiben offen.
- Der Jahresabschluss muss aus demselben Abruf stammen oder in ihm bestätigt sein (yahoo_abschluss_bestaetigt_v1).
- Laufendes Jahr = Stichtag + 1 Jahr, nächstes = + 2 Jahre. Alle übrigen Prüfungen des Blocks gelten unverändert.
- Ist dieses laufende Jahr schon zu Ende, könnte Yahoo die Schätzung bereits weitergerückt haben. Dann braucht es einen Nachweis,
  dass sie noch dasselbe Jahr meint (vorjahr_beleg), sonst bleibt der Block offen. Das Vorjahres-Ist der Schätzung muss auf 0,5 %
  gleich sein: dem Abschluss (gleiche Währung), oder dem Wert aus einem Abruf bis zum Jahresende, oder dem Wert aus einem Abruf,
  in dem Yahoo dieses Jahresende selbst nannte. Die beiden letzten Wege decken bereinigte Gewinnbasen ab (Tritax 0,144 zu 0,089).
  Grenze: Liegt das neue Jahres-Ist zufällig auf 0,5 % beim alten, bliebe ein Weiterrücken unbemerkt.
Der Ersatz ist gekennzeichnet (geschaeftsjahr_ersatz); latest_fiscal_end bleibt leer, weil es eine Aussage des Anbieters ist.
"""
import datetime as dt
import math

import yahoo_bestaetigung as BESTAETIGUNG

METHODE = 'geschaeftsjahr_abschluss_v1'
VORJAHR_TOLERANZ = 0.005
OFFEN = 'Geschaeftsjahresende fehlt oder widerspruechlich'
BLOECKE = {'estimates': ('year_ago_eps', 'eps_trailing'), 'revenue_estimates': ('year_ago_revenue', 'revenue')}


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _jahr_spaeter(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:   # 29. Februar
        return d.replace(year=d.year + n, day=28)


def beide_daten_fehlen(info):
    return not (info or {}).get('nextFiscalYearEnd') and not (info or {}).get('lastFiscalYearEnd')


def _abschluss_aktuell(data):
    heute = data.get('retrieved_at')
    if not heute:
        return False
    if data.get('annual_retrieved_at') == heute:
        return True
    return BESTAETIGUNG.gueltig(data) is not None and data['annual_bestaetigung'].get('bestaetigt_am') == heute


def _werte_grund(name, p0, p1):
    """Dieselben Wertprüfungen wie consensus_estimates und revenue_estimates; None, wenn alles passt."""
    if name == 'estimates':
        return None if _zahl(p0.get('avg')) and _zahl(p1.get('avg')) else 'Konsens fuer laufendes oder naechstes Geschaeftsjahr fehlt'
    if not (_zahl(p0.get('revenue_avg')) and _zahl(p1.get('revenue_avg'))):
        return 'Umsatzkonsens fuer laufendes oder naechstes Geschaeftsjahr fehlt'
    for p in (p0, p1):
        m, t, h = (p.get(k) for k in ('revenue_avg', 'revenue_low', 'revenue_high'))
        if any(v is not None and v <= 0 for v in (m, t, h)):
            return 'Umsatzkonsens nicht positiv'
        if t is not None and h is not None and not t <= m <= h:
            return 'Umsatzkonsens: Mittel ausserhalb von tief bis hoch'
    return None


def _vorjahr_beleg(b, alt, a, name, e0):
    """Nachweis, dass die Schätzung nach dem Jahresende noch das Jahr bis e0 meint, sonst None."""
    vorjahr, feld = BLOECKE[name]
    v = b['periods']['0y'].get(vorjahr)
    if not _zahl(v):
        return None
    w = (a.get('fields') or {}).get(feld)
    if b.get('currency') == a.get('currency') and _zahl(w) and BESTAETIGUNG.gleich(v, w, VORJAHR_TOLERANZ):
        return {'art': 'abschluss', 'wert': w}
    if not isinstance(alt, dict) or alt.get('method') != b.get('method') or alt.get('currency') != b.get('currency'):
        return None
    frueher = ((alt.get('geschaeftsjahr_ersatz') or {}).get('vorjahr_beleg')) or {}
    if frueher.get('art') in ('vor_jahresende', 'anbieterdatum') and frueher.get('jahresende') == e0.isoformat():
        beleg = frueher   # ursprünglicher Nachweis wird weitergeführt, nicht erneuert
    else:
        p = (alt.get('periods') or {}).get('0y') or {}
        stand = str(alt.get('as_of'))[:10]
        try:
            vor_ende = dt.date.fromisoformat(stand) <= e0
        except ValueError:
            return None
        if vor_ende:
            art = 'vor_jahresende'
        elif p.get('fiscal_end') == e0.isoformat() and not alt.get('geschaeftsjahr_ersatz'):
            art = 'anbieterdatum'
        else:
            return None
        beleg = {'art': art, 'wert': p.get(vorjahr), 'stand': stand, 'jahresende': e0.isoformat()}
    return beleg if _zahl(beleg.get('wert')) and BESTAETIGUNG.gleich(v, beleg['wert'], VORJAHR_TOLERANZ) else None


def einsetzen(data, old=None):
    """Ergänzt die Daten in beiden Blöcken. Nur mit data['geschaeftsjahr_fehlt'] (beide Anbieterdaten fehlen, vom Abruf gesetzt)."""
    if data.pop('geschaeftsjahr_fehlt', None) is not True:
        return data
    a = data.get('annual') or {}
    try:
        ende = dt.date.fromisoformat(str(a.get('end'))[:10])
        heute = dt.datetime.fromisoformat(str(data.get('retrieved_at')).replace('Z', '+00:00')).date()
    except ValueError:
        return data
    if a.get('period_type') != 'annual' or ende >= heute or not _abschluss_aktuell(data):
        return data
    e0, e1 = _jahr_spaeter(ende, 1), _jahr_spaeter(ende, 2)
    for name in BLOECKE:
        b = data.get(name)
        if not isinstance(b, dict) or b.get('usable') or b.get('reason') != OFFEN:
            continue
        p0, p1 = ((b.get('periods') or {}).get(k) for k in ('0y', '+1y'))
        if not p0 or not p1 or p0.get('fiscal_end') or p1.get('fiscal_end'):
            continue
        beleg = None
        if e0 < heute:
            beleg = _vorjahr_beleg(b, (old or {}).get(name) if (old or {}).get('symbol') == data.get('symbol') else None, a, name, e0)
            if beleg is None:
                b['reason'] = 'Geschaeftsjahresende fehlt; Abschluss als Ersatz nicht eindeutig (Jahr schon beendet, Vorjahreswert passt nicht)'
                continue
        grund = _werte_grund(name, p0, p1)
        if grund:
            b['reason'] = grund
            continue
        p0['fiscal_end'], p1['fiscal_end'] = e0.isoformat(), e1.isoformat()
        b['usable'], b['reason'] = True, None
        b['geschaeftsjahr_ersatz'] = {
            'methode': METHODE, 'abschluss_ende': ende.isoformat(), 'quelle': a.get('source'), 'abruf': data['retrieved_at'], 'vorjahr_beleg': beleg, 'scoreContribution': 0,
            'hinweis': f'Geschäftsjahresende der Schätzung aus dem Jahresabschluss {ende.isoformat()} abgeleitet: Yahoo nennt derzeit keines'}
    return data
