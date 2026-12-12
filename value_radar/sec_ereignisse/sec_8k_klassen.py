"""Textklassen zu 8-K-Meldungen (item_text_v1 seit 12.12.2026, v2 am selben Tag, Phase 2a von Führung und Recht, Entscheidung des Nutzers:
erst einteilen und Stichprobe prüfen, Punkte danach).

Liest cf_sec_8k.json (sec_8k.py) und lädt für jede Meldung mit Item 3.01, 4.01 oder 5.02 einmal das Hauptdokument aus dem
SEC-Archiv (SEC_USER_AGENT, höchstens 5 Abrufe je Sekunde, Zeitbudget je Lauf; Rest im nächsten Lauf). Ergebnis je
Zugangsnummer in daten/sec_8k_klassen.json; neu geladen nur bei Methodenwechsel.

Je Item wird nur der eigene Abschnitt satzweise geprüft:
- 3.01: regelverstoss (Hinweis der Börse auf Nichteinhaltung), boersenwechsel (freiwilliger Wechsel der Notierung),
  uebernahme (Delisting wegen Fusion oder Übernahme), compliance_zurueck (Regeln wieder erfüllt). Widersprechen sich die
  Treffer oder fehlt jeder Treffer, bleibt die Klasse offen (None).
- 4.01: mit_befund (Meinungsverschiedenheit, wesentliche Kontrollschwäche als meldepflichtiges Ereignis, Rücktritt oder
  Verzicht des Prüfers), ohne_befund (ausdrücklich keine Meinungsverschiedenheit und kein Befund), sonst offen.
- 5.02: CFO-Wechsel (gleiche Satzregeln wie ceo_wechsel_text_v2 mit CFO-Titel), CEO-Rückkehr (resume/return/reassume als CEO),
  und bei ceo=false bis zu 3 Sätze mit CEO-Titel als Stichprobe für eine spätere CEO-Regel v3.
Jede Klasse trägt den Beleg-Satz (höchstens 300 Zeichen). Nur Messung: scoreContribution 0. Punkte vergibt weiter nur
fuehrung_recht.py nach seiner Tabelle; neue Punkte erst nach Stichprobe und Entscheidung des Nutzers.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sec_8k as s8  # noqa: E402

METHOD = 'item_text_v5'
# v5 (12.12.2026): CFO nur, wenn das „as“ vor dem CFO-Titel nicht zu einem Fortführungs- oder Rückblickverb gehört
# (CFO_FORTFUEHRUNG). Fehltreffer in v4: „Following the reinstatement of Mr. Huang, Ms. Kress will continue to serve as
# NVIDIA’s … Chief Financial Officer“ (NVIDIA 23.11.2026) und „Upon Mr. Pokorny’s appointment as …, Mr. Visoso, who
# previously served as the Company’s Chief Financial Officer …“ (SanDisk). Das Wechselwort davor betrifft dort eine
# andere Person oder Rolle. 2 von 224 CFO-Belegen. Nicht bei „succeed“ (Skyworks: „will succeed X, who has served as
# … Interim CFO“ ist ein Wechsel). CEO-Regel unverändert (dieselbe Prüfung träfe 0 von 169 CEO-Belegen).
# v4 (12.12.2026): CFO-Wechsel mit den Satzregeln von ceo_wechsel_text_v3 (drei neue Formen, Tochter-Test über alle Wörter).
# v3 (12.12.2026): Netzwerknamen werden vereinheitlicht (PwC = PricewaterhouseCoopers, EY = Ernst & Young); in v2 zählte
# Amcor (PwC Schweiz zu PwC USA) wegen der zwei Schreibweisen noch als Rücktritt mit Befund.
# v2 (12.12.2026, nach dem ersten Lauf mit echten Texten; eigene Fehler in v1):
# - 3.01: Der Item-Titel („Notice of Delisting or Failure to Satisfy …; Transfer of Listing“) stand im Abschnitt und traf in
#   12 von 13 Meldungen beide Klassen; Titel werden entfernt. „to regain compliance“ (Plan) zählte als „Regeln wieder
#   erfüllt“; jetzt nur Vergangenheit („regained“, „now complies“).
# - 4.01: Satztrennung an „;“ trennte „there were no (i) disagreements …; or (ii) any matter that was the subject of a
#   disagreement“ von der Verneinung (5 Fehltreffer); 4.01 trennt nur an „.“. Prüferwechsel im selben Netzwerk (z. B. PwC
#   Schweiz zu PwC USA) ist kein Rücktritt mit Befund.
# - 5.02: CEO-Rückkehr auch mit „reinstated“ (NVIDIA 23.11.2026).
QUELL_METHODE = s8.METHOD
ITEMS_TEXT = ('3.01', '4.01', '5.02')
ZEITBUDGET_S = 25 * 60
MAX_KANDIDATEN = 3
_FL = re.I | re.A

# 3.01
R301 = {
    'compliance_zurueck': r"\bregained\s+compliance\b|\bback\s+in\s+compliance\b|\bnow\s+(?:in\s+compliance|complies)\b|\bhas\s+(?:been\s+)?(?:satisfied|cured)\b",
    'uebernahme': r"\b(?:merger|acquisition|business\s+combination|take-?over)\b",
    'boersenwechsel': r"\btransfer\w*\s+(?:of\s+)?(?:the\s+|its\s+|our\s+)?(?:stock\s+exchange\s+)?listing\b|\btransfer\w*\s+(?:the\s+|its\s+|our\s+)?(?:common\s+stock|ordinary\s+shares|shares|securities)\b[^;]{0,80}\bto\s+(?:the\s+)?(?:nasdaq|new\s+york\s+stock\s+exchange|nyse)\b|\bvoluntar\w*\s+(?:to\s+)?(?:delist|withdraw|transfer)",
    'regelverstoss': r"\bnot\s+in\s+compliance\b|\bnon-?compliance\b|\bdeficienc\w*|\bfail\w*\s+to\s+(?:satisfy|comply|meet|timely\s+file|file)\b|\bdoes\s+not\s+(?:satisfy|comply|meet)\b|\bminimum\s+bid\s+price\b|\bdelinquen\w*|\bno\s+longer\s+(?:complies|satisfies|meets)\b",
}
# Übernahme zählt nur, wenn zugleich von Delisting oder Form 25 die Rede ist (sonst erwähnt der Text nur eine Fusion).
R301_TITEL = r"notice\s+of\s+delisting\s+or\s+failure\s+to\s+satisfy\s+a\s+continued\s+listing\s+rule\s+or\s+standard\s*;?|\btransfer\s+of\s+listing\b\.?"
R301_DELIST = r"\bdelist\w*|\bform\s+25\b|\bsuspen\w*\s+trading\b|\bremov\w*\s+(?:from\s+)?listing\b"
# 4.01
R401_BEFUND = {
    'meinungsverschiedenheit': r"\bdisagreements?\b",
    'kontrollschwaeche': r"\bmaterial\s+weakness(?:es)?\b",
    'ruecktritt_pruefer': r"\b(?:resign\w*|declin\w*\s+to\s+stand\s+for\s+re-?(?:election|appointment)|will\s+not\s+stand\s+for\s+re-?(?:election|appointment))\b",
}
R401_NEGATION = r"\b(?:no|not|none|neither|nor|without|never)\b"
# Standardsätze ohne Befund: „any such disagreement“, „subject matter of the disagreement“, „if not resolved“.
R401_FLOSKEL = r"\bany\s+(?:such\s+)?disagreements?\b|\bsubject\s+of\s+(?:a|any)\s+\W?disagreements?\b|\bsubject\s+matter\s+of\s+(?:the\s+|any\s+|such\s+)?disagreements?\b|\bif\s+not\s+resolved\b"
R401_OHNE = r"\b(?:no|not\s+any|neither)\b[^.]{0,120}?\bdisagreements?\b"  # v2: auch „there were no: (i) disagreements“
R401_NETZWERK = r"pricewaterhouse\w*|\bpwc\b|deloitte|\bkpmg\b|ernst\s*&\s*young|\bey\b|grant\s+thornton|\bbdo\b|\brsm\b|\bmazars\b|\bforvis\b"
R401_PRUEFER = r"\b(?:llp|auditor|accountants?|accounting\s+firm|audit\s+firm|deloitte|kpmg|ernst|pricewaterhouse|pwc|grant\s+thornton|bdo|rsm)\b"
# 5.02: CFO mit den Satzregeln von ceo_wechsel_text_v2, Titel getauscht.
CFO_TITEL = (r"(?:(?:executive\s+vice\s+president|senior\s+vice\s+president|vice\s+president|acting|interim|group|global)\s*"
             r"(?:and\s+|&\s*|,\s*)?)*(?:chief\s+financial\s+officers?|cfos?|principal\s+financial(?:\s+and\s+accounting)?\s+officer)\b")
CFO_POSITIV = [p.replace(s8._T, s8.CEO_DET + CFO_TITEL).replace(s8.CEO_TITEL, CFO_TITEL) for p in s8.CEO_POSITIV]
CEO_RUECKKEHR = (r"\b(?:resum|return|reassum|re-?appoint|re-?join|reinstat)\w*\s+(?:[^;]{0,80}?\s)?(?:as|to\s+(?:the\s+)?(?:role|position|office)s?\s+of"
                 r"|the\s+(?:role|position|office)s?\s+of)\s+" + s8._T)
# v5: Text direkt vor dem CFO-Titel: „continue(s) (to serve) as“, „remain(s) (in his role) as“, „(previously) served as“.
CFO_FORTFUEHRUNG = (r"\b(?:(?:continu\w*|remain\w*)(?:\s+to\s+(?:serve|act)|\s+serving|\s+acting|\s+in\s+(?:(?:his|her|their|the)\s+)?"
                    r"(?:current\s+)?(?:roles?|positions?|capacit\w+))?|served|(?:previously|formerly)\s+serv\w*|has\s+been\s+serving)\s+as\s+"
                    + s8.CEO_DET + r"$")
_FORT_RE = re.compile(CFO_FORTFUEHRUNG, _FL)
_NACHFOLGE_RE = re.compile(r"succeed", _FL)
_CFO_RE = re.compile('|'.join('(?:%s)' % x for x in CFO_POSITIV), _FL)
_RUECK_RE = re.compile(CEO_RUECKKEHR, _FL)
_CFO_TITEL_RE = re.compile(CFO_TITEL, _FL)
_CEO_TITEL_RE = re.compile(r"\b" + s8.CEO_TITEL, _FL)


def _netz(name):
    """Einheitlicher Netzwerkname: PwC und PricewaterhouseCoopers, EY und Ernst & Young gelten als gleich."""
    n = name.lower()
    return 'pwc' if n.startswith('pricewater') or n == 'pwc' else 'ey' if n.startswith('ernst') or n == 'ey' else n.split()[0]


def klartext(text):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', text or '')).split())


def abschnitt(t, item):
    """Text des Abschnitts zu einem Item (bis zum nächsten Item), sonst None."""
    m = re.search(r'item\s*' + re.escape(item) + r'\b', t, re.I)
    if not m:
        return None
    ende = re.search(r'item\s*(?!' + re.escape(item) + r'\b)\d\.\d\d', t[m.end():], re.I)
    return t[m.end(): m.end() + ende.start()] if ende else t[m.end():]


def _beleg(satz, m):
    return s8.beleg_aus(satz, m)


def _erster(saetze, muster):
    r = re.compile(muster, _FL)
    for s in saetze:
        m = r.search(s)
        if m:
            return s, m
    return None, None


def klasse_301(ab):
    """{'klasse': ..., 'beleg': ..., 'treffer': [...]}; klasse None bei Widerspruch oder ohne Treffer."""
    ab = re.sub(R301_TITEL, ' ', ab, flags=_FL)
    sz = [x.strip() for x in s8.saetze(ab)]
    treffer, belege = [], {}
    for k, mu in R301.items():
        s, m = _erster(sz, mu)
        if s:
            treffer.append(k)
            belege[k] = _beleg(s, m)
    if 'uebernahme' in treffer and not re.search(R301_DELIST, ab, _FL):
        treffer.remove('uebernahme')
    if 'compliance_zurueck' in treffer:
        k = 'compliance_zurueck'
    elif 'uebernahme' in treffer and 'regelverstoss' not in treffer:
        k = 'uebernahme'
    elif treffer == ['boersenwechsel']:
        k = 'boersenwechsel'
    elif treffer == ['regelverstoss']:
        k = 'regelverstoss'
    else:
        k = None
    return {'klasse': k, 'beleg': belege.get(k) if k else next(iter(belege.values()), None), 'treffer': sorted(treffer)}


def klasse_401(ab):
    """mit_befund, wenn ein Befund ohne Verneinung im selben Satz steht; ohne_befund nur mit ausdrücklicher Verneinung.
    Sätze nur an „.“ getrennt: Aufzählungen mit „;“ gehören zur Verneinung davor."""
    sz = [x.strip().replace('\x00', ';') for x in s8.saetze(ab.replace(';', '\x00'))]
    befund, beleg = [], None
    for s in sz:
        for k, mu in R401_BEFUND.items():
            m = re.search(mu, s, _FL)
            if not m or k in befund:
                continue
            if k == 'ruecktritt_pruefer':
                if not re.search(R401_PRUEFER, s, _FL) or re.search(R401_NEGATION + r"[^.;]{0,40}" + mu, s, _FL):
                    continue
                netz = {_netz(x) for x in re.findall(R401_NETZWERK, s, _FL)}
                if len(netz) == 1 and len(re.findall(R401_NETZWERK, s, _FL)) >= 2 and re.search(r"\b(?:appoint|engag)\w*", s, _FL):
                    continue  # Wechsel innerhalb desselben Prüfernetzwerks
            elif k == 'kontrollschwaeche':
                vor = s[:m.start()]
                if re.search(r"\bno\s+(?:[\w-]+\s+){0,3}$", vor, _FL) or not re.search(r"\bexcept\b|\bother\s+than\b|\bidentified\b|\breported\b|\bdisclosed\b", s, _FL):
                    continue
            else:
                if re.search(R401_NEGATION, s[:m.start()], _FL) or re.search(R401_FLOSKEL, s, _FL):
                    continue
            befund.append(k)
            beleg = beleg or _beleg(s, m)
    if befund:
        return {'klasse': 'mit_befund', 'befund': sorted(befund), 'beleg': beleg}
    s, m = _erster(sz, R401_OHNE)
    if s:
        return {'klasse': 'ohne_befund', 'befund': [], 'beleg': _beleg(s, m)}
    return {'klasse': None, 'befund': [], 'beleg': None}


def klasse_502(ab, firma, ceo_v2):
    """CFO-Wechsel, CEO-Rückkehr und (bei ceo_v2 False) Stichprobe der Sätze mit CEO-Titel."""
    sz = [x.strip() for x in s8.saetze(ab)]
    out = {'cfo': False, 'cfoBeleg': None, 'ceoRueckkehr': None}
    for s in sz:
        if s8._AUS_RE.search(s):
            continue
        if not out['cfo']:
            for m in _CFO_RE.finditer(s):
                t = list(_CFO_TITEL_RE.finditer(s, m.start(), m.end()))  # v4: Tochter-Test nach dem letzten CFO-Titel
                if t and s8.besitz_fremd(s[:t[-1].start()], firma):
                    continue
                # v5; nicht bei „succeed“: „will succeed X, who has served as … CFO“ ist der Wechsel selbst (Skyworks)
                if t and not _NACHFOLGE_RE.match(m.group(0)) and _FORT_RE.search(s[:t[-1].start()]):
                    continue
                if not s8.ceo_tochter(s[t[-1].end() if t else m.end():], firma):
                    out['cfo'], out['cfoBeleg'] = True, _beleg(s, m)
                    break
        if out['ceoRueckkehr'] is None:
            m = _RUECK_RE.search(s)
            if m and not s8.ceo_tochter(s[m.end():], firma):
                out['ceoRueckkehr'] = _beleg(s, m)
    if ceo_v2 is False:
        k = []
        for s in sz:
            m = _CEO_TITEL_RE.search(s)
            if m and len(k) < MAX_KANDIDATEN:
                k.append(_beleg(s, m))
        out['ceoKandidaten'] = k
    return out


def auswerten(text, items, firma, ceo_v2=None):
    t = klartext(text)
    out = {}
    for it in items:
        ab = abschnitt(t, it)
        if ab is None:
            out[it] = {'klasse': None, 'grund': 'Abschnitt nicht gefunden'}
        elif it == '3.01':
            out[it] = klasse_301(ab)
        elif it == '4.01':
            out[it] = klasse_401(ab)
        else:
            out[it] = klasse_502(ab, firma, ceo_v2)
    return out


def berechne(sec, cache, laden, jetzt, budget_s=ZEITBUDGET_S, uhr=time.monotonic):
    """Ergänzt cache (Zugangsnummer -> Ergebnis) und liefert Messung. Ohne gültige Quelle nichts laden."""
    zahl = {'geladen': 0, 'aus_cache': 0, 'fehler': 0, 'ausstehend': 0}
    if sec.get('schema') != 1 or sec.get('method') != QUELL_METHODE:
        return {'lauf': zahl, 'grund': 'cf_sec_8k.json fehlt oder hat eine andere Methode'}
    start, aktuell = uhr(), set()
    for ls, t in sorted((sec.get('titel') or {}).items()):
        ident = t.get('identity') or {}
        firma = s8.firma_woerter(ident.get('sec_name'), ls.split(':')[-1])
        for m in t.get('meldungen') or []:
            its = [i for i in ITEMS_TEXT if i in (m.get('items') or [])]
            if not its:
                continue
            acc = m['accession']
            aktuell.add(acc)
            c = cache.get(acc)
            if c and c.get('methode') == METHOD:
                zahl['aus_cache'] += 1
                continue
            if uhr() - start > budget_s:
                zahl['ausstehend'] += 1
                continue
            try:
                k = auswerten(laden(m['url']), its, firma, m.get('ceo'))
                zahl['geladen'] += 1
            except Exception:  # noqa: BLE001 - Text nicht abrufbar: nächster Lauf versucht erneut
                zahl['fehler'] += 1
                continue
            cache[acc] = {'methode': METHOD, 'listing': ls, 'datum': m['datum'], 'url': m['url'], 'items': its,
                          'geprueft_am': jetzt.date().isoformat(), **k}
    return {'lauf': zahl, 'messung': messung(cache, aktuell)}


def messung(cache, aktuell):
    e = [cache[a] for a in aktuell if a in cache and cache[a].get('methode') == METHOD]
    zaehl = lambda it, f: {str(k): v for k, v in sorted(__import__('collections').Counter(f(x[it]) for x in e if it in x).items(), key=lambda kv: str(kv[0]))}
    return {
        'meldungen': len(e),
        '3.01': zaehl('3.01', lambda x: x.get('klasse')),
        '4.01': zaehl('4.01', lambda x: x.get('klasse')),
        '4.01_befund': zaehl('4.01', lambda x: ','.join(x.get('befund') or []) or '-'),
        '5.02_cfo': sum(1 for x in e if (x.get('5.02') or {}).get('cfo')),
        '5.02_ceo_rueckkehr': sum(1 for x in e if (x.get('5.02') or {}).get('ceoRueckkehr')),
        '5.02_ceo_kandidaten': sum(1 for x in e if (x.get('5.02') or {}).get('ceoKandidaten')),
    }


def main(daten):
    ua = os.environ.get('SEC_USER_AGENT', '')
    if '@' not in ua:
        raise SystemExit('SEC_USER_AGENT fehlt; Wert wird nie ausgegeben')
    d = Path(daten)
    sec = json.loads((d / 'cf_sec_8k.json').read_text())
    p = d / 'sec_8k_klassen.json'
    alt = json.loads(p.read_text()) if p.exists() else {}
    cache = alt.get('meldungen') or {}
    pause = 1 / s8.ABRUFE_JE_SEKUNDE

    def laden(url):
        time.sleep(pause)
        return s8.holen_text(url, ua)

    jetzt = dt.datetime.now(dt.timezone.utc)
    r = berechne(sec, cache, laden, jetzt)
    out = {'schema': 1, 'method': METHOD, 'generatedAt': jetzt.isoformat(timespec='seconds'), 'scoreContribution': 0,
           'quelle': {'datei': 'cf_sec_8k.json', 'method': sec.get('method'), 'generatedAt': sec.get('generatedAt')},
           'regeln': {'3.01': R301, '3.01_delisting': R301_DELIST, '4.01': R401_BEFUND, '4.01_ohne': R401_OHNE, '4.01_floskel': R401_FLOSKEL, '3.01_titel': R301_TITEL, '4.01_netzwerk': R401_NETZWERK,
                      'cfo_titel': CFO_TITEL, 'cfo_fortfuehrung': CFO_FORTFUEHRUNG, 'ceo_rueckkehr': CEO_RUECKKEHR},
           **r, 'meldungen': dict(sorted(cache.items()))}
    tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':'))); tmp.replace(p)
    print(json.dumps({'lauf': r['lauf'], 'messung': r.get('messung')}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'value_radar/daten')
