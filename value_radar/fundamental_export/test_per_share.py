import unittest
from export_fundamentals import dividende_laufend, kennzahlen_jahre, per_share_archivieren, PER_SHARE_METHOD, PER_SHARE_ARCHIVE_METHOD

FR = {'income': {'2025-10-31T00:00:00.000': {'Diluted EPS': 10.21, 'Net Income': 5.0e9}, '2024-10-31T00:00:00.000': {'Diluted EPS': 4.56, 'Net Income': 2.27e9}},
      'balance': {'2025-10-31T00:00:00.000': {'Stockholders Equity': 35e9, 'Ordinary Shares Number': 4.9e8}},
      'cashflow': {'2025-10-31T00:00:00.000': {'Cash Dividends Paid': -1.9e9}}}
INFO = {'financialCurrency': 'USD', 'currency': 'USD', 'symbol': 'ADI'}
KURSE = [('2024-10-30', 220.0, 0.0), ('2024-12-02', 210.0, 0.92), ('2025-03-03', 230.0, 0.99), ('2025-10-31', 300.0, 0.0), ('2025-11-03', 305.0, 0.99)]


class PerShare(unittest.TestCase):
    def test_jahre_mit_kurs_und_dividende(self):
        b = kennzahlen_jahre(FR, INFO, KURSE)
        self.assertEqual(b['method'], PER_SHARE_METHOD)
        j = {x['end']: x for x in b['jahre']}
        self.assertEqual(list(j), ['2024-10-31', '2025-10-31'], 'aufsteigend')
        n = j['2025-10-31']
        self.assertEqual((n['fields']['eps_diluted'], n['fields']['equity'], n['fields']['shares'], n['fields']['dividends_paid']), (10.21, 35e9, 4.9e8, 1.9e9))
        self.assertEqual((n['kurs']['datum'], n['kurs']['schluss']), ('2025-10-31', 300.0))
        self.assertAlmostEqual(n['kurs']['dividende_je_aktie'], 0.92 + 0.99, msg='nur Dividenden im Geschäftsjahr, nicht danach')
        a = j['2024-10-31']
        self.assertEqual((a['kurs']['datum'], a['fields']['equity']), ('2024-10-30', None), 'Kurs bis zum Stichtag, fehlende Bilanz bleibt None')

    def test_dividende_laufend(self):
        self.assertEqual(kennzahlen_jahre(FR, INFO, KURSE)['laufend'], {'method': 'dividende_laufend_v1', 'nach': '2025-10-31', 'bis': '2025-11-03', 'dividende_je_aktie': 0.99, 'zahlungen': 1, 'waehrung': 'USD'})
        k = [('2025-12-31', 27.9, 5.0), ('2026-03-16', 25.0, 0.5), ('2026-07-22', 26.0, 0.7), ('2026-11-16', 27.0, 1.0), ('2026-12-30', 27.78, 0.0), ('2027-02-01', 28.0, 0.5)]
        voll = dividende_laufend('2025-12-31', k, 'EUR')
        self.assertEqual((voll['dividende_je_aktie'], voll['zahlungen'], voll['bis']), (2.2, 3, '2026-12-31'), 'Stichtag und Folgejahr zählen nicht')
        self.assertEqual(dividende_laufend('2025-12-31', k[:5], 'EUR')['bis'], '2026-12-30')
        self.assertEqual(dividende_laufend('2025-12-31', [('2026-12-30', 27.0, 0.0)], 'EUR')['zahlungen'], 0, 'keine Ausschüttung ist belegt, nicht offen')
        for a in ((None, k, 'EUR'), ('2025-12-31', [], 'EUR'), ('2025-12-31', k, None), ('2027-02-01', k, 'EUR')):
            self.assertIsNone(dividende_laufend(*a))

    def test_kein_kurs_nahe_stichtag(self):
        b = kennzahlen_jahre(FR, INFO, [('2025-09-01', 280.0, 0.0)])
        n = [x for x in b['jahre'] if x['end'] == '2025-10-31'][0]
        self.assertIsNone(n['kurs']['schluss'], 'letzter Kurs mehr als 7 Tage vor dem Stichtag')
        self.assertIsNone(kennzahlen_jahre(FR, INFO, [])['jahre'][0]['kurs']['dividende_je_aktie'], 'ohne Kurshistorie keine Dividende 0')


def _datei(jahre, sym='NASDAQ:ADI', ys='ADI', stand='2026-11-26T05:00:00Z', method=PER_SHARE_METHOD):
    return {'symbol': sym, 'yahoo_symbol': ys, 'retrieved_at': stand, 'issues': [],
            'per_share': None if jahre is None else {'method': method, 'jahre': [{'end': e, 'fields': {'eps_diluted': v}} for e, v in jahre]}}


class Archiv(unittest.TestCase):
    def test_altes_jahr_bleibt_gekennzeichnet(self):
        alt = _datei([('2021-10-31', 3.0), ('2022-10-31', 5.0), ('2023-10-31', 6.0)], stand='2026-01-10T05:00:00Z')
        neu = per_share_archivieren(_datei([('2022-10-31', 5.1), ('2023-10-31', 6.0), ('2024-10-31', 4.56)]), alt)
        j = {x['end']: x for x in neu['per_share']['jahre']}
        self.assertEqual(list(j), ['2021-10-31', '2022-10-31', '2023-10-31', '2024-10-31'], 'aufsteigend, nichts gelöscht')
        self.assertEqual((j['2021-10-31']['herkunft'], j['2021-10-31']['zuletzt_geliefert']), ('archiv', '2026-01-10T05:00:00Z'))
        self.assertEqual((j['2022-10-31']['herkunft'], j['2022-10-31']['fields']['eps_diluted']), ('yahoo', 5.1), 'neue Lieferung gilt')
        self.assertEqual(neu['per_share']['archiv'], {'method': PER_SHARE_ARCHIVE_METHOD, 'jahre': 1})

    def test_archiv_wird_weitergereicht_mit_erstem_datum(self):
        erst = per_share_archivieren(_datei([('2022-10-31', 5.0)], stand='2026-02-01T00:00:00Z'), _datei([('2021-10-31', 3.0)], stand='2026-01-01T00:00:00Z'))
        zweit = per_share_archivieren(_datei([('2023-10-31', 6.0)], stand='2026-03-01T00:00:00Z'), erst)
        j = {x['end']: x for x in zweit['per_share']['jahre']}
        self.assertEqual(j['2021-10-31']['zuletzt_geliefert'], '2026-01-01T00:00:00Z', 'Datum der letzten echten Lieferung bleibt')
        self.assertEqual(j['2022-10-31']['zuletzt_geliefert'], '2026-02-01T00:00:00Z')
        self.assertEqual(zweit['per_share']['archiv']['jahre'], 2)

    def test_andere_notierung_oder_methode_verwirft(self):
        alt = _datei([('2021-10-31', 3.0)])
        neu = per_share_archivieren(_datei([('2024-10-31', 4.0)], ys='ADI.DE'), alt)
        self.assertEqual([x['end'] for x in neu['per_share']['jahre']], ['2024-10-31'])
        self.assertIn('Notierung abweichend', ' '.join(neu['issues']))
        anders = per_share_archivieren(_datei([('2024-10-31', 4.0)]), _datei([('2021-10-31', 3.0)], method='x'))
        self.assertEqual(len(anders['per_share']['jahre']), 1)

    def test_fehlender_abruf_behaelt_block_und_ohne_alt_nur_kennzeichnung(self):
        alt = _datei([('2021-10-31', 3.0)])
        neu = per_share_archivieren(_datei(None), alt)
        self.assertEqual(neu['per_share']['jahre'][0]['end'], '2021-10-31')
        self.assertIn('bisheriger Block behalten', ' '.join(neu['issues']))
        erst = per_share_archivieren(_datei([('2024-10-31', 4.0)]), None)
        self.assertEqual((erst['per_share']['jahre'][0]['herkunft'], 'archiv' in erst['per_share']), ('yahoo', False))


if __name__ == '__main__':
    unittest.main()


import export_fundamentals as EF


def _ps(jahre, sym='NASDAQ:MU', ys='MU', stand='2026-12-12T07:00:00Z', splits=None):
    return {'symbol': sym, 'yahoo_symbol': ys, 'retrieved_at': stand, 'splits': splits or [], 'issues': [],
            'per_share': {'method': PER_SHARE_METHOD, 'jahre': [dict(j) | {'fields': dict(j['fields'])} for j in jahre]}}


def _j(end, eps, ni, cur='USD', herkunft='yahoo', **kw):
    return {'end': end, 'currency': cur, 'herkunft': herkunft, 'fields': {'eps_diluted': eps, 'net_income': ni}, **kw}


class EpsFrueherAbruf(unittest.TestCase):
    """per_share_eps_frueher_v1: früher geliefertes EPS nur bei gleicher Notierung, Stichtag, Währung, Gewinn, ohne Split."""

    ALT = _ps([_j('2025-08-31', 7.59, 8.539e9, zuletzt_geliefert='2026-11-30T21:00:00Z'), _j('2026-08-31', 74.33, 8.4e10)], stand='2026-11-30T21:00:00Z')

    def _neu(self, **kw):
        return _ps([_j('2025-08-31', None, 8.539e9), _j('2026-08-31', None, 8.4e10)], **kw)

    def test_uebernahme_mit_kennzeichnung(self):
        d = EF.ps_eps_nachtragen(self._neu(), self.ALT, wiederherstellung={})
        j = {x['end']: x for x in d['per_share']['jahre']}
        self.assertEqual((j['2025-08-31']['fields']['eps_diluted'], j['2026-08-31']['fields']['eps_diluted']), (7.59, 74.33))
        q = j['2026-08-31']['feld_quellen']['eps_diluted']
        self.assertEqual((q['derivation'], q['zuletzt_geliefert'], q['herkunft']), (EF.PS_EPS_HALTEN_METHODE, '2026-11-30T21:00:00Z', 'vorheriger Abruf'))
        self.assertEqual(j['2025-08-31']['feld_quellen']['eps_diluted']['zuletzt_geliefert'], '2026-11-30T21:00:00Z', 'Lieferdatum des Jahres, nicht des Abrufs')

    def test_gewinn_abweichend_bleibt_offen(self):
        neu = _ps([_j('2026-08-31', None, 8.6e10)])
        d = EF.ps_eps_nachtragen(neu, self.ALT, wiederherstellung={})
        self.assertIsNone(d['per_share']['jahre'][0]['fields']['eps_diluted'], 'Gewinn weicht um mehr als 0,1 % ab (Restatement)')
        self.assertNotIn('feld_quellen', d['per_share']['jahre'][0])

    def test_fehlender_gewinn_bleibt_offen(self):
        d = EF.ps_eps_nachtragen(_ps([_j('2026-08-31', None, None)]), self.ALT, wiederherstellung={})
        self.assertIsNone(d['per_share']['jahre'][0]['fields']['eps_diluted'])

    def test_waehrung_abweichend_bleibt_offen(self):
        d = EF.ps_eps_nachtragen(_ps([_j('2026-08-31', None, 8.4e10, cur='EUR')]), self.ALT, wiederherstellung={})
        self.assertIsNone(d['per_share']['jahre'][0]['fields']['eps_diluted'])

    def test_split_nach_abruf_bleibt_offen(self):
        d = EF.ps_eps_nachtragen(self._neu(splits=[{'date': '2026-12-05', 'ratio': 4.0}]), self.ALT, wiederherstellung={})
        self.assertEqual([x['fields']['eps_diluted'] for x in d['per_share']['jahre']], [None, None])
        d = EF.ps_eps_nachtragen(self._neu(splits=[{'date': '2026-11-01', 'ratio': 4.0}]), self.ALT, wiederherstellung={})
        self.assertEqual(d['per_share']['jahre'][1]['fields']['eps_diluted'], 74.33, 'Split vor dem Abruf ist im Wert enthalten')

    def test_andere_notierung_wird_nicht_genutzt(self):
        alt = _ps([_j('2026-08-31', 74.33, 8.4e10)], ys='MU.MX')
        d = EF.ps_eps_nachtragen(_ps([_j('2026-08-31', None, 8.4e10)]), alt, wiederherstellung={})
        self.assertIsNone(d['per_share']['jahre'][0]['fields']['eps_diluted'])

    def test_gelieferter_wert_und_sec_jahr_bleiben(self):
        neu = _ps([_j('2026-08-31', 70.0, 8.4e10), _j('2026-08-31', None, 8.4e10, herkunft='sec')])
        d = EF.ps_eps_nachtragen(neu, self.ALT, wiederherstellung={})
        self.assertEqual([x['fields']['eps_diluted'] for x in d['per_share']['jahre']], [70.0, None], 'neuer Wert gilt; SEC-Jahre unberührt')

    def test_kette_behaelt_erstes_lieferdatum(self):
        zwischen = EF.ps_eps_nachtragen(self._neu(stand='2026-12-05T07:00:00Z'), self.ALT, wiederherstellung={})
        d = EF.ps_eps_nachtragen(self._neu(stand='2026-12-12T07:00:00Z'), zwischen, wiederherstellung={})
        q = d['per_share']['jahre'][1]['feld_quellen']['eps_diluted']
        self.assertEqual(q['zuletzt_geliefert'], '2026-11-30T21:00:00Z', 'nicht das Datum des Zwischenabrufs')

    def test_wiederherstellung_nur_gleiche_notierung(self):
        wh = {'NASDAQ:MU': {'yahoo_symbol': 'MU', 'jahre': {'2026-08-31': {'eps': 74.33, 'net_income': 8.4e10, 'currency': 'USD', 'zuletzt_geliefert': '2026-12-01T10:00:00Z', 'commit': '880d4e5f7c'}}}}
        d = EF.ps_eps_nachtragen(_ps([_j('2026-08-31', None, 8.4e10)]), None, wiederherstellung=wh)
        q = d['per_share']['jahre'][0]['feld_quellen']['eps_diluted']
        self.assertEqual((d['per_share']['jahre'][0]['fields']['eps_diluted'], q['herkunft']), (74.33, 'Wiederherstellung aus Daten-Commit 880d4e5f7c'))
        wh['NASDAQ:MU']['yahoo_symbol'] = 'MU.DE'
        d = EF.ps_eps_nachtragen(_ps([_j('2026-08-31', None, 8.4e10)]), None, wiederherstellung=wh)
        self.assertIsNone(d['per_share']['jahre'][0]['fields']['eps_diluted'])

    def test_kein_lieferdatum_bleibt_offen(self):
        wh = {'NASDAQ:MU': {'yahoo_symbol': 'MU', 'jahre': {'2026-08-31': {'eps': 74.33, 'net_income': 8.4e10, 'currency': 'USD', 'zuletzt_geliefert': None}}}}
        d = EF.ps_eps_nachtragen(_ps([_j('2026-08-31', None, 8.4e10)]), None, wiederherstellung=wh)
        self.assertIsNone(d['per_share']['jahre'][0]['fields']['eps_diluted'])

    def test_wiederherstellungsdatei(self):
        wh = EF._ps_eps_wiederherstellung()
        mu = wh['NASDAQ:MU']
        self.assertEqual(mu['yahoo_symbol'], 'MU')
        self.assertEqual({e: v['eps'] for e, v in mu['jahre'].items() if e >= '2023'}, {'2023-08-31': -5.34, '2024-08-31': 0.7, '2025-08-31': 7.59, '2026-08-31': 74.33})
        self.assertTrue(all(v['commit'] in ('880d4e5f7c', '380857774b') for t in wh.values() for v in t['jahre'].values()))
