"""Studie: KGV-Niveau und Folgerenditen (29.11.2026, Entscheidung des Nutzers „Kalibrierung messen“). Nur Messung.

Daten: Jahresblöcke je Aktie der Ergänzungsdateien (daten/fundamentals/*.json, per_share): Jahresendkurs, Gewinn je Aktie
(verwässert, sonst unverwässert), Dividende je Aktie. Firmenjahr t zählt mit positivem Gewinn, KGV 0–200, drei Vorjahren mit
positivem Gewinn und Kursen für t+1 und t+2; Renditen mit Dividenden, Ausreißer (1 Jahr außerhalb −90 % bis +300 %) zählen nicht.
Überrendite = Rendite minus Median aller Firmen desselben Jahres. Maßstäbe: festes KGV 15 (absolut), Median-KGV aller Firmen
desselben Jahres (relativ), eigener Median der drei Vorjahre (historisch). Kennzahl: Rangkorrelation (Spearman).
Grenze: nur heutige Indexmitglieder (Survivorship); das schönt Renditen, nicht das gezahlte KGV-Niveau.
Aufruf: python value_radar/studien/kgv_niveau.py [daten/fundamentals]
"""
import glob
import json
import math
import statistics as st
import sys


def beobachtungen(ordner):
    obs = []
    for f in sorted(glob.glob(f'{ordner}/*.json')):
        try:
            d = json.load(open(f, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        js = sorted([j for j in (d.get('per_share') or {}).get('jahre') or [] if (j.get('kurs') or {}).get('schluss')], key=lambda j: j['end'])
        r = [(j['end'][:4], j['kurs']['schluss'], j['fields'].get('eps_diluted') or j['fields'].get('eps_basic'), j['kurs'].get('dividende_je_aktie') or 0) for j in js]
        for i in range(3, len(r) - 2):
            y, p, e, _ = r[i]
            if not e or e <= 0 or not p:
                continue
            hist = [r[k][1] / r[k][2] for k in range(i - 3, i) if r[k][2] and r[k][2] > 0]
            pe = p / e
            if len(hist) < 3 or not 0 < pe < 200 or not r[i + 1][1] or not r[i + 2][1]:
                continue
            r1 = (r[i + 1][1] + r[i + 1][3]) / p - 1
            r2 = (r[i + 2][1] + r[i + 1][3] + r[i + 2][3]) / p - 1
            if -0.9 < r1 < 3 and -0.95 < r2 < 5:
                obs.append({'y': y, 'pe': pe, 'hist': st.median(hist), 'r1': r1, 'r2': r2})
    return obs


def _rang(xs):
    o = sorted(range(len(xs)), key=lambda i: xs[i]); r = [0] * len(xs)
    for k, i in enumerate(o):
        r[i] = k
    return r


def spearman(a, b):
    ra, rb = _rang(a), _rang(b); n = len(a); ma, mb = sum(ra) / n, sum(rb) / n
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))


def auswerten(obs):
    jahre = sorted({o['y'] for o in obs})
    m1 = {y: st.median(o['r1'] for o in obs if o['y'] == y) for y in jahre}
    m2 = {y: st.median(o['r2'] for o in obs if o['y'] == y) for y in jahre}
    mpe = {y: st.median(o['pe'] for o in obs if o['y'] == y) for y in jahre}
    e1 = [o['r1'] - m1[o['y']] for o in obs]; e2 = [o['r2'] - m2[o['y']] for o in obs]
    out = {'n': len(obs), 'markt_kgv_je_jahr': {y: round(mpe[y], 1) for y in jahre},
           'markt_kgv_median': round(st.median(mpe.values()), 1), 'rangkorrelation': {}}
    for name, gap in (('absolut_kgv15', [math.log(o['pe'] / 15) for o in obs]), ('relativ_markt', [math.log(o['pe'] / mpe[o['y']]) for o in obs]),
                      ('historisch_eigen', [math.log(o['pe'] / o['hist']) for o in obs])):
        out['rangkorrelation'][name] = {'1_jahr': round(spearman(gap, e1), 3), '2_jahre': round(spearman(gap, e2), 3)}
    return out


if __name__ == '__main__':
    print(json.dumps(auswerten(beobachtungen(sys.argv[1] if len(sys.argv) > 1 else 'value_radar/daten/fundamentals')), ensure_ascii=False, indent=1))
