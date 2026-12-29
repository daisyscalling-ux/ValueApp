"""Messung: Insiderkäufe aus SEC-Formular 4 (insider_messung_v1, seit 29.12.2026).

Frage des Nutzers: Lohnen sich Insiderkäufe als Kontext für die US-Titel? Gemessen werden Häufigkeit, Höhe und die Rendite danach.
Nur Messung: kein Commit, scoreContribution 0. Workflow insider-messung.yml, Ergebnis als Artefakt.

Quelle: SEC Insider Transactions Data Sets (Quartalsdateien aus den Formularen 3, 4 und 5), abgerufen mit SEC_USER_AGENT.
Regeln:
- Identität: CIK aus cf_sec_8k.json (dort gegen Kürzel und SEC-Meldungsliste geprüft). Titel ohne geprüfte CIK bleiben draußen.
- Kauf: Formular 4, Code P (Kauf am Markt oder privat) und Zugang A, Preis über 0. Zuteilungen (A), Optionen (M) und Schenkungen zählen nicht.
- Insider: Vorstand oder Aufsichtsrat (Officer, Director). Reine Großaktionäre ab 10 % zählen nicht.
- Änderungsmeldungen (4/A) zählen nicht, sonst doppelt.
- Ereignis: Titel und Meldemonat. Rendite ab dem Folgemonat, also nur mit Wissen, das am Monatsende vorlag; abzüglich Median der
  gemessenen US-Titel derselben Monate. t-Wert über Meldemonate, weil Ereignisse eines Monats voneinander abhängen.
Grenzen: heutiges Universum (Überlebende), daher nur Vergleich innerhalb des Universums; Monatsrenditen erst ab 2022.
Namen der Insider werden nicht ausgegeben, nur ihre Anzahl.
"""
import collections
import csv
import datetime as dt
import io
import json
import math
import os
import pathlib
import re
import statistics
import sys
import time
import urllib.request
import zipfile

METHODE = 'insider_messung_v1'
SEITE = 'https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets'
AB = '2022q1'
PAUSE_S = 1.0
HORIZONTE = (3, 6, 12)
GROSS_USD = 250_000
FRAGLICH_USD = 100_000_000      # vermutlich Eingabefehler oder Umstrukturierung: ausgewiesen, nicht gezählt
SPALTEN = {
    'SUBMISSION.tsv': ('ACCESSION_NUMBER', 'FILING_DATE', 'DOCUMENT_TYPE', 'ISSUERCIK'),
    'REPORTINGOWNER.tsv': ('ACCESSION_NUMBER', 'RPTOWNERCIK', 'RPTOWNER_RELATIONSHIP'),
    'NONDERIV_TRANS.tsv': ('ACCESSION_NUMBER', 'TRANS_DATE', 'TRANS_CODE', 'TRANS_SHARES', 'TRANS_PRICEPERSHARE', 'TRANS_ACQUIRED_DISP_CD'),
}


def zahl(x):
    try:
        n = float(x)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def datum(x):
    for f in ('%d-%b-%Y', '%Y-%m-%d'):
        try:
            return dt.datetime.strptime(str(x).strip().title() if f[1] == 'd' else str(x).strip(), f).date().isoformat()
        except ValueError:
            pass
    return None


def tabelle(z, name):
    """Zeilen einer Tabelle; fehlende Spalten sind ein Fehler, keine stille Lücke."""
    pfad = next((n for n in z.namelist() if n.split('/')[-1].upper() == name.upper()), None)
    if not pfad:
        raise ValueError(f'{name} fehlt in der Quartalsdatei')
    csv.field_size_limit(10**7)
    leser = csv.DictReader(io.TextIOWrapper(z.open(pfad), encoding='utf-8', errors='replace', newline=''), delimiter='\t', quoting=csv.QUOTE_NONE)
    fehlt = [s for s in SPALTEN[name] if s not in (leser.fieldnames or [])]
    if fehlt:
        raise ValueError(f'{name}: Spalten fehlen {fehlt}, vorhanden {leser.fieldnames}')
    return leser


def quartal(roh, ciks):
    """Käufe und Verkäufe je Meldung für die gesuchten CIK: [{cik, gemeldet, art, wert, insider, fraglich}]."""
    with zipfile.ZipFile(io.BytesIO(roh)) as z:
        meld = {}
        for r in tabelle(z, 'SUBMISSION.tsv'):
            c = zahl(r['ISSUERCIK'])
            if c is not None and int(c) in ciks and r['DOCUMENT_TYPE'].strip() == '4' and datum(r['FILING_DATE']):
                meld[r['ACCESSION_NUMBER']] = {'cik': int(c), 'gemeldet': datum(r['FILING_DATE']), 'plan': r.get('AFF10B5ONE') in ('1', 'true')}
        wer = collections.defaultdict(set)
        for r in tabelle(z, 'REPORTINGOWNER.tsv'):
            if r['ACCESSION_NUMBER'] in meld and re.search('officer|director', r['RPTOWNER_RELATIONSHIP'] or '', re.I):
                wer[r['ACCESSION_NUMBER']].add(r['RPTOWNERCIK'])
        summe = collections.defaultdict(float)
        for r in tabelle(z, 'NONDERIV_TRANS.tsv'):
            a, art = r['ACCESSION_NUMBER'], (r['TRANS_CODE'], r['TRANS_ACQUIRED_DISP_CD'])
            n, p = zahl(r['TRANS_SHARES']), zahl(r['TRANS_PRICEPERSHARE'])
            if a in wer and art in (('P', 'A'), ('S', 'D')) and n and p and n > 0 and p > 0:
                summe[(a, 'kauf' if art[0] == 'P' else 'verkauf')] += n * p
    return [{**meld[a], 'art': art, 'wert': round(w), 'insider': sorted(wer[a]), 'fraglich': w > FRAGLICH_USD} for (a, art), w in summe.items()]


def ereignisse(meldungen, titel):
    """{(Titel, Monat): {wert, insider, meldungen}} der Käufe, ohne fragliche Beträge."""
    out = {}
    for m in meldungen:
        if m['art'] != 'kauf' or m['fraglich']:
            continue
        e = out.setdefault((titel[m['cik']], m['gemeldet'][:7]), {'wert': 0, 'insider': set(), 'meldungen': 0})
        e['wert'] += m['wert']
        e['insider'] |= set(m['insider'])
        e['meldungen'] += 1
    return out


def monat_plus(m, n):
    j, k = divmod(int(m[:4]) * 12 + int(m[5:]) - 1 + n, 12)
    return f'{j}-{k + 1:02d}'


def rendite(reihe, monat, horizont):
    """Summe der Log-Renditen der Folgemonate; None, wenn ein Monat fehlt."""
    w = [reihe.get(monat_plus(monat, i)) for i in range(1, horizont + 1)]
    return sum(w) if all(x is not None for x in w) else None


def wirkung(schluessel, reihen, horizont):
    """Mehrrendite gegen den Median aller Titel; t-Wert über Monatsmittel."""
    median, je_monat, alle = {}, collections.defaultdict(list), []
    for t, m in schluessel:
        r = rendite(reihen.get(t, {}), m, horizont)
        if r is None:
            continue
        if m not in median:
            median[m] = statistics.median([x for x in (rendite(q, m, horizont) for q in reihen.values()) if x is not None])
        d = math.exp(r) - math.exp(median[m])
        je_monat[m].append(d)
        alle.append(d)
    if len(alle) < 20 or len(je_monat) < 6:
        return {'ereignisse': len(alle), 'offen': 'zu wenige Ereignisse'}
    mm = [statistics.mean(v) for v in je_monat.values()]
    return {'ereignisse': len(alle), 'monate': len(mm), 'mittel_pct': round(statistics.mean(alle) * 100, 2), 'median_pct': round(statistics.median(alle) * 100, 2),
            'besser_als_median_pct': round(sum(x > 0 for x in alle) / len(alle) * 100, 1),
            # Überlappende Zeiträume: Standardfehler mit dem Horizont vergrößert (vorsichtig, keine genaue Korrektur).
            't_monate': round(statistics.mean(mm) / (statistics.stdev(mm) / math.sqrt(len(mm)) * math.sqrt(horizont)), 2)}


def auswerten(meldungen, titel, reihen):
    e = ereignisse(meldungen, titel)
    ende = max((m['gemeldet'] for m in meldungen), default=None)
    jahr = monat_plus(ende[:7], -11) if ende else ''
    letzte = {t for t, m in e if m >= jahr}
    vk = collections.Counter(titel[m['cik']] for m in meldungen if m['art'] == 'verkauf' and m['gemeldet'][:7] >= jahr)
    gruppen = {
        'alle Käufe': list(e),
        f'ab {GROSS_USD // 1000} Tsd. $': [k for k, v in e.items() if v['wert'] >= GROSS_USD],
        'mindestens 2 Insider': [k for k, v in e.items() if len(v['insider']) >= 2],
        'mindestens 3 Insider': [k for k, v in e.items() if len(v['insider']) >= 3],
    }
    # Vergleich: Titel mit irgendeinem Kauf in allen übrigen Monaten. Ein Vorteil hier käme vom Titel, nicht vom Kauf.
    monate = sorted({m for _, m in e})
    gruppen['Vergleich: gleiche Titel, Monate ohne Kauf'] = [(t, m) for t in {t for t, _ in e} for m in monate if (t, m) not in e]
    return {
        'daten_bis': ende, 'titel_gemessen': len(titel), 'titel_mit_kauf': len({t for t, _ in e}), 'ereignisse': len(e),
        'ereignisse_je_jahr': dict(sorted(collections.Counter(m[:4] for _, m in e).items())),
        'letzte_12_monate': {'ab': jahr, 'titel_mit_kauf': len(letzte), 'titel_mit_verkauf': len(vk),
                             f'titel_ab_{GROSS_USD}': len({t for (t, m), v in e.items() if m >= jahr and v['wert'] >= GROSS_USD}),
                             'titel_ab_2_insidern': len({t for (t, m), v in e.items() if m >= jahr and len(v['insider']) >= 2})},
        'kaufwert_median_usd': round(statistics.median([v['wert'] for v in e.values()])) if e else None,
        'fraglich': [{'titel': titel[m['cik']], 'gemeldet': m['gemeldet'], 'wert': m['wert']} for m in meldungen if m['art'] == 'kauf' and m['fraglich']],
        'wirkung': {g: {f'{h} Monate': wirkung(k, reihen, h) for h in HORIZONTE} for g, k in gruppen.items()},
        'liste': [{'titel': t, 'monat': m, 'wert_usd': v['wert'], 'insider': len(v['insider']), 'meldungen': v['meldungen']} for (t, m), v in sorted(e.items())],
    }


def links(html):
    """{Quartal: URL} aus der Seite der SEC, ab AB."""
    out = {}
    for h in re.findall(r'href="([^"]*?(\d{4}q[1-4])_form345\.zip)"', html, re.I):
        if h[1].lower() >= AB:
            out[h[1].lower()] = h[0] if h[0].startswith('https://www.sec.gov/') else 'https://www.sec.gov' + h[0]
    return dict(sorted(out.items()))


def titel_laden(basis):
    sec = json.loads((basis / 'cf_sec_8k.json').read_text(encoding='utf-8'))['titel']
    out = {}
    for s, t in sorted(sec.items()):
        i = t.get('identity') or {}
        if 'offen' not in t and i.get('cik'):
            out.setdefault(int(i['cik']), s)      # mehrere Gattungen einer Firma: ein Titel
    return out


def main(ziel):
    ua = os.getenv('SEC_USER_AGENT', '')
    if not ua:
        print('SEC_USER_AGENT fehlt; keine Abfrage ohne den vorgesehenen User-Agent.')
        return 1
    basis = pathlib.Path(__file__).resolve().parents[1] / 'daten'
    titel = titel_laden(basis)
    archiv = json.loads((basis / 'cf_monatsrenditen_archiv.json').read_text(encoding='utf-8'))['reihen']
    reihen = {t: dict(archiv[t]['renditen']) for t in titel.values() if t in archiv}

    def holen(url):
        time.sleep(PAUSE_S)
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': ua, 'Accept-Encoding': 'identity'}), timeout=90) as r:
            return r.read()
    q = links(holen(SEITE).decode('utf-8', 'replace'))
    print('Quartale:', ', '.join(q) or 'keine gefunden')
    if not q:
        return 1
    meldungen = []
    for name, url in q.items():
        neu = quartal(holen(url), titel)      # jeder Fehler bricht ab: keine halbe Messung
        meldungen += neu
        print(name, len(neu), 'Meldungen, davon Käufe', sum(m['art'] == 'kauf' for m in neu))
    aus = auswerten(meldungen, titel, reihen)
    pathlib.Path(ziel).write_text(json.dumps({'method': METHODE, 'scoreContribution': 0, 'quelle': SEITE, 'quartale': q,
                                              'erstellt': dt.datetime.now(dt.timezone.utc).isoformat(), 'titel_mit_renditen': len(reihen), **aus}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in aus.items() if k != 'liste'}, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
