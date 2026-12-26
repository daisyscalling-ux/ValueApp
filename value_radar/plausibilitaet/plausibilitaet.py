"""Tägliche Plausibilitätsprüfung (P62, seit 24.12.2026): Ausfallwarnung und Liste auffälliger Titel.

Ausfälle (ausfall_v1): Eine Angabe, die Titel in den letzten 7 Tagen hatten, fehlt jetzt oder ist durch einen Ersatzwert
ersetzt. Gemeldet, wenn mindestens 30 Titel und 10 % betroffen sind und auch die Gesamtzahl um so viel fällt. Der Vergleich über 7 Tage statt nur gegen den Vorlauf
fängt auch schleichende Ausfälle und hält eine Meldung offen, bis die Angabe zurück ist.
Auffällige Titel (widerspruch_v1): harte Widersprüche innerhalb eines Titels und vorhandene, aber nicht genutzte Abschlüsse.

Nur Messung: scoreContribution 0, keine Wirkung auf Fair Value, Score oder Urteil. Doku: PLAUSIBILITAET.md.
"""
import datetime as dt, gzip, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aenderungen'))
from aenderungen import _datei, _lies, methoden_fingerabdruck

METHODE = 'plausibilitaet_v1'
AUSFALL_TITEL = 30
AUSFALL_ANTEIL = 0.10
RUECKSCHAU_TAGE = 7          # so lange gilt eine Angabe als „zuletzt vorhanden“
ABLAUF_TAGE = 30             # danach endet eine Meldung als dauerhafter Zustand
ABLAUF_REGEL_TAGE = 7        # Ergebnisgrößen nach einer Regeländerung
NEU_TAGE = 3
UTC = dt.timezone.utc
GRENZEN = {'eps_gewinn': (0.75, 1.33), 'fv_analyst': (1 / 3, 3), 'fv_kurs': (1 / 3, 3), 'ziel_kurs': (0.5, 2), 'prognose_eps': (1 / 3, 3),
           'kgv_kurs': (0.9, 1.1), 'kbv_kurs': (0.9, 1.1), 'marktwert': (0.8, 1.25), 'kurs_band': (0.95, 1.05),
           'ebitda_marge': (-300, 100), 'bruttomarge': (-100, 100), 'roe': (-300, 300), 'ev_ebitda': (0, 100)}
TEXT = {'eps_gewinn': 'Gewinn ÷ Aktienzahl beträgt das {}-Fache des berichteten Gewinns je Aktie',
        'fv_analyst': 'Fair Value beträgt das {}-Fache des Analystenziels', 'fv_kurs': 'Fair Value beträgt das {}-Fache des Kurses',
        'ziel_kurs': 'Analystenziel beträgt das {}-Fache des Kurses', 'prognose_eps': 'Prognose-Gewinn beträgt das {}-Fache des berichteten Gewinns je Aktie',
        'kgv_kurs': 'KGV × Gewinn je Aktie ergibt das {}-Fache des Kurses', 'kbv_kurs': 'KBV × Buchwert je Aktie ergibt das {}-Fache des Kurses',
        'marktwert': 'Kurs × Aktienzahl ergibt das {}-Fache des Marktwerts', 'kurs_band': 'Kurs liegt außerhalb der 52-Wochen-Spanne (Faktor {} zur Grenze)',
        'ebitda_marge': 'EBITDA-Marge {} %', 'bruttomarge': 'Bruttomarge {} %', 'roe': 'Eigenkapitalrendite {} %', 'ev_ebitda': 'EV/EBITDA {}'}


def zahl(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float('inf') else None


def _teil(r, *pfad):
    for k in pfad:
        r = r.get(k) if isinstance(r, dict) else None
    return r


def _da(feld):
    return lambda r, f, k: zahl(r.get(feld)) is not None


def _datei_ok(teil):
    return lambda r, f, k: _teil(f, teil, 'usable') is True


# Schlüssel: (Anzeigename, Klasse, Prüfung). Klasse quelle: Eingang; ergebnis: gerechnete Größe, kann an einer Regeländerung hängen.
ANGABEN = {
    'abschluss': ('Jahresabschluss', 'quelle', lambda r, f, k: r.get('annual_supplement_applied') is True),
    'aktienbasis': ('Nachweis der Aktienbasis (Bericht in fremder Währung)', 'quelle', lambda r, f, k: isinstance(f.get('share_basis'), dict)),
    'quartale': ('Quartalszahlen', 'quelle', _datei_ok('quartal_guv')),
    'konsens': ('Gewinnschätzungen der Analysten', 'quelle', _datei_ok('estimates')),
    'analystenziel': ('Analystenziel', 'quelle', _da('target_mean')),
    'band': ('52-Wochen-Spanne', 'quelle', lambda r, f, k: zahl(r.get('52w_high')) is not None and zahl(r.get('52w_low')) is not None),
    'buchwert': ('Buchwert je Aktie', 'quelle', _da('book_value_ps')),
    'beta': ('Beta', 'quelle', _da('beta')),
    'historie': ('Historisches KGV', 'quelle', _da('hist_pe_median')),
    'risikodaten': ('Bilanzwert aus dem Risikomodul', 'quelle', _da('health')),
    'kurslauf': ('Frische Kurse im Lauf', 'quelle', lambda r, f, k: r.get('export_status') == 'refreshed'),
    'marktvergleich': ('Marktvergleich im Risikoscore', 'quelle', lambda r, f, k: (zahl(_teil(k, 'bloecke', 'Umfeldstress', 'befuellt')) or 0) >= 10),
    'prognose': ('Prognose-Gewinn in der Bewertung', 'ergebnis', _da('eps_forward')),
    'ev_ebitda': ('EV/EBITDA', 'ergebnis', _da('ev_ebitda')),
    'dcf': ('DCF', 'ergebnis', lambda r, f, k: zahl(_teil(r, 'score_diagnostics', 'dcf_inputs', 'wert')) is not None),
    'fair_value': ('Fair Value', 'ergebnis', _da('fair_value')),
    'ziel_12m': ('12M-Ziel', 'ergebnis', _da('target_12m')),
}
ZINS = 'zins_'               # je Währung ein eigener Schlüssel: Ein Zins fällt immer für die ganze Währung aus


def angaben(r, f, k):
    """{schlüssel: vorhanden} je Titel."""
    out = {s: bool(p(r, f, k)) for s, (_, _, p) in ANGABEN.items()}
    rf = r.get('risk_free')
    if isinstance(rf, dict) and isinstance(rf.get('currency'), str):
        out[ZINS + rf['currency']] = rf.get('source') == 'gov_10y'
    return out


def name_klasse(s):
    return (f'Amtlicher Zins {s[len(ZINS):]}', 'quelle') if s.startswith(ZINS) else ANGABEN[s][:2]


def ausfaelle(gesehen, anzahl, offen, jetzt_da, tag, regel_neu):
    """gesehen {schlüssel: {symbol: letzter Tag}} und anzahl {schlüssel: {Tag: höchste Zahl}} werden fortgeschrieben.
    Rückgabe: (gesehen, anzahl, offene Meldungen, {schlüssel: betroffene Titel})."""
    heute = dt.date.fromisoformat(tag)
    alter = lambda d: (heute - dt.date.fromisoformat(d)).days
    meldungen, neu_gesehen, neu_anzahl, betroffen = {}, {}, {}, {}
    schwer = lambda n, ref: n >= AUSFALL_TITEL and n >= AUSFALL_ANTEIL * ref
    for s in sorted({k for a in jetzt_da.values() for k in a} | set(gesehen)):
        if not s.startswith(ZINS) and s not in ANGABEN:
            continue
        alt, vorher = gesehen.get(s, {}), offen.get(s)
        da = {x for x, a in jetzt_da.items() if a.get(s)}
        # Nur Titel, die noch im Universum sind; Titel einer offenen Meldung zählen über die 7 Tage hinaus weiter.
        alt = {x: d for x, d in alt.items() if x in jetzt_da and (alter(d) <= RUECKSCHAU_TAGE or vorher)}
        fehlt = sorted(x for x in alt if x not in da)
        zahlen = {d: n for d, n in anzahl.get(s, {}).items() if alter(d) <= RUECKSCHAU_TAGE}
        basis = vorher['vorher'] if vorher else max([len(da), *zahlen.values()])
        neu_gesehen[s] = {**alt, **{x: tag for x in da}}
        neu_anzahl[s] = {**zahlen, tag: max(zahlen.get(tag, 0), len(da))}
        # Beide Bedingungen: Wechselt nur, welche Titel die Angabe haben, ist nichts ausgefallen (DCF nach dem 19.12.2026).
        if not schwer(len(fehlt), basis) or not schwer(basis - len(da), basis):
            continue
        name, klasse = name_klasse(s)
        seit = vorher['seit'] if vorher else tag
        regel = vorher['regelaenderung'] if vorher else bool(regel_neu)
        if alter(seit) > (ABLAUF_REGEL_TAGE if regel and klasse == 'ergebnis' else ABLAUF_TAGE):
            neu_gesehen[s], neu_anzahl[s] = {x: tag for x in da}, {tag: len(da)}
            continue
        betroffen[s] = set(fehlt)
        meldungen[s] = {'schluessel': s, 'name': name, 'klasse': klasse, 'betroffen': min(len(fehlt), basis), 'vorher': basis, 'jetzt': len(da), 'seit': seit,
                        'regelaenderung': regel, 'beispiele': fehlt[:8]}
    return neu_gesehen, neu_anzahl, meldungen, betroffen


def _waehrung(c):
    return 'GBP' if c in ('GBp', 'GBX') else c


def abschluss_grund(r, f, jetzt):
    """Vorhandener Abschluss ohne Anwendung: belegbarer Grund oder None, wenn es keinen Abschluss gibt."""
    a = f.get('annual')
    if r.get('annual_supplement_applied') is True or not isinstance(a, dict) or not a.get('end'):
        return None
    if _waehrung(a.get('currency')) != _waehrung(r.get('currency')):
        if isinstance(f.get('share_basis'), dict):
            return f"Bericht in {a.get('currency')}; der Nachweis der Aktienbasis liegt vor, die Bewertung nutzte den Abschluss in diesem Lauf aber nicht"
        return f"Bericht in {a.get('currency')}; der Nachweis der Aktienbasis fehlt"
    try:
        if (dt.date.fromisoformat(str(f.get('latest_fiscal_end'))) - dt.date.fromisoformat(a['end'])).days > 35:
            return 'Ein neueres Geschäftsjahr ist abgeschlossen, der Bericht fehlt noch'
    except ValueError:
        pass
    try:
        ab = dt.datetime.fromisoformat(str(f.get('annual_retrieved_at') or f.get('retrieved_at')))
        if jetzt - ab > dt.timedelta(days=7):
            return f'Abschluss zuletzt am {ab.day:02d}.{ab.month:02d}.{ab.year} abgerufen und seither nicht bestätigt'
    except (ValueError, TypeError):
        pass
    return 'Grund nicht erkannt'


def widersprueche(r):
    """[(regel, wert)] außerhalb der Grenzen."""
    p, fv, ziel = zahl(r.get('price')), zahl(r.get('fair_value')), zahl(r.get('target_mean'))
    eps, vor = zahl(r.get('eps_trailing')), zahl(r.get('eps_forward'))
    di, ki = _teil(r, 'score_diagnostics', 'dcf_inputs') or {}, _teil(r, 'score_diagnostics', 'kgv_inputs') or {}
    # Seit 26.12.2026 (P79): Die Zeile nennt das EPS auf 2 Stellen; bei Pfundbeträgen (Informa 0,008 → 0,01) verfälscht das jede
    # Gegenprobe. Es gilt der genauere Wert der Bewertung, wenn er gerundet genau die Zeile ergibt.
    genau = zahl(ki.get('eps'))
    if eps is not None and genau is not None and ki.get('eps_source') == 'reported' and abs(genau - eps) <= 0.00501:
        eps = genau
    aktien, gewinn, mc = zahl(di.get('aktien')), zahl(ki.get('net_income')), zahl(r.get('market_cap'))
    q = lambda a, b: a / b if a is not None and b is not None and a > 0 and b > 0 else None
    mal = lambda a, b: a * b if a is not None and b is not None else None
    werte = {'fv_analyst': q(fv, ziel), 'fv_kurs': q(fv, p), 'ziel_kurs': q(ziel, p), 'prognose_eps': q(vor, eps),
             'kgv_kurs': q(mal(zahl(r.get('pe')), eps), p) if eps and eps > 0 else None,
             'kbv_kurs': q(mal(zahl(r.get('pb')), zahl(r.get('book_value_ps'))), p),
             'ebitda_marge': zahl(r.get('ebitda_margin')), 'bruttomarge': zahl(r.get('gross_margin')), 'roe': zahl(r.get('roe')), 'ev_ebitda': zahl(r.get('ev_ebitda'))}
    if r.get('currency') not in ('GBp', 'GBX'):
        werte['marktwert'] = q(mal(p, aktien), mc)
    # Gleiche Währung und berichtetes EPS nötig, sonst wäre der Vergleich selbst falsch.
    if not r.get('report_fx') and ki.get('eps_source') == 'reported':
        werte['eps_gewinn'] = q(q(gewinn, aktien), eps)
    h, l = zahl(r.get('52w_high')), zahl(r.get('52w_low'))
    if p and h and l:
        werte['kurs_band'] = p / h if p > h else p / l if p < l else 1
    return [(k, round(v, 2)) for k, v in werte.items() if v is not None and not GRENZEN[k][0] <= v <= GRENZEN[k][1]]


def auffaellige(zeilen, dateien, alt, tag, jetzt, erster, im_ausfall=frozenset()):
    """Liste je Titel; „seit“ bleibt erhalten, wenn ein Fall höchstens 7 Tage aussetzt. erster Lauf: seit None (Beginn unbekannt).
    im_ausfall: Titel ohne Abschluss wegen eines gemeldeten Ausfalls; sie stehen dort und nicht noch einmal hier."""
    heute, gemerkt, out = dt.date.fromisoformat(tag), {}, []
    faelle_alt = {k: v for k, v in alt.items() if (heute - dt.date.fromisoformat(v['zuletzt'])).days <= RUECKSCHAU_TAGE}
    for s, r in zeilen.items():
        faelle = [{'regel': k, 'wert': w, 'text': TEXT[k].format(f'{w:.2f}'.rstrip('0').rstrip('.').replace('.', ','))} for k, w in widersprueche(r)]
        g = None if s in im_ausfall else abschluss_grund(r, dateien.get(s) or {}, jetzt)
        if g:
            faelle.append({'regel': 'abschluss_ungenutzt', 'wert': None, 'text': 'Jahresabschluss vorhanden, aber nicht genutzt: ' + g})
        for x in faelle:
            v = faelle_alt.get(s + '|' + x['regel'])
            x['seit'] = v['seit'] if v else None if erster else tag
            gemerkt[s + '|' + x['regel']] = {'seit': x['seit'], 'zuletzt': tag}
        if faelle:
            out.append({'symbol': s, 'name': r.get('name'), 'waehrung': r.get('currency'), 'kurs': zahl(r.get('price')), 'fair_value': zahl(r.get('fair_value')),
                        'urteil': r.get('kauf_urteil'), 'faelle': faelle})
    out.sort(key=lambda e: (max(x['seit'] or '' for x in e['faelle']), len(e['faelle'])), reverse=True)
    return {**faelle_alt, **gemerkt}, out


def risiko_zeilen(daten):
    """Jüngster Tagesstand des Risikoscores (risiko_vorwaerts), {} ohne Datei."""
    p = sorted((daten / 'risiko_vorwaerts').glob('*.json.gz'))
    try:
        z = json.loads(gzip.decompress(p[-1].read_bytes())).get('zeilen') if p else {}
        return z if isinstance(z, dict) else {}
    except (OSError, ValueError):
        return {}


def pruefen(universum, dateien, risiko, stand, fingerabdruck, jetzt):
    tag = jetzt.date().isoformat()
    stand = stand if isinstance(stand, dict) and stand.get('method') == METHODE else {}
    zeilen = {r['listing_symbol']: r for r in universum['kandidaten'] if isinstance(r.get('listing_symbol'), str) and r['listing_symbol']}
    rk = {_teil(z, 'inputIdentity', 'listing_symbol') or s: z for s, z in risiko.items()}
    da = {s: angaben(r, dateien.get(s) or {}, rk.get(s) or {}) for s, r in zeilen.items()}
    regel_neu = bool(stand.get('methode')) and stand['methode'] != fingerabdruck
    gesehen, anzahl, offen, betroffen = ausfaelle(stand.get('gesehen', {}), stand.get('anzahl', {}), stand.get('offen', {}), da, tag, regel_neu)
    faelle, titel = auffaellige(zeilen, dateien, stand.get('faelle', {}), tag, jetzt, not stand, betroffen.get('abschluss', frozenset()))
    behoben = [{'schluessel': s, 'name': m['name'], 'seit': m['seit'], 'behoben': tag} for s, m in stand.get('offen', {}).items() if s not in offen]
    neu = {'schema': 1, 'method': METHODE, 'universumStand': universum.get('stand'), 'methode': fingerabdruck, 'gesehen': gesehen, 'anzahl': anzahl, 'offen': offen, 'faelle': faelle}
    doc = {'schema': 1, 'method': METHODE, 'generatedAt': jetzt.isoformat(), 'universumStand': universum.get('stand'), 'scoreContribution': 0, 'geprueft': len(zeilen),
           'schwellen': {'ausfall_titel': AUSFALL_TITEL, 'ausfall_anteil': AUSFALL_ANTEIL, 'neu_tage': NEU_TAGE}, 'ausfaelle': sorted(offen.values(), key=lambda m: -m['betroffen']),
           'beendet': behoben, 'titel': titel,
           'grenzen': ['Auffällig heißt nicht falsch, und eine leere Liste heißt nicht fehlerfrei.',
                       'Ausfälle unter 30 Titeln werden nicht gemeldet, auch der Zins kleiner Währungen nicht.',
                       'Nur Hinweis: keine Wirkung auf Fair Value, Score oder Urteil.']}
    return neu, doc


def lauf(daten, jetzt=None):
    daten, jetzt = Path(daten), jetzt or dt.datetime.now(UTC)
    universum = _lies(daten / 'cf_universum.json')
    if not universum or not universum.get('kandidaten'):
        print('Universum fehlt; nichts geprüft.')
        return 1
    ordner = daten / 'plausibilitaet'
    stand = _lies(ordner / 'stand.json')
    if isinstance(stand, dict) and stand.get('method') == METHODE and stand.get('universumStand') == universum.get('stand'):
        print('Universum unverändert seit der letzten Prüfung; nichts zu tun.')
        return 0
    dateien = {}
    for r in universum['kandidaten']:
        s = r.get('listing_symbol')
        d = _lies(daten / 'fundamentals' / _datei(s)) if isinstance(s, str) and s else None
        if isinstance(d, dict) and d.get('symbol') == s:
            dateien[s] = d
    fp = methoden_fingerabdruck(_lies(daten.parent / 'risk_precompute' / 'app-copies.json'))
    neu, doc = pruefen(universum, dateien, risiko_zeilen(daten), stand, fp, jetzt)
    ordner.mkdir(parents=True, exist_ok=True)
    schreib = lambda p, d: p.write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    schreib(daten / 'cf_plausibilitaet.json', doc)
    schreib(ordner / 'stand.json', neu)
    for m in doc['ausfaelle']:
        print(f"::warning::Ausfall {m['name']}: {m['betroffen']} von {m['vorher']} Titeln, seit {m['seit']}")
    print(json.dumps({'ausfaelle': len(doc['ausfaelle']), 'titel': len(doc['titel']), 'erster_lauf': not stand}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(lauf(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('value_radar/daten')))
