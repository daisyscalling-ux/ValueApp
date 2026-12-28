import unittest

import stammkapital_messung as M


def datei(**f):
    return {'annual': {'end': '2025-12-31', 'fields': {'equity': 100.0, 'net_income': 10.0, 'eps_trailing': 0.9, 'weighted_shares': 10.0, **f}}}


def abruf(stamm=90.0, end='2025-12-31', **o):
    b = {'Stockholders Equity': 100.0}
    if stamm is not None:
        b['Common Stock Equity'] = stamm
    return {'bilanz': {end: b}, 'gewinn': {end: {'Net Income': 10.0, 'Net Income Common Stockholders': 9.0}}, **o}


class Messung(unittest.TestCase):
    def test_felder_juengste_jahre_ohne_leere(self):
        t = {'2023-12-31T00:00:00': {'A': 1}, '2025-12-31T00:00:00': {'A': 3, 'B': None}, '2024-12-31T00:00:00': {'A': float('nan')}}
        self.assertEqual(M.felder(t, ('A', 'B')), {'2025-12-31': {'A': 3.0}, '2024-12-31': {}})

    def test_anteile_und_sec(self):
        e = M.auswerten({'A': abruf(sec={'PreferredStockValue': 10.0}), 'B': abruf(sec={'PreferredStockValue': 3.0}), 'C': abruf(100.0), 'D': abruf(None),
                         'E': abruf(end='2024-12-31'), 'F': {'fehler': 'x'}}, {s: datei() for s in 'ABCDEF'})
        self.assertEqual((e['titel']['A']['anteil'], e['titel']['A']['anteil_gewinn'], e['titel']['A']['luecke_eps']), (0.1, 0.1, 0.1))
        z = e['zaehlung']
        self.assertEqual((z['getrennt, Anteil über 1 %'], z['kein Unterschied'], z['Stammkapital fehlt'], z['kein gleicher Stichtag'], z['Abruf gescheitert']), (2, 1, 1, 1, 1))
        self.assertEqual((z['SEC bestätigt'], z['SEC weicht ab'], z['EPS-Lücke, aber Eigenkapital ungetrennt']), (1, 1, 1))

    def test_andere_basis_wird_markiert(self):
        self.assertFalse(M.auswerten({'A': abruf()}, {'A': datei(equity=120.0)})['titel']['A']['gleiche_basis'])

    def test_sec_nur_10k_zum_stichtag(self):
        x = lambda end, form, filed, val: {'end': end, 'form': form, 'filed': filed, 'val': val}
        d = {'facts': {'us-gaap': {'PreferredStockValue': {'units': {'USD': [x('2025-12-31', '10-K', '2026-02-01', 5), x('2025-12-31', '10-Q', '2026-05-01', 7), x('2024-12-31', '10-K', '2026-02-01', 9)]}}}}}
        self.assertEqual(M.sec_vorzug(d, '2025-12-31'), {'PreferredStockValue': 5})
        self.assertEqual(M.sec_vorzug({}, '2025-12-31'), {})


if __name__ == '__main__':
    unittest.main()
