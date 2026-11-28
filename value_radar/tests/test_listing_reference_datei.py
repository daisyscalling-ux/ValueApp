"""Geprüfte Notierungskorrekturen (reviewed_listing_reference.json): Aufbau jedes Eintrags, seit 28.11.2026."""
import datetime as dt, json, os, sys, unittest
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'risk_precompute'))
from listing_reference import apply_reference, korrigierte_isin
from news_identity import valid_isin

DATEI = Path(__file__).resolve().parents[1] / 'reviewed_listing_reference.json'


class Datei(unittest.TestCase):
    def test_jeder_eintrag_vollstaendig_und_geprueft(self):
        eintraege = json.loads(DATEI.read_text(encoding='utf-8'))
        self.assertEqual(len({e['listing_symbol'] for e in eintraege}), len(eintraege), 'je Notierung ein Eintrag')
        for e in eintraege:
            with self.subTest(e['listing_symbol']):
                self.assertTrue(valid_isin(e['isin']))
                self.assertTrue(all(valid_isin(i) for i in e['accepted_input_isins']))
                self.assertIn(e['isin'], e['accepted_input_isins'])
                self.assertTrue(e['sources'] and all(q.startswith('https://') for q in e['sources']))
                von, bis = dt.date.fromisoformat(e['reviewed_at']), dt.date.fromisoformat(e['review_until'])
                self.assertTrue(0 < (bis - von).days <= 183, 'Prüfung gilt höchstens rund sechs Monate (App: 183 Tage)')

    def test_vw_vorzug_und_volvo_b(self):
        heute = dt.date(2026, 11, 28)
        vw = apply_reference({'listing_symbol': 'XETR:VOW3', 'ticker': 'VOW3.DE', 'currency': 'EUR', 'isin': 'DE0007664005', 'name': 'Volkswagen AG', 'name_full': 'Volkswagen AG'}, heute)
        self.assertEqual((vw['listing_reference_status'], vw['isin'], vw['share_class']), ('applied', 'DE0007664039', 'Vorzug'))
        self.assertEqual(korrigierte_isin('DE0007664005', vw)['nach'], 'DE0007664039')
        self.assertFalse(korrigierte_isin('DE0007664099', vw), 'fremde Ausgangs-ISIN')
        self.assertIsNone(korrigierte_isin('DE0007664039', vw), 'schon korrigiert')
        vo = apply_reference({'listing_symbol': 'STO:VOLV_B', 'ticker': 'VOLV-B.ST', 'currency': 'SEK', 'isin': 'SE0000115420', 'name': 'Volvo AB Class A', 'name_full': 'Volvo AB Class A'}, heute)
        self.assertEqual((vo['listing_reference_status'], vo['isin'], vo['name'], vo['share_class']), ('applied', 'SE0000115446', 'AB Volvo', 'B'))
        # falsche Währung oder unbekannte Ausgangs-ISIN: verworfen statt angepasst
        self.assertEqual(apply_reference({'listing_symbol': 'STO:VOLV_B', 'ticker': 'VOLV-B.ST', 'currency': 'EUR', 'isin': 'SE0000115420', 'name_full': 'Volvo AB Class A'}, heute)['listing_reference_status'], 'input_mismatch')
        self.assertEqual(apply_reference({'listing_symbol': 'STO:VOLV_B', 'ticker': 'VOLV-B.ST', 'currency': 'SEK', 'isin': 'SE0000115438', 'name_full': 'Volvo AB Class A'}, heute)['listing_reference_status'], 'input_mismatch')
        self.assertEqual(apply_reference({'listing_symbol': 'XETR:VOW3', 'ticker': 'VOW3.DE', 'currency': 'EUR', 'isin': 'DE0007664005', 'name_full': 'Volkswagen AG'}, dt.date(2027, 6, 1))['listing_reference_status'], 'expired')


if __name__ == '__main__':
    unittest.main()
