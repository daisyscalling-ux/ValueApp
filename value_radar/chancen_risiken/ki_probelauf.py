"""Probelauf der KI-Auswahl (ereignis_einzeln_v1) an festen Schlagzeilen, mit vorab festgelegter Erwartung.

Nur von Hand über news-trends-ki mit art = probe, auf jedem Branch. Schreibt nichts in daten/ und verändert die App nicht.
Eingabe: probelauf_20261226.json und probelauf_20261230.json (Schlagzeilen der Tage; erwartet je Ereignis: melden, nicht oder offen).
„offen“ heißt: beides vertretbar, zählt nicht. Ziel je Lauf: mindestens 80 % der Pflicht-Meldungen, höchstens 1 falsche,
seit 30.12.2026 dazu mindestens 80 % der festgelegten Richtungen (chance, risiko, neutral) und keine Trendmeldung aus trendNicht.
"""
import datetime as dt
import json
import sys
from pathlib import Path

import ki_aktualisierung as K

ZIEL_ANTEIL, MAX_FALSCH = 0.8, 1


FAELLE = ('probelauf_20261226.json', 'probelauf_20261230.json')


def bewerten(erwartet, urteile, aktie=None, richtung=None):
    """erwartet und urteile je Schlagzeilen-ID -> Kennzahlen. „bekannt“ zählt als getroffen, wenn dieselbe Firma im Lauf schon gemeldet ist."""
    aktie, richtung = aktie or {}, richtung or {}
    pflicht = [i for i, e in erwartet.items() if e == 'melden']
    gemeldet = {i for i, u in urteile.items() if u in K.MELDEN}
    firmen = {aktie.get(i) for i in gemeldet} - {None}
    getroffen = gemeldet | {i for i, u in urteile.items() if u == 'bekannt' and aktie.get(i) in firmen}
    fehlt, falsch = [i for i in pflicht if i not in getroffen], [i for i, e in erwartet.items() if e == 'nicht' and i in gemeldet]
    schief = [i for i, r in richtung.items() if i in gemeldet and urteile[i] != r]
    geprueft = sum(i in gemeldet for i in richtung)
    return {'pflicht': len(pflicht), 'getroffen': len(pflicht) - len(fehlt), 'fehlt': fehlt, 'falsch': falsch, 'ohneEntscheidung': [i for i in erwartet if i not in urteile], 'richtungGeprueft': geprueft, 'richtungFalsch': schief,
            'ziel': len(pflicht) - len(fehlt) >= ZIEL_ANTEIL * len(pflicht) and len(falsch) <= MAX_FALSCH and geprueft - len(schief) >= ZIEL_ANTEIL * geprueft}


def probe(client, d, roh, namen, laeufe=2):
    text, ids, ideen = K.nachricht(roh, [], d['zeilen'], d['markt'], namen, d.get('gemeldet', []))
    nach_titel = {(z['symbol'], z['title']): i for i, z in ids.items()}
    erwartet = {nach_titel[e['symbol'], e['title']]: e['erwartet'] for e in d['erwartet']}
    richtung = {nach_titel[e['symbol'], e['title']]: e['richtung'] for e in d['erwartet'] if 'richtung' in e}
    aktie, nicht = {i: z['symbol'] for i, z in ids.items()}, set(d.get('trendNicht', []))
    out = []
    for _ in range(laeufe):
        a, anfragen = K.fragen_mit_denken(client, text)
        kopf = {'stop': a.stop_reason, 'ein': a.usage.input_tokens, 'aus': a.usage.output_tokens, 'anfragen': len(anfragen), 'mitDenken': K.hat_gedacht(a), 'usd': round(sum(x.usage.input_tokens * K.KO.PREIS_EIN + x.usage.output_tokens * K.KO.PREIS_AUS for x in anfragen), 6)}
        if a.stop_reason != 'end_turn':
            out.append(kopf)
            continue
        antwort = json.loads(next(b.text for b in a.content if b.type == 'text'))
        urteile = {}
        for e in antwort.get('ereignisse') or []:
            urteile.setdefault(e.get('id'), e.get('urteil'))
        n, i, v = K.pruefen(antwort, roh, [], ids, ideen, dt.datetime.fromisoformat(d['jetzt']), namen)
        b = bewerten(erwartet, urteile, aktie, richtung)
        trend = [x['satz'] for x in n if x['aktie'] is None and all(z['title'] in nicht for z in x['belege'])]
        out.append({**kopf, **b, 'trendFalsch': trend, 'ziel': b['ziel'] and not trend, 'verworfen': v, 'urteile': urteile, 'neuigkeiten': n, 'neueIdeen': i, 'antwort': antwort})
    return ids, erwartet, out


def main(daten, ziel):
    import anthropic
    client, alle = anthropic.Anthropic(max_retries=2, timeout=300), {}
    roh = json.loads(K.CR.IDEEN.read_text(encoding='utf8'))
    for name in FAELLE:
        d = json.loads(Path(__file__).with_name(name).read_text(encoding='utf8'))
        ids, erwartet, laeufe = probe(client, d, roh, d['namen'])
        alle[name] = {'laeufe': laeufe, 'erwartet': erwartet}
        Path(ziel).write_text(json.dumps(alle, ensure_ascii=False, indent=1), encoding='utf8')
        print('==', name)
        for i, e in erwartet.items():
            print(f"{i:5}{e:8}{' / '.join(str(x.get('urteile', {}).get(i)) for x in laeufe):28}{ids[i]['symbol']} | {ids[i]['title'][:110]}")
        for x in laeufe:
            print(json.dumps({k: w for k, w in x.items() if k not in ('urteile', 'neuigkeiten', 'neueIdeen', 'antwort')}, ensure_ascii=False))
            for n in x.get('neuigkeiten', []):
                print('  ', n['aktie'], n['art'], n['idee'], '|', n['satz'])
            for n in x.get('neueIdeen', []):
                print('   Idee', n['aktien'], '|', n['titel'], '|', n['chance'], '|', n['risiko'])
    return 0


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
