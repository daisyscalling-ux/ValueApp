"""Trade-Setups für 1–4 Wochen (trade_setup_v1, seit 30.11.2026, Entscheidungen des Nutzers: belegte Effekte + Technik,
Zeitraum 1–4 Wochen). Gleiche Regeln in der App (valueapp-cf src/lib/trade-setup.ts); die App rechnet aus den Rohwerten nach.

Grundlage (Literatur, von uns für diesen Zeitraum NICHT rückgetestet; deshalb wird jedes Setup täglich gespeichert und nach
2 und 4 Wochen gemessen):
- Drift nach Zahlen (Post-Earnings-Announcement Drift, Bernard/Thomas 1989): Nach deutlich übertroffenen bzw. verfehlten
  Erwartungen mit gleichgerichteter Kursreaktion läuft der Kurs oft noch Wochen weiter; am stärksten kurz nach der Meldung.
- Momentum (Jegadeesh/Titman 1993): Rendite über 12 Monate ohne den letzten Monat sortiert über Monate.
- Trend (Kurs über/unter 50- und 200-Tage-Schnitt) und kurzfristige Stärke als Bestätigung; überdehnte Kurse (RSI) neigen
  über Tage bis Wochen zur Gegenbewegung (Kurzfrist-Umkehr), deshalb Abzug statt Bonus.

Score 0–100 je Richtung (Long d=+1, Short d=−1):
  Drift nach Zahlen 30 · Momentum 12-1 20 · Trend 20 · Stärke 1 Monat 15 · Lage (RSI) 15.
Setup: Score ≥ SCORE_SETUP, Trend in beide Schnitte in Richtung, keine Zahlen in den nächsten TERMIN_SPERRE_TAGE Tagen,
Kursstatistik höchstens 36 Stunden alt. Sonst „beobachten“ (nicht in der Liste).
Risikoplan: erwartete 4-Wochen-Schwankung σ4 = Schwankung 1 Jahr × √(20/252) (nicht die 20-Tage-Schwankung: Sie enthält oft
den Kurssprung nach Zahlen und hätte im Probelauf 30.11.2026 Stopps von 20–25 % ergeben, Airbnb, Best Buy); Stopp = 1 × σ4 (4–25 %), Ziel = 2 × Stopp
(Chance-Risiko 2:1; mit 1,5 × σ4 hätte das Ziel 3 σ in 4 Wochen verlangt), Größe = 10 % ÷ Stopp (×0,25 bis ×2, gleiches Risiko je Trade).
Nur Anzeige und Messung, scoreContribution 0, kein Kauf- oder Verkaufssignal.
"""
import datetime as dt
import gzip
import json
import math
import pathlib
import re
import statistics as st
import sys

BASIS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASIS / 'forward_test'))
sys.path.insert(0, str(BASIS / 'signalvergleich'))
from forward_test import region, rendite, splits_laden  # noqa: E402
from signalvergleich import STAENDE  # noqa: E402
from listing_reference import gleiche_notierung  # noqa: E402

METHOD = 'trade_setup_v1'
PUNKTE = {'drift': 30, 'momentum': 20, 'trend': 20, 'staerke': 15, 'lage': 15}
DRIFT_TAGE = 30                     # Meldung höchstens so lange her (Drift am stärksten in den ersten Wochen)
DRIFT_UEBERRASCHUNG = 5.0           # EPS-Überraschung in % (wie Marktreaktion: Prozent des Konsens)
DRIFT_REAKTION = 0.02               # Zwei-Tage-Reaktion gegen den Leitindex
MOMENTUM_VOLL = 0.30                # 12-1-Rendite für volle Punkte
STAERKE_VOLL = 0.10                 # 1-Monats-Rendite für volle Punkte
RSI_LONG = (40, 70, 80)             # Long: 40–70 voll, 70–80 und unter 40 teilweise, über 80 null (überdehnt)
RSI_SHORT = (30, 60, 20)            # Short: 30–60 voll, 20–30 und über 60 teilweise, unter 20 null
SCORE_SETUP = 65
TERMIN_SPERRE_TAGE = 10             # Zahlen in so vielen Tagen: kein neues Setup (Kurssprung im Haltezeitraum)
STOPP_FAKTOR, STOPP_MIN, STOPP_MAX = 1.0, 0.04, 0.25   # Stopp = 1 σ der 4-Wochen-Bewegung; Ziel 2 σ (bei 1,5 σ wäre das Ziel 3 σ, kaum erreichbar)
CRV = 2.0
RISIKO_REFERENZ, GROESSE_MIN, GROESSE_MAX = 0.10, 0.25, 2.0
RISIKO_MAX_ALTER_STUNDEN = 36
VOL_KURZ_FAKTOR = 1.5               # Schwankung 20 Tage über 1,5 × Jahresschwankung: Warnung „Schwankung zuletzt erhöht“
LISTE, JE_SEKTOR = 20, 3
HORIZONTE = {'2W': 14, '4W': 28}
TOLERANZ_TAGE = 4
MIN_REGION = 20
ZIEL = BASIS / 'daten' / 'long_short' / 'setups'


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _clamp(x):
    return max(0.0, min(1.0, x))


def letzte_meldung(reaktion, heute):
    """Jüngstes gemeldetes Quartal aus der Marktreaktion (gleiche Methode), höchstens DRIFT_TAGE alt."""
    if not reaktion or reaktion.get('method') != 'earnings_reaction_2d_local_index_v1':
        return None
    for q in reaktion.get('quartale') or []:
        try:
            d = dt.date.fromisoformat(str(q.get('datum'))[:10])
        except ValueError:
            continue
        if 0 <= (heute - d).days <= DRIFT_TAGE:
            return {'datum': d.isoformat(), 'ueberraschung_pct': q.get('ueberraschung_pct') if _zahl(q.get('ueberraschung_pct')) else None,
                    'gegen_markt': q.get('gegen_markt') if _zahl(q.get('gegen_markt')) else None}
    return None


def eingaben(row, risiko, reaktion, heute):
    """Rohwerte je Titel; gehen in die Datei, damit die App den Score selbst nachrechnet."""
    s = (risiko or {}).get('statistics') or {}
    t = s.get('technik') or {}
    return {'abruf': (risiko or {}).get('retrievedAt'), 'rsi14': s.get('rsi14'), 'sma200': s.get('sma200Abstand'), 'vol': s.get('vol'),
            'sma50': t.get('sma50Abstand'), 'r12_1': t.get('r12_1'), 'r1m': t.get('r1m'), 'r5': t.get('r5'), 'vol20': t.get('vol20'),
            'hoch52': t.get('hoch52Abstand'), 'meldung': letzte_meldung(reaktion, heute),
            'termin': (reaktion or {}).get('naechster_termin') if (reaktion or {}).get('method') == 'earnings_reaction_2d_local_index_v1' else None}


def bewerten(seite, e, jetzt):
    """Score, Teile, Status, Gründe und Risikoplan aus den Rohwerten. Reine Funktion (gleich in der App)."""
    d = 1 if seite == 'long' else -1
    out = {'score': 0, 'teile': {}, 'status': 'offen', 'gruende': [], 'warnungen': [], 'plan': None}
    try:
        alt = (jetzt - dt.datetime.fromisoformat(str(e.get('abruf')).replace('Z', '+00:00'))).total_seconds() / 3600
    except (TypeError, ValueError):
        alt = None
    pflicht = [e.get(k) for k in ('rsi14', 'sma200', 'sma50', 'r1m', 'vol')]
    if alt is None or alt < 0 or alt > RISIKO_MAX_ALTER_STUNDEN or not all(_zahl(x) for x in pflicht):
        out['gruende'].append('Kursstatistik fehlt, ist unvollständig oder älter als 36 Stunden')
        return out
    teile = {}
    m = e.get('meldung')
    if m:
        u, g = m.get('ueberraschung_pct'), m.get('gegen_markt')
        ja_u = _zahl(u) and d * u >= DRIFT_UEBERRASCHUNG
        ja_g = _zahl(g) and d * g >= DRIFT_REAKTION
        gegen_u = _zahl(u) and d * u < 0
        gegen_g = _zahl(g) and d * g < 0
        teile['drift'] = PUNKTE['drift'] if ja_u and ja_g else PUNKTE['drift'] / 2 if (ja_u and not gegen_g) or (ja_g and not gegen_u) else 0
        if teile['drift']:
            out['gruende'].append(f"Zahlen am {m['datum']}: Überraschung {u:+.1f} %" if _zahl(u) else f"Zahlen am {m['datum']}")
            if _zahl(g):
                out['gruende'][-1] += f", Reaktion gegen Markt {g * 100:+.1f} %"
    else:
        teile['drift'] = 0
    r12 = e.get('r12_1')
    teile['momentum'] = PUNKTE['momentum'] * _clamp(d * r12 / MOMENTUM_VOLL) if _zahl(r12) else 0
    if not _zahl(r12):
        out['warnungen'].append('Momentum 12-1 offen (weniger als ein Jahr Kurshistorie)')
    trend = [d * e['sma50'] > 0, d * e['sma200'] > 0]
    teile['trend'] = PUNKTE['trend'] / 2 * sum(trend)
    teile['staerke'] = PUNKTE['staerke'] * _clamp(d * e['r1m'] / STAERKE_VOLL)
    rsi = e['rsi14']
    if seite == 'long':
        lo, hi, extrem = RSI_LONG
        teile['lage'] = PUNKTE['lage'] if lo <= rsi <= hi else 0 if rsi > extrem else PUNKTE['lage'] / 3
        if rsi > extrem:
            out['warnungen'].append(f'RSI {rsi:.0f}: stark überkauft, Rückschlag wahrscheinlich')
    else:
        lo, hi, extrem = RSI_SHORT
        teile['lage'] = PUNKTE['lage'] if lo <= rsi <= hi else 0 if rsi < extrem else PUNKTE['lage'] / 3
        if rsi < extrem:
            out['warnungen'].append(f'RSI {rsi:.0f}: stark überverkauft, Gegenbewegung wahrscheinlich')
    teile = {k: round(v, 1) for k, v in teile.items()}
    out['teile'] = teile
    out['score'] = round(sum(teile.values()))
    if _zahl(r12) and d * r12 > 0:
        out['gruende'].append(f'Momentum 12-1 {r12 * 100:+.0f} %')
    out['gruende'].append(f"{sum(trend)}/2 Trendschnitte in Richtung (50 Tage {e['sma50'] * 100:+.0f} %, 200 Tage {e['sma200'] * 100:+.0f} %)")
    out['gruende'].append(f"1 Monat {e['r1m'] * 100:+.1f} %, RSI {rsi:.0f}")
    termin_tage = None
    if e.get('termin'):
        try:
            termin_tage = (dt.date.fromisoformat(str(e['termin'])[:10]) - jetzt.date()).days
        except ValueError:
            termin_tage = None
    if termin_tage is not None and 0 <= termin_tage <= TERMIN_SPERRE_TAGE:
        out['warnungen'].append(f'Zahlen in {termin_tage} Tagen: kein neuer Einstieg nach dieser Regel')
    elif termin_tage is not None and 0 <= termin_tage <= 28:
        out['warnungen'].append(f'Zahlen in {termin_tage} Tagen (innerhalb von 4 Wochen)')
    if _zahl(e.get('vol20')) and e['vol20'] > VOL_KURZ_FAKTOR * e['vol']:
        out['warnungen'].append(f"Schwankung zuletzt erhöht: 20 Tage {e['vol20'] * 100:.0f} % gegen 1 Jahr {e['vol'] * 100:.0f} %")
    sigma4 = e['vol'] * math.sqrt(20 / 252)
    stopp = min(STOPP_MAX, max(STOPP_MIN, STOPP_FAKTOR * sigma4))
    out['plan'] = {'stopp_pct': round(stopp, 4), 'ziel_pct': round(CRV * stopp, 4), 'crv': CRV,
                   'groesse': round(min(GROESSE_MAX, max(GROESSE_MIN, RISIKO_REFERENZ / stopp)), 2)}
    if stopp >= STOPP_MAX:
        out['warnungen'].append('Sehr hohe Schwankung: Stopp auf 25 % begrenzt')
    gesperrt = termin_tage is not None and 0 <= termin_tage <= TERMIN_SPERRE_TAGE
    out['status'] = 'setup' if out['score'] >= SCORE_SETUP and all(trend) and not gesperrt else 'beobachten'
    return out


def termine_und_reaktionen(symbole, ordner=None):
    """Marktreaktion und Yahoo-Symbol je Notierung aus der Ergänzungsdatei (nur bei gleicher Notierung). Das Yahoo-Symbol
    braucht die App für den laufenden Kurs der angezeigten Setups (Live-Plan, seit 30.11.2026)."""
    ordner = ordner or BASIS / 'daten' / 'fundamentals'
    out = {}
    for s in symbole:
        try:
            d = json.loads((ordner / (re.sub(r'[^A-Za-z0-9._-]', '_', s) + '.json')).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if d.get('symbol') == s:
            m = d.get('marktreaktion')
            out[s] = {**m, '_yahoo': d.get('yahoo_symbol')} if isinstance(m, dict) else {'_yahoo': d.get('yahoo_symbol')}
    return out


def setups(u, risiko, reaktionen, jetzt):
    """Long- und Short-Setups über das ganze Universum, je höchstens LISTE, höchstens JE_SEKTOR je Sektor."""
    heute = jetzt.date()
    kandidaten = {'long': [], 'short': []}
    zaehl = {'setup_long': 0, 'setup_short': 0, 'ohne_statistik': 0, 'bewertet': 0}
    for r in u.get('kandidaten') or []:
        s = r.get('listing_symbol')
        if not isinstance(s, str) or not _zahl(r.get('price')) or r['price'] <= 0:
            continue
        e = eingaben(r, risiko.get(s), reaktionen.get(s), heute)
        b_long, b_short = bewerten('long', e, jetzt), bewerten('short', e, jetzt)
        if b_long['status'] == 'offen':
            zaehl['ohne_statistik'] += 1
            continue
        zaehl['bewertet'] += 1
        for seite, b in (('long', b_long), ('short', b_short)):
            if b['status'] == 'setup':
                zaehl[f'setup_{seite}'] += 1
                y = (reaktionen.get(s) or {}).get('_yahoo')
                kandidaten[seite].append({'s': s, 'name': r.get('name'), 'sektor': r.get('sector'), 'region': region(r.get('country')), 'currency': r.get('currency'),
                                          'yahoo': y if isinstance(y, str) and re.fullmatch(r'[A-Za-z0-9.^=-]{1,24}', y) else None,
                                          'price': r['price'], 'score': b['score'], 'eingaben': e, 'bewertung': b,
                                          'kontext': {k: r.get(k) for k in ('fair_value', 'target_12m', 'kauf_urteil', 'fv_confidence', 'value_trap', 'pe')}})
    out = {}
    for seite, liste in kandidaten.items():
        liste.sort(key=lambda x: (-x['score'], x['s']))
        n, auswahl = {}, []
        for x in liste:
            if n.get(x['sektor'], 0) >= JE_SEKTOR:
                continue
            n[x['sektor']] = n.get(x['sektor'], 0) + 1
            auswahl.append(x)
            if len(auswahl) >= LISTE:
                break
        out[seite] = auswahl
    return {'stand': u.get('stand'), 'long': out['long'], 'short': out['short'], 'zaehlung': zaehl}


def stand_schreiben(ergebnis, ordner=ZIEL):
    """Tagesstand aller Setups (nicht nur der angezeigten) für die Messung, einmal je Tag, nie überschrieben."""
    tag = str(ergebnis.get('stand') or '')[:10]
    try:
        dt.date.fromisoformat(tag)
    except ValueError:
        return None
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / f'{tag}.json'
    if pfad.exists():
        return None
    knapp = lambda x: {'s': x['s'], 'score': x['score'], 'price': x['price'], 'stopp': x['bewertung']['plan']['stopp_pct'], 'ziel': x['bewertung']['plan']['ziel_pct']}
    pfad.write_text(json.dumps({'method': METHOD, 'stand': ergebnis['stand'], 'long': [knapp(x) for x in ergebnis['long']], 'short': [knapp(x) for x in ergebnis['short']]},
                               ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    return pfad


def _signal_staende(ordner):
    out = []
    for f in sorted(ordner.glob('*.json.gz')):
        d = json.loads(gzip.decompress(f.read_bytes()))
        out.append((dt.date.fromisoformat(f.name[:10]), {z['s']: z for z in d['zeilen']}))
    return out


def messen(setup_ordner=ZIEL, signal_ordner=STAENDE, splits_von=splits_laden):
    """Je Setup-Stand und Zeitraum (2/4 Wochen ± 4 Tage): Rendite in Richtung gegen den Regionsmedian, Trefferquote, und ob
    Ziel oder Stopp zuerst erreicht wurde (nur Tagesschlusskurse der Signalstände, keine Kurse innerhalb des Tages)."""
    staende = _signal_staende(signal_ordner)
    tage = {t: z for t, z in staende}
    setups_ = []
    for f in sorted(setup_ordner.glob('*.json')) if setup_ordner.exists() else []:
        d = json.loads(f.read_text(encoding='utf-8'))
        if d.get('method') == METHOD:
            setups_.append((dt.date.fromisoformat(f.name[:10]), d))
    splits, erg = {}, {}
    for name, h in HORIZONTE.items():
        w = {'long': [], 'short': []}
        ausgang = {'long': {'ziel': 0, 'stopp': 0, 'keins': 0}, 'short': {'ziel': 0, 'stopp': 0, 'keins': 0}}
        for t0, d0 in setups_:
            z0 = tage.get(t0)
            spaeter = [(abs((t - t0).days - h), t) for t in tage if abs((t - t0).days - h) <= TOLERANZ_TAGE]
            if not z0 or not spaeter:
                continue
            t1 = min(spaeter)[1]
            z1 = tage[t1]
            roh = {}
            for s, a in z0.items():
                b = z1.get(s)
                if b:
                    sp = splits.setdefault(s, splits_von(s))
                    r, _ = rendite(a, b, dt.datetime.combine(t0, dt.time(), dt.timezone.utc), dt.datetime.combine(t1, dt.time(), dt.timezone.utc), sp, s)
                    if r is not None:
                        roh[s] = (a.get('region'), r)
            reg = {}
            for g, r in roh.values():
                reg.setdefault(g, []).append(r)
            med = {g: st.median(v) for g, v in reg.items() if len(v) >= MIN_REGION}
            zwischen = sorted(t for t in tage if t0 < t <= t1)
            for seite, dd in (('long', 1), ('short', -1)):
                for x in d0.get(seite) or []:
                    v = roh.get(x['s'])
                    if not v or v[0] not in med:
                        continue
                    w[seite].append(dd * (v[1] - med[v[0]]))
                    # Ziel oder Stopp zuerst (Schlusskurse der Zwischentage, gleiche Währung und ISIN vorausgesetzt)
                    p0, a0, ergebnis = x['price'], z0.get(x['s']), 'keins'
                    for t in zwischen:
                        b = tage[t].get(x['s'])
                        if not b or not a0 or b.get('currency') != a0.get('currency') or not gleiche_notierung(x['s'], a0.get('isin'), b.get('isin')):
                            continue
                        bew = dd * (b['price'] / p0 - 1)
                        if bew >= x['ziel']:
                            ergebnis = 'ziel'
                            break
                        if bew <= -x['stopp']:
                            ergebnis = 'stopp'
                            break
                    ausgang[seite][ergebnis] += 1
        erg[name] = {seite: {'n': len(v), 'treffer': round(sum(1 for x in v if x > 0) / len(v), 3) if v else None,
                             'mittel_pct': round(st.mean(v) * 100, 2) if v else None, 'ausgang': ausgang[seite]} for seite, v in w.items()}
    return {'setup_staende': len(setups_), 'horizonte': erg}


REGELN = {'punkte': PUNKTE, 'drift_tage': DRIFT_TAGE, 'drift_ueberraschung': DRIFT_UEBERRASCHUNG, 'drift_reaktion': DRIFT_REAKTION,
          'momentum_voll': MOMENTUM_VOLL, 'staerke_voll': STAERKE_VOLL, 'rsi_long': list(RSI_LONG), 'rsi_short': list(RSI_SHORT),
          'score_setup': SCORE_SETUP, 'termin_sperre_tage': TERMIN_SPERRE_TAGE, 'stopp_faktor': STOPP_FAKTOR, 'stopp_min': STOPP_MIN,
          'stopp_max': STOPP_MAX, 'crv': CRV, 'vol_kurz_faktor': VOL_KURZ_FAKTOR, 'risiko_referenz': RISIKO_REFERENZ, 'liste': LISTE, 'je_sektor': JE_SEKTOR, 'horizonte_tage': HORIZONTE}
