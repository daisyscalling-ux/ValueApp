"""SEC-Meldungen 8-K zu Management und Strategie (sec_8k_items_v1, seit 09.12.2026, Wunsch des Nutzers).

Für den Halte-Check der App (nach Buffett: Hat sich am Management oder an der Strategie etwas geändert?). Quelle ist die
Meldungsliste der SEC je Firma (data.sec.gov/submissions, filings.recent), abgerufen mit dem User-Agent aus SEC_USER_AGENT
(Anwendung + Kontakt, wird nie ausgegeben), höchstens ABRUFE_JE_SEKUNDE Abrufe je Sekunde.

Regeln:
- Nur Titel des Universums mit CIK. Identität: Das Kürzel der Notierung muss in den Kürzeln der SEC-Meldungsliste stehen
  (gleiche CIK, gleiches Kürzel); sonst verworfen und gezählt.
- Formulare 8-K und 8-K/A mit mindestens einem Item aus ITEMS, Einreichung höchstens MAX_ALTER_TAGE alt.
- Reicht die Meldungsliste nicht so weit zurück (viele andere Formulare), steht das älteste enthaltene Datum in erfasstAb.
- Ausländische Emittenten (20-F/6-K, keine 8-K-Pflicht) bleiben offen mit Grund.
- Jede Meldung trägt Zugangsnummer und Link zum Original; die Items sind Angaben der Firma, keine Auslegung.
Nur Kontext: scoreContribution 0. Wie die Meldungen im Halte-Check wirken, entscheidet der Nutzer nach der ersten Messung.
"""
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

METHOD = 'sec_8k_items_v1'
MAX_ALTER_TAGE = 730
ABRUFE_JE_SEKUNDE = 5
SUBMISSIONS = 'https://data.sec.gov/submissions/CIK{:010d}.json'
ARCHIV = 'https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}'
ITEMS = {
    '1.03': 'Insolvenz oder Zwangsverwaltung',
    '2.01': 'Übernahme oder Verkauf bedeutender Vermögenswerte abgeschlossen',
    '2.05': 'Kosten für Ausstieg oder Umbau (Restrukturierung)',
    '2.06': 'Wesentliche Wertminderung',
    '3.01': 'Hinweis auf Delisting oder Verstoß gegen Börsenregeln',
    '4.01': 'Wechsel des Abschlussprüfers',
    '4.02': 'Frühere Abschlüsse nicht mehr verlässlich (Korrektur)',
    '5.01': 'Wechsel der Kontrolle über die Firma',
    '5.02': 'Wechsel in Vorstand oder Aufsichtsrat, oder Vergütung der Führung',
}
AUSLAND = {'20-F', '6-K', '40-F', '20-F/A', '6-K/A'}
UTC = dt.timezone.utc


def auswerten(sub, cik, ticker, jetzt):
    """Reine Auswertung einer Meldungsliste. Rückgabe: Eintrag mit meldungen oder offen-Grund."""
    tick = [str(t).upper() for t in (sub.get('tickers') or [])]
    if str(ticker).upper() not in tick:
        return {'offen': 'Identität verworfen: Kürzel nicht in der SEC-Meldungsliste dieser CIK', 'verworfen': True}
    r = (sub.get('filings') or {}).get('recent') or {}
    n = len(r.get('form') or [])
    spalten = ('form', 'filingDate', 'accessionNumber', 'items', 'primaryDocument')
    if not n or any(len(r.get(s) or []) != n for s in spalten):
        return {'offen': 'Meldungsliste leer oder unvollständig'}
    grenze = (jetzt - dt.timedelta(days=MAX_ALTER_TAGE)).date().isoformat()
    formen = set(r['form'])
    if not formen & {'8-K', '8-K/A'} and formen & AUSLAND:
        return {'offen': 'Ausländischer Emittent (20-F/6-K): keine 8-K-Pflicht'}
    meldungen = []
    for i in range(n):
        if r['form'][i] not in ('8-K', '8-K/A') or r['filingDate'][i] < grenze:
            continue
        items = [x.strip() for x in str(r['items'][i] or '').split(',') if x.strip() in ITEMS]
        if not items:
            continue
        acc = r['accessionNumber'][i]
        meldungen.append({'form': r['form'][i], 'datum': r['filingDate'][i], 'accession': acc, 'items': items,
                          'url': ARCHIV.format(cik=int(cik), acc=acc.replace('-', ''), doc=r['primaryDocument'][i])})
    meldungen.sort(key=lambda m: (m['datum'], m['accession']), reverse=True)
    aeltestes = min(r['filingDate'])
    return {'meldungen': meldungen, 'erfasstAb': max(aeltestes, grenze)}


def holen(url, ua, versuche=4):
    for v in range(versuche):
        req = urllib.request.Request(url, headers={'User-Agent': ua, 'Accept-Encoding': 'identity'})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code not in (403, 429, 503) or v == versuche - 1:
                raise
            time.sleep(5 * (v + 1))


def berechne(universum, abruf, jetzt):
    titel, zahl = {}, {'abgerufen': 0, 'fehler': 0, 'verworfen': 0, 'ausland': 0, 'ohne_meldungsliste': 0}
    for r in universum:
        ls, cik = r.get('listing_symbol'), r.get('cik')
        if not ls or not cik or not str(cik).isdigit():
            continue
        ident = {'listing_symbol': ls, 'isin': r.get('isin'), 'currency': r.get('currency'), 'cik': int(cik)}
        try:
            sub = abruf(int(cik))
            zahl['abgerufen'] += 1
        except Exception:  # noqa: BLE001 - Abruf fehlgeschlagen: offen mit Grund, Lauf geht weiter
            zahl['fehler'] += 1
            titel[ls] = {'identity': ident, 'offen': 'SEC-Abruf fehlgeschlagen'}
            continue
        if sub is None:
            zahl['ohne_meldungsliste'] += 1
            titel[ls] = {'identity': ident, 'offen': 'Keine SEC-Meldungsliste zu dieser CIK'}
            continue
        e = auswerten(sub, cik, r.get('ticker') or ls.split(':')[-1], jetzt)
        if e.pop('verworfen', False):
            zahl['verworfen'] += 1
        if 'Ausländischer' in str(e.get('offen', '')):
            zahl['ausland'] += 1
        titel[ls] = {'identity': ident, **e}
    je_item = {k: 0 for k in ITEMS}
    titel_je_item = {k: 0 for k in ITEMS}
    for t in titel.values():
        gesehen = set()
        for m in t.get('meldungen') or []:
            for it in m['items']:
                je_item[it] += 1
                gesehen.add(it)
        for it in gesehen:
            titel_je_item[it] += 1
    return {'schema': 1, 'method': METHOD, 'generatedAt': jetzt.isoformat(timespec='seconds'), 'scoreContribution': 0,
            'quelle': 'SEC EDGAR submissions (filings.recent)', 'maxAlterTage': MAX_ALTER_TAGE, 'items': ITEMS,
            'titel': dict(sorted(titel.items())), 'lauf': zahl,
            'messung': {'meldungen_je_item': je_item, 'titel_je_item': titel_je_item,
                        'titel_mit_daten': sum(1 for t in titel.values() if 'meldungen' in t)},
            'grenzen': ['Nur US-Emittenten mit 8-K-Pflicht; Items sind Angaben der Firma, ohne Auslegung des Textes.',
                        'Item 5.02 umfasst auch Vergütung und Wahl einzelner Aufsichtsräte, nicht nur Wechsel an der Spitze.',
                        'Bei sehr vielen anderen Meldungen reicht die Liste nicht 730 Tage zurück (erfasstAb).']}


def main(daten):
    ua = os.environ.get('SEC_USER_AGENT', '')
    if '@' not in ua:
        raise SystemExit('SEC_USER_AGENT fehlt; Wert wird nie ausgegeben')
    d = Path(daten)
    uni = json.loads((d / 'cf_universum.json').read_text())
    pause = 1 / ABRUFE_JE_SEKUNDE

    def abruf(cik):
        time.sleep(pause)
        return holen(SUBMISSIONS.format(cik), ua)

    out = berechne(uni.get('kandidaten') or [], abruf, dt.datetime.now(UTC))
    p = d / 'cf_sec_8k.json'
    tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':'))); tmp.replace(p)
    print(json.dumps({'lauf': out['lauf'], 'messung': out['messung']}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'value_radar/daten')
