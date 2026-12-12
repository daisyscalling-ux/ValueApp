"""Wende-Radar, Schritt 2: Backtest nach dem vorab festgelegten Messplan (WENDE_RADAR.md, wende_backtest_v2, seit 12.12.2026).

v2 (Entscheidung des Nutzers vom 12.12.2026, vor dem Datenlauf mit langer Historie): strengere Aufnahmeregel je Gruppe
(alle, Zykliker, uebrige). In BEIDEN Zeitraeumen: mindestens 30 Faelle, Trefferquote ueber der Basisrate der eigenen
Gruppe im selben Zeitraum, exakter Binomialtest einseitig p < 0,05. Die v1-Regel ("ueber 20 %") wird zum Vergleich
mitgeschrieben (besteht_v1), entscheidet aber nicht mehr. Die Regel macht das Bestehen nur schwerer, nie leichter.

Liest die Datengrundlage (wende_daten_v3) und das Universum und misst je Signal und Kombination, wie oft danach eine
starke Phase folgte. Regeln, Schwellen und Aufteilung stehen als Konstanten hier und im Messplan; sie wurden vor Sicht der
Daten festgelegt und werden nicht an das Ergebnis angepasst. Aendert keine Bewertung, keinen Score und keine Liste.

Kenntnis: Ein Quartal gilt ab seinem Einreichungsdatum bei der SEC (spaetestes Datum seiner Werte) als bekannt; Gegenprobe
mit einer Woche Verzug. Fehlende Werte bleiben offen; ein Signal ohne ausreichende Daten ist weder wahr noch falsch.
"""
import datetime as dt, gzip, hashlib, json, math, os, statistics
from collections import defaultdict
from pathlib import Path

METHODE = "wende_backtest_v2"
DATEN_METHODE = "wende_daten_v4"
TEST_AB = dt.date(2024, 1, 1)        # Signale vorher: Entwicklung; ab hier: Pruefung
BASISRATE = 0.20                     # oberstes Fuenftel der 52-Wochen-Rendite
VORLAUF_WOCHEN = (26, 52)
MIN_FAELLE = 30                      # v2: je Zeitraum und Gruppe mindestens 30 Faelle mit messbarer starker Phase
MAX_P = 0.05                         # v2: einseitiger exakter Binomialtest gegen die Basisrate der Gruppe
GRUPPEN = {"alle": lambda z: True, "zykliker": lambda z: z["zykliker"], "uebrige": lambda z: not z["zykliker"]}
ZEITRAEUME = {"entwicklung": lambda z: z["tag"] < TEST_AB, "pruefung": lambda z: z["tag"] >= TEST_AB}
SMA_WOCHEN, SMA_MIN = 40, 36         # 40-Wochen-Schnitt; mindestens 36 Wochenkurse im Fenster
KURS_TOLERANZ_TAGE = 7               # Kurs zum Stichtag: letzter Wochenkurs hoechstens 7 Tage davor
LUECKE_TAGE = (1, 8)                 # Quartale gelten als lueckenlos, wenn start - vorheriges Ende 1 bis 8 Tage ist
T_MIN_QUARTALE = 12
B_MIN_TITEL, B_ANTEIL = 4, 0.5
KOMBINATIONEN = ("M+U", "M+T", "M+U+K", "M+U+B", "M+T+U+K")
SIGNALE = ("M", "T", "U", "G", "K", "B")
OFFEN = {"G": "TTM-EPS nicht messbar: Die SEC weist Q4-EPS nicht aus, und Q4 wird nicht durch Abzug geschaetzt (wende_daten)."}


def _d(s):
    return dt.date.fromisoformat(str(s)[:10])


def stichtage(von, bis):
    """Quartalsenden (31.03., 30.06., 30.09., 31.12.) im Zeitraum."""
    out = []
    for jahr in range(von.year, bis.year + 1):
        for m, t in ((3, 31), (6, 30), (9, 30), (12, 31)):
            d = dt.date(jahr, m, t)
            if von <= d <= bis:
                out.append(d)
    return out


def kette(quartale, bis, verzug=0):
    """Bekannte, lueckenlose Quartale bis zum Stichtag (aelteste zuerst). Kenntnis ab filed + verzug Tagen."""
    bekannt = sorted((q for q in quartale if q.get("filed") and _d(q["filed"]) + dt.timedelta(days=verzug) <= bis),
                     key=lambda q: q["end"])
    out = []
    for q in bekannt:
        if out:
            luecke = (_d(q["start"]) - _d(out[-1]["end"])).days
            if not (LUECKE_TAGE[0] <= luecke <= LUECKE_TAGE[1]):
                out = []
        out.append(q)
    return out


def ttm_margen(k):
    """Operative TTM-Marge je Quartal (ab dem vierten), None wo ein Wert fehlt oder der Umsatz nicht positiv ist."""
    out = []
    for i in range(3, len(k)):
        fenster = k[i - 3:i + 1]
        rev = [q.get("revenue") for q in fenster]
        op = [q.get("operating_income") for q in fenster]
        if any(v is None for v in rev + op) or sum(rev) <= 0:
            out.append(None)
        else:
            out.append(sum(op) / sum(rev))
    return out


def wachstum(k):
    """Umsatzwachstum gegen das Vorjahresquartal (ab dem fuenften Quartal)."""
    out = []
    for i in range(4, len(k)):
        a, b = k[i].get("revenue"), k[i - 4].get("revenue")
        out.append(a / b - 1 if a is not None and b is not None and b > 0 else None)
    return out


def signal_m(m):
    if len(m) < 4 or any(v is None for v in m[-4:]):
        return None
    return m[-1] > m[-2] > m[-3] and m[-3] < m[-4]


def signal_t(k, m):
    if len(k) < T_MIN_QUARTALE or m[-1:] in ([], [None]):
        return None
    werte = [v for v in m if v is not None]
    return m[-1] < statistics.fmean(werte)


def signal_u(g):
    if len(g) < 3 or any(v is None for v in g[-3:]):
        return None
    return g[-1] > g[-2] > g[-3] and g[-1] > 0


def kurs_am(woche, tag):
    """Letzter Wochenkurs am oder vor dem Tag, hoechstens KURS_TOLERANZ_TAGE alt."""
    best = None
    for d, k in woche:
        if d > tag:
            break
        best = (d, k)
    return best[1] if best and (tag - best[0]).days <= KURS_TOLERANZ_TAGE else None


def sma(woche, tag):
    fenster = [k for d, k in woche if tag - dt.timedelta(days=SMA_WOCHEN * 7) < d <= tag]
    return statistics.fmean(fenster) if len(fenster) >= SMA_MIN else None


def rendite(woche, tag, wochen):
    a, b = kurs_am(woche, tag), kurs_am(woche, tag + dt.timedelta(weeks=wochen))
    return b / a - 1 if a and b else None


def beobachtungen(daten, universum, verzug=0, heute=None):
    """Je Titel und Stichtag: Signale (True/False/None), Ruecklauf 26 Wochen, Vorlauf 26/52 Wochen, Zykliker, Branche."""
    meta = {r.get("listing_symbol"): r for r in universum.get("kandidaten", []) if r.get("listing_symbol")}
    titel = {}
    for s, st in (daten.get("stocks") or {}).items():
        woche = sorted((_d(d), float(k)) for d, k in st.get("weeklyPrices") or [])
        if s in meta and woche and st.get("quarters"):
            titel[s] = (st["quarters"], woche)
    if not titel:
        return []
    von = min(w[0][0] for _, w in titel.values()) + dt.timedelta(weeks=SMA_WOCHEN)
    bis = heute or max(w[-1][0] for _, w in titel.values())
    zeilen = []
    for tag in stichtage(von, bis):
        stand = []
        for s, (quartale, woche) in titel.items():
            k = kette(quartale, tag, verzug)
            m, g = ttm_margen(k), wachstum(k)
            p, mittel = kurs_am(woche, tag), sma(woche, tag)
            z = {"symbol": s, "tag": tag, "M": signal_m(m), "T": signal_t(k, m), "U": signal_u(g), "G": None,
                 "ueber_sma": (p > mittel) if p and mittel else None, "r26_zurueck": rendite(woche, tag - dt.timedelta(weeks=26), 26),
                 "vor26": rendite(woche, tag, 26), "vor52": rendite(woche, tag, 52),
                 "zykliker": meta[s].get("playbook") == "cyclical", "branche": meta[s].get("industry")}
            stand.append(z)
        # K: ueber dem 40-Wochen-Schnitt und 26-Wochen-Rendite ueber dem Median des Universums zum Stichtag
        rueck = [z["r26_zurueck"] for z in stand if z["r26_zurueck"] is not None]
        med_r = statistics.median(rueck) if rueck else None
        # B: Anteil M unter den Titeln derselben Branche mit messbarem M
        je_branche = defaultdict(list)
        for z in stand:
            if z["branche"] and z["M"] is not None:
                je_branche[z["branche"]].append(z["M"])
        # Ziel: Ueberrendite gegen den Median, starke Phase = oberstes Fuenftel der 52-Wochen-Rendite
        med = {w: statistics.median(v) if (v := [z[f"vor{w}"] for z in stand if z[f"vor{w}"] is not None]) else None for w in VORLAUF_WOCHEN}
        v52 = sorted(z["vor52"] for z in stand if z["vor52"] is not None)
        # Streng ueber dem 80-%-Wert: Gleichstand an der Grenze zaehlt nicht als stark (sonst blaehen Gleichstaende die Quote auf)
        oben = int(len(v52) * BASISRATE)
        grenze = v52[len(v52) - oben - 1] if oben >= 1 else None
        for z in stand:
            z["K"] = (z["ueber_sma"] and z["r26_zurueck"] > med_r) if z["ueber_sma"] is not None and z["r26_zurueck"] is not None and med_r is not None else None
            b = je_branche.get(z["branche"], [])
            z["B"] = (sum(b) / len(b) >= B_ANTEIL) if len(b) >= B_MIN_TITEL else None
            for w in VORLAUF_WOCHEN:
                z[f"ueber{w}"] = z[f"vor{w}"] - med[w] if z[f"vor{w}"] is not None and med[w] is not None else None
            z["stark"] = (z["vor52"] > grenze) if z["vor52"] is not None and grenze is not None else None
            zeilen.append(z)
    return zeilen


def wert(z, signal):
    """Signal oder Kombination: True nur, wenn alle Teile wahr; None, wenn ein Teil offen und keiner falsch ist."""
    teile = [z[t] for t in signal.split("+")]
    if any(t is False for t in teile):
        return False
    return None if any(t is None for t in teile) else True


def kennzahlen(treffer):
    """treffer: Beobachtungen mit wahrem Signal. Trefferquote nur ueber Beobachtungen mit messbarer starker Phase."""
    mit = [z for z in treffer if z["stark"] is not None]
    out = {"signale": len(treffer), "titel": len({z["symbol"] for z in treffer}), "mit_vorlauf52": len(mit),
           "trefferquote": round(sum(z["stark"] for z in mit) / len(mit), 4) if mit else None}
    for w in VORLAUF_WOCHEN:
        u = [z[f"ueber{w}"] for z in treffer if z[f"ueber{w}"] is not None]
        out[f"ueberrendite{w}_mittel"] = round(statistics.fmean(u), 4) if u else None
        out[f"ueberrendite{w}_median"] = round(statistics.median(u), 4) if u else None
    u52 = [z["ueber52"] for z in treffer if z["ueber52"] is not None]
    out["fehlalarme"] = round(sum(u < 0 for u in u52) / len(u52), 4) if u52 else None
    return out


def binom_p(k, n, p):
    """P(X >= k) fuer X ~ Bin(n, p), exakt im Log-Raum."""
    if n == 0 or not 0 < p < 1:
        return None
    lg = lambda i: math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log(1 - p)
    return min(1.0, sum(math.exp(lg(i)) for i in range(k, n + 1)))


def basisraten(zeilen):
    """Anteil starker Phasen je Gruppe und Zeitraum ueber alle Beobachtungen, unabhaengig vom Signal."""
    out = {}
    for g, gf in GRUPPEN.items():
        for t, tf in ZEITRAEUME.items():
            m = [z for z in zeilen if gf(z) and tf(z) and z["stark"] is not None]
            out[(g, t)] = sum(z["stark"] for z in m) / len(m) if m else None
    return out


def pruefen(treffer, basis):
    """v2-Regel fuer eine Gruppe in einem Zeitraum."""
    mit = [z for z in treffer if z["stark"] is not None]
    n, k = len(mit), sum(z["stark"] for z in mit)
    p = binom_p(k, n, basis) if basis is not None else None
    quote = k / n if n else None
    ok = n >= MIN_FAELLE and quote is not None and basis is not None and quote > basis and p is not None and p < MAX_P
    return {"faelle": n, "treffer": k, "trefferquote": round(quote, 4) if quote is not None else None,
            "basisrate": round(basis, 4) if basis is not None else None, "p": round(p, 4) if p is not None else None, "erfuellt": ok,
            "grund": None if ok else ("weniger als 30 Faelle" if n < MIN_FAELLE else "nicht ueber der Basisrate" if quote is None or basis is None or quote <= basis else "Zufall nicht ausgeschlossen (p >= 0,05)")}


def auswerten(zeilen):
    out, basis = {}, basisraten(zeilen)
    for signal in SIGNALE + KOMBINATIONEN:
        if signal in OFFEN:
            out[signal] = {"status": "offen", "grund": OFFEN[signal]}
            continue
        messbar = [z for z in zeilen if wert(z, signal) is not None]
        treffer = [z for z in messbar if wert(z, signal)]
        teile = {"gesamt": treffer, "entwicklung": [z for z in treffer if z["tag"] < TEST_AB],
                 "pruefung": [z for z in treffer if z["tag"] >= TEST_AB],
                 "zykliker": [z for z in treffer if z["zykliker"]], "uebrige": [z for z in treffer if not z["zykliker"]]}
        e = {k: kennzahlen(v) for k, v in teile.items()}
        e["je_jahr"] = {str(j): kennzahlen([z for z in treffer if z["tag"].year == j]) for j in sorted({z["tag"].year for z in treffer})}
        e["messbar"] = len(messbar)
        qe, qp = e["entwicklung"]["trefferquote"], e["pruefung"]["trefferquote"]
        e["besteht_v1"] = None if qe is None or qp is None else (qe > BASISRATE and qp > BASISRATE)
        e["regel_v2"] = {g: {t: pruefen([z for z in treffer if gf(z) and tf(z)], basis[(g, t)]) for t, tf in ZEITRAEUME.items()}
                         for g, gf in GRUPPEN.items()}
        e["besteht"] = {g: all(r["erfuellt"] for r in zr.values()) for g, zr in e["regel_v2"].items()}
        out[signal] = e
    return out


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).exists() else None


def rechnen(daten, universum, heute=None, quellen=None):
    if daten.get("method") != DATEN_METHODE:
        return {"schema": 1, "method": METHODE, "status": "offen", "grund": f"Datengrundlage fehlt oder hat nicht die Methode {DATEN_METHODE}"}
    offen = (daten.get("report") or {}).get("remainingCandidates")
    basis = beobachtungen(daten, universum, 0, heute)
    gegen = beobachtungen(daten, universum, 7, heute)
    mit = [z for z in basis if z["stark"] is not None]
    return {"schema": 1, "method": METHODE, "status": "vorlaeufig" if offen else "vollstaendig",
            "hinweis": "Beobachtungsliste, kein Kaufsignal; ohne Einfluss auf Score und Bewertung.",
            "quellen": quellen or {}, "titel": len({z["symbol"] for z in basis}), "beobachtungen": len(basis),
            "basisrate_ist": round(sum(z["stark"] for z in mit) / len(mit), 4) if mit else None,
            "noch_offene_titel": offen, "test_ab": TEST_AB.isoformat(),
            "basisraten": {f"{g}/{t}": round(v, 4) if v is not None else None for (g, t), v in basisraten(basis).items()},
            "regel": {"methode": "v2", "min_faelle": MIN_FAELLE, "max_p": MAX_P, "test": "exakter Binomialtest, einseitig, gegen die Basisrate der Gruppe im Zeitraum"},
            "ergebnis": auswerten(basis), "gegenprobe_eine_woche_verzug": auswerten(gegen),
            "verzerrungen": ["Ueberlebende: heutiges Universum, verschwundene Firmen fehlen; Treffer eher ueberschaetzt",
                             "Nur US-Titel mit SEC-Quartalen", "Zykliker-Einteilung nach heutigem Playbook",
                             "10 messbare Signale und Kombinationen in 3 Gruppen: Zufallstreffer moeglich, daher p < 0,05 in beiden Zeitraeumen",
                             "Lange Historie: fruehe Jahre staerker vom Ueberlebenden-Fehler betroffen"]}


def _json(v):
    return v.isoformat() if isinstance(v, dt.date) else v


def main():
    folder = Path(os.getenv("RISK_DATA_DIR", str(Path(__file__).resolve().parents[1] / "daten")))
    pd, pu = folder / "wende" / "wende_daten.json.gz", folder / "cf_universum.json"
    daten = json.load(gzip.open(pd, "rt", encoding="utf-8")) if pd.exists() else {}
    uni = json.loads(pu.read_text(encoding="utf-8")) if pu.exists() else {}
    erg = rechnen(daten, uni, quellen={"wende_daten_sha256": sha(pd), "universum_sha256": sha(pu)})
    erg["generatedAt"] = dt.datetime.now(dt.timezone.utc).isoformat()
    ziel = folder / "wende" / "wende_backtest.json"
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(json.dumps(erg, ensure_ascii=False, indent=1, default=_json, allow_nan=False), encoding="utf-8")
    zeilen = ["| Signal | messbar | Signale | Treffer Entw. | Treffer Prüf. | Überrendite 52 W (Median) | besteht alle/Zykl./übrige |", "|---|---:|---:|---:|---:|---:|---|"]
    for s, e in (erg.get("ergebnis") or {}).items():
        if e.get("status") == "offen":
            zeilen.append(f"| {s} | offen | | | | | {e['grund']} |")
        else:
            zeilen.append(f"| {s} | {e['messbar']} | {e['gesamt']['signale']} | {e['entwicklung']['trefferquote']} | {e['pruefung']['trefferquote']} | {e['gesamt']['ueberrendite52_median']} | {e['besteht']['alle']}/{e['besteht']['zykliker']}/{e['besteht']['uebrige']} |")
    if erg.get("status") == "offen":
        zeilen = [erg.get("grund", "")]
    text = f"\n## Wende-Backtest ({erg.get('status')})\n\nTitel {erg.get('titel')}, Beobachtungen {erg.get('beobachtungen')}, Basisrate {erg.get('basisrate_ist')}\n\n" + "\n".join(zeilen) + "\n"
    print(text)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
