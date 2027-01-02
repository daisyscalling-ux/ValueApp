"""Scanner-Werte aus dem App-Rechenweg (evaluateStock in TypeScript), seit 13.11.2026.

Die Pipeline holt die Daten wie bisher (providers/ROIC); gerechnet wird mit derselben Methode wie in der
Einzelanalyse (risk_precompute/src/lib, identische Kopie aus valueapp-cf). Faellt die TS-Rechnung aus,
bleiben die Python-Werte stehen und werden als scanner_method "python-v1" gekennzeichnet; die App weist
darauf hin. Siehe BEWERTUNG_RISIKODATEN.md.
"""
import datetime as dt
import gzip
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile

METHODE = "ts-evaluate-v1"
ALT = "python-v1"
FELDER = ("scanner_method", "fv_regeln", "playbook", "lifecycle_phase", "composite", "fair_value", "upside", "entry", "quantum",
          "target_12m", "fv_confidence", "fv_reliable", "valuation_issues", "momentum", "quality", "value", "growth",
          "catalyst", "health", "cat_neutral", "value_trap", "vt_warnung", "kauf_urteil", "meiden_grund", "share_count_basis",
          "annual_supplement_applied", "supplement_annual_end", "supplement_retained_fields", "buchwert_basis", "stammkapital", "fv_substanzwert", "ebitda_basis", "ebitda_operativ", "ebitda_ohne_abschreibung", "score_diagnostics",
          "peer_count", "composite_peer_metrics", "ev_ebitda_anchor", "fv_ev_abschreibung", "nettoschulden_pruefung", "schulden_verdacht", "kauf_analystenziel", "kauf_eigenes_gewicht", "fv_kbv_zyklus", "fv_kbv_finanz", "fv_industrie", "fv_rueckgang_schutz", "fv_basis", "ebitda_offen", "bruttomarge_offen", "fv_reit_cashflow", "kurs_cashflow", "ev_umsatz", "fv_umsatz_kontext", "fv_korrektur_schutz", "cash_conversion", "cash_conversion_source", "cash_conversion_origin", "health_source", "health_parts", "health_raw", "health_profile",
          "market_cap", "market_cap_source", "eps_forward", "eps_forward_method", "eps_forward_source", "eps_forward_status", "eps_forward_check", "expectation_gap",
          "report_fx", "report_fx_status", "value_inputs", "eps_forward_no_profit", "roic_history_status", "eps_basis",
          "risk_free", "terminal_growth", "fv_streuung", "fv_streuung_warnung",
          # Seit 04.12.2026: Value-Trap-Prüfung (value_trap_signale_v1) und Kernmethoden-Ausfall (fv_kernausfall_v1). Fehlten bis
          # dahin in der Liste, dadurch blieben Scanner-Spalte und Messung im Signalvergleich leer.
          "value_trap_pruefung", "fv_kern_ausfall",
          # Seit 11.12.2026: Fair Value zur Zyklusmitte (zyklus_mitte_v1), Basis und Schutzregel je Zykliker.
          "fv_zyklus_mitte",
          # Seit 12.12.2026: Wachstum der ersten DCF-Phase und der KGV-Stufe (umsatz_3j_v1) mit Quelle.
          "fv_wachstum",
          # Seit 31.12.2026: kleinere Umsatzerwartung der Analysten (wachstum_erwartung_v1, P112): angewandt, Schutz oder Grund.
          "fv_wachstum_erwartung",
          # Seit 12.12.2026: Gewinnsteuersatz je Sitzland (oecd_cit_isin_v1) für DCF und Ertragswert.
          "fv_steuersatz", "fv_verlaesslichkeit_grund",
          # Seit 13.12.2026: Fair Value ohne Kursanker (fv_ohne_kursanker_v1), nur Kontext.
          "fv_ohne_kursanker",
          # Seit 14.12.2026: Gewinnbasis des Konsens über die letzten vier Quartale (konsens_quartalsbasis_v1), nur Hinweis.
          "eps_forward_basis",
          # Seit 28.12.2026: Uebergang des Konsens nach dem Jahresende (konsens_uebergang_v1), Kennzeichnung mit Frist.
          "eps_forward_uebergang",
          # Seit 28.12.2026 (P79): Hinweis der EPS-Pruefung, z. B. EPS offen ohne eigenen Jahresabschluss (eps_ohne_abschluss_v1).
          "eps_pruefung",
          # Seit 28.12.2026 (P96): leere Jahre der ROIC-Reihe Umsatz/EBITDA/FCFF (jahresreihe_offen_v1), nur Messung.
          "jahresreihe_offen",
          # Seit 01.01.2027 (P109): KBV einzelner Jahre aus ROIC (kbv_roic_v1), nur für die Lückenmessung der Tabelle.
          "kbv_roic",
          # Seit 30.12.2026 (P107): FCFF mit Yahoo-Investitionen neu gerechnet (fcff_abgleich_v1), Quelle und neuer Wert.
          "fcff_abgleich",
          # Seit 31.12.2026 (P109): FCFF bei Verlust oder Steuerertrag aus den Bestandteilen (fcff_abgeleitet_v1).
          "fcff_abgeleitet",
          # Seit 01.01.2027 (P109): Investitionen aus dem Geschäftsbericht (capex_bericht_v1), fcff leer heißt offen.
          "capex_bericht",
          # Seit 01.01.2027 (P134): Aktienzahl von ROIC bei Hongkonger Zweitnotierungen (konzernaktien_hk_v1): Faktor, Beleg oder Grund.
          "konzernaktien", "fundament_notierung",
          # Seit 02.01.2027 (P132): Länderaufschlag China im Zins und Urteilsdeckel für Hongkonger Notierungen.
          "laenderaufschlag", "kauf_laenderdeckel")
PRIVAT_ERLAUBT = {"_analyst_trend", "_cash_conversion_history", "_risk_coverage", "_pruef_eingang", "_cyclicality",
                  "_fundamental_supplement", "_supplement_symbol", "_rates"}


def _sauber(x):
    """Nur JSON-faehige Werte; NaN/inf und fremde Objekte werden zu None."""
    if x is None or isinstance(x, (bool, str)):
        return x
    if isinstance(x, (int, float)):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {str(k): _sauber(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_sauber(v) for v in x]
    try:                                   # numpy-Zahlen u. ae.
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


# Rohwerte und Herkunft fuer gesperrte Zeilen (Datenpruefung der App): nur Diagnose, fliesst in keine Rechnung.
DIAGNOSE = ("price", "currency", "shares_out", "market_cap", "enterprise_value", "52w_high", "52w_low", "eps_trailing",
            "_quelle", "_roic_kursverhaeltnis", "_roic_felder", "_pence_normalised", "_src")


ZYKLIK_METHODE = "margin_cv_v1"
JAHRESREIHE_METHODE = "zyklus_jahresreihe_v1"


def zyklik(diagnose):
    """Datenbasierte Zyklik fuer App und Scanner (valuation.ts, dataCyclical prueft erneut und schliesst Finanzwerte
    und defensive Sektoren aus). Nur mit Margenreihe; das alte Flag _ist_zyklisch wird nicht mehr weitergegeben."""
    if not isinstance(diagnose, dict) or not isinstance(diagnose.get("margen"), list):
        return None
    out = {"method": ZYKLIK_METHODE, "margins": _sauber(diagnose["margen"]), "cv": _sauber(diagnose.get("variationskoeffizient")),
           "cyclical": bool(diagnose.get("zyklisch")), "years": diagnose.get("jahre")}
    # Seit 11.12.2026 (zyklus_jahresreihe_v1): Jahresreihe mit Umsatz, EBITDA und Margen fuer die Zyklusmitte.
    if isinstance(diagnose.get("jahresreihe"), list) and diagnose["jahresreihe"]:
        out["history"] = {"method": JAHRESREIHE_METHODE, "rows": _sauber(diagnose["jahresreihe"])}
    return out


# Seit 17.11.2026 (Entscheidung des Nutzers): Diese Felder nimmt die App nur von ROIC. Fehlen sie dort, fuellt
# providers.py sie still aus Yahoo (freeCashflow = Cashflow nach Zinsen, enterpriseToEbitda; ungekennzeichnet, teils
# andere Waehrung). Der Screener verwirft solche Werte; die Kennzahl bleibt wie in der App offen.
# Seit 17.11.2026 (zweiter Schritt, bundle-compare v5): auch KBV, Renditen, Margen und Current Ratio. Banken hatten im
# Screener Yahoo-Margen (Brutto 0 %, operativ 35-59 %), die App keine; die Qualitaet wich bei 7 von 50 Titeln um mehr
# als 5 Punkte ab (KeyCorp 9,5 gegen 38,3). Alle Felder liest die App aus denselben ROIC-Feldern (roic.ts bundleLight).
# net_debt_ebitda nicht: die App rechnet es selbst aus Nettoschulden und EBITDA.
NUR_ROIC = ("free_cashflow", "ev_ebitda", "pb", "roe", "roa", "gross_margin", "operating_margin", "current_ratio")


def eingabe(f, analyst=None):
    """Fund-Dict fuer evaluateStock: dieselben Feldnamen wie in der App; private Felder nur, wenn erlaubt."""
    d = {k: _sauber(v) for k, v in (f or {}).items() if not str(k).startswith("_") or k in PRIVAT_ERLAUBT}
    d["_pruef_eingang"] = {k: _sauber((f or {}).get(k)) for k in DIAGNOSE if (f or {}).get(k) is not None}
    roic_felder = set((f or {}).get("_roic_felder") or [])
    verworfen = [k for k in NUR_ROIC if d.get(k) is not None and k not in roic_felder]
    for k in verworfen:
        d[k] = None
    if verworfen:
        d["_pruef_eingang"]["nur_roic_verworfen"] = verworfen
    z = zyklik((f or {}).get("_zyklus_diagnose"))
    if z:
        d["_cyclicality"] = z
    if isinstance(analyst, dict):
        for k in ("buy", "hold", "sell"):
            if isinstance(analyst.get(k), (int, float)):
                d["analyst_" + k] = analyst[k]
    return d


def rechnen(eingaben, js, node="node", timeout=900, universum=None, umgebung=None):
    """Ruft das gebaute scanner-evaluate.mjs auf. Rueckgabe {ticker: Felder|{error}} oder None bei Ausfall.
    universum: alle Exportzeilen; daraus waehlt der App-Code die Peers (selectPeers).
    umgebung: zusaetzliche Umgebungsvariablen (seit 21.12.2026: RISK_FORWARD_DATA fuer den Vorwaertstest des Risikoscores)."""
    if not eingaben:
        return {}
    if not js or not os.path.isfile(js):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        ein, aus = os.path.join(tmp, "ein.json"), os.path.join(tmp, "aus.json")
        with open(ein, "w", encoding="utf-8") as fh:
            json.dump({"universe": [_sauber({k: v for k, v in r.items() if k != "_ts_input"}) for r in (universum or [])],
                       "funds": eingaben}, fh, ensure_ascii=False, allow_nan=False)
        try:
            # node: Programm oder Liste (Probelauf mit Uhrzeit: ["node", "--import", probe_zeit.mjs], seit 21.12.2026)
            subprocess.run(([node] if isinstance(node, str) else list(node)) + [js, ein, aus], check=True, timeout=timeout, capture_output=True,
                           env={**os.environ, **umgebung} if umgebung else None)
            with open(aus, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, subprocess.SubprocessError, ValueError):
            return None


def risikodaten(pfad=None):
    """Gepruefte Bilanzdaten der Risikopipeline je Notierung (cf_risk_coverage.json): Bilanzpruefung und Cash-Conversion.
    Der App-Code prueft sie erneut (verifiedCashConversion); hier nur Zuordnung nach listing_symbol."""
    pfad = pfad or os.path.join(os.path.dirname(os.path.abspath(__file__)), "daten", "cf_risk_coverage.json")
    try:
        with open(pfad, encoding="utf-8") as fh:
            daten = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for row in daten.get("stocks") or []:
        b = ((row or {}).get("domains") or {}).get("balance") or {}
        if isinstance(row.get("symbol"), str) and b:
            # Bilanzpruefung fuer die Bilanz-Kategorie (financial-health.ts) und die Cash-Conversion (DCF).
            out[row["symbol"]] = {"_risk_coverage": {"balance": b}, "_cash_conversion_history": b.get("cashConversion")}
    return out


def zinsen(pfad=None):
    """Rendite 10-jaehriger Staatsanleihen je Waehrung (daten/cf_rates.json, scripts/export_rates.py, seit 17.11.2026).
    Unveraendert weitergereicht; der App-Code (valuation.ts riskFree) prueft Methode, Alter und Wertebereich."""
    pfad = pfad or os.path.join(os.path.dirname(os.path.abspath(__file__)), "daten", "cf_rates.json")
    try:
        with open(pfad, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return None
    return _sauber(d) if isinstance(d, dict) else None


def ersatzdaten(row, ordner=None):
    """Ergaenzungsdatei je Notierung (daten/fundamentals/<listing_symbol>.json, wie die App sie laedt): Aktienzahl aus
    dem Jahresabschluss (Pruefung Kurs x Aktienzahl) und Analystenkonsens (gepruefte Prognose-EPS). Nur die noetigen
    Felder; die Datei muss zur Notierung gehoeren (symbol == listing_symbol). Ohne passende Datei wird
    _fundamental_supplement=None uebergeben: dann bleibt die Prognose-EPS im App-Rechenweg offen, statt den
    ungeprueften Anbieterwert zu nutzen. Der App-Code prueft Symbol, Alter, Basis und Konsens erneut."""
    leer = {"_fundamental_supplement": None, "_supplement_symbol": None}
    ordner = ordner or os.path.join(os.path.dirname(os.path.abspath(__file__)), "daten", "fundamentals")
    sym = row.get("listing_symbol") or row.get("ticker")
    if not isinstance(sym, str) or not sym:
        return leer
    try:
        with open(os.path.join(ordner, re.sub(r"[^A-Za-z0-9._-]", "_", sym) + ".json"), encoding="utf-8") as fh:
            s = json.load(fh)
    except (ValueError, OSError):
        return leer
    if not isinstance(s, dict) or s.get("symbol") != sym:
        return leer
    # Vollstaendige Ergaenzungsdatei wie in der Einzelanalyse (applySupplement: Jahresblock, Markt, EZB-Kurse,
    # Aktienbasis, Konsens, Cashflow-Historie, Splits); nur die Risiko-Diagnoseteile bleiben weg.
    weg = {"risk_annual", "annual_diagnostics"}
    return {"_supplement_symbol": sym,
            "_fundamental_supplement": {k: v for k, v in s.items() if k not in weg}}


# Seit 17.11.2026 (QA-Befund, zweiter Schritt): Das 52-Wochen-Band aus unbereinigten ROIC-Kursen (K52) enthielt nach
# Aktiensplits die Kurse vor dem Split (Mitsui Kinzoku Hoch 54.900 bei Kurs 1.344,5 nach 10:1 am 29.09.2026). Die
# Erkennung ueber adj_close/close (roic.kursband) griff im Lauf vom 17.11. bei keinem Titel. Die Ergaenzungsdatei derselben
# Notierung kennt die Splits (Yahoo, Datum und Verhaeltnis) und ein split-bereinigtes Band. Liegt ein Split im Fenster,
# gilt das ROIC-Band nicht: Ersatz durch das Yahoo-Band (hoechstens 7 Tage alt, Kurs passt auf 10 %), gekennzeichnet;
# sonst bleibt das Band offen.
BAND_METHODE = "supplement_split_band_v1"
# 400 statt 365 Tage (19.11.2026): Das ROIC-Band umfasst 260 Handelstage und reicht ueber ein Kalenderjahr zurueck;
# Netflix (Split 17.11.2025) fiel am 19.11.2026 aus dem 365-Tage-Fenster und behielt das Hoch 1.157,50.
SPLIT_FENSTER_TAGE = 400
WIDERSPRUCH = 1.5


def band_nach_split(row, eingang, heute=None):
    """Prueft Splits der letzten 365 Tage; setzt 52w_high/low in Zeile und Eingang neu und gibt die Kennzeichnung zurueck
    (None ohne Split im Fenster)."""
    import datetime as _dt
    heute = heute or _dt.datetime.now(_dt.timezone.utc).date()
    s = eingang.get("_fundamental_supplement") or {}
    splits = []
    for sp in s.get("splits") or []:
        try:
            d = _dt.date.fromisoformat(str(sp.get("date"))[:10])
            r = float(sp.get("ratio"))
        except (TypeError, ValueError, AttributeError):
            continue
        if 0 <= (heute - d).days <= SPLIT_FENSTER_TAGE and r > 0 and abs(r - 1) > 1e-9:
            splits.append({"date": d.isoformat(), "ratio": r})
    m = s.get("market") or {}
    if not splits:
        return _band_widerspruch(row, eingang, m, heute)
    f = m.get("fields") or {}
    lo, hi, px = f.get("52w_low"), f.get("52w_high"), f.get("price")
    grund = None
    try:
        alter = (heute - _dt.date.fromisoformat(str(m.get("quote_at"))[:10])).days
    except (TypeError, ValueError):
        alter = None
    preis = row.get("price")
    einheit = None
    # Londoner Notierungen: Pence (GBp) gegen Pfund. Nur der exakte Faktor 100 wird umgerechnet, gekennzeichnet.
    if all(isinstance(x, (int, float)) and x > 0 for x in (lo, hi, px)) and isinstance(preis, (int, float)) and preis > 0:
        for faktor in (100.0, 0.01):
            if abs(px / preis - 1) > 0.10 and abs(px * faktor / preis - 1) <= 0.10:
                lo, hi, px, einheit = lo * faktor, hi * faktor, px * faktor, faktor
                break
    if not all(isinstance(x, (int, float)) and x > 0 for x in (lo, hi, px)) or hi < lo:
        grund = "Kein bereinigtes 52-Wochen-Band in der Ergaenzungsdatei"
    elif alter is None or alter < 0 or alter > 7:
        grund = "Bereinigtes 52-Wochen-Band aelter als 7 Tage"
    elif not (isinstance(preis, (int, float)) and preis > 0 and abs(px / preis - 1) <= 0.10):
        grund = "Kurs der Ergaenzungsdatei passt nicht zum Kurs der Zeile (Einheit oder Stand)"
    if grund:
        lo = hi = None
    for z in (row, eingang):
        z["52w_low"], z["52w_high"] = lo, hi
    return {"method": BAND_METHODE, "splits": splits, "source": None if grund else "Yahoo Finance (Ergaenzungsdatei, split-bereinigt)",
            "quote_at": None if grund else m.get("quote_at"), "unit_factor": None if grund else einheit, "reason": grund}


def _band_widerspruch(row, eingang, m, heute):
    """Ohne Split: Weichen ROIC- und Yahoo-Band (gleiche Notierung, <= 7 Tage, Kurs auf 10 %) an einem Ende um mehr als
    WIDERSPRUCH ab, gilt das engere der beiden Baender, das den Kurs enthaelt (Compass: ROIC 27-2.527 durch gemischte
    Pence/Pfund; Rose: Yahoo 0,03-3,95). Enthaelt keines den Kurs, bleibt das Band offen. Sonst keine Aenderung (None)."""
    import datetime as _dt
    f = m.get("fields") or {}
    lo, hi, preis = row.get("52w_low"), row.get("52w_high"), row.get("price")
    ylo, yhi, ypx = f.get("52w_low"), f.get("52w_high"), f.get("price")
    zahlen = (lo, hi, preis, ylo, yhi, ypx)
    if not all(isinstance(x, (int, float)) and x > 0 for x in zahlen):
        return None
    try:
        alter = (heute - _dt.date.fromisoformat(str(m.get("quote_at"))[:10])).days
    except (TypeError, ValueError):
        return None
    if alter < 0 or alter > 7:
        return None
    faktor = None
    for fk in (100.0, 0.01):
        if abs(ypx / preis - 1) > 0.10 and abs(ypx * fk / preis - 1) <= 0.10:
            ylo, yhi, ypx, faktor = ylo * fk, yhi * fk, ypx * fk, fk
            break
    if abs(ypx / preis - 1) > 0.10:
        return None
    if not (hi > WIDERSPRUCH * yhi or yhi > WIDERSPRUCH * hi or lo > WIDERSPRUCH * ylo or ylo > WIDERSPRUCH * lo):
        return None
    passt = lambda a, b: a * 0.98 <= preis <= b * 1.02
    kandidaten = [(b / a, a, b, q) for a, b, q in ((lo, hi, "roic"), (ylo, yhi, "yahoo")) if b >= a and passt(a, b)]
    if not kandidaten:
        neu, quelle, grund = (None, None), None, "ROIC- und Yahoo-Band widersprechen sich, keines enthaelt den Kurs"
    else:
        _, a, b, quelle = min(kandidaten)
        neu, grund = (a, b), None
    for z in (row, eingang):
        z["52w_low"], z["52w_high"] = neu
    return {"method": BAND_METHODE, "splits": [], "conflict": True,
            "source": {"roic": "ROIC (unbereinigte Schlusskurse)", "yahoo": "Yahoo Finance (Ergaenzungsdatei)"}.get(quelle),
            "quote_at": m.get("quote_at") if quelle == "yahoo" else None, "unit_factor": faktor if quelle == "yahoo" else None,
            "reason": grund}


def _gueltig(neu):
    return isinstance(neu, dict) and not neu.get("error") and neu.get("scanner_method") == METHODE


def _uebernehmen(r, neu):
    for k in FELDER:
        r[k] = neu.get(k)
    # Berichtswaehrung umgerechnet (EZB) oder Jahresblock uebernommen: Anzeige- und Peer-Kennzahlen der Zeile aus
    # demselben Rechenweg, sonst blieben EPS, KGV, KBV, EV/EBITDA alt (Equinor KGV 209,6, Micron EPS 7,65).
    # Auch leere Werte uebernehmen: fehlt dem Jahresblock z. B. das EPS (Costco), darf die Zeile nicht das alte
    # ROIC-EPS des Vorjahres zeigen, mit dem gar nicht gerechnet wurde (offen statt falsch).
    for k, v in (neu.get("report_converted") or {}).items():
        r[k] = v
    zeile_wie_bewertung(r, neu)


ZEILE_METHODE, ZEILE_KENNZAHLEN = "zeile_wie_bewertung_v1", (
    "gross_margin", "roe", "ev_ebitda", "pb", "net_debt_ebitda", "revenue_growth")


def zeile_wie_bewertung(r, neu):
    """Kennzahlen der Zeile aus der Bewertung (zeile_wie_bewertung_v1, seit 02.01.2027, P137).

    Eigener Fehler: eingabe() verwirft Yahoo-Werte dieser Kennzahlen (NUR_ROIC), die Zeile behielt sie ungekennzeichnet:
    201 Bruttomargen, davon 93 mit 0 % als Platzhalter, und 41 Eigenkapitalrenditen. Renditen und Nettoschulden/EBITDA
    blieben beim Jahresstand, die Bewertung rechnet mit vier Quartalen. Beides stand im Aktienvergleich und zaehlte bei den
    Vergleichsfirmen. Fehlt der Wert, bleibt er offen; der Grund steht in kennzahlen_offen."""
    z = neu.get("zeile_kennzahlen")
    if not isinstance(z, dict) or z.get("methode") != ZEILE_METHODE or not isinstance(z.get("werte"), dict):
        return
    for k in ZEILE_KENNZAHLEN:
        r[k] = z["werte"].get(k)
    r["kennzahlen_offen"] = z.get("offen") or None


MARGE_METHODE = "cashflow_marge_v1"


def cashflow_marge(r, eingang, neu):
    """Cashflow-Marge der Zeile mit demselben freien Cashflow wie die Bewertung (cashflow_marge_v1, seit 01.01.2027, P109).

    Befund 01.01.2027: precompute.py bildete sie vor der Bewertung. Bei 68 Titeln mit abgeleitetem und 32 mit berichtigtem
    Cashflow zeigte der Aktienvergleich deshalb einen anderen Wert (AEP +24 statt -14 %), und wo ROIC keinen Cashflow
    nennt, ungekennzeichnet den gehebelten 12-Monats-Wert von Yahoo. Jetzt: ROIC, berichtigt oder abgeleitet, mit Quelle;
    sonst offen. Berichtigt und abgeleitet nur bei gleichem Geschaeftsjahr und gleicher Waehrung wie der Umsatz."""
    zahl = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    umsatz, fcff, quelle = eingang.get("revenue"), eingang.get("free_cashflow"), "roic"
    for k, methode in (("capex_bericht", "capex_bericht_v1"), ("fcff_abgeleitet", "fcff_abgeleitet_v1"), ("fcff_abgleich", "fcff_abgleich_v1")):
        a = neu.get(k)
        if not isinstance(a, dict) or a.get("method") != methode:
            continue
        passt = (zahl(a.get("fcff")) and a.get("ende") and a.get("ende") == str(eingang.get("income_period") or "")[:10]
                 and a.get("waehrung") and a.get("waehrung") == eingang.get("income_currency"))
        fcff, quelle = (a["fcff"] if passt else None), methode
        break
    ok = zahl(fcff) and zahl(umsatz) and umsatz > 0
    r["fcff_margin"] = round(fcff / umsatz * 100, 1) if ok else None
    r["fcff_margin_quelle"] = {"method": MARGE_METHODE, "quelle": quelle if ok else None}


def zwei_durchgaenge(offen, rows, js, node="node", umgebung_zweit=None):
    """Beide Bewertungsdurchgaenge wie im Lauf. Rueckgabe (Ergebnis oder None, Zahl der Durchgaenge).
    umgebung_zweit: nur fuer den zweiten Durchgang (Vorwaertstest des Risikoscores rechnet mit den fertigen Peer-Zeilen)."""
    if not offen:
        return {}, 0
    ergebnis = rechnen(offen, js, node, universum=rows)
    if ergebnis is None:
        return None, 1
    vorlaeufig = []
    for r in rows:
        k = dict(r)
        neu = ergebnis.get(r["ticker"]) if r["ticker"] in offen else None
        if _gueltig(neu):
            _uebernehmen(k, neu)
        vorlaeufig.append(k)
    zweit = rechnen(offen, js, node, universum=vorlaeufig, umgebung=umgebung_zweit)
    return (zweit, 2) if zweit is not None else (ergebnis, 1)


# Probelauf-Eingaben (seit 12.12.2026, Entscheidung des Nutzers): Die Rohdaten je Titel entstehen nur im Workflow (Schluessel
# der Anbieter). Ohne sie liess sich eine Aenderung am Fair Value nicht vorher messen. Die Datei enthaelt genau das, was
# zwei_durchgaenge bekommt: die Bewertungseingaben je Titel, das Peer-Universum des ersten Durchgangs und die Zinsdatei
# (einmal statt je Titel). Kein Repo-Inhalt: Artefakt des Laufs, 30 Tage.
EINGABEN_METHODE = "bewertung_eingaben_v1"
EINGABEN_IDENT = ("listing_symbol", "isin", "currency", "security_type", "share_class")


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def eingaben_sichern(pfad, offen, rows, js=None, jetzt=None):
    """Schreibt die Eingaben von zwei_durchgaenge als gzip-JSON. Rueckgabe: Zaehler."""
    zinsen = None
    funds = {}
    for t, e in offen.items():
        e = dict(e)
        z = e.pop("_rates", None)
        if z is not None:
            zinsen = zinsen or z
            e["_rates"] = "zinsen"          # Verweis auf das eine Zinsdokument
        funds[t] = _sauber(e)
    universum = [_sauber({k: v for k, v in r.items() if k != "_ts_input"}) for r in rows]
    ident = {r["ticker"]: {k: r.get(k) for k in EINGABEN_IDENT} for r in rows if r.get("ticker") in offen}
    js_sha = None
    if js and os.path.isfile(js):
        with open(js, "rb") as fh:
            js_sha = hashlib.sha256(fh.read()).hexdigest()
    inhalt = {"funds": funds, "universum": universum, "zinsen": _sauber(zinsen)}
    doc = {"schema": 1, "method": EINGABEN_METHODE,
           "generatedAt": (jetzt or dt.datetime.now(dt.timezone.utc)).isoformat(timespec="seconds"),
           "scanner_method": METHODE, "scanner_sha256": js_sha, "inputIdentity": ident,
           "sha256": _sha(inhalt), "zahl": {"funds": len(funds), "universum": len(universum)}, **inhalt}
    os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
    with gzip.open(pfad, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, allow_nan=False)
    return {"funds": len(funds), "universum": len(universum), "bytes": os.path.getsize(pfad)}


def eingaben_laden(pfad):
    """Liest und prueft eine Eingabendatei. Rueckgabe (offen, universum, doc); ValueError bei Schema, Methode oder Pruefsumme."""
    with gzip.open(pfad, "rt", encoding="utf-8") as fh:
        doc = json.load(fh)
    if doc.get("schema") != 1 or doc.get("method") != EINGABEN_METHODE:
        raise ValueError("unbekanntes Format oder andere Methode")
    inhalt = {"funds": doc.get("funds"), "universum": doc.get("universum"), "zinsen": doc.get("zinsen")}
    if _sha(inhalt) != doc.get("sha256"):
        raise ValueError("Pruefsumme passt nicht")
    offen = {}
    for t, e in (doc["funds"] or {}).items():
        e = dict(e)
        if e.get("_rates") == "zinsen":
            e["_rates"] = doc.get("zinsen")
        offen[t] = e
    return offen, doc["universum"] or [], doc


PROBE_FELDER = ("playbook", "fair_value", "upside", "fv_confidence", "fv_reliable", "kauf_urteil", "fv_streuung")


def probelauf(pfad, js_alt, js_neu, node="node"):
    """Rechnet dieselben Eingaben mit zwei Builds. Rueckgabe {ticker: {feld: [alt, neu]}} nur fuer abweichende Titel und Zaehler."""
    offen, universum, doc = eingaben_laden(pfad)
    alt, _ = zwei_durchgaenge(offen, [dict(r) for r in universum], js_alt, node)
    neu, _ = zwei_durchgaenge(offen, [dict(r) for r in universum], js_neu, node)
    if alt is None or neu is None:
        raise RuntimeError("Bewertung ausgefallen (alt %s, neu %s)" % (alt is None, neu is None))
    diff = {}
    for t in offen:
        a, n = alt.get(t) or {}, neu.get(t) or {}
        d = {f: [a.get(f), n.get(f)] for f in PROBE_FELDER if a.get(f) != n.get(f)}
        if d:
            diff[t] = d
    return {"eingaben": {"generatedAt": doc.get("generatedAt"), "sha256": doc.get("sha256"), "titel": len(offen)},
            "abweichend": len(diff), "titel": diff}


def anwenden(rows, js=None, node="node", risiko=None, ordner=None, zins=None):
    """Ersetzt in frisch gescannten Zeilen (mit _ts_input) die Bewertungsfelder durch die TS-Werte."""
    js = js if js is not None else os.environ.get("SCANNER_EVAL_JS")
    if risiko is None:
        risiko = risikodaten() if any(isinstance(r.get("_ts_input"), dict) for r in rows) else {}
    zinsdaten = zins if zins is not None else (zinsen() if any(isinstance(r.get("_ts_input"), dict) for r in rows) else None)
    offen = {}
    for r in rows:
        if isinstance(r.get("_ts_input"), dict):
            eingang = r.pop("_ts_input")
            eingang.update(_sauber(risiko.get(r.get("listing_symbol")) or {}))
            eingang.update(_sauber(ersatzdaten(r, ordner)))
            r["52w_band"] = band_nach_split(r, eingang)
            if zinsdaten:
                eingang["_rates"] = zinsdaten
            offen[r["ticker"]] = eingang
    # Eingaben fuer spaetere Probelaeufe sichern (bewertung_eingaben_v1, seit 12.12.2026): nur mit BEWERTUNG_EINGABEN, nie
    # mit Wirkung auf den Lauf. Der Workflow laedt die Datei als Artefakt hoch (30 Tage), nicht ins Repo.
    ziel = os.environ.get("BEWERTUNG_EINGABEN")
    if ziel and offen:
        try:
            stat_sich = eingaben_sichern(ziel, offen, rows, js)
        except Exception as e:  # noqa: BLE001 - Sicherung darf den Lauf nie stoeren
            stat_sich = {"fehler": type(e).__name__}
    else:
        stat_sich = None
    # Zwei Durchgaenge (seit 17.11.2026): Die Peers waehlt der App-Code aus den Zeilen dieses Laufs. Frisch gescannte
    # Zeilen tragen die App-Felder (value_inputs, gepruefter Konsens, umgerechnete Kennzahlen) aber erst nach der
    # Bewertung; im ersten Durchgang fehlen sie allen Peers (Lauf 17.11.: 1.341 von 1.341 frisch), Forward-KGV, PEG und
    # FCF-Rendite liefen deshalb nur auf der festen Skala, waehrend die App gegen Peers des fertigen Universums rechnet.
    # Der zweite Durchgang rechnet mit Peer-Zeilen in dem Stand, den die App spaeter liest.
    # Vorwaertstest des Risikoscores (risiko_vorwaerts_v1, seit 21.12.2026, P22): nur mit RISIKO_VORWAERTS=1 (Workflow
    # precompute-3tage). Der zweite Durchgang rechnet zusaetzlich riskConstruct; die Bewertungsfelder bleiben unberuehrt.
    daten = os.path.join(os.path.dirname(os.path.abspath(__file__)), "daten")
    vorwaerts = os.environ.get("RISIKO_VORWAERTS") == "1"
    ergebnis, durchgaenge = zwei_durchgaenge(offen, rows, js, node, {"RISK_FORWARD_DATA": daten} if vorwaerts else None)
    stat = {"ts": 0, "python_v1": 0, "fehler": 0, "ausfall": ergebnis is None, "durchgaenge": durchgaenge}
    if stat_sich is not None:
        stat["eingaben_gesichert"] = stat_sich
    if vorwaerts:
        stat["risiko_vorwaerts"] = _vorwaerts_schreiben(rows, ergebnis if durchgaenge == 2 else None, daten)
    for r in rows:
        if r["ticker"] not in offen:
            continue
        neu = (ergebnis or {}).get(r["ticker"])
        if _gueltig(neu):
            _uebernehmen(r, neu)
            cashflow_marge(r, offen[r["ticker"]], neu)
            # Gesperrte Bewertung: Rohwerte und Herkunft mitschreiben, damit die Ursache ohne neuen Abruf klar wird.
            if r.get("kauf_urteil") == "Daten prüfen":
                r["valuation_check_inputs"] = offen[r["ticker"]].get("_pruef_eingang") or {}
            else:
                r.pop("valuation_check_inputs", None)
            stat["ts"] += 1
        else:
            r["scanner_method"] = ALT
            stat["fehler" if isinstance(neu, dict) else "python_v1"] += 1
    return stat


PROBE_ZEIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "risk_precompute", "probe_zeit.mjs")


def _vorwaerts_schreiben(rows, ergebnis, daten, jetzt=None):
    """Tagesstand des Vorwaertstests; ein Fehler darf den Bewertungslauf nie stoeren."""
    if not ergebnis:
        return {"zustand": "kein_zweiter_durchgang"}
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "risk_precompute"))
        import risiko_vorwaerts
        stand = risiko_vorwaerts.stand_bauen(rows, ergebnis, jetzt or dt.datetime.now(dt.timezone.utc), os.environ.get("GITHUB_SHA"))
        ordner = os.environ.get("RISIKO_VORWAERTS_ORDNER") or os.path.join(daten, "risiko_vorwaerts")
        return {**risiko_vorwaerts.schreiben(ordner, stand), "abgelehnt": stand["zusammenfassung"]["abgelehnt"]}
    except Exception as e:  # noqa: BLE001
        return {"zustand": "fehler", "fehler": type(e).__name__}


def probe_node(jetzt=None, node="node"):
    """Node-Aufruf für Probeläufe. Mit jetzt (ISO-Zeit) rechnet der Scanner mit dieser Uhrzeit (probe_zeit_v1, seit 21.12.2026,
    P42). Für Absolutwerte die Exportzeit der Eingaben (generatedAt) nehmen; für alt gegen neu genügt eine gemeinsame Zeit."""
    if jetzt is None:
        return node
    if not jetzt:
        raise ValueError("--jetzt ohne Zeit")
    dt.datetime.fromisoformat(str(jetzt).replace("Z", "+00:00"))   # ValueError bei ungültiger Zeit
    os.environ["PROBE_JETZT"] = str(jetzt)
    return [node, "--import", PROBE_ZEIT]


if __name__ == "__main__":
    import sys
    argv = list(sys.argv)
    jetzt = None
    if "--jetzt" in argv:
        i = argv.index("--jetzt")
        jetzt = argv[i + 1] if i + 1 < len(argv) else ""
        del argv[i:i + 2]
    if len(argv) == 6 and argv[1] == "probelauf":
        # python ts_bewertung.py probelauf <eingaben.json.gz> <scanner_alt.mjs> <scanner_neu.mjs> <ergebnis.json> [--jetzt ISO-Zeit]
        erg = probelauf(argv[2], argv[3], argv[4], node=probe_node(jetzt))
        erg["eingaben"]["jetzt"] = jetzt
        with open(argv[5], "w", encoding="utf-8") as fh:
            json.dump(erg, fh, ensure_ascii=False, indent=1)
        print(json.dumps({k: erg[k] for k in ("eingaben", "abweichend")}, ensure_ascii=False))
    else:
        print("Aufruf: python ts_bewertung.py probelauf <eingaben.json.gz> <scanner_alt.mjs> <scanner_neu.mjs> <ergebnis.json> [--jetzt ISO-Zeit]")
        sys.exit(2)
