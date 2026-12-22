import unittest

import yfinance_probe as Y


def datei(quelle='Yahoo annual statements', end='2025-12-31', waehrung='EUR', **f):
    return {'annual': {'end': end, 'currency': waehrung, 'source': quelle, 'fields': {'revenue': 100.0, 'net_income': 10.0, 'eps_trailing': 1.0, 'weighted_shares': 10.0, **f}},
            'quartal_ist': {'currency': waehrung, 'quartale': [{'quarter_end': '2026-09-30', 'revenue': 25.0, 'eps_diluted': 0.25}]}}


def neu(end='2025-12-31', waehrung='EUR', umsatz_q=25.0, **f):
    d = datei(end=end, waehrung=waehrung, **f)
    return {'yahoo_abschluss': {'grund': 'geliefert'}, 'risk_annual': d['annual'], 'estimates': {'usable': True},
            'quartal_ist': {'usable': True, 'currency': waehrung, 'quartale': [{'quarter_end': '2026-09-30', 'revenue': umsatz_q, 'eps_diluted': None}]}}


class Probe(unittest.TestCase):
    def test_sec_titel_zaehlen_nicht_als_offen(self):
        d = {'A': {}, 'B': {'yahoo_abschluss': {'grund': 'umsatz_fehlt', 'bestaetigung': 'keine_yahoo_quelle'}}}
        z = [{'listing_symbol': s} for s in d]
        self.assertEqual(Y.auswahl(z, d), Y.auswahl(z, {'A': {}, 'B': {}}))

    def test_auswahl_offene_zuerst_wiederholbar_und_nur_mit_datei(self):
        d = {f'X:{i}': {'yahoo_abschluss': {'grund': 'umsatz_fehlt', 'bestaetigung': 'bestaetigt'}} for i in range(20)}
        d['X:7'] = {'yahoo_abschluss': {'grund': 'neueres_gj_fehlt'}}
        d['X:9'] = {'yahoo_abschluss': {'grund': 'umsatz_fehlt', 'bestaetigung': 'wert_fehlt'}}
        z = [{'listing_symbol': s} for s in d] + [{'listing_symbol': 'OHNE:DATEI'}]
        a = [x['listing_symbol'] for x in Y.auswahl(z, d, 5)]
        self.assertEqual(({*a[:2]}, len(a)), ({'X:7', 'X:9'}, 5))
        self.assertEqual(a, [x['listing_symbol'] for x in Y.auswahl(z[::-1], d, 5)])
        self.assertNotIn('OHNE:DATEI', [x['listing_symbol'] for x in Y.auswahl(z, d, 99)])

    def test_vergleich_je_quelle_und_abweichung(self):
        e = Y.auswerten({'A': neu(revenue=100.4), 'B': neu(revenue=120.0), 'C': neu(eps_trailing=None), 'D': {'fehler': 'x'}},
                        {'A': datei(), 'B': datei('SEC companyfacts / US-GAAP'), 'C': datei()})
        self.assertEqual((e['jahr']['Yahoo revenue: gleich'], e['jahr']['SEC revenue: abweichend'], e['jahr']['Yahoo eps_trailing: fehlt']), (2, 1, 1))
        self.assertEqual((e['abweichend'], e['fehler'], e['bloecke_nutzbar']['estimates']), ([['B', 'SEC revenue', 100.0, 120.0]], {'D': 'x'}, 3))
        self.assertEqual((e['quartal']['revenue: gleich'], e['quartal']['eps_diluted: fehlt']), (3, 3))

    def test_anderer_stichtag_oder_waehrung_ist_kein_vergleich(self):
        e = Y.auswerten({'A': neu(end='2026-03-31', revenue=1.0), 'B': neu(waehrung='USD', revenue=1.0, umsatz_q=1.0)}, {'A': datei(), 'B': datei()})
        self.assertEqual((e['jahr'], e['abweichend']), ({'anderer Stichtag oder Währung': 2, 'Abschluss mit Gewinn, Cashflow oder Bilanz': 2}, []))

    def test_lueckenhafter_abschluss_wird_gezaehlt(self):
        e = Y.auswerten({'A': neu(net_income=None), 'B': neu(net_income=None, equity=5.0), 'C': neu()}, {})
        self.assertEqual((e['jahr']['Abschluss lückenhaft'], e['jahr']['Abschluss mit Gewinn, Cashflow oder Bilanz']), (1, 2))

    def test_neuer_wert_ist_keine_abweichung(self):
        e = Y.auswerten({'A': neu()}, {'A': datei(eps_trailing=None)})
        self.assertEqual((e['jahr']['Yahoo eps_trailing: neu'], e['abweichend']), (1, []))

    def test_bericht(self):
        t = Y.bericht({'0.2.66': Y.auswerten({'A': {'fehler': 'x'}}, {}), '1.9.0': Y.auswerten({'A': neu()}, {'A': datei()})})
        self.assertIn('| Abruf gescheitert | 1 | 0 |', t)
        self.assertIn('| gruende: geliefert | 0 | 1 |', t)


if __name__ == '__main__':
    unittest.main()
