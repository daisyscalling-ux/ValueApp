import copy
import unittest

import eps_bericht as B
import eps_edinet_jahr as E
from export_fundamentals import ps_eps_kandidaten, sec_jahre_je_aktie, PER_SHARE_METHOD
from test_sec_je_aktie import HEUTE, INFO, KURSE, A25, fakt, facts

ISIN = 'JP3481800005'


def doc(**f):
    felder = {'eps_diluted': 903.65, 'eps_basic': 904.27, 'net_income': 264757e6, **f}
    return {'stocks': {'TSE:6367': {'inputIdentity': {'listing_symbol': 'TSE:6367', 'isin': ISIN, 'currency': 'JPY'},
            'berichte': [{'docID': 'S100YFQL', 'fileSha256': 'a' * 64, 'jahre': [{'end': '2025-03-31', 'fields': felder}]}]}}}


def datei(eps=None, splits=(), status=None, abgleich=3, **j):
    ps = {'method': PER_SHARE_METHOD, 'edinet': {'abgleich': {'jahre': abgleich}},
          'jahre': [{'end': '2025-03-31', 'currency': 'JPY', 'herkunft': 'yahoo', 'fields': {'eps_diluted': eps, 'net_income': 264757e6, 'shares': 292.8e6}, **j}]}
    if status:
        ps['edinet_status'] = status
    return {'symbol': 'TSE:6367', 'splits': list(splits), 'per_share': ps}


def eps(d):
    return d['per_share']['jahre'][0]['fields']['eps_diluted']


class EdinetJahr(unittest.TestCase):
    def test_fehlendes_jahr_wird_gekennzeichnet_ergaenzt(self):
        d = E.einsetzen(datei(), doc(), ISIN)
        q = d['per_share']['jahre'][0]['feld_quellen']['eps_diluted']
        self.assertEqual((eps(d), q['derivation'], q['docID'], q['eps_art']), (903.65, E.METHODE, 'S100YFQL', 'verwässert'))
        self.assertEqual(E.einsetzen(d, doc(), ISIN), d, 'zweiter Lauf ohne Änderung')

    def test_ohne_verwaesserung_das_unverwaesserte_eps(self):
        d = E.einsetzen(datei(), doc(eps_diluted=None), ISIN)
        self.assertEqual(eps(d), 904.27)
        self.assertIn('unverwässert', d['per_share']['jahre'][0]['feld_quellen']['eps_diluted']['eps_art'])

    def test_vorhandener_wert_bleibt(self):
        self.assertEqual(eps(E.einsetzen(datei(900.0), doc(), ISIN)), 900.0)

    def test_bleibt_offen(self):
        for d, e, isin in ((datei(), doc(), 'JP0000000000'), (datei(), doc(), None), (datei(splits=[{'date': '2026-12-29', 'ratio': 3.0}]), doc(), ISIN),
                           (datei(status='Kein Geschäftsjahr zum Abgleich mit Yahoo'), doc(), ISIN), (datei(abgleich=0), doc(), ISIN),
                           (datei(), doc(net_income=270000e6), ISIN), (datei(), doc(net_income=None), ISIN), (datei(), doc(eps_diluted=301.2), ISIN),
                           (datei(end='2024-03-31'), doc(), ISIN), (datei(currency='USD'), doc(), ISIN), (datei(herkunft='edinet'), doc(), ISIN), (datei(), {}, ISIN)):
            self.assertIsNone(eps(E.einsetzen(d, e, isin)))

    def test_ersatz_faellt_weg_wenn_der_beleg_nicht_mehr_gilt(self):
        d = E.einsetzen(datei(), doc(), ISIN)
        d['splits'] = [{'date': '2026-12-29', 'ratio': 3.0}]
        d = E.einsetzen(d, doc(), ISIN)
        self.assertIsNone(eps(d))
        self.assertNotIn('feld_quellen', d['per_share']['jahre'][0])


class Herkunft(unittest.TestCase):
    """Eigener Fehler bis 01.01.2027: Ein EPS aus dem Geschäftsbericht wurde beim nächsten Lauf als früherer Yahoo-Abruf gekennzeichnet."""
    def test_ersatzwerte_sind_keine_yahoo_kandidaten(self):
        alt = {**E.einsetzen(datei(), doc(), ISIN), 'yahoo_symbol': '6367.T', 'retrieved_at': '2026-12-30T00:00:00Z'}
        self.assertEqual(ps_eps_kandidaten('TSE:6367', '6367.T', alt, {}), {})
        alt['per_share']['jahre'][0].pop('feld_quellen')
        self.assertEqual(len(ps_eps_kandidaten('TSE:6367', '6367.T', alt, {})), 1)

    def test_falsche_kennzeichnung_wird_berichtigt(self):
        import datetime as dt
        liste = B.liste_laden()
        e = next(x for x in liste['eintraege'] if x['listing_symbol'] == 'XETR:OHB')
        q = {'derivation': 'per_share_eps_frueher_v1', 'herkunft': 'vorheriger Abruf'}
        def lauf(wert, quelle):
            d = {'symbol': 'XETR:OHB', 'per_share': {'jahre': [{'end': e['geschaeftsjahr_ende'], 'currency': e['waehrung'], 'feld_quellen': {'eps_diluted': quelle},
                 'fields': {'eps_diluted': wert, 'net_income': e['gewinn_aktionaere']}}]}}
            return B.einsetzen(copy.deepcopy(d), e['isin'], liste, dt.date(2027, 1, 1))['per_share']['jahre'][0]['feld_quellen']['eps_diluted']['derivation']
        self.assertEqual(lauf(e['eps_verwaessert'], q), B.METHODE)
        self.assertEqual(lauf(e['eps_verwaessert'] + 0.5, q), q['derivation'], 'anderer Wert bleibt')
        self.assertEqual(lauf(e['eps_verwaessert'], {**q, 'herkunft': 'Wiederherstellung aus Daten-Commit x'}), q['derivation'])


class SecFehlend(unittest.TestCase):
    def lauf(self, sh=100.0, ni=200.0, **j):
        f = facts([fakt(1.0, '2023-06-30', '2023-08-01', A25, '2022-07-01'), fakt(2.0, '2025-06-30', '2025-08-01', A25, '2024-07-01')])
        y = [{'end': '2023-06-30', 'fields': {'eps_diluted': 1.0}}, {'end': '2025-06-30', 'fields': {'eps_diluted': None, 'net_income': ni, 'shares': sh}, **j}]
        return sec_jahre_je_aktie(f, '1045810', KURSE, [], y, INFO, 'abc', 'x', HEUTE)[1]['abgleich']

    def test_sec_wert_fuer_fehlendes_jahr(self):
        a = self.lauf()
        self.assertEqual((a['fehlend'], a['je_jahr'], a['jahre']), ({'2025-06-30': 2.0}, {'2023-06-30': 1.0}, 1))

    def test_nur_mit_passender_aktienzahl(self):
        for k in ({'sh': 50.0}, {'sh': None}, {'ni': None}, {'ni': -200.0}):
            self.assertNotIn('fehlend', self.lauf(**k))


if __name__ == '__main__':
    unittest.main()
