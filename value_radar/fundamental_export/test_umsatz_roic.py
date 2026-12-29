"""Tests für umsatz_roic_jahr_v1 (P97): Beleg, Ablehnungen, Rücknahme und Abgleich mit dem Vorstand."""
import copy
import unittest

import umsatz_roic as U
from export_fundamentals import preserve_annual

HEUTE = '2026-12-29'
ISIN = 'US1331311027'
ENDEN = ('2025-03-31', '2025-06-30', '2025-09-30', '2025-12-31')
SEC_Q = {'source': 'SEC companyfacts / US-GAAP', 'derivation': 'same_filing_prior_year'}


def titel():
    return {'symbol': 'NYSE:CPT', 'retrieved_at': '2026-12-29T12:00:00+00:00', 'issues': [],
            'annual': {'end': '2025-12-31', 'period_type': 'annual', 'currency': 'USD', 'source': 'SEC companyfacts / US-GAAP',
                       'fields': {'revenue': 13e6, 'net_income': 400e6, 'eps_trailing': 3.54, 'revenue_growth': 0.8},
                       'field_sources': {'revenue_growth': dict(SEC_Q)}},
            'quartal_guv': {'usable': True, 'currency': 'USD', 'quartale': [{'quarter_end': e, 'revenue': 400e6, 'net_income': 100e6} for e in ENDEN]},
            'quartal_ist': {'quartale': [{'quarter_end': e, 'revenue': 400e6} for e in ENDEN[2:]]}}


def archiv():
    j = lambda w: {'waehrung': 'USD', 'zuletzt': '2026-12-29', 'werte': {'ttm_net_sales': w}}
    return {'method': 'roic_annual_archive_v1', 'inputIdentity': {'listing_symbol': 'NYSE:CPT', 'isin': ISIN, 'currency': 'USD'},
            'jahre': {'2024-12-31': j(1.55e9), '2025-12-31': j(1.6e9)}}


def lauf(t=None, a=None, isin=ISIN):
    return U.einsetzen(t or titel(), a or archiv(), isin, HEUTE)


class Test(unittest.TestCase):
    def test_ersatz(self):
        r = lauf()
        f, q = r['annual']['fields'], r['annual']['field_sources']['revenue']
        self.assertEqual(f['revenue'], 1.6e9)
        self.assertAlmostEqual(f['revenue_growth'], 1.6 / 1.55 - 1)
        self.assertEqual((f['net_income'], f['eps_trailing']), (400e6, 3.54))
        self.assertEqual((q['derivation'], q['ersetzter_wert'], q['beleg']['quartalssumme'], len(q['beleg']['yahoo_quartale'])), (U.METHODE, 13e6, 1.6e9, 2))
        self.assertEqual(len(q['sha256']), 64)

    def test_wiederholt_gleich_und_ruecknahme(self):
        r = lauf()
        self.assertEqual(lauf(copy.deepcopy(r)), r)
        self.assertEqual(U.ohne_ersatz(r), titel())
        self.assertEqual(r['annual']['fields']['revenue'], 1.6e9)   # Kopie, Eingabe unverändert
        self.assertEqual(U.einsetzen(r, None, ISIN, HEUTE), titel())   # Beleg entfällt: SEC-Wert
        self.assertIsNone(U.ohne_ersatz(None))

    def test_ohne_vorjahr_wachstum_offen(self):
        a = archiv()
        del a['jahre']['2024-12-31']
        r = lauf(a=a)
        self.assertEqual(r['annual']['fields']['revenue'], 1.6e9)
        self.assertNotIn('revenue_growth', r['annual']['fields'])
        self.assertNotIn('revenue_growth', r['annual']['field_sources'])
        self.assertEqual(U.ohne_ersatz(r), titel())

    def test_ablehnungen(self):
        def t(pfad, wert):
            x = titel()
            y = x
            for k in pfad[:-1]:
                y = y[k]
            y[pfad[-1]] = wert
            return x
        faelle = {
            'unter 10 %': t(('annual', 'fields', 'revenue'), 1.45e9), 'Gewinn': t(('annual', 'fields', 'net_income'), 401e6),
            'Quelle Yahoo': t(('annual', 'source'), 'Yahoo annual statements'), 'Währung': t(('annual', 'currency'), 'EUR'),
            'Yahoo-Ersatz geht vor': t(('annual', 'field_sources', 'revenue'), {'derivation': 'umsatz_ersatz_gesamtumsatz_v1'}),
            'Quartale nicht nutzbar': t(('quartal_guv', 'usable'), False), 'Quartal ohne Umsatz': t(('quartal_guv', 'quartale', 1, 'revenue'), None),
            'Quartalssumme': t(('quartal_guv', 'quartale', 0, 'revenue'), 440e6), 'Lücke': t(('quartal_guv', 'quartale', 0, 'quarter_end'), '2024-12-31'),
            'Yahoo widerspricht (Honeywell)': t(('quartal_ist', 'quartale', 1, 'revenue'), 380e6),
            'nur ein Yahoo-Quartal': t(('quartal_ist', 'quartale'), titel()['quartal_ist']['quartale'][:1]), 'Stichtag': t(('annual', 'end'), '2025-12-15')}
        for name, x in faelle.items():
            with self.subTest(name):
                self.assertEqual(lauf(copy.deepcopy(x)), x)
        for name, k, w in (('ISIN', 'isin', 'US0000000000'), ('Notierung', 'listing_symbol', 'NYSE:XYZ'), ('Währung', 'currency', 'EUR')):
            with self.subTest(name):
                a = archiv()
                a['inputIdentity'][k] = w
                self.assertEqual(lauf(a=a), titel())
        self.assertEqual(lauf(isin='US0000000000'), titel())
        a = archiv()
        a['jahre']['2025-12-31']['zuletzt'] = '2026-11-20'   # älter als 30 Tage
        self.assertEqual(lauf(a=a), titel())

    def test_vorstand_ist_keine_zweitquelle(self):
        """Ohne Rücknahme würde der Abgleich den ROIC-Umsatz als fremden Jahreswert übernehmen und falsch kennzeichnen."""
        alt = {**lauf(), 'retrieved_at': '2026-12-28T12:00:00+00:00'}
        neu = preserve_annual(titel(), U.ohne_ersatz(alt))
        self.assertEqual(neu['annual']['fields']['revenue'], 13e6)
        r = lauf(neu)
        self.assertEqual((r['annual']['fields']['revenue'], r['annual']['field_sources']['revenue']['derivation']), (1.6e9, U.METHODE))


if __name__ == '__main__':
    unittest.main()
