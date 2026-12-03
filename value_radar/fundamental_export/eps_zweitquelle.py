"""Zweite EPS-Quelle außerhalb der USA (seit 03.12.2026, Entscheidung des Nutzers: EDINET für Japan, ROIC für den Rest).

Anlass: Yahoo liefert seit dem 01.12.2026 für Titel außerhalb der USA kein verwässertes EPS mehr. Die gehaltenen Werte
(eps_frueherer_abruf_v1) decken nur das Geschäftsjahr, das schon abgerufen war; ab den Abschlüssen 2026 fehlt das EPS.

- Japan (TSE): amtliche EDINET-Berichte aus value_radar/daten/cf_edinet_je_aktie.json (Workflow edinet), verwässertes EPS,
  ohne Verwässerung (EDINET „—“) das unverwässerte. Bereinigt um Aktiensplits nach dem Stichtag (Yahoo-Splitliste der Datei),
  weil Kurs und Aktienzahl auf heutiger Basis stehen. Messung 03.12.2026: 211 von 212 Titeln mit gleichem Geschäftsjahr
  auf 1 % gleich dem bisherigen Yahoo-Wert; bei TSE:6302 lag Yahoo falsch (5.331 statt 257 JPY), bei Takeda ebenso (+119,64
  bei Jahresverlust; EDINET −96,75). Nur bei gleichem Jahresgewinn (±2 %), sonst passt das EPS nicht zum übrigen Abschluss.
- Übrige: ROIC (Hauptanbieter der App). Erst nach Messung eingesetzt: `python eps_zweitquelle.py messen` vergleicht ROIC mit
  den gehaltenen Yahoo-Werten desselben Geschäftsjahres (Workflow eps-zweitquelle-messung).
"""
import datetime as dt
import json
import math
import pathlib
import sys

EDINET_METHODE = 'eps_edinet_v1'
ROIC_METHODE = 'eps_roic_v1'
EDINET_DATEI = pathlib.Path(__file__).resolve().parents[1] / 'daten' / 'cf_edinet_je_aktie.json'
FUND = pathlib.Path(__file__).resolve().parents[1] / 'daten' / 'fundamentals'
ROIC_EPS_FELDER = ('diluted_eps', 'is_diluted_eps', 'eps_diluted')
GEWINN_TOLERANZ = 0.02


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def split_faktor(splits, ende):
    """Produkt der Splitverhältnisse nach dem Stichtag (neue Aktien je alte)."""
    f = 1.0
    for s in splits or []:
        if isinstance(s, dict) and str(s.get('date', '')) > str(ende)[:10] and _zahl(s.get('ratio')) and s['ratio'] > 0:
            f *= s['ratio']
    return f


def edinet_eps(edinet, symbol, ende, splits, isin=None, gewinn=None):
    """EPS desselben Geschäftsjahres aus EDINET, splitbereinigt. Rückgabe (wert, quelle) oder (None, grund)."""
    e = ((edinet or {}).get('stocks') or {}).get(symbol)
    if not e:
        return None, 'EDINET: Titel nicht erfasst'
    ident = e.get('inputIdentity') or {}
    if ident.get('listing_symbol') != symbol or (isin and ident.get('isin') and ident['isin'] != isin):
        return None, 'EDINET: Identität passt nicht'
    treffer = [(b, j) for b in e.get('berichte') or [] for j in b.get('jahre') or [] if j.get('end') == str(ende)[:10]]
    if not treffer:
        return None, 'EDINET: kein Bericht zum Stichtag'
    b, j = max(treffer, key=lambda x: str(x[0].get('submitDateTime', '')))
    f = j.get('fields') or {}
    roh, art = (f.get('eps_diluted'), 'verwässert') if _zahl(f.get('eps_diluted')) else (f.get('eps_basic'), 'unverwässert (keine Verwässerung ausgewiesen)')
    if not _zahl(roh):
        return None, 'EDINET: EPS fehlt im Bericht'
    n = f.get('net_income')
    if _zahl(gewinn) and _zahl(n) and abs(n - gewinn) > max(abs(n), abs(gewinn), 1) * GEWINN_TOLERANZ:
        return None, 'EDINET: Jahresgewinn weicht vom Abschluss ab (andere Abgrenzung)'
    fak = split_faktor(splits, ende)
    return roh / fak, {'derivation': EDINET_METHODE, 'source': 'EDINET (Finanzbehörde Japan)', 'docID': b.get('docID'), 'edinetCode': b.get('edinetCode'),
                       'eingereicht': b.get('submitDateTime'), 'art': art, 'roh': roh, 'split_faktor': fak, 'end': str(ende)[:10]}


def roic_eps(zeilen, ende, waehrung, gewinn):
    """EPS desselben Geschäftsjahres aus ROIC-Jahreszeilen: Stichtag ±7 Tage, gleiche Währung, Jahresgewinn ±2 %."""
    try:
        e = dt.date.fromisoformat(str(ende)[:10])
    except ValueError:
        return None, 'Stichtag ungültig'
    for z in zeilen or []:
        try:
            d = dt.date.fromisoformat(str(z.get('period_end_date') or z.get('date') or '')[:10])
        except ValueError:
            continue
        if abs((d - e).days) > 7:
            continue
        w = z.get('currency') or z.get('reporting_currency')
        if w and waehrung and w != waehrung:
            return None, f'ROIC: Währung {w} statt {waehrung}'
        feld = next((k for k in ROIC_EPS_FELDER if _zahl(z.get(k))), None)
        if not feld:
            return None, 'ROIC: verwässertes EPS fehlt'
        n = z.get('is_net_income')
        if _zahl(gewinn) and _zahl(n) and abs(n - gewinn) > max(abs(n), abs(gewinn), 1) * GEWINN_TOLERANZ:
            return None, 'ROIC: Jahresgewinn weicht ab'
        return z[feld], {'derivation': ROIC_METHODE, 'source': 'ROIC v3 annual income statement', 'feld': feld, 'period_end_date': str(d), 'currency': w}
    return None, 'ROIC: kein Jahr zum Stichtag'


def edinet_einsetzen(data, edinet):
    """Japan: EDINET-EPS desselben Geschäftsjahres einsetzen, wenn der Anbieter keines liefert (auch statt eines gehaltenen
    Yahoo-Werts). Aktienzahl bleibt, wie sie ist. Abweichung vom bisherigen Wert wird im Feld vermerkt."""
    a = data.get('annual')
    s = data.get('symbol') or ''
    if not s.startswith('TSE:') or not isinstance(a, dict):
        return data
    f = a.setdefault('fields', {})
    q = (a.get('field_sources') or {}).get('eps_trailing') or {}
    if _zahl(f.get('eps_trailing')) and q.get('derivation') not in ('eps_frueherer_abruf_v1', EDINET_METHODE):
        return data   # Anbieterwert hat Vorrang
    w, quelle = edinet_eps(edinet, s, a.get('end'), data.get('splits'), gewinn=f.get('net_income'))
    if w is None:
        return data
    alt = f.get('eps_trailing')
    if _zahl(alt) and alt:
        quelle['abweichung_zum_vorwert'] = round(w / alt - 1, 4)
    f['eps_trailing'] = w
    a.setdefault('field_sources', {})['eps_trailing'] = {**quelle, 'currency': a.get('currency')}
    a['missing_fields'] = [k for k in ('eps_trailing', 'total_debt', 'operating_cashflow', 'capex') if f.get(k) is None]
    data['issues'] = [i for i in data.get('issues', []) if 'diluted EPS missing' not in i and 'Verwässertes EPS aus früherem Abruf' not in i] + [
        f"EPS aus EDINET ({quelle['art']}, Bericht {quelle.get('docID')}{', splitbereinigt' if quelle['split_faktor'] != 1 else ''})"]
    d = data.get('annual_diagnostics')
    if d and d.get('selected_annual_end') == a.get('end'):
        d['missing_fields'] = [k for k in d.get('missing_fields', []) if k != 'eps_trailing']
        d['state'] = 'partial' if d['missing_fields'] else 'available'
    return data


# ROIC wird erst nach dem Messlauf eingeschaltet (Entscheidung des Nutzers); bis dahin bleibt das EPS ohne andere Quelle offen.
ROIC_EINSATZ = False
ROIC_AKTIEN_FELDER = ('is_sh_for_diluted_eps',)
US_BOERSEN = ('NYSE', 'NASDAQ', 'AMEX', 'OTC')


def roic_einsetzen(data, zeilen_fn):
    """Übrige Nicht-US-Titel (nicht Japan): ROIC-EPS desselben Geschäftsjahres nur, wenn kein anderes EPS vorliegt
    (Anbieter, EDINET oder gehaltener Wert haben Vorrang). Dazu die verwässerte Aktienzahl derselben Zeile, falls sie fehlt.
    zeilen_fn(symbol) liefert die ROIC-Jahreszeilen; ein Abruf nur, wenn wirklich nötig."""
    a = data.get('annual')
    s = data.get('symbol') or ''
    if not ROIC_EINSATZ or not isinstance(a, dict) or s.startswith('TSE:') or s.split(':')[0] in US_BOERSEN or 'SEC' in str(a.get('source')):
        return data
    f = a.setdefault('fields', {})
    if _zahl(f.get('eps_trailing')):
        return data
    try:
        zeilen = zeilen_fn(s) or []
    except Exception:
        return data
    w, quelle = roic_eps(zeilen, a.get('end'), a.get('currency'), f.get('net_income'))
    if w is None:
        data.setdefault('issues', []).append(f'EPS weiter offen: {quelle}')
        return data
    f['eps_trailing'] = w
    a.setdefault('field_sources', {})['eps_trailing'] = {**quelle, 'end': a.get('end')}
    z = next((z for z in zeilen if str(z.get('period_end_date') or '')[:10] == quelle['period_end_date']), {})
    sh = next((z[k] for k in ROIC_AKTIEN_FELDER if _zahl(z.get(k)) and z[k] > 0), None)
    if sh and not _zahl(f.get('weighted_shares')):
        f['weighted_shares'] = sh
        a['field_sources']['weighted_shares'] = {**quelle, 'feld': 'is_sh_for_diluted_eps', 'end': a.get('end')}
    a['missing_fields'] = [k for k in ('eps_trailing', 'total_debt', 'operating_cashflow', 'capex') if f.get(k) is None]
    data['issues'] = [i for i in data.get('issues', []) if 'diluted EPS missing' not in i] + ['EPS aus ROIC (verwässert, gleiches Geschäftsjahr)']
    d = data.get('annual_diagnostics')
    if d and d.get('selected_annual_end') == a.get('end'):
        d['missing_fields'] = [k for k in d.get('missing_fields', []) if k != 'eps_trailing']
        d['state'] = 'partial' if d['missing_fields'] else 'available'
    return data


def roic_zeilen(symbol):
    """ROIC-Jahreszeilen (Gewinn- und Verlustrechnung) mit dem Schlüssel der Pipeline; ohne Schlüssel leer."""
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    import roic
    return roic.income_annual(symbol, limit=3) or []


def _band(a, b):
    if not _zahl(a) or not _zahl(b) or a == 0:
        return 'fehlt'
    r = abs(b / a - 1)
    return '≤1 %' if r <= 0.01 else '≤5 %' if r <= 0.05 else '>5 %'


def messen(ordner=FUND, edinet_pfad=EDINET_DATEI, roic_zeilen=None):
    """Vergleich der Zweitquellen mit dem Referenz-EPS desselben Geschäftsjahres (Yahoo bzw. gehalten). Nur Messung."""
    try:
        edinet = json.loads(pathlib.Path(edinet_pfad).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        edinet = {}
    if roic_zeilen is None:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
        roic_zeilen = globals()['roic_zeilen']
    erg = {'edinet': {}, 'roic': {}}
    bsp = {'edinet': [], 'roic': []}
    felder = {}
    for p in sorted(pathlib.Path(ordner).glob('*.json')):
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        a, s = d.get('annual'), d.get('symbol') or ''
        if not isinstance(a, dict) or 'SEC' in str(a.get('source')) or s.split(':')[0] in ('NYSE', 'NASDAQ', 'AMEX', 'OTC'):
            continue
        ref = (a.get('fields') or {}).get('eps_trailing')
        if s.startswith('TSE:'):
            w, q = edinet_eps(edinet, s, a.get('end'), d.get('splits'), gewinn=(a.get('fields') or {}).get('net_income'))
            art = 'edinet'
        else:
            zeilen = roic_zeilen(s)
            for z in zeilen or []:
                for k in z:
                    if 'eps' in k.lower():
                        felder[k] = felder.get(k, 0) + 1
            w, q = roic_eps(zeilen, a.get('end'), a.get('currency'), (a.get('fields') or {}).get('net_income'))
            art = 'roic'
        b = _band(ref, w) if w is not None else 'Quelle offen: ' + str(q)
        erg[art][b] = erg[art].get(b, 0) + 1
        if b == '>5 %' and len(bsp[art]) < 40:
            bsp[art].append({'symbol': s, 'referenz': ref, 'zweitquelle': w, 'quelle': q})
    return {'method': 'eps_zweitquelle_messung_v1', 'gemessen': dt.datetime.now(dt.timezone.utc).isoformat(), 'ergebnis': erg,
            'abweichungen': bsp, 'roic_eps_felder': felder, 'referenz': 'EPS des Jahresabschlusses (Yahoo oder eps_frueherer_abruf_v1)'}


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'messen':
        doc = messen()
        ziel = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
        text = json.dumps(doc, ensure_ascii=False, indent=1)
        if ziel:
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(text + '\n', encoding='utf-8')
        print(json.dumps({'ergebnis': doc['ergebnis'], 'roic_eps_felder': doc['roic_eps_felder']}, ensure_ascii=False, indent=1))
