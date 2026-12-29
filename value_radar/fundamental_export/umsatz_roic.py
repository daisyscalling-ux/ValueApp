"""Jahresumsatz aus ROIC als Zweitquelle für US-Titel (umsatz_roic_jahr_v1, seit 29.12.2026, P97, Entscheidung des Nutzers).

Befund: Bei einigen US-Titeln nennt die SEC-Datenschnittstelle nur einen Teil des Umsatzes oder grenzt ihn anders ab (Camden 13 Mio.
statt 1,57 Mrd. $). umsatz_ersatz_gesamtumsatz_v1 braucht dafür den Yahoo-Umsatz, den Yahoo seit Dezember 2026 nicht mehr liefert.

Alles nötig, sonst bleibt der SEC-Umsatz:
- SEC-Jahresabschluss in USD; ROIC-Archiv mit gleicher Notierung, ISIN und Währung, zuletzt vor höchstens ARCHIV_TAGE geliefert.
- Der SEC-Umsatz weicht um mehr als SCHWELLE vom ROIC-Jahreswert ab (Stichtag ±STICHTAG_TAGE).
- Die vier ROIC-Quartale des Geschäftsjahres sind lückenlos, ihre Summe trifft den ROIC-Jahreswert auf SUMME und den
  SEC-Jahresgewinn auf GEWINN.
- Mindestens YAHOO_MIN dieser Quartale liefert auch Yahoo, und alle davon treffen auf YAHOO.
Folge: Umsatz aus ROIC, Wachstum aus den beiden ROIC-Jahreswerten (ohne Vorjahr offen). Gewinn, EPS und Bilanz bleiben SEC.
Der Ersatz wird bei jedem Lauf neu belegt; `ohne_ersatz` stellt vorher den SEC-Wert wieder her.
Ein Ersatz mit dem Yahoo-Jahreswert (umsatz_ersatz_gesamtumsatz_v1) hat Vorrang.
"""
import copy
import datetime as dt
import hashlib
import json
import math
import re

METHODE = 'umsatz_roic_jahr_v1'
SCHWELLE = 0.10
SUMME = 0.01
GEWINN = 0.001
YAHOO = 0.02
YAHOO_MIN = 2
STICHTAG_TAGE = 7
ARCHIV_TAGE = 30
QUARTAL_ABSTAND = (75, 110)
JAHR_ABSTAND = (350, 380)
QUELLE = 'ROIC enterprise-value (Jahreszeilen)'
QUELL_URL = 'https://www.roic.ai/api/docs/valuation/enterprise-value'
GRUND = ('SEC-Umsatz weicht um mehr als 10 % vom Jahresumsatz bei ROIC ab (Teilumsatz oder andere Abgrenzung); vier ROIC-Quartale '
         'treffen Jahresumsatz und SEC-Gewinn, Yahoo bestätigt die Quartale')


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _tag(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _abstand(a, b):
    x, y = _tag(a), _tag(b)
    return (y - x).days if x and y else None


def _nahe(a, b):
    d = _abstand(a, b)
    return d is not None and abs(d) <= STICHTAG_TAGE


def _geschaeftsjahr(quartale, ende):
    """Die vier lückenlosen Quartale bis zum Stichtag, sonst None."""
    q = sorted((x for x in quartale or [] if _tag(x.get('quarter_end'))), key=lambda x: x['quarter_end'])
    i = next((i for i, x in enumerate(q) if _nahe(x['quarter_end'], ende)), -1)
    if i < 3:
        return None
    v = q[i - 3:i + 1]
    if any(not QUARTAL_ABSTAND[0] <= _abstand(x['quarter_end'], y['quarter_end']) <= QUARTAL_ABSTAND[1] for x, y in zip(v, v[1:])):
        return None
    return v if all(_zahl(x.get('revenue')) and _zahl(x.get('net_income')) for x in v) else None


def ohne_ersatz(data):
    """SEC-Umsatz und SEC-Wachstum wiederherstellen (Kopie, wenn etwas zu tun ist)."""
    q = (((data or {}).get('annual') or {}).get('field_sources') or {}).get('revenue') or {}
    if q.get('derivation') != METHODE:
        return data
    data = copy.deepcopy(data)
    a = data['annual']
    fs = a['field_sources']
    a['fields']['revenue'] = q['ersetzter_wert']
    for k, w in (('revenue', q.get('sec_quelle')), ('revenue_growth', q.get('sec_wachstum_quelle'))):
        if w:
            fs[k] = w
        else:
            fs.pop(k, None)
    if _zahl(q.get('ersetztes_wachstum')):
        a['fields']['revenue_growth'] = q['ersetztes_wachstum']
    else:
        a['fields'].pop('revenue_growth', None)
    return data


def belegen(data, archiv, isin, heute):
    """Quellenangabe des Ersatzes mit allen Belegzahlen oder None."""
    a = data.get('annual') or {}
    f, g, s = a.get('fields') or {}, data.get('quartal_guv') or {}, data.get('symbol')
    ident = (archiv or {}).get('inputIdentity') or {}
    q = (a.get('field_sources') or {}).get('revenue') or {}
    if not str(a.get('source')).startswith('SEC companyfacts') or a.get('currency') != 'USD' or q.get('derivation') is not None:
        return None
    if not isin or (ident.get('listing_symbol'), ident.get('isin'), ident.get('currency')) != (s, isin, 'USD'):
        return None
    sec, ni = f.get('revenue'), f.get('net_income')
    if not _zahl(sec) or sec <= 0 or not _zahl(ni) or ni == 0:
        return None
    if not g.get('usable') or g.get('currency') != 'USD':
        return None
    jahre = {e: (j.get('werte') or {}).get('ttm_net_sales') for e, j in (archiv.get('jahre') or {}).items()
             if j.get('waehrung') == 'USD' and _abstand(j.get('zuletzt'), heute) is not None and 0 <= _abstand(j['zuletzt'], heute) <= ARCHIV_TAGE}
    jahre = {e: w for e, w in jahre.items() if _zahl(w) and w > 0}
    ende = [e for e in jahre if _nahe(e, a.get('end'))]
    if len(ende) != 1:
        return None
    ende = ende[0]
    neu = jahre[ende]
    if abs(sec / neu - 1) <= SCHWELLE:
        return None
    v = _geschaeftsjahr(g.get('quartale'), a.get('end'))
    if not v:
        return None
    summe, gewinn = sum(x['revenue'] for x in v), sum(x['net_income'] for x in v)
    if abs(summe / neu - 1) > SUMME or abs(gewinn - ni) > GEWINN * abs(ni):
        return None
    ist = data.get('quartal_ist') or {}
    yahoo = [{'end': x['quarter_end'], 'roic': x['revenue'], 'yahoo': y['revenue']} for x in v for y in ist.get('quartale') or []
             if _zahl(y.get('revenue')) and y['revenue'] > 0 and _nahe(y.get('quarter_end'), x['quarter_end'])]
    if ist.get('currency') not in (None, 'USD') or len(yahoo) < YAHOO_MIN or any(abs(y['roic'] / y['yahoo'] - 1) > YAHOO for y in yahoo):
        return None
    vor = [e for e in jahre if JAHR_ABSTAND[0] <= _abstand(e, ende) <= JAHR_ABSTAND[1]]
    vor = vor[0] if len(vor) == 1 else None
    werte = {e: jahre[e] for e in (ende, vor) if e}
    return {'derivation': METHODE, 'source': QUELLE, 'source_url': QUELL_URL, 'end': a['end'], 'quelle_stichtag': ende, 'currency': 'USD',
            'retrieved_at': archiv['jahre'][ende]['zuletzt'], 'sha256': hashlib.sha256(json.dumps(werte, sort_keys=True).encode()).hexdigest(),
            'inputIdentity': {'listing_symbol': s, 'isin': isin, 'currency': 'USD'}, 'matched_fields': ['net_income'],
            'ersetzter_wert': sec, 'ersetzte_quelle': a['source'], 'abweichung': round(sec / neu - 1, 4), 'wert': neu,
            'beleg': {'quartalssumme': summe, 'quartalsgewinn': gewinn, 'yahoo_quartale': yahoo, 'vorjahr_end': vor, 'vorjahr': jahre.get(vor)},
            'grund': GRUND}


def einsetzen(data, archiv, isin, heute):
    """Ersatz neu belegen und einsetzen; ohne Beleg gilt der SEC-Umsatz."""
    data = ohne_ersatz(data)
    q = belegen(data, archiv, isin, heute)
    if not q:
        return data
    a = data['annual']
    f, fs = a['fields'], a.setdefault('field_sources', {})
    q['ersetztes_wachstum'] = f.get('revenue_growth')
    q['sec_quelle'], q['sec_wachstum_quelle'] = fs.get('revenue'), fs.get('revenue_growth')
    f['revenue'], fs['revenue'] = q['wert'], q
    vor = q['beleg']['vorjahr']
    if vor:
        f['revenue_growth'] = q['wert'] / vor - 1
        fs['revenue_growth'] = {k: q[k] for k in ('derivation', 'source', 'source_url', 'end', 'currency', 'retrieved_at', 'sha256')} \
            | {'prior_end': q['beleg']['vorjahr_end'], 'grund': 'Umsatzwachstum zum ersetzten Umsatz'}
    else:
        f.pop('revenue_growth', None)
        fs.pop('revenue_growth', None)
    return data


def archiv_laden(ordner, symbol):
    pfad = ordner / (re.sub(r'[^A-Za-z0-9._-]', '_', symbol or '') + '.json')
    try:
        doc = json.loads(pfad.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return doc if doc.get('method') == 'roic_annual_archive_v1' else None
