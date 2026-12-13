import copy
import unittest

import split_basis as S


def datei(eps=73.76, ws=155e6, gewinn=11433e6, heute=1138314920.0, splits=None, ende='2026-07-03', reihe=None):
    return {'symbol': 'NASDAQ:SNDK',
            'splits': [{'date': '2026-11-20', 'ratio': 8.0}] if splits is None else splits,
            'market': {'fields': {'shares_out': heute}},
            'annual': {'end': ende, 'fields': {'eps_trailing': eps, 'weighted_shares': ws, 'net_income': gewinn},
                       'missing_fields': []},
            'per_share': {'jahre': reihe or []},
            'issues': []}


def jahr(ende, eps, aktien, gewinn, herkunft='yahoo'):
    return {'end': ende, 'herkunft': herkunft, 'fields': {'eps_diluted': eps, 'shares': aktien, 'net_income': gewinn}}


class Jahresabschluss(unittest.TestCase):
    def test_sandisk_unbereinigt_wird_bereinigt_und_gekennzeichnet(self):
        d = S.jahresabschluss(datei())
        f, sb = d['annual']['fields'], d['annual']['split_basis']
        self.assertAlmostEqual(f['eps_trailing'], 9.22)
        self.assertEqual(f['weighted_shares'], 155e6 * 8)
        self.assertEqual(sb['status'], 'bereinigt')
        self.assertEqual(sb['method'], S.METHODE)
        self.assertEqual(sb['vorher']['eps_trailing'], 73.76)
        self.assertEqual(d['annual']['field_sources']['eps_trailing']['split_bereinigung'], S.METHODE)
        self.assertTrue(any('Split' in i for i in d['issues']))

    def test_bereits_bereinigt_bleibt(self):
        d = S.jahresabschluss(datei(eps=0.97, ws=980e6, gewinn=950e6, heute=975e6, splits=[{'date': '2026-08-11', 'ratio': 2.0}], ende='2025-12-31'))
        self.assertEqual(d['annual']['fields']['eps_trailing'], 0.97)
        self.assertEqual(d['annual']['split_basis']['status'], 'bereits_bereinigt')

    def test_unklare_basis_oeffnet_eps(self):
        # Carvana: Aktienzahl heute 3,2 × Abschluss bei Split 5:1, EPS passt nicht zu Gewinn ÷ Aktien
        d = S.jahresabschluss(datei(eps=8.45, ws=224.277e6, gewinn=1407e6, heute=722.7e6, splits=[{'date': '2026-05-08', 'ratio': 5.0}], ende='2025-12-31'))
        self.assertIsNone(d['annual']['fields']['eps_trailing'])
        self.assertEqual(d['annual']['split_basis']['status'], 'offen')
        self.assertEqual(d['annual']['split_basis']['verworfener_wert'], 8.45)
        self.assertIn('eps_trailing', d['annual']['missing_fields'])
        self.assertTrue(any('Aktienbasis unklar' in i for i in d['issues']))

    def test_fehlende_aktienzahl_heute_oeffnet(self):
        d = S.jahresabschluss(datei(heute=None))
        self.assertIsNone(d['annual']['fields']['eps_trailing'])
        self.assertEqual(d['annual']['split_basis']['status'], 'offen')

    def test_split_vor_stichtag_zaehlt_nicht(self):
        d = S.jahresabschluss(datei(splits=[{'date': '2026-06-01', 'ratio': 8.0}]))
        self.assertEqual(d['annual']['fields']['eps_trailing'], 73.76)
        self.assertNotIn('split_basis', d['annual'])

    def test_kleiner_faktor_zaehlt_nicht(self):
        d = S.jahresabschluss(datei(splits=[{'date': '2026-11-20', 'ratio': 1.1}]))
        self.assertEqual(d['annual']['fields']['eps_trailing'], 73.76)
        self.assertNotIn('split_basis', d['annual'])

    def test_reverse_split_dupont(self):
        d = S.jahresabschluss(datei(eps=-1.86, ws=419.2e6, gewinn=-779e6, heute=132.5e6, splits=[{'date': '2026-06-24', 'ratio': 0.333333}], ende='2025-12-31'))
        self.assertAlmostEqual(d['annual']['fields']['eps_trailing'], -5.58, places=2)
        self.assertEqual(d['annual']['split_basis']['status'], 'bereinigt')

    def test_eps_schon_bereinigt_nur_aktien(self):
        d = S.jahresabschluss(datei(eps=73.76 / 8, ws=155e6, gewinn=11433e6))
        self.assertAlmostEqual(d['annual']['fields']['eps_trailing'], 9.22)
        self.assertEqual(d['annual']['fields']['weighted_shares'], 155e6 * 8)
        self.assertEqual(d['annual']['split_basis']['status'], 'nur_aktien_bereinigt')

    def test_ungueltige_splits_werden_ignoriert(self):
        d = S.jahresabschluss(datei(splits=[{'date': '2026-11-20', 'ratio': 0}, {'date': '2026-11-21', 'ratio': 'x'}, 'kaputt']))
        self.assertEqual(d['annual']['fields']['eps_trailing'], 73.76)

    def test_idempotent(self):
        d = S.jahresabschluss(datei())
        e = S.jahresabschluss(copy.deepcopy(d))
        self.assertEqual(d, e)

    def test_neuer_abschluss_wird_neu_geprueft(self):
        d = S.jahresabschluss(datei())
        d['annual'] = {'end': '2027-07-02', 'fields': {'eps_trailing': 20.0, 'weighted_shares': 1.15e9, 'net_income': 23e9}}
        d = S.jahresabschluss(d)
        self.assertEqual(d['annual']['fields']['eps_trailing'], 20.0)
        self.assertNotIn('split_basis', d['annual'])

    def test_ohne_splits_unveraendert(self):
        d = datei(splits=[])
        self.assertEqual(S.jahresabschluss(copy.deepcopy(d)), d)


class Reihe(unittest.TestCase):
    def test_unbereinigte_yahoo_jahre_mit_nachbarbeleg(self):
        d = S.reihe(datei(reihe=[jahr('2024-06-30', -4.63, None, -672e6), jahr('2025-06-30', -11.32, 146e6, -1641e6),
                                 jahr('2026-06-30', 73.76, 146e6, 11433e6)]))
        j = d['per_share']['jahre']
        self.assertAlmostEqual(j[0]['fields']['eps_diluted'], -4.63 / 8)
        self.assertEqual(j[0]['split_basis']['beleg'], 'Beleg aus Nachbarjahr 2025-06-30')
        self.assertAlmostEqual(j[2]['fields']['eps_diluted'], 9.22)
        self.assertEqual(j[2]['fields']['shares'], 146e6 * 8)

    def test_eps_bereinigt_aktien_nicht_dhl(self):
        d = S.reihe(datei(heute=2.22e9, splits=[{'date': '2026-03-30', 'ratio': 2.0}], ende='2025-12-31',
                          reihe=[jahr('2025-12-31', 1.52, 1119243239.0, 3501e6)]))
        j = d['per_share']['jahre'][0]
        self.assertEqual(j['fields']['eps_diluted'], 1.52)
        self.assertEqual(j['fields']['shares'], 1119243239.0 * 2)
        self.assertEqual(j['split_basis']['status'], 'nur_aktien_bereinigt')

    def test_sec_und_edinet_jahre_unberuehrt(self):
        d = S.reihe(datei(reihe=[jahr('2025-06-30', -11.32, 146e6, -1641e6, 'sec'), jahr('2026-06-30', 73.76, 146e6, 11433e6, 'edinet')]))
        for j in d['per_share']['jahre']:
            self.assertNotIn('split_basis', j)

    def test_unklare_jahre_bleiben_unveraendert(self):
        d = S.reihe(datei(reihe=[jahr('2015-06-30', 2.0, 300e6, 600e6)]))   # q = 3,8: weder 1 noch 8
        j = d['per_share']['jahre'][0]
        self.assertEqual(j['fields']['eps_diluted'], 2.0)
        self.assertNotIn('split_basis', j)

    def test_reihe_idempotent(self):
        d = S.reihe(datei(reihe=[jahr('2024-06-30', -4.63, None, -672e6), jahr('2025-06-30', -11.32, 146e6, -1641e6)]))
        self.assertEqual(S.reihe(copy.deepcopy(d)), d)


if __name__ == '__main__':
    unittest.main()
