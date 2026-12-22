"""Probe einer neuen yfinance-Version (yfinance_probe_v1, seit 22.12.2026, P36).

Anlass: Yahoo liefert seit Anfang Dezember „Total Revenue“ und „Diluted EPS“ nicht mehr unter dem alten Namen. yfinance 1.9.0
(17.12.2026) holt sie über neue Codes (dataIdV2). Wir nutzen 0.2.66. Vor dem Wechsel wird gemessen, ob die Werte stimmen und ob
kein anderer Block ausfällt.

Ablauf (Workflow yfinance-probe.yml, nur manuell, Ergebnis nur als Artefakt, kein Commit, scoreContribution 0):
  lauf      ruft export_fundamentals.collect() je Titel mit der installierten Version auf, ohne SEC- und ROIC-Schlüssel, also
            nur Yahoo. Alte und neue Version laufen parallel mit derselben Auswahl.
  vergleich stellt beide Läufe gegenüber und prüft Jahres- und Quartalswerte gegen die gespeicherten Dateien. Die SEC-Abschlüsse
            sind dabei ein unabhängiger Beleg, die Yahoo-Abschlüsse von vor dem Ausfall der Vergleich mit demselben Anbieter.
Auswahl: alle Titel, deren Abschluss heute am Umsatz oder am neuen Geschäftsjahr scheitert, der Rest nach Prüfsumme des Symbols
(zufällig, aber wiederholbar).
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import time
from collections import Counter

METHODE = 'yfinance_probe_v1'
TOLERANZ = 0.005
ANZAHL = 300
JAHRESFELDER = ('revenue', 'net_income', 'eps_trailing', 'weighted_shares')
QUARTALSFELDER = ('revenue', 'eps_diluted', 'net_income_common', 'ebit', 'weighted_shares')
BLOECKE = ('estimates', 'revenue_estimates', 'surprises', 'quartal_konsens', 'quartal_ist', 'marktreaktion')


def auswahl(zeilen, dateien, anzahl=ANZAHL):
    """zeilen: Universum; dateien: {symbol: Datei}. Offene Titel zuerst, dann nach Prüfsumme."""
    def offen(s):
        y = (dateien.get(s) or {}).get('yahoo_abschluss') or {}
        return y.get('grund') == 'neueres_gj_fehlt' or (y.get('grund') == 'umsatz_fehlt' and y.get('bestaetigung') not in ('bestaetigt', 'keine_yahoo_quelle'))
    symbole = {z.get('listing_symbol') or z.get('ticker'): z for z in zeilen}
    reihe = sorted((s for s in symbole if s in dateien), key=lambda s: (not offen(s), hashlib.sha256(s.encode()).hexdigest()))
    return [symbole[s] for s in reihe[:anzahl]]


def gleich(a, b):
    return abs(a - b) <= max(abs(a), abs(b)) * TOLERANZ


def _zaehlen(z, name, wert, soll, symbol, abweichend):
    if soll is None and wert is None:
        return
    art = 'fehlt' if wert is None else 'neu' if soll is None else 'gleich' if gleich(wert, soll) else 'abweichend'
    z[f'{name}: {art}'] += 1
    if art == 'abweichend':
        abweichend.append([symbol, name, soll, wert])


def auswerten(ergebnis, dateien):
    """Ein Lauf ({symbol: Daten oder {'fehler': …}}) gegen die gespeicherten Dateien."""
    gruende, bloecke, jahr, quartal = Counter(), Counter(), Counter(), Counter()
    abweichend, fehler = [], {}
    for s, d in ergebnis.items():
        if 'fehler' in d:
            fehler[s] = d['fehler']
            continue
        gruende[(d.get('yahoo_abschluss') or {}).get('grund')] += 1
        for b in BLOECKE:
            bloecke[b] += bool((d.get(b) or {}).get('usable'))
        bloecke['per_share_eps_jahre'] += sum(1 for j in (d.get('per_share') or {}).get('jahre') or [] if j['fields'].get('eps_diluted') is not None)
        alt = dateien.get(s) or {}
        a, ref = d.get('risk_annual'), alt.get('annual')
        if a:   # Befund der ersten Probe: neue Geschäftsjahre kommen mit Umsatz und EPS, aber ohne Gewinn, Cashflow und Bilanz
            jahr['Abschluss lückenhaft' if all(a['fields'].get(k) is None for k in ('net_income', 'equity', 'operating_cashflow')) else 'Abschluss mit Gewinn, Cashflow oder Bilanz'] += 1
        if a and ref and a.get('end') == ref.get('end') and a.get('currency') == ref.get('currency'):
            quelle = 'SEC' if 'SEC' in str(ref.get('source')) else 'Yahoo'
            jahr[f'{quelle} vergleichbar'] += 1
            for k in JAHRESFELDER:
                _zaehlen(jahr, f'{quelle} {k}', a['fields'].get(k), ref['fields'].get(k), s, abweichend)
        elif a:
            jahr['anderer Stichtag oder Währung'] += 1
        q, qr = d.get('quartal_ist') or {}, alt.get('quartal_ist') or {}
        if q.get('currency') == qr.get('currency'):
            soll = {x['quarter_end']: x for x in qr.get('quartale') or []}
            for x in q.get('quartale') or []:
                for k in QUARTALSFELDER:
                    _zaehlen(quartal, k, x.get(k), (soll.get(x['quarter_end']) or {}).get(k), s, abweichend)
    return {'titel': len(ergebnis), 'fehler': fehler, 'gruende': dict(gruende), 'bloecke_nutzbar': dict(bloecke),
            'jahr': dict(sorted(jahr.items())), 'quartal': dict(sorted(quartal.items())), 'abweichend': abweichend}


def bericht(laeufe):
    """Markdown-Tabelle alt gegen neu."""
    namen = list(laeufe)
    zeilen = ['| Messgröße | ' + ' | '.join(namen) + ' |', '|---|' + '---:|' * len(namen)]
    def z(name, f):
        zeilen.append(f'| {name} | ' + ' | '.join(str(f(laeufe[n])) for n in namen) + ' |')
    z('Titel', lambda e: e['titel'])
    z('Abruf gescheitert', lambda e: len(e['fehler']))
    for teil in ('gruende', 'bloecke_nutzbar', 'jahr', 'quartal'):
        for k in sorted({str(k) for e in laeufe.values() for k in e[teil]}):
            z(f'{teil}: {k}', lambda e: {str(a): b for a, b in e[teil].items()}.get(k, 0))
    return '\n'.join(zeilen)


def _dateien(ordner):
    ordner = pathlib.Path(ordner)
    index = json.loads((ordner / 'index.json').read_text(encoding='utf-8'))
    return {s: json.loads((ordner / f).read_text(encoding='utf-8')) for s, f in index['listings'].items() if (ordner / f).exists()}


def lauf(universum, ordner, ziel, anzahl=ANZAHL):
    import yfinance
    zeilen = auswahl(json.loads(pathlib.Path(universum).read_text(encoding='utf-8'))['kandidaten'], _dateien(ordner), anzahl)
    ergebnis, export = {}, pathlib.Path(__file__).with_name('export_fundamentals.py')
    temp = pathlib.Path(ziel + '.pending')
    for i, z in enumerate(zeilen):
        s = z.get('listing_symbol') or z['ticker']
        kind = {**z, '_termine_abrufen': True, '_quartale_abrufen': True}
        try:
            r = subprocess.run([sys.executable, str(export), '--child', json.dumps(kind), '--result', str(temp)], timeout=60, capture_output=True, text=True)
            ergebnis[s] = json.loads(temp.read_text(encoding='utf-8')) if r.returncode == 0 and temp.exists() else {'fehler': (r.stderr.strip().splitlines() or ['unbekannt'])[-1][:200]}
        except subprocess.TimeoutExpired:
            ergebnis[s] = {'fehler': 'Zeitüberschreitung'}
        temp.unlink(missing_ok=True)
        # Abbruch statt weiterer Anfragen, wenn Yahoo die Abrufe ablehnt (Grundsatz 9).
        letzte = list(ergebnis.values())[-15:]
        if len(letzte) == 15 and all('fehler' in e for e in letzte):
            print(f'Abbruch nach {i + 1} Titeln: 15 Fehler in Folge')
            break
        time.sleep(0.3)
    pathlib.Path(ziel).write_text(json.dumps({'method': METHODE, 'yfinance': yfinance.__version__, 'ergebnis': ergebnis}, ensure_ascii=False), encoding='utf-8')
    print(yfinance.__version__, len(ergebnis), 'Titel,', sum('fehler' in e for e in ergebnis.values()), 'gescheitert')


def vergleich(ordner, ziel, *pfade):
    dateien, laeufe = _dateien(ordner), {}
    for p in sorted(pfade):
        d = json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
        laeufe[d['yfinance']] = auswerten(d['ergebnis'], dateien)
    pathlib.Path(ziel).write_text(json.dumps({'method': METHODE, 'toleranz': TOLERANZ, 'scoreContribution': 0, 'laeufe': laeufe}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(bericht(laeufe))


if __name__ == '__main__':
    if sys.argv[1] == 'lauf':
        lauf(*sys.argv[2:5], int(sys.argv[5]) if len(sys.argv) > 5 else ANZAHL)
    elif sys.argv[1] == 'vergleich':
        vergleich(*sys.argv[2:])
    else:
        sys.exit('lauf UNIVERSUM ORDNER ZIEL [ANZAHL] | vergleich ORDNER ZIEL LAUF.json …')
