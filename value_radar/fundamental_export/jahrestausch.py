"""Vertauschte Geschäftsjahre bei japanischen Titeln (jahrestausch_edinet_v1, seit 22.12.2026, P47).

Befund 22.12.2026 (416 Jahrespaare japanischer Titel gegen EDINET, dazu Sompo mit Wechsel des Rechnungslegungsstandards): Bei
Mitsubishi Heavy, JPX und Sompo führen Yahoo und ROIC die Erfolgsrechnung des Geschäftsjahres bis März 2026 unter März 2025 und
umgekehrt. Der Gewinn passt über Kreuz auf den Yen genau zu EDINET. Bilanz und Cashflow stehen richtig. Das letzte Quartal beider
Jahre rechnet der Anbieter offenbar als Jahr minus neun Monate; es ist damit ebenfalls falsch (Sompo: −275 Mrd. ¥ im Quartal bis März 2026).
gewinn_edinet_v1 berichtigte bisher nur Gewinn und EPS, Umsatz und EBIT blieben die des falschen Jahres.

Beleg (alles nötig, sonst bleibt alles, wie es ist):
- TSE-Notierung, JPY, gleiche ISIN wie im EDINET-Bestand, EDINET-Bericht zum Stichtag des Abschlusses.
- ROIC-Zeile des Vorjahres: Gewinn = EDINET-Gewinn des Abschlussjahres (GEWINN_GLEICH), EPS auf EPS_TOLERANZ gleich.
- ROIC-Zeile des Abschlussjahres: Gewinn weicht mehr als VERSCHIEDEN vom EDINET-Gewinn ab.
- Kennt EDINET auch das Vorjahr im selben Standard, passt dessen Gewinn zur ROIC-Zeile des Abschlussjahres.
- Der Umsatz des Abschlusses ist der einer der beiden ROIC-Zeilen.
Folge:
- Abschluss: Umsatz, Rohertrag, EBIT, Zinsaufwand aus der über Kreuz belegten Zeile, Wachstum neu. EBITDA und Zinsergebnis bleiben
  offen (Mischung beider Jahre). Gewinn und EPS bleiben die aus EDINET.
- Reihe je Aktie: Gewinn und EPS beider Jahre berichtigt.
- Quartal zum Stichtag beider Jahre offen (Umsatz, EBIT, Gewinn), nicht neu berechnet.
Grenze: Der Umsatz ist nicht selbst aus EDINET belegt, nur über den Gewinn und das EPS derselben Zeile.
Verzerrung: Die Regel wirkt in beide Richtungen (hier steigt der Gewinn, im umgekehrten Fall fällt er).
"""
import datetime as dt
import math

import eps_zweitquelle as Z

METHODE = 'jahrestausch_edinet_v1'
GEWINN_GLEICH = 0.001
EPS_TOLERANZ = 0.02
VERSCHIEDEN = 0.02
ZEILE = {'revenue': 'is_sales_revenue_turnover', 'gross_profit': 'is_gross_profit', 'ebit': 'is_oper_income',
         'interest_expense': 'is_int_expense', 'net_income': 'is_net_income', 'eps_trailing': 'diluted_eps'}
AUS_ZEILE = ('revenue', 'gross_profit', 'ebit', 'interest_expense')
OFFEN = ('ebitda', 'net_interest_income')
QUELLE = 'ROIC v3 annual income statement'
QUELL_URL = 'https://www.roic.ai/api/docs/financial-statements/income-statement'


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _nah(a, b, tol):
    return _zahl(a) and _zahl(b) and abs(a - b) <= tol * max(abs(a), abs(b))


def _tag(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _zeile(zeilen, ziel):
    t = [z for z in zeilen or [] if isinstance(z, dict) and z.get('period_type', 'annual') == 'annual' and z.get('currency') == 'JPY'
         and _tag(z.get('period_end_date')) == ziel]
    return {k: (t[0].get(v) if _zahl(t[0].get(v)) else None) for k, v in ZEILE.items()} if len(t) == 1 else None


def _bericht(eintrag, ende):
    """(Bericht, Jahr) des jüngsten EDINET-Berichts zum Stichtag."""
    t = [(b, j) for b in eintrag.get('berichte') or [] for j in b.get('jahre') or [] if j.get('end') == str(ende)]
    return max(t, key=lambda x: str(x[0].get('submitDateTime', ''))) if t else (None, None)


def kandidat(data):
    a = data.get('annual') or {}
    q = (a.get('field_sources') or {}).get('net_income') or {}
    return str(data.get('symbol') or '').startswith('TSE:') and a.get('currency') == 'JPY' and q.get('derivation') == Z.GEWINN_METHODE \
        and _zahl(q.get('ersetzter_wert'))


def belegen(data, edinet, zeilen, isin, jetzt):
    """Beleg oder None."""
    a, s = data['annual'], data['symbol']
    e = ((edinet or {}).get('stocks') or {}).get(s) or {}
    ident = e.get('inputIdentity') or {}
    ende = _tag(a.get('end'))
    if not ende or not isin or ident.get('listing_symbol') != s or ident.get('isin') != isin:
        return None
    try:
        vor = ende.replace(year=ende.year - 1)
    except ValueError:   # 29. Februar
        vor = dt.date(ende.year - 1, 2, 28)
    if vor.month == 2 and (vor + dt.timedelta(days=1)).month == 2:
        vor += dt.timedelta(days=1)
    neu, alt = _zeile(zeilen, ende), _zeile(zeilen, vor)
    b, j = _bericht(e, ende)
    if not neu or not alt or not b:
        return None
    ni = (j.get('fields') or {}).get('net_income')
    eps, _ = Z.edinet_eps(edinet, s, str(ende), data.get('splits'))
    if not _nah(alt['net_income'], ni, GEWINN_GLEICH) or not _nah(alt['eps_trailing'], eps, EPS_TOLERANZ) \
            or not _zahl(neu['net_income']) or _nah(neu['net_income'], ni, VERSCHIEDEN):
        return None
    _, jv = _bericht(e, vor)
    ni_vor = (jv.get('fields') or {}).get('net_income') if jv and jv.get('standard') == j.get('standard') else None
    if _zahl(ni_vor) and not _nah(neu['net_income'], ni_vor, GEWINN_GLEICH):
        return None
    eps_vor = Z.edinet_eps(edinet, s, str(vor), data.get('splits'))[0] if _zahl(ni_vor) else None
    umsatz = (a.get('fields') or {}).get('revenue')
    if not all(_zahl(z['revenue']) and z['revenue'] > 0 for z in (neu, alt)) or not any(_nah(umsatz, z['revenue'], 0.005) for z in (neu, alt)):
        return None
    return {'methode': METHODE, 'end': str(ende), 'vorjahr_end': str(vor), 'waehrung': 'JPY', 'geprueft_am': jetzt,
            'inputIdentity': {'listing_symbol': s, 'isin': isin},
            'edinet': {'net_income': ni, 'eps': eps, 'vorjahr_net_income': ni_vor if _zahl(ni_vor) else None, 'vorjahr_eps': eps_vor if _zahl(eps_vor) else None,
                       'docID': b.get('docID'), 'sha256': b.get('fileSha256'), 'source_url': e.get('source_url')},
            'anbieter': {'source': QUELLE, 'source_url': QUELL_URL, 'zeile_end': neu, 'zeile_vorjahr': alt}, 'scoreContribution': 0,
            'hinweis': f"Geschäftsjahre beim Anbieter vertauscht: Die Erfolgsrechnung unter {vor} gehört laut EDINET-Bericht {b.get('docID')} "
                       f"(Gewinn und EPS gleich) zum Geschäftsjahr bis {ende}. Umsatz, EBIT und Zinsaufwand von dort übernommen, EBITDA offen."}


def abschluss(data, alt, edinet, zeilen_holen, isin, jetzt):
    """Beleg neu prüfen und den Abschluss berichtigen. Ohne ROIC-Antwort gilt der Beleg des Vorstands zum selben Stichtag."""
    vorher = data.pop('jahrestausch', None) or (alt or {}).get('jahrestausch')
    if not kandidat(data):
        return data
    a = data['annual']
    try:
        zeilen = zeilen_holen(data['symbol'])
    except Exception:
        zeilen = None
    if zeilen:
        beleg = belegen(data, edinet, zeilen, isin, jetzt)
    else:
        i = (vorher or {}).get('inputIdentity') or {}
        beleg = vorher if vorher and vorher.get('methode') == METHODE and vorher.get('end') == a.get('end') \
            and (i.get('listing_symbol'), i.get('isin')) == (data['symbol'], isin) else None
    return einsetzen(data, beleg)


def einsetzen(data, beleg):
    if not beleg:
        return data
    data['jahrestausch'] = beleg
    a = data['annual']
    f, q = a['fields'], a.setdefault('field_sources', {})
    neu, alt = beleg['anbieter']['zeile_end'], beleg['anbieter']['zeile_vorjahr']
    h = {'derivation': METHODE, 'source': QUELLE, 'source_url': QUELL_URL, 'end': beleg['end'], 'zeile': beleg['vorjahr_end'],
         'currency': 'JPY', 'docID': beleg['edinet']['docID'], 'sha256': beleg['edinet']['sha256']}
    for k in AUS_ZEILE:
        f[k] = float(alt[k]) if _zahl(alt[k]) else None
        q[k] = {**h, 'ersetzter_wert': neu[k]}
    for k in OFFEN:
        f[k] = None
        q.pop(k, None)
    f['revenue_growth'] = alt['revenue'] / neu['revenue'] - 1
    q['revenue_growth'] = dict(h)
    data['issues'] = [i for i in data.get('issues', []) if not i.startswith('Geschäftsjahre beim Anbieter vertauscht')] + [beleg['hinweis']]
    return data


def _nahe(q, ende):
    x, y = _tag(q.get('quarter_end')), _tag(ende)
    return x is not None and abs((x - y).days) <= 7


def reihen(data):
    """Reihe je Aktie und Schlussquartale berichtigen (nach Archiv, Split-Basis und Quartalsblöcken)."""
    b = data.get('jahrestausch')
    if not b:
        return data
    e, neu = b['edinet'], b['anbieter']['zeile_end']
    # Vorjahr: EDINET, sonst (Standardwechsel) die über Kreuz belegte Anbieterzeile.
    werte = {b['end']: (e['net_income'], e['eps']),
             b['vorjahr_end']: (e['vorjahr_net_income'], e['vorjahr_eps']) if _zahl(e['vorjahr_net_income']) else (neu['net_income'], neu['eps_trailing'])}
    for j in ((data.get('per_share') or {}).get('jahre') or []):
        if j.get('end') not in werte or j.get('herkunft') not in (None, 'yahoo', 'archiv') or j.get('currency') != 'JPY':
            continue
        for k, w in zip(('net_income', 'eps_diluted'), werte[j['end']]):
            if not _zahl(w) or _nah(j['fields'].get(k), w, GEWINN_GLEICH):
                continue
            j['feld_quellen'] = {**(j.get('feld_quellen') or {}), k: {'derivation': METHODE, 'docID': e['docID'], 'ersetzter_wert': j['fields'].get(k)}}
            j['fields'][k] = float(w)
    for block, felder in (('quartal_ist', ('revenue', 'ebit', 'net_income_common', 'eps_diluted')), ('quartal_guv', ('revenue', 'ebit', 'net_income', 'eps_diluted'))):
        for x in ((data.get(block) or {}).get('quartale') or []):
            if _nahe(x, b['end']) or _nahe(x, b['vorjahr_end']):
                for k in felder:
                    if k in x:
                        x[k] = None
                x['offen_grund'] = f'{METHODE}: Schlussquartal aus dem vertauschten Jahr abgeleitet'
    return data
