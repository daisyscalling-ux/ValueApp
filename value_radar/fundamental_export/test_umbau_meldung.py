"""Umbau-Meldungen (umbau_nach_abschluss_v1) und Vorgängernummer (cik_vorgaenger_v1), P81."""
import copy
import datetime as dt
import json
import unittest

import cik_vorgaenger as C
import export_fundamentals as E
import umbau_meldung as U

HEUTE = dt.date(2026, 12, 27)
SYY = {'listing_symbol': 'NYSE:SYY', 'isin': 'US87184T1016', 'cik': '0002134688', 'currency': 'USD'}


def m(datum='2026-12-16', acc='0001104659-26-000001', cik=2134688, items=('2.01',), form='8-K'):
    return {'form': form, 'datum': datum, 'accession': acc, 'items': list(items),
            'url': f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/x.htm'}


def sec(meldungen=None, vor=None, **ident):
    e = {'identity': {'listing_symbol': 'NYSE:SYY', 'isin': 'US87184T1016', 'currency': 'USD', 'cik': 2134688, **ident}}
    e.update({'offen': 'x'} if meldungen is None else {'meldungen': meldungen})
    if vor is not None:
        e['vorgaenger'] = {'cik': 96021, **vor}
    return {'NYSE:SYY': e}


def datei(**kw):
    return {'symbol': 'NYSE:SYY', 'market': {'currency': 'USD'}, **kw}


class Meldung(unittest.TestCase):
    def test_uebernahme_nur_item_201(self):
        d = U.einsetzen(datei(), SYY, sec([m(), m('2026-11-01', '0001104659-26-000002', items=('5.02',)),
                                           m('2026-10-01', '0001104659-26-000003', form='8-K/A')]))
        self.assertEqual([x['datum'] for x in d['umbau_meldung']['meldungen']], ['2026-12-16'])
        self.assertEqual((d['umbau_meldung']['isin'], d['umbau_meldung']['cik']), ('US87184T1016', [2134688]))

    def test_vorgaenger_auch_ohne_eigene_liste(self):
        d = U.einsetzen(datei(), SYY, sec(None, {'meldungen': [m(cik=96021)]}))
        self.assertEqual(d['umbau_meldung']['cik'], [2134688, 96021])
        self.assertEqual(len(d['umbau_meldung']['meldungen']), 1)

    def test_falsche_identitaet_und_link(self):
        for ident in ({'isin': 'US0000000000'}, {'currency': 'EUR'}, {'listing_symbol': 'NYSE:X'}, {'cik': None}):
            self.assertNotIn('umbau_meldung', U.einsetzen(datei(), SYY, sec([m()], **ident)), ident)
        self.assertNotIn('umbau_meldung', U.einsetzen(datei(), {**SYY, 'isin': None}, sec([m()], isin=None)))
        self.assertNotIn('umbau_meldung', U.einsetzen(datei(), SYY, sec([m(cik=1)])))

    def test_ausfall_behaelt_den_block(self):
        alt = U.einsetzen(datei(), SYY, sec([m()]))
        for quelle in ({}, sec(None)):
            self.assertEqual(U.einsetzen(copy.deepcopy(alt), SYY, quelle)['umbau_meldung'], alt['umbau_meldung'])
        self.assertEqual(U.einsetzen(datei(), SYY, {}, alt['umbau_meldung'])['umbau_meldung'], alt['umbau_meldung'])
        self.assertNotIn('umbau_meldung', U.einsetzen(copy.deepcopy(alt), {**SYY, 'isin': 'US1'}, {}), 'andere ISIN')
        self.assertNotIn('umbau_meldung', U.einsetzen(copy.deepcopy(alt), SYY, sec([])), 'lesbare Liste ohne Meldung')

    def test_ausfall_des_vorgaengers_behaelt_dessen_meldung(self):
        alt = U.einsetzen(datei(), SYY, sec([], {'meldungen': [m(cik=96021)]}))
        d = U.einsetzen(copy.deepcopy(alt), SYY, sec([], {'offen': 'SEC-Abruf fehlgeschlagen'}))
        self.assertEqual(d['umbau_meldung']['meldungen'], alt['umbau_meldung']['meldungen'])

    def test_wiederholung_aendert_nichts(self):
        a = U.einsetzen(datei(), SYY, sec([m()], {'meldungen': [m(acc='0001104659-26-000009', cik=96021)]}))
        b = U.einsetzen(copy.deepcopy(a), SYY, sec([m()], {'meldungen': [m(acc='0001104659-26-000009', cik=96021)]}))
        self.assertEqual(a, b)


class Vorgaenger(unittest.TestCase):
    def test_liste_gilt(self):
        self.assertEqual(C.vorgaenger(SYY, heute=HEUTE), 96021)
        self.assertEqual(C.vorgaenger({'listing_symbol': 'NYSE:XOM', 'isin': 'US30233Q1085', 'cik': '2115436'}, heute=HEUTE), 34088)

    def test_negativ(self):
        e = C.liste_laden()[0]
        for k, v in (('isin', 'US8718291078'), ('cik', '96021'), ('listing_symbol', 'XETR:SYY'), ('isin', None), ('cik', None)):
            self.assertIsNone(C.vorgaenger({**SYY, k: v}, heute=HEUTE), k)
        self.assertIsNone(C.vorgaenger(SYY, heute=dt.date(2027, 11, 1)), 'abgelaufen')
        for k, v in (('sha256', 'x'), ('source_url', 'http://x'), ('beleg', ''), ('reviewed_on', None), ('cik_vorgaenger', 2134688), ('ab', '2027-01-01')):
            self.assertIsNone(C.vorgaenger(SYY, [{**e, k: v}], HEUTE), k)

    def test_abschluss_neue_nummer_hat_vorrang(self):
        echt = E.sec_annual
        E.sec_annual = lambda d, c, now=None: d.get('annual')
        try:
            doc = lambda x: json.dumps({'annual': x}).encode()
            self.assertEqual(E.sec_abschluss('2', 1, lambda c: doc({'end': c}))[0], '2')
            c, _, _, s = E.sec_abschluss('2', 1, lambda c: doc(None if c == '2' else {'end': 'alt'}))
            self.assertEqual((c, s), ('1', {'end': 'alt'}))
            self.assertEqual(E.sec_abschluss('2', 1, lambda c: doc(None))[0], '2', 'beide ohne Abschluss: eigene Nummer')
            self.assertEqual(E.sec_abschluss('2', None, lambda c: doc(None))[3], None)

            def fehlt(c):
                if c == '2':
                    raise OSError('404')
                return doc({'end': 'alt'})
            self.assertEqual(E.sec_abschluss('2', 1, fehlt)[0], '1')
            with self.assertRaises(OSError):
                E.sec_abschluss('2', None, fehlt)
        finally:
            E.sec_annual = echt


if __name__ == '__main__':
    unittest.main()
