"""Führung und Recht aus Primärquellen (fuehrung_recht_v1, seit 12.12.2026, Entscheidung des Nutzers).

Ereignisse, die die Firma selbst bei der SEC einreicht, gelten ohne manuelle Prüfung als bestätigt: Bilanzkorrektur
(8-K Item 4.02), Insolvenz (1.03), verspätete Pflichtmeldung (NT 10-K, NT 10-Q), Delisting-Hinweis (3.01), Prüferwechsel
(4.01) und CEO-Wechsel (5.02 mit Textbeleg, seit 12.12.2026 ceo_wechsel_text_v3). Quelle ist die Datei cf_sec_8k.json (sec_8k.py); hier
wird nichts neu abgerufen.

Punkte je Art stehen in ARTEN: festgelegt am 12.12.2026, NICHT kalibriert (Entscheidung des Nutzers: sofort mit fester
Skala, Messung an früheren Fällen folgt). Je Art zählt nur das jüngste Ereignis; ein Ereignis zählt bis Datum + Ablauf.
Die App rechnet die Punkte mit ihrer eigenen Tabelle nach und übernimmt sie nur, wenn Tabelle und Deckel übereinstimmen.

Ohne Primärquelle (alle Titel außerhalb der SEC-Abdeckung, z. B. EU, UK, Japan) bleibt der Eintrag offen mit Grund; das
heißt nicht „keine Ereignisse“. Medienberichte zählen nicht.

v2 (fuehrung_recht_v2, 12.12.2026, Entscheidung des Nutzers nach Stichprobe der Textklassen item_text_v3,
sec_8k_klassen.py): 3.01 zählt 6 nur bei Regelverstoß laut Text, sonst 0; 4.01 mit Befund 6, Text unklar 3, ausdrücklich
ohne Befund 1; CFO-Wechsel 0 (nur Hinweis). Je Gruppe (Börse, Prüfer) zählt nur das Ereignis mit den meisten Punkten.
Fehlen die Textklassen oder sind sie älter als 72 Stunden, gilt die v1-Wertung (3.01 = 0, 4.01 = 3, kein CFO).
"""
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sec_8k_klassen as K  # noqa: E402

METHOD = 'fuehrung_recht_v2'
QUELL_METHODE = 'sec_8k_items_v1'
QUELL_TEXT_METHODE = 'ceo_wechsel_text_v3'
QUELL_MAX_ALTER_H = 72
KLASSEN_METHODE = 'item_text_v5'
DECKEL = 25
KALIBRIERT = False
# art: (Bezeichnung, Herkunft, Punkte, Ablauf in Tagen, Gruppe). Begründung in FUEHRUNG_RECHT.md.
ARTEN = {
    'bilanzkorrektur': ('Frühere Abschlüsse nicht mehr verlässlich (Bilanzkorrektur)', '8-K Item 4.02', 10, 730, 'bilanzkorrektur'),
    'insolvenz': ('Insolvenz oder Zwangsverwaltung', '8-K Item 1.03', 10, 730, 'insolvenz'),
    'frist_jahresbericht': ('Jahresbericht verspätet (NT 10-K)', 'NT 10-K', 8, 365, 'frist_jahresbericht'),
    'frist_quartalsbericht': ('Quartalsbericht verspätet (NT 10-Q)', 'NT 10-Q', 6, 365, 'frist_quartalsbericht'),
    'boersenregel_verstoss': ('Börse meldet Verstoß gegen Börsenregeln', '8-K Item 3.01, Text: Nichteinhaltung', 6, 365, 'boerse'),
    # 0 Punkte: Börsenwechsel, Delisting nach Übernahme, Regeln wieder erfüllt oder Text unklar (v1: alle 3.01).
    'delisting_hinweis': ('Hinweis zur Börsennotierung ohne Regelverstoß', '8-K Item 3.01', 0, 365, 'boerse'),
    'pruefer_befund': ('Prüferwechsel mit Befund (Meinungsverschiedenheit, Kontrollschwäche oder Rücktritt des Prüfers)',
                       '8-K Item 4.01, Text', 6, 365, 'pruefer'),
    'pruefer_wechsel': ('Wechsel des Abschlussprüfers, Text nicht eindeutig', '8-K Item 4.01', 3, 365, 'pruefer'),
    'pruefer_ohne_befund': ('Wechsel des Abschlussprüfers ohne Befund', '8-K Item 4.01, Text: keine Meinungsverschiedenheit',
                            1, 365, 'pruefer'),
    'ceo_wechsel': ('Wechsel an der Unternehmensspitze (CEO)', '8-K Item 5.02 mit Textbeleg', 3, 365, 'ceo'),
    'cfo_wechsel': ('Wechsel des Finanzvorstands (CFO)', '8-K Item 5.02 mit Textbeleg', 0, 365, 'cfo'),
}
HINWEISE = {
    'boersenwechsel': 'Zählt nicht: freiwilliger Wechsel der Börse laut Text.',
    'uebernahme': 'Zählt nicht: Delisting wegen Übernahme oder Fusion laut Text.',
    'compliance_zurueck': 'Zählt nicht: Börsenregeln laut Text wieder erfüllt.',
    None: 'Zählt nicht: Text nicht eindeutig oder nicht geprüft.',
    'cfo': 'Zählt nicht: CFO-Wechsel sind häufig und meist planmäßig (Entscheidung 12.12.2026); nur Hinweis.',
}
ITEM_ART = {'4.02': 'bilanzkorrektur', '1.03': 'insolvenz'}
FORM_ART = {'NT 10-K': 'frist_jahresbericht', 'NT 10-K/A': 'frist_jahresbericht',
            'NT 10-Q': 'frist_quartalsbericht', 'NT 10-Q/A': 'frist_quartalsbericht'}
# Muster, mit denen die App die Klassen-Belege nachprüft (src/lib/fuehrung-recht.ts, muss identisch sein).
KLASSEN_REGELN = {'regelverstoss': K.R301['regelverstoss'], 'meinungsverschiedenheit': K.R401_BEFUND['meinungsverschiedenheit'],
                  'kontrollschwaeche': K.R401_BEFUND['kontrollschwaeche'], 'ruecktritt_pruefer': K.R401_BEFUND['ruecktritt_pruefer'],
                  'ohne_befund': K.R401_OHNE, 'cfo_titel': K.CFO_TITEL,
                  'cfo_fortfuehrung': K.CFO_FORTFUEHRUNG}
assert KLASSEN_METHODE == K.METHOD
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


def _beleg_ok(b):
    return isinstance(b, str) and 0 < len(b.strip()) <= 300


def art_301(k, verfuegbar):
    """Art und Zusatzfelder einer 3.01-Meldung aus ihrer Textklasse."""
    x = (k or {}).get('3.01') or {}
    kl = x.get('klasse') if verfuegbar else None
    if kl == 'regelverstoss' and _beleg_ok(x.get('beleg')):
        return 'boersenregel_verstoss', {'klasse': kl, 'klassenBeleg': x['beleg']}
    kl = kl if kl in HINWEISE else None
    z = {'klasse': kl, 'hinweis': HINWEISE[kl] if verfuegbar else 'Zählt nicht: Textklassen fehlen oder sind veraltet.'}
    if kl and _beleg_ok(x.get('beleg')):
        z['klassenBeleg'] = x['beleg']
    return 'delisting_hinweis', z


def art_401(k, verfuegbar):
    """Art und Zusatzfelder einer 4.01-Meldung: Befund 6, unklar 3, ausdrücklich ohne Befund 1."""
    x = (k or {}).get('4.01') or {}
    kl = x.get('klasse') if verfuegbar else None
    befund = [b for b in x.get('befund') or [] if b in ('meinungsverschiedenheit', 'kontrollschwaeche', 'ruecktritt_pruefer')]
    if kl == 'mit_befund' and befund and _beleg_ok(x.get('beleg')):
        return 'pruefer_befund', {'klasse': kl, 'befund': befund, 'klassenBeleg': x['beleg']}
    if kl == 'ohne_befund' and _beleg_ok(x.get('beleg')):
        return 'pruefer_ohne_befund', {'klasse': kl, 'klassenBeleg': x['beleg']}
    return 'pruefer_wechsel', {'klasse': None}


def ereignisse(eintrag, heute, klassen=None):
    """Kandidaten aus einem Titel der 8-K-Datei: (art, datum, meldung, zusatz). Unbekannte oder kaputte Einträge fallen
    heraus. klassen: geprüfte Textklassen je Zugangsnummer (None = nicht verfügbar, v1-Wertung)."""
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
                out.append((art, d, m, {}))
            continue
        if m.get('form') not in ('8-K', '8-K/A'):
            continue
        k = (klassen or {}).get(acc) if klassen is not None else None
        if k is not None and k.get('url') != m.get('url'):
            k = None
        for it in m.get('items') or []:
            if it in ITEM_ART:
                out.append((ITEM_ART[it], d, m, {}))
            if it == '3.01':
                a, z = art_301(k, klassen is not None)
                out.append((a, d, m, z))
            if it == '4.01':
                a, z = art_401(k, klassen is not None)
                out.append((a, d, m, z))
            if it == '5.02':
                if m.get('ceo') is True and isinstance(m.get('beleg'), str) and m['beleg'].strip():
                    out.append(('ceo_wechsel', d, m, {}))
                c = (k or {}).get('5.02') or {}
                if c.get('cfo') is True and isinstance(c.get('cfoBeleg'), str) and c['cfoBeleg'].strip():
                    out.append(('cfo_wechsel', d, m, {'klassenBeleg': c['cfoBeleg'], 'hinweis': HINWEISE['cfo']}))
                elif m.get('ceo') is None:
                    ceo_offen += 1
    return out, ceo_offen


def titel_auswerten(eintrag, heute, klassen=None):
    """Je Art das jüngste, nicht abgelaufene Ereignis; je Gruppe nur das mit den meisten Punkten (bei Gleichstand das
    jüngere). Punkte nach ARTEN, Summe gedeckelt."""
    kand, ceo_offen = ereignisse(eintrag, heute, klassen)
    juengste = {}
    for art, d, m, z in kand:
        if (heute - d).days > ARTEN[art][3]:
            continue
        alt = juengste.get(art)
        if not alt or (d, m['accession']) > (alt[0], alt[1]['accession']):
            juengste[art] = (d, m, z)
    gruppe = {}
    for art, (d, m, z) in juengste.items():
        g, alt = ARTEN[art][4], gruppe.get(ARTEN[art][4])
        if not alt or (ARTEN[art][2], d, m['accession']) > (ARTEN[alt[0]][2], alt[1], alt[2]['accession']):
            gruppe[g] = (art, d, m, z)
    ev = []
    for art, d, m, z in sorted(gruppe.values(), key=lambda x: (x[1], x[0]), reverse=True):
        name, herkunft, punkte, ablauf, grp = ARTEN[art]
        e = {'art': art, 'gruppe': grp, 'bezeichnung': name, 'herkunft': herkunft, 'datum': d.isoformat(),
             'bis': (d + dt.timedelta(days=ablauf)).isoformat(), 'form': m.get('form'), 'accession': m['accession'],
             'url': m['url'], 'punkte': punkte, **z}
        if art == 'ceo_wechsel':
            e['beleg'] = m['beleg']
        ev.append(e)
    summe = sum(e['punkte'] for e in ev)
    return {'ereignisse': ev, 'punkte': min(DECKEL, summe), 'punkte_ungedeckelt': summe, 'ceo_text_offen': ceo_offen,
            'erfasstAb': eintrag.get('erfasstAb')}


def klassen_pruefen(kl, jetzt):
    """Geprüfte Textklassen je Zugangsnummer oder None (mit Grund)."""
    try:
        alter_h = (jetzt - dt.datetime.fromisoformat(kl.get('generatedAt'))).total_seconds() / 3600
    except (TypeError, ValueError):
        alter_h = None
    if not (kl.get('schema') == 1 and kl.get('method') == KLASSEN_METHODE and kl.get('scoreContribution') == 0
            and (kl.get('quelle') or {}).get('method') == QUELL_METHODE and alter_h is not None and 0 <= alter_h <= QUELL_MAX_ALTER_H):
        return None, 'Textklassen fehlen, sind älter als 72 Stunden oder haben eine andere Methode'
    return {a: e for a, e in (kl.get('meldungen') or {}).items() if isinstance(e, dict) and e.get('methode') == KLASSEN_METHODE}, None


def berechne(universum, sec, jetzt, sec_sha=None, klassen_doc=None, klassen_sha=None):
    heute = jetzt.date()
    klassen, grund_klassen = klassen_pruefen(klassen_doc or {}, jetzt)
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
        a = titel_auswerten(e, heute, klassen)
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
            'kennzeichnung': 'Feste Skala vom 12.12.2026 (v2: Textklassen für 3.01 und 4.01), nicht an früheren Fällen kalibriert',
            'deckel': DECKEL, 'arten': {a: {'bezeichnung': v[0], 'herkunft': v[1], 'punkte': v[2], 'ablaufTage': v[3], 'gruppe': v[4]} for a, v in ARTEN.items()},
            'klassen': {'datei': 'sec_8k_klassen.json', 'method': (klassen_doc or {}).get('method'), 'generatedAt': (klassen_doc or {}).get('generatedAt'),
                        'sha256': klassen_sha, 'gueltig': klassen is not None, 'grund': grund_klassen, 'regeln': KLASSEN_REGELN},
            'quelle': {'datei': 'cf_sec_8k.json', 'method': sec.get('method'), 'textMethode': sec.get('textMethode'),
                       'generatedAt': gen, 'sha256': sec_sha},
            'titel': dict(sorted(titel.items())), 'lauf': zahl,
            'messung': {'titel_je_art': je_art, 'punkteverteilung': dict(sorted(verteilung.items(), key=lambda x: int(x[0])))},
            'grenzen': ['Nur SEC-Meldungen (USA); EU, UK und Japan bleiben offen und sehen dadurch nicht schlechter aus.',
                        'Items und Formulare sind Angaben der Firma; Ermittlungen (Vorladung, DOJ, Wells Notice) sind noch nicht erfasst.',
                        'CEO-Wechsel aus der Textsuche: ein geplanter Ruhestand zählt wie ein Rücktritt.',
                        'Textklassen (3.01, 4.01, CFO) sind Suchregeln am Meldungstext; unklare Texte zählen wie vor v2.',
                        'Punkte nicht kalibriert; Messung an früheren Fällen folgt.']}


def main(daten):
    d = Path(daten)
    uni = json.loads((d / 'cf_universum.json').read_text())
    p = d / 'cf_sec_8k.json'
    raw = p.read_bytes() if p.exists() else b'{}'
    kp = d / 'sec_8k_klassen.json'
    kraw = kp.read_bytes() if kp.exists() else b'{}'
    out = berechne(uni.get('kandidaten') or [], json.loads(raw), dt.datetime.now(dt.timezone.utc), hashlib.sha256(raw).hexdigest(),
                   json.loads(kraw), hashlib.sha256(kraw).hexdigest())
    z = d / 'cf_fuehrung_recht.json'
    tmp = z.with_suffix('.tmp'); tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':'))); tmp.replace(z)
    print(json.dumps({'lauf': out['lauf'], 'messung': out['messung']}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'value_radar/daten')
