"""Richtungssignal der Treiber gegen den Analystenkonsens messen (P38, Stufe 2, seit 23.12.2026).

Frage: Bewegt sich der Umsatz- und Gewinnkonsens später in die Richtung, die der Treiber heute anzeigt?
Reine Messung, ``scoreContribution: 0``. Kein Prozentwert: Er trägt nicht (Messung in WIRTSCHAFT_TREIBER.md).

  treiber_konsens.py stand      Tagesstand nach daten/treiber_konsens/JJJJ-MM-TT.json.gz (nie überschrieben)
  treiber_konsens.py nachtrag   fehlende Stände seit dem 18.12.2026 aus der Git-Historie, je Tag der letzte Commit
  treiber_konsens.py            Auswertung nach daten/cf_treiber_konsens.json
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import math
import re
import statistics as st
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'forward_test'))
from forward_test import region  # noqa: E402

METHODE = 'treiber_konsens_v1'
TREIBER_METHODE = 'wirtschaft_treiber_v1'
KONSENS_METHODE = 'consensus_revenue_trend_0y_1y_v1'
DATEN = Path(__file__).resolve().parents[1] / 'daten'
BEGINN = dt.date(2026, 12, 18)       # erste echte Messung der Treiber

HORIZONTE = {'30T': 30, '90T': 90, '180T': 180}
TOLERANZ_TAGE = 5
TREIBER_MAX_ALTER_H = 72             # wie die Wirtschaftsreihen
KONSENS_MAX_ALTER_TAGE = 7           # der Abruf läuft täglich; älter ist er kein Stand dieses Tages
GJ_TOLERANZ_TAGE = 10                # dasselbe Geschäftsjahr (Ende bei +1y als +365 Tage abgeleitet, 52/53-Wochen-Jahre)
MIN_REGION, MIN_SEKTOR = 20, 10      # Vergleichstitel, wie im Signalvergleich
MIN_PAARE = 200                      # darunter keine Kennzahl über alle Titel
MIN_GRUPPE = 30                      # darunter keine Kennzahl je Treiber oder Teilgruppe
MIN_ZEITRAEUME = 4                   # darunter „vorläufig“
ANALYSTEN_GRENZE = 5
IDENTITAET = ('isin', 'currency', 'security_type', 'share_class')
FELDER = {'umsatz': 'revenue_avg', 'gewinn': 'eps_now'}
PROZENT_GRUND = ('Prozentwert offen: Das Umsatzmodell je Firma ist im Test ungenauer als das eigene Durchschnittswachstum '
                 '(Messung 23.12.2026)')


def _zahl(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _zeit(s):
    try:
        t = dt.datetime.fromisoformat(str(s).replace(' UTC', '+00:00').replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else None


def _frisch(s, jetzt, stunden):
    t = _zeit(s)
    return t is not None and -1 <= (jetzt - t).total_seconds() / 3600 <= stunden


def gesamtsignal(treiber):
    """Ein Signal je Titel aus den Branchentreibern. Gegenläufige Treiber ergeben „widerspruch“, kein Saldo."""
    s = {z.get('richtungssignal') for z in treiber or []}
    if {'mehr', 'weniger'} <= s:
        return 'widerspruch'
    return next((k for k in ('mehr', 'weniger', 'gleich') if k in s), None)


def konsens(fund, symbol, jetzt):
    """Geprüfter Konsens als (Block, Grund)."""
    e = (fund or {}).get('revenue_estimates')
    if not isinstance(e, dict) or fund.get('symbol') != symbol:
        return None, 'kein Konsens zu dieser Notierung'
    if e.get('method') != KONSENS_METHODE or e.get('usable') is not True or not e.get('currency'):
        return None, e.get('reason') or 'Konsens nicht nutzbar'
    if not _frisch(e.get('as_of'), jetzt, KONSENS_MAX_ALTER_TAGE * 24):
        return None, f'Konsens älter als {KONSENS_MAX_ALTER_TAGE} Tage'
    jahre = {}
    for k in ('0y', '+1y'):
        p = (e.get('periods') or {}).get(k) or {}
        try:
            dt.date.fromisoformat(p.get('fiscal_end') or '')
        except ValueError:
            return None, 'Geschäftsjahresende fehlt'
        if not _zahl(p.get('revenue_avg')) or p['revenue_avg'] <= 0:
            return None, 'Umsatzkonsens nicht positiv'
        jahre[k] = {f: p.get(f) if _zahl(p.get(f)) else None for f in ('revenue_avg', 'analysts', 'eps_now', 'eps_90d')}
        jahre[k]['fiscal_end'] = p['fiscal_end']
    return {'as_of': e['as_of'], 'currency': e['currency'], 'jahre': jahre}, None


def stand_bauen(treiber, universum, fund_von, jetzt):
    if treiber.get('methode') != TREIBER_METHODE or treiber.get('scoreContribution') != 0:
        raise ValueError('Treiberdatei: unbekannte Methode')
    if not _frisch(treiber.get('generatedAt'), jetzt, TREIBER_MAX_ALTER_H):
        raise ValueError(f'Treiberdatei älter als {TREIBER_MAX_ALTER_H} Stunden')
    zeilen, offen, gesehen, doppelt = [], {}, set(), set()

    def grund(g):
        offen[g] = offen.get(g, 0) + 1
    titel = {}
    for x in (treiber.get('titel') or {}).values():
        s = (x.get('inputIdentity') or {}).get('listing_symbol')
        (doppelt if s in titel else gesehen).add(s)
        titel[s] = x
    for r in universum.get('kandidaten') or []:
        s = r.get('listing_symbol')
        x = titel.get(s)
        if not isinstance(s, str) or not re.fullmatch(r'[^:\s]+:[^:\s]+', s) or x is None or s in doppelt:
            grund('Notierung fehlt oder ist nicht eindeutig')
            continue
        i = x['inputIdentity']
        if not r.get('isin') or i.get('isin') != r['isin'] or i.get('currency') != r.get('currency'):
            grund('ISIN oder Währung weicht ab')
            continue
        signal = gesamtsignal(x.get('treiber'))
        if signal is None:
            grund('kein Richtungssignal')
            continue
        k, g = konsens(fund_von(s), s, jetzt)
        if k is None:
            grund(g)
            continue
        zeilen.append({'inputIdentity': {'listing_symbol': s, **{f: r.get(f) for f in IDENTITAET}},
                       'region': region(r.get('country')), 'sektor': r.get('sector'), 'branche': x.get('branche'), 'signal': signal,
                       'treiber': [{'treiber': z['treiber'], 'reihe': z.get('reihe'), 'signal': z['richtungssignal'],
                                    'quelle': z.get('richtung_quelle')} for z in x['treiber'] if z.get('richtungssignal')],
                       'konsens': k})
    e = treiber.get('eingaben') or {}
    return {'schema': 1, 'methode': METHODE, 'stand': jetzt.isoformat(timespec='seconds'), 'scoreContribution': 0,
            'prozentwert': None, 'prozentwert_grund': PROZENT_GRUND,
            'eingaben': {'treiber': treiber['generatedAt'], 'reihen_sha256': e.get('reihen_sha256'),
                         'branchen_reviewed_on': e.get('branchen_reviewed_on'), 'universum': universum.get('stand')},
            'offen': dict(sorted(offen.items())), 'zeilen': zeilen}


def stand_schreiben(stand, ordner):
    """Ein Stand je UTC-Tag; der erste bleibt. mtime=0: gleicher Inhalt ergibt dieselben Bytes."""
    pfad = ordner / f'{stand["stand"][:10]}.json.gz'
    if pfad.exists() or not stand['zeilen']:
        return None
    ordner.mkdir(parents=True, exist_ok=True)
    pfad.write_bytes(gzip.compress(json.dumps(stand, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), mtime=0))
    return pfad


def _lies(pfad):
    try:
        return json.loads(pfad.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _datei(symbol):
    return f'fundamentals/{symbol.replace(":", "_")}.json'


def nachtrag(repo, ordner, bis, ref='HEAD'):
    """Stände aus der Git-Historie: gleiche Prüfungen, Zeitpunkt ist der letzte Commit des Tages."""
    def git(*a, **k):
        return subprocess.run(['git', '-C', str(repo), *a], capture_output=True, check=True, **k).stdout
    neu = []
    tag = BEGINN
    while tag <= bis:
        if not (ordner / f'{tag}.json.gz').exists():
            z = git('log', '-1', '--format=%H %cI', f'--until={tag}T23:59:59+00:00', ref).decode().split()
            if z:
                def lese(pfade, commit=z[0]):
                    roh = git('cat-file', '--batch', input='\n'.join(f'{commit}:value_radar/daten/{p}' for p in pfade).encode() + b'\n')
                    aus, i = {}, 0
                    for p in pfade:
                        j = roh.index(b'\n', i)
                        kopf = roh[i:j].split()
                        i = j + 1
                        if kopf[-1] != b'missing':
                            n = int(kopf[-1])
                            aus[p] = json.loads(roh[i:i + n])
                            i += n + 1
                    return aus
                k = lese(['cf_wirtschaft_treiber.json', 'cf_universum.json'])
                if len(k) == 2:
                    u = k['cf_universum.json']
                    f = lese([_datei(r['listing_symbol']) for r in u['kandidaten'] if r.get('listing_symbol')])
                    jetzt = dt.datetime.fromisoformat(z[1]).astimezone(dt.timezone.utc)
                    if jetzt.date() == tag:
                        s = stand_bauen(k['cf_wirtschaft_treiber.json'], u, lambda s: f.get(_datei(s)), jetzt)
                        s['nachtrag'] = {'commit': z[0]}
                        if stand_schreiben(s, ordner):
                            neu.append(str(tag))
        tag += dt.timedelta(days=1)
    return neu


def _tage(a, b):
    return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)


def aenderung(a, b, jahr, feld):
    """Konsensänderung für dasselbe Geschäftsjahr; None bei anderer Identität, Währung oder nicht positivem Ausgangswert."""
    ka, kb = a['konsens'], b['konsens']
    if a['inputIdentity'] != b['inputIdentity'] or ka['currency'] != kb['currency'] or _zeit(ka['as_of']) >= _zeit(kb['as_of']):
        return None
    p = ka['jahre'][jahr]
    q = next((v for v in kb['jahre'].values() if _tage(v['fiscal_end'], p['fiscal_end']) <= GJ_TOLERANZ_TAGE), None)
    if not q or not _zahl(p[feld]) or not _zahl(q[feld]) or p[feld] <= 0:
        return None
    return q[feld] / p[feld] - 1


def vorrevision(z, jahr):
    p = z['konsens']['jahre'][jahr]
    return p['eps_now'] / p['eps_90d'] - 1 if _zahl(p['eps_now']) and _zahl(p['eps_90d']) and p['eps_90d'] > 0 else None


def _mediane(zeilen_werte, schluessel, minimum):
    """Median der Titel ohne klare Richtung („gleich“) je Gruppe."""
    g = {}
    for z, w in zeilen_werte:
        if z['signal'] == 'gleich' and w is not None:
            g.setdefault(schluessel(z), []).append(w)
    return {k: st.median(v) for k, v in g.items() if len(v) >= minimum}


VERGLEICHE = {'region': (lambda z: z['region'], MIN_REGION), 'region_sektor': (lambda z: (z['region'], z['sektor']), MIN_SEKTOR)}


def _kennzahl(werte, minimum):
    if len(werte) < minimum:
        return {'n': len(werte), 'grund': f'zu wenige Werte (unter {minimum})'}
    klar = [w for w in werte if w != 0]
    return {'n': len(werte), 'median': round(st.median(werte), 4) + 0.0,
            'in_signalrichtung': round(sum(w > 0 for w in klar) / len(klar), 3) if klar else None, 'unveraendert': len(werte) - len(klar)}


def _gruppen(paare):
    """paare: (Zeile, Vorzeichen × Abweichung vom Vergleich, Vorrevision in Signalrichtung oder None)"""
    aus = {'alle': _kennzahl([w for _, w, _ in paare], MIN_PAARE)}
    teil = {}
    for z, w, v in paare:
        n = z['konsens']['jahre']['+1y']['analysts']
        ks = [f'signal:{z["signal"]}']
        if n is not None:
            ks.append('analysten:' + ('unter_5' if n < ANALYSTEN_GRENZE else 'ab_5'))
        if v is not None:
            ks.append('konsens_zuvor:' + ('schon_in_richtung' if v > 0 else 'noch_nicht'))
        ks += {f'treiber:{t["treiber"]}:{t["signal"]}' for t in z['treiber'] if t['signal'] == z['signal']}
        ks.append('quelle:' + ('messung' if any(t['quelle'] == 'messung' and t['signal'] == z['signal'] for t in z['treiber']) else 'branche'))
        for k in ks:
            teil.setdefault(k, []).append(w)
    aus['gruppen'] = {k: _kennzahl(v, MIN_GRUPPE) for k, v in sorted(teil.items())}
    return aus


def staende_laden(ordner):
    aus = []
    for f in sorted(ordner.glob('*.json.gz')):
        d = json.loads(gzip.decompress(f.read_bytes()))
        if d.get('methode') == METHODE and d.get('scoreContribution') == 0 and d['stand'][:10] == f.name[:10]:
            aus.append((dt.date.fromisoformat(f.name[:10]), {z['inputIdentity']['listing_symbol']: z for z in d['zeilen']}))
    return aus


def auswerten(staende, jetzt):
    horizonte = {}
    for name, h in HORIZONTE.items():
        sammel = {(f, v): [] for f in FELDER for v in VERGLEICHE}
        starts = []
        for t0, z0 in staende:
            spaeter = [(abs((t1 - t0).days - h), t1, z1) for t1, z1 in staende if abs((t1 - t0).days - h) <= TOLERANZ_TAGE]
            if not spaeter:
                continue
            z1 = min(spaeter, key=lambda x: x[:2])[2]
            vor = [(z, vorrevision(z, '+1y')) for z in z0.values()]
            genutzt = False
            for f, feld in FELDER.items():
                roh = [(z, aenderung(z, z1[s], '+1y', feld) if s in z1 else None) for s, z in z0.items()]
                for v, (key, minimum) in VERGLEICHE.items():
                    med, medv = _mediane(roh, key, minimum), _mediane(vor, key, minimum)
                    for (z, w), (_, vr) in zip(roh, vor):
                        if z['signal'] not in ('mehr', 'weniger') or w is None or key(z) not in med:
                            continue
                        vz = 1 if z['signal'] == 'mehr' else -1
                        sammel[f, v].append((z, vz * (w - med[key(z)]), vz * (vr - medv[key(z)]) if vr is not None and key(z) in medv else None))
                        genutzt = True
            if genutzt:
                starts.append(t0)
        zr = (starts[-1] - starts[0]).days // h + 1 if starts else 0
        horizonte[name] = {'starttage': len(starts), 'unabhaengige_zeitraeume': zr, 'vorlaeufig': zr < MIN_ZEITRAEUME,
                           **{f: {v: _gruppen(sammel[f, v]) for v in VERGLEICHE} for f in FELDER}}
    letzter = {}
    if staende:
        for z in staende[-1][1].values():
            letzter[z['signal']] = letzter.get(z['signal'], 0) + 1
    return {'schema': 1, 'methode': METHODE, 'ausgewertet': jetzt.isoformat(timespec='seconds'), 'scoreContribution': 0,
            'staende': len(staende), 'erster_stand': str(staende[0][0]) if staende else None,
            'letzter_stand': str(staende[-1][0]) if staende else None, 'signale_letzter_stand': letzter,
            'prozentwert': None, 'prozentwert_grund': PROZENT_GRUND,
            'regeln': {'horizonte_tage': HORIZONTE, 'toleranz_tage': TOLERANZ_TAGE, 'geschaeftsjahr': 'nächstes Geschäftsjahr am Starttag',
                       'vergleich': 'Median der Titel mit Signal „gleich“', 'min_region': MIN_REGION, 'min_sektor': MIN_SEKTOR,
                       'min_paare': MIN_PAARE, 'min_gruppe': MIN_GRUPPE, 'min_zeitraeume': MIN_ZEITRAEUME},
            'grenzen': ['Wenige Treiber bewegen viele Titel: Die Zahl der Paare überschätzt die Zahl unabhängiger Belege.',
                        'Überlappende Zeiträume und gleiche Titel in mehreren Paaren: kein Signifikanztest.',
                        'Titel, die später nicht mehr im Universum stehen, fallen heraus.'],
            'horizonte': horizonte}


def main(argv):
    ordner, jetzt = DATEN / 'treiber_konsens', dt.datetime.now(dt.timezone.utc)
    if argv[:1] == ['stand']:
        s = stand_bauen(_lies(DATEN / 'cf_wirtschaft_treiber.json') or {}, _lies(DATEN / 'cf_universum.json') or {},
                        lambda s: _lies(DATEN / _datei(s)), jetzt)
        print('Treiber gegen Konsens:', stand_schreiben(s, ordner) or 'Tagesstand schon vorhanden oder leer', len(s['zeilen']), 'Titel; offen', s['offen'])
    elif argv[:1] == ['nachtrag']:
        print('Nachgetragen:', nachtrag(DATEN.parents[1], ordner, jetzt.date(), *argv[1:2]))
    else:
        e, ziel = auswerten(staende_laden(ordner), jetzt), DATEN / 'cf_treiber_konsens.json'
        alt = _lies(ziel) or {}
        if {**alt, 'ausgewertet': None} != json.loads(json.dumps({**e, 'ausgewertet': None})):
            ziel.write_text(json.dumps(e, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
        print(f'Treiber gegen Konsens: {e["staende"]} Stände, {e["signale_letzter_stand"]};',
              {k: v['umsatz']['region']['alle']['n'] for k, v in e['horizonte'].items()}, 'Umsatzpaare')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
