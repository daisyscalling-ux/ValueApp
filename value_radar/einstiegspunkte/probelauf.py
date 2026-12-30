"""Probelauf der Einstiegspunkte (einstiegspunkte_ki_v1) mit 20 Firmen. Nur von Hand über einstiegspunkte-probe.yml.

Schreibt nichts in daten/ und verändert die App nicht. Kosten zählen nicht in ki_kosten.json (wie ki_probelauf.py), dafür harte
Grenze PROBE_MAX_USD im Code. Drei Firmen laufen zweimal, um die Streuung der Auswahl zu sehen.
Ziele, vor dem ersten Lauf festgelegt: mindestens 85 % der vorgeschlagenen Punkte bestehen die Prüfung, mindestens 18 von 20 Firmen haben
zwei oder mehr Punkte, mindestens 17 von 20 einen Risikopunkt, mindestens 5 von 6 erwarteten Themen getroffen. Danach liest
Claude alle Punkte gegen das Protokoll (Ziel: 80 % richtig, firmenspezifisch und eindeutig prüfbar).
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ki'))
import einstiegspunkte as EP  # noqa: E402
import kosten as KO  # noqa: E402

PROBE_MAX_USD = 0.15
# Von Hand gemischt: 11 Branchen, USA, Deutschland, Japan, Bank, Versicherer, Immobilien, Verlustfirma. Keine Zufallsauswahl.
# Sony (6758.T) war zuerst vorgesehen: Der Call steht in der Liste, das Protokoll ist aber leer (30.12.2026).
FIRMEN = ('RDDT', 'MSFT', 'NKE', 'NVDA', 'AMZN', 'LLY', 'JPM', 'XOM', 'CAT', 'TSLA', 'NFLX', 'SAP.DE', 'SIE.DE', '7203.T', '6501.T', 'O', 'LMT', 'ALV.DE', 'ALB', 'MRNA')
ZWEIMAL = ('RDDT', 'MSFT', 'NKE')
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


def fragen(client, text):
    return client.messages.create(model=KO.MODELL, max_tokens=EP.MAX_TOKENS, system=EP.SYSTEM, thinking={'type': 'adaptive'},
                                  output_config={'effort': 'low', 'format': {'type': 'json_schema', 'schema': EP.SCHEMA}},
                                  messages=[{'role': 'user', 'content': text}])


def auswerten(titel):
    """Kennzahlen gegen die vorab festgelegten Ziele; gezählt wird je Firma der erste Lauf."""
    mit = [t for t in titel if t.get('laeufe')]
    erst = [t['laeufe'][0] for t in mit]
    gut, weg = sum(len(x['punkte']) for x in erst), sum(len(x['verworfen']) for x in erst)
    themen = {t['ticker']: [bool(re.search(m, ' '.join(f"{p['titel']} {p['bedingung']} {p['warum']}" for p in t['laeufe'][0]['punkte']), re.I)) for m in THEMEN[t['ticker']]]
              for t in mit if t['ticker'] in THEMEN}
    n = {'firmen': len(titel), 'ausgewertet': len(mit), 'punkte': gut, 'verworfen': weg, 'bestanden': round(gut / (gut + weg), 3) if gut + weg else None,
         'abZweiPunkten': sum(len(x['punkte']) >= 2 for x in erst), 'mitRisiko': sum(any(p['art'] == 'risiko' for p in x['punkte']) for x in erst), 'themen': themen}
    n['ziel'] = bool(gut) and gut >= 0.85 * (gut + weg) and n['abZweiPunkten'] >= 18 and n['mitRisiko'] >= 17 and sum(map(sum, themen.values())) >= 5
    return n


def lauf(daten, client, roic, jetzt):
    uni = {k['ticker']: k for k in json.loads((daten / 'cf_universum.json').read_text(encoding='utf8'))['kandidaten']}
    calls = {c['ticker']: c for c in json.loads((daten / 'cf_earnings.json').read_text(encoding='utf8'))['calls']}
    titel, usd = [], 0.0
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
        z['schaetzungen'], z['analysten'], z['laeufe'] = zeilen, len(EP.analysten(EP.bloecke(text))), []
        frage = EP.nachricht(k.get('name') or t, text, zeilen)
        tok = client.messages.count_tokens(model=KO.MODELL, system=EP.SYSTEM, messages=[{'role': 'user', 'content': frage}]).input_tokens
        for _ in range(2 if t in ZWEIMAL else 1):
            if tok > KO.PROMPT_MAX_TOKENS or usd + tok * KO.PREIS_EIN + EP.MAX_TOKENS * KO.PREIS_AUS > PROBE_MAX_USD:
                z['hinweis'] = 'Protokoll zu lang' if tok > KO.PROMPT_MAX_TOKENS else f'Kostengrenze {PROBE_MAX_USD:.2f} $ erreicht'
                break
            a = fragen(client, frage)
            kosten = a.usage.input_tokens * KO.PREIS_EIN + a.usage.output_tokens * KO.PREIS_AUS
            usd += kosten
            x = {'stop': a.stop_reason, 'ein': a.usage.input_tokens, 'aus': a.usage.output_tokens, 'usd': round(kosten, 5), 'punkte': [], 'verworfen': []}
            z['laeufe'].append(x)
            if a.stop_reason == 'end_turn':
                try:
                    x['punkte'], x['verworfen'] = EP.pruefen(json.loads(next(b.text for b in a.content if b.type == 'text')), text, zeilen)
                except (ValueError, StopIteration) as e:
                    x['stop'] = f'nicht lesbar ({type(e).__name__})'
    return {'schema': 1, 'method': EP.METHOD, 'generatedAt': jetzt.isoformat(timespec='seconds'), 'modell': KO.MODELL, 'kennzeichnung': EP.KENNZEICHNUNG,
            'scoreContribution': 0, 'usd': round(usd, 5), 'messung': auswerten(titel), 'titel': titel}


def drucken(d):
    for z in d['titel']:
        print(f"\n== {z['ticker']} {z['identity'].get('name')} | {z.get('offen') or z['quelle']['datum']} {z.get('hinweis', '')}")
        for n, x in enumerate(z.get('laeufe', []), 1):
            print(f"  Lauf {n}: {x['stop']}, {x['ein']}/{x['aus']} Tokens, {x['usd']} $")
            for p in x['punkte']:
                print(f"    [{p['art']}/{p['pruefbar']}] {p['titel']}: Einsteigen, wenn {p['bedingung']}\n        {p['warum']}\n        {p['sprecher']}: „{p['zitat']}“")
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
