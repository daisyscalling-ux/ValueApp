"""Vorausschauender Signalvergleich (signal_comparison_v1, seit 29.11.2026, Entscheidung des Nutzers „erst messen, dann
entscheiden“). Welche Kennzahl ordnet die Aktien am besten nach ihrer späteren Rendite: Abstand Fair Value zu Kurs,
Gewinnrendite-Rang innerhalb der Branche, Composite, Quantum oder Abstand des Analystenziels (seit 13.12.2026, absolut und
relativ zum Sektor)?

1. Tagesstand (`stand`): je Kalendertag eine kompakte Datei daten/signal_staende/JJJJ-MM-TT.json.gz aus cf_universum.json
   (Notierung, ISIN, Währung, Region, Sektor, Kurs mit nachgeprüfter Kursart, Fair Value, Gewinn je Aktie, Composite, Quantum, Urteil,
   Verlässlichkeit). Ein Stand je Tag; bestehende Tage werden nie überschrieben.
2. Auswertung (`auswerten`): Für jeden Stand t0 und Horizont H (30, 91, 182, 365 Tage) der spätere Stand mit Abstand
   H ± 10 Tage. Rendite split-bereinigt wie im Vorwärtstest (forward_test.rendite: gleiche Währung und ISIN, Schlusskurs,
   Kurssprung ohne Splitnachweis offen). Überrendite = Rendite minus Median der Region
   (Regionen wie im Vorwärtstest, mindestens 20 Titel).
   Kennzahl je Signal: Rangkorrelation (Spearman) und Überrendite des besten minus schlechtesten Fünftels.
   Ergebnis: daten/cf_signalvergleich.json. Unter MIN_PAARE je Horizont steht „zu wenige Daten“.
Signale: fv_abstand = Fair Value ÷ Kurs − 1; ep_rang = Perzentil der Gewinnrendite (Gewinn je Aktie ÷ Kurs) innerhalb des
Sektors am Stichtag (mindestens 10 Titel, sonst offen; Verluste zählen als niedrigste Gewinnrendite); composite und
quantum (nur 0–100). Nur Messung (scoreContribution 0).
Grenzen: Die Stände beginnen am 13.10.2026 (Nachtrag aus der Git-Historie, nachgeprüfte Kursart erst ab
21.11.2026), aussagekräftig erst nach mehreren Monaten;
überlappende Zeiträume, kein Signifikanztest.
"""
import datetime as dt
import gzip
import json
import math
import pathlib
import statistics as st
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'forward_test'))
from forward_test import FV_REGELN, FV_REGELN_VORHER, kursart, regel_des_stands, regel_von_zeilen, region, rendite, splits_laden  # noqa: E402

METHOD = 'signal_comparison_v1'
BASIS = pathlib.Path(__file__).resolve().parents[1]
STAENDE = BASIS / 'daten' / 'signal_staende'
ZIEL = BASIS / 'daten' / 'cf_signalvergleich.json'
HORIZONTE = {'1M': 30, '3M': 91, '6M': 182, '12M': 365}
TOLERANZ_TAGE = 10
MIN_REGION = 20
MIN_SEKTOR = 10
MIN_PAARE = 200
MIN_ZEITRAEUME = 4          # darunter gilt ein Ergebnis als vorläufig (ein einziger Marktzeitraum kann alles erklären)
# Fair-Value-Regelstände (fv_regelstand_getrennt_v1, seit 17.12.2026, P34, Entscheidung des Nutzers „je Regelstand“):
# fv_abstand fasst alle Stände zusammen und ist als gemischt gekennzeichnet. fv_abstand_aktuelle_regeln zählt nur Startstände
# mit dem neuesten Regelstand (letzter Eintrag in forward_test.FV_REGELN). fv_abstand_je_regelstand wertet jeden Regelstand
# des Startstands getrennt aus, mit eigener Paarzahl und derselben Mindestgrenze MIN_PAARE. Maßgeblich ist die gespeicherte
# Kennung des Stands, sonst die Uhrzeit (forward_test.regel_des_stands); eine unbekannte Kennung bildet eine eigene Gruppe.
# Bis 17.12.2026 hieß das Signal fv_abstand_neue_regeln und fasste alle Stände seit 29.11. zusammen, auch den Mischstand.
FV_SIGNAL_METHODE = 'fv_regelstand_getrennt_v1'
# Regelstände ohne einheitliche Regel. stetig_ausreisser_v1: 32 Fair-Value-Änderungen ohne neue Kennung (fv_regeln_kennung_v1);
# an einzelnen Tagen sprangen 26–36 % der Titel um mehr als 10 Prozentpunkte (02.12., 04.12., 14.12.; sonst 1–2 %).
# bewertung_15_12_2026 (seit 20.12.2026 bekannt): drei Fair-Value-Änderungen vom 16. bis 19.12. ohne neue Kennung.
MISCHSTAENDE = {'stetig_ausreisser_v1': 'Mischstand 30.11.–14.12.2026: 32 Fair-Value-Änderungen ohne neue Kennung',
                'bewertung_15_12_2026': 'Mischstand 15.12.–20.12.2026: 3 Fair-Value-Änderungen ohne neue Kennung (stichtag_5253_v1, yahoo_abschluss_bestaetigt_v1, korrektur_schutz_kbv_ausfall_v2)'}
UNBEKANNT = 'unbekannte_regeln'
# analyst_abstand (seit 13.12.2026, Entscheidung des Nutzers „erst messen“ statt höherer Gewichtung bei unsicherem Fair Value):
# Analystenziel ÷ Kurs − 1, nur im Band ANALYST_BAND (wie kursziel12m in valuation.ts: 0,3- bis 3,5-facher Kurs; außerhalb
# meist Währungs- oder Aktienbasisfehler). Ältere Stände ohne Feld zählen nicht (offen), keine Nachberechnung.
ANALYST_BAND = (0.3, 3.5)
# analyst_abstand_relativ (seit 13.12.2026, Entscheidung des Nutzers „Stufe 4“ nach der Recherche zu Sell-Side-Zielen):
# ln(Ziel ÷ Kurs) minus Median von ln(Ziel ÷ Kurs) im eigenen Sektor am selben Stichtag (mindestens MIN_SEKTOR Titel mit Wert,
# sonst offen). Grund: Analystenziele sind im Mittel 24–28 % zu optimistisch, und der Optimismus ist je Branche verschieden;
# informativ ist laut Da/Schaumburg (2011) der Abstand innerhalb der Branche, kaum das absolute Niveau. Berechnet bei der
# Auswertung aus dem gespeicherten analyst_abstand und Sektor, nie gespeichert (kein zweiter Wert für denselben Tag).
# Eine eigene „Optimismusbereinigung“ (Ziel ÷ Kurs ÷ Branchenmedian) hätte dieselbe Rangfolge innerhalb des Sektors und
# wird deshalb nicht getrennt gemessen.
SIGNALE = ('fv_abstand', 'fv_abstand_aktuelle_regeln', 'ep_rang', 'composite', 'quantum', 'analyst_abstand', 'analyst_abstand_relativ')


def analyst_relativ(zeilen):
    """Setzt analyst_abstand_relativ je Zeile (dict je Symbol oder Liste); Sektoren unter MIN_SEKTOR Werten bleiben offen."""
    liste = list(zeilen.values()) if isinstance(zeilen, dict) else list(zeilen)
    je = {}
    for z in liste:
        a = z.get('analyst_abstand')
        if _zahl(a) and a > -1 and z.get('sektor'):
            je.setdefault(z['sektor'], []).append(z)
    for z in liste:
        z['analyst_abstand_relativ'] = None
    for gruppe in je.values():
        if len(gruppe) < MIN_SEKTOR:
            continue
        logs = [math.log1p(z['analyst_abstand']) for z in gruppe]
        med = st.median(logs)
        for z, l in zip(gruppe, logs):
            z['analyst_abstand_relativ'] = round(l - med, 4)
    return zeilen


def analyst_abstand(ziel, kurs):
    if not _zahl(ziel) or not _zahl(kurs) or ziel <= 0 or kurs <= 0:
        return None
    q = ziel / kurs
    return round(q - 1, 4) if ANALYST_BAND[0] <= q <= ANALYST_BAND[1] else None


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


VT_METHODE = 'value_trap_signale_v1'
VT_MIN_GRUPPE = 10


def vt_felder(v):
    if not isinstance(v, dict) or v.get('method') != VT_METHODE or v.get('scoreContribution') != 0 or not isinstance(v.get('anzahl'), int):
        return {'vt_verdacht': None, 'vt_billig': None, 'vt_n': None}
    return {'vt_verdacht': v.get('verdacht') if v.get('verdacht') in (True, False) else None,
            'vt_billig': v.get('billig') if v.get('billig') in (True, False) else None, 'vt_n': v['anzahl']}


def _value_trap_messung(paare):
    """Überrendite gegen den Median der Region: billige Titel mit Verdacht gegen billige Titel ohne Verdacht (seit 03.12.2026)."""
    mit = [ex for a, ex in paare if a.get('vt_billig') is True and a.get('vt_verdacht') is True]
    ohne = [ex for a, ex in paare if a.get('vt_billig') is True and a.get('vt_verdacht') is False]
    if len(mit) < VT_MIN_GRUPPE or len(ohne) < VT_MIN_GRUPPE:
        return {'mit_verdacht': len(mit), 'ohne_verdacht': len(ohne), 'grund': f'zu wenige Werte (je Gruppe mindestens {VT_MIN_GRUPPE})'}
    a, b = st.mean(mit), st.mean(ohne)
    return {'mit_verdacht': len(mit), 'ohne_verdacht': len(ohne), 'mittel_mit': round(a, 4), 'mittel_ohne': round(b, 4), 'abstand': round(a - b, 4)}


def stand_aus_universum(u):
    """Kompakter Tagesstand aus cf_universum.json; ep_rang je Sektor berechnet."""
    zeilen = []
    for r in u.get('kandidaten') or []:
        p = r.get('price')
        if not isinstance(r.get('listing_symbol'), str) or not _zahl(p) or p <= 0:
            continue
        art, tag, _ = kursart(r)   # Kursart neu prüfen, nicht ungeprüft übernehmen
        fv, eps, c, q = r.get('fair_value'), r.get('eps_trailing'), r.get('composite'), r.get('quantum')
        zeilen.append({'s': r['listing_symbol'], 'isin': r.get('isin'), 'currency': r.get('currency'), 'region': region(r.get('country')),
                       'sektor': r.get('sector'), 'price': p, 'kind': art, 'day': tag,
                       'fv_abstand': round(fv / p - 1, 4) if _zahl(fv) and fv > 0 else None,
                       'ep': round(eps / p, 6) if _zahl(eps) else None,
                       'composite': c if _zahl(c) and 0 <= c <= 100 else None, 'quantum': q if _zahl(q) and 0 <= q <= 100 else None,
                       'urteil': r.get('kauf_urteil'), 'konf': r.get('fv_confidence'),
                       'analyst_abstand': analyst_abstand(r.get('target_mean'), p),
                       # Seit 30.11.2026 (Long/Short): Abschluss- und Kurswährung ohne Umrechnung, die Gewinnrendite ist dann nicht vergleichbar.
                       'fx_offen': 'Umrechnung offen' in str(r.get('report_fx_status') or ''),
                       # Seit 03.12.2026 (Value-Trap-Prüfung, value_trap_signale_v1): Verdacht und Anzahl der Warnsignale je Stand,
                       # nur aus einer gültigen Zeile; Messung in _value_trap_messung.
                       **vt_felder(r.get('value_trap_pruefung'))})
    je = {}
    for z in zeilen:
        if z['ep'] is not None and z['sektor']:
            je.setdefault(z['sektor'], []).append(z)
    for gruppe in je.values():
        if len(gruppe) < MIN_SEKTOR:
            continue
        gruppe.sort(key=lambda z: z['ep'])
        for i, z in enumerate(gruppe):
            z['ep_rang'] = round(i / (len(gruppe) - 1), 4)
    for z in zeilen:
        z.setdefault('ep_rang', None)
    # Seit 17.12.2026 (P34): Kennung aus den Zeilen wie im Vorwärtstest (fv_regeln_kennung_v1), ohne Kennung nach der Zeit.
    regel, quelle = regel_von_zeilen(u.get('kandidaten'), u.get('stand'))
    return {'schema': 1, 'method': METHOD, 'stand': u.get('stand'), 'fv_regeln': regel, 'fv_regeln_quelle': quelle, 'zeilen': zeilen}


def stand_schreiben(u, ordner=STAENDE):
    """Schreibt den Stand des Universums für seinen Kalendertag, falls noch keiner existiert. Rückgabe: Pfad oder None."""
    tag = str(u.get('stand') or '')[:10]
    try:
        dt.date.fromisoformat(tag)
    except ValueError:
        raise ValueError('Universum ohne gültigen Stand')
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / f'{tag}.json.gz'
    stand = stand_aus_universum(u)
    if pfad.exists() or not stand['zeilen']:
        return None
    # mtime=0: gleicher Inhalt ergibt dieselben Bytes (kein Scheinunterschied in Git)
    pfad.write_bytes(gzip.compress(json.dumps(stand, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), mtime=0))
    return pfad


def _rang(xs):
    o = sorted(range(len(xs)), key=lambda i: xs[i]); r = [0.0] * len(xs)
    for k, i in enumerate(o):
        r[i] = k
    return r


def spearman(a, b):
    ra, rb = _rang(a), _rang(b); n = len(a); ma, mb = sum(ra) / n, sum(rb) / n
    nenner = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / nenner if nenner else None


def regelstand(d):
    """Regelstand eines Tagesstands: gespeicherte Kennung, sonst Uhrzeit; unbekannte Kennung -> eigene Gruppe."""
    regel = regel_des_stands(d)
    return regel if regel == FV_REGELN_VORHER or regel in {n for _, n in FV_REGELN} else UNBEKANNT


def _kennzahl(xs):
    xs = sorted(xs, key=lambda x: x[0]); n = len(xs)
    return {'n': n, 'rangkorrelation': round(spearman([a for a, _ in xs], [b for _, b in xs]), 4),
            'oberes_fuenftel': round(st.mean([b for _, b in xs[-n // 5:]]), 4), 'unteres_fuenftel': round(st.mean([b for _, b in xs[:n // 5]]), 4)}


def _je_regelstand(paare):
    """fv_abstand je Regelstand des Startstands, jeder mit eigener Paarzahl (fv_regelstand_getrennt_v1)."""
    gruppen = {}
    for a, ex in paare:
        if a.get('fv_abstand') is not None:
            gruppen.setdefault(a.get('regel') or UNBEKANNT, []).append((a['fv_abstand'], ex))
    aus = {}
    for regel, xs in sorted(gruppen.items()):
        e = _kennzahl(xs) if len(xs) >= MIN_PAARE else {'n': len(xs), 'grund': f'zu wenige Werte (unter {MIN_PAARE})'}
        if regel in MISCHSTAENDE:
            e['mischstand'] = MISCHSTAENDE[regel]
        e['aktuell'] = regel == FV_REGELN[-1][1]
        aus[regel] = e
    return {'methode': FV_SIGNAL_METHODE, 'gruppen': aus}


def _staende(ordner):
    staende = []
    for f in sorted(ordner.glob('*.json.gz')):
        d = json.loads(gzip.decompress(f.read_bytes()))
        if d.get('method') == METHOD:
            regel = regelstand(d)
            aktuell = regel == FV_REGELN[-1][1]
            staende.append((dt.datetime.fromisoformat(f.name[:10] + 'T00:00:00+00:00'),
                            analyst_relativ({z['s']: {**z, 'regel': regel, 'fv_abstand_aktuelle_regeln': z.get('fv_abstand') if aktuell else None}
                                             for z in d['zeilen']})))
    return staende


def _horizonte(staende, splits_von, splits, kursart_pruefen=True):
    ergebnis = {}
    for name, h in HORIZONTE.items():
        paare, starts = [], []
        for t0, z0 in staende:
            spaeter = [(abs((t1 - t0).days - h), t1, z1) for t1, z1 in staende if abs((t1 - t0).days - h) <= TOLERANZ_TAGE]
            if not spaeter:
                continue
            _, t1, z1 = min(spaeter, key=lambda x: x[0])
            roh = []
            for s, a in z0.items():
                b = z1.get(s)
                if not b:
                    continue
                if s not in splits:
                    splits[s] = splits_von(s)
                if not kursart_pruefen:
                    a, b = {**a, 'kind': 'schluss'}, {**b, 'kind': 'schluss'}
                r, _ = rendite(a, b, t0, t1, splits[s], s)
                if r is not None:
                    roh.append((a, r))
            regionen = {}
            for a, r in roh:
                regionen.setdefault(a.get('region'), []).append(r)
            med = {k: st.median(v) for k, v in regionen.items() if len(v) >= MIN_REGION}
            if any(a.get('region') in med for a, _ in roh):
                starts.append(t0)
            paare += [(a, r - med[a.get('region')]) for a, r in roh if a.get('region') in med]
        # Tägliche Starts überlappen: unabhängig sind nur Zeiträume, die sich nicht überschneiden.
        res = {'paare': len(paare), 'starttage': len(starts),
               'unabhaengige_zeitraeume': (starts[-1] - starts[0]).days // h + 1 if starts else 0}
        res['vorlaeufig'] = res['unabhaengige_zeitraeume'] < MIN_ZEITRAEUME
        res['value_trap'] = _value_trap_messung(paare)
        res['fv_abstand_je_regelstand'] = _je_regelstand(paare)
        if len(paare) < MIN_PAARE:
            res['grund'] = f'zu wenige Daten (unter {MIN_PAARE} Titelpaare)'
        else:
            for sig in SIGNALE:
                xs = [(a[sig], ex) for a, ex in paare if a.get(sig) is not None]
                if len(xs) < MIN_PAARE:
                    res[sig] = {'n': len(xs), 'grund': 'zu wenige Werte'}
                    continue
                res[sig] = _kennzahl(xs)
            if 'n' in res.get('fv_abstand', {}):
                res['fv_abstand']['gemischt'] = 'alle Fair-Value-Regelstände zusammen; getrennt siehe fv_abstand_je_regelstand'
        ergebnis[name] = res
    return ergebnis


def auswerten(ordner=STAENDE, jetzt=None, splits_von=splits_laden):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    staende, splits = _staende(ordner), {}
    return {'schema': 1, 'method': METHOD, 'ausgewertet': jetzt.isoformat(), 'staende': len(staende),
            'erster_stand': staende[0][0].date().isoformat() if staende else None, 'scoreContribution': 0,
            'regeln': {'horizonte_tage': HORIZONTE, 'toleranz_tage': TOLERANZ_TAGE, 'min_region': MIN_REGION, 'min_sektor': MIN_SEKTOR, 'min_paare': MIN_PAARE, 'min_zeitraeume': MIN_ZEITRAEUME,
                       'fv_signal': FV_SIGNAL_METHODE, 'aktueller_regelstand': FV_REGELN[-1][1]},
            'grenzen': ['Überlappende Zeiträume und gleiche Titel in mehreren Paaren: kein Signifikanztest.', 'Titel, die später nicht mehr im Universum stehen, fallen heraus (mögliche Überlebensverzerrung).'],
            'horizonte': _horizonte(staende, splits_von, splits),
            # Nur zur Orientierung: Stände vor dem 21.11.2026 ohne nachgeprüfte Kursart (Kurs kann ein Tageskurs sein).
            'horizonte_kursart_ungeprueft': _horizonte(staende, splits_von, splits, kursart_pruefen=False), 'kursart_ungeprueft': True}


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'stand':
        print(stand_schreiben(json.loads((BASIS / 'daten' / 'cf_universum.json').read_text(encoding='utf-8'))))
    else:
        doc = auswerten()
        try:
            alt = json.loads(ZIEL.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            alt = {}
        if {**alt, 'ausgewertet': None} == {**doc, 'ausgewertet': None}:
            sys.exit(print('unverändert'))   # nur bei neuem Inhalt schreiben (kein täglicher Leer-Commit)
        ZIEL.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print({k: v.get('paare') for k, v in doc['horizonte'].items()})
