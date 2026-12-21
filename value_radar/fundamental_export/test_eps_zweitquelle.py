"""Zweite EPS-Quelle (seit 03.12.2026): EDINET für Japan, ROIC für den Rest (erst nach Messung)."""
import json
import pathlib
import tempfile
import unittest

from eps_zweitquelle import edinet_eps, roic_eps, edinet_einsetzen, roic_einsetzen, freigabe_bauen, freigegeben, FREIGABE_METHODE, split_faktor, messen, EDINET_METHODE, ROIC_METHODE

ED = {'stocks': {'TSE:1925': {'inputIdentity': {'listing_symbol': 'TSE:1925', 'isin': 'JP3505000004'}, 'berichte': [
    {'docID': 'S1', 'edinetCode': 'E1', 'submitDateTime': '2026-06-20 10:00', 'jahre': [{'end': '2026-03-31', 'fields': {'eps_diluted': 566.47, 'eps_basic': 567.0}}]},
    {'docID': 'S0', 'edinetCode': 'E1', 'submitDateTime': '2025-06-20 10:00', 'jahre': [{'end': '2025-03-31', 'fields': {'eps_diluted': None, 'eps_basic': 500.0}}]}]}}}


class Edinet(unittest.TestCase):
    def test_splitbereinigt_und_neuester_bericht(self):
        w, q = edinet_eps(ED, 'TSE:1925', '2026-03-31', [{'date': '2026-09-29', 'ratio': 2.0}, {'date': '2024-01-01', 'ratio': 3.0}])
        self.assertAlmostEqual(w, 283.235);self.assertEqual((q['derivation'], q['docID'], q['split_faktor'], q['art']), (EDINET_METHODE, 'S1', 2.0, 'verwässert'))

    def test_unverwaessert_ohne_verwaesserung(self):
        w, q = edinet_eps(ED, 'TSE:1925', '2025-03-31', [])
        self.assertEqual(w, 500.0);self.assertIn('unverwässert', q['art'])

    def test_negativfaelle(self):
        self.assertIsNone(edinet_eps(ED, 'TSE:9999', '2026-03-31', [])[0])
        self.assertIsNone(edinet_eps(ED, 'TSE:1925', '2024-03-31', [])[0], 'anderes Geschäftsjahr')
        self.assertIsNone(edinet_eps(ED, 'TSE:1925', '2026-03-31', [], isin='JP0000000000')[0], 'andere ISIN')
        kaputt = {'stocks': {'TSE:1925': {**ED['stocks']['TSE:1925'], 'inputIdentity': {'listing_symbol': 'TSE:1111'}}}}
        self.assertIsNone(edinet_eps(kaputt, 'TSE:1925', '2026-03-31', [])[0], 'falsche Notierung')
        self.assertEqual(split_faktor([{'date': '2026-03-31', 'ratio': 2.0}], '2026-03-31'), 1.0, 'Split am Stichtag zählt nicht')
        mit_gewinn = {'stocks': {'TSE:1925': {**ED['stocks']['TSE:1925'], 'berichte': [{'docID': 'S1', 'jahre': [{'end': '2026-03-31', 'fields': {'eps_diluted': 151.1, 'net_income': 279.7e9}}]}]}}}
        self.assertIn('Jahresgewinn', edinet_eps(mit_gewinn, 'TSE:1925', '2026-03-31', [], gewinn=259.9e9)[1], 'Daiichi-Fall: anderer Gewinn')
        self.assertEqual(edinet_eps(mit_gewinn, 'TSE:1925', '2026-03-31', [], gewinn=279.0e9)[0], 151.1, 'Gewinn ±2 %')

    def test_einsetzen_reihenfolge(self):
        def daten(eps=None, derivation=None):
            a = {'end': '2026-03-31', 'currency': 'JPY', 'fields': {'eps_trailing': eps} if eps is not None else {}}
            if derivation:
                a['field_sources'] = {'eps_trailing': {'derivation': derivation}}
            return {'symbol': 'TSE:1925', 'splits': [{'date': '2026-09-29', 'ratio': 2.0}], 'annual': a, 'issues': ['Current annual statements available; diluted EPS missing, earnings multiple excluded']}
        d = edinet_einsetzen(daten(), ED)
        self.assertAlmostEqual(d['annual']['fields']['eps_trailing'], 283.235);self.assertEqual(d['annual']['field_sources']['eps_trailing']['derivation'], EDINET_METHODE)
        self.assertFalse(any('diluted EPS missing' in i for i in d['issues']))
        d = edinet_einsetzen(daten(5331.01, 'eps_frueherer_abruf_v1'), ED)
        self.assertAlmostEqual(d['annual']['fields']['eps_trailing'], 283.235, msg='EDINET statt gehaltenem Wert')
        self.assertIn('abweichung_zum_vorwert', d['annual']['field_sources']['eps_trailing'])
        self.assertEqual(edinet_einsetzen(daten(290.0), ED)['annual']['fields']['eps_trailing'], 290.0, 'Anbieterwert hat Vorrang')
        self.assertEqual(edinet_einsetzen({**daten(), 'symbol': 'XETR:HEN3'}, ED)['annual']['fields'], {}, 'nur Japan')


class Roic(unittest.TestCase):
    Z = [{'period_end_date': '2025-12-31', 'currency': 'EUR', 'diluted_eps': 4.92, 'is_net_income': 2035e6}, {'period_end_date': '2024-12-31', 'currency': 'EUR', 'diluted_eps': 4.5}]

    def test_treffer(self):
        w, q = roic_eps(self.Z, '2025-12-31', 'EUR', 2035e6)
        self.assertEqual((w, q['derivation'], q['feld']), (4.92, ROIC_METHODE, 'diluted_eps'))
        self.assertEqual(roic_eps(self.Z, '2026-01-03', 'EUR', 2035e6)[0], 4.92, 'Stichtag ±7 Tage')

    def test_negativfaelle(self):
        self.assertIn('Währung', roic_eps(self.Z, '2025-12-31', 'USD', 2035e6)[1])
        self.assertIn('Jahresgewinn', roic_eps(self.Z, '2025-12-31', 'EUR', 2200e6)[1])
        self.assertIn('kein Jahr', roic_eps(self.Z, '2023-12-31', 'EUR', None)[1])
        self.assertIn('fehlt', roic_eps([{'period_end_date': '2025-12-31', 'currency': 'EUR', 'eps': 4.9}], '2025-12-31', 'EUR', None)[1], 'nur unverwässert: offen')


FG = {'method': 'roic_eps_freigabe_v1', 'review_expires': '2099-12-31', 'titel': {'XETR:HEN3': {'end': '2025-12-31', 'abweichung': 0.0}}}


class RoicEinsetzen(unittest.TestCase):
    def setUp(self):
        import eps_zweitquelle
        self.alt = eps_zweitquelle.ROIC_EINSATZ;eps_zweitquelle.ROIC_EINSATZ = True

    def tearDown(self):
        import eps_zweitquelle
        eps_zweitquelle.ROIC_EINSATZ = self.alt

    def test_ausgeschaltet_bis_zur_messung(self):
        import eps_zweitquelle
        eps_zweitquelle.ROIC_EINSATZ = False
        self.assertNotIn('eps_trailing', roic_einsetzen(self.daten(), lambda s: [{'period_end_date': '2025-12-31', 'currency': 'EUR', 'diluted_eps': 4.92}], FG)['annual']['fields'])

    def daten(self, sym='XETR:HEN3', eps=None, derivation=None, src='Yahoo annual statements', **f):
        a = {'end': '2025-12-31', 'currency': 'EUR', 'source': src, 'fields': {'net_income': 2035e6, **({'eps_trailing': eps} if eps is not None else {}), **f}}
        if derivation:
            a['field_sources'] = {'eps_trailing': {'derivation': derivation}}
        return {'symbol': sym, 'annual': a, 'issues': ['Current annual statements available; diluted EPS missing, earnings multiple excluded']}

    def test_nur_wenn_kein_anderes_eps(self):
        aufrufe = []
        def z(s):
            aufrufe.append(s); return [{'period_end_date': '2025-12-31', 'currency': 'EUR', 'diluted_eps': 4.92, 'is_net_income': 2035e6, 'is_sh_for_diluted_eps': 414e6}]
        d = roic_einsetzen(self.daten(), z, FG)
        self.assertEqual((d['annual']['fields']['eps_trailing'], d['annual']['fields']['weighted_shares']), (4.92, 414e6))
        self.assertEqual(d['annual']['field_sources']['eps_trailing']['derivation'], ROIC_METHODE)
        self.assertFalse(any('diluted EPS missing' in i for i in d['issues']))
        self.assertEqual(roic_einsetzen(self.daten(eps=4.9, derivation='eps_frueherer_abruf_v1'), z, FG)['annual']['fields']['eps_trailing'], 4.9, 'gehaltener Wert hat Vorrang')
        self.assertEqual(roic_einsetzen(self.daten(eps=5.0), z, FG)['annual']['fields']['eps_trailing'], 5.0)
        for s in ('TSE:1925', 'NYSE:X'):
            self.assertNotIn('eps_trailing', roic_einsetzen(self.daten(sym=s), z, FG)['annual']['fields'])
        self.assertNotIn('eps_trailing', roic_einsetzen(self.daten(src='SEC companyfacts / US-GAAP'), z, FG)['annual']['fields'])
        self.assertEqual(aufrufe, ['XETR:HEN3'], 'Abruf nur, wenn nötig')

    def test_offen_mit_grund_und_fehler_robust(self):
        d = roic_einsetzen(self.daten(), lambda s: [{'period_end_date': '2025-12-31', 'currency': 'USD', 'diluted_eps': 4.92}], FG)
        self.assertNotIn('eps_trailing', d['annual']['fields']);self.assertTrue(any('Währung' in i for i in d['issues']))
        def kaputt(s): raise RuntimeError('ROIC nicht erreichbar')
        self.assertNotIn('eps_trailing', roic_einsetzen(self.daten(), kaputt, FG)['annual']['fields'])


class Freigabe(unittest.TestCase):
    Z = staticmethod(lambda s: [{'period_end_date': '2025-12-31', 'currency': 'EUR', 'diluted_eps': 4.92, 'is_net_income': 2035e6}])

    def daten(self, sym='XETR:HEN3'):
        return {'symbol': sym, 'annual': {'end': '2025-12-31', 'currency': 'EUR', 'source': 'Yahoo annual statements', 'fields': {'net_income': 2035e6}}, 'issues': []}

    def test_nur_freigegebene_titel(self):
        d = roic_einsetzen(self.daten(), self.Z, FG)
        self.assertEqual(d['annual']['fields']['eps_trailing'], 4.92);self.assertEqual(d['annual']['field_sources']['eps_trailing']['freigabe']['messjahr'], '2025-12-31')
        aufrufe = []
        d = roic_einsetzen(self.daten('EURONEXT:GLE'), lambda s: aufrufe.append(s) or [], FG)
        self.assertNotIn('eps_trailing', d['annual']['fields']);self.assertTrue(any('nicht belegt' in i for i in d['issues']));self.assertEqual(aufrufe, [], 'kein Abruf ohne Freigabe')
        abgelaufen = {**FG, 'review_expires': '2026-01-01'}
        self.assertTrue(any('abgelaufen' in i for i in roic_einsetzen(self.daten(), self.Z, abgelaufen)['issues']))
        self.assertFalse(freigegeben('XETR:HEN3', {})[0], 'ohne Datei keine Freigabe')
        # Grund genau (seit 21.12.2026): nicht gemessen vs. gemessen und abweichend; ohne lesbare Messdatei der bisherige Text.
        echt = {**FG, 'messung': 'eps_zweitquelle_messung_2026-12-03.json'}
        self.assertIn('nicht gemessen', freigegeben('XETR:OHB', echt, '2026-12-21')[1])
        self.assertIn('Abweichung zum berichteten EPS', freigegeben('1COV.DE', echt, '2026-12-21')[1])
        for datei in (None, 'fehlt.json', '../roic_eps_freigabe.json'):
            self.assertIn('nicht belegt', freigegeben('XETR:OHB', {**FG, 'messung': datei}, '2026-12-21')[1], datei)

    def test_bauen_aus_messung(self):
        m = {'gemessen': '2026-12-03T15:40:00+00:00', 'titel': {'roic': {'XETR:HEN3': {'referenz': 4.92, 'zweitquelle': 4.95, 'end': '2025-12-31'},
             'EURONEXT:GLE': {'referenz': 6.8, 'zweitquelle': 7.73, 'end': '2025-12-31'}, 'XETR:X': {'referenz': 1.0, 'zweitquelle': None}}}}
        f = freigabe_bauen(m, heute='2026-12-03')
        self.assertEqual(list(f['titel']), ['XETR:HEN3']);self.assertEqual((f['method'], f['review_expires']), (FREIGABE_METHODE, '2027-12-03'))


class Messung(unittest.TestCase):
    def test_messen_baender(self):
        with tempfile.TemporaryDirectory() as t:
            o = pathlib.Path(t)
            def datei(sym, eps, end='2025-12-31', cur='EUR', src='Yahoo annual statements'):
                (o / (sym.replace(':', '_') + '.json')).write_text(json.dumps({'symbol': sym, 'splits': [], 'annual': {'end': end, 'currency': cur, 'source': src, 'fields': {'eps_trailing': eps, 'net_income': 2035e6}}}))
            datei('XETR:HEN3', 4.92); datei('XETR:SAP', 5.0); datei('NYSE:X', 1.0, src='SEC companyfacts'); datei('TSE:1925', 566.47, end='2026-03-31', cur='JPY')
            (o / 'ed.json').write_text(json.dumps(ED))
            zeilen = {'XETR:HEN3': Roic.Z, 'XETR:SAP': [{'period_end_date': '2025-12-31', 'currency': 'EUR', 'diluted_eps': 6.0}]}
            d = messen(o, o / 'ed.json', lambda s: zeilen.get(s, []))
            self.assertEqual(d['ergebnis']['roic'], {'≤1 %': 1, '>5 %': 1});self.assertEqual(d['abweichungen']['roic'][0]['symbol'], 'XETR:SAP')
            self.assertEqual(d['roic_eps_felder'], {'diluted_eps': 3})
            self.assertEqual(d['titel']['roic']['XETR:HEN3']['band'], '≤1 %')
            self.assertEqual(d['ergebnis']['edinet'], {'≤1 %': 1}, 'EDINET splitfrei gleich')


if __name__ == '__main__':
    unittest.main()
