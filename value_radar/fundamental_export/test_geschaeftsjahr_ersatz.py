"""Tests für geschaeftsjahr_abschluss_v1 (Geschäftsjahresende aus dem Abschluss, seit 31.12.2026, P115)."""
import copy
import datetime as dt
import json
import pathlib
import unittest

import export_fundamentals as X
import geschaeftsjahr_ersatz as G

HEUTE = '2026-12-31T07:10:00+00:00'
EPS = {'0y': {'avg': 0.15, 'numberOfAnalysts': 5, 'yearAgoEps': 0.14}, '+1y': {'avg': 0.18, 'numberOfAnalysts': 5}}
UMSATZ = {'0y': {'avg': 560e6, 'low': 540e6, 'high': 580e6, 'numberOfAnalysts': 5, 'yearAgoRevenue': 521e6},
          '+1y': {'avg': 600e6, 'low': 580e6, 'high': 620e6, 'numberOfAnalysts': 5}}


def titel(ende='2026-03-31', info=None, heute=HEUTE, eps=EPS, umsatz=UMSATZ, **aend):
    info = {'financialCurrency': 'GBP', **(info or {})}
    jetzt = dt.datetime.fromisoformat(heute)
    return {'symbol': 'LSE:X', 'retrieved_at': heute, 'annual_retrieved_at': heute, 'latest_fiscal_end': None,
            'geschaeftsjahr_fehlt': G.beide_daten_fehlen(info),
            'annual': {'end': ende, 'period_type': 'annual', 'currency': 'GBP', 'source': 'Yahoo annual statements',
                       'fields': {'revenue': 302.7e6, 'eps_trailing': 0.0887}},
            'estimates': X.consensus_estimates(eps, info, 'BBOX.L', jetzt), 'revenue_estimates': X.revenue_estimates(umsatz, {}, info, 'BBOX.L', jetzt), **aend}


class Ersatz(unittest.TestCase):
    def test_beide_daten_fehlen(self):
        d = G.einsetzen(titel())
        for k in ('estimates', 'revenue_estimates'):
            b = d[k]
            self.assertTrue(b['usable']); self.assertIsNone(b['reason'])
            self.assertEqual([b['periods'][p]['fiscal_end'] for p in ('0y', '+1y')], ['2027-03-31', '2028-03-31'])
            q = b['geschaeftsjahr_ersatz']
            self.assertEqual((q['methode'], q['abschluss_ende'], q['scoreContribution']), (G.METHODE, '2026-03-31', 0)); self.assertIn('Yahoo nennt derzeit keines', q['hinweis'])
        self.assertIsNone(d['latest_fiscal_end']); self.assertNotIn('geschaeftsjahr_fehlt', d)

    def test_anbieterdaten_haben_vorrang_und_widerspruch_bleibt_offen(self):
        t = lambda s: dt.datetime.fromisoformat(s + 'T00:00:00+00:00').timestamp()
        voll = titel(info={'lastFiscalYearEnd': t('2026-03-31'), 'nextFiscalYearEnd': t('2027-03-31')})
        self.assertNotIn('geschaeftsjahr_ersatz', G.einsetzen(voll)['estimates'])
        for info in ({'lastFiscalYearEnd': t('2026-03-31')}, {'nextFiscalYearEnd': t('2027-03-31')},
                     {'lastFiscalYearEnd': t('2027-03-31'), 'nextFiscalYearEnd': t('2026-03-31')}):
            d = G.einsetzen(titel(info=info))
            self.assertFalse(d['estimates']['usable'], info); self.assertNotIn('geschaeftsjahr_ersatz', d['estimates'])

    def test_abschluss_muss_aus_demselben_abruf_stammen(self):
        d = G.einsetzen(titel(annual_retrieved_at='2026-12-20T07:00:00+00:00'))
        self.assertFalse(d['estimates']['usable']); self.assertEqual(d['estimates']['reason'], G.OFFEN)
        self.assertFalse(G.einsetzen(titel(annual=None))['estimates']['usable'])

    def test_gehaltener_abschluss_nur_mit_bestaetigung(self):
        alt = '2026-12-07T20:00:00+00:00'
        d = titel(annual_retrieved_at=alt)
        d['annual']['fields'].update(net_income=2e8, operating_cashflow=3e8)
        w = {'net_income': {'gehalten': 2e8, 'heute': 2e8}, 'operating_cashflow': {'gehalten': 3e8, 'heute': 3e8}}
        b = {'methode': 'yahoo_abschluss_bestaetigt_v1', 'stichtag': '2026-03-31', 'abgerufen_am': alt, 'bestaetigt_am': HEUTE, 'verglichen': w}
        self.assertTrue(G.einsetzen({**copy.deepcopy(d), 'annual_bestaetigung': b})['estimates']['usable'])
        self.assertFalse(G.einsetzen({**copy.deepcopy(d), 'annual_bestaetigung': {**b, 'bestaetigt_am': '2026-12-30T07:00:00+00:00'}})['estimates']['usable'])

    def test_nach_dem_jahresende_nur_mit_passendem_vorjahr(self):
        """Michelin ab dem 1. Januar: Das abgeleitete laufende Jahr ist beendet, Yahoo könnte schon weitergerückt sein."""
        neu = '2027-01-05T07:10:00+00:00'
        eps = copy.deepcopy(EPS); eps['0y']['yearAgoEps'] = 0.0887
        d = G.einsetzen(titel('2025-12-31', heute=neu, eps=eps))
        self.assertTrue(d['estimates']['usable']); self.assertEqual(d['estimates']['periods']['0y']['fiscal_end'], '2026-12-31')
        self.assertFalse(d['revenue_estimates']['usable'], 'Umsatz des Vorjahres passt nicht'); self.assertIn('nicht eindeutig', d['revenue_estimates']['reason'])
        d = titel('2025-12-31', heute=neu, eps=eps); d['estimates']['currency'] = 'USD'
        self.assertFalse(G.einsetzen(d)['estimates']['usable'])

    def test_nach_dem_jahresende_mit_frueherem_stand(self):
        """Tritax: bereinigte Gewinnbasis, das Vorjahres-Ist passt nie zum Abschluss."""
        lauf = lambda tag, old, **kw: G.einsetzen(titel('2025-12-31', heute=tag + 'T07:10:00+00:00', **kw), old)
        roh = titel('2025-12-31', heute='2026-12-31T07:10:00+00:00')   # Stand vor der Regel: ohne Datum, aber vor dem Jahresende
        d1 = lauf('2027-01-01', roh); q = d1['estimates']['geschaeftsjahr_ersatz']['vorjahr_beleg']
        self.assertEqual(q, {'art': 'vor_jahresende', 'wert': 0.14, 'stand': '2026-12-31', 'jahresende': '2026-12-31'})
        self.assertTrue(d1['revenue_estimates']['usable'])
        d2 = lauf('2027-01-02', d1)
        self.assertEqual(d2['estimates']['geschaeftsjahr_ersatz']['vorjahr_beleg'], q, 'Nachweis wird weitergeführt, nicht erneuert')
        neu = copy.deepcopy(EPS); neu['0y']['yearAgoEps'] = 0.155
        self.assertFalse(lauf('2027-01-03', d2, eps=neu)['estimates']['usable'], 'Quelle weitergerückt')
        self.assertFalse(lauf('2027-01-03', None)['estimates']['usable'])
        self.assertFalse(lauf('2027-01-03', {**d2, 'symbol': 'LSE:Y'})['estimates']['usable'], 'andere Notierung')
        self.assertFalse(lauf('2027-01-03', titel('2025-12-31', heute='2027-01-02T07:10:00+00:00'))['estimates']['usable'], 'Stand nach dem Jahresende ohne Datum')
        t = lambda s: dt.datetime.fromisoformat(s + 'T00:00:00+00:00').timestamp()
        anbieter = titel('2025-12-31', heute='2027-01-02T07:10:00+00:00', info={'lastFiscalYearEnd': t('2025-12-31'), 'nextFiscalYearEnd': t('2026-12-31')})
        self.assertEqual(lauf('2027-01-03', anbieter)['estimates']['geschaeftsjahr_ersatz']['vorjahr_beleg']['art'], 'anbieterdatum')

    def test_uebrige_pruefungen_gelten(self):
        u = copy.deepcopy(UMSATZ); u['+1y']['low'] = 700e6
        self.assertIn('Mittel ausserhalb', G.einsetzen(titel(umsatz=u))['revenue_estimates']['reason'])
        e = copy.deepcopy(EPS); e['+1y']['avg'] = None
        self.assertIn('Konsens fuer', G.einsetzen(titel(eps=e))['estimates']['reason'])
        d = titel(); d['estimates']['currency'] = None; d['estimates']['reason'] = 'Waehrung der Schaetzung fehlt'
        self.assertFalse(G.einsetzen(d)['estimates']['usable'])

    def test_schaltjahr(self):
        self.assertEqual(G._jahr_spaeter(dt.date(2028, 2, 29), 1), dt.date(2029, 2, 28))


if __name__ == '__main__':
    unittest.main()
