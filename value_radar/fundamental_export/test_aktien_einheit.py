"""Einheitenfehler der Jahres-Aktienzahl (aktien_einheit_v1, P46). Grundlage: echte Werte vom 22.12.2026."""
import copy
import inspect
import unittest

import aktien_einheit as A
import export_fundamentals as E
import eps_pruefung as P


def datei(w, ni, eps, heute, **annual):
    return {'symbol': 'X:Y', 'market': {'fields': {'shares_out': heute}}, 'issues': [],
            'annual': {'end': '2025-12-31', 'source': 'Yahoo annual statements', 'fields': {'weighted_shares': w, 'net_income': ni, 'eps_trailing': eps}, 'missing_fields': [], **annual}}


SYENS = (1028643990.0, -62e6, -0.6, 101966526.0)
MCD = (716.4, 8563e6, 11.95, 705784744.0)


class Einheit(unittest.TestCase):
    def test_mcdonalds_millionen(self):
        d = A.berichtigen(datei(*MCD)); a = d['annual']
        self.assertAlmostEqual(a['fields']['weighted_shares'], 716.4e6, places=0)
        self.assertEqual((a['aktien_einheit']['geliefert'], a['aktien_einheit']['potenz'], a['fields']['eps_trailing']), (716.4, -6, 11.95))
        self.assertIn('Einheitenfehler', d['issues'][0])

    def test_syensqo_verworfenes_eps_kommt_zurueck_und_ist_plausibel(self):
        d = P.pruefen(datei(*SYENS)); self.assertIsNone(d['annual']['fields']['eps_trailing']); self.assertEqual(len(d['issues']), 1)
        d = P.pruefen(A.berichtigen(d)); a = d['annual']
        self.assertEqual(a['fields'], {'weighted_shares': 102864399.0, 'net_income': -62e6, 'eps_trailing': -0.6})
        self.assertEqual((a['eps_pruefung']['status'], a['missing_fields']), ('plausibel', []))
        self.assertEqual([x[:10] for x in d['issues']], ['Aktienzahl'])
        vorher = copy.deepcopy(d); self.assertEqual(P.pruefen(A.berichtigen(d)), vorher, 'zweiter Lauf ändert nichts')

    def test_adr_verhaeltnis_zehn_bleibt(self):
        d = datei(182909302326.0, 157302e6, 0.86, 21098900000.0); self.assertEqual(A.berichtigen(copy.deepcopy(d)), d)

    def test_ohne_beide_belege_keine_aenderung(self):
        for w, ni, eps, heute in ((716.4, 8563e6, None, 705784744.0), (716.4, None, 11.95, 705784744.0), (716.4, 8563e6, 11.95, None), (716.4, 8563e6, 11.95, 500e6),
                                  (716.4, 8563e6, -11.95, 705784744.0), (716.4, 8563e6, 9.0, 705784744.0), (642800000.0, 4729e6, 7.36, 317358518.0), (100e6, 1e8, 1.0, 101e6)):
            d = datei(w, ni, eps, heute); self.assertEqual(A.berichtigen(copy.deepcopy(d)), d)

    def test_anders_begruendetes_offenes_eps_bleibt_offen(self):
        w, ni, _, heute = SYENS
        for p in ({'method': 'eps_plausibel_v1', 'status': 'offen', 'end': '2024-12-31', 'verworfener_wert': -0.6}, {'method': 'anders', 'status': 'offen', 'end': '2025-12-31', 'verworfener_wert': -0.6}):
            d = datei(w, ni, None, heute, eps_pruefung=p); self.assertEqual(A.berichtigen(copy.deepcopy(d)), d)
        d = datei(w, ni, None, heute, split_basis={'status': 'offen', 'verworfener_wert': -0.6}); self.assertEqual(A.berichtigen(copy.deepcopy(d)), d)

    def test_im_tageslauf_vor_der_eps_pruefung(self):
        self.assertIn('EPS_PRUEFUNG.pruefen(AKTIEN_EINHEIT.berichtigen(data)', inspect.getsource(E.eps_pruefen))


if __name__ == '__main__':
    unittest.main()
