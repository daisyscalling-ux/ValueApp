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
Nur Kontext: scoreContribution 0.

CEO-Wechsel aus dem Meldungstext (ceo_wechsel_text_v1, seit 09.12.2026, Entscheidung des Nutzers nach der ersten Messung):
Item 5.02 stand am 09.12.2026 in 2.566 Meldungen bei 498 von 510 Titeln, weil es auch Vergütung und einzelne Aufsichtsräte
umfasst. Ein Wechsel an der Spitze steht nur im Text. Deshalb wird das Hauptdokument jeder 5.02-Meldung einmal geladen
(Ergebnis je Zugangsnummer in daten/sec_8k_texte.json, nie erneut geladen) und der Abschnitt zu Item 5.02 satzweise geprüft:
CEO-Begriff (CEO_MUSTER) und Wechselwort (WECHSEL_MUSTER) im selben Satz. Der Satz wird als Beleg (höchstens 300 Zeichen)
mitgeführt; die App prüft ihn mit denselben Mustern nach. Suchregel, nicht geprüft; gekennzeichnet.
"""
import datetime as dt
import html
import json
import os
import re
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
TEXT_METHODE = 'ceo_wechsel_text_v1'
# Gleiche Muster in der App (src/lib/sec-8k.ts), Groß-/Kleinschreibung egal.
CEO_MUSTER = r'chief executive officer|principal executive officer|\bceo\b'
WECHSEL_MUSTER = (r'resign|retire|step(?:s|ped|ping)? down|depart|terminat|separation|appoint|\bnamed\b|succeed|successor|'
                  r'transition|\binterim\b|no longer serve|will serve as|has been elected|was elected|elected as')
MAX_TEXTE_JE_LAUF = 3000
BELEG_LAENGE = 300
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


def ceo_wechsel(text):
    """(True, Satz) wenn im Abschnitt zu Item 5.02 ein Satz CEO-Begriff und Wechselwort enthält; sonst (False, None).
    (None, None), wenn der Abschnitt nicht gefunden wird."""
    t = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', text or '')).split())
    m = re.search(r'item\s*5\.02', t, re.I)
    if not m:
        return None, None
    ende = re.search(r'item\s*(?!5\.02)\d\.\d\d', t[m.end():], re.I)
    abschnitt = t[m.end(): m.end() + ende.start()] if ende else t[m.end():]
    for satz in re.split(r'(?<=[.;])\s+', abschnitt):
        if re.search(CEO_MUSTER, satz, re.I) and re.search(WECHSEL_MUSTER, satz, re.I):
            return True, satz.strip()[:BELEG_LAENGE]
    return False, None


def texte_ergaenzen(out, cache, laden, jetzt):
    """Ergänzt jede 5.02-Meldung um ceo/beleg aus dem Cache; lädt fehlende Texte (höchstens MAX_TEXTE_JE_LAUF)."""
    zahl = {'geladen': 0, 'aus_cache': 0, 'fehler': 0, 'ausstehend': 0, 'ceo': 0}
    for t in out['titel'].values():
        for m in t.get('meldungen') or []:
            if '5.02' not in m['items']:
                continue
            c = cache.get(m['accession'])
            if c is None or c.get('methode') != TEXT_METHODE:
                if zahl['geladen'] + zahl['fehler'] >= MAX_TEXTE_JE_LAUF:
                    zahl['ausstehend'] += 1
                    m['ceo'], m['beleg'] = None, None
                    continue
                try:
                    ceo, beleg = ceo_wechsel(laden(m['url']))
                    zahl['geladen'] += 1
                except Exception:  # noqa: BLE001 - Text nicht abrufbar: offen, nächster Lauf versucht erneut
                    zahl['fehler'] += 1
                    m['ceo'], m['beleg'] = None, None
                    continue
                c = {'methode': TEXT_METHODE, 'ceo': ceo, 'beleg': beleg, 'geprueft_am': jetzt.date().isoformat()}
                cache[m['accession']] = c
            else:
                zahl['aus_cache'] += 1
            m['ceo'], m['beleg'] = c['ceo'], c['beleg']
            zahl['ceo'] += 1 if c['ceo'] else 0
    out['textMethode'] = TEXT_METHODE
    out['textMuster'] = {'ceo': CEO_MUSTER, 'wechsel': WECHSEL_MUSTER}
    out['lauf']['texte'] = zahl
    out['messung']['ceo_wechsel_meldungen'] = zahl['ceo']
    out['messung']['titel_mit_ceo_wechsel'] = sum(1 for t in out['titel'].values() if any(m.get('ceo') for m in t.get('meldungen') or []))
    return out


def holen_text(url, ua, versuche=4):
    if not url.startswith('https://www.sec.gov/Archives/edgar/data/'):
        raise ValueError('kein SEC-Archiv')
    for v in range(versuche):
        req = urllib.request.Request(url, headers={'User-Agent': ua, 'Accept-Encoding': 'identity'})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read(3_000_000).decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429, 503) or v == versuche - 1:
                raise
            time.sleep(5 * (v + 1))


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

    jetzt = dt.datetime.now(UTC)
    out = berechne(uni.get('kandidaten') or [], abruf, jetzt)
    cp = d / 'sec_8k_texte.json'
    cache = json.loads(cp.read_text()) if cp.exists() else {}

    def laden(url):
        time.sleep(pause)
        return holen_text(url, ua)

    out = texte_ergaenzen(out, cache, laden, jetzt)
    ctmp = cp.with_suffix('.tmp'); ctmp.write_text(json.dumps(dict(sorted(cache.items())), ensure_ascii=False, separators=(',', ':'))); ctmp.replace(cp)
    p = d / 'cf_sec_8k.json'
    tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':'))); tmp.replace(p)
    print(json.dumps({'lauf': out['lauf'], 'messung': out['messung']}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'value_radar/daten')
