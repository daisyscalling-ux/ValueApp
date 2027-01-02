"""Vorwaertstest Fair Value gegen 12M-Ziel (seit 19.11.2026, Entscheidung des Nutzers).

Gespeichert werden nur Titel, bei denen Fair Value und 12M-Ziel in entgegengesetzte Richtungen zeigen (je mindestens
MIN_ABSTAND vom Kurs). Nach 1, 3, 6 und 12 Monaten wird gemessen, wohin der Kurs gegangen ist: split-bereinigt und
relativ zum Median der Region (Marktbewegung heraus). Steigt der Titel marktbereinigt um mehr als UNENTSCHIEDEN, hatte
das Modell recht, das nach oben zeigte; faellt er um mehr als UNENTSCHIEDEN, das Modell, das nach unten zeigte;
dazwischen unentschieden.

Je Universumsstand entsteht eine Datei daten/forward_test/staende/<stand>.json mit den Eintraegen (gegenlaeufige Titel)
und den Kursen aller Titel (fuer Ergebnis und Marktabgleich). Herkunft: Pfad, sha256 und bei Rekonstruktion der Commit.
Rekonstruierte Staende vor dem Start (aeltere Methoden) tragen kohorte "vorversion" und werden nie mit "aktuell" gemischt.
Kein Kurs, keine Prognose wird geschaetzt: fehlt ein spaeterer Kurs oder passt die Notierung nicht, entfaellt der Eintrag
fuer diesen Zeitraum mit Grund.
"""
import argparse, datetime as dt, hashlib, json, os, re, statistics, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kurszeit
from listing_reference import gleiche_notierung

METHODE = 'fv_vs_target_forward_v2'   # v2 seit 19.11.2026: nur geprueft Schlusskurse (kurszeit.py); v1-Staende = Vorversion
MIN_ABSTAND = 0.05
UNENTSCHIEDEN = 0.02
HORIZONTE = {'1M': 30, '3M': 91, '6M': 182, '12M': 365}
TOLERANZ_TAGE = 10          # spaeterer Stand hoechstens so viele Tage nach dem Zieldatum
START = '2026-11-19'        # Rekonstruktion nur vor diesem Tag; Kohorte "aktuell" nur mit Schema 2 (kohorte_von)
BASIS = Path(__file__).resolve().parents[1]
ORDNER = BASIS / 'daten' / 'forward_test'
STAENDE = ORDNER / 'staende'
REGION = {'US': 'USA', 'United States': 'USA', 'JP': 'Japan', 'HK': 'Hongkong', 'GB': 'Grossbritannien'}
EUROPA = {'DE', 'FR', 'CH', 'SE', 'IT', 'NL', 'ES', 'DK', 'NO', 'PL', 'FI', 'BE', 'GR', 'AT', 'IE', 'PT', 'LU', 'CZ', 'HU'}
SPRUNG = (-0.5, 1.0)        # Kursaenderung ausserhalb dieses Bereichs ohne Splitnachweis: offen (moeglicher Split)
KURS_FELDER = ['price', 'currency', 'isin', 'region', 'kind', 'day']   # kompakte Kursliste je Titel
MIN_REGION = 20             # Marktabgleich nur mit mindestens so vielen Titeln der Region


def region(land):
    if land in REGION:
        return REGION[land]
    return 'Europa ohne GB' if land in EUROPA else 'sonstige'


def zahl(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float('inf') else None


def stand_zeit(stand):
    """'2026-11-19 13:04 UTC' -> datetime (UTC)."""
    m = re.match(r'(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})', str(stand or ''))
    if not m:
        return None
    return dt.datetime.fromisoformat(f'{m.group(1)}T{m.group(2)}:{m.group(3)}:00+00:00')


# Fair-Value-Regeln (seit 29.11.2026): fv_stetig_v1 und methoden_ausreisser_v1 wurden am 29.11.2026 um 14:45 UTC gemergt.
# Die Zeile traegt keine eigene Versionskennung; der Stand des Universums entscheidet (der Scanner rechnet immer mit main).
FV_REGELN = [('2026-11-29T14:46:00+00:00', 'stetig_ausreisser_v1'),
             # Seit 14.12.2026 (fv_regeln_kennung_v1, Entscheidung des Nutzers): Schnitt nach dem letzten Merge des Tages
             # (20:23 UTC). Seit dem 29.11. waren 32 Commits an den Bewertungsdateien in derselben Reihe gelandet, weil diese Liste nicht
             # nachgezogen wurde. Der Name ist zugleich FV_REGELN_VERSION der App (valuation.ts), die der Scanner in jede Zeile schreibt.
             ('2026-12-14T20:24:00+00:00', 'bewertung_14_12_2026'),
             # Seit 15.12.2026: quartal_eps_aus_gewinn_v1 (abgeleitetes Quartals-EPS in der Konsensbasis). Massgeblich ist die
             # Kennung in den Zeilen; die Zeit gilt nur fuer Staende ohne Kennung (bis 15.12. 00:00).
             ('2026-12-15T10:00:00+00:00', 'bewertung_15_12_2026'),
             # Seit 20.12.2026: nachgeholter Schnitt (eigenes Versaeumnis). Seit dem 15.12. waren stichtag_5253_v1 (16.12.),
             # yahoo_abschluss_bestaetigt_v1 (17.12.) und korrektur_schutz_kbv_ausfall_v2 (19.12.) ohne neue Kennung gemergt.
             # Seitdem erzwingt die App (tests/fv-regeln-pruefsumme.test.mjs) bei jeder Aenderung eine Entscheidung.
             ('2026-12-20T12:00:00+00:00', 'bewertung_20_12_2026'),
             # Seit 21.12.2026: roic_quartal_eps_v1 (P41, ROIC fuellt genau ein fehlendes Quartal der Konsensbasis). Massgeblich
             # ist die Kennung in den Zeilen; die Zeit gilt nur fuer Staende ohne Kennung.
             ('2026-12-21T00:00:00+00:00', 'bewertung_21_12_2026'),
             ('2026-12-22T19:00:00+00:00', 'bewertung_22_12_2026'),
             ('2026-12-23T00:00:00+00:00', 'bewertung_23_12_2026'),
             ('2026-12-24T00:00:00+00:00', 'bewertung_24_12_2026'),
             ('2026-12-25T00:00:00+00:00', 'bewertung_25_12_2026'),
             ('2026-12-26T00:00:00+00:00', 'bewertung_26_12_2026'),
             ('2026-12-27T00:00:00+00:00', 'bewertung_27_12_2026'),
             ('2026-12-28T00:00:00+00:00', 'bewertung_28_12_2026'),
             ('2026-12-29T00:00:00+00:00', 'bewertung_29_12_2026'),
             ('2026-12-30T00:00:00+00:00', 'bewertung_30_12_2026'),
             ('2026-12-31T00:00:00+00:00', 'bewertung_31_12_2026'),
             ('2027-01-01T00:00:00+00:00', 'bewertung_01_01_2027'),
             ('2027-01-02T00:00:00+00:00', 'bewertung_02_01_2027'),
             ('2027-01-03T00:00:00+00:00', 'bewertung_03_01_2027'),
             ('2027-01-04T00:00:00+00:00', 'bewertung_04_01_2027'),
             ('2027-01-05T00:00:00+00:00', 'bewertung_05_01_2027'),
             ('2027-01-06T00:00:00+00:00', 'bewertung_06_01_2027'),
             ('2027-01-07T00:00:00+00:00', 'bewertung_07_01_2027'),
             ('2027-01-08T00:00:00+00:00', 'bewertung_08_01_2027'),
             ('2027-01-09T00:00:00+00:00', 'bewertung_09_01_2027'),
             ('2027-01-10T00:00:00+00:00', 'bewertung_10_01_2027'),
             ('2027-01-11T00:00:00+00:00', 'bewertung_11_01_2027'),
             ('2027-01-12T00:00:00+00:00', 'bewertung_12_01_2027'),
             ('2027-01-13T00:00:00+00:00', 'bewertung_13_01_2027'),
             ('2027-01-14T00:00:00+00:00', 'bewertung_14_01_2027'),
             ('2027-01-15T00:00:00+00:00', 'bewertung_15_01_2027'),
             ('2027-01-16T00:00:00+00:00', 'bewertung_16_01_2027'),
             ('2027-01-17T00:00:00+00:00', 'bewertung_17_01_2027'),
             ('2027-01-18T00:00:00+00:00', 'bewertung_18_01_2027'),
             ('2027-01-19T00:00:00+00:00', 'bewertung_19_01_2027'),
             ('2027-01-20T00:00:00+00:00', 'bewertung_20_01_2027'),
             ('2027-01-21T00:00:00+00:00', 'bewertung_21_01_2027'),
             ('2027-01-22T00:00:00+00:00', 'bewertung_22_01_2027'),
             ('2027-01-23T00:00:00+00:00', 'bewertung_23_01_2027'),
             ('2027-01-24T00:00:00+00:00', 'bewertung_24_01_2027'),
             ('2027-01-25T00:00:00+00:00', 'bewertung_25_01_2027'),
             ('2027-01-26T00:00:00+00:00', 'bewertung_26_01_2027'),
             ('2027-01-27T00:00:00+00:00', 'bewertung_27_01_2027'),
             ('2027-01-28T00:00:00+00:00', 'bewertung_28_01_2027'),
             ('2027-01-29T00:00:00+00:00', 'bewertung_29_01_2027'),
             ('2027-01-30T00:00:00+00:00', 'bewertung_30_01_2027'),
             ('2027-01-31T00:00:00+00:00', 'bewertung_31_01_2027'),
             ('2027-02-01T00:00:00+00:00', 'bewertung_01_02_2027'),
             ('2027-02-02T00:00:00+00:00', 'bewertung_02_02_2027'),
             # Eigenkapital aus dem Geschäftsbericht: Münchener Rück, Belimo (P109).
             ('2027-02-03T00:00:00+00:00', 'bewertung_03_02_2027'),
             ('2027-02-04T00:00:00+00:00', 'bewertung_04_02_2027'),
             # Länderaufschlag China für Hongkonger Titel (laenderaufschlag_china_v1, P132).
             ('2027-02-05T00:00:00+00:00', 'bewertung_05_02_2027'),
             # Zeilenkennzahlen und Vergleichsfirmen aus der Bewertung statt aus Yahoo oder dem Vorjahr (zeile_wie_bewertung_v1, P137).
             ('2027-02-06T00:00:00+00:00', 'bewertung_06_02_2027'),
             # Aktienzahl vom Bilanzstichtag bei mehreren Gattungen (alle_gattungen_v3, gesamtzahl_stichtag_v1, P135).
             ('2027-02-07T00:00:00+00:00', 'bewertung_07_02_2027'),
             # Abschluesse der frueheren Notierung nach einem Boersenwechsel (boersenwechsel_v1, P109).
             ('2027-02-08T00:00:00+00:00', 'bewertung_08_02_2027')]
FV_REGELN_VORHER = 'vor_29_11_2026'

# Reihen, in denen nachweislich mehrere Fair-Value-Regelstaende unter einer Kennung liegen (gemischt_kohorten_v1, seit
# 20.12.2026, Entscheidung des Nutzers). Nichts wird verworfen; Index und Ergebnis tragen den Grund, die App zeigt ihn.
GEMISCHTE_KOHORTEN = {
    'aktuell_vor_14_12_2026': '32 Commits an den Bewertungsdateien vom 29.11. bis 14.12. ohne neue Kennung '
                              '(u. a. Zyklusmitte, Korrektur-Schutz, KBV-Ausfall, offenes Split-EPS)',
    'aktuell_vor_20_12_2026': 'Drei Fair-Value-Änderungen vom 16. bis 19.12. ohne neue Kennung: stichtag_5253_v1, '
                              'yahoo_abschluss_bestaetigt_v1, korrektur_schutz_kbv_ausfall_v2',
}


def fv_regeln(stand):
    """Fair-Value-Regelstand fuer einen Universumsstand ('2026-11-29 21:30 UTC')."""
    t = stand_zeit(stand)
    name = FV_REGELN_VORHER
    for ab, regel in FV_REGELN:
        if t is not None and t >= dt.datetime.fromisoformat(ab):
            name = regel
    return name


def regel_von_zeilen(zeilen, stand):
    """Regelstand eines Universumsstands (fv_regeln_kennung_v1): die Kennung aus den Zeilen, wenn alle dieselbe bekannte tragen;
    ohne Kennung (Staende vor dem 15.12.2026) nach der Zeit. Mehrere oder unbekannte Kennungen: 'unbekannt' (eigene Kohorte,
    nie gemischt). Rueckgabe (regel, quelle)."""
    werte = {r.get('fv_regeln') for r in zeilen or [] if isinstance(r, dict) and r.get('fv_regeln') is not None}
    if not werte:
        return fv_regeln(stand), 'zeit'
    namen = {n for _, n in FV_REGELN}
    if len(werte) == 1 and next(iter(werte)) in namen:
        return next(iter(werte)), 'zeile'
    return 'unbekannt', 'zeile'


def regel_des_stands(s):
    """Regelstand einer Stand-Datei: gespeicherte Kennung, sonst nach der Zeit (aeltere Staende)."""
    return s.get('fv_regeln') or fv_regeln(s.get('stand'))


def fingerabdruck(r, stand=None, regel=None):
    """Methodenstand der Zeile (Versionen und Kennzeichnungen der Regeln), damit spaeter nach Methode getrennt wird."""
    vi = r.get('value_inputs') if isinstance(r.get('value_inputs'), dict) else {}
    teile = {
        'fv_regeln': regel or fv_regeln(stand),
        'scanner_method': r.get('scanner_method'),
        'value_inputs': vi.get('method'),
        'peg': vi.get('peg_methode'),   # seit 28.12.2026 (P92): PEG mit Wachstum pro Jahr
        'eps_basis': 'ja' if 'eps_basis' in r else 'nein',
        'terminal_growth': 'ja' if 'terminal_growth' in r else 'nein',
        'risk_free': 'ja' if 'risk_free' in r else 'nein',
        'roic_history': 'ja' if 'roic_history_status' in r else 'nein',
    }
    return teile, hashlib.sha256(json.dumps(teile, sort_keys=True).encode()).hexdigest()[:12]


def kursart(r):
    """Kursart der Zeile neu bestimmen (nicht ungeprueft uebernehmen) -> (kind, tag, grund)."""
    boerse = r.get('exchange') or str(r.get('listing_symbol') or '').split(':')[0]
    a = kurszeit.einordnen(boerse, r.get('price_time'), r.get('price_date'), r.get('price_fetched_at'))
    if r.get('price_kind_method') != kurszeit.METHODE:
        return 'unbekannt', None, 'Kurs ohne Zeitangabe im Export'
    if a['kind'] != r.get('price_kind') or a['date'] != r.get('price_day'):
        return 'unbekannt', None, 'Kursart im Export widerspricht der Nachpruefung'
    return a['kind'], a['date'], a['reason']


def kohorte_von(s):
    """Staende vor v2 (ohne geprueften Schlusskurs) zaehlen immer als Vorversion. Seit 29.11.2026 zusaetzlich nach
    Fair-Value-Regeln getrennt: Stande der Kohorte "aktuell" vor den neuen Regeln heissen "aktuell_vor_29_11_2026" und werden
    nie mit den neuen gemischt (nichts wird verworfen, die alte Reihe laeuft weiter aus)."""
    if s.get('schema') != 2:
        return 'vorversion'
    k = s.get('kohorte')
    if k != 'aktuell':
        return k
    # Seit 14.12.2026: jede abgeloeste Regel heisst nach dem Tag, an dem sie abgeloest wurde (aktuell_vor_TT_MM_JJJJ; die App
    # liest dieses Muster), nur der neueste Regelstand ist "aktuell". Unbekannte Kennung: eigene Kohorte.
    regel = regel_des_stands(s)
    if regel == FV_REGELN_VORHER:
        return 'aktuell_' + FV_REGELN_VORHER
    namen = [n for _, n in FV_REGELN]
    if regel not in namen:
        return 'aktuell_unbekannte_regeln'
    i = namen.index(regel)
    if i == len(namen) - 1:
        return 'aktuell'
    return 'aktuell_vor_' + dt.datetime.fromisoformat(FV_REGELN[i + 1][0]).strftime('%d_%m_%Y')


def gegenlaeufig(r):
    p, fv, z = zahl(r.get('price')), zahl(r.get('fair_value')), zahl(r.get('target_12m'))
    if not (p and p > 0 and fv and fv > 0 and z and z > 0):
        return None
    a, b = fv / p - 1, z / p - 1
    if a * b < 0 and abs(a) >= MIN_ABSTAND and abs(b) >= MIN_ABSTAND:
        return a, b
    return None


def gleichlaeufig(r):
    """Fair Value und 12M-Ziel zeigen in dieselbe Richtung, je mindestens MIN_ABSTAND vom Kurs (seit 30.11.2026, Wunsch des
    Nutzers): misst, ob das Gesamtkonstrukt recht behaelt, wenn beide Modelle uebereinstimmen. -> (a, b, richtung) oder None."""
    p, fv, z = zahl(r.get('price')), zahl(r.get('fair_value')), zahl(r.get('target_12m'))
    if not (p and p > 0 and fv and fv > 0 and z and z > 0):
        return None
    a, b = fv / p - 1, z / p - 1
    if a >= MIN_ABSTAND and b >= MIN_ABSTAND:
        return a, b, 'beide_oben'
    if a <= -MIN_ABSTAND and b <= -MIN_ABSTAND:
        return a, b, 'beide_unten'
    return None


def schnappschuss(doc, quelle, kohorte, commit=None, roh=None):
    """Universumsstand -> Stand-Datei (Eintraege der gegenlaeufigen und, seit 30.11.2026, der gleichlaeufigen Titel,
    Kurse aller Titel)."""
    stand = doc.get('stand')
    if stand_zeit(stand) is None:
        raise ValueError('Universum ohne gueltigen Stand')
    eintraege, gleich, kurse, methoden, ohne_schluss, gleich_ohne = [], [], {}, {}, {}, {}
    regel, regel_quelle = regel_von_zeilen(doc.get('kandidaten'), stand)
    for r in doc.get('kandidaten') or []:
        sym = r.get('listing_symbol')
        p = zahl(r.get('price'))
        if not isinstance(sym, str) or not p or p <= 0:
            continue
        art, tag, grund = kursart(r)
        kurse[sym] = [p, r.get('currency'), r.get('isin'), region(r.get('country')), art, tag]
        gl = gleichlaeufig(r)
        if gl is not None:
            if art != 'schluss':
                k = grund or 'kein Schlusskurs'
                gleich_ohne[k] = gleich_ohne.get(k, 0) + 1
            else:
                teile, fp = fingerabdruck(r, stand, regel)
                methoden[fp] = teile
                gleich.append({
                    'listing_symbol': sym, 'isin': r.get('isin'), 'currency': r.get('currency'), 'region': region(r.get('country')),
                    'name': r.get('name'), 'price': p, 'price_day': tag, 'fair_value': r['fair_value'], 'target_12m': r['target_12m'],
                    'exchange': r.get('exchange'), 'price_time': r.get('price_time'), 'price_date': r.get('price_date'),
                    'price_fetched_at': r.get('price_fetched_at'),
                    'fv_pct': round(gl[0] * 100, 2), 'target_pct': round(gl[1] * 100, 2), 'richtung': gl[2],
                    'fv_reliable': r.get('fv_reliable'), 'kauf_urteil': r.get('kauf_urteil'), 'playbook': r.get('playbook'),
                    'fingerabdruck': fp})
        g = gegenlaeufig(r)
        if g is None:
            continue
        if art != 'schluss':
            k = grund or 'kein Schlusskurs'
            ohne_schluss[k] = ohne_schluss.get(k, 0) + 1
            continue
        teile, fp = fingerabdruck(r, stand, regel)
        methoden[fp] = teile
        eintraege.append({
            'listing_symbol': sym, 'isin': r.get('isin'), 'currency': r.get('currency'), 'region': region(r.get('country')),
            'name': r.get('name'), 'price': p, 'price_day': tag, 'fair_value': r['fair_value'], 'target_12m': r['target_12m'],
            'exchange': r.get('exchange'), 'price_time': r.get('price_time'), 'price_date': r.get('price_date'),
            'price_fetched_at': r.get('price_fetched_at'),
            'fv_pct': round(g[0] * 100, 2), 'target_pct': round(g[1] * 100, 2),
            'oben': 'fair_value' if g[0] > 0 else 'ziel_12m',
            'fv_reliable': r.get('fv_reliable'), 'kauf_urteil': r.get('kauf_urteil'), 'playbook': r.get('playbook'),
            'fingerabdruck': fp})
    return {'schema': 2, 'method': METHODE, 'stand': stand, 'kohorte': kohorte, 'fv_regeln': regel, 'fv_regeln_quelle': regel_quelle,
            'min_abstand': MIN_ABSTAND,
            'kursart_methode': kurszeit.METHODE, 'gegenlaeufig_ohne_schlusskurs': ohne_schluss,
            'quelle': {'pfad': quelle, 'commit': commit, 'sha256': hashlib.sha256(roh).hexdigest() if roh else None},
            'erstellt': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
            'methoden': methoden, 'kurse_felder': KURS_FELDER, 'eintraege': eintraege,
            'gleichlaeufig': gleich, 'gleichlaeufig_ohne_schlusskurs': gleich_ohne, 'kurse': kurse}


def dateiname(stand):
    t = stand_zeit(stand)
    return t.strftime('%Y-%m-%dT%H%M') + '.json'


def speichern(snap, ordner=STAENDE):
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / dateiname(snap['stand'])
    if any(ordner.glob(pfad.name[:10] + 'T*.json')):   # ein Stand je Kalendertag (Horizonte ab 30 Tagen)
        return None
    pfad.write_text(json.dumps(snap, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    return pfad


def splitfaktor(splits, von, bis):
    """Produkt der Splitverhaeltnisse mit Datum in (von, bis]: so viele neue Aktien je alte."""
    f = 1.0
    for s in splits or []:
        try:
            d = dt.date.fromisoformat(str(s.get('date'))[:10])
            r = float(s.get('ratio'))
        except (TypeError, ValueError, AttributeError):
            continue
        if von < d <= bis and r > 0:
            f *= r
    return f


def splits_laden(sym, ordner=None):
    ordner = ordner or BASIS / 'daten' / 'fundamentals'
    try:
        d = json.loads((ordner / (re.sub(r'[^A-Za-z0-9._-]', '_', sym) + '.json')).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return d.get('splits') or [] if d.get('symbol') == sym else []


def rendite(k0, k1, t0, t1, splits, sym=None):
    """Split-bereinigte Kursrendite -> (wert, grund). Wert None bei Identitaetsbruch oder unbelegtem Kurssprung."""
    for k in (k0, k1):
        if 'kind' in k and k['kind'] != 'schluss':
            return None, 'Kein Schlusskurs'
    if k0.get('currency') != k1.get('currency'):
        return None, 'Waehrung verschieden'
    # Geprüfte ISIN-Korrektur derselben Notierung ist kein Identitätsbruch (P56, 23.12.2026).
    if not gleiche_notierung(sym, k0.get('isin'), k1.get('isin')):
        return None, 'ISIN verschieden'
    f = splitfaktor(splits, t0.date(), t1.date())
    r = k1['price'] * f / k0['price'] - 1
    if f == 1.0 and not (SPRUNG[0] <= r <= SPRUNG[1]):
        return None, 'Kurssprung ohne Splitnachweis'
    return r, None


def gleich_werten(s, s1, t0, t1, h, median, cache, splits_von, erg):
    """Gleichlaeufige Eintraege eines Stands fuer einen Zeitraum werten: zeigten beide nach oben und liegt der Titel
    marktbereinigt mehr als UNENTSCHIEDEN vorn, hatte das Gesamtkonstrukt recht; liegt er so weit zurueck, unrecht.
    Fuer beide nach unten umgekehrt. Dazwischen unentschieden. Offene Faelle mit Grund."""
    for e in s.get('gleichlaeufig') or []:
        sym = e['listing_symbol']
        k0, k1 = s['kurse'].get(sym), s1['kurse'].get(sym)
        sp = cache.setdefault(sym, splits_von(sym))
        r, grund = rendite(k0, k1, t0, t1, sp, sym) if k0 and k1 else (None, 'kein spaeterer Kurs')
        m = median.get(e['region'])
        z = erg.setdefault((kohorte_von(s), h), {'n': 0, 'recht': 0, 'falsch': 0, 'unentschieden': 0, 'offen': {}, 'titel': set(),
                                                 'rel': {'beide_oben': [], 'beide_unten': []},
                                                 'richtung': {'beide_oben': [0, 0, 0], 'beide_unten': [0, 0, 0]}, 'methode': {}})
        if r is None or m is None:
            grund = grund or f'Region mit weniger als {MIN_REGION} Titeln'
            z['offen'][grund] = z['offen'].get(grund, 0) + 1
            continue
        rel = (1 + r) / (1 + m) - 1
        z['n'] += 1
        z['titel'].add(sym)
        z['rel'][e['richtung']].append(rel)
        zm = z['methode'].setdefault(e.get('fingerabdruck'), {'recht': 0, 'falsch': 0, 'unentschieden': 0})
        if abs(rel) <= UNENTSCHIEDEN:
            urteil, i = 'unentschieden', 2
        elif (rel > 0) == (e['richtung'] == 'beide_oben'):
            urteil, i = 'recht', 0
        else:
            urteil, i = 'falsch', 1
        z[urteil] += 1
        zm[urteil] += 1
        z['richtung'][e['richtung']][i] += 1


def gleich_ausgeben(erg):
    out = []
    for (koh, h), z in sorted(erg.items(), key=lambda x: (x[0][0] or '', HORIZONTE[x[0][1]])):
        med = {k: round(statistics.median(v) * 100, 2) if v else None for k, v in z['rel'].items()}
        entschieden = z['recht'] + z['falsch']
        out.append({'kohorte': koh, 'gemischt': GEMISCHTE_KOHORTEN.get(koh), 'zeitraum': h, 'n': z['n'], 'titel': len(z['titel']), 'recht': z['recht'], 'falsch': z['falsch'],
                    'unentschieden': z['unentschieden'], 'anteil_recht': round(z['recht'] / entschieden, 3) if entschieden else None,
                    'median_marktbereinigt_pct': med,
                    # Abstand beider Gruppen: positiv heisst, „beide oben“ lief marktbereinigt besser als „beide unten“.
                    'abstand_oben_unten_pp': round(med['beide_oben'] - med['beide_unten'], 2) if None not in med.values() else None,
                    'nach_richtung': {k: {'recht': v[0], 'falsch': v[1], 'unentschieden': v[2]} for k, v in z['richtung'].items()},
                    'nach_methode': z['methode'], 'offen': z['offen']})
    return out


def auswerten(staende, jetzt=None, splits_von=splits_laden):
    """Alle Stand-Dateien -> Ergebnis je Kohorte und Zeitraum."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    staende = sorted(staende, key=lambda s: stand_zeit(s['stand']))
    for s in staende:
        s['kurse'] = {k: dict(zip(KURS_FELDER, v)) if isinstance(v, list) else v for k, v in s['kurse'].items()}
    zeiten = [stand_zeit(s['stand']) for s in staende]
    cache, ergebnis, gruende, methoden, gleich_erg = {}, {}, {}, {}, {}
    for i, s in enumerate(staende):
        t0 = zeiten[i]
        methoden.update(s.get('methoden') or {})
        for h, tage in HORIZONTE.items():
            ziel = t0 + dt.timedelta(days=tage)
            if ziel > jetzt:
                continue
            j = next((k for k in range(i + 1, len(staende)) if zeiten[k] >= ziel), None)
            if j is None or (zeiten[j] - ziel).days > TOLERANZ_TAGE:
                k = f"{kohorte_von(s)} {h}"
                gruende[k] = gruende.get(k, 0) + len(s['eintraege']) + len(s.get('gleichlaeufig') or [])
                continue
            s1, t1 = staende[j], zeiten[j]
            # Marktbewegung: Median der split-bereinigten Renditen aller Titel derselben Region
            markt = {}
            for sym, k0 in s['kurse'].items():
                k1 = s1['kurse'].get(sym)
                if not k1:
                    continue
                sp = cache.setdefault(sym, splits_von(sym))
                r, _ = rendite(k0, k1, t0, t1, sp, sym)
                if r is not None:
                    markt.setdefault(k0.get('region'), []).append(r)
            median = {reg: statistics.median(v) for reg, v in markt.items() if len(v) >= MIN_REGION}
            gleich_werten(s, s1, t0, t1, h, median, cache, splits_von, gleich_erg)
            for e in s['eintraege']:
                sym = e['listing_symbol']
                k1 = s1['kurse'].get(sym)
                sp = cache.setdefault(sym, splits_von(sym))
                r, grund = rendite(s['kurse'][sym], k1, t0, t1, sp, sym) if k1 else (None, 'kein spaeterer Kurs')
                m = median.get(e['region'])
                key = (kohorte_von(s), h)
                z = ergebnis.setdefault(key, {'n': 0, 'fair_value': 0, 'ziel_12m': 0, 'unentschieden': 0, 'offen': {},
                                              'rel': [], 'nach_oben': {'fair_value': [0, 0], 'ziel_12m': [0, 0]}, 'methode': {}, 'titel': set()})
                if r is None or m is None:
                    grund = grund or f'Region mit weniger als {MIN_REGION} Titeln'
                    z['offen'][grund] = z['offen'].get(grund, 0) + 1
                    continue
                rel = (1 + r) / (1 + m) - 1
                z['n'] += 1
                z['titel'].add(sym)
                z['rel'].append(rel)
                zm = z['methode'].setdefault(e.get('fingerabdruck'), {'fair_value': 0, 'ziel_12m': 0, 'unentschieden': 0})
                if abs(rel) <= UNENTSCHIEDEN:
                    z['unentschieden'] += 1
                    zm['unentschieden'] += 1
                    continue
                unten = 'ziel_12m' if e['oben'] == 'fair_value' else 'fair_value'
                sieger = e['oben'] if rel > 0 else unten
                z[sieger] += 1
                zm[sieger] += 1
                z['nach_oben'][e['oben']][0 if rel > 0 else 1] += 1
    out = []
    for (koh, h), z in sorted(ergebnis.items(), key=lambda x: (x[0][0] or '', HORIZONTE[x[0][1]])):
        entschieden = z['fair_value'] + z['ziel_12m']
        out.append({'kohorte': koh, 'gemischt': GEMISCHTE_KOHORTEN.get(koh), 'zeitraum': h, 'n': z['n'], 'titel': len(z['titel']), 'fair_value_recht': z['fair_value'], 'ziel_12m_recht': z['ziel_12m'],
                    'unentschieden': z['unentschieden'],
                    'anteil_fair_value': round(z['fair_value'] / entschieden, 3) if entschieden else None,
                    'median_marktbereinigt_pct': round(statistics.median(z['rel']) * 100, 2) if z['rel'] else None,
                    'nach_oben_zeigte': {k: {'stieg': v[0], 'fiel': v[1]} for k, v in z['nach_oben'].items()},
                    'nach_methode': z['methode'], 'offen': z['offen']})
    return {'schema': 1, 'method': METHODE, 'ausgewertet': jetzt.isoformat(timespec='seconds'),
            'regeln': {'min_abstand': MIN_ABSTAND, 'unentschieden': UNENTSCHIEDEN, 'horizonte_tage': HORIZONTE,
                       'toleranz_tage': TOLERANZ_TAGE, 'markt': f'Median der split-bereinigten Kursrenditen aller Titel der Region (mindestens {MIN_REGION})', 'kurssprung_ohne_split': SPRUNG},
            'staende': len(staende), 'methoden': methoden, 'ergebnisse': out, 'ohne_passenden_spaeteren_stand': gruende,
            'gleichlaeufig_ergebnisse': gleich_ausgeben(gleich_erg)}


def index_schreiben(ordner=ORDNER, splits_von=splits_laden):
    """Uebersicht der Staende und Splits seit dem aeltesten Stand fuer die App (Zwischenstand gegen den heutigen Kurs)."""
    staende = []
    for p in sorted((ordner / 'staende').glob('*.json')):
        roh = p.read_bytes()
        d = json.loads(roh)
        staende.append({'datei': p.name, 'stand': d['stand'], 'kohorte': kohorte_von(d), 'method': d.get('method'), 'eintraege': len(d['eintraege']),
                        'gleichlaeufig': len(d['gleichlaeufig']) if isinstance(d.get('gleichlaeufig'), list) else None,
                        'sha256': hashlib.sha256(roh).hexdigest()})
    ab = stand_zeit(staende[0]['stand']).date() if staende else None
    splits, symbole = {}, set()
    for p in (ordner / 'staende').glob('*.json'):
        symbole.update(json.loads(p.read_text(encoding='utf-8'))['kurse'])
    for sym in sorted(symbole):
        sp = [x for x in splits_von(sym) if ab and str(x.get('date', ''))[:10] > ab.isoformat()]
        if sp:
            splits[sym] = sp
    doc = {'schema': 1, 'method': METHODE, 'erstellt': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
           'regeln': {'min_abstand': MIN_ABSTAND, 'unentschieden': UNENTSCHIEDEN, 'min_region': MIN_REGION,
                      'kurssprung_ohne_split': SPRUNG, 'horizonte_tage': HORIZONTE},
           'staende': staende, 'splits_ab': ab.isoformat() if ab else None, 'splits': splits,
           'gemischte_kohorten': {k: v for k, v in GEMISCHTE_KOHORTEN.items() if any(x['kohorte'] == k for x in staende)}}
    (ordner / 'index.json').write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return doc


def gleichlaeufig_nachtragen(ordner=STAENDE, repo=BASIS.parent):
    """Gleichlaeufige Eintraege fuer Staende von vor dem 30.11.2026 aus der Git-Historie von cf_universum.json nachtragen:
    gleicher Universumsstand (Feld stand), gleiche Auswahlregeln. Bestehende Eintraege bleiben unveraendert; nur fehlende
    Felder kommen hinzu, mit Commit und Pruefsumme (gleichlaeufig_nachgetragen). Ohne passenden Commit bleibt der Stand
    ohne gleichlaeufige Eintraege (gezaehlt). -> {datei: anzahl|grund}"""
    offen = {}
    for p in sorted(ordner.glob('*.json')):
        d = json.loads(p.read_text(encoding='utf-8'))
        if 'gleichlaeufig' not in d:
            offen[d['stand']] = p
    if not offen:
        return {}
    pfad = 'value_radar/daten/cf_universum.json'
    log = subprocess.run(['git', '-C', str(repo), 'log', '--format=%H', 'origin/main', '--', pfad], capture_output=True, text=True).stdout.split()
    bericht = {}
    for h in log:
        if not offen:
            break
        roh = subprocess.run(['git', '-C', str(repo), 'show', f'{h}:{pfad}'], capture_output=True).stdout
        try:
            doc = json.loads(roh)
        except ValueError:
            continue
        p = offen.pop(doc.get('stand'), None)
        if p is None:
            continue
        d = json.loads(p.read_text(encoding='utf-8'))
        snap = schnappschuss(doc, pfad, d.get('kohorte'), commit=h, roh=roh)
        d['gleichlaeufig'] = snap['gleichlaeufig']
        d['gleichlaeufig_ohne_schlusskurs'] = snap['gleichlaeufig_ohne_schlusskurs']
        d['gleichlaeufig_nachgetragen'] = {'commit': h, 'sha256': hashlib.sha256(roh).hexdigest(), 'am': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
        for fp, teile in snap['methoden'].items():
            d.setdefault('methoden', {}).setdefault(fp, teile)
        p.write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
        bericht[p.name] = len(snap['gleichlaeufig'])
    for stand, p in offen.items():
        bericht[p.name] = 'kein Commit mit diesem Universumsstand'
    return bericht


def lade_staende(ordner=STAENDE):
    return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(ordner.glob('*.json'))]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('befehl', choices=['schnappschuss', 'auswerten', 'nachtragen'])
    ap.add_argument('--universum', default=str(BASIS / 'daten' / 'cf_universum.json'))
    a = ap.parse_args(argv)
    if a.befehl == 'nachtragen':
        for k, v in gleichlaeufig_nachtragen().items():
            print(f'[forward] nachgetragen {k}: {v}')
        return
    if a.befehl == 'schnappschuss':
        roh = Path(a.universum).read_bytes()
        doc = json.loads(roh)
        snap = schnappschuss(doc, 'value_radar/daten/cf_universum.json', 'aktuell', roh=roh)
        if not snap['eintraege'] and not snap['gleichlaeufig']:
            print(f"[forward] nicht gespeichert: keine Titel mit geprueftem Schlusskurs {snap['gegenlaeufig_ohne_schlusskurs']}")
            return
        p = speichern(snap)
        if p:
            print(f"[forward] gespeichert: {p.name} ({len(snap['eintraege'])} gegenlaeufig, {len(snap['gleichlaeufig'])} gleichlaeufig, ohne Schlusskurs {snap['gegenlaeufig_ohne_schlusskurs']})")
        else:
            print('[forward] Stand schon vorhanden')
    else:
        index_schreiben()
        erg = auswerten(lade_staende())
        (ORDNER / 'ergebnis.json').write_text(json.dumps(erg, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        for z in erg['ergebnisse']:
            print(f"[forward] {z['kohorte']} {z['zeitraum']}: n={z['n']} FV recht {z['fair_value_recht']}, Ziel recht {z['ziel_12m_recht']}, unentschieden {z['unentschieden']}")
        for z in erg['gleichlaeufig_ergebnisse']:
            print(f"[forward] gleichlaeufig {z['kohorte']} {z['zeitraum']}: n={z['n']} recht {z['recht']}, falsch {z['falsch']}, unentschieden {z['unentschieden']}")
        print(f"[forward] {erg['staende']} Staende, ausgewertet {erg['ausgewertet']}")


if __name__ == '__main__':
    main()
