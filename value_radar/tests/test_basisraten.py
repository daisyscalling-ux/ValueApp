"""Basisraten des Umsatzwachstums je Sektor (seit 29.11.2026)."""
import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import basisraten as B


def archiv(o, sym, jahre, isin='US0000000001', cur='USD'):
    (o / (sym.replace(':', '_') + '.json')).write_text(json.dumps({'schema': 1, 'inputIdentity': {'listing_symbol': sym, 'isin': isin, 'currency': cur},
        'jahre': {e: {'waehrung': w, 'werte': {'ttm_net_sales': u}} for e, u, w in jahre}}))


class Basisraten(unittest.TestCase):
    def test_paare_regeln_und_gruppen(self):
        with tempfile.TemporaryDirectory() as t:
            o = Path(t)
            archiv(o, 'NYSE:A', [('2022-12-31', 100, 'USD'), ('2023-12-31', 110, 'USD'), ('2024-12-31', 121, 'USD')])
            archiv(o, 'NYSE:B', [('2022-12-31', 100, 'USD'), ('2023-12-31', 500, 'USD'), ('2024-06-30', 520, 'USD'), ('2025-06-30', 520, 'EUR')])
            archiv(o, 'NYSE:C', [('2022-12-31', 100, 'USD'), ('2023-12-31', 90, 'USD')], isin='US9999999999')
            archiv(o, 'NYSE:X', [('2022-12-31', 100, 'USD'), ('2023-12-31', 150, 'USD')])
            uni = {'stand': 's', 'kandidaten': [{'listing_symbol': 'NYSE:A', 'isin': 'US0000000001', 'sector': 'Tech'},
                                                {'listing_symbol': 'NYSE:B', 'isin': 'US0000000001', 'sector': 'Tech'},
                                                {'listing_symbol': 'NYSE:C', 'isin': 'US0000000002', 'sector': 'Tech'}]}
            d = B.bauen(o, uni)
            self.assertEqual(d['method'], B.METHOD)
            self.assertEqual(d['gruppen']['Tech'], {'n': 2, 'werte': [0.1, 0.1]})
            self.assertEqual(d['gruppen']['alle']['n'], 2, 'X fehlt im Universum')
            self.assertEqual((d['zaehler']['ausserhalb'], d['zaehler']['abstand'], d['zaehler']['waehrung'], d['zaehler']['identitaet']), (1, 1, 1, 1))
            self.assertEqual(d['scoreContribution'], 0)
            self.assertEqual(len(d['eingaben_sha256']), 64)

    def test_schreiben(self):
        with tempfile.TemporaryDirectory() as t:
            o = Path(t); (o / 'roic_archiv').mkdir()
            archiv(o / 'roic_archiv', 'NYSE:A', [('2022-12-31', 100, 'USD'), ('2023-12-31', 80, 'USD')])
            (o / 'cf_universum.json').write_text(json.dumps({'stand': 's', 'kandidaten': [{'listing_symbol': 'NYSE:A', 'sector': 'Tech'}]}))
            B.schreiben(o)
            erst = (o / 'cf_basisraten.json').read_text()
            self.assertEqual(json.loads(erst)['gruppen']['Tech']['werte'], [-0.2])
            B.schreiben(o)
            self.assertEqual((o / 'cf_basisraten.json').read_text(), erst, 'ohne neuen Inhalt unverändert (kein leerer Commit)')


if __name__ == '__main__':
    unittest.main()
