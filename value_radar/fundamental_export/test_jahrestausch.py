"""Vertauschte Geschäftsjahre (jahrestausch_edinet_v1) und Bestätigung bei EDINET-Gewinn, seit 22.12.2026, P47."""
import copy, unittest
import jahrestausch as J, yahoo_bestaetigung as B
from test_gewinn_edinet import edinet

ISIN = 'JP3900000005'
JETZT = '2026-12-22T18:00:00+00:00'


def zeilen():
    z = lambda ende, u, e, ni, eps: {'period_type': 'annual', 'period_end_date': ende, 'currency': 'JPY', 'is_sales_revenue_turnover': u, 'is_oper_income': e,
                                     'is_gross_profit': u / 5, 'is_int_expense': 1e9, 'is_net_income': ni, 'diluted_eps': eps}
    return [z('2026-03-31', 4361e9, 357e9, 245447e6, 73.04), z('2025-03-31', 4974e9, 415e9, 332129e6, 98.81)]


def ed(**kw):
    d = edinet(**kw)
    for j in d['stocks']['TSE:7011']['berichte'][0]['jahre']:
        j['standard'] = 'ifrs'
    return d


def daten():
    return {'symbol': 'TSE:7011', 'splits': [], 'retrieved_at': JETZT, 'annual_retrieved_at': '2026-12-07T20:00:00+00:00', 'issues': [],
            'annual': {'end': '2026-03-31', 'currency': 'JPY', 'period_type': 'annual', 'source': 'Yahoo annual statements',
                       'fields': {'revenue': 4361e9, 'ebit': 357e9, 'gross_profit': 871e9, 'ebitda': 367e9, 'net_income': 332129e6, 'eps_trailing': 98.84,
                                  'equity': 3088e9, 'interest_expense': 1e9, 'operating_cashflow': None},
                       'field_sources': {'net_income': {'derivation': 'gewinn_edinet_v1', 'end': '2026-03-31', 'docID': 'S100YHZG', 'ersetzter_wert': 245447e6}}},
            'yahoo_abschluss': {'methode': B.DIAGNOSE_METHODE, 'grund': 'umsatz_fehlt', 'vergleich': {'stichtag': '2026-03-31', 'waehrung': 'JPY',
                                'werte': {'net_income': 245447e6, 'operating_cashflow': None}}},
            'per_share': {'jahre': [{'end': '2025-03-31', 'currency': 'JPY', 'fields': {'eps_diluted': 98.84, 'net_income': 332129e6}},
                                    {'end': '2026-03-31', 'currency': 'JPY', 'fields': {'eps_diluted': 98.84, 'net_income': 245447e6}}]},
            'quartal_ist': {'quartale': [{'quarter_end': '2026-06-30', 'revenue': 1.0}, {'quarter_end': '2026-03-31', 'revenue': 2.0, 'net_income_common': 3.0}]},
            'quartal_guv': {'quartale': [{'quarter_end': '2026-03-31', 'revenue': 2.0, 'net_income': 3.0, 'ebit': 1.0, 'eps_diluted': 4.0}]}}


def lauf(d, e=None, z=zeilen, isin=ISIN, alt=None):
    return J.reihen(J.abschluss(d, alt, e or ed(), lambda s: z(), isin, JETZT))


class Tausch(unittest.TestCase):
    def test_abschluss_und_reihen_berichtigt(self):
        d = lauf(daten()); f = d['annual']['fields']
        self.assertEqual((f['revenue'], f['ebit'], f['net_income'], f['ebitda'], f['equity']), (4974e9, 415e9, 332129e6, None, 3088e9))
        self.assertAlmostEqual(f['revenue_growth'], 4974 / 4361 - 1)
        self.assertEqual(d['annual']['field_sources']['revenue']['derivation'], J.METHODE)
        self.assertEqual([j['fields'] for j in d['per_share']['jahre']], [{'eps_diluted': 73.02, 'net_income': 245447e6}, {'eps_diluted': 98.84, 'net_income': 332129e6}])
        self.assertEqual([q['revenue'] for q in d['quartal_ist']['quartale']], [1.0, None])
        self.assertIsNone(d['quartal_guv']['quartale'][0]['net_income'])
        self.assertIsNone(d['quartal_guv']['quartale'][0]['eps_diluted'])
        zwei = lauf(copy.deepcopy(d))
        self.assertEqual(zwei, d, 'zweiter Lauf ändert nichts')

    def test_ohne_roic_antwort_gilt_der_beleg_des_vorstands(self):
        alt = lauf(daten())
        def weg(): raise OSError
        self.assertEqual(lauf(daten(), z=weg, alt=alt)['annual']['fields']['revenue'], 4974e9)
        self.assertNotIn('jahrestausch', lauf(daten(), z=weg))
        alt['jahrestausch']['end'] = '2025-03-31'
        self.assertNotIn('jahrestausch', lauf(daten(), z=weg, alt=alt))

    def test_negativfaelle(self):
        def bleibt(msg, d=None, **kw):
            d = d or daten(); v = copy.deepcopy(d['annual']['fields'])
            r = lauf(d, **kw); self.assertNotIn('jahrestausch', r, msg); self.assertEqual(r['annual']['fields'], v, msg)
        bleibt('falsche ISIN', isin='JP0000000000'); bleibt('ISIN fehlt', isin=None)
        def aend(i, **k):
            def z():
                x = zeilen(); x[i].update(k); return x
            return z
        bleibt('Gewinn passt nicht über Kreuz', z=aend(1, is_net_income=330000e6))
        bleibt('EPS passt nicht über Kreuz', z=aend(1, diluted_eps=90.0))
        bleibt('Anbieter hat berichtigt', z=aend(0, is_net_income=332129e6))
        bleibt('Vorjahr laut EDINET anders', z=aend(0, is_net_income=250000e6))
        bleibt('andere Währung', z=aend(1, currency='USD'))
        bleibt('Quartalszeile', z=aend(1, period_type='quarterly'))
        d = daten(); d['annual']['fields']['revenue'] = 4000e9; bleibt('Umsatz aus keiner der Zeilen', d)
        d = daten(); d['annual']['field_sources'] = {}; bleibt('kein EDINET-Ersatz', d)
        d = daten(); d['symbol'] = 'NYSE:X'; bleibt('nicht Japan', d)

    def test_standardwechsel_im_vorjahr(self):
        e = ed(); e['stocks']['TSE:7011']['berichte'][0]['jahre'][0].update(standard='jgaap', fields={'net_income': 1.0, 'eps_diluted': 1.0})
        self.assertEqual(lauf(daten(), e)['per_share']['jahre'][0]['fields'], {'eps_diluted': 73.04, 'net_income': 245447e6})


class Bestaetigung(unittest.TestCase):
    def test_ersetzter_anbieterwert_wird_verglichen(self):
        d = B.bestaetigen(daten())
        self.assertEqual(d['yahoo_abschluss']['bestaetigung'], 'bestaetigt'); self.assertIsNotNone(B.gueltig(d))
        d['annual_bestaetigung']['verglichen']['net_income']['gehalten'] = 1.0; self.assertIsNone(B.gueltig(d))

    def test_nicht_bestaetigt(self):
        def grund(d): return B.bestaetigen(d)['yahoo_abschluss']['bestaetigung']
        d = daten(); d['yahoo_abschluss']['vergleich']['werte']['net_income'] = 332129e6; self.assertEqual(grund(d), 'wert_abweichend')
        d = daten(); d['annual']['fields']['operating_cashflow'] = 5e9; self.assertEqual(grund(d), 'wert_fehlt')
        d = daten(); d['annual']['field_sources']['net_income']['ersetzter_wert'] = None; self.assertEqual(grund(d), 'wert_fehlt')  # seit 26.12.2026 (P79): Vorwert offen, Bilanzwerte fehlen hier
        d = daten(); d['annual']['field_sources']['net_income']['derivation'] = 'andere'; self.assertEqual(grund(d), 'abgeleiteter_wert')
        d = daten(); d['annual']['field_sources']['net_income']['end'] = '2025-03-31'; self.assertEqual(grund(d), 'abgeleiteter_wert')
        d = daten(); d['annual']['field_sources'] = {}; d['annual']['fields']['net_income'] = 245447e6; self.assertEqual(grund(d), 'wert_fehlt', 'ohne EDINET bleibt der Cashflow Pflicht')


if __name__ == '__main__':
    unittest.main()
