import io
import unittest
import zipfile
import insider_messung as m


def datei(meld, owner, trans, ohne=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for name, zeilen in (('SUBMISSION.tsv', meld), ('REPORTINGOWNER.tsv', owner), ('NONDERIV_TRANS.tsv', trans)):
            sp = [s for s in m.SPALTEN[name] if s != ohne]
            z.writestr(name, '\n'.join(['\t'.join(sp)] + ['\t'.join(map(str, r)) for r in zeilen]) + '\n')
    return b.getvalue()


MELD = [('a1', '05-MAR-2024', '4', '0000000001'), ('a2', '06-MAR-2024', '4', '1'), ('a3', '07-MAR-2024', '4/A', '1'), ('a4', '08-MAR-2024', '4', '1'), ('a5', '08-MAR-2024', '4', '2')]
OWNER = [('a1', '11', 'Officer'), ('a2', '12', 'Director,TenPercentOwner'), ('a3', '11', 'Officer'), ('a4', '13', 'TenPercentOwner'), ('a5', '14', 'Officer')]
T = '04-MAR-2024'
TRANS = [('a1', T, 'P', 100, 10, 'A'), ('a1', T, 'P', 50, 10, 'A'), ('a1', T, 'A', 999, 10, 'A'), ('a1', T, 'P', 5, '', 'A'), ('a2', T, 'P', 10, 10, 'A'),
         ('a2', T, 'S', 3, 10, 'D'), ('a3', T, 'P', 100, 10, 'A'), ('a4', T, 'P', 100, 10, 'A'), ('a5', T, 'P', 100, 10, 'A')]


class InsiderTests(unittest.TestCase):
    def test_nur_echte_kaeufe_von_vorstand_und_aufsichtsrat(self):
        r = m.quartal(datei(MELD, OWNER, TRANS), {1: 'NYSE:X'})
        self.assertEqual(sorted((x['art'], x['wert'], x['insider']) for x in r), [('kauf', 100, ['12']), ('kauf', 1500, ['11']), ('verkauf', 30, ['12'])])
        e = m.ereignisse(r, {1: 'NYSE:X'})
        self.assertEqual(e, {('NYSE:X', '2024-03'): {'wert': 1600, 'insider': {'11', '12'}, 'meldungen': 2}})

    def test_fraglicher_betrag_zaehlt_nicht(self):
        r = m.quartal(datei(MELD[:1], OWNER, [('a1', T, 'P', 10**8, 10, 'A')]), {1: 'X'})
        self.assertTrue(r[0]['fraglich'])
        self.assertEqual(m.ereignisse(r, {1: 'X'}), {})

    def test_fehlende_spalte_oder_tabelle_bricht_ab(self):
        with self.assertRaisesRegex(ValueError, 'TRANS_CODE'):
            m.quartal(datei(MELD, OWNER, TRANS, 'TRANS_CODE'), {1: 'X'})
        b = io.BytesIO()
        zipfile.ZipFile(b, 'w').close()
        with self.assertRaisesRegex(ValueError, 'fehlt'):
            m.quartal(b.getvalue(), {1: 'X'})

    def test_rendite_beginnt_im_folgemonat(self):
        self.assertAlmostEqual(m.rendite({'2023-11': 9, '2023-12': .1, '2024-01': .2, '2024-02': .3}, '2023-11', 3), .6)
        self.assertIsNone(m.rendite({'2023-12': .1}, '2023-11', 3))
        self.assertEqual(m.monat_plus('2024-01', -11), '2023-02')

    def test_wirkung_gegen_median(self):
        mon = [m.monat_plus('2022-01', i) for i in range(40)]
        reihen = {f'T{i}': {x: (.02 if i == 0 else 0) + (.001 if k % 2 and i == 0 else 0) for k, x in enumerate(mon)} for i in range(5)}
        w = m.wirkung([('T0', x) for x in mon[:30]], reihen, 3)
        self.assertEqual((w['ereignisse'], w['besser_als_median_pct']), (30, 100.0))
        self.assertAlmostEqual(w['mittel_pct'], 6.3, 0)
        self.assertIn('offen', m.wirkung([('T0', mon[0])], reihen, 3))

    def test_links(self):
        h = '<a href="/files/x/2021q4_form345.zip"></a><a href="/files/x/2022q1_form345.zip"></a><a href="https://www.sec.gov/f/2026Q3_form345.zip">'
        self.assertEqual(m.links(h), {'2022q1': 'https://www.sec.gov/files/x/2022q1_form345.zip', '2026q3': 'https://www.sec.gov/f/2026Q3_form345.zip'})


if __name__ == '__main__':
    unittest.main()
