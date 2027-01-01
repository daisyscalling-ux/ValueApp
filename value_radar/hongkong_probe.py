"""Probe der 50 HSCEI-Titel vor einer Aufnahme ins Universum (hongkong_probe_v1, seit 02.01.2027, P132).

Stellt den Tageslauf nach, ohne etwas ins Universum oder Repo zu schreiben (nur Artefakt, scoreContribution 0):
1. Ergaenzungsdateien wie fundamentals-daily (Yahoo, ROIC) in einen eigenen Ordner.
2. Kennzahlen wie export_cf (precompute.score_ticker mit Rohbloecken).
3. Bewertung im App-Rechenweg, Peers aus dem heutigen Universum und den Probetiteln.

Die Identitaet kommt aus daten/hscei_liste.json (Boersenliste der HKEX). Nennt ROIC eine andere ISIN, z. B. die der A-Aktie,
steht der Titel mit beiden ISIN unter `isin_abweichung`. Nur die Probe rechnet dann mit der ISIN der Boerse weiter; fuer eine
Aufnahme braucht es einen geprueften Eintrag in reviewed_listing_reference.json.
"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time

METHODE = 'hongkong_probe_v1'
LISTE = pathlib.Path(__file__).resolve().parent / 'daten' / 'hscei_liste.json'
BUDGET_MIN = 45
ZEIGEN = ('fair_value', 'price', 'upside', 'kauf_urteil', 'composite', 'playbook', 'valuation_issues', 'konzernaktien', 'sector', 'industry', 'pe', 'pb',
          'market_cap', 'fv_confidence', 'fv_reliable', 'income_currency', 'currency', 'eps_forward')


def liste_laden(pfad=LISTE, heute=None):
    """Gepruefte Liste oder ValueError: genau 50 eindeutige Titel, gueltige ISIN, HKD, Kuerzel passt zur Notierung, nicht abgelaufen."""
    import universe_additions as U
    from listing_identity import listing_matches
    d = json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    if d.get('schema') != 1 or d.get('method') != 'hscei_liste_v1':
        raise ValueError('unbekanntes Format')
    if heute >= dt.date.fromisoformat(d['review_expires']):
        raise ValueError('Pruefung abgelaufen')
    if not d.get('sources') or any(not str(q.get('url', '')).startswith('https://') or len(q.get('sha256', '')) != 64 for q in d['sources']):
        raise ValueError('Quelle ohne Adresse oder Pruefsumme')
    t = d['titles']
    if len(t) != 50 or any(len({x[k] for x in t}) != 50 for k in ('ticker', 'listing_symbol', 'isin')):
        raise ValueError('nicht genau 50 eindeutige Titel')
    for x in t:
        if not U.isin_valid(x['isin']) or x['currency'] != 'HKD' or not x['listing_symbol'].startswith('HKEX:') or not listing_matches(x['ticker'], x['listing_symbol']):
            raise ValueError(f"{x['ticker']}: ISIN, Waehrung oder Notierung ungueltig")
    return t


def zeile(eintrag, row):
    """(Zeile fuer die Bewertung | None, Vermerk). Notierung und Waehrung muessen passen; eine andere ISIN wird vermerkt."""
    if not row or not row.get('price'):
        return None, {'fehler': 'keine ROIC-Daten oder kein Kurs'}
    for k in ('listing_symbol', 'currency'):
        if row.get(k) != eintrag[k]:
            return None, {'fehler': f'{k}: {row.get(k)} statt {eintrag[k]}'}
    v = {}
    if row.get('isin') != eintrag['isin']:
        v['isin_abweichung'] = {'roic': row.get('isin'), 'hkex': eintrag['isin'], 'name_roic': row.get('name_full') or row.get('name')}
    return {**row, 'isin': eintrag['isin'], 'ticker': eintrag['ticker']}, v


def zusammenfassung(titel):
    n = lambda f: sum(1 for x in titel.values() if f(x))  # noqa: E731
    ka = lambda s: n(lambda x: (x.get('konzernaktien') or {}).get('status') == s)  # noqa: E731
    return {'titel': len(titel), 'roic_daten': n(lambda x: not x.get('fehler')), 'ergaenzungsdatei': n(lambda x: x.get('ergaenzungsdatei')),
            'isin_abweichung': n(lambda x: x.get('isin_abweichung')), 'fair_value': n(lambda x: x.get('fair_value') is not None),
            'aktienzahl_passt': ka('passt'), 'aktienzahl_berichtigt': ka('berichtigt'), 'aktienzahl_offen': ka('offen')}


def lauf(ziel, ordner, bewerten=None, holen=None, ergaenzen=None, bestand=None, uhr=time.monotonic):
    titel = liste_laden()
    fund = pathlib.Path(ordner).resolve() / 'daten' / 'fundamentals'
    fund.mkdir(parents=True, exist_ok=True)
    (ergaenzen or ergaenzungen)(titel, fund)
    if holen is None:
        import precompute
        import roic
        if not roic.enabled():
            raise SystemExit('ROIC nicht aktiv (kein Schluessel)')
        holen = lambda t: precompute.score_ticker(t, deep=True, mit_eingabe=True)  # noqa: E731
    if bewerten is None:
        import ts_bewertung
        bewerten = lambda rows: ts_bewertung.anwenden(rows, ordner=str(fund))  # noqa: E731
    if bestand is None:
        bestand = json.loads((LISTE.parent / 'cf_universum.json').read_text(encoding='utf-8'))['kandidaten']
    aus, neu, ende = {}, [], uhr() + BUDGET_MIN * 60
    for e in titel:
        if uhr() >= ende:
            aus[e['ticker']] = {'name': e['name'], 'fehler': 'Zeitbudget erreicht'}
            continue
        try:
            row = holen(e['ticker'])
        except Exception as exc:  # nur Fehlerart, nie Antworttext
            row = None
            print(e['ticker'], type(exc).__name__, file=sys.stderr)
        r, v = zeile(e, row)
        aus[e['ticker']] = {'name': e['name'], 'isin': e['isin'], 'ergaenzungsdatei': (fund / (e['listing_symbol'].replace(':', '_') + '.json')).exists(), **v}
        if r:
            neu.append(r)
    statistik = bewerten([x for x in bestand if x.get('ticker') not in aus] + neu) if neu else None
    for r in neu:
        aus[r['ticker']].update({k: r.get(k) for k in ZEIGEN})
    doc = {'method': METHODE, 'erstellt': dt.datetime.now(dt.timezone.utc).isoformat(), 'scoreContribution': 0,
           'zusammenfassung': zusammenfassung(aus), 'bewertung': statistik, 'titel': aus}
    pathlib.Path(ziel).write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print(bericht(doc))
    return doc


def ergaenzungen(titel, fund):
    """Ergaenzungsdateien mit dem Programm des Tageslaufs, nur fuer diese Titel."""
    uni = fund.parent / 'probe_universum.json'
    uni.write_text(json.dumps({'kandidaten': [{**{k: t[k] for k in ('ticker', 'listing_symbol', 'isin', 'currency', 'security_type', 'name')}, 'price': 1} for t in titel]}),
                   encoding='utf-8')
    subprocess.run([sys.executable, str(pathlib.Path(__file__).resolve().parent / 'fundamental_export' / 'export_fundamentals.py'), '--universe', str(uni),
                    '--out', str(fund), '--budget-min', str(BUDGET_MIN)], check=True, cwd=pathlib.Path(__file__).resolve().parent)


def bericht(doc):
    z = ['| Messung | Titel |', '|---|---:|'] + [f'| {k} | {v} |' for k, v in doc['zusammenfassung'].items()]
    z += ['', '| Titel | Kurs | Fair Value | Urteil | Aktienzahl | Hinweis |', '|---|---:|---:|---|---|---|']
    for t, x in doc['titel'].items():
        grund = x.get('fehler') or '; '.join(x.get('valuation_issues') or [])[:140] or ('ISIN bei ROIC: ' + str(x['isin_abweichung']['roic']) if x.get('isin_abweichung') else '')
        z.append(f"| {t} {x['name']} | {x.get('price')} | {x.get('fair_value')} | {x.get('kauf_urteil')} | {(x.get('konzernaktien') or {}).get('status')} | {grund.replace('|', '/')} |")
    return '\n'.join(z)


if __name__ == '__main__':
    lauf(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.environ.get('RUNNER_TEMP', '.'))
