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

    def test_faktor_unter_messgenauigkeit_zaehlt_nicht(self):
        # |ln F| ≤ ln(1,02): von Rückkäufen nicht zu trennen, keine Prüfung
        for r in (1.015, 0.99):
            d = S.jahresabschluss(datei(splits=[{'date': '2026-11-20', 'ratio': r}]))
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

    def _splittag(self, eps, ws, gewinn, alt, f, ende, tag):
        """Erster Lauf am Splittag mit der alten Aktienzahl."""
        d = S.jahresabschluss(datei(eps=eps, ws=ws, gewinn=gewinn, heute=alt, splits=[{'date': tag, 'ratio': f}], ende=ende))
        self.assertEqual(d['annual']['split_basis']['status'], 'bereits_bereinigt')
        return d

    def test_splittag_alte_aktienzahl_wird_nachgeprueft_hitachi(self):
        d = self._splittag(114.686667, 212733244.0, 73193e6, 206760801.0, 3.0, '2026-03-31', '2026-12-29')
        d['market']['fields']['shares_out'] = 620282403.0
        f, sb = S.jahresabschluss(d)['annual']['fields'], d['annual']['split_basis']
        self.assertEqual(sb['status'], 'nur_aktien_bereinigt')
        self.assertEqual(f['weighted_shares'], 212733244.0 * 3)
        self.assertEqual(f['eps_trailing'], 114.686667)
        self.assertEqual(sb['nachpruefung'], {'status': 'bereits_bereinigt', 'aktien_heute': 206760801.0})
        self.assertEqual(S.jahresabschluss(copy.deepcopy(d)), d)

    def test_splittag_nachpruefung_ohne_split_in_der_quelle_hermes_adr(self):
        d = self._splittag(4.307, 1050367040.0, 4524e6, 1046029820.0, 5.0, '2025-12-31', '2026-12-14')
        d['splits'], d['market']['fields']['shares_out'] = [], 5217754700.0
        S.jahresabschluss(d)
        self.assertAlmostEqual(d['annual']['fields']['eps_trailing'], 4.307 / 5)
        self.assertEqual(d['annual']['split_basis']['status'], 'bereinigt')
        self.assertEqual(S.jahresabschluss(copy.deepcopy(d)), d)

    def test_nachpruefung_ohne_sprung_oder_beleg_aendert_nichts(self):
        # Aktienzahl unverändert, anderer Sprung als der Splitfaktor, fehlend; Sprung um F, aber EPS passt nicht zum Gewinn
        for heute, eps in ((206e6, 114.69), (420e6, 114.69), (None, 114.69), (620282403.0, 50.0)):
            d = self._splittag(eps, 212733244.0, 73193e6, 206760801.0, 3.0, '2026-03-31', '2026-12-29')
            d['market']['fields']['shares_out'] = heute
            vorher = copy.deepcopy(d)
            self.assertEqual(S.jahresabschluss(d), vorher)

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


def klein(eps, ws, gewinn, heute, ratio, ende='2025-12-31', datum='2026-06-08'):
    return datei(eps=eps, ws=ws, gewinn=gewinn, heute=heute, splits=[{'date': datum, 'ratio': ratio}], ende=ende)


class KleineFaktoren(unittest.TestCase):
    """split_basis_klein_v1 (seit 14.12.2026): Werte aus den Ergänzungsdateien vom 14.12.2026."""

    def test_gratisaktien_air_liquide_belegt_und_bereinigt(self):
        d = S.jahresabschluss(klein(6.08, 578601974.0, 6.08 * 578601974.0, 636075321.0 * 0.99945, 1.1))
        f, sb = d['annual']['fields'], d['annual']['split_basis']
        self.assertAlmostEqual(f['eps_trailing'], 6.08 / 1.1)
        self.assertAlmostEqual(f['weighted_shares'], 578601974.0 * 1.1)
        self.assertEqual(sb['method'], S.KLEIN_METHODE)
        self.assertEqual(sb['status'], 'bereinigt')
        self.assertEqual(sb['vorher']['eps_trailing'], 6.08)
        self.assertEqual(d['annual']['field_sources']['eps_trailing']['split_bereinigung'], S.KLEIN_METHODE)
        self.assertTrue(any('Aktienereignis' in i for i in d['issues']))

    def test_zusammenlegung_reckitt_belegt_und_bereinigt(self):
        d = S.jahresabschluss(klein(4.866667, 653897005.0, 4.866667 * 653897005.0, 653897005.0 * 0.9675, 0.96, datum='2026-02-02'))
        self.assertAlmostEqual(d['annual']['fields']['eps_trailing'], 4.866667 / 0.96)
        self.assertEqual(d['annual']['split_basis']['status'], 'bereinigt')

    def test_abspaltungen_ohne_beleg_oeffnen_eps(self):
        # Aktienzahl ändert sich nicht wie der Kursfaktor: FedEx 1,241 (q 0,98), Comcast 1,067 (q 0,955), S&P 1,057 (q 0,95)
        for eps, ws, q, r in ((18.548, 239e6, 0.9799, 1.241), (5.392, 3709e6, 0.9549, 1.067), (14.654, 305.1e6, 0.9502, 1.057)):
            d = S.jahresabschluss(klein(eps, ws, eps * ws, ws * q, r))
            sb = d['annual']['split_basis']
            self.assertIsNone(d['annual']['fields']['eps_trailing'], r)
            self.assertEqual(sb['status'], 'offen')
            self.assertEqual(sb['method'], S.KLEIN_METHODE)
            self.assertEqual(sb['verworfener_wert'], eps)
            self.assertIn('eps_trailing', d['annual']['missing_fields'])
            self.assertTrue(any('vermutlich Abspaltung' in i for i in d['issues']))

    def test_aktienzahl_unveraendert_ist_kein_beleg(self):
        # q ≈ 1 bei kleinem F: bereits bereinigt oder Abspaltung, nicht unterscheidbar, also offen (Qiagen 0,95, q 0,993)
        d = S.jahresabschluss(klein(2.043, 207936000.0, 2.043 * 207936000.0, 207936000.0 * 0.9931, 0.95))
        self.assertIsNone(d['annual']['fields']['eps_trailing'])
        self.assertEqual(d['annual']['split_basis']['status'], 'offen')

    def test_q_naeher_an_eins_als_an_f_zaehlt_nicht(self):
        # F = 1,03, q = 1,01: liegt in ± 2 % um F, aber näher an 1
        d = S.jahresabschluss(klein(2.0, 100e6, 200e6, 101e6, 1.03))
        self.assertEqual(d['annual']['split_basis']['status'], 'offen')

    def test_knapp_ausserhalb_der_toleranz_oeffnet(self):
        d = S.jahresabschluss(klein(6.08, 578601974.0, 6.08 * 578601974.0, 578601974.0 * 1.1 * 1.025, 1.1))
        self.assertEqual(d['annual']['split_basis']['status'], 'offen')

    def test_eps_passt_nicht_zu_gewinn_oeffnet(self):
        # Aktienzahl belegt den Faktor, aber EPS weicht 5 % von Gewinn ÷ Aktienzahl ab
        d = S.jahresabschluss(klein(6.08, 578601974.0, 6.08 * 578601974.0 / 1.05, 578601974.0 * 1.1, 1.1))
        self.assertEqual(d['annual']['split_basis']['status'], 'offen')
        self.assertIsNone(d['annual']['fields']['eps_trailing'])

    def test_eps_schon_bereinigt_nur_aktienzahl(self):
        d = S.jahresabschluss(klein(6.08 / 1.1, 578601974.0, 6.08 * 578601974.0, 578601974.0 * 1.1, 1.1))
        self.assertEqual(d['annual']['split_basis']['status'], 'nur_aktien_bereinigt')
        self.assertAlmostEqual(d['annual']['fields']['eps_trailing'], 6.08 / 1.1)
        self.assertAlmostEqual(d['annual']['fields']['weighted_shares'], 578601974.0 * 1.1)

    def test_ohne_aktienzahl_heute_offen(self):
        d = S.jahresabschluss(klein(6.08, 578601974.0, 6.08 * 578601974.0, None, 1.1))
        self.assertEqual(d['annual']['split_basis']['status'], 'offen')

    def test_idempotent_und_neuer_abschluss_neu_geprueft(self):
        d = S.jahresabschluss(klein(6.08, 578601974.0, 6.08 * 578601974.0, 578601974.0 * 1.1, 1.1))
        nach = copy.deepcopy(d)
        self.assertEqual(S.jahresabschluss(d), nach)
        # Abschluss nach dem Ereignis: kein Faktor mehr, keine Prüfung
        neu = klein(6.5, 636e6, 6.5 * 636e6, 636e6, 1.1, ende='2026-12-31')
        S.jahresabschluss(neu)
        self.assertEqual(neu['annual']['fields']['eps_trailing'], 6.5)
        self.assertNotIn('split_basis', neu['annual'])

    def test_reihe_bleibt_bei_kleinem_faktor_unveraendert(self):
        d = klein(6.08, 578601974.0, 6.08 * 578601974.0, 578601974.0 * 1.1, 1.1)
        d['per_share']['jahre'] = [jahr('2025-12-31', 6.08, 578601974.0, 6.08 * 578601974.0)]
        S.reihe(d)
        self.assertEqual(d['per_share']['jahre'][0]['fields']['eps_diluted'], 6.08)
        self.assertNotIn('split_basis', d['per_share']['jahre'][0])


if __name__ == '__main__':
    unittest.main()
