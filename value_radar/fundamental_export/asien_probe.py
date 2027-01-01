"""Yahoo-Probe für China und Indien (asien_probe_v1, seit 02.01.2027, P132).

Frage: Liefert Yahoo für große Titel aus Hongkong, vom chinesischen Festland und aus Indien genug für unsere Bewertung? ROIC ist
gemessen (42 von 42 mit Kurs und Jahreswerten, 01.01.2027), liefert aber keine Analystenschätzungen. Japan läuft als Kontrolle mit:
Dort ist die Abdeckung bekannt (223 von 225 mit nutzbarer Schätzung). Fällt Japan schlecht aus, liegt es am Abruf, nicht am Markt.

Ruft export_fundamentals.collect() je Titel auf wie der Tageslauf, ohne SEC- und ROIC-Schlüssel, nur Yahoo. Ergebnis nur als
Artefakt, kein Commit, scoreContribution 0. Auswahl von Hand: große, bekannte Titel. Kleine Titel sind eher schlechter abgedeckt,
das Ergebnis ist deshalb eine Obergrenze.
"""
import datetime as dt
import json
import pathlib
import subprocess
import sys
import time

from adr_home_quotes import yahoo_home_symbol

METHODE = 'asien_probe_v1'
# Maßstab, vor der Messung festgelegt: Kurs höchstens 7 Tage alt und in erwarteter Währung, EPS-Schätzung für beide Jahre nutzbar mit
# mindestens 3 Analysten im laufenden Jahr (wie VT_MIN_ANALYSTEN der App). Eine Gruppe gilt ab 80 % als ausreichend.
KURS_MAX_TAGE, MIN_ANALYSTEN, GRUPPE_AB = 7, 3, 0.8
FEHLER_IN_FOLGE = 8
TITEL = {
    'Hongkong': ('HKD', ['HKEX:700', 'HKEX:9988', 'HKEX:3690', 'HKEX:1810', 'HKEX:1211', 'HKEX:939', 'HKEX:1398', 'HKEX:2318', 'HKEX:883',
                         'HKEX:857', 'HKEX:9618', 'HKEX:9999', 'HKEX:2020', 'HKEX:941', 'HKEX:2899']),
    'Festland': ('CNY', ['SSE:600519', 'SSE:601318', 'SSE:600036', 'SSE:601899', 'SSE:688981', 'SZSE:300750', 'SZSE:002594', 'SZSE:000858',
                         'SZSE:000333', 'SSE:600276']),
    'Indien': ('INR', ['NSE:RELIANCE', 'NSE:HDFCBANK', 'NSE:TCS', 'NSE:INFY', 'NSE:ICICIBANK', 'NSE:SBIN', 'NSE:BHARTIARTL', 'NSE:ITC', 'NSE:LT',
                       'NSE:HINDUNILVR', 'NSE:MARUTI', 'NSE:SUNPHARMA', 'NSE:TITAN', 'NSE:NTPC', 'NSE:BAJFINANCE']),
    'Japan (Kontrolle)': ('JPY', ['TSE:7203', 'TSE:6758', 'TSE:8306', 'TSE:9984', 'TSE:6861']),
}


def pruefen(d, waehrung, now=None):
    """Eine Exportdatei gegen den Maßstab; fehlende Teile bleiben einzeln sichtbar."""
    now = now or dt.datetime.now(dt.timezone.utc)
    m = d.get('market') or {}
    f, e, u = m.get('fields') or {}, d.get('estimates') or {}, d.get('revenue_estimates') or {}
    try:
        alter = (now - dt.datetime.fromisoformat(m['quote_at'])).total_seconds() / 86400
    except (KeyError, TypeError, ValueError):
        alter = None
    jahr = (d.get('annual') or {}).get('fields') or {}
    analysten = ((e.get('periods') or {}).get('0y') or {}).get('analysts')
    r = {
        'kurs': bool((f.get('price') or 0) > 0 and m.get('currency') == waehrung and alter is not None and -1 <= alter <= KURS_MAX_TAGE),
        'eps_schaetzung': bool(e.get('usable') is True and (analysten or 0) >= MIN_ANALYSTEN),
        'umsatz_schaetzung': u.get('usable') is True,
        'kursziel': bool((f.get('target_mean') or 0) > 0 and (f.get('analyst_count') or 0) >= MIN_ANALYSTEN),
        'empfehlungen': (d.get('analysts') or {}).get('usable') is True,
        'quartal_konsens': (d.get('quartal_konsens') or {}).get('usable') is True,
        'jahresabschluss': bool(d.get('annual')),
        'umsatz_ist': jahr.get('revenue') is not None,
        'eps_ist': jahr.get('eps_trailing') is not None,
        'cashflow_ist': jahr.get('operating_cashflow') is not None and jahr.get('capex') is not None,
    }
    r['ausreichend'] = r['kurs'] and r['eps_schaetzung']
    return {**r, 'analysten': analysten, 'kurswaehrung': m.get('currency'), 'schaetzung_waehrung': e.get('currency'), 'schaetzung_grund': e.get('reason'),
            'hinweise': d.get('issues')}


def auswerten(ergebnis):
    """{gruppe: {symbol: Daten | {'fehler': …}}} -> Anzahl je Merkmal und Urteil je Gruppe."""
    aus = {}
    for g, titel in ergebnis.items():
        geprueft = {s: ({'fehler': d['fehler']} if 'fehler' in d else pruefen(d, TITEL[g][0])) for s, d in titel.items()}
        ok = [p for p in geprueft.values() if 'fehler' not in p]
        zahl = {k: sum(p[k] for p in ok) for k, v in (ok[0] if ok else {}).items() if isinstance(v, bool)}
        soll = len(TITEL[g][1])   # nicht abgefragte und gescheiterte Titel zählen als nicht ausreichend
        aus[g] = {'titel': soll, 'abgefragt': len(titel), 'gescheitert': len(geprueft) - len(ok), 'anzahl': zahl,
                  'urteil': 'ausreichend' if soll and zahl.get('ausreichend', 0) / soll >= GRUPPE_AB else 'nicht ausreichend', 'je_titel': geprueft}
    return aus


def bericht(aus):
    namen = list(aus)
    merkmale = list(dict.fromkeys(k for g in aus.values() for k in g['anzahl']))
    z = ['| Merkmal | ' + ' | '.join(namen) + ' |', '|---|' + '---:|' * len(namen)]
    for k in ('titel', 'abgefragt', 'gescheitert'):
        z.append(f'| {k} | ' + ' | '.join(str(aus[n][k]) for n in namen) + ' |')
    for k in merkmale:
        z.append(f'| {k} | ' + ' | '.join(str(aus[n]['anzahl'].get(k, 0)) for n in namen) + ' |')
    z.append('| **Urteil** | ' + ' | '.join(aus[n]['urteil'] for n in namen) + ' |')
    return '\n'.join(z)


def abrufen(symbol, temp, export=pathlib.Path(__file__).with_name('export_fundamentals.py')):
    y = yahoo_home_symbol(symbol)
    if not y:
        return {'fehler': 'keine eindeutige Yahoo-Zuordnung'}
    temp.unlink(missing_ok=True)
    try:
        r = subprocess.run([sys.executable, str(export), '--child', json.dumps({'listing_symbol': y, 'ticker': y}), '--result', str(temp)],
                           timeout=60, capture_output=True, text=True)
        if r.returncode == 0 and temp.exists():
            return json.loads(temp.read_text(encoding='utf-8'))
        return {'fehler': (r.stderr.strip().splitlines() or ['unbekannt'])[-1][:200]}
    except subprocess.TimeoutExpired:
        return {'fehler': 'Zeitüberschreitung'}


def lauf(ziel, holen=abrufen, pause=1.0):
    ergebnis, folge, temp = {g: {} for g in TITEL}, 0, pathlib.Path(ziel + '.pending')
    # Reihum je Markt, damit ein Abbruch alle Gruppen gleich trifft.
    reihe = sorted(((i, g, s) for g, (_, ss) in TITEL.items() for i, s in enumerate(ss)), key=lambda x: x[0])
    for _, g, s in reihe:
        d = ergebnis[g][s] = holen(s, temp)
        folge = folge + 1 if 'fehler' in d else 0
        if folge >= FEHLER_IN_FOLGE:   # Grundsatz 9: nicht weiter anfragen, wenn Yahoo ablehnt
            print(f'Abbruch: {folge} Fehler in Folge')
            break
        time.sleep(pause)
    temp.unlink(missing_ok=True)
    aus = auswerten(ergebnis)
    pathlib.Path(ziel).write_text(json.dumps({'method': METHODE, 'erstellt': dt.datetime.now(dt.timezone.utc).isoformat(), 'scoreContribution': 0,
                                              'auswertung': aus, 'rohdaten': ergebnis}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(bericht(aus))
    return aus


if __name__ == '__main__':
    lauf(sys.argv[1])
