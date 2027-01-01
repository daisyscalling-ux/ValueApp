"""Tests für eigenkapital_geschaeftsbericht_v1 (P109): Beleg, Ablehnungen, Rücknahme, hinterlegte Liste."""
import copy
import unittest

import eigenkapital_bericht as E

HEUTE = '2027-01-02'
EIN = {'listing_symbol': 'XETR:X', 'isin': 'DE0000000001', 'currency': 'EUR', 'geschaeftsjahr_ende': '2025-12-31', 'eigenkapital': 33e9, 'gewinn': 6e9,
       'bilanzsumme': 280e9, 'source_url': 'https://x.de/b.pdf', 'sha256': 'a' * 64, 'seite': 'S. 225', 'beleg': 'Equity 33', 'reviewed_on': '2027-01-01',
       'review_expires': '2027-12-31'}


def datei(**f):
    return {'symbol': 'XETR:X', 'annual': {'end': '2025-12-31', 'currency': 'EUR', 'fields': {'net_income': 6e9, 'total_assets': 280e9, 'equity': None, **f}}}


def lauf(d=None, isin='DE0000000001', heute=HEUTE, **e):
    return E.einsetzen(d or datei(), isin, heute, {'eintraege': [{**EIN, **e}]})['annual']


class Eigenkapital(unittest.TestCase):
    def test_belegt(self):
        d = datei()
        a = lauf(d)
        self.assertEqual(a['fields']['equity'], 33e9)
        q = a['field_sources']['equity']
        self.assertEqual((q['derivation'], q['wert'], q['end'], q['inputIdentity']['isin']), (E.METHODE, 33e9, '2025-12-31', 'DE0000000001'))
        self.assertIsNone(d['annual']['fields']['equity'], 'Eingabe bleibt unverändert')

    def test_ablehnungen(self):
        for e in ({'isin': 'DE0000000002'}, {'listing_symbol': 'XETR:Y'}, {'currency': 'USD'}, {'geschaeftsjahr_ende': '2024-12-31'}, {'gewinn': 6.1e9},
                  {'bilanzsumme': 290e9}, {'eigenkapital': -1.0}, {'eigenkapital': 300e9}, {'sha256': 'a'}, {'source_url': 'http://x'}, {'seite': ''},
                  {'review_expires': '2027-01-01'}, {'reviewed_on': '2027-01-03'}, {'eigenkapital': '33'}):
            self.assertIsNone(lauf(**e)['fields']['equity'], e)
        self.assertIsNone(lauf(isin=None)['fields']['equity'])
        self.assertIsNone(lauf(datei(net_income=None))['fields']['equity'])

    def test_vorhandener_wert_bleibt(self):
        a = lauf(datei(equity=30e9))
        self.assertEqual(a['fields']['equity'], 30e9)
        self.assertNotIn('field_sources', a)

    def test_ruecknahme(self):
        d = {'symbol': 'XETR:X', 'annual': lauf()}
        self.assertNotIn('equity', E.ohne_ersatz(d)['annual']['fields'])
        self.assertEqual(d['annual']['fields']['equity'], 33e9)
        self.assertIsNone(E.einsetzen(copy.deepcopy(d), 'DE0000000001', '2028-01-01', {'eintraege': [EIN]})['annual']['fields'].get('equity'), 'abgelaufen')
        fremd = datei(equity=1.0)
        self.assertIs(E.ohne_ersatz(fremd), fremd)

    def test_hinterlegte_liste(self):
        l = E.liste_laden()['eintraege']
        self.assertEqual([e['listing_symbol'] for e in l], ['XETR:MUV2', 'SIX:BEAN'])
        self.assertTrue(all(E.gueltig(e, HEUTE) for e in l))


if __name__ == '__main__':
    unittest.main()
