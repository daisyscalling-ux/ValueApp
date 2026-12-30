"""Baut die Datendateien des Artefakts „Einstiegspunkte“ (P111): titel.json, anweisungen.json und Pakete mit Protokollen.

Aufruf: python3 -B bauen.py <datenordner> <protokollordner> <zielordner>
Die Protokolle stammen von ROIC.ai und gehören nicht ins öffentliche Repo; der Zielordner muss außerhalb liegen.
"""
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import einstiegspunkte as EP  # noqa: E402

JE_PAKET = 30


def format_text(schema, name):
    """Antwortformat als Text: Im Artefakt gibt es kein erzwungenes JSON-Schema, geprüft wird danach im Browser."""
    felder = schema['properties'][name]['items']['properties']
    muster = {k: (True if v['type'] == 'boolean' else 1 if v['type'] == 'integer' else '|'.join(v.get('enum', ['…']))) for k, v in felder.items()}
    return f'\nAntworte nur mit einem JSON-Objekt dieser Form, ohne weiteren Text: {json.dumps({name: [muster]}, ensure_ascii=False)}\n\n'


def bauen(daten, protokolle, ziel, jetzt):
    calls = {c['ticker']: c for c in json.loads((daten / 'cf_earnings.json').read_text(encoding='utf8'))['calls']}
    titel, pakete = [], [{}]
    for k in sorted(json.loads((daten / 'cf_universum.json').read_text(encoding='utf8'))['kandidaten'], key=lambda k: k['ticker']):
        t, call = k['ticker'], calls.get(k['ticker'])
        if not k.get('listing_symbol'):   # ohne eindeutige Notierung keine Auswertung
            titel.append({'t': t, 'l': '', 'i': k.get('isin') or '', 'w': k.get('currency') or '', 'n': k.get('name') or t, 'g': 'Börsennotierung nicht eindeutig'})
            continue
        f = daten / 'fundamentals' / f"{k['listing_symbol'].replace(':', '_')}.json"
        q = json.loads(f.read_text(encoding='utf8')).get('quartal_konsens') if f.exists() else None
        p = protokolle / f"{t.replace('/', '_')}.json"
        prot = json.loads(p.read_text(encoding='utf8')) if p.exists() else None
        e = {'t': t, 'l': k['listing_symbol'], 'i': k.get('isin') or '', 'w': k.get('currency') or '', 'n': k.get('name') or t}
        if call:
            e.update(d=call['datum'], j=call['jahr'], q=call['quartal'])
        grund = EP.call_grund(call, prot, q, jetzt.date())
        if not grund and not EP.name_passt(t, e['n'], prot['text'], jetzt.date()):
            grund = 'Unklar, ob das Protokoll der Datenquelle zu dieser Firma gehört'
        if grund:
            e['g'] = grund
        else:
            if len(pakete[-1]) >= JE_PAKET:
                pakete.append({})
            pakete[-1][t] = prot['text']
            e.update(p=len(pakete) - 1, s=hashlib.sha256(prot['text'].encode()).hexdigest())
        zeilen = EP.schaetzungen(q, jetzt)
        if zeilen:
            e.update(z=zeilen, za=q['as_of'][:10])
        titel.append(e)
    ziel.mkdir(parents=True, exist_ok=True)

    def schreiben(name, x):
        (ziel / name).write_text(json.dumps(x, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    schreiben('titel.json', {'schema': 1, 'method': EP.METHOD, 'stand': jetzt.isoformat(timespec='seconds'), 'titel': titel})
    schreiben('anweisungen.json', {'method': EP.METHOD, 'modell': EP.MODELL, 'punkte': EP.SYSTEM + format_text(EP.SCHEMA, 'punkte'),
                                   'pruefung': EP.SYSTEM_PRUEFUNG + format_text(EP.SCHEMA_PRUEFUNG, 'urteile')})
    for i, x in enumerate(pakete):
        schreiben(f'protokolle-{i:02d}.json', x)
    gruende = {}
    for e in titel:
        g = e.get('g') or 'auswertbar'
        gruende[g] = gruende.get(g, 0) + 1
    print(len(titel), 'Titel', gruende, len(pakete), 'Pakete; mit Schätzungen', sum('z' in e for e in titel),
          '; längstes Protokoll', max(len(x.encode()) for p in pakete for x in p.values()), 'Byte')


if __name__ == '__main__':
    d, p, z = map(Path, sys.argv[1:4])
    if Path(__file__).resolve().parents[3] in z.resolve().parents:
        sys.exit('Zielordner liegt im Repo; Protokolle dürfen nicht ins öffentliche Repo.')
    bauen(d, p, z, dt.datetime.now(dt.timezone.utc))
