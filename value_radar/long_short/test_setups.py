"""Trade-Setups 1–4 Wochen (trade_setup_v1): gleiche Fälle wie tests/trade-setup.test.mjs der App."""
import datetime as dt
import gzip
import json
import pathlib
import tempfile
import unittest

import setups as su

JETZT = dt.datetime(2026, 11, 30, 12, tzinfo=dt.timezone.utc)
E = lambda **o: {'abruf': '2026-11-30T06:00:00Z', 'rsi14': 60, 'sma200': 0.10, 'sma50': 0.05, 'vol': 0.30, 'r12_1': 0.30, 'r1m': 0.10, 'r5': 0.02,
                 'vol20': 0.30, 'hoch52': -0.02, 'meldung': {'datum': '2026-11-20', 'ueberraschung_pct': 8.0, 'gegen_markt': 0.04}, 'termin': '2027-02-20', **o}


class Bewerten(unittest.TestCase):
    def test_volles_long_setup_und_risikoplan(self):
        b = su.bewerten('long', E(), JETZT)
        self.assertEqual((b['score'], b['status']), (100, 'setup'))
        self.assertEqual(b['teile'], {'drift': 30, 'momentum': 20.0, 'trend': 20.0, 'staerke': 15.0, 'lage': 15})
        self.assertAlmostEqual(b['plan']['stopp_pct'], round(0.30 * (20 / 252) ** 0.5, 4))
        self.assertEqual((b['plan']['crv'], b['plan']['ziel_pct']), (2.0, round(2 * b['plan']['stopp_pct'], 4)))
        self.assertEqual(su.bewerten('short', E(), JETZT)['status'], 'beobachten', 'gleiche Werte sprechen gegen Short')

    def test_short_spiegelbildlich(self):
        b = su.bewerten('short', E(sma200=-0.1, sma50=-0.05, r12_1=-0.3, r1m=-0.1, rsi14=45, meldung={'datum': '2026-11-20', 'ueberraschung_pct': -8.0, 'gegen_markt': -0.04}), JETZT)
        self.assertEqual((b['score'], b['status']), (100, 'setup'))

    def test_drift_teilweise_und_alt(self):
        self.assertEqual(su.bewerten('long', E(meldung={'datum': '2026-11-20', 'ueberraschung_pct': 8.0, 'gegen_markt': None}), JETZT)['teile']['drift'], 15)
        self.assertEqual(su.bewerten('long', E(meldung={'datum': '2026-11-20', 'ueberraschung_pct': 8.0, 'gegen_markt': -0.03}), JETZT)['teile']['drift'], 0, 'Reaktion dagegen')
        self.assertIsNone(su.letzte_meldung({'method': 'earnings_reaction_2d_local_index_v1', 'quartale': [{'datum': '2026-10-01'}]}, JETZT.date()), 'älter als 30 Tage')
        self.assertIsNone(su.letzte_meldung({'method': 'x', 'quartale': [{'datum': '2026-11-25'}]}, JETZT.date()))

    def test_sperren_und_warnungen(self):
        self.assertEqual(su.bewerten('long', E(termin='2026-12-05'), JETZT)['status'], 'beobachten', 'Zahlen in 5 Tagen')
        self.assertIn('Zahlen in 20 Tagen', ' '.join(su.bewerten('long', E(termin='2026-12-20'), JETZT)['warnungen']))
        self.assertEqual(su.bewerten('long', E(sma50=-0.01), JETZT)['status'], 'beobachten', 'Trend nicht vollständig')
        b = su.bewerten('long', E(rsi14=85), JETZT)
        self.assertEqual(b['teile']['lage'], 0); self.assertIn('überkauft', b['warnungen'][0])
        self.assertIn('zuletzt erhöht', ' '.join(su.bewerten('long', E(vol20=0.6), JETZT)['warnungen']))
        self.assertEqual(su.bewerten('long', E(vol=2.0), JETZT)['plan']['stopp_pct'], 0.25)
        self.assertEqual(su.bewerten('long', E(vol=0.05), JETZT)['plan']['stopp_pct'], 0.04)

    def test_offen_ohne_frische_vollstaendige_statistik(self):
        for o in ({'abruf': '2026-11-28T00:00:00Z'}, {'sma50': None}, {'vol': None}, {'abruf': None}):
            self.assertEqual(su.bewerten('long', E(**o), JETZT)['status'], 'offen', o)
        self.assertIn('Momentum 12-1 offen', ' '.join(su.bewerten('long', E(r12_1=None), JETZT)['warnungen']))


def stats(**o):
    t = {'r12_1': 0.3, 'r1m': 0.1, 'r5': 0.02, 'sma50Abstand': 0.05, 'hoch52Abstand': -0.02, 'vol20': 0.3}
    t.update(o)
    return {'retrievedAt': '2026-11-30T06:00:00Z', 'statistics': {'rsi14': 60, 'sma200Abstand': 0.1, 'vol': 0.3, 'technik': t}}


class Liste(unittest.TestCase):
    def test_universum_kappe_und_reihenfolge(self):
        rows = [{'listing_symbol': f'NYSE:T{i:02d}', 'price': 100.0, 'sector': 'A' if i < 5 else 'B', 'country': 'US', 'currency': 'USD'} for i in range(10)]
        risiko = {r['listing_symbol']: stats(r1m=0.10) for r in rows}   # ohne Zahlenmeldung: 20 + 20 + 15 + 15 = 70
        risiko['NYSE:T09'] = stats(r1m=0.01)                            # 20 + 20 + 1,5 + 15 = 56,5: nur beobachten
        se = su.setups({'stand': '2026-11-30 05:01 UTC', 'kandidaten': rows}, risiko, {}, JETZT)
        self.assertEqual([x['s'] for x in se['long']], ['NYSE:T00', 'NYSE:T01', 'NYSE:T02', 'NYSE:T05', 'NYSE:T06', 'NYSE:T07'], 'höchstens 3 je Sektor, gleicher Score nach Notierung')
        self.assertEqual((se['zaehlung']['setup_long'], se['zaehlung']['bewertet']), (9, 10))
        se2 = su.setups({'stand': '2026-11-30 05:01 UTC', 'kandidaten': rows}, risiko, {'NYSE:T00': {'_yahoo': 'T00'}, 'NYSE:T01': {'_yahoo': 'bad symbol!'}}, JETZT)
        self.assertEqual([x['yahoo'] for x in se2['long'][:2]], ['T00', None], 'Yahoo-Symbol nur mit gültigem Format')


class Messung(unittest.TestCase):
    def test_treffer_und_ziel_vor_stopp(self):
        with tempfile.TemporaryDirectory() as d:
            sig, st_ = pathlib.Path(d) / 'sig', pathlib.Path(d) / 'set'
            sig.mkdir(); st_.mkdir()
            z = lambda i, p: {'s': f'NYSE:M{i:02d}', 'price': p, 'currency': 'USD', 'isin': f'US{i:010d}', 'region': 'USA', 'kind': 'schluss'}
            for tag, preise in (('2026-12-01', {}), ('2026-12-08', {0: 125.0, 1: 95.0}), ('2026-12-15', {0: 120.0, 1: 85.0})):
                (sig / f'{tag}.json.gz').write_bytes(gzip.compress(json.dumps({'zeilen': [z(i, preise.get(i, 100.0)) for i in range(25)]}).encode()))
            (st_ / '2026-12-01.json').write_text(json.dumps({'method': su.METHOD, 'long': [{'s': 'NYSE:M00', 'price': 100.0, 'stopp': 0.1, 'ziel': 0.2}, {'s': 'NYSE:M01', 'price': 100.0, 'stopp': 0.1, 'ziel': 0.2}], 'short': []}))
            m = su.messen(st_, sig, splits_von=lambda s: [])
            h = m['horizonte']['2W']['long']
            self.assertEqual((h['n'], h['treffer'], h['ausgang']), (2, 0.5, {'ziel': 1, 'stopp': 1, 'keins': 0}))
            self.assertEqual(m['setup_staende'], 1)


if __name__ == '__main__':
    unittest.main()
