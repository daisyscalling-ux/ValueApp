"""Führung und Recht aus Primärquellen (fuehrung_recht_v1, seit 12.12.2026, Entscheidung des Nutzers).

Ereignisse, die die Firma selbst bei der SEC einreicht, gelten ohne manuelle Prüfung als bestätigt: Bilanzkorrektur
(8-K Item 4.02), Insolvenz (1.03), verspätete Pflichtmeldung (NT 10-K, NT 10-Q), Delisting-Hinweis (3.01), Prüferwechsel
(4.01) und CEO-Wechsel (5.02 mit Textbeleg, ceo_wechsel_text_v2). Quelle ist die Datei cf_sec_8k.json (sec_8k.py); hier
wird nichts neu abgerufen.

Punkte je Art stehen in ARTEN: festgelegt am 12.12.2026, NICHT kalibriert (Entscheidung des Nutzers: sofort mit fester
Skala, Messung an früheren Fällen folgt). Je Art zählt nur das jüngste Ereignis; ein Ereignis zählt bis Datum + Ablauf.
Die App rechnet die Punkte mit ihrer eigenen Tabelle nach und übernimmt sie nur, wenn Tabelle und Deckel übereinstimmen.

Ohne Primärquelle (alle Titel außerhalb der SEC-Abdeckung, z. B. EU, UK, Japan) bleibt der Eintrag offen mit Grund; das
heißt nicht „keine Ereignisse“. Medienberichte zählen nicht.
"""
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

METHOD = 'fuehrung_recht_v1'
QUELL_METHODE = 'sec_8k_items_v1'
QUELL_TEXT_METHODE = 'ceo_wechsel_text_v2'
QUELL_MAX_ALTER_H = 72
DECKEL = 25
KALIBRIERT = False
# art: (Bezeichnung, Herkunft, Punkte, Ablauf in Tagen). Begründung der Reihenfolge in FUEHRUNG_RECHT.md.
ARTEN = {
    'bilanzkorrektur': ('Frühere Abschlüsse nicht mehr verlässlich (Bilanzkorrektur)', '8-K Item 4.02', 10, 730),
    'insolvenz': ('Insolvenz oder Zwangsverwaltung', '8-K Item 1.03', 10, 730),
    'frist_jahresbericht': ('Jahresbericht verspätet (NT 10-K)', 'NT 10-K', 8, 365),
    'frist_quartalsbericht': ('Quartalsbericht verspätet (NT 10-Q)', 'NT 10-Q', 6, 365),
    # 0 Punkte: Item 3.01 umfasst auch den freiwilligen Börsenwechsel (Probelauf 12.12.2026: Hilton, Fifth Third, Carnival,
    # GM, Kraft Heinz). Bis der Text geprüft wird (Phase 2), nur Hinweis.
    'delisting_hinweis': ('Hinweis auf Delisting, Regelverstoß oder Börsenwechsel', '8-K Item 3.01', 0, 365),
    'pruefer_wechsel': ('Wechsel des Abschlussprüfers', '8-K Item 4.01', 3, 365),
    'ceo_wechsel': ('Wechsel an der Unternehmensspitze (CEO)', '8-K Item 5.02 mit Textbeleg', 3, 365),
}
ITEM_ART = {'4.02': 'bilanzkorrektur', '1.03': 'insolvenz', '3.01': 'delisting_hinweis', '4.01': 'pruefer_wechsel'}
FORM_ART = {'NT 10-K': 'frist_jahresbericht', 'NT 10-K/A': 'frist_jahresbericht',
            'NT 10-Q': 'frist_quartalsbericht', 'NT 10-Q/A': 'frist_quartalsbericht'}
OHNE_QUELLE = 'Keine Primärquelle für Führung und Recht: bisher nur SEC-Meldungen (USA)'
ACC = re.compile(r'\d{10}-\d{2}-\d{6}')
IDENT = ('listing_symbol', 'isin', 'currency')


def _datum(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _url_ok(url, cik, acc):
    return isinstance(url, str) and url.startswith(f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace("-", "")}/')


def ereignisse(eintrag, heute):
    """Kandidaten aus einem Titel der 8-K-Datei: (art, datum, meldung). Unbekannte oder kaputte Einträge fallen heraus."""
    cik = (eintrag.get('identity') or {}).get('cik')
    out, ceo_offen = [], 0
    roh = [(m, None) for m in eintrag.get('meldungen') or []] + [(m, 'frist') for m in eintrag.get('fristMeldungen') or []]
    for m, typ in roh:
        d, acc = _datum(m.get('datum')), str(m.get('accession', ''))
        if not d or d > heute or not ACC.fullmatch(acc) or not cik or not _url_ok(m.get('url'), cik, acc):
            continue
        if typ == 'frist':
            art = FORM_ART.get(m.get('form'))
            if art:
                out.append((art, d, m))
            continue
        if m.get('form') not in ('8-K', '8-K/A'):
            continue
        for it in m.get('items') or []:
            if it in ITEM_ART:
                out.append((ITEM_ART[it], d, m))
            if it == '5.02':
                if m.get('ceo') is True and isinstance(m.get('beleg'), str) and m['beleg'].strip():
                    out.append(('ceo_wechsel', d, m))
                elif m.get('ceo') is None:
                    ceo_offen += 1
    return out, ceo_offen


def titel_auswerten(eintrag, heute):
    """Je Art das jüngste, nicht abgelaufene Ereignis; Punkte nach ARTEN, Summe gedeckelt."""
    kand, ceo_offen = ereignisse(eintrag, heute)
    juengste = {}
    for art, d, m in kand:
        if (heute - d).days > ARTEN[art][3]:
            continue
        alt = juengste.get(art)
        if not alt or (d, m['accession']) > (alt[0], alt[1]['accession']):
            juengste[art] = (d, m)
    ev = []
    for art, (d, m) in sorted(juengste.items(), key=lambda x: (x[1][0], x[0]), reverse=True):
        name, herkunft, punkte, ablauf = ARTEN[art]
        e = {'art': art, 'bezeichnung': name, 'herkunft': herkunft, 'datum': d.isoformat(),
             'bis': (d + dt.timedelta(days=ablauf)).isoformat(), 'form': m.get('form'), 'accession': m['accession'],
             'url': m['url'], 'punkte': punkte}
        if art == 'ceo_wechsel':
            e['beleg'] = m['beleg']
        if punkte == 0:
            e['hinweis'] = 'Zählt nicht: Item 3.01 umfasst auch einen freiwilligen Börsenwechsel; Text noch nicht geprüft.'
        ev.append(e)
    summe = sum(e['punkte'] for e in ev)
    return {'ereignisse': ev, 'punkte': min(DECKEL, summe), 'punkte_ungedeckelt': summe, 'ceo_text_offen': ceo_offen,
            'erfasstAb': eintrag.get('erfasstAb')}


def berechne(universum, sec, jetzt, sec_sha=None):
    heute = jetzt.date()
    gen = sec.get('generatedAt')
    try:
        alter_h = (jetzt - dt.datetime.fromisoformat(gen)).total_seconds() / 3600
    except (TypeError, ValueError):
        alter_h = None
    quelle_ok = (sec.get('schema') == 1 and sec.get('method') == QUELL_METHODE and sec.get('textMethode') == QUELL_TEXT_METHODE
                 and alter_h is not None and 0 <= alter_h <= QUELL_MAX_ALTER_H)
    grund_quelle = None if quelle_ok else 'SEC-Meldungen fehlen, sind älter als 72 Stunden oder haben eine andere Methode'
    titel, zahl = {}, {'titel': 0, 'mit_quelle': 0, 'ohne_quelle': 0, 'identitaet_verworfen': 0, 'mit_punkten': 0}
    je_art = {a: 0 for a in ARTEN}
    for r in universum:
        ls = r.get('listing_symbol')
        if not ls:
            continue
        zahl['titel'] += 1
        ident = {k: r.get(k) for k in IDENT}
        e = (sec.get('titel') or {}).get(ls) if quelle_ok else None
        if grund_quelle and r.get('cik'):
            titel[ls] = {'identity': ident, 'offen': grund_quelle}
            zahl['ohne_quelle'] += 1
            continue
        if not e:
            titel[ls] = {'identity': ident, 'offen': OHNE_QUELLE}
            zahl['ohne_quelle'] += 1
            continue
        si = e.get('identity') or {}
        if any(si.get(k) != ident[k] for k in IDENT) or str(si.get('cik')) != str(r.get('cik')).lstrip('0'):
            titel[ls] = {'identity': ident, 'offen': 'Identität der SEC-Meldungen passt nicht zur Notierung (ISIN, Währung oder CIK)'}
            zahl['identitaet_verworfen'] += 1
            continue
        if 'meldungen' not in e:
            titel[ls] = {'identity': {**ident, 'cik': si.get('cik')}, 'offen': str(e.get('offen') or OHNE_QUELLE)}
            zahl['ohne_quelle'] += 1
            continue
        a = titel_auswerten(e, heute)
        # sec_name: die App prüft den CEO-Beleg mit dem Firmennamen erneut (ceoSatz in src/lib/sec-8k.ts).
        titel[ls] = {'identity': {**ident, 'cik': si.get('cik'), 'sec_name': si.get('sec_name')}, **a}
        zahl['mit_quelle'] += 1
        zahl['mit_punkten'] += 1 if a['punkte'] else 0
        for x in a['ereignisse']:
            je_art[x['art']] += 1
    verteilung = {}
    for t in titel.values():
        if 'punkte' in t:
            verteilung[str(t['punkte'])] = verteilung.get(str(t['punkte']), 0) + 1
    return {'schema': 1, 'method': METHOD, 'generatedAt': jetzt.isoformat(timespec='seconds'), 'kalibriert': KALIBRIERT,
            'kennzeichnung': 'Feste Skala vom 12.12.2026, nicht an früheren Fällen kalibriert',
            'deckel': DECKEL, 'arten': {a: {'bezeichnung': v[0], 'herkunft': v[1], 'punkte': v[2], 'ablaufTage': v[3]} for a, v in ARTEN.items()},
            'quelle': {'datei': 'cf_sec_8k.json', 'method': sec.get('method'), 'textMethode': sec.get('textMethode'),
                       'generatedAt': gen, 'sha256': sec_sha},
            'titel': dict(sorted(titel.items())), 'lauf': zahl,
            'messung': {'titel_je_art': je_art, 'punkteverteilung': dict(sorted(verteilung.items(), key=lambda x: int(x[0])))},
            'grenzen': ['Nur SEC-Meldungen (USA); EU, UK und Japan bleiben offen und sehen dadurch nicht schlechter aus.',
                        'Items und Formulare sind Angaben der Firma; Ermittlungen (Vorladung, DOJ, Wells Notice) sind noch nicht erfasst.',
                        'CEO-Wechsel aus der Textsuche: ein geplanter Ruhestand zählt wie ein Rücktritt.',
                        'Punkte nicht kalibriert; Messung an früheren Fällen folgt.']}


def main(daten):
    d = Path(daten)
    uni = json.loads((d / 'cf_universum.json').read_text())
    p = d / 'cf_sec_8k.json'
    raw = p.read_bytes() if p.exists() else b'{}'
    out = berechne(uni.get('kandidaten') or [], json.loads(raw), dt.datetime.now(dt.timezone.utc), hashlib.sha256(raw).hexdigest())
    z = d / 'cf_fuehrung_recht.json'
    tmp = z.with_suffix('.tmp'); tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':'))); tmp.replace(z)
    print(json.dumps({'lauf': out['lauf'], 'messung': out['messung']}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'value_radar/daten')
