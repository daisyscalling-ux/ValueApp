"""Fehlendes Geschäftsjahr der Cashflow-Reihe aus EDINET (cash_edinet_v1, seit 28.12.2026, P91)."""
import copy, unittest
import cash_edinet as C

ISIN, S, HEUTE = 'JP3205800000', 'TSE:4452', '2026-12-28'
IDENT = {'listing_symbol': S, 'isin': ISIN, 'currency': 'JPY'}


def daten(*, sym=S, cur='JPY'):
    j = lambda e, n: {'end': e, 'currency': cur, 'fields': {'operating_cashflow': 2e11, 'capex': 7e10, 'net_income': n}}
    return {'symbol': sym, 'cash_history': {'method': 'yahoo_annual_cash_history_v1', 'annuals': [j('2023-12-31', 4.387e10), j('2024-12-31', 1.07767e11)]}}


def cash(ident=None, retrieved='2026-12-28T00:20:37+00:00', abl='gross_ppe_plus_intangibles', **o):
    f = {'operating_cashflow': 1.9968e11, 'capex': 7.0845e10, **o.pop('fields', {})}
    a = {'state': 'available', 'conflicts': [], 'start': '2025-01-01', 'end': '2025-12-31', 'currency': 'JPY', 'docID': 'S100XT6G', 'fileSha256': 'b' * 64,
         'source_url': 'https://disclosure2.edinet-fsa.go.jp/', 'fields': f, 'field_sources': {'capex': {'derivation': abl}}, **o}
    return {'stocks': {S: {'inputIdentity': ident or IDENT, 'retrievedAt': retrieved, 'annual': a}}}


def gewinne(alt=1.07767e11, doc='S100XT6G', ident=None):
    return {'stocks': {S: {'inputIdentity': ident or IDENT, 'berichte': [{'docID': doc, 'submitDateTime': '2026-03-25 09:14', 'jahre': [
        {'end': '2024-12-31', 'fields': {'net_income': alt}}, {'end': '2025-12-31', 'fields': {'net_income': 1.20081e11}}]}]}}}


class CashEdinet(unittest.TestCase):
    def test_ergaenzt_als_eigener_block(self):
        d = daten(); vorher = copy.deepcopy(d['cash_history']['annuals'])
        h = C.einsetzen(d, cash(), gewinne(), ISIN, HEUTE)['cash_history']
        self.assertEqual(h['annuals'], vorher)
        e = h['edinet']
        self.assertEqual((e['method'], e['docID'], e['end'], e['fields']['net_income']), ('cash_edinet_v1', 'S100XT6G', '2025-12-31', 1.20081e11))
        self.assertEqual((e['isin'], len(e['sha256']), e['gewinn_vergleich']['end']), (ISIN, 64, '2024-12-31'))
        einmal = copy.deepcopy(d); self.assertEqual(C.einsetzen(d, cash(), gewinne(), ISIN, HEUTE), einmal, 'zweiter Lauf ändert nichts')

    def test_entfaellt_wenn_yahoo_liefert(self):
        d = C.einsetzen(daten(), cash(), gewinne(), ISIN, HEUTE)
        d['cash_history']['annuals'].append({'end': '2025-12-31', 'currency': 'JPY', 'fields': {'net_income': 1.2e11}})
        h = C.einsetzen(d, cash(), gewinne(), ISIN, HEUTE)['cash_history']
        self.assertNotIn('edinet', h); self.assertNotIn('edinet_status', h)

    def test_negativfaelle_mit_grund(self):
        x = {**IDENT, 'isin': 'JP0000000000'}
        for t, d, c, g, isin, grund in (
                ('ISIN der Zeile', daten(), cash(), gewinne(), 'JP0000000000', 'Identität'), ('ohne ISIN', daten(), cash(), gewinne(), None, 'Identität'),
                ('Identität Gewinn', daten(), cash(), gewinne(ident=x), ISIN, 'Identität'), ('Identität Cashflow', daten(), cash(ident=x), gewinne(), ISIN, 'Identität'),
                ('Yahoo in USD', daten(cur='USD'), cash(), gewinne(), ISIN, 'Währung'), ('kurzes Jahr', daten(), cash(start='2025-07-01'), gewinne(), ISIN, 'volles'),
                ('Lücke', daten(), cash(start='2026-01-01', end='2026-12-20'), gewinne(), ISIN, 'schließt nicht'),
                ('Abruf alt', daten(), cash(retrieved='2025-10-01T00:00:00+00:00'), gewinne(), ISIN, 'zu alt'),
                ('Investitionen fehlen', daten(), cash(fields={'capex': None}), gewinne(), ISIN, 'nicht belegt'), ('Ableitung', daten(), cash(abl='x'), gewinne(), ISIN, 'nicht belegt'),
                ('Konflikt', daten(), cash(conflicts=['x']), gewinne(), ISIN, 'nicht belegt'), ('anderer Bericht', daten(), cash(), gewinne(doc='S1000000'), ISIN, 'desselben Berichts'),
                ('Gewinn weicht ab', daten(), cash(), gewinne(alt=1.1e11), ISIN, 'weicht ab')):
            h = C.einsetzen(d, c, g, isin, HEUTE)['cash_history']
            self.assertNotIn('edinet', h, t); self.assertIn(grund, h['edinet_status'], t)

    def test_nicht_betroffen(self):
        for d, c in ((daten(sym='NYSE:FTV'), cash()), (daten(), {}), ({'symbol': S, 'cash_history': None}, cash())):
            self.assertEqual(C.einsetzen(copy.deepcopy(d), c, gewinne(), ISIN, HEUTE), d)

    def test_konstanten_wie_in_der_app(self):
        import pathlib
        t = (pathlib.Path(__file__).resolve().parents[1] / 'risk_precompute/src/lib/cash-conversion.ts').read_text(encoding='utf-8')
        self.assertIn(f"CASH_EDINET_METHODE='{C.METHODE}',CASH_EDINET_TOLERANZ={C.GEWINN_TOLERANZ}", t)
        for a in C.ABLEITUNGEN:
            self.assertIn(f"'{a}'", t)


if __name__ == '__main__':
    unittest.main()
