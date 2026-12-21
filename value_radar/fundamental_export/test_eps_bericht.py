"""EPS aus dem Geschäftsbericht (eps_geschaeftsbericht_v1, seit 21.12.2026): Fall OHB und Negativfälle."""
import copy
import datetime as dt
import unittest

import eps_bericht as B

HEUTE = dt.date(2026, 12, 22)
E25 = {'method': B.METHODE, 'listing_symbol': 'XETR:OHB', 'isin': 'DE0005936124', 'name': 'OHB SE', 'geschaeftsjahr_ende': '2025-12-31',
       'waehrung': 'EUR', 'eps_verwaessert': 2.61, 'eps_unverwaessert': 2.61, 'gewinn_aktionaere': 49950000.0, 'aktien_durchschnitt': 19152920,
       'source_url': 'https://www.ohb.de/wp-content/uploads/2026/06/OHB_GB2025_E_safe.pdf', 'sha256': 'a' * 64, 'seite': 'PDF-Seite 42',
       'beleg': 'Test', 'reviewed_on': '2026-12-21', 'review_expires': '2027-12-21'}
E24 = {**E25, 'geschaeftsjahr_ende': '2024-12-31', 'eps_verwaessert': -0.01, 'eps_unverwaessert': -0.01, 'gewinn_aktionaere': -196000.0}
LISTE = {'method': B.METHODE, 'eintraege': [E25, E24]}


def datei(**kw):
    d = {'symbol': 'XETR:OHB', 'splits': [], 'issues': ['EPS weiter offen: ROIC für diesen Titel nicht belegt'],
         'annual': {'end': '2025-12-31', 'currency': 'EUR', 'missing_fields': ['eps_trailing'],
                    'fields': {'net_income': 49950000.0, 'eps_trailing': None, 'weighted_shares': None}},
         'annual_diagnostics': {'missing_fields': ['eps_trailing', 'cash']},
         'per_share': {'method': 'yahoo_annual_per_share_v1', 'jahre': [
             {'end': '2024-12-31', 'currency': 'EUR', 'fields': {'eps_diluted': None, 'net_income': -196000.0}},
             {'end': '2025-12-31', 'currency': 'EUR', 'fields': {'eps_diluted': None, 'net_income': 49950000.0}}]}}
    d.update(kw)
    return d


class Einsetzen(unittest.TestCase):
    def test_ohb_jahresabschluss_und_jahre(self):
        d = B.einsetzen(datei(), 'DE0005936124', LISTE, HEUTE)
        a = d['annual']
        self.assertEqual((a['fields']['eps_trailing'], a['fields']['weighted_shares']), (2.61, 19152920.0))
        q = a['field_sources']['eps_trailing']
        self.assertEqual((q['derivation'], q['end'], q['seite'], len(q['sha256'])), (B.METHODE, '2025-12-31', 'PDF-Seite 42', 64))
        self.assertTrue(q['source_url'].startswith('https://'))
        self.assertNotIn('eps_trailing', a['missing_fields']); self.assertEqual(d['annual_diagnostics']['missing_fields'], ['cash'])
        self.assertFalse(any(i.startswith('EPS weiter offen') for i in d['issues']))
        self.assertIn('EPS aus dem Geschäftsbericht (2025, PDF-Seite 42)', d['issues'])
        jahre = d['per_share']['jahre']
        self.assertEqual([j['fields']['eps_diluted'] for j in jahre], [-0.01, 2.61], 'Verlustjahr bleibt negativ')
        self.assertEqual(jahre[0]['feld_quellen']['eps_diluted']['derivation'], B.METHODE)

    def test_anbieterwert_hat_vorrang(self):
        d = datei(); d['annual']['fields']['eps_trailing'] = 2.5; d['per_share']['jahre'][1]['fields']['eps_diluted'] = 2.5
        d = B.einsetzen(d, 'DE0005936124', LISTE, HEUTE)
        self.assertEqual(d['annual']['fields']['eps_trailing'], 2.5); self.assertNotIn('field_sources', d['annual'])
        self.assertEqual(d['per_share']['jahre'][1]['fields']['eps_diluted'], 2.5)

    def test_falsche_isin_und_unbekannte_isin(self):
        for isin in ('DE0005936125', None):
            d = B.einsetzen(datei(), isin, LISTE, HEUTE)
            self.assertIsNone(d['annual']['fields']['eps_trailing'])
            self.assertIn('EPS aus dem Geschäftsbericht verworfen: ISIN abweichend oder unbekannt', d['issues'])

    def test_abgelaufene_pruefung_und_fehlende_belege(self):
        for e in ({**E25, 'review_expires': '2026-12-21'}, {**E25, 'reviewed_on': '2026-12-23'}, {**E25, 'sha256': 'kurz'},
                  {**E25, 'source_url': 'http://www.ohb.de/x.pdf'}, {**E25, 'seite': ''}, {**E25, 'eps_verwaessert': None},
                  {**E25, 'method': 'anders'}):
            d = B.einsetzen(datei(), 'DE0005936124', {'method': B.METHODE, 'eintraege': [e]}, HEUTE)
            self.assertIsNone(d['annual']['fields']['eps_trailing'], e)

    def test_gewinn_waehrung_und_jahr_muessen_passen(self):
        d = datei(); d['annual']['fields']['net_income'] = 52000000.0   # 4 % daneben
        d = B.einsetzen(d, 'DE0005936124', {'method': B.METHODE, 'eintraege': [E25]}, HEUTE)
        self.assertIsNone(d['annual']['fields']['eps_trailing'])
        self.assertTrue(any('Jahresgewinn abweichend' in i for i in d['issues']))
        d = datei(); d['annual']['currency'] = 'USD'
        d = B.einsetzen(d, 'DE0005936124', {'method': B.METHODE, 'eintraege': [E25]}, HEUTE)
        self.assertTrue(any('Währung abweichend' in i for i in d['issues']))
        d = datei(); d['annual']['end'] = '2026-12-31'
        d = B.einsetzen(d, 'DE0005936124', {'method': B.METHODE, 'eintraege': [E25]}, HEUTE)
        self.assertIsNone(d['annual']['fields']['eps_trailing'], 'anderes Geschäftsjahr: still offen')
        d = datei(); d['annual']['fields']['net_income'] = None
        self.assertIsNone(B.einsetzen(d, 'DE0005936124', LISTE, HEUTE)['annual']['fields']['eps_trailing'])

    def test_split_nach_stichtag_und_andere_notierung(self):
        d = B.einsetzen(datei(splits=[{'date': '2026-03-01', 'ratio': 2}]), 'DE0005936124', LISTE, HEUTE)
        self.assertIsNone(d['annual']['fields']['eps_trailing'])
        self.assertEqual([j['fields']['eps_diluted'] for j in d['per_share']['jahre']], [None, None])
        self.assertIn('EPS aus dem Geschäftsbericht nicht eingesetzt: Aktiensplit nach dem Stichtag', d['issues'])
        andere = datei(symbol='XETR:SAP'); vorher = copy.deepcopy(andere)
        self.assertEqual(B.einsetzen(andere, 'DE0007164600', LISTE, HEUTE), vorher)

    def test_aktienzahl_nur_ohne_verwaesserung(self):
        e = {**E25, 'eps_unverwaessert': 2.65}
        d = B.einsetzen(datei(), 'DE0005936124', {'method': B.METHODE, 'eintraege': [e]}, HEUTE)
        self.assertEqual(d['annual']['fields']['eps_trailing'], 2.61); self.assertIsNone(d['annual']['fields']['weighted_shares'])

    def test_repo_liste(self):
        """Die eingecheckte Liste ist gültig und passt zur OHB-Datei (Gewinn laut Yahoo = Aktionärsanteil laut Bericht)."""
        liste = B.liste_laden()
        self.assertEqual(len(liste['eintraege']), 4)
        self.assertTrue(all(B.eintrag_gueltig(e, HEUTE) for e in liste['eintraege']))
        self.assertEqual(sorted(e['geschaeftsjahr_ende'][:4] for e in liste['eintraege']), ['2022', '2023', '2024', '2025'])
        for e in liste['eintraege']:
            s = e['aktien_durchschnitt']
            self.assertAlmostEqual(e['gewinn_aktionaere'] / s, e['eps_verwaessert'], delta=0.006, msg=e['geschaeftsjahr_ende'])


if __name__ == '__main__':
    unittest.main()
