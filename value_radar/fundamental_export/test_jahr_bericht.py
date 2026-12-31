import hashlib
import copy
import datetime as dt
import unittest

import jahr_bericht as J
import sec_beleg as S

HEUTE = dt.date(2026, 12, 31)
ISIN = 'US80004C2008'


class Liste(unittest.TestCase):
    def setUp(self):
        self.liste = J.liste_laden()

    def setze(self, isin=ISIN, heute=HEUTE, symbol='NASDAQ:SNDK', **o):
        l = copy.deepcopy(self.liste)
        l['eintraege'][0].update(o)
        return J.einsetzen({'symbol': symbol, 'jahr_bericht': 'alt'}, isin, l, heute).get('jahr_bericht')

    def test_sandisk(self):
        b = self.setze()
        self.assertEqual((b['jahr'], b['umsatz'], b['ebit'] + b['abschreibungen'], b['gewinn']), (2022, 9754e6, 1725e6, 1064e6))

    def test_belegzeilen_passen_zu_den_werten(self):
        for e in self.liste['eintraege']:
            w = {b['label']: b['werte'] for b in e['belegzeilen']}
            self.assertEqual([w[k][-1] * 1e6 for k in ('Revenue, net', 'Operating income (loss)', 'Depreciation and amortization', 'Net income (loss)')],
                             [e[k] for k in ('umsatz', 'ebit', 'abschreibungen', 'gewinn')])
            self.assertEqual(w['Revenue, net'][-2] * 1e6, e['anschluss_umsatz'])

    def test_verworfen_und_alter_block_entfernt(self):
        for k in ({'isin': 'US0000000000'}, {'isin': None}, {'symbol': 'NYSE:WDC'}, {'heute': dt.date(2028, 1, 1)}, {'sha256': 'x'},
                  {'source_url': 'http://x'}, {'umsatz': 0}, {'umsatz': None}, {'abschreibungen': -1}, {'ebit': 2e10}, {'jahr': 2019},
                  {'seite': ''}, {'reviewed_on': '2027-06-01'}, {'method': 'x'}):
            self.assertIsNone(self.setze(**k), k)


class Beleg(unittest.TestCase):
    ROH = ('<table><tr><td>Revenue, net</td><td>$</td><td>6,663</td><td>6,086</td><td>9,754</td></tr>'
           '<tr><td>Operating income (loss)</td><td>( 468</td><td>)</td><td>(\u00a02,035</td><td>)</td><td>1,200</td></tr>'
           '<tr><td>Goodwill&#160;impairment</td><td>\u2014</td><td>671</td><td>\u2014</td></tr></table>').encode()

    def test_zeilen_finden(self):
        z = S.zeilen(self.ROH)
        for label, w in (('Revenue, net', [6663, 6086, 9754]), ('Operating income (loss)', [-468, -2035, 1200]), ('Goodwill impairment', [0, 671, 0])):
            self.assertTrue(S.suchen(z, label, w)[0], label)

    def test_falsche_werte_oder_reihenfolge(self):
        z = S.zeilen(self.ROH)
        self.assertFalse(S.suchen(z, 'Revenue, net', [9754, 6086, 6663])[0])
        self.assertFalse(S.suchen(z, 'Operating income (loss)', [468, 2035, 1200])[0])
        self.assertFalse(S.suchen(z, 'Net income', [1])[0])

    def test_pruefsumme_ohne_server_skript(self):
        """Der SEC-Server hängt ein Skript mit wechselnder Adresse an (31.12.2026)."""
        seite = lambda skript, text=b'Umsatz 9,754': b'<html><body><p>' + text + b'</p>\n' + skript + b'</body></html>\n'
        skript = lambda adresse: b'<script type="text/javascript"  src="' + adresse + b'"></script>'
        ohne = S.pruefsumme(seite(b''))
        self.assertEqual(ohne, hashlib.sha256(seite(b'')).hexdigest())
        for a in (b'/QIkgtqCkk/vif/W5K_UQ/PIWswZwMB', b'/anders/x-1'):
            self.assertEqual(S.pruefsumme(seite(skript(a))), ohne)
        self.assertNotEqual(S.pruefsumme(seite(skript(b'/a/b'), b'Umsatz 9,755')), ohne, 'geänderter Bericht')
        for fremd in (skript(b'https://fremd.example/x'), b'<script type="text/javascript" src="/a">x()</script>', skript(b'/a') + b'<p>neu</p>'):
            self.assertNotEqual(S.pruefsumme(seite(fremd)), ohne, fremd)

    def test_sec_eintraege_tragen_die_basis(self):
        e = S.eintraege()
        self.assertEqual({x['listing_symbol'] for x in e}, {'NASDAQ:SNDK', 'CPH:GMAB'})
        self.assertTrue(all(x['sha256_basis'] == S.SHA_BASIS and x['belegzeilen'] for x in e))

    def test_nur_sec_archiv_und_mit_kennung(self):
        gut = 'https://www.sec.gov/Archives/edgar/data/2023554/000119312525085694/d934557ds1.htm'
        for url, agent in ((gut, ''), ('https://example.com/a.htm', 'x'), (gut + '?a=1', 'x'), ('http' + gut[5:], 'x')):
            with self.assertRaises(ValueError):
                S.abrufen(url, agent, None)


if __name__ == '__main__':
    unittest.main()
