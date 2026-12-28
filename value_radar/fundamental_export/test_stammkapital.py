"""Eigenkapital der Stammaktionäre bei Finanzwerten (stammkapital_v1, seit 28.12.2026, P82)."""
import json
import pathlib
import unittest

import stammkapital as S

E, V = '2025-12-31', '2024-12-31'
AB = '2026-12-28T00:00:00+00:00'


def abschluss(**o):
    return {'end': E, 'currency': 'EUR', 'fields': {'equity': 100.0, 'net_income': 10.0}, **o}


def tabellen(bilanz=None, vor=None, stamm_gewinn=9.4, tag=E):
    z = {'Stockholders Equity': 100.0, 'Common Stock Equity': 100.0, 'Other Equity Interest': 10.0, **(bilanz or {})}
    return {'balance': {tag + 'T00:00:00.000': z, V + 'T00:00:00.000': vor or {'Other Equity Interest': 10.0}},
            'income': {tag + 'T00:00:00.000': {'Net Income': 10.0, 'Net Income Common Stockholders': stamm_gewinn}}}


def b(annual=None, frames=None, playbook='financial'):
    return S.block(annual or abschluss(), frames or tabellen(), playbook, AB, 'https://finance.yahoo.com/quote/X/balance-sheet/')


class Block(unittest.TestCase):
    def test_nachrangkapital_nur_mit_passender_ausschuettung(self):
        self.assertEqual((b()['art'], b()['weitere'], b()['weitere_vorjahr']), ('nachrangkapital', 10.0, 10.0))
        for g in (10.0, 9.8, 8.5, None):    # 0 %, 2 %, 15 %, fehlt
            self.assertIsNone(b(frames=tabellen(stamm_gewinn=g)), g)
        self.assertIsNone(b(frames=tabellen({'Other Equity Interest': 26.0}, stamm_gewinn=8.4)), 'über 25 %')

    def test_getrennt_geht_vor(self):
        self.assertEqual(b(frames=tabellen({'Common Stock Equity': 92.0}))['art'], 'getrennt')
        self.assertEqual(b(frames=tabellen({'Common Stock Equity': 92.0}, stamm_gewinn=None))['art'], 'getrennt')
        for s in (99.5, 45.0, -3.0, 104.0):
            self.assertIsNone(b(frames=tabellen({'Common Stock Equity': s, 'Other Equity Interest': None})), s)

    def test_identitaet(self):
        self.assertIsNone(b(playbook='quality'))
        self.assertIsNone(b(playbook=None))
        self.assertIsNone(b(abschluss(end='2025-12-30')), 'anderer Stichtag')
        self.assertIsNone(b(abschluss(fields={'equity': 95.0})), 'anderes Eigenkapital')
        self.assertIsNone(b(abschluss(fields={})))
        self.assertIsNone(S.block(None, tabellen(), 'financial', AB))

    def test_halten(self):
        alt = {'annual': {**abschluss(), 'stammkapital': b()}}
        self.assertEqual(S.halten({'annual': abschluss()}, alt, 'financial')['annual']['stammkapital']['retrieved_at'], AB)
        for neu in (abschluss(end='2026-12-31'), abschluss(currency='USD'), abschluss(fields={'equity': 90.0})):
            self.assertNotIn('stammkapital', S.halten({'annual': neu}, alt, 'financial')['annual'])
        self.assertNotIn('stammkapital', S.halten(alt, None, 'quality')['annual'], 'nicht mehr im Finanzmodell')
        self.assertEqual(S.halten({'annual': None}, alt, 'financial'), {'annual': None})
        kaputt = json.loads(json.dumps(alt)); kaputt['annual']['stammkapital']['gewinn_stamm'] = 10.0
        self.assertNotIn('stammkapital', S.halten({'annual': abschluss()}, kaputt, 'financial')['annual'])

    def test_app_hat_gleiche_grenzen(self):
        t = (pathlib.Path(__file__).resolve().parents[1] / 'risk_precompute/src/lib/fundamental-supplement.ts').read_text(encoding='utf-8')
        z = lambda x: str(x).replace('0.', '.', 1)
        self.assertIn(f"STAMMKAPITAL_METHODE='{S.METHODE}',STAMMKAPITAL_GLEICH={z(S.GLEICH_EK)},STAMMKAPITAL_MIN={z(S.MIN)},"
                      f"STAMMKAPITAL_MAX_GETRENNT={z(S.MAX_GETRENNT)},STAMMKAPITAL_MAX_NACHRANG={z(S.MAX_NACHRANG)},"
                      f"STAMMKAPITAL_KUPON=[{z(S.KUPON[0])},{z(S.KUPON[1])}]", t)


if __name__ == '__main__':
    unittest.main()
