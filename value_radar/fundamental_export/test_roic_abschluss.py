import copy
import datetime as dt
import json
import unittest

import roic_abschluss as R

JETZT = dt.datetime(2026, 12, 22, 20, tzinfo=dt.timezone.utc)
ISIN = 'GB00B8C3BL03'
FREI = {'method': 'roic_eps_freigabe_v1', 'review_expires': '2027-12-03', 'titel': {}}


def zeilen(sym='LSE:SGE', w='GBP', neu='2026-09-30', alt='2025-09-30'):
    k = lambda d: {'symbol': sym, 'period_type': 'annual', 'period_end_date': d, 'currency': w, 'fx_applied': False}
    guv = lambda d, u, g, e: {**k(d), 'is_sales_revenue_turnover': u, 'is_net_income': g, 'diluted_eps': e, 'is_sh_for_diluted_eps': round(g / e), 'is_oper_income': 500, 'is_gross_profit': 900, 'is_int_expense': 50}
    ev = lambda d, s: {**k(d), 'short_and_long_term_debt': s, 'bs_cash_near_cash_item': 390, 'bs_tot_cap': s + 720 + 10, 'bs_minority_noncontrolling_interest': 10}
    cf = lambda d: {**k(d), 'cf_cash_from_oper': 528, 'cf_cap_expenditures': -59}
    return {'income': [guv(neu, 2700, 400, 0.4), guv(alt, 2513, 369, 0.3716)], 'enterprise_value': [ev(neu, 1600), ev(alt, 1579)],
            'cashflow': [cf(neu), cf(alt)], 'balance': [{**k(neu), 'bs_tot_asset': 3982}]}


def daten(sym='LSE:SGE', w='GBP'):
    return {'schema': 1, 'symbol': sym, 'latest_fiscal_end': '2026-09-30', 'splits': [], 'market': {'currency': w, 'fields': {'shares_out': 1000}},
            'annual': {'end': '2025-09-30', 'period_type': 'annual', 'currency': w, 'source': R.YAHOO, 'field_sources': {},
                       'fields': {'revenue': 2513, 'net_income': 369, 'eps_trailing': 0.3716, 'equity': 720, 'total_debt': 1579, 'cash': 390, 'operating_cashflow': 528}}}


def edinet(sym, isin, gewinn=400, eps=0.4):
    return {'stocks': {sym: {'inputIdentity': {'listing_symbol': sym, 'isin': isin}, 'source_url': 'https://disclosure2.edinet-fsa.go.jp/', 'berichte': [
        {'docID': 'S100ZP41', 'fileSha256': 'a' * 64, 'submitDateTime': '2026-12-20', 'jahre': [{'end': '2026-09-30', 'fields': {'net_income': gewinn, 'eps_diluted': eps}}]}]}}}


class Block(unittest.TestCase):
    def bau(self, d=None, roh=None, isin=ISIN, aufl=None, ed=None, frei=FREI):
        d = d or daten()
        return R.block_bauen(d, isin, aufl or {'symbol': d['symbol'], 'isin': isin}, roh or zeilen(d['symbol'], d['annual']['currency']), ed, frei, JETZT)

    def test_vollstaendig_mit_belegtem_eps(self):
        d = daten(); vorher = copy.deepcopy(d)
        b = self.bau(d)
        f = b['annual']['fields']
        self.assertTrue(b['usable'], b['grund'])
        self.assertEqual((f['revenue'], f['equity'], f['total_debt'], f['capex'], f['total_assets'], f['eps_trailing']), (2700, 720, 1600, -59, 3982, 0.4))
        self.assertAlmostEqual(f['revenue_growth'], 2700 / 2513 - 1)
        self.assertEqual(b['eps_beleg'], {'art': 'vorjahr'})
        self.assertEqual((b['annual']['source'], b['scoreContribution'], len(b['sha256'])), (R.QUELLE, 0, 64))
        self.assertEqual(d, vorher, 'gespeicherter Abschluss bleibt unverändert')

    def test_offen_mit_grund(self):
        def roh(t, i, k, v):
            r = zeilen(); r[t][i][k] = v; return r
        for name, r, grund in (
                ('Kernfeld fehlt', roh('cashflow', 0, 'cf_cash_from_oper', None), 'operating_cashflow'),
                ('Schulden 0', roh('enterprise_value', 0, 'short_and_long_term_debt', 0), 'mit 0 gemeldet'),
                ('Vorjahr weicht ab', roh('income', 1, 'is_net_income', 400), 'nicht bestanden (net_income)'),
                ('Vorjahr fehlt', roh('income', 1, 'is_net_income', None), 'nicht möglich (net_income)'),
                ('Währung', roh('enterprise_value', 0, 'currency', 'USD'), 'andere Währung'),
                ('umgerechnet', roh('income', 0, 'fx_applied', True), 'umgerechnete'),
                ('Quartalszeile', roh('income', 0, 'period_type', 'quarterly'), 'noch nicht vorhanden'),
                ('anderes Symbol', roh('income', 0, 'symbol', 'NYSE:SGE'), 'noch nicht vorhanden'),
                ('Stichtage', roh('cashflow', 0, 'period_end_date', '2026-09-27'), 'Stichtage der Tabellen')):
            b = self.bau(roh=r)
            self.assertFalse(b['usable'], name)
            self.assertIn(grund, b['grund'], name)
            self.assertNotIn('annual', b, name)
        self.assertIn('statt', self.bau(aufl={'symbol': 'LSE:SGE', 'isin': 'US0000000000'})['grund'])
        self.assertIn('ISIN', self.bau(isin=None, aufl={'symbol': 'LSE:SGE'})['grund'])
        d = daten(); d['annual']['end'] = '2024-09-30'
        self.assertIn('nicht das Vorjahr', self.bau(d)['grund'])

    def test_eps_nur_belegt(self):
        d = daten(); d['annual']['fields']['eps_trailing'] = 0.38          # 2 % daneben: auch die Freigabeliste hilft nicht
        frei = {**FREI, 'titel': {'LSE:SGE': {'end': '2025-09-30', 'abweichung': 0.0}}}
        b = self.bau(d, frei=frei)
        self.assertTrue(b['usable']); self.assertIsNone(b['annual']['fields']['eps_trailing']); self.assertIn('EPS offen', b['hinweis'])
        self.assertIn('eps_trailing', b['annual']['missing_fields'])
        d['annual']['field_sources'] = {'eps_trailing': {'derivation': 'eps_roic_v1'}}   # ROIC gegen sich selbst ist kein Beleg
        self.assertEqual(self.bau(d, frei=frei)['eps_beleg']['art'], 'freigabe')
        self.assertIsNone(self.bau(d)['eps_beleg']['art'])
        self.assertIsNone(self.bau(d, frei={**frei, 'review_expires': '2026-12-01'})['eps_beleg']['art'], 'Freigabe abgelaufen')

    def test_japan_nur_mit_edinet(self):
        s, isin = 'TSE:4751', 'JP3311400000'
        d = daten(s, 'JPY')
        self.assertIn('EDINET-Bericht', self.bau(d, isin=isin)['grund'])
        self.assertIn('EDINET-Bericht', self.bau(d, isin=isin, ed=edinet(s, 'JP0000000000'))['grund'])
        self.assertIn('weicht vom EDINET', self.bau(d, isin=isin, ed=edinet(s, isin, gewinn=300))['grund'])   # Jahrestausch wie P47
        b = self.bau(d, isin=isin, ed=edinet(s, isin, eps=0.41))
        self.assertEqual((b['annual']['fields']['eps_trailing'], b['eps_beleg']), (0.41, {'art': 'edinet', 'docID': 'S100ZP41'}))


class Einsetzen(unittest.TestCase):
    def lauf(self, d, alt=None, roh=None, jetzt=JETZT):
        self.abrufe = 0

        def holen(sym, ziel):
            self.abrufe += 1
            if roh == 'fehler':
                raise OSError
            return roh if roh is not None else zeilen()
        return R.einsetzen(d, alt, ISIN, lambda s: {'symbol': s, 'isin': ISIN}, holen, None, FREI, jetzt)

    def test_nur_bei_luecke(self):
        for name, aend in (('Yahoo hat das Jahr', lambda d: d.update(latest_fiscal_end='2025-09-30')), ('SEC', lambda d: d['annual'].update(source='SEC companyfacts / US-GAAP')),
                           ('kein Abschluss', lambda d: d.update(annual=None)), ('Zukunft', lambda d: d.update(latest_fiscal_end='2026-12-31'))):
            d = daten(); aend(d); d['annual_roic'] = {'usable': True}
            self.assertNotIn('annual_roic', self.lauf(d), name)
            self.assertEqual(self.abrufe, 0, name)

    def test_abrufabstand_und_fehler(self):
        alt = self.lauf(daten())['annual_roic']
        self.assertTrue(alt['usable'])
        self.lauf(daten(), alt, jetzt=JETZT + dt.timedelta(days=3)); self.assertEqual(self.abrufe, 0)
        spaet = JETZT + dt.timedelta(days=4)
        self.assertEqual(self.lauf(daten(), alt, jetzt=spaet)['annual_roic']['as_of'], spaet.isoformat()); self.assertEqual(self.abrufe, 1)
        self.assertIs(self.lauf(daten(), alt, 'fehler', spaet)['annual_roic'], alt, 'Netzfehler: alter Stand bleibt datiert')
        d = daten(); d['annual']['end'] = '2025-09-28'
        self.lauf(d, alt); self.assertEqual(self.abrufe, 1, 'anderer Vorjahresabschluss: Beleg neu')
        offen = self.lauf(daten(), roh={'income': []})['annual_roic']
        self.assertFalse(offen['usable'])
        self.lauf(daten(), offen, jetzt=JETZT + dt.timedelta(days=1)); self.assertEqual(self.abrufe, 0)
        self.assertTrue(self.lauf(daten(), offen, jetzt=JETZT + dt.timedelta(days=2))['annual_roic']['usable'])

    def test_wirksam_und_json(self):
        d = self.lauf(daten()); w = R.wirksam(d)
        self.assertEqual((w['annual']['end'], d['annual']['end']), ('2026-09-30', '2025-09-30'))
        self.assertIs(R.wirksam(daten()).get('annual_roic'), None)
        json.dumps(d, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
