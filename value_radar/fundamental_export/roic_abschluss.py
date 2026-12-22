"""ROIC-Jahresabschluss als gekennzeichneter Lückenfüller für neue Geschäftsjahre (roic_abschluss_v1, seit 22.12.2026, P36).

Anlass: Yahoo füllt neue Geschäftsjahre seit Dezember 2026 kaum noch (YAHOO_ABSCHLUSS.md). Der gespeicherte Abschluss veraltet dann,
Buchwert je Aktie und eigene Schätzung entfallen. ROIC hat das neue Jahr meist vollständig.
Entscheidungen des Nutzers (22.12.2026): „ROIC messen“, dann „Beides bauen“ und „nur belegtes EPS“.

Der Block `annual_roic` steht NEBEN `annual`; der gespeicherte Yahoo-Abschluss bleibt unverändert und dient als Beleg. Die App rechnet
alle Prüfungen beim Lesen neu (src/lib/roic-abschluss.ts) und setzt den Block erst dann an die Stelle des Vorjahres.

Bedingungen (alles nötig, sonst `usable: false` mit Grund):
- Yahoo selbst nennt ein neueres Geschäftsjahresende als der gespeicherte Yahoo-Abschluss. Hat Yahoo das Jahr, gibt es keinen Block.
- ISIN der ROIC-Notierung gleich der des Universums, gleiche Berichtswährung in allen Zeilen, Zeile genau zum neuen Geschäftsjahr.
- Vorjahresprobe: sechs Kernfelder der ROIC-Zeile des Vorjahres auf PROBE_TOLERANZ gleich dem gespeicherten Yahoo-Abschluss.
- Alle sechs Kernfelder des neuen Jahres vorhanden, Umsatz und Schulden größer 0 (ROIC schreibt fehlende Schulden als 0).
- Japan: Gewinn auf EDINET_TOLERANZ gleich dem EDINET-Bericht zum selben Stichtag (sonst bliebe ein Jahrestausch wie in P47 unbemerkt).
EPS nur belegt: Japan aus EDINET; sonst ROIC, wenn das ROIC-EPS im Vorjahr auf EPS_TOLERANZ gleich dem gespeicherten war oder, falls dort kein
unabhängiges EPS steht, der Titel auf der geltenden Freigabeliste ist. Sonst bleibt das EPS offen.
Grenzen: Yahoo und ROIC haben vermutlich dieselbe Vorquelle; die Probe zeigt gleiche Abgrenzung, keinen unabhängigen Nachweis.
Der Beleg reicht genau ein Jahr zurück. Ohne neuen Yahoo-Abschluss braucht das übernächste Geschäftsjahr eine eigene Regel.
"""
import datetime as dt
import hashlib
import json
import math

import aktien_einheit as AKTIEN_EINHEIT
import eps_pruefung as EPS_PRUEFUNG
import eps_zweitquelle as Z
import split_basis as SPLIT_BASIS

METHODE = 'roic_abschluss_v1'
QUELLE = 'ROIC v3 annual statements'
QUELL_URL = 'https://www.roic.ai/api/docs/financial-statements/income-statement'
YAHOO = 'Yahoo annual statements'
KERN = ('revenue', 'net_income', 'equity', 'total_debt', 'cash', 'operating_cashflow')
PROBE_TOLERANZ = 0.01
EPS_TOLERANZ = 0.01
EDINET_TOLERANZ = 0.02
NEUERES_GJ_TAGE = 35      # wie yahoo_annual() und App
STICHTAG_TAGE = 7         # 52/53-Wochen-Jahre: ROIC führt das Monatsende
NEU_TAGE = 4              # nutzbarer Block: erst danach neuer Abruf; die App nimmt ihn wie jeden Abschluss 7 Tage
WARTE_TAGE = 2            # noch unvollständig: frühestens dann neuer Versuch
MAX_ALTER_TAGE = 460


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _z(v):
    return float(v) if _zahl(v) else None


def _tag(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def nah(a, b, tol):
    return _zahl(a) and _zahl(b) and abs(a - b) <= tol * max(abs(a), abs(b))


def kandidat(data, jetzt):
    """True, wenn Yahoo ein neueres Geschäftsjahr nennt als der gespeicherte Yahoo-Abschluss."""
    a = data.get('annual') or {}
    ende, neu = _tag(a.get('end')), _tag(data.get('latest_fiscal_end'))
    return a.get('source') == YAHOO and a.get('period_type') == 'annual' and bool(ende and neu) \
        and (neu - ende).days > NEUERES_GJ_TAGE and neu <= jetzt.date()


def _zeile(zeilen, ziel, tage, symbol):
    t = [z for z in zeilen or [] if isinstance(z, dict) and str(z.get('period_type')) == 'annual' and z.get('symbol') == symbol
         and _tag(z.get('period_end_date')) and abs((_tag(z['period_end_date']) - ziel).days) <= tage]
    return t[0] if len(t) == 1 else None


def felder(i, c, e, b=None):
    """Abschlussfelder aus den ROIC-Zeilen eines Stichtags (Feldzuordnung laut Messung in YAHOO_ABSCHLUSS.md)."""
    schulden, minder, kapital = _z(e.get('short_and_long_term_debt')), _z(e.get('bs_minority_noncontrolling_interest')), _z(e.get('bs_tot_cap'))
    eigen = None if schulden is None or kapital is None else kapital - schulden - (minder or 0)
    capex = _z(c.get('cf_cap_expenditures'))
    return {'revenue': _z(i.get('is_sales_revenue_turnover')), 'net_income': _z(i.get('is_net_income')), 'eps_trailing': _z(i.get('diluted_eps')),
            'gross_profit': _z(i.get('is_gross_profit')), 'ebit': _z(i.get('is_oper_income')), 'weighted_shares': _z(i.get('is_sh_for_diluted_eps')),
            'interest_expense': _z(i.get('is_int_expense')), 'operating_cashflow': _z(c.get('cf_cash_from_oper')),
            'capex': capex if capex is not None and capex <= 0 else None, 'total_debt': schulden,
            'cash': _z(e.get('bs_cash_near_cash_item')), 'equity': eigen, 'total_assets': _z((b or {}).get('bs_tot_asset'))}


def _offen(symbol, isin, jetzt, grund, ende=None):
    return {'methode': METHODE, 'usable': False, 'grund': grund, 'end': ende, 'as_of': jetzt.isoformat(),
            'inputIdentity': {'listing_symbol': symbol, 'isin': isin}, 'scoreContribution': 0}


def _edinet_gewinn(edinet, symbol, isin, ende):
    e = ((edinet or {}).get('stocks') or {}).get(symbol) or {}
    i = e.get('inputIdentity') or {}
    if i.get('listing_symbol') != symbol or i.get('isin') != isin:
        return None
    t = [(b, j) for b in e.get('berichte') or [] for j in b.get('jahre') or [] if j.get('end') == str(ende)]
    if not t:
        return None
    b, j = max(t, key=lambda x: str(x[0].get('submitDateTime', '')))
    w = (j.get('fields') or {}).get('net_income')
    return {'net_income': w, 'docID': b.get('docID'), 'sha256': b.get('fileSha256'), 'source_url': e.get('source_url')} if _zahl(w) else None


def block_bauen(data, isin, aufl, roh, edinet=None, freigabe=None, jetzt=None):
    """Block aus den ROIC-Jahreszeilen roh = {income, cashflow, enterprise_value, balance}. Immer mit usable und ggf. grund."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    s, a = data['symbol'], data['annual']
    vor, soll = _tag(a['end']), _tag(data['latest_fiscal_end'])
    nein = lambda g, ende=None: _offen(s, isin, jetzt, g, ende)
    if not isin:
        return nein('ISIN der Notierung fehlt')
    if not aufl or not aufl.get('symbol'):
        return nein('ROIC: keine eindeutige Notierung')
    if aufl.get('isin') != isin:
        return nein(f"ROIC: ISIN {aufl.get('isin')} statt {isin}")
    if not 350 <= (soll - vor).days <= 380:
        return nein(f'Gespeicherter Abschluss {vor} ist nicht das Vorjahr von {soll}: Vorjahresprobe nicht möglich')
    teile = ('income', 'cashflow', 'enterprise_value')
    neu = {k: _zeile(roh.get(k), soll, STICHTAG_TAGE, aufl['symbol']) for k in teile}
    alt = {k: _zeile(roh.get(k), vor, STICHTAG_TAGE, aufl['symbol']) for k in teile}
    if not neu['income']:
        return nein(f'ROIC: Geschäftsjahr bis {soll} noch nicht vorhanden')
    ende = str(neu['income']['period_end_date'])[:10]
    if any(z and str(z['period_end_date'])[:10] != ende for z in neu.values()):
        return nein('ROIC: Stichtage der Tabellen verschieden', ende)
    if not 0 <= (jetzt.date() - _tag(ende)).days <= MAX_ALTER_TAGE:
        return nein('ROIC: Stichtag außerhalb des Zeitfensters', ende)
    if any(z and z.get('currency') != a.get('currency') for z in (*neu.values(), *alt.values())):
        return nein('ROIC: andere Währung als der gespeicherte Abschluss', ende)
    if any(z and z.get('fx_applied') not in (False, None) for z in (*neu.values(), *alt.values())):
        return nein('ROIC: umgerechnete Werte', ende)
    bilanz = _zeile(roh.get('balance'), _tag(ende), 0, aufl['symbol'])
    if bilanz and bilanz.get('currency') != a.get('currency'):
        bilanz = None
    f = felder(*(neu[k] or {} for k in teile), bilanz)
    fehlt = [k for k in KERN if f[k] is None]
    if fehlt:
        return nein('ROIC: neues Geschäftsjahr unvollständig (' + ', '.join(fehlt) + ')', ende)
    if f['revenue'] <= 0 or f['total_debt'] <= 0:
        return nein('ROIC: Umsatz oder Schulden mit 0 gemeldet, nicht von „fehlt“ zu unterscheiden', ende)
    p, g = felder(*(alt[k] or {} for k in teile)), a.get('fields') or {}
    unklar = [k for k in KERN if p[k] is None or not _zahl(g.get(k))]
    if unklar:
        return nein('Vorjahresprobe nicht möglich (' + ', '.join(unklar) + ')', ende)
    ab = [k for k in KERN if not nah(p[k], g[k], PROBE_TOLERANZ)]
    if ab:
        return nein('Vorjahresprobe nicht bestanden (' + ', '.join(ab) + ')', ende)
    japan = s.startswith('TSE:')
    amt = _edinet_gewinn(edinet, s, isin, ende) if japan else None
    if japan and not amt:
        return nein(f'EDINET-Bericht zum {ende} fehlt', ende)
    if japan and not nah(f['net_income'], amt['net_income'], EDINET_TOLERANZ):
        return nein('Gewinn weicht vom EDINET-Bericht ab', ende)
    f['revenue_growth'] = f['revenue'] / p['revenue'] - 1 if p['revenue'] > 0 else None
    # EPS nur belegt
    q = {k: {'source': QUELLE, 'source_url': QUELL_URL, 'end': ende, 'currency': a['currency'], 'derivation': METHODE} for k in f if f[k] is not None}
    qa = (a.get('field_sources') or {}).get('eps_trailing') or {}
    vor_eps = g.get('eps_trailing') if _zahl(g.get('eps_trailing')) and qa.get('derivation') != Z.ROIC_METHODE else None
    if japan:
        w, herkunft = Z.edinet_eps(edinet, s, ende, data.get('splits'), isin, f['net_income'])
        f['eps_trailing'] = w
        beleg = {'art': 'edinet', 'docID': herkunft['docID']} if w is not None else {'art': None, 'grund': herkunft}
        if w is not None:
            q['eps_trailing'] = {**herkunft, 'currency': a['currency']}
    elif f['eps_trailing'] is None:
        beleg = {'art': None, 'grund': 'ROIC: verwässertes EPS fehlt'}
    elif vor_eps is not None:
        ok = nah(p['eps_trailing'], vor_eps, EPS_TOLERANZ)
        beleg = {'art': 'vorjahr'} if ok else {'art': None, 'grund': 'ROIC-EPS wich im Vorjahr um mehr als 1 % vom Abschluss ab'}
    else:
        freigabe = freigabe if freigabe is not None else Z.freigabe_laden()
        ok, info = Z.freigegeben(s, freigabe, jetzt.date().isoformat())
        beleg = {'art': 'freigabe', 'messjahr': info.get('end'), 'abweichung': info.get('abweichung'), 'review_expires': freigabe.get('review_expires')} if ok else {'art': None, 'grund': info}
    if beleg['art'] is None:
        f['eps_trailing'] = None
        q.pop('eps_trailing', None)
    neues = {'end': ende, 'period_type': 'annual', 'currency': a['currency'], 'source': QUELLE, 'source_url': QUELL_URL, 'published_at': None,
             'field_sources': q, 'missing_fields': [k for k in ('eps_trailing', 'total_debt', 'operating_cashflow', 'capex') if f[k] is None], 'fields': f}
    # Dieselben Prüfungen wie für jeden Abschluss: Einheit der Aktienzahl, Split-Basis, EPS-Plausibilität.
    probe = {**{k: data.get(k) for k in ('schema', 'symbol', 'splits', 'market', 'share_basis')}, 'annual': neues, 'issues': []}
    probe = EPS_PRUEFUNG.pruefen(AKTIEN_EINHEIT.berichtigen(SPLIT_BASIS.jahresabschluss(probe)), edinet, freigabe or {})
    zeilen = {k: [neu[k], alt[k]] for k in teile} | {'balance': bilanz}
    return {'methode': METHODE, 'usable': True, 'grund': None, 'end': ende, 'as_of': jetzt.isoformat(), 'annual': probe['annual'],
            'inputIdentity': {'listing_symbol': s, 'isin': isin, 'roic_symbol': aufl['symbol'], 'currency': a['currency'], 'security_type': aufl.get('type')},
            'sha256': hashlib.sha256(json.dumps(zeilen, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest(),
            'sha256_basis': 'kanonisches JSON der verwendeten Antwortzeilen',
            'vorjahr': {'end': a['end'], 'roic': {k: p[k] for k in (*KERN, 'eps_trailing')}}, 'edinet': amt, 'eps_beleg': beleg,
            'issues': probe['issues'], 'scoreContribution': 0,
            'hinweis': f"Jahresabschluss {ende} aus ROIC, weil Yahoo das Geschäftsjahr nicht liefert. Geprüft: Umsatz, Gewinn, Eigenkapital, Schulden, "
                       f"Kasse und operativer Cashflow des Vorjahres auf 1 % gleich"
                       + (', Gewinn wie im EDINET-Bericht' if japan else '') + '.' + ('' if beleg['art'] else f" EPS offen: {beleg['grund']}.")}


def _gilt(alt, data, isin):
    i = (alt or {}).get('inputIdentity') or {}
    n = _tag((alt or {}).get('end'))
    return isinstance(alt, dict) and alt.get('methode') == METHODE and (i.get('listing_symbol'), i.get('isin')) == (data['symbol'], isin) \
        and (not alt.get('usable') or bool(n) and abs((n - _tag(data['latest_fiscal_end'])).days) <= STICHTAG_TAGE and alt['vorjahr']['end'] == data['annual']['end'])


def einsetzen(data, alt, isin, aufloesen, abrufen, edinet=None, freigabe=None, jetzt=None):
    """Setzt data['annual_roic'] oder entfernt ihn, wenn keine Lücke besteht. Bei Netzfehlern bleibt der gespeicherte Block (datiert) stehen."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    data.pop('annual_roic', None)
    if not kandidat(data, jetzt):
        return data
    if _gilt(alt, data, isin):
        data['annual_roic'] = alt
        t = _tag(alt.get('as_of'))
        if t and (jetzt.date() - t).days < (NEU_TAGE if alt.get('usable') else WARTE_TAGE):
            return data
    try:
        aufl = aufloesen(data['symbol']) if isin else None
        roh = {}
        if aufl and aufl.get('symbol') and aufl.get('isin') == isin:
            roh = abrufen(aufl['symbol'], _tag(data['latest_fiscal_end']))
            if roh is None:   # keine Antwort
                return data
        neu = block_bauen(data, isin, aufl, roh, edinet, freigabe, jetzt)
    except Exception:  # noqa: BLE001 - Netz- oder Formatfehler: gespeicherter Stand bleibt, nächster Lauf versucht es erneut
        return data
    data['annual_roic'] = neu
    return data


def wirksam(data):
    """Datensatz mit dem ROIC-Abschluss an der Stelle des Vorjahres (nur für Statusberichte; die Datei behält beide)."""
    b = data.get('annual_roic') or {}
    return {**data, 'annual': b['annual'], 'annual_retrieved_at': b['as_of'], 'annual_bestaetigung': None} if b.get('usable') else data


def roic_abrufen(symbol, ziel):
    """Jahreszeilen von ROIC. Erst die GuV; die drei übrigen Tabellen nur, wenn das neue Geschäftsjahr dort steht."""
    import pathlib
    import sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    import roic
    inc = roic.income_annual(symbol, limit=3)
    if not inc:
        return None
    if not _zeile(inc, ziel, STICHTAG_TAGE, symbol):
        return {'income': inc}
    ev = roic._get(f'fundamental/enterprise-value/{symbol}')
    return {'income': inc, 'cashflow': roic.cashflow_annual(symbol, limit=3), 'balance': roic.balance_annual(symbol, limit=2),
            'enterprise_value': ev if isinstance(ev, list) else (ev or {}).get('data')}
