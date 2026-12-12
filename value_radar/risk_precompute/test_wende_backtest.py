import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
import wende_backtest as B

D = dt.date


def quartale(margen, umsatz=None, ab=D(2019, 1, 1), verzug=40):
    """Kalenderquartale ab `ab`, operative Marge je Quartal, Umsatz konstant 100 (oder Liste). Neueste zuerst wie wende_daten."""
    out, start = [], ab
    for i, m in enumerate(margen):
        ende = D(start.year + (start.month + 2) // 12, (start.month + 2) % 12 + 1, 1) - dt.timedelta(days=1)
        rev = umsatz[i] if umsatz else 100.0
        out.append({"start": start.isoformat(), "end": ende.isoformat(), "filed": (ende + dt.timedelta(days=verzug)).isoformat(),
                    "revenue": rev, "operating_income": None if m is None else m * rev, "q4_abgeleitet": False})
        start = ende + dt.timedelta(days=1)
    return out[::-1]


def wochen(fn, von=D(2020, 12, 4), bis=D(2026, 12, 11)):
    out, d, i = [], von, 0
    while d <= bis:
        out.append([d.isoformat(), fn(d, i)])
        d += dt.timedelta(weeks=1); i += 1
    return out


class Bausteine(unittest.TestCase):
    def test_kette_kenntnis_verzug_und_luecke(self):
        q = quartale([.1] * 8)
        self.assertEqual(len(B.kette(q, D(2020, 12, 31))), 7, "Q4/2020 erst am 09.02.2021 eingereicht")
        self.assertEqual(len(B.kette(q, D(2021, 2, 9))), 8)
        self.assertEqual(len(B.kette(q, D(2021, 2, 9), verzug=7)), 7, "Gegenprobe: eine Woche spaeter bekannt")
        ohne = [z for z in q if z["end"] != "2019-09-30"]
        self.assertEqual(len(B.kette(ohne, D(2021, 3, 1))), 5, "Luecke beginnt die Kette neu")

    def test_marge_dreht_offen_und_negativ(self):
        k = B.kette(quartale([.2, .2, .2, .2, .1, .1, .1, .1, .15, .2, .25]), D(2022, 1, 1))
        m = B.ttm_margen(k)
        self.assertIs(B.signal_m(m[:7]), True, "zweimal gestiegen nach Rueckgang");self.assertIs(B.signal_m(m[:5]), False)
        self.assertIs(B.signal_m(m), False, "dritter Anstieg ist keine neue Wende")
        self.assertIsNone(B.signal_m(m[:3]), "zu kurz: offen")
        k2 = B.kette(quartale([.2, .2, .2, None, .1, .1, .1, .1]), D(2022, 1, 1))
        self.assertIsNone(B.signal_m(B.ttm_margen(k2)), "fehlender Wert: offen, nicht 0")
        k3 = B.kette(quartale([.1] * 4, umsatz=[0, 0, 0, 0]), D(2022, 1, 1))
        self.assertEqual(B.ttm_margen(k3), [None], "Umsatz nicht positiv: offen")

    def test_tal_und_umsatz(self):
        k = B.kette(quartale([.3] * 8 + [.1] * 4), D(2023, 1, 1))
        self.assertTrue(B.signal_t(k, B.ttm_margen(k)));self.assertIsNone(B.signal_t(k[:11], B.ttm_margen(k[:11])), "unter 12 Quartalen offen")
        u = [100, 100, 100, 100, 100, 101, 103, 106]
        self.assertTrue(B.signal_u(B.wachstum(B.kette(quartale([.1] * 8, umsatz=u), D(2023, 1, 1)))))
        self.assertFalse(B.signal_u([-.05, -.03, -.01]), "beschleunigt, aber noch unter 0")
        self.assertFalse(B.signal_u([.03, .05, .04]));self.assertIsNone(B.signal_u([.01, None, .03]))

    def test_kurs_toleranz_und_schnitt(self):
        w = [(D(2026, 1, 2), 10.0), (D(2026, 1, 9), 12.0)]
        self.assertEqual(B.kurs_am(w, D(2026, 1, 15)), 12.0);self.assertIsNone(B.kurs_am(w, D(2026, 1, 17)), "Kurs aelter als 7 Tage")
        self.assertIsNone(B.kurs_am(w, D(2025, 12, 31)))
        self.assertIsNone(B.sma(w, D(2026, 1, 9)), "zu wenige Wochen fuer den 40-Wochen-Schnitt")
        self.assertIsNone(B.rendite(w, D(2026, 1, 9), 26), "Vorlauf ohne Kurs: offen")

    def test_kombination_falsch_schlaegt_offen(self):
        z = {"M": True, "U": None, "T": False, "K": True, "B": None}
        self.assertFalse(B.wert(z, "M+T"));self.assertIsNone(B.wert(z, "M+U"));self.assertTrue(B.wert(z, "M+K"))


class RegelV2(unittest.TestCase):
    def faelle(self, n, k, zykliker=False):
        return [{"stark": i < k, "zykliker": zykliker} for i in range(n)]

    def test_binomial(self):
        self.assertAlmostEqual(B.binom_p(0, 10, .2), 1.0);self.assertAlmostEqual(B.binom_p(10, 10, .5), .5 ** 10)
        self.assertLess(B.binom_p(20, 40, .2), .001);self.assertGreater(B.binom_p(10, 40, .2), .2)
        self.assertIsNone(B.binom_p(1, 0, .2));self.assertIsNone(B.binom_p(1, 10, 0))

    def test_pruefen_positiv_und_negativ(self):
        self.assertTrue(B.pruefen(self.faelle(40, 20), .2)["erfuellt"])
        r = B.pruefen(self.faelle(29, 29), .2);self.assertFalse(r["erfuellt"]);self.assertEqual(r["grund"], "weniger als 30 Faelle")
        r = B.pruefen(self.faelle(40, 10), .2);self.assertFalse(r["erfuellt"]);self.assertIn("Zufall", r["grund"], "25 % gegen 20 %: p zu gross")
        r = B.pruefen(self.faelle(40, 12), .35);self.assertFalse(r["erfuellt"]);self.assertEqual(r["grund"], "nicht ueber der Basisrate",)
        self.assertFalse(B.pruefen(self.faelle(40, 20), None)["erfuellt"], "ohne Basisrate kein Bestehen")
        self.assertFalse(B.pruefen(self.faelle(40, 12), .2)["erfuellt"], "30 % gegen 20 % bei 40 Faellen: p = 0,08")

    def test_basisrate_je_gruppe(self):
        z = [{"stark": i < 3, "zykliker": True, "tag": D(2022, 3, 31)} for i in range(10)] + \
            [{"stark": i < 1, "zykliker": False, "tag": D(2022, 3, 31)} for i in range(10)] + [{"stark": None, "zykliker": False, "tag": D(2025, 3, 31)}]
        b = B.basisraten(z)
        self.assertEqual(b[("zykliker", "entwicklung")], .3);self.assertEqual(b[("uebrige", "entwicklung")], .1)
        self.assertEqual(b[("alle", "entwicklung")], .2);self.assertIsNone(b[("alle", "pruefung")], "ohne messbare Faelle offen")


class Messung(unittest.TestCase):
    def setUp(self):
        # 20 Titel derselben Branche; 4 mit Margenwende Ende 2021 und Ende 2024, deren Kurs danach steigt.
        self.stocks, rows = {}, []
        # Wende 1 bekannt ab Feb. 2023 (Stichtag 31.03.2023), Wende 2 ab Mai 2025 (Stichtag 30.06.2025)
        wende = [.2] * 8 + [.15, .1, .05, .05, .05, .05, .07, .09, .11, .13] + [.08, .05, .05, .05, .05, .07, .09, .11] + [.11] * 6
        flach = [.1] * len(wende)
        for i in range(20):
            gut = i < 4
            s = f"NYSE:T{i}"
            kurs = self._kurs_gut(i) if gut else (lambda d, j, i=i: 100.0 + i + (j % 3))
            self.stocks[s] = {"quarters": quartale(wende if gut else flach), "weeklyPrices": wochen(kurs)}
            rows.append({"listing_symbol": s, "industry": "Semis", "playbook": "cyclical" if i % 2 else "quality"})
        self.daten = {"schema": 1, "method": B.DATEN_METHODE, "stocks": self.stocks, "report": {"remainingCandidates": 0}}
        self.uni = {"kandidaten": rows}

    @staticmethod
    def _kurs_gut(i):
        def k(d, j):
            f = 1.0
            for a, b in ((D(2023, 4, 1), D(2024, 3, 31)), (D(2025, 7, 1), D(2026, 12, 31))):
                if d > a:
                    f *= (1.015 + i / 1000) ** ((min(d, b) - a).days / 7)
            return 100 * f * (1 + i / 100)
        return k

    def test_ergebnis_trefferquote_aufteilung_und_offen(self):
        e = B.rechnen(self.daten, self.uni, heute=D(2026, 12, 11))
        self.assertEqual(e["method"], "wende_backtest_v2");self.assertEqual(e["status"], "vollstaendig");self.assertEqual(e["titel"], 20)
        m = e["ergebnis"]["M"]
        self.assertGreater(m["entwicklung"]["signale"], 0);self.assertGreater(m["pruefung"]["signale"], 0)
        self.assertEqual(m["entwicklung"]["trefferquote"], 1.0, "alle 4 Wendetitel im obersten Fuenftel (20 Titel)")
        self.assertEqual(m["pruefung"]["trefferquote"], 1.0);self.assertTrue(m["besteht_v1"])
        self.assertFalse(m["besteht"]["alle"], "v2: 4 Faelle je Zeitraum reichen nicht")
        self.assertEqual(m["regel_v2"]["alle"]["entwicklung"]["grund"], "weniger als 30 Faelle")
        self.assertEqual(e["regel"]["min_faelle"], 30);self.assertIn("alle/entwicklung", e["basisraten"])
        self.assertEqual(sorted(m["je_jahr"]), ["2023", "2025"])
        self.assertEqual(m["gesamt"]["fehlalarme"], 0.0);self.assertEqual(m["gesamt"]["titel"], 4)
        self.assertEqual(e["ergebnis"]["G"]["status"], "offen");self.assertIn("Q4-EPS", e["ergebnis"]["G"]["grund"])
        self.assertEqual(m["zykliker"]["signale"] + m["uebrige"]["signale"], m["gesamt"]["signale"])
        self.assertAlmostEqual(e["basisrate_ist"], .2, delta=.06)
        g = e["gegenprobe_eine_woche_verzug"]["M"];self.assertEqual(g["gesamt"]["signale"], m["gesamt"]["signale"], "Einreichung 40 Tage nach Quartalsende: eine Woche aendert den Stichtag nicht")
        self.assertTrue(any(z["B"] is not None for z in B.beobachtungen(self.daten, self.uni, heute=D(2026, 12, 11))), "Branche mit 20 Titeln messbar")
        self.assertIn("gegenprobe_eine_woche_verzug", e)

    def test_branche_zu_klein_bleibt_offen_und_fremde_titel(self):
        uni = {"kandidaten": [{**r, "industry": f"B{i}"} for i, r in enumerate(self.uni["kandidaten"])]}
        z = B.beobachtungen(self.daten, uni, heute=D(2026, 12, 11))
        self.assertTrue(all(x["B"] is None for x in z), "unter 4 Titeln je Branche: offen")
        nur = {"kandidaten": self.uni["kandidaten"][:2]}
        self.assertEqual({x["symbol"] for x in B.beobachtungen(self.daten, nur, heute=D(2026, 12, 11))}, {"NYSE:T0", "NYSE:T1"}, "nur Titel im Universum")

    def test_falsche_methode_und_vorlaeufig(self):
        self.assertEqual(B.rechnen({**self.daten, "method": "wende_daten_v2"}, self.uni)["status"], "offen")
        self.assertEqual(B.rechnen({}, self.uni)["status"], "offen")
        e = B.rechnen({**self.daten, "report": {"remainingCandidates": 300}}, self.uni, heute=D(2026, 12, 11))
        self.assertEqual(e["status"], "vorlaeufig");self.assertEqual(e["noch_offene_titel"], 300)

    def test_rauschen_besteht_nicht(self):
        # Ohne Kurswirkung: Margenwende ohne Folgen; alle Kurse gleich -> Gleichstand ist keine starke Phase.
        for s in self.stocks:
            self.stocks[s]["weeklyPrices"] = wochen(lambda d, j: 100.0)
        e = B.rechnen(self.daten, self.uni, heute=D(2026, 12, 11))
        self.assertFalse(e["ergebnis"]["M"]["besteht_v1"]);self.assertFalse(e["ergebnis"]["M"]["besteht"]["alle"])
        self.assertEqual(e["basisrate_ist"], 0.0)


if __name__ == "__main__":
    unittest.main()
