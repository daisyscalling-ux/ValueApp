import datetime as dt, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.dirname(__file__))
import wende_daten as W

NOW = dt.datetime(2026, 12, 11, 12, tzinfo=dt.timezone.utc)
ROW = {"listing_symbol": "NASDAQ:MU", "ticker": "MU", "isin": "US5951121038", "currency": "USD", "security_type": "stock", "share_class": None}
COV = {"generatedAt": NOW.isoformat(), "stocks": [{"symbol": "NASDAQ:MU", "domains": {"identity": {"state": "available"}}}]}


def q(end, **kw):
    return {"symbol": "NASDAQ:MU", "period_type": "quarterly", "period_end_date": end, "currency": "USD", "fx_applied": False,
            "fiscal_year": 2026, "fiscal_quarter": 1, "is_sales_revenue_turnover": 100.0, "ebitda": 40.0, "is_net_income": 20.0, **kw}


def preise():
    d, out = dt.date(2025, 12, 1), []
    for i in range(30):
        out.append({"date": (d + dt.timedelta(days=i)).isoformat(), "adj_close": 100 + i})
    return out


class WendeDatenTest(unittest.TestCase):
    def test_quartale_identitaet_waehrung_und_keine_null(self):
        z = W.quartale({"data": [q("2026-08-31"), q("2026-05-31", ebitda=None), q("2026-02-28", symbol="NASDAQ:X"),
                                 q("2025-11-30", fx_applied=True), q("2025-08-31", period_type="annual"), q("kaputt")]}, "NASDAQ:MU")
        self.assertEqual([r["end"] for r in z], ["2026-08-31", "2026-05-31"], "fremdes Symbol, fx, Jahreszeile und ohne Datum verworfen")
        self.assertIsNone(z[1]["ebitda"], "fehlender Wert bleibt offen, nie 0")
        self.assertEqual(z[0]["revenue"], 100.0)
        with self.assertRaisesRegex(ValueError, "conflicting"):
            W.quartale({"data": [q("2026-08-31"), q("2026-08-31", ebitda=41.0)]}, "NASDAQ:MU")
        with self.assertRaisesRegex(ValueError, "currency_changed"):
            W.quartale({"data": [q("2026-08-31"), q("2026-05-31", currency="EUR")]}, "NASDAQ:MU")
        with self.assertRaisesRegex(ValueError, "invalid_schema"):
            W.quartale({"x": 1}, "NASDAQ:MU")
        self.assertEqual(len(W.quartale({"data": [q((dt.date(2020, 1, 31) + dt.timedelta(days=91 * i)).isoformat()) for i in range(30)]}, "NASDAQ:MU")), 24)
        self.assertEqual(W.quartale({"data": [q("2026-08-31", filing_date="2026-10-01T00:00:00")]}, "NASDAQ:MU")[0]["filing_date"], "2026-10-01")

    def test_wochenkurse_letzter_tag_je_woche(self):
        w = W.wochenkurse(preise() + [{"date": "2025-12-03", "adj_close": -1}, {"date": "x", "adj_close": 5}, {"date": "2025-12-04", "adj_close": float("nan")},
                                      {"date": "2025-12-05", "adj_close": 1e9, "symbol": "NASDAQ:X"}], "NASDAQ:MU")
        self.assertEqual(w[0], ["2025-12-07", 106.0], "Sonntag 07.12. ist letzter Tag der ISO-Woche 49")
        self.assertTrue(all(k > 0 for _, k in w))
        self.assertEqual([d for d, _ in w], sorted(d for d, _ in w))

    def test_run_schreibt_identitaet_sha_und_erneuert_nicht_vor_30_tagen(self):
        calls = []
        res = W.run({"kandidaten": [ROW]}, COV, {}, lambda s: (calls.append(s), {"data": [q("2026-08-31")]})[1], lambda s, a, b: preise(), now=NOW)
        st = res["stocks"]["NASDAQ:MU"]
        self.assertEqual(st["inputIdentity"]["isin"], "US5951121038");self.assertEqual(len(st["sha256"]), 64)
        self.assertFalse(st["pointInTimeUsable"]);self.assertEqual(res["report"]["updated"], 1)
        import json
        kopie = lambda x: json.loads(json.dumps(x))
        res2 = W.run({"kandidaten": [ROW]}, {**COV, "generatedAt": (NOW + dt.timedelta(days=5)).isoformat()}, kopie(res), lambda s: calls.append(s), lambda s, a, b: [], now=NOW + dt.timedelta(days=5))
        self.assertEqual(res2["report"]["cached"], 1);self.assertEqual(len(calls), 1)
        # Identitaet geaendert (andere ISIN): alter Datensatz verworfen, neu geholt
        row = {**ROW, "isin": "US0378331005"}  # gueltige, aber andere ISIN
        cov = COV
        res3 = W.run({"kandidaten": [row]}, cov, kopie(res), lambda s: {"data": []}, lambda s, a, b: [], now=NOW)
        self.assertNotIn("NASDAQ:MU", res3["stocks"]);self.assertEqual(res3["report"]["identityChanged"], 1)

    def test_run_blockiert_unsichere_identitaet_und_alte_abdeckung(self):
        uni = {"kandidaten": [ROW, ROW, {**ROW, "listing_symbol": "NYSE:X", "isin": "kaputt"}]}
        res = W.run(uni, {**COV, "stocks": COV["stocks"] + [{"symbol": "NYSE:X", "domains": {"identity": {"state": "available"}}}]}, {}, None, None, now=NOW)
        self.assertEqual(res["report"]["identityBlocked"], 2, "Duplikat und ungueltige ISIN")
        alt = W.run({"kandidaten": [ROW]}, {**COV, "generatedAt": "2026-12-01T00:00:00+00:00"}, {}, None, None, now=NOW)
        self.assertEqual(alt["report"], {"stopped": "coverage_missing_or_stale"})
        with self.assertRaisesRegex(ValueError, "unsupported_cache"):
            W.run({"kandidaten": [ROW]}, COV, {"schema": 2}, None, None, now=NOW)

    def test_fehler_mit_abkuehlung_und_abbruch_bei_429(self):
        def boom(s):
            raise urllib.error.HTTPError("u", 429, "x", {}, None)
        uni = {"kandidaten": [ROW, {**ROW, "listing_symbol": "NYSE:Y", "isin": "US0378331005"}]}
        cov = {**COV, "stocks": COV["stocks"] + [{"symbol": "NYSE:Y", "domains": {"identity": {"state": "available"}}}]}
        res = W.run(uni, cov, {}, boom, None, now=NOW)
        self.assertEqual(res["report"]["attempted"], 1, "bei 429 kein weiterer Abruf");self.assertEqual(res["report"]["http_429"], 1)
        erster = next(iter(res["attempts"]))
        nur = {"kandidaten": [r for r in uni["kandidaten"] if r["listing_symbol"] == erster]}
        res2 = W.run(nur, cov, res, boom, None, now=NOW + dt.timedelta(hours=1))
        self.assertEqual(res2["report"].get("cooldown"), 1, "nach Fehler eine Stunde spaeter kein neuer Abruf")

    def test_speichern_lesen_gzip_deterministisch(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, "w", "d.json.gz")
            W.speichern(p, {"b": 1, "a": [1, 2]});a = open(p, "rb").read()
            W.speichern(p, {"a": [1, 2], "b": 1});self.assertEqual(a, open(p, "rb").read())
            self.assertEqual(W.lesen(p), {"a": [1, 2], "b": 1});self.assertEqual(W.lesen(os.path.join(t, "fehlt.gz")), {})


if __name__ == "__main__":
    unittest.main()
