"""Tests für split_markt_v1 (P102), Zahlen aus dem Datenverlauf von Hitachi Construction, Hermès-ADR und SanDisk."""
import unittest

import split_markt as M

S3 = [{'date': '2026-12-29', 'ratio': 3.0}]


def stand(zeit, kurs, aktien, ziel=None, splits=(), symbol='TSE:6305', cur='JPY'):
    return {'symbol': symbol, 'splits': list(splits), 'market': {'currency': cur, 'quote_at': zeit, 'fields': {'price': kurs, 'shares_out': aktien, 'target_mean': ziel}}}


VOR = stand('2026-12-28T06:30:00+00:00', 5260.0, 206760801.0, 5970.0)
TAG = stand('2026-12-29T00:11:57+00:00', 1759.0, 206760801.0, 5970.0, S3)
NACH = stand('2026-12-29T06:30:00+00:00', 1773.5, 620282403.0, 2017.96, S3)


def offen(d):
    b = d.get('split_markt')
    return bool(b) and not b.get('abgeschlossen')


class SplitMarkt(unittest.TestCase):
    def test_hitachi_gemischt_dann_abgeschlossen(self):
        a = M.pruefen(TAG, VOR, '2026-12-29')
        self.assertEqual(a['split_markt']['umgestellt'], {'price': True, 'shares_out': False, 'target_mean': False})
        self.assertEqual((a['split_markt']['faktor'], a['split_markt']['vorher']['shares_out']), (3.0, 206760801.0))
        self.assertNotIn('split_markt', TAG)
        b = M.pruefen(TAG, a, '2026-12-30')
        self.assertTrue(offen(b), 'Vorstand vor dem Split bleibt der Vergleich')
        c = M.pruefen(NACH, b, '2026-12-30')
        self.assertEqual(c['split_markt']['abgeschlossen'], '2026-12-30')

    def test_hermes_adr_ohne_splitliste(self):
        z, neu = '2026-12-11T21:00:00+00:00', {'symbol': 'OTC:HESAY', 'cur': 'USD'}
        a = M.pruefen(stand(z, 26.459, 1046e6, 169.3, **neu), stand(z, 132.3, 1046e6, 169.3, **neu), '2026-12-13')
        self.assertEqual((a['split_markt']['faktor'], a['split_markt']['beleg']), (5.0, 'Kurs zur selben Kurszeit umgerechnet'))
        b = M.pruefen(stand('2026-12-14T21:00:00+00:00', 26.15, 1046e6, 33.87, **neu), a, '2026-12-15')
        self.assertEqual(b['split_markt']['umgestellt'], {'price': True, 'shares_out': False, 'target_mean': True})
        c = M.pruefen(stand('2026-12-14T21:00:00+00:00', 26.15, 5218e6, 33.87, **neu), b, '2026-12-15')
        self.assertFalse(offen(c))

    def test_abgeschlossener_split_wird_nicht_neu_geprueft(self):
        s = [{'date': '2026-12-14', 'ratio': 5.0}]
        z = '2026-12-11T21:00:00+00:00'
        a = M.pruefen(stand(z, 26.459, 5218e6, 33.9), stand(z, 132.3, 1046e6, 169.3), '2026-12-13')
        self.assertFalse(offen(a))
        b = M.pruefen(stand('2026-12-14T21:00:00+00:00', 26.2, 5218e6, 33.9, s), a, '2026-12-14')
        self.assertFalse(offen(b), 'gleicher Split, erst später in der Liste')
        self.assertEqual(b['split_markt']['abgeschlossen'], '2026-12-13')
        c = M.pruefen(stand('2027-01-08T21:00:00+00:00', 13.1, 5218e6, 33.9, [{'date': '2027-01-08', 'ratio': 2.0}]), b, '2027-01-08')
        self.assertTrue(offen(c), 'neuer Split zählt')
        self.assertNotIn('split_markt', M.pruefen(NACH, b, '2027-02-20'))

    def test_gleichzeitig_umgestellt_und_zusammenlegung(self):
        sndk = M.pruefen(stand('2026-11-20T15:57:00+00:00', 80.97, 1138e6, 255.9, [{'date': '2026-11-20', 'ratio': 8.0}]),
                         stand('2026-11-19T16:20:00+00:00', 798.5, 142e6, 2047.4), '2026-11-20')
        self.assertFalse(offen(sndk))
        zus = M.pruefen(stand('2026-06-15T15:00:00+00:00', 5.1, 21e9, None, [{'date': '2026-06-15', 'ratio': 0.1}]),
                        stand('2026-06-12T15:00:00+00:00', 0.5, 21e9), '2026-06-15')
        self.assertEqual(zus['split_markt']['umgestellt'], {'price': True, 'shares_out': False})

    def test_aktienzahl_vor_dem_kurs(self):
        d = M.pruefen(stand('2026-12-28T06:30:00+00:00', 5260.0, 620282403.0, 5970.0, S3), VOR, '2026-12-28')
        self.assertEqual(d['split_markt']['umgestellt'], {'price': False, 'shares_out': True, 'target_mean': False})

    def test_kein_split(self):
        ohne = lambda d, o, t='2026-12-29': self.assertNotIn('split_markt', M.pruefen(d, o, t))
        ohne(stand('2026-12-29T06:30:00+00:00', 1759.0, 206760801.0), VOR)                                          # Kurssturz ohne Split
        ohne(stand('2026-12-29T06:30:00+00:00', 2200.0, 206760801.0, None, [{'date': '2026-12-29', 'ratio': 2.39}]), VOR)   # Abspaltung
        ohne(stand('2026-12-29T06:30:00+00:00', 4780.0, 206760801.0, None, [{'date': '2026-12-29', 'ratio': 1.1}]), VOR)    # Gratisaktien
        ohne(stand('2026-12-28T06:30:00+00:00', 52.6, 206760801.0), VOR)                                            # Pfund und Pence
        ohne(stand('2026-12-29T06:30:00+00:00', 1759.0, 206760801.0, None, [{'date': '2026-01-05', 'ratio': 3.0}]), VOR)    # alter Split
        ohne(TAG, None)
        ohne(TAG, {**VOR, 'symbol': 'TSE:9104'})
        ohne(stand('2026-12-29T00:11:57+00:00', 1759.0, 206760801.0, None, S3, cur='USD'), VOR)
        ohne(stand('2026-12-29T00:11:57+00:00', 1759.0, None, None, S3), VOR)

    def test_frist(self):
        a = M.pruefen(TAG, VOR, '2026-12-29')
        self.assertTrue(offen(M.pruefen(TAG, a, '2027-01-28')))
        self.assertNotIn('split_markt', M.pruefen(TAG, a, '2027-01-29'))


if __name__ == '__main__':
    unittest.main()
