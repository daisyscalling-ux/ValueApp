import datetime as dt, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.dirname(__file__))
import wende_daten as W

NOW = dt.datetime(2026, 12, 12, 12, tzinfo=dt.timezone.utc)
ROW = {"listing_symbol": "NASDAQ:MU", "ticker": "MU", "isin": "US5951121038", "currency": "USD", "security_type": "stock", "share_class": None, "cik": "723125"}
COV = {"generatedAt": NOW.isoformat(), "stocks": [{"symbol": "NASDAQ:MU", "domains": {"identity": {"state": "available"}}}]}
MAP = {"NASDAQ:MU": "723125"}
kopie = lambda x: json.loads(json.dumps(x))


def f(start, end, filed, val, form="10-Q", accn="0000723125-25-000001"):
    return {"start": start, "end": end, "filed": filed, "val": val, "form": form, "accn": accn}


def facts(cik="723125", **extra):
    # Geschaeftsjahr 01.09.2024-31.08.2025: Q1-Q3 einzeln, dazu Halbjahr (YTD) und Jahr
    rev = [f("2024-09-01", "2024-11-30", "2025-01-05", 100), f("2024-12-01", "2025-02-28", "2025-04-05", 110),
           f("2024-09-01", "2025-02-28", "2025-04-05", 210),                               # Halbjahr: keine Quartalsdauer
           f("2025-03-01", "2025-05-31", "2025-07-05", 120),
           f("2024-09-01", "2025-08-31", "2025-10-05", 460, form="10-K", accn="0000723125-25-000009"),
           f("2024-12-01", "2025-02-28", "2026-04-05", 999, accn="0000723125-26-000002"),   # spaeter geaendert: erster Stand gilt
           f("2026-09-01", "2026-11-30", "2026-11-29", 5)]                                  # vor Periodenende eingereicht: verworfen
    eps = [f("2024-09-01", "2024-11-30", "2025-01-05", 1.5), f("2024-09-01", "2025-08-31", "2025-10-05", 6.0, form="10-K")]
    op = [f("2024-09-01", "2024-11-30", "2025-01-05", 30), f("2024-09-01", "2024-11-30", "2025-01-05", 31, accn="0000723125-25-000003")]  # Widerspruch am selben Tag
    d = {"cik": int(cik), "facts": {"us-gaap": {
        "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": rev}},
        "OperatingIncomeLoss": {"units": {"USD": op}},
        "EarningsPerShareDiluted": {"units": {"USD/shares": eps}}, **extra}}}
    return d


def preise():
    d = dt.date(2025, 12, 1)
    return [{"date": (d + dt.timedelta(days=i)).isoformat(), "adj_close": 100 + i} for i in range(30)]


class SecQuartale(unittest.TestCase):
    def test_erster_stand_q4_abgeleitet_und_offen_statt_null(self):
        q = W.sec_quartale(facts(), "0000723125", NOW.date())
        self.assertEqual([z["end"] for z in q], ["2025-08-31", "2025-05-31", "2025-02-28", "2024-11-30"])
        q4, q3, q2, q1 = q
        self.assertEqual(q2["revenue"], 110, "zuerst eingereichter Wert, nicht die spaetere Aenderung 999")
        self.assertEqual(q2["revenue_quelle"]["filed"], "2025-04-05")
        self.assertTrue(q4["q4_abgeleitet"]);self.assertEqual(q4["revenue"], 460 - 330);self.assertEqual(q4["filed"], "2025-10-05")
        self.assertEqual(q4["start"], "2025-06-01");self.assertIsNone(q4["eps_diluted"], "EPS fuer Q4 nicht durch Abzug")
        self.assertIsNone(q1["operating_income"], "zwei Werte am selben ersten Tag: verworfen");self.assertEqual(q1["eps_diluted"], 1.5)
        self.assertIsNone(q3["gross_profit"], "fehlendes Konzept bleibt offen")
        self.assertEqual(q1["revenue_quelle"]["concept"], "RevenueFromContractWithCustomerExcludingAssessedTax")

    def test_konzept_rangfolge_und_cik(self):
        q = W.sec_quartale(facts(Revenues={"units": {"USD": [f("2024-09-01", "2024-11-30", "2025-01-05", 77)]}}), "723125", NOW.date())
        self.assertEqual(q[-1]["revenue"], 77);self.assertEqual(q[-1]["revenue_quelle"]["concept"], "Revenues")
        with self.assertRaisesRegex(ValueError, "cik_mismatch"):
            W.sec_quartale(facts(cik="1"), "723125", NOW.date())
        self.assertEqual(W.sec_quartale({"cik": 723125, "facts": {}}, "723125", NOW.date()), [])

    def test_q4_nur_mit_drei_lueckenlosen_quartalen(self):
        d = facts();rev = d["facts"]["us-gaap"]["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"]["USD"]
        rev[:] = [r for r in rev if r["end"] != "2025-05-31"]
        q = W.sec_quartale(d, "723125", NOW.date())
        self.assertNotIn("2025-08-31", [z["end"] for z in q])


class WendeLauf(unittest.TestCase):
    def test_run_identitaet_cik_sha_und_cache(self):
        res = W.run({"kandidaten": [ROW]}, COV, {}, MAP, lambda cik: facts(cik), lambda s, w, a, b: preise(), now=NOW)
        st = res["stocks"]["NASDAQ:MU"]
        self.assertEqual(st["inputIdentity"]["cik"], "723125");self.assertEqual(len(st["sha256"]["sec"]), 64)
        self.assertIn("data.sec.gov", st["source"]["quartale_url"]);self.assertEqual(res["report"]["q4Derived"], 1)
        calls = []
        res2 = W.run({"kandidaten": [ROW]}, {**COV, "generatedAt": (NOW + dt.timedelta(days=5)).isoformat()}, kopie(res), MAP,
                     lambda c: calls.append(c), None, now=NOW + dt.timedelta(days=5))
        self.assertEqual(res2["report"]["cached"], 1);self.assertEqual(calls, [])

    def test_mapping_konflikt_und_v1_cache(self):
        r = W.run({"kandidaten": [ROW]}, COV, {"schema": 1, "method": "wende_daten_v1", "stocks": {"X": {}}}, {}, None, None, now=NOW)
        self.assertEqual(r["report"]["secMappingMissing"], 1);self.assertEqual(r["report"]["cacheReset"], 1);self.assertEqual(r["stocks"], {})
        r = W.run({"kandidaten": [ROW]}, COV, {}, {"NASDAQ:MU": "999"}, None, None, now=NOW)
        self.assertEqual(r["report"]["cikConflict"], 1)
        uni = {"kandidaten": [ROW, ROW]}
        self.assertEqual(W.run(uni, COV, {}, MAP, None, None, now=NOW)["report"]["identityBlocked"], 1)
        self.assertEqual(W.run({"kandidaten": [ROW]}, {**COV, "generatedAt": "2026-12-01T00:00:00+00:00"}, {}, MAP, None, None, now=NOW)["report"],
                         {"stopped": "coverage_missing_or_stale"})

    def test_fehler_mit_stufe_abkuehlung_und_abbruch(self):
        def nein(*a):
            raise urllib.error.HTTPError("u", 402, "x", {}, None)
        uni = {"kandidaten": [ROW, {**ROW, "listing_symbol": "NYSE:Y", "isin": "US0378331005", "cik": "320193"}]}
        cov = {**COV, "stocks": COV["stocks"] + [{"symbol": "NYSE:Y", "domains": {"identity": {"state": "available"}}}]}
        r = W.run(uni, cov, {}, {**MAP, "NYSE:Y": "320193"}, lambda c: facts(c), nein, now=NOW)
        self.assertEqual(r["report"]["attempted"], 1);self.assertEqual(r["report"]["kurse:http_402"], 1);self.assertEqual(r["report"]["stoppedAt:kurse"], 1)
        s = next(iter(r["attempts"]));self.assertEqual(r["attempts"][s]["stage"], "kurse")
        r2 = W.run({"kandidaten": [x for x in uni["kandidaten"] if x["listing_symbol"] == s]}, cov, r, {**MAP, "NYSE:Y": "320193"}, nein, nein, now=NOW + dt.timedelta(hours=1))
        self.assertEqual(r2["report"]["cooldown"], 1)

    def test_yahoo_symbol_und_identitaet(self):
        self.assertEqual(W.yahoo_symbol("NYSE:BRK.B"), "BRK-B");self.assertEqual(W.yahoo_symbol("NASDAQ:MU"), "MU")
        self.assertIsNone(W.yahoo_symbol("LSE:BP"), "keine US-Boerse: keine Kursreihe");self.assertIsNone(W.yahoo_symbol("NYSE:"))
        t0 = int(dt.datetime(2025, 12, 1, 14, 30, tzinfo=dt.timezone.utc).timestamp())
        antwort = lambda **m: {"chart": {"result": [{"meta": {"symbol": "MU", "currency": "USD", "instrumentType": "EQUITY", "gmtoffset": -18000, **m},
                                                      "timestamp": [t0, t0 + 86400, "x"], "indicators": {"adjclose": [{"adjclose": [10.5, None, 3]}]}}]}}
        r = W.yahoo_reihen(antwort(), "MU", "USD")
        self.assertEqual(r[0], {"date": "2025-12-01", "adj_close": 10.5});self.assertEqual(len(r), 2, "ungueltiger Zeitstempel verworfen")
        self.assertEqual(W.wochenkurse(r, "NASDAQ:MU"), [["2025-12-01", 10.5]], "Luecke (None) bleibt offen, nicht 0")
        for m in ({"symbol": "MU.L"}, {"currency": "EUR"}, {"instrumentType": "ETF"}):
            with self.assertRaisesRegex(ValueError, "price_identity_mismatch"):
                W.yahoo_reihen(antwort(**m), "MU", "USD")
        kaputt = antwort();kaputt["chart"]["result"][0]["indicators"]["adjclose"][0]["adjclose"].pop()
        for d in (kaputt, {"chart": {"result": []}}, None, antwort(gmtoffset=True)):
            with self.assertRaisesRegex(ValueError, "price_response_invalid"):
                W.yahoo_reihen(d, "MU", "USD")

    def test_kursfehler_mit_stufe_und_ohne_roic(self):
        def falsch(s, w, a, b):
            raise ValueError("price_identity_mismatch")
        r = W.run({"kandidaten": [ROW]}, COV, {}, MAP, lambda c: facts(c), falsch, now=NOW)
        self.assertEqual(r["report"]["kurse:price_identity_mismatch"], 1);self.assertEqual(r["stocks"], {})
        self.assertNotIn("roic", open(W.__file__).read().split("def main")[1].lower(), "ROIC wird fuer Kurse nicht mehr angefragt")
        self.assertIn("Yahoo", W.run({"kandidaten": [ROW]}, COV, {}, MAP, lambda c: facts(c), lambda s, w, a, b: preise(), now=NOW)["stocks"]["NASDAQ:MU"]["source"]["kurse"])

    def test_ohne_quartale_stufe_sec_und_kein_kursabruf(self):
        aufrufe = []
        r = W.run({"kandidaten": [ROW]}, COV, {}, MAP, lambda c: {"cik": 723125, "facts": {}}, lambda *a: aufrufe.append(a), now=NOW)
        self.assertEqual(r["report"]["sec:empty_statement_values"], 1);self.assertEqual(aufrufe, [], "keine Kurse ohne Quartale")
        self.assertEqual(r["attempts"]["NASDAQ:MU"]["stage"], "sec");self.assertEqual((W.QUARTALE, W.KURS_JAHRE), (72, 16))

    def test_wochenkurse_und_ablage(self):
        w = W.wochenkurse(preise() + [{"date": "2025-12-03", "adj_close": -1}, {"date": "x", "adj_close": 5}, {"date": "2025-12-05", "adj_close": 1e9, "symbol": "NASDAQ:X"}], "NASDAQ:MU")
        self.assertEqual(w[0], ["2025-12-07", 106.0])
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "w", "d.json.gz")
            W.speichern(p, {"b": 1, "a": [1]});a = open(p, "rb").read();W.speichern(p, {"a": [1], "b": 1})
            self.assertEqual(a, open(p, "rb").read());self.assertEqual(W.lesen(p), {"a": [1], "b": 1})


if __name__ == "__main__":
    unittest.main()
