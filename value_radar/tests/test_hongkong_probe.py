"""Probe der HSCEI-Titel (hongkong_probe_v1, P132), ohne Netz."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hongkong_probe as H

TAG = dt.date(2027, 1, 2)


class Liste(unittest.TestCase):
    def test_gepflegte_liste(self):
        t = H.liste_laden(heute=TAG)
        x = {e['ticker']: e for e in t}
        self.assertEqual(x['1211.HK']['isin'], 'CNE100000296')   # H-Aktie, nicht die A-Aktie CNE100001526
        self.assertEqual(x['0700.HK']['listing_symbol'], 'HKEX:700')
        self.assertNotIn('1658.HK', x)                            # seit 07.12.2026 nicht mehr Mitglied
        self.assertAlmostEqual(sum(e['gewicht_pct'] for e in t), 100, delta=0.5)

    def test_fehler_verwerfen(self):
        gut = json.loads(H.LISTE.read_text(encoding='utf-8'))
        def nein(f):
            d = json.loads(json.dumps(gut)); f(d)
            with tempfile.TemporaryDirectory() as o:
                p = Path(o) / 'l.json'; p.write_text(json.dumps(d), encoding='utf-8')
                with self.assertRaises(ValueError):
                    H.liste_laden(p, TAG)
        nein(lambda d: d.update(method='x')); nein(lambda d: d.update(review_expires='2027-01-02')); nein(lambda d: d['titles'].pop())
        nein(lambda d: d['titles'][0].update(isin='CNE1000002H2')); nein(lambda d: d['titles'][0].update(currency='CNY'))
        nein(lambda d: d['titles'][0].update(listing_symbol='HKEX:1')); nein(lambda d: d['titles'][1].update(isin=d['titles'][0]['isin']))
        nein(lambda d: d['sources'][0].update(sha256='')); nein(lambda d: d.update(sources=[]))


class Probe(unittest.TestCase):
    E = {'ticker': '1211.HK', 'listing_symbol': 'HKEX:1211', 'isin': 'CNE100000296', 'currency': 'HKD'}
    R = {'listing_symbol': 'HKEX:1211', 'isin': 'CNE100001526', 'currency': 'HKD', 'price': 59.9, 'name': 'BYD'}

    def test_identitaet(self):
        r, v = H.zeile(self.E, self.R)
        self.assertEqual((r['isin'], v['isin_abweichung']['roic'], v['isin_abweichung']['hkex']), ('CNE100000296', 'CNE100001526', 'CNE100000296'))
        self.assertEqual(H.zeile(self.E, {**self.R, 'isin': self.E['isin']})[1], {})
        for o in ({'listing_symbol': 'SZSE:002594'}, {'currency': 'CNY'}, {'price': None}):
            r, v = H.zeile(self.E, {**self.R, **o}); self.assertIsNone(r); self.assertTrue(v['fehler'])
        self.assertIsNone(H.zeile(self.E, None)[0])

    def test_lauf_ohne_wirkung_auf_den_bestand(self):
        gesehen = []
        def holen(t):
            if t == '0700.HK':
                raise OSError('geheimer Text')
            return {'listing_symbol': 'HKEX:' + t[:-3].lstrip('0'), 'currency': 'HKD', 'isin': None, 'price': 10.0, '_ts_input': {}}
        def bewerten(rows):
            gesehen.extend(r['ticker'] for r in rows)
            for r in rows:
                r.update(fair_value=12.0, konzernaktien={'status': 'berichtigt'})
        with tempfile.TemporaryDirectory() as o:
            ziel = Path(o) / 'p.json'
            d = H.lauf(str(ziel), o, bewerten, holen, lambda t, f: (f / 'HKEX_939.json').write_text('{}'), [{'ticker': 'AAPL'}])
            self.assertEqual(d['zusammenfassung'], {'titel': 50, 'roic_daten': 49, 'ergaenzungsdatei': 1, 'isin_abweichung': 49, 'fair_value': 49,
                                                   'aktienzahl_passt': 0, 'aktienzahl_berichtigt': 49, 'aktienzahl_offen': 0})
            self.assertEqual(gesehen[0], 'AAPL'); self.assertEqual(len(gesehen), 50)
            self.assertNotIn('geheimer', ziel.read_text(encoding='utf-8')); self.assertEqual(d['scoreContribution'], 0)
        t = iter([0] + [10 ** 6] * 60)
        with tempfile.TemporaryDirectory() as o:
            d = H.lauf(str(Path(o) / 'p.json'), o, bewerten, holen, lambda t, f: None, [], lambda: next(t))
            self.assertEqual(d['titel']['0939.HK']['fehler'], 'Zeitbudget erreicht')


if __name__ == '__main__':
    unittest.main()
