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
(Ergebnis je Zugangsnummer in daten/sec_8k_texte.json, erneut geladen nur bei Methodenwechsel) und der Abschnitt zu Item 5.02 satzweise geprüft:
v2 (ceo_wechsel_text_v2, 09.12.2026): Der CEO-Titel muss Gegenstand des Wechsels sein (CEO_POSITIV), Vergütungs- und
Lebenslaufsätze fallen heraus (CEO_AUSSCHLUSS), ebenso Titel bei Töchtern, Regionen oder fremden Firmen (ceo_tochter, mit dem
SEC-Firmennamen). Ergebnis bei Methodenwechsel neu geladen. Der Satz (bei Überlänge ein Ausschnitt von 300 Zeichen) wird als
Beleg mitgeführt; die App prüft ihn mit denselben Regeln nach. Suchregel, keine Auslegung; gekennzeichnet.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'fundamental_export'))
import cik_vorgaenger as CIK_VORGAENGER  # noqa: E402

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
# Mitteilung über verspätete Pflichtmeldung (Formular 12b-25, seit 12.12.2026 für fuehrung_recht_v1): steht in derselben
# Meldungsliste, wird ohne Text übernommen. Zusatzfeld fristMeldungen je Titel; Methode und übrige Felder unverändert.
FRIST_FORMEN = {'NT 10-K', 'NT 10-Q', 'NT 10-K/A', 'NT 10-Q/A'}
TEXT_METHODE = 'ceo_wechsel_text_v3'
# ceo_wechsel_text_v3 (12.12.2026): Die Stichprobe der Textklassen (item_text_v3, 610 Meldungen mit ceo=false) fand 4 echte
# CEO-Wechsel, die v2 übersieht: „reinstated … as CEO“ (NVIDIA), „CEO … intent to retire from those positions“ (West
# Pharmaceutical), „her successor commences service as the Company’s CEO“ (Otis), „commence his role as the Company’s CEO“
# (Church & Dwight). v3 ergänzt diese Formen (CEO_POSITIV Nr. 12–14, „reinstat“ in Nr. 3). Der Tochter-Test prüft jetzt
# alle großgeschriebenen Wörter nach „of“ (vorher nur zwei; „NextEra Energy Resources“ galt als NextEra Energy) und
# setzt beim letzten CEO-Titel im Treffer an, nicht am Trefferende.
# ceo_wechsel_text_v2 (09.12.2026): v1 (CEO-Begriff und Wechselwort im selben Satz) traf in einer Stichprobe von 60 Belegen
# nur etwa 24 echte CEO-Wechsel (Vergütung, Lebensläufe, Töchter, „Berater des CEO“). v2 verlangt, dass der CEO-Titel
# Gegenstand des Wechsels ist, schließt Vergütungs- und Lebenslaufsätze sowie Titel bei Töchtern oder Regionen aus.
# Gleiche Muster und gleiche Regeln in der App (src/lib/sec-8k.ts); Groß-/Kleinschreibung egal, nur ASCII-Klassen.
CEO_TITEL = (r"(?:(?:president|chair(?:man|woman|person)?(?:\s+of\s+the\s+board)?|acting|interim|co-|sole|group|global)\s*"
             r"(?:and\s+|&\s*|,\s*)?)*(?:chief\s+executive\s+officers?|ceos?)\b")
CEO_DET = r"(?:the\s+)?(?:new\s+|next\s+|permanent\s+)?(?:[\w.&-]+[’']s\s+)?(?:new\s+|next\s+)?"
_T = CEO_DET + CEO_TITEL
CEO_POSITIV = [
    r"\b(?:retir|resign|step(?:s|ped|ping)?\s+down|depart|transition)\w*\s+(?:from\s+(?:(?:his|her|their|the)\s+)?(?:roles?|positions?|offices?|duties)\s+)?as\s+" + _T,
    r"\b(?:retir|resign|step(?:s|ped|ping)?\s+down|depart)\w*\s+from\s+(?:(?:his|her|their|the)\s+)?" + CEO_TITEL,
    r"\b(?:appoint\w*|named?\b(?!\s+executive)|elect\w*|promot\w*|hired?|reinstat\w*)\s+(?:[^;]{0,100}?\s)?as\s+" + _T,
    r"\b(?:appoint\w*|named?\b(?!\s+executive)|elect\w*|promot\w*)\s+(?:to\s+)?" + _T,
    r"\b(?:appoint\w*|named?|elect\w*|promot\w*|transition\w*)\s+(?:[^;]{0,100}?\s)?to\s+(?:the\s+)?(?:role|position|office)s?\s+of\s+" + _T,
    r"\bsucceed\w*\s+[^;]{0,100}?\s+as\s+" + _T,
    r"\b" + CEO_TITEL + r"\s+(?:succession|transition)\b",
    r"\b(?:appointment|election|departure|retirement|resignation|succession)\s+of\s+" + _T,
    r"\b(?:no\s+longer\s+serv\w*|ceas\w*\s+(?:to\s+serve|serving))\s+as\s+" + _T,
    r"\bsuccessor\s+(?:to\s+[^;]{0,60}?\s+)?as\s+" + _T,
    r"\b" + CEO_TITEL + r"(?:\s*\([^)]{0,20}\))?\s*,\s+(?:has\s+|will\s+|intends\s+to\s+|plans\s+to\s+|is\s+expected\s+to\s+)?(?:retire|resign|step\s+down|depart)\w*",
    # v3
    r"\b" + CEO_TITEL + r"[^;]{0,200}?\b(?:retir|resign|step(?:s|ped|ping)?\s+down|depart)\w*\s+from\s+(?:all\s+of\s+|each\s+of\s+)?(?:those|these|such|both|his|her|their)\s+(?:positions|roles|offices)\b",
    r"\b(?:commenc|assum|begin|start)\w*\s+(?:(?:his|her|their|the)\s+)?(?:roles?|positions?|offices?|duties)\s+as\s+" + _T,
    r"\bsuccessor\b[^;]{0,60}?\b(?:commenc|begin|start|assum)\w*\s+(?:(?:service|serving|employment|duties)\s+)?as\s+" + _T,
]
CEO_AUSSCHLUSS = (r"\b(?:awards?|grants?|granted|compensation|salary|bonus|incentive|severance|equity|rsus?|psus?|stock\s+options?|perquisites?)\b"
                  r"|\bfrom\s+(?:[a-z]+\s+)?(?:\d{1,2},\s+)?\d{4}\s+(?:to|until|through)\b|\bprior\s+to\b|\bformerly\b"
                  r"|\bwhere\s+(?:he|she|they)\s+served\b|\bsuccession\s+planning\b|\bjoined\b")
# Wörter, die nach „CEO,“ oder „CEO “ folgen dürfen, ohne eine Tochter oder Region zu bezeichnen.
CEO_FOLGE_OK = ['effective', 'and', 'age', 'who', 'which', 'in', 'on', 'with', 'to', 'as', 'until', 'following', 'upon', 'subject',
                'replacing', 'succeeding', 'mr', 'ms', 'mrs', 'dr', 'the', 'a', 'an', 'his', 'her', 'their', 'its', 'will', 'has', 'was',
                'is', 'by', 'for', 'from', 'at', 'date', 'plan', 'this', 'transition', 'succession', 'elect', 'designate']
CEO_FIRMA_OK = ['company', 'corporation', 'registrant']
CEO_FIRMA_FUELL = ['inc', 'corp', 'corporation', 'company', 'the', 'group', 'holdings', 'holding', 'plc', 'ltd', 'co', 'incorporated', 'and', 'n.v', 'nv', 'sa', 'ag', 'se', 'llc', 'lp']
_FL = re.I | re.A
_POS_RE = re.compile('|'.join('(?:%s)' % x for x in CEO_POSITIV), _FL)
_AUS_RE = re.compile(CEO_AUSSCHLUSS, _FL)
_TITEL_RE = re.compile(CEO_TITEL, _FL)
_ABK_RE = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|Jr|Sr|Inc|Corp|Co|Ltd|No|St|Messrs|U\.S|L\.P|N\.A|N\.V|Ph\.D)\.|(?:^|\s)[A-Z]\.)$")


def firma_woerter(name, ticker):
    """Wörter des SEC-Firmennamens (ohne Rechtsform) und das Kürzel, klein geschrieben."""
    w = [x for x in re.findall(r"[a-z0-9&!.-]+", str(name or '').lower()) if x.strip('.') not in CEO_FIRMA_FUELL and len(x.strip('.')) >= 2]
    return sorted({x.strip('.') for x in w} | ({str(ticker).lower()} if ticker else set()))


def ceo_tochter(rest, firma):
    """True, wenn der CEO-Titel zu einer Tochter, Region oder fremden Firma gehört (Text direkt nach dem Titel)."""
    rest = re.sub(r"^\s*\([^)]{0,40}\)", '', rest, flags=re.A)
    # v3: „… CEO and Chair of the Board (of Directors)“ ist die eigene Firma
    rest = re.sub(r"^\s+and\s+[Cc]hair\w*\s+of\s+the\s+[Bb]oard(?:\s+of\s+[Dd]irectors)?", '', rest, flags=re.A)
    m = re.match(r"\s*,\s*([A-Za-z]+)", rest, re.A)
    if m and m.group(1)[0].isupper() and m.group(1).lower() not in CEO_FOLGE_OK:
        return True
    if re.match(r"\s*[-–—]\s*[A-Z]", rest, re.A):
        return True
    m = re.match(r"\s+(?:and\s+(?:[Pp]resident|[Cc]hair\w*)\s+)?(?:of|at)\s+(?:the\s+)?([A-Za-z0-9][\w&!.-]*)((?:\s+[A-Z][\w&-]*)*)", rest, re.A)
    if m:
        w1 = m.group(1).lower().rstrip('.')
        if w1 not in CEO_FIRMA_OK and w1 not in firma:
            return True
        # v3: alle folgenden großgeschriebenen Wörter (vorher nur eines)
        for w in m.group(2).split():
            w = w.lower().rstrip('.')
            if w1 in firma and w not in firma and w not in CEO_FIRMA_FUELL:
                return True
    m = re.match(r"\s+([A-Z][a-z]+)\b", rest, re.A)
    if m and m.group(1).lower() not in CEO_FOLGE_OK:
        return True
    return False


def besitz_fremd(vorher, firma):
    """v3: True, wenn direkt vor dem Titel eine fremde Besitzform steht („IPG’s CEO“, „ComEd’s CFO“)."""
    vor = re.search(r"([\w.&-]+)[’']s\s+(?:new\s+|next\s+)?$", vorher, re.A)
    return bool(vor) and vor.group(1).lower().strip('.') not in firma and vor.group(1).lower() not in CEO_FIRMA_OK


def ceo_satz(satz, firma):
    """Treffer (re.Match), wenn der Satz einen CEO-Wechsel der Firma selbst beschreibt; sonst None."""
    if _AUS_RE.search(satz):
        return None
    for m in _POS_RE.finditer(satz):
        # v3: Tochter-Test nach dem letzten CEO-Titel im Treffer (bei Nr. 12 steht der Titel vorn)
        t = list(_TITEL_RE.finditer(satz, m.start(), m.end()))
        # v3: Besitzform vor dem Titel muss die eigene Firma sein („NVIDIA’s CEO“ ja, „IPG’s CEO“ oder „ComEd’s CFO“ nein)
        if t and besitz_fremd(satz[:t[-1].start()], firma):
            continue
        if not ceo_tochter(satz[t[-1].end() if t else m.end():], firma):
            return m
    return None


def saetze(text):
    """Satztrennung an . und ; ohne Trennung nach Abkürzungen (Mr., Inc., Initialen)."""
    out = []
    for teil in re.split(r'(?<=[.;])\s+', text):
        if out and _ABK_RE.search(out[-1]):
            out[-1] += ' ' + teil
        else:
            out.append(teil)
    return out


def beleg_aus(satz, m):
    """Satz, bei Überlänge ein Ausschnitt von BELEG_LAENGE Zeichen ab kurz vor dem Treffer."""
    satz = satz.strip()
    if len(satz) <= BELEG_LAENGE:
        return satz
    start = max(0, min(m.start() - 20, len(satz) - BELEG_LAENGE))
    return satz[start:start + BELEG_LAENGE]
MAX_TEXTE_JE_LAUF = 3000
BELEG_LAENGE = 300
UTC = dt.timezone.utc


def vorgaenger_meldungen(alt, abruf, jetzt):
    """Käufe und Verkäufe (Item 2.01) der geprüften Vorgängernummer (cik_vorgaenger_v1, seit 27.12.2026, P81).

    Nur für die Umbau-Prüfung des Fair Value. Die übrigen Meldungen des Vorgängers gehen nicht in Halte-Check und Risikoscore ein.
    Das Kürzel steht dort oft nicht mehr; die Identität trägt der geprüfte Eintrag."""
    try:
        sub = abruf(alt)
    except Exception:  # noqa: BLE001 - offen mit Grund, Lauf geht weiter
        return {'cik': alt, 'offen': 'SEC-Abruf fehlgeschlagen'}
    if not sub or str(sub.get('cik', '')).lstrip('0') != str(alt):
        return {'cik': alt, 'offen': 'Keine passende SEC-Meldungsliste'}
    e = auswerten({**sub, 'tickers': ['VORGAENGER']}, alt, 'VORGAENGER', jetzt)
    if 'meldungen' not in e:
        return {'cik': alt, 'offen': e['offen']}
    return {'cik': alt, 'erfasstAb': e['erfasstAb'], 'meldungen': [m for m in e['meldungen'] if '2.01' in m['items']]}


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
    frist = [{'form': r['form'][i], 'datum': r['filingDate'][i], 'accession': r['accessionNumber'][i],
              'url': ARCHIV.format(cik=int(cik), acc=r['accessionNumber'][i].replace('-', ''), doc=r['primaryDocument'][i])}
             for i in range(n) if r['form'][i] in FRIST_FORMEN and r['filingDate'][i] >= grenze]
    frist.sort(key=lambda m: (m['datum'], m['accession']), reverse=True)
    aeltestes = min(r['filingDate'])
    return {'meldungen': meldungen, 'fristMeldungen': frist, 'erfasstAb': max(aeltestes, grenze)}


def ceo_wechsel(text, firma=()):
    """(True, Beleg), wenn im Abschnitt zu Item 5.02 ein Satz einen CEO-Wechsel der Firma beschreibt (ceo_satz);
    sonst (False, None). (None, None), wenn der Abschnitt nicht gefunden wird."""
    t = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', text or '')).split())
    m = re.search(r'item\s*5\.02', t, re.I)
    if not m:
        return None, None
    ende = re.search(r'item\s*(?!5\.02)\d\.\d\d', t[m.end():], re.I)
    abschnitt = t[m.end(): m.end() + ende.start()] if ende else t[m.end():]
    for satz in saetze(abschnitt):
        t = ceo_satz(satz.strip(), firma)
        if t:
            return True, beleg_aus(satz.strip(), t)
    return False, None


def texte_ergaenzen(out, cache, laden, jetzt):
    """Ergänzt jede 5.02-Meldung um ceo/beleg aus dem Cache; lädt fehlende Texte (höchstens MAX_TEXTE_JE_LAUF)."""
    zahl = {'geladen': 0, 'aus_cache': 0, 'fehler': 0, 'ausstehend': 0, 'ceo': 0}
    for t in out['titel'].values():
        ident = t.get('identity') or {}
        firma = firma_woerter(ident.get('sec_name'), str(ident.get('listing_symbol', '')).split(':')[-1])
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
                    ceo, beleg = ceo_wechsel(laden(m['url']), firma)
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
    out['textMuster'] = {'titel': CEO_TITEL, 'det': CEO_DET, 'positiv': CEO_POSITIV, 'ausschluss': CEO_AUSSCHLUSS,
                         'folgeOk': CEO_FOLGE_OK, 'firmaOk': CEO_FIRMA_OK, 'firmaFuell': CEO_FIRMA_FUELL}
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


def berechne(universum, abruf, jetzt, vorgaenger_liste=None):
    titel, zahl = {}, {'abgerufen': 0, 'fehler': 0, 'verworfen': 0, 'ausland': 0, 'ohne_meldungsliste': 0}
    for r in universum:
        ls, cik = r.get('listing_symbol'), r.get('cik')
        if not ls or not cik or not str(cik).isdigit():
            continue
        ident = {'listing_symbol': ls, 'isin': r.get('isin'), 'currency': r.get('currency'), 'cik': int(cik)}
        alt = CIK_VORGAENGER.vorgaenger(r, vorgaenger_liste, jetzt.date())
        zusatz = {'vorgaenger': vorgaenger_meldungen(alt, abruf, jetzt)} if alt else {}
        try:
            sub = abruf(int(cik))
            zahl['abgerufen'] += 1
        except Exception:  # noqa: BLE001 - Abruf fehlgeschlagen: offen mit Grund, Lauf geht weiter
            zahl['fehler'] += 1
            titel[ls] = {'identity': ident, 'offen': 'SEC-Abruf fehlgeschlagen', **zusatz}
            continue
        if sub is None:
            zahl['ohne_meldungsliste'] += 1
            titel[ls] = {'identity': ident, 'offen': 'Keine SEC-Meldungsliste zu dieser CIK', **zusatz}
            continue
        if isinstance(sub.get('name'), str) and sub['name'].strip():
            ident['sec_name'] = sub['name'].strip()[:120]
        e = auswerten(sub, cik, r.get('ticker') or ls.split(':')[-1], jetzt)
        if e.pop('verworfen', False):
            zahl['verworfen'] += 1
        if 'Ausländischer' in str(e.get('offen', '')):
            zahl['ausland'] += 1
        titel[ls] = {'identity': ident, **e, **zusatz}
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
                        'frist_meldungen': sum(len(t.get('fristMeldungen') or []) for t in titel.values()),
                        'titel_mit_frist_meldung': sum(1 for t in titel.values() if t.get('fristMeldungen')),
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
