"""Jahresgewinn aus EDINET (gewinn_edinet_v1, seit 06.12.2026)."""
import copy, unittest
import eps_zweitquelle as Z


def edinet(ni=332129e6, eps=98.84, isin='JP3900000005', end='2026-03-31'):
    return {'stocks': {'TSE:7011': {'inputIdentity': {'listing_symbol': 'TSE:7011', 'isin': isin}, 'source_url': 'https://disclosure2.edinet-fsa.go.jp/',
            'berichte': [{'docID': 'S100YHZG', 'edinetCode': 'E02126', 'submitDateTime': '2026-06-24 11:49', 'fileSha256': 'b' * 64, 'standard': 'ifrs',
                          'jahre': [{'end': '2025-03-31', 'fields': {'eps_diluted': 73.02, 'net_income': 245447e6}},
                                    {'end': end, 'fields': {'eps_diluted': eps, 'net_income': ni}}]}]}}}


def daten(ni=245447e6, eps=98.84, sh=3360269122.0, end='2026-03-31', sym='TSE:7011'):
    return {'symbol': sym, 'splits': [], 'annual': {'end': end, 'currency': 'JPY', 'fields': {'eps_trailing': eps, 'net_income': ni, 'weighted_shares': sh}}}


class Gewinn(unittest.TestCase):
    def test_vorjahresgewinn_ersetzt_und_gekennzeichnet(self):
        d = Z.gewinn_edinet_einsetzen(daten(), edinet(), 'JP3900000005')
        a = d['annual']
        self.assertEqual(a['fields']['net_income'], 332129e6)
        q = a['field_sources']['net_income']
        self.assertEqual((q['derivation'], q['docID'], q['ersetzter_wert']), ('gewinn_edinet_v1', 'S100YHZG', 245447e6))
        self.assertIn('Vorjahresgewinn (Stichtag 2025-03-31)', q['grund']); self.assertEqual(len(q['sha256']), 64)
        self.assertEqual(len(Z.gewinn_edinet_einsetzen(d, edinet())['issues']), 1, 'zweiter Lauf ändert nichts')

    def test_fehlender_gewinn(self):
        d = Z.gewinn_edinet_einsetzen(daten(ni=None, sh=None), edinet())
        self.assertEqual(d['annual']['fields']['net_income'], 332129e6); self.assertIn('keinen Jahresgewinn', d['annual']['field_sources']['net_income']['grund'])

    def test_negativfaelle(self):
        def bleibt(d, e=None, isin=None, msg=''):
            vorher = copy.deepcopy(d['annual']['fields'])
            self.assertEqual(Z.gewinn_edinet_einsetzen(d, e or edinet(), isin)['annual']['fields'], vorher, msg)
        bleibt(daten(eps=95.0), msg='EPS weicht ab (Daiichi Sankyo)')
        bleibt(daten(), isin='JP0000000000', msg='falsche ISIN')
        bleibt(daten(end='2025-12-31'), msg='anderer Stichtag')
        bleibt(daten(sym='TSE:6861'), msg='Titel nicht erfasst')
        bleibt(daten(ni=330000e6), msg='Gewinn innerhalb 2 %: nichts zu tun')
        bleibt(daten(sh=1e9), msg='EDINET-Gewinn passt nicht zur Aktienzahl')
        bleibt(daten(), edinet(ni=None), msg='EDINET ohne Gewinn (Hoya)')
        x = daten(); x['symbol'] = 'NYSE:MHI'
        bleibt(x, msg='nicht Japan')


if __name__ == '__main__':
    unittest.main()
