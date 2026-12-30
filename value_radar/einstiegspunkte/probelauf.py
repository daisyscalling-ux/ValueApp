"""Zweiter Probelauf der Einstiegspunkte (einstiegspunkte_ki_v2). Nur von Hand über einstiegspunkte-probe.yml, auf jedem Branch.

Schreibt nichts in daten/ und verändert die App nicht. Kosten zählen nicht in ki_kosten.json (wie ki_probelauf.py), dafür harte
Grenze PROBE_MAX_USD im Code. NEU: 20 Firmen, zufällig gezogen aus den 856 Titeln mit frischer Telefonkonferenz, die im ersten Lauf
nicht dabei waren (Startwert 20261230, höchstens zwei je Branche). ALT: sieben Firmen aus dem ersten Lauf zur Kontrolle.
Ziele, vor dem Lauf festgelegt, gezählt nur über NEU: mindestens 18 von 20 mit zwei oder mehr Punkten, mindestens 15 mit Risikopunkt.
Danach liest Claude alle Punkte gegen das Protokoll: mindestens 85 % richtig, firmenspezifisch und eindeutig prüfbar, keine verdrehte Richtung.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ki'))
import einstiegspunkte as EP  # noqa: E402
import kosten as KO  # noqa: E402

PROBE_MAX_USD = 0.20
PARALLEL = 4
NEU = ('VTRS', 'VTR', 'EXO.AS', 'CON.DE', 'VRTX', 'MYCR.ST', 'BF-B', '9434.T', '9984.T', 'CRM', 'TRMB', 'ENR.DE', 'REP.MC', 'ALE.WA', '8001.T', 'IAG.L', 'DOW', 'LEN', 'EL', 'BAS.DE')
ALT = ('RDDT', 'MSFT', 'NKE', 'JPM', 'SAP.DE', '7203.T', 'O')
FIRMEN = NEU + ALT
# Themen, die beim Lesen der drei Protokolle vor dem Lauf feststanden.
THEMEN = {'RDDT': (r'nutzer|DAU', r'google|such'), 'MSFT': (r'azure', r'investition|capex|cashflow|openai'), 'NKE': (r'china', r'marge|zöll|zoll')}


def protokoll_holen(roic, k, call):
    """(protokoll, grund): Die ROIC-Auflösung muss genau die Notierung treffen, eine abweichende ISIN verwirft."""
    r = roic.aufloesen(k['ticker'])
    if not r or str(r.get('symbol', '')).upper() != str(k['listing_symbol']).upper():
        return None, 'Identität verworfen: ROIC-Notierung weicht ab'
    if k.get('isin') and r.get('isin') and r['isin'] != k['isin']:
        return None, 'Identität verworfen: ISIN weicht ab'
    return roic.transcript(k['ticker'], call['jahr'], call['quartal']), None


def fragen(client, system, schema, text, max_tokens):
    return client.messages.create(model=KO.MODELL, max_tokens=max_tokens, system=system, thinking={'type': 'adaptive'},
                                  output_config={'effort': 'low', 'format': {'type': 'json_schema', 'schema': schema}},
                                  messages=[{'role': 'user', 'content': text}])


class Kasse:
    """Gemeinsame Kostengrenze: Vor jedem Aufruf wird der Höchstbetrag reserviert, danach der echte gebucht."""
    def __init__(self, grenze):
        self.grenze, self.usd, self.reserviert, self.schloss = grenze, 0.0, 0.0, threading.Lock()

    def aufruf(self, tokens, max_tokens, tun):
        hoechstens = tokens * KO.PREIS_EIN + max_tokens * KO.PREIS_AUS
        with self.schloss:
            if self.usd + self.reserviert + hoechstens > self.grenze:
                return None
            self.reserviert += hoechstens
        a = None
        try:
            a = tun()
            return a
        finally:
            with self.schloss:
                self.reserviert -= hoechstens
                self.usd += a.usage.input_tokens * KO.PREIS_EIN + a.usage.output_tokens * KO.PREIS_AUS if a is not None else 0


def antwort_lesen(a):
    """(inhalt, stop): inhalt None, wenn die Antwort unvollständig oder nicht lesbar ist."""
    if a is None:
        return None, 'Kostengrenze erreicht'
    if a.stop_reason != 'end_turn':
        return None, a.stop_reason
    try:
        return json.loads(next(b.text for b in a.content if b.type == 'text')), 'end_turn'
    except (ValueError, StopIteration) as e:
        return None, f'nicht lesbar ({type(e).__name__})'


def befragen(client, kasse, name, text, zeilen):
    """Zwei Aufrufe: Kandidaten aus dem Protokoll, dann Gegenprüfung ohne Protokoll."""
    x = {'stop': '', 'pruefung': '', 'usd': 0.0, 'kandidaten': 0, 'punkte': [], 'verworfen': []}

    def ruf(system, schema, frage, max_tokens):
        tok = client.messages.count_tokens(model=KO.MODELL, system=system, messages=[{'role': 'user', 'content': frage}]).input_tokens
        if tok > KO.PROMPT_MAX_TOKENS:
            return None, 'Protokoll zu lang'
        a = kasse.aufruf(tok, max_tokens, lambda: fragen(client, system, schema, frage, max_tokens))
        if a is not None:
            x['usd'] = round(x['usd'] + a.usage.input_tokens * KO.PREIS_EIN + a.usage.output_tokens * KO.PREIS_AUS, 6)
        return antwort_lesen(a)
    antwort, x['stop'] = ruf(EP.SYSTEM, EP.SCHEMA, EP.nachricht(name, text, zeilen), EP.MAX_TOKENS)
    if antwort is None:
        return x
    kandidaten, x['verworfen'] = EP.pruefen(antwort, text, zeilen)
    x['kandidaten'] = len(kandidaten) + len(x['verworfen'])
    if kandidaten:
        urteile, x['pruefung'] = ruf(EP.SYSTEM_PRUEFUNG, EP.SCHEMA_PRUEFUNG, EP.frage_pruefung(name, kandidaten, zeilen), EP.MAX_TOKENS_PRUEFUNG)
        x['punkte'], weg = EP.auswaehlen(kandidaten, urteile)
        x['verworfen'] += weg
    return x


def auswerten(titel):
    """Kennzahlen gegen die vorab festgelegten Ziele, nur über die neuen Firmen."""
    def zaehlen(liste):
        x = [t['lauf'] for t in liste if t.get('lauf')]
        return {'firmen': len(liste), 'ausgewertet': len(x), 'kandidaten': sum(e['kandidaten'] for e in x), 'punkte': sum(len(e['punkte']) for e in x),
                'dreiPunkte': sum(len(e['punkte']) == 3 for e in x), 'abZweiPunkten': sum(len(e['punkte']) >= 2 for e in x),
                'mitRisiko': sum(any(p['art'] == 'risiko' for p in e['punkte']) for e in x)}
    neu, alt = zaehlen([t for t in titel if t['ticker'] in NEU]), zaehlen([t for t in titel if t['ticker'] in ALT])
    themen = {t['ticker']: [bool(re.search(m, ' '.join(f"{p['titel']} {p['bedingung']} {p['warum']}" for p in t['lauf']['punkte']), re.I)) for m in THEMEN[t['ticker']]]
              for t in titel if t['ticker'] in THEMEN and t.get('lauf')}
    return {'neu': neu, 'alt': alt, 'themen': themen, 'ziel': neu['abZweiPunkten'] >= 18 and neu['mitRisiko'] >= 15}


def lauf(daten, client, roic, jetzt):
    uni = {k['ticker']: k for k in json.loads((daten / 'cf_universum.json').read_text(encoding='utf8'))['kandidaten']}
    calls = {c['ticker']: c for c in json.loads((daten / 'cf_earnings.json').read_text(encoding='utf8'))['calls']}
    titel, kasse, offen = [], Kasse(PROBE_MAX_USD), []
    for t in FIRMEN:
        k, call = uni.get(t), calls.get(t)
        z = {'ticker': t, 'identity': {f: (k or {}).get(f) for f in ('listing_symbol', 'isin', 'currency', 'name')}}
        titel.append(z)
        if not k:
            z['offen'] = 'Titel nicht im Universum'
            continue
        pfad = daten / 'fundamentals' / f"{k['listing_symbol'].replace(':', '_')}.json"
        q = json.loads(pfad.read_text(encoding='utf8')).get('quartal_konsens') if pfad.exists() else None
        # Erst die billigen Gründe, dann der Abruf.
        grund = EP.call_grund(call, {'text': 'x' * EP.PROTOKOLL_MIN}, q, jetzt.date())
        prot = None
        if not grund:
            prot, grund = protokoll_holen(roic, k, call)
            grund = grund or EP.call_grund(call, prot, q, jetzt.date())
        if grund:
            z['offen'] = grund
            continue
        text, zeilen = prot['text'], EP.schaetzungen(q, jetzt)
        z['quelle'] = {'anbieter': 'ROIC.ai', 'endpunkt': f"earnings-calls/{k['listing_symbol']}?fiscal_year={call['jahr']}&fiscal_quarter={call['quartal']}", 'datum': call['datum'],
                       'jahr': call['jahr'], 'quartal': call['quartal'], 'abgerufen': jetzt.isoformat(timespec='seconds'), 'sha256': hashlib.sha256(text.encode()).hexdigest(), 'zeichen': len(text)}
        z['schaetzungen'], z['analysten'] = zeilen, len(EP.analysten(EP.bloecke(text)))
        offen.append((z, k.get('name') or t, text, zeilen))
    with ThreadPoolExecutor(PARALLEL) as pool:
        for (z, *_), x in zip(offen, pool.map(lambda e: befragen(client, kasse, *e[1:]), offen)):
            z['lauf'] = x
    return {'schema': 1, 'method': EP.METHOD, 'generatedAt': jetzt.isoformat(timespec='seconds'), 'modell': KO.MODELL, 'kennzeichnung': EP.KENNZEICHNUNG,
            'scoreContribution': 0, 'usd': round(kasse.usd, 5), 'messung': auswerten(titel), 'titel': titel}


def drucken(d):
    for z in d['titel']:
        x = z.get('lauf')
        print(f"\n== {z['ticker']} {z['identity'].get('name')} | {z.get('offen') or z['quelle']['datum']}")
        if not x:
            continue
        print(f"  {x['stop']} / {x['pruefung'] or '-'}, {x['kandidaten']} Kandidaten, {x['usd']} $ | {' | '.join(z['schaetzungen']) or 'keine Schätzungen'}")
        for p in x['punkte']:
            print(f"    [{p['art']}/{p['pruefbar']}] {p['titel']}: Einsteigen, wenn {p['bedingung']}\n        {p['warum']}\n        {p['sprecher']}: „{p['zitat']}“" + (f"\n        dazu: „{p['zitat_warum']}“" if p['zitat_warum'] else ''))
        for p in x['verworfen']:
            print(f"    VERWORFEN ({p['grund']}) [{p['art']}] {p['titel']}: {p['bedingung']} | {p['warum']} | „{p['zitat'][:200]}“")
    print('\n' + json.dumps({'messung': d['messung'], 'usd': d['usd']}, ensure_ascii=False))


def main(daten, ziel):
    fehlt = [n for n in ('ANTHROPIC_API_KEY', 'ROIC_API_KEY') if not os.environ.get(n)]
    if fehlt:
        print(f"::error::Fehlt: {', '.join(fehlt)}")
        return 1
    import anthropic
    import roic
    try:
        d = lauf(daten, anthropic.Anthropic(max_retries=2, timeout=300), roic, dt.datetime.now(dt.timezone.utc))
    except anthropic.APIStatusError as e:
        print(f'::error::{KO.api_fehler(e)}')
        return 1
    Path(ziel).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf8')
    drucken(d)
    return 0


if __name__ == '__main__':
    sys.exit(main(Path(sys.argv[1]), sys.argv[2]))
