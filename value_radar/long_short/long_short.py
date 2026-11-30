"""Long/Short nach Gewinnrendite im Sektor (long_short_ep_sector_v1, seit 30.11.2026, Entscheidung des Nutzers).

Grundlage: Rückblick 2008–2025 (rund 9.500 Firmenjahre). Die Gewinnrendite (Gewinn je Aktie ÷ Kurs) sortierte die Aktien
am besten nach der Rendite im Folgejahr: bestes Fünftel +9,9 % gegen schlechtestes +3,8 % Überrendite im Jahr. Momentum
(Vorjahresrendite) und Qualität (Eigenkapitalrendite) sortierten nicht. Auch das schlechteste Fünftel lag über dem Markt:
Die Short-Seite ist deshalb eine relative Gegenposition (Long minus Short nimmt den Markt heraus), kein Leerverkaufssignal.

Auswahl (je Tagesstand, gleiche Regeln in der App: src/lib/long-short.ts):
- Nur Titel mit Notierung, Kurs > 0 und Gewinn je Aktie, ohne Währungskonflikt und mit einer Gewinnrendite zwischen
  −25 % und +25 % (sonst Einmaleffekt oder Datenfehler wahrscheinlich). Für die Auswahl genügt auch ein Kurs aus dem
  laufenden Handel: Werktags um etwa 5 Uhr UTC handelt Tokio noch, sonst fielen alle 225 japanischen Titel an jedem Werktag
  heraus (gemessen 30.11.2026). Die Messung verlangt dagegen geprüfte Schlusskurse (forward_test.rendite).
- Gewinnrendite-Rang je Gruppe aus Sektor und Region (USA, Europa ohne GB, Großbritannien, Japan, sonstige; Entscheidung des
  Nutzers 30.11.2026), nur Gruppen mit mindestens MIN_SEKTOR solchen Titeln. Rang = Mittelrang bei Gleichstand, 0 = niedrigste,
  1 = höchste Gewinnrendite. Ein Rang über alle Länder bevorzugte billige Märkte (Median-KGV USA 27, Japan 18: Japan 17 % des
  Universums, aber 30 % der Long-Seite); die Messung rechnet ohnehin je Region.
- Long-Fünftel: Rang ≥ 0,8 und positive Gewinnrendite. Short-Fünftel: Rang ≤ 0,2 (Verluste zählen als niedrigste).
- Angezeigte Liste: je Seite höchstens LISTE Titel, höchstens JE_SEKTOR je Sektor; Reihenfolge Rang, dann Sektorgröße,
  dann Notierung. Kontext (Fair Value, 12M-Ziel, Urteil, Verlässlichkeit, Bilanz) ändert die Reihenfolge nicht.
Messung: aus den Tagesständen des Signalvergleichs (daten/signal_staende), Starttage erst ab geprüften Schlusskursen
(21.11.2026). Stände vor dem 30.11.2026 kennen den Währungskonflikt noch nicht (2 Titel, TBC Bank und Bank of Georgia). Für jeden Stand t0 und Zeitraum H der Stand
H ± 10 Tage später; Rendite wie im Vorwärtstest (Schlusskurs, Währung, ISIN, Split), Überrendite gegen den Median der Region
(mindestens 20 Titel). Je Gruppe (Liste, Fünftel) mittlere Überrendite Long und Short und der Abstand Long minus Short.
Nur Messung und Anzeige (scoreContribution 0), kein Kauf- oder Verkaufssignal.
"""
import datetime as dt
import gzip
import json
import math
import pathlib
import statistics as st
import sys

BASIS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASIS / 'forward_test'))
sys.path.insert(0, str(BASIS / 'signalvergleich'))
from forward_test import fv_regeln, rendite, splits_laden  # noqa: E402
from signalvergleich import stand_aus_universum, STAENDE  # noqa: E402

METHOD = 'long_short_ep_sector_v1'
ZIEL = BASIS / 'daten' / 'cf_long_short.json'
MIN_SEKTOR = 10
FUENFTEL = 0.2
LISTE = 20
JE_SEKTOR = 3
HORIZONTE = {'1M': 30, '3M': 91, '6M': 182, '12M': 365}
TOLERANZ_TAGE = 10
MIN_REGION = 20
MIN_ZEITRAEUME = 4
# Gewinnrendite über 25 % oder unter −25 % (KGV unter 4): Einmaleffekt (Abspaltung, Lizenzerlös, Neubewertung, Abschreibung)
# oder Datenfehler wahrscheinlich. Gemessen 30.11.2026: 10 Titel mit KGV unter 4 (Holcim, Zealand, Porsche SE, LEG, SoftBank …)
# und 2 mit Verlust über 25 % des Kurses (Stellantis …). Ohne Regel stünden sie oben auf den Listen. Offen statt gewertet.
EP_GRENZE = 0.25
GRUENDE = {'kurs': 'ohne Kurs', 'eps': 'ohne Gewinn je Aktie',
           'waehrung': 'Währungskonflikt: Abschluss- und Kurswährung ohne Umrechnung',
           'einmal': f'Gewinnrendite außerhalb von ±{int(EP_GRENZE * 100)} %: Einmaleffekt oder Datenfehler wahrscheinlich',
           'sektor': f'Gruppe aus Sektor und Region mit weniger als {MIN_SEKTOR} auswertbaren Titeln'}


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def mittelrang(werte, x):
    """Rang von x unter werte als Anteil 0..1, Gleichstände erhalten den Mittelrang."""
    n = len(werte)
    if n < 2:
        return 0.5
    kleiner = sum(1 for w in werte if w < x)
    gleich = sum(1 for w in werte if w == x)
    return (kleiner + (gleich - 1) / 2) / (n - 1)


def auswahl(zeilen):
    """Zeilen (s, sektor, ep, kind, price ...) -> Fünftel, Listen und Ausschlussgründe. Reine Funktion."""
    offen = {k: 0 for k in GRUENDE}
    gut = []
    for z in zeilen:
        if not _zahl(z.get('price')) or z['price'] <= 0:
            offen['kurs'] += 1
        elif not _zahl(z.get('ep')):
            offen['eps'] += 1
        elif z.get('fx_offen'):
            offen['waehrung'] += 1
        elif abs(z['ep']) > EP_GRENZE:
            offen['einmal'] += 1
        else:
            gut.append(z)
    je = {}
    for z in gut:
        je.setdefault((z.get('sektor') or '', z.get('region') or ''), []).append(z)
    bewertet = []
    for (sektor, _), g in je.items():
        if not sektor or len(g) < MIN_SEKTOR:
            offen['sektor'] += len(g)
            continue
        werte = [z['ep'] for z in g]
        for z in g:
            bewertet.append({**z, 'rang': round(mittelrang(werte, z['ep']), 4), 'sektor_n': len(g)})
    # Reihenfolge: Rang, dann Sektorgröße (Spitzenrang unter vielen Titeln ist belastbarer), dann Notierung. Nicht nach der
    # Gewinnrendite selbst: Das würde Titel knapp unter der Einmaleffekt-Grenze nach oben schieben (Vonovia, 30.11.2026).
    long5 = sorted([z for z in bewertet if z['rang'] >= 1 - FUENFTEL and z['ep'] > 0], key=lambda z: (-z['rang'], -z['sektor_n'], z['s']))
    short5 = sorted([z for z in bewertet if z['rang'] <= FUENFTEL], key=lambda z: (z['rang'], -z['sektor_n'], z['s']))

    def kappen(liste):
        n, out = {}, []
        for z in liste:
            if n.get(z['sektor'], 0) >= JE_SEKTOR:
                continue
            n[z['sektor']] = n.get(z['sektor'], 0) + 1
            out.append(z)
            if len(out) >= LISTE:
                break
        return out
    return {'long': kappen(long5), 'short': kappen(short5), 'long_fuenftel': long5, 'short_fuenftel': short5,
            'bewertet': len(bewertet), 'offen': {GRUENDE[k]: v for k, v in offen.items() if v}}


KONTEXT = ('name', 'isin', 'currency', 'country', 'fair_value', 'target_12m', 'kauf_urteil', 'fv_confidence', 'value_trap', 'health', 'lifecycle_phase', 'price_day', 'pe')


def liste_aus_universum(u):
    """Heutige Listen aus cf_universum.json, mit Kontext je Titel (ändert die Reihenfolge nicht)."""
    stand = stand_aus_universum(u)
    roh = {r.get('listing_symbol'): r for r in u.get('kandidaten') or []}
    a = auswahl(stand['zeilen'])
    knapp = lambda z: {'s': z['s'], 'sektor': z['sektor'], 'ep': z['ep'], 'rang': z['rang'], 'sektor_n': z['sektor_n'], 'price': z['price'], 'kind': z.get('kind'), 'region': z.get('region'),
                       **{k: roh.get(z['s'], {}).get(k) for k in KONTEXT}}
    return {'stand': u.get('stand'), 'fv_regeln': fv_regeln(u.get('stand')), 'long': [knapp(z) for z in a['long']], 'short': [knapp(z) for z in a['short']],
            'fuenftel': {'long': len(a['long_fuenftel']), 'short': len(a['short_fuenftel'])}, 'bewertet': a['bewertet'], 'offen': a['offen']}


def _staende(ordner):
    out = []
    for f in sorted(ordner.glob('*.json.gz')):
        d = json.loads(gzip.decompress(f.read_bytes()))
        out.append((dt.datetime.fromisoformat(f.name[:10] + 'T00:00:00+00:00'), d))
    return out


def messen(ordner=STAENDE, splits_von=splits_laden):
    """Long gegen Short je Zeitraum, für die angezeigte Liste und die ganzen Fünftel (marktbereinigt)."""
    staende = _staende(ordner)
    splits, erg = {}, {}
    for name, h in HORIZONTE.items():
        werte = {g: {'long': [], 'short': []} for g in ('liste', 'fuenftel')}
        ohne = {g: 0 for g in ('liste', 'fuenftel')}   # Listentitel ohne gültige Rendite (kein Schlusskurs, Identität, Region)
        starts = []
        for t0, d0 in staende:
            # Stände ohne einen einzigen geprüften Schlusskurs (vor dem 21.11.2026) sind kein Startpunkt der Messung.
            if not any(z.get('kind') == 'schluss' for z in d0['zeilen']):
                continue
            spaeter = [(abs((t1 - t0).days - h), t1, d1) for t1, d1 in staende if abs((t1 - t0).days - h) <= TOLERANZ_TAGE]
            if not spaeter:
                continue
            _, t1, d1 = min(spaeter, key=lambda x: x[0])
            z1 = {z['s']: z for z in d1['zeilen']}
            roh = {}
            for z in d0['zeilen']:
                b = z1.get(z['s'])
                if not b:
                    continue
                if z['s'] not in splits:
                    splits[z['s']] = splits_von(z['s'])
                r, _ = rendite(z, b, t0, t1, splits[z['s']])
                if r is not None:
                    roh[z['s']] = (z.get('region'), r)
            reg = {}
            for g, r in roh.values():
                reg.setdefault(g, []).append(r)
            med = {g: st.median(v) for g, v in reg.items() if len(v) >= MIN_REGION}
            a = auswahl(d0['zeilen'])
            genutzt = False
            for gruppe, lk, sk in (('liste', 'long', 'short'), ('fuenftel', 'long_fuenftel', 'short_fuenftel')):
                for seite, key in (('long', lk), ('short', sk)):
                    for z in a[key]:
                        x = roh.get(z['s'])
                        if x and x[0] in med:
                            werte[gruppe][seite].append(x[1] - med[x[0]])
                            genutzt = True
                        else:
                            ohne[gruppe] += 1
            if genutzt:
                starts.append(t0)
        res = {'starttage': len(starts), 'unabhaengige_zeitraeume': (starts[-1] - starts[0]).days // h + 1 if starts else 0}
        res['vorlaeufig'] = res['unabhaengige_zeitraeume'] < MIN_ZEITRAEUME
        for gruppe, w in werte.items():
            lo, sh = w['long'], w['short']
            res[gruppe] = {'n_long': len(lo), 'n_short': len(sh), 'ohne_rendite': ohne[gruppe],
                           'long_pct': round(st.mean(lo) * 100, 2) if lo else None, 'short_pct': round(st.mean(sh) * 100, 2) if sh else None,
                           'abstand_pp': round((st.mean(lo) - st.mean(sh)) * 100, 2) if lo and sh else None}
        erg[name] = res
    return {'staende': len(staende), 'erster_stand': staende[0][0].date().isoformat() if staende else None, 'horizonte': erg}


def dokument(u, ordner=STAENDE, jetzt=None, splits_von=splits_laden):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    return {'schema': 1, 'method': METHOD, 'erstellt': jetzt.isoformat(timespec='seconds'), 'scoreContribution': 0,
            'regeln': {'ep_grenze': EP_GRENZE, 'min_sektor': MIN_SEKTOR, 'fuenftel': FUENFTEL, 'liste': LISTE, 'je_sektor': JE_SEKTOR, 'horizonte_tage': HORIZONTE,
                       'toleranz_tage': TOLERANZ_TAGE, 'min_region': MIN_REGION, 'min_zeitraeume': MIN_ZEITRAEUME},
            'grundlage': 'Rückblick 2008–2025: Gewinnrendite bestes Fünftel +9,9 % gegen schlechtestes +3,8 % Überrendite im Jahr; Momentum und Qualität ohne Vorteil.',
            'heute': liste_aus_universum(u), 'messung': messen(ordner, splits_von)}


if __name__ == '__main__':
    u = json.loads((BASIS / 'daten' / 'cf_universum.json').read_text(encoding='utf-8'))
    doc = dokument(u)
    try:
        alt = json.loads(ZIEL.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        alt = {}
    if {**alt, 'erstellt': None} == {**doc, 'erstellt': None}:
        sys.exit(print('unverändert'))
    ZIEL.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    h = doc['heute']
    print(f"Long {len(h['long'])}, Short {len(h['short'])}, Fünftel {h['fuenftel']}, bewertet {h['bewertet']}, offen {h['offen']}")
