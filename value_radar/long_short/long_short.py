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
- Gewinnrendite-Rang je Gruppe aus Sektor und Region (USA, Europa ohne GB, Großbritannien, Japan, Hongkong, sonstige; Entscheidung des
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
from forward_test import rendite, splits_laden  # noqa: E402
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
# Umsetzbarkeit (seit 30.11.2026, Entscheidung des Nutzers: Ampel und Paare, nur Hinweis). Ändert weder Auswahl noch
# Reihenfolge; die Messung trennt später nach Ampelfarbe. Gleiche Konstanten in der App (src/lib/long-short.ts).
TERMIN_TAGE = 14            # Zahlen in höchstens so vielen Tagen: gelb (Kurssprung in beide Richtungen)
TREND_GELB, TREND_ROT = 0.15, 0.30   # Abstand zum 200-Tage-Schnitt gegen die Richtung (Long darunter, Short darüber)
VOL_GELB, VOL_ROT = 0.50, 0.80       # Schwankung pro Jahr
BOERSENWERT_MIN_EUR = 2e9   # darunter gelb: schwerer handelbar, weniger Derivate
RISIKO_MAX_ALTER_STUNDEN = 36
VOL_REFERENZ = 0.30         # Positionsgröße = 0,30 ÷ Schwankung (gleiches Risiko je Position), begrenzt auf 0,25 bis 2
GROESSE_MIN, GROESSE_MAX = 0.25, 2.0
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


def umsetzbarkeit(seite, row, risiko, termin, fx, jetzt):
    """Ampel für die Umsetzbarkeit als Trade (nur Hinweis). risiko: Eintrag aus cf_risk.json (statistics.vol,
    sma200Abstand, retrievedAt); termin: nächster Bekanntgabetag (ISO) oder None; fx: {Währung: Einheiten je EUR}.
    -> {ampel, gruende, eingaben}. Die Eingaben gehen mit in die Datei, damit die App die Ampel selbst nachrechnet."""
    st_ = (risiko or {}).get('statistics') or {}
    vol, abst = st_.get('vol'), st_.get('sma200Abstand')
    abruf = (risiko or {}).get('retrievedAt')
    mc, cur = row.get('market_cap'), row.get('currency')
    rate = fx.get(cur) if cur != 'EUR' else 1.0
    eing = {'vol': round(vol, 4) if _zahl(vol) else None, 'sma200_abstand': round(abst, 4) if _zahl(abst) else None,
            'risiko_abruf': abruf, 'termin': termin, 'boersenwert_eur': round(mc / rate) if _zahl(mc) and _zahl(rate) and rate > 0 else None}
    gruende, farbe = [], 'gruen'
    STUFEN = {'gruen': 0, 'gelb': 1, 'rot': 2}

    def stufe(neu, text):
        nonlocal farbe
        gruende.append(text)
        if STUFEN[neu] > STUFEN[farbe]:
            farbe = neu
    try:
        alt = (jetzt - dt.datetime.fromisoformat(str(abruf).replace('Z', '+00:00'))).total_seconds() / 3600
    except (TypeError, ValueError):
        alt = None
    if eing['vol'] is None or eing['sma200_abstand'] is None or alt is None or alt < 0 or alt > RISIKO_MAX_ALTER_STUNDEN:
        return {'ampel': 'offen', 'gruende': ['Kursstatistik fehlt oder ist älter als 36 Stunden'], 'eingaben': eing}
    gegen = -abst if seite == 'long' else abst
    if gegen > TREND_ROT:
        stufe('rot', f"{'unter' if seite == 'long' else 'über'} dem 200-Tage-Schnitt um mehr als {int(TREND_ROT * 100)} %")
    elif gegen > TREND_GELB:
        stufe('gelb', 'fallendes Messer: mehr als 15 % unter dem 200-Tage-Schnitt' if seite == 'long' else 'starker Aufwärtstrend: mehr als 15 % über dem 200-Tage-Schnitt')
    if vol > VOL_ROT:
        stufe('rot', f'Schwankung über {int(VOL_ROT * 100)} % pro Jahr')
    elif vol > VOL_GELB:
        stufe('gelb', f'Schwankung über {int(VOL_GELB * 100)} % pro Jahr')
    if termin:
        try:
            tage = (dt.date.fromisoformat(termin[:10]) - jetzt.date()).days
        except ValueError:
            tage = None
        if tage is not None and 0 <= tage <= TERMIN_TAGE:
            stufe('gelb', f'Zahlen in {tage} Tagen')
    if eing['boersenwert_eur'] is not None and eing['boersenwert_eur'] < BOERSENWERT_MIN_EUR:
        stufe('gelb', 'Börsenwert unter 2 Mrd EUR')
    return {'ampel': farbe, 'gruende': gruende, 'eingaben': eing,
            'groesse': round(min(GROESSE_MAX, max(GROESSE_MIN, VOL_REFERENZ / vol)), 2) if vol > 0 else None}


def paare(longs, short_fuenftel, ampeln):
    """Paarvorschläge: je Long-Titel der Liste der Short-Titel derselben Gruppe (Sektor und Region) mit dem niedrigsten
    Rang, dessen Ampel weder rot noch offen ist. Hebt Sektor- und Marktrisiko weitgehend auf. Ein Short-Titel höchstens einmal."""
    out, benutzt = [], set()
    for lz in longs:
        if ampeln.get(lz['s'], {}).get('ampel') == 'rot':
            continue
        for sz in short_fuenftel:
            if sz['sektor'] == lz['sektor'] and sz.get('region') == lz.get('region') and sz['s'] not in benutzt and ampeln.get(sz['s'], {}).get('ampel') not in ('rot', 'offen', None):
                benutzt.add(sz['s'])
                out.append({'long': lz['s'], 'short': sz['s'], 'sektor': lz['sektor'], 'region': lz.get('region')})
                break
    return out


def termine_laden(symbole, ordner=None):
    """Nächster Bekanntgabetag aus der Ergänzungsdatei (marktreaktion, gleiche Notierung)."""
    import re
    ordner = ordner or BASIS / 'daten' / 'fundamentals'
    out = {}
    for s in symbole:
        try:
            d = json.loads((ordner / (re.sub(r'[^A-Za-z0-9._-]', '_', s) + '.json')).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        m = d.get('marktreaktion') or {}
        if d.get('symbol') == s and m.get('method') == 'earnings_reaction_2d_local_index_v1' and m.get('naechster_termin'):
            out[s] = str(m['naechster_termin'])[:10]
    return out


def fx_laden(pfad=None):
    try:
        d = json.loads((pfad or BASIS / 'daten' / 'cf_ecb_fx.json').read_text(encoding='utf-8'))
        return dict(d['rates'][d['lastObservation']])
    except (OSError, ValueError, KeyError):
        return {}


KONTEXT = ('name', 'isin', 'currency', 'country', 'fair_value', 'target_12m', 'kauf_urteil', 'fv_confidence', 'value_trap', 'health', 'lifecycle_phase', 'price_day', 'pe')


def liste_aus_universum(u, risiko=None, termine=None, fx=None, jetzt=None):
    """Heutige Listen aus cf_universum.json, mit Kontext je Titel (ändert die Reihenfolge nicht)."""
    stand = stand_aus_universum(u)
    roh = {r.get('listing_symbol'): r for r in u.get('kandidaten') or []}
    a = auswahl(stand['zeilen'])
    knapp = lambda z: {'s': z['s'], 'sektor': z['sektor'], 'ep': z['ep'], 'rang': z['rang'], 'sektor_n': z['sektor_n'], 'price': z['price'], 'kind': z.get('kind'), 'region': z.get('region'),
                       **{k: roh.get(z['s'], {}).get(k) for k in KONTEXT}}
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    risiko = risiko or {}
    termine = termine if termine is not None else {}
    fx = fx or {}
    ampeln = {}
    for seite, key in (('long', 'long_fuenftel'), ('short', 'short_fuenftel')):
        for z in a[key]:
            ampeln[z['s']] = umsetzbarkeit(seite, roh.get(z['s'], {}), risiko.get(z['s']), termine.get(z['s']), fx, jetzt)
    mit = lambda z: {**knapp(z), 'umsetzbarkeit': ampeln.get(z['s'])}
    pa = paare(a['long'], a['short_fuenftel'], ampeln)
    partner = {p['short'] for p in pa} - {z['s'] for z in a['short']}
    # Seit 17.12.2026 (P37): Regelstand aus den Zeilen wie im Signalvergleich (stand_aus_universum, fv_regeln_kennung_v1), ohne
    # Kennung nach der Zeit; vorher immer nach der Uhrzeit. Gemischte oder unbekannte Kennungen: 'unbekannt'.
    return {'stand': u.get('stand'), 'fv_regeln': stand['fv_regeln'], 'fv_regeln_quelle': stand['fv_regeln_quelle'], 'long': [mit(z) for z in a['long']], 'short': [mit(z) for z in a['short']],
            'paare': pa, 'paar_partner': [mit(z) for z in a['short_fuenftel'] if z['s'] in partner],
            'ampel_fuenftel': {seite: {z['s']: ampeln[z['s']]['ampel'] for z in a[key]} for seite, key in (('long', 'long_fuenftel'), ('short', 'short_fuenftel'))},
            'fuenftel': {'long': len(a['long_fuenftel']), 'short': len(a['short_fuenftel'])}, 'bewertet': a['bewertet'], 'offen': a['offen']}


AMPEL = BASIS / 'daten' / 'long_short' / 'ampel'


def ampel_schreiben(heute, ordner=AMPEL):
    """Ampelfarben der ganzen Fünftel für den Tag des Universumsstands, einmal je Tag (nie überschrieben). Die Messung
    trennt damit später, ob die als umsetzbar (grün) markierten Titel anders liefen."""
    tag = str(heute.get('stand') or '')[:10]
    try:
        dt.date.fromisoformat(tag)
    except ValueError:
        return None
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / f'{tag}.json'
    if pfad.exists():
        return None
    pfad.write_text(json.dumps({'method': METHOD, 'stand': heute['stand'], 'ampel': heute['ampel_fuenftel']}, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    return pfad


def _ampeln(ordner):
    out = {}
    for f in sorted(ordner.glob('*.json')) if ordner.exists() else []:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
        except ValueError:
            continue
        if d.get('method') == METHOD:
            out[f.name[:10]] = d.get('ampel') or {}
    return out


def _staende(ordner):
    out = []
    for f in sorted(ordner.glob('*.json.gz')):
        d = json.loads(gzip.decompress(f.read_bytes()))
        out.append((dt.datetime.fromisoformat(f.name[:10] + 'T00:00:00+00:00'), d))
    return out


def messen(ordner=STAENDE, splits_von=splits_laden, ampel_ordner=AMPEL):
    """Long gegen Short je Zeitraum, für die angezeigte Liste und die ganzen Fünftel (marktbereinigt)."""
    staende = _staende(ordner)
    ampeln = _ampeln(ampel_ordner)
    splits, erg = {}, {}
    for name, h in HORIZONTE.items():
        werte = {g: {'long': [], 'short': []} for g in ('liste', 'fuenftel')}
        ohne = {g: 0 for g in ('liste', 'fuenftel')}   # Listentitel ohne gültige Rendite (kein Schlusskurs, Identität, Region)
        nach_ampel = {seite: {f: [] for f in ('gruen', 'gelb', 'rot', 'offen')} for seite in ('long', 'short')}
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
                r, _ = rendite(z, b, t0, t1, splits[z['s']], z['s'])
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
            am = ampeln.get(t0.date().isoformat())
            if am:
                for seite, key in (('long', 'long_fuenftel'), ('short', 'short_fuenftel')):
                    for z in a[key]:
                        x, f = roh.get(z['s']), (am.get(seite) or {}).get(z['s'])
                        if x and x[0] in med and f in nach_ampel[seite]:
                            nach_ampel[seite][f].append(x[1] - med[x[0]])
            if genutzt:
                starts.append(t0)
        res = {'starttage': len(starts), 'unabhaengige_zeitraeume': (starts[-1] - starts[0]).days // h + 1 if starts else 0}
        res['vorlaeufig'] = res['unabhaengige_zeitraeume'] < MIN_ZEITRAEUME
        for gruppe, w in werte.items():
            lo, sh = w['long'], w['short']
            res[gruppe] = {'n_long': len(lo), 'n_short': len(sh), 'ohne_rendite': ohne[gruppe],
                           'long_pct': round(st.mean(lo) * 100, 2) if lo else None, 'short_pct': round(st.mean(sh) * 100, 2) if sh else None,
                           'abstand_pp': round((st.mean(lo) - st.mean(sh)) * 100, 2) if lo and sh else None}
        res['nach_ampel'] = {seite: {f: {'n': len(v), 'pct': round(st.mean(v) * 100, 2) if v else None} for f, v in fs.items()} for seite, fs in nach_ampel.items()}
        erg[name] = res
    return {'staende': len(staende), 'erster_stand': staende[0][0].date().isoformat() if staende else None, 'horizonte': erg}


def dokument(u, ordner=STAENDE, jetzt=None, splits_von=splits_laden, risiko=None, termine=None, fx=None, ampel_ordner=AMPEL):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    heute = liste_aus_universum(u, risiko, termine, fx, jetzt)
    return {'schema': 1, 'method': METHOD, 'erstellt': jetzt.isoformat(timespec='seconds'), 'scoreContribution': 0,
            'regeln': {'termin_tage': TERMIN_TAGE, 'trend_gelb': TREND_GELB, 'trend_rot': TREND_ROT, 'vol_gelb': VOL_GELB, 'vol_rot': VOL_ROT,
                       'boersenwert_min_eur': BOERSENWERT_MIN_EUR, 'risiko_max_alter_stunden': RISIKO_MAX_ALTER_STUNDEN, 'vol_referenz': VOL_REFERENZ,
                       'ep_grenze': EP_GRENZE, 'min_sektor': MIN_SEKTOR, 'fuenftel': FUENFTEL, 'liste': LISTE, 'je_sektor': JE_SEKTOR, 'horizonte_tage': HORIZONTE,
                       'toleranz_tage': TOLERANZ_TAGE, 'min_region': MIN_REGION, 'min_zeitraeume': MIN_ZEITRAEUME},
            'grundlage': 'Rückblick 2008–2025: Gewinnrendite bestes Fünftel +9,9 % gegen schlechtestes +3,8 % Überrendite im Jahr; Momentum und Qualität ohne Vorteil.',
            'heute': {k: v for k, v in heute.items() if k != 'ampel_fuenftel'}, 'messung': messen(ordner, splits_von, ampel_ordner),
            '_ampel_fuenftel': heute['ampel_fuenftel']}


if __name__ == '__main__':
    u = json.loads((BASIS / 'daten' / 'cf_universum.json').read_text(encoding='utf-8'))
    risiko = json.loads((BASIS / 'daten' / 'cf_risk.json').read_text(encoding='utf-8')).get('stocks') or {}
    roh = [r.get('listing_symbol') for r in u.get('kandidaten') or [] if r.get('listing_symbol')]
    doc = dokument(u, risiko=risiko, termine=termine_laden(roh), fx=fx_laden())
    print('Ampel-Stand:', ampel_schreiben({'stand': doc['heute']['stand'], 'ampel_fuenftel': doc.pop('_ampel_fuenftel')}))
    # Trade-Setups 1–4 Wochen (seit 30.11.2026, setups.py): Listen, Tagesstand für die Messung, Messung.
    import setups as su
    jetzt = dt.datetime.now(dt.timezone.utc)
    se = su.setups(u, risiko, su.termine_und_reaktionen(roh), jetzt)
    print('Setup-Stand:', su.stand_schreiben(se), se['zaehlung'])
    doc['setups'] = {'method': su.METHOD, 'regeln': su.REGELN, **se, 'messung': su.messen()}
    try:
        alt = json.loads(ZIEL.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        alt = {}
    if {**alt, 'erstellt': None} == {**doc, 'erstellt': None}:
        sys.exit(print('unverändert'))
    ZIEL.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    h = doc['heute']
    print(f"Long {len(h['long'])}, Short {len(h['short'])}, Fünftel {h['fuenftel']}, bewertet {h['bewertet']}, offen {h['offen']}")
