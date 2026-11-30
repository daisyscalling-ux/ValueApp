"""Ueberfaellige Jahresabschluesse (annual_overdue_120d_v1, seit 30.11.2026); gleiche Regeln wie die App (abschluss-frist.ts)."""
import datetime as dt
import unittest
from export_fundamentals import abschluss_frist, ABSCHLUSS_FRIST_METHOD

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


if __name__ == '__main__':
    unittest.main()
