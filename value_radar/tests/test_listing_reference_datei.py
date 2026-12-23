"""Geprüfte Notierungskorrekturen (reviewed_listing_reference.json): Aufbau jedes Eintrags, seit 28.11.2026."""
import datetime as dt, json, os, sys, unittest
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'risk_precompute'))
from listing_reference import apply_reference, gleiche_notierung, hinterlegungsschein, korrigierte_isin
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


    def test_aktienklassen_p56(self):
        """P56 (23.12.2026): 22 Notierungen trugen die ISIN der anderen Aktienklasse."""
        heute = dt.date(2026, 12, 23)
        neu = [e for e in json.loads(DATEI.read_text(encoding='utf-8')) if e['reviewed_at'] == '2026-12-23']
        self.assertEqual(len(neu), 23)  # 22 Aktienklassen und der Partizipationsschein von Roche
        for e in neu:
            with self.subTest(e['listing_symbol']):
                alt = next(i for i in e['accepted_input_isins'] if i != e['isin'])
                self.assertEqual(set(e['evidence']), {alt, e['isin']}, 'Beleg für beide Klassen')
                self.assertTrue(e['share_class'])
                z = apply_reference({'listing_symbol': e['listing_symbol'], 'ticker': e['ticker'], 'currency': e['currency'], 'isin': alt, 'name_full': e['accepted_input_names'][0]}, heute)
                self.assertEqual((z['listing_reference_status'], z['isin']), ('applied', e['isin']))
                self.assertEqual(korrigierte_isin(alt, z)['nach'], e['isin'])
                self.assertEqual(apply_reference(z, heute)['isin'], e['isin'], 'zweimal anwenden ändert nichts')
        # GOOGL bleibt unberührt und behält als einzige die ISIN der Klasse A.
        g = {'listing_symbol': 'NASDAQ:GOOGL', 'ticker': 'GOOGL', 'currency': 'USD', 'isin': 'US02079K3059', 'name_full': 'Alphabet Inc.'}
        self.assertEqual(apply_reference(g, heute), g)

    def test_gleiche_notierung(self):
        h = dt.date(2026, 12, 23)
        self.assertTrue(gleiche_notierung('NASDAQ:GOOG', 'US02079K3059', 'US02079K1079', h))
        self.assertTrue(gleiche_notierung(None, 'US02079K3059', 'US02079K3059', h))
        self.assertTrue(gleiche_notierung('NASDAQ:GOOG', None, 'US02079K1079', h), 'fehlende ISIN wie bisher kein Bruch')
        self.assertFalse(gleiche_notierung('NASDAQ:GOOGL', 'US02079K3059', 'US02079K1079', h), 'andere Notierung')
        self.assertFalse(gleiche_notierung('NASDAQ:GOOG', 'US02079K3059', 'US0231351067', h), 'fremde ISIN')
        self.assertFalse(gleiche_notierung('NASDAQ:GOOG', 'US02079K3059', 'US02079K1079', dt.date(2027, 6, 24)), 'Prüfung abgelaufen')


    def test_hinterlegungsscheine(self):
        h = dt.date(2026, 12, 23)
        liste = json.loads(DATEI.with_name('reviewed_depositary_isin.json').read_text(encoding='utf-8'))
        self.assertEqual(len({e['listing_symbol'] for e in liste}), 8)
        for e in liste:
            with self.subTest(e['listing_symbol']):
                z = {'listing_symbol': e['listing_symbol'], 'isin': e['home_isin'], 'currency': e['currency'], 'security_type': 'dr'}
                self.assertEqual(hinterlegungsschein(z, e['listing_isin'], h)['isin'], e['listing_isin'])
                self.assertTrue(all(q.startswith('https://') for q in e['sources']))
                self.assertTrue(0 < (dt.date.fromisoformat(e['review_expires']) - dt.date.fromisoformat(e['reviewed_on'])).days <= 183)
                self.assertTrue(all(len(b['sha256']) == 64 for b in e['evidence'].values()))
                self.assertIsNone(hinterlegungsschein(z, e['listing_isin'], dt.date(2027, 6, 24)))
        andere = {**liste[0], 'evidence': {k: {**b, 'lei': n} for n, (k, b) in enumerate(liste[0]['evidence'].items(), 1)}}
        z = {'listing_symbol': 'NYSE:BP', 'isin': 'GB0007980591', 'currency': 'USD', 'security_type': 'dr'}
        self.assertIsNone(hinterlegungsschein(z, 'US0556221044', h, [andere]), 'andere LEI')


if __name__ == '__main__':
    unittest.main()
