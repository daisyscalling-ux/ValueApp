"""Messung: Eigenkapital der Stammaktionäre bei Finanzwerten (stammkapital_messung_v1, seit 28.12.2026, P82).

Anlass: Das Eigenkapital der Quellen enthält bei Banken Vorzugsaktien und Nachranganleihen (AT1). Der Buchwert je Aktie ist dann
zu hoch und das KBV zu niedrig, die Bank wirkt zu billig. Vor einer Regel wird gemessen, ob die Quelle beides getrennt meldet.

Nur Messung, kein Commit, scoreContribution 0. Workflow stammkapital-messung.yml, Ergebnis als Artefakt.
  Yahoo  Bilanz: 'Stockholders Equity' (heute genutzt) gegen 'Common Stock Equity'; Gewinn: 'Net Income' gegen
         'Net Income Common Stockholders'. Alle Titel im Finanzmodell.
  SEC    us-gaap Vorzugsaktien im 10-K desselben Stichtags, als unabhängiger Beleg für US-Titel.
"""
import datetime as dt
import json
import os
import pathlib
import sys
import time
from collections import Counter

METHODE = 'stammkapital_messung_v1'
BILANZ = ('Stockholders Equity', 'Common Stock Equity', 'Preferred Stock Equity', 'Preferred Stock', 'Other Equity Interest', 'Total Equity Gross Minority Interest',
          'Minority Interest', 'Preferred Securities Outside Stock Equity', 'Ordinary Shares Number', 'Tangible Book Value')
GEWINN = ('Net Income', 'Net Income Common Stockholders', 'Preferred Stock Dividends', 'Otherunder Preferred Stock Dividend', 'Diluted NI Availto Com Stockholders')
SEC_VORZUG = ('PreferredStockValue', 'PreferredStockValueOutstanding', 'PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount',
              'PreferredStockIncludingAdditionalPaidInCapital')
JAHRE = 2
ABBRUCH = 15        # so viele Fehler in Folge beenden den Abruf (Grundsatz 9)
SCHWELLE = 0.01


def zahl(x):
    try:
        n = float(x)
    except (TypeError, ValueError):
        return None
    return n if n == n and abs(n) != float('inf') else None


def felder(tabelle, namen):
    """{Stichtag: {Feld: Wert}} der jüngsten Jahre; tabelle = {Datum: {Zeile: Wert}}."""
    return {str(d)[:10]: {n: zahl((tabelle[d] or {}).get(n)) for n in namen if zahl((tabelle[d] or {}).get(n)) is not None}
            for d in sorted(tabelle, reverse=True)[:JAHRE]}


def sec_vorzug(daten, stichtag):
    """Vorzugsaktien laut 10-K zum Stichtag: {Konzept: Wert} aus dem zuletzt eingereichten Bericht."""
    out = {}
    for k in SEC_VORZUG:
        w = [x for x in (((daten.get('facts') or {}).get('us-gaap') or {}).get(k) or {}).get('units', {}).get('USD', [])
             if x.get('end') == stichtag and str(x.get('form', '')).startswith('10-K')]
        if w:
            out[k] = max(w, key=lambda x: x.get('filed', ''))['val']
    return out


def auswerten(ergebnis, dateien):
    """Je Titel der Anteil, der nicht den Stammaktionären gehört, und der Abgleich mit dem gespeicherten Abschluss."""
    z, zeilen = Counter(), {}
    for s, e in ergebnis.items():
        if 'fehler' in e:
            z['Abruf gescheitert'] += 1
            continue
        a = (dateien.get(s) or {}).get('annual') or {}
        b = (e.get('bilanz') or {}).get(a.get('end'))
        if not b:
            z['kein gleicher Stichtag'] += 1
            continue
        f, g = a.get('fields') or {}, (e.get('gewinn') or {}).get(a['end']) or {}
        ek, stamm, alt = b.get('Stockholders Equity'), b.get('Common Stock Equity'), f.get('equity')
        r = {'end': a['end'], 'equity': ek, 'stamm': stamm, 'gespeichert': alt, 'sec': e.get('sec')}
        if ek and stamm is not None:
            r['anteil'] = round(1 - stamm / ek, 5)
        if ek and alt:
            r['gleiche_basis'] = abs(ek / alt - 1) <= 0.005
        n, nc = g.get('Net Income'), g.get('Net Income Common Stockholders')
        if n and n > 0 and nc is not None:
            r['anteil_gewinn'] = round(1 - nc / n, 5)
        eps, sh, ni = (f.get(k) for k in ('eps_trailing', 'weighted_shares', 'net_income'))
        if eps and sh and ni and ni > 0:
            r['luecke_eps'] = round(1 - eps * sh / ni, 5)
        w = [v for v in (e.get('sec') or {}).values() if v]
        if w and ek and 'anteil' in r:
            r['sec_gleich'] = abs(max(w) - (ek - stamm)) <= 0.01 * ek
            z['SEC bestätigt' if r['sec_gleich'] else 'SEC weicht ab'] += 1
        z['Stammkapital fehlt' if 'anteil' not in r else 'getrennt, Anteil über 1 %' if r['anteil'] > SCHWELLE else 'kein Unterschied'] += 1
        if r.get('anteil', 1) <= SCHWELLE and SCHWELLE < r.get('luecke_eps', 0) <= 0.2:
            z['EPS-Lücke, aber Eigenkapital ungetrennt'] += 1
        zeilen[s] = r
    return {'zaehlung': dict(z), 'titel': zeilen}


def main(ziel):
    import yfinance as yf
    import cik_vorgaenger
    from export_fundamentals import companyfacts, yahoo_symbol
    basis = pathlib.Path(__file__).resolve().parents[1] / 'daten'
    index = json.loads((basis / 'fundamentals' / 'index.json').read_text(encoding='utf-8'))['listings']
    zeilen = [r for r in json.loads((basis / 'cf_universum.json').read_text(encoding='utf-8'))['kandidaten'] if r.get('playbook') == 'financial']
    ua, ergebnis, dateien, folge = os.getenv('SEC_USER_AGENT', ''), {}, {}, 0
    for r in zeilen:
        s = r.get('listing_symbol') or r['ticker']
        if s not in index:
            continue
        dateien[s] = json.loads((basis / 'fundamentals' / index[s]).read_text(encoding='utf-8'))
        try:
            t = yf.Ticker(yahoo_symbol(r))
            b, g = (json.loads(x.to_json(date_format='iso')) for x in (t.balance_sheet, t.income_stmt))
            if not b:
                raise ValueError('Bilanz leer')
            e = {'bilanz': felder(b, BILANZ), 'gewinn': felder(g, GEWINN)}
            folge = 0
        except Exception as x:  # noqa: BLE001 - ein Titel darf die Messung nicht beenden
            ergebnis[s] = {'fehler': type(x).__name__}
            folge += 1
            if folge >= ABBRUCH:
                print('Abbruch:', ABBRUCH, 'Fehler in Folge')
                break
            continue
        a = dateien[s].get('annual') or {}
        if ua and r.get('cik') and 'SEC' in str(a.get('source')):
            try:
                e['sec'] = sec_vorzug(json.loads(companyfacts(cik_vorgaenger.vorgaenger(r) or r['cik'], ua)), a.get('end'))
            except Exception as x:  # noqa: BLE001
                e['sec_fehler'] = type(x).__name__
        ergebnis[s] = e
        time.sleep(0.3)
    aus = auswerten(ergebnis, dateien)
    pathlib.Path(ziel).write_text(json.dumps({'method': METHODE, 'scoreContribution': 0, 'erstellt': dt.datetime.now(dt.timezone.utc).isoformat(),
                                              'auswertung': aus, 'roh': ergebnis}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(aus['zaehlung'], ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
