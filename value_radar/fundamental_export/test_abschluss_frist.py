"""Ueberfaellige Jahresabschluesse (annual_overdue_120d_v1 seit 30.11.2026, v2 und v3 seit 19.12.2026); gleiche Regeln wie die App (abschluss-frist.ts)."""
import datetime as dt
import unittest
from export_fundamentals import abschluss_frist, tagesabstand_im_jahr, ABSCHLUSS_FRIST_METHOD

HEUTE = dt.date(2026, 11, 30)
D = lambda end, fe, asof='2026-11-29T10:00:00+00:00': {'annual': {'end': end}, 'estimates': {'method': 'consensus_0y_1y_v1', 'as_of': asof, 'periods': {'0y': {'fiscal_end': fe}}}}


class Frist(unittest.TestCase):
    def test_status(self):
        self.assertEqual(abschluss_frist(D('2025-12-31', '2026-12-31'), HEUTE)['status'], 'aktuell')
        self.assertEqual(abschluss_frist(D('2026-08-30', '2027-09-03'), HEUTE)['status'], 'aktuell', '52/53 Wochen (Micron)')
        f = abschluss_frist(D('2025-10-31', '2027-10-31'), HEUTE)
        self.assertEqual((f['status'], f['letztes_gj_ende'], f['tage'], f['method']), ('frist_laeuft', '2026-10-31', 30, ABSCHLUSS_FRIST_METHOD))
        self.assertEqual(abschluss_frist(D('2025-08-02', '2027-08-02'), HEUTE)['status'], 'frist_laeuft', '120 Tage')
        self.assertEqual(abschluss_frist(D('2025-07-31', '2027-07-31'), HEUTE)['status'], 'ueberfaellig', '122 Tage')
        self.assertEqual(abschluss_frist(D('2024-02-29', '2027-02-28'), HEUTE)['letztes_gj_ende'], '2026-02-28')

    def test_offen_mit_grund(self):
        self.assertEqual(abschluss_frist({}, HEUTE)['grund'], 'Jahresabschluss fehlt')
        self.assertIn('Konsens fehlt', abschluss_frist({'annual': {'end': '2025-12-31'}}, HEUTE)['grund'])
        self.assertIn('zu alt', abschluss_frist(D('2025-12-31', '2026-12-31', '2026-10-01'), HEUTE)['grund'])
        self.assertIn('unbekannt', abschluss_frist(D('2025-12-31', None), HEUTE)['grund'])
        self.assertIn('widerspruechlich', abschluss_frist(D('2024-12-31', '2028-12-31'), HEUTE)['grund'])


def V(tabelle, fe, state='statement_outdated_or_incomplete', **o):
    """Kein gueltiger Block; Diagnose mit Stichtag der juengsten Tabelle der Quelle (v2)."""
    d = D(None, fe)
    d['annual'] = None
    d['annual_diagnostics'] = {'state': state, 'latest_income_table_end': tabelle, 'selected_annual_end': None, **o}
    return d


class Verworfen(unittest.TestCase):
    def test_methode(self):
        self.assertEqual(ABSCHLUSS_FRIST_METHOD, 'annual_overdue_120d_v3')

    def test_ueberfaellig_trotz_verworfenem_block(self):
        f = abschluss_frist(V('2024-12-31', '2026-12-31'), HEUTE)   # wie SKYD: GJ 2025 seit 334 Tagen beendet
        self.assertEqual((f['status'], f['abschluss_ende'], f['abschluss_quelle'], f['tage']), ('ueberfaellig', '2024-12-31', 'diagnose', 334))
        f = abschluss_frist(V('2025-08-31', '2027-08-31'), HEUTE)   # wie Fast Retailing
        self.assertEqual((f['status'], f['abschluss_quelle']), ('frist_laeuft', 'diagnose'))

    def test_block_bleibt_vorrangig(self):
        d = V('2024-12-31', '2026-12-31')
        d['annual'] = {'end': '2025-12-31'}
        f = abschluss_frist(d, HEUTE)
        self.assertEqual((f['status'], f['abschluss_quelle']), ('aktuell', 'block'))

    def test_quelle_unvollstaendig_nicht_aktuell(self):
        f = abschluss_frist(V('2025-12-31', '2026-12-31'), HEUTE)   # Jahr vorhanden, Umsatz fehlt: Block verworfen
        self.assertEqual((f['status'], f['grund'], f['abschluss_quelle']), ('offen', 'Jahresabschluss der Quelle unvollstaendig', 'diagnose'))

    def test_diagnose_ungueltig(self):
        for d in (V('2024-12-31', '2026-12-31', state='provider_table_empty'), V('2024-12-31', '2026-12-31', state='partial'),
                  V(None, '2026-12-31'), V('kaputt', '2026-12-31'), V('2026-12-31', '2027-12-31'),   # Stichtag in der Zukunft
                  V('2024-12-31', '2026-12-31', selected_annual_end='2024-12-31')):              # Widerspruch: Block gewaehlt, aber fehlt
            f = abschluss_frist(d, HEUTE)
            self.assertEqual((f['status'], f['grund'], f['abschluss_quelle']), ('offen', 'Jahresabschluss fehlt', None))


class GjUmgestellt(unittest.TestCase):
    def test_abstand_im_jahr(self):
        J = dt.date.fromisoformat
        self.assertEqual(tagesabstand_im_jahr(J('2025-07-31'), J('2025-12-31')), 153)
        self.assertEqual(tagesabstand_im_jahr(J('2025-12-30'), J('2027-01-02')), 3)
        self.assertEqual(tagesabstand_im_jahr(J('2024-02-29'), J('2026-02-28')), 0)

    def test_umstellung_offen_nicht_ueberfaellig(self):
        f = abschluss_frist(V('2025-07-31', '2026-12-31'), HEUTE)          # wie FERG (Juli -> Dezember)
        self.assertEqual((f['status'], f['grund'], f['abschluss_quelle']),
                         ('offen', 'Geschaeftsjahr vermutlich umgestellt (bisher 31.07., Konsens 31.12.)', 'diagnose'))
        f = abschluss_frist(D('2025-05-31', '2026-12-31'), HEUTE)          # mit gueltigem Block ebenso (IGG-Muster)
        self.assertEqual((f['status'], f['abschluss_quelle']), ('offen', 'block'))

    def test_gleicher_monat_bleibt_ueberfaellig(self):
        self.assertEqual(abschluss_frist(V('2024-12-31', '2026-12-31'), HEUTE)['status'], 'ueberfaellig')   # SKYD
        self.assertEqual(abschluss_frist(D('2025-07-31', '2027-07-31'), HEUTE)['status'], 'ueberfaellig')   # 122 Tage, gleicher Stichtag
        self.assertEqual(abschluss_frist(D('2025-07-12', '2027-07-31'), HEUTE)['status'], 'ueberfaellig')   # 19 Tage Abstand: Toleranz

    def test_neuerer_abschluss_bleibt_aktuell(self):
        self.assertEqual(abschluss_frist(D('2026-03-31', '2026-12-31'), HEUTE)['status'], 'aktuell')        # Abschluss nach dem Stichtag


if __name__ == '__main__':
    unittest.main()
