"""Regeln der Yahoo-Probe China/Indien (asien_probe_v1), ohne Netz."""
import datetime as dt
import json
import pathlib
import tempfile
import unittest

import asien_probe as A
from adr_home_quotes import yahoo_home_symbol
from export_fundamentals import yahoo_symbol

NOW = dt.datetime.now(dt.timezone.utc)


def datei(**o):
    d = {'market': {'currency': 'HKD', 'quote_at': NOW.isoformat(), 'fields': {'price': 60.0, 'target_mean': 90.0, 'analyst_count': 20.0}},
         'estimates': {'usable': True, 'currency': 'CNY', 'periods': {'0y': {'analysts': 19.0}}}, 'revenue_estimates': {'usable': True},
         'annual': {'fields': {'revenue': 1.0}}}
    return {**d, **o}


class Probe(unittest.TestCase):
    def test_zuordnung(self):
        for s, y in [('HKEX:700', '0700.HK'), ('SSE:600519', '600519.SS'), ('SZSE:002594', '002594.SZ'), ('NSE:TCS', 'TCS.NS'), ('TSE:7203', '7203.T')]:
            self.assertEqual(yahoo_home_symbol(s), y)
        alle = [s for _, ss in A.TITEL.values() for s in ss]
        self.assertEqual(len(alle), len(set(alle)))
        for s in alle:   # auch der Export nimmt das Kürzel unverändert
            self.assertEqual(yahoo_symbol({'listing_symbol': yahoo_home_symbol(s)}), yahoo_home_symbol(s))

    def test_massstab(self):
        self.assertTrue(A.pruefen(datei(), 'HKD', NOW)['ausreichend'])
        alt = (NOW - dt.timedelta(days=8)).isoformat()
        m = datei()['market']
        for name, d in {
            'alter Kurs': datei(market={**m, 'quote_at': alt}), 'ohne Kurszeit': datei(market={**m, 'quote_at': None}),
            'falsche Währung': datei(market={**m, 'currency': 'USD'}), 'ohne Kurs': datei(market={**m, 'fields': {}}),
            'Schätzung unbrauchbar': datei(estimates={'usable': False, 'periods': {}}), 'ohne Schätzung': datei(estimates=None),
            'zwei Analysten': datei(estimates={'usable': True, 'periods': {'0y': {'analysts': 2.0}}}),
        }.items():
            self.assertFalse(A.pruefen(d, 'HKD', NOW)['ausreichend'], name)
        p = A.pruefen(datei(annual=None), 'HKD', NOW)
        self.assertTrue(p['ausreichend'])   # den Abschluss liefert ROIC; fehlt er bei Yahoo, bleibt das sichtbar
        self.assertFalse(p['jahresabschluss'])

    def test_lauf_und_abbruch(self):
        with tempfile.TemporaryDirectory() as t:
            ziel = str(pathlib.Path(t) / 'p.json')
            aus = A.lauf(ziel, holen=lambda s, _: datei(), pause=0)
            self.assertEqual(aus['Hongkong']['urteil'], 'ausreichend')
            self.assertEqual(aus['Indien']['urteil'], 'nicht ausreichend', 'Kurs in HKD statt INR')
            self.assertEqual(json.loads(pathlib.Path(ziel).read_text(encoding='utf-8'))['scoreContribution'], 0)
            gefragt = []
            aus = A.lauf(ziel, holen=lambda s, _: gefragt.append(s) or {'fehler': '429'}, pause=0)
            self.assertEqual(len(gefragt), A.FEHLER_IN_FOLGE)
            self.assertEqual({g['urteil'] for g in aus.values()}, {'nicht ausreichend'})
            self.assertEqual({s.split(':')[0] for s in gefragt[:4]}, {'HKEX', 'SSE', 'NSE', 'TSE'})


if __name__ == '__main__':
    unittest.main()
