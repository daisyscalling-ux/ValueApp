"""Terminkalender (termine_v1, seit 26.12.2026, P77, Entscheidung des Nutzers). Regeln und Messung: TERMINE.md.

Je Titel der nächste Berichtstermin:
- bestaetigt: Die Firma nennt den Tag in der Überschrift einer Pflicht- oder Pressemeldung (Nachrichtenarchiv, nur Verteiler der
  Firmen selbst). Der Firmenname muss vor dem Verb stehen und zur Notierung passen, das Datum genau eines sein.
- geschaetzt: Termin von Yahoo (marktreaktion.naechster_termin der Ergänzungsdatei).
Fehlt beides oder widerspricht es sich, bleibt der Termin offen und nennt den Grund. Nur Anzeige, scoreContribution 0.
Kein Netz, keine KI. Aufruf: python value_radar/termine/termine.py value_radar/daten
"""
import collections
import datetime as dt
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'nachrichten_trends'))
from trends import archiv_lesen  # noqa: E402

UTC = dt.timezone.utc
METHODE = 'termine_v1'
REAKTION_METHODE, KONSENS_METHODE = 'earnings_reaction_2d_local_index_v1', 'consensus_quarter_0q_1q_v1'
ARCHIV_TAGE = 120             # so weit im Voraus kündigen Firmen Termine an
YAHOO_MAX_ALTER_TAGE = 45     # wie MARKTREAKTION_MAX_ALTER_TAGE der App
KONSENS_MAX_ALTER_TAGE = 7    # wie QUARTAL_KONSENS_MAX_ALTER_TAGE der App
MAX_ABWEICHUNG_TAGE = 30      # Meldung und Yahoo weiter auseinander: vermutlich verschiedene Quartale, Meldung zählt nicht
SELBER_BERICHT_TAGE = 45      # Yahoo-Termin so kurz nach einem gemeldeten, schon vergangenen Tag meint denselben Bericht
QUARTAL_BIS_BERICHT = 120     # Bericht höchstens so viele Tage nach Quartalsende, sonst gehört der Konsens zu einem anderen Quartal
VERTEILER = {'businesswire.com': 'Business Wire', 'globenewswire.com': 'GlobeNewswire', 'prnewswire.com': 'PR Newswire'}

MONAT = {m: i + 1 for i, m in enumerate(('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'))}
_MO = r'(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)\b\.?'
DATUM = re.compile(rf'(?i)\b{_MO} (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (20\d\d))?|\b(\d{{1,2}})(?:st|nd|rd|th)? {_MO}(?:,? (20\d\d))?')
ENDE = re.compile(r'(?i)\b(ended|ending|end|as of)\s*$')
VERB = re.compile(r'(?i)\s(?:to|will|announces?|schedules?|sets?|confirms?)\s')
BERICHT = re.compile(r'(?i)\b(results|earnings)\b')
# Studienergebnisse („to Announce Phase 3 Results“) sind kein Geschäftsbericht.
ZEITRAUM = re.compile(r'(?i)\b(quarter|quarterly|q[1-4]|fiscal|full[- ]year|half[- ]year|year[- ]end|interim|financial|earnings)\b')
STUDIE = re.compile(r'(?i)\b(phase|topline|top-line|trial|study|clinical)\b')
HANDLUNG = re.compile(r'(?i)\b(announce|report|release|host|hold|held|webcast|broadcast|publish|discuss|date|schedules?|sets?)\b')
NUR_GESPRAECH = re.compile(r'(?i)\b(call|webcast)\b')
VEROEFFENTLICHT = re.compile(r'(?i)\b(to|will) (announce|report|release|publish)\b')
RECHTSFORM = {'inc', 'incorporated', 'corp', 'corporation', 'co', 'company', 'ltd', 'limited', 'plc', 'sa', 'se', 'ag', 'nv', 'the', 'holding', 'holdings', 'group', 'lp', 'llc'}


def tag(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def worte(name):
    """Name -> Wörter ohne Klammern, Satzzeichen und Rechtsform (Reihenfolge bleibt)."""
    s = re.sub(r'\([^)]*\)', ' ', str(name or '')).lower().replace('&', ' and ').replace('.', '').replace("'", '').replace('’', '')
    w = re.findall(r'\w+', s)
    while w and w[-1] in RECHTSFORM:
        w.pop()
    return w[1:] if w and w[0] == 'the' else w


def firma_passt(teil, name, symbol):
    """Firmenteil der Überschrift muss der Anfang des Namens im Universum sein. „FedEx Freight“ passt nicht zu FedEx."""
    t, n = worte(teil), worte(name)
    if t and t == n[:len(t)]:
        return True
    kurz = re.sub(r'[^A-Z]', '', teil)          # „P&G“, „ADP“: genau das Kürzel der Notierung
    return len(kurz) >= 2 and teil.strip() == teil.strip().upper() and kurz == symbol.split(':')[-1]


def verteiler(url):
    u = urllib.parse.urlsplit(str(url or ''))
    host = (u.hostname or '').removeprefix('www.')
    return VERTEILER.get(host) if u.scheme == 'https' else None


def daten_im_titel(titel, veroeffentlicht):
    """Alle künftigen Kalendertage der Überschrift; Stichtage („ended December 31“) zählen nicht."""
    out = []
    for m in DATUM.finditer(titel):
        if ENDE.search(titel[:m.start()]):
            continue
        mon, t, j = (m[1], m[2], m[3]) if m[1] else (m[5], m[4], m[6])
        try:
            d = dt.date(int(j or veroeffentlicht.year), MONAT[mon[:3].lower()], int(t))
            if not j and d < veroeffentlicht - dt.timedelta(days=30):
                d = d.replace(year=d.year + 1)
        except ValueError:
            continue
        if d not in out:
            out.append(d)
    return out


def meldung_lesen(z, name):
    """Archivzeile -> {datum, art, quelle} oder None. Nennt der Titel zwei Tage, zählt der erste nur bei „to report … on X … call on Y“."""
    titel, sym = str(z.get('title') or ''), str(z.get('symbol') or '')
    haus, pub = verteiler(z.get('url')), tag(z.get('publishedAt'))
    v = VERB.search(titel)
    if not (haus and pub and v and BERICHT.search(titel) and ZEITRAUM.search(titel) and not STUDIE.search(titel) and HANDLUNG.search(titel[v.start():])) or not firma_passt(titel[:v.start()], name, sym):
        return None
    tage = daten_im_titel(titel, pub)
    if not tage or (len(tage) > 1 and not VEROEFFENTLICHT.search(titel)):
        return None
    d = tage[0]
    if d < pub or (d - pub).days > ARCHIV_TAGE or d.weekday() > 4:
        return None
    gespraech = bool(NUR_GESPRAECH.search(titel)) and not VEROEFFENTLICHT.search(titel)
    return {'datum': d.isoformat(), 'art': 'telefonkonferenz' if gespraech else 'bericht',
            'quelle': {'name': haus, 'url': z['url'], 'titel': titel[:240], 'veroeffentlicht': pub.isoformat()}}


def meldungen(archiv, namen):
    """Je Notierung die neueste gültige Meldung (eine spätere Meldung verschiebt den Termin)."""
    out = {}
    for z in sorted(archiv, key=lambda x: str(x.get('publishedAt'))):
        s = z.get('symbol')
        if s in namen:
            m = meldung_lesen(z, namen[s])
            if m:
                out[s] = m
    return out


def yahoo_termin(reaktion, heute):
    """(Datum, Stand, Grund). Vergangene oder alte Termine zählen nicht."""
    r = reaktion or {}
    if r.get('method') != REAKTION_METHODE:
        return None, None, 'Termine noch nicht gespeichert'
    stand, d = tag(r.get('as_of')), tag(r.get('naechster_termin'))
    if stand is None or (heute - stand).days > YAHOO_MAX_ALTER_TAGE or stand > heute + dt.timedelta(days=1):
        return None, None, f'Yahoo-Termin älter als {YAHOO_MAX_ALTER_TAGE} Tage'
    if d is None:
        return None, stand, 'Yahoo nennt keinen nächsten Termin'
    if d < heute:
        return None, stand, f'Letzter bekannter Termin {d:%d.%m.%Y} ist vorbei'
    return d, stand, None


def termin(meldung, reaktion, heute):
    """Meldung vor Yahoo; Widerspruch und bereits vergangene Berichte bleiben offen."""
    y, stand, grund = yahoo_termin(reaktion, heute)
    m = tag(meldung['datum']) if meldung else None
    basis = {'datum': None, 'status': None, 'art': None, 'quelle': None, 'yahoo': {'datum': y.isoformat(), 'stand': stand.isoformat()} if y else None, 'grund': None}
    if m and m >= heute and not (y and abs((m - y).days) > MAX_ABWEICHUNG_TAGE):
        return {**basis, 'datum': m.isoformat(), 'status': 'bestaetigt', 'art': meldung['art'], 'quelle': meldung['quelle']}
    if m and m < heute and y and (y - m).days <= SELBER_BERICHT_TAGE:
        return {**basis, 'grund': f'Bericht war laut Firmenmeldung am {m:%d.%m.%Y}, nächster Termin noch offen'}
    if y:
        return {**basis, 'datum': y.isoformat(), 'status': 'geschaetzt', 'art': 'bericht'}
    return {**basis, 'grund': grund}


def erwartung(konsens, datum, heute):
    """Gewinn je Aktie für das Quartal, über das am Termin berichtet wird, sonst None."""
    k, d = konsens or {}, tag(datum)
    p = (k.get('periods') or {}).get('0q') or {}
    stand, ende = tag(k.get('as_of')), tag(p.get('quarter_end'))
    if k.get('method') != KONSENS_METHODE or not k.get('usable') or not k.get('currency') or None in (stand, ende, d):
        return None
    if (heute - stand).days > KONSENS_MAX_ALTER_TAGE or not 0 < (d - ende).days <= QUARTAL_BIS_BERICHT or not isinstance(p.get('eps_avg'), (int, float)):
        return None
    v = p.get('year_ago_eps')
    return {'eps': p['eps_avg'], 'vorjahr': v if isinstance(v, (int, float)) else None, 'waehrung': k['currency'], 'quartal_ende': ende.isoformat(), 'stand': stand.isoformat()}


def reaktionen(reaktion):
    """Letzte Kursreaktionen (zwei Tage); gegen den Markt nur, wenn alle Quartale den Index haben. Den Median bildet die App."""
    q = [x for x in (reaktion or {}).get('quartale') or [] if isinstance(x.get('reaktion'), (int, float))]
    markt = bool(q) and all(isinstance(x.get('gegen_markt'), (int, float)) for x in q)
    return {'basis': 'markt' if markt else 'roh', 'werte': [round(x['gegen_markt' if markt else 'reaktion'], 4) for x in q[:8]]}


def auswerten(universum, dateien, archiv, jetzt):
    heute = jetzt.date()
    titel = {u['listing_symbol']: u for u in universum if u.get('listing_symbol')}
    gemeldet = meldungen(archiv, {s: u.get('name') for s, u in titel.items()})
    out = []
    for s, u in sorted(titel.items()):
        d = dateien.get(s)
        d = d if d and d.get('symbol') == s else {}
        t = termin(gemeldet.get(s), d.get('marktreaktion'), heute)
        out.append({'symbol': s, 'isin': u.get('isin'), 'name': u.get('name'), **t,
                    'erwartung': erwartung(d.get('quartal_konsens'), t['datum'], heute) if t['datum'] else None, 'reaktionen': reaktionen(d.get('marktreaktion'))})
    c = collections.Counter(x['status'] or 'offen' for x in out)
    return {'schema': 1, 'method': METHODE, 'generatedAt': jetzt.isoformat(), 'scoreContribution': 0,
            'zahlen': {'titel': len(out), **{k: c[k] for k in ('bestaetigt', 'geschaetzt', 'offen')}}, 'titel': out}


def main(ordner, jetzt=None):
    ordner, jetzt = Path(ordner), jetzt or dt.datetime.now(UTC)
    universum = json.loads((ordner / 'cf_universum.json').read_text(encoding='utf8'))['kandidaten']
    dateien = {}
    for u in universum:
        s = u.get('listing_symbol')
        f = ordner / 'fundamentals' / (re.sub(r'[^A-Za-z0-9._-]', '_', s) + '.json') if s else None
        if f and f.exists():
            d = json.loads(f.read_text(encoding='utf8'))
            dateien[s] = {k: d.get(k) for k in ('symbol', 'marktreaktion', 'quartal_konsens')}
    if len(dateien) < len(universum) / 2:
        raise SystemExit(f'Nur {len(dateien)} Ergänzungsdateien für {len(universum)} Titel, alter Stand bleibt')
    doc = auswerten(universum, dateien, archiv_lesen(ordner / 'nachrichten_archiv', jetzt - dt.timedelta(days=ARCHIV_TAGE)), jetzt)
    ziel = ordner / 'cf_termine.json'
    tmp = ziel.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    tmp.replace(ziel)
    print(json.dumps(doc['zahlen'], ensure_ascii=False))
    return doc


if __name__ == '__main__':
    main(sys.argv[1])
