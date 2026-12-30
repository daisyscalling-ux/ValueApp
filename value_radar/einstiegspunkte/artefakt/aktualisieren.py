"""Bringt die Protokolle im Artefakt „Einstiegspunkte“ auf den neuesten Stand (P111). Lädt nur, was seit dem letzten Mal neu ist.

Aufruf: python3 -B aktualisieren.py <datenordner> <bisherige titel.json> <arbeitsordner>
Ergebnis in <arbeitsordner>/seite: titel.json und neue Pakete; <arbeitsordner>/bericht.json nennt Zahlen, neue Dateien und Pakete, die niemand mehr braucht.
Ein zweiter Aufruf mit demselben Arbeitsordner lädt nur noch, was gefehlt hat. Protokolle nie ins öffentliche Repo legen.
Das App-Passwort setzt die Umgebung ein; es steht weder hier noch in der Ausgabe.
"""
import collections
import datetime as dt
import json
import shutil
import subprocess
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bauen as B  # noqa: E402
EP = B.EP

APP = 'https://value-radar.daisyscalling.workers.dev/api/transcript'
QUELLE_MAX_TAGE = 3          # älter: earnings-daily ist ausgefallen, dann nichts ändern
RUECKGANG_MAX = 0.10         # verschwinden mehr auswertbare Titel ohne Altersgrund, stimmt etwas mit den Daten nicht
ABBRUCH_NACH = 5             # Fehler in Folge
PAUSE = 1.5


def neue(daten, alt, heute):
    """[(ticker, notierung, call)] der frischen Konferenzen, deren Protokoll noch nicht im Artefakt liegt."""
    lies = lambda n: json.loads((daten / n).read_text(encoding='utf8'))
    calls, alte, aus = {c['ticker']: c for c in lies('cf_earnings.json')['calls']}, {e['t']: e for e in alt['titel']}, []
    for k in lies('cf_universum.json')['kandidaten']:
        c, l = calls.get(k['ticker']), k.get('listing_symbol')
        if not c or not l or not 0 <= (heute - dt.date.fromisoformat(c['datum'])).days <= EP.CALL_MAX_ALTER_TAGE:
            continue
        if not B.unveraendert(alte.get(k['ticker']), {'l': l, 'i': k.get('isin') or '', 'd': c['datum'], 'j': c['jahr'], 'q': c['quartal']}):
            aus.append((k['ticker'], l, c))
    return aus


def holen(liste, ordner, pause=PAUSE, abruf=None):
    """Lädt die Protokolle mit zwei Verbindungen. Zählt die Ergebnisse; bei 401/403 oder mehreren Fehlern in Folge ist Schluss."""
    def curl(url):
        r = subprocess.run(['curl', '-s', '-m', '60', '-w', '\n%{http_code}', url], capture_output=True, text=True).stdout.rsplit('\n', 1)
        return r[0], r[-1]
    abruf, zahl, stand = abruf or curl, collections.Counter(), {'folge': 0, 'schluss': False}

    def eins(x):
        t, l, c = x
        ziel = ordner / f"{t.replace('/', '_')}.json"
        if ziel.exists():
            alt = json.loads(ziel.read_text(encoding='utf8'))
            if (alt.get('jahr_call'), alt.get('quartal_call')) == (c['jahr'], c['quartal']):
                return 'schon da'
        if stand['schluss']:
            return 'nicht versucht'
        beginn = time.time()
        text, code = abruf(f"{APP}/{urllib.parse.quote(l, safe='')}/{c['jahr']}/{c['quartal']}")
        time.sleep(max(0, pause - (time.time() - beginn)))
        try:
            d = json.loads(text)
            gut = code == '200' and isinstance(d, dict) and bool(d.get('text'))
        except ValueError:
            gut = False
        if gut:
            stand['folge'] = 0
            ziel.write_text(json.dumps({**d, 'jahr_call': c['jahr'], 'quartal_call': c['quartal']}), encoding='utf8')
            return 'geladen'
        if code not in ('200', '404'):   # 200/404 ohne Text heißt nur: Protokoll gibt es noch nicht
            stand['folge'] += 1
            stand['schluss'] = stand['schluss'] or code in ('401', '403') or stand['folge'] >= ABBRUCH_NACH
        return f'HTTP {code}'
    with ThreadPoolExecutor(2) as pool:
        zahl.update(pool.map(eins, liste))
    return dict(zahl), stand['schluss']


def aktualisieren(daten, alt, arbeit, jetzt, abruf=None, pause=PAUSE):
    stand = dt.datetime.strptime(json.loads((daten / 'cf_earnings.json').read_text(encoding='utf8'))['stand'], '%Y-%m-%d %H:%M UTC').replace(tzinfo=dt.timezone.utc)
    if (jetzt - stand).days > QUELLE_MAX_TAGE:
        return {'ok': False, 'grund': f'cf_earnings.json ist vom {stand:%d.%m.%Y}; earnings-daily prüfen'}
    prot, seite = arbeit / 'protokolle', arbeit / 'seite'
    prot.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(seite, ignore_errors=True)
    liste = neue(daten, alt, jetzt.date())
    print(len(liste), 'neue Protokolle zu laden', flush=True)
    abrufe, schluss = holen(liste, prot, pause, abruf)
    titel = B.bauen(daten, prot, seite, jetzt, alt)
    wer = lambda ts: {e['t'] for e in ts if not e.get('g')}
    vorher, nachher, je = wer(alt['titel']), wer(titel), {e['t']: e for e in titel}
    weg = [t for t in vorher - nachher if not any(x in je.get(t, {}).get('g', '') for x in ('älter als', 'neueres Quartal'))]   # beides ist in der Berichtssaison normal
    bericht = {'ok': True, 'auswertbar_vorher': len(vorher), 'auswertbar_nachher': len(nachher), 'neu_geladen': sorted(e['t'] for e in titel if not e.get('g') and e['p'] > max((a['p'] for a in alt['titel'] if 'p' in a), default=-1)),
               'abrufe': abrufe, 'weggefallen': {t: je.get(t, {}).get('g', 'nicht mehr im Universum') for t in sorted(weg)},
               'dateien': sorted(f.name for f in seite.iterdir()),
               'entfernen': [f'protokolle-{p:02d}.json' for p in sorted({e['p'] for e in alt['titel'] if 'p' in e} - {e['p'] for e in titel if 'p' in e})]}
    if schluss:
        bericht.update(ok=False, grund='Abruf der Protokolle abgebrochen (Zugriff abgelehnt oder mehrere Fehler in Folge)')
    elif len(weg) > RUECKGANG_MAX * max(1, len(vorher)):
        bericht.update(ok=False, grund=f'{len(weg)} Titel wären ohne Altersgrund nicht mehr auswertbar')
    return bericht


if __name__ == '__main__':
    d, a, w = map(Path, sys.argv[1:4])
    if Path(__file__).resolve().parents[3] in w.resolve().parents:
        sys.exit('Arbeitsordner liegt im Repo; Protokolle dürfen nicht ins öffentliche Repo.')
    b = aktualisieren(d, json.loads(a.read_text(encoding='utf8')), w, dt.datetime.now(dt.timezone.utc))
    (w / 'bericht.json').write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding='utf8')
    print(json.dumps(b, ensure_ascii=False, indent=1))
    sys.exit(0 if b['ok'] else 1)
