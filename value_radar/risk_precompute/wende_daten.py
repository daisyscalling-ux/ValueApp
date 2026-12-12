"""Datengrundlage fuer den Wende-Radar (wende_daten_v4, seit 12.12.2026; Entscheidung des Nutzers: erst messen, dann bauen).

v1 holte Quartale von ROIC; ROIC lehnte den Quartals-Endpunkt am 11.12.2026 mit HTTP 402 ab (nicht im Tarif) und wird
nicht erneut angefragt. Seit v2 (Entscheidung des Nutzers): Quartale aus SEC companyfacts (10-Q/10-K, US-GAAP) fuer
US-Titel mit eindeutiger CIK, mit echtem Einreichungsdatum je Zahl. Seit v3: Auch ROIC stock-prices lehnte am 11.12.2026
mit HTTP 402 ab und wird fuer Kurse nicht mehr angefragt. Tageskurse kommen aus der Yahoo-Chart-Schnittstelle, derselben
Quelle, aus der Universum (price_source yfinance) und Risikoscore ihre Kurse beziehen; adjclose (Dividenden und Splits
bereinigt), Symbol und Waehrung muessen zur Notierung passen, sonst wird die Kursreihe verworfen.
Seit v4 (Entscheidung des Nutzers vom 12.12.2026, "laenger messen"): bis zu 72 Quartale (SEC-XBRL beginnt 2009-2011) und
16 Jahre Kurse, damit die Entwicklung mehrere Zyklen abdeckt. Titel ohne US-GAAP-Quartale (Auslandsemittenten mit 20-F)
scheitern in der Stufe sec, bevor Kurse geholt werden (v3 schrieb sie faelschlich der Stufe kurse zu).

Je Quartal gilt der ZUERST eingereichte Wert (Stand der damaligen Veroeffentlichung) mit Einreichungsdatum und Accession.
Q4 ist bei der SEC nicht einzeln ausgewiesen: Geschaeftsjahr minus die drei Einzelquartale desselben Jahres, gekennzeichnet
(q4_abgeleitet), eingereicht mit dem Jahresbericht; EPS fuer Q4 bleibt offen. Kein Feld wird zu 0 aufgefuellt.
Aendert keine Bewertung und keinen Score.
"""
import datetime as dt, gzip, hashlib, json, math, os, re, time, urllib.error, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path
from roic_risk_annual import identity, safe_error
from news_identity import valid_isin
from market_priority import fetch_priority
from yahoo_sector import recent

METHODE = "wende_daten_v4"
QUARTALE = 72
KURS_JAHRE = 16
ERNEUERN_TAGE = 30
QUARTALS_FORMEN = {"10-Q", "10-Q/A"}
JAHRES_FORMEN = {"10-K", "10-K/A"}
# Zielfeld: US-GAAP-Konzepte in Rangfolge; je Quartal gilt das erste Konzept mit Wert, das Konzept wird mitgeschrieben.
KONZEPTE = {
    "revenue": ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax"),
    "gross_profit": ("GrossProfit",),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income": ("NetIncomeLoss",),
    "eps_diluted": ("EarningsPerShareDiluted",),
}
EINHEIT = {"eps_diluted": "USD/shares"}
EIGENE_FEHLER = {"cik_mismatch", "empty_statement_values", "response_too_large", "price_symbol_unsupported",
                 "price_identity_mismatch", "price_response_invalid"}
US_BOERSEN = {"NYSE", "NASDAQ", "NYSEAMERICAN", "AMEX", "NYSEARCA", "BATS", "CBOE"}
QUARTAL_TAGE = (80, 100)
JAHR_TAGE = (350, 380)


def zahl(v):
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _fakten(facts, konzept, einheit, heute):
    """Gepruefte Fakten eines Konzepts: Datum, Form, Accession, endlicher Wert, eingereicht nach Periodenende."""
    out = []
    for f in facts.get("us-gaap", {}).get(konzept, {}).get("units", {}).get(einheit, []):
        try:
            ende = dt.date.fromisoformat(f["end"]); start = dt.date.fromisoformat(f["start"])
            filed = dt.date.fromisoformat(f["filed"])
        except (KeyError, TypeError, ValueError):
            continue
        v = zahl(f.get("val"))
        if v is None or not (ende <= filed <= heute) or not re.fullmatch(r"\d{10}-\d{2}-\d{6}", str(f.get("accn", ""))):
            continue
        if f.get("form") not in QUARTALS_FORMEN | JAHRES_FORMEN:
            continue
        out.append({"start": start, "end": ende, "filed": filed, "accn": f["accn"], "form": f["form"], "val": v, "tage": (ende - start).days})
    return out


def _erste(fakten, lo, hi):
    """Je Periodenende (und Start) der zuerst eingereichte Wert mit passender Dauer. Zwei verschiedene Werte am selben
    ersten Einreichungstag sind ein Widerspruch: Periode verworfen."""
    gruppen = {}
    for f in fakten:
        if lo <= f["tage"] <= hi:
            gruppen.setdefault((f["start"], f["end"]), []).append(f)
    out = {}
    for (start, ende), fs in gruppen.items():
        erst = min(f["filed"] for f in fs)
        werte = {f["val"] for f in fs if f["filed"] == erst}
        if len(werte) != 1:
            continue
        f = min((f for f in fs if f["filed"] == erst), key=lambda f: f["accn"])
        out[(start, ende)] = f
    return out


def sec_quartale(data, cik, heute):
    """SEC companyfacts -> Quartale, neuestes zuerst (hoechstens QUARTALE). Wirft cik_mismatch bei fremder CIK."""
    if str(data.get("cik", "")).lstrip("0") != str(cik).lstrip("0"):
        raise ValueError("cik_mismatch")
    facts = data.get("facts") or {}
    zeilen = {}
    for feld, konzepte in KONZEPTE.items():
        einheit = EINHEIT.get(feld, "USD")
        for konzept in konzepte:
            fakten = _fakten(facts, konzept, einheit, heute)
            quartal = _erste(fakten, *QUARTAL_TAGE)
            for (start, ende), f in quartal.items():
                z = zeilen.setdefault(ende, {"end": ende.isoformat(), "start": start.isoformat(), "q4_abgeleitet": False, "werte": {}})
                if feld not in z["werte"] and z["start"] == start.isoformat():
                    z["werte"][feld] = (f["val"], konzept, f["filed"], f["accn"], f["form"])
            if feld == "eps_diluted":
                continue
            # Q4 = Geschaeftsjahr minus drei Einzelquartale im selben Jahr (alle mit demselben Konzept).
            for (start, ende), j in _erste(fakten, *JAHR_TAGE).items():
                drei = sorted((q for (qs, qe), q in quartal.items() if start <= qs and qe < ende), key=lambda q: q["end"])
                if len(drei) != 3 or drei[0]["start"] != start:
                    continue
                q4_start = drei[-1]["end"] + dt.timedelta(days=1)
                if not (QUARTAL_TAGE[0] <= (ende - q4_start).days + 1 <= QUARTAL_TAGE[1]):
                    continue
                z = zeilen.setdefault(ende, {"end": ende.isoformat(), "start": q4_start.isoformat(), "q4_abgeleitet": True, "werte": {}})
                if z["q4_abgeleitet"] and feld not in z["werte"]:
                    z["werte"][feld] = (j["val"] - sum(q["val"] for q in drei), konzept, max(j["filed"], drei[-1]["filed"]), j["accn"], j["form"])
    out = []
    for ende in sorted(zeilen, reverse=True)[:QUARTALE]:
        z = zeilen[ende]
        w = z.pop("werte")
        if "revenue" not in w and "operating_income" not in w and "net_income" not in w:
            continue
        z["filed"] = max(v[2] for v in w.values()).isoformat()
        for feld in KONZEPTE:
            v = w.get(feld)
            z[feld] = round(v[0], 6) if v else None
            if v:
                z[feld + "_quelle"] = {"concept": v[1], "filed": v[2].isoformat(), "accession": v[3], "form": v[4]}
        out.append(z)
    return out


def yahoo_symbol(listing_symbol):
    """NYSE:BRK.B -> BRK-B. Nur US-Boersen; sonst None (keine Kursreihe statt einer fremden)."""
    boerse, _, ticker = str(listing_symbol).partition(":")
    if boerse not in US_BOERSEN or not re.fullmatch(r"[A-Z0-9.]{1,10}", ticker):
        return None
    return ticker.replace(".", "-")


def yahoo_reihen(data, ysym, waehrung):
    """Yahoo-Chart-Antwort -> [{date, adj_close}] in Boersenortszeit. Symbol, Waehrung und Wertpapierart muessen passen."""
    res = ((data or {}).get("chart") or {}).get("result") or []
    if len(res) != 1 or not isinstance(res[0], dict):
        raise ValueError("price_response_invalid")
    meta = res[0].get("meta") or {}
    if meta.get("symbol") != ysym or meta.get("currency") != waehrung or meta.get("instrumentType") != "EQUITY":
        raise ValueError("price_identity_mismatch")
    off = meta.get("gmtoffset")
    if isinstance(off, bool) or not isinstance(off, int) or abs(off) > 14 * 3600:
        raise ValueError("price_response_invalid")
    zeiten = res[0].get("timestamp") or []
    adj = (((res[0].get("indicators") or {}).get("adjclose") or [{}])[0] or {}).get("adjclose") or []
    if len(zeiten) != len(adj):
        raise ValueError("price_response_invalid")
    out = []
    for t, k in zip(zeiten, adj):
        if isinstance(t, bool) or not isinstance(t, int):
            continue
        out.append({"date": dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date().isoformat(), "adj_close": k})
    return out


def wochenkurse(reihen, symbol):
    """Tageskurse -> letzter adj_close je ISO-Woche, aelteste zuerst. Nur positive, endliche Werte; fremdes Symbol verworfen."""
    tage = {}
    for r in reihen or []:
        if not isinstance(r, dict) or (r.get("symbol") not in (None, symbol)):
            continue
        try:
            d = dt.date.fromisoformat(str(r.get("date"))[:10])
        except ValueError:
            continue
        k = zahl(r.get("adj_close"))
        if k is None or k <= 0:
            continue
        tage[d] = k
    woche = {}
    for d in sorted(tage):
        woche[d.isocalendar()[:2]] = (d.isoformat(), round(tage[d], 6))
    return [list(v) for _, v in sorted(woche.items())]


def run(universe, coverage, state, listing_map, fetch_facts, fetch_prices, now=None, budget=3300, checkpoint=None):
    """listing_map: SEC-Notierung (BOERSE:TICKER) -> CIK. Kandidaten: gepruefte Identitaet, eindeutige CIK, die zur CIK im
    Universum passt (sonst cik_conflict). Fehler halten die Stufe fest (sec oder kurse)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    start = time.monotonic()
    counts, rows, doppelt = Counter(), {}, set()
    if state and (state.get("schema") != 1 or state.get("method") != METHODE):
        state = None
        counts["cacheReset"] += 1
    state = state or {"schema": 1, "method": METHODE, "stocks": {}, "attempts": {}}
    for row in universe.get("kandidaten", []):
        s = row.get("listing_symbol")
        if s in rows:
            doppelt.add(s)
        rows[s] = row
    geprueft = {r["symbol"] for r in coverage.get("stocks", []) if r.get("domains", {}).get("identity", {}).get("state") == "available"}
    if not recent(coverage.get("generatedAt"), now, 2):
        state["report"] = {"stopped": "coverage_missing_or_stale"}
        return state
    kandidaten = []
    for s, row in rows.items():
        if (s in doppelt or s not in geprueft or not valid_isin(row.get("isin"))
                or row.get("listing_reference_status") in ("expired", "input_mismatch")
                or not re.fullmatch("[A-Z0-9._-]+:[A-Z0-9._-]+", str(s))):
            counts["identityBlocked"] += 1
            continue
        cik = listing_map.get(s)
        if not str(cik or "").isdigit():
            counts["secMappingMissing"] += 1
            continue
        if row.get("cik") and str(row["cik"]).lstrip("0") != str(cik).lstrip("0"):
            counts["cikConflict"] += 1
            continue
        ident = {**identity(row), "cik": str(cik).lstrip("0")}
        alt = state["stocks"].get(s, {})
        if alt and alt.get("inputIdentity") != ident:
            state["stocks"].pop(s, None)
            alt = {}
            counts["identityChanged"] += 1
        versuch = state["attempts"].get(s, {})
        if alt and recent(alt.get("retrievedAt"), now, ERNEUERN_TAGE):
            counts["cached"] += 1
            continue
        if versuch.get("error") and versuch.get("inputIdentity") == ident and recent(
                versuch.get("at"), now, 7 if versuch["error"] in ("http_401", "http_402", "http_403") else min(7, 2 ** min(versuch.get("failures", 0), 3))):
            counts["cooldown"] += 1
            continue
        kandidaten.append((row, ident))
    kandidaten.sort(key=lambda t: fetch_priority(t[0]["listing_symbol"], state["attempts"].get(t[0]["listing_symbol"], {}).get("at"), now))
    von = (now.date() - dt.timedelta(days=int(KURS_JAHRE * 365.25))).isoformat()
    for row, ident in kandidaten:
        if time.monotonic() - start >= budget:
            counts["budgetReached"] += 1
            break
        s = row["listing_symbol"]
        alt_versuch = state["attempts"].get(s, {})
        versuch = {"at": now.isoformat(), "inputIdentity": ident}
        counts["attempted"] += 1
        stufe = "sec"
        try:
            roh = fetch_facts(ident["cik"])
            q = sec_quartale(roh, ident["cik"], now.date())
            sha_sec = hashlib.sha256(json.dumps(roh, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            del roh
            if not q:
                raise ValueError("empty_statement_values")
            stufe = "kurse"
            roh_k = fetch_prices(s, ident.get("currency"), von, now.date().isoformat())
            w = wochenkurse(roh_k, s)
            state["stocks"][s] = {"inputIdentity": ident, "retrievedAt": now.isoformat(),
                                  "sha256": {"sec": sha_sec, "kurse": hashlib.sha256(json.dumps(roh_k, sort_keys=True).encode()).hexdigest()},
                                  "source": {"quartale": f"SEC companyfacts CIK{int(ident['cik']):010d} (10-Q/10-K, US-GAAP, erster Einreichungsstand)",
                                             "quartale_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(ident['cik']):010d}.json",
                                             "kurse": "Yahoo chart (adjclose, Dividenden und Splits bereinigt, letzter Handelstag je ISO-Woche)"},
                                  "quarters": q, "weeklyPrices": w}
            counts["updated"] += 1
            counts["quarters"] += len(q)
            counts["q4Derived"] += sum(1 for z in q if z["q4_abgeleitet"])
            if len(q) < 12:
                counts["shortQuarterHistory"] += 1
            if len(w) < 52 * 3:
                counts["shortPriceHistory"] += 1
        except Exception as e:
            fehler = str(e) if isinstance(e, ValueError) and str(e) in EIGENE_FEHLER else safe_error(e)
            versuch.update(error=fehler, stage=stufe, failures=min(7, alt_versuch.get("failures", 0) + 1))
            counts[stufe + ":" + fehler] += 1
        state["attempts"][s] = versuch
        state["generatedAt"] = now.isoformat()
        state["report"] = dict(counts)
        if checkpoint and counts["attempted"] % 25 == 0:
            checkpoint(state)
        if versuch.get("error") in ("http_401", "http_402", "http_403", "http_429"):
            counts["stoppedAt:" + versuch["stage"]] += 1
            break
    counts["remainingCandidates"] = len(kandidaten) - counts["attempted"]
    state.update(generatedAt=now.isoformat(), report=dict(counts))
    return state


def speichern(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True).encode())
    tmp.replace(path)


def lesen(path):
    path = Path(path)
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def main():
    folder = Path(os.getenv("RISK_DATA_DIR", str(Path(__file__).resolve().parents[1] / "daten")))
    ziel = folder / "wende" / "wende_daten.json.gz"
    ua = os.getenv("SEC_USER_AGENT", "")
    if not ua:
        print("Wende-Daten: SEC-Kontakt fehlt; Bestand bleibt.")
        return
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fundamental_export"))
    from reference_data import fetch_sec_listings
    listings = fetch_sec_listings(ua)
    zuletzt = {"sec": 0.0, "yahoo": 0.0}

    def warten(quelle, abstand):
        time.sleep(max(0, abstand - (time.monotonic() - zuletzt[quelle])))
        zuletzt[quelle] = time.monotonic()

    def facts(cik):
        warten("sec", .6)  # SEC: hoechstens 10 Anfragen je Sekunde; wir bleiben deutlich darunter
        req = urllib.request.Request(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json",
                                     headers={"User-Agent": ua, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(40000001)
        if len(raw) > 40000000:
            raise ValueError("response_too_large")
        return json.loads(raw)

    def kurse(s, waehrung, von, bis):
        # Ein Abruf je Titel, Tageskurse ueber KURS_JAHRE Jahre; hoechstens eine Anfrage je Sekunde.
        ysym = yahoo_symbol(s)
        if not ysym:
            raise ValueError("price_symbol_unsupported")
        warten("yahoo", 1.0)
        p1 = int(dt.datetime.fromisoformat(von).replace(tzinfo=dt.timezone.utc).timestamp())
        p2 = int((dt.datetime.fromisoformat(bis) + dt.timedelta(days=1)).replace(tzinfo=dt.timezone.utc).timestamp())
        url = "https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(ysym) + "?" + urllib.parse.urlencode(
            {"period1": p1, "period2": p2, "interval": "1d", "events": "div,split"})
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read(8000001)
        if len(raw) > 8000000:
            raise ValueError("response_too_large")
        return yahoo_reihen(json.loads(raw), ysym, waehrung)

    def lies(name):
        p = folder / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    budget = min(3300, max(0, int(os.getenv("WENDE_DATEN_BUDGET_S", "3300"))))
    ergebnis = run(lies("cf_universum.json"), lies("cf_risk_coverage.json"), lesen(ziel), listings, facts, kurse,
                   budget=budget, checkpoint=lambda s: speichern(ziel, s))
    speichern(ziel, ergebnis)
    print(json.dumps(ergebnis["report"]))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("\n## Wende-Radar: SEC-Quartale und Wochenkurse\n\n```json\n" + json.dumps(ergebnis["report"]) + "\n```\n")


if __name__ == "__main__":
    main()
