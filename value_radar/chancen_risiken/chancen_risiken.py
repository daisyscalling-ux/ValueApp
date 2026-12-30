"""Chancen und Risiken je Aktie (chancen_risiken_v1, seit 24.12.2026).

Kuratierte Ideen (ideen.json) werden mit den Titeln des Universums verbunden. Zu jeder Idee kommen Schlagzeilen aus dem
Nachrichtenarchiv (news_trends_v1), die zu genau dieser Notierung gehören, die Firma nennen und zum Thema der Idee passen.
Regelbasiert, ohne KI-Abruf. Dazu kommen die belegten Neuigkeiten aus ki_aktualisierung.py (chancen_risiken_ki_v1). Ob eine Schlagzeile für die Chance oder das Risiko spricht, wird nicht bewertet.
Kein Ergebnis fließt in Fair Value, Score oder Urteil (scoreContribution 0). Doku: value_radar/CHANCEN_RISIKEN.md
"""
import datetime as dt
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'nachrichten_trends'))
import trends as nt  # noqa: E402  Archiv, Routine-Filter und Namenskern: eine Quelle der Regeln

METHOD = 'chancen_risiken_v1'
KI_METHOD = 'chancen_risiken_ki_v1'
KI_REGELN = 4   # 30.12.2026: Ereignisse ohne Richtung, schon Gemeldetes, mehrere Ereignisse je Firma (P70). Vorher 3, 26.12.2026: Einzelentscheidung je Ereignis-Schlagzeile (vorher 2, 25.12.: Themenprüfung, Meldungen ohne Idee, eigene Trendliste). Einträge älterer Regeln zählen nicht mehr.
IDEEN = Path(__file__).with_name('ideen.json')
MAX_NEUIGKEITEN, MAX_KI_IDEEN = 2, 2   # je Idee und je Titel
MAX_OHNE_IDEE = 3          # Meldungen zur Firma, zu denen keine Idee passt (seit 30.12.2026; vorher 2, je Seite nur die neueste)
KI_MAX_ALTER_STUNDEN = 72
BEZUG_MAX = 220            # Zeichen für „Warum gerade hier“
FENSTER_TAGE = 30          # Schlagzeilen der letzten 30 Tage
MAX_NACHRICHTEN = 3        # je Titel und Idee
ARCHIV_MAX_ALTER_STUNDEN = 72   # älteres Archiv: Ideen bleiben, Schlagzeilen bleiben offen
STAERKEN = ('stark', 'teilweise')
TEXTFELDER = ('titel', 'these', 'chance', 'risiko')

# Kürzel gelten nur in Großbuchstaben („AI“, nicht „ai“ in anderen Wörtern; „IT“, nicht „it“).
GROSS = ('AI', 'SiC', 'GaN', 'CAD', 'EDA', 'DX', 'RAN', 'SAF', 'IPO', 'ACA', 'EV', 'IRA', 'STB', 'FAA', 'EPA', 'MRO', 'NATO', 'OCC', 'NAV', 'AUM', 'ITA', 'TAP',
         'PRT', 'RNG', 'CLO', 'CDN', 'PMI', 'VBP', 'ADC', 'LOE', 'MFN', 'WTP', 'SOC', 'API', 'TIM', 'CMA', 'CMS', 'SMR', 'PSC')
GROSS_RE = re.compile(r'(?<![\w\\])(' + '|'.join(GROSS) + r')(?!\w)')

# Kauftipps, Aktienvergleiche und reine Kursmeldungen sagen nichts über das Thema und wären ein verstecktes Signal.
TIPP = re.compile(r"\b(?:contrasting\b|stocks? to (?:buy|sell|watch|own|avoid)|should (?:you|investors|i) (?:buy|sell)|(?:better|best|top|smarter)\b.{0,30}\b(?:buy|stocks?|pick)|a (?:strong )?(?:buy|sell)\b|buy,? sell,? or hold|"
                  r"(?:over|under)valued|price target|time to (?:buy|sell)|if you(?:'d|’d)? invest|worth buying|millionaire|\d+ (?:reasons|stocks|things)|(?<![\d.,$])\b\d{1,2} (?:(?!days?|weeks?|months?|years?|million|billion)[\w&-]+ ){1,3}stocks\b|"
                  r"shares? (?:edges?|gap|trading|cross|pass)|(?:edges?|moves?|ticks?) (?:higher|lower|up|down)|seasonal returns|gf value|fair value|here's (?:what|how|why)|\$[\d,]+ (?:invested|investment))"
                  r"|\b(?:buy|sell|hold|neutral|overweight|underweight|outperform)\W{1,2}?(?:rating|points?)\b|\b(?:up|down)grade[sd]?\b|\b(?:cuts?|raises?|lowers?|maintains?) (?:price )?target|\btranscript\b"
                  r"|\bvaluations?\b|\bmispric|\bdeep value\b|\bprice i'd pay\b|[-:–]\s*(?:strong )?(?:buy|sell|hold)\s*$|\btime to invest\b"
                  r"|\bvs\b|\(LSE:[A-Z0-9.]+\)", re.I)
GENERISCH = {'compagnie', 'koninklijke', 'cie', 'financiere', 'banco', 'banca', 'bank', 'international', 'general', 'generale', 'united', 'first', 'national', 'american', 'societe',
             'industria', 'deutsche', 'royal', 'japan', 'new', 'and', 'of', 'de', 'der', 'des', 'du', 'la', 'le', 'les', 'st', 'class', 'gold', 'global', 'capital', 'energy', 'standard', 'public', 'service'}
# Gebräuchliche Namen, die nicht im Firmennamen stehen.
RUFNAMEN = {'NASDAQ:GOOGL': ('Google',), 'NASDAQ:GOOG': ('Google',), 'NASDAQ:META': ('Facebook', 'Instagram'), 'SIX:CFR': ('Richemont', 'Cartier'), 'EURONEXT:MC': ('LVMH',),
            'BME:ITX': ('Inditex', 'Zara'), 'EURONEXT:ML': ('Michelin',), 'BME:IAG': ('IAG',), 'LSE:IAG': ('IAG', 'British Airways'), 'NYSE:SKYD': ('Paramount',), 'TSE:9983': ('Uniqlo',)}
# Schlagzeilen, die eine andere Firma oder ein anderes Wort meinen.
# Partners Group: Der Namenskern „Partners“ traf Surgery Partners und Fondsgesellschaften, 106 von 109 Treffern in 30 Tagen (30.12.2026).
# Kürzel, die auch ein gewöhnliches Wort sind: Flüssiggas (LNG) ist nicht Cheniere, eine Pflichtentnahme (RMD) nicht ResMed.
KUERZEL_MEHRDEUTIG = {'NYSE:LNG', 'NYSE:RMD'}
ANDERE = {'SIX:PGHN': r'^(?!.*\bPartners Group)', 'NASDAQ:PTC': r'PTC Therapeutics', 'NYSE:SOLV': r'SOLV Energy', 'NASDAQ:ADI': r'ADI Global', 'NYSE:HPQ': r'HPQ\b.*(?:Silicon|Gen4|Cells)', 'NYSE:WEC': r'Formula|racing', 'NYSE:GE': r'GE (?:HealthCare|Vernova)', 'NYSE:DOW': r'Dow Jones|[Tt]he Dow|Dow (?:falls|rises|futures)', 'NASDAQ:FOX': r'Kaplan Fox', 'NASDAQ:FOXA': r'Kaplan Fox', 'TSE:9984': r'SoftBank Corp\b', 'TSE:9434': r'SoftBank Group', 'NYSE:TGT': r'Targets?\s+(?:Area|Price|Date|\$)|(?:Price|Drill|New)\s+Target'}


def suchmuster(text):
    return re.compile(r'\b(?:' + GROSS_RE.sub(lambda m: f'(?-i:{m[1]})', text) + r')(?:s|es)?\b', re.I)


def namensmuster(listing, name):
    """Wörter, an denen die Firma in einer Schlagzeile erkannt wird (Kern des Namens, Kürzel in Großbuchstaben, Rufnamen)."""
    woerter = [w for w in re.findall(r"[^\W_][\w'\-]+", name or '') if w.casefold() not in nt.FUELLWOERTER][:3]
    teile = []   # Groß-/Kleinschreibung zählt: „Target“, nicht „target“; durchgehend groß („NVIDIA“) ist erlaubt
    for w in woerter:
        if w.casefold() in GENERISCH:
            continue
        teile += [re.escape(w)] if len(w) <= 3 else [re.escape(w), re.escape(w.upper()), re.escape(w[:1].upper() + w[1:].lower())]
    kuerzel = listing.split(':')[-1]
    if re.fullmatch(r'[A-Z]{3,5}', kuerzel) and listing not in KUERZEL_MEHRDEUTIG:
        teile.append(kuerzel)
    teile += [re.escape(r) for r in RUFNAMEN.get(listing, ())]
    return re.compile(r'\b(?:' + '|'.join(teile) + r")(?:'s|’s)?(?!\w)") if teile else None


def pruefe_ideen(roh):
    """Prüft die kuratierte Datei. Ein Fehler bricht ab: lieber keine neue Datei als eine einseitige Idee."""
    fehler = []
    if roh.get('schema') != 1 or roh.get('scoreContribution') != 0 or not roh.get('kennzeichnung'):
        fehler.append('Kopf ungültig')
    for f in ('reviewed_on', 'review_expires'):
        try:
            dt.date.fromisoformat(str(roh.get(f)))
        except ValueError:
            fehler.append(f'{f} fehlt')
    for i, t in roh.get('ideen', {}).items():
        for f in TEXTFELDER:
            if not isinstance(t.get(f), str) or len(t[f].strip()) < 5:
                fehler.append(f'{i}: {f} fehlt')
        if not t.get('signale'):
            fehler.append(f'{i}: signale fehlt')
        try:
            if suchmuster(t.get('suche') or '').search('') or not t.get('suche') or suchmuster(t['suche']).search('qqqq zzzz'):
                fehler.append(f'{i}: suche fehlt oder trifft alles')
        except re.error as e:
            fehler.append(f'{i}: suche ungültig ({e})')
    for k, t in roh.get('titel', {}).items():
        ids = [z[0] for z in t.get('ideen', [])]
        if 'bezug' in t and not (isinstance(t['bezug'], str) and 40 <= len(t['bezug']) <= BEZUG_MAX):
            fehler.append(f'{k}: bezug ungültig')
        if not ids or len(ids) != len(set(ids)):
            fehler.append(f'{k}: keine oder doppelte Idee')
        for z in t.get('ideen', []):
            if z[0] not in roh['ideen'] or z[1] not in STAERKEN or z[2:] not in ([], ['umgekehrt']):
                fehler.append(f'{k}: Zuordnung ungültig {z}')
    return fehler


def identitaet(q, u):
    """Leer, wenn Notierung, ISIN und Währung der kuratierten Zuordnung zum Universum passen; sonst der Grund."""
    return ('Noch keine Idee hinterlegt' if not q else 'Identität nicht prüfbar: ISIN fehlt' if not q['isin'] or not u.get('isin')
            else 'Identität verworfen: ISIN weicht ab' if q['isin'] != u['isin'] else 'Identität verworfen: Währung weicht ab' if q['currency'] != u.get('currency') else '')


_firmen = {}


def firma_muster(listing, name):
    if (listing, name) not in _firmen:
        _firmen[listing, name] = (namensmuster(listing, name), re.compile(ANDERE[listing]) if listing in ANDERE else None)
    return _firmen[listing, name]


def kernmuster(listing, name):
    """Nur das erste eigene Wort des Namens (ab 4 Zeichen, kein Allerweltswort) und Rufnamen; sonst None. Für die Frage, ob ein Satz von genau einer Firma handelt."""
    w = [x for x in re.findall(r"[^\W_][\w'\-]+", name or '') if x.casefold() not in nt.FUELLWOERTER][:1]
    w = [x for x in w if len(x) >= 4 and x.casefold() not in GENERISCH] + list(RUFNAMEN.get(listing, ()))
    return '(?:' + '|'.join(map(re.escape, w)) + r')\b' if w else None


# Käufe ganzer Beteiligungen („acquire a majority stake in“) sind keine Routine-Fondsmeldung. Der Routinefilter verwarf 19 von 21 in 30 Tagen (30.12.2026).
BETEILIGUNG = re.compile(r"\b(?:acquires?|buys?|takes?|purchases?|proposed to acquire)\b.{0,25}\b(?:majority|minority|controlling|remaining|\d+(?:\.\d+)?%)[^,.]{0,12}\bstake\b", re.I)


def brauchbar(z, listing, name):
    """Schlagzeile mit sicherem Link, die die Firma nennt und keine Routine- oder Tippmeldung ist."""
    firma, andere = firma_muster(listing, name)
    titel = z.get('title') or ''
    if firma is None or not str(z.get('url', '')).startswith('https://') or (nt.ist_routine(titel) and not BETEILIGUNG.search(titel)) or TIPP.search(titel) or not firma.search(titel) or (andere and andere.search(titel)):
        return False
    # „…, UBS says“: Hier spricht die Bank als Analyst über andere, nicht über sich selbst.
    return not re.search(firma.pattern + r'\s+(?:says?|sees?|analysts?)(?:\s+\S+)?\s*$', titel)


def nachrichten(zeilen, listing, name, muster, jetzt):
    """Schlagzeilen einer Notierung zu einer Idee: nennt die Firma, passt zum Thema, keine Routine- oder Tippmeldung."""
    out, gesehen = [], set()
    for z in sorted(zeilen, key=lambda z: (z['publishedAt'], z['title']), reverse=True):
        t = nt.zeit(z.get('publishedAt'))
        if z.get('symbol') != listing or not t or t > jetzt or t < jetzt - dt.timedelta(days=FENSTER_TAGE) or not brauchbar(z, listing, name):
            continue
        # Der eigene Name zählt nicht als Thema („Gold“ in einem Firmennamen).
        if not muster.search(firma_muster(listing, name)[0].sub('·', z['title'])):
            continue
        kern = re.sub(r'\W+', ' ', z['title']).casefold().strip()[:60]
        if kern in gesehen:
            continue
        gesehen.add(kern)
        out.append({k: z[k] for k in ('title', 'url', 'publisher', 'publishedAt')})
        if len(out) == MAX_NACHRICHTEN:
            break
    return out


def neutral(n):
    """Allgemeine Trends ohne Chance oder Risiko (trend_neutral_v1, 25.12.2026, Entscheidung des Nutzers): Die Richtung kann je Firma verschieden sein."""
    return {**n, 'art': 'trend'} if n['aktie'] is None else n


def ki_stand(ki, jetzt):
    """Neuigkeiten und neue Ideen der KI-Auswertung, sofern Kopf und Laufzeit gültig sind; sonst leer mit Grund."""
    t = nt.zeit((ki or {}).get('generatedAt'))
    if not ki or ki.get('schema') != 1 or ki.get('method') != KI_METHOD or ki.get('scoreContribution') != 0 or not t or t > jetzt:
        return [], [], 'Auswertung neuer Nachrichten liegt noch nicht vor' if not ki else 'Auswertung neuer Nachrichten hat ein unbekanntes Format'
    if ki.get('regeln') != KI_REGELN:   # auch wenn der nächste KI-Lauf ausfällt, bleiben alte Fehler nicht stehen
        return [], [], 'neue Auswertung nach geänderten Regeln steht noch aus'
    grenze = jetzt - dt.timedelta(days=FENSTER_TAGE)
    gilt = lambda e: (nt.zeit(e.get('seit')) or grenze) > grenze and e.get('belege')
    alt = jetzt - t > dt.timedelta(hours=KI_MAX_ALTER_STUNDEN)
    return ([e for e in ki.get('neuigkeiten', []) if gilt(e)], [e for e in ki.get('neueIdeen', []) if gilt(e)],
            f'letzte Auswertung neuer Nachrichten älter als {KI_MAX_ALTER_STUNDEN} Stunden' if alt else '')


def baue(roh, universum, zeilen, archiv_stand, jetzt, ki=None):
    fehler = pruefe_ideen(roh)
    if fehler:
        raise SystemExit('Ideen ungültig: ' + '; '.join(fehler[:10]))
    alt = archiv_stand is None or jetzt - archiv_stand > dt.timedelta(hours=ARCHIV_MAX_ALTER_STUNDEN)
    je_titel = defaultdict(list)
    for z in zeilen:
        if z.get('art') == 'u' and z.get('symbol'):
            je_titel[z['symbol']].append(z)
    muster = {i: suchmuster(t['suche']) for i, t in roh['ideen'].items()}
    neuigkeiten, ki_ideen, ki_offen = ki_stand(ki, jetzt)
    neu = defaultdict(list)
    for n in sorted(map(neutral, neuigkeiten), key=lambda n: n['seit'], reverse=True):
        neu[n['aktie'], n['idee']].append({k: n[k] for k in ('art', 'satz', 'seit', 'belege')} | {'allgemein': n['aktie'] is None})
    ki_je = defaultdict(list)
    for x in sorted(ki_ideen, key=lambda x: x['seit'], reverse=True):
        for k in x['aktien']:
            ki_je[k].append(x)
    titel, stark, zahl = {}, defaultdict(list), {'titel': 0, 'mitIdeen': 0, 'offen': 0, 'mitNachrichten': 0, 'ideenMitNachrichten': 0, 'nachrichten': 0, 'mitBezug': 0, 'mitNeuigkeit': 0, 'neueIdeen': 0}
    for u in universum.get('kandidaten', []):
        k = u.get('listing_symbol') or u.get('ticker')
        zahl['titel'] += 1
        ident = {'listing_symbol': k, 'isin': u.get('isin'), 'currency': u.get('currency'), 'name': u.get('name')}
        q = roh['titel'].get(k)
        grund = identitaet(q, u)
        if grund:
            zahl['offen'] += 1
            titel[k] = {'identity': ident, 'offen': grund, 'ideen': []}
            continue
        ideen = []
        for z in q['ideen']:
            n = [] if alt else nachrichten(je_titel.get(k, []), k, u.get('name'), muster[z[0]], jetzt)
            ideen.append({'id': z[0], 'staerke': z[1], 'umgekehrt': z[2:] == ['umgekehrt'], 'nachrichten': n,
                          'neu': (neu[k, z[0]] + neu[None, z[0]])[:MAX_NEUIGKEITEN]})
            if z[1] == 'stark':
                stark[z[0]].append(k)
            zahl['nachrichten'] += len(n)
            zahl['ideenMitNachrichten'] += bool(n)
        for x in ki_je[k][:MAX_KI_IDEEN]:
            ideen.append({'id': x['id'], 'staerke': 'stark', 'umgekehrt': False, 'nachrichten': x['belege'][:MAX_NACHRICHTEN], 'neu': neu[k, x['id']][:MAX_NEUIGKEITEN]})
            stark[x['id']].append(k)
            zahl['neueIdeen'] += 1
        zahl['mitIdeen'] += 1
        zahl['mitBezug'] += 'bezug' in q
        eigene = neu[k, None][:MAX_OHNE_IDEE]   # Meldung zur Firma, zu der keine Idee passt
        zahl['mitNeuigkeit'] += bool(eigene) or any(i['neu'] for i in ideen)
        zahl['mitNachrichten'] += any(i['nachrichten'] for i in ideen)
        titel[k] = {'identity': ident, **({'bezug': q['bezug']} if 'bezug' in q else {}), **({'neu': eigene} if eigene else {}), 'ideen': ideen}
    return {'schema': 1, 'method': METHOD, 'generatedAt': jetzt.isoformat(), 'scoreContribution': 0,
            'reviewed_on': roh['reviewed_on'], 'review_expires': roh['review_expires'], 'kennzeichnung': roh['kennzeichnung'],
            'nachrichten': {'quelle': 'nachrichten_archiv (news_trends_v1)', 'stand': archiv_stand.isoformat() if archiv_stand else None, 'fensterTage': FENSTER_TAGE,
                            'offen': f'Nachrichtenarchiv fehlt oder ist älter als {ARCHIV_MAX_ALTER_STUNDEN} Stunden' if alt else ''},
            'aktualisierung': {'method': KI_METHOD, 'stand': ki.get('generatedAt') if ki else None, 'kennzeichnung': (ki or {}).get('kennzeichnung', ''), 'offen': ki_offen},
            'zahlen': zahl, 'titel': titel,
            'ideen': {**{i: {**{f: t[f] for f in (*TEXTFELDER, 'signale')}, 'stark': stark[i]} for i, t in roh['ideen'].items()},
                      **{x['id']: {**{f: x[f] for f in (*TEXTFELDER, 'signale')}, 'ki': True, 'seit': x['seit'], 'stark': stark[x['id']]} for x in ki_ideen if stark.get(x['id'])}}}


def main(daten=Path('value_radar/daten'), jetzt=None):
    jetzt = jetzt or dt.datetime.now(nt.UTC)
    roh = json.loads(IDEEN.read_text(encoding='utf8'))
    # Erfasst wird erst nach Veröffentlichung: Dateien ab Fensterbeginn enthalten alle Schlagzeilen des Fensters.
    zeilen = nt.archiv_lesen(daten / 'nachrichten_archiv', jetzt - dt.timedelta(days=FENSTER_TAGE))
    staende = [t for t in (nt.zeit(z.get('erfasst')) for z in zeilen) if t]
    d = baue(roh, json.loads((daten / 'cf_universum.json').read_text(encoding='utf8')), zeilen, max(staende, default=None), jetzt,
             nt.lies(daten / 'cf_chancen_risiken_ki.json', None))
    nt.schreibe(daten / 'cf_chancen_risiken.json', d)
    print(json.dumps(d['zahlen']))


if __name__ == '__main__':
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('value_radar/daten'))
