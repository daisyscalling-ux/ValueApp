"""Probelauf der KI-Auswahl (ereignis_einzeln_v1) an festen Schlagzeilen, mit vorab festgelegter Erwartung.

Nur von Hand über news-trends-ki mit art = probe, auf jedem Branch. Schreibt nichts in daten/ und verändert die App nicht.
Eingabe: probelauf_20261226.json (Schlagzeilen vom 26.12.2026; erwartet je Ereignis: melden, nicht oder offen).
„offen“ heißt: beides vertretbar, zählt nicht. Ziel: mindestens 80 % der Pflicht-Meldungen, höchstens 1 falsche je Lauf.
"""
import datetime as dt
import json
import sys
from pathlib import Path

import ki_aktualisierung as K

ZIEL_ANTEIL, MAX_FALSCH = 0.8, 1
VARIANTEN = {'ohne Denken': {'type': 'disabled'}, 'mit Denken': {'type': 'adaptive'}}   # je Variante zwei Aufrufe


def bewerten(erwartet, urteile):
    """erwartet und urteile je Schlagzeilen-ID -> Kennzahlen."""
    pflicht = [i for i, e in erwartet.items() if e == 'melden']
    gemeldet = {i for i, u in urteile.items() if u in ('chance', 'risiko')}
    fehlt, falsch = [i for i in pflicht if i not in gemeldet], [i for i, e in erwartet.items() if e == 'nicht' and i in gemeldet]
    return {'pflicht': len(pflicht), 'getroffen': len(pflicht) - len(fehlt), 'fehlt': fehlt, 'falsch': falsch, 'ohneEntscheidung': [i for i in erwartet if i not in urteile],
            'ziel': len(pflicht) - len(fehlt) >= ZIEL_ANTEIL * len(pflicht) and len(falsch) <= MAX_FALSCH}


def probe(client, d, roh, namen, laeufe=2):
    text, ids, ideen = K.nachricht(roh, [], d['zeilen'], d['markt'], namen)
    nach_titel = {(z['symbol'], z['title']): i for i, z in ids.items()}
    erwartet = {nach_titel[e['symbol'], e['title']]: e['erwartet'] for e in d['erwartet']}
    out = []
    for variante, denken in ((v, d) for v, d in VARIANTEN.items() for _ in range(laeufe)):
        a = K.fragen(client, text, denken)
        kopf = {'variante': variante, 'stop': a.stop_reason, 'ein': a.usage.input_tokens, 'aus': a.usage.output_tokens, 'usd': round(a.usage.input_tokens * K.KO.PREIS_EIN + a.usage.output_tokens * K.KO.PREIS_AUS, 6)}
        if a.stop_reason != 'end_turn':
            out.append(kopf)
            continue
        antwort = json.loads(next(b.text for b in a.content if b.type == 'text'))
        urteile = {}
        for e in antwort.get('ereignisse') or []:
            urteile.setdefault(e.get('id'), e.get('urteil'))
        n, i, v = K.pruefen(antwort, roh, [], ids, ideen, dt.datetime.fromisoformat(d['jetzt']), namen)
        out.append({**kopf, **bewerten(erwartet, urteile), 'verworfen': v, 'urteile': urteile, 'neuigkeiten': n, 'neueIdeen': i, 'antwort': antwort})
    return ids, erwartet, out


def main(daten, ziel):
    import anthropic
    d = json.loads(Path(__file__).with_name('probelauf_20261226.json').read_text(encoding='utf8'))
    ids, erwartet, laeufe = probe(anthropic.Anthropic(max_retries=2, timeout=300), d, json.loads(K.CR.IDEEN.read_text(encoding='utf8')), d['namen'])
    Path(ziel).write_text(json.dumps({'laeufe': laeufe, 'erwartet': erwartet}, ensure_ascii=False, indent=1), encoding='utf8')
    for i, e in erwartet.items():
        print(f"{i:5}{e:8}{' / '.join(str(x.get('urteile', {}).get(i)) for x in laeufe):56}{ids[i]['symbol']} | {ids[i]['title'][:110]}")
    for x in laeufe:
        print(json.dumps({k: w for k, w in x.items() if k not in ('urteile', 'neuigkeiten', 'neueIdeen', 'antwort')}, ensure_ascii=False))
        for n in x.get('neuigkeiten', []):
            print('  ', n['aktie'], n['art'], n['idee'], '|', n['satz'])
    return 0


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
