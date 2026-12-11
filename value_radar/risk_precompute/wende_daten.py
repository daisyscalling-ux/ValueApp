"""Datengrundlage fuer den Wende-Radar (wende_daten_v1, seit 11.12.2026, Entscheidung des Nutzers: erst messen, dann bauen).

Je Titel des Universums aus ROIC v3: bis zu 24 Quartals-GuVs und Wochenschlusskurse (adj_close, letzter Handelstag je
ISO-Woche) ueber rund sechs Jahre. Nur fuer den Backtest und spaeter den Radar; aendert keine Bewertung, keinen Score.

Regeln wie history_backfill.py: Identitaet aus dem Universum (listing_symbol, isin, currency, security_type, share_class),
nur Titel mit gepruefter Identitaet in cf_risk_coverage.json, Datensatz verworfen bei fremdem Symbol, umgerechneter
Waehrung (fx_applied) oder widerspruechlichen Perioden. Fortsetzbar mit Zeitbudget; Erneuerung nach 30 Tagen; Fehler mit
Abkuehlzeit. Je Titel sha256 der Rohantworten. Kein Feld wird zu 0 aufgefuellt.

Grenzen (siehe WENDE_RADAR.md): ROIC liefert kein Veroeffentlichungsdatum je Quartal; der Backtest rechnet mit
festem Verzug nach Periodenende. Das Universum ist das heutige (Ueberlebende), nicht das historische.
"""
import datetime as dt, gzip, hashlib, json, math, os, re, time, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path
from roic_risk_annual import identity, safe_error
from news_identity import valid_isin
from market_priority import fetch_priority
from yahoo_sector import recent

METHODE = "wende_daten_v1"
QUARTALE = 24
KURS_JAHRE = 6
ERNEUERN_TAGE = 30
FELDER = {  # Zielfeld: ROIC-Felder in Reihenfolge
    "revenue": ("is_sales_revenue_turnover", "is_sales_and_services_revenues"),
    "gross_profit": ("is_gross_profit",),
    "operating_income": ("is_oper_income",),
    "ebitda": ("ebitda",),
    "net_income": ("is_net_income",),
    "eps": ("eps",),
    "diluted_shares": ("is_sh_for_diluted_eps",),
}
# Moegliche Veroeffentlichungsfelder: werden mitgeschrieben, falls ROIC sie liefert (bisher nicht dokumentiert).
DATUMSFELDER = ("filing_date", "report_date", "published_at", "publish_date", "release_date", "accepted_date")


def zahl(v):
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def quartale(payload, symbol):
    """Quartalszeilen pruefen und normalisieren, neueste zuerst. Fremdes Symbol, Jahreszeilen, fx_applied und Zeilen
    ohne Periodenende werden verworfen; zwei verschiedene Zeilen fuer dasselbe Periodenende sind ein Fehler."""
    data = payload.get("data") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        raise ValueError("invalid_schema")
    out = {}
    for r in data:
        if not isinstance(r, dict) or r.get("symbol") != symbol:
            continue
        if r.get("period_type") not in ("quarterly", "quarter"):
            continue
        if r.get("fx_applied") is not False or not re.fullmatch("[A-Z]{3}", str(r.get("currency") or "")):
            continue
        try:
            ende = dt.date.fromisoformat(str(r.get("period_end_date"))[:10]).isoformat()
        except ValueError:
            continue
        zeile = {"end": ende, "fiscal_year": r.get("fiscal_year"), "fiscal_quarter": r.get("fiscal_quarter"),
                 "currency": r["currency"]}
        for ziel, quellen in FELDER.items():
            zeile[ziel] = next((zahl(r.get(q)) for q in quellen if zahl(r.get(q)) is not None), None)
        for f in DATUMSFELDER:
            if r.get(f):
                zeile[f] = str(r[f])[:10]
        if ende in out and out[ende] != zeile:
            raise ValueError("conflicting_statement_period")
        out[ende] = zeile
    zeilen = sorted(out.values(), key=lambda z: z["end"], reverse=True)[:QUARTALE]
    waehrungen = {z["currency"] for z in zeilen}
    if len(waehrungen) > 1:
        raise ValueError("currency_changed")
    return zeilen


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


def run(universe, coverage, state, fetch_income, fetch_prices, now=None, budget=3300, checkpoint=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    start = time.monotonic()
    if state and (state.get("schema") != 1 or state.get("method") != METHODE):
        raise ValueError("unsupported_cache")
    state = state or {"schema": 1, "method": METHODE, "stocks": {}, "attempts": {}}
    counts, rows, doppelt = Counter(), {}, set()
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
        alt = state["stocks"].get(s, {})
        if alt and alt.get("inputIdentity") != identity(row):
            state["stocks"].pop(s, None)
            alt = {}
            counts["identityChanged"] += 1
        versuch = state["attempts"].get(s, {})
        if alt and recent(alt.get("retrievedAt"), now, ERNEUERN_TAGE):
            counts["cached"] += 1
            continue
        if versuch.get("error") and versuch.get("inputIdentity") == identity(row) and recent(
                versuch.get("at"), now, 7 if versuch["error"] in ("http_401", "http_402", "http_403") else min(7, 2 ** min(versuch.get("failures", 0), 3))):
            counts["cooldown"] += 1
            continue
        kandidaten.append(row)
    kandidaten.sort(key=lambda r: fetch_priority(r["listing_symbol"], state["attempts"].get(r["listing_symbol"], {}).get("at"), now))
    von = (now.date() - dt.timedelta(days=int(KURS_JAHRE * 365.25))).isoformat()
    for row in kandidaten:
        if time.monotonic() - start >= budget:
            counts["budgetReached"] += 1
            break
        s = row["listing_symbol"]
        alt_versuch = state["attempts"].get(s, {})
        versuch = {"at": now.isoformat(), "inputIdentity": identity(row)}
        counts["attempted"] += 1
        try:
            roh_q = fetch_income(s)
            q = quartale(roh_q, s)
            roh_k = fetch_prices(s, von, now.date().isoformat())
            w = wochenkurse(roh_k, s)
            if not q and not w:
                raise ValueError("empty_statement_values")
            sha = hashlib.sha256(json.dumps([roh_q, roh_k], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            state["stocks"][s] = {"inputIdentity": identity(row), "retrievedAt": now.isoformat(), "sha256": sha,
                                  "source": "ROIC v3 income-statement (quarterly), stock-prices (adj_close)",
                                  "quarters": q, "weeklyPrices": w, "pointInTimeUsable": False}
            counts["updated"] += 1
            counts["quarters"] += len(q)
            if len(q) < 12:
                counts["shortQuarterHistory"] += 1
            if len(w) < 52 * 3:
                counts["shortPriceHistory"] += 1
        except Exception as e:
            versuch.update(error=safe_error(e) if not (isinstance(e, ValueError) and str(e) == "currency_changed") else "currency_changed",
                           failures=min(7, alt_versuch.get("failures", 0) + 1))
            counts[versuch["error"]] += 1
        state["attempts"][s] = versuch
        state["generatedAt"] = now.isoformat()
        state["report"] = dict(counts)
        if checkpoint and counts["attempted"] % 25 == 0:
            checkpoint(state)
        if versuch.get("error") in ("http_401", "http_402", "http_403", "http_429"):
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
    key = os.getenv("ROIC_API_KEY")
    if not key:
        print("Wende-Daten: ROIC-Schluessel fehlt; Bestand bleibt.")
        return
    zuletzt = [0.0]

    def holen(pfad, params, timeout=15):
        time.sleep(max(0, .3 - (time.monotonic() - zuletzt[0])))
        zuletzt[0] = time.monotonic()
        url = "https://api.roic.ai/v3.0.0/" + pfad + "?" + urllib.parse.urlencode({**params, "apikey": key})
        req = urllib.request.Request(url, headers={"User-Agent": "value-radar", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(8000001)
        if len(raw) > 8000000:
            raise ValueError("response_too_large")
        return json.loads(raw)

    def income(s):
        return holen("fundamental/income-statement/" + urllib.parse.quote(s, safe=":"),
                     {"period_type": "quarterly", "order": "desc", "limit": QUARTALE})

    def kurse(s, von, bis):
        # ROIC liefert hoechstens 1000 Kurse je Abruf: in Bloecken von drei Jahren.
        out, a = [], dt.date.fromisoformat(von)
        ende = dt.date.fromisoformat(bis)
        while a <= ende:
            b = min(a + dt.timedelta(days=3 * 365), ende + dt.timedelta(days=1))
            d = holen("stock-prices/" + urllib.parse.quote(s, safe=":"),
                      {"limit": 1000, "order": "asc", "date.gte": a.isoformat(), "date.lt": b.isoformat()})
            reihen = d if isinstance(d, list) else (d or {}).get("data")
            out.extend(reihen if isinstance(reihen, list) else [])
            a = b
        return out

    def lies(name):
        p = folder / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    budget = min(3300, max(0, int(os.getenv("WENDE_DATEN_BUDGET_S", "3300"))))
    ergebnis = run(lies("cf_universum.json"), lies("cf_risk_coverage.json"), lesen(ziel), income, kurse,
                   budget=budget, checkpoint=lambda s: speichern(ziel, s))
    speichern(ziel, ergebnis)
    print(json.dumps(ergebnis["report"]))
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("\n## Wende-Radar: Quartale und Wochenkurse\n\n```json\n" + json.dumps(ergebnis["report"]) + "\n```\n")


if __name__ == "__main__":
    main()
