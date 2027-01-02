"""Monatsrenditen in Euro je Notierung für den Abschnitt „Risiko im ganzen Portfolio“ der App (P68, seit 24.12.2026).

Schreibt ``daten/cf_portfolio_risiko.json``. Reiner Kontext: ``scoreContribution: 0``. Das Portfolio selbst (Titel, Beträge)
kennt nur die App; hier entstehen die geprüften Eingaben für alle Titel des Universums.
Eingaben: ``cf_monatsrenditen_archiv.json``, ``cf_universum.json``, EZB-Referenzkurse am Monatsende.
Doku: PORTFOLIO_RISIKO.md in diesem Ordner.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import re
import sys
import time
import urllib.request
import zipfile
from collections import Counter
from operator import mul
from pathlib import Path

SCHEMA = 1
METHODE = 'portfolio_risiko_v1'
ARCHIV_METHODE = 'monatsrenditen_archiv_v1'
FENSTER_MAX = 60           # Monate
FENSTER_MIN = 48           # kürzer: keine Ausgabe (das Archiv hat seit Februar 2022 Daten)
FENSTER_ABDECKUNG = 0.9    # ein Monat gehört zum Fenster, wenn so viele Titel des Archivs ihn haben
ARCHIV_MAX_ALTER_TAGE = 7
ENDE_MAX_ALTER_TAGE = 70   # Monatsende des letzten Fenstermonats
RENDITE_MAX = 3.0          # Log-Rendite je Monat; darüber Datenfehler
VERSUCHE = 3
MIN_PAARE = 200            # Mittel je Gruppe erst ab so vielen Paaren
WAEHRUNGEN = ('CHF', 'DKK', 'GBP', 'HKD', 'JPY', 'NOK', 'PLN', 'SEK', 'USD')
EINHEIT = {'GBX': 'GBP', 'GBp': 'GBP'}  # Pence: für Renditen ohne Wirkung
EZB_URL = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip'  # dieselbe Datei wie risk_precompute/ecb_fx.py
US_BOERSEN = {'NASDAQ', 'NYSE', 'NYSEAMERICAN', 'AMEX', 'CBOE'}


def monat_plus(m: str, n: int) -> str:
    k = int(m[:4]) * 12 + int(m[5:]) - 1 + n
    return f'{k // 12:04d}-{k % 12 + 1:02d}'


def monatsende(m: str) -> dt.date:
    j, k = (int(x) for x in monat_plus(m, 1).split('-'))
    return dt.date(j, k, 1) - dt.timedelta(days=1)


def fx_lesen(roh: bytes, heute: dt.date) -> dict[str, dict[str, float]]:
    """Letzter EZB-Tageskurs je abgeschlossenem Monat: Fremdwährung je Euro. Unerwartete Datei oder ungültiger Wert: Fehler.
    Liegt der letzte Kurs eines Monats mehr als sieben Tage vor dem Monatsende, bleibt der Monat offen."""
    with zipfile.ZipFile(io.BytesIO(roh)) as z:
        e = z.infolist()
        if len(e) != 1 or e[0].filename != 'eurofxref-hist.csv' or e[0].file_size > 10_000_000:
            raise ValueError('EZB-Archiv unerwartet')
        zeilen = csv.DictReader(io.StringIO(z.read(e[0]).decode('utf-8-sig')))
        fehlt = set(WAEHRUNGEN) - set(zeilen.fieldnames or [])
        if fehlt or 'Date' not in zeilen.fieldnames:
            raise ValueError('EZB-Reihe fehlt: ' + ', '.join(sorted(fehlt)))
        tage: dict[dt.date, dict] = {}
        for x in zeilen:
            tag = dt.date.fromisoformat(x['Date'])
            if tag in tage:
                raise ValueError(f'EZB-Tag doppelt: {tag}')
            tage[tag] = x
    aus: dict[str, dict[str, float]] = {w: {} for w in WAEHRUNGEN}
    ab, laufend = monat_plus(heute.strftime('%Y-%m'), -FENSTER_MAX - 3), heute.strftime('%Y-%m')
    for tag in sorted(tage):
        m = tag.strftime('%Y-%m')
        if not ab <= m < laufend or (monatsende(m) - tag).days > 7:
            continue
        for w in WAEHRUNGEN:
            t = (tage[tag][w] or '').strip()
            if t in ('', 'N/A'):
                continue
            v = float(t)
            if not math.isfinite(v) or v <= 0:
                raise ValueError(f'EZB-Kurs ungültig: {w} {tag}')
            aus[w][m] = v
    return aus


def fenster(reihen: dict, heute: dt.date) -> list[str]:
    """Gemeinsame Monate: zusammenhängend, abgeschlossen, von mindestens 90 % der Titel belegt, höchstens 60."""
    zahl = Counter(m for r in reihen.values() for m, _ in r.get('renditen') or [])
    laufend = heute.strftime('%Y-%m')
    voll = {m for m, n in zahl.items() if n >= FENSTER_ABDECKUNG * len(reihen) and m < laufend}
    if not voll:
        raise ValueError('Kein gemeinsamer Monat')
    monate = [max(voll)]
    while len(monate) < FENSTER_MAX and monat_plus(monate[0], -1) in voll:
        monate.insert(0, monat_plus(monate[0], -1))
    if len(monate) < FENSTER_MIN:
        raise ValueError(f'Nur {len(monate)} gemeinsame Monate')
    if (heute - monatsende(monate[-1])).days > ENDE_MAX_ALTER_TAGE:
        raise ValueError('Renditearchiv veraltet')
    return monate


def titel(u: dict, reihe: dict | None, monate: list[str], fx: dict) -> dict:
    """Euro-Renditen im Fenster oder ein Grund. Nie Lücken füllen."""
    w = EINHEIT.get(u.get('currency'), u.get('currency'))
    basis = {'isin': u.get('isin'), 'waehrung': u.get('currency'), 'sektor': u.get('sector'), 'branche': u.get('industry')}
    offen = lambda grund: {**basis, 'offen': grund}
    if not reihe:
        return offen('Keine Kurshistorie')
    if EINHEIT.get(reihe.get('currency'), reihe.get('currency')) != w:
        return offen('Währung der Kurshistorie weicht ab')
    if w != 'EUR' and w not in fx:
        return offen(f'Kein Wechselkurs für {w}')
    paare = reihe.get('renditen') or []
    werte = dict((m, v) for m, v in paare)
    if len(werte) != len(paare):
        return offen('Kurshistorie widersprüchlich')
    da = sum(m in werte for m in monate)
    if da < len(monate):
        return offen(f'Erst {da} von {len(monate)} Monaten Kurse' if monate[-1] in werte else 'Letzter Monat fehlt')
    r = []
    for m in monate:
        v = werte[m]
        if not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > RENDITE_MAX:
            return offen('Kurshistorie unplausibel')
        if w != 'EUR':
            a, b = fx[w].get(monat_plus(m, -1)), fx[w].get(m)
            if not a or not b:
                return offen(f'Wechselkurs {w} lückenhaft')
            v -= math.log(b / a)   # Kurs = Fremdwährung je Euro: Steigt er, verliert die Anlage in Euro
        r.append(round(math.expm1(v), 4))
    if len(set(r)) < len(r) // 2:
        return offen('Kurse bewegen sich kaum (Handel ausgesetzt?)')
    return {**basis, 'r': r}


def klasse(a: dict, b: dict, us_a: bool, us_b: bool) -> str:
    """Sechs Klassen wie in der Messung vom 24.12.2026; dieselbe Regel in der App (portfolio-risiko.ts)."""
    naehe = 'branche' if a['branche'] and a['branche'] == b['branche'] and a['sektor'] == b['sektor'] \
        else 'sektor' if a['sektor'] and a['sektor'] == b['sektor'] else 'andere'
    return naehe + ('_us' if us_a and us_b else '')


def ist_us(listing: str) -> bool:
    return listing.split(':')[0] in US_BOERSEN


def gruppen(alle: dict[str, dict]) -> dict[str, dict]:
    """Mittlerer Gleichlauf (Korrelation) je Klasse über alle Paare."""
    z = []
    for s, t in alle.items():
        if 'r' not in t:
            continue
        m = math.fsum(t['r']) / len(t['r'])
        d = [x - m for x in t['r']]
        n = math.sqrt(math.fsum(x * x for x in d))
        z.append((t, ist_us(s), [x / n for x in d]))
    summe, zahl = Counter(), Counter()
    for i, (a, ua, x) in enumerate(z):
        for b, ub, y in z[:i]:
            k = klasse(a, b, ua, ub)
            summe[k] += sum(map(mul, x, y))
            zahl[k] += 1
    return {k: {'r': round(summe[k] / zahl[k], 4), 'paare': zahl[k]} for k in sorted(zahl) if zahl[k] >= MIN_PAARE}


def erzeuge(archiv: dict, universum: list[dict], roh: bytes, url: str, now: dt.datetime) -> dict:
    if archiv.get('schema') != 1 or archiv.get('methode') != ARCHIV_METHODE:
        raise ValueError('Renditearchiv mit unbekannter Methode')
    alter = now - dt.datetime.fromisoformat(archiv['generatedAt'])
    if not dt.timedelta(hours=-1) <= alter <= dt.timedelta(days=ARCHIV_MAX_ALTER_TAGE):
        raise ValueError('Renditearchiv veraltet')
    fx, monate = fx_lesen(roh, now.date()), fenster(archiv['reihen'], now.date())
    alle: dict[str, dict] = {}
    for u in universum:
        s = str(u.get('listing_symbol') or '').strip().upper()
        if re.fullmatch(r'[A-Z0-9_-]+:[A-Z0-9._-]+', s) and u.get('currency'):
            alle[s] = {**u, 'offen': 'Notierung doppelt im Universum'} if s in alle else u
    aus = {}
    for s, u in sorted(alle.items()):
        t = titel(u, archiv['reihen'].get(s), monate, fx)
        if u.get('offen'):
            t.pop('r', None)
            t['offen'] = u['offen']
        aus[s] = t
    return {'schema': SCHEMA, 'methode': METHODE, 'generatedAt': now.isoformat(), 'scoreContribution': 0,
            'hinweis': 'Einfache Monatsrenditen in Euro, dividendenbereinigt. Rückblick, keine Vorhersage.',
            'monate': monate, 'archiv': archiv['generatedAt'],
            'fx': {'quelle': 'EZB, letzter Referenzkurs je Monat', 'url': url, 'sha256': hashlib.sha256(roh).hexdigest(),
                   'abgerufen': now.isoformat(), 'bis': monate[-1]},
            'gruppen': gruppen(aus), 'titel': aus}


def holen(url: str, warten=time.sleep) -> bytes:
    """Die EZB antwortet zeitweise nicht (beobachtet 24.12.2026): Zeitlimit und Serverfehler bis zu dreimal versuchen."""
    req = urllib.request.Request(url, headers={'User-Agent': 'ValueApp portfolio research'})
    for versuch in range(VERSUCHE):
        try:
            with urllib.request.urlopen(req, timeout=20) as antwort:
                return antwort.read(5_000_000)
        except OSError as e:   # auch TimeoutError, URLError, HTTPError
            if versuch == VERSUCHE - 1 or 400 <= getattr(e, 'code', 500) < 500:
                raise
            warten(5 * (versuch + 1))
    raise AssertionError


def main() -> None:
    daten = Path(sys.argv[1])
    now = dt.datetime.now(dt.timezone.utc)
    lade = lambda n: json.loads((daten / n).read_text(encoding='utf-8'))
    try:
        d = erzeuge(lade('cf_monatsrenditen_archiv.json'), lade('cf_universum.json')['kandidaten'], holen(EZB_URL), EZB_URL, now)
    except Exception as e:  # Der letzte gute Stand bleibt mit seinem Datum liegen; die App prüft das Alter.
        print(f'::warning::Portfoliorisiko nicht aktualisiert: {type(e).__name__} {str(e)[:120]}')
        raise SystemExit(1)
    ziel = daten / 'cf_portfolio_risiko.json'
    tmp = ziel.with_suffix('.tmp')
    tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':'), allow_nan=False), encoding='utf-8')
    os.replace(tmp, ziel)
    offen = Counter(re.sub(r'\d+ von', 'n von', t['offen']) for t in d['titel'].values() if 'offen' in t)
    print(f"Portfoliorisiko: {len(d['titel']) - sum(offen.values())} von {len(d['titel'])} Titeln, "
          f"{d['monate'][0]} bis {d['monate'][-1]} ({len(d['monate'])} Monate); offen: {dict(offen)}; Gleichlauf: "
          + ', '.join(f"{k} {v['r']}" for k, v in d['gruppen'].items()))


if __name__ == '__main__':
    main()
